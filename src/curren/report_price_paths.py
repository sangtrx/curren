"""Validate an optional, operator-pinned public market-path export for reporting.

A matching digest establishes byte identity, not provider authenticity. Only use
an independently accepted export; the reporting layer never fetches market data.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path


@dataclass(frozen=True)
class MarketPathExport:
    signals: dict
    sha256: str


def load_paths(path: Path, expected_sha256: str) -> MarketPathExport:
    with path.open("rb") as source:
        raw = source.read(32 * 1024 * 1024 + 1)
    if len(raw) > 32 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("market-path export exceeds limit or digest does not match")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("schema") != "curren-report-market-paths.v1":
        raise ValueError("invalid market-path export")
    paths = data.get("signals")
    if not isinstance(paths, list):
        raise ValueError("invalid market-path signals")
    result = {}
    for item in paths:
        if not isinstance(item, dict) or not isinstance(item.get("signal_id"), str):
            raise ValueError("invalid market-path signal")
        key = item["signal_id"]
        if key in result:
            raise ValueError("ambiguous market-path signal")
        result[key] = item
    return MarketPathExport(result, expected_sha256)


def _time(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("missing timestamp")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("naive market timestamp")
    return dt.astimezone(UTC)


def _price(value: float) -> bool:
    return type(value) in (float, int) and math.isfinite(value) and value > 0


# Canonical producer exit reason, not a guess from price, R or the last
# milestone. TP3 may be a nonterminal runner milestone.
_TERMINAL_BY_EXIT_REASON = {
    "tp3": "tp3_hit",
    "stop_loss": "sl_hit",
    "stop_after_tp": "sl_hit",
    "manual_close": "manual_close",
}
_TERMINAL_EVENTS = frozenset(_TERMINAL_BY_EXIT_REASON.values())


def terminal_observation(outcome: dict, events: list) -> float | None:
    if outcome["status"] != "closed":
        return None
    reason = outcome.get("exit_reason")
    if not isinstance(reason, str) or reason not in _TERMINAL_BY_EXIT_REASON:
        return None
    # A second terminal-capable milestone with the same timestamp leaves
    # intra-bar ordering ambiguous, even if its price was not published.
    terminal = [e for e in events if e["event_type"] in _TERMINAL_EVENTS
                and e["event_at"] == outcome["closed_at"]]
    if len(terminal) != 1 or terminal[0]["event_type"] != _TERMINAL_BY_EXIT_REASON[reason]:
        return None
    price = terminal[0]["price"]
    return price if _price(price) else None


def excursion(path: dict | None, *, plan: dict, outcome: dict, plan_hash: str,
              outcome_hash: str, events: list) -> tuple[float, float] | None:
    """Full-window unlevered moves only. A gap, overlap or clipped wick means N/A."""
    if path is None or outcome["status"] != "closed":
        return None
    try:
        if (path["signal_id"] != plan["id"] or path["symbol"] != plan["symbol"] or path["side"] != plan["side"]
                or path["plan_sha256"] != plan_hash or path["outcome_sha256"] != outcome_hash
                or not isinstance(path["venue"], str) or not path["venue"].strip()
                or not _price(plan["entry"]) or not _price(plan["stop"])
                or (plan["side"] == "long" and plan["stop"] >= plan["entry"])
                or (plan["side"] == "short" and plan["stop"] <= plan["entry"])):
            return None
        # Matching on time alone could mistake a partial exit or stop adjustment for the final mark.
        entered = [e for e in events if e["event_type"] == "entry_hit"]
        if len(entered) != 1:
            return None
        start, close = _time(entered[0]["event_at"]), _time(outcome["closed_at"])
        entry = entered[0]["price"]
        if (not _price(entry) or not _price(path["entry_price"]) or entry != path["entry_price"] or start != _time(path["entry_at"])
                or start < _time(plan["published_at"]) or start >= close or close != _time(path["closed_at"])):
            return None
        seconds = path["bar_seconds"]
        if type(seconds) is not int or seconds not in (1, 60, 300, 900, 1800, 3600, 14400, 86400):
            return None
        bars = path["bars"]
        if not isinstance(bars, list) or not bars:
            return None
        step = timedelta(seconds=seconds)
        if (start - datetime(1970, 1, 1, tzinfo=UTC)) % step:
            return None
        cursor = start
        peak = trough = entry
        for bar in bars:
            left, right = _time(bar["open_time"]), _time(bar["close_time"])
            opened, high, low, closed = (bar[k] for k in ("open", "high", "low", "close"))
            if (left != cursor or right - left != step or right > close
                    or not all(_price(v) for v in (opened, high, low, closed))
                    or not low <= min(opened, closed) <= max(opened, closed) <= high):
                return None
            peak, trough, cursor = max(peak, high), min(trough, low), right
        if cursor != close or bars[0]["open"] != entry:
            return None
        # A bound file must also agree with priced lifecycle milestones inside
        # the path. At a candle boundary, either adjacent candle may contain it.
        for event in events:
            if event["event_type"] not in {"tp1_hit", "tp2_hit", "tp3_hit", "sl_hit", "manual_close"}:
                continue
            at, value = _time(event["event_at"]), event["price"]
            if at <= start or at >= close or value is None:
                continue
            index, offset = divmod(at - start, step)
            candidates = (index,) if offset else (index - 1, index)
            if not _price(value) or not any(
                0 <= i < len(bars) and bars[i]["low"] <= value <= bars[i]["high"] for i in candidates
            ):
                return None
        # The exact endpoint must match the immutable reason and canonical
        # terminal lifecycle event; no other milestone can substitute for it.
        terminal = terminal_observation(outcome, events)
        if terminal is None or terminal != bars[-1]["close"]:
            return None
        scale = 100 if plan["side"] == "long" else -100
        moves = ((peak - entry) / entry * scale, (trough - entry) / entry * scale)
        return (max(moves), min(moves)) if all(math.isfinite(v) for v in moves) else None
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
