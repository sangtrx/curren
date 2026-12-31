import hashlib
import json
import sqlite3
import subprocess
import sys
from copy import deepcopy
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


def test_event_percentages_are_directional_sparse_and_never_equity(tmp_path):
    db = tmp_path / "curren.db"
    store = ReadStore(db)
    store.initialize()
    date = "2026-11-02T"
    def event(kind, stamp, price):
        return {"event_type": kind, "event_at": date + stamp + "Z", "price": price}
    def row(sid, side, events, status="closed"):
        return {
            "id": sid, "symbol": "BTCUSDT", "side": side, "status": status,
            "published_at": date + "00:00:00Z", "entry": 100, "stop": 90 if side == "long" else 110,
            "targets": [], "closed_at": date + "05:00:00Z", "realized_r": -1 if status == "closed" else None,
            "lifecycle": events,
            "exit_reason": "manual_close" if status == "closed" else "expired",
        }
    sparse = [
        event("tp1_hit", "00:15:00", 2000),  # before first entry observation
        event("entry_hit", "01:00:00", 100),
        event("tp2_hit", "01:00:00", 500),    # ambiguous ordering on a timestamp tie
        event("tp3_hit", "02:00:00", 105),    # observed, not a position return
        event("breakeven_moved", "03:00:00", 2000),  # stop instruction, not market observation
        event("manual_close", "05:00:00", 90),
        event("tp1_hit", "05:00:00", 500),   # nonterminal price tied at close is ambiguous
    ]
    data = [
        row("long.v1", "long", sparse), row("short:v1", "short", sparse),
        row("missing", "short", sparse[3:]), row("entry-only", "long", sparse[1:2]),
        row("ambiguous", "long", [*sparse, event("entry_hit", "04:00:00", 105)]),
        row("expired", "long", sparse, "expired"), row(CUSTOMER_HIDDEN_IDS[0], "long", sparse),
    ]
    store.ingest(PublicationBatch.model_validate({
        "source": "fixture", "generated_at": date + "06:00:00Z", "signals": data,
    }))
    report = monthly_report(db, "2026-11", now=datetime(2026, 12, 2, tzinfo=UTC))
    by_id = {row["id"]: row for row in report["items"]}
    assert report["terminal_count"] == 6 and report["losses"] == 5 and report["expired"] == 1
    assert by_id["long.v1"]["observed_favorable_move_pct"] == pytest.approx(5)
    assert by_id["long.v1"]["observed_adverse_move_pct"] == pytest.approx(-10)
    assert by_id["short:v1"]["observed_favorable_move_pct"] == pytest.approx(10)
    assert by_id["short:v1"]["observed_adverse_move_pct"] == pytest.approx(-5)
    for sid in ("missing", "entry-only", "ambiguous", "expired"):
        assert by_id[sid]["observed_favorable_move_pct"] is None
        assert by_id[sid]["observed_adverse_move_pct"] is None
    metrics = report["price_evidence"]
    assert (metrics["observed_count"], metrics["closed_count"]) == (2, 5)
    assert metrics["best_observed_move_pct"] == pytest.approx(10)
    assert metrics["worst_observed_move_pct"] == pytest.approx(-10)
    for key in ("max_favorable_excursion_pct", "max_adverse_excursion_pct", "realized_position_return_pct",
                "equity_max_drawdown_pct", "equity_peak_return_pct", "equity_net_return_pct"):
        assert metrics[key] is None
    pages = discord_messages(report)
    assert "2/5 closes" in pages[0]["content"] and "MFE/MAE: N/A" in pages[0]["content"]
    later = monthly_report(db, "2026-11", now=datetime(2026, 12, 31, tzinfo=UTC))
    assert discord_messages(later) == pages
    partial = monthly_report(db, "2026-11", now=datetime(2026, 11, 10, tzinfo=UTC))
    same = monthly_report(db, "2026-11", now=datetime(2026, 11, 11, tzinfo=UTC))
    assert discord_messages(partial) == discord_messages(same)


