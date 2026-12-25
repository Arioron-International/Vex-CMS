"""First-party visitor analytics.

No third-party trackers, no ad network. IP addresses are hashed before they
are written; geography is resolved locally from a MaxMind database so no
visitor data leaves the server.
"""

import hashlib
import uuid
from datetime import datetime

from flask import request, g

from app.extensions import db
from app.models import Visitor, PageView
from app.analytics.geoip import lookup as geoip_lookup

SKIP_PREFIXES = ("/admin", "/setup", "/static", "/media/", "/art/", "/favicon", "/robots.txt", "/sitemap.xml")
CONSENT_COOKIE = "vex_consent"


def _hash_ip(ip_address, secret_key):
    if not ip_address:
        return ""
    return hashlib.sha256((secret_key + ip_address).encode("utf-8")).hexdigest()


def _parse_device(user_agent_string):
    try:
        from user_agents import parse
        ua = parse(user_agent_string or "")
        if ua.is_bot:
            device_type = "bot"
        elif ua.is_tablet:
            device_type = "tablet"
        elif ua.is_mobile:
            device_type = "mobile"
        else:
            device_type = "desktop"
        return device_type, ua.browser.family or "Unknown", ua.os.family or "Unknown"
    except Exception:
        return "unknown", "Unknown", "Unknown"


def register_tracking(app):

    @app.before_request
    def _start_tracking():
        g.pageview = None
        g.view_content = None

        path = request.path or "/"
        if request.args.get("cms"):  # the editor looking at its own pages
            return
        if any(path.startswith(prefix) for prefix in SKIP_PREFIXES):
            return

        # No visitor/session cookie, and nothing written to the analytics
        # tables, until the visitor accepts cookies from the banner.
        if request.cookies.get(CONSENT_COOKIE) != "accepted":
            return

        cookie_name = app.config["VISITOR_COOKIE_NAME"]
        visitor_uuid = request.cookies.get(cookie_name)
        session_id = request.cookies.get("vex_sid")
        is_new_cookie = visitor_uuid is None

        visitor_uuid = visitor_uuid or str(uuid.uuid4())
        session_id = session_id or str(uuid.uuid4())

        # ProxyFix (registered in create_app) already resolves remote_addr from
        # X-Forwarded-For for the one trusted proxy hop — re-reading the raw
        # header here would either duplicate that or, once ProxyFix has
        # consumed the trusted entry, read a stale/empty value.
        ip_address = request.remote_addr or request.headers.get("X-Forwarded-For", "").split(",")[0].strip()

        device_type, browser, os_name = _parse_device(request.headers.get("User-Agent", ""))
        if device_type == "bot":
            g.set_visitor_cookie = None
            g.set_session_cookie = None
            return

        country, city = geoip_lookup(app, ip_address)
        referrer = request.referrer or ""

        try:
            visitor = Visitor.query.filter_by(visitor_uuid=visitor_uuid).first()
            if not visitor:
                visitor = Visitor(
                    visitor_uuid=visitor_uuid, country=country, city=city,
                    device_type=device_type, browser=browser, os=os_name,
                    first_referrer=referrer[:600],
                    first_utm_source=request.args.get("utm_source", "")[:160],
                    first_utm_medium=request.args.get("utm_medium", "")[:160],
                    first_utm_campaign=request.args.get("utm_campaign", "")[:160],
                )
                db.session.add(visitor)
            else:
                visitor.last_seen_at = datetime.utcnow()
                visitor.visit_count = (visitor.visit_count or 0) + 1
                if country:
                    visitor.country = country
                    visitor.city = city

            pageview = PageView(
                visitor=visitor, session_id=session_id, path=path[:600],
                referrer=referrer[:600],
                utm_source=request.args.get("utm_source", "")[:160],
                utm_medium=request.args.get("utm_medium", "")[:160],
                utm_campaign=request.args.get("utm_campaign", "")[:160],
                ip_hash=_hash_ip(ip_address, app.config["SECRET_KEY"]),
                country=country, city=city, device_type=device_type,
                browser=browser, os=os_name,
            )
            db.session.add(pageview)
            db.session.commit()
            g.pageview = pageview
        except Exception:
            db.session.rollback()

        g.set_visitor_cookie = visitor_uuid if is_new_cookie else None
        g.set_session_cookie = session_id

    @app.after_request
    def _finish_tracking(response):
        # Views declare what they rendered, so content-level analytics can
        # attribute traffic to a specific article, paper or company.
        pageview = getattr(g, "pageview", None)
        content = getattr(g, "view_content", None)
        if pageview is not None and content:
            try:
                pageview.content_type, pageview.content_id = content
                db.session.commit()
            except Exception:
                db.session.rollback()

        visitor_id = getattr(g, "set_visitor_cookie", None)
        if visitor_id:
            response.set_cookie(
                app.config["VISITOR_COOKIE_NAME"], visitor_id,
                max_age=app.config["VISITOR_COOKIE_MAX_AGE"],
                httponly=True, samesite="Lax",
                secure=app.config["HTTPS_ONLY"],
            )
        session_id = getattr(g, "set_session_cookie", None)
        if session_id:
            response.set_cookie(
                "vex_sid", session_id, httponly=True, samesite="Lax",
                secure=app.config["HTTPS_ONLY"],
            )
        return response
