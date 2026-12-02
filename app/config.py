"""Runtime configuration for the inbound lead intake service.

Every secret (channel keys / secrets) is read from environment variables
only; nothing is hard-coded in source and no credentials are written to disk.
"""

import json
import os


class Settings:
    """Plain settings container populated from environment variables."""

    def __init__(self) -> None:
        self.database_url = os.getenv("INBOUND_DATABASE_URL", "sqlite:///./inbound_leads.db")
        self.redis_url = os.getenv("INBOUND_REDIS_URL", "")
        self.timestamp_skew_seconds = int(os.getenv("INBOUND_TIMESTAMP_SKEW_SECONDS", "300"))
        self.idempotency_ttl_seconds = int(os.getenv("INBOUND_REQUEST_TTL_SECONDS", "86400"))
        self.rate_limit_window_seconds = int(os.getenv("INBOUND_RATE_WINDOW_SECONDS", "86400"))
        self.rate_limit_max_per_mobile = int(os.getenv("INBOUND_RATE_MAX", "3"))
        self.idempotency_enabled = os.getenv("INBOUND_IDEMPOTENCY_ENABLED", "1") == "1"
        self.rate_limit_enabled = os.getenv("INBOUND_RATE_LIMIT_ENABLED", "1") == "1"
        self.channels = self._load_channels()

    @staticmethod
    def _load_channels() -> dict:
        raw = os.getenv("INBOUND_CHANNELS_JSON", "")
        if not raw:
            return {}
        data = json.loads(raw)
        return {str(k).strip(): str(v) for k, v in data.items()}


def get_settings() -> Settings:
    return Settings()
