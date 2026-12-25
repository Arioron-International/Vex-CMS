"""Shared platform services: revisions, audit logging, workflow transitions."""

import hashlib
from datetime import datetime

from flask import request, current_app
from flask_login import current_user, login_user

from app.extensions import db
from app.models import Revision, AuditLog, Status


IGNORED_SNAPSHOT_FIELDS = {"_sa_instance_state"}


def snapshot(instance):
    """Serialise a model instance into a JSON-safe dict for revision storage."""
    data = {}
    for column in instance.__table__.columns:
        if isinstance(column.type, db.LargeBinary):  # recorded audio: not JSON, and megabytes
            continue
        value = getattr(instance, column.name, None)
        if isinstance(value, datetime):
            value = value.isoformat()
        data[column.name] = value
    return data


def record_revision(content_type, instance, label="", is_autosave=False):
    db.session.add(Revision(
        content_type=content_type,
        content_id=instance.id,
        data=snapshot(instance),
        label=label,
        is_autosave=is_autosave,
        author_id=getattr(current_user, "id", None),
    ))


def _ip_hash():
    # See the matching comment in app/analytics/tracking.py — ProxyFix
    # already resolves remote_addr from the trusted proxy hop.
    ip = request.remote_addr or request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if not ip:
        return ""
    return hashlib.sha256((current_app.config["SECRET_KEY"] + ip).encode("utf-8")).hexdigest()


def log(action, content_type="", content_id=None, summary=""):
    db.session.add(AuditLog(
        action=action,
        content_type=content_type,
        content_id=content_id,
        summary=summary,
        actor_id=getattr(current_user, "id", None),
        actor_name=getattr(current_user, "username", "system"),
        ip_hash=_ip_hash(),
    ))


def sign_out_others():
    """Sign this person out everywhere but here. Does not commit."""
    user = current_user._get_current_object()
    user.sign_out_everywhere()
    login_user(user, remember=True)


def schedule_tts_if_needed(instance):
    """Kick off background audio generation for a just-published item, if
    its content type supports it. A long article can take minutes to
    synthesize against the free voice endpoint (see app/public/tts.py) —
    far too slow to do inline in a request, so this only ever schedules a
    background thread and returns immediately."""
    if not current_app.config["TTS_ENABLED"]:
        return
    if not hasattr(instance, "tts_audio") or instance.tts_audio or not instance.id:
        return
    from app.public.tts import schedule_tts_generation
    schedule_tts_generation(current_app._get_current_object(), type(instance), instance.id)


def apply_transition(instance, new_status):
    """Move a content record through the editorial workflow, keeping
    published_at and scheduled_for consistent with the resulting state."""
    now = datetime.utcnow()
    previous = instance.status
    instance.status = new_status
    needs_tts = False

    if new_status == Status.PUBLISHED:
        if not instance.published_at:
            instance.published_at = now
        instance.scheduled_for = None
        needs_tts = previous != Status.PUBLISHED
    elif new_status == Status.SCHEDULED:
        if not instance.scheduled_for:
            instance.scheduled_for = now
    elif new_status == Status.ARCHIVED:
        pass

    if needs_tts:
        # Scheduled after this function returns and the caller commits —
        # see the call site in app/admin/views/content.py.
        instance._needs_tts = True

    return previous


def publish_due_content():
    """Promote scheduled content whose time has come, and retire anything
    past its expiry. Called on request so scheduling works without a
    separate worker process; a queue can take this over later."""
    from app.models import Article, ResearchPaper, Job, Brand, Page, Entry

    now = datetime.utcnow()
    changed = 0
    newly_published = []

    for model in (Article, ResearchPaper, Job, Brand, Page, Entry):
        due = model.query.filter(
            model.status == Status.SCHEDULED,
            model.scheduled_for.isnot(None),
            model.scheduled_for <= now,
        ).all()
        for item in due:
            item.status = Status.PUBLISHED
            item.published_at = item.scheduled_for or now
            item.scheduled_for = None
            newly_published.append(item)
            changed += 1

        expired = model.query.filter(
            model.status == Status.PUBLISHED,
            model.expires_at.isnot(None),
            model.expires_at <= now,
        ).all()
        for item in expired:
            item.status = Status.ARCHIVED
            changed += 1

    if changed:
        db.session.commit()
        for item in newly_published:
            schedule_tts_if_needed(item)
    return changed
