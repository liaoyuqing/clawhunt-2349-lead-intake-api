"""Shared pytest fixtures for the inbound lead intake tests."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
import uuid

import pytest
from fastapi.testclient import TestClient

CHANNEL_KEY = "website-hk"
CHANNEL_SECRET = "test-secret-not-real"


def _set_env():
    os.environ["INBOUND_DATABASE_URL"] = "sqlite://"
    os.environ["INBOUND_REDIS_URL"] = ""
    os.environ["INBOUND_CHANNELS_JSON"] = '{"website-hk": "test-secret-not-real"}'
    os.environ["INBOUND_EXPOSE_TEST_STATE"] = "1"
    # Reverse-control switch: when set, the idempotency layer is turned off
    # so the idempotency test is expected to fail (proves the check can go red).
    if os.environ.get("INBOUND_TEST_REVERSE") == "1":
        os.environ["INBOUND_IDEMPOTENCY_ENABLED"] = "0"
    else:
        os.environ["INBOUND_IDEMPOTENCY_ENABLED"] = "1"


def sign(secret: str, timestamp: str, body: bytes) -> str:
    mac = hmac.new(secret.encode("utf-8"), digestmod=hashlib.sha256)
    mac.update(timestamp.encode("utf-8"))
    mac.update(body)
    return mac.hexdigest()


@pytest.fixture()
def client():
    _set_env()
    from app.main import create_app

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def signed(client):
    """Return a helper that posts a body with a valid signature."""

    def _post(payload, *, request_id=None, timestamp=None, signature=None, secret=CHANNEL_SECRET):
        import json

        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        ts = str(timestamp if timestamp is not None else int(time.time()))
        sig = signature if signature is not None else sign(secret, ts, body)
        headers = {
            "X-Channel-Key": CHANNEL_KEY,
            "X-Timestamp": ts,
            "X-Signature": sig,
            "Content-Type": "application/json",
        }
        if request_id is not None:
            headers["X-Request-Id"] = request_id
        return client.post("/api/sales/inbound-leads", content=body, headers=headers)

    return _post


def base_payload(**overrides):
    payload = {
        "channel": "website_form",
        "company_name": "样例星云科技有限公司",
        "contact_name": "张三",
        "contact_mobile": "13800000001",
        "intent_space_type": "open_office",
        "intent_seats": 12,
        "expected_visit_date": "2026-01-15",
        "utm_source": "baidu",
        "utm_campaign": "spring",
        "consent_at": "2026-01-02T10:00:00Z",
    }
    payload.update(overrides)
    return payload
