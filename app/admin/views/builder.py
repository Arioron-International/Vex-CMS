"""The visual editor: /admin/builder.

The page being edited is the real site inside a frame. Everything the editor
changes is stored in SiteDocument drafts, which only signed-in editors can
see, and goes live in one step on Publish.

    theme            design settings            (needs can_manage_settings)
    globals          header, footer, cookies    (needs can_manage_settings)
    strings          shared wording             (needs can_manage_settings)
    binds            pending edits to records and Site settings
    page:<key>       one page's sections
    saved:<id>       one section kept for reuse  (no draft; copied into pages)
"""

import re
import secrets
from functools import wraps

from flask import abort, current_app, jsonify, render_template, request, url_for
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf

from app.admin import admin_bp, services
from app.admin.registry import all_types, custom_types
from app.cms import art, blocks, modules, pages, sanitize, store, theme
from app.extensions import db
from app.models import ContentKind, Entry, MediaAsset, Page, Revision, SiteDocument, SiteSetting, Status

SHARED = {"theme": "Design", "globals": "Header and footer", "strings": "Wording", "binds": "Text and images in your content"}
PAGE_KEY = re.compile(r"^page:[a-z0-9_]{1,40}(:[\w-]{1,140})?$")
EDITABLE_KINDS = {"text", "textarea", "richtext", "image", "gallery", "url", "select", "email"}
MAX_BYTES = 3_000_000
MAX_ITEMS, MAX_DEPTH = 1500, 12


def editor_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.can_publish:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def refuse(message, code=400):
    return jsonify({"ok": False, "error": message}), code


# --------------------------------------------------------------------------
# Documents
# --------------------------------------------------------------------------

def valid_key(key):
    if key in SHARED:
        return True
    if not isinstance(key, str) or not PAGE_KEY.match(key):
        return False
    name = key.split(":")[1]
    if name in pages.PAGES or pages.of_type(name):
        return True
    return bool(re.fullmatch(r"p\d+", name)) and db.session.get(Page, int(name[1:])) is not None


def describe(key):
    if key in SHARED:
        return SHARED[key]
    name, _, variant = key[5:].partition(":")
    if name in pages.PAGES:
        return pages.PAGES[name][0] + (" · %s only" % variant if variant else "")
    if pages.of_type(name):
        content_type, detail = pages.of_type(name)
        return (content_type.label + " page" if detail else content_type.plural) + (" · %s only" % variant if variant else "")
    page = db.session.get(Page, int(name[1:])) if re.fullmatch(r"p\d+", name) else None
    return page.title if page else key


def fallback(key):
    """What a document contains before anyone has edited it."""
    if key in SHARED:
        return {}
    name, _, variant = key[5:].partition(":")
    if variant:
        parent = SiteDocument.query.filter_by(key="page:" + name).first()
        if parent and (parent.draft or parent.published):
            return parent.draft or parent.published
    return pages.default_page(name)


def payload(key, doc):
    data = None
    if doc:
        data = doc.draft if doc.draft is not None else doc.published
    return {"data": data if data is not None else fallback(key), "version": doc.draft_version or 0 if doc else 0,
            "draft": bool(doc and doc.draft is not None), "published": bool(doc and doc.published is not None), "saved": bool(doc and (doc.published is not None or doc.draft is not None))}


def custom_code(document):
    return {b["id"]: b.get("props") for b in blocks.walk((document or {}).get("blocks"))
            if (blocks.BLOCKS.get(b.get("type")) or {}).get("admin")}


def clean_block(raw, parent, seen, depth=1):
    """One block and everything in it, or None for a type that is unknown."""
    if not isinstance(raw, dict) or raw.get("type") not in blocks.BLOCKS:
        return None
    spec = blocks.BLOCKS[raw["type"]]
    if parent is not None and not blocks.accepts(parent, raw["type"]):
        raise ValueError("“%s” cannot go there." % spec["label"])
    block_id = str(raw.get("id") or "")
    if not re.fullmatch(r"[a-z0-9-]{1,60}", block_id) or block_id in seen:
        raise ValueError("Two sections share the same id. Reload the editor and try again.")
    seen.add(block_id)
    if len(seen) > MAX_ITEMS:
        raise ValueError("That is more than one page can hold.")
    if depth > MAX_DEPTH:
        raise ValueError("Those boxes are too deep inside each other. Move something out first.")
    item = {"id": block_id, "type": raw["type"]}
    for part in ("props", "styles") if parent else ("props", "styles", "section"):
        item[part] = raw[part] if isinstance(raw.get(part), dict) else {}
    if raw.get("hidden"):
        item["hidden"] = True
    if spec.get("kids"):
        inside = raw.get("blocks") if isinstance(raw.get("blocks"), list) else []
        item["blocks"] = [b for b in (clean_block(k, raw["type"], seen, depth + 1) for k in inside) if b]
    return item


