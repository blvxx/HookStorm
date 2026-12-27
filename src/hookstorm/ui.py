"""Local-only browser interface for HookStorm."""

from __future__ import annotations

import asyncio
import hashlib
import tempfile
import ipaddress
import json
import logging
import os
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import yaml

from hookstorm import __version__
from hookstorm.config import (
    _UniqueKeySafeLoader,
    load_scenario,
    parse_scenario_text,
    scenario_fingerprint,
    validate_scenario,
)
from hookstorm.demo import create_demo_receiver_server
from hookstorm.doctor import build_preflight_document, run_preflight
from hookstorm.history import (
    HistoryError,
    compare_investigations,
    get_investigation,
    get_run,
    list_investigations,
    list_runs,
    recurring_investigation_findings,
    save_investigation,
    save_run,
)
from hookstorm.investigation_playbooks import build_investigation_playbook
from hookstorm.report import render_html, render_json, render_junit
from hookstorm.runner import run_scenario
from hookstorm.scaffold import template_defaults
from hookstorm.ui_html import _INDEX_HTML
from hookstorm.ui_models import _investigation_view

_MAX_REQUEST_BYTES = 16 * 1024
_MAX_SCENARIO_IMPORT_BYTES = 256 * 1024
_MAX_SCENARIO_EDITOR_BYTES = 256 * 1024
def _write_scenario_atomically(path: Path, content: str) -> None:
    """Atomically replace a validated scenario file."""
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\\n",
            dir=path.parent, prefix=f".{path.stem}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    except OSError:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


_RUN_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
_SCENARIO_SUFFIXES = {".yaml", ".yml"}
_RUN_HISTORY_UNAVAILABLE = (
    "Local run history is unavailable. Check the history database and "
    "file permissions, then try again."
)
_INVESTIGATION_HISTORY_UNAVAILABLE = (
    "Local investigation history is unavailable. Check the history database and "
    "file permissions, then try again."
)
_RECURRING_FINDINGS_UNAVAILABLE = (
    "Recurring findings could not be loaded from local history. Check the "
    "history database and file permissions, then try again."
)
_INVESTIGATION_COMPARE_UNAVAILABLE = (
    "The selected investigations could not be compared because local history is "
    "unavailable. Check the history database and file permissions, then try again."
)
_INVESTIGATION_SAVE_UNAVAILABLE = (
    "The investigation could not be saved to local history. Check the history database "
    "and file permissions, then try again."
)
_RUN_SAVE_UNAVAILABLE = (
    "The run finished, but its result could not be saved to local history. Check the "
    "history database and file permissions, then inspect receiver state before retrying."
)
_INVESTIGATION_READ_UNAVAILABLE = (
    "The saved investigation could not be loaded because local history is unavailable. "
    "Check the history database and file permissions, then try again."
)
_REPORT_READ_UNAVAILABLE = (
    "The report could not be generated because local run history is unavailable. "
    "Check the history database and file permissions, then try again."
)


def _history_record_not_found(error: HistoryError) -> bool:
    """Distinguish missing/invalid identifiers from failed reads without exposing details."""
    message = str(error).lower()
    return (
        "not found in local history" in message
        or message == "invalid investigation identifier"
    )








