"""Read-only, UTC calendar-month signal results; no Discord sends or trading."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from curren.models import normalize_signal_id
from curren.report_price_paths import MarketPathExport, excursion, load_paths, terminal_observation
from curren.store import CUSTOMER_HIDDEN_IDS, OUTCOME_RECORD_VERSION, RECORD_VERSION, _iso, _parse_time

_MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])", re.ASCII)
_SYMBOL = re.compile(r"[A-Za-z0-9_.-]{1,40}", re.ASCII)
_LIMIT = 1900


def _month_bounds(month: str) -> tuple[datetime, datetime]:
    if not _MONTH.fullmatch(month):
        raise ValueError("month must be YYYY-MM")
    year, number = map(int, month.split("-"))
    start = datetime(year, number, 1, tzinfo=UTC)
    end = datetime(year + (number == 12), number % 12 + 1, 1, tzinfo=UTC)
    return start, end


def _verified(raw: str, expected: str) -> dict:
    if hashlib.sha256(raw.encode("utf-8")).hexdigest() != expected:
        raise ValueError("immutable record hash mismatch")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("invalid immutable record")
    return value


# Public lifecycle prices are trigger observations, not fills or a full market tape.
# In particular, a stop update or a post-exit milestone is not a trade price.
_OBSERVATIONS = {"tp1_hit", "tp2_hit", "tp3_hit", "sl_hit", "manual_close"}


def _observed_moves(plan: dict, outcome: dict, events: list[sqlite3.Row]) -> tuple[float, float] | None:
    if outcome["status"] != "closed":
        return None
    entered = [e for e in events if e["event_type"] == "entry_hit"]
    if len(entered) != 1:
        return None
    first = entered[0]
    entry = first["price"]
    if entry is None or not math.isfinite(entry) or entry <= 0:
        return None
    if not plan["published_at"] <= first["event_at"] < outcome["closed_at"]:
        return None
    # Use only priced milestones strictly after the recorded entry event; tied
    # timestamps do not establish intra-bar order. Include the entry as zero.
    prices = [event["price"] for event in events
              if event["event_type"] in _OBSERVATIONS
              and first["event_at"] < event["event_at"] < outcome["closed_at"]
              and event["price"] is not None and math.isfinite(event["price"]) and event["price"] > 0]
    terminal = terminal_observation(outcome, events)
    if terminal is not None:
        prices.append(terminal)
    observed = [((price - entry) / entry) * (100 if plan["side"] == "long" else -100) for price in prices]
    if not all(math.isfinite(move) for move in observed):
        return None
    if not observed:
        return None
    return max(0.0, max(observed)), min(0.0, min(observed))


def monthly_report(path: str | Path, month: str, *, now: datetime | None = None,
                   market_paths: MarketPathExport | None = None) -> dict:
    """Read a consistent snapshot; never initialize, mutate or open a missing DB."""
    start, end = _month_bounds(month)
    now = now or datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone aware")
    now = now.astimezone(UTC)
    if start > now:
        raise ValueError("future month")
    cutoff = min(end, now)
    placeholders = ", ".join("?" for _ in CUSTOMER_HIDDEN_IDS)
    connection = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        rows = connection.execute(
            f"""
            SELECT o.signal_id, o.status, o.realized_r, o.closed_at,
                   o.snapshot_json AS outcome_json, o.content_hash AS outcome_hash,
                   p.snapshot_json AS plan_json, p.content_hash AS plan_hash
            FROM outcome_records AS o
            LEFT JOIN publication_records AS p ON p.signal_id = o.signal_id
            WHERE o.status IN ('closed', 'expired')
              AND o.closed_at >= ? AND o.closed_at < ?
              AND o.signal_id NOT IN ({placeholders})
            ORDER BY o.closed_at, o.signal_id
            """,
            (_iso(start), _iso(cutoff), *CUSTOMER_HIDDEN_IDS),
        ).fetchall()
        # Read both tables from the same SQLite snapshot, with the exact same
        # closed-month eligibility. Never infer a path from a target or peak R.
        observed = {}
        for event in connection.execute(
            f"""
            SELECT e.signal_id, e.event_type, e.event_at, e.price
            FROM outcome_records o JOIN lifecycle_events e ON e.signal_id = o.signal_id
            WHERE o.status = 'closed' AND o.closed_at >= ? AND o.closed_at < ?
              AND o.signal_id NOT IN ({placeholders}) AND e.event_at <= o.closed_at
            ORDER BY e.signal_id, e.event_at, e.event_type
            """, (_iso(start), _iso(cutoff), *CUSTOMER_HIDDEN_IDS),
        ):
            observed.setdefault(event["signal_id"], []).append(event)
    finally:
        connection.close()
    items = []
    for row in rows:
        if row["plan_json"] is None or row["plan_hash"] is None:
            raise ValueError("missing immutable publication record")
        plan = _verified(row["plan_json"], row["plan_hash"])
        outcome = _verified(row["outcome_json"], row["outcome_hash"])
        signal_id = row["signal_id"]
        symbol, side = plan.get("symbol"), plan.get("side")
        if (
            plan.get("record_version") != RECORD_VERSION
            or outcome.get("record_version") != OUTCOME_RECORD_VERSION
            or plan.get("id") != signal_id or outcome.get("signal_id") != signal_id
            or outcome.get("status") != row["status"]
            or outcome.get("closed_at") != row["closed_at"]
            or outcome.get("realized_r") != row["realized_r"]
            or not isinstance(signal_id, str) or normalize_signal_id(signal_id) != signal_id
            or not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol)
            or side not in {"long", "short"}
        ):
            raise ValueError("inconsistent immutable report row")
        value = row["realized_r"]
        if value is not None and not math.isfinite(value):
            raise ValueError("nonfinite outcome")
        moves = _observed_moves(plan, outcome, observed.get(signal_id, []))
        path_input = market_paths.signals.get(signal_id) if market_paths else None
        full = excursion(path_input, plan=plan, outcome=outcome,
                         plan_hash=row["plan_hash"], outcome_hash=row["outcome_hash"],
                         events=observed.get(signal_id, []))
        items.append({
            "id": signal_id, "symbol": symbol, "side": side,
            "status": row["status"], "closed_at": row["closed_at"],
            "realized_r": value if row["status"] == "closed" else None,
            "observed_favorable_move_pct": moves[0] if moves else None,
            "observed_adverse_move_pct": moves[1] if moves else None,
            "full_path_status": ("not_applicable" if row["status"] != "closed" else "complete" if full else
                                 "not_supplied" if path_input is None else "incomplete_or_inconsistent"),
            "max_favorable_excursion_pct": full[0] if full else None,
            "max_adverse_excursion_pct": full[1] if full else None,
        })
    values = [x["realized_r"] for x in items if x["status"] == "closed" and x["realized_r"] is not None]
    wins = sum(v > 0 for v in values)
    losses = sum(v < 0 for v in values)
    breakeven = sum(v == 0 for v in values)
    total = math.fsum(values)
    covered = [x for x in items if x["observed_favorable_move_pct"] is not None]
    paths = [x for x in items if x["max_favorable_excursion_pct"] is not None]
    return {
        "month": month, "timezone": "UTC", "period_start": _iso(start),
        "period_end_exclusive": _iso(cutoff), "as_of": _iso(now),
        "provisional": now < end, "terminal_count": len(items),
        "sample_size": len(values), "wins": wins, "losses": losses, "breakeven": breakeven,
        "expired": sum(x["status"] == "expired" for x in items),
        "closed_unscored": sum(x["status"] == "closed" and x["realized_r"] is None for x in items),
        "win_rate": wins / len(values) if values else None,
        "net_r": total, "average_r": total / len(values) if values else None,
        "price_evidence": {
            "closed_count": sum(x["status"] == "closed" for x in items),
            "observed_count": len(covered),
            "best_observed_move_pct": max((x["observed_favorable_move_pct"] for x in covered), default=None),
            "worst_observed_move_pct": min((x["observed_adverse_move_pct"] for x in covered), default=None),
            "full_path_count": len(paths),
            "market_path_export_sha256": market_paths.sha256 if market_paths else None,
            "rejected_path_count": sum(x["full_path_status"] == "incomplete_or_inconsistent" for x in items),
            # These are maxima over covered signals, never a portfolio return.
            "max_favorable_excursion_pct": max((x["max_favorable_excursion_pct"] for x in paths), default=None),
            "max_adverse_excursion_pct": min((x["max_adverse_excursion_pct"] for x in paths), default=None),
            "realized_position_return_pct": None,
            "equity_max_drawdown_pct": None, "equity_peak_return_pct": None, "equity_net_return_pct": None,
            "methodology": "Unlevered directional moves from the recorded entry to later priced trigger observations; "
                           "close-time observations require the immutable exit reason and unambiguous terminal event. "
                           "Observations are not continuous excursions, fills or portfolio returns. Full MFE/MAE "
                           "require a separately accepted complete market path; its pinned digest identifies the input "
                           "bytes, not source authenticity. Signal verification links cover plan/outcome, not OHLC. "
                           "No quantities, fees or equity model.",
        },
        "methodology": "Terminal signal outcomes by close time (UTC); eligible immutable records only. "
                       "Withdrawn and never-distributed historical alerts excluded. R is not account PnL or execution.",
        "items": items,
    }


def discord_messages(report: dict) -> list[dict]:
    """Deterministic message payloads for review; caller owns thread/ACL/write receipts."""
    month = report["month"]
    rate = report["win_rate"]
    avg = report["average_r"]
    # A render clock alone must not produce edits. JSON retains the precise as-of time.
    if report["provisional"]:
        stamp = max((x["closed_at"] for x in report["items"]), default=report.get("period_start", report["as_of"]))
        stamp_label = "Last terminal close" if report["items"] else "Period start"
    else:
        stamp = report.get("period_end_exclusive", report["as_of"])
        stamp_label = "Period end"
    header = (
        f"**Curren | Monthly signal report · {month} (UTC)**\n"
        f"{'Provisional month-to-date' if report['provisional'] else 'Completed calendar month'}"
        f" · {stamp_label} <t:{int(_parse_time(stamp).timestamp())}:f>\n"
    )
    if rate is None:
        header += "No scored closes."
    else:
        header += (
            f"**{report['sample_size']} scored closes** · {report['wins']} wins · "
            f"{report['losses']} losses · {report['breakeven']} BE\n"
            f"Net: **{report['net_r']:+.2f}R** · Win rate: {rate:.1%} · Avg: {avg:+.2f}R"
        )
    header += (
        f"\nTerminal records: {report['terminal_count']} · Expired: {report['expired']} "
        f"· Unscored closes: {report['closed_unscored']}\n"
        f"{report['methodology']}\n[Track record](<https://curren.tech/record>)"
    )
    evidence = report.get("price_evidence")
    if evidence:
        count = evidence["observed_count"]
        coverage = f"{count}/{evidence['closed_count']} closes"
        extrema = (f"{evidence['best_observed_move_pct']:+.2f}% / {evidence['worst_observed_move_pct']:+.2f}%"
                   if count else "N/A")
        path_count = evidence["full_path_count"]
        paths = (f"{evidence['max_favorable_excursion_pct']:+.2f}% / {evidence['max_adverse_excursion_pct']:+.2f}%"
                 if path_count else "N/A")
        header += (
            f"\nBest / worst recorded event moves: {extrema} ({coverage})."
            "\nUnlevered entry-event to later target/stop/close observations, not fills or a continuous price path."
            f"\nFull-path MFE/MAE: {paths} ({path_count}/{evidence['closed_count']} closes covered)."
            "\nPosition return and equity peak, drawdown and net return: N/A (no fills/equity model)."
            "\nVerify links cover signal plan/outcome, not market tape. Accepted market export digest in JSON."
        )
    pages = [header]
    for side in ("long", "short"):
        section = [x for x in report["items"] if x["side"] == side]
        if not section:
            continue
        prefix = f"**{month} · {side.title()} outcomes ({len(section)})**"
        page = prefix
        for item in section:
            value = item["realized_r"]
            result = ("Expired" if item["status"] == "expired" else "Unscored" if value is None else
                      f"{'WIN' if value > 0 else 'LOSS' if value < 0 else 'BE'} {value:+.2f}R")
            line = (
                f"\n• **{item['symbol']}** · {result} · "
                f"<t:{int(_parse_time(item['closed_at']).timestamp())}:d> · "
                f"[Verify](<https://api.curren.tech/v1/signals/{item['id']}/verification>)"
            )
            if item.get("observed_favorable_move_pct") is not None:
                line += (f" · Event range {item['observed_adverse_move_pct']:+.2f}%"
                         f" to {item['observed_favorable_move_pct']:+.2f}%")
            if item.get("max_favorable_excursion_pct") is not None:
                line += (f" · MFE {item['max_favorable_excursion_pct']:+.2f}%"
                         f" / MAE {item['max_adverse_excursion_pct']:+.2f}%")
            if len(page) + len(line) > _LIMIT:
                pages.append(page)
                page = prefix + " · continued"
            page += line
        pages.append(page)
    if any(len(page) > _LIMIT for page in pages):
        raise ValueError("Discord report exceeds safe message limit")
    return [{"content": page, "allowed_mentions": {"parse": []}} for page in pages]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--month", required=True)
    parser.add_argument("--discord", action="store_true", help="Render payloads; never send")
    parser.add_argument("--market-paths", type=Path, help="Optional accepted sanitized OHLC evidence export")
    parser.add_argument("--market-paths-sha256", help="Independently trusted digest for that exact export")
    args = parser.parse_args()
    if bool(args.market_paths) != bool(args.market_paths_sha256):
        parser.error("--market-paths and --market-paths-sha256 must be supplied together")
    evidence = load_paths(args.market_paths, args.market_paths_sha256) if args.market_paths else None
    report = monthly_report(args.db, args.month, market_paths=evidence)
    print(json.dumps(discord_messages(report) if args.discord else report, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
