"""Per-request access to editable documents, with the draft overlay applied
only for a signed-in editor who asked for it."""

import copy

from flask import g, has_request_context, request
from flask_login import current_user

from app.extensions import db
from app.models import SiteDocument, SiteSetting

SHARED_KEYS = ("theme", "globals", "strings", "binds")


def mode():
    """'' for visitors, 'edit' inside the editor canvas, 'preview' for a
    clean look at the draft."""
    if not has_request_context():
        return ""
    if g.get("cms_copy"):
        # The second and later items of a list: the first is the one to edit.
        return "preview" if g.get("cms_mode") else ""
    if "cms_mode" not in g:
        wanted = request.args.get("cms", "")
        allowed = (wanted in ("edit", "preview") and current_user.is_authenticated
                   and current_user.can_publish)
        g.cms_mode = wanted if allowed else ""
    return g.cms_mode


def editing():
    return mode() == "edit"


def preload(*keys):
    """Fetch several documents in one query — the database is usually remote."""
    cache = g.setdefault("cms_docs", {})
    missing = [k for k in keys if k not in cache]
    if not missing:
        return
    for key in missing:
        cache[key] = None
    for doc in SiteDocument.query.filter(SiteDocument.key.in_(missing)).all():
        use_draft = mode() and doc.draft is not None
        cache[doc.key] = doc.draft if use_draft else doc.published


def get(key):
    """The document's data, or None when only defaults apply."""
    cache = g.setdefault("cms_docs", {})
    if key not in cache:
        preload(*(set(SHARED_KEYS) | {key}))
    return cache[key]


def get_dict(key):
    value = get(key)
    return value if isinstance(value, dict) else {}


def site():
    if "cms_site" not in g:
        g.cms_site = SiteSetting.get()
    return g.cms_site


def string(key, default):
    remember("s:" + key, default if key not in get_dict("strings") else get_dict("strings")[key],
             label=key, default=default)
    return get_dict("strings").get(key, default)


def record_ref(obj, field):
    """'news.4.title' for a managed record, 'site.1.tagline' for settings."""
    if isinstance(obj, SiteSetting):
        return "site.1." + field
    from app.admin.registry import REGISTRY
    if hasattr(obj, "type_key"):
        return "%s.%s.%s" % (obj.type_key, obj.id, field)
    for type_key, content_type in REGISTRY.items():
        if isinstance(obj, content_type.model):
            return "%s.%s.%s" % (type_key, obj.id, field)
    return ""


def record_value(obj, field):
    """A record's field, with any unpublished edit laid over it. The model
    instance itself is never touched, so a draft can't leak into a commit."""
    value = getattr(obj, field, "")
    if mode():
        ref = record_ref(obj, field)
        binds = get_dict("binds")
        if ref in binds:
            value = binds[ref]
    return "" if value is None else value


def remember(ref, value, **info):
    """Tell the editor canvas what a clickable element's raw value is, so it
    never has to scrape rendered (truncated, formatted) text back out."""
    if editing():
        info["value"] = value
        g.setdefault("cms_registry", {})[ref] = info


def registry():
    return g.get("cms_registry", {})


def clone(value):
    return copy.deepcopy(value)
