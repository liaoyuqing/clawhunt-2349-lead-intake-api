"""Lead assignment engine (stand-in for the shared routing service).

A real deployment calls the sales-workbench assignment engine; this module
keeps a deterministic stub so the intake flow can run standalone. Integration
point: replace assign_owner() with an HTTP call to the assignment engine.
"""

from __future__ import annotations


def assign_owner(*, channel: str, intent_space_type: str | None, seed: str) -> str:
    """Return a synthetic owner identifier for a freshly created lead."""
    stable = sum(ord(c) for c in seed) % 1000
    area = intent_space_type or "general"
    return f"sales-{channel}-{area}-{stable:03d}"
