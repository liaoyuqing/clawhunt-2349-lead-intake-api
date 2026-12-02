"""Print a signed request example (no real secret; purely illustrative)."""

import hashlib
import hmac
import json
import time


def sign(secret: str, timestamp: str, body: bytes) -> str:
    mac = hmac.new(secret.encode("utf-8"), digestmod=hashlib.sha256)
    mac.update(timestamp.encode("utf-8"))
    mac.update(body)
    return mac.hexdigest()


if __name__ == "__main__":
    secret = "replace-with-channel-secret"
    body = json.dumps({
        "channel": "website_form",
        "company_name": "样例星云科技有限公司",
        "contact_name": "张三",
        "contact_mobile": "13800000000",
        "consent_at": "2026-01-02T10:00:00Z",
    }, separators=(",", ":")).encode("utf-8")
    ts = str(int(time.time()))
    print("X-Timestamp:", ts)
    print("X-Signature:", sign(secret, ts, body))
