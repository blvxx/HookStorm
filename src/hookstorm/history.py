"""Local run history and regression comparison for HookStorm."""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from hookstorm.json_safety import JSONNestingError, ensure_json_nesting_depth
from hookstorm.retry import ERROR_CATEGORIES, RETRY_DELAY_SOURCES

_DEFAULT_DB = Path.home() / ".hookstorm" / "history.sqlite3"
_MEMORY_DB_URI = "file:hookstorm_history?mode=memory&cache=shared"
_MEMORY_DB_KEEPER: sqlite3.Connection | None = None
_MEMORY_DB_LOCK = threading.Lock()
_MAX_HISTORY_RECORD_BYTES = 10 * 1024 * 1024
_HISTORY_SCHEMA_VERSION = 1


class HistoryError(RuntimeError):
    """Raised when a local run-history operation cannot be completed."""


def resolve_history_db(path: str | Path | None = None) -> str:
    """Resolve an explicit path, the environment override, or the user-local default."""
    raw = str(path) if path is not None else os.getenv("HOOKSTORM_HISTORY_DB")
    if not raw:
        raw = str(_DEFAULT_DB)
    if raw == ":memory:":
        return raw
    return str(Path(raw).expanduser())


def _connect(path: str | Path | None = None) -> sqlite3.Connection:
    location = resolve_history_db(path)
    is_default_location = path is None and not os.getenv("HOOKSTORM_HISTORY_DB")
    try:
        if location == ":memory:":
            global _MEMORY_DB_KEEPER
            with _MEMORY_DB_LOCK:
                if _MEMORY_DB_KEEPER is None:
                    keeper = sqlite3.connect(
                        _MEMORY_DB_URI,
                        uri=True,
                        timeout=10,
                        check_same_thread=False,
                    )
                    keeper.execute("PRAGMA busy_timeout = 10000")
                    _MEMORY_DB_KEEPER = keeper
            connection = sqlite3.connect(_MEMORY_DB_URI, uri=True, timeout=10)
        else:
            database_path = Path(location)
            database_path.parent.mkdir(
                parents=True,
                exist_ok=True,
                mode=0o700 if is_default_location else 0o777,
            )
            if os.name == "posix":
                if is_default_location:
                    os.chmod(database_path.parent, 0o700)
                # Pre-create the file privately so the default umask cannot expose
                # run metadata between SQLite creation and a later chmod.
                descriptor = os.open(
                    database_path,
                    os.O_CREAT | os.O_RDWR,
                    0o600,
                )
                try:
                    os.fchmod(descriptor, 0o600)
                finally:
                    os.close(descriptor)
            connection = sqlite3.connect(location, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection
    except (OSError, sqlite3.Error) as exc:
        raise HistoryError(f"Cannot open HookStorm history database: {exc}") from exc


def _write_private_text(path: Path, content: str) -> None:
    """Write an owner-only text file on POSIX and a normal text file elsewhere."""
    if os.name != "posix":
        path.write_text(content, encoding="utf-8")
        return

    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            stream.write(content)
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _initialize(connection: sqlite3.Connection) -> None:
    """Create or safely upgrade the local history schema in one transaction."""
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("PRAGMA user_version").fetchone()
        schema_version = int(row[0]) if row is not None else 0
        if schema_version > _HISTORY_SCHEMA_VERSION:
            raise HistoryError(
                "HookStorm history database schema version "
                f"{schema_version} is newer than supported version "
                f"{_HISTORY_SCHEMA_VERSION}; upgrade HookStorm before opening it"
            )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                scenario TEXT NOT NULL,
                started_at TEXT NOT NULL,
                target TEXT NOT NULL,
                success INTEGER NOT NULL,
                total_deliveries INTEGER NOT NULL,
                passed INTEGER NOT NULL,
                failed INTEGER NOT NULL,
                attempts INTEGER NOT NULL,
                duration_ms REAL NOT NULL,
                result_json TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_runs_scenario_started "
            "ON runs(scenario, started_at DESC)"
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS replay_attempts (
                source_run_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                attempt_id TEXT NOT NULL UNIQUE,
                state TEXT NOT NULL,
                replay_run_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                detail_code TEXT,
                PRIMARY KEY (source_run_id, event_id)
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_replay_attempts_state "
            "ON replay_attempts(state, updated_at DESC)"
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS investigations (
                investigation_id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                result_json TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_investigations_event_created "
            "ON investigations(event_id, created_at DESC)"
        )
        connection.execute(f"PRAGMA user_version = {_HISTORY_SCHEMA_VERSION}")
        connection.commit()
    except (sqlite3.Error, HistoryError):
        connection.rollback()
        raise


def _latencies(result: dict[str, Any]) -> list[float]:
    values: list[float] = []
    for delivery in result.get("deliveries", []):
        attempts = delivery.get("attempts", [])
        total = sum(float(item.get("latency_ms", 0.0)) for item in attempts)
        values.append(total)
    return values


def _percentile(values: list[float], percentile: float) -> float:
    """Return a nearest-rank percentile; empty samples yield 0."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(len(ordered) * percentile + 0.999999) - 1))
    return round(ordered[index], 2)


def result_metrics(result: dict[str, Any]) -> dict[str, Any]:
    """Return stable run metrics used by the history list and comparisons."""
    summary = result.get("summary", {})
    total = int(summary.get("total_deliveries", len(result.get("deliveries", []))))
    passed = int(summary.get("passed", 0))
    failed = int(summary.get("failed", max(0, total - passed)))
    latencies = _latencies(result)
    pass_rate = round((passed / total) * 100, 2) if total else 0.0
    return {
        "total_deliveries": total,
        "passed": passed,
        "failed": failed,
        "pass_rate_pct": pass_rate,
        "attempts": int(summary.get("attempts", sum(len(d.get("attempts", [])) for d in result.get("deliveries", [])))),
        "duration_ms": round(float(result.get("duration_ms", 0.0)), 2),
        "p50_latency_ms": _percentile(latencies, 0.50),
        "p95_latency_ms": _percentile(latencies, 0.95),
    }


def _sanitize_result(result: dict[str, Any]) -> dict[str, Any]:
    """Keep only run metadata and assertion outcomes; never persist request/response data."""
    summary_keys = ("total_deliveries", "passed", "failed", "attempts", "success")
    delivery_keys = (
        "event_id", "event_type", "duplicate_index", "schedule_after_ms",
        "signature_provider", "passed"
    )
    attempt_keys = (
        "attempt", "elapsed_ms", "status_code", "latency_ms", "error", "error_category",
        "expected_status", "expected_json", "passed", "injected_fault",
        "retry_delay_ms", "retry_delay_source",
    )
    sanitized = {
        key: result[key]
        for key in (
            "schema_version", "tool", "version", "run_id", "correlation_run_id", "scenario",
            "scenario_fingerprint", "target", "started_at", "duration_ms",
        )
        if key in result
    }
    sanitized["summary"] = {
        key: result["summary"][key]
        for key in summary_keys
        if key in result["summary"]
    }
    sanitized["deliveries"] = []
    for delivery in result.get("deliveries", []):
        item = {key: delivery[key] for key in delivery_keys if key in delivery}
        item["attempts"] = [
            {key: attempt[key] for key in attempt_keys if key in attempt}
            for attempt in delivery.get("attempts", [])
        ]
        sanitized["deliveries"].append(item)
    verification = result.get("verification")
    if verification is not None:
        verify_keys = (
            "method", "target", "status_code", "latency_ms", "error",
            "expected_status", "expected_json", "passed",
        )
        sanitized["verification"] = {
            key: verification[key] for key in verify_keys if key in verification
        }
    else:
        sanitized["verification"] = None

    guard = result.get("idempotency_guard")
    if guard is not None:
        probe_keys = (
            "performed",
            "method",
            "target",
            "status_code",
            "latency_ms",
            "expected_status",
            "expected_json",
            "passed",
            "state",
            "event_id",
            "event_type",
            "correlation_run_id",
        )
        sanitized["idempotency_guard"] = {
            "schema_version": 1,
            "event_id": guard["event_id"],
            "event_type": guard["event_type"],
            "source_run_id": guard["source_run_id"],
            "verified": guard["verified"],
            "pre_replay_probe": {
                key: guard["pre_replay_probe"][key]
                for key in probe_keys
                if key in guard["pre_replay_probe"]
            },
            "post_replay_probe": {
                key: guard["post_replay_probe"][key]
                for key in probe_keys
                if key in guard["post_replay_probe"]
            },
        }
    return sanitized


def _read_scenario_fingerprint(result: dict[str, Any], label: str) -> str | None:
    """Validate and return an optional SHA-256 scenario fingerprint."""
    fingerprint = result.get("scenario_fingerprint")
    if fingerprint is None:
        return None
    if (
        not isinstance(fingerprint, str)
        or len(fingerprint) != 64
        or any(character not in "0123456789abcdef" for character in fingerprint)
    ):
        raise HistoryError(f"{label} scenario_fingerprint must be a 64-character lowercase SHA-256 hex digest")
    return fingerprint


def _delivery_index(
    deliveries: list[dict[str, Any]], label: str
) -> dict[tuple[str, str, int], dict[str, Any]]:
    """Index deliveries without silently discarding duplicate identities."""
    indexed: dict[tuple[str, str, int], dict[str, Any]] = {}
    for index, item in enumerate(deliveries):
        if not isinstance(item, dict):
            raise HistoryError(f"{label} delivery {index} must be a JSON object")
        key = _delivery_key(item)
        if key in indexed:
            raise HistoryError(
                f"{label} contains duplicate delivery identity at position {index}: "
                f"{key[0]} / {key[1]} / duplicate {key[2]}"
            )
        indexed[key] = item
    return indexed


def _require_non_negative_integer(value: Any, label: str, *, maximum: int | None = None) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 0
        or (maximum is not None and value > maximum)
    ):
        bounds = "a non-negative integer" if maximum is None else f"an integer between 0 and {maximum}"
        raise HistoryError(f"{label} must be {bounds}")
    return value


def _require_finite_non_negative_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HistoryError(f"{label} must be a finite non-negative number")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise HistoryError(f"{label} must be a finite non-negative number") from exc
    if not math.isfinite(number) or number < 0:
        raise HistoryError(f"{label} must be a finite non-negative number")
    return number


def _validate_run_result(result: dict[str, Any], label: str) -> None:
    """Validate the metrics and delivery identities used by history comparisons."""
    if not isinstance(result, dict):
        raise HistoryError(f"{label} must be a JSON object")
    for key in ("run_id", "scenario", "started_at", "target"):
        value = result.get(key)
        if not isinstance(value, str) or not value.strip():
            raise HistoryError(f"{label} {key} must be a non-empty string")
    correlation_run_id = result.get("correlation_run_id")
    if correlation_run_id is not None and (
        not isinstance(correlation_run_id, str)
        or not correlation_run_id
        or len(correlation_run_id) > 128
        or not correlation_run_id.isascii()
        or any(ord(character) < 33 or ord(character) > 126 for character in correlation_run_id)
    ):
        raise HistoryError(
            f"{label} correlation_run_id must contain 1–128 printable ASCII characters"
        )

    if "duration_ms" in result:
        _require_finite_non_negative_number(result["duration_ms"], f"{label} duration_ms")
    _read_scenario_fingerprint(result, label)

    summary = result.get("summary")
    if not isinstance(summary, dict):
        raise HistoryError(f"{label} summary must be a JSON object")
    count_fields = ("total_deliveries", "passed", "failed", "attempts")
    for field in count_fields:
        if field not in summary:
            raise HistoryError(f"{label} summary is missing '{field}'")
        _require_non_negative_integer(summary[field], f"{label} summary.{field}")
    if not isinstance(summary.get("success"), bool):
        raise HistoryError(f"{label} summary.success must be a boolean")

    deliveries = result.get("deliveries")
    if not isinstance(deliveries, list):
        raise HistoryError(f"{label} deliveries must be a JSON array")
    if summary["total_deliveries"] != len(deliveries):
        raise HistoryError(
            f"{label} summary.total_deliveries does not match the delivery count"
        )

    _delivery_index(deliveries, label)
    actual_passed = 0
    actual_attempts = 0
    for index, item in enumerate(deliveries):
        if not isinstance(item, dict):
            raise HistoryError(f"{label} delivery {index} must be a JSON object")
        if not isinstance(item.get("passed"), bool):
            raise HistoryError(f"{label} delivery {index}.passed must be a boolean")
        actual_passed += int(item["passed"])

        attempts = item.get("attempts")
        if not isinstance(attempts, list) or not attempts:
            raise HistoryError(f"{label} delivery {index}.attempts must be a non-empty JSON array")
        actual_attempts += len(attempts)
        for attempt_index, attempt in enumerate(attempts):
            attempt_label = f"{label} delivery {index} attempt {attempt_index}"
            if not isinstance(attempt, dict):
                raise HistoryError(f"{attempt_label} must be a JSON object")
            if "latency_ms" in attempt:
                _require_finite_non_negative_number(
                    attempt["latency_ms"], f"{attempt_label}.latency_ms"
                )
            if "elapsed_ms" in attempt:
                _require_finite_non_negative_number(
                    attempt["elapsed_ms"], f"{attempt_label}.elapsed_ms"
                )
            if "attempt" in attempt:
                _require_non_negative_integer(
                    attempt["attempt"], f"{attempt_label}.attempt", maximum=10
                )
                if attempt["attempt"] == 0:
                    raise HistoryError(f"{attempt_label}.attempt must be between 1 and 10")
            if "status_code" in attempt:
                status_code = attempt["status_code"]
                if status_code is not None and (
                    isinstance(status_code, bool)
                    or not isinstance(status_code, int)
                    or not 100 <= status_code <= 599
                ):
                    raise HistoryError(
                        f"{attempt_label}.status_code must be null or an HTTP status code"
                    )
            for field in ("expected_status", "expected_json", "passed"):
                if field in attempt and not isinstance(attempt[field], bool):
                    raise HistoryError(f"{attempt_label}.{field} must be a boolean")
            if "error" in attempt and attempt["error"] is not None and not isinstance(
                attempt["error"], str
            ):
                raise HistoryError(f"{attempt_label}.error must be a string or null")
            if "injected_fault" in attempt and (
                not isinstance(attempt["injected_fault"], str)
                or attempt["injected_fault"] not in {"connect_error", "response_loss"}
            ):
                raise HistoryError(
                    f"{attempt_label}.injected_fault must be connect_error or response_loss"
                )
            if "error_category" in attempt:
                if (
                    not isinstance(attempt["error_category"], str)
                    or attempt["error_category"] not in ERROR_CATEGORIES
                ):
                    raise HistoryError(f"{attempt_label}.error_category is not a supported category")
            if "retry_delay_ms" in attempt:
                _require_non_negative_integer(
                    attempt["retry_delay_ms"],
                    f"{attempt_label}.retry_delay_ms",
                    maximum=300_000,
                )
            if "retry_delay_source" in attempt:
                if (
                    not isinstance(attempt["retry_delay_source"], str)
                    or attempt["retry_delay_source"] not in RETRY_DELAY_SOURCES
                ):
                    raise HistoryError(f"{attempt_label}.retry_delay_source is not supported")

        final_attempt_passed = attempts[-1].get("passed")
        if (
            final_attempt_passed is not None
            and final_attempt_passed is not item["passed"]
        ):
            raise HistoryError(
                f"{label} delivery {index}.passed does not match its final attempt"
            )

        if "schedule_after_ms" in item:
            _require_non_negative_integer(
                item["schedule_after_ms"],
                f"{label} delivery {index}.schedule_after_ms",
                maximum=300_000,
            )

    if summary["passed"] != actual_passed:
        raise HistoryError(f"{label} summary.passed does not match delivery outcomes")
    if summary["failed"] != len(deliveries) - actual_passed:
        raise HistoryError(f"{label} summary.failed does not match delivery outcomes")
    if summary["attempts"] != actual_attempts:
        raise HistoryError(f"{label} summary.attempts does not match recorded attempts")

    verification = result.get("verification")
    if verification is not None:
        if not isinstance(verification, dict):
            raise HistoryError(f"{label} verification must be a JSON object or null")
        if not isinstance(verification.get("passed"), bool):
            raise HistoryError(f"{label} verification.passed must be a boolean")
        if "latency_ms" in verification:
            _require_finite_non_negative_number(
                verification["latency_ms"], f"{label} verification.latency_ms"
            )
        if "status_code" in verification:
            status_code = verification["status_code"]
            if status_code is not None and (
                isinstance(status_code, bool)
                or not isinstance(status_code, int)
                or not 100 <= status_code <= 599
            ):
                raise HistoryError(
                    f"{label} verification.status_code must be null or an HTTP status code"
                )

    guard = result.get("idempotency_guard")
    if guard is not None:
        guard_schema_version = guard.get("schema_version") if isinstance(guard, dict) else None
        if (
            not isinstance(guard, dict)
            or isinstance(guard_schema_version, bool)
            or guard_schema_version != 1
        ):
            raise HistoryError(f"{label} idempotency_guard must use schema_version 1")
        for field in ("event_id", "event_type", "source_run_id"):
            value = guard.get(field)
            if not isinstance(value, str) or not value.strip() or len(value) > 256:
                raise HistoryError(f"{label} idempotency_guard.{field} must be a bounded non-empty string")
        source_run_id = guard["source_run_id"]
        if (
            len(source_run_id) > 128
            or not source_run_id.isascii()
            or any(ord(character) < 33 or ord(character) > 126 for character in source_run_id)
        ):
            raise HistoryError(f"{label} idempotency_guard.source_run_id must be printable ASCII")
        if not isinstance(guard.get("verified"), bool):
            raise HistoryError(f"{label} idempotency_guard.verified must be a boolean")
        for phase in ("pre_replay_probe", "post_replay_probe"):
            probe = guard.get(phase)
            if not isinstance(probe, dict) or not isinstance(probe.get("passed"), bool):
                raise HistoryError(f"{label} idempotency_guard.{phase} must contain a boolean passed value")
            if phase == "post_replay_probe" and probe.get("state") in {"pending", "unavailable"}:
                if probe.get("performed") is not False or probe.get("passed") is not False:
                    raise HistoryError(
                        f"{label} idempotency_guard.{phase} pending state must be explicitly unperformed"
                    )
                continue
            for field in ("event_id", "event_type", "correlation_run_id"):
                expected = (
                    guard["event_id"]
                    if field == "event_id"
                    else guard["event_type"]
                    if field == "event_type"
                    else guard["source_run_id"]
                )
                if probe.get(field) != expected:
                    raise HistoryError(f"{label} idempotency_guard.{phase}.{field} does not match the guard identity")
            if probe.get("performed") is not True or probe.get("method") != "GET":
                raise HistoryError(f"{label} idempotency_guard.{phase} must record a performed read-only GET")
            if not isinstance(probe.get("target"), str) or len(probe["target"]) > 2048:
                raise HistoryError(f"{label} idempotency_guard.{phase}.target must be a bounded URL")
            target = urlsplit(probe["target"])
            if (
                target.scheme not in {"http", "https"}
                or not target.hostname
                or target.username is not None
                or target.password is not None
                or target.query
                or target.fragment
            ):
                raise HistoryError(f"{label} idempotency_guard.{phase}.target must be credential- and query-free")
            for field in ("expected_status", "expected_json"):
                if not isinstance(probe.get(field), bool):
                    raise HistoryError(f"{label} idempotency_guard.{phase}.{field} must be a boolean")
            if probe["passed"] is not (
                probe["expected_status"] and probe["expected_json"]
            ):
                raise HistoryError(
                    f"{label} idempotency_guard.{phase}.passed does not match its assertions"
                )
            if phase == "pre_replay_probe" and probe["passed"] is not True:
                raise HistoryError(f"{label} idempotency_guard pre-replay probe must pass before replay")
            if "latency_ms" in probe:
                _require_finite_non_negative_number(
                    probe["latency_ms"], f"{label} idempotency_guard.{phase}.latency_ms"
                )
            status_code = probe.get("status_code")
            if status_code is not None and (
                isinstance(status_code, bool)
                or not isinstance(status_code, int)
                or not 100 <= status_code <= 599
            ):
                raise HistoryError(f"{label} idempotency_guard.{phase}.status_code must be null or an HTTP status code")
        if guard["verified"] is not guard["post_replay_probe"]["passed"]:
            raise HistoryError(f"{label} idempotency_guard.verified must match the post-replay probe")

    verification_passed = verification is None or verification.get("passed") is True
    idempotency_guard = result.get("idempotency_guard")
    idempotency_guard_passed = (
        idempotency_guard is None or idempotency_guard.get("verified") is True
    )
    expected_success = (
        actual_passed == len(deliveries)
        and verification_passed
        and idempotency_guard_passed
    )
    if summary["success"] is not expected_success:
        raise HistoryError(
            f"{label} summary.success does not match delivery and verification outcomes"
        )


def _validate_stored_row_metadata(row: sqlite3.Row, result: dict[str, Any]) -> None:
    """Ensure indexed SQLite columns still agree with the validated JSON result."""
    for field in ("run_id", "scenario", "started_at", "target"):
        if row[field] != result[field]:
            raise HistoryError(
                f"Stored run database {field} does not match its result data"
            )

    stored_success = row["success"]
    if (
        isinstance(stored_success, bool)
        or not isinstance(stored_success, int)
        or stored_success not in (0, 1)
    ):
        raise HistoryError("Stored run database success must be 0 or 1")
    if bool(stored_success) is not result["summary"]["success"]:
        raise HistoryError(
            "Stored run database success does not match its result data"
        )

    metrics = result_metrics(result)
    for field in ("total_deliveries", "passed", "failed", "attempts"):
        stored_value = row[field]
        if (
            isinstance(stored_value, bool)
            or not isinstance(stored_value, int)
            or stored_value != metrics[field]
        ):
            raise HistoryError(
                f"Stored run database {field} does not match its result data"
            )
    stored_duration = row["duration_ms"]
    if (
        isinstance(stored_duration, bool)
        or not isinstance(stored_duration, (int, float))
        or not math.isfinite(float(stored_duration))
        or round(float(stored_duration), 2) != metrics["duration_ms"]
    ):
        raise HistoryError(
            "Stored run database duration_ms does not match its result data"
        )


def save_run(result: dict[str, Any], path: str | Path | None = None) -> str:
    """Persist a sanitized HookStorm result and return its run ID."""
    required = ("run_id", "scenario", "started_at", "target", "summary", "deliveries")
    missing = [key for key in required if key not in result]
    if missing:
        raise HistoryError(f"Cannot save incomplete run result; missing: {', '.join(missing)}")

    _validate_run_result(result, "Run")
    safe_result = _sanitize_result(result)
    metrics = result_metrics(safe_result)
    try:
        encoded = json.dumps(
            safe_result, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        encoded_bytes = encoded.encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise HistoryError(f"Cannot serialize run result for history: {exc}") from exc
    if len(encoded_bytes) > _MAX_HISTORY_RECORD_BYTES:
        raise HistoryError("Run result exceeds the 10 MiB local history record limit")

    connection = _connect(path)
    try:
        _initialize(connection)
        connection.execute(
            """
            INSERT INTO runs (
                run_id, scenario, started_at, target, success,
                total_deliveries, passed, failed, attempts, duration_ms, result_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(result["run_id"]),
                str(result["scenario"]),
                str(result["started_at"]),
                str(result["target"]),
                int(bool(result["summary"].get("success"))),
                metrics["total_deliveries"],
                metrics["passed"],
                metrics["failed"],
                metrics["attempts"],
                metrics["duration_ms"],
                encoded,
            ),
        )
        connection.commit()
    except sqlite3.Error as exc:
        raise HistoryError(f"Cannot save run to HookStorm history: {exc}") from exc
    finally:
        connection.close()
    return str(result["run_id"])


def update_run(result: dict[str, Any], path: str | Path | None = None) -> str:
    """Update verification metadata for an existing run without changing its execution."""
    required = ("run_id", "scenario", "started_at", "target", "summary", "deliveries")
    missing = [key for key in required if key not in result]
    if missing:
        raise HistoryError(
            f"Cannot update incomplete run result; missing: {', '.join(missing)}"
        )

    _validate_run_result(result, "Run")
    safe_result = _sanitize_result(result)
    metrics = result_metrics(safe_result)
    try:
        encoded = json.dumps(
            safe_result, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        encoded_bytes = encoded.encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise HistoryError(f"Cannot serialize run result for history: {exc}") from exc
    if len(encoded_bytes) > _MAX_HISTORY_RECORD_BYTES:
        raise HistoryError("Run result exceeds the 10 MiB local history record limit")

    connection = _connect(path)
    try:
        _initialize(connection)
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT result_json FROM runs WHERE run_id = ?",
            (str(result["run_id"]),),
        ).fetchone()
        if row is None:
            raise HistoryError(
                f"Cannot update run '{result['run_id']}': no matching history record"
            )
        try:
            existing = json.loads(row["result_json"])
        except (TypeError, ValueError) as exc:
            raise HistoryError("Cannot update run: stored history result is invalid JSON") from exc
        if not isinstance(existing, dict):
            raise HistoryError("Cannot update run: stored history result is not an object")

        def execution_identity(value: dict[str, Any]) -> dict[str, Any]:
            identity = dict(value)
            identity.pop("verification", None)
            identity.pop("idempotency_guard", None)
            summary = identity.get("summary")
            if isinstance(summary, dict):
                summary = dict(summary)
                summary.pop("success", None)
                identity["summary"] = summary
            return identity

        if execution_identity(existing) != execution_identity(safe_result):
            raise HistoryError(
                "Cannot update run: execution identity and delivery evidence must remain unchanged"
            )

        connection.execute(
            """
            UPDATE runs SET
                scenario = ?, started_at = ?, target = ?, success = ?,
                total_deliveries = ?, passed = ?, failed = ?, attempts = ?,
                duration_ms = ?, result_json = ?
            WHERE run_id = ?
            """,
            (
                str(result["scenario"]),
                str(result["started_at"]),
                str(result["target"]),
                int(bool(result["summary"].get("success"))),
                metrics["total_deliveries"],
                metrics["passed"],
                metrics["failed"],
                metrics["attempts"],
                metrics["duration_ms"],
                encoded,
                str(result["run_id"]),
            ),
        )
        connection.commit()
    except HistoryError:
        connection.rollback()
        raise
    except sqlite3.Error as exc:
        connection.rollback()
        raise HistoryError(f"Cannot update run in HookStorm history: {exc}") from exc
    finally:
        connection.close()
    return str(result["run_id"])


def list_runs(
    path: str | Path | None = None,
    *,
    limit: int = 20,
    scenario: str | None = None,
) -> list[dict[str, Any]]:
    """List recent run summaries without returning stored request data."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise HistoryError("History limit must be an integer between 1 and 500")

    connection = _connect(path)
    try:
        _initialize(connection)
        if scenario:
            rows = connection.execute(
                """
                SELECT run_id, scenario, started_at, target, success,
                       total_deliveries, passed, failed, attempts, duration_ms, result_json
                FROM runs WHERE scenario = ?
                ORDER BY started_at DESC, rowid DESC LIMIT ?
                """,
                (scenario, limit),
            ).fetchall()
        else:
            rows = connection.execute(
                """
                SELECT run_id, scenario, started_at, target, success,
                       total_deliveries, passed, failed, attempts, duration_ms, result_json
                FROM runs ORDER BY started_at DESC, rowid DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        output = []
        for row in rows:
            item = dict(row)
            stored_json = item.pop("result_json")
            ensure_json_nesting_depth(stored_json, label="Stored run JSON")
            result = json.loads(stored_json)
            _validate_run_result(result, "Stored run")
            _validate_stored_row_metadata(row, result)
            item["success"] = bool(item["success"])
            item.update(result_metrics(result))
            output.append(item)
        return output
    except (JSONNestingError, RecursionError, sqlite3.Error, json.JSONDecodeError) as exc:
        raise HistoryError(f"Cannot read HookStorm history: {exc}") from exc
    finally:
        connection.close()


def get_run(run_id: str, path: str | Path | None = None) -> dict[str, Any]:
    """Retrieve one full stored result by run ID."""
    if not run_id.strip():
        raise HistoryError("Run ID cannot be empty")
    connection = _connect(path)
    try:
        _initialize(connection)
        row = connection.execute(
            """
            SELECT run_id, scenario, started_at, target, success,
                   total_deliveries, passed, failed, attempts, duration_ms, result_json
            FROM runs WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()
        if row is None:
            raise HistoryError(f"Run '{run_id}' was not found in local history")
        stored_json = row["result_json"]
        ensure_json_nesting_depth(stored_json, label="Stored run JSON")
        result = json.loads(stored_json)
        _validate_run_result(result, "Stored run")
        _validate_stored_row_metadata(row, result)
        result["history"] = {
            "success": bool(row["success"]),
            "database_run_id": row["run_id"],
        }
        return result
    except (JSONNestingError, RecursionError, sqlite3.Error, json.JSONDecodeError) as exc:
        raise HistoryError(f"Cannot read run '{run_id}': {exc}") from exc
    finally:
        connection.close()


def _delivery_key(delivery: dict[str, Any]) -> tuple[str, str, int]:
    event_type = delivery.get("event_type")
    event_id = delivery.get("event_id")
    duplicate_index = delivery.get("duplicate_index", 0)
    for field, value in (("event_type", event_type), ("event_id", event_id)):
        if not isinstance(value, str) or not value.strip() or len(value) > 256:
            raise HistoryError(
                f"Delivery {field} must be a non-empty string of at most 256 characters"
            )
    _require_non_negative_integer(
        duplicate_index, "Delivery duplicate_index", maximum=100
    )
    return (event_type, event_id, duplicate_index)


def _delivery_latency(delivery: dict[str, Any]) -> float:
    return round(
        sum(float(item.get("latency_ms", 0.0)) for item in delivery.get("attempts", [])),
        2,
    )


def compare_results(
    current: dict[str, Any],
    baseline: dict[str, Any],
    *,
    latency_threshold_pct: float = 20.0,
    allow_config_change: bool = False,
) -> dict[str, Any]:
    """Compare two runs and identify failure, coverage, and latency regressions."""
    if isinstance(latency_threshold_pct, bool) or not isinstance(latency_threshold_pct, (int, float)):
        raise HistoryError("Latency threshold must be a number")
    if not 0 <= latency_threshold_pct <= 1000:
        raise HistoryError("Latency threshold must be between 0 and 1000 percent")
    if not isinstance(allow_config_change, bool):
        raise HistoryError("allow_config_change must be a boolean")

    _validate_run_result(current, "Current run")
    _validate_run_result(baseline, "Baseline")
    current_fingerprint = _read_scenario_fingerprint(current, "Current run")
    baseline_fingerprint = _read_scenario_fingerprint(baseline, "Baseline")
    same_configuration = (
        None
        if current_fingerprint is None or baseline_fingerprint is None
        else current_fingerprint == baseline_fingerprint
    )

    current_metrics = result_metrics(current)
    baseline_metrics = result_metrics(baseline)
    regressions: list[dict[str, Any]] = []
    improvements: list[dict[str, Any]] = []
    changes: list[dict[str, Any]] = []

    previous = _delivery_index(baseline.get("deliveries", []), "Baseline")
    latest = _delivery_index(current.get("deliveries", []), "Current run")

    if same_configuration is False and not allow_config_change:
        regressions.append({
            "reason": "scenario configuration changed",
            "baseline_fingerprint": baseline_fingerprint,
            "current_fingerprint": current_fingerprint,
        })
    for key in sorted(set(previous) | set(latest)):
        old = previous.get(key)
        new = latest.get(key)
        label = f"{key[0]} / {key[1]} / duplicate {key[2]}"
        if old is None and new is not None:
            change = {"delivery": label, "change": "added", "passed": bool(new.get("passed"))}
            changes.append(change)
            if not new.get("passed"):
                regressions.append({**change, "reason": "new delivery failed"})
            continue
        if new is None and old is not None:
            change = {"delivery": label, "change": "removed"}
            changes.append(change)
            regressions.append({**change, "reason": "delivery coverage decreased"})
            continue

        assert old is not None and new is not None
        old_passed = bool(old.get("passed"))
        new_passed = bool(new.get("passed"))
        old_latency = _delivery_latency(old)
        new_latency = _delivery_latency(new)
        change: dict[str, Any] = {
            "delivery": label,
            "change": "unchanged",
            "baseline_passed": old_passed,
            "current_passed": new_passed,
            "baseline_latency_ms": old_latency,
            "current_latency_ms": new_latency,
        }
        if old_passed and not new_passed:
            change["change"] = "failed"
            regressions.append({**change, "reason": "previously passing delivery now fails"})
        elif not old_passed and new_passed:
            change["change"] = "recovered"
            improvements.append({**change, "reason": "previously failing delivery now passes"})

        if old_latency > 0:
            latency_change_pct = round(((new_latency - old_latency) / old_latency) * 100, 2)
            change["latency_change_pct"] = latency_change_pct
            if latency_change_pct > latency_threshold_pct:
                regressions.append({
                    **change,
                    "reason": f"delivery latency increased by {latency_change_pct}% "
                              f"(threshold {latency_threshold_pct}%)",
                })
            elif latency_change_pct < -latency_threshold_pct:
                improvements.append({
                    **change,
                    "reason": f"delivery latency improved by {abs(latency_change_pct)}%",
                })
        changes.append(change)

    baseline_verification = baseline.get("verification")
    current_verification = current.get("verification")
    if baseline_verification is not None or current_verification is not None:
        if current_verification is None:
            regressions.append({
                "reason": "business-state verification was removed",
                "verification": "missing",
            })
        elif not current_verification.get("passed"):
            regressions.append({
                "reason": "business-state verification failed",
                "verification": current_verification,
            })
        elif baseline_verification is not None and not baseline_verification.get("passed"):
            improvements.append({
                "reason": "business-state verification recovered",
                "verification": current_verification,
            })

    failed_delta = current_metrics["failed"] - baseline_metrics["failed"]
    pass_rate_delta = round(
        current_metrics["pass_rate_pct"] - baseline_metrics["pass_rate_pct"], 2
    )
    p95_delta_pct: float | None = None
    baseline_p95 = baseline_metrics["p95_latency_ms"]
    current_p95 = current_metrics["p95_latency_ms"]
    if baseline_p95 > 0:
        p95_delta_pct = round(((current_p95 - baseline_p95) / baseline_p95) * 100, 2)
        if p95_delta_pct > latency_threshold_pct:
            regressions.append({
                "reason": f"p95 delivery latency increased by {p95_delta_pct}% "
                          f"(threshold {latency_threshold_pct}%)",
                "baseline_p95_ms": baseline_p95,
                "current_p95_ms": current_p95,
            })
        elif p95_delta_pct < -latency_threshold_pct:
            improvements.append({
                "reason": f"p95 delivery latency improved by {abs(p95_delta_pct)}%",
                "baseline_p95_ms": baseline_p95,
                "current_p95_ms": current_p95,
            })

    if failed_delta > 0 and not any(
        item.get("reason", "").startswith("new delivery failed")
        or item.get("reason", "").startswith("previously passing")
        for item in regressions
    ):
        regressions.append({
            "reason": f"failed deliveries increased by {failed_delta}",
            "baseline_failed": baseline_metrics["failed"],
            "current_failed": current_metrics["failed"],
        })

    return {
        "baseline_run_id": baseline.get("run_id"),
        "current_run_id": current.get("run_id"),
        "baseline_scenario": baseline.get("scenario"),
        "current_scenario": current.get("scenario"),
        "same_scenario": baseline.get("scenario") == current.get("scenario"),
        "same_configuration": same_configuration,
        "allow_config_change": allow_config_change,
        "latency_threshold_pct": float(latency_threshold_pct),
        "baseline": baseline_metrics,
        "current": current_metrics,
        "delta": {
            "failed_deliveries": failed_delta,
            "pass_rate_pct": pass_rate_delta,
            "p95_latency_pct": p95_delta_pct,
            "duration_ms": round(
                current_metrics["duration_ms"] - baseline_metrics["duration_ms"], 2
            ),
        },
        "changes": changes,
        "regressions": regressions,
        "improvements": improvements,
        "has_regressions": bool(regressions),
    }


def compare_history_runs(
    baseline_run_id: str,
    *,
    current_run_id: str = "latest",
    path: str | Path | None = None,
    latency_threshold_pct: float = 20.0,
    allow_config_change: bool = False,
) -> dict[str, Any]:
    """Load and compare two records from the local history database."""
    baseline = get_run(baseline_run_id, path)
    if current_run_id == "latest":
        recent = list_runs(path, limit=1)
        if not recent:
            raise HistoryError("No runs are stored in local history yet")
        current_run_id = recent[0]["run_id"]
        if current_run_id == baseline_run_id:
            raise HistoryError(
                "The latest run is the selected baseline. Run the scenario again "
                "or provide --current with another run ID."
            )
    current = get_run(current_run_id, path)
    return compare_results(
        current,
        baseline,
        latency_threshold_pct=latency_threshold_pct,
        allow_config_change=allow_config_change,
    )


_EXPORT_FORMAT = "hookstorm-history"
_EXPORT_FORMAT_VERSION = 1
_MAX_BASELINE_FILE_BYTES = _MAX_HISTORY_RECORD_BYTES


def _resolve_history_run_id(run_id: str, path: str | Path | None = None) -> str:
    if run_id != "latest":
        return run_id
    recent = list_runs(path, limit=1)
    if not recent:
        raise HistoryError("No runs are stored in local history yet")
    return str(recent[0]["run_id"])


def export_history_run(
    run_id: str,
    output: str | Path,
    path: str | Path | None = None,
) -> str:
    """Write one sanitized run as a portable JSON baseline and return its resolved path."""
    resolved_id = _resolve_history_run_id(run_id, path)
    result = get_run(resolved_id, path)
    safe_result = _sanitize_result(result)
    destination = Path(output).expanduser()
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        document = {
            "format": _EXPORT_FORMAT,
            "format_version": _EXPORT_FORMAT_VERSION,
            "run": safe_result,
        }
        encoded = json.dumps(
            document, ensure_ascii=False, indent=2, allow_nan=False
        )
        if len(encoded.encode("utf-8")) > _MAX_BASELINE_FILE_BYTES:
            raise HistoryError("Exported baseline exceeds the 10 MiB import limit")
        _write_private_text(destination, encoded)
    except (OSError, TypeError, ValueError) as exc:
        raise HistoryError(f"Cannot export run '{resolved_id}': {exc}") from exc
    return str(destination.resolve())


def load_history_export(source: str | Path) -> dict[str, Any]:
    """Read a portable baseline and re-apply the history field whitelist."""
    location = Path(source).expanduser()
    def reject_non_standard_number(value: str) -> None:
        raise HistoryError(
            f"Baseline file '{location}' contains non-standard JSON number {value}"
        )

    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        parsed: dict[str, Any] = {}
        for key, value in pairs:
            if key in parsed:
                raise HistoryError(
                    f"Baseline file '{location}' contains duplicate JSON key {key!r}"
                )
            parsed[key] = value
        return parsed

    try:
        # Read at most one byte beyond the limit; never load an oversized file fully.
        with location.open("rb") as stream:
            source_bytes = stream.read(_MAX_BASELINE_FILE_BYTES + 1)
        if len(source_bytes) > _MAX_BASELINE_FILE_BYTES:
            limit_mib = _MAX_BASELINE_FILE_BYTES // (1024 * 1024)
            raise HistoryError(
                f"Baseline file exceeds the {limit_mib} MiB import limit"
            )
        source_text = source_bytes.decode("utf-8")
        ensure_json_nesting_depth(source_text, label="Baseline JSON")
        document = json.loads(
            source_text,
            parse_constant=reject_non_standard_number,
            object_pairs_hook=reject_duplicate_keys,
        )
    except OSError as exc:
        raise HistoryError(f"Cannot read baseline file '{location}': {exc}") from exc
    except (JSONNestingError, RecursionError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HistoryError(f"Baseline file '{location}' is not valid JSON: {exc}") from exc

    if not isinstance(document, dict):
        raise HistoryError("Baseline file must contain a JSON object")
    format_version = document.get("format_version")
    if (
        document.get("format") != _EXPORT_FORMAT
        or isinstance(format_version, bool)
        or not isinstance(format_version, int)
        or format_version != _EXPORT_FORMAT_VERSION
    ):
        raise HistoryError(
            "Unsupported baseline file format; expected hookstorm-history version 1"
        )
    result = document.get("run")
    if not isinstance(result, dict):
        raise HistoryError("Baseline file is missing its run object")

    required = ("run_id", "scenario", "started_at", "target", "summary", "deliveries")
    missing = [key for key in required if key not in result]
    if missing:
        raise HistoryError(
            f"Baseline run is incomplete; missing: {', '.join(missing)}"
        )
    _validate_run_result(result, "Baseline")
    try:
        safe_result = _sanitize_result(result)
        result_metrics(safe_result)
    except (KeyError, RecursionError, TypeError, ValueError) as exc:
        raise HistoryError(f"Baseline run contains invalid metrics: {exc}") from exc
    return safe_result


def compare_history_file(
    baseline_file: str | Path,
    *,
    current_run_id: str = "latest",
    path: str | Path | None = None,
    latency_threshold_pct: float = 20.0,
    allow_config_change: bool = False,
) -> dict[str, Any]:
    """Compare the latest local run against a sanitized JSON baseline file."""
    baseline = load_history_export(baseline_file)
    resolved_current_id = _resolve_history_run_id(current_run_id, path)
    if resolved_current_id == baseline.get("run_id"):
        raise HistoryError(
            "The current run is the selected baseline. Run the scenario again "
            "or export a different baseline."
        )
    current = get_run(resolved_current_id, path)
    return compare_results(
        current,
        baseline,
        latency_threshold_pct=latency_threshold_pct,
        allow_config_change=allow_config_change,
    )


_REPLAY_ATTEMPT_STATES = {
    "in_progress",
    "verification_pending",
    "verified",
    "unverified",
    "outcome_unknown",
    "verification_failed",
    "history_save_failed",
}


def _validate_replay_identity(source_run_id: str, event_id: str) -> None:
    for label, value in (("source_run_id", source_run_id), ("event_id", event_id)):
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > 256
            or any(ord(character) < 33 or ord(character) == 127 for character in value)
        ):
            raise HistoryError(
                f"Replay {label} must contain 1–256 printable ASCII characters"
            )


def _replay_attempt_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "source_run_id": row["source_run_id"],
        "event_id": row["event_id"],
        "attempt_id": row["attempt_id"],
        "state": row["state"],
        "replay_run_id": row["replay_run_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "detail_code": row["detail_code"],
    }


def claim_replay_attempt(
    source_run_id: str,
    event_id: str,
    attempt_id: str,
    path: str | Path | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Atomically reserve one replay for a source-run/event pair.

    The unique key is intentionally permanent: uncertain or completed attempts are
    never silently released for a retry. An operator must inspect the saved attempt.
    """
    _validate_replay_identity(source_run_id, event_id)
    if (
        not isinstance(attempt_id, str)
        or not attempt_id
        or len(attempt_id) > 128
        or not attempt_id.isascii()
        or any(ord(character) < 33 or ord(character) > 126 for character in attempt_id)
    ):
        raise HistoryError("Replay attempt_id must contain 1–128 printable ASCII characters")

    from datetime import UTC, datetime

    now = datetime.now(UTC).isoformat(timespec="milliseconds")
    connection = _connect(path)
    try:
        _initialize(connection)
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """
            SELECT source_run_id, event_id, attempt_id, state, replay_run_id,
                   created_at, updated_at, detail_code
            FROM replay_attempts
            WHERE source_run_id = ? AND event_id = ?
            """,
            (source_run_id, event_id),
        ).fetchone()
        if row is not None:
            connection.commit()
            existing = _replay_attempt_row(row)
            assert existing is not None
            return False, existing

        connection.execute(
            """
            INSERT INTO replay_attempts (
                source_run_id, event_id, attempt_id, state,
                replay_run_id, created_at, updated_at, detail_code
            ) VALUES (?, ?, ?, 'in_progress', NULL, ?, ?, NULL)
            """,
            (source_run_id, event_id, attempt_id, now, now),
        )
        connection.commit()
        row = connection.execute(
            """
            SELECT source_run_id, event_id, attempt_id, state, replay_run_id,
                   created_at, updated_at, detail_code
            FROM replay_attempts
            WHERE source_run_id = ? AND event_id = ?
            """,
            (source_run_id, event_id),
        ).fetchone()
        claimed = _replay_attempt_row(row)
        assert claimed is not None
        return True, claimed
    except sqlite3.Error as exc:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise HistoryError(f"Cannot reserve guarded replay attempt: {exc}") from exc
    finally:
        connection.close()


def update_replay_attempt(
    source_run_id: str,
    event_id: str,
    attempt_id: str,
    *,
    state: str,
    replay_run_id: str | None = None,
    detail_code: str | None = None,
    path: str | Path | None = None,
) -> dict[str, Any]:
    """Update a replay reservation without ever releasing its unique event claim."""
    _validate_replay_identity(source_run_id, event_id)
    if not isinstance(state, str) or state not in _REPLAY_ATTEMPT_STATES:
        raise HistoryError("Replay attempt state is not recognized")
    if replay_run_id is not None and (
        not isinstance(replay_run_id, str)
        or not replay_run_id
        or len(replay_run_id) > 128
        or not replay_run_id.isascii()
        or any(ord(character) < 33 or ord(character) > 126 for character in replay_run_id)
    ):
        raise HistoryError("Replay run ID must contain 1–128 printable ASCII characters")
    if detail_code is not None and (
        not isinstance(detail_code, str)
        or not detail_code
        or len(detail_code) > 80
        or not detail_code.replace("_", "").isalnum()
        or not detail_code.isascii()
    ):
        raise HistoryError("Replay detail code must be a short ASCII identifier")

    from datetime import UTC, datetime

    now = datetime.now(UTC).isoformat(timespec="milliseconds")
    connection = _connect(path)
    try:
        _initialize(connection)
        # Serialize state validation with the following UPDATE. Without an immediate
        # write transaction, concurrent callers can both read the same old state and
        # then overwrite one another with incompatible terminal transitions.
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            """
            SELECT state
            FROM replay_attempts
            WHERE source_run_id = ? AND event_id = ? AND attempt_id = ?
            """,
            (source_run_id, event_id, attempt_id),
        ).fetchone()
        if existing is None:
            raise HistoryError(
                "Guarded replay reservation was not found or no longer belongs to this attempt"
            )
        allowed_transitions = {
            "in_progress": {
                "verification_pending",
                "verified",
                "unverified",
                "outcome_unknown",
                "verification_failed",
                "history_save_failed",
            },
            "verification_pending": {
                "verified",
                "unverified",
                "verification_failed",
                "history_save_failed",
            },
        }
        current_state = existing["state"]
        if (
            state != current_state
            and state not in allowed_transitions.get(current_state, set())
        ):
            raise HistoryError(
                "Guarded replay attempt state cannot move backwards or change after completion"
            )
        cursor = connection.execute(
            """
            UPDATE replay_attempts
            SET state = ?, replay_run_id = COALESCE(?, replay_run_id),
                updated_at = ?, detail_code = ?
            WHERE source_run_id = ? AND event_id = ? AND attempt_id = ?
            """,
            (
                state,
                replay_run_id,
                now,
                detail_code,
                source_run_id,
                event_id,
                attempt_id,
            ),
        )
        if cursor.rowcount != 1:
            raise HistoryError("Guarded replay reservation was not found or no longer belongs to this attempt")
        connection.commit()
        row = connection.execute(
            """
            SELECT source_run_id, event_id, attempt_id, state, replay_run_id,
                   created_at, updated_at, detail_code
            FROM replay_attempts
            WHERE source_run_id = ? AND event_id = ?
            """,
            (source_run_id, event_id),
        ).fetchone()
        updated = _replay_attempt_row(row)
        assert updated is not None
        return updated
    except sqlite3.Error as exc:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise HistoryError(f"Cannot update guarded replay attempt: {exc}") from exc
    finally:
        connection.close()


