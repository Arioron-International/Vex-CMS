"""Content type registry.

Every managed content type is described once here; the admin derives its
list screens, editors, validation and API surface from these definitions.
Adding a content type means adding a model and a registration — never
editing the admin's view code.

Types made in the dashboard are rows (app/models/custom.py) turned into the
same ContentType; all_types() gives both. REGISTRY has only the built-in ones.
"""

import re
from datetime import date, datetime

from flask import g, url_for

from app.models import (Brand, Article, ResearchPaper, Job, Person, Category, Page,
                        Milestone, Metric, Client, Product, ContentKind, Entry)


class Field:
    def __init__(self, name, label=None, type="text", required=False, help_text="",
                 group="content", options=None, placeholder="", choices=None,
                 kind=None, clean=None, target=None, before="", after=""):
        self.name = name
        self.label = label or name.replace("_", " ").capitalize()
        self.type = type   # text | textarea | richtext | number | checkbox | select | url | email | datetime | image | gallery | relation
        self.required = required
        self.help_text = help_text
        self.group = group  # content | meta | seo
        self.options = options or []
        self.placeholder = placeholder
        self.choices = choices   # relation: a function returning (id, name) pairs
        self.target = target     # relation: the content type it points at
        self.kind = kind or type  # what the value is; `type` is only how the form asks for it
        self.clean = clean       # turns what was typed into the value to keep, or raises ValueError
        self.before, self.after = before, after  # printed around a number, such as a currency


def named(model, **filters):
    """The records a relation field can point at."""
    def choices():
        return [(row.id, row.name) for row in model.query.filter_by(**filters).order_by(model.name)]
    return choices


def company_field(help_text=""):
    return Field("brand_id", "Company", type="relation", group="meta", choices=named(Brand), target="brands", help_text=help_text)


PUBLISHED_AT = Field("published_at", "Publication date", type="datetime", group="meta",
                     help_text="Shown on the page and used for ordering. Set for you on first publishing.")


SEO_FIELDS = [
    Field("meta_title", "Meta title", group="seo",
          help_text="Optional. Left blank, search results use the title automatically."),
    Field("meta_description", "Meta description", type="textarea", group="seo",
          help_text="Optional. Left blank, a description is generated automatically from this "
                     "entry's own summary/body text — fill this in only to write a better one by hand."),
    Field("og_image_url", "Social share image", type="image", group="seo",
          help_text="Optional. Left blank, the page's own hero image or logo is used for link previews."),
    Field("canonical_url", "Canonical URL", type="url", group="seo",
          help_text="Only set this if the same content lives at another authoritative URL."),
    Field("noindex", "Hide from search engines", type="checkbox", group="seo"),
]


class ContentType:
    def __init__(self, key, model, label, plural, icon, fields, list_columns,
                 title_field="title", slug_field="slug", publishable=True,
                 public_endpoint=None, order_by=None, description=""):
        self.key = key
        self.model = model
        self.label = label
        self.plural = plural
        self.icon = icon
        self.fields = fields + (SEO_FIELDS if publishable else [])
        self.list_columns = list_columns
        self.title_field = title_field
        self.slug_field = slug_field
        self.publishable = publishable
        self.public_endpoint = public_endpoint
        self.order_by = order_by
        self.description = description

    custom = None  # the ContentKind row, for a type made in the dashboard

    def query(self):
        return self.model.query

    def get(self, item_id):
        return self.query().filter(self.model.id == item_id).first()

    def new(self):
        return self.model()

    def url(self, item):
        """Where this record is shown, or "" when it has no page."""
        return url_for(self.public_endpoint, slug=item.slug) if self.public_endpoint and item.slug else ""

    def field(self, name):
        return next((f for f in self.fields if f.name == name), None)

    def fields_in(self, group):
        return [f for f in self.fields if f.group == group]

    def display_name(self, instance):
        return getattr(instance, self.title_field, None) or "Untitled"


REGISTRY = {}


def register(content_type):
    REGISTRY[content_type.key] = content_type
    return content_type


