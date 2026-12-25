"""Admin landing page — what needs attention right now."""

from datetime import datetime, timedelta

from flask import render_template
from flask_login import login_required
from sqlalchemy import func

from app.extensions import db
from app.models import Status, PageView, Visitor, FormSubmission, JobApplication, AuditLog
from app.admin import admin_bp
from app.admin.registry import all_types, custom_types
from app.admin import services
from app.cms import modules
from app.admin.views.health import site_health_report


@admin_bp.route("/")
@login_required
def dashboard():
    services.publish_due_content()
    since = datetime.utcnow() - timedelta(days=30)

    drafts = []
    scheduled = []
    awaiting_review = []
    for key in ["news", "research", "jobs", "brands", "pages"] + [t.key for t in custom_types()]:
        if not modules.type_on(key):
            continue
        content_type = all_types()[key]
        model = content_type.model
        for item in content_type.query().filter(model.status == Status.DRAFT).limit(5).all():
            drafts.append((content_type, item))
        for item in content_type.query().filter(model.status == Status.SCHEDULED).limit(5).all():
            scheduled.append((content_type, item))
        for item in content_type.query().filter(model.status.in_([Status.IN_REVIEW, Status.CHANGES_REQUESTED])).limit(5).all():
            awaiting_review.append((content_type, item))

    top_content = (
        db.session.query(PageView.path, func.count(PageView.id).label("views"))
        .filter(PageView.created_at >= since)
        .group_by(PageView.path)
        .order_by(func.count(PageView.id).desc())
        .limit(6).all()
    )

    return render_template(
        "admin/dashboard.html",
        drafts=drafts[:6], scheduled=scheduled[:6], awaiting_review=awaiting_review[:6],
        top_content=top_content,
        pageviews_30d=PageView.query.filter(PageView.created_at >= since).count(),
        visitors_30d=Visitor.query.filter(Visitor.last_seen_at >= since).count(),
        unread_messages=FormSubmission.query.filter_by(is_read=False).count(),
        new_applications=JobApplication.query.filter_by(status="new").count(),
        recent_activity=AuditLog.query.order_by(AuditLog.created_at.desc()).limit(8).all(),
        health=site_health_report(),
    )
