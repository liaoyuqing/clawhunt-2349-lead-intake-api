"""Reverse control: with idempotency disabled the AC2 assertion must fail.

Run with INBOUND_TEST_REVERSE=1. This proves the idempotency test genuinely
exercises the idempotency layer instead of passing vacuously.

With idempotency ON, a repeated X-Request-Id replays the first response and
never reaches collision handling, so no follow-up row is created. With the
layer OFF, the second identical submission falls through to collision handling
and appends one system follow-up, so the "zero follow-ups" assertion fails.
"""

import os

import pytest

from .conftest import base_payload


REVERSE = os.environ.get("INBOUND_TEST_REVERSE") == "1"


@pytest.mark.skipif(not REVERSE, reason="reverse control only runs with INBOUND_TEST_REVERSE=1")
def test_reverse_control_idempotency_breaks_when_disabled(client, signed):
    rid = "rev-" + os.urandom(6).hex()
    first = signed(base_payload(contact_mobile="13700000009"), request_id=rid)
    second = signed(base_payload(contact_mobile="13700000009"), request_id=rid)
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["lead_ref"] == first.json()["lead_ref"]

    from app.models import FollowUp, Lead

    with client.app.state.session_factory() as db:
        leads = db.query(Lead).all()
        follow_ups = db.query(FollowUp).all()
    assert len(leads) == 1
    # This is the idempotency-sensitive assertion: it holds only when the
    # repeat request is short-circuited by the idempotency layer.
    assert len(follow_ups) == 0
