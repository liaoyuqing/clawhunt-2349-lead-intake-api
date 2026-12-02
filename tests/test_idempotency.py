"""AC2: repeating the same X-Request-Id yields exactly one lead."""

import uuid

from .conftest import base_payload


def test_same_request_id_creates_one_lead(client, signed):
    rid = "req-" + uuid.uuid4().hex
    first = signed(base_payload(), request_id=rid)
    second = signed(base_payload(), request_id=rid)
    third = signed(base_payload(), request_id=rid)

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 200
    # repeated submissions replay the exact first result
    assert second.json()["lead_ref"] == first.json()["lead_ref"]
    assert third.json()["lead_ref"] == first.json()["lead_ref"]

    # and only a single lead row exists for that mobile
    from app.models import Lead

    with client.app.state.session_factory() as db:
        rows = db.query(Lead).all()
    assert len(rows) == 1