def clean_page(data):
    """Keep only the shape the renderer understands. Values themselves are
    sanitised when they are printed."""
    if not isinstance(data, dict) or not isinstance(data.get("blocks"), list):
        raise ValueError("That page could not be read.")
    out, seen = [], set()
    for raw in data["blocks"][:200]:
        item = clean_block(raw, "", seen)
        if item:
            out.append(item)
    meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    return {"meta": {k: meta[k] for k in ("title", "description", "og_image", "noindex") if k in meta}, "blocks": out}


def bind_target(ref):
    """(record, column name, form field) for "news.4.title", or None when that
    field may not be edited from the page."""
    parts = str(ref).split(".")
    if len(parts) != 3 or not parts[1].isdigit():
        return None
    kind, item_id, name = parts
    if kind == "site":
        column = SiteSetting.__table__.columns.get(name)
        return (SiteSetting.get(), name, None) if column is not None and name not in ("id", "updated_at") else None
    content_type = all_types().get(kind)
    field = next((f for f in content_type.fields if f.name == name), None) if content_type else None
    if not field or field.type not in EDITABLE_KINDS or name == content_type.slug_field:
        return None
    record = content_type.get(int(item_id))
    return (record, name, field) if record else None


def check_document(key, data, doc):
    """Validate and authorise one incoming document. Returns the clean data."""
    if not isinstance(data, dict):
        raise ValueError("Unreadable data.")
    before = payload(key, doc)["data"]
    if key in ("theme", "globals", "strings"):
        if not current_user.can_manage_settings:
            raise PermissionError("Your role cannot change %s." % SHARED[key].lower())
        if key == "theme":
            return {k: v for k, v in data.items() if k in theme.DEFAULTS}
        if key == "strings":
            return {k: str(v)[:4000] for k, v in data.items() if k in blocks.STRING_DEFAULTS}
        return {k: {"props": v.get("props") or {}, "styles": v.get("styles") or {}}
                for k, v in data.items() if k in blocks.GLOBAL_BLOCKS and isinstance(v, dict)}
    if key == "binds":
        out = {}
        for ref, value in data.items():
            if bind_target(ref) is None:
                continue
            if ref.startswith("site.") and not current_user.can_manage_settings and before.get(ref) != value:
                raise PermissionError("Your role cannot change site settings.")
            out[ref] = str(value if value is not None else "")[:200_000]
        return out
    data = clean_page(data)
    if not current_user.can_manage_settings and custom_code(data) != custom_code(before):
        raise PermissionError("Your role cannot add or change custom HTML.")
    return data


def documents(keys):
    found = {d.key: d for d in SiteDocument.query.filter(SiteDocument.key.in_(keys)).all()} if keys else {}
    return found


# --------------------------------------------------------------------------
# Screens and data
# --------------------------------------------------------------------------

def record_choices(limit=80):
    """Every record that has a page of its own, for previewing templates and
    for the link picker."""
    out = {}
    for key, content_type in all_types().items():
        if not modules.type_on(key) or (not content_type.public_endpoint and key != "products"):
            continue
        if content_type.custom:
            # Drafts too, so its page can be designed before anything is live.
            found = content_type.query().order_by((Entry.status != Status.PUBLISHED), Entry.id.desc()).limit(limit)
            out[key] = [{"id": r.id, "slug": r.slug, "name": r.title + ("" if r.status == Status.PUBLISHED else " (not published)"),
                         "url": content_type.url(r)} for r in found]
            continue
        endpoint = content_type.public_endpoint or "public.product_detail"
        query = content_type.model.query
        query = query.filter_by(status=Status.PUBLISHED) if content_type.publishable else query.filter_by(is_active=True)
        out[key] = [{"id": r.id, "slug": r.slug, "name": content_type.display_name(r), "url": url_for(endpoint, slug=r.slug)}
                    for r in query.order_by(content_type.model.id.desc()).limit(limit).all()]
    return out