class _ManagedDemoReceiver:
    """Own a loopback-only demo receiver for the lifetime of the local UI."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def _status_unlocked(self) -> dict[str, Any]:
        running = (
            self._server is not None
            and self._thread is not None
            and self._thread.is_alive()
        )
        if not running:
            return {"running": False}
        assert self._server is not None
        return {
            "running": True,
            "host": "127.0.0.1",
            "port": self._server.server_port,
            "target": f"http://127.0.0.1:{self._server.server_port}/webhook",
        }

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_unlocked()

    def start(self) -> dict[str, Any]:
        with self._lock:
            if self._status_unlocked()["running"]:
                return self._status_unlocked()
            if self._server is not None:
                self._server.server_close()
                self._server = None
                self._thread = None
            server = create_demo_receiver_server(retry_first_attempt=False)
            thread = threading.Thread(
                target=server.serve_forever,
                kwargs={"poll_interval": 0.25},
                name="hookstorm-managed-demo-receiver",
                daemon=True,
            )
            try:
                thread.start()
            except RuntimeError:
                server.server_close()
                raise
            self._server = server
            self._thread = thread
            return self._status_unlocked()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            server = self._server
            thread = self._thread
            if server is None:
                return {"running": False}
            if thread is not None and thread.is_alive():
                server.shutdown()
            server.server_close()
            if thread is not None:
                thread.join(timeout=3.0)
                if thread.is_alive():
                    raise RuntimeError("The built-in demo receiver did not stop cleanly.")
            self._server = None
            self._thread = None
            return {"running": False}


class _HookStormUIServer(ThreadingHTTPServer):
    """Stop the managed receiver whenever the local UI server is closed."""

    def server_close(self) -> None:
        receiver = getattr(self, "demo_receiver", None)
        if receiver is not None:
            try:
                receiver.stop()
            except Exception:
                logging.getLogger(__name__).exception(
                    "Could not stop the managed local demo receiver cleanly"
                )
        super().server_close()


def create_server(
    *,
    scenarios_dir: str | Path = "scenarios",
    history_db: str | Path | None = None,
    evidence_dir: str | Path | None = None,
    port: int = 8765,
) -> ThreadingHTTPServer:
    """Create the loopback-only HTTP server; port=0 is useful for tests."""
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("UI port must be between 0 and 65535")

    scenario_root = Path(scenarios_dir).expanduser().resolve()
    if not scenario_root.is_dir():
        raise ValueError(
            f"Scenario directory does not exist: {scenario_root}. "
            "Run 'hookstorm init' or pass --scenarios-dir."
        )
    working_root = Path.cwd().resolve()
    try:
        scenario_root.relative_to(working_root)
        mcp_scenario_root = working_root
    except ValueError:
        mcp_scenario_root = scenario_root
    resolved_evidence_root = Path(
        evidence_dir
        if evidence_dir is not None
        else os.getenv("HOOKSTORM_MCP_EVIDENCE_ROOT", str(working_root))
    ).expanduser().resolve()
    if not resolved_evidence_root.is_dir():
        raise ValueError(f"Evidence directory does not exist: {resolved_evidence_root}")

    class Handler(BaseHTTPRequestHandler):
        server_version = "HookStormLocalUI"
        sys_version = ""

        def log_message(self, _format: str, *_args: object) -> None:
            return

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
            )
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _json(self, status: int, document: dict[str, Any]) -> None:
            body = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _host_allowed(self) -> bool:
            expected = f"127.0.0.1:{self.server.server_port}"
            return self.headers.get("Host", "").lower() == expected

        def _origin_allowed(self) -> bool:
            expected = f"http://127.0.0.1:{self.server.server_port}"
            return self.headers.get("Origin") == expected

        def _scenario_path(self, selected: object) -> Path:
            if (
                not isinstance(selected, str)
                or not selected
                or len(selected) > 255
                or Path(selected).name != selected
                or Path(selected).suffix.lower() not in _SCENARIO_SUFFIXES
            ):
                raise ValueError("Choose a YAML scenario from the configured directory.")
            candidate = scenario_root / selected
            if candidate.is_symlink():
                raise ValueError("Symbolic-link scenarios are not available in the local UI.")
            try:
                resolved = candidate.resolve(strict=True)
            except OSError as exc:
                raise ValueError("The selected scenario file is not available.") from exc
            if resolved.parent != scenario_root or not resolved.is_file():
                raise ValueError("The selected scenario is outside the configured directory.")
            return resolved

        def do_GET(self) -> None:  # noqa: N802 - stdlib handler API
            if not self._host_allowed():
                self._json(403, {"error": "Unexpected Host header."})
                return
            path = urlsplit(self.path).path
            if path == "/":
                self._send(200, _INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/api/health":
                self._json(200, {"ok": True, "version": __version__, "loopback_only": True})
                return
            if path == "/api/demo-receiver":
                self._json(200, self.server.demo_receiver.status())
                return
            if path == "/api/run-progress":
                with self.server.run_progress_lock:
                    progress = self.server.run_progress
                    snapshot = (
                        {
                            **progress,
                            "attempts": [dict(item) for item in progress.get("attempts", [])],
                            "latest": (
                                dict(progress["latest"])
                                if progress.get("latest") is not None
                                else None
                            ),
                        }
                        if progress is not None
                        else {"state": "idle", "attempts": [], "latest": None}
                    )
                self._json(200, {"progress": snapshot})
                return
            if path == "/api/templates":
                template_names = (
                    "generic", "stripe", "github", "shopify",
                    "standard-webhooks", "slack", "telegram",
                )
                templates = [
                    {"id": name, **template_defaults(name)}
                    for name in template_names
                ]
                self._json(200, {"templates": templates})
                return
            if path.startswith("/api/scenarios/"):
                selected = unquote(path[len("/api/scenarios/"):])
                try:
                    scenario_file = self._scenario_path(selected)
                    if scenario_file.stat().st_size > _MAX_SCENARIO_IMPORT_BYTES:
                        self._json(413, {"error": "Scenario file exceeds the 256 KiB local editor limit."})
                        return
                    source = scenario_file.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError, ValueError) as exc:
                    self._json(404, {"error": str(exc)[:400] or "Scenario file is not available."})
                    return
                try:
                    parsed = parse_scenario_text(source, source_label=scenario_file.name)
                    validation_error = None
                    scenario_summary = {"name": parsed["name"], "events": len(parsed["events"]), "valid": True}
                except (TypeError, ValueError) as exc:
                    validation_error = str(exc)[:400]
                    scenario_summary = {"name": scenario_file.name, "events": 0, "valid": False}
                self._json(200, {
                    "file": scenario_file.name,
                    "yaml": source,
                    "sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
                    "scenario": scenario_summary,
                    "validation_error": validation_error,
                })
                return
            if path == "/api/scenarios":
                items = []
                for scenario_file in sorted(scenario_root.iterdir()):
                    if (
                        not scenario_file.is_file()
                        or scenario_file.is_symlink()
                        or scenario_file.suffix.lower() not in _SCENARIO_SUFFIXES
                    ):
                        continue
                    try:
                        scenario = load_scenario(scenario_file)
                        items.append(
                            {
                                "file": scenario_file.name,
                                "name": scenario["name"],
                                "events": len(scenario["events"]),
                                "fingerprint": scenario_fingerprint(scenario),
                                "valid": True,
                            }
                        )
                    except Exception:
                        items.append(
                            {
                                "file": scenario_file.name,
                                "name": scenario_file.name,
                                "events": 0,
                                "valid": False,
                            }
                        )
                self._json(200, {"scenarios": items})
                return
            if path == "/api/runs":
                try:
                    self._json(200, {"runs": list_runs(self.server.history_db, limit=30)})
                except HistoryError:
                    logging.getLogger(__name__).exception("Could not read local run history")
                    self._json(
                        500,
                        {"error": _RUN_HISTORY_UNAVAILABLE},
                    )
                return
            if path == "/api/investigations":
                try:
                    self._json(200, {"investigations": list_investigations(self.server.history_db)})
                except HistoryError:
                    logging.getLogger(__name__).exception("Could not read local investigation history")
                    self._json(
                        500,
                        {"error": _INVESTIGATION_HISTORY_UNAVAILABLE},
                    )
                return
            if path == "/api/recurring-findings":
                try:
                    self._json(200, recurring_investigation_findings(self.server.history_db))
                except HistoryError:
                    logging.getLogger(__name__).exception("Could not read recurring findings from local history")
                    self._json(
                        500,
                        {"error": _RECURRING_FINDINGS_UNAVAILABLE},
                    )
                return
            investigation_prefix = "/api/investigations/"
            if path.startswith(investigation_prefix):
                investigation_id = unquote(path[len(investigation_prefix):])
                try:
                    self._json(200, get_investigation(investigation_id, self.server.history_db))
                except HistoryError as exc:
                    if _history_record_not_found(exc):
                        self._json(404, {"error": "Investigation not found in local history."})
                    else:
                        logging.getLogger(__name__).exception("Could not load saved investigation")
                        self._json(500, {"error": _INVESTIGATION_READ_UNAVAILABLE})
                return
            prefix = "/api/runs/"
            if path.startswith(prefix):
                resource = unquote(path[len(prefix):])
                if "/report." in resource:
                    run_id, report_format = resource.rsplit("/report.", 1)
                    if not _RUN_ID_PATTERN.fullmatch(run_id):
                        self._json(400, {"error": "Invalid run identifier."})
                        return
                    formats = {
                        "html": ("text/html; charset=utf-8", "html", render_html),
                        "json": ("application/json; charset=utf-8", "json", render_json),
                        "junit": ("application/xml; charset=utf-8", "xml", render_junit),
                    }
                    if report_format not in formats:
                        self._json(400, {"error": "Choose html, json, or junit report format."})
                        return
                    try:
                        stored_run = get_run(run_id, self.server.history_db)
                    except HistoryError as exc:
                        if _history_record_not_found(exc):
                            self._json(404, {"error": "Run not found in local history."})
                        else:
                            logging.getLogger(__name__).exception("Could not load run for report generation")
                            self._json(500, {"error": _REPORT_READ_UNAVAILABLE})
                        return
                    content_type, extension, renderer = formats[report_format]
                    body = renderer(stored_run).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Content-Disposition", f'attachment; filename="hookstorm-{run_id}.{extension}"')
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if not _RUN_ID_PATTERN.fullmatch(resource):
                    self._json(400, {"error": "Invalid run identifier."})
                    return
                try:
                    self._json(200, {"run": get_run(resource, self.server.history_db)})
                except HistoryError as exc:
                    if _history_record_not_found(exc):
                        self._json(404, {"error": "Run not found in local history."})
                    else:
                        logging.getLogger(__name__).exception("Could not load saved run")
                        self._json(500, {"error": _RUN_HISTORY_UNAVAILABLE})
                return
            self._json(404, {"error": "Not found."})

        def _get_investigation_handler(self):
            if self.server.investigation_tool is not None:
                return self.server.investigation_tool
            if not self.server.investigation_lock.acquire(blocking=False):
                raise RuntimeError("The investigation service is being initialized. Retry in a moment.")
            try:
                if self.server.investigation_tool is None:
                    from hookstorm.mcp_server import create_server as create_mcp_server
                    from hookstorm.mcp_server import get_local_investigation_handler

                    self.server.investigation_server = create_mcp_server(
                        history_db=self.server.history_db,
                        scenario_root=self.server.mcp_scenario_root,
                        evidence_root=self.server.evidence_root,
                        enable_replay=False,
                    )
                    self.server.investigation_tool = get_local_investigation_handler(
                        self.server.investigation_server
                    )
                return self.server.investigation_tool
            finally:
                self.server.investigation_lock.release()

        def _handle_investigation(self, payload: dict[str, Any]) -> None:
            event_id = payload.get("event_id")
            run_id = payload.get("run_id")
            if (
                not isinstance(event_id, str)
                or not event_id.strip()
                or len(event_id) > 256
                or any(ord(char) < 32 for char in event_id)
            ):
                self._json(400, {"error": "Enter a valid event ID."})
                return
            if not isinstance(run_id, str) or not _RUN_ID_PATTERN.fullmatch(run_id):
                self._json(400, {"error": "Select a valid local run to correlate."})
                return

            try:
                scenario_path = self._scenario_path(payload.get("scenario"))
                stored_run = get_run(run_id, self.server.history_db)
                if not any(
                    item.get("event_id") == event_id
                    for item in stored_run.get("deliveries", [])
                ):
                    raise ValueError("The selected run does not contain this event ID.")
                scenario_reference = str(scenario_path.relative_to(self.server.mcp_scenario_root))
            except HistoryError as exc:
                if "was not found in local history" in str(exc):
                    self._json(400, {"error": "The selected run was not found in local history."})
                else:
                    logging.getLogger(__name__).exception("Could not read the selected run from local history")
                    self._json(500, {"error": _RUN_HISTORY_UNAVAILABLE})
                return
            except (OSError, ValueError) as exc:
                self._json(400, {"error": str(exc)[:400]})
                return

            sources = payload.get("sources", ["auto"])
            if (
                not isinstance(sources, list)
                or not sources
                or len(sources) > 4
                or any(not isinstance(item, str) for item in sources)
                or len(set(sources)) != len(sources)
                or (
                    sources != ["auto"]
                    and any(item not in {"jsonl", "otel", "loki", "datadog"} for item in sources)
                )
                or ("auto" in sources and sources != ["auto"])
            ):
                self._json(400, {"error": "Choose auto or one or more valid receiver evidence sources."})
                return

            provider_source = payload.get("provider_source", "auto")
            if provider_source == "off":
                provider_source = None
            if provider_source is not None and (
                not isinstance(provider_source, str)
                or provider_source not in {"auto", "github", "stripe", "shopify"}
            ):
                self._json(400, {"error": "Choose a supported provider source."})
                return

            def optional_text(name: str, maximum: int = 1024) -> str | None:
                value = payload.get(name)
                if value is None or value == "":
                    return None
                if (
                    not isinstance(value, str)
                    or len(value) > maximum
                    or any(ord(char) < 32 for char in value)
                ):
                    raise ValueError(f"{name} must be a text value no longer than {maximum} characters.")
                return value

            def optional_positive_integer(name: str) -> int | None:
                value = payload.get(name)
                if value is None or value == "":
                    return None
                if isinstance(value, bool) or not (
                    isinstance(value, int)
                    or (isinstance(value, str) and value.isdecimal())
                ):
                    raise ValueError(f"{name} must be a positive integer.")
                parsed = int(value)
                if parsed < 1:
                    raise ValueError(f"{name} must be a positive integer.")
                return parsed

            try:
                start = optional_text("start", 80)
                end = optional_text("end", 80)
                if not start or not end:
                    raise ValueError("Provide both start and end timestamps.")
                shopify_status = optional_text("shopify_status", 32) or "failure"
                investigation_template = optional_text("investigation_template", 64)
                build_investigation_playbook(investigation_template)
                if shopify_status == "any":
                    shopify_status = None
                elif shopify_status not in {"success", "failure"}:
                    raise ValueError("shopify_status must be success, failure, or any.")
                tool_arguments = {
                    "event_id": event_id,
                    "start": start,
                    "end": end,
                    "sources": sources,
                    "limit": 100,
                    "run_id": run_id,
                    "scenario_path": scenario_reference,
                    "lookback_runs": 100,
                    "provider_source": provider_source,
                    "evidence_path": optional_text("evidence_path", 1024),
                    "otel_evidence_path": optional_text("otel_evidence_path", 1024),
                    "request_id": optional_text("request_id", 256),
                    "provider_delivery_id": optional_text("provider_delivery_id", 256),
                    "github_owner": optional_text("github_owner", 100),
                    "github_repo": optional_text("github_repo", 100),
                    "github_hook_id": optional_positive_integer("github_hook_id"),
                    "github_delivery_id": optional_positive_integer("github_delivery_id"),
                    "shopify_store": optional_text("shopify_store", 256),
                    "shopify_client_id": optional_text("shopify_client_id", 256),
                    "shopify_since": optional_text("shopify_since", 32) or "24h",
                    "shopify_until": optional_text("shopify_until", 32),
                    "shopify_status": shopify_status,
                    "investigation_template": investigation_template,
                }
            except ValueError as exc:
                self._json(400, {"error": str(exc)[:400]})
                return

            if not self.server.investigation_run_lock.acquire(blocking=False):
                self._json(409, {"error": "Another investigation is already running."})
                return
            try:
                investigator = self._get_investigation_handler()
                result = investigator(**tool_arguments)
                safe_result = _investigation_view(result)
                investigation_id = save_investigation(safe_result, self.server.history_db)
                self._json(
                    200,
                    {"investigation": safe_result, "investigation_id": investigation_id},
                )
            except RuntimeError as exc:
                self._json(
                    503,
                    {
                        "error": (
                            "Delivery investigation requires the optional MCP dependencies. "
                            "Install HookStorm with: python -m pip install 'hookstorm[mcp]'."
                        ),
                        "detail": str(exc)[:200],
                    },
                )
            except HistoryError:
                logging.getLogger(__name__).exception("Could not persist local investigation history")
                self._json(500, {"error": _INVESTIGATION_SAVE_UNAVAILABLE})
            except (ValueError, OSError) as exc:
                self._json(400, {"error": str(exc)[:400]})
            except Exception:
                logging.getLogger(__name__).exception("Unexpected local investigation failure")
                self._json(502, {"error": "The investigation could not complete. Check the HookStorm terminal output."})
            finally:
                self.server.investigation_run_lock.release()

        def do_POST(self) -> None:  # noqa: N802 - stdlib handler API
            if not self._host_allowed():
                self._json(403, {"error": "Unexpected Host header."})
                return
            if not self._origin_allowed() or self.headers.get("X-HookStorm-Request") != "1":
                self._json(403, {"error": "Request origin was not accepted."})
                return
            request_path = urlsplit(self.path).path
            if request_path not in {
                "/api/runs",
                "/api/scenarios",
                "/api/scenarios/preview",
                "/api/scenarios/import/preview",
                "/api/scenarios/import",
                "/api/scenarios/update",
                "/api/scenarios/duplicate",
                "/api/investigations",
                "/api/investigations/compare",
                "/api/preflight",
                "/api/demo-receiver/start",
                "/api/demo-receiver/stop",
            }:
                self._json(404, {"error": "Not found."})
                return
            media_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if media_type != "application/json":
                self._json(415, {"error": "Send an application/json request."})
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._json(400, {"error": "A valid Content-Length header is required."})
                return
            max_request_bytes = (
                _MAX_SCENARIO_EDITOR_BYTES * 6 + 16 * 1024
                if request_path in {"/api/scenarios/update", "/api/scenarios/duplicate"}
                else _MAX_SCENARIO_IMPORT_BYTES
                if request_path in {"/api/scenarios/import/preview", "/api/scenarios/import"}
                else _MAX_REQUEST_BYTES
            )
            if length <= 0 or length > max_request_bytes:
                self._json(413, {"error": "Scenario YAML requests are limited to 256 KiB." if max_request_bytes == _MAX_SCENARIO_IMPORT_BYTES else "Request body must be between 1 byte and 16 KiB."})
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._json(400, {"error": "Request body must be valid UTF-8 JSON."})
                return
            if not isinstance(payload, dict):
                self._json(400, {"error": "Request body must be a JSON object."})
                return

            if request_path == "/api/demo-receiver/start":
                try:
                    self._json(200, self.server.demo_receiver.start())
                except (OSError, RuntimeError):
                    logging.getLogger(__name__).exception(
                        "Could not start the managed local demo receiver"
                    )
                    self._json(
                        503,
                        {"error": "Could not start the built-in demo receiver. Check the local application logs."},
                    )
                return

            if request_path == "/api/demo-receiver/stop":
                # Serialize shutdown with run admission so a run cannot start between
                # the active-run check and receiver shutdown.
                with self.server.run_receiver_lock:
                    if self.server.run_lock.locked():
                        self._json(
                            409,
                            {"error": "Stop the current HookStorm run before stopping the demo receiver."},
                        )
                        return
                    try:
                        self._json(200, self.server.demo_receiver.stop())
                    except RuntimeError:
                        logging.getLogger(__name__).exception(
                            "Could not stop the managed local demo receiver"
                        )
                        self._json(
                            503,
                            {"error": "Could not stop the built-in demo receiver safely."},
                        )
                return

            if request_path == "/api/scenarios/update":
                selected = payload.get("scenario")
                source = payload.get("yaml")
                expected_sha256 = payload.get("expected_sha256")
                if not isinstance(source, str) or not source.strip():
                    self._json(400, {"error": "Provide YAML scenario text."})
                    return
                try:
                    encoded = source.encode("utf-8")
                except UnicodeEncodeError:
                    self._json(400, {"error": "Scenario text must be valid UTF-8."})
                    return
                if len(encoded) > _MAX_SCENARIO_EDITOR_BYTES:
                    self._json(413, {"error": "Scenario YAML is limited to 256 KiB."})
                    return
                if not isinstance(expected_sha256, str) or re.fullmatch(r"[a-f0-9]{64}", expected_sha256) is None:
                    self._json(400, {"error": "A valid scenario version token is required."})
                    return
                try:
                    scenario_file = self._scenario_path(selected)
                    current_source = scenario_file.read_text(encoding="utf-8")
                    current_sha256 = hashlib.sha256(current_source.encode("utf-8")).hexdigest()
                    if current_sha256 != expected_sha256:
                        self._json(409, {"error": "The scenario changed on disk. Reload it before saving."})
                        return
                    validated = parse_scenario_text(source, source_label=scenario_file.name)
                    if validated.get("verify"):
                        verify_host = urlsplit(validated["verify"]["url"]).hostname
                        try:
                            verify_loopback = bool(verify_host) and ipaddress.ip_address(verify_host).is_loopback
                        except ValueError:
                            verify_loopback = verify_host is not None and verify_host.lower() == "localhost"
                        if not verify_loopback:
                            raise ValueError("The local UI accepts verification URLs on localhost or loopback IP addresses only.")
                    serialized = yaml.safe_dump(validated, allow_unicode=True, sort_keys=False, default_flow_style=False)
                    _write_scenario_atomically(scenario_file, serialized)
                    saved_source = scenario_file.read_text(encoding="utf-8")
                    saved = load_scenario(scenario_file)
                except (TypeError, ValueError, yaml.YAMLError, RecursionError) as exc:
                    self._json(400, {"error": str(exc)[:400]})
                    return
                except OSError:
                    self._json(500, {"error": "HookStorm could not safely save the scenario."})
                    return
                self._json(200, {
                    "scenario": {"file": scenario_file.name, "name": saved["name"], "events": len(saved["events"]), "valid": True},
                    "sha256": hashlib.sha256(saved_source.encode("utf-8")).hexdigest(),
                })
                return

            if request_path == "/api/scenarios/duplicate":
                selected = payload.get("scenario")
                name = payload.get("name")
                if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
                    self._json(400, {"error": "Provide a scenario name between 1 and 120 characters."})
                    return
                try:
                    source_file = self._scenario_path(selected)
                    original = load_scenario(source_file)
                    duplicate = dict(original)
                    duplicate["name"] = name.strip()
                    validated = validate_scenario(duplicate)
                    serialized = yaml.safe_dump(validated, allow_unicode=True, sort_keys=False, default_flow_style=False)
                    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:48].strip("-")
                    if not slug:
                        slug = "scenario-" + hashlib.sha256(name.strip().encode("utf-8")).hexdigest()[:8]
                    candidate = scenario_root / f"{slug}.yaml"
                    if candidate.exists() or candidate.is_symlink():
                        self._json(409, {"error": "A scenario with that filename already exists. Choose another name; no file was created."})
                        return
                    with candidate.open("x", encoding="utf-8", newline="\\n") as stream:
                        stream.write(serialized)
                    saved = load_scenario(candidate)
                except (TypeError, ValueError, yaml.YAMLError, RecursionError) as exc:
                    self._json(400, {"error": str(exc)[:400]})
                    return
                except FileExistsError:
                    self._json(409, {"error": "A scenario with that filename already exists. Choose another name; no file was created."})
                    return
                except OSError:
                    if "candidate" in locals():
                        candidate.unlink(missing_ok=True)
                    self._json(500, {"error": "HookStorm could not create the scenario copy."})
                    return
                self._json(201, {"scenario": {"file": candidate.name, "name": saved["name"], "events": len(saved["events"]), "valid": True}})
                return

            if request_path in {"/api/scenarios/import/preview", "/api/scenarios/import"}:
                source = payload.get("yaml")
                if not isinstance(source, str) or not source.strip():
                    self._json(400, {"error": "Provide YAML scenario text."})
                    return
                if len(source.encode("utf-8")) > _MAX_SCENARIO_IMPORT_BYTES:
                    self._json(413, {"error": "Scenario YAML is limited to 256 KiB."})
                    return
                try:
                    parsed = yaml.load(source, Loader=_UniqueKeySafeLoader)
                    validated = validate_scenario(parsed)
                    if validated.get("verify"):
                        verify_host = urlsplit(validated["verify"]["url"]).hostname
                        try:
                            verify_loopback = bool(verify_host) and ipaddress.ip_address(verify_host).is_loopback
                        except ValueError:
                            verify_loopback = verify_host is not None and verify_host.lower() == "localhost"
                        if not verify_loopback:
                            raise ValueError("The local UI accepts verification URLs on localhost or loopback IP addresses only.")
                    serialized = yaml.safe_dump(
                        validated, allow_unicode=True, sort_keys=False, default_flow_style=False
                    )
                    requested_filename = payload.get("filename")
                    if requested_filename is not None:
                        if not isinstance(requested_filename, str):
                            raise ValueError("Choose a valid YAML filename.")
                        requested_filename = requested_filename.strip()
                        if (
                            len(requested_filename) > 100
                            or Path(requested_filename).name != requested_filename
                            or "/" in requested_filename
                            or "\\" in requested_filename
                            or re.fullmatch(
                                r"[A-Za-z0-9][A-Za-z0-9._-]{0,88}\.(?:yaml|yml)",
                                requested_filename,
                                flags=re.IGNORECASE,
                            ) is None
                        ):
                            raise ValueError(
                                "Filename must use letters, numbers, dots, dashes or underscores "
                                "and end in .yaml or .yml."
                            )
                        scenario_file = scenario_root / requested_filename
                    else:
                        slug = re.sub(r"[^a-z0-9]+", "-", validated["name"].lower()).strip("-")[:48].strip("-") or "scenario"
                        scenario_file = scenario_root / f"{slug}-copy.yaml"
                except (TypeError, ValueError, yaml.YAMLError, RecursionError) as exc:
                    self._json(400, {"error": str(exc)[:400]})
                    return
                if request_path.endswith("/preview"):
                    self._json(200, {"valid": True, "name": validated["name"], "events": len(validated["events"]), "yaml": serialized})
                    return
                candidate = scenario_file
                created = False
                try:
                    if requested_filename is not None:
                        try:
                            with candidate.open("x", encoding="utf-8", newline="\n") as stream:
                                created = True
                                stream.write(serialized)
                        except FileExistsError:
                            self._json(
                                409,
                                {
                                    "error": (
                                        "A scenario with that filename already exists. "
                                        "Choose another filename; no file was overwritten."
                                    )
                                },
                            )
                            return
                    else:
                        for suffix in range(2, 10_002):
                            try:
                                with candidate.open("x", encoding="utf-8", newline="\n") as stream:
                                    created = True
                                    stream.write(serialized)
                                break
                            except FileExistsError:
                                candidate = scenario_root / f"{slug}-copy-{suffix}.yaml"
                        else:
                            self._json(409, {"error": "Could not allocate a unique scenario copy name."})
                            return
                    saved = load_scenario(candidate)
                except OSError:
                    if created:
                        candidate.unlink(missing_ok=True)
                    self._json(500, {"error": "HookStorm could not save the imported scenario copy."})
                    return
                except Exception:
                    if created:
                        candidate.unlink(missing_ok=True)
                    logging.getLogger(__name__).exception("Imported scenario failed post-write validation")
                    self._json(500, {"error": "Imported scenario could not be reloaded safely; no file was kept."})
                    return
                self._json(201, {"scenario": {"file": candidate.name, "name": saved["name"], "events": len(saved["events"]), "valid": True}})
                return

            if request_path in {"/api/scenarios", "/api/scenarios/preview"}:
                try:
                    name = payload.get("name")
                    description = payload.get("description", "")
                    max_attempts = payload.get("max_attempts", 1)
                    backoff_ms = payload.get("backoff_ms", 0)
                    if not isinstance(name, str) or not name.strip() or len(name) > 120:
                        raise ValueError("Scenario name must contain 1 to 120 characters.")
                    if not isinstance(description, str) or len(description) > 500:
                        raise ValueError("Description must be a string of at most 500 characters.")
                    events = payload.get("events")
                    if events is None:
                        # Keep the original one-event request shape for API compatibility.
                        event_payload = payload.get("event_payload", {})
                        expect_status = payload.get("expect_status", 200)
                        if not isinstance(event_payload, dict):
                            raise ValueError("Payload must be a JSON object.")
                        if isinstance(expect_status, bool) or not isinstance(expect_status, int):
                            raise ValueError("Expected HTTP status must be an integer.")
                        events = [{
                            "id": payload.get("event_type", "test.event"),
                            "event_id": payload.get("event_id"),
                            "payload": event_payload,
                            "expect_status": [expect_status],
                        }]
                    if not isinstance(events, list) or not events:
                        raise ValueError("Add at least one event to the scenario.")
                    if len(events) > 500:
                        raise ValueError("A scenario may contain at most 500 events.")
                    document = {
                        "version": 1,
                        "name": name.strip(),
                        "description": description.strip(),
                        "delivery": payload.get("delivery", {}),
                        "verify": payload.get("verify"),
                        "retry": {
                            "max_attempts": max_attempts,
                            "backoff_ms": backoff_ms,
                        },
                        "events": events,
                    }
                    validated = validate_scenario(document)
                    serialized = yaml.safe_dump(
                        validated,
                        allow_unicode=True,
                        sort_keys=False,
                        default_flow_style=False,
                    )
                    slug = re.sub(r"[^a-z0-9]+", "-", validated["name"].lower()).strip("-")[:48].strip("-")
                    if not slug:
                        slug = "scenario"
                    scenario_file = scenario_root / f"{slug}.yaml"
                except (TypeError, ValueError, yaml.YAMLError) as exc:
                    self._json(400, {"error": str(exc)[:400]})
                    return
                if request_path == "/api/scenarios/preview":
                    self._json(200, {
                        "valid": True,
                        "name": validated["name"],
                        "events": len(validated["events"]),
                        "yaml": serialized,
                    })
                    return
                original_name = validated["name"]
                created_file = False
                saved = None
                for copy_number in range(1, 10_002):
                    if copy_number == 1:
                        candidate_name = original_name
                        candidate_slug = slug
                    else:
                        name_suffix = f" (copy {copy_number})"
                        candidate_name = (
                            original_name[: 120 - len(name_suffix)].rstrip() + name_suffix
                        )
                        slug_suffix = f"-copy-{copy_number}"
                        candidate_slug = (
                            slug[: 48 - len(slug_suffix)].rstrip("-") + slug_suffix
                        )
                    candidate_document = dict(validated)
                    candidate_document["name"] = candidate_name
                    try:
                        candidate_validated = validate_scenario(candidate_document)
                        candidate_yaml = yaml.safe_dump(
                            candidate_validated,
                            allow_unicode=True,
                            sort_keys=False,
                            default_flow_style=False,
                        )
                        candidate_file = scenario_root / f"{candidate_slug}.yaml"
                        with candidate_file.open("x", encoding="utf-8", newline="\n") as stream:
                            created_file = True
                            stream.write(candidate_yaml)
                        scenario_file = candidate_file
                        serialized = candidate_yaml
                        saved = candidate_validated
                        break
                    except FileExistsError:
                        continue
                    except OSError:
                        if created_file:
                            candidate_file.unlink(missing_ok=True)
                        self._json(500, {"error": "HookStorm could not write the scenario file in the configured directory."})
                        return
                else:
                    self._json(409, {"error": "Could not allocate a unique scenario name after 10000 attempts."})
                    return
                try:
                    saved = load_scenario(scenario_file)
                except Exception:
                    scenario_file.unlink(missing_ok=True)
                    logging.getLogger(__name__).exception("Generated scenario failed its post-write validation")
                    self._json(500, {"error": "The generated scenario could not be reloaded safely; no file was kept."})
                    return
                self._json(201, {
                    "scenario": {
                        "file": scenario_file.name,
                        "name": saved["name"],
                        "name_adjusted": saved["name"] != original_name,
                        "events": len(saved["events"]),
                        "valid": True,
                    }
                })
                return

            if request_path == "/api/preflight":
                target = payload.get("target")
                if not isinstance(target, str) or not target.strip() or len(target) > 2048:
                    self._json(400, {"error": "Enter a valid local receiver URL."})
                    return
                try:
                    parsed = urlsplit(target.strip())
                    hostname = parsed.hostname
                    parsed_port = parsed.port
                except ValueError:
                    self._json(400, {"error": "Receiver URL contains an invalid port or host."})
                    return
                if (
                    parsed.scheme != "http"
                    or not hostname
                    or parsed.username is not None
                    or parsed.password is not None
                    or parsed.netloc.endswith(":")
                ):
                    self._json(400, {"error": "Use a local http:// receiver URL with a valid port."})
                    return
                try:
                    address = ipaddress.ip_address(hostname)
                    is_loopback = address.is_loopback
                except ValueError:
                    is_loopback = hostname.lower() == "localhost"
                if not is_loopback:
                    self._json(400, {"error": "Receiver checks are restricted to localhost, 127.0.0.1, or ::1."})
                    return
                port = 80 if parsed_port is None else parsed_port
                if not 1 <= port <= 65535:
                    self._json(400, {"error": "Receiver port must be between 1 and 65535."})
                    return
                scenario_name = payload.get("scenario")
                if scenario_name is not None:
                    try:
                        scenario_path = self._scenario_path(scenario_name)
                    except ValueError as exc:
                        self._json(400, {"error": str(exc)[:400]})
                        return
                    checks = run_preflight(
                        scenario_path,
                        target=target,
                        environment=os.environ,
                        connect=True,
                        timeout=1.5,
                        allow_insecure_http=True,
                    )
                    document = build_preflight_document(
                        checks, scenario_path, network_mode="connect"
                    )
                    network_check = next(
                        (check for check in checks if check.label == "Network"), None
                    )
                    document["reachable"] = bool(
                        network_check and network_check.status in {"PASS", "WARN"}
                    )
                    self._json(200, document)
                    return

                connect_host = "127.0.0.1" if hostname.lower() == "localhost" else hostname
                try:
                    with socket.create_connection((connect_host, port), timeout=1.5):
                        pass
                except OSError:
                    self._json(409, {
                        "error": f"No receiver is accepting connections on {hostname}:{port}. Start your local receiver in another terminal, then check again."
                    })
                    return
                self._json(200, {"reachable": True, "host": hostname, "port": port})
                return

            if request_path == "/api/investigations":
                self._handle_investigation(payload)
                return
            if request_path == "/api/investigations/compare":
                baseline_id = payload.get("baseline_id")
                current_id = payload.get("current_id")
                if not isinstance(baseline_id, str) or not isinstance(current_id, str):
                    self._json(400, {"error": "Choose a baseline and current investigation."})
                    return
                if baseline_id == current_id:
                    self._json(400, {"error": "Choose two different investigations to compare."})
                    return
                try:
                    comparison = compare_investigations(
                        baseline_id, current_id, self.server.history_db
                    )
                    self._json(200, {"comparison": comparison})
                except HistoryError as exc:
                    if "not found in local history" in str(exc):
                        self._json(
                            400,
                            {"error": "One or both selected investigations were not found in local history."},
                        )
                    else:
                        logging.getLogger(__name__).exception("Could not compare local investigations")
                        self._json(500, {"error": _INVESTIGATION_COMPARE_UNAVAILABLE})
                return

            try:
                scenario_path = self._scenario_path(payload.get("scenario"))
                target = payload.get("target")
                if not isinstance(target, str) or not target.strip() or len(target) > 2048:
                    raise ValueError("Enter a receiver URL no longer than 2048 characters.")
                scenario = load_scenario(scenario_path)
            except (OSError, ValueError) as exc:
                self._json(400, {"error": str(exc)[:400]})
                return

            # Coordinate admission with explicit receiver shutdown. Once run_lock is
            # acquired, the stop route will observe the active run and return 409.
            with self.server.run_receiver_lock:
                if not self.server.run_lock.acquire(blocking=False):
                    self._json(409, {"error": "Another HookStorm UI run is already in progress."})
                    return

            delivery_config = scenario.get("delivery", {})
            total_deliveries = len(scenario["events"]) * (
                delivery_config.get("duplicate_count", 0) + 1
            )
            with self.server.run_progress_lock:
                self.server.run_progress = {
                    "state": "running",
                    "events_total": len(scenario["events"]),
                    "total_deliveries": total_deliveries,
                    "completed_deliveries": 0,
                    "attempt_count": 0,
                    "attempts": [],
                    "latest": None,
                }

            def record_attempt(item: dict[str, Any]) -> None:
                with self.server.run_progress_lock:
                    progress = self.server.run_progress
                    if progress is None or progress["state"] != "running":
                        return
                    safe_item = dict(item)
                    progress["attempt_count"] += 1
                    progress["attempts"].append(safe_item)
                    if len(progress["attempts"]) > 100:
                        del progress["attempts"][:-100]
                    progress["latest"] = safe_item

            def record_delivery(_item: dict[str, Any]) -> None:
                with self.server.run_progress_lock:
                    progress = self.server.run_progress
                    if progress is not None and progress["state"] == "running":
                        progress["completed_deliveries"] += 1

            try:
                result = asyncio.run(
                    run_scenario(
                        scenario,
                        target.strip(),
                        allow_remote=False,
                        allow_insecure_http=False,
                        secret=os.getenv("HOOKSTORM_SECRET"),
                        on_delivery=record_delivery,
                        on_attempt=record_attempt,
                    )
                )
                run_id = save_run(result, self.server.history_db)
                stored = get_run(run_id, self.server.history_db)
                with self.server.run_progress_lock:
                    self.server.run_progress["state"] = "completed"
                    self.server.run_progress["run_id"] = run_id
                    self.server.run_progress["success"] = bool(
                        result.get("summary", {}).get("success")
                    )
                self._json(201, {"run": stored})
            except HistoryError:
                with self.server.run_progress_lock:
                    self.server.run_progress["state"] = "failed"
                logging.getLogger(__name__).exception("Could not persist local run history")
                self._json(500, {"error": _RUN_SAVE_UNAVAILABLE})
            except (ValueError, OSError) as exc:
                with self.server.run_progress_lock:
                    self.server.run_progress["state"] = "failed"
                self._json(400, {"error": str(exc)[:400]})
            except Exception:
                with self.server.run_progress_lock:
                    self.server.run_progress["state"] = "failed"
                logging.getLogger(__name__).exception("Unexpected local UI run failure")
                self._json(500, {"error": "HookStorm could not complete the run. Check the terminal output."})
            finally:
                self.server.run_lock.release()

    server = _HookStormUIServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.demo_receiver = _ManagedDemoReceiver()
    server.scenario_root = scenario_root
    server.history_db = history_db
    server.mcp_scenario_root = mcp_scenario_root
    server.evidence_root = resolved_evidence_root
    server.investigation_server = None
    server.investigation_tool = None
    server.investigation_lock = threading.Lock()
    server.investigation_run_lock = threading.Lock()
    server.run_lock = threading.Lock()
    server.run_receiver_lock = threading.Lock()
    server.run_progress_lock = threading.Lock()
    server.run_progress = None
    return server


def run_ui(
    *,
    scenarios_dir: str | Path = "scenarios",
    history_db: str | Path | None = None,
    evidence_dir: str | Path | None = None,
    port: int = 8765,
    open_browser: bool = False,
) -> int:
    """Serve the browser console on IPv4 loopback only."""
    if not 1 <= port <= 65535:
        raise ValueError("UI port must be between 1 and 65535")
    server = create_server(
        scenarios_dir=scenarios_dir,
        history_db=history_db,
        evidence_dir=evidence_dir,
        port=port,
    )
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"HookStorm Local Console: {url}")
    print(f"Scenario directory: {server.scenario_root}")
    print(f"Receiver evidence directory: {server.evidence_root}")
    print("Remote targets are disabled in the UI. Press Ctrl+C to stop.")
    if open_browser:
        import webbrowser

        webbrowser.open(url)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nStopping HookStorm Local Console.")
    finally:
        server.server_close()
    return 0
