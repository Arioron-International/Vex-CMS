"""Template filters.

Body text is authored as real Markdown (headings, tables, code, lists,
blockquotes, links, images) and rendered server-side with python-markdown,
then sanitized with bleach before it ever reaches a template. Sanitizing
after rendering — not just trusting admin input — means a compromised
editor account can't inject a script tag into a published page.
"""

import bleach
import markdown as md_lib
from bleach.css_sanitizer import CSSSanitizer
from markupsafe import Markup

_MD = md_lib.Markdown(
    extensions=["extra", "sane_lists", "toc", "admonition"],
    output_format="html5",
)

ALLOWED_TAGS = [
    "p", "br", "hr",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "strong", "em", "b", "i", "u", "s", "del", "sub", "sup",
    "a", "img",
    "ul", "ol", "li",
    "blockquote", "code", "pre",
    "table", "thead", "tbody", "tr", "th", "td",
    "div", "span",
]
ALLOWED_ATTRS = {
    "a": ["href", "title", "rel", "target"],
    "img": ["src", "alt", "title", "loading"],
    "th": ["align", "style"],
    "td": ["align", "style"],
    "div": ["class"],
    "span": ["class"],
    "code": ["class"],
    "*": ["id"],
}

# python-markdown emits table alignment as inline `text-align`, not the
# `align` attribute — allow only that one property through.
_CSS_SANITIZER = CSSSanitizer(allowed_css_properties=["text-align"])


def render_body(text):
    """Markdown -> sanitized HTML5. Used for article, research and job bodies."""
    if not text:
        return Markup("")

    _MD.reset()
    html = _MD.convert(str(text))

    clean = bleach.clean(html, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRS,
                          css_sanitizer=_CSS_SANITIZER, strip=True)
    clean = bleach.linkify(clean, callbacks=[])
    return Markup(clean)


def register_filters(app):
    app.jinja_env.filters["render_body"] = render_body