register(ContentType(
    key="brands", model=Brand, label="Company", plural="Companies", icon="fa-solid fa-layer-group",
    description="Companies, brands or divisions.",
    title_field="name", public_endpoint="public.brand_detail",
    order_by="sort_order",
    list_columns=[("name", "Name"), ("descriptor", "Descriptor"), ("status", "Status")],
    fields=[
        Field("name", required=True),
        Field("slug", required=True, help_text="URL segment, e.g. acme-labs"),
        Field("code", "Mark", help_text="Two-letter mark used in navigation, e.g. AL"),
        Field("descriptor", help_text="One line describing what this company does."),
        Field("introduction", type="textarea", help_text="Lead editorial paragraph."),
        Field("statement", help_text="Large pull statement shown on the company page."),
        Field("overview", type="richtext", help_text="Main body. Blank line between paragraphs."),
        Field("capabilities", type="textarea", help_text="One capability per line."),
        Field("logo_url", "Logo", type="image", help_text="Shown in the company index."),
        Field("hero_image_url", "Hero image", type="image"),
        Field("preview_image_url", "Index preview image", type="image",
              help_text="Shown on hover in the homepage company index."),
        Field("gallery", "Mockups & screenshots", type="gallery",
              help_text="Product mockups, screenshots or banners for this company. Upload directly, or paste image URLs — one per line."),
        Field("external_url", "External URL", type="url"),
        Field("founded", help_text="Year this company started."),
        Field("facts", "At-a-glance facts", type="textarea",
              help_text='One per line as "Label|Value", e.g. "Founded|2024".'),
        Field("approach", type="textarea", help_text="How this company works, in a sentence or two."),
        Field("is_flagship", "Flagship company", type="checkbox", group="meta",
              help_text="Highlighted across the site as a flagship."),
        Field("sort_order", type="number", group="meta"),
    ],
))

register(ContentType(
    key="research", model=ResearchPaper, label="Research paper", plural="Research", icon="fa-solid fa-flask",
    description="Papers and publications.",
    public_endpoint="public.research_detail", order_by="-published_at",
    list_columns=[("title", "Title"), ("topic", "Topic"), ("status", "Status"), ("published_at", "Published")],
    fields=[
        Field("title", required=True),
        Field("slug", required=True),
        Field("reference_code", "Reference", help_text="Internal identifier, e.g. LAB-2026-004"),
        Field("topic"),
        Field("authors_line", "Authors"),
        Field("abstract", type="textarea", required=True),
        Field("body", type="richtext", help_text="Supports ## headings and blank-line paragraphs."),
        Field("artifact_url", "Artifact URL", type="url", help_text="Weights, dataset or paper."),
        Field("benchmarks", "Results", type="textarea",
              help_text='One per line as "Label|Value|Max|Note" — e.g. "HumanEval|60.98|100|Code generation". '
                        "Drawn as a bar chart on the page."),
        Field("key_findings", "Key findings", type="textarea", help_text="One per line."),
        Field("hero_image_url", "Hero image", type="image"),
        Field("is_featured", "Feature on the research index", type="checkbox", group="meta"),
        company_field(),
        Field("category_id", "Category", type="relation", group="meta", choices=named(Category, kind="research"), target="categories"),
        PUBLISHED_AT,
    ],
))

register(ContentType(
    key="news", model=Article, label="Article", plural="News", icon="fa-solid fa-newspaper",
    description="News, posts and announcements.",
    public_endpoint="public.news_article", order_by="-published_at",
    list_columns=[("title", "Title"), ("status", "Status"), ("published_at", "Published")],
    fields=[
        Field("title", required=True),
        Field("slug", required=True),
        Field("standfirst", type="textarea", help_text="The editorial deck beneath the headline."),
        Field("body", type="richtext", required=True),
        Field("hero_image_url", "Hero image", type="image"),
        Field("hero_caption", "Hero caption"),
        Field("read_minutes", "Read time (minutes)", type="number", group="meta"),
        Field("is_featured", "Lead story", type="checkbox", group="meta"),
        Field("category_id", "Category", type="relation", group="meta", choices=named(Category, kind="news"), target="categories"),
        Field("author_id", "Author", type="relation", group="meta", choices=named(Person), target="people"),
        company_field(),
        PUBLISHED_AT,
    ],
))

register(ContentType(
    key="jobs", model=Job, label="Role", plural="Careers", icon="fa-solid fa-briefcase",
    description="Open positions.",
    public_endpoint="public.job_detail", order_by="sort_order",
    list_columns=[("title", "Role"), ("department", "Department"), ("location", "Location"), ("status", "Status")],
    fields=[
        Field("title", required=True),
        Field("slug", required=True),
        Field("department"),
        Field("location"),
        Field("employment_type", "Employment type"),
        Field("summary", type="textarea"),
        Field("description", type="richtext"),
        Field("responsibilities", type="textarea", help_text="One per line."),
        Field("requirements", type="textarea", help_text="One per line."),
        company_field(),
        Field("sort_order", type="number", group="meta"),
    ],
))

register(ContentType(
    key="pages", model=Page, label="Page", plural="Pages", icon="fa-solid fa-file-lines",
    description="Pages you have added. Their layout is edited in the visual editor.",
    public_endpoint="public.custom_page",
    order_by="title",
    list_columns=[("title", "Title"), ("slug", "Path"), ("status", "Status")],
    fields=[
        Field("title", required=True),
        Field("slug", required=True),
        Field("summary", type="textarea"),
    ],
))

