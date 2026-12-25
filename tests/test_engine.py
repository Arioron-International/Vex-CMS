import io
import re

import pytest

from app.cms import modules
from app.extensions import db
from app.models import AdminUser, MediaAsset, Role
from app.setup import install
from tests.conftest import PASSWORD

KITS = [kit["key"] for kit in install.kits()]


def links(html):
    return {link.split("#")[0].split("?")[0] for link in re.findall(r'href="(/[^"]*)"', html)}


# -- first run -------------------------------------------------------------

def form(app, **changes):
    return dict({"site_name": "Mine", "username": "owner", "password": PASSWORD, "confirm": PASSWORD, "kit": "blog",
                 "code": install.setup_code(app)}, **changes)


def test_everything_leads_to_setup_until_it_is_done(app):
    client = app.test_client()
    for path in ("/", "/news", "/admin/", "/admin/login"):
        assert client.get(path).headers["Location"] == "/setup"
    assert client.get("/setup").status_code == 200
    assert client.post("/setup", data=form(app)).headers["Location"] == "/admin/builder"
    assert client.get("/").status_code == 200
    assert client.get("/admin/builder").status_code == 200
    assert client.get("/setup").status_code == 404
    assert client.post("/setup", data=form(app, code="x")).status_code == 404


@pytest.mark.parametrize("change", [{"code": "wrong"}, {"password": "short", "confirm": "short"}, {"confirm": "different-password"},
                                    {"username": "a b"}, {"kit": "../config"}, {"site_name": " "}])
def test_setup_refuses_bad_input(app, change):
    assert app.test_client().post("/setup", data=form(app, **change)).status_code == 400
    with app.app_context():
        assert AdminUser.query.count() == 0


def test_setup_code_guessing_is_stopped(app):
    client = app.test_client()
    codes = [client.post("/setup", data=form(app, code="no")).status_code for _ in range(9)]
    assert codes[-1] == 429


# -- templates --------------------------------------------------------------

@pytest.mark.parametrize("kit", KITS)
def test_every_link_in_a_template_works(make, kit):
    visitor, owner = make(kit)
    todo, seen = ["/"], set()
    while todo:
        path = todo.pop()
        if path in seen or path.startswith(("/static", "/admin")):
            continue
        seen.add(path)
        response = visitor.get(path)
        assert response.status_code == 200, path
        if "html" in response.content_type:
            html = response.get_data(as_text=True)
            assert "data-cms" not in html
            assert not re.search(r"arioron (labs|holdings|developers)|vortarz|vexai", html, re.I), path
            todo += links(html)
            edit = owner.get(path + "?cms=edit")
            assert edit.status_code == 200 and "data-cms" in edit.get_data(as_text=True), path
    assert len(seen) >= 5
    for path in ("/sitemap.xml", "/robots.txt", "/admin/", "/admin/settings", "/admin/health", "/admin/api/palette?q=a", "/admin/builder"):
        assert owner.get(path).status_code == 200, path
    for address in re.findall(r"<loc>http://localhost(/[^<]*)</loc>", visitor.get("/sitemap.xml").get_data(as_text=True)):
        assert visitor.get(address).status_code == 200, address


def test_missing_page_is_a_404(make):
    assert make()[0].get("/nothing-here").status_code == 404


# -- features ---------------------------------------------------------------

def test_a_feature_can_be_switched_off_and_on(make):
    visitor, owner = make("company")
    assert visitor.get("/products/planning").status_code == 200
    site = {"modules_sent": "1", "modules": ["news"]}
    owner.post("/admin/settings", data=site)
    for path in ("/products", "/products/planning", "/careers"):
        assert visitor.get(path).status_code == 404
    assert "/products" not in visitor.get("/sitemap.xml").get_data(as_text=True)
    assert "Planning" not in visitor.get("/search?q=planning").get_data(as_text=True).split("<main", 1)[1].split("</main>")[0]
    assert owner.get("/admin/content/products").status_code == 404
    owner.post("/admin/settings", data=dict(site, modules=["news", "products"]))
    assert visitor.get("/products/planning").status_code == 200


def test_module_tables_agree():
    from app.admin.registry import REGISTRY
    from app.cms.pages import PAGES
    assert set(modules.TYPES) <= set(REGISTRY)
    assert set(modules.PAGES) <= set(PAGES)


