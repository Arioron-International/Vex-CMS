from app.extensions import db


class Person(db.Model):
    """Public-facing people: leadership, research authors, contributors."""
    __tablename__ = "people"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    slug = db.Column(db.String(160), unique=True, nullable=False)
    role_title = db.Column(db.String(160), default="")
    bio = db.Column(db.Text, default="")
    photo_url = db.Column(db.String(500), default="")
    is_leadership = db.Column(db.Boolean, default=False)
    sort_order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