register(ContentType(
    key="people", model=Person, label="Person", plural="People", icon="fa-solid fa-user",
    description="Leadership and research authors.",
    title_field="name", publishable=False, order_by="sort_order",
    list_columns=[("name", "Name"), ("role_title", "Role"), ("is_leadership", "Leadership")],
    fields=[
        Field("name", required=True),
        Field("slug", required=True),
        Field("role_title", "Role"),
        Field("bio", type="textarea"),
        Field("photo_url", "Photo", type="image"),
        Field("is_leadership", "Show in leadership", type="checkbox"),
        Field("sort_order", type="number"),
        Field("is_active", "Active", type="checkbox"),
    ],
))

register(ContentType(
    key="categories", model=Category, label="Category", plural="Categories", icon="fa-solid fa-tags",
    description="Taxonomy for news and research.",
    title_field="name", publishable=False, order_by="sort_order",
    list_columns=[("name", "Name"), ("kind", "Applies to"), ("slug", "Slug")],
    fields=[
        Field("name", required=True),
        Field("slug", required=True),
        Field("kind", "Applies to", type="select", options=["news", "research"]),
        Field("description", type="textarea"),
        Field("sort_order", type="number"),
    ],
))


register(ContentType(
    key="milestones", model=Milestone, label="Milestone", plural="Timeline", icon="fa-solid fa-timeline",
    description="Your history, shown in the Timeline section.",
    publishable=False, order_by="sort_order",
    list_columns=[("year", "Year"), ("title", "Title"), ("is_active", "Shown")],
    fields=[
        Field("year", required=True),
        Field("title", required=True),
        Field("description", type="textarea"),
        Field("sort_order", type="number"),
        Field("is_active", "Shown on site", type="checkbox"),
    ],
))

register(ContentType(
    key="metrics", model=Metric, label="Figure", plural="Figures", icon="fa-solid fa-hashtag",
    description="Numbers shown on the site. Each needs the context that makes it mean something.",
    title_field="label", publishable=False, order_by="sort_order",
    list_columns=[("value", "Value"), ("label", "Label"), ("group_key", "Shown in"), ("is_active", "Shown")],
    fields=[
        Field("value", required=True, help_text='The figure itself, e.g. "5" or "24/7".'),
        Field("label", required=True),
        Field("context", type="textarea",
              help_text="Why this number means anything. A figure without context is decoration."),
        Field("group_key", "Shown in", type="select", options=["home", "infrastructure", "company"]),
        Field("sort_order", type="number"),
        Field("is_active", "Shown on site", type="checkbox"),
    ],
))


register(ContentType(
    key="products", model=Product, label="Product", plural="Products", icon="fa-solid fa-cube",
    description="What you make or sell.",
    title_field="name", publishable=False, order_by="sort_order",
    list_columns=[("name", "Name"), ("tagline", "Tagline"), ("status", "Status"), ("is_active", "Shown")],
    fields=[
        Field("name", required=True),
        Field("slug", required=True, help_text="URL segment, e.g. my-product"),
        Field("brand_id", "Company", type="relation", choices=named(Brand), target="brands", help_text="Who builds it."),
        Field("tagline", help_text="One line, shown under the product name."),
        Field("summary", type="textarea", help_text="Short description for cards and previews."),
        Field("body", type="richtext", help_text="Full product page body. Supports Markdown."),
        Field("features", type="textarea",
              help_text='One per line as "Title|Description", e.g. "Canvas system|A collaborative workspace."'),
        Field("status", type="select", options=["live", "beta", "coming_soon"]),
        Field("access_url", "Access URL", type="url", help_text="Where people go to use the product."),
        Field("access_note", "Access note", help_text='e.g. "Free tier available" or "Premium up to 50,000 requests/day".'),
        Field("logo_url", "Logo", type="image"),
        Field("hero_image_url", "Hero image", type="image"),
        Field("gallery", "Mockups & screenshots", type="gallery",
              help_text="Screenshots, mockups or banners of the product. Upload directly, or paste image URLs — one per line."),
        Field("is_flagship", "Flagship product", type="checkbox",
              help_text="Highlighted across the site as a flagship product."),
        Field("sort_order", type="number"),
        Field("is_active", "Shown on site", type="checkbox"),
    ] + SEO_FIELDS,
))

register(ContentType(
    key="clients", model=Client, label="Client", plural="Clients", icon="fa-solid fa-handshake",
    description="Real client relationships and testimonials.",
    title_field="name", publishable=False, order_by="sort_order",
    list_columns=[("name", "Name"), ("person_name", "Contact"), ("is_active", "Shown")],
    fields=[
        Field("name", required=True),
        Field("testimonial", type="textarea"),
        Field("person_name", "Quoted person"),
        Field("person_title", "Their title"),
        Field("logo_url", "Client logo", type="image"),
        Field("project_url", "Project URL", type="url", help_text="Link to the live site or case study, if any."),
        Field("gallery", "Mockups & screenshots", type="gallery",
              help_text="Mockups or screenshots of the delivered work. Upload directly, or paste image URLs — one per line."),
        Field("is_flagship", "Flagship project", type="checkbox",
              help_text="Highlighted in a Selected work showcase."),
        Field("sort_order", type="number"),
        Field("is_active", "Shown on site", type="checkbox"),
    ],
))