def test_the_contact_form_takes_added_fields(app, make):
    from app.models import FormSubmission
    visitor, owner = make("restaurant")
    person = {"name": "Kim", "email": "kim@example.com", "message": ""}
    assert visitor.post("/contact", data=person).status_code == 200
    assert visitor.post("/contact", data=dict(person, date="Friday at 19:30")).status_code == 302
    with app.app_context():
        assert FormSubmission.query.one().payload == {"date": "Friday at 19:30"}
    assert "Friday at 19:30" in owner.get("/admin/inbox").get_data(as_text=True)


def test_an_application_can_be_read_and_its_link_is_safe(make):
    visitor, owner = make("company")
    letter = "word " * 100 + "the end"
    visitor.post("/careers/project-manager", data={"name": "Kim", "email": "kim@example.com", "message": letter,
                                                   "portfolio_url": "javascript:alert(1)"})
    inbox = owner.get("/admin/inbox").get_data(as_text=True)
    assert "the end" in inbox
    assert 'href="javascript' not in inbox


def test_every_feature_together(app, make):
    """Companies and research are not in any template, so they are tried here."""
    from datetime import datetime
    from app.cms.pages import with_ids
    from app.models import Article, Brand, Page, Product, ResearchPaper, SiteDocument, Status
    visitor, owner = make("company")
    live = {"status": Status.PUBLISHED, "published_at": datetime(2025, 1, 1)}
    with app.app_context():
        modules.save(modules.MODULES)
        brands = [Brand(name="Acme %d" % n, slug="acme-%d" % n, descriptor="Makes things", facts="Founded|2020", capabilities="One\nTwo", **live)
                  for n in (1, 2, 3)]
        db.session.add_all(brands)
        db.session.flush()
        db.session.add_all([
            ResearchPaper(title="On widgets", slug="on-widgets", abstract="Widgets, measured.", body="## Method\n\nWe counted.", brand_id=brands[0].id, **live),
            Product(name="Widget", slug="widget", brand_id=brands[0].id),
            Article(title="Secret", slug="secret", body="Not yet.", status=Status.DRAFT)])
        page = Page(title="Structure", slug="structure", **live)
        db.session.add(page)
        db.session.flush()
        blocks = [{"type": kind, "section": {}, "props": {}} for kind in ("diagram", "brands_list", "research_list")]
        db.session.add(SiteDocument(key="page:p%d" % page.id, published={"meta": {}, "blocks": with_ids(blocks)}))
        shared = SiteDocument.query.filter_by(key="globals").one()
        data = dict(shared.published)
        data["header"] = {"props": {"menu": [{"link": {"label": "Companies", "url": "/companies"}, "panel": "companies"}]}}
        shared.published = data
        db.session.commit()
        ids = brands[0].id, ResearchPaper.query.one().id, Article.query.filter_by(slug="secret").one().id
    for path in ("/", "/companies", "/companies/acme-1", "/research", "/research/on-widgets", "/products/widget", "/structure"):
        html = visitor.get(path).get_data(as_text=True)
        assert "/companies/acme-2" in html, path
        for link in links(html):
            if not link.startswith(("/static", "/admin")):
                assert visitor.get(link).status_code == 200, (path, link)
        assert owner.get(path + "?cms=edit").status_code == 200, path
    assert "Acme 3" in visitor.get("/structure").get_data(as_text=True).split("<main", 1)[1]
    sitemap = visitor.get("/sitemap.xml").get_data(as_text=True)
    assert "/companies/acme-1" in sitemap and "/research/on-widgets" in sitemap
    assert "/research/on-widgets" in visitor.get("/search?q=widgets").get_data(as_text=True)
    assert "/companies/acme-1" in visitor.get("/search?q=acme").get_data(as_text=True)
    for path in ("/admin/content/brands", "/admin/content/research", "/admin/content/brands/new", "/admin/content/research/new",
                 "/admin/content/brands/%d" % ids[0], "/admin/content/research/%d" % ids[1], "/admin/builder", "/admin/health"):
        assert owner.get(path, follow_redirects=True).status_code == 200, path
    app.config["TTS_ENABLED"] = True
    assert visitor.get("/media/tts/article/%d" % ids[2]).status_code == 404


