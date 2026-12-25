"""Each person's own two-step sign-in, and turning it off for someone who
has lost their phone."""

import segno
from flask import abort, flash, make_response, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required
from markupsafe import Markup

from app.admin import admin_bp, services
from app.auth import throttle, two_step
from app.extensions import db
from app.models import AdminUser, Role, SiteSetting


def _private(template, **values):
    response = make_response(render_template(template, **values))
    response.headers["Cache-Control"] = "no-store"
    return response


@admin_bp.route("/account/two-step", methods=["GET", "POST"])
@login_required
def two_step_settings():
    return _manage() if current_user.two_step_on else _set_up()


def _set_up():
    owner, secret = session.get("two_step_new") or (None, "")
    if owner != current_user.id:  # never one that another person has seen
        secret = two_step.new_secret()
        session["two_step_new"] = [current_user.id, secret]
    if request.method == "POST":
        step = two_step.matching_step(secret, request.form.get("code", ""))
        if throttle.blocked(current_user.username, code=True):
            flash("Too many attempts. Wait 15 minutes and try again.", "error")
        elif not current_user.check_password(request.form.get("password", "")):
            throttle.failed(current_user.username, code=True)
            flash("Your password is incorrect.", "error")
        elif step is None:
            flash("That code is not right. Check that the phone's clock is set automatically, then try the newest code.", "error")
        else:
            codes = two_step.turn_on(current_user, secret, step)
            services.sign_out_others()
            services.log("two_step_on", "user", current_user.id, current_user.username)
            db.session.commit()
            session.pop("two_step_new")
            flash("Two-step sign-in is on. Your other devices are signed out.", "success")
            return _private("admin/two_step.html", codes=codes)
    link = two_step.address(secret, SiteSetting.get().site_name, current_user.username)
    picture = Markup(segno.make(link, error="m").svg_inline(scale=5, border=3, dark="#000", light="#fff"))
    return _private("admin/two_step.html", secret=" ".join(secret[i:i + 4] for i in range(0, len(secret), 4)), picture=picture)


def _manage():
    if request.method == "POST":
        if throttle.blocked(current_user.username, code=True):
            flash("Too many attempts. Wait 15 minutes and try again.", "error")
        elif not current_user.check_password(request.form.get("password", "")) or not two_step.use(current_user, request.form.get("code", "")):
            throttle.failed(current_user.username, code=True)
            flash("The password or the code is not right. Each code works once, so wait for a new one.", "error")
        elif request.form.get("action") == "off":
            two_step.turn_off(current_user)
            services.log("two_step_off", "user", current_user.id, current_user.username)
            db.session.commit()
            flash("Two-step sign-in is off.", "success")
            return redirect(url_for("admin.account"))
        else:
            codes = two_step.new_recovery_codes(current_user)
            services.log("recovery_codes_made", "user", current_user.id, current_user.username)
            db.session.commit()
            return _private("admin/two_step.html", codes=codes)
        return redirect(url_for("admin.two_step_settings"))
    return _private("admin/two_step.html", left=len((current_user.recovery_codes or "").split()))


@admin_bp.route("/users/<int:user_id>/two-step-off", methods=["POST"])
@login_required
def user_two_step_off(user_id):
    if current_user.role != Role.SUPER_ADMIN:
        abort(403)
    user = db.session.get(AdminUser, user_id) or abort(404)
    if user.id == current_user.id:  # their own needs a password and a code
        return redirect(url_for("admin.two_step_settings"))
    two_step.turn_off(user)
    services.log("two_step_off", "user", user.id, user.username)
    db.session.commit()
    flash("Two-step sign-in is off for %s. They can set it up again." % user.username, "success")
    return redirect(url_for("admin.users"))
