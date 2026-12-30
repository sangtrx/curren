from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from curren.models import (
    IngestResult,
    LifecycleEvent,
    PublicationBatch,
    PublicationSignal,
    Signal,
    SignalList,
    SignalStatus,
    Target,
    TrackRecord,
    VerificationRecord,
)

RECORD_VERSION = "signal-publication.v1"
OUTCOME_RECORD_VERSION = "signal-outcome.v1"
TERMINAL_STATUSES = frozenset({SignalStatus.CLOSED.value, SignalStatus.EXPIRED.value})
# Exact provider-withdrawn customer alerts; preserve stored records, never expose them.
# Keep in parity with the public replica withdrawal migration.
WITHDRAWN_CUSTOMER_ALERT_IDS = (
    "sig_4da0306eb63091484e63e75c",
    "sig_594ea628378c090e519735e1",
    "sig_cc5d7cd6c44bc0820b43abd0",
)
# Dated correction: previously visible records without customer distribution.
# Retain every raw record; apply the same visibility boundary to all read tiers.
UNDISTRIBUTED_CUSTOMER_ALERT_IDS = (
    "sig_014d49067d5085704e88e751",
    "sig_01711e750f3a12389acf23fd",
    "sig_0283c5329cfa8bc904981a13",
    "sig_03adba4d3887f6a28f907222",
    "sig_03e55047354758fdd7b3b20a",
    "sig_03e9d6bcd92dae6ff1c2e8b9",
    "sig_07c5be91380df78b0340d8a2",
    "sig_0aaac1c665c4414f59efde99",
    "sig_0c8e268f14be4fa8c09bd192",
    "sig_0db100a6c4234eb5d041763d",
    "sig_0ecdb0f862718157589dd3f4",
    "sig_0f3a39e02dea0c54f09370af",
    "sig_1148440f28f4c724e11420fd",
    "sig_13e9d9c26c971ab6f1836310",
    "sig_157f31e779619a0ff0793609",
    "sig_1974a186f03e6fa72a25d20a",
    "sig_1a4efe9385755ed897e8bf2a",
    "sig_1a8f557f2180a929516a058c",
    "sig_1c9423a43678913d3e3c3578",
    "sig_1f0c97f7c2b5998662d8c4e0",
    "sig_225cd59e373b1beeed65cb61",
    "sig_227d99444338a576f1677b25",
    "sig_275d3189c43c23ddae0e1d0a",
    "sig_281d55a82c053f6230e31243",
    "sig_31fb99a5eb9a3b13dd693b61",
    "sig_338a9768cf69e8e5df3545ea",
    "sig_34dec3a4fcfa379f70fe5da8",
    "sig_38009935e5b7bde5f9fa5bb4",
    "sig_3b18641b69f07f2730fe4eb5",
    "sig_417ddcd33464af705acb97d8",
    "sig_45404f91e98ebb96d8e7749d",
    "sig_4565cb5ac0023364381bb46f",
    "sig_46ff688408e02d91923002bb",
    "sig_476382c70643b140b7a97a04",
    "sig_48ecf1d4bd8b4ad14704612c",
    "sig_4a38e5e85fbda8205f683501",
    "sig_4d49bba5b884cd91186f9a1c",
    "sig_51fa11d1cb6c5bbb2b2ab2a2",
    "sig_5778e6f7a3e7926b5fd7d1f3",
    "sig_5b61a913b71f1e57bc1eb7b7",
    "sig_5ba117f18de7270c382c4dc9",
    "sig_5d7ac5fe7167ab553b5da685",
    "sig_5dce2ceff02e2b7c0c1787c3",
    "sig_5ec248e6e94907432a9832a3",
    "sig_65444fdabdbd438b531d9c30",
    "sig_6b205463291795caedd04973",
    "sig_70b817d08c1dd18c09150fd2",
    "sig_71357f6a5bfa94a024f54d75",
    "sig_72c421454fd24a5568ce7a46",
    "sig_7b72e0a8c941e3068d24d85d",
    "sig_7e4a85e58593bfe193ab5f84",
    "sig_7efa135f7c2f7ec2a398e25a",
    "sig_7fe9e34c5d83c301829a3ce0",
    "sig_83284a7a81e2fc6725856278",
    "sig_851de2c193c2e41d61ecaca4",
    "sig_86fbd249570d40d4277d8855",
    "sig_8b9cd16e094f48102562cb56",
    "sig_8bcfb0e2490e6f3fc31d705f",
    "sig_8bd3fa6278aee0d0db6dc997",
    "sig_8c5ead5e01e16ecea8c1cebe",
    "sig_8da7363d208bc9651544e4d8",
    "sig_8efb36e9707e7ea485bfd0e8",
    "sig_8fe148550979fcfe8a898dc9",
    "sig_90626dc2d6f5fcf1d94f4add",
    "sig_912416663af6d5ee3515bd66",
    "sig_9234bb3d8c37dfd80616d30d",
    "sig_956863a51d8113493ca3c97d",
    "sig_9735023f667e7ecb0c5b68e4",
    "sig_a26eff1b497432a5cb3c668d",
    "sig_a2d2b7640e08d1a7991134e4",
    "sig_a3bea1a5eee64622829e36ae",
    "sig_a47c438e935d24f3b4ef29d1",
    "sig_a48ee66bad2929be8703a161",
    "sig_a6002249535b525f82dfa299",
    "sig_a7c74d9241e6a0f6b65806bd",
    "sig_aa78d14964928230030b0776",
    "sig_ad11ba4c9b7f8a40601e8ea3",
    "sig_af37be8bb396dbc9ce2010c5",
    "sig_b06a63556b23d02400f5b8cc",
    "sig_b0e2fb1063b2392874120bb5",
    "sig_b19e61a8432f5186a13598e5",
    "sig_b21655bef608d0345d0176c8",
    "sig_b5738cabd5e319b9983816d3",
    "sig_b7ff24a680d1129f7a364a26",
    "sig_bbab5c0c6912af4cbfb17241",
    "sig_bbdb57cc7ddc1b14570acae3",
    "sig_be2388fba53f23ef5411af1c",
    "sig_c9d196f171bbbb1d55cb2cb6",
    "sig_cdba65d6c69045b59370602c",
    "sig_cde2a78838a6bd4aa403db3b",
    "sig_ce5c408073f21740c50b9eee",
    "sig_d0dd1c91497460ffdf3ce552",
    "sig_d2b4b9faedc1ffa05024b917",
    "sig_d553465f1ed245ab662b64ee",
    "sig_d56e5836fb16a1ef7188511f",
    "sig_d8ca5dfd470fddfa9d1d5558",
    "sig_e2549d6e5fa7d66b6a38467e",
    "sig_e496defbc0bcb5cceb6bbdf3",
    "sig_e49b3a304b02b1ab1beb1368",
    "sig_e6b308fc96be9b852e5bcc61",
    "sig_e804f5e23de300a04dc12b74",
    "sig_ebac777ca3e720df846dfeb6",
    "sig_ec1000b272a64e3a98895e56",
    "sig_ec82a7a3279604c2ad645fe1",
    "sig_ec979d1d1ed8c1bb97416a09",
    "sig_ed92a3e442aaf6aae27f5f99",
    "sig_eea380302a452f9380be17fe",
    "sig_efbb608057b493da10e0e570",
    "sig_f461a16b3e9abcda573e5ad4",
    "sig_f46ae084b80a483967e3da81",
    "sig_f5c19b5264b4e890c372d095",
    "sig_f5fa5b14d8144949f9d1a760",
    "sig_f7c5168d17a79da17f157c49",
    "sig_f92fbbc2e00d0e0238f418a3",
    "sig_fbf292e8a032f6259a68ea20",
    "sig_fdd41f293df3847fa424b734",
    "sig_fe6733fd72179f8b366bbda2",
)
CUSTOMER_HIDDEN_IDS = (*WITHDRAWN_CUSTOMER_ALERT_IDS, *UNDISTRIBUTED_CUSTOMER_ALERT_IDS)
_HIDDEN_PLACEHOLDERS = ", ".join("?" for _ in CUSTOMER_HIDDEN_IDS)


