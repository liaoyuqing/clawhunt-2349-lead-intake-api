"""Inbound lead intake orchestration: collision check, create, follow-up."""

from __future__ import annotations

import hashlib
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import FollowUp, Lead, Notification, utcnow
from .assignment import assign_owner


COLLISION_STRONG = "strong"
COLLISION_POOL = "pool"
COLLISION_NONE = "none"


def hash_mobile(mobile: str) -> str:
    normalized = "".join(ch for ch in mobile if ch.isdigit() or ch == "+")
    return hashlib.sha256(("lead-mobile:" + normalized).encode("utf-8")).hexdigest()


def new_lead_ref() -> str:
    return "LD" + secrets.token_hex(6).upper()


def detect_collision(db: Session, *, mobile_hash: str, company_name: str) -> tuple[str, Lead | None]:
    """Compare the incoming lead against existing records.

    strong: same contact_mobile_hash AND a lead already owned by a salesperson.
    pool:   same contact_mobile_hash but the existing record sits in the public
            pool (owner is empty), so it should be bumped to the pool top.
    none:   no match at all.
    """
    stmt = (
        select(Lead)
        .where(Lead.contact_mobile_hash == mobile_hash)
        .where(Lead.deleted_at.is_(None))
        .order_by(Lead.created_at.desc())
    )
    rows = list(db.execute(stmt).scalars())
    if not rows:
        return COLLISION_NONE, None
    for row in rows:
        if row.owner_id:
            return COLLISION_STRONG, row
    return COLLISION_POOL, rows[0]


def apply_collision(db: Session, *, collision: str, existing: Lead | None, payload) -> tuple[Lead, str]:
    """Apply collision outcome. Returns (lead, action) where action is
    "created" | "appended" | "bumped".
    """
    now = utcnow()
    if collision == COLLISION_STRONG and existing is not None:
        db.add(
            FollowUp(
                lead_id=existing.id,
                type="system",
                content="企业再次留资",
                created_by="system",
            )
        )
        db.add(
            Notification(
                lead_id=existing.id,
                target_user_id=existing.owner_id,
                channel="system",
                message="企业再次留资：" + payload.company_name,
                created_by="system",
            )
        )
        existing.updated_at = now
        return existing, "appended"
    if collision == COLLISION_POOL and existing is not None:
        existing.pool_bumped_at = now
        existing.updated_at = now
        return existing, "bumped"
    mobile_hash = hash_mobile(payload.contact_mobile)
    lead_ref = new_lead_ref()
    lead = Lead(
        lead_ref=lead_ref,
        channel=payload.channel,
        company_name=payload.company_name,
        contact_name=payload.contact_name,
        contact_mobile=payload.contact_mobile,
        contact_mobile_hash=mobile_hash,
        intent_space_type=payload.intent_space_type,
        intent_seats=payload.intent_seats,
        expected_visit_date=payload.expected_visit_date,
        utm_source=payload.utm_source,
        utm_campaign=payload.utm_campaign,
        consent_at=payload.consent_at,
        status="new",
        created_at=now,
        created_by=payload.channel,
    )
    lead.owner_id = assign_owner(
        channel=payload.channel,
        intent_space_type=payload.intent_space_type,
        seed=lead_ref,
    )
    db.add(lead)
    return lead, "created"
