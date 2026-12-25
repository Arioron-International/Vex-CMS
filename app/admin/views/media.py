"""Media library: uploads, URL references, and the inline single-file
upload endpoint used by every image field across the admin."""

from flask import render_template, redirect, url_for, request, flash, abort, jsonify
from flask_login import login_required, current_user
from sqlalchemy import or_

from app.extensions import db
from app.models import MediaAsset
from app.admin import admin_bp
from app.admin import services
from app.admin.uploads import save_upload, UploadRejected


@admin_bp.route("/media", methods=["GET", "POST"])
@login_required
def media():
    if request.method == "POST":
        files = [f for f in request.files.getlist("files") if f and f.filename]
        url = request.form.get("url", "").strip()

        if files:
            added, duplicates, rejected = 0, 0, []
            for file_storage in files:
                try:
                    asset, is_new = save_upload(
                        file_storage, folder=request.form.get("folder", "").strip(),
                        uploaded_by_id=current_user.id,
                    )
                except UploadRejected as exc:
                    rejected.append(f"{file_storage.filename}: {exc}")
                    continue
                if is_new:
                    added += 1
                    services.log("media_uploaded", "media", asset.id, asset.filename)
                else:
                    duplicates += 1
            if added:
                flash(f"Uploaded {added} file{'s' if added != 1 else ''}."
                      + (f" {duplicates} already existed and were skipped." if duplicates else ""),
                      "success")
            elif duplicates and not rejected:
                flash("Those files are already in the library.", "success")
            if rejected:
                flash(" ".join(rejected), "error")
        elif url:
            db.session.add(MediaAsset(
                filename=url.rsplit("/", 1)[-1], original_name=url.rsplit("/", 1)[-1],
                url=url, alt_text=request.form.get("alt_text", "").strip(),
                caption=request.form.get("caption", "").strip(),
                credit=request.form.get("credit", "").strip(),
                folder=request.form.get("folder", "").strip(),
                uploaded_by_id=current_user.id,
            ))
            services.log("media_added", "media", None, url)
            db.session.commit()
            flash("Media reference added.", "success")
        return redirect(url_for("admin.media"))

    term = request.args.get("q", "").strip()
    query = MediaAsset.query.order_by(MediaAsset.created_at.desc())
    if term:
        pattern = "%{}%".format(term)
        query = query.filter(or_(MediaAsset.filename.ilike(pattern),
                                  MediaAsset.alt_text.ilike(pattern),
                                  MediaAsset.tags.ilike(pattern)))
    return render_template("admin/media.html", assets=query.all(), term=term)


@admin_bp.route("/media/picker")
@login_required
def media_picker():
    """Backs the "Browse" picker on every image/gallery field — lets an
    editor reuse an asset already in the library instead of re-uploading."""
    term = request.args.get("q", "").strip()
    query = MediaAsset.query.order_by(MediaAsset.created_at.desc())
    if term:
        pattern = "%{}%".format(term)
        query = query.filter(or_(MediaAsset.filename.ilike(pattern),
                                  MediaAsset.alt_text.ilike(pattern),
                                  MediaAsset.tags.ilike(pattern)))
    assets = query.limit(200).all()
    return jsonify([
        {"id": a.id, "url": a.url, "filename": a.filename, "kind": a.kind, "alt_text": a.alt_text}
        for a in assets
    ])


@admin_bp.route("/media/upload", methods=["POST"])
@login_required
def media_upload():
    """Single-file upload used by inline image/media pickers on any editor
    field, and by the media library's drag-and-drop dropzone. Returns JSON
    so callers can fill in a URL field without leaving the page."""
    file_storage = request.files.get("file")
    try:
        asset, is_new = save_upload(file_storage, uploaded_by_id=current_user.id)
    except UploadRejected as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    if is_new:
        services.log("media_uploaded", "media", asset.id, asset.filename)
    return jsonify({
        "ok": True, "id": asset.id, "url": asset.url, "filename": asset.filename,
        "kind": asset.kind, "size_label": asset.size_label,
    })


@admin_bp.route("/media/<int:asset_id>/update", methods=["POST"])
@login_required
def media_update(asset_id):
    asset = db.session.get(MediaAsset, asset_id) or abort(404)
    asset.alt_text = request.form.get("alt_text", "").strip()
    asset.caption = request.form.get("caption", "").strip()
    asset.credit = request.form.get("credit", "").strip()
    db.session.commit()
    flash("Media updated.", "success")
    return redirect(url_for("admin.media"))


@admin_bp.route("/media/<int:asset_id>/delete", methods=["POST"])
@login_required
def media_delete(asset_id):
    asset = db.session.get(MediaAsset, asset_id) or abort(404)
    services.log("media_deleted", "media", asset_id, asset.filename)
    db.session.delete(asset)
    db.session.commit()
    flash("Media removed.", "success")
    return redirect(url_for("admin.media"))
