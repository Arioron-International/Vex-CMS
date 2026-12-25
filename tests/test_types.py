"""Content types made in the dashboard."""

import json
import re
from datetime import datetime, timedelta

import pytest

from app.extensions import db
from app.models import ContentKind, Entry, SiteDocument, SiteSetting, Status
from tests.conftest import PASSWORD

EVENT = [
    {"label": "Date", "kind": "date", "required": True}, {"label": "Place", "kind": "text"}, {"label": "Price", "kind": "number", "before": "€"},
    {"label": "Sold out", "kind": "checkbox"}, {"label": "Address", "kind": "text"}, {"label": "Summary", "kind": "textarea"},
    {"label": "Level", "kind": "select", "options": ["Easy", "Hard"]}, {"label": "Venue", "kind": "relation", "target": "x_venues"}]


def item(kind, id, inside=None, **props):
    out = {"id": id, "type": kind, "props": props, "styles": {}}
    if inside is not None:
        out["blocks"] = inside
    return out


@pytest.fixture
def cms(app, make):
    visitor, owner = make()

    class Site:
        def kind(self, label, plural, fields=(), key="", client=owner, **more):
            data = dict({"label": label, "plural": plural, "has_pages": "on", "fields": json.dumps(list(fields))}, **more)
            return client.post("/admin/types/" + (key or "new"), data=data)

        def add(self, key, title, live=True, **values):
            answer = owner.post("/admin/content/%s/new" % key, data=dict({"title": title}, **values))
            assert answer.status_code == 302, re.findall(r'flash-error">([^<]+)', answer.get_data(as_text=True))
            item_id = int(answer.headers["Location"].rsplit("/", 1)[1])
            if live:
                owner.post("/admin/content/%s/%d/status" % (key, item_id), data={"status": "published"})
            return item_id

        def save(self, key, *sections):
            version = owner.get("/admin/builder/load?keys=" + key).get_json()["docs"][key]["version"]
            blocks = [dict(item("free", "free-1", list(sections)), section={})]
            assert owner.post("/admin/builder/save", json={"docs": {key: {"version": version, "data": {"meta": {}, "blocks": blocks}}}}).status_code == 200
            assert owner.post("/admin/builder/publish", json={"keys": [key]}).status_code == 200

        def html(self, path, status=200, client=visitor):
            answer = client.get(path)
            assert answer.status_code == status, path
            return answer.get_data(as_text=True)
    site = Site()
    site.visitor, site.owner, site.app = visitor, owner, app
    assert site.kind("Venue", "Venues", [{"label": "City", "kind": "text"}]).status_code == 302
    assert site.kind("Event", "Events", EVENT).status_code == 302
    return site


