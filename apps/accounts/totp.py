"""Time-based one-time codes for two-step sign-in (S15; RFC 6238 with SHA-1, 30 s, 6 digits).

Standard library only. Authenticator apps (Google Authenticator, Microsoft Authenticator and
others) read the `otpauth://` address from a QR code. A code from one step before or after now
is accepted, for clock drift; a step that was already used is refused.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP = 30
DIGITS = 6
ISSUER = "DC Catalog"
DRIFT = 1  # steps accepted either side of now


def new_secret() -> str:
    """A random 160-bit key as 32 base32 characters."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def _key(secret: str) -> bytes:
    cleaned = secret.replace(" ", "").upper()
    return base64.b32decode(cleaned + "=" * (-len(cleaned) % 8))


def hotp(key: bytes, counter: int, digits: int = DIGITS) -> str:
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 10**digits:0{digits}d}"


def step_at(at: float | None = None) -> int:
    return int((time.time() if at is None else at) // STEP)


def code(secret: str, at: float | None = None) -> str:
    """The code shown by an authenticator app at time `at` (now by default)."""
    return hotp(_key(secret), step_at(at))


def verify(secret: str, value: str, *, at: float | None = None, last_step: int | None = None):
    """The step the code belongs to, or None when it is wrong, too old or already used."""
    value = "".join(ch for ch in (value or "") if ch.isdigit())
    if len(value) != DIGITS or not secret:
        return None
    key = _key(secret)
    now = step_at(at)
    for step in range(now - DRIFT, now + DRIFT + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(hotp(key, step), value):
            return step
    return None


def provisioning_uri(secret: str, username: str) -> str:
    """The `otpauth://` address an authenticator app reads from the QR code."""
    label = f"{quote(ISSUER)}:{quote(username)}"
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(ISSUER)}"


def grouped(secret: str) -> str:
    """The key written out in groups of four, for typing it into an app by hand."""
    return " ".join(secret[i : i + 4] for i in range(0, len(secret), 4))
