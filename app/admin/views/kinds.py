"""Content types: making new ones, and changing their fields."""

import json
import re
from functools import wraps

from flask import abort, flash, g, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.admin import admin_bp, services
from app.admin.registry import KINDS, WORDS, all_types
from app.admin.views.builder import slug_problem, slugify
from app.cms import modules
from app.extensions import db
from app.models import ContentKind, Entry, SiteDocument

MAX_FIELDS = 60


def F(label, kind="text", **more):
    return dict({"label": label, "kind": kind}, **more)


# Starting points. Every part can be changed afterwards.
STARTERS = {
    "blank": ("Start empty", {"icon": "fa-solid fa-shapes", "fields": []}),
    "events": ("Events", {
        "label": "Event", "plural": "Events", "address": "events", "icon": "fa-solid fa-calendar-days", "order_by": "f_starts",
        "fields": [F("Starts", "moment", key="starts", required=True), F("Ends", "moment"), F("Place"), F("Summary", "textarea"), F("Picture", "image"),
                   F("Description", "richtext"), F("Price"), F("Booking link", "url")]}),
    "recipes": ("Recipes", {
        "label": "Recipe", "plural": "Recipes", "address": "recipes", "icon": "fa-solid fa-utensils", "order_by": "title",
        "fields": [F("Picture", "image"), F("Introduction", "textarea"), F("Serves", "number"), F("Minutes", "number"),
                   F("Difficulty", "select", options=["Easy", "Medium", "Hard"]), F("Ingredients", "lines"), F("Method", "richtext")]}),
    "properties": ("Properties", {
        "label": "Property", "plural": "Properties", "address": "properties", "icon": "fa-solid fa-house", "order_by": "-published_at",
        "fields": [F("Picture", "image"), F("Price", "number"), F("Offered", "select", options=["For sale", "To rent", "Sold"]), F("Location"),
                   F("Bedrooms", "number"), F("Size", "number", after=" m²"), F("Summary", "textarea"), F("Photos", "gallery"), F("Description", "richtext")]}),
}


def settings_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.can_manage_settings:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def find(key):
    return ContentKind.query.filter_by(key=key).first() or abort(404)


def field_key(label, taken):
    base = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:30] or "field"
    key, number = base, 2
    while key in taken:
        key, number = "%s_%d" % (base, number), number + 1
    return key


def read_fields(raw, row, has_entries):
    """The list of fields as sent by the form, checked. Raises ValueError."""
    try:
        sent = json.loads(raw or "[]")
    except ValueError:
        sent = None
    if not isinstance(sent, list) or not all(isinstance(f, dict) for f in sent):
        raise ValueError("The fields could not be read. Try again.")
    if len(sent) > MAX_FIELDS:
        raise ValueError("A type can have at most %d fields." % MAX_FIELDS)
    old, out = {f["key"]: f for f in row.fields or []}, []
    # Keys of removed fields stay taken: their old values are still stored.
    taken = set(old) | set(stored_keys(row) if has_entries else ())
    for item in sent:
        label, kind = str(item.get("label") or "").strip()[:80], item.get("kind")
        if not label:
            raise ValueError("Every field needs a name.")
        if kind not in KINDS:
            raise ValueError("Choose what kind of field “%s” is." % label)
        key = str(item.get("key") or "")
        if key in {f["key"] for f in out}:
            raise ValueError("Two fields are the same. Reload the page and try again.")
        if key in old:
            before = old[key]["kind"]
            if has_entries and kind != before and not {kind, before} <= WORDS:
                raise ValueError("“%s” already holds a %s, so it cannot become a %s. Add a new field instead." % (
                    label, KINDS[before][0].lower(), KINDS[kind][0].lower()))
        else:
            key = field_key(label, taken)
        taken.add(key)
        field = {"key": key, "label": label, "kind": kind, "help": str(item.get("help") or "").strip()[:300], "required": bool(item.get("required"))}
        if kind == "select":
            options = item.get("options")
            options = options if isinstance(options, list) else str(options or "").splitlines()
            field["options"] = list(dict.fromkeys(str(o).strip()[:120] for o in options if str(o).strip()))[:200]
            if not field["options"]:
                raise ValueError("Give “%s” something to choose from." % label)
        if kind == "relation":
            field["target"] = str(item.get("target") or "")
            if field["target"] != row.key and field["target"] not in all_types():
                raise ValueError("Choose what “%s” links to." % label)
        if kind == "number":
            field["before"], field["after"] = str(item.get("before") or "")[:20], str(item.get("after") or "")[:20]
        out.append(field)
    return out


def stored_keys(row):
    found = set()
    for (data,) in Entry.query.filter_by(type_key=row.key).with_entities(Entry.data):
        found |= set(data or {})
    return found


