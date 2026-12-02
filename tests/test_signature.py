"""AC1: signature errors and timestamp skew > 300s return 401."""

import time

from .conftest import base_payload, sign


def test_wrong_signature_returns_401(client, signed):
    resp = signed(base_payload(), signature="deadbeef" * 8)
    assert resp.status_code == 401
    assert resp.json()["detail"]["reason"] == "bad_signature"


def test_timestamp_skew_over_300_returns_401(client, signed):
    stale = int(time.time()) - 301
    resp = signed(base_payload(), timestamp=stale)
    assert resp.status_code == 401
    assert resp.json()["detail"]["reason"] == "timestamp_skew"


def test_future_timestamp_skew_over_300_returns_401(client, signed):
    ahead = int(time.time()) + 400
    resp = signed(base_payload(), timestamp=ahead)
    assert resp.status_code == 401
    assert resp.json()["detail"]["reason"] == "timestamp_skew"


def test_valid_signature_within_window_succeeds(client, signed):
    resp = signed(base_payload())
    assert resp.status_code == 200
    assert resp.json()["lead_ref"].startswith("LD")


def test_missing_headers_returns_401(client):
    resp = client.post("/api/sales/inbound-leads", json=base_payload())
    assert resp.status_code == 401
