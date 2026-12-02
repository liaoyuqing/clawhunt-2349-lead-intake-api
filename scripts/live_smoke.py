"""Live-server smoke test: send real HTTP requests to a running uvicorn."""

import hashlib
import hmac
import json
import time

import os

import httpx

# Target base URL is supplied at run time through SMOKE_TARGET so no
# machine-specific address is stored in the repository.
BASE = os.environ.get("SMOKE_TARGET", "").rstrip("/")
SECRET = "test-secret-not-real"


def sign(ts, body):
    return hmac.new(SECRET.encode(), ts.encode() + body, hashlib.sha256).hexdigest()


def send(payload, *, request_id=None, skew=0, bad_sig=False):
    body = json.dumps(payload, separators=(",", ":")).encode()
    ts = str(int(time.time()) + skew)
    sig = "00" * 32 if bad_sig else sign(ts, body)
    headers = {
        "X-Channel-Key": "website-hk",
        "X-Timestamp": ts,
        "X-Signature": sig,
        "Content-Type": "application/json",
    }
    if request_id:
        headers["X-Request-Id"] = request_id
    return httpx.post(BASE + "/api/sales/inbound-leads", content=body, headers=headers, timeout=10)


def payload(**kw):
    p = {
        "channel": "website_form",
        "company_name": "样例星云科技有限公司",
        "contact_name": "张三",
        "contact_mobile": "13800000001",
        "consent_at": "2026-01-02T10:00:00Z",
    }
    p.update(kw)
    return p


if __name__ == "__main__":
    h = httpx.get(BASE + "/healthz", timeout=10)
    print(f"healthz status={h.status_code} body={h.text}")
    r = send(payload(contact_mobile="13800009001"))
    print(f"valid status={r.status_code} body={r.text}")
    r = send(payload(), bad_sig=True)
    print(f"bad_signature status={r.status_code}")
    r = send(payload(), skew=-301)
    print(f"skew_301 status={r.status_code}")
