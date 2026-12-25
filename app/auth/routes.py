import time
from datetime import datetime

from flask import Blueprint, render_template, redirect, url_for, request, flash, session
from flask_login import login_user, logout_user, login_required, current_user

from app.extensions import db, login_manager
from app.auth import throttle, two_step
from app.models import AdminUser
from app.admin import services

CODE_WAIT = 10 * 60  # how long the password step is remembered

auth_bp = Blueprint("auth", __name__, template_folder="../templates/admin")


@login_manager.user_loader
def load_user(user_id):
    return AdminUser.from_cookie(user_id)


def local_path(address):
    """Only ever send someone back to a page on this site."""
    return bool(address) and address.startswith("/") and not address.startswith("//") and "\\" not in address \
        and address.isprintable()


def enter(user):
    login_user(user, remember=True)
    session.pop("two_step", None)
    session.pop("two_step_new", None)
    throttle.clear(user.username)
    user.last_login_at = datetime.utcnow()
    db.session.commit()
    next_url = request.args.get("next")
    return redirect(next_url if local_path(next_url) else url_for("admin.dashboard"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if throttle.blocked(username):
            flash("Too many attempts. Wait 15 minutes and try again.", "error")
            return render_template("admin/login.html"), 429
        user = AdminUser.query.filter_by(username=username).first()

        if user and user.check_password(password) and user.is_active:
            if not user.two_step_on:
                return enter(user)
            session["two_step"] = [user.get_id(), int(time.time())]
            return redirect(url_for("auth.login_code", next=request.args.get("next")))

        throttle.failed(username)

        flash("Invalid username or password.", "error")

    return render_template("admin/login.html")


@auth_bp.route("/login/code", methods=["GET", "POST"])
def login_code():
    """The second step. Nobody is signed in until the code is right."""
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard"))
    user_id, since = session.get("two_step") or ("", 0)
    user = AdminUser.from_cookie(user_id) if time.time() - since < CODE_WAIT else None
    if not user or not user.is_active or not user.two_step_on:
        session.pop("two_step", None)
        flash("Sign in again.", "error")
        return redirect(url_for("auth.login", next=request.args.get("next")))

    if request.method == "POST":
        if throttle.blocked(user.username, code=True):
            flash("Too many attempts. Wait 15 minutes and try again.", "error")
            return render_template("admin/login_code.html"), 429
        used = two_step.use(user, request.form.get("code", ""))
        if used:
            throttle.clear(user.username, code=True)
            response = enter(user)
            if used == "recovery":
                services.log("recovery_code_used", "user", user.id, user.username)
                db.session.commit()
                flash("You used a recovery code. %d left." % len(user.recovery_codes.split()), "success")
            return response
        throttle.failed(user.username, code=True)
        flash("That code is not right. Each code works once, so wait for a new one.", "error")
    return render_template("admin/login_code.html")


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    session.pop("two_step_new", None)
    return redirect(url_for("auth.login"))