def page_list():
    records = record_choices()
    out = []
    for key, (name, group, address) in pages.PAGES.items():
        if not modules.page_on(key):
            continue
        item = {"key": key, "name": name, "group": group}
        if group == "Templates":
            item["type"] = address
            item["records"] = records.get(address, [])
            item["url"] = item["records"][0]["url"] if item["records"] else ""
        else:
            item["url"] = address
        out.append(item)
    for content_type in custom_types():
        if content_type.custom.has_pages:
            found = records.get(content_type.key, [])
            out.append({"key": content_type.key, "name": content_type.plural, "group": "Pages", "url": "/" + content_type.custom.address})
            out.append({"key": content_type.key + "_detail", "name": content_type.label + " page", "group": "Templates", "type": content_type.key,
                        "records": found, "url": found[0]["url"] if found else ""})
    for page in Page.query.order_by(Page.title).all():
        out.append({"key": "p%d" % page.id, "name": page.title, "group": "Your pages", "url": "/" + page.slug, "id": page.id,
                    "slug": page.slug, "live": page.status == Status.PUBLISHED})
    return out


def pending():
    return [{"key": d.key, "name": describe(d.key), "by": d.updated_by}
            for d in SiteDocument.query.filter(SiteDocument.draft.isnot(None)).order_by(SiteDocument.key).all()
            if d.key != "binds" or d.draft]


@admin_bp.route("/builder")
@editor_required
def builder():
    site = SiteSetting.get()
    boot = {
        "schema": blocks.public_schema(),
        "theme": theme.public_schema(),
        "presets": [dict(p, base={k: v for k, v in theme.DEFAULTS.items() if k.startswith(("light_", "dark_"))}) for p in theme.PRESETS],
        "pages": page_list(),
        "starters": [{"key": k, "name": v[0]} for k, v in pages.STARTERS.items()],
        "art": list(art.DRAW),
        "site": {"site.1." + c.name: getattr(site, c.name) or "" for c in SiteSetting.__table__.columns
                 if c.name not in ("id", "updated_at")},
        "can_settings": bool(current_user.can_manage_settings),
        "types": {k: {"plural": v.plural, "label": v.label, "fields": [{"key": f.name, "label": f.label, "kind": f.kind} for f in v.fields
                                                                         if f.group != "seo" and f.name != v.slug_field]}
                  for k, v in all_types().items() if modules.type_on(k)},
        "admin": url_for("admin.dashboard").rstrip("/"),
    }
    response = current_app.make_response(render_template("admin/builder.html", boot=boot))
    response.headers["Cache-Control"] = "no-store"
    return response


@admin_bp.route("/builder/token")
@editor_required
def builder_token():
    """A fresh form token: the one in the page expires after an hour, and
    signing in again replaces it."""
    response = jsonify({"token": generate_csrf()})
    response.headers["Cache-Control"] = "no-store"
    return response


@admin_bp.route("/builder/load")
@editor_required
def builder_load():
    keys = [k for k in request.args.get("keys", "").split(",") if valid_key(k)]
    found = documents(keys)
    return jsonify({"docs": {k: payload(k, found.get(k)) for k in keys}, "pending": pending()})


@admin_bp.route("/builder/pages")
@editor_required
def builder_pages():
    return jsonify(page_list())


@admin_bp.route("/builder/save", methods=["POST"])
@editor_required
def builder_save():
    if (request.content_length or 0) > MAX_BYTES:
        return refuse("That is too much to save at once.", 413)
    incoming = (request.get_json(silent=True) or {}).get("docs") or {}
    if not isinstance(incoming, dict) or not all(valid_key(k) for k in incoming):
        return refuse("Unknown document.")
    found = documents(list(incoming))
    versions = {}
    for key, item in incoming.items():
        doc = found.get(key)
        if int((item or {}).get("version") or 0) != (doc.draft_version or 0 if doc else 0):
            db.session.rollback()
            return jsonify({"ok": False, "conflict": key, "error": "%s was changed in another window%s. Reload to get the latest." % (
                describe(key), " by " + doc.updated_by if doc and doc.updated_by else "")}), 409
        try:
            data = check_document(key, item.get("data"), doc)
        except PermissionError as exc:
            db.session.rollback()
            return refuse(str(exc), 403)
        except (ValueError, TypeError, AttributeError) as exc:
            db.session.rollback()
            return refuse(str(exc) or "That could not be saved.")
        if not doc:
            doc = SiteDocument(key=key, draft_version=0)
            db.session.add(doc)
        # Undone back to what is live: nothing left to publish.
        doc.draft = None if doc.published is not None and data == doc.published else data
        doc.draft_version = (doc.draft_version or 0) + 1
        doc.updated_by = current_user.username
        versions[key] = doc.draft_version
    db.session.commit()
    return jsonify({"ok": True, "versions": versions, "pending": pending()})


