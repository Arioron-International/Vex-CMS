"""Generic content CRUD — list, edit, workflow transitions, comments,
revision restore, delete and bulk actions. Driven entirely by the registry:
one set of views for every content type, rather than one per type."""

import secrets
from datetime import datetime

from flask import render_template, redirect, url_for, request, flash, abort
from flask_login import login_required, current_user
from sqlalchemy import func, inspect

from app.extensions import db
from app.models import Status, Revision, EditorialComment
from app.admin import admin_bp
from app.admin.registry import all_types
from app.admin import services
from app.cms import modules, records
from app.admin.views.builder import forget_pending, remove_page_documents, slug_problem, slugify


def get_type(type_key):
    content_type = all_types().get(type_key)
    if not content_type or not modules.type_on(type_key):
        abort(404)
    return content_type


def ordered_query(content_type):
    query = content_type.query()
    order = content_type.order_by
    if order and not order.lstrip("-").startswith("f_"):
        column = getattr(content_type.model, order.lstrip("-"), None)
        if column is not None:
            query = query.order_by(column.desc() if order.startswith("-") else column)
    return query


def parse_datetime(raw):
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def apply_fields(content_type, instance):
    """Write submitted form values onto a model instance. Returns what is
    wrong with any that could not be read."""
    problems = []
    for field in content_type.fields:
        if field.clean:
            try:
                value = field.clean(request.form.get(field.name, ""))
                if field.kind == "relation" and value is not None and value not in {row_id for row_id, _ in field.choices()}:
                    value = None
                setattr(instance, field.name, value)
            except ValueError as problem:
                problems.append(str(problem))
        elif field.type == "checkbox":
            setattr(instance, field.name, request.form.get(field.name) == "on")
        elif field.type == "number":
            raw = request.form.get(field.name, "").strip()
            setattr(instance, field.name, int(raw) if raw.lstrip("-").isdigit() else 0)
        elif field.type == "relation":
            if field.name in request.form:
                raw = request.form[field.name]
                known = {row_id for row_id, _ in field.choices()}
                setattr(instance, field.name, int(raw) if raw.isdigit() and int(raw) in known else None)
        elif field.type == "datetime":
            # Left blank, the date set when it was first published stands.
            value = parse_datetime(request.form.get(field.name))
            if value:
                setattr(instance, field.name, value)
        else:
            setattr(instance, field.name, request.form.get(field.name, "").strip())

    if content_type.custom:
        # A title in another alphabet gives nothing to make an address from.
        instance.slug = slugify(instance.slug or instance.title) or "item-" + secrets.token_hex(3)
    if content_type.publishable:
        instance.scheduled_for = parse_datetime(request.form.get("scheduled_for"))
        instance.expires_at = parse_datetime(request.form.get("expires_at"))
    return problems


def validation_errors(content_type, instance):
    errors = []
    for field in content_type.fields:
        value = getattr(instance, field.name, None)
        if field.required and field.type != "checkbox" and (value is None or not str(value).strip()):
            errors.append("%s is required." % field.label)

    slug = getattr(instance, content_type.slug_field, None)
    if slug:
        if content_type.key == "pages" and inspect(instance).attrs.slug.history.has_changes():
            problem = slug_problem(slug, instance.id)
            if problem:
                return errors + [problem]
        clash = content_type.query().filter(
            getattr(content_type.model, content_type.slug_field) == slug
        )
        if instance.id:
            clash = clash.filter(content_type.model.id != instance.id)
        if clash.first():
            errors.append("The slug '%s' is already in use." % slug)
    return errors


@admin_bp.route("/content/<type_key>")
@login_required
def content_list(type_key):
    content_type = get_type(type_key)
    query = ordered_query(content_type)

    status_filter = request.args.get("status", "").strip()
    if status_filter and content_type.publishable:
        query = query.filter(content_type.model.status == status_filter)

    term = request.args.get("q", "").strip()
    if term:
        title_col = getattr(content_type.model, content_type.title_field)
        query = query.filter(title_col.ilike("%{}%".format(term)))

    items = query.all()
    order = content_type.order_by or ""
    if order.lstrip("-").startswith("f_"):
        items = records.arrange(items, order.lstrip("-"), order.startswith("-"))

    counts = {}
    if content_type.publishable:
        rows = (
            content_type.query().with_entities(content_type.model.status, func.count(content_type.model.id))
            .group_by(content_type.model.status).all()
        )
        counts = dict(rows)

    return render_template(
        "admin/content_list.html",
        ct=content_type, items=items, status_filter=status_filter,
        term=term, counts=counts, statuses=Status,
    )


