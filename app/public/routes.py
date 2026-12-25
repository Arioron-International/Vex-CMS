import re

from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, abort,
    make_response, g, Response, current_app, jsonify,
)
from sqlalchemy import or_

from app.admin.registry import custom_types
from app.cms import art, forms, modules, sanitize, store
from config import FILE_TYPES
from app.cms.blocks import BLOCKS
from app.cms.data import data, live
from app.cms.render import render_page, words
from app.extensions import db
from app.models import (
    Brand, Article, ResearchPaper, Job, FormSubmission, JobApplication,
    SearchQuery, Product, MediaAsset, Page, Entry,
)
from app.models.mixins import truncate_text

public_bp = Blueprint("public", __name__, template_folder="../templates/public")


@public_bp.before_request
def _module_is_on():
    """A feature that is switched off has no pages."""
    module = modules.ENDPOINTS.get((request.endpoint or "").split(".")[-1])
    if module and module not in modules.enabled():
        abort(404)


# --------------------------------------------------------------------------
# Query helpers
# --------------------------------------------------------------------------

def live_brands():
    return live(Brand.query, Brand).order_by(Brand.sort_order)


def live_articles():
    return live(Article.query, Article).order_by(Article.published_at.desc())


def live_papers():
    return live(ResearchPaper.query, ResearchPaper).order_by(ResearchPaper.published_at.desc())


def live_jobs():
    return live(Job.query, Job).order_by(Job.sort_order, Job.title)


def seo(item, og_type="website"):
    """A record's own metadata, in the shape render_page() expects."""
    return {"title": item.seo_title, "description": item.seo_description, "robots": item.robots_content,
            "canonical": item.seo_canonical, "og_image": item.seo_image, "og_type": og_type}


# --------------------------------------------------------------------------
# Pages. What each one shows is decided by its sections (app/cms/pages.py and
# whatever has been changed in the editor), not here.
# --------------------------------------------------------------------------

@public_bp.route("/")
def home():
    return render_page("home")


@public_bp.route("/companies")
def brands():
    return render_page("brands")


@public_bp.route("/companies/<slug>")
def brand_detail(slug):
    brand = live_brands().filter(Brand.slug == slug).first_or_404()
    g.view_content = ("brand", brand.id)
    return render_page("brand_detail", slug, brand=brand, record=brand, tokens={"name": brand.name},
                       **seo(brand, "profile"))


@public_bp.route("/products")
def products():
    return render_page("products")


@public_bp.route("/products/<slug>")
def product_detail(slug):
    product = Product.query.filter_by(slug=slug, is_active=True).first_or_404()
    g.view_content = ("product", product.id)
    company = product.brand.name if product.brand else store.site().site_name
    return render_page("product_detail", slug, product=product, record=product,
                       tokens={"name": product.name, "company": company}, **seo(product, "product"))


@public_bp.route("/research")
def research():
    return render_page("research")


@public_bp.route("/research/<slug>")
def research_detail(slug):
    paper = live_papers().filter(ResearchPaper.slug == slug).first_or_404()
    g.view_content = ("research", paper.id)
    return render_page("research_detail", slug, paper=paper, tokens={"name": paper.title}, **seo(paper, "article"))


@public_bp.route("/news")
def news():
    return render_page("news")


@public_bp.route("/news/<slug>")
def news_article(slug):
    article = live_articles().filter(Article.slug == slug).first_or_404()
    ordered = data.articles
    index = next((i for i, a in enumerate(ordered) if a.id == article.id), None)
    g.view_content = ("article", article.id)
    return render_page(
        "news_article", slug, article=article, tokens={"name": article.title},
        previous_article=ordered[index + 1] if index is not None and index + 1 < len(ordered) else None,
        next_article=ordered[index - 1] if index else None, **seo(article, "article"),
    )


@public_bp.route("/about")
def company():
    return render_page("company", description=truncate_text(store.record_value(store.site(), "about_body"), 180))


@public_bp.route("/careers")
def careers():
    return render_page("careers")


