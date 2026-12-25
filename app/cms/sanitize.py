"""Everything typed in the editor passes through here before it is printed."""

import re

import bleach
from markupsafe import Markup, escape

INLINE_TAGS = ["b", "strong", "i", "em", "u", "s", "br", "a", "span", "sub", "sup", "code", "mark"]
INLINE_ATTRS = {"a": ["href", "target", "rel", "title"], "span": ["class"]}

_BAD_CSS = re.compile(r"[;{}<>\\]|/\*|url\s*\(|expression|javascript", re.I)
_SAFE_URL = re.compile(r"^(https?:|mailto:|tel:|sms:|/|#|\?|\.|[^:/?#]+([/?#]|$))", re.I)


def inline_html(value):
    """Plain text with a little inline formatting, line breaks kept."""
    text = str(value or "")
    if "<" in text or "&" in text:
        text = bleach.clean(text, tags=INLINE_TAGS, attributes=INLINE_ATTRS,
                            protocols=["http", "https", "mailto", "tel"], strip=True)
    else:
        text = str(escape(text))
    return Markup(text.replace("\n", "<br>"))


def css_value(value, default=""):
    """One CSS value. Anything that could close the declaration is refused."""
    value = str(value if value is not None else "").strip()
    if not value or len(value) > 300 or _BAD_CSS.search(value):
        return default
    return value


def url(value):
    value = str(value or "").strip()
    compact = re.sub(r"[\x00-\x20]", "", value)
    return value if compact and _SAFE_URL.match(compact) else ""


def css_url(value):
    """A URL safe to place inside url("...")."""
    return re.sub(r"[\"'()\\\s<>]", lambda m: "%%%02X" % ord(m.group()), url(value))


def style_block(css):
    """Custom CSS can't break out of its <style> element."""
    return re.sub(r"</\s*style", "", str(css or ""), flags=re.I)


def number(value, default=None, low=None, high=None):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    if value != value:
        return default
    if low is not None:
        value = max(low, value)
    if high is not None:
        value = min(high, value)
    return int(value) if value == int(value) else round(value, 4)