def snapshot(doc, label):
    db.session.add(Revision(content_type="site_document", content_id=doc.id, data={"key": doc.key, "data": doc.published},
                            label=label, author_id=current_user.id))


def publish_binds(doc):
    """Write pending content edits into their records."""
    touched = {}
    for ref, value in (doc.draft or {}).items():
        target = bind_target(ref)
        if not target:
            continue
        if ref.startswith("site.") and not current_user.can_manage_settings:
            raise PermissionError("Publishing changes to site settings needs an administrator.")
        record, name, field = target
        if field and field.required and not value.strip():
            raise ValueError("%s cannot be empty." % field.label)
        column = record.__table__.columns.get(name)  # none for a field of a type made in the dashboard
        length = getattr(column.type, "length", None) if column is not None else None
        if length and len(value) > length:
            raise ValueError("“%s…” is too long for that field: at most %d characters." % (value[:40], length))
        kind = ref.split(".")[0]
        if (kind, record.id) not in touched:
            if kind != "site":
                services.record_revision(kind, record, label="Before the visual editor")
            touched[(kind, record.id)] = record
        setattr(record, name, value)
        if name in ("title", "body", "abstract") and hasattr(record, "tts_audio"):
            record.tts_audio = None  # the recording no longer matches the text
    for (kind, item_id), record in touched.items():
        if kind != "site":
            services.record_revision(kind, record, label="Edited in the visual editor")
        services.log("updated", kind, item_id, "Visual editor")
    # Nothing is kept: once published, the records themselves are the truth.
    doc.draft = None


@admin_bp.route("/builder/publish", methods=["POST"])
@editor_required
def builder_publish():
    wanted = (request.get_json(silent=True) or {}).get("keys")
    query = SiteDocument.query.filter(SiteDocument.draft.isnot(None))
    if wanted:
        query = query.filter(SiteDocument.key.in_(wanted))
    names = []
    try:
        for doc in query.all():
            if doc.key in ("theme", "globals", "strings") and not current_user.can_manage_settings:
                if wanted:
                    raise PermissionError("Your role cannot publish %s." % SHARED[doc.key].lower())
                continue
            if doc.key.startswith("page:") and not current_user.can_manage_settings \
                    and custom_code(doc.draft) != custom_code(doc.published):
                raise PermissionError("This page has new custom HTML, which needs an administrator to publish.")
            names.append(describe(doc.key))
            if doc.key == "binds":
                publish_binds(doc)
            else:
                doc.published = store.clone(doc.draft)
                doc.draft = None
                snapshot(doc, "Published")
                match = re.fullmatch(r"page:p(\d+)", doc.key)
                page = db.session.get(Page, int(match.group(1))) if match else None
                if page and page.status != Status.PUBLISHED:
                    services.apply_transition(page, Status.PUBLISHED)
            doc.draft_version = (doc.draft_version or 0) + 1
        services.log("published", "site", None, ", ".join(names)[:300])
        db.session.commit()
    except (ValueError, PermissionError) as exc:
        db.session.rollback()
        return refuse(str(exc))
    return jsonify({"ok": True, "names": names, "pending": pending()})


@admin_bp.route("/builder/discard", methods=["POST"])
@editor_required
def builder_discard():
    keys = (request.get_json(silent=True) or {}).get("keys") or []
    for key, doc in documents([k for k in keys if valid_key(k)]).items():
        if key in ("theme", "globals", "strings") and not current_user.can_manage_settings:
            db.session.rollback()
            return refuse("Your role cannot change %s." % SHARED[key].lower(), 403)
        doc.draft = None
        doc.draft_version = (doc.draft_version or 0) + 1
    db.session.commit()
    return jsonify({"ok": True, "pending": pending()})


@admin_bp.route("/builder/reset", methods=["POST"])
@editor_required
def builder_reset():
    """Put a page, the design or the menus back to how they came, as a draft.
    A single record's own layout goes back to following the shared one."""
    key = (request.get_json(silent=True) or {}).get("key")
    if not valid_key(key) or key == "binds":
        return refuse("Unknown document.")
    if key in SHARED and not current_user.can_manage_settings:
        return refuse("Your role cannot change %s." % SHARED[key].lower(), 403)
    doc = SiteDocument.query.filter_by(key=key).first()
    if doc and key.count(":") == 2:
        snapshot(doc, "Before removing its own layout")
        db.session.delete(doc)
    elif doc:
        doc.draft = {} if key in SHARED else pages.default_page(key[5:])
        doc.draft_version = (doc.draft_version or 0) + 1
    db.session.commit()
    return jsonify({"ok": True, "pending": pending()})