@pytest.mark.parametrize(("side", "expected"), [("long", (10, -4)), ("short", (4, -10))])
def test_cli_full_window_requires_bound_gapless_source(tmp_path, side, expected):
    # Small deterministic fixture, not customer performance or a fill model.
    db = tmp_path / "core.db"
    store = ReadStore(db)
    store.initialize()
    times = [f"2020-12-03T00:0{i}:00Z" for i in range(4)]
    events = [{"event_type": k, "event_at": times[i], "price": v} for k, i, v in (
        ("entry_hit", 1, 100), ("tp1_hit", 2, 103), ("manual_close", 3, 102),
    )]
    signal = {"id": "path", "symbol": "BTCUSDT", "side": side, "status": "closed", "entry": 100,
              "stop": 95 if side == "long" else 105, "targets": [], "published_at": times[0],
              "closed_at": times[3], "realized_r": -1, "exit_reason": "manual_close", "lifecycle": events}
    store.ingest(PublicationBatch.model_validate({"source": "fixture", "generated_at": times[3], "signals": [signal]}))
    with sqlite3.connect(db) as conn:
        plan_hash, outcome_hash = conn.execute(
            "SELECT p.content_hash,o.content_hash FROM publication_records p JOIN outcome_records o "
            "ON o.signal_id=p.signal_id"
        ).fetchone()
    bars = [
        {"open_time": times[1], "close_time": times[2], "open": 100, "high": 108, "low": 96, "close": 103},
        {"open_time": times[2], "close_time": times[3], "open": 103, "high": 110, "low": 97, "close": 102},
    ]
    receipt = {"signal_id": "path", "side": side, "symbol": "BTCUSDT", "venue": "fixture",
               "plan_sha256": plan_hash, "outcome_sha256": outcome_hash, "entry_at": times[1], "entry_price": 100,
               "closed_at": times[3], "bar_seconds": 60, "bars": bars}
    source = tmp_path / "evidence.json"
    source.write_text(json.dumps({"schema": "curren-report-market-paths.v1", "signals": [receipt]}))
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    args = [sys.executable, "-m", "curren.monthly_report", "--db", str(db), "--month", "2020-12",
            "--market-paths", str(source), "--market-paths-sha256", digest]
    from curren.report_price_paths import load_paths

    loaded = load_paths(source, digest)
    with pytest.raises(ValueError, match="digest"):
        load_paths(source, "0" * 64)
    now = datetime(2021, 1, 1, tzinfo=UTC)
    def evaluate(path):
        mutated = tmp_path / "mutated.json"
        mutated.write_text(json.dumps({"schema": "curren-report-market-paths.v1", "signals": [path]}))
        pinned = load_paths(mutated, hashlib.sha256(mutated.read_bytes()).hexdigest())
        return monthly_report(db, "2020-12", now=now, market_paths=pinned)["price_evidence"]
    evidence = monthly_report(db, "2020-12", now=now, market_paths=loaded)["price_evidence"]
    assert evidence["market_path_export_sha256"] == digest
    assert evidence["full_path_count"] == 1
    assert (evidence["max_favorable_excursion_pct"], evidence["max_adverse_excursion_pct"]) == pytest.approx(expected)
    # A partial exit does not become a realized position return, even with price coverage.
    assert evidence["realized_position_return_pct"] is None and evidence["equity_max_drawdown_pct"] is None
    for mutation in (
        {"bars": bars[:1]}, {"bars": bars[1:]}, {"bars": [*bars, bars[-1]]}, {"bars": [bars[1], bars[0]]},
        {"bars": [dict(bars[0], open_time=times[0]), bars[1]]},
        {"bars": [bars[0], dict(bars[1], close=105)]}, {"bars": [dict(bars[0], low=101), bars[1]]},
        {"symbol": "OTHER"}, {"outcome_sha256": "0" * 64}, {"entry_at": times[0]}, {"entry_price": 99},
    ):
        bad = deepcopy(receipt)
        bad.update(mutation)
        assert evaluate(bad)["full_path_count"] == 0
        assert evaluate(bad)["max_favorable_excursion_pct"] is None
    process = subprocess.run([*args, "--discord"], capture_output=True, text=True, check=True)
    pages = json.loads(process.stdout)
    assert "1/1 closes covered" in pages[0]["content"] and all(m["allowed_mentions"] == {"parse": []} for m in pages)
    assert "Verify links cover signal plan/outcome, not market tape" in pages[0]["content"]
    machine = subprocess.run(args, capture_output=True, text=True, check=True)
    assert json.loads(machine.stdout)["price_evidence"]["market_path_export_sha256"] == digest


