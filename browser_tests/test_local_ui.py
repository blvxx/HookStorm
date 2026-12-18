from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import Page, expect


def test_keyboard_navigation_and_empty_history_recovery(page: Page, local_ui: dict):
    page.goto(str(local_ui["url"]), wait_until="domcontentloaded")

    navigation = page.get_by_role("navigation", name="Main navigation")
    expect(navigation).to_be_visible()

    tests_button = navigation.get_by_role("button", name="Tests", exact=True)
    tests_button.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#page-tests")).to_be_visible()
    expect(page.locator("#scenario-empty")).to_contain_text("Let’s create your first scenario")
    expect(page.locator("#scenario-builder")).to_have_attribute("open", "")

    runs_button = navigation.get_by_role("button", name="Runs", exact=True)
    runs_button.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#page-runs")).to_be_visible()
    expect(page.locator("#history")).to_contain_text("No runs yet")

    page.get_by_role("button", name="Create scenario", exact=True).click()
    expect(page.locator("#page-tests")).to_be_visible()
    expect(page.locator("#scenario-builder-name")).to_be_focused()


def test_command_palette_keyboard_navigation_and_language_toggle(page: Page, local_ui: dict):
    page.goto(str(local_ui["url"]), wait_until="domcontentloaded")

    page.keyboard.press("Control+k")
    dialog = page.get_by_role("dialog", name="Command palette")
    expect(dialog).to_be_visible()

    search = page.get_by_role("searchbox", name="Search commands, tests and runs")
    expect(search).to_be_focused()
    search.fill("Go to Tests")
    page.get_by_role("option", name=re.compile("Go to Tests")).click()

    expect(dialog).to_be_hidden()
    expect(page.locator("#page-tests")).to_be_visible()
    expect(page.locator("#page-title")).to_be_focused()
    expect(page.locator('[data-nav-page="tests"]')).to_have_attribute("aria-current", "page")

    page.get_by_role("button", name="Switch language to Russian").click()
    expect(page.locator("html")).to_have_attribute("lang", "ru")
    page.get_by_role("button", name="Переключить язык на английский").click()
    expect(page.locator("html")).to_have_attribute("lang", "en")


def test_history_empty_state_respects_dark_and_light_theme(page: Page, local_ui: dict):
    page.goto(str(local_ui["url"]), wait_until="domcontentloaded")
    page.get_by_role("button", name="Runs", exact=True).click()

    heading = page.locator("#history .history-state strong")
    description = page.locator("#history .history-state p")
    expect(heading).to_be_visible()
    expect(description).to_be_visible()

    expected_colors = {
        "dark": ("rgb(234, 240, 248)", "rgb(154, 168, 189)"),
        "light": ("rgb(32, 42, 56)", "rgb(95, 107, 124)"),
    }
    for theme, (expected_heading, expected_description) in expected_colors.items():
        page.evaluate(
            "(theme) => { document.body.dataset.appearance = theme; }",
            theme,
        )
        expect(heading).to_have_css("color", expected_heading)
        expect(description).to_have_css("color", expected_description)


def test_scenario_template_preview_is_non_mutating_then_saves(page: Page, local_ui: dict):
    scenario_dir = Path(str(local_ui["scenarios_dir"]))
    page.goto(str(local_ui["url"]), wait_until="domcontentloaded")

    page.get_by_role("button", name="Tests", exact=True).click()
    expect(page.get_by_label("YAML scenario")).to_be_visible()
    expect(page.get_by_label("Scenario name")).to_be_visible()

    page.locator("#scenario-builder-template").select_option("generic")
    page.locator("#scenario-builder-name").fill("Playwright browser smoke")
    page.locator("#scenario-preview").click()

    expect(page.locator("#scenario-create-status")).to_contain_text("Scenario is valid")
    expect(page.locator("#scenario-preview-output")).to_be_visible()
    assert list(scenario_dir.glob("*.yaml")) == []

    page.locator("#scenario-create-submit").click()
    expect(page.locator("#scenario-create-status")).to_contain_text("Saved")
    expect(page.locator("#scenario")).not_to_have_value("")
    saved_files = list(scenario_dir.glob("*.yaml"))
    assert len(saved_files) == 1
    assert "Playwright browser smoke" in saved_files[0].read_text(encoding="utf-8")


