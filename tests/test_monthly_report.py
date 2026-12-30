import sqlite3
from datetime import UTC, datetime

import pytest

from curren.models import PublicationBatch
from curren.monthly_report import discord_messages, monthly_report
from curren.store import CUSTOMER_HIDDEN_IDS, ReadStore


def test_monthly_report_preserves_eligible_losses_and_boundaries(tmp_path):
    db = tmp_path / "curren.db"
    store = ReadStore(db)
    store.initialize()
    def row(sid, date, value, *, status="closed", side="long"):
        return {
            "id": sid, "symbol": "BTCUSDT", "side": side, "status": status,
            "published_at": "2026-10-01T00:00:00Z", "entry": 100, "stop": 90,
            "targets": [], "closed_at": date, "realized_r": value, "exit_reason": "manual",
        }
    signals = [
        row("winner", "2026-11-01T00:00:00Z", 2),
        row("loss", "2026-11-15T00:00:00Z", -1, side="short"),
        row("be", "2026-11-30T23:59:59Z", 0),
        row("expired", "2026-11-12T00:00:00Z", None, status="expired"),
        row("before", "2026-10-31T23:59:59Z", 1),
        row("after", "2026-12-01T00:00:00Z", 1),
        row(CUSTOMER_HIDDEN_IDS[0], "2026-11-12T00:00:00Z", 100),
        row(CUSTOMER_HIDDEN_IDS[-1], "2026-11-12T00:00:00Z", -100),
    ]
    store.ingest(PublicationBatch.model_validate({
        "source": "fixture", "generated_at": "2026-12-01T00:00:01Z", "signals": signals,
    }))
    report = monthly_report(db, "2026-11", now=datetime(2026, 12, 2, tzinfo=UTC))
    assert report["terminal_count"] == 4
    assert (report["sample_size"], report["wins"], report["losses"], report["breakeven"]) == (3, 1, 1, 1)
    assert report["net_r"] == 1 and report["expired"] == 1 and not report["provisional"]
    assert {x["id"] for x in report["items"]} == {"winner", "loss", "be", "expired"}
    pages = discord_messages(report)
    assert any("LOSS -1.00R" in x["content"] for x in pages)
    assert all(len(x["content"]) <= 1900 and x["allowed_mentions"] == {"parse": []} for x in pages)
    assert "account PnL" in pages[0]["content"]
    assert store.signal_count() == 8
    partial = monthly_report(db, "2026-11", now=datetime(2026, 11, 2, tzinfo=UTC))
    assert partial["provisional"] and partial["sample_size"] == 1


def test_empty_and_invalid_month(tmp_path):
    db = tmp_path / "curren.db"
    ReadStore(db).initialize()
    now = datetime(2026, 12, 2, tzinfo=UTC)
    report = monthly_report(db, "2026-12", now=now)
    assert report["provisional"] and report["win_rate"] is None
    assert "No scored closes" in discord_messages(report)[0]["content"]
    with pytest.raises(ValueError):
        monthly_report(db, "2026-13", now=now)
    with pytest.raises(ValueError):
        monthly_report(db, "2027-01", now=now)
    with pytest.raises(sqlite3.OperationalError):
        monthly_report(tmp_path / "missing.db", "2026-12", now=now)
    assert not (tmp_path / "missing.db").exists()


def test_pages_never_drop_rows():
    report = {
        "month": "2026-11", "as_of": "2026-12-02T00:00:00Z", "provisional": False,
        "sample_size": 200, "wins": 0, "losses": 200, "breakeven": 0, "net_r": -200,
        "win_rate": 0.0, "average_r": -1.0, "terminal_count": 200,
        "expired": 0, "closed_unscored": 0, "methodology": "Not account PnL.",
        "items": [
            {"id": f"fixture-{i}", "symbol": "BTCUSDT", "side": "short", "status": "closed",
             "realized_r": -1, "closed_at": "2026-11-15T00:00:00Z"}
            for i in range(200)
        ],
    }
    pages = discord_messages(report)
    assert all(len(x["content"]) <= 1900 for x in pages)
    assert sum(x["content"].count("[Verify]") for x in pages) == 200
