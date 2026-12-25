"""Server-side "listen to this" audio.

Browser speech synthesis (window.speechSynthesis) turned out to be a dead
end for this: voice quality is whatever happens to be installed on the
visitor's device (often flat and robotic), and Chrome has a long-standing
bug where pause()/resume() silently stops working on any utterance over
~15 seconds. Generating a real audio file server-side sidesteps both —
playback is a normal HTML5 <audio> element, so pause is just pause.

Voices come from Microsoft Edge's "Read Aloud" neural TTS service via the
`edge-tts` package: free, no API key, genuinely natural-sounding neural
voices. It's an unofficial client for a Microsoft consumer feature rather
than a published API with a support contract, so treat generation failures
as routine (the route below does) rather than something to alert on.
"""

import asyncio
import hashlib
import re
import threading

import bleach

from app.public.filters import render_body

VOICE = "en-US-AndrewNeural"  # warm, soft-pitched male neural voice

_BLOCK_CLOSE_RE = re.compile(r"</(p|div|li|h[1-6]|blockquote|tr|figcaption)>", re.IGNORECASE)
_BREAK_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_REPEATED_STOPS_RE = re.compile(r"(\.\s*){2,}")


def extract_speech_text(title, lede, body_markdown):
    """Title + standfirst/abstract + body, as plain text with a full stop
    inserted at each block boundary so paragraphs don't run together once
    tags are stripped."""
    html = str(render_body(body_markdown)) if body_markdown else ""
    html = _BLOCK_CLOSE_RE.sub(". ", html)
    html = _BREAK_RE.sub(". ", html)
    body_text = bleach.clean(html, tags=[], strip=True)

    parts = [p.strip() for p in (title, lede, body_text) if p and p.strip()]
    text = ". ".join(parts)
    text = _WHITESPACE_RE.sub(" ", text)
    text = _REPEATED_STOPS_RE.sub(". ", text)
    return text.strip()


def checksum_for(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_SENTENCE_RE = re.compile(r"[^.!?]+[.!?]+(?:\s+|$)|[^.!?]+$")
_REQUEST_MAX_CHARS = 320   # per-call size that stayed reliable against the
                           # free endpoint in testing — longer single
                           # requests were observed to hang indefinitely
                           # (no error, just no response) rather than fail
_REQUEST_TIMEOUT = 20      # seconds — a hard ceiling so a stalled call
                           # fails loudly instead of blocking forever
_REQUEST_RETRIES = 2       # a stall looked intermittent in testing — retry
                           # a couple of times before giving up on a chunk


def _text_chunks(text, max_len=_REQUEST_MAX_CHARS):
    if len(text) <= max_len:
        return [text]
    sentences = _SENTENCE_RE.findall(text) or [text]
    chunks, current = [], ""
    for sentence in sentences:
        if current and len(current) + len(sentence) > max_len:
            chunks.append(current.strip())
            current = sentence
        else:
            current += sentence
    if current.strip():
        chunks.append(current.strip())
    return chunks


def _synthesize_chunk(text, voice):
    import edge_tts  # imported lazily so a server that hasn't installed the
                      # optional dependency yet still boots; this route just
                      # 503s until `pip install -r requirements.txt` runs.

    async def _run():
        communicate = edge_tts.Communicate(text, voice)
        data = bytearray()
        async for piece in communicate.stream():
            if piece["type"] == "audio":
                data.extend(piece["data"])
        return bytes(data)

    async def _run_with_timeout():
        return await asyncio.wait_for(_run(), timeout=_REQUEST_TIMEOUT)

    return asyncio.run(_run_with_timeout())


def synthesize(text, voice=VOICE):
    """Blocking call that returns MP3 bytes. Raises on failure — callers
    decide how to present that to the visitor.

    Long single requests to the free endpoint were observed to hang rather
    than error, so anything over a few hundred characters is split at
    sentence boundaries and synthesized in separate calls, then the MP3
    bytes are concatenated — a small quality tradeoff (a faint seam between
    segments) for actually finishing. Each call gets a couple of retries
    since a stall looked intermittent rather than reproducible in testing."""
    audio = bytearray()
    for chunk in _text_chunks(text):
        last_error = None
        for attempt in range(_REQUEST_RETRIES):
            try:
                audio.extend(_synthesize_chunk(chunk, voice))
                last_error = None
                break
            except Exception as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
    return bytes(audio)


_LEDE_FIELDS = {"standfirst", "abstract"}


def ensure_tts_audio(instance):
    """Generate audio for a piece of content once, the moment it's
    published, so a visitor is never the one waiting on it. Deliberately a
    one-shot: once `tts_audio` is set it's kept forever, even if the piece
    is edited later — a stable voice track beats silently re-reading a
    tweaked article as if nothing changed. Never raises: publishing must
    succeed whether or not the free voice service is reachable right now.
    """
    if not hasattr(instance, "tts_audio") or instance.tts_audio:
        return

    lede = ""
    for field in _LEDE_FIELDS:
        value = getattr(instance, field, None)
        if value:
            lede = value
            break

    text = extract_speech_text(instance.title, lede, instance.body)
    if not text:
        return

    try:
        instance.tts_audio = synthesize(text)
        instance.tts_checksum = checksum_for(text)
    except Exception:
        pass


def schedule_tts_generation(app, model, item_id):
    """Kick off ensure_tts_audio in a background thread instead of inline.

    A long article chunked into many sub-300-character requests against the
    free endpoint (see synthesize()) can take minutes end to end — doing
    that inline in the publish request would hang the admin's browser tab
    and risk the request timing out at the web server before it ever
    finishes. This returns immediately; the audio shows up whenever
    generation completes, same as if the piece had been published earlier.
    """
    def _worker():
        with app.app_context():
            from app.extensions import db

            item = db.session.get(model, item_id)
            if not item:
                return
            ensure_tts_audio(item)
            db.session.commit()

    threading.Thread(target=_worker, daemon=True).start()