@pytest.mark.parametrize(
    ("reason", "kind", "price", "alternate", "eligible"),
    [
        ("tp3", "tp3_hit", 105, None, True),
        ("stop_loss", "sl_hit", 105, None, True),
        ("stop_after_tp", "sl_hit", 105, None, True),
        ("manual_close", "manual_close", 105, None, True),
        ("stop_loss", "tp3_hit", 105, None, False),
        ("stop_loss", "sl_hit", None, None, False),
        ("stop_loss", "sl_hit", None, "tp3_hit", False),
        ("stop_loss", "sl_hit", 105, "tp3_hit", False),
        ("stop_after_tp", "sl_hit", 105, "manual_close", False),
        ("manual_close", "tp3_hit", 105, None, False),
        ("other_reason", "tp3_hit", 105, None, False),
        (None, "manual_close", 105, None, False),
    ],
)
def test_terminal_path_requires_exact_canonical_endpoint(reason, kind, price, alternate, eligible):
    from curren.monthly_report import _observed_moves
    from curren.report_price_paths import excursion

    start, end = "2020-12-03T00:01:00Z", "2020-12-03T00:02:00Z"
    # Valid geometry alone cannot distinguish a runner milestone from an exit.
    endpoint = 95 if reason in {"stop_loss", "stop_after_tp"} else 105
    events = [
        {"event_type": "entry_hit", "event_at": start, "price": 100},
        {"event_type": kind, "event_at": end, "price": endpoint if price is not None else None},
        {"event_type": "tp1_hit", "event_at": end, "price": 500},
    ]
    if alternate is not None:
        events.append({"event_type": alternate, "event_at": end, "price": endpoint})
    plan = {"id": "test", "symbol": "BTCUSDT", "side": "long", "entry": 100, "stop": 95,
            "published_at": "2020-12-03T00:00:00Z"}
    outcome = {"status": "closed", "closed_at": end, "exit_reason": reason}
    receipt = {"signal_id": "test", "side": "long", "symbol": "BTCUSDT", "venue": "fixture",
               "plan_sha256": "1" * 64, "outcome_sha256": "2" * 64, "entry_at": start, "entry_price": 100,
               "closed_at": end, "bar_seconds": 60, "bars": [
                   {"open_time": start, "close_time": end, "open": 100, "high": 110, "low": 95, "close": endpoint}
               ]}
    full = excursion(receipt, plan=plan, outcome=outcome, plan_hash="1" * 64, outcome_hash="2" * 64, events=events)
    sparse = _observed_moves(plan, outcome, events)
    if eligible:
        assert full == pytest.approx((10, -5))
        assert sparse == pytest.approx((max(0, endpoint - 100), min(0, endpoint - 100)))
    else:
        assert full is None
        assert sparse is None

    # A sparse observation strictly before close survives even if terminal price is ambiguous.
    events.append({"event_type": "tp2_hit", "event_at": "2020-12-03T00:01:30Z", "price": 103})
    assert _observed_moves(plan, outcome, events) == pytest.approx(
        (max(3, endpoint - 100) if eligible else 3, min(0, endpoint - 100) if eligible else 0)
    )
