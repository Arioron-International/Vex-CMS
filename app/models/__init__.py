"""Vex CMS content architecture.

Structured, relational content — every publishable entity shares a workflow
state, SEO metadata and revision history rather than being an unstructured
page blob.

Split by domain across this package rather than one file, but every model
is re-exported here so the rest of the app keeps writing
`from app.models import Brand, Article, ...` unchanged. Import order matters
only in that mixins must load before the models that use them — Python
handles that naturally since each module imports what it needs directly.
"""

from app.models.mixins import JSONType, gen_uuid, Status, Publishable
from app.models.auth import Role, AdminUser
from app.models.people import Person
from app.models.brands import Brand
from app.models.content import Category, Article, ResearchPaper, Job, Product, Page
from app.models.company import Client, Milestone, Metric
from app.models.media import MediaAsset, Revision, EditorialComment, AuditLog
from app.models.system import (
    Redirect, NavigationItem, NotFoundLog, SearchQuery, FormSubmission,
    JobApplication, SiteSetting, SiteDocument,
)
from app.models.custom import ContentKind, Entry
from app.models.analytics import Visitor, PageView

__all__ = [
    "JSONType", "gen_uuid", "Status", "Publishable",
    "Role", "AdminUser",
    "Person",
    "Brand",
    "Category", "Article", "ResearchPaper", "Job", "Product", "Page",
    "Client", "Milestone", "Metric",
    "MediaAsset", "Revision", "EditorialComment", "AuditLog",
    "Redirect", "NavigationItem", "NotFoundLog", "SearchQuery", "FormSubmission",
    "JobApplication", "SiteSetting", "SiteDocument",
    "ContentKind", "Entry",
    "Visitor", "PageView",
]