@admin_bp.route("/content/<type_key>/new", methods=["GET", "POST"])
@login_required
def content_new(type_key):
    content_type = get_type(type_key)
    instance = content_type.new()

    if request.method == "POST":
        errors = apply_fields(content_type, instance)
        errors += validation_errors(content_type, instance)
        if errors:
            for error in errors:
                flash(error, "error")
            return render_template("admin/content_edit.html", ct=content_type,
                                    item=instance, revisions=[], comments=[], statuses=Status)
        try:
            db.session.add(instance)
            db.session.flush()
            services.record_revision(content_type.key, instance, label="Created")
            services.log("created", content_type.key, instance.id,
                          "%s: %s" % (content_type.label, content_type.display_name(instance)))
            db.session.commit()
        except Exception:
            db.session.rollback()
            flash("Could not save — check field lengths and try again.", "error")
            return render_template("admin/content_edit.html", ct=content_type,
                                    item=instance, revisions=[], comments=[], statuses=Status)

        flash("%s created." % content_type.label, "success")
        return redirect(url_for("admin.content_edit", type_key=type_key, item_id=instance.id))

    return render_template("admin/content_edit.html", ct=content_type, item=instance,
                            revisions=[], comments=[], statuses=Status)


@admin_bp.route("/content/<type_key>/<int:item_id>", methods=["GET", "POST"])
@login_required
def content_edit(type_key, item_id):
    content_type = get_type(type_key)
    instance = content_type.get(item_id) or abort(404)

    if request.method == "POST":
        before = services.snapshot(instance)
        with db.session.no_autoflush:
            errors = apply_fields(content_type, instance)
            errors += validation_errors(content_type, instance)
        if errors:
            db.session.rollback()
            for error in errors:
                flash(error, "error")
        else:
            try:
                services.record_revision(content_type.key, instance, label="Edited")
                forget_pending(type_key, instance, before)
                services.log("updated", content_type.key, instance.id,
                              "%s: %s" % (content_type.label, content_type.display_name(instance)))
                db.session.commit()
                flash("Saved.", "success")
            except Exception:
                db.session.rollback()
                flash("Could not save — check field lengths and try again.", "error")
        return redirect(url_for("admin.content_edit", type_key=type_key, item_id=item_id))

    revisions = (
        Revision.query.filter_by(content_type=type_key, content_id=item_id)
        .order_by(Revision.created_at.desc()).limit(20).all()
    )
    comments = (
        EditorialComment.query.filter_by(content_type=type_key, content_id=item_id)
        .order_by(EditorialComment.created_at.desc()).all()
    )
    return render_template("admin/content_edit.html", ct=content_type, item=instance,
                            revisions=revisions, comments=comments, statuses=Status)


@admin_bp.route("/content/<type_key>/<int:item_id>/status", methods=["POST"])
@login_required
def content_status(type_key, item_id):
    content_type = get_type(type_key)
    instance = content_type.get(item_id) or abort(404)
    new_status = request.form.get("status", "")

    if new_status not in Status.ALL:
        abort(400)

    if new_status in (Status.PUBLISHED, Status.SCHEDULED) and not current_user.can_publish:
        flash("Your role cannot publish content. Request review instead.", "error")
        return redirect(url_for("admin.content_edit", type_key=type_key, item_id=item_id))

    previous = services.apply_transition(instance, new_status)
    services.record_revision(content_type.key, instance,
                              label="%s → %s" % (Status.LABELS.get(previous, previous),
                                                  Status.LABELS.get(new_status, new_status)))
    services.log(new_status, content_type.key, instance.id,
                  "%s: %s" % (content_type.label, content_type.display_name(instance)))
    db.session.commit()
    if getattr(instance, "_needs_tts", False):
        services.schedule_tts_if_needed(instance)
    flash("Moved to %s." % Status.LABELS.get(new_status, new_status), "success")
    return redirect(url_for("admin.content_edit", type_key=type_key, item_id=item_id))


