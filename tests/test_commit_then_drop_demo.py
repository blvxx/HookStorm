from __future__ import annotations

import json
import pathlib
import runpy
import subprocess
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCENARIO_PATH = ROOT / "examples" / "commit-then-drop.yaml"
RECEIVER_PATH = ROOT / "examples" / "receiver.py"


def _load_demo_receiver() -> dict:
    return runpy.run_path(str(RECEIVER_PATH), run_name="hookstorm_demo_receiver_e2e")


def test_documented_commit_then_drop_demo_runs_through_the_real_cli(tmp_path: pathlib.Path) -> None:
    """Exercise the exact example receiver and scenario used by the Gate 1 demo."""
    receiver = _load_demo_receiver()
    server = receiver["ThreadingHTTPServer"](("127.0.0.1", 0), receiver["Handler"])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        scenario_text = SCENARIO_PATH.read_text(encoding="utf-8")
        base_url = f"http://127.0.0.1:{server.server_port}"
        documented_verification_url = "http://127.0.0.1:8000/__hookstorm/state"
        assert scenario_text.count(documented_verification_url) == 1
        scenario_text = scenario_text.replace(
            documented_verification_url,
            f"{base_url}/__hookstorm/state",
        )
        scenario_path = tmp_path / "commit-then-drop.yaml"
        scenario_path.write_text(scenario_text, encoding="utf-8")
        report_path = tmp_path / "commit-then-drop-report.json"

        validate = subprocess.run(
            [sys.executable, "-m", "hookstorm.cli", "validate", str(scenario_path)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        assert validate.returncode == 0, validate.stdout + validate.stderr

        run = subprocess.run(
            [
                sys.executable,
                "-m",
                "hookstorm.cli",
                "run",
                str(scenario_path),
                "--target",
                f"{base_url}/webhook/commit-then-drop",
                "--format",
                "json",
                "--output",
                str(report_path),
                "--no-history",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        assert run.returncode == 0, run.stdout + run.stderr
        assert report_path.is_file()

        report = json.loads(report_path.read_text(encoding="utf-8"))
        assert report["summary"]["success"] is True
        assert report["summary"]["total_deliveries"] == 1
        assert report["verification"]["passed"] is True

        deliveries = report["deliveries"]
        assert len(deliveries) == 1
        attempts = deliveries[0]["attempts"]
        assert len(attempts) == 2
        assert attempts[0]["status_code"] is None
        assert attempts[0]["error"].startswith("request error:")
        assert attempts[1]["status_code"] == 200
        assert attempts[1]["expected_status"] is True
        assert attempts[1]["expected_json"] is True

        attempts_by_delivery = receiver["ATTEMPTS"]
        assert len(attempts_by_delivery) == 1
        (run_id, event_id), attempt_count = next(iter(attempts_by_delivery.items()))
        assert event_id == "evt_order_commit_ack_lost_001"
        assert attempt_count == 2

        with receiver["BUSINESS_LOCK"]:
            count = receiver["BUSINESS_DB"].execute(
                "SELECT COUNT(*) FROM processed_events WHERE run_id = ?",
                (run_id,),
            ).fetchone()[0]
        assert count == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        receiver["BUSINESS_DB"].close()