# --------------------------------------------------------------------------
# Sections kept for reuse
# --------------------------------------------------------------------------

def saved_list():
    rows = SiteDocument.query.filter(SiteDocument.key.like("saved:%")).all()
    out = [{"id": d.key[6:], "name": d.published["name"], "block": d.published["block"]} for d in rows if d.published]
    return sorted(out, key=lambda r: r["name"].lower())


@admin_bp.route("/builder/saved", methods=["GET", "POST"])
@editor_required
def builder_saved():
    if request.method == "POST":
        if (request.content_length or 0) > MAX_BYTES:
            return refuse("That is too much to save at once.", 413)
        body = request.get_json(silent=True) or {}
        name = str(body.get("name") or "").strip()[:80]
        if not name:
            return refuse("Give it a name.")
        try:
            block = clean_block(body.get("block"), None, set())
        except ValueError as exc:
            return refuse(str(exc))
        if not block:
            return refuse("That could not be saved.")
        # Someone with more rights could insert it later without looking.
        if not current_user.can_manage_settings and custom_code({"blocks": [block]}):
            return refuse("Your role cannot save custom HTML.", 403)
        db.session.add(SiteDocument(key="saved:" + secrets.token_hex(6), published={"name": name, "block": block},
                                    updated_by=current_user.username))
        services.log("created", "saved_section", None, name)
        db.session.commit()
    return jsonify({"ok": True, "saved": saved_list()})


@admin_bp.route("/builder/saved/<key>/delete", methods=["POST"])
@editor_required
def builder_saved_delete(key):
    doc = SiteDocument.query.filter_by(key="saved:" + key).first() or abort(404)
    services.log("deleted", "saved_section", None, doc.published["name"])
    db.session.delete(doc)
    db.session.commit()
    return jsonify({"ok": True, "saved": saved_list()})


# --------------------------------------------------------------------------
# History
# --------------------------------------------------------------------------

@admin_bp.route("/builder/history")
@editor_required
def builder_history():
    doc = SiteDocument.query.filter_by(key=request.args.get("key", "")).first()
    if not doc:
        return jsonify([])
    rows = (Revision.query.filter_by(content_type="site_document", content_id=doc.id)
            .order_by(Revision.created_at.desc(), Revision.id.desc()).limit(40).all())
    return jsonify([{"id": r.id, "label": r.label, "when": r.created_at.isoformat() + "Z",
                     "by": (r.author.full_name or r.author.username) if r.author else ""} for r in rows])


@admin_bp.route("/builder/history/default")
@editor_required
def builder_history_default():
    """The layout a page came with, for "Reset this page"."""
    key = request.args.get("key", "")
    if not valid_key(key):
        abort(404)
    return jsonify({"key": key, "data": pages.default_page(key.split(":")[1]) if key.startswith("page:") else {}})


@admin_bp.route("/builder/history/<int:revision_id>")
@editor_required
def builder_history_data(revision_id):
    revision = db.session.get(Revision, revision_id)
    if not revision or revision.content_type != "site_document":
        abort(404)
    key = revision.data.get("key")
    return jsonify({"key": key, "data": revision.data.get("data") or fallback(key)})


# --------------------------------------------------------------------------
# Live preview of design changes, without saving
# --------------------------------------------------------------------------

@admin_bp.route("/builder/css", methods=["POST"])
@editor_required
def builder_css():
    from flask import g
    from app.cms.render import element_css
    body = request.get_json(silent=True) or {}
    values = dict(theme.DEFAULTS)
    values.update({k: v for k, v in (body.get("theme") or {}).items() if k in theme.DEFAULTS and v is not None})
    out = {}
    if "theme" in body:
        g.cms_docs = {"theme": values}
        out["css"] = str(theme.css(values))
        out["fonts"] = theme.fonts_href(values, [])
        out["custom"] = str(sanitize.style_block(values.get("css")))
    if isinstance(body.get("block"), dict) and re.fullmatch(r"[a-z0-9-]{1,60}", str(body["block"].get("id"))):
        g.setdefault("cms_docs", {})["theme"] = values
        out["block"] = element_css(body["block"])
        out["block_fonts"] = theme.fonts_href(dict(theme.DEFAULTS), sorted(g.get("cms_fonts", ())))
    return jsonify(out)


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------