@admin_bp.route("/content/<type_key>/<int:item_id>/comment", methods=["POST"])
@login_required
def content_comment(type_key, item_id):
    get_type(type_key).get(item_id) or abort(404)
    body = request.form.get("body", "").strip()
    if body:
        db.session.add(EditorialComment(
            content_type=type_key, content_id=item_id, body=body,
            author_id=current_user.id,
        ))
        db.session.commit()
    return redirect(url_for("admin.content_edit", type_key=type_key, item_id=item_id))


@admin_bp.route("/content/<type_key>/<int:item_id>/restore/<int:revision_id>", methods=["POST"])
@login_required
def content_restore(type_key, item_id, revision_id):
    content_type = get_type(type_key)
    instance = content_type.get(item_id) or abort(404)
    revision = db.session.get(Revision, revision_id) or abort(404)

    if revision.content_type != type_key or revision.content_id != item_id:
        abort(400)

    services.record_revision(content_type.key, instance, label="Before restore")
    before = services.snapshot(instance)

    # Restore content, never publication state: bringing back an old draft
    # must not silently unpublish something that is currently live.
    protected = {"id", "type_key", "status", "published_at", "scheduled_for", "expires_at", "created_at"}

    for key, value in (revision.data or {}).items():
        if key in protected or not hasattr(instance, key):
            continue
        column = instance.__table__.columns.get(key)
        if column is not None and str(column.type).startswith("DATETIME") and isinstance(value, str):
            try:
                value = datetime.fromisoformat(value)
            except ValueError:
                value = None
        setattr(instance, key, value)

    forget_pending(type_key, instance, before)
    services.log("restored", type_key, item_id, "Restored revision #%s" % revision_id)
    db.session.commit()
    flash("Restored revision from %s." % revision.created_at.strftime("%d %b %Y, %H:%M"), "success")
    return redirect(url_for("admin.content_edit", type_key=type_key, item_id=item_id))


@admin_bp.route("/content/<type_key>/<int:item_id>/delete", methods=["POST"])
@login_required
def content_delete(type_key, item_id):
    content_type = get_type(type_key)
    if not current_user.can_publish:
        flash("Your role cannot delete content.", "error")
        return redirect(url_for("admin.content_list", type_key=type_key))

    instance = content_type.get(item_id) or abort(404)
    services.log("deleted", type_key, item_id,
                  "%s: %s" % (content_type.label, content_type.display_name(instance)))
    db.session.delete(instance)
    if type_key == "pages":
        remove_page_documents([item_id])
    db.session.commit()
    flash("%s deleted." % content_type.label, "success")
    return redirect(url_for("admin.content_list", type_key=type_key))


@admin_bp.route("/content/<type_key>/bulk", methods=["POST"])
@login_required
def content_bulk(type_key):
    content_type = get_type(type_key)
    action = request.form.get("action", "")
    ids = request.form.getlist("selected")

    if not ids:
        flash("Nothing selected.", "error")
        return redirect(url_for("admin.content_list", type_key=type_key))

    items = content_type.query().filter(content_type.model.id.in_(ids)).all()

    if action in (Status.PUBLISHED, Status.ARCHIVED, Status.DRAFT):
        if action == Status.PUBLISHED and not current_user.can_publish:
            flash("Your role cannot publish content.", "error")
            return redirect(url_for("admin.content_list", type_key=type_key))
        for item in items:
            services.apply_transition(item, action)
        services.log("bulk_" + action, type_key, None, "%d records" % len(items))
        flash("%d records moved to %s." % (len(items), Status.LABELS.get(action, action)), "success")
    elif action == "delete":
        if not current_user.can_publish:
            flash("Your role cannot delete content.", "error")
            return redirect(url_for("admin.content_list", type_key=type_key))
        for item in items:
            db.session.delete(item)
        if type_key == "pages":
            remove_page_documents([item.id for item in items])
        services.log("bulk_delete", type_key, None, "%d records" % len(items))
        flash("%d records deleted." % len(items), "success")

    db.session.commit()
    return redirect(url_for("admin.content_list", type_key=type_key))