@public_bp.route("/careers/<slug>", methods=["GET", "POST"])
def job_detail(slug):
    job = live_jobs().filter(Job.slug == slug).first_or_404()

    if request.method == "POST":
        name = request.form.get("name", "").strip()[:160]
        email = request.form.get("email", "").strip()[:200]
        if not name or not email:
            flash(words("flash.apply_missing"), "error")
        else:
            db.session.add(JobApplication(
                job_id=job.id, name=name, email=email,
                portfolio_url=request.form.get("portfolio_url", "").strip()[:500],
                message=request.form.get("message", "").strip()[:20000],
            ))
            db.session.commit()
            flash(words("flash.apply_ok"), "success")
            return redirect(url_for("public.job_detail", slug=slug))

    details = seo(job)
    details["title"] = "%s — Careers" % details["title"]
    return render_page("job_detail", slug, job=job, tokens={"name": job.title}, **details)


CONTACT_FIELDS = {"name": 160, "email": 200, "organisation": 200, "subject": 300, "enquiry_type": 120, "message": 20000}


@public_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        # Honeypot — bots fill hidden fields, people do not.
        if request.form.get("website", ""):
            flash(words("flash.contact_ok"), "success")
            return redirect(url_for("public.contact"))

        values = {key: request.form.get(key, "").strip()[:limit] for key, limit in CONTACT_FIELDS.items()}
        # Fields added in the editor are kept alongside the standard ones.
        extra = {key[:40]: value.strip()[:5000] for key, value in list(request.form.items())[:40]
                 if key not in CONTACT_FIELDS and key not in ("csrf_token", "website") and value.strip()}

        # A booking form, say, can make the message optional and ask for a date instead.
        empty = "message" in request.form and not values["message"] and not extra
        if not values["name"] or not values["email"] or empty:
            flash(words("flash.contact_missing"), "error")
        else:
            db.session.add(FormSubmission(form_key="contact", payload=extra, **values))
            db.session.commit()
            flash(words("flash.contact_ok"), "success")
            return redirect(url_for("public.contact"))

    return render_page("contact")


@public_bp.route("/_send", methods=["POST"])
def form_send():
    """Answers to any form made in the editor (app/cms/forms.py)."""
    wants_json = request.accept_mimetypes.best == "application/json"
    back = forms.back(request.form.get("back"))

    def refuse(message, status, fields=None):
        if wants_json:
            return jsonify({"error": message, "fields": fields or {}}), status
        flash(message, "error")
        return redirect(back)

    block = forms.find(request.form.get("page", ""), request.form.get("form", ""))
    if not block:
        return refuse(words("form.failed"), 404)
    answers, problems, who = forms.read(block, request.form)
    props = dict({f["key"]: f["default"] for f in BLOCKS["form"]["fields"]}, **{k: v for k, v in (block.get("props") or {}).items() if v is not None})
    # Honeypot: bots fill hidden fields, people do not. They hear it worked.
    if not request.form.get("website"):
        if problems:
            return refuse(words("form.check"), 422, {name: words(key) for name, key in problems.items()})
        if not answers:
            return refuse(words("form.required"), 422)
        if forms.too_many():
            return refuse(words("form.many"), 429)
        db.session.add(FormSubmission(
            form_key=block["id"][:60], name=who["name"][:160], email=who["email"][:200], subject=request.form.get("about", "").strip()[:300],
            payload={"form": forms.plain(props["name"])[:120] or "Form", "page": back[:300], "answers": answers}))
        db.session.commit()

    go = sanitize.url(props["go"]) if props["then"] == "page" else ""
    if wants_json:
        return jsonify({"go": go, "html": str(sanitize.inline_html(props["thanks"]))})
    if not go:
        flash(forms.plain(props["thanks"]), "success")
    return redirect(go or back)


