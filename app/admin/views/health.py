"""Site health checks — actionable warnings, each with a stated fix.
`site_health_report()` is also used by the dashboard, so it lives here
rather than inline in the /health route."""

from datetime import datetime, timedelta

from flask import render_template
from flask_login import login_required
from sqlalchemy import or_

from app.models import Status, Article, MediaAsset, NotFoundLog
from app.admin import admin_bp
from app.admin.registry import REGISTRY
from app.cms import modules
from version import VERSION


def site_health_report():
    """Actionable warnings, each with a stated fix."""
    issues = []

    missing_meta = []
    for key in ("news", "research", "brands", "jobs"):
        if not modules.type_on(key):
            continue
        model = REGISTRY[key].model
        for item in model.query.filter(model.status == Status.PUBLISHED).all():
            if not (item.meta_description or "").strip():
                missing_meta.append((REGISTRY[key], item))
    if missing_meta:
        issues.append({
            "level": "warning",
            "title": "%d published records have no meta description" % len(missing_meta),
            "fix": "Open each record and complete the SEO panel. Search engines will "
                    "otherwise select their own snippet.",
            "items": missing_meta[:6],
            "endpoint": None,
        })

    no_alt = MediaAsset.query.filter(or_(MediaAsset.alt_text == "", MediaAsset.alt_text.is_(None))).count()
    if no_alt:
        issues.append({
            "level": "warning",
            "title": "%d media assets have no alt text" % no_alt,
            "fix": "Add alt text in the Media library. Assets without it are invisible "
                    "to screen readers.",
            "items": [], "endpoint": "admin.media",
        })

    recent_404s = NotFoundLog.query.order_by(NotFoundLog.hit_count.desc()).limit(5).all()
    if recent_404s:
        issues.append({
            "level": "info",
            "title": "%d paths are returning 404" % NotFoundLog.query.count(),
            "fix": "Add a redirect for any path that used to resolve, from the Redirects screen.",
            "items": [], "endpoint": "admin.redirects",
        })

    stale_cutoff = datetime.utcnow() - timedelta(days=365)
    stale = Article.query.filter(Article.status == Status.PUBLISHED,
                                  Article.published_at < stale_cutoff).count()
    if stale:
        issues.append({
            "level": "info",
            "title": "%d articles are over a year old" % stale,
            "fix": "Review for accuracy, then either update or archive them.",
            "items": [], "endpoint": None,
        })

    return issues


@admin_bp.route("/health")
@login_required
def health():
    return render_template("admin/health.html", version=VERSION, issues=site_health_report(),
                            not_founds=NotFoundLog.query.order_by(NotFoundLog.hit_count.desc()).limit(30).all())
