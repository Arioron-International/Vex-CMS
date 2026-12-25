"""The first screen of a new install: name, account, template."""

import hmac

from flask import Blueprint, abort, current_app, redirect, render_template, request, url_for
from flask_login import login_user

from app.auth import throttle
from app.setup import install as setup

setup_bp = Blueprint("setup", __name__)


def ready(app):
    """Remembered once true, so it costs one query per process."""
    if not app.extensions.get("cms_installed"):
        app.extensions["cms_installed"] = setup.is_installed()
    return app.extensions["cms_installed"]


def register(app):
    app.register_blueprint(setup_bp)

    @app.before_request
    def _setup_first():
        if request.endpoint in ("static", "setup.first_run") or ready(app):
            return None
        return redirect(url_for("setup.first_run"))


@setup_bp.route("/setup", methods=["GET", "POST"])
def first_run():
    if ready(current_app):
        abort(404)
    form, error, status = request.form, "", 200
    setup.setup_code(current_app)
    if request.method == "POST":
        if throttle.blocked("setup"):
            error, status = "Too many attempts. Wait 15 minutes and try again.", 429
        elif not hmac.compare_digest(form.get("code", "").strip().encode(), setup.setup_code(current_app).encode()):
            throttle.failed("setup")
            error, status = "That setup code is not right.", 400
        elif form.get("password") != form.get("confirm"):
            error, status = "The two passwords do not match.", 400
        else:
            try:
                admin = setup.install(form.get("site_name", ""), form.get("username", ""), form.get("password", ""),
                                      form.get("kit", "blank"), form.get("email", ""), form.get("full_name", ""))
                setup.forget_code(current_app)
                login_user(admin)
                return redirect(url_for("admin.builder"))
            except setup.SetupError as problem:
                error, status = str(problem), 400
    return render_template("admin/setup.html", kits=setup.kits(), form=form, error=error,
                           code_from_env=bool(current_app.config.get("SETUP_CODE"))), status
