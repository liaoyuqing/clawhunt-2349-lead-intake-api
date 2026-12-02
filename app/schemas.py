"""Pydantic request/response schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InboundLeadCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: Literal["website_form", "mini_program", "event"]
    company_name: str = Field(min_length=1, max_length=255)
    contact_name: str = Field(min_length=1, max_length=128)
    contact_mobile: str = Field(min_length=3, max_length=32)
    intent_space_type: str | None = Field(default=None, max_length=64)
    intent_seats: int | None = Field(default=None, ge=0, le=100000)
    expected_visit_date: str | None = Field(default=None, max_length=32)
    utm_source: str | None = Field(default=None, max_length=128)
    utm_campaign: str | None = Field(default=None, max_length=128)
    consent_at: str = Field(min_length=1, max_length=64)

    @field_validator("company_name", "contact_name", "contact_mobile", "consent_at")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class InboundLeadResponse(BaseModel):
    lead_ref: str
