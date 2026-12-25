"""Menus are edited in the visual editor; this keeps the old address working."""

from flask import redirect, url_for
from flask_login import login_required

from app.admin import admin_bp


@admin_bp.route("/navigation")
@login_required
def navigation():
    return redirect(url_for("admin.builder", panel="menus"))