def fill(row, form, has_entries):
    """Write the form onto the type, or raise ValueError with what is wrong."""
    label, plural = form.get("label", "").strip()[:80], form.get("plural", "").strip()[:80]
    if not label or not plural:
        raise ValueError("Give it a name for one and for several.")
    address = slugify(form.get("address") or plural)
    # The clash check looks at types too, whether or not they have pages.
    problem = slug_problem(address, kind_id=row.id)
    if problem:
        raise ValueError(problem)
    if not row.key:
        taken = {t.key for t in ContentKind.query} | set(all_types())
        base = "x_" + (re.sub(r"[^a-z0-9]", "", address)[:18] or "type")
        row.key, number = base, 2
        while row.key in taken:
            row.key, number = "%s%d" % (base, number), number + 1
    fields = read_fields(form.get("fields"), row, has_entries)
    if row.address and row.address != address:
        row.old_addresses = [a for a in (row.old_addresses or []) if a != address] + [row.address]
    row.label, row.plural, row.address, row.fields = label, plural, address, fields
    row.description = form.get("description", "").strip()[:300]
    row.icon = re.sub(r"[^a-z0-9 -]", "", form.get("icon", "").lower())[:60]
    row.has_pages = form.get("has_pages") == "on"
    names = {"title", "sort_order", "published_at"} | {"f_" + f["key"] for f in fields}
    order = form.get("order_by", "")
    row.order_by = order if order.lstrip("-") in names else "-published_at"


def screen(row, count=0):
    order = [("-published_at", "Newest first"), ("published_at", "Oldest first"), ("title", "Title, A to Z"), ("sort_order", "Position you set")]
    for field in row.fields or []:
        if field["key"] and field["kind"] in ("text", "number", "date", "moment", "select"):
            ends = {"date": ("earliest first", "latest first"), "moment": ("earliest first", "latest first"),
                    "number": ("lowest first", "highest first")}.get(field["kind"], ("A to Z", "Z to A"))
            order += [("f_" + field["key"], "%s, %s" % (field["label"], ends[0])), ("-f_" + field["key"], "%s, %s" % (field["label"], ends[1]))]
    targets = [(k, t.plural) for k, t in all_types().items() if modules.type_on(k)]
    return render_template("admin/kind_edit.html", row=row, count=count, orders=order, starters=STARTERS, kinds=[(k, v[0]) for k, v in KINDS.items()],
                           targets=targets, words=sorted(WORDS))


@admin_bp.route("/types")
@settings_required
def kinds():
    rows = ContentKind.query.order_by(ContentKind.plural).all()
    counts = dict(db.session.query(Entry.type_key, db.func.count(Entry.id)).group_by(Entry.type_key))
    return render_template("admin/kinds.html", rows=rows, counts=counts)


@admin_bp.route("/types/new", methods=["GET", "POST"])
@settings_required
def kind_new():
    row = ContentKind(fields=[], old_addresses=[], has_pages=True, order_by="-published_at")
    if request.method == "POST":
        return store_kind(row, 0)
    start = STARTERS.get(request.args.get("start"), STARTERS["blank"])[1]
    for name, value in start.items():
        setattr(row, name, value)
    row.fields = [dict(f, key=f.get("key") or "") for f in row.fields]
    return screen(row)


@admin_bp.route("/types/<key>", methods=["GET", "POST"])
@settings_required
def kind_edit(key):
    row = find(key)
    count = Entry.query.filter_by(type_key=row.key).count()
    return store_kind(row, count) if request.method == "POST" else screen(row, count)


def store_kind(row, count):
    fresh = not row.id
    try:
        with db.session.no_autoflush:
            fill(row, request.form, count > 0)
    except ValueError as problem:
        flash(str(problem), "error")
        # Show what was typed again, without keeping any of it.
        db.session.expunge(row) if row in db.session else None
        try:
            typed = [dict(f, key=str(f.get("key") or ""), kind=f.get("kind") if f.get("kind") in KINDS else "text") for f in json.loads(request.form.get("fields") or "[]")]
        except (ValueError, AttributeError, TypeError):
            typed = row.fields
        row.fields = typed
        for name in ("label", "plural", "address", "description", "icon", "order_by"):
            setattr(row, name, request.form.get(name, ""))
        row.has_pages = request.form.get("has_pages") == "on"
        return screen(row, count), 400
    db.session.add(row)
    db.session.flush()
    services.log("created" if fresh else "updated", "content_types", row.id, "Content type: " + row.plural)
    db.session.commit()
    g.pop("content_types", None)
    flash("%s is ready. Add the first one." % row.plural if fresh else "Saved.", "success")
    return redirect(url_for("admin.content_list", type_key=row.key) if fresh else url_for("admin.kind_edit", key=row.key))


@admin_bp.route("/types/<key>/delete", methods=["POST"])
@settings_required
def kind_delete(key):
    row = find(key)
    count = Entry.query.filter_by(type_key=row.key).count()
    if count:
        flash("Delete the %d %s in it first." % (count, (row.label if count == 1 else row.plural).lower()), "error")
        return redirect(url_for("admin.kind_edit", key=key))
    for doc in SiteDocument.query.filter(SiteDocument.key.like("page:x%")):
        if doc.key[5:].split(":")[0] in (key, key + "_detail"):
            db.session.delete(doc)
    services.log("deleted", "content_types", row.id, "Content type: " + row.plural)
    db.session.delete(row)
    db.session.commit()
    flash("%s was deleted." % row.plural, "success")
    return redirect(url_for("admin.kinds"))
