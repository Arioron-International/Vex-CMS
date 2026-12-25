"""Editorial content and shipping products."""

from app.extensions import db
from app.models.mixins import JSONType, Listenable, Publishable, SeoFallback


class Category(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    kind = db.Column(db.String(24), default="news")   # news | research
    description = db.Column(db.String(320), default="")
    sort_order = db.Column(db.Integer, default=0)


class Article(db.Model, Publishable, Listenable):
    """News and announcements."""
    __tablename__ = "articles"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    slug = db.Column(db.String(300), unique=True, nullable=False)
    standfirst = db.Column(db.String(500), default="")   # editorial deck
    body = db.Column(db.Text, default="")
    hero_image_url = db.Column(db.String(500), default="")
    hero_caption = db.Column(db.String(300), default="")
    read_minutes = db.Column(db.Integer, default=4)
    is_featured = db.Column(db.Boolean, default=False)

    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=True)
    brand_id = db.Column(db.Integer, db.ForeignKey("brands.id"), nullable=True)
    author_id = db.Column(db.Integer, db.ForeignKey("people.id"), nullable=True)

    category = db.relationship("Category", backref="articles")
    author = db.relationship("Person", backref="articles")

    SEO_DESCRIPTION_SOURCES = ("standfirst", "body")
    SEO_IMAGE_SOURCES = ("hero_image_url",)


class ResearchPaper(db.Model, Publishable, Listenable):
    """Papers and publications — technical editorial."""
    __tablename__ = "research_papers"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    slug = db.Column(db.String(300), unique=True, nullable=False)
    abstract = db.Column(db.Text, default="")
    body = db.Column(db.Text, default="")
    authors_line = db.Column(db.String(400), default="")
    topic = db.Column(db.String(120), default="")
    reference_code = db.Column(db.String(60), default="")   # e.g. LAB-2026-004
    artifact_url = db.Column(db.String(500), default="")    # model / dataset / paper
    hero_image_url = db.Column(db.String(500), default="")
    is_featured = db.Column(db.Boolean, default=False)
    benchmarks = db.Column(db.Text, default="")   # "label|value|max|note" per line
    key_findings = db.Column(db.Text, default="")  # one per line

    brand_id = db.Column(db.Integer, db.ForeignKey("brands.id"), nullable=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=True)
    category = db.relationship("Category", backref="papers")

    SEO_DESCRIPTION_SOURCES = ("abstract", "body")
    SEO_IMAGE_SOURCES = ("hero_image_url",)

    def benchmark_list(self):
        """Parse "label|value|max|note" lines for the results chart."""
        out = []
        for line in (self.benchmarks or "").splitlines():
            parts = [p.strip() for p in line.split("|")]
            if len(parts) >= 2:
                try:
                    value = float(parts[1])
                except ValueError:
                    continue
                maximum = float(parts[2]) if len(parts) > 2 and parts[2] else 100.0
                note = parts[3] if len(parts) > 3 else ""
                out.append({"label": parts[0], "value": value, "max": maximum,
                            "pct": min(value / maximum * 100, 100), "note": note})
        return out

    def finding_list(self):
        return [f.strip() for f in (self.key_findings or "").splitlines() if f.strip()]


class Job(db.Model, Publishable):
    __tablename__ = "jobs"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(240), nullable=False)
    slug = db.Column(db.String(240), unique=True, nullable=False)
    department = db.Column(db.String(120), default="")
    location = db.Column(db.String(120), default="Remote")
    employment_type = db.Column(db.String(60), default="Full-time")
    summary = db.Column(db.String(500), default="")
    description = db.Column(db.Text, default="")
    responsibilities = db.Column(db.Text, default="")   # one per line
    requirements = db.Column(db.Text, default="")       # one per line
    sort_order = db.Column(db.Integer, default=0)

    brand_id = db.Column(db.Integer, db.ForeignKey("brands.id"), nullable=True)

    SEO_DESCRIPTION_SOURCES = ("summary", "description")

    def responsibility_list(self):
        return [r.strip() for r in (self.responsibilities or "").splitlines() if r.strip()]

    def requirement_list(self):
        return [r.strip() for r in (self.requirements or "").splitlines() if r.strip()]


class Product(db.Model, SeoFallback):
    """A shipping product made or sold by the site or one of its companies. Distinct from a Brand: a product has an access URL
    and a shipping status, not a workflow of its own."""
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    slug = db.Column(db.String(160), unique=True, nullable=False)
    tagline = db.Column(db.String(240), default="")
    summary = db.Column(db.Text, default="")
    body = db.Column(db.Text, default="")            # markdown, long-form
    features = db.Column(db.Text, default="")        # "Title|Description" per line
    status = db.Column(db.String(24), default="live")   # live | beta | coming_soon
    access_url = db.Column(db.String(500), default="")
    access_note = db.Column(db.String(200), default="")
    logo_url = db.Column(db.String(500), default="")
    hero_image_url = db.Column(db.String(500), default="")
    gallery = db.Column(db.Text, default="")          # mockups/screenshots/banners, one URL per line
    is_flagship = db.Column(db.Boolean, default=False)
    sort_order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)

    brand_id = db.Column(db.Integer, db.ForeignKey("brands.id"), nullable=True)
    brand = db.relationship("Brand", backref="products")

    SEO_TITLE_SOURCE = "name"
    SEO_DESCRIPTION_SOURCES = ("tagline", "summary", "body")
    SEO_IMAGE_SOURCES = ("hero_image_url", "logo_url")

    STATUS_LABELS = {"live": "Available now", "beta": "In beta", "coming_soon": "Coming soon"}

    def status_label(self):
        return self.STATUS_LABELS.get(self.status, self.status)

    def feature_list(self):
        """Parse "Title|Description" lines for the feature grid."""
        out = []
        for line in (self.features or "").splitlines():
            line = line.strip()
            if not line:
                continue
            title, _, desc = line.partition("|")
            out.append((title.strip(), desc.strip()))
        return out

    def gallery_list(self):
        return [g.strip() for g in (self.gallery or "").splitlines() if g.strip()]


class Page(db.Model, Publishable):
    """Composed editorial pages built from approved design-system blocks."""
    __tablename__ = "pages"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(240), nullable=False)
    slug = db.Column(db.String(240), unique=True, nullable=False)
    summary = db.Column(db.String(500), default="")
    blocks = db.Column(JSONType, default=list)   # ordered list of block definitions

    SEO_DESCRIPTION_SOURCES = ("summary",)

    def block_list(self):
        return self.blocks or []
