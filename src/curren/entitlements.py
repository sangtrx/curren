"""One-way, short-lived, hash-only entitlement projection from private access authority."""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

_MAX_BYTES = 1024 * 1024
_MAX_AGE_SECONDS = 90
_KEY = re.compile(r"crn_[A-Za-z0-9_-]{43}")
_DIGEST = re.compile(r"[0-9a-f]{64}")


def snapshot_tier(path: str, token: str, *, now: int | None = None) -> str | None:
    """Return a live read tier, never grant access on absent/stale/malformed data."""
    if not _KEY.fullmatch(token):
        return None
    current = int(time.time()) if now is None else now
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            return None
        payload = json.loads(raw)
        if not isinstance(payload, dict) or set(payload) != {"version", "issued_at", "grants"}:
            return None
        issued = payload["issued_at"]
        if type(payload["version"]) is not int or payload["version"] != 1:
            return None
        if type(issued) is not int or not 0 <= current - issued < _MAX_AGE_SECONDS:
            return None
        grants = payload["grants"]
        if not isinstance(grants, dict):
            return None
        for digest, grant in grants.items():
            if not _DIGEST.fullmatch(digest) or not isinstance(grant, dict):
                return None
            if set(grant) != {"tier", "expires_at"} or grant["tier"] not in ("premium", "agent"):
                return None
            if type(grant["expires_at"]) is not int or grant["expires_at"] <= issued:
                return None
        grant = grants.get(hashlib.sha256(token.encode("ascii")).hexdigest())
        if grant and current < grant["expires_at"]:
            return grant["tier"]
    except (OSError, ValueError, TypeError, RecursionError):
        return None
    return None
