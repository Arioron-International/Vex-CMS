"""Content types made in the dashboard, and what is written in them."""

from datetime import datetime

from sqlalchemy import event

from app.extensions import db
from app.models.mixins import JSONType, Publishable, plain_text, truncate_text


class ContentKind(db.Model):
    """One type, such as Events. `key` never changes, so layouts, links to it
    and history survive a new name or address."""
    __tablename__ = "content_kinds"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(30), unique=True, nullable=False)
    label = db.Column(db.String(80), nullable=False)
    plural = db.Column(db.String(80), nullable=False)
    description = db.Column(db.String(300), default="")
    icon = db.Column(db.String(60), default="")
    address = db.Column(db.String(120), unique=True, nullable=False)
    old_addresses = db.Column(JSONType, default=list)  # these forward to the current one
    has_pages = db.Column(db.Boolean, default=True)
    order_by = db.Column(db.String(60), default="-published_at")
    fields = db.Column(JSONType, default=list)  # [{key, label, kind, help, required, options, target, before, after}]
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Entry(db.Model, Publishable):
    """One event, recipe, property… Its own fields are kept in `data` and read
    and written as attributes that start with "f_" (entry.f_place)."""
    __tablename__ = "entries"
    __table_args__ = (db.UniqueConstraint("type_key", "slug", name="uq_entries_type_slug"),)

    id = db.Column(db.Integer, primary_key=True)
    type_key = db.Column(db.String(30), nullable=False, index=True)
    title = db.Column(db.String(240), nullable=False)
    slug = db.Column(db.String(240), nullable=False)
    data = db.Column(JSONType, default=dict)
    sort_order = db.Column(db.Integer, default=0)
    search_text = db.Column(db.Text, default="")

    def __getattr__(self, name):
        if name.startswith("f_"):
            return (self.data or {}).get(name[2:])
        raise AttributeError(name)

    def __setattr__(self, name, value):
        if name.startswith("f_"):
            # A new dict each time: a change inside the old one would not be saved.
            self.data = dict(self.data or {}, **{name[2:]: value})
        else:
            super().__setattr__(name, value)

    def _first(self, *kinds):
        from app.admin.registry import all_types
        content_type = all_types().get(self.type_key)
        for field in content_type.fields if content_type else []:
            value = getattr(self, field.name, None) if field.kind in kinds and field.name.startswith("f_") else None
            if isinstance(value, str) and value.strip():
                return value
        return ""

    @property
    def seo_description(self):
        return self.meta_description or truncate_text(plain_text(self._first("textarea", "richtext")))

    @property
    def seo_image(self):
        image = self.og_image_url or self._first("image")
        return "" if image.startswith("art:") else image


@event.listens_for(Entry, "before_insert")
@event.listens_for(Entry, "before_update")
def _keep_searchable(mapper, connection, entry):
    # The database may keep accents in JSON as codes, so words are searched here.
    words = [v for v in (entry.data or {}).values() if isinstance(v, str)]
    entry.search_text = plain_text(" ".join([entry.title or ""] + words))