# -- accounts ---------------------------------------------------------------

def test_sign_in_only_returns_to_this_site(app, make):
    make()
    for target in ("https://evil.example", "//evil.example", "/\\evil.example"):
        client = app.test_client()
        response = client.post("/admin/login", query_string={"next": target}, data={"username": "owner", "password": PASSWORD})
        assert response.headers["Location"] == "/admin/"


def test_password_guessing_is_stopped(app, make):
    make()
    client = app.test_client()
    for _ in range(8):
        client.post("/admin/login", data={"username": "owner", "password": "wrong"})
    assert client.post("/admin/login", data={"username": "owner", "password": PASSWORD}).status_code == 429


def test_an_administrator_cannot_become_the_owner(app, make):
    _, owner = make()
    owner.post("/admin/users", data={"username": "helper", "password": PASSWORD, "role": Role.ADMIN})
    helper = app.test_client()
    helper.post("/admin/login", data={"username": "helper", "password": PASSWORD})
    with app.app_context():
        ids = {u.username: u.id for u in AdminUser.query}
    assert helper.post("/admin/users/%d/role" % ids["helper"], data={"role": Role.SUPER_ADMIN}).status_code == 403
    assert helper.post("/admin/users/%d/role" % ids["owner"], data={"role": Role.EDITOR}).status_code == 403
    helper.post("/admin/users", data={"username": "second", "password": PASSWORD, "role": Role.SUPER_ADMIN})
    with app.app_context():
        assert not AdminUser.query.filter_by(username="second").first()


def test_a_disabled_account_cannot_sign_in(app, make):
    make()
    with app.app_context():
        AdminUser.query.one().is_active_account = False
        db.session.commit()
    client = app.test_client()
    client.post("/admin/login", data={"username": "owner", "password": PASSWORD})
    assert client.get("/admin/").status_code == 302


# -- uploads ----------------------------------------------------------------

def upload(owner, name, data, kind):
    return owner.post("/admin/media/upload", data={"file": (io.BytesIO(data), name, kind)}, content_type="multipart/form-data")


def test_an_upload_cannot_pretend_to_be_a_page(app, make):
    visitor, owner = make()
    upload(owner, "photo.png", b"<script>alert(1)</script>", "text/html")
    upload(owner, "logo.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="1"/></svg>', "image/svg+xml")
    upload(owner, "page.html", b"<b>hi</b>", "text/html")
    with app.app_context():
        files = {a.filename: a.id for a in MediaAsset.query}
    assert set(files) == {"photo.png", "logo.svg"}
    assert visitor.get("/media/%d" % files["photo.png"]).mimetype == "image/png"
    assert "sandbox" in visitor.get("/media/%d" % files["logo.svg"]).headers["Content-Security-Policy"]


def test_every_allowed_file_keeps_its_type(app, make):
    visitor, owner = make()
    for ext in app.config["ALLOWED_UPLOAD_EXTENSIONS"]:
        upload(owner, "file.%s" % ext, b"contents of " + ext.encode(), "text/html")
    with app.app_context():
        files = {a.filename.rsplit(".", 1)[1]: a.id for a in MediaAsset.query}
    assert set(files) == app.config["ALLOWED_UPLOAD_EXTENSIONS"]
    for ext, number in files.items():
        kind = visitor.get("/media/%d" % number).mimetype
        assert kind not in ("", "text/html", "application/octet-stream"), ext


# -- upgrades ---------------------------------------------------------------

def test_upgrade_adds_a_missing_column(app, make, monkeypatch):
    make()
    from sqlalchemy import inspect, text
    from app.setup import upgrade
    import config
    with app.app_context():
        db.session.execute(text("ALTER TABLE articles DROP COLUMN hero_caption"))
        db.session.commit()
    monkeypatch.setattr(config.Config, "SQLALCHEMY_DATABASE_URI", app.config["SQLALCHEMY_DATABASE_URI"])
    assert upgrade.upgrade() == ["articles.hero_caption"]
    assert upgrade.upgrade() == []
    with app.app_context():
        assert "hero_caption" in {c["name"] for c in inspect(db.engine).get_columns("articles")}
