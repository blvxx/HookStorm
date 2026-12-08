"""SQLite persistence for normalized subscription snapshots and webhook receipts.

Only allowlisted identifiers and event metadata are stored. Raw webhook bodies, payment details,
email addresses, authorization headers, secrets, and customer payloads are never accepted.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock

from .models import ApplyResult, ApplyStatus, ProviderEvent, Subscription, SubscriptionStatus

_SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions (
    account_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    provider_subscription_id TEXT NOT NULL,
    plan_id TEXT NOT NULL,
    status TEXT NOT NULL,
    provider_updated_at TEXT NOT NULL,
    current_period_starts_at TEXT,
    current_period_ends_at TEXT,
    cancel_at_period_end INTEGER NOT NULL,
    grace_period_ends_at TEXT,
    PRIMARY KEY (account_id, product_id),
    UNIQUE (provider, provider_subscription_id)
);

CREATE TABLE IF NOT EXISTS processed_events (
    provider TEXT NOT NULL,
    event_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    received_at TEXT NOT NULL,
    payload_sha256 TEXT,
    outcome TEXT NOT NULL,
    processed_at TEXT NOT NULL,
    PRIMARY KEY (provider, event_id)
);

CREATE TABLE IF NOT EXISTS event_conflicts (
    conflict_id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    event_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    received_at TEXT NOT NULL,
    payload_sha256 TEXT,
    recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_event_conflicts_provider_event
    ON event_conflicts (provider, event_id);
"""