def test_local_console_has_no_page_level_horizontal_overflow_at_narrow_widths(
    page: Page, local_ui: dict
):
    page.goto(str(local_ui["url"]), wait_until="domcontentloaded")
    page.get_by_role("button", name="Tests", exact=True).click()

    for width in (320, 375, 390, 560, 620, 900):
        page.set_viewport_size({"width": width, "height": 900})
        dimensions = page.evaluate(
            """() => ({
                viewport: document.documentElement.clientWidth,
                document: document.documentElement.scrollWidth,
                body: document.body.scrollWidth
            })"""
        )
        assert dimensions["document"] <= dimensions["viewport"], (
            f"Page-level horizontal overflow at {width}px: {dimensions}"
        )



def _attach_report_download_trigger(page: Page) -> None:
    page.evaluate(
        """() => {
            const status = document.createElement("div");
            status.id = "hookstorm-download-test-status";
            status.hidden = true;
            document.body.appendChild(status);

            const button = document.createElement("button");
            button.id = "hookstorm-download-test-trigger";
            button.type = "button";
            button.textContent = "Run browser report-save test";
            button.addEventListener("click", () => {
                downloadReport("browser-save", "json", "json", status);
            });
            document.body.appendChild(button);
        }"""
    )


def test_native_report_save_uses_click_activation_and_writes_complete_report(
    page: Page, local_ui: dict
):
    page.add_init_script(
        """(() => {
            window.__hookStormDownloadEvents = [];
            window.showSaveFilePicker = async (options) => {
                const active = navigator.userActivation
                    ? navigator.userActivation.isActive
                    : false;
                window.__hookStormDownloadEvents.push({
                    kind: "picker",
                    active,
                    suggestedName: options.suggestedName,
                    accept: options.types && options.types[0] && options.types[0].accept
                });
                return {
                    createWritable: async () => {
                        window.__hookStormDownloadEvents.push({kind: "createWritable"});
                        return {
                            write: async (blob) => {
                                window.__hookStormDownloadEvents.push({
                                    kind: "write",
                                    content: await blob.text()
                                });
                            },
                            close: async () => {
                                window.__hookStormDownloadEvents.push({kind: "close"});
                            },
                            abort: async () => {
                                window.__hookStormDownloadEvents.push({kind: "abort"});
                            }
                        };
                    }
                };
            };
            const originalFetch = window.fetch.bind(window);
            window.fetch = (...args) => {
                window.__hookStormDownloadEvents.push({
                    kind: "fetch",
                    url: String(args[0])
                });
                return originalFetch(...args);
            };
        })();"""
    )
    page.route(
        "**/api/runs/browser-save/report.json",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body='{"ok":true,"count":3}',
        ),
    )
    page.goto(str(local_ui["url"]), wait_until="domcontentloaded")
    page.evaluate("window.__hookStormDownloadEvents = []")
    _attach_report_download_trigger(page)

    page.get_by_role("button", name="Run browser report-save test").click()
    status = page.locator("#hookstorm-download-test-status")
    expect(status).to_contain_text("Report saved to the selected location.")

    events = page.evaluate("window.__hookStormDownloadEvents")
    picker_index = next(
        (index for index, event in enumerate(events) if event["kind"] == "picker"),
        None,
    )
    assert picker_index is not None, f"Native save picker was not called: {events}"
    save_events = events[picker_index:]
    assert [event["kind"] for event in save_events] == [
        "picker",
        "fetch",
        "createWritable",
        "write",
        "close",
    ]
    assert save_events[0]["active"] is True
    assert save_events[0]["suggestedName"] == "hookstorm-browser-save.json"
    assert save_events[0]["accept"] == {"application/json": [".json"]}
    assert save_events[3]["content"] == '{"ok":true,"count":3}'


