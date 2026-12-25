"""Command palette (⌘K) search — jumps to any screen or content record."""

from flask import request, url_for, jsonify
from flask_login import current_user, login_required

from app.admin import admin_bp
from app.admin.registry import all_types
from app.cms import modules
from app.models import Role


@admin_bp.route("/api/palette")
@login_required
def palette():
    term = request.args.get("q", "").strip().lower()
    commands = []
    types = [(k, t) for k, t in all_types().items() if modules.type_on(k)]

    for key, content_type in types:
        commands.append({"label": "Go to %s" % content_type.plural, "hint": "Content",
                          "url": url_for("admin.content_list", type_key=key)})
        commands.append({"label": "New %s" % content_type.label.lower(), "hint": "Create",
                          "url": url_for("admin.content_new", type_key=key)})

    for label, endpoint in [
        ("Edit site", "admin.builder"), ("Dashboard", "admin.dashboard"), ("Analytics", "admin.analytics"),
        ("Media library", "admin.media"), ("Inbox", "admin.inbox"),
        ("Site health", "admin.health"), ("Redirects", "admin.redirects"),
        ("Navigation", "admin.navigation"), ("Audit log", "admin.audit"),
        ("Users", "admin.users"), ("Site settings", "admin.settings"),
        ("My account", "admin.account"),
    ]:
        commands.append({"label": label, "hint": "Navigate", "url": url_for(endpoint)})

    if current_user.can_manage_settings:
        commands.append({"label": "Content types", "hint": "Navigate", "url": url_for("admin.kinds")})

    if current_user.role == Role.SUPER_ADMIN:
        commands.append({"label": "Backups", "hint": "Navigate", "url": url_for("admin.backups")})

    if term:
        for key, content_type in types:
            title_col = getattr(content_type.model, content_type.title_field)
            for item in content_type.query().filter(title_col.ilike("%{}%".format(term))).limit(5).all():
                commands.append({
                    "label": content_type.display_name(item),
                    "hint": content_type.label,
                    "url": url_for("admin.content_edit", type_key=key, item_id=item.id),
                })
        commands = [c for c in commands if term in c["label"].lower() or term in c["hint"].lower()]

    return jsonify(commands[:24])
