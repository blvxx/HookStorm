from __future__ import annotations

import shutil
import subprocess
from importlib.resources import files as package_files

import pytest


def test_report_download_helper_handles_success_http_errors_and_network_failures(
    tmp_path,
) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable for the report download behavior check")

    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    start = html.index("    async function downloadReport(runId, format, extension) {")
    end = html.index("\n    function renderRun(run) {", start)
    helper = html[start:end]

    js = "\n".join(
        [
            'const assert = require("node:assert/strict");',
            "const statuses = [];",
            "const anchors = [];",
            "const revoked = [];",
            "const requests = [];",
            "global.localizeText = (value) => value;",
            "global.showStatus = (message, kind) => statuses.push({message, kind});",
            'global.URL.createObjectURL = (blob) => { assert.equal(blob.size, 8); return "blob:hookstorm-report"; };',
            "global.URL.revokeObjectURL = (value) => revoked.push(value);",
            "global.window = { setTimeout(callback, delay) { assert.equal(delay, 10000); callback(); return 1; } };",
            "global.document = {",
            "  body: { appendChild(anchor) { anchors.push(anchor); } },",
            "  createElement(tag) {",
            "    assert.equal(tag, \"a\");",
            "    return { click() { this.clicked = true; }, remove() { this.removed = true; } };",
            "  },",
            "};",
            helper,
            "(async () => {",
            "  global.fetch = async (url, options) => {",
            "    requests.push({url, options});",
            "    return {ok: true, blob: async () => ({size: 8})};",
            "  };",
            '  await downloadReport("run_001", "json", "json");',
            "  assert.equal(requests[0].url, \"/api/runs/run_001/report.json\");",
            "  assert.equal(requests[0].options.cache, \"no-store\");",
            "  assert.equal(anchors.length, 1);",
            '  assert.equal(anchors[0].href, "blob:hookstorm-report");',
            '  assert.equal(anchors[0].download, "hookstorm-run_001.json");',
            "  assert.equal(anchors[0].hidden, true);",
            "  assert.equal(anchors[0].clicked, true);",
            "  assert.equal(anchors[0].removed, true);",
            '  assert.deepEqual(statuses[0], {message: "Report download started.", kind: "success"});',
            '  assert.deepEqual(revoked, ["blob:hookstorm-report"]);',
            "",
            "  global.fetch = async () => ({ok: false, json: async () => ({error: \"Run not found in local history.\"})});",
            '  await downloadReport("missing_run", "html", "html");',
            '  assert.deepEqual(statuses[1], {message: "Run not found in local history.", kind: "error"});',
            "  assert.equal(anchors.length, 1);",
            "",
            "  global.fetch = async () => ({ok: true, blob: async () => ({size: 0})});",
            '  await downloadReport("empty_run", "junit", "xml");',
            '  assert.deepEqual(statuses[2], {message: "The report response was empty.", kind: "error"});',
            "",
            '  global.fetch = async () => { throw new Error("/private/path/network failure"); };',
            '  await downloadReport("network_run", "json", "json");',
            '  assert.deepEqual(statuses[3], {message: "The report could not be downloaded. Check local history and try again.", kind: "error"});',
            '  assert.equal(JSON.stringify(statuses).includes("/private/path/"), false);',
            "})().catch((error) => { process.stderr.write(String(error) + \"\\n\"); process.exitCode = 1; });",
        ]
    )
    script_path = tmp_path / "hookstorm-report-download.js"
    script_path.write_text(js, encoding="utf-8")
    result = subprocess.run(
        [node, str(script_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_report_download_links_use_checked_local_download_flow() -> None:
    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")

    assert "async function downloadReport(runId, format, extension)" in html
    assert 'link.addEventListener("click", (event) => {' in html
    assert "event.preventDefault();" in html
    assert "downloadReport(run.run_id, format, extension);" in html
    assert '"Report download started.": "Загрузка отчёта началась."' in html
    assert (
        '"The report could not be downloaded. Check local history and try again.": '
        '"Не удалось скачать отчёт. Проверьте локальную историю и повторите попытку."'
    ) in html
    assert '"The report response was empty.": "Сервер вернул пустой отчёт."' in html
