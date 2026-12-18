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
    helper_start = html.index("    function setDownloadStatus(statusNode, message, kind) {")
    helper_end = html.index("\n    function renderRun(run) {", helper_start)
    helper = html[helper_start:helper_end]

    js = "\n".join(
        [
            'const assert = require("node:assert/strict");',
            "const anchors = [];",
            "const revoked = [];",
            "const requests = [];",
            "global.localizeText = (value) => value;",
            'const makeStatus = () => ({ hidden: true, textContent: "", className: "status", attributes: {}, setAttribute(name, value) { this.attributes[name] = value; } });',
            'global.URL.createObjectURL = (blob) => { assert.equal(blob.size, 8); return "blob:hookstorm-report"; };',
            "global.URL.revokeObjectURL = (value) => revoked.push(value);",
            "global.window = { setTimeout(callback, delay) { assert.equal(delay, 10000); callback(); return 1; } };",
            "global.document = {",
            "  body: { appendChild(anchor) { anchors.push(anchor); } },",
            '  createElement(tag) { assert.equal(tag, "a"); return { click() { this.clicked = true; }, remove() { this.removed = true; } }; },',
            "};",
            helper,
            "(async () => {",
            "  global.fetch = async (url, options) => {",
            "    requests.push({url, options});",
            "    return {ok: true, blob: async () => ({size: 8})};",
            "  };",
            "  const success = makeStatus();",
            '  await downloadReport("run_001", "json", "json", success);',
            '  assert.equal(requests[0].url, "/api/runs/run_001/report.json");',
            '  assert.equal(requests[0].options.cache, "no-store");',
            "  assert.equal(anchors.length, 1);",
            '  assert.equal(anchors[0].href, "blob:hookstorm-report");',
            '  assert.equal(anchors[0].download, "hookstorm-run_001.json");',
            "  assert.equal(anchors[0].hidden, true);",
            "  assert.equal(anchors[0].clicked, true);",
            "  assert.equal(anchors[0].removed, true);",
            '  assert.equal(success.textContent, "Report download started.");',
            '  assert.equal(success.className, "status visible success");',
            '  assert.equal(success.attributes["aria-live"], "polite");',
            "  assert.equal(success.hidden, false);",
            '  assert.deepEqual(revoked, ["blob:hookstorm-report"]);',
            "",
            '  global.fetch = async () => ({ok: false, json: async () => ({error: "Run not found in local history."})});',
            "  const missing = makeStatus();",
            '  await downloadReport("missing_run", "html", "html", missing);',
            '  assert.equal(missing.textContent, "Run not found in local history.");',
            '  assert.equal(missing.className, "status visible error");',
            '  assert.equal(missing.attributes.role, "alert");',
            "  assert.equal(anchors.length, 1);",
            "",
            '  global.fetch = async () => ({ok: true, blob: async () => ({size: 0})});',
            "  const empty = makeStatus();",
            '  await downloadReport("empty_run", "junit", "xml", empty);',
            '  assert.equal(empty.textContent, "The report response was empty.");',
            '  assert.equal(empty.className, "status visible error");',
            "",
            '  global.fetch = async () => { throw new Error("/private/path/network failure"); };',
            "  const network = makeStatus();",
            '  await downloadReport("network_run", "json", "json", network);',
            '  assert.equal(network.textContent, "The report could not be downloaded. Check local history and try again.");',
            '  assert.equal(network.textContent.includes("/private/path/"), false);',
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

    assert "async function downloadReport(runId, format, extension, statusNode)" in html
    assert 'link.addEventListener("click", (event) => {' in html
    assert "event.preventDefault();" in html
    assert "downloadReport(run.run_id, format, extension, downloadStatus);" in html
    assert 'const downloadStatus = node("div", "status");' in html
    assert '"Report download started.": "Загрузка отчёта началась."' in html
    assert (
        '"The report could not be downloaded. Check local history and try again.": '
        '"Не удалось скачать отчёт. Проверьте локальную историю и повторите попытку."'
    ) in html
    assert '"The report response was empty.": "Сервер вернул пустой отчёт."' in html


def test_browser_report_download_uses_user_activated_save_picker_with_fallback(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    picker = html.index("window.showSaveFilePicker")
    fetch = html.index("const response = await fetch", picker)
    assert picker < fetch, "The native save picker must be invoked before the first network await."
    assert 'if (typeof window.showSaveFilePicker === "function" && reportType)' in html
    assert "suggestedName: filename" in html
    assert "await fileHandle.createWritable()" in html
    assert "await writable.write(blob)" in html
    assert "await writable.close()" in html
    assert "await writable.abort()" in html
    assert 'error.name === "AbortError"' in html
    assert 'setDownloadStatus(statusNode, "Report download cancelled.", "info")' in html
    assert 'setDownloadStatus(statusNode, "Report saved to the selected location.", "success")' in html
    assert "downloadLink.click();" in html, "Browsers without the picker must retain the blob-download fallback."
    assert '"Report download cancelled.": "Сохранение отчёта отменено."' in html
    assert '"Report saved to the selected location.": "Отчёт сохранён в выбранное место."' in html
