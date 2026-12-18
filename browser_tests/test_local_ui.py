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

    for theme in ("dark", "light"):
        page.evaluate(
            "(theme) => { document.body.dataset.appearance = theme; }",
            theme,
        )
        colors = page.evaluate(
            """() => {
                const probe = document.createElement("span");
                document.body.appendChild(probe);
                probe.style.color = "var(--app-text)";
                const textToken = getComputedStyle(probe).color;
                probe.style.color = "var(--app-muted)";
                const mutedToken = getComputedStyle(probe).color;
                probe.remove();
                return {
                    heading: getComputedStyle(document.querySelector("#history .history-state strong")).color,
                    description: getComputedStyle(document.querySelector("#history .history-state p")).color,
                    textToken,
                    mutedToken
                };
            }"""
        )
        assert colors["heading"] == colors["textToken"], (
            f"History empty-state heading does not use the {theme} text token: {colors}"
        )
        assert colors["description"] == colors["mutedToken"], (
            f"History empty-state description does not use the {theme} muted token: {colors}"
        )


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
