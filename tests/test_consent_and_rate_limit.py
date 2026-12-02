"""AC4: missing consent_at -> 422; 4th submission in 24h -> 429."""

from .conftest import base_payload


def test_missing_consent_at_returns_422(client, signed):
    payload = base_payload()
    payload.pop("consent_at")
    resp = signed(payload)
    assert resp.status_code == 422


def test_blank_consent_at_returns_422(client, signed):
    resp = signed(base_payload(consent_at="   "))
    assert resp.status_code == 422


def test_fourth_submission_within_window_returns_429(client, signed):
    mobile = "13900000002"
    codes = []
    for _ in range(4):
        resp = signed(base_payload(contact_mobile=mobile))
        codes.append(resp.status_code)
    assert codes[:3] == [200, 200, 200]
    assert codes[3] == 429


def test_rate_limit_is_per_mobile(client, signed):
    for _ in range(3):
        assert signed(base_payload(contact_mobile="13900000003")).status_code == 200
    # a different mobile is unaffected by the first mobile hitting its cap
    assert signed(base_payload(contact_mobile="13900000004")).status_code == 200
