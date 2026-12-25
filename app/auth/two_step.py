"""Two-step sign-in: six-digit codes from an authenticator app (RFC 6238),
and recovery codes for when the phone is lost. Every code works once."""

import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from urllib.parse import quote, urlencode

from sqlalchemy import or_

from app.models import AdminUser

STEP = 30
RECOVERY_CODES = 10


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret, step):
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    start = digest[-1] & 15
    return "%06d" % ((struct.unpack(">I", digest[start:start + 4])[0] & 0x7FFFFFFF) % 1000000)


def matching_step(secret, code):
    """The moment a code belongs to, or None. Allows for a clock that is
    half a minute out."""
    code = re.sub(r"\s", "", code)
    now = int(time.time()) // STEP
    for step in (now - 1, now, now + 1):
        if hmac.compare_digest(code_at(secret, step).encode(), code.encode()):
            return step
    return None


def address(secret, site_name, username):
    """What the QR code says."""
    issuer = site_name.replace(":", " ").strip() or "Vex CMS"
    return "otpauth://totp/%s:%s?%s" % (quote(issuer), quote(username), urlencode({"secret": secret, "issuer": issuer}, quote_via=quote))


def _hash(code):
    return hashlib.sha256(re.sub(r"[^0-9a-z]", "", code.lower()).encode()).hexdigest()


def new_recovery_codes(user):
    """Returns the codes, which are only ever shown now. Does not commit."""
    codes = [secrets.token_hex(6) for _ in range(RECOVERY_CODES)]
    user.recovery_codes = "\n".join(_hash(code) for code in codes)
    return ["-".join((code[:4], code[4:8], code[8:])) for code in codes]


def turn_on(user, secret, step):
    """Does not commit."""
    user.totp_secret, user.totp_last_step = secret, step
    return new_recovery_codes(user)


def turn_off(user):
    """Does not commit."""
    user.totp_secret, user.totp_last_step, user.recovery_codes = "", None, ""


def use(user, code):
    """Spend a code: "app", "recovery" or None. The database decides who was
    first, so the same code sent twice at once works once. Does not commit."""
    if not user.two_step_on:
        return None
    me = AdminUser.query.filter(AdminUser.id == user.id)
    step = matching_step(user.totp_secret, code)
    if step is not None:
        unused = or_(AdminUser.totp_last_step.is_(None), AdminUser.totp_last_step < step)
        return "app" if me.filter(unused).update({"totp_last_step": step}) else None
    left = (user.recovery_codes or "").split()
    if _hash(code) in left:
        rest = "\n".join(item for item in left if item != _hash(code))
        return "recovery" if me.filter(AdminUser.recovery_codes == user.recovery_codes).update({"recovery_codes": rest}) else None
    return None
