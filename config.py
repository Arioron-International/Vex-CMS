"""Everything here can be set in the environment or in a .env file; see
.env.example. With nothing set, the site runs on SQLite in instance/."""

import os
import secrets

from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
DATA_DIR = os.path.abspath(os.environ.get("DATA_DIR") or os.path.join(BASE_DIR, "instance"))


def flag(name, default=False):
    value = os.environ.get(name, "").strip().lower()
    return default if not value else value in ("1", "true", "yes", "on")


def secret_key():
    """Made once per install and kept beside the data."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, "secret_key")
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
            handle.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    with open(path) as handle:
        return handle.read().strip()


def database_url():
    url = os.environ.get("DATABASE_URL") or "sqlite:///" + os.path.join(DATA_DIR, "site.db")
    # Name the installed driver: SQLAlchemy otherwise guesses, and versions differ.
    if url.startswith(("postgres://", "postgresql://")):
        url = "postgresql+psycopg2://" + url.split("://", 1)[1]
    return url


# What may be uploaded, and the type each is served as. Written out because
# Python's own list differs from one system to the next.
FILE_TYPES = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp",
    "avif": "image/avif", "svg": "image/svg+xml",
    "mp4": "video/mp4", "m4v": "video/mp4", "webm": "video/webm", "mov": "video/quicktime",
    "mp3": "audio/mpeg", "wav": "audio/wav", "ogg": "audio/ogg",
    "woff2": "font/woff2", "woff": "font/woff", "ttf": "font/ttf", "otf": "font/otf", "pdf": "application/pdf",
}


class Config:
    DATA_DIR = DATA_DIR
    SECRET_KEY = secret_key()
    SQLALCHEMY_DATABASE_URI = database_url()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SETUP_CODE = os.environ.get("SETUP_CODE", "").strip()
    # How many proxies in front of the app may be believed about the visitor's
    # address and https. 0 when the app faces the internet directly.
    PROXY_COUNT = int(os.environ.get("PROXY_COUNT") or 0)
    HTTPS_ONLY = flag("HTTPS_ONLY")

    SESSION_COOKIE_HTTPONLY = REMEMBER_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = REMEMBER_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = REMEMBER_COOKIE_SECURE = HTTPS_ONLY

    # "Listen to this" sends article text to Microsoft's voice service, so it
    # is off until someone turns it on. Needs: pip install edge-tts==7.4.2
    TTS_ENABLED = flag("TTS_ENABLED")

    GEOIP_DB_PATH = os.environ.get("GEOIP_DB_PATH") or os.path.join(DATA_DIR, "GeoLite2-City.mmdb")
    VISITOR_COOKIE_NAME = "vex_vid"
    VISITOR_COOKIE_MAX_AGE = 60 * 60 * 24 * 365

    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_MB") or 200) * 1024 * 1024
    ALLOWED_UPLOAD_EXTENSIONS = set(FILE_TYPES)
