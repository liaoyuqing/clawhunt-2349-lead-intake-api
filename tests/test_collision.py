"""AC3: a strong collision appends one system follow-up, no new lead."""

from .conftest import base_payload


def test_strong_collision_appends_followup(client, signed):
    first = signed(base_payload())
    assert first.status_code == 200
    ref = first.json()["lead_ref"]

    second = signed(base_payload(utm_source="wechat"))
    assert second.status_code == 200
    # same lead returned, no new lead created
    assert second.json()["lead_ref"] == ref

    from app.models import FollowUp, Lead

    with client.app.state.session_factory() as db:
        leads = db.query(Lead).all()
        follow_ups = db.query(FollowUp).all()
    assert len(leads) == 1
    assert len(follow_ups) == 1
    assert follow_ups[0].type == "system"
    assert follow_ups[0].content == "企业再次留资"
