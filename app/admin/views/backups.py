"""Download the whole site as one file. Restoring is a command on the server
(manage.py restore), so a stolen sign-in cannot replace the site."""

import tempfile

from flask import abort, current_app, render_template, request, send_file
from flask_login import current_user, login_required

from app.admin import admin_bp, services
from app.extensions import db
from app.models import AuditLog, Role
from app.setup import backup


@admin_bp.route("/backups", methods=["GET", "POST"])
@login_required
def backups():
    # The file holds every password hash and message, so only the owner gets it.
    if current_user.role != Role.SUPER_ADMIN:
        abort(403)
    if request.method == "POST":
        name = backup.file_name()
        handle = tempfile.TemporaryFile(dir=current_app.instance_path)
        try:
            backup.write(handle)
            services.log("backup_downloaded", summary=name)
            db.session.commit()
        except Exception:
            handle.close()
            raise
        handle.seek(0)
        response = send_file(handle, mimetype="application/zip", as_attachment=True, download_name=name)
        response.headers["Cache-Control"] = "no-store"
        return response
    last = AuditLog.query.filter_by(action="backup_downloaded").order_by(AuditLog.created_at.desc()).first()
    return render_template("admin/backups.html", last=last)
