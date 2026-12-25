"""Reading any content record by field name: for lists, single fields and
{item.…} in ordinary text. Works for built-in types and for those made in the
dashboard."""

import re
from datetime import date, datetime

from flask import g

from app.cms import modules, store
from app.cms.data import live

FORMATS = {
    "": None,  # the site's own long date (Wording > Dates)
    "dmy": "{d} %B %Y", "mdy": "%B {d}, %Y", "short": "{d} %b %Y", "weekday": "%A {d} %B", "dm": "{d} %B", "month": "%B %Y",
    "day": "{d}", "mon": "%b", "year": "%Y", "time": "%H:%M", "full": "{d} %B %Y, %H:%M", "number": "%d.%m.%Y", "iso": "%Y-%m-%d",
}
CURRENT = ("entry", "article", "paper", "job", "product", "brand", "page_record")


def types():
    from app.admin.registry import all_types
    return all_types()


def type_of(record):
    from app.models import Entry
    if isinstance(record, Entry):
        return types().get(record.type_key)
    return next((t for t in types().values() if not t.custom and isinstance(record, t.model)), None)


def current(context):
    """What this part of the page is about: an item of a list, or the page's own record."""
    return context.get("listed") or about(context)


def about(context):
    return next((context[k] for k in CURRENT if context.get(k)), None)


def listable():
    """[key, name] of every type whose records can be listed."""
    return [[k, t.plural] for k, t in types().items() if modules.type_on(k)]


def rows(type_key):
    """The records of a type that visitors may see, in the type's own order."""
    cache = g.setdefault("cms_rows", {})
    if type_key not in cache:
        content_type, found = types().get(type_key), []
        if content_type and modules.type_on(type_key):
            query, model = content_type.query(), content_type.model
            if content_type.publishable:
                query = live(query, model)
            elif hasattr(model, "is_active"):
                query = query.filter(model.is_active.is_(True))
            order = content_type.order_by or "id"
            found = arrange(query.order_by(model.id.desc()).all(), order.lstrip("-"), order.startswith("-"))
        cache[type_key] = found
    return cache[type_key]


def read(record, name):
    """A field as a real value: a date, a number, a list, another record…"""
    content_type = type_of(record)
    field = content_type.field(name) if content_type else None
    if not field:
        return None
    if field.kind == "relation":
        target, item_id = types().get(field.target), getattr(record, name, None)
        found = target.get(item_id) if target and item_id else None
        return found if found is not None and (store.mode() or getattr(found, "is_live", True)) else None
    if field.kind in ("checkbox", "number", "datetime", "decimal"):
        value = getattr(record, name, None)
        return bool(value) if field.kind == "checkbox" else value
    value = store.record_value(record, name)
    if field.kind in ("date", "moment"):
        try:
            return (date if field.kind == "date" else datetime).fromisoformat(value) if value else None
        except ValueError:
            return None
    if field.kind in ("lines", "gallery"):
        return [line.strip() for line in str(value).splitlines() if line.strip()]
    return value


def show_date(value, style=""):
    from app.cms.render import day
    if not value:
        return ""
    pattern = FORMATS.get(style)
    if not pattern:
        text = day(value)
        return text + value.strftime(", %H:%M") if isinstance(value, datetime) and style == "" and (value.hour or value.minute) else text
    return value.strftime(pattern).replace("{d}", str(value.day))


def text(record, name, style="", numbers=True):
    """A field as visitors read it."""
    if name == "url":
        content_type = type_of(record)
        return content_type.url(record) if content_type else ""
    value = read(record, name)
    if value is None or value == "":
        return ""
    field = type_of(record).field(name)
    if isinstance(value, bool):
        from app.cms.render import words
        return words("yes") if value else words("no")
    if isinstance(value, (date, datetime)):
        return show_date(value, "dmy" if name == "published_at" and not style else style)
    if isinstance(value, (int, float)):
        shown = "{:,}".format(value) if isinstance(value, int) else "{:,.2f}".format(value) if round(value, 2) == value else "{:,}".format(value)
        return "%s%s%s" % (field.before, shown, field.after) if numbers else shown
    if isinstance(value, list):
        return ", ".join(value)
    if field.kind == "relation":
        return type_of(value).display_name(value)
    return str(value)


def token(record, name):
    """{item.place}: the name of the field, with or without the "f_"."""
    if name == "number":
        return str(g.get("cms_item_number", 1))
    content_type = type_of(record)
    if name in ("title", "name") and content_type and not content_type.field(name):
        name = content_type.title_field
    for option in ("f_" + name, name):
        if name == "url" or (content_type and content_type.field(option)):
            return text(record, "url" if name == "url" else option)
    return ""


# -- choosing and ordering ---------------------------------------------------

def _sortable(record, name):
    value = read(record, name)
    if name in ("sort_order", "id"):
        value = getattr(record, name, None)
    if value is None or value == "" or value == []:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float, date)):
        return value
    if isinstance(value, list):
        return " ".join(value).lower()
    return value.lower() if isinstance(value, str) else type_of(value).display_name(value).lower()


def arrange(found, name, backwards=False):
    """Sorted by a field; records without a value always come last."""
    keyed = [(_sortable(r, name), r) for r in found]
    filled = sorted((k for k in keyed if k[0] is not None), key=lambda k: k[0], reverse=backwards)
    return [r for _, r in filled] + [r for k, r in keyed if k is None]


def passes(record, name, test, wanted="", page=None):
    """One condition: is this field … ?"""
    if not name or not test or not record:
        return True
    value = read(record, name)
    filled = value not in (None, "", [], False)
    if test in ("set", "unset"):
        return filled == (test == "set")
    if test == "here":
        return page is not None and value == page
    if test in ("future", "past"):
        if not isinstance(value, date):
            return False
        now = datetime.utcnow()
        # A day still counts as to come until it is over.
        ahead = value >= (now if isinstance(value, datetime) else now.date())
        return ahead == (test == "future")
    if test in ("more", "less"):
        try:
            limit = float(re.sub(r"[^0-9.-]", "", str(wanted)))
            return isinstance(value, (int, float)) and (value > limit if test == "more" else value < limit)
        except ValueError:
            return True
    shown, wanted = [str(v).lower() for v in (value if isinstance(value, list) else [text(record, name, numbers=False)])], str(wanted).strip().lower()
    if test == "has":
        return any(wanted in v for v in shown)
    return (wanted in shown) == (test == "is")
