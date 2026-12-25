"""Platform-wide activity log."""

from flask import render_template, request
from flask_login import login_required

from app.extensions import db
from app.models import AuditLog
from app.admin import admin_bp


@admin_bp.route("/audit")
@login_required
def audit():
    query = AuditLog.query
    action = request.args.get("action", "").strip()
    if action:
        query = query.filter(AuditLog.action == action)
    actions = [row[0] for row in db.session.query(AuditLog.action).distinct().all()]
    return render_template(
        "admin/audit.html",
        entries=query.order_by(AuditLog.created_at.desc()).limit(200).all(),
        actions=sorted(actions), active_action=action,
    )
