from __future__ import annotations

import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from hookstorm.ui import create_server


@pytest.fixture
def ui_server(tmp_path):
    server = create_server(
        scenarios_dir=tmp_path,
        history_db=tmp_path / "history.sqlite3",
        port=0,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        yield server, base_url
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _write_scenario(directory, name: str = "local.yaml") -> None:
    (directory / name).write_text(
        """version: 1
name: UI local scenario
events:
  - id: ping
    event_id: evt_ui_local_001
    payload:
      ok: true
    expect_status: [200]
""",
        encoding="utf-8",
    )


def test_local_ui_serves_dashboard_and_lists_valid_scenarios(ui_server, tmp_path) -> None:
    _write_scenario(tmp_path)
    server, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200
        assert "HookStorm" in html
        assert "Local Console" in html
        assert response.headers["Content-Security-Policy"]

    with urlopen(base_url + "/api/health", timeout=5) as response:
        health = json.loads(response.read().decode("utf-8"))
    assert health["ok"] is True
    assert health["loopback_only"] is True

    with urlopen(base_url + "/api/scenarios", timeout=5) as response:
        scenarios = json.loads(response.read().decode("utf-8"))["scenarios"]
    assert scenarios == [
        {"file": "local.yaml", "name": "UI local scenario", "events": 1, "valid": True}
    ]


def test_local_ui_runs_scenario_through_core_and_reads_sanitized_history(
    ui_server, tmp_path, receiver
) -> None:
    _write_scenario(tmp_path)
    server, base_url = ui_server
    target, _state = receiver
    origin = f"http://127.0.0.1:{server.server_port}"
    payload = {"scenario": "local.yaml", "target": target + "/nested"}
    request = Request(
        base_url + "/api/runs",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=10) as response:
        assert response.status == 201
        created = json.loads(response.read().decode("utf-8"))

    run = created["run"]
    assert run["summary"]["success"] is True
    assert run["summary"]["total_deliveries"] == 1
    assert run["summary"]["attempts"] == 1

    with urlopen(base_url + "/api/runs", timeout=5) as response:
        recent = json.loads(response.read().decode("utf-8"))["runs"]
    assert len(recent) == 1
    assert recent[0]["run_id"] == run["run_id"]

    with urlopen(base_url + "/api/runs/" + run["run_id"], timeout=5) as response:
        loaded = json.loads(response.read().decode("utf-8"))["run"]
    assert loaded["run_id"] == run["run_id"]
    assert loaded["deliveries"][0]["event_id"] == "evt_ui_local_001"


def test_local_ui_rejects_remote_targets_and_path_traversal(ui_server, tmp_path) -> None:
    _write_scenario(tmp_path)
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    headers = {
        "Origin": origin,
        "Content-Type": "application/json",
        "X-HookStorm-Request": "1",
    }

    for payload in (
        {"scenario": "local.yaml", "target": "https://example.com/webhook"},
        {"scenario": "../local.yaml", "target": "http://127.0.0.1:8000/webhook"},
    ):
        request = Request(
            base_url + "/api/runs",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )
        with pytest.raises(HTTPError) as error:
            urlopen(request, timeout=5)
        assert error.value.code == 400
        document = json.loads(error.value.read().decode("utf-8"))
        assert document["error"]


def test_local_ui_rejects_unexpected_host_and_origin(ui_server) -> None:
    server, base_url = ui_server
    host_request = Request(base_url + "/api/health", headers={"Host": "attacker.example"})
    with pytest.raises(HTTPError) as host_error:
        urlopen(host_request, timeout=5)
    assert host_error.value.code == 403

    request = Request(
        base_url + "/api/runs",
        data=b"{}",
        headers={
            "Host": f"127.0.0.1:{server.server_port}",
            "Origin": "https://attacker.example",
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with pytest.raises(HTTPError) as origin_error:
        urlopen(request, timeout=5)
    assert origin_error.value.code == 403


def test_local_ui_rejects_symbolic_link_scenarios(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    outside = tmp_path.parent / "outside.yaml"
    _write_scenario(tmp_path.parent, "outside.yaml")
    link = tmp_path / "linked.yaml"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not available on this platform")

    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/runs",
        data=json.dumps(
            {"scenario": "linked.yaml", "target": "http://127.0.0.1:8000/webhook"}
        ).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400
