import re
import sys
import time

import pytest

from app.auth import throttle, two_step
from app.extensions import db
from app.models import AdminUser, AuditLog, Role
from tests.conftest import PASSWORD


class Clock:
    """Stands still until told, so codes do not change mid-test."""
    def __init__(self, monkeypatch):
        self.now = time.time()
        monkeypatch.setattr(time, "time", lambda: self.now)

    def code(self, secret, wait=30):
        self.now += wait
        return two_step.code_at(secret, int(self.now) // 30)


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


def turn_on(client, clock):
    page = client.get("/admin/account/two-step").get_data(as_text=True)
    secret = re.search(r"<code>([A-Z2-7 ]+)</code>", page).group(1).replace(" ", "")
    assert "<svg" in page
    done = client.post("/admin/account/two-step", data={"password": PASSWORD, "code": clock.code(secret)})
    codes = re.findall(r"\b[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}\b", done.get_data(as_text=True))
    assert len(codes) == 10 and done.headers["Cache-Control"] == "no-store"
    return secret, codes


def password_step(app, username="owner", **query):
    client = app.test_client()
    response = client.post("/admin/login", query_string=query, data={"username": username, "password": PASSWORD})
    assert response.headers["Location"].startswith("/admin/login/code")
    return client


def give(client, code, **query):
    return client.post("/admin/login/code", query_string=query, data={"code": code})


def inside(client):
    return client.get("/admin/").status_code == 200


def test_codes_match_the_standard():
    """The examples printed in RFC 6238."""
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    for moment, code in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
        assert two_step.code_at(secret, moment // 30) == code


def test_a_password_alone_is_not_enough(app, make, clock):
    _, owner = make()
    secret, _ = turn_on(owner, clock)
    client = password_step(app, next="/admin/users")
    assert not inside(client)
    for wrong in ("000000x", "", "é", "12345"):
        assert give(client, wrong).status_code == 200
    assert not inside(client)
    code = clock.code(secret)
    assert give(client, code[:3] + " " + code[3:], next="/admin/users").headers["Location"] == "/admin/users"
    assert inside(client)
    assert give(password_step(app), clock.code(secret), next="//evil.example").headers["Location"] == "/admin/"


def test_a_code_works_once_and_not_for_long(app, make, clock):
    _, owner = make()
    secret, _ = turn_on(owner, clock)
    code = clock.code(secret)
    assert give(password_step(app), code).status_code == 302
    second = password_step(app)
    assert give(second, code).status_code == 200 and not inside(second)
    old = clock.code(secret)
    clock.now += 90
    assert give(second, old).status_code == 200 and not inside(second)
    clock.now += 11 * 60
    assert give(second, clock.code(secret)).headers["Location"].startswith("/admin/login")
    assert not inside(second)


def test_a_recovery_code_works_once(app, make, clock):
    _, owner = make()
    _, codes = turn_on(owner, clock)
    with app.app_context():
        assert codes[0] not in AdminUser.query.one().recovery_codes
    client = password_step(app)
    assert give(client, codes[0].upper()).status_code == 302 and inside(client)
    second = password_step(app)
    assert give(second, codes[0]).status_code == 200 and not inside(second)
    with app.app_context():
        assert len(AdminUser.query.one().recovery_codes.split()) == 9
        assert AuditLog.query.filter_by(action="recovery_code_used").count() == 1


def test_code_guessing_is_stopped(app, make, clock):
    _, owner = make()
    secret, _ = turn_on(owner, clock)
    client = password_step(app)
    for _ in range(8):
        give(client, "nope")
    assert give(client, clock.code(secret)).status_code == 429
    # Giving the password again does not start the count again.
    assert give(password_step(app), clock.code(secret)).status_code == 429
    # Nor does moving to many addresses.
    throttle._failures.clear()
    for number in range(throttle.ACCOUNT_LIMIT):
        client.post("/admin/login/code", data={"code": "nope"}, environ_base={"REMOTE_ADDR": "10.0.0.%d" % (number % 10)})
    assert client.post("/admin/login/code", data={"code": clock.code(secret)}, environ_base={"REMOTE_ADDR": "10.9.9.9"}).status_code == 429


def test_strangers_cannot_use_up_the_code_attempts(app, make, clock):
    _, owner = make()
    secret, _ = turn_on(owner, clock)
    for name in ("owner", "code:owner"):
        for number in range(50):
            app.test_client().post("/admin/login", data={"username": name, "password": "wrong"},
                                   environ_base={"REMOTE_ADDR": "10.0.0.%d" % (number % 10)})
    client = password_step(app)
    assert give(client, clock.code(secret)).status_code == 302 and inside(client)


def test_the_code_page_needs_the_password_first(app, make, clock):
    _, owner = make()
    secret, _ = turn_on(owner, clock)
    client = app.test_client()
    assert client.get("/admin/login/code").headers["Location"].startswith("/admin/login")
    assert give(client, clock.code(secret)).headers["Location"].startswith("/admin/login")
    waiting = password_step(app)
    with app.app_context():
        AdminUser.query.one().is_active_account = False
        db.session.commit()
    give(waiting, clock.code(secret))
    assert not inside(waiting)


def test_changing_it_needs_the_password_and_a_code(app, make, clock):
    _, owner = make()
    owner.get("/admin/account/two-step")
    owner.post("/admin/account/two-step", data={"password": "wrong", "code": "123456"})
    owner.post("/admin/account/two-step", data={"password": PASSWORD, "code": "nope"})
    with app.app_context():
        assert not AdminUser.query.one().two_step_on
    secret, codes = turn_on(owner, clock)

    def send(action, password, code):
        return owner.post("/admin/account/two-step", data={"action": action, "password": password, "code": code}, follow_redirects=True)

    assert secret not in owner.get("/admin/account/two-step").get_data(as_text=True).replace(" ", "")
    send("off", "wrong", clock.code(secret))
    send("off", PASSWORD, "nope")
    with app.app_context():
        assert AdminUser.query.one().two_step_on
    fresh = send("codes", PASSWORD, clock.code(secret)).get_data(as_text=True)
    assert codes[1] not in fresh
    client = password_step(app)
    give(client, codes[1])
    assert not inside(client)
    send("off", PASSWORD, clock.code(secret))
    with app.app_context():
        user = AdminUser.query.one()
        assert not user.two_step_on and not user.recovery_codes
    plain = app.test_client()
    assert plain.post("/admin/login", data={"username": "owner", "password": PASSWORD}).headers["Location"] == "/admin/"


def test_a_setup_key_is_never_shown_to_someone_else(app, make):
    _, owner = make()
    owner.post("/admin/users", data={"username": "helper", "password": PASSWORD, "role": Role.EDITOR})

    def key(client):
        return re.search(r"<code>([A-Z2-7 ]+)</code>", client.get("/admin/account/two-step").get_data(as_text=True)).group(1)

    first = key(owner)
    assert key(owner) == first
    with owner.session_transaction() as session:
        kept = session["two_step_new"]
    owner.get("/admin/logout")
    owner.post("/admin/login", data={"username": "helper", "password": PASSWORD})
    assert key(owner) != first
    with owner.session_transaction() as session:
        session["two_step_new"] = kept
    assert key(owner) != first


def test_a_lost_phone(app, make, clock, monkeypatch):
    _, owner = make()
    for name in ("helper", "second"):
        owner.post("/admin/users", data={"username": name, "password": PASSWORD, "role": Role.ADMIN})
    clients = {}
    for name in ("helper", "second"):
        clients[name] = app.test_client()
        clients[name].post("/admin/login", data={"username": name, "password": PASSWORD})
    turn_on(clients["helper"], clock)
    turn_on(owner, clock)
    with app.app_context():
        ids = {u.username: u.id for u in AdminUser.query}
    path = "/admin/users/%d/two-step-off"
    assert "two-step-off" not in clients["second"].get("/admin/users").get_data(as_text=True)
    assert clients["second"].post(path % ids["helper"]).status_code == 403
    page = owner.get("/admin/users").get_data(as_text=True)
    assert path % ids["helper"] in page and path % ids["owner"] not in page
    owner.post(path % ids["owner"])
    owner.post(path % ids["helper"])

    def on():
        with app.app_context():
            return {u.username for u in AdminUser.query if u.two_step_on}
    assert on() == {"owner"}

    import app as package
    import manage
    monkeypatch.setattr(package, "create_app", lambda: app)
    monkeypatch.setattr(sys, "argv", ["manage.py", "two-step-off", "owner"])
    manage.main()
    assert on() == set()
