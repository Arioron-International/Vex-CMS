"""Slows down password guessing. Kept in memory, so each worker process
counts for itself; put a rate limit in the web server for more."""

import time

from flask import request

LIMIT, WINDOW = 8, 15 * 60
ACCOUNT_LIMIT = 12  # wrong two-step codes for one account, from anywhere
_failures = {}


def _keys(username, code):
    """Wrong codes are counted apart from wrong passwords, so nobody can use
    up someone's code attempts without knowing their password."""
    name, address = username.lower()[:80], request.remote_addr or ""
    if code:
        return ("ip", address), ("code", name, address), ("code account", name)
    return ("ip", address), ("user", name, address)


LIMITS = {"ip": LIMIT * 4, "user": LIMIT, "code": LIMIT, "code account": ACCOUNT_LIMIT}


def _recent(key):
    now = time.time()
    _failures[key] = [t for t in _failures.get(key, []) if now - t < WINDOW]
    if not _failures[key]:
        del _failures[key]
        return 0
    return len(_failures[key])


def blocked(username, code=False):
    return any(_recent(key) >= LIMITS[key[0]] for key in _keys(username, code))


def failed(username, code=False):
    if len(_failures) > 10000:
        _failures.clear()
    for key in _keys(username, code):
        _failures.setdefault(key, []).append(time.time())


def clear(username, code=False):
    for key in _keys(username, code):
        _failures.pop(key, None)
