"""First-party analytics dashboard."""

from datetime import datetime, timedelta

from flask import render_template, request
from flask_login import login_required
from sqlalchemy import func

from app.extensions import db
from app.models import PageView, SearchQuery, Visitor
from app.admin import admin_bp


@admin_bp.route("/analytics")
@login_required
def analytics():
    days = int(request.args.get("days", 30))
    since = datetime.utcnow() - timedelta(days=days)
    previous_since = since - timedelta(days=days)

    def count_views(start, end=None):
        query = PageView.query.filter(PageView.created_at >= start)
        if end:
            query = query.filter(PageView.created_at < end)
        return query.count()

    current_views = count_views(since)
    previous_views = count_views(previous_since, since)
    delta = None
    if previous_views:
        delta = round((current_views - previous_views) / previous_views * 100)

    daily = (
        db.session.query(func.date(PageView.created_at).label("day"), func.count(PageView.id))
        .filter(PageView.created_at >= since).group_by("day").order_by("day").all()
    )
    countries = (
        db.session.query(PageView.country, func.count(PageView.id))
        .filter(PageView.created_at >= since, PageView.country != "")
        .group_by(PageView.country).order_by(func.count(PageView.id).desc()).limit(10).all()
    )
    devices = (
        db.session.query(PageView.device_type, func.count(PageView.id))
        .filter(PageView.created_at >= since).group_by(PageView.device_type).all()
    )
    browsers = (
        db.session.query(PageView.browser, func.count(PageView.id))
        .filter(PageView.created_at >= since).group_by(PageView.browser)
        .order_by(func.count(PageView.id).desc()).limit(8).all()
    )
    referrers = (
        db.session.query(PageView.referrer, func.count(PageView.id))
        .filter(PageView.created_at >= since, PageView.referrer != "")
        .group_by(PageView.referrer).order_by(func.count(PageView.id).desc()).limit(10).all()
    )
    top_pages = (
        db.session.query(PageView.path, func.count(PageView.id))
        .filter(PageView.created_at >= since).group_by(PageView.path)
        .order_by(func.count(PageView.id).desc()).limit(12).all()
    )
    searches = (
        db.session.query(SearchQuery.term, func.count(SearchQuery.id), func.max(SearchQuery.result_count))
        .filter(SearchQuery.created_at >= since).group_by(SearchQuery.term)
        .order_by(func.count(SearchQuery.id).desc()).limit(12).all()
    )
    zero_results = (
        SearchQuery.query.filter(SearchQuery.created_at >= since, SearchQuery.result_count == 0)
        .order_by(SearchQuery.created_at.desc()).limit(10).all()
    )
    new_returning = (
        db.session.query(
            func.sum(func.cast(Visitor.visit_count == 1, db.Integer)),
            func.sum(func.cast(Visitor.visit_count > 1, db.Integer)),
        ).filter(Visitor.first_seen_at >= since).first()
    )

    return render_template(
        "admin/analytics.html",
        days=days, current_views=current_views, previous_views=previous_views, delta=delta,
        visitors=Visitor.query.filter(Visitor.last_seen_at >= since).count(),
        daily=[(str(d), c) for d, c in daily],
        countries=countries, devices=devices, browsers=browsers, referrers=referrers,
        top_pages=top_pages, searches=searches, zero_results=zero_results,
        new_visitors=(new_returning[0] or 0) if new_returning else 0,
        returning_visitors=(new_returning[1] or 0) if new_returning else 0,
    )
