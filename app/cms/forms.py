"""Forms made in the editor: reading their questions, and checking answers.

What a visitor sends is only ever compared with the form as it is stored, so
a page cannot be made to accept a question that is not there or to skip one
that has to be answered."""

import re
import time
from datetime import date

from flask import request

from app.cms import sanitize, store
from app.cms.blocks import BLOCKS, walk

CHOICES = ("select", "radio", "checkboxes")
MAX_ANSWER, MAX_MESSAGES, WINDOW = 5000, 40, 15 * 60
_sent = {}


def plain(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", str(text or ""))).strip()


def questions(block):
    """The form's questions in order, each with the name its input has."""
    spec = next(f for f in BLOCKS["form"]["fields"] if f["key"] == "questions")
    items = (block.get("props") or {}).get("questions")
    items = spec["default"] if items is None else items
    out, names = [], {}
    for index, item in enumerate(items if isinstance(items, list) else []):
        if not isinstance(item, dict):
            continue
        label, kind = plain(item.get("label")), item.get("kind") or "text"
        base = "q_" + (re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:40] or "question")
        name, number = base, 2
        while name in {q["name"] for q in out}:
            name, number = "%s_%d" % (base, number), number + 1
        question = {"index": index, "name": name, "label": label or "Question", "kind": kind, "required": bool(item.get("required")) and kind != "note",
                    "options": list(dict.fromkeys(line.strip() for line in str(item.get("options") or "").splitlines() if line.strip())),
                    "low": sanitize.number(item.get("low")), "high": sanitize.number(item.get("high")), "after": None, "answer": ""}
        # Only an earlier question can decide whether this one is asked.
        if item.get("if_question") and plain(item["if_question"]) in names:
            question["after"], question["answer"] = names[plain(item["if_question"])], plain(item.get("if_answer")).lower()
        if kind != "note":
            names.setdefault(label, name)
        out.append(question)
    return out


def find(page, block_id):
    """The form with this id on a page as it is now, or None."""
    if not str(page).startswith("page:") or not block_id:
        return None
    for block in walk(store.get_dict(page).get("blocks")):
        if block.get("type") == "form" and block.get("id") == block_id and not block.get("hidden"):
            return block
    return None


def _check(question, values):
    """(the answer as text, the name of the message saying what is wrong)."""
    kind, given = question["kind"], [v.strip()[:MAX_ANSWER] for v in values if v.strip()]
    if not given:
        return "", "form.required" if question["required"] else ""
    if kind == "checkboxes":
        return ", ".join(o for o in question["options"] if o in given), "" if set(given) <= set(question["options"]) else "form.choice"
    value = given[0]
    if kind in ("select", "radio") and value not in question["options"]:
        return "", "form.choice"
    if kind == "checkbox":
        return "Yes", ""
    if kind == "email" and not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", value):
        return value, "form.email"
    if kind == "url" and not re.match(r"https?://[^\s/]+\.", value, re.I):
        return value, "form.url"
    if kind == "number":
        number = sanitize.number(value)
        if number is None or (question["low"] is not None and number < question["low"]) or (question["high"] is not None and number > question["high"]):
            return value, "form.number"
    if kind == "date":
        try:
            date.fromisoformat(value)
        except ValueError:
            return value, "form.date"
    if kind == "time" and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d(:\d\d)?", value):
        return value, "form.date"
    return value, ""


def read(block, form):
    """What was sent, checked: the answers in order, who sent it, and the
    message each wrong answer needs."""
    answers, problems, seen, who = [], {}, {}, {"name": "", "email": ""}
    for question in questions(block):
        if question["kind"] == "note":
            continue
        values = form.getlist(question["name"])
        if question["after"]:
            earlier = seen.get(question["after"], [])
            if not (question["answer"] in earlier if question["answer"] else earlier):
                continue  # it was not asked
        text, problem = _check(question, values)
        if problem:
            problems[question["name"]] = problem
        if text:
            seen[question["name"]] = [p.lower() for p in (values if question["kind"] == "checkboxes" else [text])]
            answers.append([question["label"], text])
            if question["kind"] in who and not who[question["kind"]]:
                who[question["kind"]] = text
    return answers, problems, who


def too_many():
    """Whether one address has sent an unreasonable number of messages."""
    now, address = time.time(), request.remote_addr or ""
    recent = [t for t in _sent.get(address, []) if now - t < WINDOW]
    if len(_sent) > 10000:
        _sent.clear()
    _sent[address] = recent + [now]
    return len(recent) >= MAX_MESSAGES


def back(path):
    """The page to return to: only ever one on this site."""
    return path if re.fullmatch(r"/(?![/\\])[^\\\s]*", str(path or "")) else "/"
