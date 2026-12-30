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

from curren.store import CUSTOMER_HIDDEN_IDS, OUTCOME_RECORD_VERSION, RECORD_VERSION, _iso, _parse_time

_MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])", re.ASCII)
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}", re.ASCII)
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


def monthly_report(path: str | Path, month: str, *, now: datetime | None = None) -> dict:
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
            or not isinstance(signal_id, str) or not _ID.fullmatch(signal_id)
            or not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol)
            or side not in {"long", "short"}
        ):
            raise ValueError("inconsistent immutable report row")
        value = row["realized_r"]
        if value is not None and not math.isfinite(value):
            raise ValueError("nonfinite outcome")
        items.append({
            "id": signal_id, "symbol": symbol, "side": side,
            "status": row["status"], "closed_at": row["closed_at"],
            "realized_r": value if row["status"] == "closed" else None,
        })
    values = [x["realized_r"] for x in items if x["status"] == "closed" and x["realized_r"] is not None]
    wins = sum(v > 0 for v in values)
    losses = sum(v < 0 for v in values)
    breakeven = sum(v == 0 for v in values)
    total = math.fsum(values)
    return {
        "month": month, "timezone": "UTC", "period_start": _iso(start),
        "period_end_exclusive": _iso(cutoff), "as_of": _iso(now),
        "provisional": now < end, "terminal_count": len(items),
        "sample_size": len(values), "wins": wins, "losses": losses, "breakeven": breakeven,
        "expired": sum(x["status"] == "expired" for x in items),
        "closed_unscored": sum(x["status"] == "closed" and x["realized_r"] is None for x in items),
        "win_rate": wins / len(values) if values else None,
        "net_r": total, "average_r": total / len(values) if values else None,
        "methodology": "Terminal signal outcomes by close time (UTC); eligible immutable records only. "
                       "Withdrawn and never-distributed historical alerts excluded. R is not account PnL or execution.",
        "items": items,
    }


def discord_messages(report: dict) -> list[dict]:
    """Deterministic message payloads for review; caller owns thread/ACL/write receipts."""
    month = report["month"]
    rate = report["win_rate"]
    avg = report["average_r"]
    header = (
        f"**Curren | Monthly signal report · {month} (UTC)**\n"
        f"{'Provisional month-to-date' if report['provisional'] else 'Completed calendar month'}"
        f" · As of <t:{int(_parse_time(report['as_of']).timestamp())}:f>\n"
        f"**{report['sample_size']} scored closes** · {report['wins']} wins · "
        f"{report['losses']} losses · {report['breakeven']} BE\n"
        f"Net: **{report['net_r']:+.2f}R** · Win rate: {rate:.1%}" if rate is not None else
        f"**Curren | Monthly signal report · {month} (UTC)**\nNo scored closes. "
    )
    if rate is not None:
        header += f" · Avg: {avg:+.2f}R"
    header += (
        f"\nTerminal records: {report['terminal_count']} · Expired: {report['expired']} "
        f"· Unscored closes: {report['closed_unscored']}\n"
        f"{report['methodology']}\n[Track record](<https://curren.tech/record>)"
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
    args = parser.parse_args()
    report = monthly_report(args.db, args.month)
    print(json.dumps(discord_messages(report) if args.discord else report, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
