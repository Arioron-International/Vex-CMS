"""Forms made in the editor."""

import json
import re

import pytest

from app.cms import forms
from app.models import FormSubmission
from tests.conftest import PASSWORD

QUESTIONS = [
    {"label": "Your name", "kind": "name", "required": True}, {"label": "Email", "kind": "email", "required": True},
    {"label": "Website", "kind": "url"}, {"label": "Guests", "kind": "number", "low": "1", "high": "8"}, {"label": "Day", "kind": "date"},
    {"label": "Meal", "kind": "radio", "options": "Fish\nVegetables", "required": True}, {"label": "Extras", "kind": "checkboxes", "options": "Wine\nBread\nCake"},
    {"label": "Any allergies", "kind": "checkbox"}, {"label": "Which ones", "kind": "textarea", "required": True, "if_question": "Any allergies", "if_answer": "Yes"},
    {"label": "Thank you <b>so</b> much", "kind": "note"}]
GOOD = {"q_your_name": "Ada", "q_email": "ada@example.com", "q_meal": "Fish"}


@pytest.fixture
def cms(app, make):
    visitor, owner = make()

    class Site:
        page = "p%d"

        def save(self, publish=True, key=None, wrap=True, **props):
            key = key or self.key
            version = owner.get("/admin/builder/load?keys=" + key).get_json()["docs"][key]["version"]
            block = {"id": "form-1", "type": "form", "props": dict({"questions": QUESTIONS, "name": "Dinner"}, **props), "styles": {}}
            blocks = [{"id": "free-1", "type": "free", "props": {}, "styles": {}, "section": {}, "blocks": [block]}] if wrap else [dict(block, section={})]
            answer = owner.post("/admin/builder/save", json={"docs": {key: {"version": version, "data": {"meta": {}, "blocks": blocks}}}})
            assert answer.status_code == 200, answer.get_data(as_text=True)
            if publish:
                assert owner.post("/admin/builder/publish", json={"keys": [key]}).status_code == 200

        def send(self, client=visitor, plain=False, query="", **values):
            data = dict({"page": self.key, "form": "form-1", "back": "/dinner"}, **values)
            return client.post("/_send" + query, data=data, headers={} if plain else {"Accept": "application/json"})

        def stored(self):
            with app.app_context():
                return [(s.name, s.email, s.payload) for s in FormSubmission.query.order_by(FormSubmission.id)]
    site = Site()
    made = owner.post("/admin/builder/page", json={"title": "Dinner"}).get_json()
    site.key = "page:" + next(p["key"] for p in owner.get("/admin/builder/pages").get_json() if p["name"] == "Dinner")
    site.visitor, site.owner, site.made = visitor, owner, made
    forms._sent.clear()
    site.save()
    pages = owner.get("/admin/builder/pages").get_json()
    site.url = next(p["url"] for p in pages if p["name"] == "Dinner")
    return site


def test_answers_arrive_in_the_inbox(cms):
    answer = cms.send(**GOOD, q_extras=["Cake", "Wine"], q_guests="4", q_day="2030-06-05", q_website="https://example.com", q_unknown="x")
    assert answer.status_code == 200 and "received" in answer.get_json()["html"]
    name, email, payload = cms.stored()[0]
    assert (name, email) == ("Ada", "ada@example.com") and payload["form"] == "Dinner" and payload["page"] == "/dinner"
    assert payload["answers"] == [["Your name", "Ada"], ["Email", "ada@example.com"], ["Website", "https://example.com"], ["Guests", "4"], ["Day", "2030-06-05"],
                                  ["Meal", "Fish"], ["Extras", "Wine, Cake"]]
    inbox = cms.owner.get("/admin/inbox").get_data(as_text=True)
    assert "Dinner" in inbox and "<strong>Extras:</strong> Wine, Cake" in inbox


def test_each_answer_is_checked(cms):
    wrong = {"q_your_name": "", "q_email": "ada", "q_website": "javascript:alert(1)", "q_guests": "9", "q_day": "soon", "q_meal": "Steak"}
    answer = cms.send(**wrong)
    assert answer.status_code == 422 and set(answer.get_json()["fields"]) == set(wrong)
    assert set(cms.send(**dict(GOOD, q_extras=["Gold"])).get_json()["fields"]) == {"q_extras"}
    assert cms.send().status_code == 422 and not cms.stored()


