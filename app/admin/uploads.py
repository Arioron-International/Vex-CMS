"""File upload handling for the media library.

File bytes are stored in the database, not on local disk. Disk storage is
per-machine — a file uploaded through one running instance of the app is
invisible to any other (a different server, a redeploy, this coding
sandbox's own preview). The database is the one thing every environment
already shares, so that's where the file itself lives; served back out
through /media/<id> rather than a static path.
"""

import hashlib
import re
from io import BytesIO

from flask import current_app, url_for
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models import MediaAsset
from config import FILE_TYPES

try:
    from PIL import Image
except ImportError:  # Pillow is a soft dependency — uploads still work without dimensions
    Image = None


class UploadRejected(Exception):
    pass


def _extension(filename):
    return (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()


def _sanitize_svg(raw):
    """Strip script tags and event-handler attributes from an uploaded SVG.

    SVG is XML that can carry <script> and onload/onclick handlers, so an
    uploaded SVG is otherwise a stored-XSS vector served from our own origin.
    """
    text = raw.decode("utf-8", errors="ignore")
    text = re.sub(r"<script\b.*?</script>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'\son\w+\s*=\s*"[^"]*"', "", text, flags=re.IGNORECASE)
    text = re.sub(r"\son\w+\s*=\s*'[^']*'", "", text, flags=re.IGNORECASE)
    text = re.sub(r"javascript:", "", text, flags=re.IGNORECASE)
    return text.encode("utf-8")


def save_upload(file_storage, folder="", uploaded_by_id=None):
    """Save a Werkzeug FileStorage into the database and record it as a
    MediaAsset.

    Returns the existing MediaAsset if this exact file was already uploaded
    (matched by checksum), otherwise creates and returns a new one.
    """
    if not file_storage or not file_storage.filename:
        raise UploadRejected("No file was sent.")

    original_name = file_storage.filename
    ext = _extension(original_name)
    allowed = current_app.config["ALLOWED_UPLOAD_EXTENSIONS"]
    if ext not in allowed:
        raise UploadRejected(
            f'"{ext or "unknown"}" files aren\'t allowed. Allowed types: {", ".join(sorted(allowed))}.'
        )

    raw = file_storage.read()
    if not raw:
        raise UploadRejected("The file is empty.")

    checksum = hashlib.sha256(raw).hexdigest()
    existing = MediaAsset.query.filter_by(checksum=checksum).first()
    if existing:
        return existing, False

    if ext == "svg":
        raw = _sanitize_svg(raw)

    width = height = None
    if Image is not None and ext in {"jpg", "jpeg", "png", "gif", "webp", "avif"}:
        try:
            with Image.open(BytesIO(raw)) as img:
                width, height = img.size
        except Exception:
            pass

    asset = MediaAsset(
        filename=secure_filename(original_name) or f"upload.{ext}",
        original_name=original_name,
        url="",  # filled in once the row has an id — see below
        data=raw,
        mime_type=FILE_TYPES[ext],
        byte_size=len(raw),
        width=width,
        height=height,
        folder=folder,
        checksum=checksum,
        uploaded_by_id=uploaded_by_id,
    )
    db.session.add(asset)
    db.session.flush()  # assigns asset.id without ending the transaction
    asset.url = url_for("public.media_file", asset_id=asset.id)
    db.session.commit()
    return asset, True
