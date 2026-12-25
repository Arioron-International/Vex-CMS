import io
import json
import os
import sys
import zipfile
from datetime import datetime

import pytest

from app import create_app
from app.extensions import db
from app.models import AdminUser, AuditLog, FormSubmission, MediaAsset, NavigationItem, Role, SiteDocument
from app.setup import backup
from config import Config
from tests.conftest import PASSWORD

PICTURE = bytes(range(256)) * 40


def fill(app):
    with app.app_context():
        db.session.add_all([
            MediaAsset(filename="a.png", url="/media/1", data=PICTURE, mime_type="image/png"),
            MediaAsset(filename="gone.png", url="/media/2", data=None),
            NavigationItem(id=1, label="Child", parent_id=2), NavigationItem(id=2, label="Parent"),
            FormSubmission(name="Zoë", message="Line one\nline two \u2028 👋", payload={"date": "Friday"},
                           created_at=datetime(2025, 3, 4, 5, 6, 7, 891)),
            SiteDocument(key="page:test", published={"blocks": []}, draft=None)])
        db.session.commit()


def contents(app):
    with app.app_context():
        # A restore signs everyone out, so the sign-in stamps are meant to differ.
        return {t.name: [tuple(v for k, v in r._mapping.items() if k != "session_stamp") for r in db.session.execute(t.select().order_by(t.c.id))]
                for t in db.metadata.sorted_tables}


def saved(app, path):
    with app.app_context():
        return backup.save(str(path))


def changed(source, target, edit):
    """Copy a backup, passing each file through edit(name, data); None leaves it out."""
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w") as new:
        for name in old.namelist():
            data = edit(name, old.read(name))
            if data is not None:
                new.writestr(name, data)
    return str(target)


@pytest.fixture
def fresh(app, tmp_path):
    """A second, empty install."""

    class FreshConfig(Config):
        TESTING, WTF_CSRF_ENABLED = True, False
        DATA_DIR = str(tmp_path / "fresh")
        SQLALCHEMY_DATABASE_URI = "sqlite:///%s" % (tmp_path / "fresh" / "site.db")
    os.makedirs(FreshConfig.DATA_DIR)
    return create_app(FreshConfig)


def test_a_backup_brings_everything_back(app, make, fresh, tmp_path):
    make("company")
    fill(app)
    before = contents(app)
    path = saved(app, tmp_path / "site.zip")
    assert os.stat(path).st_mode & 0o077 == 0
    with fresh.app_context():
        backup.restore(path)
        assert SiteDocument.query.filter(SiteDocument.key == "page:test", SiteDocument.draft.is_(None)).count() == 1
    assert contents(fresh) == before
    client = fresh.test_client()
    assert client.post("/admin/login", data={"username": "owner", "password": PASSWORD}).status_code == 302
    assert client.get("/admin/").status_code == 200
    assert client.get("/").status_code == 200
    assert client.get("/media/1").data == PICTURE


def test_restoring_replaces_what_was_there(app, make, tmp_path):
    _, owner = make()
    path = saved(app, tmp_path / "site.zip")
    before = contents(app)
    fill(app)
    with app.app_context():
        backup.restore(path)
    assert contents(app) == before
    assert owner.get("/admin/").status_code == 302  # signed out


def test_a_bad_file_changes_nothing(app, make, tmp_path):
    make()
    fill(app)
    good = saved(app, tmp_path / "good.zip")
    before = contents(app)
    raw = bytearray(open(good, "rb").read())
    raw[raw.index(PICTURE[:64])] ^= 0xFF
    (tmp_path / "damaged.zip").write_bytes(raw)
    (tmp_path / "text.zip").write_bytes(b"hello")

    def manifest(**new):
        return lambda name, data: json.dumps(dict(json.loads(data), **new)) if name == "manifest.json" else data

    def drop(start):
        return lambda name, data: None if name.startswith(start) else data

    def people(change):
        def edit(name, data):
            if name != "tables/admin_users.jsonl":
                return data
            return "".join(json.dumps(change(json.loads(line))) + "\n" for line in data.splitlines())
        return edit

    bad = [str(tmp_path / "damaged.zip"), str(tmp_path / "text.zip"), str(tmp_path / "missing.zip")]
    for number, edit in enumerate([manifest(format=99), manifest(tables={"aliens": 1}), drop("manifest"), drop("files/"),
                                   drop("tables/articles"), people(lambda r: dict(r, role="editor")),
                                   people(lambda r: dict(r, shoe_size=9)), people(lambda r: dict(r, username=None))]):
        bad.append(changed(good, tmp_path / ("bad%d.zip" % number), edit))
    for path in bad:
        with app.app_context(), pytest.raises(backup.BackupError):
            backup.restore(path)
        assert contents(app) == before, path


def test_an_older_backup_and_a_dangling_link_still_restore(app, make, tmp_path):
    make()
    fill(app)
    with app.app_context():
        db.session.add(AuditLog(action="old", actor_id=999))
        db.session.commit()

    def older(name, data):
        if name != "tables/media_assets.jsonl":
            return data
        rows = [json.loads(line) for line in data.splitlines()]
        return "".join(json.dumps({k: v for k, v in row.items() if k != "focal_x"}) + "\n" for row in rows)

    path = changed(saved(app, tmp_path / "new.zip"), tmp_path / "old.zip", older)
    with app.app_context():
        backup.restore(path)
        assert MediaAsset.query.first().focal_x == 0.5
        assert AuditLog.query.filter_by(action="old").one().actor_id is None


def test_only_the_owner_can_download_a_backup(app, make):
    visitor, owner = make()
    owner.post("/admin/users", data={"username": "helper", "password": PASSWORD, "role": Role.ADMIN})
    helper = app.test_client()
    helper.post("/admin/login", data={"username": "helper", "password": PASSWORD})
    assert "/admin/backups" not in helper.get("/admin/").get_data(as_text=True)
    for method in ("get", "post"):
        assert getattr(helper, method)("/admin/backups").status_code == 403
        assert getattr(visitor, method)("/admin/backups").status_code == 302
    assert "/admin/backups" in owner.get("/admin/").get_data(as_text=True)
    assert "No backup" in owner.get("/admin/backups").get_data(as_text=True)
    response = owner.post("/admin/backups")
    assert response.headers["Cache-Control"] == "no-store"
    assert "test-site-" in response.headers["Content-Disposition"]
    names = zipfile.ZipFile(io.BytesIO(response.data)).namelist()
    assert "manifest.json" in names and "tables/admin_users.jsonl" in names
    assert app.config["SECRET_KEY"].encode() not in response.data
    assert "Last downloaded" in owner.get("/admin/backups").get_data(as_text=True)


def test_the_commands(app, make, tmp_path, monkeypatch, capsys):
    import app as package
    import manage
    make()
    monkeypatch.setattr(package, "create_app", lambda: app)

    def run(*words):
        monkeypatch.setattr(sys, "argv", ["manage.py", *words])
        manage.main()

    path = str(tmp_path / "mine.zip")
    run("backup", path)
    with pytest.raises(SystemExit, match="already exists"):
        run("backup", path)
    run("backup")
    with app.app_context():
        AdminUser.query.one().full_name = "Changed"
        db.session.commit()
    monkeypatch.setattr("builtins.input", lambda _: "no")
    with pytest.raises(SystemExit, match="Nothing was changed"):
        run("restore", path)
    run("restore", path, "--yes")
    with app.app_context():
        assert AdminUser.query.one().full_name == ""
    kept = os.listdir(tmp_path / "backups")
    assert len(kept) == 2 and any(name.startswith("before-restore-") for name in kept)
