"""PostgreSQL schema isolation guard.

This module only runs against PostgreSQL (it is skipped for the offline SQLite
default). It asserts that the Alembic migration chain built exactly the three
business tables for this service with the expected column sets and that the
schema version is the initial revision, so a verification run cannot have
silently depended on tables that belong to other work.

The guard deliberately checks for the presence and shape of the three owned
tables rather than the total table count: on a shared PostgreSQL instance the
current schema may legitimately contain tables from other services, and this
suite must neither create nor inspect them.
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, inspect, text

DB_URL = os.environ.get("INBOUND_DATABASE_URL", "sqlite://")

pytestmark = pytest.mark.skipif(
    not DB_URL.startswith("postgresql"),
    reason="PostgreSQL-only isolation guard",
)

EXPECTED_COLUMNS = {
    "leads": {
        "id", "org_id", "site_id", "lead_ref", "channel", "company_name",
        "contact_name", "contact_mobile", "contact_mobile_hash",
        "intent_space_type", "intent_seats", "expected_visit_date",
        "utm_source", "utm_campaign", "consent_at", "status",
        "pool_bumped_at", "owner_id", "created_at", "created_by",
        "updated_at", "deleted_at",
    },
    "follow_ups": {
        "id", "org_id", "site_id", "lead_id", "type", "content",
        "created_at", "created_by", "updated_at", "deleted_at",
    },
    "notifications": {
        "id", "org_id", "lead_id", "target_user_id", "channel", "message",
        "created_at", "created_by", "updated_at", "deleted_at",
    },
}


def test_three_business_tables_have_expected_shape():
    engine = create_engine(DB_URL, future=True)
    try:
        insp = inspect(engine)
        tables = set(insp.get_table_names())
        for name, expected in EXPECTED_COLUMNS.items():
            assert name in tables, f"{name} missing from migrated schema"
            actual = {col["name"] for col in insp.get_columns(name)}
            assert actual == expected, f"{name} columns differ: {actual ^ expected}"
    finally:
        engine.dispose()


def test_alembic_revision_is_initial():
    engine = create_engine(DB_URL, future=True)
    try:
        with engine.connect() as conn:
            rev = conn.execute(text("select version_num from alembic_version")).scalar()
        assert rev == "0001_initial"
    finally:
        engine.dispose()
