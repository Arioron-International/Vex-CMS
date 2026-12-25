"""Global site settings, and the signed-in editor's own account."""

from flask import render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user

from app.extensions import db
from app.models import SiteSetting
from app.admin import admin_bp
from app.admin import services
from app.cms import modules
from app.admin.views.builder import forget_pending


@admin_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    site = SiteSetting.get()
    if request.method == "POST":
        if not current_user.can_manage_settings:
            flash("Your role cannot change site settings.", "error")
            return redirect(url_for("admin.settings"))
        before = services.snapshot(site)
        for column in SiteSetting.__table__.columns:
            if column.name in ("id", "updated_at"):
                continue
            if column.name in request.form:
                setattr(site, column.name, request.form.get(column.name, "").strip())
        if "modules_sent" in request.form:
            modules.save(request.form.getlist("modules"))
        forget_pending("site", site, before)
        services.log("settings_updated", "settings", 1, "Site settings")
        db.session.commit()
        flash("Settings saved.", "success")
        return redirect(url_for("admin.settings"))
    return render_template("admin/settings.html", site=site, modules=modules.MODULES, modules_on=modules.enabled())


@admin_bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")

        if not current_user.check_password(current_password):
            flash("Your current password is incorrect.", "error")
        elif len(new_password) < 10:
            flash("Choose a password of at least 10 characters.", "error")
        elif new_password != confirm:
            flash("The two new passwords do not match.", "error")
        else:
            current_user.set_password(new_password)
            services.sign_out_others()
            services.log("password_changed", "user", current_user.id, current_user.username)
            db.session.commit()
            flash("Password updated. Your other devices are signed out.", "success")
        return redirect(url_for("admin.account"))
    return render_template("admin/account.html")


@admin_bp.route("/account/sign-out-others", methods=["POST"])
@login_required
def sign_out_others():
    services.sign_out_others()
    services.log("other_devices_signed_out", "user", current_user.id, current_user.username)
    db.session.commit()
    flash("Your other devices are signed out.", "success")
    return redirect(url_for("admin.account"))
