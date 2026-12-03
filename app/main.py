"""FastAPI application exposing the inbound lead intake endpoint."""

from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from .config import Settings
from .db import init_db, make_engine, make_session_factory
from .schemas import InboundLeadCreate, InboundLeadResponse
from .security import SignatureError, verify_request
from .services.intake import apply_collision, detect_collision, hash_mobile
from .stores import build_store


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    engine = make_engine(settings.database_url)
    # Table creation can be delegated to the Alembic migration chain. When
    # INBOUND_DB_AUTO_INIT=none the schema is expected to be built beforehand
    # with "alembic upgrade head" (used for the PostgreSQL verification runs).
    if os.getenv("INBOUND_DB_AUTO_INIT", "create_all") != "none":
        init_db(engine)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.store = build_store(settings.redis_url)
    try:
        yield
    finally:
        engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title="Inbound Lead Intake API", version="1.0.0", lifespan=lifespan)

    def get_db(request: Request):
        session: Session = request.app.state.session_factory()
        try:
            yield session
        finally:
            session.close()

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.post("/api/sales/inbound-leads", response_model=InboundLeadResponse)
    async def inbound_lead(
        request: Request,
        db: Session = Depends(get_db),
        x_channel_key: str | None = Header(default=None, alias="X-Channel-Key"),
        x_timestamp: str | None = Header(default=None, alias="X-Timestamp"),
        x_signature: str | None = Header(default=None, alias="X-Signature"),
        x_request_id: str | None = Header(default=None, alias="X-Request-Id"),
    ):
        settings: Settings = request.app.state.settings
        raw_body = await request.body()

        # 1) signature + timestamp skew -> 401
        try:
            verify_request(
                channel_key=x_channel_key,
                timestamp=x_timestamp,
                signature=x_signature,
                body=raw_body,
                channels=settings.channels,
                max_skew_seconds=settings.timestamp_skew_seconds,
            )
        except SignatureError as exc:
            raise HTTPException(
                status_code=401,
                detail={"error": "unauthorized", "reason": exc.reason},
            )

        # 2) body validation -> 422 (missing consent_at lands here)
        try:
            data = json.loads(raw_body.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            raise HTTPException(status_code=422, detail={"error": "invalid_json"})
        try:
            payload = InboundLeadCreate.model_validate(data)
        except ValidationError as exc:
            raise HTTPException(
                status_code=422,
                detail={"error": "validation_error", "fields": exc.errors(include_url=False, include_context=False)},
            )

        store = request.app.state.store

        # 3) idempotency: replay first result for a known X-Request-Id
        idem_key = "idem:" + x_request_id if x_request_id else None
        if settings.idempotency_enabled and idem_key:
            cached_ref = store.get(idem_key)
            if cached_ref:
                return InboundLeadResponse(lead_ref=cached_ref)

        # 4) rate limit per mobile hash -> 429 on the 4th hit in window
        mobile_hash = hash_mobile(payload.contact_mobile)
        if settings.rate_limit_enabled:
            rl_key = "rl:" + mobile_hash
            count = store.incr(rl_key, settings.rate_limit_window_seconds)
            if count > settings.rate_limit_max_per_mobile:
                raise HTTPException(
                    status_code=429,
                    detail={"error": "rate_limited", "max": settings.rate_limit_max_per_mobile},
                )

        # 5) collision detection, then create / append / bump
        collision, existing = detect_collision(
            db,
            mobile_hash=mobile_hash,
            company_name=payload.company_name,
        )
        lead, action = apply_collision(
            db,
            collision=collision,
            existing=existing,
            payload=payload,
        )
        db.commit()
        db.refresh(lead)

        if settings.idempotency_enabled and idem_key:
            store.set(idem_key, lead.lead_ref, settings.idempotency_ttl_seconds)

        return InboundLeadResponse(lead_ref=lead.lead_ref)

    return app


app = create_app()