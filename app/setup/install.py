"""Turns an empty database into a working site."""

import json
import os
import re
import secrets
from datetime import datetime, timedelta

from app.extensions import db

KIT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "kits")


class SetupError(ValueError):
    pass


def kits():
    """Starter templates are plain JSON files: data only, never code."""
    found = []
    for name in sorted(os.listdir(KIT_DIR)):
        if re.fullmatch(r"[a-z0-9-]+\.json", name):
            with open(os.path.join(KIT_DIR, name), encoding="utf-8") as handle:
                found.append(dict(json.load(handle), key=name[:-5]))
    return sorted(found, key=lambda kit: (kit.get("order", 50), kit["name"]))


def is_installed():
    from app.models import AdminUser
    return db.session.query(AdminUser.id).first() is not None


def setup_code(app):
    """Whoever opens a fresh install first must also be able to read the
    server, or anyone could claim it."""
    if app.config.get("SETUP_CODE"):
        return app.config["SETUP_CODE"]
    path = os.path.join(app.instance_path, "setup-code.txt")
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
            handle.write("-".join(secrets.token_hex(2) for _ in range(3)))
    except FileExistsError:
        pass
    with open(path) as handle:
        return handle.read().strip()


def announce(app):
    with app.app_context():
        if not is_installed():
            print("\n  This site is not set up yet. Open it in a browser and enter this setup code:\n\n      %s\n" % setup_code(app), flush=True)


def forget_code(app):
    try:
        os.remove(os.path.join(app.instance_path, "setup-code.txt"))
    except OSError:
        pass


def install(site_name, username, password, kit="blank", email="", full_name=""):
    from app.cms import modules
    from app.models import AdminUser, Role, SiteSetting

    site_name, username = site_name.strip()[:120], username.strip()[:80]
    if is_installed():
        raise SetupError("This site is already set up.")
    if not site_name:
        raise SetupError("Give the site a name.")
    if not re.fullmatch(r"[\w.@+-]{3,80}", username):
        raise SetupError("The username needs at least 3 letters or numbers, without spaces.")
    if len(password) < 10:
        raise SetupError("The password needs at least 10 characters.")
    chosen = next((k for k in kits() if k["key"] == kit), None)
    if not chosen:
        raise SetupError("That template does not exist.")

    try:
        admin = AdminUser(username=username, email=email.strip()[:200], full_name=full_name.strip()[:160], role=Role.SUPER_ADMIN)
        admin.set_password(password)
        db.session.add(admin)
        site = SiteSetting.get()
        site.site_name, site.contact_email = site_name, email.strip()[:200]
        modules.save(chosen.get("modules", []), kit=kit, installed_at=datetime.utcnow().isoformat(timespec="seconds"))
        apply_kit(chosen, site)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return admin


def apply_kit(kit, site):
    """Load a template's settings, look, pages and example content."""
    from app.admin.registry import REGISTRY
    from app.cms.pages import with_ids
    from app.models import Page, SiteDocument, Status

    for key, value in kit.get("site", {}).items():
        if key in site.__table__.columns and key not in ("id", "site_name", "contact_email"):
            setattr(site, key, value)

    def document(key, data):
        if data:
            db.session.add(SiteDocument(key=key, published=data))

    document("theme", kit.get("theme"))
    document("strings", kit.get("strings"))
    document("globals", {name: {"props": props} for name, props in kit.get("globals", {}).items()})
    for key, page in kit.get("pages", {}).items():
        document("page:" + key, {"meta": page.get("meta", {}), "blocks": with_ids(page["blocks"])})
    for item in kit.get("extra_pages", []):
        page = Page(title=item["title"], slug=item["slug"], summary=item.get("summary", ""), status=Status.PUBLISHED,
                    published_at=datetime.utcnow())
        db.session.add(page)
        db.session.flush()
        document("page:p%d" % page.id, {"meta": {}, "blocks": with_ids(item["blocks"])})

    made = {}
    # Things that are pointed at come first.
    for kind in ("brands", "categories", "people", "news", "products", "jobs", "research", "clients", "milestones", "metrics"):
        content_type = REGISTRY[kind]
        for order, row in enumerate(kit.get("content", {}).get(kind, []), 1):
            row, columns = dict(row), content_type.model.__table__.columns
            days = row.pop("days_ago", 0)
            for name, target in (("category", "categories"), ("author", "people"), ("company", "brands")):
                if name in row:
                    row[{"company": "brand"}.get(name, name) + "_id"] = made[(target, row.pop(name))].id
            record = content_type.model(**{k: v for k, v in row.items() if k in columns})
            if "sort_order" in columns and "sort_order" not in row:
                record.sort_order = order
            if content_type.publishable:
                record.status = Status.PUBLISHED
                record.published_at = datetime.utcnow() - timedelta(days=days, minutes=1)
            db.session.add(record)
            db.session.flush()
            made[(kind, getattr(record, "slug", None))] = record