class PublicationConflict(RuntimeError):
    pass


class SignalNotFound(LookupError):
    pass


@dataclass(frozen=True)
class AccessPolicy:
    tier: str = "public"

    @property
    def realtime(self) -> bool:
        return self.tier in {"premium", "agent"}


class ReadStore:
    """SQLite-backed, read-optimized Curren publication store.

    The private signal runtime remains the source of truth. This store accepts
    only sanitized projections, locks the original trade-plan fields on first
    publication, rejects stale per-signal projections, locks terminal outcomes
    and terminal result projections, and keeps lifecycle events append-only.
    """

    def __init__(self, path: str | Path, *, public_delay_seconds: int = 1800) -> None:
        self.path = str(path)
        self.public_delay_seconds = max(0, int(public_delay_seconds))

    def initialize(self) -> None:
        path = Path(self.path)
        if path.parent != Path(""):
            path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=NORMAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS signals (
                    id TEXT PRIMARY KEY,
                    source TEXT,
                    source_generated_at TEXT,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    status TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    public_available_at TEXT NOT NULL,
                    entry REAL,
                    stop REAL,
                    targets_json TEXT NOT NULL,
                    mark REAL,
                    current_r REAL,
                    peak_r REAL,
                    realized_r REAL,
                    closed_at TEXT,
                    exit_reason TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS ix_signals_status_published
                    ON signals(status, published_at DESC);
                CREATE INDEX IF NOT EXISTS ix_signals_symbol_published
                    ON signals(symbol, published_at DESC);
                CREATE INDEX IF NOT EXISTS ix_signals_closed
                    ON signals(closed_at DESC);

                CREATE TABLE IF NOT EXISTS publication_records (
                    signal_id TEXT PRIMARY KEY,
                    published_at TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    record_version TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    FOREIGN KEY(signal_id) REFERENCES signals(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS outcome_records (
                    signal_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    realized_r REAL,
                    closed_at TEXT NOT NULL,
                    exit_reason TEXT,
                    content_hash TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    record_version TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    FOREIGN KEY(signal_id) REFERENCES signals(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS lifecycle_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    signal_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    event_at TEXT NOT NULL,
                    price REAL,
                    r_multiple REAL,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(signal_id, event_type, event_at),
                    FOREIGN KEY(signal_id) REFERENCES signals(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS ix_lifecycle_signal_time
                    ON lifecycle_events(signal_id, event_at, id);
                """
            )
            _ensure_column(connection, "signals", "source", "TEXT")
            _ensure_column(connection, "signals", "source_generated_at", "TEXT")

    def signal_count(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM signals").fetchone()
        return int(row["count"] if row else 0)

    def ingest(self, batch: PublicationBatch) -> IngestResult:
        accepted = len(batch.signals)
        inserted = 0
        updated = 0
        stale_ignored = 0
        lifecycle_inserted = 0
        outcome_inserted = 0
        now = datetime.now(UTC)
        generated_at = _utc(batch.generated_at)

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                for signal in batch.signals:
                    was_inserted, was_stale, added_events, added_outcome = self._upsert_signal(
                        connection,
                        signal,
                        source=batch.source,
                        generated_at=generated_at,
                        now=now,
                    )
                    if was_stale:
                        stale_ignored += 1
                        continue
                    if was_inserted:
                        inserted += 1
                    else:
                        updated += 1
                    lifecycle_inserted += added_events
                    outcome_inserted += int(added_outcome)
                connection.commit()
            except Exception:
                connection.rollback()
                raise

        return IngestResult(
            accepted=accepted,
            inserted=inserted,
            updated=updated,
            stale_ignored=stale_ignored,
            lifecycle_events_inserted=lifecycle_inserted,
            outcome_records_inserted=outcome_inserted,
        )

    def list_signals(
        self,
        *,
        status: str = "active",
        symbol: str | None = None,
        limit: int = 20,
        policy: AccessPolicy | None = None,
        now: datetime | None = None,
    ) -> SignalList:
        policy = policy or AccessPolicy()
        now = _utc(now or datetime.now(UTC))
        normalized_status = SignalStatus(status.strip().lower()).value
        clauses = ["status = ?", f"id NOT IN ({_HIDDEN_PLACEHOLDERS})"]
        parameters: list[Any] = [normalized_status, *CUSTOMER_HIDDEN_IDS]

        if normalized_status in TERMINAL_STATUSES:
            clauses.append("EXISTS (SELECT 1 FROM outcome_records AS o WHERE o.signal_id = signals.id)")

        if symbol:
            clauses.append("symbol = ?")
            parameters.append(symbol.upper())

        if not policy.realtime and normalized_status in {SignalStatus.PENDING.value, SignalStatus.ACTIVE.value}:
            clauses.append("public_available_at <= ?")
            parameters.append(_iso(now))

        query = "SELECT * FROM signals WHERE " + " AND ".join(clauses)
        query += " ORDER BY published_at DESC, id DESC LIMIT ?"
        parameters.append(limit)

        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return SignalList(items=[self._signal_from_row(row, policy=policy) for row in rows], next_cursor=None)

    def recent_results(self, *, limit: int = 20, policy: AccessPolicy | None = None) -> SignalList:
        """Return only terminal projections backed by an immutable outcome record."""

        policy = policy or AccessPolicy()
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT s.*
                FROM signals AS s
                INNER JOIN outcome_records AS o ON o.signal_id = s.id
                WHERE s.status IN ('closed', 'expired')
                  AND s.id NOT IN ({_HIDDEN_PLACEHOLDERS})
                ORDER BY s.closed_at DESC, s.id DESC
                LIMIT ?
                """,
                (*CUSTOMER_HIDDEN_IDS, limit),
            ).fetchall()
        return SignalList(items=[self._signal_from_row(row, policy=policy) for row in rows], next_cursor=None)

    def get_signal(
        self,
        signal_id: str,
        *,
        policy: AccessPolicy | None = None,
        now: datetime | None = None,
    ) -> Signal:
        policy = policy or AccessPolicy()
        now = _utc(now or datetime.now(UTC))
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM signals WHERE id = ?", (signal_id,)).fetchone()
            has_outcome = False
            if row is not None and row["status"].lower() in TERMINAL_STATUSES:
                has_outcome = (
                    connection.execute("SELECT 1 FROM outcome_records WHERE signal_id = ?", (signal_id,)).fetchone()
                    is not None
                )
        if row is None:
            raise SignalNotFound(signal_id)
        if row["status"].lower() in TERMINAL_STATUSES and not has_outcome:
            raise SignalNotFound(signal_id)
        if not self._row_visible(row, policy=policy, now=now):
            raise SignalNotFound(signal_id)
        return self._signal_from_row(row, policy=policy)

    def lifecycle(
        self,
        signal_id: str,
        *,
        policy: AccessPolicy | None = None,
        now: datetime | None = None,
    ) -> list[LifecycleEvent]:
        policy = policy or AccessPolicy()
        now = _utc(now or datetime.now(UTC))
        signal = self.get_signal(signal_id, policy=policy, now=now)

        parameters: list[Any] = [signal_id]
        query = "SELECT * FROM lifecycle_events WHERE signal_id = ?"
        if not policy.realtime and str(signal.status) not in TERMINAL_STATUSES:
            visible_before = now - timedelta(seconds=self.public_delay_seconds)
            query += " AND event_at <= ?"
            parameters.append(_iso(visible_before))
        query += " ORDER BY event_at ASC, id ASC"

        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()

        reveal_prices = policy.realtime or str(signal.status) in TERMINAL_STATUSES
        return [
            LifecycleEvent(
                event_type=row["event_type"],
                event_at=_parse_time(row["event_at"]),
                price=row["price"] if reveal_prices else None,
                r_multiple=row["r_multiple"],
            )
            for row in rows
        ]

    def track_record(self) -> TrackRecord:
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT realized_r
                FROM outcome_records
                WHERE status = 'closed' AND realized_r IS NOT NULL
                  AND signal_id NOT IN ({_HIDDEN_PLACEHOLDERS})
                """,
                CUSTOMER_HIDDEN_IDS,
            ).fetchall()
        values = [float(row["realized_r"]) for row in rows]
        wins = sum(1 for value in values if value > 0)
        losses = sum(1 for value in values if value < 0)
        breakeven = sum(1 for value in values if value == 0)
        sample = len(values)
        net_r = sum(values) if values else 0.0
        return TrackRecord(
            sample_size=sample,
            wins=wins,
            losses=losses,
            breakeven=breakeven,
            win_rate=(wins / sample) if sample else None,
            net_r=net_r,
            average_r=(net_r / sample) if sample else None,
            as_of=datetime.now(UTC),
            methodology=(
                "Immutable terminal outcome records with a recorded realized R multiple; wins, losses and "
                "breakeven are classified by the sign of realized R. Withdrawn and never-distributed customer alerts are excluded."
            ),
        )

    def verification(
        self,
        signal_id: str,
        *,
        policy: AccessPolicy | None = None,
        now: datetime | None = None,
    ) -> VerificationRecord:
        self.get_signal(signal_id, policy=policy, now=now)
        with self._connect() as connection:
            publication = connection.execute(
                "SELECT * FROM publication_records WHERE signal_id = ?",
                (signal_id,),
            ).fetchone()
            outcome = connection.execute(
                "SELECT * FROM outcome_records WHERE signal_id = ?",
                (signal_id,),
            ).fetchone()
        if publication is None:
            raise SignalNotFound(signal_id)

        publication_calculated = hashlib.sha256(publication["snapshot_json"].encode("utf-8")).hexdigest()
        outcome_hash: str | None = None
        outcome_verified: bool | None = None
        outcome_version: str | None = None
        outcome_recorded_at: datetime | None = None
        if outcome is not None:
            calculated = hashlib.sha256(outcome["snapshot_json"].encode("utf-8")).hexdigest()
            outcome_hash = f"sha256:{outcome['content_hash']}"
            outcome_verified = calculated == outcome["content_hash"]
            outcome_version = outcome["record_version"]
            outcome_recorded_at = _parse_time(outcome["recorded_at"])

        return VerificationRecord(
            signal_id=signal_id,
            published_at=_parse_time(publication["published_at"]),
            content_hash=f"sha256:{publication['content_hash']}",
            verified=publication_calculated == publication["content_hash"],
            immutable=True,
            record_version=publication["record_version"],
            recorded_at=_parse_time(publication["recorded_at"]),
            outcome_content_hash=outcome_hash,
            outcome_verified=outcome_verified,
            outcome_record_version=outcome_version,
            outcome_recorded_at=outcome_recorded_at,
        )

    def public_summary(self) -> dict[str, Any]:
        active = self.list_signals(status=SignalStatus.ACTIVE.value, limit=3, policy=AccessPolicy("public"))
        results = self.recent_results(limit=5, policy=AccessPolicy("public"))
        return {
            "active_count": self._public_active_count(),
            "delayed_signals": active.items,
            "recent_results": results.items,
            "as_of": datetime.now(UTC),
        }

    def _public_active_count(self) -> int:
        now = _iso(datetime.now(UTC))
        with self._connect() as connection:
            row = connection.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE status = 'active'
                  AND public_available_at <= ?
                  AND id NOT IN ({_HIDDEN_PLACEHOLDERS})
                """,
                (now, *CUSTOMER_HIDDEN_IDS),
            ).fetchone()
        return int(row["count"] if row else 0)

    def _upsert_signal(
        self,
        connection: sqlite3.Connection,
        signal: PublicationSignal,
        *,
        source: str,
        generated_at: datetime,
        now: datetime,
    ) -> tuple[bool, bool, int, bool]:
        published_at = _utc(signal.published_at)
        public_available_at = _utc(
            signal.public_available_at or published_at + timedelta(seconds=self.public_delay_seconds)
        )
        existing_signal = connection.execute("SELECT * FROM signals WHERE id = ?", (signal.id,)).fetchone()
        if existing_signal is not None:
            existing_source = existing_signal["source"]
            if existing_source is not None and existing_source != source:
                raise PublicationConflict(f"publication source changed for {signal.id}")
            previous_generated_at = existing_signal["source_generated_at"]
            if previous_generated_at is not None and generated_at <= _parse_time(previous_generated_at):
                return False, True, 0, False
            if existing_signal["status"].lower() in TERMINAL_STATUSES and signal.status.value not in TERMINAL_STATUSES:
                raise PublicationConflict(f"terminal signal cannot return to a live state for {signal.id}")
            public_available_at = _parse_time(existing_signal["public_available_at"])

        immutable_json = _canonical_snapshot(signal)
        content_hash = hashlib.sha256(immutable_json.encode("utf-8")).hexdigest()
        existing_record = connection.execute(
            "SELECT content_hash FROM publication_records WHERE signal_id = ?",
            (signal.id,),
        ).fetchone()
        if existing_record is not None and existing_record["content_hash"] != content_hash:
            raise PublicationConflict(f"immutable publication fields changed for {signal.id}")

        outcome_json: str | None = None
        outcome_hash: str | None = None
        existing_outcome = connection.execute(
            "SELECT content_hash FROM outcome_records WHERE signal_id = ?",
            (signal.id,),
        ).fetchone()
        if signal.status.value in TERMINAL_STATUSES:
            outcome_json = _canonical_outcome(signal)
            outcome_hash = hashlib.sha256(outcome_json.encode("utf-8")).hexdigest()
            if existing_outcome is not None and existing_outcome["content_hash"] != outcome_hash:
                raise PublicationConflict(f"immutable terminal outcome changed for {signal.id}")

        targets_json = json.dumps(
            [target.model_dump(mode="json") for target in signal.targets],
            sort_keys=True,
            separators=(",", ":"),
        )

        terminal_locked = existing_signal is not None and existing_outcome is not None
        if terminal_locked:
            incoming_projection = _terminal_projection_snapshot(signal, targets_json=targets_json)
            stored_projection = _terminal_projection_snapshot_from_row(existing_signal)
            if incoming_projection != stored_projection:
                raise PublicationConflict(f"immutable terminal projection changed for {signal.id}")
            connection.execute(
                "UPDATE signals SET source_generated_at = ?, updated_at = ? WHERE id = ?",
                (_iso(generated_at), _iso(now), signal.id),
            )
        else:
            values = (
                signal.id,
                source,
                _iso(generated_at),
                signal.symbol,
                signal.side.value,
                signal.status.value,
                _iso(published_at),
                _iso(public_available_at),
                signal.entry,
                signal.stop,
                targets_json,
                signal.mark,
                None if signal.status.value in TERMINAL_STATUSES else signal.current_r,
                signal.peak_r,
                signal.realized_r,
                _iso(_utc(signal.closed_at)) if signal.closed_at else None,
                signal.exit_reason,
                _iso(now),
            )
            connection.execute(
                """
                INSERT INTO signals (
                    id, source, source_generated_at, symbol, side, status,
                    published_at, public_available_at, entry, stop, targets_json,
                    mark, current_r, peak_r, realized_r, closed_at, exit_reason, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    source = COALESCE(signals.source, excluded.source),
                    source_generated_at = excluded.source_generated_at,
                    status = excluded.status,
                    public_available_at = excluded.public_available_at,
                    targets_json = excluded.targets_json,
                    mark = excluded.mark,
                    current_r = excluded.current_r,
                    peak_r = excluded.peak_r,
                    realized_r = excluded.realized_r,
                    closed_at = excluded.closed_at,
                    exit_reason = excluded.exit_reason,
                    updated_at = excluded.updated_at
                """,
                values,
            )

        if existing_record is None:
            connection.execute(
                """
                INSERT INTO publication_records (
                    signal_id, published_at, content_hash, snapshot_json, record_version, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (signal.id, _iso(published_at), content_hash, immutable_json, RECORD_VERSION, _iso(now)),
            )

        outcome_inserted = False
        if outcome_json is not None and outcome_hash is not None and existing_outcome is None:
            connection.execute(
                """
                INSERT INTO outcome_records (
                    signal_id, status, realized_r, closed_at, exit_reason,
                    content_hash, snapshot_json, record_version, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal.id,
                    signal.status.value,
                    signal.realized_r,
                    _iso(_utc(signal.closed_at)),
                    signal.exit_reason,
                    outcome_hash,
                    outcome_json,
                    OUTCOME_RECORD_VERSION,
                    _iso(now),
                ),
            )
            outcome_inserted = True

        added_events = 0
        for event in signal.lifecycle:
            event_at = _iso(_utc(event.event_at))
            existing_event = connection.execute(
                """
                SELECT price, r_multiple FROM lifecycle_events
                WHERE signal_id = ? AND event_type = ? AND event_at = ?
                """,
                (signal.id, event.event_type, event_at),
            ).fetchone()
            if existing_event is not None:
                if existing_event["price"] != event.price or existing_event["r_multiple"] != event.r_multiple:
                    raise PublicationConflict(f"immutable lifecycle event changed for {signal.id}")
                continue
            connection.execute(
                """
                INSERT INTO lifecycle_events (
                    signal_id, event_type, event_at, price, r_multiple, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    signal.id,
                    event.event_type,
                    event_at,
                    event.price,
                    event.r_multiple,
                    _iso(now),
                ),
            )
            added_events += 1
        return existing_signal is None, False, added_events, outcome_inserted

    def _signal_from_row(self, row: sqlite3.Row, *, policy: AccessPolicy) -> Signal:
        closed_at = _parse_time(row["closed_at"]) if row["closed_at"] else None
        terminal = row["status"].lower() in TERMINAL_STATUSES
        reveal_levels = policy.realtime or terminal
        raw_targets = json.loads(row["targets_json"] or "[]")
        targets = [Target.model_validate(item) for item in raw_targets] if reveal_levels else []
        return Signal(
            id=row["id"],
            symbol=row["symbol"],
            side=row["side"],
            status=row["status"],
            published_at=_parse_time(row["published_at"]),
            available_at=(
                _parse_time(row["published_at"]) if policy.realtime else _parse_time(row["public_available_at"])
            ),
            entry=row["entry"] if reveal_levels else None,
            stop=row["stop"] if reveal_levels else None,
            targets=targets,
            mark=row["mark"],
            current_r=None if terminal else row["current_r"],
            peak_r=row["peak_r"],
            realized_r=row["realized_r"],
            closed_at=closed_at,
            exit_reason=row["exit_reason"],
            access=policy.tier,
        )

    def _row_visible(self, row: sqlite3.Row, *, policy: AccessPolicy, now: datetime) -> bool:
        if row["id"] in CUSTOMER_HIDDEN_IDS:
            return False
        if policy.realtime:
            return True
        if row["status"].lower() in TERMINAL_STATUSES:
            return True
        return _parse_time(row["public_available_at"]) <= now

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        # sqlite3's own context manager only commits/rolls back; close explicitly
        # so every request releases its file handle deterministically.
        connection = sqlite3.connect(self.path, timeout=5.0)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=5000")
            with connection:
                yield connection
        finally:
            connection.close()


def _canonical_snapshot(signal: PublicationSignal) -> str:
    payload = {
        "id": signal.id,
        "symbol": signal.symbol,
        "side": signal.side.value,
        "published_at": _iso(_utc(signal.published_at)),
        "entry": signal.entry,
        "stop": signal.stop,
        "targets": [target.price for target in signal.targets],
        "record_version": RECORD_VERSION,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _canonical_outcome(signal: PublicationSignal) -> str:
    if signal.closed_at is None:
        raise ValueError("terminal outcome requires closed_at")
    payload = {
        "signal_id": signal.id,
        "status": signal.status.value,
        "realized_r": signal.realized_r,
        "closed_at": _iso(_utc(signal.closed_at)),
        "exit_reason": signal.exit_reason,
        "record_version": OUTCOME_RECORD_VERSION,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _terminal_projection_snapshot(signal: PublicationSignal, *, targets_json: str) -> str:
    # current_r is live-only: a closed signal has no open remainder, so terminal rows store none
    # and a producer's terminal value (0.0 or null) is neither kept nor frozen.
    payload = {
        "status": signal.status.value,
        "targets": json.loads(targets_json),
        "mark": signal.mark,
        "peak_r": signal.peak_r,
        "realized_r": signal.realized_r,
        "closed_at": _iso(_utc(signal.closed_at)) if signal.closed_at else None,
        "exit_reason": signal.exit_reason,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _terminal_projection_snapshot_from_row(row: sqlite3.Row) -> str:
    payload = {
        "status": row["status"],
        "targets": json.loads(row["targets_json"] or "[]"),
        "mark": row["mark"],
        "peak_r": row["peak_r"],
        "realized_r": row["realized_r"],
        "closed_at": row["closed_at"],
        "exit_reason": row["exit_reason"],
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _ensure_column(connection: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    if any(row["name"] == column for row in rows):
        return
    connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamps must include a timezone")
    return value.astimezone(UTC)


def _iso(value: datetime) -> str:
    return _utc(value).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
