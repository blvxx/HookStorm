from __future__ import annotations

import json
import shutil
import socket
import subprocess
import threading
import time
from importlib.resources import files as package_files
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from hookstorm.config import load_scenario, scenario_fingerprint
from hookstorm.history import HistoryError, save_investigation, save_run
from hookstorm.ui import create_server


def test_local_ui_html_is_a_packaged_resource() -> None:
    resource = package_files("hookstorm").joinpath("web", "index.html")
    assert resource.is_file()
    html = resource.read_text(encoding="utf-8")
    assert "HookStorm" in html
    assert "Local Console" in html
    assert "Minimal, airy light interface" in html


def test_packaged_ui_inline_javascript_has_valid_syntax(tmp_path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable for the inline UI syntax check")

    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    script_start = html.index("<script>") + len("<script>")
    script_end = html.index("</script>", script_start)
    script_path = tmp_path / "hookstorm-ui.js"
    script_path.write_text(html[script_start:script_end], encoding="utf-8")

    result = subprocess.run(
        [node, "--check", str(script_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_investigation_copy_localizes_empty_states_and_evidence_labels(tmp_path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable for the inline UI localization check")

    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    script_start = html.index("<script>") + len("<script>")
    script_end = html.index("</script>", script_start)
    script = html[script_start:script_end]
    translations_start = script.index("const RU_TRANSLATIONS = {")
    translations_end = script.index("};", translations_start) + len("};")
    localizer_start = script.index("function localizeText(value) {")
    localizer_end = script.index("\n    function translatePage", localizer_start)

    js = "\n".join(
        [
            'const assert = require("node:assert/strict");',
            script[translations_start:translations_end],
            'let activeLanguage = "ru";',
            script[localizer_start:localizer_end],
            'assert.equal(localizeText("No findings were reported."), "Наблюдений нет.");',
            'assert.equal(localizeText("No limitations were listed."), "Ограничения не указаны.");',
            'assert.equal(localizeText("No next steps were listed."), "Следующие шаги не указаны.");',
            'assert.equal(localizeText("No records matched the selected event and time window. The local run remains available above."), "Для выбранного события и временного окна записи не найдены. Локальный запуск доступен выше.");',
            'assert.equal(localizeText("Unified timeline · 2 event(s)"), "Общая временная шкала · 2 события");',
            'assert.equal(localizeText("Receiver source selection · " + localizeText("selected")), "Выбор источников приёмника · выбран");',
            'assert.equal(localizeText("Source complete"), "Источник полон");',
            'assert.equal(localizeText("Evidence references"), "Ссылки на доказательства");',
            'assert.equal(localizeText("Confirmed facts"), "Подтверждённые факты");',
            'assert.equal(localizeText("No confirmed facts were reported."), "Подтверждённые факты не указаны.");',
            'assert.equal(localizeText("Unknowns"), "Неизвестные обстоятельства");',
            'assert.equal(localizeText("No unknowns were reported."), "Неизвестные обстоятельства не выявлены.");',
            'assert.equal(localizeText("No contradictions were reported."), "Противоречий не выявлено.");',
            'assert.equal(localizeText("Sources"), "Источники");',
            'assert.equal(localizeText("Local run history is unavailable. Check the history database and file permissions, then try again."), "Локальная история запусков недоступна. Проверьте базу истории и права доступа к файлам, затем повторите попытку.");',
            'assert.equal(localizeText("Local investigation history is unavailable. Check the history database and file permissions, then try again."), "Локальная история расследований недоступна. Проверьте базу истории и права доступа к файлам, затем повторите попытку.");',
            'assert.equal(localizeText("Recurring findings could not be loaded from local history. Check the history database and file permissions, then try again."), "Не удалось загрузить повторяющиеся находки из локальной истории. Проверьте базу истории и права доступа к файлам, затем повторите попытку.");',
            'assert.equal(localizeText("The run finished, but its result could not be saved to local history. Check the history database and file permissions, then inspect receiver state before retrying."), "Запуск завершился, но результат не удалось сохранить в локальную историю. Проверьте базу истории и права доступа к файлам; перед повтором проверьте состояние приёмника.");',
            'assert.equal(localizeText("The selected investigations could not be compared because local history is unavailable. Check the history database and file permissions, then try again."), "Не удалось сравнить выбранные расследования: локальная история недоступна. Проверьте базу истории и права доступа к файлам, затем повторите попытку.");',
            'assert.equal(localizeText("The saved investigation could not be loaded because local history is unavailable. Check the history database and file permissions, then try again."), "Не удалось загрузить сохранённое расследование: локальная история недоступна. Проверьте базу истории и права доступа к файлам, затем повторите попытку.");',
            'assert.equal(localizeText("The report could not be generated because local run history is unavailable. Check the history database and file permissions, then try again."), "Не удалось сформировать отчёт: локальная история запусков недоступна. Проверьте базу истории и права доступа к файлам, затем повторите попытку.");',
            'assert.equal(localizeText("This screen never executes replay."), "На этой странице повторный запуск не выполняется.");',
        ]
    )
    script_path = tmp_path / "hookstorm-investigation-localization.js"
    script_path.write_text(js, encoding="utf-8")
    result = subprocess.run(
        [node, str(script_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert 'node("div", "empty", "No findings were reported.")' in script
    assert 'node("p", "", "No limitations were listed.")' in script
    assert 'node("p", "", "No next steps were listed.")' in script
    assert 'node("div", "empty", "No records matched the selected event and time window. The local run remains available above.")' in script
    assert '[item.kind, item.source].filter(Boolean).map((value) => localizeText(value))' in script


def test_investigation_markdown_export_includes_selected_playbook(tmp_path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable for the investigation export check")

    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    script_start = html.index("<script>") + len("<script>")
    script_end = html.index("</script>", script_start)
    script = html[script_start:script_end]
    function_start = script.index("function investigationMarkdown(data) {")
    function_end = script.index("\n    function renderInvestigation", function_start)
    function_source = script[function_start:function_end]
    js = "\n".join(
        [
            'const assert = require("node:assert/strict");',
            function_source,
            'const output = investigationMarkdown({',
            '  event_id: "evt_playbook_test", read_only: true, timeline: [],',
            '  receiver_evidence: {evidence_integrity: {}},',
            '  investigation_report: {',
            '    event_id: "evt_playbook_test", status: "unconfirmed",',
            '    headline: "Evidence review", summary: "Review available evidence.",',
            '    root_cause: {confirmed_facts: [{',
            '      id: "receiver_failure_code",',
            '      fact: "Receiver logged signature_invalid at authentication.",',
            '      source: "receiver_structured_log",',
            '      evidence_refs: ["receiver_evidence.root_cause"]',
            '    }]},',
            '    investigation_playbook: {',
            '      title: "Duplicate payment", summary: "Check idempotency.",',
            '      questions: ["Was the event processed twice?"],',
            '      evidence_to_collect: ["Compare stable event IDs."],',
            '      safe_next_steps: ["Inspect receiver deduplication."],',
            '    },',
            '    findings: [{status: "observed", title: "Receiver record", detail: "One record matched.", evidence_refs: ["receiver_evidence.source_evidence[0]"]}],',
            '    limitations: [], evidence: {},',
            '    actions: {recommended_next_steps: []},',
            '  },',
            '});',
            'assert.match(output, /## Confirmed facts/);',
            'assert.match(output, /Receiver logged signature_invalid at authentication\\./);',
            'assert.match(output, /source: receiver_structured_log/);',
            'assert.match(output, /receiver_evidence\\.root_cause/);',
            'assert.match(output, /## Investigation playbook/);',
            'assert.match(output, /Was the event processed twice\\?/);',
            'assert.match(output, /Compare stable event IDs\\./);',
            'assert.match(output, /Inspect receiver deduplication\\./);',
            'assert.match(output, /receiver_evidence\\.source_evidence\\[0\\]/);',
        ]
    )
    script_path = tmp_path / "hookstorm-investigation-export.js"
    script_path.write_text(js, encoding="utf-8")
    result = subprocess.run(
        [node, str(script_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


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
    _, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200
        assert "HookStorm" in html
        assert "Local Console" in html
        assert '<meta name="color-scheme" content="light">' in html
        assert '<body data-theme="minimal">' in html
        assert '<details class="quickstart" aria-label="First run guide">' in html
        assert '<details class="advanced-section">' in html
        assert "Minimal, airy light interface" in html
        assert "function revealInvestigationPanel()" in html
        assert 'node("div", "run-timeline")' in html
        assert "attempt.elapsed_ms" in html
        assert "attempt.retry_delay_ms" in html
        assert "attempt.retry_delay_source" in html
        assert "attempt.error_category" in html
        assert "function renderLiveRunProgress(progress)" in html
        assert 'api("/api/run-progress")' in html
        assert "Live progress" in html
        assert "function attemptGuidance(attempt)" in html
        assert '"http_status"' in html
        assert '"response_validation"' in html
        assert '"retry_after_limit"' in html
        assert '"Suggested next step"' in html
        assert "function renderHistoryError(error)" in html
        assert 'localizeText(error.message)' in html
        assert 'localizeText("Run history could not be loaded")' in html
        assert "function renderInvestigationHistoryError()" in html
        assert "const confirmedFacts = Array.isArray(rootCause.confirmed_facts)" in html
        assert 'factGrid.setAttribute("role", "list")' in html
        assert 'localizeText("Confirmed facts")' in html
        assert "No confirmed facts were reported." in html
        assert "Investigation history could not be loaded" in html
        assert 'retry.addEventListener("click", () => {' in html
        assert "Recurring findings are unavailable while local investigation history cannot be loaded." in html
        assert "function renderStartupError()" in html
        assert "function clearMainStatus()" in html
        assert 'renderStartupError();' in html
        assert "Check that the local HookStorm process is running, then try again." in html
        assert '"Try again": "Повторить"' in html
        assert 'retry.addEventListener("click", () => {' in html
        assert 'state.setAttribute("role", "alert")' in html
        assert "No runs yet" in html
        assert "Try again" in html
        assert "Create scenario" in html
        assert 'id="language-toggle"' in html
        assert "RU_TRANSLATIONS" in html
        assert 'localStorage.setItem("hookstorm-language"' in html
        assert "Переключить язык на английский" in html
        assert "Download JSON" in html
        assert "Download Markdown" in html
        assert "finding.evidence_refs" in html
        assert "Evidence references" in html
        assert "Identity correlation graph" in html
        assert "correlation_graph" in html
        assert "correlation-edges" in html
        assert 'lines.push("", "## Investigation playbook"' in html
        assert 'id="investigation-template"' in html
        assert "Investigation playbook" in html
        assert "Operator-selected checklist only." in html
        assert 'playbook.evidence_to_collect' in html
        assert "function openSavedInvestigation(investigationId)" in html
        assert "item.source_occurrences" in html
        assert "occurrence.investigation_id" in html
        assert "finding.evidence" in html
        assert "Open source report" in html
        assert "item.timestamp_basis" in html
        assert "item.source_complete" in html
        assert "item.identity_match" in html
        assert "item.timestamp_status" in html
        assert 'aria-label", localizeText("Identity correlation graph")' in html
        assert 'lines.push("", "## Identity correlation graph", "")' in html
        assert "Start with three small steps" in html
        assert "hookstorm demo" in html
        assert "python examples/receiver.py" in html
        assert "Full first-run guide" in html
        assert "This checks whether a process is listening" in html
        assert "does not send a webhook" in html
        assert "TCP connection succeeded" in html
        assert 'id="first-run-setup"' in html
        assert 'id="setup-preflight"' in html
        assert 'id="setup-run-first"' in html
        assert 'id="setup-preflight-results"' in html
        assert "function updateSetupChecklist()" in html
        assert "function renderSetupPreflight(result)" in html
        assert 'class="app-layout"' in html
        assert 'class="app-sidebar"' in html
        assert "@media(max-width:900px){body[data-appearance] .app-layout{grid-template-columns:minmax(0,1fr)}" in html
        assert "body[data-appearance] .app-sidebar{position:sticky;z-index:30;height:auto;min-height:0;min-width:0;" in html
        assert 'data-nav-page="start"' in html
        assert 'data-nav-page="tests"' in html
        assert 'data-nav-page="runs"' in html
        assert 'data-nav-page="debug"' in html
        assert 'data-nav-page="help"' in html
        assert 'data-nav-page="settings"' in html
        assert 'data-page-view="start"' in html
        assert 'data-page-view="settings"' in html
        assert '<dialog class="command-dialog" id="command-palette"' in html
        assert 'id="shortcuts-dialog"' in html
        assert 'id="toast-region"' in html
        assert 'id="setting-theme"' in html
        assert 'id="setting-time-unit"' in html
        assert 'id="setting-target"' in html
        assert "function navigateToPage(page)" in html
        assert "function copyText(value)" in html
        assert 'function writePreference(key,value)' in html
        assert 'writePreference("hookstorm-default-target",target)' in html
        assert 'localStorage.setItem(key,String(value))' in html
        assert "Ctrl / Cmd + K" in html
        assert 'data-copy-value="hookstorm quickstart"' in html
        assert 'data-copy-value="python examples/receiver.py"' in html
        assert "Useful local commands" in html
        assert "Use a local http:// URL for the default receiver." in html
        assert 'input.step=unit==="seconds"?"0.001":"1"' in html
        assert "!parsed.username&&!parsed.password&&!parsed.search&&!parsed.hash" in html
        assert "updateRunButton" in html
        assert "Create a scenario with a simple form" in html
        assert 'id="scenario-builder-events"' in html
        assert 'data-field="payload"' in html
        assert "scenario-builder-signature-provider" in html
        assert 'id="scenario-builder-template"' in html
        assert 'headers.dataset.field = "headers"' in html
        assert '<option value="slack">Slack</option>' in html
        assert '<option value="telegram">Telegram</option>' in html
        assert "scenario-builder-signature-mode" in html
        assert '<details class="scenario-builder-options">' in html
        assert "Advanced options — delivery, signatures and verification" in html
        assert html.index("scenario-builder-options") < html.index("scenario-builder-signature-provider")
        assert 'id="scenario-preview"' in html
        assert 'id="scenario-preview-output"' in html
        assert '"/api/scenarios/preview"' in html
        assert "collectScenarioPayload" in html
        assert "scenario-builder-verify-enabled" in html
        assert "scenario-builder-verify-url" in html
        assert "scenario-builder-verify-env" in html
        assert "scenario-add-event" in html
        assert "scenario-builder-duplicates" in html
        assert "scenario-builder-order" in html
        assert "application/json;charset=utf-8" in html
        assert response.headers["Content-Security-Policy"]

    with urlopen(base_url + "/api/health", timeout=5) as response:
        health = json.loads(response.read().decode("utf-8"))
    assert health["ok"] is True
    assert health["loopback_only"] is True

    with urlopen(base_url + "/api/templates", timeout=5) as response:
        templates = json.loads(response.read().decode("utf-8"))["templates"]
    assert [item["id"] for item in templates] == [
        "generic", "stripe", "github", "shopify", "standard-webhooks", "slack", "telegram"
    ]
    assert {item["signature_provider"] for item in templates} == {
        "generic", "stripe", "github", "shopify", "standard_webhooks", "slack", "telegram"
    }
    assert all(
        item["event_type"] and item["event_id"] and isinstance(item["payload"], dict)
        for item in templates
    )
    assert any(item.get("headers") for item in templates)
    assert "secret" not in json.dumps(templates).lower()

    with urlopen(base_url + "/api/scenarios", timeout=5) as response:
        scenarios = json.loads(response.read().decode("utf-8"))["scenarios"]
    assert scenarios == [
        {
            "file": "local.yaml",
            "name": "UI local scenario",
            "events": 1,
            "fingerprint": scenario_fingerprint(load_scenario(tmp_path / "local.yaml")),
            "valid": True,
        }
    ]




def test_local_ui_previews_scenarios_without_writing_files(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    payload = {
        "name": "Preview only scenario",
        "events": [{
            "id": "order.created",
            "event_id": "evt_preview_only_001",
            "payload": {"order_id": "preview_001"},
            "expect_status": [200],
        }],
        "delivery": {"signature_provider": "generic", "signature": "none"},
        "max_attempts": 1,
        "backoff_ms": 0,
    }
    request = Request(
        base_url + "/api/scenarios/preview",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        preview = json.loads(response.read().decode("utf-8"))
    assert preview["valid"] is True
    assert preview["name"] == payload["name"]
    assert preview["events"] == 1
    assert "name: Preview only scenario" in preview["yaml"]
    assert "evt_preview_only_001" in preview["yaml"]
    assert list(tmp_path.glob("*.yaml")) == []

    invalid = Request(
        base_url + "/api/scenarios/preview",
        data=json.dumps({"name": "Invalid preview", "events": []}).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with pytest.raises(HTTPError) as error:
        urlopen(invalid, timeout=5)
    assert error.value.code == 400
    assert list(tmp_path.glob("*.yaml")) == []


def test_local_ui_can_save_each_starter_template(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    with urlopen(base_url + "/api/templates", timeout=5) as response:
        templates = json.loads(response.read().decode("utf-8"))["templates"]

    for template in templates:
        payload = {
            "name": f"Template {template['id']}",
            "events": [{
                "id": template["event_type"],
                "event_id": template["event_id"],
                "payload": template["payload"],
                "headers": template.get("headers", {}),
                "expect_status": [200],
            }],
            "delivery": {
                "signature_provider": template["signature_provider"],
                "signature": "none",
            },
            "max_attempts": 1,
            "backoff_ms": 0,
        }
        request = Request(
            base_url + "/api/scenarios",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Origin": origin,
                "Content-Type": "application/json",
                "X-HookStorm-Request": "1",
            },
        )
        with urlopen(request, timeout=5) as response:
            assert response.status == 201
            created = json.loads(response.read().decode("utf-8"))["scenario"]
        assert created["valid"] is True
        saved = load_scenario(tmp_path / created["file"])
        assert saved["delivery"]["signature_provider"] == template["signature_provider"]
        assert saved["events"][0]["headers"] == template.get("headers", {})


def test_local_ui_exposes_app_sections_and_local_preferences(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
    assert response.status == 200
    for page in ("start", "tests", "runs", "debug", "help", "settings"):
        assert f'data-page-view="{page}"' in html
        assert f'data-nav-page="{page}"' in html
    assert 'aria-label="Main navigation"' in html
    assert 'id="command-palette"' in html
    assert 'id="shortcuts-dialog"' in html
    assert 'id="toast-region"' in html
    assert 'id="settings-reset"' in html
    assert 'id="setting-advanced"' in html
    assert 'id="setting-time-unit"' in html
    assert 'readPreference("hookstorm-theme","dark")' in html
    assert "navigator.clipboard.writeText" in html
    assert "window.location.hash" in html
    assert 'data-copy-value="hookstorm ui --scenarios-dir examples"' in html


def test_local_ui_scenario_validation_errors_are_inline_and_announced(ui_server) -> None:
    _, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200

    assert ".scenario-field-error" in html
    assert '[aria-invalid="true"]' in html
    assert 'box.setAttribute("role", kind === "error" ? "alert" : "status")' in html
    assert 'box.setAttribute("aria-live", kind === "error" ? "assertive" : "polite")' in html
    assert "function clearScenarioFieldErrors()" in html
    assert "function showScenarioFieldError(message)" in html
    assert "field.setAttribute(\"aria-describedby\", describedBy.join(\" \"))" in html
    assert "field.focus()" in html
    assert "showScenarioFieldError(error.message)" in html



def test_local_ui_scenario_builder_explains_common_fields_in_both_languages(ui_server) -> None:
    _, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200

    guidance = (
        "Give this scenario a recognizable name.",
        "Use the event name your receiver expects",
        "Use a unique ID. Retries and duplicate deliveries keep this same ID.",
        "Responses counted as successful, usually 200 or 204.",
        "The sample event body sent to your receiver.",
        "Optional checks against fields in the JSON response returned by your receiver.",
    )
    for phrase in guidance:
        assert phrase in html
    assert "Дайте сценарию понятное название." in html
    assert "Укажите название события, которое ожидает приёмник" in html
    assert "Укажите уникальный ID." in html
    assert "Коды ответа, которые считаются успешными" in html
    assert "Используйте тестовые значения, а не данные реальных клиентов." in html
    assert "Необязательная проверка полей в JSON-ответе приёмника." in html
    # Dynamically added event cards must receive the same explanations as the first card.
    assert "const fieldHints = [" in html
    assert "grid.querySelector('[data-field=" in html
    assert "parentElement.appendChild(hint)" in html



def test_local_ui_advanced_delivery_and_verification_guidance_is_bilingual(ui_server) -> None:
    _, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200

    guidance = [
        "Maximum attempts includes the first delivery.",
        "Timestamp offset changes the signed timestamp",
        "This sends a separate read-only GET after delivery.",
        "Expected state checks matching JSON fields.",
        "Enter an environment variable name, not a credential.",
    ]
    for message in guidance:
        assert message in html
    assert "Максимум попыток включает первую доставку." in html
    assert "Смещение меняет время в подписи" in html
    assert "После доставки выполняется отдельный GET-запрос только для чтения." in html
    assert "Укажите имя переменной окружения, а не само значение секрета." in html

def test_local_ui_shows_actionable_empty_scenario_state(ui_server) -> None:
    _, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200

    assert 'id="scenario-empty"' in html
    assert "Let’s create your first scenario" in html
    assert "hookstorm quickstart" in html
    assert "No runnable scenarios yet" in html
    assert "hookstorm validate FILE.yaml" in html


def test_local_ui_creates_valid_scenario_and_prevents_overwrite(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    payload = {
        "name": "Generated order scenario",
        "events": [
            {
                "id": "order.created",
                "event_id": "evt_generated_order_001",
                "payload": {"order_id": "order_demo_001", "amount": 4990},
                "expect_status": [201],
                "expect_json": {"accepted": True},
            },
            {
                "id": "order.paid",
                "event_id": "evt_generated_paid_002",
                "payload": {"order_id": "order_demo_001", "paid": True},
                "expect_status": [200, 202],
            },
        ],
        "delivery": {
            "order": "reverse",
            "duplicate_count": 1,
            "delay_ms": 15,
            "timeout_ms": 3000,
            "concurrency": 2,
        },
        "max_attempts": 2,
        "backoff_ms": 25,
    }

    def request() -> Request:
        return Request(
            base_url + "/api/scenarios",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Origin": origin,
                "Content-Type": "application/json",
                "X-HookStorm-Request": "1",
            },
        )

    with urlopen(request(), timeout=5) as response:
        assert response.status == 201
        created = json.loads(response.read().decode("utf-8"))["scenario"]

    assert created["valid"] is True
    assert created["events"] == 2
    assert created["file"] == "generated-order-scenario.yaml"
    scenario = load_scenario(tmp_path / created["file"])
    assert scenario["name"] == payload["name"]
    assert [event["id"] for event in scenario["events"]] == ["order.created", "order.paid"]
    assert [event["event_id"] for event in scenario["events"]] == ["evt_generated_order_001", "evt_generated_paid_002"]
    assert scenario["events"][0]["payload"] == payload["events"][0]["payload"]
    assert scenario["events"][0]["expect_status"] == [201]
    assert scenario["events"][0]["expect_json"] == {"accepted": True}
    assert scenario["events"][1]["expect_status"] == [200, 202]
    assert scenario["delivery"]["order"] == "reverse"
    assert scenario["delivery"]["duplicate_count"] == 1
    assert scenario["delivery"]["delay_ms"] == 15
    assert scenario["delivery"]["timeout_ms"] == 3000
    assert scenario["delivery"]["concurrency"] == 2
    assert scenario["retry"]["max_attempts"] == 2
    assert scenario["retry"]["backoff_ms"] == 25

    original_path = tmp_path / "generated-order-scenario.yaml"
    original_bytes = original_path.read_bytes()
    with urlopen(request(), timeout=5) as response:
        assert response.status == 201
        second_created = json.loads(response.read().decode("utf-8"))["scenario"]

    assert second_created["valid"] is True
    assert second_created["name_adjusted"] is True
    assert second_created["name"] == "Generated order scenario (copy 2)"
    assert second_created["file"] == "generated-order-scenario-copy-2.yaml"
    assert original_path.read_bytes() == original_bytes
    second_scenario = load_scenario(tmp_path / second_created["file"])
    assert second_scenario["name"] == "Generated order scenario (copy 2)"
    assert len(list(tmp_path.glob("*.yaml"))) == 2

    with urlopen(request(), timeout=5) as response:
        third_created = json.loads(response.read().decode("utf-8"))["scenario"]
    assert third_created["name"] == "Generated order scenario (copy 3)"
    assert third_created["file"] == "generated-order-scenario-copy-3.yaml"
    assert original_path.read_bytes() == original_bytes
    assert len(list(tmp_path.glob("*.yaml"))) == 3


def test_local_ui_creates_signature_and_business_state_verification_scenario(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    payload = {
        "name": "Signed and verified webhook",
        "events": [{
            "id": "payment.succeeded",
            "event_id": "evt_signed_payment_001",
            "payload": {"payment_id": "pay_demo_001"},
            "expect_status": [200],
        }],
        "delivery": {
            "signature": "valid",
            "signature_provider": "stripe",
            "signature_timestamp_offset_seconds": -30,
        },
        "max_attempts": 2,
        "backoff_ms": 50,
        "verify": {
            "url": "http://127.0.0.1:8000/__hookstorm/state",
            "expect_status": [200, 202],
            "expect_json": {"processed_events": 1},
            "timeout_ms": 2500,
            "auth": {"type": "bearer", "token_env": "HOOKSTORM_VERIFY_TOKEN"},
        },
    }
    request = Request(
        base_url + "/api/scenarios",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        assert response.status == 201
        created = json.loads(response.read().decode("utf-8"))["scenario"]

    scenario = load_scenario(tmp_path / created["file"])
    assert scenario["delivery"]["signature"] == "valid"
    assert scenario["delivery"]["signature_provider"] == "stripe"
    assert scenario["delivery"]["signature_timestamp_offset_seconds"] == -30
    assert scenario["verify"] == {
        "url": "http://127.0.0.1:8000/__hookstorm/state",
        "expect_status": [200, 202],
        "expect_json": {"processed_events": 1},
        "timeout_ms": 2500,
        "auth": {"type": "bearer", "token_env": "HOOKSTORM_VERIFY_TOKEN"},
    }
    saved_text = (tmp_path / created["file"]).read_text(encoding="utf-8")
    assert "HOOKSTORM_VERIFY_TOKEN" in saved_text
    assert "actual-secret-value" not in saved_text


def test_local_ui_builder_accepts_all_json_payload_value_types(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
    assert "function parseJsonValue(value, label)" in html
    assert 'payload: parseJsonValue(field("payload")' in html

    payload_values = [
        {"object": True},
        ["array", 2, False],
        "plain text",
        42,
        None,
    ]
    payload = {
        "name": "JSON value payloads",
        "events": [
            {
                "id": f"test.payload.{index}",
                "event_id": f"evt_payload_value_{index:03d}",
                "payload": value,
                "expect_status": [200],
            }
            for index, value in enumerate(payload_values, start=1)
        ],
    }
    request = Request(
        base_url + "/api/scenarios",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        assert response.status == 201
        created = json.loads(response.read().decode("utf-8"))["scenario"]

    scenario = load_scenario(tmp_path / created["file"])
    assert [event["payload"] for event in scenario["events"]] == payload_values


def test_local_ui_rejects_invalid_scenario_without_creating_a_file(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/scenarios",
        data=json.dumps({
            "name": "Invalid retry scenario",
            "event_type": "order.created",
            "event_id": "evt_invalid_001",
            "event_payload": {"ok": True},
            "expect_status": 200,
            "max_attempts": 11,
            "backoff_ms": 0,
        }).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )

    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400
    assert list(tmp_path.glob("*.yaml")) == []


@pytest.mark.parametrize(
    ("route", "function_name", "expected_error"),
    [
        (
            "/api/runs",
            "list_runs",
            "Local run history is unavailable. Check the history database and file permissions, then try again.",
        ),
        (
            "/api/investigations",
            "list_investigations",
            "Local investigation history is unavailable. Check the history database and file permissions, then try again.",
        ),
        (
            "/api/recurring-findings",
            "recurring_investigation_findings",
            "Recurring findings could not be loaded from local history. Check the history database and file permissions, then try again.",
        ),
    ],
)
def test_local_ui_history_api_does_not_expose_database_errors(
    ui_server, monkeypatch, route: str, function_name: str, expected_error: str
) -> None:
    _server, base_url = ui_server
    private_detail = "/private/hookstorm/history.sqlite3: database is locked"

    def fail_history_read(*_args, **_kwargs):
        raise HistoryError(f"Cannot read local history: {private_detail}")

    monkeypatch.setattr(f"hookstorm.ui.{function_name}", fail_history_read)

    with pytest.raises(HTTPError) as error:
        urlopen(base_url + route, timeout=5)

    assert error.value.code == 500
    response = json.loads(error.value.read().decode("utf-8"))
    assert response == {"error": expected_error}
    assert private_detail not in json.dumps(response)
    assert "/private/hookstorm/" not in json.dumps(response)


def test_local_ui_run_history_save_error_does_not_expose_database_details(
    ui_server, tmp_path, monkeypatch
) -> None:
    _write_scenario(tmp_path)
    server, base_url = ui_server
    private_detail = "/private/hookstorm/history.sqlite3: disk I/O error"

    async def fake_run_scenario(*_args, **_kwargs):
        return {"run_id": "run_history_save_error"}

    def fail_history_save(*_args, **_kwargs):
        raise HistoryError(f"Cannot save run to HookStorm history: {private_detail}")

    monkeypatch.setattr("hookstorm.ui.run_scenario", fake_run_scenario)
    monkeypatch.setattr("hookstorm.ui.save_run", fail_history_save)
    request = Request(
        base_url + "/api/runs",
        data=json.dumps(
            {"scenario": "local.yaml", "target": "http://127.0.0.1:8000/webhook"}
        ).encode("utf-8"),
        headers={
            "Origin": f"http://127.0.0.1:{server.server_port}",
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )

    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)

    assert error.value.code == 500
    response = json.loads(error.value.read().decode("utf-8"))
    assert response == {
        "error": (
            "The run finished, but its result could not be saved to local history. "
            "Check the history database and file permissions, then inspect receiver "
            "state before retrying."
        )
    }
    assert private_detail not in json.dumps(response)


def test_local_ui_investigation_compare_rejects_same_report_before_storage(
    ui_server
) -> None:
    server, base_url = ui_server
    request = Request(
        base_url + "/api/investigations/compare",
        data=json.dumps(
            {"baseline_id": "same_report", "current_id": "same_report"}
        ).encode("utf-8"),
        headers={
            "Origin": f"http://127.0.0.1:{server.server_port}",
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )

    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)

    assert error.value.code == 400
    response = json.loads(error.value.read().decode("utf-8"))
    assert response == {"error": "Choose two different investigations to compare."}


def test_local_ui_investigation_compare_error_does_not_expose_database_details(
    ui_server, monkeypatch
) -> None:
    server, base_url = ui_server
    private_detail = "/private/hookstorm/history.sqlite3: database is malformed"

    def fail_compare(*_args, **_kwargs):
        raise HistoryError(f"Cannot read HookStorm history: {private_detail}")

    monkeypatch.setattr("hookstorm.ui.compare_investigations", fail_compare)
    request = Request(
        base_url + "/api/investigations/compare",
        data=json.dumps(
            {"baseline_id": "baseline_001", "current_id": "current_001"}
        ).encode("utf-8"),
        headers={
            "Origin": f"http://127.0.0.1:{server.server_port}",
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )

    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)

    assert error.value.code == 500
    response = json.loads(error.value.read().decode("utf-8"))
    assert response == {
        "error": (
            "The selected investigations could not be compared because local history "
            "is unavailable. Check the history database and file permissions, then try again."
        )
    }
    assert private_detail not in json.dumps(response)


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


def test_local_ui_verification_failures_include_conservative_next_steps(ui_server) -> None:
    _, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200

    assert "function verificationGuidance(verification)" in html
    assert "verification.expected_status === false" in html
    assert "verification.expected_json === false" in html
    assert "status === 401 || status === 403" in html
    assert "status === 404" in html
    assert "status === 429" in html
    assert "error.includes(\"timed out\")" in html
    assert "if (!verify.passed)" in html
    assert "Endpoint проверки не найден." in html
    assert "Ответ не совпал с ожидаемым состоянием приёмника." in html
    assert "Проверка выполняется только для чтения и не меняет состояние приёмника." in html


def test_local_ui_preflight_failures_include_contextual_next_steps(ui_server) -> None:
    _, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200

    assert "function preflightGuidance(check)" in html
    assert 'label === "Scenario" && status === "FAIL"' in html
    assert 'label === "Target" && status === "FAIL"' in html
    assert 'label === "Target URL" && status === "WARN"' in html
    assert 'label === "Signing secret" && status === "FAIL"' in html
    assert 'label === "Verification target" && status === "FAIL"' in html
    assert 'label === "Verification auth" && status === "FAIL"' in html
    assert 'label === "Network" && status === "FAIL"' in html
    assert 'label === "Network" && status === "WARN"' in html
    assert 'label === "Network" && status === "INFO"' in html
    assert "preflightGuidance(check)" in html
    assert 'return "Review the environment variable named in this check and confirm it contains a valid secret for the selected signing provider.' in html
    assert 'return "Review the verification auth type, transport requirements and environment variable named in this check.' in html
    assert "preflight-next-step" in html
    assert "Suggested next step" in html
    assert "Следующий шаг" in html
    assert "Не помещайте учётные данные в URL." in html
    assert "не вставляйте секрет в сценарий." in html
    assert "valid secret for the selected signing provider" in html
    assert "verification auth type, transport requirements" in html
    assert "корректный секрет для выбранного провайдера подписи" in html
    assert "тип авторизации verification" in html
    assert "does not contact the verification endpoint" in html


def test_local_ui_first_run_lifecycle_preview_save_preflight_run_history_report(
    ui_server, tmp_path, receiver
) -> None:
    server, base_url = ui_server
    target, _state = receiver
    origin = f"http://127.0.0.1:{server.server_port}"
    headers = {
        "Origin": origin,
        "Content-Type": "application/json",
        "X-HookStorm-Request": "1",
    }
    scenario_payload = {
        "name": "First run lifecycle scenario",
        "events": [{
            "id": "order.created",
            "event_id": "evt_first_run_lifecycle_001",
            "payload": {"order_id": "demo-001", "private_note": "must-not-appear-in-report"},
            "expect_status": [200],
        }],
        "max_attempts": 1,
        "backoff_ms": 0,
    }

    def post(path: str, payload: dict):
        return Request(
            base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )

    # Preview is the first-run validation step and must not persist a file.
    with urlopen(post("/api/scenarios/preview", scenario_payload), timeout=5) as response:
        preview = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
    assert preview["valid"] is True
    assert "evt_first_run_lifecycle_001" in preview["yaml"]
    assert list(tmp_path.glob("*.yaml")) == []

    # Save the validated scenario as a new local file.
    with urlopen(post("/api/scenarios", scenario_payload), timeout=5) as response:
        saved = json.loads(response.read().decode("utf-8"))["scenario"]
        assert response.status == 201
    scenario_file = saved["file"]
    assert saved["valid"] is True
    assert (tmp_path / scenario_file).is_file()

    # Preflight checks that the saved scenario can reach the local receiver.
    with urlopen(
        post("/api/preflight", {"scenario": scenario_file, "target": target + "/nested"}),
        timeout=5,
    ) as response:
        preflight = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
    assert preflight["ready"] is True
    assert preflight["reachable"] is True

    # Execute through the existing core runner, then verify history and report export.
    with urlopen(
        post("/api/runs", {"scenario": scenario_file, "target": target + "/nested"}),
        timeout=10,
    ) as response:
        run = json.loads(response.read().decode("utf-8"))["run"]
        assert response.status == 201
    assert run["summary"]["success"] is True
    assert run["summary"]["total_deliveries"] == 1
    run_id = run["run_id"]

    with urlopen(base_url + "/api/runs", timeout=5) as response:
        history = json.loads(response.read().decode("utf-8"))["runs"]
    assert any(item["run_id"] == run_id for item in history)

    with urlopen(base_url + f"/api/runs/{run_id}/report.html", timeout=5) as response:
        report = response.read().decode("utf-8")
        assert response.status == 200
        assert "text/html" in response.headers["Content-Type"]
    assert "First run lifecycle scenario" in report
    assert "Delivery timeline" in report
    assert "must-not-appear-in-report" not in report



def test_local_ui_exposes_live_attempt_progress_during_retry(ui_server, tmp_path, receiver) -> None:
    _write_scenario(tmp_path)
    scenario_path = tmp_path / "local.yaml"
    source = scenario_path.read_text(encoding="utf-8")
    source = source.replace(
        "events:\n",
        "retry:\n  max_attempts: 2\n  backoff_ms: 500\nevents:\n",
    )
    scenario_path.write_text(source, encoding="utf-8")

    server, base_url = ui_server
    target, _state = receiver
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/runs",
        data=json.dumps({"scenario": "local.yaml", "target": target + "/flaky"}).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    outcome = {}

    def execute_run() -> None:
        try:
            with urlopen(request, timeout=5) as response:
                outcome["status"] = response.status
                outcome["body"] = json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # surfaced in the main test thread
            outcome["error"] = exc

    worker = threading.Thread(target=execute_run, daemon=True)
    worker.start()
    observed_retry = False
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and worker.is_alive():
        with urlopen(base_url + "/api/run-progress", timeout=2) as response:
            progress = json.loads(response.read().decode("utf-8"))["progress"]
        latest = progress.get("latest")
        if (
            progress.get("state") == "running"
            and latest is not None
            and latest.get("state") == "retry"
        ):
            observed_retry = True
            assert latest["status_code"] == 503
            assert latest["attempt"] == 1
            assert "payload" not in latest
            assert "headers" not in latest
            break
        time.sleep(0.02)

    worker.join(timeout=5)
    assert not worker.is_alive()
    assert "error" not in outcome
    assert observed_retry
    assert outcome["status"] == 201
    assert outcome["body"]["run"]["summary"]["success"] is True

    with urlopen(base_url + "/api/run-progress", timeout=2) as response:
        final_progress = json.loads(response.read().decode("utf-8"))["progress"]
    assert final_progress["state"] == "completed"
    assert final_progress["attempt_count"] == 2
    assert final_progress["completed_deliveries"] == 1


def test_local_ui_preflight_confirms_a_listening_loopback_receiver(ui_server, receiver):
    server, base_url = ui_server
    target, _state = receiver
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": target + "/webhook"}).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        result = json.loads(response.read().decode("utf-8"))
    assert response.status == 200
    assert result["reachable"] is True



def test_local_ui_preflight_returns_doctor_checks_for_selected_scenario(ui_server, receiver, tmp_path):
    _write_scenario(tmp_path)
    server, base_url = ui_server
    target, _state = receiver
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": target + "/webhook", "scenario": "local.yaml"}).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        result = json.loads(response.read().decode("utf-8"))
    assert response.status == 200
    assert result["command"] == "doctor"
    assert result["status"] == "READY"
    assert result["ready"] is True
    assert result["network"] == {"mode": "connect", "requested": True, "performed": True}
    assert result["reachable"] is True
    assert {check["label"] for check in result["checks"]} >= {
        "Scenario", "Target", "Signing secret", "Verification target", "Verification auth", "Network"
    }


def test_local_ui_preflight_rejects_remote_hosts_and_reports_unavailable_receiver(ui_server):
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    headers = {
        "Origin": origin,
        "Content-Type": "application/json",
        "X-HookStorm-Request": "1",
    }

    malformed_host = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://[invalid/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as host_error:
        urlopen(malformed_host, timeout=5)
    assert host_error.value.code == 400

    remote = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://example.com/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as remote_error:
        urlopen(remote, timeout=5)
    assert remote_error.value.code == 400
    assert "restricted" in json.loads(remote_error.value.read().decode("utf-8"))["error"]

    invalid_port = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://localhost:invalid/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as port_error:
        urlopen(invalid_port, timeout=5)
    assert port_error.value.code == 400
    assert "invalid port" in json.loads(port_error.value.read().decode("utf-8"))["error"]

    zero_port = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://127.0.0.1:0/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as zero_port_error:
        urlopen(zero_port, timeout=5)
    assert zero_port_error.value.code == 400

    unavailable = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://127.0.0.1:1/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as unavailable_error:
        urlopen(unavailable, timeout=5)
    assert unavailable_error.value.code == 409
    assert "Start your local receiver" in json.loads(
        unavailable_error.value.read().decode("utf-8")
    )["error"]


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


def test_local_ui_exposes_sanitized_read_only_mcp_investigation(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    _write_scenario(tmp_path)
    database = tmp_path / "history.sqlite3"
    result = {
        "schema_version": 1,
        "tool": "HookStorm",
        "version": "0.1.0a1",
        "run_id": "run_ui_investigation_1",
        "scenario": "UI local scenario",
        "started_at": "2026-11-30T12:00:00+00:00",
        "target": "http://127.0.0.1:8000/webhook",
        "duration_ms": 12.0,
        "summary": {
            "total_deliveries": 1,
            "passed": 1,
            "failed": 0,
            "attempts": 1,
            "success": True,
        },
        "deliveries": [
            {
                "event_type": "ping",
                "event_id": "evt_ui_local_001",
                "duplicate_index": 0,
                "passed": True,
                "attempts": [
                    {
                        "attempt": 1,
                        "status_code": 200,
                        "latency_ms": 12.0,
                        "error": None,
                        "expected_status": True,
                        "expected_json": True,
                        "passed": True,
                    }
                ],
            }
        ],
    }
    save_run(result, database)
    calls = []

    def fake_investigator(**kwargs):
        calls.append(kwargs)
        return {
            "event_id": "evt_ui_local_001",
            "read_only": True,
            "investigation_report": {
                "schema_version": 1,
                "event_id": "evt_ui_local_001",
                "status": "unconfirmed",
                "headline": "Receiver cause not confirmed",
                "summary": "Only local history was found.",
                "findings": [],
                "evidence": {
                    "consistency_status": "insufficient_evidence",
                    "local_history": {"matching_runs": 1},
                },
                "limitations": ["No receiver evidence source was configured."],
                "actions": {"recommended_next_steps": ["Add receiver evidence."]},
                "replay": {"status": "blocked"},
            },
            "receiver_evidence": {
                "root_cause": {"confirmed": False, "code": None},
                "evidence_integrity": {"complete": False},
                "source_reports": [],
                "source_evidence": [],
                "matching_record_count": 0,
                "records": [{"payload": "do-not-return-this-record"}],
            },
            "provider_evidence": {
                "provider": "github",
                "source": "github_repository_webhook_delivery_api",
                "status": "observed",
                "complete": True,
                "count": 1,
                "records": [{"payload": "do-not-return-provider-payload", "headers": {"secret": "no"}}],
                "limitations": ["Provider response is not receiver root-cause proof."],
            },
            "local_history": {
                "matching_runs": 1,
                "runs": [
                    {
                        "run_id": "run_ui_investigation_1",
                        "kind": "source_run",
                        "scenario": "UI local scenario",
                        "started_at": "2026-11-30T12:00:00+00:00",
                        "local_correlation": {
                            "status": "confirmed",
                            "scenario_matches_recorded_fingerprint": True,
                            "scenario_event_found": True,
                            "local_delivery_found": True,
                            "local_event": {
                                "event_type": "ping",
                                "passed": True,
                                "attempt_count": 1,
                                "payload": "do-not-return-local-payload",
                            },
                            "secret": "do-not-return-local-secret",
                        },
                    }
                ],
            },
            "source_selection": {"mode": "auto", "selected": []},
            "provider_selection": {"mode": "explicit", "selected": "github"},
            "evidence_consistency": {"status": "insufficient_evidence"},
            "root_cause_explanation": {"status": "unconfirmed"},
            "replay_recommendation": {"status": "blocked", "eligible_for_guarded_replay": False},
            "proof_boundaries": {"receiver_root_cause": "structured receiver evidence only"},
            "timeline": [
                {
                    "timestamp": "2026-11-30T12:00:00Z",
                    "kind": "provider_delivery_attempt",
                    "source": "github_repository_webhook_delivery_api",
                    "event_id": "evt_ui_local_001",
                    "status_code": 500,
                    "body": "do-not-return-body",
                    "headers": {"secret": "do-not-return-header"},
                }
            ],
            "timeline_truncated": False,
        }

    server.investigation_tool = fake_investigator
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/investigations",
        data=json.dumps(
            {
                "event_id": "evt_ui_local_001",
                "run_id": "run_ui_investigation_1",
                "scenario": "local.yaml",
                "start": "2026-11-30T00:00:00Z",
                "end": "2026-11-30T23:59:59Z",
                "sources": ["jsonl", "otel"],
                "provider_source": "shopify",
                "shopify_since": "6h",
                "shopify_until": "2h",
                "shopify_status": "any",
                "investigation_template": "timeout",
            }
        ).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        assert response.status == 200
        document = json.loads(response.read().decode("utf-8"))

    investigation = document["investigation"]
    assert investigation["read_only"] is True
    assert investigation["investigation_report"]["status"] == "unconfirmed"
    assert investigation["timeline"][0]["kind"] == "provider_delivery_attempt"
    assert investigation["correlation_graph"]["anchor_event_id"] == "evt_ui_local_001"
    assert investigation["correlation_graph"]["nodes"][0]["type"] == "event_id"
    assert investigation["correlation_graph"]["read_only"] is True
    assert calls[0]["investigation_template"] == "timeout"
    assert "do-not-return-this-record" not in json.dumps(investigation)
    assert "do-not-return-provider-payload" not in json.dumps(investigation)
    assert "do-not-return-body" not in json.dumps(investigation)
    assert "do-not-return-header" not in json.dumps(investigation)
    assert "do-not-return-local-payload" not in json.dumps(investigation)
    assert "do-not-return-local-secret" not in json.dumps(investigation)
    assert investigation["local_history"]["runs"][0]["local_correlation"]["status"] == "confirmed"
    assert investigation["local_history"]["runs"][0]["local_correlation"]["local_event"] == {
        "event_type": "ping",
        "passed": True,
        "attempt_count": 1,
    }
    assert len(calls) == 1
    assert calls[0]["event_id"] == "evt_ui_local_001"
    assert calls[0]["run_id"] == "run_ui_investigation_1"
    assert calls[0]["scenario_path"] == "local.yaml"
    assert calls[0]["sources"] == ["jsonl", "otel"]
    assert calls[0]["provider_source"] == "shopify"
    assert calls[0]["shopify_since"] == "6h"
    assert calls[0]["shopify_until"] == "2h"
    assert calls[0]["shopify_status"] is None
    assert calls[0]["provider_source"] == "shopify"

    with urlopen(base_url + "/api/investigations", timeout=5) as response:
        saved = json.loads(response.read().decode("utf-8"))["investigations"]
    assert len(saved) == 1
    investigation_id = saved[0]["investigation_id"]
    assert len(investigation_id) == 32
    with urlopen(base_url + "/api/investigations/" + investigation_id, timeout=5) as response:
        reopened = json.loads(response.read().decode("utf-8"))
    assert reopened["investigation"]["event_id"] == "evt_ui_local_001"
    assert reopened["investigation"]["correlation_graph"]["anchor_event_id"] == "evt_ui_local_001"

    compare_request = Request(
        base_url + "/api/investigations/compare",
        data=json.dumps({
            "baseline_id": investigation_id,
            "current_id": "0" * 32,
        }).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with pytest.raises(HTTPError) as compare_error:
        urlopen(compare_request, timeout=5)
    assert compare_error.value.code == 400
    with urlopen(base_url + "/api/recurring-findings", timeout=5) as response:
        recurring = json.loads(response.read().decode("utf-8"))
    assert recurring["scanned_investigations"] == 1


def test_local_ui_compares_two_saved_investigations(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    database = tmp_path / "history.sqlite3"

    def snapshot(status: str, finding: str) -> dict:
        return {
            "event_id": "evt_ui_compare",
            "read_only": True,
            "investigation_report": {
                "status": status,
                "evidence": {"consistency_status": status},
                "findings": [{"id": finding, "title": finding}],
            },
            "receiver_evidence": {
                "matching_record_count": 1 if status == "confirmed" else 0,
                "evidence_integrity": {"complete": status == "confirmed"},
            },
            "timeline": [{"kind": "receiver"}] if status == "confirmed" else [],
        }

    baseline_id = save_investigation(snapshot("incomplete", "receiver_missing"), database)
    current_id = save_investigation(snapshot("confirmed", "receiver_verified"), database)
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/investigations/compare",
        data=json.dumps({
            "baseline_id": baseline_id,
            "current_id": current_id,
        }).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        comparison = json.loads(response.read().decode("utf-8"))["comparison"]

    assert comparison["baseline_status"] == "incomplete"
    assert comparison["current_status"] == "confirmed"
    assert comparison["new_findings"] == ["receiver_verified"]
    assert comparison["resolved_findings"] == ["receiver_missing"]


@pytest.mark.parametrize(
    ("route", "function_name", "missing_message", "unavailable_message"),
    [
        (
            "/api/investigations/investigation_missing",
            "get_investigation",
            "Investigation not found in local history.",
            "The saved investigation could not be loaded because local history is unavailable. Check the history database and file permissions, then try again.",
        ),
        (
            "/api/runs/run_missing",
            "get_run",
            "Run not found in local history.",
            "Local run history is unavailable. Check the history database and file permissions, then try again.",
        ),
        (
            "/api/runs/run_missing/report.html",
            "get_run",
            "Run not found in local history.",
            "The report could not be generated because local run history is unavailable. Check the history database and file permissions, then try again.",
        ),
    ],
)
@pytest.mark.parametrize(
    ("failure", "expected_status"),
    [
        ("missing", 404),
        ("storage", 500),
    ],
)
def test_local_ui_single_history_reads_distinguish_missing_from_storage_errors(
    ui_server,
    monkeypatch,
    route: str,
    function_name: str,
    missing_message: str,
    unavailable_message: str,
    failure: str,
    expected_status: int,
) -> None:
    _server, base_url = ui_server
    private_detail = "/private/hookstorm/history.sqlite3: database is locked"

    def fail_history_read(*_args, **_kwargs):
        if failure == "missing":
            raise HistoryError(missing_message.removesuffix("."))
        raise HistoryError(f"Cannot read local history: {private_detail}")

    monkeypatch.setattr(f"hookstorm.ui.{function_name}", fail_history_read)

    with pytest.raises(HTTPError) as error:
        urlopen(base_url + route, timeout=5)

    assert error.value.code == expected_status
    response = json.loads(error.value.read().decode("utf-8"))
    expected = (
        missing_message
        if failure == "missing"
        else unavailable_message
    )
    assert response == {"error": expected}
    assert private_detail not in json.dumps(response)
    assert "/private/hookstorm/" not in json.dumps(response)


def test_local_ui_invalid_saved_investigation_id_remains_not_found(ui_server) -> None:
    _, base_url = ui_server

    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/api/investigations/not-a-valid-id", timeout=5)

    assert error.value.code == 404
    response = json.loads(error.value.read().decode("utf-8"))
    assert response == {"error": "Investigation not found in local history."}


def test_local_ui_downloads_sanitized_run_reports(ui_server, tmp_path) -> None:
    _write_scenario(tmp_path)
    _, base_url = ui_server
    database = tmp_path / "history.sqlite3"
    result = {
        "schema_version": 1,
        "tool": "HookStorm",
        "version": "0.1.0a1",
        "run_id": "run_ui_report_001",
        "scenario": "UI report scenario",
        "started_at": "2026-12-01T10:00:00+00:00",
        "target": "http://127.0.0.1:8000/webhook",
        "duration_ms": 15.0,
        "summary": {
            "total_deliveries": 1,
            "passed": 1,
            "failed": 0,
            "attempts": 1,
            "success": True,
        },
        "deliveries": [
            {
                "event_type": "order.created",
                "event_id": "evt_report_001",
                "duplicate_index": 0,
                "passed": True,
                "payload": {"secret": "must-not-be-exported"},
                "attempts": [
                    {
                        "attempt": 1,
                        "status_code": 200,
                        "latency_ms": 15.0,
                        "elapsed_ms": 0.0,
                        "error": None,
                        "expected_status": True,
                        "expected_json": True,
                        "passed": True,
                        "request_headers": {"Authorization": "Bearer must-not-be-exported"},
                    }
                ],
            }
        ],
    }
    save_run(result, database)

    expected = {
        "html": ("text/html", ".html", "Delivery timeline"),
        "json": ("application/json", ".json", "evt_report_001"),
        "junit": ("application/xml", ".xml", "testsuite"),
    }
    for report_format, (content_type, extension, marker) in expected.items():
        with urlopen(
            base_url + f"/api/runs/run_ui_report_001/report.{report_format}",
            timeout=5,
        ) as response:
            body = response.read().decode("utf-8")
            assert response.status == 200
            assert content_type in response.headers["Content-Type"]
            assert response.headers["Content-Disposition"].endswith(
                f'hookstorm-run_ui_report_001{extension}"'
            )
            assert marker in body
            assert "must-not-be-exported" not in body

    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/api/runs/run_ui_report_001/report.pdf", timeout=5)
    assert error.value.code == 400

    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/api/runs/missing_run/report.html", timeout=5)
    assert error.value.code == 404


def _scenario_request(base_url: str, origin: str, path: str, payload: dict):
    return Request(
        base_url + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Origin": origin, "Content-Type": "application/json", "X-HookStorm-Request": "1"},
    )


def test_local_ui_yaml_editor_requires_a_fresh_preview_before_saving(ui_server) -> None:
    _, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200

    assert 'id="yaml-editor-save" type="button" disabled' in html
    assert "let lastYamlPreview = null;" in html
    assert html.count('addEventListener("input", invalidateYamlPreview)') == 2
    assert 'yamlEditorRequest("/api/scenarios/import/preview", {preview: true})' in html
    assert 'lastYamlPreview.source !== $("yaml-editor-source").value' in html
    assert 'lastYamlPreview.filename !== $("yaml-editor-filename").value' in html
    assert 'source === $("yaml-editor-source").value' in html
    assert 'filename === $("yaml-editor-filename").value' in html
    assert 'box.setAttribute("aria-live", kind === "error" ? "assertive" : "polite")' in html
    assert "Changes detected. Validate and preview again before saving." in html
    assert "Обнаружены изменения. Перед сохранением снова проверьте YAML и просмотрите результат." in html


def test_local_ui_loads_yaml_and_imports_validated_copy_without_overwriting(ui_server, tmp_path) -> None:
    _write_scenario(tmp_path, "original.yaml")
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    with urlopen(base_url + "/api/scenarios/original.yaml", timeout=5) as response:
        loaded = json.loads(response.read().decode("utf-8"))
    assert loaded["file"] == "original.yaml"
    assert "name: UI local scenario" in loaded["yaml"]

    source = """version: 1
name: Imported advanced scenario
description: Keep all supported options
run_timeout_ms: 180000
delivery:
  order: reverse
  duplicate_count: 2
  delay_ms: 25
  concurrency: 3
retry:
  max_attempts: 4
  backoff_ms: 250
  jitter: full
  jitter_seed: 17
verify:
  url: http://127.0.0.1:8000/state
  expect_status: [200]
  expect_json: {status: ready}
events:
  - id: order.updated
    event_id: evt_import_001
    payload: {order_id: demo}
    expect_status: [200, 202]
"""
    preview_request = _scenario_request(base_url, origin, "/api/scenarios/import/preview", {"yaml": source})
    with urlopen(preview_request, timeout=5) as response:
        preview = json.loads(response.read().decode("utf-8"))
    assert preview["valid"] is True
    assert "jitter_seed: 17" in preview["yaml"]
    assert "duplicate_count: 2" in preview["yaml"]
    assert sorted(p.name for p in tmp_path.glob("*.yaml")) == ["original.yaml"]

    save_request = _scenario_request(base_url, origin, "/api/scenarios/import", {"yaml": source})
    with urlopen(save_request, timeout=5) as response:
        saved = json.loads(response.read().decode("utf-8"))
        assert response.status == 201
    assert saved["scenario"]["file"] == "imported-advanced-scenario-copy.yaml"
    assert load_scenario(tmp_path / "imported-advanced-scenario-copy.yaml")["retry"]["jitter_seed"] == 17
    assert load_scenario(tmp_path / "original.yaml")["name"] == "UI local scenario"


def test_local_ui_yaml_import_accepts_explicit_safe_filename_and_rejects_collisions(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    source = """version: 1
name: Named import
events:
  - id: ping
    event_id: evt_named_import
    payload: {ok: true}
    expect_status: [200]
"""
    request = _scenario_request(
        base_url, origin, "/api/scenarios/import",
        {"yaml": source, "filename": "team-smoke-test.yml"},
    )
    with urlopen(request, timeout=5) as response:
        saved = json.loads(response.read().decode("utf-8"))
        assert response.status == 201
    assert saved["scenario"]["file"] == "team-smoke-test.yml"
    assert (tmp_path / "team-smoke-test.yml").is_file()

    duplicate = _scenario_request(
        base_url, origin, "/api/scenarios/import",
        {"yaml": source, "filename": "team-smoke-test.yml"},
    )
    with pytest.raises(HTTPError) as error:
        urlopen(duplicate, timeout=5)
    assert error.value.code == 409
    assert load_scenario(tmp_path / "team-smoke-test.yml")["name"] == "Named import"


@pytest.mark.parametrize("filename", ["../outside.yaml", "nested/file.yaml", "bad name.yaml", "missing-extension"])
def test_local_ui_yaml_import_rejects_unsafe_explicit_filename(ui_server, filename) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    source = """version: 1
name: Unsafe filename
events:
  - id: ping
    event_id: evt_unsafe_filename
    payload: {ok: true}
    expect_status: [200]
"""
    request = _scenario_request(
        base_url, origin, "/api/scenarios/import",
        {"yaml": source, "filename": filename},
    )
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400


def test_local_ui_yaml_import_rejects_unknown_fields_and_path_traversal(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    bad = "version: 1\nname: Invalid\nevents: []\nunknown_option: true\n"
    request = _scenario_request(base_url, origin, "/api/scenarios/import/preview", {"yaml": bad})
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400
    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/api/scenarios/../outside.yaml", timeout=5)
    assert error.value.code in {400, 404}


def test_local_ui_yaml_import_rejects_oversized_source(ui_server) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/scenarios/import/preview",
        data=b"{}",
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
            "Content-Length": str(256 * 1024 + 1),
        },
    )
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 413



def test_local_ui_yaml_import_rejects_remote_verification_url(ui_server) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    source = """version: 1
name: Remote verification blocked
verify:
  url: https://example.com/state
  expect_status: [200]
  expect_json: {status: ready}
events:
  - id: ping
    event_id: evt_remote_verify
    payload: {ok: true}
    expect_status: [200]
"""
    request = _scenario_request(base_url, origin, "/api/scenarios/import/preview", {"yaml": source})
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400



def test_local_ui_yaml_import_rejects_duplicate_mapping_keys(ui_server) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    source = """version: 1
name: Duplicate key scenario
name: Overridden name
events:
  - id: ping
    event_id: evt_duplicate_key
    payload: {ok: true}
    expect_status: [200]
"""
    request = _scenario_request(base_url, origin, "/api/scenarios/import/preview", {"yaml": source})
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400



def test_local_ui_language_and_accessibility_contract(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    assert '<html lang="en">' in html
    assert 'document.documentElement.lang = activeLanguage' in html
    assert 'toggle.setAttribute("aria-pressed", String(activeLanguage === "ru"))' in html
    assert 'aria-label="Switch language to Russian"' in html
    assert ':focus-visible {' in html
    assert 'outline-offset: 3px' in html
    assert '@media (max-width: 700px)' in html
    assert '@media (max-width: 380px)' in html
    assert '.header-actions { width: 100%' in html


def test_command_palette_search_supports_current_language_and_focuses_page(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    assert '<h1 id="page-title" tabindex="-1">' in html
    assert 'function navigateFromCommandPalette(page)' in html
    assert 'action:()=>navigateFromCommandPalette("start")' in html
    assert 'localizeText(item.label)' in html
    assert 'keywords:"home dashboard главная домой старт"' in html


def test_scenario_builder_fields_have_associated_labels_and_help(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    for field in ("event-type", "event-id", "expect-status", "payload", "headers", "expect-json"):
        field_id = f"scenario-builder-event-initial-{field}"
        assert f'<label for="{field_id}">' in html
        assert f'id="{field_id}"' in html

    assert 'aria-describedby="scenario-builder-event-initial-event-id-help scenario-builder-event-initial-event-id-unique-help"' in html
    assert "input.id = card.id + \"-\" + field;" in html
    assert "label.htmlFor = input.id;" in html
    assert 'input.setAttribute("aria-describedby", hint.id)' in html
    assert "const focusNewEvent = initial == null;" in html
    assert 'if (focusNewEvent) card.querySelector(\'[data-field="event-type"]\').focus();' in html
    assert 'payloadLabel.htmlFor = payload.id;' in html
    assert 'headersLabel.htmlFor = headers.id;' in html
    assert 'expectedLabel.htmlFor = expected.id;' in html


def test_first_run_actions_restore_keyboard_context(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    assert "if (restoreKeyboardFocus && (document.activeElement === document.body || document.activeElement === focusAtPreviewStart)) output.focus();" in html
    assert "if (restoreKeyboardFocus && !fieldFocused && document.activeElement === document.body) button.focus();" in html
    assert "if (restoreKeyboardFocus && (document.activeElement === document.body || document.activeElement === focusAtCheckStart)) button.focus();" in html
    assert "if (restoreKeyboardFocus && !runButton.disabled && (document.activeElement === document.body || document.activeElement === focusAtRunStart)) runButton.focus();" in html
    assert "if (saveCompleted && (document.activeElement === document.body || document.activeElement === focusAtSubmitStart)) scenarioSelect.focus();" in html
    assert "scenarioSelect.value = created.scenario.file;" in html
    assert "updateSetupChecklist();" in html


def test_local_ui_dynamic_status_regions_are_announced(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    assert 'role="status" aria-live="polite"' in html
    assert 'toast.setAttribute("role",isError?"alert":"status")' in html
    assert 'toast.setAttribute("aria-live",isError?"assertive":"polite")' in html
    assert 'aria-relevant="additions"' in html


def test_investigation_render_displays_unknowns_and_contradictions_with_evidence_refs(tmp_path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable for the investigation rendering check")

    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    script_start = html.index("<script>") + len("<script>")
    script_end = html.index("</script>", script_start)
    script = html[script_start:script_end]
    function_start = script.index("function renderInvestigation(data) {")
    function_end = script.index("\n    function setDefaultInvestigationWindow", function_start)
    render_source = script[function_start:function_end]

    harness = """
const assert = require("node:assert/strict");
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.attributes = {}; }
  appendChild(child) { this.children.push(child); return child; }
  append(...children) { for (const child of children) this.appendChild(child); }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener() {}
  get textContent() { return this.children.map((child) => String(child.textContent || "")).join(""); }
}
const document = {
  createElement: (tag) => new Element(tag),
  createTextNode: (value) => ({nodeValue: String(value), get textContent() { return this.nodeValue; }}),
};
const originalTextNodes = new WeakMap();
const investigationResult = new Element("div");
function localizeText(value) { return String(value); }
function node(tag, className, value) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (value !== undefined) {
    const textNode = document.createTextNode(String(value));
    originalTextNodes.set(textNode, String(value));
    textNode.nodeValue = localizeText(value);
    element.appendChild(textNode);
  }
  return element;
}
function appendTextCard(parent, heading, body, className) {
  const card = node("section", className || "evidence-card");
  card.appendChild(node("h4", "", heading));
  if (body !== undefined && body !== null && body !== "") card.appendChild(node("p", "", body));
  parent.appendChild(card);
  return card;
}
function safeExportName(value) { return String(value || "event"); }
function downloadInvestigationFile() {}
"""
    scenario = """
const data = {
  event_id: "evt_ui_report",
  read_only: true,
  receiver_evidence: {root_cause: {confirmed: false}, evidence_integrity: {complete: false}, source_reports: []},
  local_history: {runs: [], matching_runs: 0},
  source_selection: {},
  provider_selection: {},
  timeline: [],
  investigation_report: {
    event_id: "evt_ui_report",
    status: "incomplete",
    headline: "Evidence review",
    summary: "Review available evidence.",
    evidence: {},
    findings: [],
    unknowns: [{
      id: "provider_delivery",
      detail: "Provider delivery identity could not be verified.",
      evidence_refs: ["provider_evidence"]
    }],
    root_cause: {conflicts: [{
      id: "receiver_sources_disagree_on_cause",
      scope: "receiver_root_cause",
      sources: ["jsonl", "otel"],
      detail: "Complete receiver sources reported incompatible failure codes.",
      evidence_refs: ["receiver_evidence.source_evidence[0]", "receiver_evidence.source_evidence[1]"]
    }]},
    limitations: [],
    actions: {recommended_next_steps: []}
  }
};
renderInvestigation(data);
function descendants(root) {
  return [root, ...root.children.flatMap((child) => child && child.children ? descendants(child) : [])];
}
let all = descendants(investigationResult);
const unknownList = all.find((item) => item.attributes["aria-label"] === "Unknowns");
const contradictionList = all.find((item) => item.attributes["aria-label"] === "Contradictions");
assert.ok(unknownList, "Unknowns must be exposed as an accessible list");
assert.ok(contradictionList, "Contradictions must be exposed as an accessible list");
assert.equal(unknownList.attributes.role, "list");
assert.equal(contradictionList.attributes.role, "list");
assert.ok(unknownList.children.some((item) => item.attributes.role === "listitem"));
assert.ok(contradictionList.children.some((item) => item.attributes.role === "listitem"));
let renderedText = investigationResult.textContent;
assert.match(renderedText, /Provider delivery identity could not be verified/);
assert.match(renderedText, /provider_evidence/);
assert.match(renderedText, /Complete receiver sources reported incompatible failure codes/);
assert.match(renderedText, /receiver_evidence\\.source_evidence\\[1\\]/);

data.investigation_report.unknowns = [];
data.investigation_report.root_cause.conflicts = [];
renderInvestigation(data);
renderedText = investigationResult.textContent;
assert.match(renderedText, /No unknowns were reported\\./);
assert.match(renderedText, /No contradictions were reported\\./);
"""
    script_path = tmp_path / "hookstorm-investigation-rendering.js"
    script_path.write_text(harness + render_source + scenario, encoding="utf-8")
    result = subprocess.run(
        [node, str(script_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_investigation_markdown_export_has_no_ui_rendering_fragments() -> None:
    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    start = html.index("function investigationMarkdown(data) {")
    end = html.index("function renderInvestigation(data) {", start)
    exporter = html[start:end]

    assert exporter.index("const lines = [") < exporter.index("lines.push(")
    assert exporter.count("const graph =") == 1
    assert "investigationResult.appendChild" not in exporter
    assert 'lines.push("", "## Investigation playbook"' in exporter
    assert 'appendList("Unknowns"' in exporter


def test_investigation_markdown_export_excludes_unapproved_raw_fields(tmp_path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable for the investigation export privacy check")

    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    start = html.index("function investigationMarkdown(data) {")
    end = html.index("function renderInvestigation(data) {", start)
    exporter = html[start:end]
    js = "\n".join(
        [
            'const assert = require("node:assert/strict");',
            exporter,
            'const output = investigationMarkdown({',
            '  event_id: "evt_privacy_test", read_only: true, timeline: [',
            '    {kind: "provider_delivery_attempt", timestamp: "2026-12-07T10:00:00Z", body: "RAW_TIMELINE_BODY_SECRET", payload: "RAW_TIMELINE_PAYLOAD_SECRET", headers: {Authorization: "RAW_TIMELINE_HEADER_SECRET"}},',
            '  ],',
            '  receiver_evidence: {matching_record_count: 1, evidence_integrity: {complete: true}, records: [{payload: "RAW_RECEIVER_PAYLOAD_SECRET"}]},',
            '  provider_evidence: {provider: "github", status: "observed", source: "provider_api", records: [{payload: "RAW_PROVIDER_PAYLOAD_SECRET", headers: {secret: "RAW_PROVIDER_HEADER_SECRET"}}]},',
            '  local_history: {runs: [{secret: "RAW_LOCAL_HISTORY_SECRET", payload: "RAW_LOCAL_PAYLOAD_SECRET"}]},',
            '  investigation_report: {event_id: "evt_privacy_test", status: "unconfirmed", headline: "Privacy check", summary: "Only allowlisted evidence metadata is exported.", evidence: {}, findings: [], unknowns: [], limitations: [], actions: {recommended_next_steps: []}},',
            '});',
            'for (const secret of ["RAW_TIMELINE_BODY_SECRET", "RAW_TIMELINE_PAYLOAD_SECRET", "RAW_TIMELINE_HEADER_SECRET", "RAW_RECEIVER_PAYLOAD_SECRET", "RAW_PROVIDER_PAYLOAD_SECRET", "RAW_PROVIDER_HEADER_SECRET", "RAW_LOCAL_HISTORY_SECRET", "RAW_LOCAL_PAYLOAD_SECRET"]) {',
            '  assert.equal(output.includes(secret), false, "Unexpected raw field in Markdown export: " + secret);',
            '}',
            'assert.match(output, /Identity correlation graph/);',
            'assert.match(output, /Unified timeline/);',
        ]
    )
    script_path = tmp_path / "hookstorm-investigation-export-privacy.js"
    script_path.write_text(js, encoding="utf-8")
    result = subprocess.run(
        [node, str(script_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_managed_demo_receiver_starts_runs_and_stops_with_the_local_ui(ui_server, tmp_path):
    _write_scenario(tmp_path)
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"

    with urlopen(base_url + "/api/demo-receiver", timeout=5) as response:
        assert json.loads(response.read().decode("utf-8")) == {"running": False}

    with urlopen(
        _scenario_request(base_url, origin, "/api/demo-receiver/start", {}),
        timeout=5,
    ) as response:
        started = json.loads(response.read().decode("utf-8"))
    assert started["running"] is True
    assert started["host"] == "127.0.0.1"
    assert started["port"] > 0
    assert started["target"] == f"http://127.0.0.1:{started['port']}/webhook"

    with urlopen(
        _scenario_request(
            base_url,
            origin,
            "/api/preflight",
            {"scenario": "local.yaml", "target": started["target"]},
        ),
        timeout=5,
    ) as response:
        preflight = json.loads(response.read().decode("utf-8"))
    assert preflight["ready"] is True
    assert preflight["reachable"] is True

    with urlopen(
        _scenario_request(
            base_url,
            origin,
            "/api/runs",
            {"scenario": "local.yaml", "target": started["target"]},
        ),
        timeout=10,
    ) as response:
        run = json.loads(response.read().decode("utf-8"))["run"]
    assert run["summary"]["success"] is True

    state_request = Request(
        started["target"].rsplit("/webhook", 1)[0] + "/__hookstorm/state",
        headers={"X-HookStorm-Run": run["run_id"]},
    )
    with urlopen(state_request, timeout=5) as response:
        state = json.loads(response.read().decode("utf-8"))
    assert state["processed_events"] == 1

    with urlopen(
        _scenario_request(base_url, origin, "/api/demo-receiver/stop", {}),
        timeout=5,
    ) as response:
        assert json.loads(response.read().decode("utf-8")) == {"running": False}
    with urlopen(base_url + "/api/demo-receiver", timeout=5) as response:
        assert json.loads(response.read().decode("utf-8")) == {"running": False}
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", started["port"]), timeout=0.25)

def test_managed_demo_receiver_is_stopped_when_the_local_ui_server_closes(ui_server):
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    with urlopen(
        _scenario_request(base_url, origin, "/api/demo-receiver/start", {}),
        timeout=5,
    ) as response:
        started = json.loads(response.read().decode("utf-8"))
    port = started["port"]

    server.shutdown()
    server.server_close()

    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=0.25)


def test_local_ui_preflight_confirms_a_listening_loopback_receiver(ui_server, receiver):
    server, base_url = ui_server
    target, _state = receiver
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": target + "/webhook"}).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        result = json.loads(response.read().decode("utf-8"))
    assert response.status == 200
    assert result["reachable"] is True



def test_local_ui_preflight_returns_doctor_checks_for_selected_scenario(ui_server, receiver, tmp_path):
    _write_scenario(tmp_path)
    server, base_url = ui_server
    target, _state = receiver
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": target + "/webhook", "scenario": "local.yaml"}).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        result = json.loads(response.read().decode("utf-8"))
    assert response.status == 200
    assert result["command"] == "doctor"
    assert result["status"] == "READY"
    assert result["ready"] is True
    assert result["network"] == {"mode": "connect", "requested": True, "performed": True}
    assert result["reachable"] is True
    assert {check["label"] for check in result["checks"]} >= {
        "Scenario", "Target", "Signing secret", "Verification target", "Verification auth", "Network"
    }


def test_local_ui_preflight_rejects_remote_hosts_and_reports_unavailable_receiver(ui_server):
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    headers = {
        "Origin": origin,
        "Content-Type": "application/json",
        "X-HookStorm-Request": "1",
    }

    malformed_host = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://[invalid/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as host_error:
        urlopen(malformed_host, timeout=5)
    assert host_error.value.code == 400

    remote = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://example.com/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as remote_error:
        urlopen(remote, timeout=5)
    assert remote_error.value.code == 400
    assert "restricted" in json.loads(remote_error.value.read().decode("utf-8"))["error"]

    invalid_port = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://localhost:invalid/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as port_error:
        urlopen(invalid_port, timeout=5)
    assert port_error.value.code == 400
    assert "invalid port" in json.loads(port_error.value.read().decode("utf-8"))["error"]

    zero_port = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://127.0.0.1:0/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as zero_port_error:
        urlopen(zero_port, timeout=5)
    assert zero_port_error.value.code == 400

    unavailable = Request(
        base_url + "/api/preflight",
        data=json.dumps({"target": "http://127.0.0.1:1/webhook"}).encode("utf-8"),
        headers=headers,
    )
    with pytest.raises(HTTPError) as unavailable_error:
        urlopen(unavailable, timeout=5)
    assert unavailable_error.value.code == 409
    assert "Start your local receiver" in json.loads(
        unavailable_error.value.read().decode("utf-8")
    )["error"]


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


def test_local_ui_exposes_sanitized_read_only_mcp_investigation(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    _write_scenario(tmp_path)
    database = tmp_path / "history.sqlite3"
    result = {
        "schema_version": 1,
        "tool": "HookStorm",
        "version": "0.1.0a1",
        "run_id": "run_ui_investigation_1",
        "scenario": "UI local scenario",
        "started_at": "2026-11-30T12:00:00+00:00",
        "target": "http://127.0.0.1:8000/webhook",
        "duration_ms": 12.0,
        "summary": {
            "total_deliveries": 1,
            "passed": 1,
            "failed": 0,
            "attempts": 1,
            "success": True,
        },
        "deliveries": [
            {
                "event_type": "ping",
                "event_id": "evt_ui_local_001",
                "duplicate_index": 0,
                "passed": True,
                "attempts": [
                    {
                        "attempt": 1,
                        "status_code": 200,
                        "latency_ms": 12.0,
                        "error": None,
                        "expected_status": True,
                        "expected_json": True,
                        "passed": True,
                    }
                ],
            }
        ],
    }
    save_run(result, database)
    calls = []

    def fake_investigator(**kwargs):
        calls.append(kwargs)
        return {
            "event_id": "evt_ui_local_001",
            "read_only": True,
            "investigation_report": {
                "schema_version": 1,
                "event_id": "evt_ui_local_001",
                "status": "unconfirmed",
                "headline": "Receiver cause not confirmed",
                "summary": "Only local history was found.",
                "findings": [],
                "evidence": {
                    "consistency_status": "insufficient_evidence",
                    "local_history": {"matching_runs": 1},
                },
                "limitations": ["No receiver evidence source was configured."],
                "actions": {"recommended_next_steps": ["Add receiver evidence."]},
                "replay": {"status": "blocked"},
            },
            "receiver_evidence": {
                "root_cause": {"confirmed": False, "code": None},
                "evidence_integrity": {"complete": False},
                "source_reports": [],
                "source_evidence": [],
                "matching_record_count": 0,
                "records": [{"payload": "do-not-return-this-record"}],
            },
            "provider_evidence": {
                "provider": "github",
                "source": "github_repository_webhook_delivery_api",
                "status": "observed",
                "complete": True,
                "count": 1,
                "records": [{"payload": "do-not-return-provider-payload", "headers": {"secret": "no"}}],
                "limitations": ["Provider response is not receiver root-cause proof."],
            },
            "local_history": {
                "matching_runs": 1,
                "runs": [
                    {
                        "run_id": "run_ui_investigation_1",
                        "kind": "source_run",
                        "scenario": "UI local scenario",
                        "started_at": "2026-11-30T12:00:00+00:00",
                        "local_correlation": {
                            "status": "confirmed",
                            "scenario_matches_recorded_fingerprint": True,
                            "scenario_event_found": True,
                            "local_delivery_found": True,
                            "local_event": {
                                "event_type": "ping",
                                "passed": True,
                                "attempt_count": 1,
                                "payload": "do-not-return-local-payload",
                            },
                            "secret": "do-not-return-local-secret",
                        },
                    }
                ],
            },
            "source_selection": {"mode": "auto", "selected": []},
            "provider_selection": {"mode": "explicit", "selected": "github"},
            "evidence_consistency": {"status": "insufficient_evidence"},
            "root_cause_explanation": {"status": "unconfirmed"},
            "replay_recommendation": {"status": "blocked", "eligible_for_guarded_replay": False},
            "proof_boundaries": {"receiver_root_cause": "structured receiver evidence only"},
            "timeline": [
                {
                    "timestamp": "2026-11-30T12:00:00Z",
                    "kind": "provider_delivery_attempt",
                    "source": "github_repository_webhook_delivery_api",
                    "event_id": "evt_ui_local_001",
                    "status_code": 500,
                    "body": "do-not-return-body",
                    "headers": {"secret": "do-not-return-header"},
                }
            ],
            "timeline_truncated": False,
        }

    server.investigation_tool = fake_investigator
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/investigations",
        data=json.dumps(
            {
                "event_id": "evt_ui_local_001",
                "run_id": "run_ui_investigation_1",
                "scenario": "local.yaml",
                "start": "2026-11-30T00:00:00Z",
                "end": "2026-11-30T23:59:59Z",
                "sources": ["jsonl", "otel"],
                "provider_source": "shopify",
                "shopify_since": "6h",
                "shopify_until": "2h",
                "shopify_status": "any",
                "investigation_template": "timeout",
            }
        ).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        assert response.status == 200
        document = json.loads(response.read().decode("utf-8"))

    investigation = document["investigation"]
    assert investigation["read_only"] is True
    assert investigation["investigation_report"]["status"] == "unconfirmed"
    assert investigation["timeline"][0]["kind"] == "provider_delivery_attempt"
    assert investigation["correlation_graph"]["anchor_event_id"] == "evt_ui_local_001"
    assert investigation["correlation_graph"]["nodes"][0]["type"] == "event_id"
    assert investigation["correlation_graph"]["read_only"] is True
    assert calls[0]["investigation_template"] == "timeout"
    assert "do-not-return-this-record" not in json.dumps(investigation)
    assert "do-not-return-provider-payload" not in json.dumps(investigation)
    assert "do-not-return-body" not in json.dumps(investigation)
    assert "do-not-return-header" not in json.dumps(investigation)
    assert "do-not-return-local-payload" not in json.dumps(investigation)
    assert "do-not-return-local-secret" not in json.dumps(investigation)
    assert investigation["local_history"]["runs"][0]["local_correlation"]["status"] == "confirmed"
    assert investigation["local_history"]["runs"][0]["local_correlation"]["local_event"] == {
        "event_type": "ping",
        "passed": True,
        "attempt_count": 1,
    }
    assert len(calls) == 1
    assert calls[0]["event_id"] == "evt_ui_local_001"
    assert calls[0]["run_id"] == "run_ui_investigation_1"
    assert calls[0]["scenario_path"] == "local.yaml"
    assert calls[0]["sources"] == ["jsonl", "otel"]
    assert calls[0]["provider_source"] == "shopify"
    assert calls[0]["shopify_since"] == "6h"
    assert calls[0]["shopify_until"] == "2h"
    assert calls[0]["shopify_status"] is None
    assert calls[0]["provider_source"] == "shopify"

    with urlopen(base_url + "/api/investigations", timeout=5) as response:
        saved = json.loads(response.read().decode("utf-8"))["investigations"]
    assert len(saved) == 1
    investigation_id = saved[0]["investigation_id"]
    assert len(investigation_id) == 32
    with urlopen(base_url + "/api/investigations/" + investigation_id, timeout=5) as response:
        reopened = json.loads(response.read().decode("utf-8"))
    assert reopened["investigation"]["event_id"] == "evt_ui_local_001"
    assert reopened["investigation"]["correlation_graph"]["anchor_event_id"] == "evt_ui_local_001"

    compare_request = Request(
        base_url + "/api/investigations/compare",
        data=json.dumps({
            "baseline_id": investigation_id,
            "current_id": "0" * 32,
        }).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with pytest.raises(HTTPError) as compare_error:
        urlopen(compare_request, timeout=5)
    assert compare_error.value.code == 400
    with urlopen(base_url + "/api/recurring-findings", timeout=5) as response:
        recurring = json.loads(response.read().decode("utf-8"))
    assert recurring["scanned_investigations"] == 1


def test_local_ui_compares_two_saved_investigations(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    database = tmp_path / "history.sqlite3"

    def snapshot(status: str, finding: str) -> dict:
        return {
            "event_id": "evt_ui_compare",
            "read_only": True,
            "investigation_report": {
                "status": status,
                "evidence": {"consistency_status": status},
                "findings": [{"id": finding, "title": finding}],
            },
            "receiver_evidence": {
                "matching_record_count": 1 if status == "confirmed" else 0,
                "evidence_integrity": {"complete": status == "confirmed"},
            },
            "timeline": [{"kind": "receiver"}] if status == "confirmed" else [],
        }

    baseline_id = save_investigation(snapshot("incomplete", "receiver_missing"), database)
    current_id = save_investigation(snapshot("confirmed", "receiver_verified"), database)
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/investigations/compare",
        data=json.dumps({
            "baseline_id": baseline_id,
            "current_id": current_id,
        }).encode("utf-8"),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
        },
    )
    with urlopen(request, timeout=5) as response:
        comparison = json.loads(response.read().decode("utf-8"))["comparison"]

    assert comparison["baseline_status"] == "incomplete"
    assert comparison["current_status"] == "confirmed"
    assert comparison["new_findings"] == ["receiver_verified"]
    assert comparison["resolved_findings"] == ["receiver_missing"]


@pytest.mark.parametrize(
    ("route", "function_name", "missing_message", "unavailable_message"),
    [
        (
            "/api/investigations/investigation_missing",
            "get_investigation",
            "Investigation not found in local history.",
            "The saved investigation could not be loaded because local history is unavailable. Check the history database and file permissions, then try again.",
        ),
        (
            "/api/runs/run_missing",
            "get_run",
            "Run not found in local history.",
            "Local run history is unavailable. Check the history database and file permissions, then try again.",
        ),
        (
            "/api/runs/run_missing/report.html",
            "get_run",
            "Run not found in local history.",
            "The report could not be generated because local run history is unavailable. Check the history database and file permissions, then try again.",
        ),
    ],
)
@pytest.mark.parametrize(
    ("failure", "expected_status"),
    [
        ("missing", 404),
        ("storage", 500),
    ],
)
def test_local_ui_single_history_reads_distinguish_missing_from_storage_errors(
    ui_server,
    monkeypatch,
    route: str,
    function_name: str,
    missing_message: str,
    unavailable_message: str,
    failure: str,
    expected_status: int,
) -> None:
    _server, base_url = ui_server
    private_detail = "/private/hookstorm/history.sqlite3: database is locked"

    def fail_history_read(*_args, **_kwargs):
        if failure == "missing":
            raise HistoryError(missing_message.removesuffix("."))
        raise HistoryError(f"Cannot read local history: {private_detail}")

    monkeypatch.setattr(f"hookstorm.ui.{function_name}", fail_history_read)

    with pytest.raises(HTTPError) as error:
        urlopen(base_url + route, timeout=5)

    assert error.value.code == expected_status
    response = json.loads(error.value.read().decode("utf-8"))
    expected = (
        missing_message
        if failure == "missing"
        else unavailable_message
    )
    assert response == {"error": expected}
    assert private_detail not in json.dumps(response)
    assert "/private/hookstorm/" not in json.dumps(response)


def test_local_ui_invalid_saved_investigation_id_remains_not_found(ui_server) -> None:
    _, base_url = ui_server

    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/api/investigations/not-a-valid-id", timeout=5)

    assert error.value.code == 404
    response = json.loads(error.value.read().decode("utf-8"))
    assert response == {"error": "Investigation not found in local history."}


def test_local_ui_downloads_sanitized_run_reports(ui_server, tmp_path) -> None:
    _write_scenario(tmp_path)
    _, base_url = ui_server
    database = tmp_path / "history.sqlite3"
    result = {
        "schema_version": 1,
        "tool": "HookStorm",
        "version": "0.1.0a1",
        "run_id": "run_ui_report_001",
        "scenario": "UI report scenario",
        "started_at": "2026-12-01T10:00:00+00:00",
        "target": "http://127.0.0.1:8000/webhook",
        "duration_ms": 15.0,
        "summary": {
            "total_deliveries": 1,
            "passed": 1,
            "failed": 0,
            "attempts": 1,
            "success": True,
        },
        "deliveries": [
            {
                "event_type": "order.created",
                "event_id": "evt_report_001",
                "duplicate_index": 0,
                "passed": True,
                "payload": {"secret": "must-not-be-exported"},
                "attempts": [
                    {
                        "attempt": 1,
                        "status_code": 200,
                        "latency_ms": 15.0,
                        "elapsed_ms": 0.0,
                        "error": None,
                        "expected_status": True,
                        "expected_json": True,
                        "passed": True,
                        "request_headers": {"Authorization": "Bearer must-not-be-exported"},
                    }
                ],
            }
        ],
    }
    save_run(result, database)

    expected = {
        "html": ("text/html", ".html", "Delivery timeline"),
        "json": ("application/json", ".json", "evt_report_001"),
        "junit": ("application/xml", ".xml", "testsuite"),
    }
    for report_format, (content_type, extension, marker) in expected.items():
        with urlopen(
            base_url + f"/api/runs/run_ui_report_001/report.{report_format}",
            timeout=5,
        ) as response:
            body = response.read().decode("utf-8")
            assert response.status == 200
            assert content_type in response.headers["Content-Type"]
            assert response.headers["Content-Disposition"].endswith(
                f'hookstorm-run_ui_report_001{extension}"'
            )
            assert marker in body
            assert "must-not-be-exported" not in body

    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/api/runs/run_ui_report_001/report.pdf", timeout=5)
    assert error.value.code == 400

    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/api/runs/missing_run/report.html", timeout=5)
    assert error.value.code == 404


def _scenario_request(base_url: str, origin: str, path: str, payload: dict):
    return Request(
        base_url + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Origin": origin, "Content-Type": "application/json", "X-HookStorm-Request": "1"},
    )


def test_local_ui_yaml_editor_requires_a_fresh_preview_before_saving(ui_server) -> None:
    _, base_url = ui_server

    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
        assert response.status == 200

    assert 'id="yaml-editor-save" type="button" disabled' in html
    assert "let lastYamlPreview = null;" in html
    assert html.count('addEventListener("input", invalidateYamlPreview)') == 2
    assert 'yamlEditorRequest("/api/scenarios/import/preview", {preview: true})' in html
    assert 'lastYamlPreview.source !== $("yaml-editor-source").value' in html
    assert 'lastYamlPreview.filename !== $("yaml-editor-filename").value' in html
    assert 'source === $("yaml-editor-source").value' in html
    assert 'filename === $("yaml-editor-filename").value' in html
    assert 'box.setAttribute("aria-live", kind === "error" ? "assertive" : "polite")' in html
    assert "Changes detected. Validate and preview again before saving." in html
    assert "Обнаружены изменения. Перед сохранением снова проверьте YAML и просмотрите результат." in html


def test_local_ui_loads_yaml_and_imports_validated_copy_without_overwriting(ui_server, tmp_path) -> None:
    _write_scenario(tmp_path, "original.yaml")
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    with urlopen(base_url + "/api/scenarios/original.yaml", timeout=5) as response:
        loaded = json.loads(response.read().decode("utf-8"))
    assert loaded["file"] == "original.yaml"
    assert "name: UI local scenario" in loaded["yaml"]

    source = """version: 1
name: Imported advanced scenario
description: Keep all supported options
run_timeout_ms: 180000
delivery:
  order: reverse
  duplicate_count: 2
  delay_ms: 25
  concurrency: 3
retry:
  max_attempts: 4
  backoff_ms: 250
  jitter: full
  jitter_seed: 17
verify:
  url: http://127.0.0.1:8000/state
  expect_status: [200]
  expect_json: {status: ready}
events:
  - id: order.updated
    event_id: evt_import_001
    payload: {order_id: demo}
    expect_status: [200, 202]
"""
    preview_request = _scenario_request(base_url, origin, "/api/scenarios/import/preview", {"yaml": source})
    with urlopen(preview_request, timeout=5) as response:
        preview = json.loads(response.read().decode("utf-8"))
    assert preview["valid"] is True
    assert "jitter_seed: 17" in preview["yaml"]
    assert "duplicate_count: 2" in preview["yaml"]
    assert sorted(p.name for p in tmp_path.glob("*.yaml")) == ["original.yaml"]

    save_request = _scenario_request(base_url, origin, "/api/scenarios/import", {"yaml": source})
    with urlopen(save_request, timeout=5) as response:
        saved = json.loads(response.read().decode("utf-8"))
        assert response.status == 201
    assert saved["scenario"]["file"] == "imported-advanced-scenario-copy.yaml"
    assert load_scenario(tmp_path / "imported-advanced-scenario-copy.yaml")["retry"]["jitter_seed"] == 17
    assert load_scenario(tmp_path / "original.yaml")["name"] == "UI local scenario"


def test_local_ui_yaml_import_accepts_explicit_safe_filename_and_rejects_collisions(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    source = """version: 1
name: Named import
events:
  - id: ping
    event_id: evt_named_import
    payload: {ok: true}
    expect_status: [200]
"""
    request = _scenario_request(
        base_url, origin, "/api/scenarios/import",
        {"yaml": source, "filename": "team-smoke-test.yml"},
    )
    with urlopen(request, timeout=5) as response:
        saved = json.loads(response.read().decode("utf-8"))
        assert response.status == 201
    assert saved["scenario"]["file"] == "team-smoke-test.yml"
    assert (tmp_path / "team-smoke-test.yml").is_file()

    duplicate = _scenario_request(
        base_url, origin, "/api/scenarios/import",
        {"yaml": source, "filename": "team-smoke-test.yml"},
    )
    with pytest.raises(HTTPError) as error:
        urlopen(duplicate, timeout=5)
    assert error.value.code == 409
    assert load_scenario(tmp_path / "team-smoke-test.yml")["name"] == "Named import"


@pytest.mark.parametrize("filename", ["../outside.yaml", "nested/file.yaml", "bad name.yaml", "missing-extension"])
def test_local_ui_yaml_import_rejects_unsafe_explicit_filename(ui_server, filename) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    source = """version: 1
name: Unsafe filename
events:
  - id: ping
    event_id: evt_unsafe_filename
    payload: {ok: true}
    expect_status: [200]
"""
    request = _scenario_request(
        base_url, origin, "/api/scenarios/import",
        {"yaml": source, "filename": filename},
    )
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400


def test_local_ui_yaml_import_rejects_unknown_fields_and_path_traversal(ui_server, tmp_path) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    bad = "version: 1\nname: Invalid\nevents: []\nunknown_option: true\n"
    request = _scenario_request(base_url, origin, "/api/scenarios/import/preview", {"yaml": bad})
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400
    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/api/scenarios/../outside.yaml", timeout=5)
    assert error.value.code in {400, 404}


def test_local_ui_yaml_import_rejects_oversized_source(ui_server) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    request = Request(
        base_url + "/api/scenarios/import/preview",
        data=b"{}",
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "X-HookStorm-Request": "1",
            "Content-Length": str(256 * 1024 + 1),
        },
    )
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 413



def test_local_ui_yaml_import_rejects_remote_verification_url(ui_server) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    source = """version: 1
name: Remote verification blocked
verify:
  url: https://example.com/state
  expect_status: [200]
  expect_json: {status: ready}
events:
  - id: ping
    event_id: evt_remote_verify
    payload: {ok: true}
    expect_status: [200]
"""
    request = _scenario_request(base_url, origin, "/api/scenarios/import/preview", {"yaml": source})
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400



def test_local_ui_yaml_import_rejects_duplicate_mapping_keys(ui_server) -> None:
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    source = """version: 1
name: Duplicate key scenario
name: Overridden name
events:
  - id: ping
    event_id: evt_duplicate_key
    payload: {ok: true}
    expect_status: [200]
"""
    request = _scenario_request(base_url, origin, "/api/scenarios/import/preview", {"yaml": source})
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=5)
    assert error.value.code == 400



def test_local_ui_language_and_accessibility_contract(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    assert '<html lang="en">' in html
    assert 'document.documentElement.lang = activeLanguage' in html
    assert 'toggle.setAttribute("aria-pressed", String(activeLanguage === "ru"))' in html
    assert 'aria-label="Switch language to Russian"' in html
    assert ':focus-visible {' in html
    assert 'outline-offset: 3px' in html
    assert '@media (max-width: 700px)' in html
    assert '@media (max-width: 380px)' in html
    assert '.header-actions { width: 100%' in html


def test_command_palette_search_supports_current_language_and_focuses_page(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    assert '<h1 id="page-title" tabindex="-1">' in html
    assert 'function navigateFromCommandPalette(page)' in html
    assert 'action:()=>navigateFromCommandPalette("start")' in html
    assert 'localizeText(item.label)' in html
    assert 'keywords:"home dashboard главная домой старт"' in html


def test_scenario_builder_fields_have_associated_labels_and_help(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    for field in ("event-type", "event-id", "expect-status", "payload", "headers", "expect-json"):
        field_id = f"scenario-builder-event-initial-{field}"
        assert f'<label for="{field_id}">' in html
        assert f'id="{field_id}"' in html

    assert 'aria-describedby="scenario-builder-event-initial-event-id-help scenario-builder-event-initial-event-id-unique-help"' in html
    assert "input.id = card.id + \"-\" + field;" in html
    assert "label.htmlFor = input.id;" in html
    assert 'input.setAttribute("aria-describedby", hint.id)' in html
    assert "const focusNewEvent = initial == null;" in html
    assert 'if (focusNewEvent) card.querySelector(\'[data-field="event-type"]\').focus();' in html
    assert 'payloadLabel.htmlFor = payload.id;' in html
    assert 'headersLabel.htmlFor = headers.id;' in html
    assert 'expectedLabel.htmlFor = expected.id;' in html


def test_first_run_actions_restore_keyboard_context(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    assert "if (restoreKeyboardFocus && (document.activeElement === document.body || document.activeElement === focusAtPreviewStart)) output.focus();" in html
    assert "if (restoreKeyboardFocus && !fieldFocused && document.activeElement === document.body) button.focus();" in html
    assert "if (restoreKeyboardFocus && (document.activeElement === document.body || document.activeElement === focusAtCheckStart)) button.focus();" in html
    assert "if (restoreKeyboardFocus && !runButton.disabled && (document.activeElement === document.body || document.activeElement === focusAtRunStart)) runButton.focus();" in html
    assert "if (saveCompleted && (document.activeElement === document.body || document.activeElement === focusAtSubmitStart)) scenarioSelect.focus();" in html
    assert "scenarioSelect.value = created.scenario.file;" in html
    assert "updateSetupChecklist();" in html


def test_local_ui_dynamic_status_regions_are_announced(ui_server) -> None:
    _, base_url = ui_server
    with urlopen(base_url + "/", timeout=5) as response:
        html = response.read().decode("utf-8")

    assert 'role="status" aria-live="polite"' in html
    assert 'toast.setAttribute("role",isError?"alert":"status")' in html
    assert 'toast.setAttribute("aria-live",isError?"assertive":"polite")' in html
    assert 'aria-relevant="additions"' in html


def test_investigation_render_displays_unknowns_and_contradictions_with_evidence_refs(tmp_path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable for the investigation rendering check")

    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    script_start = html.index("<script>") + len("<script>")
    script_end = html.index("</script>", script_start)
    script = html[script_start:script_end]
    function_start = script.index("function renderInvestigation(data) {")
    function_end = script.index("\n    function setDefaultInvestigationWindow", function_start)
    render_source = script[function_start:function_end]

    harness = """
const assert = require("node:assert/strict");
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.attributes = {}; }
  appendChild(child) { this.children.push(child); return child; }
  append(...children) { for (const child of children) this.appendChild(child); }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener() {}
  get textContent() { return this.children.map((child) => String(child.textContent || "")).join(""); }
}
const document = {
  createElement: (tag) => new Element(tag),
  createTextNode: (value) => ({nodeValue: String(value), get textContent() { return this.nodeValue; }}),
};
const originalTextNodes = new WeakMap();
const investigationResult = new Element("div");
function localizeText(value) { return String(value); }
function node(tag, className, value) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (value !== undefined) {
    const textNode = document.createTextNode(String(value));
    originalTextNodes.set(textNode, String(value));
    textNode.nodeValue = localizeText(value);
    element.appendChild(textNode);
  }
  return element;
}
function appendTextCard(parent, heading, body, className) {
  const card = node("section", className || "evidence-card");
  card.appendChild(node("h4", "", heading));
  if (body !== undefined && body !== null && body !== "") card.appendChild(node("p", "", body));
  parent.appendChild(card);
  return card;
}
function safeExportName(value) { return String(value || "event"); }
function downloadInvestigationFile() {}
"""
    scenario = """
const data = {
  event_id: "evt_ui_report",
  read_only: true,
  receiver_evidence: {root_cause: {confirmed: false}, evidence_integrity: {complete: false}, source_reports: []},
  local_history: {runs: [], matching_runs: 0},
  source_selection: {},
  provider_selection: {},
  timeline: [],
  investigation_report: {
    event_id: "evt_ui_report",
    status: "incomplete",
    headline: "Evidence review",
    summary: "Review available evidence.",
    evidence: {},
    findings: [],
    unknowns: [{
      id: "provider_delivery",
      detail: "Provider delivery identity could not be verified.",
      evidence_refs: ["provider_evidence"]
    }],
    root_cause: {conflicts: [{
      id: "receiver_sources_disagree_on_cause",
      scope: "receiver_root_cause",
      sources: ["jsonl", "otel"],
      detail: "Complete receiver sources reported incompatible failure codes.",
      evidence_refs: ["receiver_evidence.source_evidence[0]", "receiver_evidence.source_evidence[1]"]
    }]},
    limitations: [],
    actions: {recommended_next_steps: []}
  }
};
renderInvestigation(data);
function descendants(root) {
  return [root, ...root.children.flatMap((child) => child && child.children ? descendants(child) : [])];
}
let all = descendants(investigationResult);
const unknownList = all.find((item) => item.attributes["aria-label"] === "Unknowns");
const contradictionList = all.find((item) => item.attributes["aria-label"] === "Contradictions");
assert.ok(unknownList, "Unknowns must be exposed as an accessible list");
assert.ok(contradictionList, "Contradictions must be exposed as an accessible list");
assert.equal(unknownList.attributes.role, "list");
assert.equal(contradictionList.attributes.role, "list");
assert.ok(unknownList.children.some((item) => item.attributes.role === "listitem"));
assert.ok(contradictionList.children.some((item) => item.attributes.role === "listitem"));
let renderedText = investigationResult.textContent;
assert.match(renderedText, /Provider delivery identity could not be verified/);
assert.match(renderedText, /provider_evidence/);
assert.match(renderedText, /Complete receiver sources reported incompatible failure codes/);
assert.match(renderedText, /receiver_evidence\\.source_evidence\\[1\\]/);

data.investigation_report.unknowns = [];
data.investigation_report.root_cause.conflicts = [];
renderInvestigation(data);
renderedText = investigationResult.textContent;
assert.match(renderedText, /No unknowns were reported\\./);
assert.match(renderedText, /No contradictions were reported\\./);
"""
    script_path = tmp_path / "hookstorm-investigation-rendering.js"
    script_path.write_text(harness + render_source + scenario, encoding="utf-8")
    result = subprocess.run(
        [node, str(script_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_investigation_markdown_export_has_no_ui_rendering_fragments() -> None:
    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    start = html.index("function investigationMarkdown(data) {")
    end = html.index("function renderInvestigation(data) {", start)
    exporter = html[start:end]

    assert exporter.index("const lines = [") < exporter.index("lines.push(")
    assert exporter.count("const graph =") == 1
    assert "investigationResult.appendChild" not in exporter
    assert 'lines.push("", "## Investigation playbook"' in exporter
    assert 'appendList("Unknowns"' in exporter


def test_investigation_markdown_export_excludes_unapproved_raw_fields(tmp_path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable for the investigation export privacy check")

    resource = package_files("hookstorm").joinpath("web", "index.html")
    html = resource.read_text(encoding="utf-8")
    start = html.index("function investigationMarkdown(data) {")
    end = html.index("function renderInvestigation(data) {", start)
    exporter = html[start:end]
    js = "\n".join(
        [
            'const assert = require("node:assert/strict");',
            exporter,
            'const output = investigationMarkdown({',
            '  event_id: "evt_privacy_test", read_only: true, timeline: [',
            '    {kind: "provider_delivery_attempt", timestamp: "2026-12-07T10:00:00Z", body: "RAW_TIMELINE_BODY_SECRET", payload: "RAW_TIMELINE_PAYLOAD_SECRET", headers: {Authorization: "RAW_TIMELINE_HEADER_SECRET"}},',
            '  ],',
            '  receiver_evidence: {matching_record_count: 1, evidence_integrity: {complete: true}, records: [{payload: "RAW_RECEIVER_PAYLOAD_SECRET"}]},',
            '  provider_evidence: {provider: "github", status: "observed", source: "provider_api", records: [{payload: "RAW_PROVIDER_PAYLOAD_SECRET", headers: {secret: "RAW_PROVIDER_HEADER_SECRET"}}]},',
            '  local_history: {runs: [{secret: "RAW_LOCAL_HISTORY_SECRET", payload: "RAW_LOCAL_PAYLOAD_SECRET"}]},',
            '  investigation_report: {event_id: "evt_privacy_test", status: "unconfirmed", headline: "Privacy check", summary: "Only allowlisted evidence metadata is exported.", evidence: {}, findings: [], unknowns: [], limitations: [], actions: {recommended_next_steps: []}},',
            '});',
            'for (const secret of ["RAW_TIMELINE_BODY_SECRET", "RAW_TIMELINE_PAYLOAD_SECRET", "RAW_TIMELINE_HEADER_SECRET", "RAW_RECEIVER_PAYLOAD_SECRET", "RAW_PROVIDER_PAYLOAD_SECRET", "RAW_PROVIDER_HEADER_SECRET", "RAW_LOCAL_HISTORY_SECRET", "RAW_LOCAL_PAYLOAD_SECRET"]) {',
            '  assert.equal(output.includes(secret), false, "Unexpected raw field in Markdown export: " + secret);',
            '}',
            'assert.match(output, /Identity correlation graph/);',
            'assert.match(output, /Unified timeline/);',
        ]
    )
    script_path = tmp_path / "hookstorm-investigation-export-privacy.js"
    script_path.write_text(js, encoding="utf-8")
    result = subprocess.run(
        [node, str(script_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

def test_managed_demo_receiver_stop_cannot_overlap_a_new_run(
    ui_server, tmp_path, monkeypatch
) -> None:
    _write_scenario(tmp_path)
    server, base_url = ui_server
    origin = f"http://127.0.0.1:{server.server_port}"
    headers = {
        "Origin": origin,
        "Content-Type": "application/json",
        "X-HookStorm-Request": "1",
    }

    with urlopen(
        Request(
            base_url + "/api/demo-receiver/start",
            data=b"{}",
            headers=headers,
        ),
        timeout=5,
    ) as response:
        started = json.loads(response.read().decode("utf-8"))
    assert started["running"] is True

    stop_entered = threading.Event()
    release_stop = threading.Event()
    stop_finished = threading.Event()
    run_started = threading.Event()
    run_started_after_stop: list[bool] = []
    original_stop = server.demo_receiver.stop

    def blocking_stop() -> dict:
        stop_entered.set()
        if not release_stop.wait(timeout=5):
            raise RuntimeError("Timed out waiting for the test to release receiver shutdown.")
        result = original_stop()
        stop_finished.set()
        return result

    async def fake_run_scenario(*_args, **_kwargs) -> dict:
        run_started_after_stop.append(stop_finished.is_set())
        run_started.set()
        return {"summary": {"success": True}, "deliveries": [], "duration_ms": 1}

    monkeypatch.setattr(server.demo_receiver, "stop", blocking_stop)
    monkeypatch.setattr("hookstorm.ui.run_scenario", fake_run_scenario)
    monkeypatch.setattr("hookstorm.ui.save_run", lambda *_args, **_kwargs: "run_receiver_race")
    monkeypatch.setattr(
        "hookstorm.ui.get_run",
        lambda *_args, **_kwargs: {
            "run_id": "run_receiver_race",
            "summary": {"success": True},
        },
    )

    class ObservedLock:
        """Expose when the second lifecycle operation reaches the shared gate."""

        def __init__(self) -> None:
            self._lock = threading.Lock()
            self._guard = threading.Lock()
            self._entries = 0
            self.second_entered = threading.Event()

        def __enter__(self):
            with self._guard:
                self._entries += 1
                if self._entries == 2:
                    self.second_entered.set()
            self._lock.acquire()
            return self

        def __exit__(self, _exc_type, _exc, _traceback) -> None:
            self._lock.release()

    server.run_receiver_lock = ObservedLock()
    outcomes: dict[str, object] = {}

    def send(path: str, payload: dict) -> None:
        request = Request(
            base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )
        try:
            with urlopen(request, timeout=10) as response:
                outcomes[path] = (response.status, json.loads(response.read().decode("utf-8")))
        except Exception as exc:  # surfaced in the main test thread
            outcomes[path] = exc

    stop_thread = threading.Thread(
        target=send,
        args=("/api/demo-receiver/stop", {}),
        daemon=True,
    )
    stop_thread.start()
    assert stop_entered.wait(timeout=5), "Receiver shutdown did not start."

    run_thread = threading.Thread(
        target=send,
        args=("/api/runs", {"scenario": "local.yaml", "target": started["target"]}),
        daemon=True,
    )
    run_thread.start()
    try:
        # The second request has reached the shared gate while stop() is deliberately
        # paused. It must not enter the runner until shutdown releases the gate.
        assert server.run_receiver_lock.second_entered.wait(timeout=5), (
            "The run request did not reach the shared receiver lifecycle gate."
        )
        assert not run_started.is_set(), "A run started while receiver shutdown was in progress."
    finally:
        release_stop.set()

    stop_thread.join(timeout=10)
    run_thread.join(timeout=10)
    assert not stop_thread.is_alive()
    assert not run_thread.is_alive()
    assert outcomes["/api/demo-receiver/stop"][0] == 200
    assert outcomes["/api/runs"][0] == 201
    assert run_started.is_set()
    assert run_started_after_stop == [True]
