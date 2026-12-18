from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, sync_playwright

from hookstorm.ui import create_server


@pytest.fixture(scope="session")
def chromium_browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def page(chromium_browser: Browser) -> Iterator[Page]:
    context = chromium_browser.new_context(
        accept_downloads=True,
        viewport={"width": 1280, "height": 900},
        reduced_motion="reduce",
    )
    browser_page = context.new_page()
    try:
        yield browser_page
    finally:
        context.close()


@pytest.fixture
def local_ui(tmp_path: Path) -> Iterator[dict[str, Path | str]]:
    server = create_server(
        scenarios_dir=tmp_path,
        history_db=tmp_path / "history.sqlite3",
        evidence_dir=tmp_path,
        port=0,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "url": f"http://127.0.0.1:{server.server_port}",
            "scenarios_dir": tmp_path,
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
