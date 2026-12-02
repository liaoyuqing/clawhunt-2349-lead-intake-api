"""HMAC-SHA256 request signing verification.

Signature = HMAC-SHA256(secret, timestamp + raw_body). The timestamp and body
are joined with no separator, so the digest covers both the clock value and
the exact bytes the caller sent.
"""

from __future__ import annotations

import hashlib
import hmac
import time


class SignatureError(Exception):
    """Raised when a signed request cannot be trusted."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def compute_signature(secret: str, timestamp: str, body: bytes) -> str:
    mac = hmac.new(secret.encode("utf-8"), digestmod=hashlib.sha256)
    mac.update(timestamp.encode("utf-8"))
    mac.update(body)
    return mac.hexdigest()


def verify_request(
    *,
    channel_key: str | None,
    timestamp: str | None,
    signature: str | None,
    body: bytes,
    channels: dict,
    max_skew_seconds: int,
    now: float | None = None,
) -> str:
    """Validate signature + timestamp skew and return the resolved channel key.

    Raises SignatureError with a reason code:
      missing_headers, unknown_channel, bad_timestamp, timestamp_skew, bad_signature
    """
    if not channel_key or not timestamp or not signature:
        raise SignatureError("missing_headers")
    secret = channels.get(channel_key)
    if not secret:
        raise SignatureError("unknown_channel")
    try:
        ts_value = int(str(timestamp).strip())
    except (TypeError, ValueError):
        raise SignatureError("bad_timestamp")
    current = time.time() if now is None else now
    if abs(current - ts_value) > max_skew_seconds:
        raise SignatureError("timestamp_skew")
    expected = compute_signature(secret, str(timestamp), body)
    if not hmac.compare_digest(expected, str(signature).strip().lower()):
        raise SignatureError("bad_signature")
    return channel_key