@public_bp.route("/search")
def search():
    term = request.args.get("q", "").strip()
    results = []

    if term:
        pattern = "%{}%".format(term)
        on = modules.enabled()

        for brand in live_brands().filter(or_(
            Brand.name.ilike(pattern), Brand.descriptor.ilike(pattern),
            Brand.introduction.ilike(pattern), Brand.overview.ilike(pattern),
        )).all() if "brands" in on else []:
            results.append({
                "kind": words("kind.company"), "title": brand.name, "summary": brand.descriptor,
                "url": url_for("public.brand_detail", slug=brand.slug), "date": None,
            })

        for paper in live_papers().filter(or_(
            ResearchPaper.title.ilike(pattern), ResearchPaper.abstract.ilike(pattern),
            ResearchPaper.body.ilike(pattern), ResearchPaper.topic.ilike(pattern),
        )).all() if "research" in on else []:
            results.append({
                "kind": words("kind.research"), "title": paper.title, "summary": paper.abstract,
                "url": url_for("public.research_detail", slug=paper.slug),
                "date": paper.published_at,
            })

        for article in live_articles().filter(or_(
            Article.title.ilike(pattern), Article.standfirst.ilike(pattern),
            Article.body.ilike(pattern),
        )).all() if "news" in on else []:
            results.append({
                "kind": words("kind.news"), "title": article.title, "summary": article.standfirst,
                "url": url_for("public.news_article", slug=article.slug),
                "date": article.published_at,
            })

        for job in live_jobs().filter(or_(
            Job.title.ilike(pattern), Job.summary.ilike(pattern),
            Job.department.ilike(pattern), Job.description.ilike(pattern),
        )).all() if "careers" in on else []:
            results.append({
                "kind": words("kind.careers"), "title": job.title, "summary": job.summary,
                "url": url_for("public.job_detail", slug=job.slug), "date": None,
            })

        for product in Product.query.filter_by(is_active=True).filter(or_(
            Product.name.ilike(pattern), Product.tagline.ilike(pattern),
            Product.summary.ilike(pattern), Product.body.ilike(pattern),
        )).all() if "products" in on else []:
            results.append({
                "kind": words("kind.product"), "title": product.name, "summary": product.tagline,
                "url": url_for("public.product_detail", slug=product.slug), "date": None,
            })

        for content_type in custom_types():
            if content_type.custom.has_pages:
                for found in live(content_type.query(), Entry).filter(Entry.search_text.ilike(pattern)).order_by(Entry.id.desc()).limit(200):
                    results.append({"kind": content_type.label, "title": found.title, "summary": found.seo_description,
                                    "url": content_type.url(found), "date": None})

        db.session.add(SearchQuery(term=term[:300], result_count=len(results)))
        db.session.commit()

    return render_page("search", title="%s — Search" % term if term else "Search", robots="noindex, follow",
                       term=term, results=results, tokens={"term": term, "count": len(results)})


@public_bp.route("/privacy")
def privacy():
    return render_page("privacy")


@public_bp.route("/terms")
def terms():
    return render_page("terms")


@public_bp.route("/_message/<code>")
def message_page(code):
    """The error pages at a visitable address, for the editor only."""
    if not store.mode() or code not in ("403", "404", "500"):
        abort(404)
    return render_page(code, robots="noindex, follow")


def type_at(address):
    """The content type whose pages are at an address, and whether it has
    moved away from there since."""
    with_pages = [t for t in custom_types() if t.custom.has_pages]
    for content_type in with_pages:
        if content_type.custom.address == address:
            return content_type, False
    for content_type in with_pages:
        if address in (content_type.custom.old_addresses or []):
            return content_type, True
    abort(404)


@public_bp.route("/<address>/<slug>")
def entry(address, slug):
    """One entry of a content type made in the dashboard."""
    content_type, moved = type_at(address)
    query = content_type.query().filter(Entry.slug == slug)
    found = (query if store.mode() else live(query, Entry)).first_or_404()
    if moved:
        return redirect(content_type.url(found), 301)
    g.view_content = (content_type.key[:40], found.id)
    return render_page(content_type.key + "_detail", slug, entry=found, tokens={"name": found.title}, **seo(found, "article"))


@public_bp.route("/<slug>")
def custom_page(slug):
    """Pages created in the editor, and the list page of a content type made in the dashboard."""
    query = Page.query.filter_by(slug=slug)
    page = (query if store.mode() else live(query, Page)).first()
    if not page:
        content_type, moved = type_at(slug)
        if moved:
            return redirect(url_for("public.custom_page", slug=content_type.custom.address), 301)
        return render_page(content_type.key, tokens={"name": content_type.plural})
    g.view_content = ("page", page.id)
    return render_page("p%d" % page.id, page_record=page, tokens={"name": page.title}, **seo(page))


