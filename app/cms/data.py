"""Managed content, loaded once per request and only when a section uses it,
so any section can be placed on any page."""

from datetime import datetime

from flask import g
from sqlalchemy import or_

from app.cms import modules
from app.models import (
    Article, Brand, Category, Client, Job, Metric, Milestone, NavigationItem, Person, Product, ResearchPaper, Status,
)


def live(query, model):
    """Published, not expired, and not scheduled ahead."""
    now = datetime.utcnow()
    return query.filter(
        model.status == Status.PUBLISHED,
        or_(model.published_at.is_(None), model.published_at <= now),
        or_(model.expires_at.is_(None), model.expires_at > now),
    )


_MODULE = {"brands": "brands", "articles": "news", "categories": "news", "papers": "research", "jobs": "careers", "products": "products",
           "people": "facts", "clients": "facts", "milestones": "facts", "metrics": "facts"}


def _once(name, load):
    cache = g.setdefault("cms_data", {})
    if name in _MODULE and _MODULE[name] not in modules.enabled():
        return []
    if name not in cache:
        cache[name] = load()
    return cache[name]


class Data:
    @property
    def brands(self):
        return _once("brands", lambda: live(Brand.query, Brand).order_by(Brand.sort_order).all())

    @property
    def articles(self):
        return _once("articles", lambda: live(Article.query, Article).order_by(Article.published_at.desc()).all())

    @property
    def papers(self):
        return _once("papers", lambda: live(ResearchPaper.query, ResearchPaper)
                     .order_by(ResearchPaper.published_at.desc()).all())

    @property
    def jobs(self):
        return _once("jobs", lambda: live(Job.query, Job).order_by(Job.sort_order, Job.title).all())

    @property
    def products(self):
        return _once("products", lambda: Product.query.filter_by(is_active=True).order_by(Product.sort_order).all())

    @property
    def leadership(self):
        return _once("people", lambda: Person.query.filter_by(is_leadership=True, is_active=True)
                     .order_by(Person.sort_order).all())

    @property
    def clients(self):
        return _once("clients", lambda: Client.query.filter_by(is_active=True).order_by(Client.sort_order).all())

    @property
    def milestones(self):
        return _once("milestones", lambda: Milestone.query.filter_by(is_active=True).order_by(Milestone.sort_order).all())

    @property
    def categories(self):
        return _once("categories", lambda: Category.query.filter_by(kind="news").order_by(Category.sort_order).all())

    def metrics(self, group):
        rows = _once("metrics", lambda: Metric.query.filter_by(is_active=True).order_by(Metric.sort_order).all())
        return [m for m in rows if m.group_key == group]

    @property
    def metric_groups(self):
        return _once("metric_groups", lambda: sorted(
            {"home", "infrastructure", "company"} | {row[0] for row in Metric.query.with_entities(Metric.group_key) if row[0]}))

    def scoped(self, rows, scope, context):
        """'all', 'company' (the one this page is about) or 'others'."""
        about = context.get("brand")
        if scope == "company" and about:
            return [r for r in rows if r.brand_id == about.id]
        if scope == "others":
            current = {id(context.get(k)) for k in ("brand", "product", "paper", "job", "article") if context.get(k)}
            return [r for r in rows if id(r) not in current]
        return rows

    def brand(self, slug):
        return next((b for b in self.brands if b.slug == slug), None)

    @property
    def footer_groups(self):
        def load():
            groups = []
            for item in (NavigationItem.query.filter_by(menu="footer", is_active=True)
                         .order_by(NavigationItem.sort_order).all()):
                group = next((x for x in groups if x["heading"] == item.group_label), None)
                if not group:
                    group = {"heading": item.group_label, "links": []}
                    groups.append(group)
                group["links"].append({"link": {"label": item.label, "url": item.url, "new": bool(item.opens_new_tab)}})
            return groups
        return _once("footer", load)


data = Data()


def options(name):
    if name == "listable":
        from app.cms.records import listable
        return [["", "Choose…"]] + listable()
    if name == "brands":
        return [["", "Choose for me"]] + [[b.slug, b.name] for b in data.brands]
    if name == "metric_groups":
        return [[k, k.replace("_", " ").capitalize()] for k in data.metric_groups]
    if name == "categories":
        return [["", "Every category"]] + [[c.slug, c.name] for c in data.categories]
    return []
