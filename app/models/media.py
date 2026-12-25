"""Media library and the editorial audit trail — uploads, revisions,
in-context comments, and the platform-wide activity log."""

from datetime import datetime

from sqlalchemy.orm import deferred

from app.extensions import db
from app.models.mixins import JSONType


class MediaAsset(db.Model):
    __tablename__ = "media_assets"

    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(300), nullable=False)
    original_name = db.Column(db.String(300), default="")
    url = db.Column(db.String(600), nullable=False)
    # The file itself, not just a path to it — the database is the one thing
    # every environment (this sandbox, staging, the live server) already
    # shares, while local disk is not. Storing bytes here means an uploaded
    # file is visible everywhere the database is, with no separate sync step
    # and no "works on the server it was uploaded to" failure mode.
    data = deferred(db.Column(db.LargeBinary, nullable=True))  # read only when the file is served
    mime_type = db.Column(db.String(120), default="")
    byte_size = db.Column(db.Integer, default=0)
    width = db.Column(db.Integer, nullable=True)
    height = db.Column(db.Integer, nullable=True)
    alt_text = db.Column(db.String(400), default="")
    caption = db.Column(db.String(400), default="")
    credit = db.Column(db.String(240), default="")
    focal_x = db.Column(db.Float, default=0.5)
    focal_y = db.Column(db.Float, default=0.5)
    folder = db.Column(db.String(160), default="")
    tags = db.Column(db.String(400), default="")
    checksum = db.Column(db.String(64), default="", index=True)  # duplicate detection
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("admin_users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    uploaded_by = db.relationship("AdminUser")

    @property
    def size_label(self):
        size = self.byte_size or 0
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return "%.0f %s" % (size, unit) if unit == "B" else "%.1f %s" % (size, unit)
            size /= 1024.0
        return "%.1f TB" % size

    @property
    def kind(self):
        mime = self.mime_type or ""
        if mime.startswith("image/"):
            return "image"
        if mime.startswith("video/"):
            return "video"
        if mime.startswith("audio/"):
            return "audio"
        if mime == "application/pdf":
            return "pdf"
        return "file"


class Revision(db.Model):
    """Immutable snapshot of a content record, captured on every save."""
    __tablename__ = "revisions"

    id = db.Column(db.Integer, primary_key=True)
    content_type = db.Column(db.String(60), nullable=False, index=True)
    content_id = db.Column(db.Integer, nullable=False, index=True)
    data = db.Column(JSONType, nullable=False)
    label = db.Column(db.String(200), default="")
    is_autosave = db.Column(db.Boolean, default=False)
    author_id = db.Column(db.Integer, db.ForeignKey("admin_users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    author = db.relationship("AdminUser")


class EditorialComment(db.Model):
    __tablename__ = "editorial_comments"

    id = db.Column(db.Integer, primary_key=True)
    content_type = db.Column(db.String(60), nullable=False, index=True)
    content_id = db.Column(db.Integer, nullable=False, index=True)
    body = db.Column(db.Text, nullable=False)
    is_resolved = db.Column(db.Boolean, default=False)
    author_id = db.Column(db.Integer, db.ForeignKey("admin_users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    author = db.relationship("AdminUser")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(60), nullable=False, index=True)   # created | updated | published…
    content_type = db.Column(db.String(60), default="", index=True)
    content_id = db.Column(db.Integer, nullable=True)
    summary = db.Column(db.String(400), default="")
    actor_id = db.Column(db.Integer, db.ForeignKey("admin_users.id"), nullable=True)
    actor_name = db.Column(db.String(120), default="")
    ip_hash = db.Column(db.String(64), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    actor = db.relationship("AdminUser")