def get_replay_attempt(
    source_run_id: str,
    event_id: str,
    path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Return the durable reservation state for one source-run/event pair."""
    _validate_replay_identity(source_run_id, event_id)
    connection = _connect(path)
    try:
        _initialize(connection)
        row = connection.execute(
            """
            SELECT source_run_id, event_id, attempt_id, state, replay_run_id,
                   created_at, updated_at, detail_code
            FROM replay_attempts
            WHERE source_run_id = ? AND event_id = ?
            """,
            (source_run_id, event_id),
        ).fetchone()
        return _replay_attempt_row(row)
    except sqlite3.Error as exc:
        raise HistoryError(f"Cannot read guarded replay attempt: {exc}") from exc
    finally:
        connection.close()


def find_linked_replay_runs(
    source_run_id: str,
    event_id: str,
    path: str | Path | None = None,
    *,
    limit: int = 10_000,
) -> dict[str, Any]:
    """Find legacy replay runs before reservation support was introduced.

    The scan is bounded. If the bound is reached, callers must fail closed because
    an older matching replay may exist beyond the inspected history window.
    """
    _validate_replay_identity(source_run_id, event_id)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50_000:
        raise HistoryError("Replay history scan limit must be between 1 and 50000")

    connection = _connect(path)
    try:
        _initialize(connection)
        rows = connection.execute(
            """
            SELECT run_id, scenario, started_at, target, success,
                   total_deliveries, passed, failed, attempts, duration_ms, result_json
            FROM runs
            WHERE run_id != ?
            ORDER BY rowid DESC
            LIMIT ?
            """,
            (source_run_id, limit + 1),
        ).fetchall()
        complete = len(rows) <= limit
        matches: list[str] = []
        for row in rows[:limit]:
            stored_json = row["result_json"]
            ensure_json_nesting_depth(stored_json, label="Stored run JSON")
            result = json.loads(stored_json)
            _validate_run_result(result, "Stored run")
            _validate_stored_row_metadata(row, result)
            if result.get("correlation_run_id") != source_run_id:
                continue
            if any(
                isinstance(item, dict) and item.get("event_id") == event_id
                for item in result.get("deliveries", [])
            ):
                matches.append(str(row["run_id"]))
        return {
            "matching_run_ids": matches,
            "complete": complete,
            "inspected_runs": min(len(rows), limit),
        }
    except (JSONNestingError, RecursionError, sqlite3.Error, json.JSONDecodeError) as exc:
        raise HistoryError(f"Cannot inspect linked replay history: {exc}") from exc
    finally:
        connection.close()


_INVESTIGATION_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_MAX_INVESTIGATION_BYTES = 1_048_576


def save_investigation(result: dict[str, Any], path: str | Path | None = None) -> str:
    """Persist an already-sanitized investigation result in local SQLite history."""
    if not isinstance(result, dict):
        raise HistoryError("Investigation result must be a JSON object")
    event_id = result.get("event_id")
    report = result.get("investigation_report")
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 256:
        raise HistoryError("Investigation result has no valid event ID")
    if not isinstance(report, dict):
        raise HistoryError("Investigation result has no report object")
    status = report.get("status", "unconfirmed")
    if not isinstance(status, str) or len(status) > 64:
        raise HistoryError("Investigation report has an invalid status")
    run_id = ""
    local = result.get("local_history")
    if isinstance(local, dict) and isinstance(local.get("runs"), list) and local["runs"]:
        first = local["runs"][0]
        if isinstance(first, dict) and isinstance(first.get("run_id"), str):
            run_id = first["run_id"]
    from datetime import UTC, datetime

    investigation_id = uuid.uuid4().hex
    created_at = datetime.now(UTC).isoformat(timespec="milliseconds")
    try:
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise HistoryError(f"Investigation result is not safe JSON: {exc}") from exc
    if len(encoded.encode("utf-8")) > _MAX_INVESTIGATION_BYTES:
        raise HistoryError("Investigation result exceeds the 1 MiB storage limit")
    connection = _connect(path)
    try:
        _initialize(connection)
        connection.execute(
            "INSERT INTO investigations VALUES (?, ?, ?, ?, ?, ?)",
            (investigation_id, event_id, run_id, status, created_at, encoded),
        )
        connection.commit()
        return investigation_id
    except sqlite3.Error as exc:
        connection.rollback()
        raise HistoryError(f"Cannot save investigation: {exc}") from exc
    finally:
        connection.close()


def list_investigations(
    path: str | Path | None = None, *, limit: int = 50
) -> list[dict[str, Any]]:
    """List saved investigations without returning full report bodies."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise HistoryError("Investigation list limit must be between 1 and 200")
    connection = _connect(path)
    try:
        _initialize(connection)
        rows = connection.execute(
            """SELECT investigation_id, event_id, run_id, status, created_at
               FROM investigations ORDER BY created_at DESC, rowid DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [
            {
                "investigation_id": row["investigation_id"],
                "event_id": row["event_id"],
                "run_id": row["run_id"] or None,
                "status": row["status"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    except sqlite3.Error as exc:
        raise HistoryError(f"Cannot list investigations: {exc}") from exc
    finally:
        connection.close()


def get_investigation(
    investigation_id: str, path: str | Path | None = None
) -> dict[str, Any]:
    """Load one saved investigation by its opaque local identifier."""
    if not isinstance(investigation_id, str) or not _INVESTIGATION_ID_RE.fullmatch(investigation_id):
        raise HistoryError("Invalid investigation identifier")
    connection = _connect(path)
    try:
        _initialize(connection)
        row = connection.execute(
            "SELECT result_json FROM investigations WHERE investigation_id = ?",
            (investigation_id,),
        ).fetchone()
        if row is None:
            raise HistoryError("Investigation not found in local history")
        encoded = row["result_json"]
        ensure_json_nesting_depth(encoded, label="Stored investigation JSON")
        result = json.loads(encoded)
        if not isinstance(result, dict):
            raise HistoryError("Stored investigation is not a JSON object")
        return {"investigation_id": investigation_id, "investigation": result}
    except (sqlite3.Error, json.JSONDecodeError, JSONNestingError, RecursionError) as exc:
        raise HistoryError(f"Cannot read saved investigation: {exc}") from exc
    finally:
        connection.close()


def _evidence_reference(result: dict[str, Any], reference: object) -> dict[str, Any]:
    """Resolve a saved report path without returning the referenced evidence payload."""
    if not isinstance(reference, str) or not reference or len(reference) > 240:
        return {"path": None, "availability": "unavailable"}
    current: Any = result
    for component in reference.split("."):
        match = re.fullmatch(r"([A-Za-z0-9_]+)(?:\[(\d{1,4})\])?", component)
        if match is None or not isinstance(current, dict) or match.group(1) not in current:
            return {"path": reference, "availability": "unavailable"}
        current = current[match.group(1)]
        if match.group(2) is not None:
            index = int(match.group(2))
            if not isinstance(current, list) or index >= len(current):
                return {"path": reference, "availability": "unavailable"}
            current = current[index]
    metadata: dict[str, Any] = {"path": reference, "availability": "available"}
    if isinstance(current, dict):
        for key in ("source", "timestamp", "timestamp_basis", "kind", "status"):
            value = current.get(key)
            if isinstance(value, str) and value and len(value) <= 160:
                metadata[key] = value
    return metadata


def _finding_link(
    finding: dict[str, Any], investigation_id: str, result: dict[str, Any]
) -> dict[str, Any]:
    identity = finding.get("id") or finding.get("code") or finding.get("title")
    refs = finding.get("evidence_refs", [])
    safe_refs = refs[:20] if isinstance(refs, list) else []
    return {
        "finding_id": identity[:160] if isinstance(identity, str) else "unknown_finding",
        "title": finding.get("title") if isinstance(finding.get("title"), str) else None,
        "status": finding.get("status") if isinstance(finding.get("status"), str) else None,
        "investigation_id": investigation_id,
        "event_id": result.get("event_id"),
        "evidence": [_evidence_reference(result, item) for item in safe_refs],
    }


def compare_investigations(
    baseline_id: str, current_id: str, path: str | Path | None = None
) -> dict[str, Any]:
    """Compare two saved investigation snapshots using stable report-level fields."""
    if baseline_id == current_id:
        raise HistoryError("Choose two different investigations to compare")
    baseline = get_investigation(baseline_id, path)["investigation"]
    current = get_investigation(current_id, path)["investigation"]
    old_report = baseline.get("investigation_report") or {}
    new_report = current.get("investigation_report") or {}
    old_evidence = old_report.get("evidence") or {}
    new_evidence = new_report.get("evidence") or {}
    old_receiver = baseline.get("receiver_evidence") or {}
    new_receiver = current.get("receiver_evidence") or {}
    old_integrity = old_receiver.get("evidence_integrity") or {}
    new_integrity = new_receiver.get("evidence_integrity") or {}
    fields = {
        "status": (old_report.get("status"), new_report.get("status")),
        "consistency_status": (
            old_evidence.get("consistency_status"), new_evidence.get("consistency_status")
        ),
        "receiver_complete": (old_integrity.get("complete"), new_integrity.get("complete")),
        "receiver_matching_records": (
            old_receiver.get("matching_record_count"), new_receiver.get("matching_record_count")
        ),
        "timeline_records": (
            len(baseline.get("timeline", [])), len(current.get("timeline", []))
        ),
    }
    changes = [
        {"field": key, "baseline": old, "current": new}
        for key, (old, new) in fields.items() if old != new
    ]

    def keys(report: dict[str, Any]) -> set[str]:
        found: set[str] = set()
        items = report.get("findings", [])
        if isinstance(items, list):
            for item in items[:100]:
                if not isinstance(item, dict):
                    continue
                identity = item.get("id") or item.get("code") or item.get("title")
                if isinstance(identity, str) and identity:
                    found.add(identity[:160])
        return found

    before, after = keys(old_report), keys(new_report)

    def finding_map(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
        mapped: dict[str, dict[str, Any]] = {}
        items = report.get("findings", [])
        if isinstance(items, list):
            for item in items[:100]:
                if not isinstance(item, dict):
                    continue
                identity = item.get("id") or item.get("code") or item.get("title")
                if isinstance(identity, str) and identity and identity[:160] not in mapped:
                    mapped[identity[:160]] = item
        return mapped

    old_findings = finding_map(old_report)
    new_findings = finding_map(new_report)
    return {
        "event_id": current.get("event_id"),
        "baseline_id": baseline_id,
        "current_id": current_id,
        "baseline_status": old_report.get("status"),
        "current_status": new_report.get("status"),
        "changes": changes,
        "new_findings": sorted(after - before),
        "resolved_findings": sorted(before - after),
        "unchanged_findings": sorted(before & after),
        "finding_changes": {
            "new": [
                _finding_link(new_findings[item], current_id, current)
                for item in sorted(after - before)
            ],
            "resolved": [
                _finding_link(old_findings[item], baseline_id, baseline)
                for item in sorted(before - after)
            ],
            "unchanged": [
                {
                    "baseline": _finding_link(old_findings[item], baseline_id, baseline),
                    "current": _finding_link(new_findings[item], current_id, current),
                }
                for item in sorted(before & after)
            ],
        },
    }


def recurring_investigation_findings(
    path: str | Path | None = None, *, limit: int = 200, minimum_occurrences: int = 2
) -> dict[str, Any]:
    """Group recurring finding IDs across a bounded window of saved investigations."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise HistoryError("Recurring-issue scan limit must be between 1 and 1000")
    if (
        isinstance(minimum_occurrences, bool) or not isinstance(minimum_occurrences, int)
        or not 2 <= minimum_occurrences <= 100
    ):
        raise HistoryError("Minimum recurring occurrences must be between 2 and 100")
    connection = _connect(path)
    try:
        _initialize(connection)
        rows = connection.execute(
            """SELECT investigation_id, event_id, created_at, result_json FROM investigations
               ORDER BY created_at DESC, rowid DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        groups: dict[str, dict[str, Any]] = {}
        for row in rows:
            encoded = row["result_json"]
            ensure_json_nesting_depth(encoded, label="Stored investigation JSON")
            result = json.loads(encoded)
            report = result.get("investigation_report", {}) if isinstance(result, dict) else {}
            findings = report.get("findings", []) if isinstance(report, dict) else []
            seen: set[str] = set()
            if not isinstance(findings, list):
                continue
            for finding in findings[:100]:
                if not isinstance(finding, dict):
                    continue
                identity = finding.get("id") or finding.get("code") or finding.get("title")
                if not isinstance(identity, str) or not identity:
                    continue
                identity = identity[:160]
                if identity in seen:
                    continue
                seen.add(identity)
                group = groups.setdefault(
                    identity,
                    {
                        "finding": identity,
                        "occurrences": 0,
                        "event_ids": [],
                        "latest_at": row["created_at"],
                        "source_occurrences": [],
                    },
                )
                group["occurrences"] += 1
                if row["event_id"] not in group["event_ids"] and len(group["event_ids"]) < 20:
                    group["event_ids"].append(row["event_id"])
                if len(group["source_occurrences"]) < 20:
                    group["source_occurrences"].append(
                        _finding_link(finding, row["investigation_id"], result)
                    )
        recurring = [item for item in groups.values() if item["occurrences"] >= minimum_occurrences]
        recurring.sort(key=lambda item: (-item["occurrences"], item["finding"]))
        return {
            "scanned_investigations": len(rows),
            "minimum_occurrences": minimum_occurrences,
            "recurring_findings": recurring[:100],
        }
    except (sqlite3.Error, json.JSONDecodeError, JSONNestingError, RecursionError) as exc:
        raise HistoryError(f"Cannot analyze recurring investigation findings: {exc}") from exc
    finally:
        connection.close()
