"""Shared columns and small value types used across the model package."""

import re
import uuid
from datetime import datetime

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declared_attr, deferred
from sqlalchemy.types import JSON

from app.extensions import db

# JSONB on Postgres, plain JSON elsewhere (keeps SQLite usable for local dev).
JSONType = JSON().with_variant(JSONB(), "postgresql")


def gen_uuid():
    return str(uuid.uuid4())


_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_MD_SYNTAX_RE = re.compile(r"[#>*_`~]")
_WHITESPACE_RE = re.compile(r"\s+")


def plain_text(value):
    """Strip HTML/Markdown syntax down to readable text, for auto-generated
    meta descriptions and JSON-LD from richtext/markdown body fields."""
    text = _HTML_TAG_RE.sub(" ", value or "")
    text = _MD_LINK_RE.sub(r"\1", text)
    text = _MD_SYNTAX_RE.sub("", text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def truncate_text(text, length=157):
    if len(text) <= length:
        return text
    cut = text[:length].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:- ") + "…"


class Status:
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    ARCHIVED = "archived"

    ALL = [DRAFT, IN_REVIEW, CHANGES_REQUESTED, APPROVED, SCHEDULED, PUBLISHED, ARCHIVED]
    LABELS = {
        DRAFT: "Draft",
        IN_REVIEW: "In Review",
        CHANGES_REQUESTED: "Changes Requested",
        APPROVED: "Approved",
        SCHEDULED: "Scheduled",
        PUBLISHED: "Published",
        ARCHIVED: "Archived",
    }


class SeoFallback:
    """Search/social metadata, auto-derived from the entity's own content
    whenever an editor hasn't set an explicit override. A writer publishing
    an article or product never has to fill in a meta title/description/
    image just to make the page indexable and shareable — only genuine
    overrides (a custom title, a canonical pointing elsewhere) need input.

    Subclasses point at their own content fields via three class attributes:
      SEO_TITLE_SOURCE       — attribute name used when meta_title is blank
      SEO_DESCRIPTION_SOURCES — attribute names tried in order for a description
      SEO_IMAGE_SOURCES      — attribute names tried in order for a share image
    """

    meta_title = db.Column(db.String(200), default="")
    meta_description = db.Column(db.String(320), default="")
    og_image_url = db.Column(db.String(500), default="")
    canonical_url = db.Column(db.String(500), default="")
    noindex = db.Column(db.Boolean, default=False)

    SEO_TITLE_SOURCE = "title"
    SEO_DESCRIPTION_SOURCES = ()
    SEO_IMAGE_SOURCES = ()

    @property
    def seo_title(self):
        return self.meta_title or getattr(self, self.SEO_TITLE_SOURCE, "") or ""

    @property
    def seo_description(self):
        if self.meta_description:
            return self.meta_description
        for attr in self.SEO_DESCRIPTION_SOURCES:
            text = plain_text(getattr(self, attr, "") or "")
            if text:
                return truncate_text(text)
        return ""

    @property
    def seo_image(self):
        if self.og_image_url:
            return self.og_image_url
        for attr in self.SEO_IMAGE_SOURCES:
            value = getattr(self, attr, "")
            # "art:3" is a drawn plate chosen in the visual editor, not a URL.
            if value and not value.startswith("art:"):
                return value
        return ""

    @property
    def seo_canonical(self):
        return self.canonical_url or ""

    @property
    def robots_content(self):
        return "noindex, follow" if self.noindex else "index, follow"


class Listenable:
    """Adds a cached "listen to this" audio track. Generated on first
    request (via edge_tts — see app/public/tts.py) and reused until the
    underlying text changes, tracked by a checksum of the text that was
    actually spoken."""

    # Megabytes per record: read only when someone presses Listen, never as
    # part of a list of articles.
    @declared_attr
    def tts_audio(cls):
        return deferred(db.Column(db.LargeBinary, nullable=True))
    tts_checksum = db.Column(db.String(64), default="")


class Publishable(SeoFallback):
    """Shared workflow + SEO surface for every publishable content type."""

    status = db.Column(db.String(24), default=Status.DRAFT, index=True)
    published_at = db.Column(db.DateTime, nullable=True, index=True)
    scheduled_for = db.Column(db.DateTime, nullable=True)
    expires_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def is_live(self):
        if self.status != Status.PUBLISHED:
            return False
        if self.expires_at and self.expires_at <= datetime.utcnow():
            return False
        return True

    @property
    def status_label(self):
        return Status.LABELS.get(self.status, self.status)
