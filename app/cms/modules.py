"""Optional features. A site switches on what it needs; the rest has no pages,
no admin screens and no sections in the picker. Nothing is deleted when a
feature is switched off, so it can be switched back on."""

from flask import g, has_app_context

# key: (name, what it adds, content types, pages in the editor, view functions)
MODULES = {
    "news": ("News or blog", "Articles with categories and authors, at /news.", ("news", "categories"), ("news", "news_article"), ("news", "news_article")),
    "products": ("Products", "A page for each product, service or project, at /products.", ("products",), ("products", "product_detail"),
                 ("products", "product_detail")),
    "careers": ("Careers", "Open roles with an application form, at /careers.", ("jobs",), ("careers", "job_detail"), ("careers", "job_detail")),
    "research": ("Research", "Papers with authors and results, at /research.", ("research",), ("research", "research_detail"),
                 ("research", "research_detail")),
    "brands": ("Companies", "A page for each company, brand or division, at /companies.", ("brands",), ("brands", "brand_detail"),
               ("brands", "brand_detail")),
    "facts": ("People and proof", "Team, timeline, clients and figures, for use in sections.", ("people", "milestones", "clients", "metrics"), (), ()),
}
TYPES = {kind: key for key, spec in MODULES.items() for kind in spec[2]}
PAGES = {page: key for key, spec in MODULES.items() for page in spec[3]}
ENDPOINTS = {view: key for key, spec in MODULES.items() for view in spec[4]}
DOCUMENT = "engine"


def enabled():
    if not has_app_context():
        return set(MODULES)
    if "cms_modules" not in g:
        from app.models import SiteDocument
        doc = SiteDocument.query.filter_by(key=DOCUMENT).first()
        chosen = (doc.published or {}).get("modules") if doc else None
        g.cms_modules = set(MODULES) if chosen is None else set(chosen) & set(MODULES)
    return g.cms_modules


def save(keys, **extra):
    """Does not commit."""
    from app.extensions import db
    from app.models import SiteDocument
    doc = SiteDocument.query.filter_by(key=DOCUMENT).first()
    if not doc:
        doc = SiteDocument(key=DOCUMENT)
        db.session.add(doc)
    doc.published = dict(doc.published or {}, modules=sorted(set(keys) & set(MODULES)), **extra)
    g.pop("cms_modules", None)


def type_on(kind):
    return kind not in TYPES or TYPES[kind] in enabled()


def page_on(page):
    return page not in PAGES or PAGES[page] in enabled()
