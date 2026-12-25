import sys

from app.extensions import db
from app.models import AdminUser, Role
from tests.conftest import PASSWORD
from tests.test_two_step import clock, give, inside, password_step, turn_on  # noqa: F401 — clock is a fixture

NEW = "another-long-password"


def sign_in(app, username="owner", password=PASSWORD):
    client = app.test_client()
    client.post("/admin/login", data={"username": username, "password": password})
    assert inside(client)
    return client


def only_remembered(client):
    """As after closing the browser: just the long-lived cookie is left."""
    client.delete_cookie("session")
    return client


def test_the_button_signs_out_every_other_device(app, make):
    _, owner = make()
    owner.post("/admin/users", data={"username": "helper", "password": PASSWORD, "role": Role.EDITOR})
    helper, other, closed = sign_in(app, "helper"), sign_in(app), only_remembered(sign_in(app))
    assert inside(only_remembered(sign_in(app)))
    assert "Sign out other devices" in owner.get("/admin/account").get_data(as_text=True)
    assert owner.get("/admin/account/sign-out-others").status_code == 405
    owner.post("/admin/account/sign-out-others")
    assert inside(owner) and inside(helper)
    assert not inside(other) and not inside(closed)
    assert inside(only_remembered(owner))


def test_a_new_password_signs_out_other_devices(app, make):
    _, owner = make()
    other, closed = sign_in(app), only_remembered(sign_in(app))
    owner.post("/admin/account", data={"current_password": "wrong", "new_password": NEW, "confirm_password": NEW})
    assert inside(other)
    owner.post("/admin/account", data={"current_password": PASSWORD, "new_password": NEW, "confirm_password": NEW})
    assert inside(owner) and not inside(other) and not inside(closed)


def test_a_new_password_from_the_server_signs_everyone_out(app, make, monkeypatch):
    import app as package
    import manage
    _, owner = make()
    monkeypatch.setattr(package, "create_app", lambda: app)
    monkeypatch.setattr(sys, "argv", ["manage.py", "password", "owner"])
    monkeypatch.setenv("ADMIN_PASSWORD", NEW)
    manage.main()
    assert not inside(owner)
    assert sign_in(app, password=NEW)


def test_two_step_signs_out_other_devices(app, make, clock):
    _, owner = make()
    other, closed = sign_in(app), only_remembered(sign_in(app))
    secret, _ = turn_on(owner, clock)
    assert inside(owner) and not inside(other) and not inside(closed)
    # Someone halfway in with the old password cannot finish.
    waiting = password_step(app)
    owner.post("/admin/account", data={"current_password": PASSWORD, "new_password": NEW, "confirm_password": NEW})
    give(waiting, clock.code(secret))
    assert not inside(waiting)


def test_updating_signs_nobody_out(app, make):
    make()
    with app.app_context():  # as an account from before this existed
        AdminUser.query.one().session_stamp = None
        db.session.commit()
    old, other = sign_in(app), sign_in(app)
    with old.session_transaction() as session:
        assert session["_user_id"] == "1"
    old.post("/admin/account/sign-out-others")
    assert inside(old) and not inside(other)


def test_odd_cookies_are_refused(app, make):
    make()
    with app.app_context():
        real = AdminUser.query.one().get_id()
        assert AdminUser.from_cookie(real)
        for value in ("1", "1.", "", "x", "1.é", "²", real + "0", None):
            assert AdminUser.from_cookie(value) is None, value


def test_a_disabled_account_is_out_at_once(app, make):
    _, owner = make()
    for name, role in (("helper", Role.ADMIN), ("writer", Role.EDITOR), ("boss", Role.SUPER_ADMIN)):
        owner.post("/admin/users", data={"username": name, "password": PASSWORD, "role": role})
    helper, writer, closed = sign_in(app, "helper"), sign_in(app, "writer"), only_remembered(sign_in(app, "writer"))
    with app.app_context():
        path = {u.username: "/admin/users/%d/access" % u.id for u in AdminUser.query}

    def refused(client, name):
        return client.post(path[name], data={"active": "0"}).status_code == 403

    assert refused(writer, "helper") and refused(helper, "owner") and refused(helper, "boss")
    page = helper.get("/admin/users").get_data(as_text=True)
    assert path["writer"] in page and path["owner"] not in page and path["helper"] not in page
    for client, name in ((owner, "owner"), (helper, "helper")):
        client.post(path[name], data={"active": "0"})
        assert inside(client)

    helper.post(path["writer"], data={"active": "0"})
    assert not inside(writer) and not inside(closed)
    assert "data-cms" not in writer.get("/?cms=edit").get_data(as_text=True)
    late = app.test_client()
    assert late.post("/admin/login", data={"username": "writer", "password": PASSWORD}).status_code == 200
    assert not inside(late)
    assert "Disabled" in owner.get("/admin/users").get_data(as_text=True)

    owner.post(path["writer"], data={"active": "1"})
    assert not inside(writer) and not inside(closed)
    assert sign_in(app, "writer")
    owner.post(path["boss"], data={"active": "0"})
    with app.app_context():
        assert not AdminUser.query.filter_by(username="boss").one().is_active
    assert owner.post("/admin/users/999/access").status_code == 404
