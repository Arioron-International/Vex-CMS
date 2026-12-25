"""Contact form submissions and job applications."""

from flask import render_template, redirect, request, url_for, flash, abort
from flask_login import login_required

from app.extensions import db
from app.models import FormSubmission, JobApplication
from app.admin import admin_bp


@admin_bp.route("/inbox")
@login_required
def inbox():
    submissions = FormSubmission.query.order_by(FormSubmission.created_at.desc()).all()
    # Each form by its latest name, newest first.
    names, counts = {}, {}
    for s in submissions:
        names.setdefault(s.form_key, "Contact" if s.form_key == "contact" else (s.payload or {}).get("form") or "Form")
        counts[s.form_key] = counts.get(s.form_key, 0) + 1
    chosen = request.args.get("form", "")
    return render_template(
        "admin/inbox.html", names=names, counts=counts, chosen=chosen if chosen in names else "",
        submissions=[s for s in submissions if chosen not in names or s.form_key == chosen],
        applications=JobApplication.query.order_by(JobApplication.created_at.desc()).all(),
    )


@admin_bp.route("/inbox/<int:submission_id>/read", methods=["POST"])
@login_required
def inbox_read(submission_id):
    submission = db.session.get(FormSubmission, submission_id) or abort(404)
    submission.is_read = True
    db.session.commit()
    return redirect(url_for("admin.inbox", form=request.form.get("form") or None))


@admin_bp.route("/inbox/<int:submission_id>/delete", methods=["POST"])
@login_required
def inbox_delete(submission_id):
    submission = db.session.get(FormSubmission, submission_id) or abort(404)
    db.session.delete(submission)
    db.session.commit()
    flash("Message deleted.", "success")
    return redirect(url_for("admin.inbox", form=request.form.get("form") or None))
