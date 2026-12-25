"""Printing editable content.

Block templates receive `b`, a view over one block's saved values:

    {{ b.el('h2', 'heading', 'title') }}          a text field
    {{ b.paras('body', 'prose') }}                paragraphs
    {{ b.action('link') }}                        a link or button
    {{ b.media('image', seed=2) }}                an image, video or drawing
    {{ b.rec('h3', article, 'title') }}           a field of a content record
    {{ b.label('news.read', 'Read more') }}       shared wording
    {% for item in b.each('items') %}             a repeating list

For visitors these print plain HTML. In the editor canvas they also carry
`data-cms` markers saying where the value lives, and register the raw value.
"""

import re

from flask import g, render_template, url_for
from markupsafe import Markup, escape

from app.cms import art, diagram, forms, records, sanitize, store
from app.cms.blocks import BLOCKS, GLOBAL_BLOCKS, SECTION_FIELDS, STRING_DEFAULTS, walk

_TOKEN = re.compile(r"\{(item\.[a-z0-9_]+|[A-Za-z_]+)\}")
_VIDEO = re.compile(r"\.(mp4|webm|mov|m4v)(\?|$)", re.I)


def _attrs(pairs):
    return Markup("".join(' %s="%s"' % (escape(k.rstrip("_").replace("_", "-")), escape(v))
                          for k, v in pairs.items() if v is not None and v is not False))


def _tag(name, attrs, inner):
    return Markup("<%s%s>%s</%s>") % (Markup(name), _attrs(attrs), inner, Markup(name))


def style_key(path):
    """items.0.title and items.4.title share one style, so a list stays even."""
    return re.sub(r"[^a-z0-9-]", "-", re.sub(r"\.\d+(?=\.|$)", "", path).lower().replace(".", "-"))


def fill_tokens(text, tokens):
    def put(match):
        name = match.group(1)
        if name.startswith("item."):
            # A detail of the record this part of the page is about.
            return records.token(g.cms_item, name[5:]) if g.get("cms_item") else match.group(0)
        return str(tokens[name]) if name in tokens else match.group(0)
    return _TOKEN.sub(put, str(text))


class CompanyCount:
    """{companies} and {Companies}: how many are live, in words. Counted only
    when a text actually uses it."""
    WORDS = "no one two three four five six seven eight nine ten eleven twelve".split()

    def __init__(self, capital=False):
        self.capital = capital

    def __str__(self):
        from app.cms.data import Data
        count = len(Data().brands)
        word = self.WORDS[count] if count < len(self.WORDS) else str(count)
        return word.capitalize() if self.capital else word


def common_tokens():
    from datetime import datetime
    site = store.site()
    return dict({"year": datetime.utcnow().year, "site": site.site_name, "address": site.contact_address,
                 "email": site.contact_email, "careers_email": site.careers_email, "press_email": site.press_email,
                 "opensource_url": site.opensource_url, "companies": CompanyCount(), "Companies": CompanyCount(True)}, **g.get("cms_tokens", {}))


def day(moment, style="long"):
    """A date in the site's own format (Wording > Dates)."""
    if not moment:
        return ""
    try:
        return moment.strftime(store.string("date." + style, STRING_DEFAULTS["date." + style]))
    except ValueError:
        return moment.strftime(STRING_DEFAULTS["date." + style])