def test_cancelled_native_report_save_does_not_fetch_report(page: Page, local_ui: dict):
    page.add_init_script(
        """(() => {
            window.__hookStormDownloadEvents = [];
            window.showSaveFilePicker = async () => {
                window.__hookStormDownloadEvents.push("picker");
                throw new DOMException("User cancelled the save dialog.", "AbortError");
            };
            const originalFetch = window.fetch.bind(window);
            window.fetch = (...args) => {
                const url = String(args[0]);
                if (url.includes("/api/runs/browser-save/report.json")) {
                    window.__hookStormDownloadEvents.push("fetch");
                }
                return originalFetch(...args);
            };
        })();"""
    )
    page.goto(str(local_ui["url"]), wait_until="domcontentloaded")
    page.evaluate("window.__hookStormDownloadEvents = []")
    _attach_report_download_trigger(page)

    page.get_by_role("button", name="Run browser report-save test").click()
    status = page.locator("#hookstorm-download-test-status")
    expect(status).to_contain_text("Report download cancelled.")
    expect(status).to_have_class("status visible info")
    assert page.evaluate("window.__hookStormDownloadEvents") == ["picker"]


def test_failed_native_report_write_is_aborted_and_redacted(page: Page, local_ui: dict):
    page.add_init_script(
        """(() => {
            window.__hookStormDownloadEvents = [];
            window.showSaveFilePicker = async () => {
                window.__hookStormDownloadEvents.push("picker");
                return {
                    createWritable: async () => ({
                        write: async () => {
                            window.__hookStormDownloadEvents.push("write");
                            throw new Error("/private/runner/secret-report.json");
                        },
                        close: async () => {
                            window.__hookStormDownloadEvents.push("close");
                        },
                        abort: async () => {
                            window.__hookStormDownloadEvents.push("abort");
                        }
                    })
                };
            };
            const originalFetch = window.fetch.bind(window);
            window.fetch = (...args) => {
                const url = String(args[0]);
                if (url.includes("/api/runs/browser-save/report.json")) {
                    window.__hookStormDownloadEvents.push("fetch");
                }
                return originalFetch(...args);
            };
        })();"""
    )
    page.route(
        "**/api/runs/browser-save/report.json",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body='{"ok":true}',
        ),
    )
    page.goto(str(local_ui["url"]), wait_until="domcontentloaded")
    page.evaluate("window.__hookStormDownloadEvents = []")
    _attach_report_download_trigger(page)

    page.get_by_role("button", name="Run browser report-save test").click()
    status = page.locator("#hookstorm-download-test-status")
    expect(status).to_contain_text(
        "The report could not be downloaded. Check local history and try again."
    )
    assert "/private/runner/" not in status.inner_text()
    assert page.evaluate("window.__hookStormDownloadEvents") == [
        "picker",
        "fetch",
        "write",
        "abort",
    ]


def test_report_download_falls_back_when_native_picker_is_unavailable(
    page: Page, local_ui: dict
):
    page.add_init_script("window.showSaveFilePicker = undefined;")
    page.route(
        "**/api/runs/browser-save/report.json",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body='{"ok":true}',
        ),
    )
    page.goto(str(local_ui["url"]), wait_until="domcontentloaded")
    _attach_report_download_trigger(page)

    with page.expect_download() as download_info:
        page.get_by_role("button", name="Run browser report-save test").click()

    download = download_info.value
    assert download.suggested_filename == "hookstorm-browser-save.json"
    expect(page.locator("#hookstorm-download-test-status")).to_contain_text(
        "Report download started."
    )
