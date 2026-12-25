"""Companies, brands or divisions."""

from app.extensions import db
from app.models.mixins import Publishable


class Brand(db.Model, Publishable):
    __tablename__ = "brands"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    slug = db.Column(db.String(160), unique=True, nullable=False)
    code = db.Column(db.String(8), default="")          # short mark, e.g. "AD"
    descriptor = db.Column(db.String(240), default="")   # one-line role in the group
    introduction = db.Column(db.Text, default="")        # lead editorial paragraph
    overview = db.Column(db.Text, default="")            # longer body
    statement = db.Column(db.String(400), default="")    # large pull statement
    capabilities = db.Column(db.Text, default="")        # one per line
    logo_url = db.Column(db.String(500), default="")
    hero_image_url = db.Column(db.String(500), default="")
    preview_image_url = db.Column(db.String(500), default="")
    gallery = db.Column(db.Text, default="")             # mockups/screenshots/banners, one URL per line
    external_url = db.Column(db.String(500), default="")
    accent = db.Column(db.String(16), default="")        # optional brand-personality hue
    founded = db.Column(db.String(24), default="")
    facts = db.Column(db.Text, default="")               # "label|value" per line
    approach = db.Column(db.Text, default="")            # how this company works
    is_flagship = db.Column(db.Boolean, default=False)
    sort_order = db.Column(db.Integer, default=0)

    articles = db.relationship("Article", backref="brand", lazy=True)
    papers = db.relationship("ResearchPaper", backref="brand", lazy=True)
    jobs = db.relationship("Job", backref="brand", lazy=True)

    SEO_TITLE_SOURCE = "name"
    SEO_DESCRIPTION_SOURCES = ("descriptor", "introduction", "overview")
    SEO_IMAGE_SOURCES = ("hero_image_url", "preview_image_url", "logo_url")

    def capability_list(self):
        return [c.strip() for c in (self.capabilities or "").splitlines() if c.strip()]

    def fact_list(self):
        """Parse "label|value" lines into pairs for the facts panel."""
        out = []
        for line in (self.facts or "").splitlines():
            if "|" in line:
                label, _, value = line.partition("|")
                out.append((label.strip(), value.strip()))
        return out

    def gallery_list(self):
        return [g.strip() for g in (self.gallery or "").splitlines() if g.strip()]
