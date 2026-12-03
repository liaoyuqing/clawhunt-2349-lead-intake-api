"""create leads, follow_ups and notifications

Revision ID: 0001_initial
Revises: None
Create Date: 2026-12-03

Creates the three business tables for the inbound lead intake service. Columns
mirror app/models.py exactly. Every table carries the shared audit columns
id / org_id / site_id / created_at / created_by / updated_at / deleted_at.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "leads",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=64), nullable=True),
        sa.Column("site_id", sa.String(length=64), nullable=True),
        sa.Column("lead_ref", sa.String(length=64), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("contact_name", sa.String(length=128), nullable=False),
        sa.Column("contact_mobile", sa.String(length=32), nullable=False),
        sa.Column("contact_mobile_hash", sa.String(length=64), nullable=False),
        sa.Column("intent_space_type", sa.String(length=64), nullable=True),
        sa.Column("intent_seats", sa.Integer(), nullable=True),
        sa.Column("expected_visit_date", sa.String(length=32), nullable=True),
        sa.Column("utm_source", sa.String(length=128), nullable=True),
        sa.Column("utm_campaign", sa.String(length=128), nullable=True),
        sa.Column("consent_at", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("pool_bumped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("owner_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_leads"),
    )
    op.create_index("ix_leads_lead_ref", "leads", ["lead_ref"], unique=True)
    op.create_index("ix_leads_channel", "leads", ["channel"], unique=False)
    op.create_index("ix_leads_contact_mobile_hash", "leads", ["contact_mobile_hash"], unique=False)

    op.create_table(
        "follow_ups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=64), nullable=True),
        sa.Column("site_id", sa.String(length=64), nullable=True),
        sa.Column("lead_id", sa.String(length=36), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_follow_ups"),
    )
    op.create_index("ix_follow_ups_lead_id", "follow_ups", ["lead_id"], unique=False)

    op.create_table(
        "notifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=64), nullable=True),
        sa.Column("lead_id", sa.String(length=36), nullable=False),
        sa.Column("target_user_id", sa.String(length=64), nullable=True),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
    )
    op.create_index("ix_notifications_lead_id", "notifications", ["lead_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_notifications_lead_id", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_follow_ups_lead_id", table_name="follow_ups")
    op.drop_table("follow_ups")
    op.drop_index("ix_leads_contact_mobile_hash", table_name="leads")
    op.drop_index("ix_leads_channel", table_name="leads")
    op.drop_index("ix_leads_lead_ref", table_name="leads")
    op.drop_table("leads")
