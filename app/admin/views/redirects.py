"""URL redirects, informed by 404 suggestions from Site Health."""

from flask import render_template, redirect, url_for, request, flash, abort
from flask_login import login_required

from app.extensions import db
from app.models import Redirect, NotFoundLog
from app.admin import admin_bp
from app.admin import services


@admin_bp.route("/redirects", methods=["GET", "POST"])
@login_required
def redirects():
    if request.method == "POST":
        source = request.form.get("source_path", "").strip()
        target = request.form.get("target_path", "").strip()
        if source and target:
            if not source.startswith("/"):
                source = "/" + source
            existing = Redirect.query.filter_by(source_path=source).first()
            if existing:
                existing.target_path = target
                existing.is_active = True
            else:
                db.session.add(Redirect(
                    source_path=source, target_path=target,
                    status_code=int(request.form.get("status_code", 301)),
                    note=request.form.get("note", "").strip(),
                ))
            services.log("redirect_saved", "redirect", None, "%s → %s" % (source, target))
            db.session.commit()
            flash("Redirect saved.", "success")
        else:
            flash("Both a source and a target path are required.", "error")
        return redirect(url_for("admin.redirects"))

    return render_template(
        "admin/redirects.html",
        items=Redirect.query.order_by(Redirect.created_at.desc()).all(),
        suggestions=NotFoundLog.query.order_by(NotFoundLog.hit_count.desc()).limit(10).all(),
    )


@admin_bp.route("/redirects/<int:redirect_id>/delete", methods=["POST"])
@login_required
def redirect_delete(redirect_id):
    item = db.session.get(Redirect, redirect_id) or abort(404)
    db.session.delete(item)
    db.session.commit()
    flash("Redirect removed.", "success")
    return redirect(url_for("admin.redirects"))
