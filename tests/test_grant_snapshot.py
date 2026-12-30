from __future__ import annotations

import hashlib
import json
import time

import httpx
import pytest

from curren.entitlements import snapshot_tier
from curren.server import create_app

TOKEN = "crn_" + "A" * 43
DIGEST = hashlib.sha256(TOKEN.encode()).hexdigest()


def write_snapshot(path, *, issued=None, expires=None, grants=None):
    now = int(time.time())
    issued = now if issued is None else issued
    expires = now + 120 if expires is None else expires
    path.write_text(json.dumps({
        "version": 1, "issued_at": issued,
        "grants": {DIGEST: {"tier": "premium", "expires_at": expires}} if grants is None else grants,
    }))


def test_snapshot_strict_and_fail_closed(tmp_path):
    path = tmp_path / "grants.json"
    now = int(time.time())
    assert snapshot_tier(str(path), TOKEN, now=now) is None
    write_snapshot(path, issued=now, expires=now+100)
    assert snapshot_tier(str(path), TOKEN, now=now) == "premium"
    assert snapshot_tier(str(path), "crn_"+"B"*43, now=now) is None
    assert snapshot_tier(str(path), TOKEN, now=now+90) is None
    assert snapshot_tier(str(path), TOKEN, now=now-1) is None
    write_snapshot(path, issued=now, expires=now+5)
    assert snapshot_tier(str(path), TOKEN, now=now+5) is None
    write_snapshot(path, issued=now, grants={})
    assert snapshot_tier(str(path), TOKEN, now=now) is None
    path.write_text("not-json")
    assert snapshot_tier(str(path), TOKEN, now=now) is None


def test_static_credentials_cannot_override_snapshot(tmp_path):
    with pytest.raises(ValueError, match="cannot be combined"):
        create_app(database_path=str(tmp_path / "db"), api_keys={"example-key": "premium"},
                   grant_snapshot_path=str(tmp_path / "grants.json"))


@pytest.mark.asyncio
async def test_realtime_grant_and_revocation_without_restart(tmp_path):
    from datetime import UTC, datetime, timedelta
    path = tmp_path / "grants.json"
    write_snapshot(path)
    app = create_app(database_path=str(tmp_path / "db"), ingest_token="synthetic-ingest",
                     api_keys={}, grant_snapshot_path=str(path),
                     public_delay_seconds=1800, public_rate_limit=10, authenticated_rate_limit=2)
    now = datetime.now(UTC)
    payload = {"source": "fixture", "generated_at": now.isoformat(), "signals": [{
        "id": "crn_fixture", "symbol": "BTCUSDT", "side": "long", "status": "active",
        "published_at": (now-timedelta(seconds=30)).isoformat(), "entry": 100.0,
        "stop": 90.0, "targets": [{"price": 120.0}],
    }]}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/internal/v1/publications", json=payload,
                                 headers={"Authorization": "Bearer synthetic-ingest"})).status_code == 200
        public = await client.get("/v1/signals/crn_fixture")
        premium = await client.get("/v1/signals/crn_fixture", headers={"Authorization": "Bearer "+TOKEN})
        assert public.status_code == 404
        assert premium.status_code == 200 and premium.json()["entry"] == 100.0
        assert premium.headers["X-RateLimit-Limit"] == "2"
        write_snapshot(path, grants={})
        revoked = await client.get("/v1/signals/crn_fixture", headers={"Authorization": "Bearer "+TOKEN})
        assert revoked.status_code == 401
        assert revoked.headers["X-RateLimit-Limit"] == "10"
        assert (await client.get("/healthz")).status_code == 200
