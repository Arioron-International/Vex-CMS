"""Company-page proof: real clients, history and figures — not editorial
content, just facts the Company page draws on."""

from app.extensions import db


class Client(db.Model):
    """Real client relationships and testimonials — verifiable social proof,
    not decoration."""
    __tablename__ = "clients"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    testimonial = db.Column(db.Text, default="")
    person_name = db.Column(db.String(160), default="")
    person_title = db.Column(db.String(200), default="")
    logo_url = db.Column(db.String(500), default="")
    project_url = db.Column(db.String(500), default="")
    gallery = db.Column(db.Text, default="")          # project mockups/screenshots, one URL per line
    is_flagship = db.Column(db.Boolean, default=False)
    sort_order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)

    def gallery_list(self):
        return [g.strip() for g in (self.gallery or "").splitlines() if g.strip()]


class Milestone(db.Model):
    """History, shown in the Timeline section."""
    __tablename__ = "milestones"

    id = db.Column(db.Integer, primary_key=True)
    year = db.Column(db.String(16), default="")
    title = db.Column(db.String(240), nullable=False)
    description = db.Column(db.Text, default="")
    sort_order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)


class Metric(db.Model):
    """Figures shown on the site. Each carries the context that makes it
    meaningful — a number without a denominator is decoration."""
    __tablename__ = "metrics"

    id = db.Column(db.Integer, primary_key=True)
    value = db.Column(db.String(40), nullable=False)
    label = db.Column(db.String(160), nullable=False)
    context = db.Column(db.String(300), default="")
    group_key = db.Column(db.String(40), default="home")   # home | infrastructure | company
    sort_order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
