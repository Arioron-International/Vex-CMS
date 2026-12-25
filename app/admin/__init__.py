"""Admin blueprint.

`admin_bp` is defined here rather than in one of the view modules so every
view module can import it the same way (`from app.admin import admin_bp`)
without one of them being special. The view modules are imported for their
side effect of registering routes on that blueprint — nothing in this file
calls them directly, so don't remove the import even though it looks unused.
"""

from flask import Blueprint

admin_bp = Blueprint("admin", __name__, template_folder="../templates/admin")

from app.admin.views import (  # noqa: E402,F401 — registers routes on admin_bp
    dashboard, content, media, inbox, analytics, health, redirects,
    navigation, audit, users, settings, palette, builder, backups, two_step, kinds,
)