def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:120]


def slug_problem(slug, page_id=None, kind_id=None):
    if not slug:
        return "Give the page an address, using letters and numbers."
    taken = {str(rule).strip("/").split("/")[0] for rule in current_app.url_map.iter_rules()}
    if slug in taken:
        return "/%s is already used by the site." % slug
    clash = Page.query.filter(Page.slug == slug, Page.id != (page_id or 0)).first()
    if clash:
        return "/%s is already used by “%s”." % (slug, clash.title)
    other = ContentKind.query.filter(ContentKind.address == slug, ContentKind.id != (kind_id or 0)).first()
    return "/%s is already used by “%s”." % (slug, other.plural) if other else ""


@admin_bp.route("/builder/page", methods=["POST"])
@editor_required
def builder_page_new():
    body = request.get_json(silent=True) or {}
    title = str(body.get("title") or "").strip()[:240]
    slug = slugify(body.get("slug") or title)
    problem = "Give the page a title." if not title else slug_problem(slug)
    if problem:
        return refuse(problem)
    source = body.get("copy")
    if source and valid_key(source):
        document = store.clone(payload(source, documents([source]).get(source))["data"])
        document["meta"] = {}
    else:
        document = pages.starter(str(body.get("starter")), title)
    page = Page(title=title, slug=slug, summary="", status=Status.DRAFT)
    db.session.add(page)
    db.session.flush()
    db.session.add(SiteDocument(key="page:p%d" % page.id, draft=document, draft_version=1, updated_by=current_user.username))
    services.log("created", "pages", page.id, "Page: " + title)
    db.session.commit()
    return jsonify({"ok": True, "key": "p%d" % page.id, "url": "/" + slug, "pages": page_list()})


@admin_bp.route("/builder/page/<int:page_id>", methods=["POST"])
@editor_required
def builder_page_update(page_id):
    page = db.session.get(Page, page_id) or abort(404)
    body = request.get_json(silent=True) or {}
    if body.get("delete"):
        remove_page_documents([page.id])
        services.log("deleted", "pages", page.id, "Page: " + page.title)
        db.session.delete(page)
    else:
        if "title" in body or "slug" in body:
            title = str(body.get("title", page.title)).strip()[:240]
            slug = slugify(body.get("slug", page.slug))
            problem = "Give the page a title." if not title else slug_problem(slug, page.id)
            if problem:
                return refuse(problem)
            if slug != page.slug and page.status == Status.PUBLISHED:
                from app.models import Redirect
                old = "/" + page.slug
                if not Redirect.query.filter_by(source_path=old).first():
                    db.session.add(Redirect(source_path=old, target_path="/" + slug))
            page.title, page.slug = title, slug
        if "live" in body:
            services.apply_transition(page, Status.PUBLISHED if body["live"] else Status.DRAFT)
    db.session.commit()
    return jsonify({"ok": True, "pages": page_list()})


def remove_page_documents(ids):
    for doc in documents(["page:p%s" % i for i in ids]).values():
        db.session.delete(doc)


def forget_pending(kind, record, before):
    """A record saved in its own form wins over an older unpublished edit of
    the same fields made on the page."""
    doc = SiteDocument.query.filter_by(key="binds").first()
    if not doc or not doc.draft:
        return
    now = services.snapshot(record)
    # The fields of a type made in the dashboard are kept together in "data".
    flat = lambda values: dict(values, **{"f_" + k: v for k, v in (values.get("data") or {}).items()}) if kind.startswith("x_") else values
    before, now = flat(before), flat(now)
    stale = {"%s.%s.%s" % (kind, record.id, name) for name, value in now.items() if before.get(name) != value}
    if stale & set(doc.draft):
        doc.draft = {k: v for k, v in doc.draft.items() if k not in stale} or None
        doc.draft_version = (doc.draft_version or 0) + 1


@admin_bp.route("/builder/fonts")
@editor_required
def builder_fonts():
    """Uploaded font files, newest first."""
    rows = MediaAsset.query.order_by(MediaAsset.created_at.desc()).limit(500).all()
    return jsonify([{"url": a.url, "filename": a.original_name or a.filename} for a in rows
                    if str(a.filename).lower().rsplit(".", 1)[-1] in ("woff2", "woff", "ttf", "otf")])
