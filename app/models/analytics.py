"""First-party visitor and pageview tracking. IPs are hashed before they
reach these tables — see app/analytics/tracking.py."""

from datetime import datetime

from app.extensions import db
from app.models.mixins import gen_uuid


class Visitor(db.Model):
    __tablename__ = "visitors"

    id = db.Column(db.Integer, primary_key=True)
    visitor_uuid = db.Column(db.String(36), unique=True, default=gen_uuid, index=True)
    first_seen_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_seen_at = db.Column(db.DateTime, default=datetime.utcnow)
    visit_count = db.Column(db.Integer, default=1)

    country = db.Column(db.String(120), default="")
    city = db.Column(db.String(160), default="")
    device_type = db.Column(db.String(24), default="")
    browser = db.Column(db.String(80), default="")
    os = db.Column(db.String(80), default="")

    first_referrer = db.Column(db.String(600), default="")
    first_utm_source = db.Column(db.String(160), default="")
    first_utm_medium = db.Column(db.String(160), default="")
    first_utm_campaign = db.Column(db.String(160), default="")


class PageView(db.Model):
    __tablename__ = "page_views"

    id = db.Column(db.Integer, primary_key=True)
    visitor_id = db.Column(db.Integer, db.ForeignKey("visitors.id"), nullable=False, index=True)
    session_id = db.Column(db.String(36), default="", index=True)

    path = db.Column(db.String(600), default="", index=True)
    content_type = db.Column(db.String(60), default="", index=True)  # article | research | brand…
    content_id = db.Column(db.Integer, nullable=True, index=True)

    referrer = db.Column(db.String(600), default="")
    utm_source = db.Column(db.String(160), default="")
    utm_medium = db.Column(db.String(160), default="")
    utm_campaign = db.Column(db.String(160), default="")

    ip_hash = db.Column(db.String(64), default="")   # hashed, never raw
    country = db.Column(db.String(120), default="")
    city = db.Column(db.String(160), default="")
    device_type = db.Column(db.String(24), default="")
    browser = db.Column(db.String(80), default="")
    os = db.Column(db.String(80), default="")

    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    visitor = db.relationship("Visitor", backref="pageviews")
