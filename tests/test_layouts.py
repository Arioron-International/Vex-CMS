"""Free layouts: blocks inside blocks, and sections kept for reuse."""

import re

import pytest

from app.cms import blocks
from app.cms.pages import with_ids
from app.extensions import db
from app.models import Page, Role, SiteDocument, Status
from tests.conftest import PASSWORD


def item(kind, id, inside=None, **more):
    out = dict({"id": id, "type": kind, "props": {}, "styles": {}}, **more)
    if inside is not None:
        out["blocks"] = inside
    return out


def layout(*inside):
    return item("free", "free-1", [item("row", "row-1", [item("column", "col-1", list(inside)), item("column", "col-2", [])])])


@pytest.fixture
def site(app, make):
    """A page to edit, an owner and an editor."""
    visitor, owner = make()
    owner.post("/admin/users", data={"username": "writer", "password": PASSWORD, "role": Role.EDITOR})
    writer = app.test_client()
    writer.post("/admin/login", data={"username": "writer", "password": PASSWORD})
    with app.app_context():
        page = Page(title="Built", slug="built", status=Status.PUBLISHED)
        db.session.add(page)
        db.session.commit()
        key = "page:p%d" % page.id

    def save(client, *sections):
        version = client.get("/admin/builder/load?keys=" + key).get_json()["docs"][key]["version"]
        return client.post("/admin/builder/save", json={"docs": {key: {"version": version, "data": {"meta": {}, "blocks": list(sections)}}}})

    def publish(client):
        return client.post("/admin/builder/publish", json={"keys": [key]})
    return visitor, owner, writer, save, publish


def test_a_layout_is_saved_published_and_shown(site):
    visitor, owner, writer, save, publish = site
    assert save(writer, layout(item("el_heading", "h-1", props={"text": "Hello there", "level": "h3"}),
                               item("group", "g-1x", [item("el_button", "b-1")], props={"url": "/about"}))).status_code == 200
    assert "Hello there" not in visitor.get("/built").get_data(as_text=True)
    assert publish(writer).status_code == 200
    html = visitor.get("/built").get_data(as_text=True)
    assert re.search(r"<h3[^>]*>Hello there</h3>", html) and 'class="fl-cover" href="/about"' in html
    assert html.count("fl-item--column") == 2, "an empty column keeps its place"
    assert "cms-into" not in html and "data-cms" not in html
    edit = owner.get("/built?cms=edit").get_data(as_text=True)
    assert 'data-into="col-2"' in edit and 'data-b="h-1"' in edit


def test_each_item_has_its_own_style(site):
    visitor, owner, _, save, publish = site
    save(owner, layout(item("el_text", "t-1", styles={"text": {"size": 31}, "box": {"bg": "#123456"}}), item("el_text", "t-2", styles={"text": {"size": 17}})))
    publish(owner)
    html = visitor.get("/built").get_data(as_text=True)
    assert re.search(r'data-b="t-1"[^{]* \.k-text\{font-size:31px', html) and re.search(r'data-b="t-2"[^{]* \.k-text\{font-size:17px', html)
    assert re.search(r'data-b="t-1"[^{ ]*\{background:#123456', html)


@pytest.mark.parametrize("section", [
    item("el_text", "t-1"),                                                     # an item on the bare page
    item("free", "free-1", [item("column", "c-1", [])]),                        # a column without a row
    item("free", "free-1", [item("row", "r-1", [item("el_text", "t-1")])]),     # an item between columns
    item("free", "free-1", [item("hero", "hero-1")]),                           # a page opener in a column
    layout(item("el_text", "col-1")),                                           # an id used twice
])
def test_a_broken_layout_is_refused(site, section):
    _, owner, _, save, _ = site
    assert save(owner, section).status_code == 400


def test_a_layout_cannot_be_endlessly_deep(site):
    _, owner, _, save, _ = site
    box = item("group", "b-0", [])
    for n in range(1, 40):
        box = item("group", "b-%d" % n, [box])
    assert save(owner, item("free", "free-1", [box])).status_code == 400


def test_custom_html_is_for_administrators_wherever_it_is(app, site):
    _, owner, writer, save, publish = site
    code = item("html", "html-1", props={"html": "<script>1</script>"})
    assert save(writer, layout(code)).status_code == 403
    assert writer.post("/admin/builder/saved", json={"name": "Code", "block": layout(code)}).status_code == 403
    assert save(owner, layout(code)).status_code == 200
    assert publish(writer).status_code == 400
    assert publish(owner).status_code == 200
    moved = item("free", "free-1", [item("group", "g-1x", [code])])
    assert save(writer, moved).status_code == 200, "moving it, unchanged, is fine"


def test_what_is_typed_cannot_become_markup(site):
    visitor, owner, _, save, publish = site
    save(owner, layout(item("el_heading", "h-1", props={"level": "script", "text": "<script>alert(1)</script>"}),
                       item("el_embed", "e-1", props={"url": "javascript:alert(2)"}), item("el_embed", "e-2", props={"url": "http://a.example"}),
                       item("el_line", "l-1", props={"color": "red;} body{display:none", "thickness": "x"}),
                       item("el_image", "i-1", props={"href": "javascript:alert(3)", "image": "/a.png"}),
                       item("group", "g-1x", [], props={"url": "javascript:alert(4)", "place": '"><script>', "gap": "1px;}"})))
    publish(owner)
    main = visitor.get("/built").get_data(as_text=True).split("<main", 1)[1].split("</main>")[0]
    assert "<script" not in main and "javascript:" not in main and "display:none" not in main and "<iframe" not in main


def test_everything_that_fits_in_a_column_can_be_shown_there(app, site):
    visitor, owner, _, save, publish = site
    kinds = [k for k in blocks.BLOCKS if blocks.accepts("column", k)]
    assert {"faq", "gallery", "html", "el_text", "row"} <= set(kinds)
    inside = [item(k, "x-%d" % n, [] if blocks.BLOCKS[k].get("kids") else None) for n, k in enumerate(kinds)]
    assert save(owner, layout(*inside)).status_code == 200
    edit = owner.get("/built?cms=edit")
    assert edit.status_code == 200
    for n, kind in enumerate(kinds):
        assert 'data-b="x-%d"' % n in edit.get_data(as_text=True), kind
    publish(owner)
    assert visitor.get("/built").status_code == 200


def test_what_a_new_block_starts_with_is_valid():
    """The editor builds these; the server has to accept them."""
    from app.admin.views.builder import clean_page
    start = lambda kind: {"type": kind, "blocks": [dict(start(k["type"]), **k) for k in blocks.BLOCKS[kind].get("start", [])]}
    clean_page({"blocks": with_ids([start("free")])})


def test_a_saved_section_can_be_used_again_and_removed(site):
    _, owner, writer, _, _ = site
    address = "/admin/builder/saved"
    assert writer.post(address, json={"name": " ", "block": layout()}).status_code == 400
    assert writer.post(address, json={"name": "Odd", "block": {"type": "nope", "id": "a"}}).status_code == 400
    assert writer.post(address, json={"name": "Card", "block": item("group", "g-1x", [item("el_text", "t-1")])}).status_code == 200
    rows = owner.get(address).get_json()["saved"]
    assert [r["name"] for r in rows] == ["Card"] and rows[0]["block"]["blocks"][0]["type"] == "el_text"
    assert not writer.get("/admin/builder/load?keys=theme").get_json()["pending"]
    assert writer.post("%s/%s/delete" % (address, rows[0]["id"])).get_json()["saved"] == []
