"""Site-wide operational state: navigation, redirects, inbound forms, and
the global settings singleton."""

from datetime import datetime

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

from app.extensions import db
from app.models.mixins import JSONType


class Redirect(db.Model):
    __tablename__ = "redirects"

    id = db.Column(db.Integer, primary_key=True)
    source_path = db.Column(db.String(500), unique=True, nullable=False, index=True)
    target_path = db.Column(db.String(500), nullable=False)
    status_code = db.Column(db.Integer, default=301)
    hit_count = db.Column(db.Integer, default=0)
    note = db.Column(db.String(300), default="")
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class NavigationItem(db.Model):
    """Content-managed navigation rather than hard-coded menus."""
    __tablename__ = "navigation_items"

    id = db.Column(db.Integer, primary_key=True)
    menu = db.Column(db.String(40), default="primary", index=True)  # primary | footer
    label = db.Column(db.String(120), nullable=False)
    url = db.Column(db.String(500), default="")
    group_label = db.Column(db.String(120), default="")   # footer column heading
    parent_id = db.Column(db.Integer, db.ForeignKey("navigation_items.id"), nullable=True)
    sort_order = db.Column(db.Integer, default=0)
    opens_new_tab = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)

    children = db.relationship("NavigationItem", backref=db.backref("parent", remote_side=[id]))


class NotFoundLog(db.Model):
    """404 monitoring — feeds redirect suggestions in Site Health."""
    __tablename__ = "not_found_logs"

    id = db.Column(db.Integer, primary_key=True)
    path = db.Column(db.String(500), nullable=False, index=True)
    referrer = db.Column(db.String(500), default="")
    hit_count = db.Column(db.Integer, default=1)
    last_seen_at = db.Column(db.DateTime, default=datetime.utcnow)


class SearchQuery(db.Model):
    """Search analytics, including zero-result reporting."""
    __tablename__ = "search_queries"

    id = db.Column(db.Integer, primary_key=True)
    term = db.Column(db.String(300), nullable=False, index=True)
    result_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)


class FormSubmission(db.Model):
    __tablename__ = "form_submissions"

    id = db.Column(db.Integer, primary_key=True)
    form_key = db.Column(db.String(60), default="contact", index=True)
    name = db.Column(db.String(160), default="")
    email = db.Column(db.String(200), default="")
    organisation = db.Column(db.String(200), default="")
    subject = db.Column(db.String(300), default="")
    enquiry_type = db.Column(db.String(120), default="")
    message = db.Column(db.Text, default="")
    payload = db.Column(JSONType, default=dict)
    is_read = db.Column(db.Boolean, default=False)
    is_spam = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)


class JobApplication(db.Model):
    __tablename__ = "job_applications"

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id"), nullable=True)
    name = db.Column(db.String(160), nullable=False)
    email = db.Column(db.String(200), nullable=False)
    portfolio_url = db.Column(db.String(500), default="")
    message = db.Column(db.Text, default="")
    status = db.Column(db.String(40), default="new")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    job = db.relationship("Job")


# Python None has to be stored as SQL NULL here, not as the JSON value null,
# because "has no draft" is queried for.
DocumentType = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


class SiteDocument(db.Model):
    """One editable document of the visual editor: a page layout, the theme,
    the header and footer, or the shared wording.

    `published` is what visitors see. `draft` is what the editor is working
    on, and is null when there is nothing unpublished. A document that does
    not exist simply means "use the defaults in app/cms"."""
    __tablename__ = "site_documents"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(190), unique=True, nullable=False, index=True)
    published = db.Column(DocumentType, nullable=True)
    draft = db.Column(DocumentType, nullable=True)
    draft_version = db.Column(db.Integer, default=0)
    updated_by = db.Column(db.String(120), default="")
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SiteSetting(db.Model):
    """Singleton (id=1) of globally editable site content."""
    __tablename__ = "site_settings"

    id = db.Column(db.Integer, primary_key=True)

    site_name = db.Column(db.String(120), default="My site")
    tagline = db.Column(db.String(240), default="")

    hero_eyebrow = db.Column(db.String(160), default="")
    hero_headline = db.Column(db.Text, default="")
    hero_standfirst = db.Column(db.Text, default="")

    ecosystem_intro = db.Column(db.Text, default="")
    build_heading = db.Column(db.String(240), default="")
    build_body = db.Column(db.Text, default="")
    about_heading = db.Column(db.String(240), default="")
    about_body = db.Column(db.Text, default="")
    careers_body = db.Column(db.Text, default="")
    closing_statement = db.Column(db.Text, default="")
    footer_statement = db.Column(db.Text, default="")

    numbers_heading = db.Column(db.String(240), default="")
    numbers_note = db.Column(db.Text, default="")
    opensource_heading = db.Column(db.String(240), default="")
    opensource_body = db.Column(db.Text, default="")
    opensource_url = db.Column(db.String(400), default="")
    infrastructure_heading = db.Column(db.String(240), default="")
    infrastructure_body = db.Column(db.Text, default="")
    process_heading = db.Column(db.String(240), default="")
    process_steps = db.Column(db.Text, default="")   # "title|description" per line
    technologies = db.Column(db.Text, default="")    # comma separated

    contact_email = db.Column(db.String(200), default="")
    press_email = db.Column(db.String(200), default="")
    careers_email = db.Column(db.String(200), default="")
    contact_phone = db.Column(db.String(60), default="")
    contact_address = db.Column(db.String(300), default="")
    sales_email = db.Column(db.String(200), default="")
    support_email = db.Column(db.String(200), default="")
    office_hours = db.Column(db.Text, default="")   # "Days|Hours" per line

    social_linkedin = db.Column(db.String(400), default="")
    social_x = db.Column(db.String(400), default="")
    social_github = db.Column(db.String(400), default="")
    social_huggingface = db.Column(db.String(400), default="")
    social_facebook = db.Column(db.String(400), default="")
    social_discord = db.Column(db.String(400), default="")

    default_meta_description = db.Column(db.String(320), default="")
    default_og_image_url = db.Column(db.String(500), default="")

    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def process_list(self):
        out = []
        for line in (self.process_steps or "").splitlines():
            if "|" in line:
                title, _, description = line.partition("|")
                out.append((title.strip(), description.strip()))
        return out

    def technology_list(self):
        return [t.strip() for t in (self.technologies or "").split(",") if t.strip()]

    def office_hours_list(self):
        out = []
        for line in (self.office_hours or "").splitlines():
            if "|" in line:
                days, _, hours = line.partition("|")
                out.append((days.strip(), hours.strip()))
        return out

    @staticmethod
    def get():
        settings = db.session.get(SiteSetting, 1)
        if not settings:
            settings = SiteSetting(id=1)
            db.session.add(settings)
            db.session.commit()
        return settings