class View:
    def __init__(self, block, spec, context, prefix="", defaults=None):
        self.block, self.spec, self.context = block, spec, context
        self.prefix, self.defaults = prefix, defaults
        self.id, self.type = block["id"], block["type"]
        self.index = 0

    # -- values ------------------------------------------------------------
    def _field(self, path):
        fields, field = self.spec["fields"], None
        for part in (self.prefix + path).split("."):
            if part.isdigit():
                continue
            field = next((f for f in fields if f["key"] == part), None)
            if field is None:
                return {}
            fields = field.get("fields", [])
        return field or {}

    def value(self, path):
        full = self.prefix + path
        head, *rest = full.split(".")
        field = next((f for f in self.spec["fields"] if f["key"] == head), {})
        props = self.block.get("props") or {}
        if self._bind(head, field):
            value = self._bound(self._bind(head, field))
        elif head in props and props[head] is not None:
            value = props[head]
        else:
            value = field.get("default")
            if callable(value):
                value = value()
        for part in rest:
            if isinstance(value, list) and part.isdigit() and int(part) < len(value):
                value = value[int(part)]
            elif isinstance(value, dict):
                value = value.get(part)
            else:
                value = None
        if value is None and rest:
            value = self._field(path).get("default")
        return value

    __call__ = value

    def _bind(self, head, field):
        """The site setting this prop mirrors, if it does."""
        own = (self.block.get("props") or {}).get(head)
        if isinstance(own, dict) and "$bind" in own:
            return str(own["$bind"])
        return field.get("bind") if own is None else None

    @staticmethod
    def _bound(ref):
        return store.record_value(store.site(), ref.split(".")[-1])

    def on(self, path):
        return bool(self.value(path))

    def each(self, path):
        items = self.value(path) or []
        out = []
        for i, _ in enumerate(items if isinstance(items, list) else []):
            view = View(self.block, self.spec, self.context, "%s%s.%d." % (self.prefix, path, i))
            view.index = i
            out.append(view)
        return out

    def kids(self):
        """The blocks inside this one, as views. Unknown and hidden ones are
        left out, except that the editor shows hidden ones faded."""
        return [View(k, BLOCKS[k["type"]], self.context) for k in self.block.get("blocks") or []
                if isinstance(k, dict) and k.get("id") and k.get("type") in BLOCKS and (store.editing() or not k.get("hidden"))]

    # -- content records shown by lists and field items ----------------------
    def records(self):
        """What a list shows here, and where its next and previous pages are."""
        from flask import request
        found, page = records.rows(self.value("source")), records.about(self.context)
        if self.value("scope") == "others":
            found = [r for r in found if r is not records.current(self.context) and r is not page]
        found = [r for r in found if records.passes(r, self.value("if_field"), self.value("if_test"), fill_tokens(self.value("if_value") or "", {}), page)]
        if self.value("sort"):
            found = records.arrange(found, self.value("sort"), self.on("back"))
        size, at = int(sanitize.number(self.value("count"), 6, 1, 100)), 1
        if self.on("paging"):
            last = max(1, -(-len(found) // size))
            at = min(max(1, request.args.get("page", 1, type=int)), last)
        else:
            last = 1
        start = (at - 1) * size
        link = lambda number: request.path + ("?page=%d" % number if number > 1 else "")
        return {"rows": found[start:start + size], "start": start, "newer": link(at - 1) if at > 1 else "", "older": link(at + 1) if at < last else ""}

    def each_record(self, record, index=0, start=0):
        """The contents of a list, printed for one record. In the editor only
        the first can be edited; the others are copies that follow it."""
        before = {k: g.get(k) for k in ("cms_item", "cms_item_number", "cms_copy")}
        g.cms_item, g.cms_item_number, g.cms_copy = record, start + index + 1, bool(before["cms_copy"] or index)
        try:
            context = dict(self.context, listed=record)
            return Markup("").join(View(k.block, k.spec, context).show() for k in self.kids())
        finally:
            for key, value in before.items():
                setattr(g, key, value)

    def field(self):
        """One field of the record this part of the page is about."""
        record, name = records.current(self.context), str(self.value("field") or "")
        content_type = records.type_of(record) if record else None
        if name == "title" and content_type and not content_type.field(name):
            name = content_type.title_field
        field = content_type.field(name) if content_type else None
        if not field:
            return Markup('<span class="cms-empty">%s</span>') % ("Choose which field to show." if record else "This shows a detail of an entry. Put it in a list of content, or on an entry's own page.") if store.editing() else Markup("")
        address = content_type.url(record) if self.on("link") else ""
        wrap = lambda inner: Markup('<a class="fl-link" href="%s">%s</a>') % (address, inner) if address and inner else inner
        look = {"label": "eyebrow", "large": "prose prose--large", "small": "prose small", "": "prose"}.get(self.value("look"), self.value("look"))
        tag = self.value("level") if self.value("look") in ("display", "title", "heading", "subhead") and self.value("level") in ("p", "h1", "h2", "h3") else "p"
        before, after = fill_tokens(self.value("before") or "", common_tokens()), fill_tokens(self.value("after") or "", common_tokens())
        if field.kind == "image":
            return wrap(Markup('<div class="figure fl-figure">%s</div>') % self.rec_media(record, name, auto=False, key="field")) if store.editing() or store.record_value(record, name) else Markup("")
        if field.kind == "richtext":
            return self.rec_markdown(record, name, key="field")
        if field.kind == "gallery":
            pictures = [media(src, {}, self._class("", "field"), None) for src in records.read(record, name)]
            return Markup('<div%s>%s</div>') % (self.zone(record, name, "fl-gallery", kind="gallery"), Markup("").join(pictures)) if pictures or store.editing() else Markup("")
        if field.kind == "lines":
            points = Markup("").join(Markup("<li>%s</li>") % line for line in records.read(record, name))
            return Markup('<ul%s>%s</ul>') % (self.zone(record, name, "fl-list " + (self._class("", "field") or ""), key="field"), points) if points or store.editing() else Markup("")
        trim = int(sanitize.number(self.value("trim"), 0, 0, 600))
        if field.kind == "textarea" and not trim and not address and not before and not after:
            return self.rec_paras(record, name, look, key="field")
        if field.kind in ("text", "textarea", "select") and not address:
            return self.rec(tag, record, name, look, key="field", trunc=trim, before=before, after=after)
        shown = records.text(record, name, self.value("dates"))
        if trim and len(shown) > trim:
            shown = shown[:trim].rsplit(" ", 1)[0].rstrip(".,;:- ") + "…"
        if not shown and not store.editing():
            return Markup("")
        attrs = {"class": self._class(look, "field")}
        inner = Markup("%s%s%s") % (before, shown, after)
        if field.kind in ("text", "textarea", "select"):
            ref = store.record_ref(record, name)
            store.remember("r:" + ref, store.record_value(record, name), label=field.label, kind="text")
            attrs.update(self._mark("r:" + ref, "field", "text", inline=0, ph=field.label))
        else:
            # Typed text could not be turned back into a date or a number.
            attrs.update(self._mark("p:field", "field", "open", inline=0, ph=field.label))
            if field.kind in ("email", "url") and not address and shown:
                href = sanitize.url("mailto:" + shown if field.kind == "email" else shown)
                shown = re.sub(r"^https?://(www\.)?|/$", "", shown)
                inner = Markup('%s<a class="link" href="%s">%s</a>%s') % (before, href, shown, after) if href else inner
            elif field.kind == "relation" and not address:
                other = records.read(record, name)
                href = records.type_of(other).url(other) if other else ""
                inner = Markup('%s<a class="link" href="%s">%s</a>%s') % (before, href, shown, after) if href else inner
        return _tag(tag, attrs, wrap(inner))

    def details(self):
        """Name and value of the record's fields, for a table."""
        record = records.current(self.context)
        content_type = records.type_of(record) if record else None
        if not content_type:
            return []
        chosen = [(i.value("field"), i.value("label")) for i in self.each("items")]
        short = ("text", "number", "checkbox", "select", "date", "moment", "relation", "url", "email")
        chosen = chosen or [(f.name, "") for f in content_type.fields_in("content") if f.kind in short and f.name not in (content_type.title_field, content_type.slug_field)]
        out = []
        for name, own in chosen:
            field, shown = content_type.field(name), records.text(record, name, self.value("dates"))
            if not field or not shown:
                continue
            href = sanitize.url(shown if field.kind == "url" else "mailto:" + shown) if field.kind in ("url", "email") else ""
            if field.kind == "relation":
                other = records.read(record, name)
                href = records.type_of(other).url(other)
            out.append((own or field.label, Markup('<a class="link" href="%s">%s</a>') % (href, re.sub(r"^https?://(www\.)?|/$", "", shown)) if href else shown))
        return out

    def part(self, key, path, cls=""):
        """Attributes for a part that can be styled but not typed over."""
        return _attrs(dict({"class": self._class(cls, key)}, **self._mark("p:" + path, key, "open", inline=0)))

    def url(self, path):
        """An address someone typed, made safe, with {item.url} and the like filled in."""
        return sanitize.url(fill_tokens(self.value(path) or "", common_tokens()))

    def show(self, first=False):
        """This block printed as part of a free layout."""
        return render_item(self, first)

    # -- markers -----------------------------------------------------------
    def _mark(self, ref, key, kind, **extra):
        if not store.editing():
            return {}
        out = {"data-cms": ref, "data-key": key, "data-kind": kind}
        out.update({"data-" + k: v for k, v in extra.items()})
        return out

    def _prop_ref(self, path):
        """A prop that mirrors a site setting is edited at its source."""
        full = self.prefix + path
        field = self._field(path)
        bind = self._bind(full.split(".")[0], field) if "." not in full else None
        if bind:
            ref = "r:" + bind
            store.remember(ref, self.value(path), label=field.get("label", full), kind=field.get("kind"))
            return ref
        return "p:" + full

    def _class(self, cls, key):
        styled = key in (self.block.get("styles") or {}) or store.editing() or g.get("cms_copy")
        return " ".join(filter(None, [cls, "k-" + key if styled else ""])) or None

    # -- text --------------------------------------------------------------
    def el(self, tag, path, cls="", key=None, tokens=None, **attrs):
        raw = self.value(path)
        if raw in (None, "") and not store.editing():
            return Markup("")
        text = fill_tokens(raw or "", dict(common_tokens(), **(tokens or {}))) if "{" in str(raw or "") else str(raw or "")
        key = key or style_key(self.prefix + path)
        attrs = dict(attrs, class_=self._class(cls, key))
        attrs.update(self._mark(self._prop_ref(path), key, "text", inline=1 if text == str(raw or "") else 0,
                                ph=self._field(path).get("label", path)))
        return _tag(tag, attrs, sanitize.inline_html(text))

    def paras(self, path, cls="prose", key=None, **attrs):
        raw = str(self.value(path) or "")
        if not raw.strip() and not store.editing():
            return Markup("")
        key = key or style_key(self.prefix + path)
        attrs = dict(attrs, class_=self._class(cls, key))
        text = fill_tokens(raw, common_tokens()) if "{" in raw else raw
        attrs.update(self._mark(self._prop_ref(path), key, "paras", inline=1 if text == raw else 0, ph=self._field(path).get("label", path)))
        body = Markup("").join(Markup("<p>%s</p>") % sanitize.inline_html(p.strip()) for p in text.split("\n") if p.strip())
        return _tag("div", attrs, body)

    def markdown(self, path, cls="article-body", key=None, tokens=None):
        from app.public.filters import render_body
        raw = str(self.value(path) or "")
        if not raw.strip() and not store.editing():
            return Markup("")
        key = key or style_key(self.prefix + path)
        attrs = dict(class_=self._class(cls, key))
        attrs.update(self._mark(self._prop_ref(path), key, "markdown", inline=0, ph=self._field(path).get("label", path)))
        return _tag("div", attrs, render_body(fill_tokens(raw, dict(common_tokens(), **(tokens or {})))))

    def label(self, name, default=None, tag="span", cls="", tokens=None, **attrs):
        return label(name, default, tag=tag, cls=cls, tokens=tokens, **attrs)

    # -- records -----------------------------------------------------------
    def rec(self, tag, obj, field, cls="", key=None, trunc=None, before="", after="", **attrs):
        """One field of a content record, editable where it is shown."""
        return self._record(tag, obj, field, cls, key, trunc, before, after, "text", attrs)

    def rec_paras(self, obj, field, cls="prose", key=None, **attrs):
        return self._record("div", obj, field, cls, key, None, "", "", "paras", attrs)

    def rec_markdown(self, obj, field, cls="article-body", key=None, **attrs):
        return self._record("div", obj, field, cls, key, None, "", "", "markdown", attrs)

    def _record(self, tag, obj, field, cls, key, trunc, before, after, kind, attrs):
        raw = store.record_value(obj, field)
        text = str(raw or "")
        if not text.strip() and not store.editing():
            return Markup("")
        shown = text
        if trunc and len(text) > trunc:
            shown = text[:trunc].rsplit(" ", 1)[0].rstrip(".,;:- ") + "…"
        ref = store.record_ref(obj, field)
        key = key or style_key("%s-%s" % (ref.split(".")[0], field))
        attrs = dict(attrs, class_=self._class(cls, key))
        if kind == "paras":
            inner = Markup("").join(Markup("<p>%s</p>") % p.strip() for p in text.split("\n") if p.strip())
        elif kind == "markdown":
            from app.public.filters import render_body
            inner = render_body(text)
        else:
            inner = Markup("%s%s%s") % (before, shown, after)
        if ref:
            name = "%s %s" % (type(obj).__name__, field.replace("_", " "))
            store.remember("r:" + ref, raw, label=name, kind=kind)
            exact = kind == "paras" or (kind == "text" and shown == text and not before and not after)
            attrs.update(self._mark("r:" + ref, key, kind, inline=1 if exact else 0, ph=name))
        return _tag(tag, attrs, inner)

    def zone(self, obj, field, cls="", key=None, kind="lines"):
        """Attributes marking a container as "click to edit this field"."""
        if not store.editing():
            return _attrs({"class": cls or None})
        ref = store.record_ref(obj, field)
        store.remember("r:" + ref, store.record_value(obj, field), kind=kind,
                       label="%s %s" % (type(obj).__name__, field.replace("_", " ")))
        out = {"class": cls or None}
        out.update(self._mark("r:" + ref, key or style_key(field), kind, inline=0))
        return _attrs(out)

    def item_mark(self, path, index=None):
        """Marks something whose text can't hold markup (a menu button, a
        form field) so clicking it opens the right control."""
        ref = "p:" + self.prefix + path if index is None else "p:%s.%s" % (path, index)
        return _attrs(self._mark(ref, "", "open", inline=0))

    def input_mark(self, path):
        return self.item_mark(path)

    def manage(self, type_key, item_id=None, cls=""):
        """Marks a list that comes from managed content, so the editor can
        offer "Manage companies" instead of a text box."""
        out = {"class": cls or None}
        if store.editing():
            out["data-manage"] = "%s.%s" % (type_key, item_id) if item_id else type_key
        return _attrs(out)

    # -- links and media ---------------------------------------------------
    def action(self, path, cls="link", arrow="→", key=None):
        link = self.value(path)
        link = link if isinstance(link, dict) else {}
        text, href = link.get("label") or "", sanitize.url(fill_tokens(link.get("url") or "", common_tokens()))
        if not text and not store.editing():
            return Markup("")
        key = key or style_key(self.prefix + path)
        new = bool(link.get("new"))
        if link.get("look") and cls.startswith("btn"):
            cls = {"solid": "btn btn--solid", "quiet": "btn btn--quiet", "text": "link"}.get(link["look"], cls)
        attrs = {"class": self._class(cls, key), "href": href or "#", "target": "_blank" if new else None,
                 "rel": "noopener" if new else None}
        attrs.update(self._mark("p:%s%s" % (self.prefix, path), key, "link", inline=0, ph=self._field(path).get("label", path)))
        arrow = "↗" if new and arrow else arrow
        show_arrow = arrow and not cls.startswith("btn")
        inner = Markup("<span>%s</span>%s") % (
            sanitize.inline_html(fill_tokens(text, common_tokens())),
            Markup(' <span class="arw" aria-hidden="true">%s</span>') % arrow if show_arrow else "")
        return _tag("a", attrs, inner)

    def media(self, path, cls="", seed=1, alt="", auto=True, key=None, eager=False):
        value = self.value(path) or ""
        key = key or style_key(self.prefix + path)
        marks = self._mark(self._prop_ref(path), key, "image", ph=self._field(path).get("label", path))
        return media(value, marks, self._class(cls, key), seed if auto else None, alt, eager)

    def rec_media(self, obj, field, cls="", seed=None, alt="", auto=True, key=None, eager=False):
        value = store.record_value(obj, field)
        ref = store.record_ref(obj, field)
        key = key or style_key(field)
        store.remember("r:" + ref, value, kind="image", label="%s %s" % (type(obj).__name__, field.replace("_", " ")))
        marks = self._mark("r:" + ref, key, "image", ph=field)
        fallback = seed if seed is not None else (obj.id or 1)
        return media(value, marks, self._class(cls, key), fallback if auto else None, alt, eager)

    def icon(self, path):
        name = re.sub(r"[^a-z0-9 -]", "", str(self.value(path) or "").lower())
        if not name and not store.editing():
            return Markup("")
        key = style_key(self.prefix + path)
        attrs = {"class": self._class("block-icon", key)}
        attrs.update(self._mark("p:%s%s" % (self.prefix, path), key, "icon"))
        return _tag("span", attrs, Markup('<i class="%s" aria-hidden="true"></i>') % (name or "fa-solid fa-plus"))

    def diagram(self, path, auto=None):
        data = self.value(path) or auto
        attrs = {"class": "diagram-wrap"}
        if store.editing():
            store.remember("d:%s.%s" % (self.id, path), diagram.clean(data), kind="diagram", label="Diagram")
            attrs.update(self._mark("p:" + path, "diagram", "diagram", inline=0))
        return _tag("div", attrs, diagram.svg(data, self.value("diagram_label") or "Diagram"))

    def chart(self, path):
        attrs = {"class": "chart-wrap"}
        attrs.update(self._mark("p:" + path, "chart", "list", inline=0))
        return _tag("div", attrs, diagram.chart(self.value("chart_type"), self.value(path), self.value("suffix"),
                                                self.value("max")))


def media(value, marks, cls, seed, alt="", eager=False):
    value = str(value or "").strip()
    if not value and seed is not None:
        value = seed if art.is_art(seed) else art.auto(seed)
    if not value:
        return _tag("span", dict(marks, **{"class": "media-empty"}), "Add an image") if marks else Markup("")
    if art.is_art(value):
        return _tag("div", dict(marks, **{"class": " ".join(filter(None, ["art-frame", cls]))}), art.from_value(value))
    src = sanitize.url(value)
    attrs = dict(marks, **{"class": cls or None, "src": src})
    if _VIDEO.search(src):
        return Markup("<video%s autoplay muted loop playsinline></video>") % _attrs(attrs)
    return Markup('<img%s alt="%s"%s>') % (_attrs(attrs), alt, Markup("") if eager else Markup(' loading="lazy"'))


def label(name, default=None, tag="span", cls="", tokens=None, **attrs):
    """Shared wording: the same phrase wherever it is used."""
    default = STRING_DEFAULTS.get(name, "") if default is None else default
    raw = store.string(name, default)
    text = fill_tokens(raw, dict(common_tokens(), **(tokens or {})))
    attrs = dict(attrs, class_=cls or None)
    if store.editing():
        attrs.update({"data-cms": "s:" + name, "data-key": "", "data-kind": "string",
                      "data-inline": 1 if text == raw else 0, "data-ph": name})
    elif tag == "span" and not any(v is not None for v in attrs.values()):
        return sanitize.inline_html(text)
    return _tag(tag, attrs, sanitize.inline_html(text))


def words(name, default=None, **tokens):
    """Shared wording as bare text, for attributes, placeholders and flashes."""
    default = STRING_DEFAULTS.get(name, "") if default is None else default
    return re.sub(r"<[^>]+>", "", fill_tokens(store.string(name, default), dict(common_tokens(), **tokens)))


# --------------------------------------------------------------------------
# Sections
# --------------------------------------------------------------------------

STYLE_PROPS = {
    "font": lambda v: "font-family:%s" % _font(v), "size": lambda v: _px("font-size", v, 6, 400),
    "weight": lambda v: _raw("font-weight", v, 100, 900), "ls": lambda v: _px("letter-spacing", v, -0.3, 2, "em"),
    "lh": lambda v: _raw("line-height", v, 0.5, 4), "color": lambda v: _css("color", v),
    "opacity": lambda v: _raw("opacity", v, 0, 1),
    "mt": lambda v: _px("margin-top", v, -400, 800), "mb": lambda v: _px("margin-bottom", v, -400, 800),
    "mw": lambda v: _px("max-width", v, 40, 2400), "w": lambda v: _px("width", v, 5, 100, "%"),
    "mh": lambda v: _px("min-height", v, 0, 2000),
    "place": lambda v: {"left": "margin-left:0!important;margin-right:auto", "center": "margin-left:auto!important;margin-right:auto",
                        "right": "margin-left:auto!important;margin-right:0"}.get(v if isinstance(v, str) else "", ""),
    "radius": lambda v: _px("border-radius", v, 0, 999),
    # One side after all of them, so that the side wins.
    "pad": lambda v: _px("padding", v, 0, 300), "pt": lambda v: _px("padding-top", v, 0, 600), "pr": lambda v: _px("padding-right", v, 0, 600),
    "pb": lambda v: _px("padding-bottom", v, 0, 600), "pl": lambda v: _px("padding-left", v, 0, 600),
    "align": lambda v: _enum("text-align", v, ("left", "center", "right")),
    "case": lambda v: _enum("text-transform", v, ("none", "uppercase", "lowercase", "capitalize")),
    "italic": lambda v: "font-style:italic" if v else "font-style:normal",
    "underline": lambda v: "text-decoration:underline" if v else "text-decoration:none",
    "fit": lambda v: _enum("object-fit", v, ("cover", "contain", "fill")),
    "ratio": lambda v: _enum("aspect-ratio", v, ("auto", "1/1", "4/3", "3/2", "16/10", "16/9", "21/9", "3/4", "9/16")),
    # Not "transform": the fade-in on scrolling uses that one.
    "rot": lambda v: _px("rotate", v, -360, 360, "deg"), "sc": lambda v: _px("scale", v, 10, 300, "%"),
    "lift": lambda v: "translate:0 %spx" % sanitize.number(v, 0, -400, 400),
    "z": lambda v: "position:relative!important;%s" % _raw("z-index", v, 0, 50),
    "hide": lambda v: "display:none" if v else "",
}


def _background(v):
    first, second = sanitize.css_value(v.get("bg")), sanitize.css_value(v.get("bg2"))
    if first and second:
        return "background:linear-gradient(%sdeg,%s,%s)" % (sanitize.number(v.get("bga"), 180, 0, 360), first, second)
    return "background:%s" % (first or second) if first or second else ""


def _border(v):
    width, side = sanitize.number(v.get("bw"), None, 0, 60), v.get("bside")
    if width is None:
        return ""
    line = v.get("bs") if v.get("bs") in ("dashed", "dotted", "double") else "solid"
    widths = "%spx" % width if side not in SIDES else " ".join("%spx" % (width if name == side else 0) for name in SIDES)
    return "border-style:%s!important;border-color:%s!important;border-width:%s" % (line, sanitize.css_value(v.get("bc")) or "var(--line)", widths)


def _shadow(v):
    kind = str(v.get("sh"))
    if kind == "none":
        return "box-shadow:none"
    if kind not in SHADOWS and kind != "own":
        return ""
    across, down, blur, spread = SHADOWS.get(kind) or [sanitize.number(v.get(k), d, low, 200) for k, d, low in (("shx", 0, -200), ("shy", 8, -200), ("shb", 24, 0), ("shs", 0, -200))]
    return "box-shadow:%spx %spx %spx %spx %s" % (across, down, blur, spread, sanitize.css_value(v.get("shc")) or "rgba(0,0,0,.18)")


SIDES = ("top", "right", "bottom", "left")
SHADOWS = {"small": (0, 1, 4, 0), "medium": (0, 6, 20, 0), "large": (0, 18, 50, 0)}
# Settings that only make sense together. On a tablet, say, changing just the
# width of a border keeps the colour it has everywhere.
STYLE_SETS = ((("bg", "bg2", "bga"), _background), (("bw", "bs", "bc", "bside"), _border), (("sh", "shx", "shy", "shb", "shs", "shc"), _shadow))
# What a setting's name starts with, and when it counts. Later ones win.
STYLE_WHEN = (("", "%s"), ("t_", "@media (max-width:1024px){%s}"), ("m_", "@media (max-width:640px){%s}"), ("h_", "@media (hover:hover){%s}"))
SMOOTH = "transition:%s" % ",".join(p + " .2s ease" for p in ("color", "background-color", "border-color", "box-shadow", "opacity", "scale", "translate", "rotate")) + ",transform .6s ease"


def _font(value):
    from app.cms.theme import clean_font, font_stack
    g.setdefault("cms_fonts", set()).add(clean_font(value))
    return font_stack(value)


def _raw(prop, value, low, high):
    value = sanitize.number(value, None, low, high)
    return "" if value is None else "%s:%s" % (prop, value)


def _px(prop, value, low, high, unit="px"):
    value = sanitize.number(value, None, low, high)
    return "" if value is None else "%s:%s%s" % (prop, value, unit)


def _css(prop, value):
    value = sanitize.css_value(value)
    return "%s:%s" % (prop, value) if value else ""


def _enum(prop, value, allowed):
    return "%s:%s" % (prop, value) if value in allowed else ""


def element_css(block):
    """Per-element design overrides, scoped to one section. The key "box" is
    the block itself; anything else is a part inside it."""
    out = []
    scope = '[data-g="%s"]' % block["id"][2:] if block["id"].startswith("g-") else '[data-b="%s"]' % block["id"]
    spec = BLOCKS.get(block.get("type")) or {}
    if spec.get("inner") or spec.get("nest"):
        # In a list, everything after the first is a copy (data-c).
        scope = ':is(%s,[data-c="%s"])' % (scope, block["id"])
    for key, style in (block.get("styles") or {}).items():
        if not re.fullmatch(r"[a-z0-9-]+", key) or not isinstance(style, dict):
            continue
        target = scope if key == "box" else "%s .k-%s" % (scope, key)
        parts = {device: {} for device, _ in STYLE_WHEN}
        for name, value in style.items():
            device = name[:2] if name[:2] in parts else ""
            if value not in (None, ""):
                parts[device][name[len(device):]] = value
        for device, wrap in STYLE_WHEN:
            own = parts[device]
            if device == "t_" and own.pop("hide", None):
                # Hidden on tablets does not mean hidden on phones.
                out.append("@media (min-width:641px) and (max-width:1024px){%s{display:none!important;}}" % target)
            around = dict(parts[""], **(parts["t_"] if device == "m_" else {}))
            rules = [make(own[name]) for name, make in STYLE_PROPS.items() if name in own]
            rules += [make(dict(around, **own)) for names, make in STYLE_SETS if any(n in own for n in names)]
            rules = "".join(r + "!important;" for r in rules if r)
            if not rules:
                continue
            size = sanitize.number(own.get("size"), 16)
            if device in ("", "t_") and size > 40 and not parts["m_"].get("size"):
                # A large desktop size still has to fit a phone.
                rules = rules.replace("font-size:%spx" % size, "font-size:clamp(%spx, %svw, %spx)" % (
                    round(max(30, size * 0.46)), round(size / 12, 2), size))
            if device == "h_":
                out.append("%s{%s}" % (target, SMOOTH))
                out.append(wrap % ("%s:hover{%s}" % (target, rules)) + "%s:focus-visible{%s}" % (target, rules))
            else:
                out.append(wrap % ("%s{%s}" % (target, rules)))
    return "".join(out)


def section_values(block, spec):
    out = {f["key"]: f["default"] for f in SECTION_FIELDS}
    out.update(spec.get("section") or {})
    out.update({k: v for k, v in (block.get("section") or {}).items() if v is not None})
    return out


def block_body(view):
    spec = view.spec
    if spec.get("needs") and not view.context.get(spec["needs"]):
        return ""
    return render_template("blocks/%s.html" % spec.get("template", view.type), b=view, sec=section_values(view.block, spec),
                           **view.context).strip()


def render_item(view, first=False):
    """One block inside a free layout: no section around it, just a box."""
    context = view.context
    off = not records.passes(records.current(context), view.value("if_field"), view.value("if_test"), fill_tokens(view.value("if_value") or "", {}),
                             records.about(context)) if view.type == "group" else False
    if off and not store.editing():
        return Markup("")
    body = block_body(view)
    if not body:
        if not store.editing():
            return Markup("")
        body = '<div class="cms-empty">%s has nothing to show here yet.</div>' % escape(view.spec["label"])
    return Markup(render_template("blocks/_item.html", block=view.block, spec=view.spec, b=view, body=Markup(body), first=first, off=off))


def render_block(block, context):
    spec = BLOCKS.get(block.get("type")) or GLOBAL_BLOCKS.get(block.get("type"))
    if not spec or (block.get("hidden") and not store.editing()):
        return Markup("")
    view = View(block, spec, context)
    body = block_body(view)
    if not body:
        if not store.editing():
            return Markup("")
        body = '<div class="shell cms-empty">%s has nothing to show here yet.</div>' % escape(spec["label"])
    if spec.get("bare"):
        return Markup(body)
    return Markup(render_template("blocks/_section.html", block=block, spec=spec, s=section_values(block, spec),
                                  body=Markup(body), css=Markup("".join(element_css(b) for b in walk([block]) if b.get("id"))), view=view))


def render_blocks(blocks, context):
    return Markup("\n").join(render_block(b, context) for b in blocks or [] if isinstance(b, dict) and b.get("id"))


def global_block(name, context=None):
    saved = (store.get_dict("globals").get(name) or {})
    block = {"id": "g-" + name, "type": name, "props": saved.get("props") or {}, "styles": saved.get("styles") or {}}
    spec = GLOBAL_BLOCKS[name]
    body = render_template("blocks/%s.html" % spec["template"], b=View(block, spec, context or {}), **(context or {}))
    css = element_css(block)
    return Markup(body) + (Markup('<style data-gs="%s">%s</style>') % (name, Markup(css)) if css else "")


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------

def page_document(key, variant=None):
    """A page's layout. A single record may have a layout of its own
    ("brand_detail:acme"); otherwise it uses the shared template."""
    from app.cms.pages import default_page
    keys = ["page:" + key] + (["page:%s:%s" % (key, variant)] if variant else [])
    store.preload(*store.SHARED_KEYS, *keys)
    for candidate in reversed(keys):
        document = store.get(candidate)
        if isinstance(document, dict) and "blocks" in document:
            return candidate, document
    return keys[0], default_page(key)


def render_page(key, variant=None, title="", description="", status=200, robots=None, canonical="",
                og_type="website", og_image="", **context):
    doc_key, document = page_document(key, variant)
    context.setdefault("tokens", {})
    g.cms_tokens = context["tokens"]
    g.cms_item = records.about(context)
    g.cms_page = {"key": doc_key, "template": "page:" + key, "variant": "page:%s:%s" % (key, variant) if variant else ""}
    meta = document.get("meta") or {}
    site = store.site()
    tokens = dict(common_tokens(), **context["tokens"])
    meta_title = fill_tokens(meta.get("title") or title or "", tokens)
    if meta_title and not (key == "home" and not meta.get("title")):
        page_title = "%s — %s" % (meta_title, site.site_name)
    else:
        page_title = "%s — %s" % (site.site_name, site.tagline) if site.tagline else site.site_name
    # Shared templates fall back to the record's own metadata first.
    page = {
        "key": key, "title": page_title,
        "description": fill_tokens(meta.get("description") or "", tokens) or description or site.default_meta_description,
        "robots": "noindex, follow" if meta.get("noindex") else (robots or "index, follow"),
        "canonical": canonical, "og_type": og_type,
        "og_image": meta.get("og_image") or og_image,
    }
    html = render_template("public/page.html", page=page, body=render_blocks(document.get("blocks"), context), **context)
    if store.mode():
        from flask import make_response
        response = make_response(html, status)
        response.headers["Cache-Control"] = "no-store"
        return response
    return html, status


def next_form():
    """A name for each form on a page, so labels find their own boxes."""
    g.cms_forms = g.get("cms_forms", 0) + 1
    return "form%d" % g.cms_forms


def field_name(text):
    """A form field's stored name."""
    return re.sub(r"[^a-z0-9]+", "_", str(text or "").lower()).strip("_")[:40] or "field"


def embed_url(address):
    address = sanitize.url(address)
    for pattern, target in (
        (r"(?:youtube\.com/(?:watch\?.*?v=|shorts/|embed/)|youtu\.be/)([\w-]{11})", "https://www.youtube-nocookie.com/embed/%s"),
        (r"vimeo\.com/(?:video/)?(\d+)", "https://player.vimeo.com/video/%s"),
    ):
        match = re.search(pattern, address)
        if match:
            return target % match.group(1)
    return address if _VIDEO.search(address) or address.startswith("https://") else ""


def register(app):
    from app.cms import theme
    from app.cms.data import data
    app.jinja_env.globals.update(
        data=data, day=day, label=label, words=words, global_block=global_block, cms_mode=store.mode, cms_copy=lambda: bool(g.get("cms_copy")), cms_registry=store.registry,
        theme_values=theme.values, theme_css=theme.css, fonts_href=theme.fonts_href, art_svg=art.svg,
        cms_page=lambda: g.get("cms_page", {}), style_block=sanitize.style_block, safe_url=sanitize.url,
        css_url=sanitize.css_url, css_value=sanitize.css_value, brand_art=art.for_brand, art_value=art.from_value,
        field_name=field_name, form_questions=forms.questions, next_form=next_form, embed_url=embed_url, store_value=store.record_value, group_structure=diagram.group_structure,
        extra_fonts=lambda: sorted(g.get("cms_fonts", ())), is_video=lambda u: bool(_VIDEO.search(str(u or ""))),
    )
