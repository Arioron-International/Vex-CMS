"""Admin user accounts and roles."""

from flask import render_template, redirect, url_for, request, flash, abort
from flask_login import login_required, current_user

from app.extensions import db
from app.models import AdminUser, Role
from app.admin import admin_bp
from app.admin import services


def grantable():
    """Only a super administrator can create, change or become one."""
    return Role.ALL if current_user.role == Role.SUPER_ADMIN else [r for r in Role.ALL if r != Role.SUPER_ADMIN]


@admin_bp.route("/users", methods=["GET", "POST"])
@login_required
def users():
    if not current_user.can_manage_users:
        flash("Your role cannot manage users.", "error")
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or len(password) < 10:
            flash("A username and a password of at least 10 characters are required.", "error")
        elif request.form.get("role", Role.EDITOR) not in grantable():
            flash("You cannot give someone that role.", "error")
        elif AdminUser.query.filter_by(username=username).first():
            flash("That username is already taken.", "error")
        else:
            user = AdminUser(
                username=username,
                full_name=request.form.get("full_name", "").strip(),
                email=request.form.get("email", "").strip(),
                role=request.form.get("role", Role.EDITOR),
            )
            user.set_password(password)
            db.session.add(user)
            services.log("user_created", "user", None, username)
            db.session.commit()
            flash("User created.", "success")
        return redirect(url_for("admin.users"))

    return render_template("admin/users.html",
                            users=AdminUser.query.order_by(AdminUser.username).all(), roles=Role, grantable=grantable())


@admin_bp.route("/users/<int:user_id>/role", methods=["POST"])
@login_required
def user_role(user_id):
    if not current_user.can_manage_users:
        abort(403)
    user = db.session.get(AdminUser, user_id) or abort(404)
    new_role = request.form.get("role", "")
    if new_role in Role.ALL:
        if new_role not in grantable() or user.role not in grantable():
            abort(403)
        if user.id == current_user.id and new_role != Role.SUPER_ADMIN and user.role == Role.SUPER_ADMIN:
            flash("You cannot remove your own super administrator role.", "error")
        else:
            user.role = new_role
            services.log("user_role_changed", "user", user.id, "%s → %s" % (user.username, new_role))
            db.session.commit()
            flash("Role updated.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/access", methods=["POST"])
@login_required
def user_access(user_id):
    """Disable an account, or let it back in. Nothing it made is touched."""
    if not current_user.can_manage_users:
        abort(403)
    user = db.session.get(AdminUser, user_id) or abort(404)
    if user.role not in grantable():
        abort(403)
    if user.id == current_user.id:  # so there is always someone left who can manage the site
        flash("You cannot disable your own account.", "error")
        return redirect(url_for("admin.users"))
    user.is_active_account = request.form.get("active") == "1"
    if not user.is_active:
        user.sign_out_everywhere()  # or old sign-ins would work again once enabled
    services.log("user_enabled" if user.is_active else "user_disabled", "user", user.id, user.username)
    db.session.commit()
    flash("%s can sign in again." % user.username if user.is_active else "%s is signed out and can no longer sign in." % user.username, "success")
    return redirect(url_for("admin.users"))