# --------------------------------------------------------------------------
# Media — served from the database, not disk (see app/admin/uploads.py)
# --------------------------------------------------------------------------

@public_bp.route("/media/<int:asset_id>")
def media_file(asset_id):
    asset = db.session.get(MediaAsset, asset_id) or abort(404)
    if not asset.data:
        abort(404)
    # The type comes from the checked file extension, never from the uploader.
    kind = FILE_TYPES.get((asset.filename or "").rsplit(".", 1)[-1].lower(), "application/octet-stream")
    response = Response(asset.data, mimetype=kind)
    if kind == "image/svg+xml":
        response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    if asset.checksum:
        response.set_etag(asset.checksum)
    return response.make_conditional(request)


@public_bp.route("/art/<style>/<seed>.svg")
def art_file(style, seed):
    if style not in art.DRAW or not re.fullmatch(r"[\w-]{1,24}", seed):
        abort(404)
    response = Response(art.file(style, seed), mimetype="image/svg+xml")
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


_TTS_SOURCES = {"article": Article, "research": ResearchPaper}


@public_bp.route("/media/tts/<kind>/<int:content_id>")
def tts_audio(kind, content_id):
    """Generated, cached "listen to this" audio — see app/public/tts.py.

    Normally already generated the moment the piece was published
    (ensure_tts_audio runs on publish); this only does the work itself as a
    fallback for content published before that existed. Once generated,
    audio is never regenerated — even if the piece is edited later."""
    from app.public.tts import ensure_tts_audio

    model = _TTS_SOURCES.get(kind)
    if not model or not current_app.config["TTS_ENABLED"]:
        abort(404)
    item = live(model.query, model).filter(model.id == content_id).first_or_404()

    if not item.tts_audio:
        ensure_tts_audio(item)
        if not item.tts_audio:
            return {"ok": False, "error": "Could not generate audio right now — try again shortly."}, 503
        db.session.commit()

    response = Response(item.tts_audio, mimetype="audio/mpeg")
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    if item.tts_checksum:
        response.set_etag(item.tts_checksum)
    return response.make_conditional(request)


# --------------------------------------------------------------------------
# Machine-readable
# --------------------------------------------------------------------------

@public_bp.route("/sitemap.xml")
def sitemap():
    on = modules.enabled()
    names = ["home", "company", "contact", "privacy", "terms"] + [n for n in ("brands", "products", "research", "news", "careers") if n in on]
    urls = [(url_for("public." + name, _external=True), None) for name in names]
    for brand in live_brands().all() if "brands" in on else []:
        if not brand.noindex:
            urls.append((url_for("public.brand_detail", slug=brand.slug, _external=True), brand.updated_at))
    for product in Product.query.filter_by(is_active=True).all() if "products" in on else []:
        urls.append((url_for("public.product_detail", slug=product.slug, _external=True), None))
    for paper in live_papers().all() if "research" in on else []:
        if not paper.noindex:
            urls.append((url_for("public.research_detail", slug=paper.slug, _external=True), paper.updated_at))
    for article in live_articles().all() if "news" in on else []:
        if not article.noindex:
            urls.append((url_for("public.news_article", slug=article.slug, _external=True), article.updated_at))
    for page in live(Page.query, Page).all():
        if not page.noindex:
            urls.append((url_for("public.custom_page", slug=page.slug, _external=True), page.updated_at))
    for content_type in custom_types():
        if content_type.custom.has_pages:
            urls.append((url_for("public.custom_page", slug=content_type.custom.address, _external=True), None))
            urls += [(url_for("public.entry", address=content_type.custom.address, slug=e.slug, _external=True), e.updated_at)
                     for e in live(content_type.query(), Entry) if not e.noindex]
    for job in live_jobs().all() if "careers" in on else []:
        if not job.noindex:
            urls.append((url_for("public.job_detail", slug=job.slug, _external=True), job.updated_at))

    response = make_response(render_template("public/sitemap.xml", urls=urls))
    response.headers["Content-Type"] = "application/xml"
    return response


@public_bp.route("/robots.txt")
def robots():
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin",
        "Sitemap: " + url_for("public.sitemap", _external=True),
    ]
    response = make_response("\n".join(lines))
    response.headers["Content-Type"] = "text/plain"
    return response
