import logging
import mimetypes
import os

from sqlalchemy import event
from sqlalchemy.engine import Engine
from flask import Flask, request, redirect
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from app.extensions import db, login_manager, csrf

# Flask's static file serving guesses Content-Type from the host OS's
# mimetypes registry, which doesn't reliably know about .svg on every
# platform (minimal Docker images in particular). Registering it explicitly
# means uploaded SVGs always get served as image/svg+xml — otherwise they'd
# fall back to application/octet-stream, and the X-Content-Type-Options:
# nosniff header we send on every response makes browsers refuse to render
# that as an image at all rather than guessing.
mimetypes.add_type("image/svg+xml", ".svg")
for _font in ("woff2", "woff", "ttf", "otf"):
    mimetypes.add_type("font/" + _font, "." + _font)


@event.listens_for(Engine, "connect")
def _sqlite_for_many_visitors(connection, record):
    """Lets pages be read while a visit is being saved, and waits for a turn
    to write instead of failing."""
    if type(connection).__module__.startswith("sqlite3"):
        cursor = connection.cursor()
        cursor.execute("PRAGMA busy_timeout = 15000")
        cursor.execute("PRAGMA journal_mode = WAL")
        cursor.execute("PRAGMA synchronous = NORMAL")
        cursor.close()


def create_app(config_class=Config):
    app = Flask(__name__, instance_path=config_class.DATA_DIR)
    app.config.from_object(config_class)

    # Trust X-Forwarded-* only for as many proxies as the owner says there are;
    # otherwise a visitor could claim any address.
    hops = app.config["PROXY_COUNT"]
    if hops:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops)

    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.session_protection = "strong"
    csrf.init_app(app)

    from app.setup.routes import register as register_setup
    register_setup(app)

    from app.public.routes import public_bp
    from app.admin import admin_bp
    from app.auth.routes import auth_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(auth_bp, url_prefix="/admin")

    from app.analytics.tracking import register_tracking
    register_tracking(app)

    from app import models  # noqa: F401 — register models with SQLAlchemy

    register_redirects(app)
    register_error_handlers(app)
    register_security_headers(app)

    # manage.py upgrade sets this so it can add columns before anything queries them.
    if not app.config.get("SKIP_BOOTSTRAP"):
        with app.app_context():
            db.create_all()

    from app.public.context import inject_site_settings
    app.context_processor(inject_site_settings)

    from app.public.filters import register_filters
    register_filters(app)

    from app.cms.render import register as register_cms
    register_cms(app)

    @app.context_processor
    def inject_admin_registry():
        from app.admin.registry import all_types
        from app.cms import modules, records
        return {"registry": all_types, "module_on": modules.type_on, "tts_enabled": app.config["TTS_ENABLED"], "record_text": records.text}

    return app


def register_redirects(app):
    """Managed redirects run before routing, so an editor can repair a broken
    URL without a deployment."""

    @app.before_request
    def _apply_redirects():
        if request.method != "GET" or request.path.startswith(("/static", "/admin")):
            return None

        from app.models import Redirect
        rule = Redirect.query.filter_by(source_path=request.path, is_active=True).first()
        if rule:
            rule.hit_count = (rule.hit_count or 0) + 1
            db.session.commit()
            return redirect(rule.target_path, code=rule.status_code or 301)
        return None


def error_page(code, status=None):
    """An editable error page, or a bare one if the database is what failed."""
    from app.cms.render import render_page
    try:
        return render_page(str(code), status=status or code, robots="noindex, follow")
    except Exception:
        db.session.rollback()
        logging.getLogger(__name__).exception("Could not render the %s page", code)
        return "<!doctype html><title>Unavailable</title><h1>This page is temporarily unavailable.</h1>", status or code


def register_error_handlers(app):

    @app.errorhandler(404)
    def not_found(error):
        # Record the miss so Site Health can suggest a redirect.
        if not request.path.startswith(("/static", "/admin")):
            try:
                from app.models import NotFoundLog
                from datetime import datetime
                entry = NotFoundLog.query.filter_by(path=request.path[:500]).first()
                if entry:
                    entry.hit_count = (entry.hit_count or 0) + 1
                    entry.last_seen_at = datetime.utcnow()
                else:
                    db.session.add(NotFoundLog(
                        path=request.path[:500],
                        referrer=(request.referrer or "")[:500],
                    ))
                db.session.commit()
            except Exception:
                db.session.rollback()
        return error_page(404)

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return error_page(500)

    @app.errorhandler(403)
    def forbidden(error):
        return error_page(403)

    @app.errorhandler(413)
    def too_large(error):
        if request.path.startswith("/admin"):
            if request.path.endswith("/upload"):
                from flask import jsonify
                limit_mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
                return jsonify({"ok": False, "error": f"File too large. Limit is {limit_mb}MB."}), 413
            from flask import flash, redirect, url_for
            limit_mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
            flash(f"That upload is too large. Limit is {limit_mb}MB.", "error")
            return redirect(request.referrer or url_for("admin.dashboard"))
        return error_page(500, 413)


def register_security_headers(app):

    @app.after_request
    def _headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if app.config["HTTPS_ONLY"]:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response
