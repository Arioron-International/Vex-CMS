"""Admin accounts and roles — access to the content platform, not the
public-facing People directory (see people.py)."""

import hmac
import secrets
from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from app.extensions import db


class Role:
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    EDITOR = "editor"
    AUTHOR = "author"
    REVIEWER = "reviewer"
    RESEARCHER = "researcher"
    MEDIA_MANAGER = "media_manager"
    SEO_MANAGER = "seo_manager"
    ANALYST = "analyst"

    ALL = [SUPER_ADMIN, ADMIN, EDITOR, AUTHOR, REVIEWER, RESEARCHER,
           MEDIA_MANAGER, SEO_MANAGER, ANALYST]
    LABELS = {
        SUPER_ADMIN: "Super Administrator", ADMIN: "Administrator",
        EDITOR: "Editor", AUTHOR: "Author", REVIEWER: "Reviewer",
        RESEARCHER: "Researcher", MEDIA_MANAGER: "Media Manager",
        SEO_MANAGER: "SEO Manager", ANALYST: "Analyst",
    }

    # Who may move content into a live state.
    CAN_PUBLISH = {SUPER_ADMIN, ADMIN, EDITOR}
    CAN_MANAGE_USERS = {SUPER_ADMIN, ADMIN}
    CAN_MANAGE_SETTINGS = {SUPER_ADMIN, ADMIN}


class AdminUser(UserMixin, db.Model):
    __tablename__ = "admin_users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(200), default="")
    full_name = db.Column(db.String(160), default="")
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(32), default=Role.EDITOR)
    is_active_account = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login_at = db.Column(db.DateTime, nullable=True)
    # Two-step sign-in (app/auth/two_step.py). Recovery codes are hashed, one per line.
    totp_secret = db.Column(db.String(64), default="")
    totp_last_step = db.Column(db.Integer, nullable=True)
    recovery_codes = db.Column(db.Text, default="")
    # Part of every sign-in cookie, so changing it signs out every device.
    session_stamp = db.Column(db.String(32), default="")

    @property
    def is_active(self):
        return self.is_active_account is not False

    @property
    def two_step_on(self):
        return bool(self.totp_secret)

    def set_password(self, raw_password):
        self.password_hash = generate_password_hash(raw_password)
        self.sign_out_everywhere()

    def sign_out_everywhere(self):
        """Does not commit."""
        self.session_stamp = secrets.token_hex(16)

    def get_id(self):
        """What a sign-in cookie holds. Accounts from before the stamp existed
        have only the number, so an update signs nobody out."""
        return "%d.%s" % (self.id, self.session_stamp) if self.session_stamp else str(self.id)

    @staticmethod
    def from_cookie(value):
        number = str(value).split(".")[0]
        user = db.session.get(AdminUser, int(number)) if number.isdecimal() else None
        return user if user and user.is_active and hmac.compare_digest(user.get_id().encode(), str(value).encode()) else None

    def check_password(self, raw_password):
        return check_password_hash(self.password_hash, raw_password)

    @property
    def role_label(self):
        return Role.LABELS.get(self.role, self.role)

    @property
    def can_publish(self):
        return self.role in Role.CAN_PUBLISH

    @property
    def can_manage_users(self):
        return self.role in Role.CAN_MANAGE_USERS

    @property
    def can_manage_settings(self):
        return self.role in Role.CAN_MANAGE_SETTINGS

    @property
    def initials(self):
        source = (self.full_name or self.username or "?").split()
        return "".join(p[0] for p in source[:2]).upper()