def test_a_question_that_waits_for_another(cms):
    assert cms.send(**GOOD, q_which_ones="Nuts").status_code == 200
    assert "Which ones" not in dict(cms.stored()[0][2]["answers"]), "not asked, so not kept"
    assert set(cms.send(**GOOD, q_any_allergies="Yes").get_json()["fields"]) == {"q_which_ones"}
    assert cms.send(**GOOD, q_any_allergies="Yes", q_which_ones="Nuts").status_code == 200


def test_only_forms_visitors_can_see(cms):
    for values in ({"form": "nope"}, {"page": "theme"}, {"page": "page:nope"}, {"page": ""}):
        assert cms.send(**dict(GOOD, **values)).status_code == 404
    cms.save(publish=False, questions=[{"label": "New", "kind": "text", "required": True}])
    assert cms.send(**GOOD).status_code == 200
    assert cms.send(**GOOD, query="?cms=preview").status_code == 200, "a visitor cannot ask for the draft"
    assert set(cms.send(cms.owner, **GOOD, query="?cms=preview").get_json()["fields"]) == {"q_new"}


def test_bots_and_floods(cms):
    assert cms.send(**GOOD, website="http://spam").status_code == 200 and not cms.stored()
    codes = [cms.send(**GOOD).status_code for _ in range(forms.MAX_MESSAGES + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {200}


def test_without_scripts(cms):
    answer = cms.send(plain=True, **GOOD)
    assert answer.status_code == 302 and answer.headers["Location"] == "/dinner"
    for bad in ("//evil.example", "https://evil.example", "/\\evil.example", ""):
        assert cms.send(plain=True, **dict(GOOD, back=bad)).headers["Location"] == "/"
    cms.save(then="page", go="/about")
    assert cms.send(plain=True, **GOOD).headers["Location"] == "/about" and cms.send(**GOOD).get_json()["go"] == "/about"
    cms.save(then="page", go="javascript:alert(1)")
    assert "javascript" not in json.dumps(cms.send(**GOOD).get_json())


def test_the_page_itself(cms):
    for wrap in (True, False):
        cms.save(wrap=wrap, questions=QUESTIONS + [{"label": "Email", "kind": "email"}, {"label": "সময়", "kind": "time"}])
        html = cms.visitor.get(cms.url).get_data(as_text=True)
        for part in ('name="q_email"', 'name="q_email_2"', 'name="q_question"', 'data-after="q_any_allergies"', 'max="8"', '<fieldset'):
            assert part in html, part
        ids = re.findall(r'\sid="([^"]+)"', html)
        assert len(ids) == len(set(ids)) and set(re.findall(r'<label for="([^"]+)"', html)) <= set(ids)
    edit = cms.owner.get(cms.url + "?cms=edit").get_data(as_text=True)
    assert "p:questions.0.label" in edit and "&lt;span" not in edit


def test_the_inbox_shows_one_form_at_a_time(cms):
    cms.send(**GOOD)
    cms.visitor.post("/contact", data={"name": "Bo", "email": "bo@example.com", "message": "Hello there"})
    everything, one = (cms.owner.get("/admin/inbox" + q).get_data(as_text=True) for q in ("", "?form=form-1"))
    assert "Hello there" in everything and "ada@example.com" in everything
    assert "Hello there" not in one and "ada@example.com" in one
    # What strangers type is shown as text.
    cms.send(**dict(GOOD, q_your_name="<script>alert(1)</script>"))
    assert "<script>alert(1)" not in cms.owner.get("/admin/inbox").get_data(as_text=True)


def test_a_contact_message_cannot_break_the_inbox(cms):
    cms.visitor.post("/contact", data={"name": "Bo", "email": "bo@example.com", "message": "Hi", "answers": "hello", "form": "x", "page": "javascript:alert(1)"})
    page = cms.owner.get("/admin/inbox")
    assert page.status_code == 200 and "<strong>Answers:</strong> hello" in page.get_data(as_text=True)
    assert 'href="javascript' not in page.get_data(as_text=True)
