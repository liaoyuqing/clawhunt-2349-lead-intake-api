"""Shared pytest fixtures for the inbound lead intake tests.

The database URL is taken from INBOUND_DATABASE_URL so the same suite can run
against an in-memory SQLite database (offline default) or a PostgreSQL 16
instance. When a PostgreSQL URL is supplied the schema is created via the
Alembic migration chain and each test starts from truncated business tables so
runs stay isolated.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent

CHANNEL_KEY = "website-hk"
CHANNEL_SECRET = "test-secret-not-real"

DB_URL = os.environ.get("INBOUND_DATABASE_URL", "sqlite://").strip() or "sqlite://"
IS_POSTGRES = DB_URL.startswith("postgresql")


def _set_env():
    os.environ["INBOUND_DATABASE_URL"] = DB_URL
    os.environ["INBOUND_REDIS_URL"] = ""
    os.environ["INBOUND_CHANNELS_JSON"] = '{"website-hk": "test-secret-not-real"}'
    os.environ["INBOUND_EXPOSE_TEST_STATE"] = "1"
    # On PostgreSQL the tables are built by Alembic, not create_all.
    os.environ["INBOUND_DB_AUTO_INIT"] = "none" if IS_POSTGRES else "create_all"
    # Reverse-control switch: when set, the idempotency layer is turned off
    # so the idempotency test is expected to fail (proves the check can go red).
    if os.environ.get("INBOUND_TEST_REVERSE") == "1":
        os.environ["INBOUND_IDEMPOTENCY_ENABLED"] = "0"
    else:
        os.environ["INBOUND_IDEMPOTENCY_ENABLED"] = "1"


def _run_alembic_upgrade() -> None:
    """Build the schema through the migration chain (PostgreSQL runs only)."""
    env = dict(os.environ)
    env["INBOUND_DATABASE_URL"] = DB_URL
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(REPO_ROOT),
        env=env,
        check=True,
    )


def _business_tables_present() -> bool:
    from sqlalchemy import create_engine, inspect

    engine = create_engine(DB_URL, future=True)
    try:
        names = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
    return {"leads", "follow_ups", "notifications"}.issubset(names)


@pytest.fixture(scope="session", autouse=True)
def _ensure_schema():
    if IS_POSTGRES and not _business_tables_present():
        _run_alembic_upgrade()
    yield


def _truncate_business_tables(app) -> None:
    from sqlalchemy import text

    with app.state.engine.begin() as conn:
        conn.execute(
            text("TRUNCATE TABLE leads, follow_ups, notifications RESTART IDENTITY CASCADE")
        )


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
        if IS_POSTGRES:
            _truncate_business_tables(test_client.app)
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