def words_of(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_an_entry_gets_a_list_and_a_page(cms):
    hall = cms.add("x_venues", "City Hall", f_city="Lyon")
    cms.add("x_events", "Summer fair", f_date="2030-06-05", f_place="Old town", f_price="12.50", f_sold_out="on", f_level="Hard", f_venue=str(hall), f_summary="Bring a hat.")
    assert "Summer fair" in cms.html("/events") and 'href="/events/summer-fair"' in cms.html("/events")
    page = words_of(cms.html("/events/summer-fair"))
    for shown in ("Summer fair", "05 June 2030", "Old town", "€12.50", "Yes", "Hard", "City Hall", "Bring a hat."):
        assert shown in page, shown
    assert 'href="/venues/city-hall"' in cms.html("/events/summer-fair")
    assert "/events/summer-fair" in cms.html("/sitemap.xml")
    assert "Bring a hat." in re.search(r'name="description" content="([^"]*)', cms.html("/events/summer-fair")).group(1)


def test_types_do_not_see_each_others_entries(cms):
    venue, event = cms.add("x_venues", "Hall"), cms.add("x_events", "Fair", f_date="2030-01-01")
    for method, path in (("get", "/admin/content/x_venues/%d"), ("post", "/admin/content/x_venues/%d/delete"), ("post", "/admin/content/x_venues/%d/status"),
                         ("post", "/admin/content/x_venues/%d/comment")):
        assert getattr(cms.owner, method)(path % event, data={"status": "draft", "body": "x"} if method == "post" else None).status_code == 404
    cms.owner.post("/admin/content/x_venues/bulk", data={"action": "delete", "selected": [event, venue]})
    with cms.app.app_context():
        assert [e.title for e in Entry.query.all()] == ["Fair"]
    assert "Fair" not in cms.html("/admin/content/x_venues", client=cms.owner)
    cms.html("/venues/fair", 404)
    # The same address can be used once in each type.
    cms.add("x_venues", "Fair")
    assert "already in use" in cms.owner.post("/admin/content/x_venues/new", data={"title": "Fair"}).get_data(as_text=True)


def test_drafts_and_schedules(cms):
    event = cms.add("x_events", "Secret", live=False, f_date="2030-01-01")
    cms.html("/events/secret", 404)
    assert "Secret" not in cms.html("/events") and "Secret" in cms.html("/events/secret?cms=edit", client=cms.owner)
    cms.html("/events/secret?cms=edit", 404)
    with cms.app.app_context():
        row = db.session.get(Entry, event)
        row.status, row.scheduled_for = Status.SCHEDULED, datetime.utcnow() - timedelta(minutes=1)
        db.session.commit()
        from app.admin.services import publish_due_content
        assert publish_due_content() == 1
    cms.html("/events/secret")
    with cms.app.app_context():
        db.session.get(Entry, event).expires_at = datetime.utcnow() - timedelta(minutes=1)
        db.session.commit()
    cms.html("/events/secret", 404)


def test_values_are_checked_and_kept(cms):
    post = lambda **values: cms.owner.post("/admin/content/x_events/new", data=dict({"title": "T"}, **values)).get_data(as_text=True)
    assert "Date is required" in post()
    assert "Price is not a valid number" in post(f_date="2030-01-01", f_price="cheap")
    assert "Date is not a valid date" in post(f_date="tomorrow")
    zero = cms.add("x_events", "Free", f_date="2030-01-01", f_price="0", f_venue="999")
    with cms.app.app_context():
        data = db.session.get(Entry, zero).data
        assert data["price"] == 0 and data["venue"] is None and data["sold_out"] is False
    assert "€0" in cms.html("/events/free")
    # A script typed into a field stays text.
    cms.add("x_events", "Bad", f_date="2030-01-01", f_place="<script>alert(1)</script>", f_summary="<script>alert(2)</script>")
    assert "<script>alert" not in cms.html("/events/bad") + cms.html("/events")


def test_addresses_do_not_clash(cms):
    refused = lambda answer: answer.status_code == 400 and "already used" in answer.get_data(as_text=True)
    assert refused(cms.kind("A", "News")) and refused(cms.kind("A", "Bs", address="venues")) and refused(cms.kind("A", "Admin"))
    assert cms.owner.post("/admin/builder/page", json={"title": "Events"}).status_code == 400
    assert "already used" in cms.owner.post("/admin/content/pages/new", data={"title": "Events", "slug": "events"}).get_data(as_text=True)
    assert cms.owner.post("/admin/builder/page", json={"title": "Taken"}).status_code == 200
    assert refused(cms.kind("A", "Taken"))


def test_a_new_address_forwards_the_old_one(cms):
    cms.add("x_events", "Fair", f_date="2030-01-01")
    with cms.app.app_context():
        fields = ContentKind.query.filter_by(key="x_events").first().fields
    assert cms.kind("Event", "Events", fields, key="x_events", address="whats-on").status_code == 302
    assert "Fair" in cms.html("/whats-on")
    for old, new in (("/events", "/whats-on"), ("/events/fair", "/whats-on/fair")):
        answer = cms.visitor.get(old)
        assert answer.status_code == 301 and answer.headers["Location"].endswith(new)
    cms.kind("Event", "Events", fields, key="x_events", address="events")
    assert "Fair" in cms.html("/events") and cms.visitor.get("/whats-on").status_code == 301


def test_changing_fields_keeps_what_was_written(cms):
    event = cms.add("x_events", "Fair", f_date="2030-01-01", f_place="Old town")
    with cms.app.app_context():
        fields = ContentKind.query.filter_by(key="x_events").first().fields
    changed = [dict(f, kind="text") if f["key"] == "date" else f for f in fields]
    assert "cannot become" in cms.kind("Event", "Events", changed, key="x_events").get_data(as_text=True)
    without = [dict(f, label="Where", kind="textarea") if f["key"] == "place" else f for f in fields if f["key"] != "address"]
    assert cms.kind("Event", "Events", without + [{"label": "Address", "kind": "number"}], key="x_events").status_code == 302
    with cms.app.app_context():
        assert [f["key"] for f in ContentKind.query.filter_by(key="x_events").first().fields][-1] == "address_2", "a removed field's old values are not reused"
        assert db.session.get(Entry, event).f_place == "Old town"
    assert "Old town" in cms.html("/events/fair")


def test_only_administrators_change_types_and_only_empty_ones_go(cms):
    cms.owner.post("/admin/users", data={"username": "writer", "password": PASSWORD, "role": "editor"})
    writer = cms.app.test_client()
    writer.post("/admin/login", data={"username": "writer", "password": PASSWORD})
    assert writer.get("/admin/types").status_code == 403 and cms.kind("A", "As", client=writer).status_code == 403
    assert writer.get("/admin/content/x_events").status_code == 200
    event = cms.add("x_events", "Fair", f_date="2030-01-01")
    cms.save("page:x_events", item("el_text", "t-1", text="Ours"))
    cms.save("page:x_events_detail:fair", item("el_text", "t-1", text="Just this"))
    cms.owner.post("/admin/types/x_events/delete")
    assert "Ours" in cms.html("/events")
    cms.owner.post("/admin/content/x_events/%d/delete" % event)
    cms.owner.post("/admin/types/x_events/delete")
    cms.html("/events", 404)
    with cms.app.app_context():
        assert not SiteDocument.query.filter(SiteDocument.key.like("page:x%")).count()


def test_a_list_sorts_filters_and_turns_pages(cms):
    hall = cms.add("x_venues", "Hall")
    past = (datetime.utcnow() - timedelta(days=3)).date().isoformat()
    for title, day, price, venue in (("Bb", "2031-01-01", "5", hall), ("Aa", "2030-01-01", "20", ""), ("Cc", past, "", hall)):
        cms.add("x_events", title, f_date=day, f_price=price, f_venue=str(venue))

    def shown(path="/venues", **props):
        cms.save("page:x_venues" if path.startswith("/venues") and path.count("/") == 1 else "page:x_venues_detail",
                 item("repeat", "r-1", [item("el_text", "t-1", text="[{item.title} {item.price} {item.url}]")], source="x_events", **props))
        return re.findall(r"\[([ABC]\w) ", cms.html(path))
    assert shown(sort="f_date") == ["Cc", "Aa", "Bb"] and shown(sort="f_date", back=True) == ["Bb", "Aa", "Cc"]
    assert shown(sort="f_price", back=True) == ["Aa", "Bb", "Cc"], "an empty value comes last"
    assert shown(sort="title", if_field="f_date", if_test="future") == ["Aa", "Bb"]
    assert shown(if_field="f_date", if_test="past") == ["Cc"] and shown(if_field="f_price", if_test="more", if_value="10") == ["Aa"]
    assert shown("/venues/hall", sort="title", if_field="f_venue", if_test="here") == ["Bb", "Cc"]
    assert shown(sort="title", count=2, paging=True) == ["Aa", "Bb"]
    second = cms.html("/venues?page=2")
    assert re.findall(r"\[([ABC]\w) ", second) == ["Cc"] and 'rel="prev" href="/venues"' in second and 'rel="next"' not in second
    assert "[Bb €5 /events/bb]" in cms.html("/venues")


def test_only_the_first_of_a_list_can_be_edited(cms):
    for title in ("One", "Two", "Three"):
        cms.add("x_events", title, f_date="2030-01-01")
    cms.save("page:x_events", item("repeat", "r-1", [item("el_field", "f-1", field="title"), item("group", "b-1", [], if_field="f_place", if_test="set")], source="x_events"))
    edit = cms.html("/events?cms=edit", client=cms.owner)
    assert edit.count('data-b="f-1"') == 1 and edit.count('data-c="f-1"') == 2
    ids = re.findall(r'data-b="([^"]+)"', edit)
    assert len(ids) == len(set(ids))


def test_a_field_named_address_leaves_the_footer_alone(cms):
    with cms.app.app_context():
        SiteSetting.get().contact_address = "1 Real Street"
        db.session.commit()
    cms.add("x_events", "Fair", f_date="2030-01-01", f_address="Elsewhere")
    cms.save("page:x_events_detail", item("el_text", "t-1", text="A {address} B {item.address} C {item.nothing} D"))
    assert "A 1 Real Street B Elsewhere C  D" in cms.html("/events/fair")


def test_typing_over_an_entry_on_the_page(cms):
    event = cms.add("x_events", "Fair", f_date="2030-01-01", f_place="Old town")
    ref = "x_events.%d.f_place" % event

    def bind(value, name=ref):
        version = cms.owner.get("/admin/builder/load?keys=binds").get_json()["docs"]["binds"]["version"]
        assert cms.owner.post("/admin/builder/save", json={"docs": {"binds": {"version": version, "data": {name: value}}}}).status_code == 200
    bind("New town")
    assert "New town" in cms.html("/events/fair?cms=preview", client=cms.owner) and "Old town" in cms.html("/events/fair")
    assert cms.owner.post("/admin/builder/publish", json={"keys": ["binds"]}).status_code == 200
    assert "New town" in cms.html("/events/fair")
    # Saving the form wins over an older edit that was never published.
    bind("Pending")
    cms.owner.post("/admin/content/x_events/%d" % event, data={"title": "Fair", "slug": "fair", "f_date": "2030-01-01", "f_place": "From the form"})
    assert "From the form" in cms.html("/events/fair?cms=preview", client=cms.owner)
    # A revision brings the old value back.
    page = cms.html("/admin/content/x_events/%d" % event, client=cms.owner)
    first = re.findall(r"/restore/(\d+)", page)[-1]
    cms.owner.post("/admin/content/x_events/%d/restore/%s" % (event, first))
    assert "Old town" in cms.html("/events/fair")


def test_search_finds_accented_words(cms):
    cms.add("x_events", "Fair", f_date="2030-01-01", f_place="Café Zoé")
    assert "/events/fair" in cms.html("/search?q=Zoé") and "/events/fair" not in cms.html("/search?q=place")


def test_titles_in_other_alphabets(cms):
    event = cms.add("x_events", "مهرجان", f_date="2030-01-01")
    with cms.app.app_context():
        slug = db.session.get(Entry, event).slug
    assert "مهرجان" in cms.html("/events/" + slug)


def test_every_screen_opens(cms):
    cms.add("x_events", "Fair", f_date="2030-01-01")
    for path in ("/admin/types", "/admin/types/new", "/admin/types/new?start=events", "/admin/types/new?start=recipes", "/admin/types/new?start=properties",
                 "/admin/types/x_events", "/admin/content/x_events", "/admin/content/x_events/new", "/admin/", "/admin/builder", "/admin/health"):
        cms.html(path, client=cms.owner)
    assert "Fair" in json.dumps(cms.owner.get("/admin/api/palette?q=fair").get_json())
    pages = {p["key"]: p for p in cms.owner.get("/admin/builder/pages").get_json()}
    assert pages["x_events"]["url"] == "/events" and pages["x_events_detail"]["url"] == "/events/fair"