# --------------------------------------------------------------------------
# Types made in the dashboard
# --------------------------------------------------------------------------

# kind: (name, how the form asks for it)
KINDS = {
    "text": ("Short text", "text"), "textarea": ("Long text", "textarea"), "richtext": ("Formatted text", "richtext"),
    "number": ("Number", "decimal"), "checkbox": ("Yes or no", "checkbox"), "select": ("Choice from a list", "select"),
    "date": ("Date", "date"), "moment": ("Date and time", "moment"), "image": ("Image or video", "image"),
    "gallery": ("Several images", "gallery"), "lines": ("List, one per line", "textarea"), "url": ("Web address", "url"),
    "email": ("Email address", "email"), "relation": ("Link to other content", "relation"),
}
WORDS = {"text", "textarea", "richtext", "lines", "url", "email", "select"}  # these can be swapped for one another


def clean_value(kind, raw, label=""):
    """What was typed, as it is kept: text, a number, true/false or None."""
    raw = str(raw or "").strip()
    if kind == "checkbox":
        return raw == "on"
    if not raw:
        return None if kind in ("number", "date", "moment", "relation") else ""
    try:
        if kind == "number":
            if not re.fullmatch(r"[+-]?(\d{1,15}([.,]\d{1,6})?|[.,]\d{1,6})", raw):
                raise ValueError
            value = float(raw.replace(",", "."))
            return int(value) if value.is_integer() else value
        if kind == "date":
            return date.fromisoformat(raw).isoformat()
        if kind == "moment":
            return datetime.fromisoformat(raw).replace(tzinfo=None).isoformat(timespec="minutes")
        if kind == "relation":
            return int(raw)
    except ValueError:
        raise ValueError("%s is not a valid %s." % (label or "That", {"number": "number", "relation": "choice"}.get(kind, "date")))
    return raw


class CustomType(ContentType):
    def __init__(self, row):
        self.custom = row
        fields = [Field("title", "Title", required=True), Field("slug", "Address", help_text="The end of its web address. Made from the title if you leave it empty.")]
        fields += [self._field(f) for f in row.fields or []]
        fields += [PUBLISHED_AT, Field("sort_order", "Position", type="number", group="meta", help_text="Used when the order is set to Position. Lower comes first.")]
        shown = [f for f in fields if f.name.startswith("f_") and f.kind in ("text", "number", "checkbox", "select", "date", "moment", "relation")][:2]
        super().__init__(
            key=row.key, model=Entry, label=row.label, plural=row.plural, icon=row.icon or "fa-solid fa-shapes",
            description=row.description or "", fields=fields, order_by=row.order_by or "-published_at",
            list_columns=[("title", "Title")] + [(f.name, f.label) for f in shown] + [("status", "Status")],
            public_endpoint="public.entry" if row.has_pages else None)

    @staticmethod
    def _field(spec):
        kind, label = spec.get("kind") if spec.get("kind") in KINDS else "text", spec.get("label") or spec["key"]
        return Field("f_" + spec["key"], label, type=KINDS[kind][1], kind=kind, required=bool(spec.get("required")), help_text=spec.get("help") or "",
                     options=([] if spec.get("required") else [""]) + list(spec.get("options") or []), target=spec.get("target"),
                     choices=lambda: choices_of(spec.get("target")), before=spec.get("before") or "", after=spec.get("after") or "",
                     clean=lambda raw: clean_value(kind, raw, label))

    def query(self):
        return Entry.query.filter(Entry.type_key == self.key)

    def new(self):
        return Entry(type_key=self.key, data={}, sort_order=0)

    def url(self, item):
        return url_for("public.entry", address=self.custom.address, slug=item.slug) if self.public_endpoint and item.slug else ""


def choices_of(type_key):
    content_type = all_types().get(type_key)
    if not content_type:
        return []
    column = getattr(content_type.model, content_type.title_field)
    return [(row.id, content_type.display_name(row)) for row in content_type.query().order_by(column).limit(2000)]


def all_types():
    """Built-in types and the ones made in the dashboard, read once per request."""
    if "content_types" not in g:
        rows = ContentKind.query.order_by(ContentKind.plural).all()
        g.content_types = dict(REGISTRY, **{row.key: CustomType(row) for row in rows})
    return g.content_types


def custom_types():
    return [t for t in all_types().values() if t.custom]