class SQLiteSubscriptionStore:
    """Small SQLite store for a single billing service instance or local prototype."""

    def __init__(self, database_path: str | Path = ":memory:") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._connection = sqlite3.connect(
            self.database_path,
            timeout=5.0,
            isolation_level=None,
            check_same_thread=False,
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 5000")
        self._connection.executescript(_SCHEMA)
        self._restrict_database_permissions()

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def __enter__(self) -> SQLiteSubscriptionStore:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def get_subscription(self, account_id: str, product_id: str) -> Subscription | None:
        with self._lock:
            row = self._connection.execute(
                """
                SELECT * FROM subscriptions
                WHERE account_id = ? AND product_id = ?
                """,
                (account_id, product_id),
            ).fetchone()
        return _subscription_from_row(row) if row is not None else None

    def apply_provider_event(self, event: ProviderEvent) -> ApplyResult:
        """Atomically deduplicate an event and apply its normalized subscription snapshot.

        Older provider snapshots are recorded but cannot overwrite newer state. Different
        snapshots with identical provider timestamps are marked ambiguous and require a fresh
        provider read/reconciliation rather than guessing an order.
        """
        if event.signature_verified is not True:
            raise ValueError("provider event must be signature-verified before persistence")

        subscription = event.subscription
        now = datetime.now(UTC).isoformat()

        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                inserted = self._connection.execute(
                    """
                    INSERT OR IGNORE INTO processed_events (
                        provider, event_id, event_type, received_at, payload_sha256,
                        outcome, processed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.provider,
                        event.event_id,
                        event.event_type,
                        _dump_datetime(event.received_at),
                        event.payload_sha256,
                        "received",
                        now,
                    ),
                ).rowcount

                if inserted == 0:
                    existing_event = self._connection.execute(
                        """
                        SELECT event_type, payload_sha256, outcome
                        FROM processed_events
                        WHERE provider = ? AND event_id = ?
                        """,
                        (event.provider, event.event_id),
                    ).fetchone()
                    if existing_event is None:
                        raise RuntimeError("duplicate event receipt disappeared inside transaction")

                    if existing_event["outcome"] == "ambiguous":
                        self._connection.execute("COMMIT")
                        return _result(
                            event,
                            ApplyStatus.AMBIGUOUS,
                            "Event ID has a recorded conflict and remains ambiguous until upstream reconciliation.",
                        )

                    same_fingerprint = (
                        existing_event["payload_sha256"] is not None
                        and event.payload_sha256 is not None
                        and existing_event["payload_sha256"] == event.payload_sha256
                    )
                    same_metadata = (
                        existing_event["event_type"] == event.event_type
                        and same_fingerprint
                    )
                    if not same_metadata:
                        self._connection.execute(
                            """
                            INSERT INTO event_conflicts (
                                provider, event_id, event_type, received_at,
                                payload_sha256, recorded_at
                            ) VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                event.provider,
                                event.event_id,
                                event.event_type,
                                _dump_datetime(event.received_at),
                                event.payload_sha256,
                                datetime.now(UTC).isoformat(),
                            ),
                        )
                        self._connection.execute(
                            """
                            UPDATE processed_events
                            SET outcome = ?, processed_at = ?
                            WHERE provider = ? AND event_id = ?
                            """,
                            (
                                "ambiguous",
                                datetime.now(UTC).isoformat(),
                                event.provider,
                                event.event_id,
                            ),
                        )
                        self._connection.execute("COMMIT")
                        return _result(
                            event,
                            ApplyStatus.AMBIGUOUS,
                            "Event ID was already recorded with different metadata or payload fingerprint; snapshot was not changed.",
                        )

                    self._connection.execute("COMMIT")
                    return _result(event, ApplyStatus.DUPLICATE, "Matching event was already processed.")

                current_row = self._connection.execute(
                    """
                    SELECT * FROM subscriptions
                    WHERE account_id = ? AND product_id = ?
                    """,
                    (subscription.account_id, subscription.product_id),
                ).fetchone()

                if current_row is not None:
                    current = _subscription_from_row(current_row)
                    if current.provider != subscription.provider:
                        raise ValueError(
                            "provider migration requires an explicit migration workflow"
                        )

                    if subscription.provider_updated_at < current.provider_updated_at:
                        self._set_event_outcome(event, "stale")
                        self._connection.execute("COMMIT")
                        return _result(
                            event,
                            ApplyStatus.STALE,
                            "Older provider snapshot ignored; stored state was not changed.",
                        )

                    if subscription.provider_updated_at == current.provider_updated_at:
                        if subscription == current:
                            self._set_event_outcome(event, "unchanged")
                            self._connection.execute("COMMIT")
                            return _result(
                                event,
                                ApplyStatus.UNCHANGED,
                                "Snapshot matches the current state.",
                            )

                        self._set_event_outcome(event, "ambiguous")
                        self._connection.execute("COMMIT")
                        return _result(
                            event,
                            ApplyStatus.AMBIGUOUS,
                            "Conflicting snapshots share a provider timestamp; reconcile upstream.",
                        )

                self._upsert_subscription(subscription)
                self._set_event_outcome(event, "applied")
                self._connection.execute("COMMIT")
                return _result(
                    event,
                    ApplyStatus.APPLIED,
                    "Subscription snapshot applied.",
                )
            except Exception:
                self._connection.execute("ROLLBACK")
                raise

    def _upsert_subscription(self, subscription: Subscription) -> None:
        self._connection.execute(
            """
            INSERT INTO subscriptions (
                account_id, product_id, provider, provider_subscription_id, plan_id, status,
                provider_updated_at, current_period_starts_at, current_period_ends_at,
                cancel_at_period_end, grace_period_ends_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id, product_id) DO UPDATE SET
                provider = excluded.provider,
                provider_subscription_id = excluded.provider_subscription_id,
                plan_id = excluded.plan_id,
                status = excluded.status,
                provider_updated_at = excluded.provider_updated_at,
                current_period_starts_at = excluded.current_period_starts_at,
                current_period_ends_at = excluded.current_period_ends_at,
                cancel_at_period_end = excluded.cancel_at_period_end,
                grace_period_ends_at = excluded.grace_period_ends_at
            """,
            (
                subscription.account_id,
                subscription.product_id,
                subscription.provider,
                subscription.provider_subscription_id,
                subscription.plan_id,
                subscription.status.value,
                _dump_datetime(subscription.provider_updated_at),
                _dump_optional_datetime(subscription.current_period_starts_at),
                _dump_optional_datetime(subscription.current_period_ends_at),
                int(subscription.cancel_at_period_end),
                _dump_optional_datetime(subscription.grace_period_ends_at),
            ),
        )

    def _set_event_outcome(self, event: ProviderEvent, outcome: str) -> None:
        self._connection.execute(
            """
            UPDATE processed_events
            SET outcome = ?, processed_at = ?
            WHERE provider = ? AND event_id = ?
            """,
            (
                outcome,
                datetime.now(UTC).isoformat(),
                event.provider,
                event.event_id,
            ),
        )

    def _restrict_database_permissions(self) -> None:
        if os.name != "posix" or self.database_path == ":memory:":
            return
        database = Path(self.database_path)
        if database.exists():
            os.chmod(database, 0o600)


def _result(event: ProviderEvent, status: ApplyStatus, detail: str) -> ApplyResult:
    return ApplyResult(
        status=status,
        account_id=event.subscription.account_id,
        product_id=event.subscription.product_id,
        event_id=event.event_id,
        detail=detail,
    )


def _dump_datetime(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def _dump_optional_datetime(value: datetime | None) -> str | None:
    return _dump_datetime(value) if value is not None else None


def _load_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value is not None else None


def _subscription_from_row(row: sqlite3.Row) -> Subscription:
    return Subscription(
        account_id=row["account_id"],
        product_id=row["product_id"],
        provider=row["provider"],
        provider_subscription_id=row["provider_subscription_id"],
        plan_id=row["plan_id"],
        status=SubscriptionStatus(row["status"]),
        provider_updated_at=_load_datetime(row["provider_updated_at"]),
        current_period_starts_at=_load_datetime(row["current_period_starts_at"]),
        current_period_ends_at=_load_datetime(row["current_period_ends_at"]),
        cancel_at_period_end=bool(row["cancel_at_period_end"]),
        grace_period_ends_at=_load_datetime(row["grace_period_ends_at"]),
    )
