"""Generate machine-readable evidence logs for the four acceptance criteria.

The script drives the real FastAPI app in-process through Starlette TestClient,
records the observed HTTP status codes and database row counts, and writes both
per-AC logs and the fixed five-column docs/checks/ac-states.log. It exits with a
non-zero code if any expectation is not met, so it doubles as a self-check.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time
from pathlib import Path


REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
CHECKS = REPO / "docs" / "checks"
CHECKS.mkdir(parents=True, exist_ok=True)

CHANNEL_KEY = "website-hk"
CHANNEL_SECRET = "test-secret-not-real"

DB_URL = os.environ.get("INBOUND_DATABASE_URL", "sqlite://").strip() or "sqlite://"
IS_POSTGRES = DB_URL.startswith("postgresql")
os.environ["INBOUND_DATABASE_URL"] = DB_URL
os.environ["INBOUND_REDIS_URL"] = ""
os.environ["INBOUND_CHANNELS_JSON"] = '{"website-hk": "test-secret-not-real"}'
os.environ["INBOUND_IDEMPOTENCY_ENABLED"] = "1"
os.environ["INBOUND_DB_AUTO_INIT"] = "none" if IS_POSTGRES else "create_all"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import FollowUp, Lead  # noqa: E402


def ensure_schema() -> None:
    """On PostgreSQL make sure the Alembic-built schema exists."""
    if not IS_POSTGRES:
        return
    import subprocess

    from sqlalchemy import create_engine, inspect

    engine = create_engine(DB_URL, future=True)
    try:
        names = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
    if {"leads", "follow_ups", "notifications"}.issubset(names):
        return
    env = dict(os.environ)
    env["INBOUND_DATABASE_URL"] = DB_URL
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(REPO),
        env=env,
        check=True,
    )


def db_fingerprint() -> str:
    """One-line description of the database the evidence was produced on."""
    from sqlalchemy import create_engine, text

    engine = create_engine(DB_URL, future=True)
    try:
        with engine.connect() as conn:
            if IS_POSTGRES:
                version = conn.execute(text("select version()")).scalar()
                database = conn.execute(text("select current_database()")).scalar()
                return f"[db=postgresql database={database} select version()={version}]"
            return "[db=sqlite (offline default)]"
    finally:
        engine.dispose()


def write_log(name: str, log: list) -> None:
    body = [db_fingerprint()] + list(log)
    (CHECKS / name).write_text("\n".join(body) + "\n", encoding="utf-8")


def sign(secret: str, ts: str, body: bytes) -> str:
    mac = hmac.new(secret.encode("utf-8"), digestmod=hashlib.sha256)
    mac.update(ts.encode("utf-8"))
    mac.update(body)
    return mac.hexdigest()


def payload(**overrides):
    base = {
        "channel": "website_form",
        "company_name": "样例星云科技有限公司",
        "contact_name": "张三",
        "contact_mobile": "13800000001",
        "intent_space_type": "open_office",
        "intent_seats": 12,
        "expected_visit_date": "2026-01-15",
        "utm_source": "baidu",
        "utm_campaign": "spring",
        "consent_at": "2026-01-02T10:00:00Z",
    }
    base.update(overrides)
    return base


def post(client, body_obj, *, request_id=None, timestamp=None, signature=None, secret=CHANNEL_SECRET):
    body = json.dumps(body_obj, separators=(",", ":")).encode("utf-8")
    ts = str(timestamp if timestamp is not None else int(time.time()))
    sig = signature if signature is not None else sign(secret, ts, body)
    headers = {
        "X-Channel-Key": CHANNEL_KEY,
        "X-Timestamp": ts,
        "X-Signature": sig,
        "Content-Type": "application/json",
    }
    if request_id is not None:
        headers["X-Request-Id"] = request_id
    return client.post("/api/sales/inbound-leads", content=body, headers=headers)


def reset_tables(client):
    """Start each AC block from empty business tables (PostgreSQL isolation)."""
    if IS_POSTGRES:
        from sqlalchemy import text

        with client.app.state.engine.begin() as conn:
            conn.execute(
                text("TRUNCATE TABLE leads, follow_ups, notifications RESTART IDENTITY CASCADE")
            )


def counts(client):
    with client.app.state.session_factory() as db:
        leads = db.query(Lead).all()
        follow_ups = db.query(FollowUp).all()
    return leads, follow_ups


results = []  # (ac, item, expected, actual, evidence_file)


def record(ac, item, expected, actual, evidence):
    ok = str(expected) == str(actual)
    results.append((ac, item, expected, actual, evidence, ok))
    return ok


def run_ac1():
    log = []
    app = create_app()
    with TestClient(app) as client:
        reset_tables(client)
        r_bad = post(client, payload(), signature="not-a-valid-signature")
        log.append(f"wrong_signature status={r_bad.status_code} reason={r_bad.json().get('detail', {})}")
        record("AC1", "错误签名返回码", 401, r_bad.status_code, "docs/checks/ac1-signature.log")

        stale = int(time.time()) - 301
        r_skew = post(client, payload(contact_mobile="13800000101"), timestamp=stale)
        log.append(f"timestamp_skew_301s status={r_skew.status_code} reason={r_skew.json().get('detail', {})}")
        record("AC1", "时间戳偏差301秒返回码", 401, r_skew.status_code, "docs/checks/ac1-signature.log")

        ahead = int(time.time()) + 400
        r_ahead = post(client, payload(contact_mobile="13800000102"), timestamp=ahead)
        log.append(f"timestamp_ahead_400s status={r_ahead.status_code}")
        record("AC1", "时间戳超前400秒返回码", 401, r_ahead.status_code, "docs/checks/ac1-signature.log")

        r_ok = post(client, payload(contact_mobile="13800000103"))
        log.append(f"valid_signature status={r_ok.status_code} lead_ref={r_ok.json().get('lead_ref')}")
        record("AC1", "有效签名返回码", 200, r_ok.status_code, "docs/checks/ac1-signature.log")
    write_log("ac1-signature.log", log)


def run_ac2():
    log = []
    app = create_app()
    with TestClient(app) as client:
        reset_tables(client)
        rid = "req-ac2-fixed-0001"
        refs = []
        for i in range(3):
            r = post(client, payload(contact_mobile="13800000201"), request_id=rid)
            refs.append(r.json()["lead_ref"])
            log.append(f"submit#{i + 1} status={r.status_code} lead_ref={r.json()['lead_ref']}")
        leads, follow_ups = counts(client)
        log.append(f"distinct_lead_refs={len(set(refs))} lead_rows={len(leads)}")
        record("AC2", "同一X-Request-Id提交3次生成线索条数", 1, len(leads), "docs/checks/ac2-idempotency.log")
        record("AC2", "重复提交lead_ref一致(不同值个数)", 1, len(set(refs)), "docs/checks/ac2-idempotency.log")
        record("AC2", "重复提交后的系统跟进条数", 0, len(follow_ups), "docs/checks/ac2-idempotency.log")
    write_log("ac2-idempotency.log", log)


def run_ac3():
    log = []
    app = create_app()
    with TestClient(app) as client:
        reset_tables(client)
        r1 = post(client, payload(contact_mobile="13800000301"))
        r2 = post(client, payload(contact_mobile="13800000301", utm_source="wechat"))
        leads, follow_ups = counts(client)
        log.append(f"first status={r1.status_code} lead_ref={r1.json()['lead_ref']}")
        log.append(f"second status={r2.status_code} lead_ref={r2.json()['lead_ref']}")
        log.append(f"lead_rows={len(leads)} follow_up_rows={len(follow_ups)}")
        if follow_ups:
            log.append(f"follow_up.type={follow_ups[0].type} content={follow_ups[0].content}")
        record("AC3", "strong命中后线索总数", 1, len(leads), "docs/checks/ac3-collision.log")
        record("AC3", "strong命中返回同一lead_ref", r1.json()["lead_ref"], r2.json()["lead_ref"], "docs/checks/ac3-collision.log")
        record("AC3", "新增系统跟进条数", 1, len(follow_ups), "docs/checks/ac3-collision.log")
        record("AC3", "系统跟进类型", "system", follow_ups[0].type if follow_ups else "none", "docs/checks/ac3-collision.log")
        record("AC3", "系统跟进内容", "企业再次留资", follow_ups[0].content if follow_ups else "none", "docs/checks/ac3-collision.log")
    write_log("ac3-collision.log", log)


def run_ac4():
    log = []
    app = create_app()
    with TestClient(app) as client:
        reset_tables(client)
        missing = payload(contact_mobile="13800000401")
        missing.pop("consent_at")
        r_missing = post(client, missing)
        log.append(f"missing_consent_at status={r_missing.status_code}")
        record("AC4", "缺少consent_at返回码", 422, r_missing.status_code, "docs/checks/ac4-consent-ratelimit.log")

        codes = []
        for _ in range(4):
            r = post(client, payload(contact_mobile="13800000402"))
            codes.append(r.status_code)
        log.append(f"four_submissions_same_mobile codes={codes}")
        record("AC4", "同手机号第4次提交返回码", 429, codes[3], "docs/checks/ac4-consent-ratelimit.log")
        record("AC4", "同手机号前3次提交返回码组合", "200,200,200", ",".join(str(c) for c in codes[:3]), "docs/checks/ac4-consent-ratelimit.log")

        r_other = post(client, payload(contact_mobile="13800000403"))
        log.append(f"different_mobile_after_limit status={r_other.status_code}")
        record("AC4", "其他手机号不受影响返回码", 200, r_other.status_code, "docs/checks/ac4-consent-ratelimit.log")
    write_log("ac4-consent-ratelimit.log", log)


def main() -> int:
    ensure_schema()
    run_ac1()
    run_ac2()
    run_ac3()
    run_ac4()

    lines = ["AC编号|状态项|期望值|实测值|证据文件"]
    all_ok = True
    for ac, item, expected, actual, evidence, ok in results:
        lines.append(f"{ac}|{item}|{expected}|{actual}|{evidence}")
        all_ok = all_ok and ok
    (CHECKS / "ac-states.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines))
    print()
    if all_ok:
        print(f"RESULT: ALL {len(results)} CHECKS PASS (expected == actual)")
        return 0
    print("RESULT: MISMATCH FOUND")
    for ac, item, expected, actual, evidence, ok in results:
        if not ok:
            print(f"  FAIL {ac} {item}: expected={expected} actual={actual}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())