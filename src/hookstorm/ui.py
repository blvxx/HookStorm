"""Local-only browser interface for HookStorm."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import logging
import os
import re
import socket
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import yaml

from hookstorm import __version__
from hookstorm.config import (
    load_scenario,
    parse_scenario_text,
    scenario_fingerprint,
    validate_scenario,
)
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
from hookstorm.report import render_html, render_json, render_junit
from hookstorm.runner import run_scenario

_MAX_REQUEST_BYTES = 16 * 1024
_MAX_SCENARIO_EDITOR_BYTES = 1 * 1_048_576
# JSON may expand each control character to a six-character escape sequence.
_MAX_EDITOR_REQUEST_BYTES = _MAX_SCENARIO_EDITOR_BYTES * 6 + 16 * 1024
_RUN_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
_SCENARIO_SUFFIXES = {".yaml", ".yml"}

def _scenario_filename(name: str) -> str:
    """Return a stable, filesystem-safe YAML filename for a scenario name."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48].strip("-")
    if not slug:
        slug = "scenario-" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
    return f"{slug}.yaml"


def _write_scenario_atomically(path: Path, content: str) -> None:
    """Replace a scenario file atomically without exposing a partial YAML document."""
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=f".{path.stem}.",
            suffix=".tmp",
            delete=False,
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


_INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <title>HookStorm · Local Console</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #0b1020; --panel: #121a2d; --line: #27344b;
      --muted: #91a0b8; --text: #edf3ff; --blue: #70a7ff;
      --green: #42d6a4; --red: #ff7b83;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; color: var(--text);
      background: radial-gradient(900px 500px at 85% -10%, rgba(65,117,204,.20), transparent 60%), var(--bg);
    }
    button, input, select { font: inherit; }
    button { cursor: pointer; }
    .shell { max-width: 1440px; margin: 0 auto; padding: 34px 30px 60px; }
    header { display: flex; justify-content: space-between; gap: 24px; align-items: flex-start; margin-bottom: 30px; }
    .brand { display: flex; gap: 14px; align-items: center; }
    .mark {
      width: 44px; height: 44px; border-radius: 14px; display: grid; place-items: center;
      color: #07101f; font-weight: 900; font-size: 19px;
      background: linear-gradient(145deg, #9cc4ff, #4c87ec); box-shadow: 0 10px 35px rgba(67,130,233,.26);
    }
    h1 { margin: 0; font-size: 25px; letter-spacing: -.7px; }
    .subhead { margin: 5px 0 0; color: var(--muted); font-size: 13px; }
    .local-pill {
      display: inline-flex; align-items: center; gap: 8px; border: 1px solid #285a52;
      background: rgba(32,132,103,.12); color: #9cebd0; border-radius: 999px;
      padding: 9px 13px; font-size: 12px; font-weight: 700; letter-spacing: .3px;
    }
    .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); box-shadow: 0 0 12px rgba(66,214,164,.75); }
    .intro { margin: 0 0 24px; max-width: 760px; color: #b7c4d9; line-height: 1.6; font-size: 14px; }
    .quickstart {
      display: grid; grid-template-columns: minmax(180px,.8fr) repeat(3,minmax(0,1fr));
      gap: 12px; align-items: start; margin: 0 0 22px; padding: 17px 18px;
      border: 1px solid #2d4261; border-radius: 14px; background: rgba(18,31,52,.72);
    }
    .quickstart h2 { margin: 5px 0 6px; font-size: 14px; }
    .quickstart p { margin: 0; color: #9eafc8; font-size: 11px; line-height: 1.55; }
    .quick-step { min-width: 0; border-left: 1px solid #34435d; padding-left: 12px; }
    .quick-step strong { display: block; color: #dce8f8; font-size: 11px; margin-bottom: 5px; }
    .quickstart code { color: #b9d3ff; font-size: 10px; overflow-wrap: anywhere; }
    .quickstart a { color: #9cc4ff; text-decoration: none; }
    .quickstart a:hover, .quickstart a:focus-visible { text-decoration: underline; }
    .stats { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 14px; margin-bottom: 18px; }
    .stat, .panel {
      background: linear-gradient(180deg, rgba(23,34,56,.96), rgba(17,26,45,.96));
      border: 1px solid var(--line); border-radius: 18px; box-shadow: 0 16px 55px rgba(0,0,0,.13);
    }
    .stat { padding: 18px 20px; }
    .stat-label { color: var(--muted); font-size: 12px; }
    .stat-value { font-size: 28px; font-weight: 760; letter-spacing: -.8px; margin-top: 7px; }
    .stat-note { font-size: 11px; color: #70819d; margin-top: 3px; }
    .workspace { display: grid; grid-template-columns: minmax(310px,.82fr) minmax(0,1.5fr); gap: 16px; align-items: start; }
    .panel { padding: 22px; min-width: 0; }
    .panel-head { display: flex; justify-content: space-between; gap: 15px; align-items: center; margin-bottom: 18px; }
    h2 { font-size: 16px; margin: 0; letter-spacing: -.2px; }
    .eyebrow { color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 1px; font-weight: 700; }
    label { color: #bdc9dc; display: block; font-size: 12px; margin: 17px 0 8px; }
    input, select, textarea {
      width: 100%; color: var(--text); background: #0d1628;
      border: 1px solid #34435d; border-radius: 10px; padding: 12px 13px; outline: none; min-height: 43px;
    }
    input:focus, select:focus, textarea:focus { border-color: var(--blue); box-shadow: 0 0 0 3px rgba(112,167,255,.12); }
    .help { color: #8190a8; font-size: 11px; line-height: 1.5; margin-top: 8px; }
    textarea { width: 100%; color: var(--text); background: #0d1628; border: 1px solid #34435d; border-radius: 10px; padding: 12px 13px; outline: none; min-height: 120px; resize: vertical; font: 12px/1.55 ui-monospace, SFMono-Regular, Consolas, monospace; }
    .scenario-empty { margin-top: 12px; padding: 12px; border: 1px solid #34435d; border-radius: 10px; background: rgba(10,18,33,.52); color: #aebdd2; font-size: 11px; line-height: 1.6; }
    .scenario-empty strong { display: block; color: #e2eaf7; font-size: 12px; margin-bottom: 5px; }
    .scenario-empty code { color: #b9d3ff; overflow-wrap: anywhere; }
    .scenario-builder { margin-top: 18px; border: 1px solid #2d4261; border-radius: 12px; padding: 13px; background: rgba(10,18,33,.36); }
    .scenario-builder summary { cursor: pointer; color: #dce8f8; font-size: 12px; font-weight: 750; }
    .scenario-builder .primary { width: auto; margin-top: 12px; }
    .scenario-events { display: grid; gap: 10px; margin-top: 10px; }
    .builder-event { border: 1px solid #34435d; border-radius: 10px; padding: 12px; background: rgba(13,22,40,.72); }
    .builder-event textarea { margin-bottom: 8px; }
    .event-actions { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 6px; }
    .event-actions .secondary { width: auto; margin-top: 0; }
    .primary {
      width: 100%; border: 0; border-radius: 10px; padding: 13px 15px; margin-top: 20px;
      color: #07101f; font-weight: 800; background: linear-gradient(135deg,#9cc4ff,#67a0f4);
      box-shadow: 0 8px 22px rgba(76,135,236,.18);
    }
    .primary:disabled { cursor: not-allowed; opacity: .46; box-shadow: none; }
    .secondary { border: 1px solid #34435d; border-radius: 9px; color: #c9d6e9; background: #111b2d; padding: 8px 11px; font-size: 12px; }
    .status { display: none; margin-top: 14px; padding: 10px 12px; border-radius: 9px; font-size: 12px; line-height: 1.5; }
    .status.visible { display: block; }
    .status.info { color: #b7d2ff; background: rgba(68,125,208,.12); border: 1px solid rgba(112,167,255,.22); }
    .status.success { color: #9cebd0; background: rgba(32,132,103,.12); border: 1px solid rgba(66,214,164,.2); }
    .status.error { color: #ffc0c3; background: rgba(172,59,68,.12); border: 1px solid rgba(255,123,131,.2); }
    .right-stack { display: grid; gap: 16px; }
    .history-list { display: grid; gap: 8px; }
    .history-item {
      display: flex; align-items: center; justify-content: space-between; gap: 15px; text-align: left;
      width: 100%; border: 1px solid #283650; border-radius: 11px; padding: 12px 13px;
      background: rgba(10,18,33,.52); color: var(--text);
    }
    .history-item:hover, .history-item:focus-visible { border-color: #638cc8; background: rgba(34,55,87,.45); outline: none; }
    .history-name { font-size: 12px; font-weight: 700; overflow-wrap: anywhere; }
    .history-meta { color: var(--muted); font-size: 11px; margin-top: 5px; }
    .result-tag { border-radius: 7px; padding: 5px 8px; font-size: 10px; font-weight: 800; letter-spacing: .5px; flex: 0 0 auto; }
    .pass { color: #9cebd0; background: rgba(66,214,164,.12); }
    .fail { color: #ffc0c3; background: rgba(255,123,131,.12); }
    .empty { color: #8190a8; font-size: 12px; line-height: 1.6; padding: 16px 4px; }
    .detail { border-top: 1px solid var(--line); margin-top: 17px; padding-top: 17px; }
    .download-links { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 14px; }
    .download-link { display: inline-flex; align-items: center; border: 1px solid #34435d; border-radius: 8px; color: #c9d6e9; background: #111b2d; padding: 7px 10px; font-size: 11px; text-decoration: none; }
    .download-link:hover, .download-link:focus-visible { border-color: #638cc8; color: var(--text); outline: none; }
    .detail-title { display: flex; flex-wrap: wrap; align-items: center; gap: 9px; margin-bottom: 7px; }
    .detail-title strong { font-size: 13px; overflow-wrap: anywhere; }
    .detail-meta { color: var(--muted); font-size: 11px; line-height: 1.6; }
    .delivery { background: rgba(9,16,30,.52); border: 1px solid #27344b; border-radius: 11px; padding: 12px; margin-top: 9px; }
    .delivery-top { display: flex; justify-content: space-between; gap: 10px; align-items: start; }
    .delivery-name { font-size: 12px; font-weight: 700; overflow-wrap: anywhere; }
    .delivery-id { color: #7f91ae; font-size: 10px; margin-top: 4px; overflow-wrap: anywhere; }
    .attempts { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
    .attempt { border-radius: 7px; padding: 5px 7px; font-size: 10px; background: #202d43; color: #c8d6ed; }
    .attempt.bad { background: rgba(172,59,68,.15); color: #ffafb5; }
    .verify { margin-top: 12px; color: #b8c5d9; font-size: 11px; line-height: 1.6; }
    .investigation-panel { margin-top: 16px; }
    .investigation-history-item { display:flex; align-items:center; justify-content:space-between; gap:12px; border:1px solid #283650; border-radius:11px; padding:11px 12px; background:rgba(10,18,33,.52); }
    .comparison-delta { border:1px solid #293751; border-radius:10px; padding:12px; background:rgba(13,22,40,.58); min-width:0; }
    .comparison-delta strong { display:block; font-size:12px; }
    .comparison-delta p { color:#a7b6cd; font-size:11px; margin:6px 0 0; overflow-wrap:anywhere; }
    .form-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 14px; }
    .form-grid label { margin-top: 12px; }
    .field-help { color: #8190a8; font-size: 10px; line-height: 1.45; margin-top: 5px; }
    .source-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 9px; }
    .source-chip { display: inline-flex; align-items: center; gap: 7px; cursor: pointer; margin: 0; font-size: 11px; color: #b8c7dc; border: 1px solid #34435d; border-radius: 8px; padding: 8px 10px; background: #101a2d; }
    .source-chip input { width: auto; min-height: 0; margin: 0; accent-color: var(--blue); }
    .source-chip input { width: auto; min-height: 0; margin: 0 5px 0 0; accent-color: var(--blue); }
    .run-investigation { max-width: 260px; }
    .investigation-result { border-top: 1px solid var(--line); margin-top: 22px; padding-top: 20px; }
    .investigation-summary { border: 1px solid #34435d; border-radius: 13px; padding: 16px; background: rgba(8,15,28,.48); }
    .investigation-summary h3 { margin: 9px 0 7px; font-size: 17px; }
    .investigation-summary p { margin: 0; color: #b6c4d9; font-size: 12px; line-height: 1.6; }
    .state-tag { display: inline-flex; align-items: center; border-radius: 7px; padding: 5px 8px; font-size: 10px; font-weight: 800; letter-spacing: .5px; text-transform: uppercase; background: #263248; color: #c6d3e6; }
    .state-tag.confirmed { background: rgba(66,214,164,.13); color: #9cebd0; }
    .state-tag.conflicted { background: rgba(255,123,131,.14); color: #ffc0c3; }
    .state-tag.incomplete { background: rgba(242,200,121,.13); color: #f2d89e; }
    .investigation-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 12px; margin-top: 13px; }
    .investigation-brief { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 11px; margin-top: 15px; }
    .investigation-brief-card { min-width: 0; padding: 15px; border: 1px solid var(--app-line); border-radius: 11px; background: var(--app-surface); }
    .investigation-brief-card h4 { margin: 0 0 8px; color: var(--app-text); font-size: 11px; font-weight: 680; }
    .investigation-brief-card p, .investigation-brief-card li { color: var(--app-muted); font-size: 11px; line-height: 1.6; overflow-wrap: anywhere; }
    .investigation-brief-card p { margin: 0; }
    .investigation-brief-card ul { display: grid; gap: 7px; margin: 0; padding-left: 16px; }
    .investigation-brief-source { display: block; margin-top: 4px; color: var(--app-subtle); font-size: 9px; line-height: 1.45; overflow-wrap: anywhere; }
    .investigation-brief-more { margin-top: 8px !important; color: var(--app-subtle) !important; font-size: 10px !important; }
    .evidence-card { min-width: 0; border: 1px solid #293751; border-radius: 11px; padding: 13px; background: rgba(13,22,40,.58); }
    .evidence-card h4 { margin: 0 0 8px; font-size: 12px; }
    .evidence-card p { margin: 5px 0 0; color: #a7b6cd; font-size: 11px; line-height: 1.55; overflow-wrap: anywhere; }
    .evidence-card ul { margin: 8px 0 0; padding-left: 17px; color: #a7b6cd; font-size: 11px; line-height: 1.65; }
    .timeline-list { display: grid; gap: 0; margin: 12px 0 0; padding: 0; list-style: none; }
    .timeline-entry { position: relative; display: grid; grid-template-columns: minmax(150px,.34fr) minmax(0,1fr); gap: 16px; padding: 13px 12px 15px 20px; border: 0; border-left: 1px solid var(--app-line); border-radius: 0; background: transparent; }
    .timeline-entry:before { content: ""; position: absolute; left: -4px; top: 17px; width: 7px; height: 7px; border: 1px solid var(--app-accent); border-radius: 50%; background: var(--app-surface); }
    .timeline-time { color: var(--app-subtle); font-size: 10px; line-height: 1.55; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
    .timeline-title { color: var(--app-text); font-size: 12px; font-weight: 650; overflow-wrap: anywhere; text-transform: capitalize; }
    .timeline-meta { color: var(--app-muted); font-size: 10px; line-height: 1.6; margin-top: 5px; overflow-wrap: anywhere; }
    .timeline-next-step { margin-top: 8px; color: var(--app-accent); font-size: 11px; line-height: 1.55; overflow-wrap: anywhere; }
    .timeline-undated-label { padding: 12px 0 7px 20px; color: var(--app-subtle); font-size: 10px; font-weight: 650; letter-spacing: .3px; border-left: 1px dashed var(--app-line); }
    .timeline-content { min-width: 0; }
    .subsection-title { margin: 19px 0 8px; font-size: 12px; font-weight: 800; letter-spacing: .35px; color: #cbd7e8; }
    .read-only-note { color: #8293ac; font-size: 10px; line-height: 1.5; margin-top: 8px; }
    footer { margin-top: 22px; color: #6f809b; font-size: 11px; line-height: 1.6; }
    @media (max-width: 850px) { .workspace { grid-template-columns: 1fr; } header { align-items: flex-start; flex-direction: column; } }
    @media (max-width: 560px) {
      .shell { padding: 22px 15px 40px; }
      .stats { grid-template-columns: 1fr; gap: 9px; }
      .stat { padding: 14px 16px; } .stat-value { font-size: 23px; } .panel { padding: 17px; }
      .form-grid, .investigation-grid, .investigation-brief { grid-template-columns: 1fr; }
      .quickstart { grid-template-columns: 1fr; gap: 12px; }
      .quick-step { border-left: 0; border-top: 1px solid #34435d; padding: 10px 0 0; }
      .timeline-entry { grid-template-columns: 1fr; gap: 4px; padding-left: 16px; }
    }

    /* Minimal, airy light interface */
    :root {
      color-scheme: light;
      --bg: #f7f8fa;
      --panel: #ffffff;
      --line: #e7eaf0;
      --muted: #788294;
      --text: #202a38;
      --blue: #315fbd;
      --green: #238261;
      --red: #c24f59;
    }
    body[data-theme="minimal"] {
      color: var(--text);
      background: var(--bg);
    }
    .shell { max-width: 1240px; padding: 48px 44px 72px; }
    header { align-items: center; margin-bottom: 42px; }
    .brand { gap: 12px; }
    .mark {
      width: 40px; height: 40px; border-radius: 12px;
      color: #ffffff; background: #202a38; box-shadow: none; font-size: 17px;
    }
    h1 { color: #202a38; font-size: 23px; letter-spacing: -.55px; }
    .brand h1 span { color: #8b95a4 !important; font-weight: 500; }
    .subhead { color: #7b8493; }

    .header-actions { display: flex; align-items: center; gap: 10px; }
    .lang-toggle {
      min-width: 44px; min-height: 36px; padding: 7px 10px;
      border: 1px solid #e4e8ee; border-radius: 9px;
      color: #536073; background: #ffffff; font-size: 11px;
      font-weight: 700; letter-spacing: .4px; cursor: pointer;
    }
    .lang-toggle:hover, .lang-toggle:focus-visible {
      border-color: #c8d2e0; background: #fafbfd; outline: none;
    }
    .local-pill {
      border: 1px solid #e4e8ee; background: #ffffff; color: #697586;
      padding: 8px 11px; font-size: 10px; font-weight: 650; letter-spacing: .45px;
    }
    .dot { box-shadow: none; width: 6px; height: 6px; }
    .intro {
      max-width: 720px; margin-bottom: 24px; color: #687386;
      font-size: 14px; line-height: 1.75;
    }
    .quickstart {
      display: block;
      margin: 0 0 26px; padding: 0; border: 0; border-bottom: 1px solid #e8ebf0;
      border-radius: 0; background: transparent; color: #505b6b;
    }
    .quickstart > summary {
      display: flex; align-items: center; gap: 10px; width: fit-content;
      padding: 7px 0 15px; color: #4a5565; font-size: 12px;
      font-weight: 650; cursor: pointer; list-style: none;
    }
    .quickstart > summary::-webkit-details-marker { display: none; }
    .quickstart > summary::after {
      content: "+"; color: #8791a0; font-size: 17px; font-weight: 400;
    }
    .quickstart[open] > summary::after { content: "−"; }
    .quickstart > summary span { color: #8791a0; font-weight: 450; }
    .quickstart-content {
      display: grid; grid-template-columns: minmax(170px,.8fr) repeat(3,minmax(0,1fr));
      gap: 22px; padding: 8px 0 20px;
    }
    .quickstart h2 { color: #273244; font-size: 13px; }
    .quickstart p { color: #778294; font-size: 11px; line-height: 1.7; }
    .quick-step { border-left-color: #e7eaf0; padding-left: 16px; }
    .quick-step strong { color: #3c4656; font-size: 11px; }
    .quickstart code, .scenario-empty code { color: #315fbd; }
    .quickstart a { color: #315fbd; }
    .stats { gap: 24px; margin: 0 0 28px; padding: 0 2px; }
    .stat {
      padding: 4px 0; border: 0; border-radius: 0;
      background: transparent; box-shadow: none;
    }
    .stat-label { color: #7a8493; font-size: 11px; }
    .stat-value {
      margin-top: 5px; color: #253044; font-size: 25px;
      font-weight: 650; letter-spacing: -.65px;
    }
    .stat-note { color: #9aa2af; font-size: 10px; }
    .workspace {
      grid-template-columns: minmax(320px,.9fr) minmax(0,1.1fr);
      gap: 22px;
    }
    .panel {
      min-width: 0; padding: 28px; border: 1px solid #e8ebf0;
      border-radius: 15px; background: #ffffff;
      box-shadow: 0 5px 24px rgba(27,39,58,.035);
    }
    .panel-head { margin-bottom: 22px; }
    h2 { color: #263246; font-size: 16px; }
    .eyebrow { color: #929baa; font-size: 10px; letter-spacing: .9px; }
    label { color: #596475; margin: 18px 0 8px; font-size: 11px; font-weight: 600; }
    input, select, textarea {
      color: #263246; background: #ffffff; border: 1px solid #dfe4eb;
      border-radius: 9px; padding: 12px 14px; min-height: 44px; box-shadow: none;
    }
    textarea {
      color: #263246; background: #ffffff; border-color: #dfe4eb; border-radius: 9px;
      font: 12px/1.65 ui-monospace, SFMono-Regular, Consolas, monospace;
    }
    input:focus, select:focus, textarea:focus {
      border-color: #8ba8df; box-shadow: 0 0 0 3px rgba(49,95,189,.08);
    }
    .help, .field-help, .read-only-note { color: #8993a2; line-height: 1.65; }
    .scenario-empty {
      border: 1px solid #e8ebf0; border-radius: 10px;
      background: #fafbfc; color: #687386; padding: 14px;
    }
    .scenario-empty strong { color: #303b4d; }
    .scenario-builder {
      border: 1px solid #e8ebf0; border-radius: 11px;
      background: #fafbfc; padding: 15px;
    }
    .scenario-builder summary { color: #384354; font-size: 12px; }
    .builder-event {
      border: 1px solid #e8ebf0; border-radius: 9px;
      background: #ffffff; padding: 14px;
    }
    .primary {
      margin-top: 18px; border: 0; border-radius: 9px; padding: 13px 16px;
      color: #ffffff; background: #315fbd; font-weight: 650;
      box-shadow: none; transition: background .15s ease;
    }
    .primary:hover:not(:disabled) { background: #284f9e; }
    .primary:disabled { opacity: .42; }
    .secondary {
      border: 1px solid #e0e5ec; border-radius: 9px; color: #4b5667;
      background: #ffffff; padding: 8px 11px; font-size: 11px;
      font-weight: 550; box-shadow: none;
    }
    .secondary:hover, .secondary:focus-visible {
      border-color: #c8d2e0; background: #fafbfc; outline: none;
    }
    .status { border-radius: 9px; padding: 11px 13px; line-height: 1.6; }
    .status.info { color: #395b91; background: #f1f5fb; border-color: #dce6f5; }
    .status.success { color: #267053; background: #f0f8f4; border-color: #d8eee2; }
    .status.error { color: #a23f4a; background: #fff5f5; border-color: #f2dddd; }
    .right-stack { gap: 22px; }
    .history-list { gap: 9px; }
    .history-item {
      border: 1px solid #edf0f4; border-radius: 10px; padding: 13px 14px;
      background: #ffffff; color: #253044;
    }
    .history-item:hover, .history-item:focus-visible {
      border-color: #cfd9e8; background: #fafbfd; outline: none;
    }
    .history-name { color: #2e394b; font-size: 12px; }
    .history-meta { color: #9099a7; font-size: 10px; }
    .result-tag { border-radius: 6px; padding: 5px 7px; font-size: 9px; letter-spacing: .4px; }
    .pass { color: #287657; background: #edf7f1; }
    .fail { color: #ad4852; background: #fff0f1; }
    .empty { color: #929baa; padding: 18px 2px; }
    .detail { border-color: #edf0f4; }
    .download-link { border-color: #e1e6ed; border-radius: 8px; color: #4b5c78; background: #ffffff; }
    .delivery {
      border: 1px solid #edf0f4; border-radius: 10px;
      background: #fafbfc; padding: 13px;
    }
    .delivery-name { color: #344054; }
    .delivery-id, .detail-meta { color: #8993a2; }
    .attempt { color: #566174; background: #eef1f5; }
    .attempt.bad { color: #a23f4a; background: #fff0f1; }
    .verify { color: #687386; }
    .advanced-section {
      display: block; margin-top: 13px; border: 1px solid #e8ebf0;
      border-radius: 13px; background: #ffffff; overflow: hidden;
    }
    .advanced-section > summary {
      position: relative; display: flex; align-items: center; gap: 12px; padding: 18px 22px;
      color: #3c4758; cursor: pointer; list-style: none;
      font-size: 12px; font-weight: 650;
    }
    .advanced-section > summary::-webkit-details-marker { display: none; }
    .advanced-section > summary::after {
      content: "+"; margin-left: auto; color: #929baa; font-size: 17px; font-weight: 400;
    }
    .advanced-section[open] > summary::after { content: "−"; }
    .advanced-section > summary small { color: #929baa; font-size: 10px; font-weight: 450; }
    .advanced-section > .investigation-panel {
      margin: 0; padding: 26px 28px; border: 0;
      border-top: 1px solid #edf0f4; border-radius: 0; box-shadow: none;
    }
    .investigation-history-item, .comparison-delta {
      border-color: #e8ebf0; border-radius: 9px; background: #fafbfc;
    }
    .comparison-delta strong, .evidence-card h4 { color: #384354; }
    .comparison-delta p, .evidence-card p, .evidence-card ul { color: #788394; }
    .investigation-summary, .evidence-card {
      border-color: #e8ebf0; border-radius: 10px; background: #fafbfc;
    }
    .investigation-summary p { color: #687386; }
    .state-tag { background: #eef1f5; color: #586477; }
    .state-tag.confirmed { background: #edf7f1; color: #287657; }
    .state-tag.conflicted { background: #fff0f1; color: #ad4852; }
    .state-tag.incomplete { background: #fbf5e9; color: #8b6a2c; }
    .timeline-entry { border-color: #edf0f4; border-radius: 8px; background: #fafbfc; }
    .timeline-time, .timeline-meta { color: #8993a2; }
    .timeline-title { color: #3b4657; }
    .subsection-title { color: #566174; }
    footer {
      max-width: 850px; margin-top: 34px; color: #9aa2af;
      font-size: 10px; line-height: 1.8;
    }
    @media (max-width: 900px) {
      .shell { padding: 32px 24px 52px; }
      .workspace { grid-template-columns: 1fr; }
      .quickstart-content { grid-template-columns: 1fr 1fr; }
    }
    @media (max-width: 600px) {
      .shell { padding: 24px 16px 40px; }
      header { gap: 16px; margin-bottom: 32px; }
      .header-actions { align-self: flex-start; flex-wrap: wrap; }
      .local-pill { align-self: flex-start; }
      .stats { gap: 16px; }
      .workspace { gap: 14px; }
      .panel { padding: 20px; }
      .advanced-section > .investigation-panel { padding: 20px; }
      .quickstart-content { grid-template-columns: 1fr; gap: 14px; }
      .quick-step { border-left: 0; border-top: 1px solid #e7eaf0; padding: 12px 0 0; }
      .advanced-section > summary { align-items: flex-start; flex-direction: column; gap: 5px; padding: 16px 18px; }
      .advanced-section > summary::after { position: absolute; right: 18px; }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after { scroll-behavior: auto !important; transition-duration: .01ms !important; }
    }

    /* HookStorm app shell and semantic design tokens */
    :root{--app-bg:#0b1020;--app-surface:#111a2b;--app-surface-raised:#172338;--app-surface-soft:#0f1727;--app-line:#28374e;--app-text:#eaf0f8;--app-muted:#9aa8bd;--app-subtle:#71819a;--app-accent:#8eb7ff;--app-accent-strong:#5f91e8;--app-success:#46c99e;--app-danger:#f07d86;--app-warning:#e6bd70;--app-shadow:0 16px 48px rgba(0,0,0,.18);--app-radius:12px;--app-radius-lg:16px;--app-space-1:4px;--app-space-2:8px;--app-space-3:12px;--app-space-4:16px;--app-space-5:20px;--app-space-6:24px;--app-space-8:32px}
    body[data-appearance="dark"]{color-scheme:dark;color:var(--app-text);background:var(--app-bg)}
    body[data-appearance="light"]{color-scheme:light;--app-bg:#f5f7fa;--app-surface:#fff;--app-surface-raised:#fff;--app-surface-soft:#f8fafc;--app-line:#e2e7ef;--app-text:#202a38;--app-muted:#5f6b7c;--app-subtle:#788496;--app-accent:#315fbd;--app-accent-strong:#284f9e;--app-success:#238261;--app-danger:#bd4d59;--app-warning:#936c24;--app-shadow:0 8px 28px rgba(27,39,58,.06);color:var(--app-text);background:var(--app-bg)}
    body[data-appearance]{min-height:100vh}body[data-appearance] .app-layout{min-height:100vh;display:grid;grid-template-columns:244px minmax(0,1fr)}
    body[data-appearance] .app-sidebar{position:sticky;top:0;height:100vh;min-height:560px;display:flex;flex-direction:column;gap:30px;padding:25px 16px 18px;border-right:1px solid var(--app-line);background:var(--app-surface)}
    .sidebar-brand{display:flex;align-items:center;gap:12px;padding:0 8px;color:var(--app-text);text-decoration:none}.sidebar-brand .mark{flex:0 0 40px;width:40px;height:40px;border-radius:12px;color:#fff;background:#315fbd;box-shadow:none}
    .sidebar-brand-copy{display:flex;flex-direction:column;gap:3px;min-width:0}.sidebar-brand-copy strong{font-size:15px;letter-spacing:-.3px}.sidebar-brand-copy small{color:var(--app-subtle);font-size:9px;font-weight:650;letter-spacing:.9px}
    .sidebar-nav{display:grid;gap:5px}.nav-item{display:flex;align-items:center;gap:12px;width:100%;min-height:42px;padding:9px 11px;border:1px solid transparent;border-radius:9px;background:transparent;color:var(--app-muted);text-align:left;font-size:13px;font-weight:570;cursor:pointer}
    .nav-item:hover{color:var(--app-text);background:var(--app-surface-soft)}.nav-item:focus-visible,.command-open:focus-visible,.lang-toggle:focus-visible,.dialog-close:focus-visible,.command-option:focus-visible{outline:2px solid var(--app-accent);outline-offset:2px}
    .nav-item.is-active{color:var(--app-text);border-color:var(--app-line);background:var(--app-surface-raised)}.nav-item.is-active .nav-icon{color:var(--app-accent)}.nav-icon{display:inline-grid;place-items:center;width:20px;color:var(--app-subtle);font-size:16px}
    .sidebar-footer{display:grid;gap:12px;margin-top:auto}.sidebar-footer .local-pill{justify-content:flex-start;width:fit-content;max-width:100%;white-space:normal;border-color:var(--app-line);background:var(--app-surface-soft);color:var(--app-muted)}.sidebar-footer .dot{background:var(--app-success);box-shadow:none}
    .receiver-sidebar-status{display:flex;align-items:center;gap:9px;padding:0 9px;color:var(--app-muted);font-size:11px}.receiver-status-dot{width:7px;height:7px;flex:0 0 7px;border-radius:50%;background:var(--app-subtle)}
    .receiver-sidebar-status[data-state="online"] .receiver-status-dot{background:var(--app-success)}.receiver-sidebar-status[data-state="offline"] .receiver-status-dot{background:var(--app-danger)}
    .app-main-shell{min-width:0;width:100%;max-width:1600px;margin:0 auto;padding:0 42px}
    body[data-appearance] .app-topbar{display:flex;justify-content:space-between;align-items:center;gap:20px;min-height:112px;margin:0;padding:24px 0 21px;border-bottom:1px solid var(--app-line)}
    .page-heading{min-width:0}.page-heading .eyebrow{margin-bottom:7px;color:var(--app-subtle);font-size:9px}.page-heading h1{margin:0;color:var(--app-text);font-size:23px;font-weight:680;letter-spacing:-.6px}.page-heading .subhead{margin:5px 0 0;color:var(--app-muted);font-size:12px}
    .header-actions{display:flex;align-items:center;gap:9px}.command-open{display:flex;align-items:center;gap:18px;min-height:36px;padding:6px 9px 6px 12px;border:1px solid var(--app-line);border-radius:8px;background:var(--app-surface);color:var(--app-muted);font-size:11px}
    .command-open kbd,.command-dialog kbd,.shortcut-list kbd{border:1px solid var(--app-line);border-radius:5px;padding:3px 6px;color:var(--app-subtle);background:var(--app-surface-soft);font:10px ui-monospace,SFMono-Regular,Consolas,monospace;white-space:nowrap}
    body[data-appearance] .lang-toggle{min-width:40px;min-height:36px;border-color:var(--app-line);color:var(--app-muted);background:var(--app-surface);font-size:10px}
    body[data-appearance] .shell.app-content{max-width:1120px;width:100%;margin:0 auto;padding:34px 0 52px}.page-view{max-width:1040px;min-width:0}.page-view[hidden]{display:none!important}.page-view .intro{max-width:740px;color:var(--app-muted);font-size:14px}
    .page-view .workspace.workspace--single{display:block}.page-view .workspace--single>.panel{width:100%;max-width:920px}
    body[data-appearance] .panel,body[data-appearance] .stat{border:1px solid var(--app-line);border-radius:var(--app-radius-lg);background:var(--app-surface);color:var(--app-text);box-shadow:var(--app-shadow)}body[data-appearance] .panel{padding:24px}
    body[data-appearance] label{color:var(--app-muted);font-size:12px}body[data-appearance] input,body[data-appearance] select,body[data-appearance] textarea{border-color:var(--app-line);border-radius:9px;background:var(--app-surface-soft);color:var(--app-text);font-size:13px}
    body[data-appearance] input::placeholder,body[data-appearance] textarea::placeholder{color:var(--app-subtle);opacity:1}body[data-appearance] input:focus,body[data-appearance] select:focus,body[data-appearance] textarea:focus{border-color:var(--app-accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--app-accent) 15%,transparent)}
    body[data-appearance] .help,body[data-appearance] .field-help,body[data-appearance] .read-only-note,body[data-appearance] .subhead,body[data-appearance] .detail-meta{color:var(--app-muted)}body[data-appearance] .eyebrow{color:var(--app-subtle)}
    body[data-appearance] .secondary,body[data-appearance] .download-link{border-color:var(--app-line);border-radius:8px;background:var(--app-surface-soft);color:var(--app-muted)}body[data-appearance] .secondary:hover,body[data-appearance] .download-link:hover{border-color:var(--app-accent);color:var(--app-text)}
    body[data-appearance] .primary{border-radius:9px;background:var(--app-accent-strong);color:#fff;box-shadow:none}body[data-appearance] .primary:hover:not(:disabled){background:var(--app-accent);color:#101a2b}
    body[data-appearance] .status.info{color:var(--app-accent);background:color-mix(in srgb,var(--app-accent) 10%,var(--app-surface));border-color:color-mix(in srgb,var(--app-accent) 26%,var(--app-line))}
    body[data-appearance] .status.success{color:var(--app-success);background:color-mix(in srgb,var(--app-success) 9%,var(--app-surface));border-color:color-mix(in srgb,var(--app-success) 22%,var(--app-line))}
    body[data-appearance] .status.error{color:var(--app-danger);background:color-mix(in srgb,var(--app-danger) 9%,var(--app-surface));border-color:color-mix(in srgb,var(--app-danger) 22%,var(--app-line))}
    body[data-appearance] .history-item,body[data-appearance] .delivery,body[data-appearance] .evidence-card,body[data-appearance] .investigation-summary,body[data-appearance] .comparison-delta,body[data-appearance] .investigation-history-item,body[data-appearance] .timeline-entry{border-color:var(--app-line);background:var(--app-surface-soft);color:var(--app-text)}
    body[data-appearance] .history-name,body[data-appearance] .delivery-name,body[data-appearance] .timeline-title,body[data-appearance] .evidence-card h4,body[data-appearance] .comparison-delta strong{color:var(--app-text)}
    body[data-appearance] .history-meta,body[data-appearance] .delivery-id,body[data-appearance] .timeline-time,body[data-appearance] .timeline-meta,body[data-appearance] .comparison-delta p,body[data-appearance] .evidence-card p,body[data-appearance] .evidence-card ul{color:var(--app-muted)}
    body[data-appearance] .advanced-section{border-color:var(--app-line);background:var(--app-surface)}body[data-appearance] .advanced-section>summary{color:var(--app-text)}body[data-appearance] .advanced-section>.investigation-panel{border-color:var(--app-line)}
    body[data-appearance] .scenario-builder,body[data-appearance] .builder-event,body[data-appearance] .scenario-empty{border-color:var(--app-line);background:var(--app-surface-soft)}body[data-appearance] .scenario-builder summary,body[data-appearance] .scenario-empty strong{color:var(--app-text)}body[data-appearance] .scenario-empty{color:var(--app-muted)}
    body[data-appearance] .stat-label{color:var(--app-muted)}body[data-appearance] .stat-value{color:var(--app-text)}body[data-appearance] .stat-note{color:var(--app-subtle)}.stats[hidden]{display:none!important}
    .help-intro,.settings-intro{max-width:720px;margin:0 0 22px}.help-intro h2,.settings-intro h2{margin:5px 0 8px;color:var(--app-text);font-size:20px;letter-spacing:-.4px}.help-intro p,.settings-intro p{margin:0;color:var(--app-muted);font-size:13px;line-height:1.65}
    .reference-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:18px 0}.reference-card{min-width:0;padding:18px;border:1px solid var(--app-line);border-radius:var(--app-radius);background:var(--app-surface);box-shadow:var(--app-shadow)}
    .reference-card h3,.settings-section h3{margin:0 0 7px;color:var(--app-text);font-size:13px;font-weight:680}.reference-card p,.settings-section p,.help-links-panel p{margin:0;color:var(--app-muted);font-size:12px;line-height:1.65}.reference-card small{display:block;margin-top:12px;color:var(--app-subtle);font-size:10px}.reference-card code{color:var(--app-accent)}
    .shortcut-panel,.help-links-panel{margin-top:14px}.shortcut-list{display:grid;gap:0;margin:4px 0 16px}.shortcut-list>div{display:flex;justify-content:space-between;align-items:center;gap:16px;min-height:42px;border-bottom:1px solid var(--app-line);color:var(--app-muted);font-size:12px}.shortcut-list>div:last-child{border-bottom:0}
    .settings-panel{max-width:860px}.settings-section{display:grid;grid-template-columns:minmax(0,1fr) minmax(220px,.8fr);align-items:center;gap:26px;padding:19px 0;border-bottom:1px solid var(--app-line)}.settings-section:first-child{padding-top:0}.settings-control{min-width:0}.settings-control label{margin-top:0}.settings-control input,.settings-control select{margin:0}
    .settings-checkbox{display:flex;align-items:center;gap:10px;margin:0;color:var(--app-muted)}.settings-checkbox input{width:16px;min-height:16px;margin:0;accent-color:var(--app-accent-strong)}
    .settings-actions{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-top:20px}.settings-actions .primary{width:auto;margin:0}.settings-local-note{margin:15px 0 0;color:var(--app-subtle);font-size:10px}
    .sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
    .toast-region{position:fixed;z-index:1000;right:22px;bottom:20px;display:grid;gap:9px;width:min(390px,calc(100vw - 32px));pointer-events:none}
    .toast{display:flex;align-items:flex-start;gap:12px;padding:13px 14px;border:1px solid var(--app-line);border-radius:10px;background:var(--app-surface);color:var(--app-text);box-shadow:var(--app-shadow);font-size:12px;line-height:1.55;pointer-events:auto;animation:toast-in .16s ease-out}
    .toast:before{content:"";flex:0 0 7px;width:7px;height:7px;margin-top:5px;border-radius:50%;background:var(--app-accent)}.toast.success:before{background:var(--app-success)}.toast.error:before{background:var(--app-danger)}
    .toast-message{flex:1;min-width:0}.toast-close{border:0;padding:0 2px;color:var(--app-muted);background:transparent;font-size:17px;line-height:1}.toast.leaving{opacity:0;transform:translateY(5px);transition:opacity .16s ease,transform .16s ease}
    @keyframes toast-in{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
    .command-dialog{width:min(560px,calc(100vw - 28px));max-width:none;max-height:min(680px,calc(100vh - 40px));margin:auto;padding:0;overflow:hidden;border:1px solid var(--app-line);border-radius:14px;background:var(--app-surface);color:var(--app-text);box-shadow:0 24px 90px rgba(0,0,0,.34)}
    .command-dialog::backdrop{background:rgba(3,8,18,.62);backdrop-filter:blur(3px)}.command-dialog-head{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;padding:18px 20px 14px}.command-dialog-head h2{margin-top:5px;color:var(--app-text);font-size:16px}
    .dialog-close{width:30px;height:30px;border:1px solid var(--app-line);border-radius:7px;color:var(--app-muted);background:var(--app-surface-soft);font-size:19px;line-height:1}
    .command-search{display:block;width:calc(100% - 32px);margin:0 16px 10px}.command-results{max-height:390px;overflow:auto;padding:0 10px 10px}.command-option{display:flex;justify-content:space-between;align-items:center;gap:12px;width:100%;padding:11px 12px;border:0;border-radius:8px;background:transparent;color:var(--app-text);text-align:left}
    .command-option:hover,.command-option:focus-visible{background:var(--app-surface-raised)}.command-option small{display:block;margin-top:3px;color:var(--app-subtle);font-size:10px}.command-empty{padding:18px 12px;color:var(--app-muted);font-size:12px}
    .command-dialog-foot{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:11px 18px;border-top:1px solid var(--app-line);color:var(--app-subtle);font-size:10px}.shortcuts-dialog{width:min(460px,calc(100vw - 28px));padding-bottom:12px}.shortcuts-dialog .shortcut-list{padding:0 20px}.command-dialog-foot{margin-top:8px}
    @media(max-width:900px){body[data-appearance] .app-layout{grid-template-columns:1fr}body[data-appearance] .app-sidebar{position:sticky;z-index:30;height:auto;min-height:0;flex-direction:row;align-items:center;gap:16px;padding:12px 18px;border-right:0;border-bottom:1px solid var(--app-line)}.sidebar-brand{flex:0 0 auto;padding:0}.sidebar-brand .mark{width:34px;height:34px;flex-basis:34px}.sidebar-brand-copy small{display:none}.sidebar-nav{display:flex;flex:1;gap:3px;min-width:0;overflow-x:auto}.nav-item{width:auto;min-height:36px;flex:0 0 auto;gap:7px;padding:7px 9px}.nav-icon{width:auto}.sidebar-footer{display:none}.app-main-shell{padding:0 24px}body[data-appearance] .app-topbar{min-height:94px}body[data-appearance] .shell.app-content{padding-top:28px}}
    @media(max-width:620px){body[data-appearance] .app-sidebar{align-items:flex-start;flex-direction:column;gap:10px;padding:11px 14px 9px}.sidebar-nav{width:100%}.nav-item{font-size:11px}.app-main-shell{padding:0 15px}body[data-appearance] .app-topbar{align-items:flex-start;flex-direction:column;gap:12px;padding:19px 0 16px}.header-actions{width:100%}.command-open{flex:1;justify-content:space-between}body[data-appearance] .shell.app-content{padding-top:22px}.reference-grid{grid-template-columns:1fr}.settings-section{grid-template-columns:1fr;gap:12px}.shortcut-list>div{align-items:flex-start;flex-direction:column;gap:6px;padding:10px 0}.toast-region{right:12px;bottom:12px}}
    @media(prefers-reduced-motion:reduce){.toast,.toast.leaving{animation:none!important;transition:none!important}}


    body[data-appearance] .quickstart{color:var(--app-muted);border-bottom-color:var(--app-line)}
    body[data-appearance] .quickstart>summary{color:var(--app-text)}
    body[data-appearance] .quickstart>summary span,body[data-appearance] .quickstart p{color:var(--app-muted)}
    body[data-appearance] .quick-step{border-left-color:var(--app-line)}
    body[data-appearance] .quick-step strong{color:var(--app-text)}
    body[data-appearance] .quickstart code{color:var(--app-accent)}
    .copy-commands-panel{margin-top:14px}
    .command-copy-row{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:10px 0;border-bottom:1px solid var(--app-line)}
    .command-copy-row:last-child{border-bottom:0}
    .command-copy-row code{min-width:0;color:var(--app-accent);font-size:11px;overflow-wrap:anywhere}
    .command-copy-row .secondary{flex:0 0 auto}
    @media(max-width:900px){.sidebar-footer{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:0}.sidebar-footer .local-pill{font-size:9px;padding:6px 8px}.receiver-sidebar-status{font-size:10px;padding:0 3px}}
    @media(max-width:620px){.sidebar-footer{display:flex}.sidebar-footer .local-pill{width:auto}.command-copy-row{align-items:flex-start}}


    .setup-panel{margin:0 0 24px;padding:24px 26px}
    .setup-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:18px;margin-bottom:18px}
    .setup-heading h2{margin:5px 0 6px;font-size:17px}
    .setup-heading p{margin:0;color:var(--app-muted);font-size:12px;line-height:1.6}
    .setup-progress{display:grid;place-items:center;flex:0 0 46px;width:46px;height:46px;border:1px solid var(--app-line);border-radius:50%;color:var(--app-text);font-size:12px;font-weight:700}
    .setup-steps{display:grid;gap:0}
    .setup-step{display:grid;grid-template-columns:30px minmax(0,1fr) auto;align-items:center;gap:13px;min-height:67px;padding:11px 0;border-top:1px solid var(--app-line)}
    .setup-step-number{display:grid;place-items:center;width:27px;height:27px;border:1px solid var(--app-line);border-radius:50%;color:var(--app-muted);font-size:11px}
    .setup-step[data-state="complete"] .setup-step-number{border-color:var(--app-success);background:var(--app-success);color:#fff}
    .setup-step-copy{display:grid;gap:4px;min-width:0}
    .setup-step-copy strong{color:var(--app-text);font-size:12px;font-weight:650}
    .setup-step-copy span{color:var(--app-muted);font-size:11px;line-height:1.5;overflow-wrap:anywhere}
    .setup-step[data-state="complete"] .setup-step-copy span{color:var(--app-success)}
    .setup-step[data-state="failed"] .setup-step-number{border-color:var(--app-danger);color:var(--app-danger)}
    .setup-step[data-state="failed"] .setup-step-copy span{color:var(--app-danger)}
    .setup-step .secondary,.setup-run-button{width:auto;margin:0;white-space:nowrap}
    .setup-run-button{padding:9px 13px;font-size:11px}
    .setup-checks{margin-top:13px;color:var(--app-muted);font-size:11px;line-height:1.6}
    .setup-checks[data-state="ready"]{color:var(--app-success)}
    .setup-checks[data-state="attention"]{color:var(--app-warning)}
    .preflight-results{display:grid;gap:7px;margin-top:12px}
    .preflight-row{display:grid;gap:3px;padding:9px 11px;border:1px solid var(--app-line);border-radius:8px;background:var(--app-surface-soft)}
    .preflight-row strong{font-size:10px;color:var(--app-text)}
    .preflight-row span{font-size:10px;color:var(--app-muted);line-height:1.5;overflow-wrap:anywhere}
    .preflight-row[data-state="fail"] strong{color:var(--app-danger)}
    .preflight-row[data-state="warn"] strong{color:var(--app-warning)}
    .preflight-row[data-state="pass"] strong{color:var(--app-success)}
    .setup-note{margin:10px 0 0;color:var(--app-subtle);font-size:10px;line-height:1.55}
    .setup-note code{color:var(--app-accent)}
    @media(max-width:620px){.setup-panel{padding:19px}.setup-heading{gap:10px}.setup-step{grid-template-columns:27px minmax(0,1fr);gap:10px}.setup-step .secondary,.setup-run-button{grid-column:2;justify-self:start;margin-top:2px}.setup-progress{width:40px;height:40px;flex-basis:40px}}


    .scenario-library{display:grid;gap:12px;margin:17px 0 18px}
    .scenario-library-toolbar{display:grid;grid-template-columns:minmax(0,1fr) 150px;gap:9px;align-items:center}
    .scenario-library-toolbar input,.scenario-library-toolbar select{min-height:38px;padding:8px 11px;font-size:11px}
    .scenario-library-count{color:var(--app-subtle);font-size:10px}
    .scenario-library-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}
    .scenario-card{display:grid;gap:9px;min-width:0;padding:13px;border:1px solid var(--app-line);border-radius:11px;background:var(--app-surface-soft)}
    .scenario-card[data-selected="true"]{border-color:var(--app-accent);box-shadow:0 0 0 2px color-mix(in srgb,var(--app-accent) 15%,transparent)}
    .scenario-card-top{display:flex;align-items:flex-start;justify-content:space-between;gap:9px}
    .scenario-card-title{min-width:0;padding:0;border:0;background:transparent;color:var(--app-text);font-size:12px;font-weight:700;text-align:left;overflow-wrap:anywhere;cursor:pointer}
    .scenario-card-file{margin-top:4px;color:var(--app-subtle);font-size:9px;overflow-wrap:anywhere}
    .scenario-card-description{margin:0;color:var(--app-muted);font-size:10px;line-height:1.55;overflow-wrap:anywhere}
    .scenario-card-meta{color:var(--app-subtle);font-size:9px}
    .scenario-card-status{flex:0 0 auto;padding:4px 7px;border-radius:6px;background:var(--app-line);color:var(--app-muted);font-size:9px;font-weight:750}
    .scenario-card-status.valid{color:var(--app-success);background:color-mix(in srgb,var(--app-success) 12%,transparent)}
    .scenario-card-status.invalid{color:var(--app-danger);background:color-mix(in srgb,var(--app-danger) 12%,transparent)}
    .scenario-card-actions{display:flex;flex-wrap:wrap;gap:6px}
    .scenario-card-actions .secondary{padding:6px 8px;font-size:10px}
    .scenario-library-empty{grid-column:1/-1;padding:16px;border:1px dashed var(--app-line);border-radius:9px;color:var(--app-muted);font-size:11px;line-height:1.6}
    .scenario-editor,.scenario-duplicate{margin-top:12px;border:1px solid var(--app-line);border-radius:10px;background:var(--app-surface-soft)}
    .scenario-editor>summary,.scenario-duplicate>summary{padding:12px 13px;color:var(--app-text);font-size:11px;font-weight:700;cursor:pointer}
    .scenario-editor-body,.scenario-duplicate-body{padding:0 13px 13px}
    .scenario-editor-body textarea{min-height:280px;font:11px/1.6 ui-monospace,SFMono-Regular,Consolas,monospace}
    .scenario-editor-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:9px}
    .scenario-editor-actions .primary,.scenario-editor-actions .secondary{width:auto;margin:0}
    .scenario-editor-status{margin-top:8px}
    .scenario-duplicate-row{display:flex;align-items:end;gap:8px}
    .scenario-duplicate-row>div{flex:1;min-width:0}
    .scenario-duplicate-row label{margin-top:0}
    .scenario-duplicate-row .primary{width:auto;margin:0;white-space:nowrap}
    @media(max-width:620px){.scenario-library-toolbar{grid-template-columns:1fr}.scenario-library-list{grid-template-columns:1fr}.scenario-duplicate-row{align-items:stretch;flex-direction:column}.scenario-duplicate-row .primary{width:100%}}
      .runs-toolbar{display:grid;grid-template-columns:minmax(220px,2fr) repeat(3,minmax(125px,1fr)) auto;gap:8px;align-items:center;margin:15px 0 8px}
    .runs-toolbar input,.runs-toolbar select{width:100%;min-width:0;margin:0}
    .runs-toolbar .secondary{white-space:nowrap}
    .runs-filter-summary{color:var(--app-muted,#91a0b8);font-size:12px;margin:7px 0 11px}
    .run-progress{display:flex;align-items:center;gap:12px;border:1px solid var(--app-line,#28374e);border-radius:12px;padding:13px 15px;margin:14px 0;background:var(--app-surface-soft,#0f1727)}
    .run-progress[hidden]{display:none}
    .run-progress strong,.run-progress small{display:block}
    .run-progress strong{font-size:13px;color:var(--app-text,#eaf0f8)}
    .run-progress small{font-size:12px;color:var(--app-muted,#9aa8bd);margin-top:3px;line-height:1.5}
    .run-progress-spinner{width:18px;height:18px;flex:0 0 18px;border:2px solid var(--app-line,#28374e);border-top-color:var(--app-accent,#8eb7ff);border-radius:50%;animation:hookstorm-spin .8s linear infinite}
    @keyframes hookstorm-spin{to{transform:rotate(360deg)}}
    .run-actions{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
    .run-actions .secondary,.run-guidance .secondary{width:auto;margin:0}
    .run-verdict{font-size:16px;font-weight:750;line-height:1.5;margin:10px 0 4px;color:var(--app-text,#eaf0f8)}
    .run-comparison,.run-guidance{border:1px solid var(--app-line,#28374e);border-radius:12px;padding:14px;margin:13px 0;background:var(--app-surface-soft,#0f1727)}
    .run-comparison[hidden]{display:none}
    .run-comparison[data-state="better"]{border-color:color-mix(in srgb,var(--app-success,#46c99e) 40%,var(--app-line,#28374e))}
    .run-comparison[data-state="worse"]{border-color:color-mix(in srgb,var(--app-danger,#f07d86) 40%,var(--app-line,#28374e))}
    .comparison-heading{font-size:13px;font-weight:800;color:var(--app-text,#eaf0f8)}
    .comparison-note{font-size:12px;line-height:1.5;color:var(--app-muted,#9aa8bd);margin:7px 0}
    .run-comparison-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-top:12px}
    .run-comparison-metric{border:1px solid var(--app-line,#28374e);border-radius:9px;padding:10px;min-width:0}
    .run-comparison-metric span,.run-comparison-metric strong,.run-comparison-metric small{display:block}
    .run-comparison-metric span{font-size:11px;color:var(--app-muted,#9aa8bd)}
    .run-comparison-metric strong{font-size:17px;margin:5px 0;color:var(--app-text,#eaf0f8)}
    .run-comparison-metric small{font-size:10px;color:var(--app-subtle,#71819a);overflow-wrap:anywhere}
    .run-guidance>strong{display:block;font-size:12px;margin:4px 0}
    .run-guidance p{font-size:12px;color:var(--app-muted,#9aa8bd);line-height:1.55;margin:5px 0 10px}
    .sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
    @media(max-width:850px){.runs-toolbar{grid-template-columns:repeat(2,minmax(0,1fr))}.runs-toolbar input{grid-column:1/-1}}
    @media(max-width:560px){.runs-toolbar{grid-template-columns:1fr}.runs-toolbar input{grid-column:auto}.run-comparison-grid{grid-template-columns:1fr}.run-actions .secondary{flex:1 1 100%}}
    @media(prefers-reduced-motion:reduce){.run-progress-spinner{animation:none}}
      #investigation-event-options{max-width:100%}
    #investigation-form .field-help{line-height:1.55}
    #investigation-panel .panel-head{margin-bottom:18px}
    #investigation-panel .run-investigation{min-width:220px}
    #investigation-result{scroll-margin-top:24px}
    @media(max-width:640px){#investigation-panel .run-investigation{width:100%}}
  </style>
</head>
<body data-theme="minimal">
  <div class="app-layout">
    <aside class="app-sidebar" aria-label="HookStorm navigation">
      <a class="sidebar-brand" href="#start" aria-label="HookStorm Start">
        <span class="mark" aria-hidden="true">H</span>
        <span class="sidebar-brand-copy"><strong>HookStorm</strong><small>LOCAL CONSOLE · <span id="version">—</span></small></span>
      </a>
      <nav class="sidebar-nav" aria-label="Main navigation">
        <button class="nav-item is-active" type="button" data-nav-page="start" aria-current="page"><span class="nav-icon" aria-hidden="true">⌂</span><span>Start</span></button>
        <button class="nav-item" type="button" data-nav-page="tests"><span class="nav-icon" aria-hidden="true">＋</span><span>Tests</span></button>
        <button class="nav-item" type="button" data-nav-page="runs"><span class="nav-icon" aria-hidden="true">↗</span><span>Runs</span></button>
        <button class="nav-item" type="button" data-nav-page="debug"><span class="nav-icon" aria-hidden="true">⌕</span><span>Debug</span></button>
        <button class="nav-item" type="button" data-nav-page="help"><span class="nav-icon" aria-hidden="true">?</span><span>Help</span></button>
        <button class="nav-item" type="button" data-nav-page="settings"><span class="nav-icon" aria-hidden="true">⚙</span><span>Settings</span></button>
      </nav>
      <div class="sidebar-footer">
        <div class="local-pill" title="HookStorm runs only on this computer. The local console is not a hosted service."><span class="dot"></span> LOCAL ONLY · THIS COMPUTER</div>
        <div class="receiver-sidebar-status" id="receiver-sidebar-status" role="status" aria-live="polite"><span class="receiver-status-dot" aria-hidden="true"></span><span id="receiver-sidebar-label">Receiver not checked</span></div>
      </div>
    </aside>
    <div class="app-main-shell">
      <header class="app-topbar">
        <div class="page-heading"><div class="eyebrow">HOOKSTORM WORKSPACE</div><h1 id="page-title">Start</h1><p class="subhead" id="page-subtitle">Your local webhook testing workspace</p></div>
        <div class="header-actions">
          <button class="command-open" id="command-open" type="button" aria-label="Open command palette"><span class="command-open-label">Search or jump to…</span><kbd>Ctrl K</kbd></button>
          <button class="lang-toggle" id="language-toggle" type="button" aria-label="Switch language to Russian">RU</button>
        </div>
      </header>
      <main class="shell app-content">
        <section class="page-view" id="page-start" data-page-view="start">
    <p class="intro">Create a simple webhook scenario with the guided form or select an existing YAML file, then run it against a local receiver and inspect sanitized history. Every run uses HookStorm's existing Python core.</p>

    <section class="panel setup-panel" id="first-run-setup" aria-labelledby="first-run-title">
      <div class="setup-heading">
        <div>
          <div class="eyebrow">YOUR FIRST TEST</div>
          <h2 id="first-run-title">Run a webhook test on this computer</h2>
          <p>Choose a scenario, check your local receiver, then send one test event.</p>
        </div>
        <div class="setup-progress" id="setup-progress" aria-label="Setup progress">0/3</div>
      </div>
      <div class="setup-steps">
        <div class="setup-step" id="setup-step-scenario" data-state="pending">
          <span class="setup-step-number">1</span>
          <div class="setup-step-copy"><strong>Choose a scenario</strong><span id="setup-scenario-state">No scenario selected yet</span></div>
          <button class="secondary" id="setup-choose-scenario" type="button">Choose</button>
        </div>
        <div class="setup-step" id="setup-step-receiver" data-state="pending">
          <span class="setup-step-number">2</span>
          <div class="setup-step-copy"><strong>Start your local receiver</strong><span id="setup-receiver-state">Not checked yet</span></div>
          <button class="secondary" id="setup-preflight" type="button">Check setup</button>
        </div>
        <div class="setup-step" id="setup-step-run" data-state="pending">
          <span class="setup-step-number">3</span>
          <div class="setup-step-copy"><strong>Run your first test</strong><span id="setup-run-state">No successful run yet</span></div>
          <button class="primary setup-run-button" id="setup-run-first" type="button">Run first test</button>
        </div>
      </div>
      <div class="setup-checks" id="setup-preflight-state" role="status" aria-live="polite">Setup checks have not been run yet.</div>
      <div class="preflight-results" id="setup-preflight-results" hidden aria-live="polite"></div>
      <p class="setup-note">The setup check only validates configuration and opens a local TCP connection. It does not send a webhook.</p>
      <p class="setup-note">Need a receiver? From the project folder run <code>python examples/receiver.py</code>.</p>
    </section>
    <details class="quickstart" aria-label="First run guide">
      <summary>First time here? <span>Open the 3-step quickstart</span></summary>
      <div class="quickstart-content">
      <div class="quickstart-intro">
        <div class="eyebrow">New here?</div>
        <h2>Start with three small steps</h2>
        <p>No provider account or production endpoint is needed. Keep the receiver on this machine.</p>
      </div>
      <div class="quick-step">
        <strong>1 · Check the installation</strong>
        <p>In a terminal, run <code>hookstorm demo</code>. It starts its own temporary receiver and writes a report.</p>
      </div>
      <div class="quick-step">
        <strong>2 · Start a test receiver</strong>
        <p>From the repository, run <code>python examples/receiver.py</code>, then choose a YAML scenario below or create one with the guided form.</p>
      </div>
      <div class="quick-step">
        <strong>3 · Run and inspect</strong>
        <p>Keep the target on <code>127.0.0.1</code>. Open a recent run to inspect attempts and download a report. <a href="https://github.com/blvxx/HookStorm/blob/main/docs/onboarding.md">Full first-run guide</a>.</p>
      </div>
      </div>
    </details>
        </section>
        <section class="page-view" id="page-tests" data-page-view="tests" hidden>
<section class="workspace workspace--single">
      <div class="panel">
        <div class="panel-head"><div><div class="eyebrow">01 / Run a test</div><h2 style="margin-top:5px">Scenario runner</h2></div></div>
        <label for="scenario">YAML scenario</label>
        <select id="scenario"><option value="">Loading scenarios…</option></select>
        <div class="help" id="scenario-help">Choose a scenario from the configured directory.</div>
        <div class="scenario-empty" id="scenario-empty" role="status" hidden></div>
        <section class="scenario-library" aria-label="Scenario library">
          <div class="scenario-library-toolbar">
            <input id="scenario-search" type="search" placeholder="Search scenarios by name or file…" autocomplete="off">
            <select id="scenario-filter" aria-label="Filter scenarios">
              <option value="all">All scenarios</option>
              <option value="valid">Valid only</option>
              <option value="invalid">Invalid only</option>
            </select>
          </div>
          <div class="scenario-library-count" id="scenario-library-count" aria-live="polite"></div>
          <div class="scenario-library-list" id="scenario-library-list"></div>
        </section>
        <details class="scenario-editor" id="scenario-editor">
          <summary>Edit selected YAML</summary>
          <div class="scenario-editor-body">
            <p class="field-help">Edit the complete scenario file. HookStorm validates the YAML before saving; the selected file is updated atomically. Do not put secrets, API keys, or real customer data in scenario files.</p>
            <textarea id="scenario-editor-content" rows="16" maxlength="1048576" spellcheck="false" placeholder="Select Edit YAML on a valid scenario to load its contents." disabled></textarea>
            <div class="scenario-editor-actions">
              <button class="primary" id="scenario-editor-save" type="button" disabled>Validate and save changes</button>
              <button class="secondary" id="scenario-editor-reload" type="button" disabled>Reload from disk</button>
            </div>
            <div class="status scenario-editor-status" id="scenario-editor-status" role="status" aria-live="polite"></div>
          </div>
        </details>
        <details class="scenario-duplicate" id="scenario-duplicate">
          <summary>Duplicate selected scenario</summary>
          <div class="scenario-duplicate-body">
            <div class="scenario-duplicate-row">
              <div><label for="scenario-duplicate-name">New scenario name</label><input id="scenario-duplicate-name" type="text" maxlength="120" placeholder="Copy of payment retry"></div>
              <button class="primary" id="scenario-duplicate-submit" type="button">Create duplicate</button>
            </div>
            <div class="status" id="scenario-duplicate-status" role="status" aria-live="polite"></div>
            <p class="field-help">The original file remains unchanged. The duplicate keeps the same event IDs and delivery behavior; review them before running against a receiver that keeps global deduplication state.</p>
          </div>
        </details>
        <details class="scenario-builder" id="scenario-builder">
          <summary>Create a scenario with a simple form</summary>
          <form id="scenario-create-form">
            <label for="scenario-builder-name">Scenario name</label>
            <input id="scenario-builder-name" type="text" maxlength="120" placeholder="Order webhook smoke test" required>
            <div class="subsection-title">Events</div>
            <div id="scenario-builder-events" class="scenario-events">
              <section class="builder-event" data-event-card>
                <div class="form-grid">
                  <div><label>Event type</label><input data-field="event-type" type="text" maxlength="256" value="order.created" required></div>
                  <div><label>Event ID</label><input data-field="event-id" type="text" maxlength="256" value="evt_order_created_001" required></div>
                  <div><label>Expected HTTP status codes</label><input data-field="expect-status" type="text" value="200" placeholder="200 or 200, 201" required></div>
                </div>
                <label>JSON payload</label>
                <textarea data-field="payload" rows="5" spellcheck="false" required>{"order_id":"order_demo_001","amount":4990,"currency":"USD"}</textarea>
                <label>Expected JSON fields (optional)</label>
                <textarea data-field="expect-json" rows="3" spellcheck="false" placeholder='{"accepted":true}'></textarea>
                <div class="event-actions"><span class="field-help">Event IDs must be unique within this scenario.</span><button class="secondary remove-event" type="button" disabled>Remove event</button></div>
              </section>
            </div>
            <button class="secondary" id="scenario-add-event" type="button">+ Add another event</button>
            <div class="subsection-title">Delivery behavior</div>
            <div class="form-grid">
              <div><label for="scenario-builder-order">Event order</label><select id="scenario-builder-order"><option value="in_order">In order</option><option value="reverse">Reverse order</option></select></div>
              <div><label for="scenario-builder-duplicates">Duplicate deliveries per event</label><input id="scenario-builder-duplicates" type="number" min="0" max="5" step="1" value="0"></div>
              <div><label for="scenario-builder-delay">Delay before each delivery (ms)</label><input id="scenario-builder-delay" type="number" min="0" max="60000" step="1" value="0"></div>
              <div><label for="scenario-builder-timeout">Request timeout (ms)</label><input id="scenario-builder-timeout" type="number" min="1" max="300000" step="1" value="5000"></div>
              <div><label for="scenario-builder-concurrency">Concurrent events</label><input id="scenario-builder-concurrency" type="number" min="1" max="50" step="1" value="1"></div>
              <div><label for="scenario-builder-attempts">Maximum attempts</label><input id="scenario-builder-attempts" type="number" min="1" max="10" step="1" value="1"></div>
              <div><label for="scenario-builder-backoff">Retry delay (ms)</label><input id="scenario-builder-backoff" type="number" min="0" max="60000" step="1" value="0"></div>
            </div>
            <div class="subsection-title">Webhook signature</div>
            <div class="form-grid">
              <div><label for="scenario-builder-signature-provider">Signature provider</label><select id="scenario-builder-signature-provider"><option value="generic">Generic HMAC</option><option value="stripe">Stripe</option><option value="github">GitHub</option><option value="shopify">Shopify</option><option value="standard_webhooks">Standard Webhooks v1</option></select></div>
              <div><label for="scenario-builder-signature-mode">Signature mode</label><select id="scenario-builder-signature-mode"><option value="none">No signature</option><option value="valid">Valid signature</option><option value="invalid">Invalid signature</option><option value="missing">Missing signature</option></select></div>
              <div><label for="scenario-builder-signature-offset">Timestamp offset (seconds)</label><input id="scenario-builder-signature-offset" type="number" min="-86400" max="86400" step="1" value="0"></div>
            </div>
            <div class="field-help">For valid or invalid signatures, set HOOKSTORM_SECRET in the environment where HookStorm runs. Standard Webhooks requires a whsec_ secret. The secret is never entered here or saved in YAML.</div>
            <div class="subsection-title">Verify receiver state after delivery</div>
            <label class="source-chip"><input id="scenario-builder-verify-enabled" type="checkbox"> Enable read-only GET verification</label>
            <div class="form-grid">
              <div><label for="scenario-builder-verify-url">Verification URL</label><input id="scenario-builder-verify-url" type="url" maxlength="2048" placeholder="http://127.0.0.1:8000/__hookstorm/state"></div>
              <div><label for="scenario-builder-verify-status">Expected HTTP status codes</label><input id="scenario-builder-verify-status" type="text" value="200" placeholder="200 or 200, 202"></div>
              <div><label for="scenario-builder-verify-timeout">Verification timeout (ms)</label><input id="scenario-builder-verify-timeout" type="number" min="1" max="300000" step="1" value="5000"></div>
              <div><label for="scenario-builder-verify-auth">Authentication</label><select id="scenario-builder-verify-auth"><option value="none">No authentication</option><option value="bearer">Bearer token</option><option value="api_key">API key</option></select></div>
              <div><label for="scenario-builder-verify-env">Credential environment variable</label><input id="scenario-builder-verify-env" type="text" maxlength="128" placeholder="HOOKSTORM_VERIFY_TOKEN"></div>
              <div><label for="scenario-builder-verify-header">API-key header (optional)</label><input id="scenario-builder-verify-header" type="text" maxlength="128" value="X-API-Key"></div>
            </div>
            <label for="scenario-builder-verify-json">Expected receiver state (JSON object)</label>
            <textarea id="scenario-builder-verify-json" rows="4" spellcheck="false" placeholder='{"processed_events":1}'></textarea>
            <div class="field-help">The endpoint must expose read-only state for the current run. HookStorm sends X-HookStorm-Run. Credentials are read from environment variables, never from this form. This local console accepts loopback verification URLs only; use the CLI with its explicit remote-target options for remote HTTPS checks.</div>
            <div class="field-help">Use synthetic test data only. Do not put credentials, API keys, or real customer data into a scenario file.</div>
            <button class="primary" id="scenario-create-submit" type="submit">Validate and save scenario</button>
            <div class="status" id="scenario-create-status" role="status" aria-live="polite"></div>
          </form>
        </details>

        <label for="target">Local receiver URL</label>
        <input id="target" type="url" spellcheck="false" value="http://127.0.0.1:8000/webhook" autocomplete="off">
        <div class="help">Only loopback targets are accepted in this UI. Remote hosts are rejected by HookStorm's existing target-safety checks.</div>
        <button class="secondary" id="check-receiver" type="button" style="margin-top:10px">Check receiver connection</button>
        <div class="help">This checks whether a process is listening on the selected host and port. It does not send a webhook or verify the route, payload, or expected response.</div>

        <button class="primary" id="run" type="button" disabled>Run scenario</button>
        <div class="status" id="status" role="status" aria-live="polite"></div>
        <div class="help" style="margin-top:18px">Signing and verification secrets are read from the HookStorm process environment. They are never requested by this page or sent back to the browser.</div>
      </div>
    </section>
        </section>
        <section class="page-view" id="page-runs" data-page-view="runs" hidden>
    <section class="stats" id="stats" aria-label="Recent activity">
      <div class="stat"><div class="stat-label">Runs in recent history</div><div class="stat-value" id="stat-runs">—</div><div class="stat-note">Latest 30 entries</div></div>
      <div class="stat"><div class="stat-label">Successful runs</div><div class="stat-value" id="stat-pass">—</div><div class="stat-note">Within this view</div></div>
      <div class="stat"><div class="stat-label">HTTP attempts</div><div class="stat-value" id="stat-attempts">—</div><div class="stat-note">Across recent runs</div></div>
    </section>
    <div class="panel">
      <div class="panel-head">
        <div><div class="eyebrow">02 / Local database</div><h2 style="margin-top:5px">Recent runs</h2><p class="subhead">Search, filter and inspect each local test run.</p></div>
        <button class="secondary" id="refresh" type="button">Refresh</button>
      </div>
      <div id="run-progress" class="run-progress" role="status" aria-live="polite" hidden>
        <span class="run-progress-spinner" aria-hidden="true"></span>
        <span><strong>Run in progress</strong><small>HookStorm is delivering this test. Results will appear here when the run finishes.</small></span>
      </div>
      <div class="runs-toolbar" aria-label="Run history filters">
        <label class="sr-only" for="runs-search">Search runs</label>
        <input id="runs-search" type="search" placeholder="Search runs by scenario or ID" autocomplete="off">
        <label class="sr-only" for="runs-status">Filter by result</label>
        <select id="runs-status"><option value="all">All results</option><option value="success">Successful</option><option value="failed">Failed</option></select>
        <label class="sr-only" for="runs-period">Filter by date</label>
        <select id="runs-period"><option value="all">Any time</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option></select>
        <label class="sr-only" for="runs-sort">Sort runs</label>
        <select id="runs-sort"><option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="slowest">Longest first</option></select>
        <button class="secondary" id="runs-clear-filters" type="button">Clear filters</button>
      </div>
      <div id="runs-filter-summary" class="runs-filter-summary" role="status" aria-live="polite">Showing 0 of 0 runs</div>
      <div id="history" class="history-list"><div class="empty">Loading run history…</div></div>
      <div id="detail" class="detail" hidden></div>
    </div>
    </section>
        <section class="page-view" id="page-debug" data-page-view="debug" hidden>
<details class="advanced-section">
      <summary><span>Saved analysis</span><small>Compare reports and recurring issues</small></summary>
    <section class="panel investigation-panel" id="investigation-history-panel">
      <div class="panel-head">
        <div><div class="eyebrow">03 / Saved analysis</div>
          <h2 style="margin-top:5px">Investigation history & recurring issues</h2>
          <p class="subhead">Saved reports stay in your local SQLite history. Reopen or compare them later.</p>
        </div>
        <button class="secondary" id="refresh-investigations" type="button">Refresh</button>
      </div>
      <div class="form-grid">
        <div><label for="investigation-baseline">Baseline report</label><select id="investigation-baseline"><option value="">Select baseline…</option></select></div>
        <div><label for="investigation-current">Current report</label><select id="investigation-current"><option value="">Select current…</option></select></div>
      </div>
      <button class="secondary" id="compare-investigations" type="button">Compare reports</button>
      <div class="status" id="comparison-status" role="status" aria-live="polite"></div>
      <div id="comparison-result" class="investigation-grid"></div>
      <div class="subsection-title">Saved investigations</div>
      <div id="saved-investigations" class="history-list"><div class="empty">No saved investigations yet.</div></div>
      <div class="subsection-title">Recurring findings</div>
      <div id="recurring-findings" class="investigation-grid"><div class="empty">Run multiple investigations to discover recurring findings.</div></div>
    </section>
    </details>

    <details class="advanced-section" id="investigation-details">
      <summary><span>Delivery investigation</span><small>Correlate local and provider evidence</small></summary>
    <section class="panel investigation-panel" id="investigation-panel">
      <div class="panel-head">
        <div>
          <div class="eyebrow">04 / Evidence correlation</div>
          <h2 style="margin-top:5px">Find out why a delivery failed</h2>
          <p class="subhead">Start with a local run. HookStorm will fill in the event, scenario and time window; then correlate receiver and provider evidence.</p>
        </div>
      </div>
      <form id="investigation-form">
        <div class="form-grid">
          <div>
            <label for="investigation-event-id">Event ID</label>
            <input id="investigation-event-id" type="text" maxlength="256" placeholder="Choose a run to load its event IDs" autocomplete="off" list="investigation-event-options" required>
            <datalist id="investigation-event-options"></datalist>
            <div class="field-help">Choose a run below. HookStorm will suggest its failed event, matching scenario and a focused time window. You can edit all suggestions.</div>
          </div>
          <div>
            <label for="investigation-run-id">Local HookStorm run</label>
            <select id="investigation-run-id" required><option value="">Select a local run…</option></select>
          </div>
          <div>
            <label for="investigation-scenario">Scenario used by that run</label>
            <select id="investigation-scenario" required><option value="">Select the matching YAML scenario…</option></select>
            <div class="field-help">The MCP correlation check compares the scenario fingerprint stored in the run.</div>
          </div>
          <div>
            <label for="investigation-provider">Provider source</label>
            <select id="investigation-provider">
              <option value="auto" selected>Auto-select configured provider</option>
              <option value="off">Do not query a provider</option>
              <option value="github">GitHub delivery API</option>
              <option value="stripe">Stripe Event API</option>
              <option value="shopify">Shopify CLI logs</option>
            </select>
            <div class="field-help">Provider credentials are read from environment variables, never from browser form fields.</div>
          </div>
        </div>

        <div class="form-grid">
          <div>
            <label for="investigation-start">Start of evidence window</label>
            <input id="investigation-start" type="datetime-local" required>
          </div>
          <div>
            <label for="investigation-end">End of evidence window</label>
            <input id="investigation-end" type="datetime-local" required>
            <div class="field-help">Receiver evidence queries support a maximum 24-hour window. Provider-specific lookups may use their own bounded time range.</div>
          </div>
          <div>
            <label for="investigation-evidence-path">Receiver JSONL / NDJSON path</label>
            <input id="investigation-evidence-path" type="text" placeholder="logs/receiver.jsonl" autocomplete="off">
            <div class="field-help">Relative to the evidence directory. Leave blank when using configured Loki/Datadog or OTLP only.</div>
          </div>
          <div>
            <label for="investigation-otel-path">OpenTelemetry OTLP JSON export path</label>
            <input id="investigation-otel-path" type="text" placeholder="exports/otel-logs.json" autocomplete="off">
          </div>
        </div>

        <div class="form-grid">
          <div>
            <label>Receiver evidence sources</label>
            <div class="source-row" id="investigation-sources">
              <label class="source-chip"><input type="checkbox" name="investigation-source" value="auto" checked> Auto-select configured sources</label>
              <label class="source-chip"><input type="checkbox" name="investigation-source" value="jsonl"> JSONL / NDJSON</label>
              <label class="source-chip"><input type="checkbox" name="investigation-source" value="otel"> OTLP JSON</label>
              <label class="source-chip"><input type="checkbox" name="investigation-source" value="loki"> Loki</label>
              <label class="source-chip"><input type="checkbox" name="investigation-source" value="datadog"> Datadog</label>
            </div>
            <div class="field-help">Choose one or more sources to compare them on one timeline. Auto-select must be used by itself.</div>
          </div>
          <div>
            <label for="investigation-request-id">Optional request ID</label>
            <input id="investigation-request-id" type="text" maxlength="256" placeholder="Exact receiver/provider request ID" autocomplete="off">
          </div>
          <div>
            <label for="investigation-provider-delivery-id">Optional provider delivery ID</label>
            <input id="investigation-provider-delivery-id" type="text" maxlength="256" placeholder="Provider delivery identifier" autocomplete="off">
          </div>
          <div>
            <label for="investigation-shopify-store">Shopify store (for Shopify source)</label>
            <input id="investigation-shopify-store" type="text" maxlength="256" placeholder="store.myshopify.com" autocomplete="off">
          </div>
          <div>
            <label for="investigation-shopify-since">Shopify lookback start</label>
            <input id="investigation-shopify-since" type="text" maxlength="32" value="24h" placeholder="24h, 6h, 30m" autocomplete="off">
          </div>
          <div>
            <label for="investigation-shopify-until">Shopify lookback end (optional)</label>
            <input id="investigation-shopify-until" type="text" maxlength="32" placeholder="12h, 1h" autocomplete="off">
          </div>
          <div>
            <label for="investigation-shopify-status">Shopify delivery status</label>
            <select id="investigation-shopify-status">
              <option value="failure" selected>Failures</option>
              <option value="success">Successes</option>
              <option value="any">All statuses</option>
            </select>
          </div>
        </div>

        <details style="margin-top:14px">
          <summary class="help" style="cursor:pointer">GitHub delivery identifiers (required only for GitHub source)</summary>
          <div class="form-grid">
            <div><label for="investigation-github-owner">GitHub owner</label><input id="investigation-github-owner" maxlength="100" placeholder="organization-or-user" autocomplete="off"></div>
            <div><label for="investigation-github-repo">Repository</label><input id="investigation-github-repo" maxlength="100" placeholder="repository" autocomplete="off"></div>
            <div><label for="investigation-github-hook">Webhook hook ID</label><input id="investigation-github-hook" type="number" min="1" step="1" placeholder="123456"></div>
            <div><label for="investigation-github-delivery">GitHub delivery ID</label><input id="investigation-github-delivery" type="number" min="1" step="1" placeholder="987654"></div>
          </div>
        </details>

        <button class="primary run-investigation" id="investigation-submit" type="submit">Build unified investigation</button>
        <div class="status" id="investigation-status" role="status" aria-live="polite"></div>
      </form>
      <div class="read-only-note">Read-only analysis. Provider adapters never request redelivery. The report distinguishes provider HTTP observations from receiver-side root-cause evidence; replay remains a separate, explicitly guarded MCP operation.</div>
      <div class="investigation-result" id="investigation-result" hidden></div>
    </section>
    </details>
        </section>
        <section class="page-view" id="page-help" data-page-view="help" hidden>
          <div class="help-intro"><div class="eyebrow">QUICK REFERENCE</div><h2>Understand the basics</h2><p>Short explanations for the terms you will see in HookStorm. Technical names are included so you can match them to YAML and documentation.</p></div>
          <div class="reference-grid">
            <article class="reference-card"><h3>Webhook</h3><p>A message your app receives automatically when something happens in another service.</p><small>Technical name: HTTP callback</small></article>
            <article class="reference-card"><h3>Event ID</h3><p>A stable identifier for one event. Receivers use it to recognize the same event when it is delivered again.</p><small>Technical name: <code>event_id</code></small></article>
            <article class="reference-card"><h3>Retry</h3><p>Another delivery attempt after a temporary error or timeout.</p><small>Technical name: <code>retry.max_attempts</code></small></article>
            <article class="reference-card"><h3>Duplicate delivery</h3><p>Sending the same event again with the same ID to check whether your app avoids processing it twice.</p><small>Technical name: <code>duplicate_count</code></small></article>
            <article class="reference-card"><h3>Signature</h3><p>A cryptographic check that helps your app confirm a webhook was created by a trusted sender.</p><small>Technical name: HMAC / provider signature</small></article>
            <article class="reference-card"><h3>Loopback</h3><p>An address that points back to this computer. HookStorm's browser console sends tests only to local addresses.</p><small>Technical name: <code>127.0.0.1</code> / <code>::1</code></small></article>
          </div>
          <section class="panel shortcut-panel"><div class="panel-head"><div><div class="eyebrow">KEYBOARD</div><h2>Keyboard shortcuts</h2></div></div>
            <div class="shortcut-list"><div><span>Open command palette</span><kbd>Ctrl / Cmd + K</kbd></div><div><span>Run the selected test</span><kbd>Ctrl / Cmd + Enter</kbd></div><div><span>Create a new test</span><kbd>N</kbd></div><div><span>Search commands and items</span><kbd>/</kbd></div><div><span>Show this shortcut guide</span><kbd>?</kbd></div></div>
            <button class="secondary" id="show-shortcuts" type="button">Show shortcut guide</button>
          </section>
          <section class="panel help-links-panel"><div class="panel-head"><div><div class="eyebrow">DOCUMENTATION</div><h2>More help</h2></div></div><p>Start with the included local examples and scenario catalog. Use only synthetic data and a receiver you are authorized to test.</p>
            <div class="download-links"><a class="download-link" href="https://github.com/blvxx/HookStorm/blob/main/docs/onboarding.md">First-run guide</a><a class="download-link" href="https://github.com/blvxx/HookStorm/blob/main/docs/scenario-catalog.md">Scenario examples</a><a class="download-link" href="https://github.com/blvxx/HookStorm/blob/main/docs/scenario-format.md">Scenario format</a></div>
          </section>
          <section class="panel copy-commands-panel">
            <div class="panel-head"><div><div class="eyebrow">TERMINAL</div><h2>Useful local commands</h2><p class="subhead">Copy a command when you need to prepare the local test environment.</p></div></div>
            <div class="command-copy-row"><code>hookstorm quickstart</code><button class="secondary" type="button" data-copy-value="hookstorm quickstart">Copy</button></div>
            <div class="command-copy-row"><code>python examples/receiver.py</code><button class="secondary" type="button" data-copy-value="python examples/receiver.py">Copy</button></div>
            <div class="command-copy-row"><code>hookstorm ui --scenarios-dir examples</code><button class="secondary" type="button" data-copy-value="hookstorm ui --scenarios-dir examples">Copy</button></div>
            <div class="command-copy-row"><code>hookstorm validate examples/payment-retry.yaml</code><button class="secondary" type="button" data-copy-value="hookstorm validate examples/payment-retry.yaml">Copy</button></div>
          </section>
        </section>
        <section class="page-view" id="page-settings" data-page-view="settings" hidden>
          <div class="settings-intro"><div class="eyebrow">PREFERENCES</div><h2>Make HookStorm feel right</h2><p>These preferences stay in this browser on this computer. Secrets and credentials are never stored here.</p></div>
          <section class="panel settings-panel">
            <div class="settings-section"><div><h3>Default receiver</h3><p>Pre-fill the local receiver address when you open Tests.</p></div><div class="settings-control"><label for="setting-target">Default receiver URL</label><input id="setting-target" type="url" spellcheck="false" value="http://127.0.0.1:8000/webhook" autocomplete="off"></div></div>
            <div class="settings-section"><div><h3>Appearance</h3><p>Choose a theme. System follows your operating-system preference.</p></div><div class="settings-control"><label for="setting-theme">Theme</label><select id="setting-theme"><option value="dark" selected>Dark</option><option value="light">Light</option><option value="system">Use system setting</option></select></div></div>
            <div class="settings-section"><div><h3>Advanced options</h3><p>Remember whether advanced panels should start expanded.</p></div><label class="settings-checkbox"><input id="setting-advanced" type="checkbox"> Show advanced options by default</label></div>
            <div class="settings-section"><div><h3>Time units</h3><p>Choose how time values appear in the scenario builder. YAML continues to store milliseconds.</p></div><div class="settings-control"><label for="setting-time-unit">Display time in</label><select id="setting-time-unit"><option value="seconds" selected>Seconds</option><option value="milliseconds">Milliseconds</option></select></div></div>
            <div class="settings-actions"><button class="primary settings-save" id="settings-save" type="button">Save preferences</button><button class="secondary" id="settings-reset" type="button">Reset saved settings</button></div>
            <p class="settings-local-note">Local browser preferences only · No secrets · No network sync</p><div class="status" id="settings-status" role="status" aria-live="polite"></div>
          </section>
        </section>
    <footer>Local-only preview. The server binds to 127.0.0.1, rejects unexpected Host/Origin headers, and exposes no CORS API. Runs are serialized. Use a development receiver or an isolated staging receiver you are authorized to test.</footer>
      </main>
    </div>
  </div>
  <div id="toast-region" class="toast-region" role="region" aria-label="Notifications" aria-live="polite" aria-relevant="additions"></div>
  <dialog class="command-dialog" id="command-palette" aria-labelledby="command-title">
    <div class="command-dialog-head"><div><div class="eyebrow">QUICK ACTIONS</div><h2 id="command-title">Command palette</h2></div><button class="dialog-close" type="button" data-close-dialog="command-palette" aria-label="Close command palette">×</button></div>
    <label class="sr-only" for="command-search">Search commands, tests and runs</label><input id="command-search" class="command-search" type="search" placeholder="Search pages, tests and runs…" autocomplete="off">
    <div id="command-results" class="command-results" role="listbox" aria-label="Command results"></div><div class="command-dialog-foot"><span>Navigate and act without leaving the keyboard</span><kbd>Esc</kbd></div>
  </dialog>
  <dialog class="command-dialog shortcuts-dialog" id="shortcuts-dialog" aria-labelledby="shortcuts-title">
    <div class="command-dialog-head"><div><div class="eyebrow">KEYBOARD</div><h2 id="shortcuts-title">Keyboard shortcuts</h2></div><button class="dialog-close" type="button" data-close-dialog="shortcuts-dialog" aria-label="Close shortcut guide">×</button></div>
    <div class="shortcut-list"><div><span>Open command palette</span><kbd>Ctrl / Cmd + K</kbd></div><div><span>Run the selected test</span><kbd>Ctrl / Cmd + Enter</kbd></div><div><span>Create a new test</span><kbd>N</kbd></div><div><span>Search commands and items</span><kbd>/</kbd></div><div><span>Show this shortcut guide</span><kbd>?</kbd></div></div>
    <div class="command-dialog-foot"><span>Text fields keep their normal keyboard behavior</span><kbd>Esc</kbd></div>
  </dialog>
  <script>
    const $ = (id) => document.getElementById(id);
    const scenarioSelect = $("scenario");
    const runButton = $("run");
    const targetInput = $("target");
    const historyBox = $("history");
    const detailBox = $("detail");
    const investigationResult = $("investigation-result");
    let savedInvestigations = [];


    const RU_TRANSLATIONS = {
      "Local Console": "Локальная консоль",
      "/ Local Console": "/ Локальная консоль",
      "Webhook reliability testing · version": "Тестирование надёжности вебхуков · версия",
      "LOOPBACK ONLY · THIS MACHINE": "ТОЛЬКО ЛОКАЛЬНО · ЭТО УСТРОЙСТВО",
      "Useful local commands":"Полезные локальные команды",
      "Copy a command when you need to prepare the local test environment.":"Скопируйте команду, когда нужно подготовить локальное тестовое окружение.",
      "Copy":"Копировать",
      "Use a local http:// URL for the default receiver.":"Для приёмника используйте локальный URL http://.",
      "Time display updated. YAML values remain in milliseconds.":"Отображение времени обновлено. В YAML значения остаются в миллисекундах.",
      "Start":"Начало","Tests":"Тесты","Runs":"Запуски","Debug":"Диагностика","Help":"Помощь","Settings":"Настройки",
      "LOCAL ONLY · THIS COMPUTER":"ТОЛЬКО ЛОКАЛЬНО · ЭТО УСТРОЙСТВО","Receiver not checked":"Приёмник не проверен",
      "YOUR FIRST TEST":"ВАШ ПЕРВЫЙ ТЕСТ","Run a webhook test on this computer":"Запустите тест вебхука на этом компьютере",
      "Choose a scenario, check your local receiver, then send one test event.":"Выберите сценарий, проверьте локальный приёмник и отправьте тестовое событие.",
      "Choose a scenario":"Выберите сценарий","No scenario selected yet":"Сценарий ещё не выбран","Choose":"Выбрать",
      "Start your local receiver":"Запустите локальный приёмник","Not checked yet":"Ещё не проверено","Check setup":"Проверить настройки",
      "Run your first test":"Запустите первый тест","No successful run yet":"Успешных запусков пока нет","Run first test":"Запустить первый тест",
      "Setup checks have not been run yet.":"Проверка настроек ещё не выполнялась.",
      "The setup check only validates configuration and opens a local TCP connection. It does not send a webhook.":"Проверка настроек только проверяет конфигурацию и открывает локальное TCP-соединение. Вебхук не отправляется.",
      "Need a receiver? From the project folder run":"Нужен приёмник? В папке проекта выполните",
      "Receiver is reachable":"Приёмник доступен","Receiver is unavailable":"Приёмник недоступен",
      "Setup checks passed":"Проверки настроек пройдены","Setup needs attention":"Нужно проверить настройки",
      "First test completed successfully":"Первый тест успешно завершён","First test failed":"Первый тест завершился с ошибкой",
      "Configuration ready":"Конфигурация готова","No receiver check has been run yet.":"Проверка приёмника ещё не выполнялась.",
      "Choose a scenario first":"Сначала выберите сценарий","Run a setup check first":"Сначала проверьте настройки",
      "Scenario library":"Библиотека сценариев","Search scenarios by name or file…":"Поиск сценариев по названию или файлу…",
      "All scenarios":"Все сценарии","Valid only":"Только корректные","Invalid only":"Только с ошибками",
      "No scenarios match this filter.":"Нет сценариев, соответствующих фильтру.",
      "No scenarios are available in this folder.":"В этой папке нет сценариев.",
      "Edit selected YAML":"Редактировать выбранный YAML","Edit YAML":"Редактировать YAML",
      "Edit the complete scenario file. HookStorm validates the YAML before saving; the selected file is updated atomically.":"Редактируйте весь файл сценария. HookStorm проверит YAML перед сохранением; выбранный файл обновляется атомарно.",
      "Select Edit YAML on a valid scenario to load its contents.":"Нажмите «Редактировать YAML» у корректного сценария, чтобы загрузить его содержимое.",
      "Validate and save changes":"Проверить и сохранить","Reload from disk":"Загрузить с диска",
      "Duplicate selected scenario":"Создать копию сценария","New scenario name":"Название нового сценария",
      "Copy of payment retry":"Копия сценария повторной оплаты","Create duplicate":"Создать копию",
      "The original file remains unchanged. The duplicate keeps the same event IDs and delivery behavior; review them before running against a receiver that keeps global deduplication state.":"Исходный файл не изменяется. Копия сохраняет ID событий и параметры доставки; проверьте их перед запуском на приёмнике с общей историей дедупликации.",
      "Scenario saved and validated.":"Сценарий проверен и сохранён.","Scenario duplicated.":"Копия сценария создана.",
      "Duplicate":"Создать копию","Select":"Выбрать","Selected":"Выбрано","YAML validation required":"Требуется исправить YAML",
      "Validating and saving scenario…":"Проверка и сохранение сценария…",
      "Reloaded scenario from disk.":"Сценарий повторно загружен с диска.","Choose a valid scenario before editing.":"Перед редактированием выберите корректный сценарий.",
      "Choose a valid scenario to duplicate.":"Выберите корректный сценарий для копирования.",
      "This scenario changed on disk since you opened it. Reload it before saving.":"Файл изменился на диске после открытия. Загрузите его заново перед сохранением.",
      "Valid":"Корректный","Invalid":"Ошибка","Fix YAML":"Исправить YAML",
      "Choose a scenario before editing.":"Перед редактированием выберите сценарий.",
      "Scenario YAML loaded. Edit the file, then validate and save.":"YAML сценария загружен. Исправьте файл и проверьте его перед сохранением.",
      "HOOKSTORM WORKSPACE":"РАБОЧЕЕ ПРОСТРАНСТВО HOOKSTORM","Your local webhook testing workspace":"Локальное пространство для проверки вебхуков",
      "Create a test and choose how delivery should behave":"Создайте тест и выберите поведение доставки","Review outcomes, attempts and regressions":"Изучайте результаты, попытки и регрессии",
      "Trace a failed delivery using local and provider evidence":"Находите причины сбоев по локальным данным и данным провайдера","Plain-language concepts and keyboard shortcuts":"Понятные объяснения и горячие клавиши",
      "Preferences saved on this computer":"Настройки сохраняются на этом компьютере","Search or jump to…":"Поиск или быстрый переход…",
      "QUICK REFERENCE":"КРАТКИЙ СПРАВОЧНИК","Understand the basics":"Основные понятия",
      "Short explanations for the terms you will see in HookStorm. Technical names are included so you can match them to YAML and documentation.":"Краткие объяснения терминов HookStorm. Технические названия оставлены, чтобы их было проще сопоставить с YAML и документацией.",
      "Webhook":"Вебхук","A message your app receives automatically when something happens in another service.":"Сообщение, которое ваше приложение автоматически получает, когда что-то происходит в другом сервисе.",
      "A stable identifier for one event. Receivers use it to recognize the same event when it is delivered again.":"Постоянный идентификатор события. Приёмник использует его, чтобы распознать повторную доставку того же события.",
      "Retry":"Повторная попытка","Another delivery attempt after a temporary error or timeout.":"Новая попытка доставки после временной ошибки или превышения времени ожидания.",
      "Duplicate delivery":"Повторная доставка","Sending the same event again with the same ID to check whether your app avoids processing it twice.":"Повторная отправка того же события с тем же ID, чтобы проверить, не обработает ли приложение его дважды.",
      "Signature":"Подпись","A cryptographic check that helps your app confirm a webhook was created by a trusted sender.":"Криптографическая проверка, помогающая приложению убедиться, что вебхук отправлен доверенным источником.",
      "Loopback":"Локальный адрес","An address that points back to this computer. HookStorm's browser console sends tests only to local addresses.":"Адрес, который указывает на этот же компьютер. Браузерная консоль HookStorm отправляет тесты только на локальные адреса.",
      "Technical name: HTTP callback":"Техническое название: HTTP callback","KEYBOARD":"КЛАВИАТУРА","Keyboard shortcuts":"Горячие клавиши",
      "Open command palette":"Открыть палитру команд","Run the selected test":"Запустить выбранный тест","Create a new test":"Создать новый тест",
      "Search commands and items":"Поиск команд и объектов","Show this shortcut guide":"Показать эту справку по клавишам","Show shortcut guide":"Показать горячие клавиши",
      "DOCUMENTATION":"ДОКУМЕНТАЦИЯ","More help":"Дополнительная помощь",
      "Start with the included local examples and scenario catalog. Use only synthetic data and a receiver you are authorized to test.":"Начните с локальных примеров и каталога сценариев. Используйте только синтетические данные и приёмник, который вы имеете право тестировать.",
      "First-run guide":"Инструкция для первого запуска","Scenario examples":"Примеры сценариев","Scenario format":"Формат сценария",
      "PREFERENCES":"ПРЕДПОЧТЕНИЯ","Make HookStorm feel right":"Настройте HookStorm под себя",
      "These preferences stay in this browser on this computer. Secrets and credentials are never stored here.":"Эти настройки остаются в этом браузере на этом компьютере. Секреты и учётные данные здесь никогда не сохраняются.",
      "Default receiver":"Приёмник по умолчанию","Pre-fill the local receiver address when you open Tests.":"Подставлять этот локальный адрес при открытии раздела «Тесты».",
      "Default receiver URL":"URL приёмника по умолчанию","Appearance":"Внешний вид","Choose a theme. System follows your operating-system preference.":"Выберите тему. Системный режим следует настройке операционной системы.",
      "Theme":"Тема","Dark":"Тёмная","Light":"Светлая","Use system setting":"Как в системе","Advanced options":"Дополнительные параметры",
      "Remember whether advanced panels should start expanded.":"Запоминать, должны ли расширенные панели открываться развёрнутыми.",
      "Show advanced options by default":"По умолчанию показывать дополнительные параметры","Time units":"Единицы времени",
      "Choose how time values appear in the scenario builder. YAML continues to store milliseconds.":"Выберите, как отображать время в конструкторе сценариев. В YAML по-прежнему сохраняются миллисекунды.",
      "Display time in":"Показывать время в","Seconds":"Секундах","Milliseconds":"Миллисекундах",
      "Save preferences":"Сохранить настройки","Reset saved settings":"Сбросить сохранённые настройки",
      "Local browser preferences only · No secrets · No network sync":"Только локальные настройки браузера · Без секретов · Без синхронизации",
      "Notifications":"Уведомления","Command palette":"Палитра команд","Search pages, tests and runs…":"Поиск разделов, тестов и запусков…",
      "Search commands, tests and runs":"Поиск команд, тестов и запусков","Navigate and act without leaving the keyboard":"Переходите по разделам и выполняйте действия с клавиатуры",
      "Close command palette":"Закрыть палитру команд","Close shortcut guide":"Закрыть справку по клавишам","No matching commands or items":"Нет подходящих команд или объектов",
      "Go to Start":"Перейти на главную","Go to Tests":"Перейти к тестам","Go to Runs":"Перейти к запускам","Go to Debug":"Перейти к диагностике",
      "Go to Help":"Перейти к помощи","Go to Settings":"Перейти к настройкам","New test":"Новый тест","Run selected test":"Запустить выбранный тест","Refresh recent data":"Обновить данные",
      "Saved preferences on this computer.":"Настройки сохранены на этом компьютере.","Saved preferences were reset.":"Сохранённые настройки сброшены.",
      "Enter a default receiver URL before saving.":"Укажите URL приёмника по умолчанию перед сохранением.","Copied to clipboard.":"Скопировано в буфер обмена.",
      "Could not copy this value.":"Не удалось скопировать значение.","Choose a test in the Tests section first.":"Сначала выберите тест в разделе «Тесты».",
      "Delay before each delivery (seconds)":"Задержка перед каждой доставкой (секунды)","Request timeout (seconds)":"Время ожидания ответа (секунды)",
      "Retry delay (seconds)":"Пауза между повторами (секунды)","Verification timeout (seconds)":"Время ожидания проверки (секунды)",
      "Create a simple webhook scenario with the guided form or select an existing YAML file, then run it against a local receiver and inspect sanitized history. Every run uses HookStorm's existing Python core.": "Создайте сценарий вебхука с помощью формы или выберите YAML-файл. Запустите проверку на локальном приёмнике и просмотрите историю. Все проверки выполняются ядром HookStorm.",
      "First time here?": "Впервые здесь?",
      "Open the 3-step quickstart": "Открыть краткую инструкцию",
      "New here?": "Начинаете работу?",
      "Start with three small steps": "Три простых шага для начала",
      "No provider account or production endpoint is needed. Keep the receiver on this machine.": "Аккаунт провайдера и рабочий endpoint не нужны. Приёмник должен работать на этом компьютере.",
      "1 · Check the installation": "1 · Проверьте установку",
      "In a terminal, run": "В терминале выполните",
      ". It starts its own temporary receiver and writes a report.": ". Команда запустит временный приёмник и сохранит отчёт.",
      "2 · Start a test receiver": "2 · Запустите тестовый приёмник",
      "From the repository, run": "В каталоге проекта выполните",
      ", then choose a YAML scenario below or create one with the guided form.": ", затем выберите YAML-сценарий ниже или создайте его с помощью формы.",
      "3 · Run and inspect": "3 · Запустите тест и изучите результат",
      "Keep the target on": "Укажите адрес",
      ". Open a recent run to inspect attempts and download a report.": ". Откройте недавний запуск, чтобы посмотреть попытки и скачать отчёт.",
      "Full first-run guide": "Полная инструкция по первому запуску",
      "Recent activity": "Недавняя активность",
      "Runs in recent history": "Запусков в истории",
      "Latest 30 entries": "Последние 30 записей",
      "Successful runs": "Успешные запуски",
      "Within this view": "В текущем списке",
      "HTTP attempts": "HTTP-попытки",
      "Across recent runs": "Во всех недавних запусках",
      "01 / Run a test": "01 / Запуск теста",
      "Scenario runner": "Запуск сценария",
      "YAML scenario": "YAML-сценарий",
      "Loading scenarios…": "Загрузка сценариев…",
      "Choose a scenario from the configured directory.": "Выберите сценарий из настроенной папки.",
      "Create a scenario with a simple form": "Создать сценарий с помощью формы",
      "Scenario name": "Название сценария",
      "Order webhook smoke test": "Быстрая проверка вебхука заказа",
      "Events": "События",
      "Event type": "Тип события",
      "Event ID": "ID события",
      "Expected HTTP status codes": "Ожидаемые HTTP-коды ответа",
      "JSON payload": "JSON-данные",
      "Expected JSON fields (optional)": "Ожидаемые поля JSON (необязательно)",
      "Event IDs must be unique within this scenario.": "ID событий в сценарии не должны повторяться.",
      "Remove event": "Удалить событие",
      "+ Add another event": "+ Добавить событие",
      "Delivery behavior": "Параметры доставки",
      "Event order": "Порядок событий",
      "In order": "По порядку",
      "Reverse order": "В обратном порядке",
      "Duplicate deliveries per event": "Повторные доставки на событие",
      "Delay before each delivery (ms)": "Задержка перед каждой доставкой (мс)",
      "Request timeout (ms)": "Тайм-аут запроса (мс)",
      "Concurrent events": "Параллельные события",
      "Maximum attempts": "Максимум попыток",
      "Retry delay (ms)": "Задержка повтора (мс)",
      "Webhook signature": "Подпись вебхука",
      "Signature provider": "Провайдер подписи",
      "Generic HMAC": "Универсальная HMAC",
      "Signature mode": "Режим подписи",
      "No signature": "Без подписи",
      "Valid signature": "Корректная подпись",
      "Invalid signature": "Некорректная подпись",
      "Missing signature": "Подпись отсутствует",
      "Timestamp offset (seconds)": "Смещение времени (секунды)",
      "For valid or invalid signatures, set HOOKSTORM_SECRET in the environment where HookStorm runs. Standard Webhooks requires a whsec_ secret. The secret is never entered here or saved in YAML.": "Для проверки подписи задайте HOOKSTORM_SECRET в окружении HookStorm. Для Standard Webhooks нужен секрет whsec_. Сам секрет не вводится в форму и не сохраняется в YAML.",
      "Verify receiver state after delivery": "Проверка состояния приёмника после доставки",
      "Enable read-only GET verification": "Включить GET-проверку без изменения данных",
      "Verification URL": "URL проверки",
      "Verification timeout (ms)": "Тайм-аут проверки (мс)",
      "Authentication": "Аутентификация",
      "No authentication": "Без аутентификации",
      "Bearer token": "Bearer-токен",
      "API key": "API-ключ",
      "Credential environment variable": "Переменная окружения с учётными данными",
      "API-key header (optional)": "Заголовок API-ключа (необязательно)",
      "Expected receiver state (JSON object)": "Ожидаемое состояние приёмника (JSON-объект)",
      "The endpoint must expose read-only state for the current run. HookStorm sends X-HookStorm-Run. Credentials are read from environment variables, never from this form. This local console accepts loopback verification URLs only; use the CLI with its explicit remote-target options for remote HTTPS checks.": "Endpoint должен предоставлять состояние текущего запуска только для чтения. HookStorm отправляет X-HookStorm-Run. Учётные данные берутся из переменных окружения, а не из этой формы. Локальная консоль принимает только loopback URL; для удалённых HTTPS-проверок используйте CLI с явным разрешением удалённого адреса.",
      "Use synthetic test data only. Do not put credentials, API keys, or real customer data into a scenario file.": "Используйте только тестовые данные. Не добавляйте пароли, API-ключи и реальные данные клиентов в файлы сценариев.",
      "Validate and save scenario": "Проверить и сохранить сценарий",
      "Local receiver URL": "URL локального приёмника",
      "Only loopback targets are accepted in this UI. Remote hosts are rejected by HookStorm's existing target-safety checks.": "Интерфейс принимает только локальные адреса (loopback). Удалённые узлы блокируются встроенными проверками безопасности HookStorm.",
      "Check receiver connection": "Проверить соединение с приёмником",
      "This checks whether a process is listening on the selected host and port. It does not send a webhook or verify the route, payload, or expected response.": "Проверяется, принимает ли процесс соединения на указанном адресе и порту. Вебхук не отправляется; маршрут, данные и ожидаемый ответ не проверяются.",
      "Run scenario": "Запустить сценарий",
      "Signing and verification secrets are read from the HookStorm process environment. They are never requested by this page or sent back to the browser.": "Секреты подписи и проверки считываются из окружения процесса HookStorm. Эта страница не запрашивает их и не передаёт в браузер.",
      "02 / Local database": "02 / Локальная база",
      "Recent runs": "Недавние запуски",
      "Refresh": "Обновить",
      "Loading run history…": "Загрузка истории запусков…",
      "Saved analysis": "Сохранённый анализ",
      "Compare reports and recurring issues": "Сравнение отчётов и повторяющиеся проблемы",
      "03 / Saved analysis": "03 / Сохранённый анализ",
      "Investigation history & recurring issues": "История расследований и повторяющиеся проблемы",
      "Saved reports stay in your local SQLite history. Reopen or compare them later.": "Отчёты сохраняются в локальной базе SQLite. Их можно открыть или сравнить позже.",
      "Baseline report": "Исходный отчёт",
      "Current report": "Текущий отчёт",
      "Select baseline…": "Выберите исходный отчёт…",
      "Select current…": "Выберите текущий отчёт…",
      "Compare reports": "Сравнить отчёты",
      "Saved investigations": "Сохранённые расследования",
      "No saved investigations yet.": "Сохранённых расследований пока нет.",
      "Recurring findings": "Повторяющиеся наблюдения",
      "Run multiple investigations to discover recurring findings.": "Запустите несколько расследований, чтобы найти повторяющиеся проблемы.",
      "Delivery investigation": "Расследование доставки",
      "Correlate local and provider evidence": "Сопоставление локальных данных и данных провайдера",
      "04 / Evidence correlation": "04 / Сопоставление доказательств",
      "Unified delivery investigation": "Комплексное расследование доставки",
      "Find out why a delivery failed": "Узнайте, почему не прошла доставка",
      "Start with a local run. HookStorm will fill in the event, scenario and time window; then correlate receiver and provider evidence.": "Выберите локальный запуск. HookStorm подставит событие, сценарий и временной интервал, а затем сопоставит данные приёмника и провайдера.",
      "Choose a run to load its event IDs": "Выберите запуск, чтобы загрузить ID событий",
      "Choose a run below. HookStorm will suggest its failed event, matching scenario and a focused time window. You can edit all suggestions.": "Выберите запуск ниже. HookStorm предложит событие с ошибкой, соответствующий сценарий и подходящий временной интервал. Все значения можно изменить.",
      "Run details loaded. Review the suggested event and evidence window before building the report.": "Данные запуска загружены. Проверьте предложенное событие и временной интервал перед созданием отчёта.",
      "Run loaded, but it contains no event ID. Enter the receiver event ID manually.": "Запуск загружен, но в нём нет ID события. Введите ID события приёмника вручную.",
      "Could not load run details: ": "Не удалось загрузить данные запуска: ",
      "Join receiver evidence, provider-side observations, and a selected local HookStorm run.": "Объедините данные приёмника, наблюдения провайдера и выбранный локальный запуск HookStorm.",
      "Local HookStorm run": "Локальный запуск HookStorm",
      "Select a local run…": "Выберите локальный запуск…",
      "Scenario used by that run": "Сценарий этого запуска",
      "Select the matching YAML scenario…": "Выберите соответствующий YAML-сценарий…",
      "The MCP correlation check compares the scenario fingerprint stored in the run.": "Проверка MCP сравнивает отпечаток сценария, сохранённый в запуске.",
      "Provider source": "Источник данных провайдера",
      "Auto-select configured provider": "Автоматически выбрать настроенный провайдер",
      "Do not query a provider": "Не запрашивать провайдера",
      "GitHub delivery API": "API доставок GitHub",
      "Stripe Event API": "API событий Stripe",
      "Shopify CLI logs": "Логи Shopify CLI",
      "Provider credentials are read from environment variables, never from browser form fields.": "Учётные данные провайдера читаются из переменных окружения, а не из полей браузера.",
      "Start of evidence window": "Начало временного окна",
      "End of evidence window": "Конец временного окна",
      "Receiver evidence queries support a maximum 24-hour window. Provider-specific lookups may use their own bounded time range.": "Запросы к данным приёмника ограничены окном до 24 часов. У провайдеров могут быть собственные ограничения периода.",
      "Receiver JSONL / NDJSON path": "Путь к JSONL / NDJSON приёмника",
      "Relative to the evidence directory. Leave blank when using configured Loki/Datadog or OTLP only.": "Путь относительно папки с данными. Оставьте поле пустым, если используются только Loki/Datadog или OTLP.",
      "OpenTelemetry OTLP JSON export path": "Путь к экспорту OpenTelemetry OTLP JSON",
      "Receiver evidence sources": "Источники данных приёмника",
      "Auto-select configured sources": "Автоматически выбрать доступные источники",
      "Choose one or more sources to compare them on one timeline. Auto-select must be used by itself.": "Выберите один или несколько источников для общей временной шкалы. Автоматический выбор нельзя совмещать с другими пунктами.",
      "Optional request ID": "ID запроса (необязательно)",
      "Exact receiver/provider request ID": "Точный ID запроса приёмника или провайдера",
      "Optional provider delivery ID": "ID доставки провайдера (необязательно)",
      "Provider delivery identifier": "Идентификатор доставки провайдера",
      "Shopify store (for Shopify source)": "Магазин Shopify (для источника Shopify)",
      "Shopify lookback start": "Начало периода Shopify",
      "Shopify lookback end (optional)": "Конец периода Shopify (необязательно)",
      "Shopify delivery status": "Статус доставки Shopify",
      "Failures": "С ошибками",
      "Successes": "Успешные",
      "All statuses": "Все статусы",
      "GitHub delivery identifiers (required only for GitHub source)": "Идентификаторы доставки GitHub (нужны только для источника GitHub)",
      "GitHub owner": "Владелец GitHub",
      "Repository": "Репозиторий",
      "Webhook hook ID": "ID webhook hook",
      "Build unified investigation": "Собрать комплексное расследование",
      "Read-only analysis. Provider adapters never request redelivery. The report distinguishes provider HTTP observations from receiver-side root-cause evidence; replay remains a separate, explicitly guarded MCP operation.": "Анализ только для чтения. Адаптеры провайдеров не запрашивают повторную доставку. В отчёте наблюдения HTTP со стороны провайдера отделены от доказательств причины сбоя на стороне приёмника; повторный запуск — отдельная защищённая операция MCP.",
      "Local-only preview. The server binds to 127.0.0.1, rejects unexpected Host/Origin headers, and exposes no CORS API. Runs are serialized. Use a development receiver or an isolated staging receiver you are authorized to test.": "Локальный интерфейс. Сервер работает на 127.0.0.1, отклоняет неожиданные Host/Origin и не открывает CORS API. Запуски выполняются по очереди. Используйте тестовый или изолированный staging-приёмник, который вы вправе проверять.",
      "Select a scenario…": "Выберите сценарий…",
      "No runnable scenarios": "Нет доступных сценариев",
      "No runnable scenarios yet": "Пока нет доступных сценариев",
      "Let’s create your first scenario": "Создадим ваш первый сценарий",
      "YAML files were found, but none passed validation. Run hookstorm validate FILE.yaml in your terminal and fix the reported errors.": "YAML-файлы найдены, но ни один не прошёл проверку. Выполните hookstorm validate FILE.yaml в терминале и исправьте ошибки.",
      "No local runs yet": "Локальных запусков пока нет",
      "No runs in local history yet. Select a scenario and run it against your local receiver.": "В локальной истории пока нет запусков. Выберите сценарий и запустите его на локальном приёмнике.",
      "Unnamed scenario": "Без названия",
      "Run": "Запуск",
      "PASS": "УСПЕХ",
      "FAIL": "ОШИБКА",
      "Download HTML report": "Скачать HTML-отчёт",
      "Download JSON": "Скачать JSON",
      "Download Markdown": "Скачать Markdown",
      "Download JUnit XML": "Скачать JUnit XML",
      "delivery": "доставка",
      "Investigate this event": "Исследовать это событие",
      "Open report": "Открыть отчёт",
      "Select report…": "Выберите отчёт…",
      "No saved investigations yet. Build a unified investigation to create the first report.": "Сохранённых расследований пока нет. Создайте первое комплексное расследование.",
      "No repeated finding IDs yet. This uses saved local reports; it does not monitor external systems.": "Повторяющихся ID пока нет. Используются сохранённые локальные отчёты; внешние системы не отслеживаются.",
      "No changes in the compared summary fields.": "В полях сравниваемой сводки нет изменений.",
      "New findings": "Новые наблюдения",
      "Resolved findings": "Устранённые наблюдения",
      "Unchanged findings": "Без изменений",
      "None": "Нет",
      "Select both reports to compare.": "Выберите оба отчёта для сравнения.",
      "Comparison complete. Differences use saved report summaries and finding identifiers.": "Сравнение завершено. Различия определены по сводкам отчётов и идентификаторам наблюдений.",
      "Loaded saved investigation from local history.": "Расследование загружено из локальной истории.",
      "Select an event ID, local run, and matching YAML scenario.": "Выберите ID события, локальный запуск и соответствующий YAML-сценарий.",
      "Choose one or more receiver sources. Auto-select must be used by itself.": "Выберите один или несколько источников приёмника. Автоматический выбор используется отдельно.",
      "The evidence window must have a valid start before its end.": "Начало временного окна должно быть раньше его окончания.",
      "Querying selected read-only evidence sources and correlating the local run…": "Запрашиваем выбранные источники только для чтения и сопоставляем их с локальным запуском…",
      "Investigation saved locally. Review the proof boundaries before treating an explanation as confirmed.": "Расследование сохранено локально. Проверьте ограничения доказательств, прежде чем считать причину подтверждённой.",
      "Running the selected scenario through HookStorm core…": "Выполняем выбранный сценарий через ядро HookStorm…",
      "Run completed successfully.": "Запуск завершён успешно.",
      "Run completed with failed assertions. Inspect the result below.": "Запуск завершён, но некоторые проверки не пройдены. Изучите результат ниже.",
      "Enter the local receiver URL first.": "Сначала укажите URL локального приёмника.",
      "Checking the local receiver TCP connection…": "Проверяем TCP-соединение с локальным приёмником…",
      "Event IDs must be unique.": "ID событий не должны повторяться.",
      "The visual builder supports up to 20 events. Use YAML for larger scenarios.": "В визуальном редакторе можно создать до 20 событий. Для более сложных сценариев используйте YAML.",
      "Validating events and delivery behavior…": "Проверяем события и параметры доставки…",
      "Verification statuses must be HTTP codes from 100 to 599.": "Коды проверки должны быть HTTP-кодами от 100 до 599.",
      "Expected receiver state": "Ожидаемое состояние приёмника",
      "Enter the environment variable name for verification credentials.": "Укажите имя переменной окружения с данными для проверки.",
      "Findings": "Наблюдения",
      "No findings were reported.": "Наблюдений нет.",
      "At a glance": "Краткий итог",
      "What the sources confirm": "Что подтверждают источники",
      "What remains unknown": "Что пока неизвестно",
      "Recommended next step": "Рекомендуемый следующий шаг",
      "No confirmed observations have been recorded yet.": "Пока нет подтверждённых наблюдений.",
      "The sources disagree. Reconcile the conflicting records before naming one cause.": "Источники противоречат друг другу. Сначала сопоставьте конфликтующие записи, прежде чем называть причину.",
      "Some receiver evidence is incomplete, so the receiver-side cause cannot be confirmed yet.": "Часть данных приёмника неполная, поэтому подтвердить причину на его стороне пока нельзя.",
      "The receiver log confirms the recorded failure, but this alone does not establish a wider infrastructure cause.": "Журнал приёмника подтверждает зафиксированную ошибку, но сам по себе не доказывает более общую проблему инфраструктуры.",
      "The available evidence does not confirm a receiver-side root cause.": "Имеющихся доказательств недостаточно, чтобы подтвердить причину сбоя на стороне приёмника.",
      "More confirmed observations are available in the detailed report.": "Остальные подтверждённые наблюдения доступны в подробном отчёте.",
      "Additional limitations are listed in the detailed report.": "Дополнительные ограничения перечислены в подробном отчёте.",
      "More recommendations are listed below.": "Другие рекомендации приведены ниже.",
      "Review the detailed findings before taking action.": "Перед действиями изучите подробные наблюдения.",
      "Limitations and proof boundaries": "Ограничения и границы доказательств",
      "No limitations were listed.": "Ограничения не указаны.",
      "Recommended next steps": "Рекомендуемые следующие шаги",
      "No next steps were listed.": "Следующие шаги не указаны.",
      "Unified timeline": "Общая временная шкала",
      "No timeline records matched.": "Записи для временной шкалы не найдены.",
      "Timestamp unavailable": "Время неизвестно",
      "Evidence record": "Запись доказательства",
      "Receiver evidence": "Данные приёмника",
      "Provider observation": "Наблюдения провайдера",
      "Provider": "Провайдер",
      "unknown": "неизвестно",
      "No provider record was queried. Provider selection:": "Записи провайдера не запрашивались. Выбор провайдера:",
      "Local run / scenario correlation": "Связь локального запуска и сценария",
      "Evidence consistency": "Согласованность доказательств",
      "Receiver source coverage": "Покрытие источников приёмника",
      "Source selection and coverage": "Выбор источников и покрытие",
      "No receiver evidence sources were selected.": "Источники данных приёмника не выбраны.",
      "Observation recorded; no additional identity fields.": "Наблюдение сохранено; дополнительных идентификаторов нет.",
      "The combined timeline was truncated at the server safety limit.": "Общая временная шкала сокращена до безопасного лимита сервера.",
      "Event": "Событие",
      "Read-only": "Только чтение",
      "Complete": "Полнота",
      "Confirmed": "Подтверждено",
      "Not confirmed": "Не подтверждено",
      "Truncated": "Обрезано",
      "First run guide": "Инструкция первого запуска",
      "Recent activity": "Недавняя активность",
      "200 or 200, 201": "200 или 201",
      "200 or 200, 202": "200 или 202",
      "repository": "репозиторий",
      "organization-or-user": "организация или пользователь",
      "Invalid YAML": "Некорректный YAML",
      "confirmed": "подтверждено",
      "conflicted": "противоречиво",
      "incomplete": "неполно",
      "unconfirmed": "не подтверждено",
      "observed": "наблюдается",
      "not evaluated": "не оценивалось",
      "not verified": "не проверено",
      "not available": "недоступно",
      "disabled": "отключено",
      "yes": "да",
      "no": "нет",
      "passed": "пройдено",
      "failed": "с ошибкой",
      "not queried": "не запрашивался",
      "not selected": "не выбран",
      "run": "запуск",
      "Search runs": "Поиск запусков",
      "Search runs by scenario or ID": "Поиск запусков по сценарию или ID",
      "Filter by result": "Фильтр по результату",
      "Filter by date": "Фильтр по дате",
      "Sort runs": "Сортировка запусков",
      "All results": "Все результаты",
      "Successful": "Успешные",
      "Failed": "С ошибками",
      "Any time": "За всё время",
      "Last 7 days": "Последние 7 дней",
      "Last 30 days": "Последние 30 дней",
      "Newest first": "Сначала новые",
      "Oldest first": "Сначала старые",
      "Longest first": "Сначала долгие",
      "Clear filters": "Сбросить фильтры",
      "No runs match these filters.": "Нет запусков, соответствующих фильтрам.",
      "No runs in local history yet. Run a test from Tests to see the result here.": "В локальной истории пока нет запусков. Запустите тест в разделе Tests, и результат появится здесь.",
      "Create a test": "Создать тест",
      "Run in progress": "Тест выполняется",
      "HookStorm is delivering this test. Results will appear here when the run finishes.": "HookStorm отправляет тестовое событие. Результат появится здесь после завершения запуска.",
      "Run again": "Запустить снова",
      "Compare with previous": "Сравнить с предыдущим",
      "Set as baseline": "Закрепить как базовый",
      "Baseline set · this session": "Базовый запуск закреплён · текущий сеанс",
      "Compare with baseline": "Сравнить с базовым",
      "Copy Markdown summary": "Копировать сводку Markdown",
      "Copy Markdown investigation": "Копировать диагностику в Markdown",
      "No previous run with the same scenario version was found.": "Не найден предыдущий запуск с той же версией сценария.",
      "These runs use different scenario versions and cannot be compared here.": "В этих запусках разные версии сценария; здесь их сравнить нельзя.",
      "Quick summary comparison": "Краткое сравнение",
      "Failed deliveries": "Ошибочные доставки",
      "Pass rate": "Доля успешных",
      "p95 delivery time": "Время доставки p95",
      "BETTER": "ЛУЧШЕ",
      "SAME": "БЕЗ ИЗМЕНЕНИЙ",
      "WORSE": "ХУЖЕ",
      "What happened": "Что произошло",
      "What to try next": "Что попробовать дальше",
      "The delivery did not pass its expected checks. Last response: HTTP ": "Доставка не прошла ожидаемые проверки. Последний ответ: HTTP ",
      " on attempt ": " · попытка ",
      "Review the receiver logs around the run time, then open an investigation for the failed event.": "Проверьте логи приёмника за время запуска и откройте расследование для этого события.",
      "Investigate failure": "Исследовать сбой",
      "Run in progress. This may take a little while.": "Запуск выполняется. Это может занять некоторое время.",
      "The original scenario version is not available. Choose a matching version in Tests before running again.": "Исходная версия сценария недоступна. Перед повторным запуском выберите соответствующую версию в разделе Tests.",
      "Run this exact saved scenario version against the recorded local target.": "Запустить именно эту сохранённую версию сценария на указанном локальном адресе.",
      "Choose a local receiver URL before running again.": "Перед повторным запуском укажите локальный адрес приёмника.",
      "Pin a run as the baseline first.": "Сначала закрепите один из запусков как базовый.",
      "This run is already the pinned baseline, so it cannot be compared against itself.": "Этот запуск уже закреплён как базовый, поэтому его нельзя сравнивать с самим собой."
    };

    let activeLanguage = (() => {
      try {
        const saved = localStorage.getItem("hookstorm-language");
        if (saved === "en" || saved === "ru") return saved;
      } catch (_error) {}
      return (navigator.language || "").toLowerCase().startsWith("ru") ? "ru" : "en";
    })();

    const originalTextNodes = new WeakMap();
    const originalAttributes = new WeakMap();

    function localizeText(value) {
      const source = String(value);
      if (activeLanguage !== "ru") return source;
      const trimmed = source.trim();
      if (!trimmed) return source;
      let translated = RU_TRANSLATIONS[trimmed];
       if (activeLanguage === "ru" && trimmed.startsWith("Showing ")) {
        const showing = trimmed.match(/^Showing (\d+) of (\d+) runs$/);
        translated = showing
          ? "Показано " + showing[1] + " из " + showing[2] + " запусков"
          : "Показано: " + trimmed.slice(8);
      }
      let match;
      if (translated === undefined) {
        match = trimmed.match(/^✓ (\d+) of (\d+) events delivered$/);
        if (match) translated = "✓ Доставлено событий: " + match[1] + " из " + match[2];
        match = trimmed.match(/^✕ Delivery test failed · (\d+)\/(\d+) passed$/);
        if (match) translated = "✕ Тест доставки не пройден · успешно " + match[1] + "/" + match[2];
        match = trimmed.match(/^Quick summary comparison · (BETTER|SAME|WORSE)$/);
        if (match) translated = "Краткое сравнение · " + (RU_TRANSLATIONS[match[1]] || match[1]);
        match = trimmed.match(/^Compared with (.+)\. Same scenario version; based on failed deliveries and p95 delivery time only\.$/);
        if (match) {
          const comparisonTarget = match[1]
            .replace(/^the previous run/, "предыдущим запуском")
            .replace(/^the pinned baseline/, "закреплённым базовым запуском");
          translated = "Сравнение с " + comparisonTarget + ". Версия сценария совпадает; учитываются число ошибок и время доставки p95.";
        }
        match = trimmed.match(/^The delivery did not pass its expected checks\. Last response: HTTP (.+) on attempt (\d+)\.$/);
        if (match) translated = "Доставка не прошла ожидаемые проверки. Последний ответ: HTTP " + match[1] + ", попытка " + match[2] + ".";
        match = trimmed.match(/^Previous: (.+)$/);
        if (match) translated = "Ранее: " + match[1];
      }
      if (translated === undefined) {
        match = trimmed.match(/^Found (\d+) valid scenario\(s\) in the configured directory\.$/);
        if (match) {
          const n = Number(match[1]);
          const noun = n % 10 === 1 && n % 100 !== 11 ? "сценарий" :
            n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14) ? "сценария" : "сценариев";
          translated = "Найдено " + n + " корректных " + noun + " в настроенной папке.";
        }
        match = trimmed.match(/^Saved (\d+) event\(s\) to (.+)\. The scenario is ready to run against your local receiver\.$/);
        if (match) {
          const n = Number(match[1]);
          const noun = n % 10 === 1 && n % 100 !== 11 ? "событие" :
            n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14) ? "события" : "событий";
          translated = "Сохранено " + n + " " + noun + " в " + match[2] + ". Сценарий готов к запуску на локальном приёмнике.";
        }
        match = trimmed.match(/^No receiver is accepting connections on (.+):(\d+)\. Start your local receiver in another terminal, then check again\.$/);
        if (match) translated = "Приёмник не принимает соединения на " + match[1] + ":" + match[2] + ". Запустите локальный приёмник в другом окне терминала и повторите проверку.";
        match = trimmed.match(/^TCP connection succeeded at (.+):(\d+)\. This confirms that a process is listening; the scenario run will test the route and expected response\.$/);
        if (match) translated = "TCP-соединение установлено: " + match[1] + ":" + match[2] + ". Это подтверждает, что процесс принимает соединения; маршрут и ответ проверит запуск сценария.";
        match = trimmed.match(/^Event ID: (.+) · duplicate (\d+)$/);
        if (match) translated = "ID события: " + match[1] + " · повтор: " + match[2];
        match = trimmed.match(/^Delivery failed: receiver returned HTTP (.+) on attempt (\d+)$/);
        if (match) translated = "Сбой доставки: приёмник вернул HTTP " + match[1] + " при попытке " + match[2];
        match = trimmed.match(/^Attempt (\d+) · \+([\d.]+) ms · HTTP (.+) · ([\d.]+) ms$/);
        if (match) translated = "Попытка " + match[1] + " · +" + match[2] + " мс · HTTP " + match[3] + " · " + match[4] + " мс";
        match = trimmed.match(/^Attempt (\d+) · HTTP (.+) · ([\d.]+) ms$/);
        if (match) translated = "Попытка " + match[1] + " · HTTP " + match[2] + " · " + match[3] + " мс";
        match = trimmed.match(/^Run ID: (.+)$/);
        if (match) translated = "ID запуска: " + match[1];
        match = trimmed.match(/^Deliveries: (\d+)\/(\d+) · HTTP attempts: (\d+) · Duration: ([\d.]+) ms$/);
        if (match) translated = "Доставки: " + match[1] + "/" + match[2] + " · HTTP-попытки: " + match[3] + " · Длительность: " + match[4] + " мс";
        match = trimmed.match(/^Event (\d+): expected statuses must be HTTP codes from 100 to 599\.$/);
        if (match) translated = "Событие " + match[1] + ": ожидаемые статусы должны быть HTTP-кодами от 100 до 599.";
        match = trimmed.match(/^The visual builder supports up to (\d+) events\. Use YAML for larger scenarios\.$/);
        if (match) translated = "В визуальном редакторе можно создать до " + match[1] + " событий. Для более сложных сценариев используйте YAML.";
        if (translated === undefined && trimmed.startsWith("No provider record was queried. Provider selection: ")) {
          translated = "Записи провайдера не запрашивались. Выбор провайдера: " + trimmed.slice("No provider record was queried. Provider selection: ".length);
        }
      }
        match = trimmed.match(/^(.+) · (\d+) event\(s\)$/);
        if (match) {
          const n = Number(match[2]);
          const noun = n % 10 === 1 && n % 100 !== 11 ? "событие" :
            n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14) ? "события" : "событий";
          translated = match[1] + " · " + n + " " + noun;
        }
        match = trimmed.match(/^(.+) · invalid YAML$/);
        if (match) translated = match[1] + " · некорректный YAML";
        match = trimmed.match(/^(.+) · (\d+)\/(\d+) passed · ([\d.]+) ms$/);
        if (match) translated = match[1] + " · пройдено " + match[2] + "/" + match[3] + " · " + match[4] + " мс";
        match = trimmed.match(/^Business-state verification: (PASS|FAIL) · HTTP (.+)$/);
        if (match) translated = "Проверка состояния: " + (match[1] === "PASS" ? "УСПЕХ" : "ОШИБКА") + " · HTTP " + match[2];
        if (translated === undefined) {
          const prefixes = {
            "Matching records: ": "Совпавших записей: ",
            "Matching runs: ": "Совпавших запусков: ",
            "Source: ": "Источник: ",
            "Selected: ": "Выбрано: ",
            "Complete: ": "Полнота: ",
            " · Complete: ": " · Полнота: ",
            " · Root cause: ": " · Причина сбоя: ",
            " · Records: ": " · Записей: ",
            " · Matching: ": " · Совпало: ",
            " · Returned: ": " · Получено: ",
            " · Truncated: ": " · Обрезано: ",
            " · Contradictions: ": " · Противоречий: ",
            " · Divergences: ": " · Расхождений: ",
            "Guarded replay: ": "Защищённый повторный запуск: "
          };
          for (const [prefix, ruPrefix] of Object.entries(prefixes)) {
            if (trimmed.startsWith(prefix)) { translated = ruPrefix + trimmed.slice(prefix.length); break; }
          }
        }
      if (translated === undefined) {
        match = trimmed.match(/^(.+) · ([A-Za-z0-9_-]+) · (\d+)\/(\d+)$/);
        if (match) translated = (RU_TRANSLATIONS[match[1]] || match[1]) + " · " + match[2] + " · " + match[3] + "/" + match[4];
        match = trimmed.match(/^(.+) · (\d+)\/(\d+) passed · ([\d.]+) ms$/);
        if (match) translated = match[1] + " · пройдено " + match[2] + "/" + match[3] + " · " + match[4] + " мс";
        match = trimmed.match(/^Event: (.+) · Read-only: (yes|no)$/);
        if (match) translated = "Событие: " + match[1] + " · Только чтение: " + (match[2] === "yes" ? "да" : "нет");
        match = trimmed.match(/^Business-state verification: (PASS|FAIL) · HTTP (.+)$/);
        if (match) translated = "Проверка состояния: " + (match[1] === "PASS" ? "УСПЕХ" : "ОШИБКА") + " · HTTP " + match[2];
        match = trimmed.match(/^([\d]+) occurrence\(s\) across ([\d]+) event ID\(s\)$/);
        if (match) translated = match[1] + " повторов для " + match[2] + " ID событий";
        match = trimmed.match(/^Unified timeline · (\d+) event\(s\)$/);
        if (match) {
          const n = Number(match[1]);
          const noun = n % 10 === 1 && n % 100 !== 11 ? "событие" :
            n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14) ? "события" : "событий";
          translated = "Общая временная шкала · " + n + " " + noun;
        }
        match = trimmed.match(/^Receiver source selection · (.+)$/);
        if (match) translated = "Выбор источников приёмника · " + match[1];
        match = trimmed.match(/^Provider source selection · (.+)$/);
        if (match) translated = "Выбор источника провайдера · " + match[1];
        match = trimmed.match(/^(.+) · (confirmed|conflicted|incomplete|unconfirmed|success|failure)$/);
        if (match) translated = match[1] + " · " + (RU_TRANSLATIONS[match[2]] || match[2]);
      }
      if (translated === undefined) translated = trimmed;
      return (source.match(/^\s*/)?.[0] || "") + translated + (source.match(/\s*$/)?.[0] || "");
    }

    function translatePage(root) {
      const target = root || document;
      const walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT);
      let textNode;
      while ((textNode = walker.nextNode())) {
        if (textNode.parentElement && ["SCRIPT", "STYLE"].includes(textNode.parentElement.tagName)) continue;
        if (!originalTextNodes.has(textNode)) originalTextNodes.set(textNode, textNode.nodeValue || "");
        textNode.nodeValue = localizeText(originalTextNodes.get(textNode));
      }
      const attrs = ["placeholder", "title", "aria-label"];
      for (const element of (target.querySelectorAll ? target.querySelectorAll("*") : [])) {
        let saved = originalAttributes.get(element);
        if (!saved) { saved = {}; originalAttributes.set(element, saved); }
        for (const attr of attrs) {
          if (!element.hasAttribute(attr)) continue;
          if (!(attr in saved)) saved[attr] = element.getAttribute(attr);
          element.setAttribute(attr, localizeText(saved[attr]));
        }
      }
    }

    function setLocalizedText(element, value) {
      element.replaceChildren();
      const textNode = document.createTextNode(String(value));
      originalTextNodes.set(textNode, String(value));
      textNode.nodeValue = localizeText(value);
      element.appendChild(textNode);
    }

    function applyLanguage(language) {
      activeLanguage = language === "ru" ? "ru" : "en";
      document.documentElement.lang = activeLanguage;
      document.title = activeLanguage === "ru" ? "HookStorm · Локальная консоль" : "HookStorm · Local Console";
      try { localStorage.setItem("hookstorm-language", activeLanguage); } catch (_error) {}
      translatePage(document);
      const toggle = $("language-toggle");
      if (toggle) {
        toggle.textContent = activeLanguage === "en" ? "RU" : "EN";
        toggle.setAttribute("aria-label", activeLanguage === "en" ? "Switch language to Russian" : "Переключить язык на английский");
      }
    }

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


    let activePage="start",scenarioItems=[],runItems=[],activeTimeUnit="milliseconds";
    const pageMeta={start:{title:"Start",subtitle:"Your local webhook testing workspace"},tests:{title:"Tests",subtitle:"Create a test and choose how delivery should behave"},runs:{title:"Runs",subtitle:"Review outcomes, attempts and regressions"},debug:{title:"Debug",subtitle:"Trace a failed delivery using local and provider evidence"},help:{title:"Help",subtitle:"Plain-language concepts and keyboard shortcuts"},settings:{title:"Settings",subtitle:"Preferences saved on this computer"}};
    function readPreference(key,fallback){try{const value=localStorage.getItem(key);return value===null?fallback:value;}catch(_error){return fallback;}}
    function writePreference(key,value){try{localStorage.setItem(key,String(value));}catch(_error){}}
    function applyTheme(theme,persist){const selected=["dark","light","system"].includes(theme)?theme:"dark";const dark=window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").matches;document.body.dataset.appearance=selected==="system"?(dark?"dark":"light"):selected;if($("setting-theme"))$("setting-theme").value=selected;if(persist!==false)writePreference("hookstorm-theme",selected);}
    function convertTimeInputs(nextUnit){
      const unit=nextUnit==="milliseconds"?"milliseconds":"seconds";
      const fields=[{id:"scenario-builder-delay",label:"Delay before each delivery",min:0,max:60000},{id:"scenario-builder-timeout",label:"Request timeout",min:1,max:300000},{id:"scenario-builder-backoff",label:"Retry delay",min:0,max:60000},{id:"scenario-builder-verify-timeout",label:"Verification timeout",min:1,max:300000}];
      for(const field of fields){const input=$(field.id),label=document.querySelector('label[for="'+field.id+'"]');if(!input||!label)continue;const old=Number(input.value);if(Number.isFinite(old)){const ms=activeTimeUnit==="seconds"?old*1000:old;const val=unit==="seconds"?ms/1000:ms;input.value=String(Number(val.toFixed(unit==="seconds"?3:0)));}input.min=String(unit==="seconds"?field.min/1000:field.min);input.max=String(unit==="seconds"?field.max/1000:field.max);input.step=unit==="seconds"?"0.001":"1";setLocalizedText(label,field.label+(unit==="seconds"?" (seconds)":" (ms)"));}
      activeTimeUnit=unit;
    }
    function timeValueMs(id){const v=Number($(id).value);return Number.isFinite(v)?Math.round(activeTimeUnit==="seconds"?v*1000:v):v;}
    function initializeSettings(){
      const savedTarget=readPreference("hookstorm-default-target","");if(savedTarget)targetInput.value=savedTarget;$("setting-target").value=targetInput.value;
      $("setting-theme").value=readPreference("hookstorm-theme","dark");$("setting-advanced").checked=readPreference("hookstorm-advanced-default","false")==="true";
      $("setting-time-unit").value=readPreference("hookstorm-time-unit","seconds");activeTimeUnit="milliseconds";convertTimeInputs($("setting-time-unit").value);applyTheme($("setting-theme").value,false);
      const media=window.matchMedia?window.matchMedia("(prefers-color-scheme: dark)"):null;if(media&&media.addEventListener)media.addEventListener("change",()=>{if(readPreference("hookstorm-theme","dark")==="system")applyTheme("system",false);});
    }
    function saveSettings(){
      const target=$("setting-target").value.trim();if(!target){setLocalizedText($("settings-status"),"Enter a default receiver URL before saving.");$("settings-status").className="status visible error";showToast("Enter a default receiver URL before saving.","error");return;}
      let localTarget=false;
      try{const parsed=new URL(target),host=parsed.hostname.toLowerCase();localTarget=parsed.protocol==="http:"&&!parsed.username&&!parsed.password&&!parsed.search&&!parsed.hash&&(host==="localhost"||host==="127.0.0.1"||host.startsWith("127.")||host==="[::1]"||host==="::1");}catch(_error){}
      if(!localTarget){setLocalizedText($("settings-status"),"Use a local http:// URL for the default receiver.");$("settings-status").className="status visible error";showToast("Use a local http:// URL for the default receiver.","error");return;}
      const targetChanged=targetInput.value.trim()!==target;targetInput.value=target;if(targetChanged&&typeof invalidateSetupForTargetChange==="function")invalidateSetupForTargetChange();writePreference("hookstorm-default-target",target);writePreference("hookstorm-theme",$("setting-theme").value);writePreference("hookstorm-advanced-default",$("setting-advanced").checked);writePreference("hookstorm-time-unit",$("setting-time-unit").value);
      applyTheme($("setting-theme").value,false);if($("scenario-builder"))$("scenario-builder").open=$("setting-advanced").checked||!scenarioItems.some(x=>x.valid);
      setLocalizedText($("settings-status"),"Saved preferences on this computer.");$("settings-status").className="status visible success";showToast("Saved preferences on this computer.","success");updateRunButton();
    }
    function resetSettings(){
      ["hookstorm-default-target","hookstorm-theme","hookstorm-advanced-default","hookstorm-time-unit"].forEach(key=>{try{localStorage.removeItem(key);}catch(_error){}});
      const targetChanged=targetInput.value.trim()!=="http://127.0.0.1:8000/webhook";$("setting-target").value="http://127.0.0.1:8000/webhook";targetInput.value=$("setting-target").value;if(targetChanged&&typeof invalidateSetupForTargetChange==="function")invalidateSetupForTargetChange();$("setting-theme").value="dark";$("setting-advanced").checked=false;$("setting-time-unit").value="seconds";
      convertTimeInputs("seconds");applyTheme("dark",false);if($("scenario-builder"))$("scenario-builder").open=!scenarioItems.some(x=>x.valid);$("settings-status").className="status";showToast("Saved preferences were reset.","success");updateRunButton();
    }
    function applyActivePage(page){
      const next=Object.prototype.hasOwnProperty.call(pageMeta,page)?page:"start";activePage=next;
      document.querySelectorAll("[data-page-view]").forEach(view=>{view.hidden=view.dataset.pageView!==next;});
      document.querySelectorAll("[data-nav-page]").forEach(button=>{const active=button.dataset.navPage===next;button.classList.toggle("is-active",active);if(active)button.setAttribute("aria-current","page");else button.removeAttribute("aria-current");});
      setLocalizedText($("page-title"),pageMeta[next].title);setLocalizedText($("page-subtitle"),pageMeta[next].subtitle);
    }
    function navigateToPage(page){if(!Object.prototype.hasOwnProperty.call(pageMeta,page))return;const hash="#"+page;if(window.location.hash!==hash)window.location.hash=hash;applyActivePage(page);}
    function showToast(message,kind){
      const region=$("toast-region");if(!region)return;const toast=node("div","toast "+(kind||"info")),content=node("div","toast-message",message),close=node("button","toast-close","×");
      close.type="button";close.setAttribute("aria-label","Dismiss notification");close.addEventListener("click",()=>toast.remove());toast.append(content,close);region.appendChild(toast);
      window.setTimeout(()=>{if(!toast.isConnected)return;toast.classList.add("leaving");window.setTimeout(()=>toast.remove(),180);},4200);
    }
    async function copyText(value){
      const textValue=String(value==null?"":value);
      try{if(navigator.clipboard&&window.isSecureContext)await navigator.clipboard.writeText(textValue);else{const temporary=document.createElement("textarea");temporary.value=textValue;temporary.setAttribute("readonly","");temporary.style.position="fixed";temporary.style.opacity="0";document.body.appendChild(temporary);temporary.select();const copied=document.execCommand("copy");temporary.remove();if(!copied)throw new Error("Copy command was rejected");}showToast("Copied to clipboard.","success");}
      catch(_error){showToast("Could not copy this value.","error");}
    }
    function commandItemsFor(query){
      const items=[
        {label:"Go to Start",detail:"Page",keywords:"home dashboard",action:()=>navigateToPage("start")},
        {label:"Go to Tests",detail:"Page",keywords:"scenarios create",action:()=>navigateToPage("tests")},
        {label:"Go to Runs",detail:"Page",keywords:"history reports",action:()=>navigateToPage("runs")},
        {label:"Go to Debug",detail:"Page",keywords:"investigation failures",action:()=>navigateToPage("debug")},
        {label:"Go to Help",detail:"Page",keywords:"glossary shortcuts",action:()=>navigateToPage("help")},
        {label:"Go to Settings",detail:"Page",keywords:"preferences theme",action:()=>navigateToPage("settings")},
        {label:"New test",detail:"Action",keywords:"create scenario",action:()=>{navigateToPage("tests");$("scenario-builder").open=true;$("scenario-builder-name").focus();}},
        {label:"Run selected test",detail:"Action",keywords:"execute send webhook",action:()=>{if(!scenarioSelect.value||!targetInput.value.trim()){navigateToPage("tests");showToast("Choose a test in the Tests section first.","info");scenarioSelect.focus();return;}navigateToPage("tests");runButton.click();}},
        {label:"Refresh recent data",detail:"Action",keywords:"reload update",action:()=>refreshAll()}
      ];
      for(const item of scenarioItems)if(item.valid)items.push({label:"Open test: "+item.name,detail:item.file,keywords:item.name+" "+item.file,action:()=>{navigateToPage("tests");scenarioSelect.value=item.file;updateRunButton();}});
      for(const item of runItems)items.push({label:"Open run: "+(item.scenario||"Run"),detail:item.run_id,keywords:(item.scenario||"")+" "+item.run_id,action:()=>{navigateToPage("runs");showRun(item.run_id);}});
      const needle=String(query||"").trim().toLowerCase();return needle?items.filter(item=>(item.label+" "+item.detail+" "+item.keywords).toLowerCase().includes(needle)):items;
    }
    function renderCommandResults(query){
      const results=$("command-results");if(!results)return;results.replaceChildren();const matches=commandItemsFor(query).slice(0,12);
      if(!matches.length){results.appendChild(node("div","command-empty","No matching commands or items"));return;}
      matches.forEach(item=>{const button=node("button","command-option");button.type="button";button.setAttribute("role","option");const content=node("span");content.appendChild(node("span","",item.label));content.appendChild(node("small","",item.detail));button.appendChild(content);if(item.detail==="Page")button.appendChild(node("kbd","","↵"));button.addEventListener("click",()=>{$("command-palette").close();item.action();});results.appendChild(button);});
    }
    function openCommandPalette(query){const dialog=$("command-palette"),input=$("command-search");if(!dialog.open)dialog.showModal();input.value=query||"";renderCommandResults(input.value);input.focus();input.select();}
    function showShortcutDialog(){const dialog=$("shortcuts-dialog");if(!dialog.open)dialog.showModal();}
    function isTypingTarget(element){return !!element&&(element.isContentEditable||["INPUT","TEXTAREA","SELECT"].includes(element.tagName));}

    async function api(path, options) {
      const response = await fetch(path, Object.assign({cache: "no-store"}, options || {}));
      let data = {};
      try { data = await response.json(); } catch (_error) {}
      if (!response.ok) throw new Error(data.error || ("Request failed (" + response.status + ")"));
      return data;
    }

    function showStatus(message, kind) {
      const box = $("status");
      setLocalizedText(box, message);
      box.className = "status visible " + kind;
    }

    function updateRunButton() {
      runButton.disabled = !(scenarioSelect.value && targetInput.value.trim());
    }

    function revealInvestigationPanel() {
      navigateToPage("debug");
      const panel = $("investigation-panel");
      const disclosure = panel.closest("details");
      if (disclosure) disclosure.open = true;
      panel.scrollIntoView({behavior: "smooth", block: "start"});
    }

    function scenarioCreateStatus(message, kind) {
      const box = $("scenario-create-status");
      setLocalizedText(box, message);
      box.className = "status visible " + kind;
    }

    let activeScenarioEditorFile = null;
    let activeScenarioEditorSha256 = null;
    let activeScenarioDuplicateFile = null;

    function selectScenarioFile(file) {
      const option = [...scenarioSelect.options].find(item => item.value === file && !item.disabled);
      if (!option) return;
      const changed = scenarioSelect.value !== file;
      scenarioSelect.value = file;
      if (changed) {
        lastSetupPreflight = null;
        lastSetupRunSuccess = null;
        renderSetupPreflight(null);
        setReceiverStatus(
          lastReceiverReachable === true ? "online" : "unknown",
          lastReceiverReachable === true ? "Receiver is reachable" : "Receiver not checked"
        );
      }
      updateRunButton();
      renderScenarioLibrary();
      updateSetupChecklist();
    }

    function renderScenarioLibrary() {
      const container = $("scenario-library-list");
      if (!container) return;
      const query = $("scenario-search").value.trim().toLowerCase();
      const filter = $("scenario-filter").value;
      const matches = scenarioItems.filter(item => {
        if (filter === "valid" && !item.valid) return false;
        if (filter === "invalid" && item.valid) return false;
        return !query || [item.name, item.file, item.description || ""]
          .some(value => String(value).toLowerCase().includes(query));
      });
      setLocalizedText($("scenario-library-count"), activeLanguage === "ru"
        ? "Сценарии: " + matches.length + " / " + scenarioItems.length
        : "Scenarios: " + matches.length + " / " + scenarioItems.length);
      container.replaceChildren();
      if (!matches.length) {
        const emptyMessage = scenarioItems.length ? "No scenarios match this filter." : "No scenarios are available in this folder.";
        container.appendChild(node("div", "scenario-library-empty", emptyMessage));
        return;
      }
      for (const item of matches) {
        const card = node("article", "scenario-card");
        card.dataset.selected = String(scenarioSelect.value === item.file);
        const top = node("div", "scenario-card-top");
        const identity = node("div");
        const title = node("button", "scenario-card-title", item.name || item.file);
        title.type = "button";
        title.disabled = !item.valid;
        if (item.valid) title.addEventListener("click", () => selectScenarioFile(item.file));
        const filename = node("div", "scenario-card-file", item.file);
        identity.append(title, filename);
        const badge = node("span", "scenario-card-status " + (item.valid ? "valid" : "invalid"), item.valid ? "Valid" : "Invalid");
        top.append(identity, badge);
        card.appendChild(top);
        if (item.description) card.appendChild(node("p", "scenario-card-description", item.description));
        card.appendChild(node("div", "scenario-card-meta", item.valid ? (item.events + " event(s)") : "YAML validation required"));
        {
          const actions = node("div", "scenario-card-actions");
          const selectButton = node("button", "secondary", scenarioSelect.value === item.file ? "Selected" : "Select");
          selectButton.type = "button";
          selectButton.disabled = scenarioSelect.value === item.file;
          selectButton.addEventListener("click", () => selectScenarioFile(item.file));
          const editButton = node("button", "secondary", item.valid ? "Edit YAML" : "Fix YAML");
          editButton.type = "button";
          editButton.addEventListener("click", () => openScenarioEditor(item.file));
          actions.appendChild(editButton);
          if (item.valid) {
            const duplicateButton = node("button", "secondary", "Duplicate");
            duplicateButton.type = "button";
            duplicateButton.addEventListener("click", () => openScenarioDuplicate(item.file));
            actions.prepend(selectButton);
            actions.appendChild(duplicateButton);
          }
          card.appendChild(actions);
        }
        container.appendChild(card);
      }
    }

    async function openScenarioEditor(file) {
      const selected = file || scenarioSelect.value;
      const item = scenarioItems.find(entry => entry.file === selected);
      if (!item) {
        showToast("Choose a scenario before editing.", "info");
        return;
      }
      if (item.valid) selectScenarioFile(selected);
      navigateToPage("tests");
      $("scenario-editor").open = true;
      activeScenarioEditorFile = selected;
      activeScenarioEditorSha256 = null;
      $("scenario-editor-content").value = "";
      $("scenario-editor-content").disabled = true;
      $("scenario-editor-save").disabled = true;
      $("scenario-editor-reload").disabled = true;
      $("scenario-editor-status").className = "status";
      try {
        const result = await api("/api/scenarios/" + encodeURIComponent(selected));
        activeScenarioEditorSha256 = result.sha256;
        $("scenario-editor-content").value = result.yaml;
        $("scenario-editor-content").disabled = false;
        $("scenario-editor-save").disabled = false;
        $("scenario-editor-reload").disabled = false;
        if (result.validation_error) {
          setLocalizedText($("scenario-editor-status"), result.validation_error);
          $("scenario-editor-status").className = "status visible error";
        } else {
          setLocalizedText($("scenario-editor-status"), "Scenario YAML loaded. Edit the file, then validate and save.");
          $("scenario-editor-status").className = "status visible info";
        }
        $("scenario-editor-content").focus();
      } catch (error) {
        setLocalizedText($("scenario-editor-status"), error.message);
        $("scenario-editor-status").className = "status visible error";
      }
    }

    async function saveScenarioEditor() {
      if (!activeScenarioEditorFile || !activeScenarioEditorSha256) {
        setLocalizedText($("scenario-editor-status"), "Choose a valid scenario before editing.");
        $("scenario-editor-status").className = "status visible error";
        return;
      }
      const button = $("scenario-editor-save");
      button.disabled = true;
      $("scenario-editor-reload").disabled = true;
      setLocalizedText($("scenario-editor-status"), "Validating and saving scenario…");
      $("scenario-editor-status").className = "status visible info";
      try {
        const result = await api("/api/scenarios/update", {
          method: "POST",
          headers: {"Content-Type": "application/json", "X-HookStorm-Request": "1"},
          body: JSON.stringify({
            scenario: activeScenarioEditorFile,
            expected_sha256: activeScenarioEditorSha256,
            yaml: $("scenario-editor-content").value
          })
        });
        activeScenarioEditorSha256 = result.sha256;
        invalidateSetupForTargetChange();
        await refreshAll();
        selectScenarioFile(activeScenarioEditorFile);
        setLocalizedText($("scenario-editor-status"), "Scenario saved and validated.");
        $("scenario-editor-status").className = "status visible success";
        showToast("Scenario saved and validated.", "success");
      } catch (error) {
        setLocalizedText($("scenario-editor-status"), error.message);
        $("scenario-editor-status").className = "status visible error";
      } finally {
        button.disabled = false;
        $("scenario-editor-reload").disabled = !activeScenarioEditorFile;
      }
    }

    function openScenarioDuplicate(file) {
      const item = scenarioItems.find(entry => entry.file === file && entry.valid);
      if (!item) {
        showToast("Choose a valid scenario to duplicate.", "info");
        return;
      }
      selectScenarioFile(item.file);
      activeScenarioDuplicateFile = item.file;
      $("scenario-duplicate-name").value = "Copy of " + item.name;
      $("scenario-duplicate").open = true;
      $("scenario-duplicate-status").className = "status";
      navigateToPage("tests");
      $("scenario-duplicate-name").focus();
      $("scenario-duplicate-name").select();
    }

    async function duplicateScenario() {
      const name = $("scenario-duplicate-name").value.trim();
      if (!activeScenarioDuplicateFile || !name) {
        setLocalizedText($("scenario-duplicate-status"), "Choose a valid scenario to duplicate.");
        $("scenario-duplicate-status").className = "status visible error";
        return;
      }
      const button = $("scenario-duplicate-submit");
      button.disabled = true;
      try {
        const result = await api("/api/scenarios/duplicate", {
          method: "POST",
          headers: {"Content-Type": "application/json", "X-HookStorm-Request": "1"},
          body: JSON.stringify({scenario: activeScenarioDuplicateFile, name})
        });
        await refreshAll();
        selectScenarioFile(result.scenario.file);
        $("scenario-duplicate").open = false;
        showToast("Scenario duplicated.", "success");
      } catch (error) {
        setLocalizedText($("scenario-duplicate-status"), error.message);
        $("scenario-duplicate-status").className = "status visible error";
      } finally {
        button.disabled = false;
      }
    }

    $("scenario-search").addEventListener("input", renderScenarioLibrary);
    $("scenario-filter").addEventListener("change", renderScenarioLibrary);
    $("scenario-editor-save").addEventListener("click", saveScenarioEditor);
    $("scenario-editor-reload").addEventListener("click", () => {
      if (activeScenarioEditorFile) openScenarioEditor(activeScenarioEditorFile);
    });
    $("scenario-duplicate-submit").addEventListener("click", duplicateScenario);

    function renderScenarios(items) {
      scenarioItems = Array.isArray(items) ? items.slice() : [];
      const previousScenario = scenarioSelect.value;
      scenarioSelect.replaceChildren();
      const validCount = items.filter((item) => item.valid).length;
      $("scenario-builder").open = validCount === 0 || readPreference("hookstorm-advanced-default", "false") === "true";
      const placeholder = node("option", "", validCount ? "Select a scenario…" : "No runnable scenarios");
      placeholder.value = "";
      scenarioSelect.appendChild(placeholder);
      const investigationScenario = $("investigation-scenario");
      const previousInvestigationScenario = investigationScenario.value;
      investigationScenario.replaceChildren();
      const investigationPlaceholder = node("option", "", "Select the matching YAML scenario…");
      investigationPlaceholder.value = "";
      investigationScenario.appendChild(investigationPlaceholder);
      for (const item of items) {
        const option = node("option", "", item.valid ? (item.name + " · " + item.events + " event(s)") : (item.file + " · invalid YAML"));
        option.value = item.file;
        option.dataset.name = item.name;
        option.disabled = !item.valid;
        scenarioSelect.appendChild(option);
        const investigationOption = node("option", "", item.valid ? (item.name + " · " + item.events + " event(s)") : (item.file + " · invalid YAML"));
        investigationOption.value = item.file;
        investigationOption.dataset.name = item.name;
        investigationOption.disabled = !item.valid;
        investigationScenario.appendChild(investigationOption);
      }
      if (previousScenario && [...scenarioSelect.options].some((option) => option.value === previousScenario && !option.disabled)) {
        scenarioSelect.value = previousScenario;
      }
      if (previousInvestigationScenario) investigationScenario.value = previousInvestigationScenario;
      setLocalizedText($("scenario-help"), items.length
        ? "Found " + validCount + " valid scenario(s) in the configured directory."
        : "Choose an existing scenario or create one with the form below.");
      const emptyState = $("scenario-empty");
      emptyState.replaceChildren();
      if (validCount === 0) {
        emptyState.hidden = false;
        emptyState.appendChild(node("strong", "", items.length ? "No runnable scenarios yet" : "Let’s create your first scenario"));
        if (items.length) {
          emptyState.appendChild(node("span", "", "YAML files were found, but none passed validation. Run hookstorm validate FILE.yaml in your terminal and fix the reported errors."));
        } else {
          emptyState.appendChild(node("span", "", "Create a safe starter scenario with the form below, or run "));
          emptyState.appendChild(node("code", "", "hookstorm quickstart"));
          emptyState.appendChild(node("span", "", " in a terminal. To load bundled examples, restart with "));
          emptyState.appendChild(node("code", "", "hookstorm ui --scenarios-dir examples"));
          emptyState.appendChild(node("span", "", "."));
        }
      } else {
        emptyState.hidden = true;
      }
      updateRunButton();
      renderScenarioLibrary();
    }

    let pinnedBaselineRunId = null;

    function renderHistory(items) {
      runItems = Array.isArray(items) ? items.slice() : [];
      $("stats").hidden = !runItems.length;
      $("stat-runs").textContent = String(runItems.length);
      $("stat-pass").textContent = String(runItems.filter((item) => item.success).length);
      $("stat-attempts").textContent = String(runItems.reduce((sum, item) => sum + Number(item.attempts || 0), 0));
      const runSelect = $("investigation-run-id");
      const selectedRun = runSelect.value;
      runSelect.replaceChildren();
      const runPlaceholder = node("option", "", runItems.length ? "Select a local run…" : "No local runs yet");
      runPlaceholder.value = "";
      runSelect.appendChild(runPlaceholder);
      for (const item of runItems) {
        const option = node("option", "", (item.scenario || "Run") + " · " + item.run_id + " · " + (item.passed || 0) + "/" + (item.total_deliveries || 0));
        option.value = item.run_id;
        runSelect.appendChild(option);
      }
      if (selectedRun) runSelect.value = selectedRun;
      renderFilteredHistory();
    }

    function renderFilteredHistory() {
      const query = ($("runs-search").value || "").trim().toLowerCase();
      const status = $("runs-status").value;
      const period = $("runs-period").value;
      const sort = $("runs-sort").value;
      const cutoff = period === "all" ? null : Date.now() - Number(period) * 24 * 60 * 60 * 1000;
      const filtered = runItems.filter((item) => {
        if (status === "success" && !item.success) return false;
        if (status === "failed" && item.success) return false;
        if (cutoff !== null) {
          const timestamp = Date.parse(item.started_at || "");
          if (Number.isFinite(timestamp) && timestamp < cutoff) return false;
        }
        if (query) {
          const haystack = [item.scenario, item.run_id, item.started_at, item.target]
            .filter(Boolean).join(" ").toLowerCase();
          if (!haystack.includes(query)) return false;
        }
        return true;
      });
      filtered.sort((a, b) => {
        if (sort === "oldest") return Date.parse(a.started_at || "") - Date.parse(b.started_at || "");
        if (sort === "slowest") return Number(b.duration_ms || 0) - Number(a.duration_ms || 0);
        return Date.parse(b.started_at || "") - Date.parse(a.started_at || "");
      });
      setLocalizedText($("runs-filter-summary"), "Showing " + filtered.length + " of " + runItems.length + " runs");
      historyBox.replaceChildren();
      if (!filtered.length) {
        historyBox.appendChild(node("div", "empty", runItems.length
          ? "No runs match these filters."
          : "No runs in local history yet. Run a test from Tests to see the result here."));
        const action = node("button", "secondary", runItems.length ? "Clear filters" : "Create a test");
        action.type = "button";
        action.addEventListener("click", () => {
          if (runItems.length) {
            $("runs-search").value = "";
            $("runs-status").value = "all";
            $("runs-period").value = "all";
            $("runs-sort").value = "newest";
            renderFilteredHistory();
          } else {
            navigateToPage("tests");
            $("scenario-builder").open = true;
            $("scenario-builder-name").focus();
          }
        });
        historyBox.appendChild(action);
        return;
      }
      for (const item of filtered) {
        const button = node("button", "history-item");
        button.type = "button";
        const info = node("div");
        info.appendChild(node("div", "history-name", item.scenario || "Unnamed scenario"));
        info.appendChild(node("div", "history-meta", (item.started_at || "") + " · " + item.passed + "/" + item.total_deliveries + " passed · " + Number(item.duration_ms || 0).toFixed(0) + " ms"));
        const badge = node("span", "result-tag " + (item.success ? "pass" : "fail"), item.success ? "PASS" : "FAIL");
        button.append(info, badge);
        button.addEventListener("click", () => showRun(item.run_id));
        historyBox.appendChild(button);
      }
    }

    function openInvestigationForDelivery(run, delivery) {
      prefillInvestigationFromRun(run, delivery.event_id);
      const scenarioOptions = Array.from($("investigation-scenario").options);
      const matchingScenario = typeof run.scenario_fingerprint === "string"
        ? scenarioOptions.find((option) => option.dataset.fingerprint === run.scenario_fingerprint)
        : scenarioOptions.find((option) => option.dataset.name === run.scenario);
      if (matchingScenario) $("investigation-scenario").value = matchingScenario.value;
      revealInvestigationPanel();
      $("investigation-event-id").focus();
    }

    function runMetrics(run) {
      const summary = run.summary || {};
      const deliveries = Array.isArray(run.deliveries) ? run.deliveries : [];
      const samples = deliveries.map((delivery) =>
        (delivery.attempts || []).reduce((total, attempt) => total + Number(attempt.latency_ms || 0), 0)
      ).sort((a, b) => a - b);
      const index = Math.max(0, Math.min(samples.length - 1, Math.ceil(samples.length * 0.95) - 1));
      const total = Number(summary.total_deliveries ?? deliveries.length);
      const passed = Number(summary.passed || 0);
      return {
        total,
        passed,
        failed: Number(summary.failed ?? Math.max(0, total - passed)),
        passRate: total ? Math.round((passed / total) * 10000) / 100 : 0,
        p95: samples.length ? Math.round(samples[index] * 100) / 100 : 0
      };
    }

    function renderQuickComparison(current, baseline, description) {
      const panel = $("run-comparison");
      panel.replaceChildren();
      panel.hidden = false;
      if (!baseline) {
        panel.appendChild(node("strong", "", "No previous run with the same scenario version was found."));
        return;
      }
      if (!current.scenario_fingerprint || !baseline.scenario_fingerprint ||
          current.scenario_fingerprint !== baseline.scenario_fingerprint) {
        panel.appendChild(node("strong", "", "These runs use different scenario versions and cannot be compared here."));
        return;
      }
      const now = runMetrics(current);
      const before = runMetrics(baseline);
      const p95Change = before.p95 > 0 ? ((now.p95 - before.p95) / before.p95) * 100 : 0;
      const worse = now.failed > before.failed || p95Change > 20;
      const better = now.failed < before.failed || p95Change < -20;
      const state = worse ? "WORSE" : better ? "BETTER" : "SAME";
      panel.dataset.state = state.toLowerCase();
      panel.appendChild(node("div", "comparison-heading", "Quick summary comparison · " + state));
      panel.appendChild(node("p", "comparison-note", "Compared with " + description + ". Same scenario version; based on failed deliveries and p95 delivery time only."));
      const grid = node("div", "run-comparison-grid");
      for (const [label, oldValue, newValue] of [
        ["Failed deliveries", before.failed, now.failed],
        ["Pass rate", before.passRate + "%", now.passRate + "%"],
        ["p95 delivery time", before.p95.toFixed(2) + " ms", now.p95.toFixed(2) + " ms"]
      ]) {
        const metric = node("div", "run-comparison-metric");
        metric.append(node("span", "", label), node("strong", "", String(newValue)), node("small", "", "Previous: " + oldValue));
        grid.appendChild(metric);
      }
      panel.appendChild(grid);
      panel.appendChild(node("p", "comparison-note", "This is a quick summary check, not the full event-level history comparison."));
    }

    async function compareWithPreviousRun(run, button) {
      button.disabled = true;
      try {
        if (!run.scenario_fingerprint) {
          renderQuickComparison(run, null, "previous run");
          return;
        }
        const currentIndex = runItems.findIndex((item) => item.run_id === run.run_id);
        const candidates = (currentIndex >= 0 ? runItems.slice(currentIndex + 1) : runItems)
          .filter((item) => item.scenario === run.scenario && item.run_id !== run.run_id);
        for (const candidate of candidates) {
          const data = await api("/api/runs/" + encodeURIComponent(candidate.run_id));
          if (data.run && data.run.scenario_fingerprint === run.scenario_fingerprint) {
            renderQuickComparison(run, data.run, "the previous run " + candidate.run_id);
            return;
          }
        }
        renderQuickComparison(run, null, "previous run");
      } catch (error) {
        showToast(error.message, "error");
      } finally {
        button.disabled = false;
      }
    }

    async function compareWithPinnedBaseline(run, button) {
      if (!pinnedBaselineRunId) return;
      button.disabled = true;
      try {
        const data = await api("/api/runs/" + encodeURIComponent(pinnedBaselineRunId));
        renderQuickComparison(run, data.run, "the pinned baseline " + pinnedBaselineRunId);
      } catch (error) {
        showToast(error.message, "error");
      } finally {
        button.disabled = false;
      }
    }

    function buildRunMarkdown(run) {
      const summary = run.summary || {};
      const safe = (value) => String(value == null ? "" : value).replace(/[\r\n]+/g, " ").trim();
      const lines = [
        "# HookStorm run",
        "",
        "- Scenario: " + safe(run.scenario),
        "- Result: " + (summary.success ? "PASS" : "FAIL"),
        "- Run ID: " + safe(run.run_id),
        "- Started: " + safe(run.started_at),
        "- Deliveries: " + Number(summary.passed || 0) + "/" + Number(summary.total_deliveries || 0) + " passed",
        "- HTTP attempts: " + Number(summary.attempts || 0),
        "- Duration: " + Number(run.duration_ms || 0).toFixed(2) + " ms"
      ];
      const failed = (run.deliveries || []).filter((delivery) => !delivery.passed);
      if (failed.length) {
        lines.push("", "## Failed deliveries");
        for (const delivery of failed) {
          const latest = (delivery.attempts || []).slice(-1)[0] || {};
          lines.push("- " + safe(delivery.event_type) + " · event " + safe(delivery.event_id) +
            " · HTTP " + (latest.status_code == null ? "ERR" : latest.status_code) +
            " · attempt " + Number(latest.attempt || 0));
        }
      }
      lines.push("", "_Generated from HookStorm's sanitized local run history._");
      return lines.join("\n");
    }

    function renderRun(run) {
      detailBox.hidden = false;
      detailBox.replaceChildren();
      const summary = run.summary || {};
      const deliveries = Array.isArray(run.deliveries) ? run.deliveries : [];
      const passed = Number(summary.passed || 0);
      const total = Number(summary.total_deliveries ?? deliveries.length);
      const firstFailure = deliveries.find((delivery) => !delivery.passed);
      const lastFailureAttempt = firstFailure ? (firstFailure.attempts || []).slice(-1)[0] : null;
      const verdict = summary.success
        ? "✓ " + passed + " of " + total + " events delivered"
        : lastFailureAttempt && lastFailureAttempt.status_code != null
          ? "✕ Delivery failed: receiver returned HTTP " + lastFailureAttempt.status_code + " on attempt " + lastFailureAttempt.attempt
          : "✕ Delivery test failed · " + passed + "/" + total + " passed";
      const heading = node("div", "detail-title");
      heading.appendChild(node("strong", "", (run.scenario || "Run") + " · " + (summary.success ? "PASS" : "FAIL")));
      heading.appendChild(node("span", "result-tag " + (summary.success ? "pass" : "fail"), summary.success ? "PASS" : "FAIL"));
      detailBox.appendChild(heading);
      detailBox.appendChild(node("div", "run-verdict", verdict));
      detailBox.appendChild(node("div", "detail-meta", "Run ID: " + run.run_id + " · " + run.started_at));
      detailBox.appendChild(node("div", "detail-meta", "Deliveries: " + passed + "/" + total + " · HTTP attempts: " + summary.attempts + " · Duration: " + Number(run.duration_ms || 0).toFixed(0) + " ms"));

      const actions = node("div", "run-actions");
      const matchingScenario = scenarioItems.find((item) => item.valid &&
        typeof run.scenario_fingerprint === "string" && item.fingerprint === run.scenario_fingerprint);
      const rerun = node("button", "secondary", "Run again");
      rerun.type = "button";
      rerun.disabled = !matchingScenario || !run.target;
      rerun.title = rerun.disabled
        ? "The original scenario version is not available. Choose a matching version in Tests before running again."
        : "Run this exact saved scenario version against the recorded local target.";
      rerun.addEventListener("click", () => {
        if (!matchingScenario || !run.target) return;
        selectScenarioFile(matchingScenario.file);
        targetInput.value = run.target;
        updateRunButton();
        navigateToPage("tests");
        if (runButton.disabled) {
          showToast("Choose a local receiver URL before running again.", "error");
          targetInput.focus();
          return;
        }
        runButton.click();
      });
      actions.appendChild(rerun);
      if (rerun.disabled) {
        actions.appendChild(node("div", "field-help", "The original scenario version is not available. Choose a matching version in Tests before running again."));
      }

      const comparePrevious = node("button", "secondary", "Compare with previous");
      comparePrevious.type = "button";
      comparePrevious.addEventListener("click", () => compareWithPreviousRun(run, comparePrevious));
      actions.appendChild(comparePrevious);

      const setBaseline = node("button", "secondary", pinnedBaselineRunId === run.run_id ? "Baseline set · this session" : "Set as baseline");
      setBaseline.type = "button";
      setBaseline.disabled = pinnedBaselineRunId === run.run_id;
      setBaseline.addEventListener("click", () => {
        pinnedBaselineRunId = run.run_id;
        setBaseline.textContent = "Baseline set · this session";
        setBaseline.disabled = true;
        showToast("Pinned this run as the comparison baseline for this session.", "success");
      });
      actions.appendChild(setBaseline);

      const comparePinned = node("button", "secondary", "Compare with baseline");
      comparePinned.type = "button";
      comparePinned.disabled = !pinnedBaselineRunId || pinnedBaselineRunId === run.run_id;
      comparePinned.title = !pinnedBaselineRunId ? "Pin a run as the baseline first." : "";
      comparePinned.addEventListener("click", () => compareWithPinnedBaseline(run, comparePinned));
      actions.appendChild(comparePinned);
      if (!pinnedBaselineRunId) {
        actions.appendChild(node("div", "field-help", "Pin a run as the baseline first."));
      } else if (pinnedBaselineRunId === run.run_id) {
        actions.appendChild(node("div", "field-help", "This run is already the pinned baseline, so it cannot be compared against itself."));
      }

      const copySummary = node("button", "secondary", "Copy Markdown summary");
      copySummary.type = "button";
      copySummary.addEventListener("click", () => copyText(buildRunMarkdown(run)));
      actions.appendChild(copySummary);
      detailBox.appendChild(actions);

      const comparison = node("section", "run-comparison");
      comparison.id = "run-comparison";
      comparison.hidden = true;
      comparison.setAttribute("aria-live", "polite");
      detailBox.appendChild(comparison);
      if (runItems.length && runItems[0].run_id === run.run_id) {
        compareWithPreviousRun(run, comparePrevious);
      }

      if (firstFailure) {
        const guidance = node("section", "run-guidance");
        guidance.appendChild(node("strong", "", "What happened"));
        guidance.appendChild(node("p", "", "The delivery did not pass its expected checks. Last response: HTTP " +
          (lastFailureAttempt.status_code == null ? "ERR" : lastFailureAttempt.status_code) +
          " on attempt " + Number(lastFailureAttempt.attempt || 0) + "."));
        guidance.appendChild(node("strong", "", "What to try next"));
        guidance.appendChild(node("p", "", "Review the receiver logs around the run time, then open an investigation for the failed event."));
        const investigateFailure = node("button", "secondary", "Investigate failure");
        investigateFailure.type = "button";
        investigateFailure.addEventListener("click", () => openInvestigationForDelivery(run, firstFailure));
        guidance.appendChild(investigateFailure);
        detailBox.appendChild(guidance);
      }

      const downloads = node("div", "download-links");
      for (const [format, label, extension] of [["html", "Download HTML report", "html"], ["json", "Download JSON", "json"], ["junit", "Download JUnit XML", "xml"]]) {
        const link = node("a", "download-link", label);
        link.href = "/api/runs/" + encodeURIComponent(run.run_id) + "/report." + format;
        link.download = "hookstorm-" + run.run_id + "." + extension;
        downloads.appendChild(link);
      }
      detailBox.appendChild(downloads);

      for (const delivery of deliveries) {
        const card = node("div", "delivery");
        const top = node("div", "delivery-top");
        const title = node("div");
        title.appendChild(node("div", "delivery-name", delivery.event_type || "delivery"));
        title.appendChild(node("div", "delivery-id", "Event ID: " + (delivery.event_id || "—") + " · duplicate " + (delivery.duplicate_index || 0)));
        top.append(title, node("span", "result-tag " + (delivery.passed ? "pass" : "fail"), delivery.passed ? "PASS" : "FAIL"));
        card.appendChild(top);
        const attempts = node("div", "attempts");
        for (const attempt of (delivery.attempts || [])) {
          const label = "Attempt " + attempt.attempt + " · +" + Number(attempt.elapsed_ms || 0).toFixed(0) +
            " ms · HTTP " + (attempt.status_code == null ? "ERR" : attempt.status_code) +
            " · " + Number(attempt.latency_ms || 0).toFixed(1) + " ms";
          attempts.appendChild(node("span", "attempt " + (attempt.passed ? "" : "bad"), label));
        }
        card.appendChild(attempts);
        const latest = (delivery.attempts || []).slice(-1)[0];
        if (latest && latest.error) card.appendChild(node("div", "help", latest.error));
        const investigateButton = node("button", "secondary", delivery.passed ? "Investigate this event" : "Investigate this failure");
        investigateButton.type = "button";
        investigateButton.style.marginTop = "10px";
        investigateButton.addEventListener("click", () => openInvestigationForDelivery(run, delivery));
        card.appendChild(investigateButton);
        detailBox.appendChild(card);
      }
      if (run.verification) {
        const verify = run.verification;
        detailBox.appendChild(node("div", "verify", "Business-state verification: " + (verify.passed ? "PASS" : "FAIL") + " · HTTP " + (verify.status_code == null ? "ERR" : verify.status_code)));
      }
    }

    async function showRun(runId) {
      try {
        const data = await api("/api/runs/" + encodeURIComponent(runId));
        renderRun(data.run);
      } catch (error) {
        showStatus(error.message, "error");
      }
    }

    async function loadRuns() {
      const data = await api("/api/runs");
      renderHistory(data.runs);
    }

    function renderInvestigationHistory(items) {
      savedInvestigations = Array.isArray(items) ? items : [];
      const list = $("saved-investigations");
      list.replaceChildren();
      for (const selectId of ["investigation-baseline", "investigation-current"]) {
        const select = $(selectId);
        const previous = select.value;
        select.replaceChildren();
        const placeholder = node("option", "", "Select report…");
        placeholder.value = "";
        select.appendChild(placeholder);
        for (const item of savedInvestigations) {
          const option = node("option", "", item.event_id + " · " + item.status + " · " + item.created_at);
          option.value = item.investigation_id;
          select.appendChild(option);
        }
        if (savedInvestigations.some((item) => item.investigation_id === previous)) select.value = previous;
      }
      if (!savedInvestigations.length) {
        list.appendChild(node("div", "empty", "No saved investigations yet. Build a unified investigation to create the first report."));
        return;
      }
      for (const item of savedInvestigations) {
        const row = node("div", "investigation-history-item");
        const info = node("div");
        info.appendChild(node("div", "history-name", item.event_id + " · " + item.status));
        info.appendChild(node("div", "history-meta", item.created_at + (item.run_id ? " · run " + item.run_id : "")));
        const open = node("button", "secondary", "Open report");
        open.type = "button";
        open.addEventListener("click", async () => {
          try {
            const saved = await api("/api/investigations/" + encodeURIComponent(item.investigation_id));
            renderInvestigation(saved.investigation);
            revealInvestigationPanel();
            investigationStatus("Loaded saved investigation from local history.", "success");
          } catch (error) {
            investigationStatus(error.message, "error");
          }
        });
        row.append(info, open);
        list.appendChild(row);
      }
    }

    async function loadInvestigationHistory() {
      const [history, recurring] = await Promise.all([
        api("/api/investigations"),
        api("/api/recurring-findings")
      ]);
      renderInvestigationHistory(history.investigations);
      const target = $("recurring-findings");
      target.replaceChildren();
      const items = recurring.recurring_findings || [];
      if (!items.length) {
        target.appendChild(node("div", "empty", "No repeated finding IDs yet. This uses saved local reports; it does not monitor external systems."));
      } else {
        for (const item of items) {
          const card = node("section", "evidence-card");
          card.appendChild(node("h4", "", item.finding));
          card.appendChild(node("p", "", item.occurrences + " occurrence(s) across " + item.event_ids.length + " event ID(s)"));
          target.appendChild(card);
        }
      }
    }

    function showComparison(data) {
      const target = $("comparison-result");
      target.replaceChildren();
      const changes = data.changes || [];
      if (!changes.length) target.appendChild(node("div", "empty", "No changes in the compared summary fields."));
      for (const change of changes) {
        const card = node("div", "comparison-delta");
        card.appendChild(node("strong", "", change.field.replaceAll("_", " ")));
        card.appendChild(node("p", "", String(change.baseline) + " → " + String(change.current)));
        target.appendChild(card);
      }
      for (const entry of [
        ["New findings", data.new_findings || []],
        ["Resolved findings", data.resolved_findings || []],
        ["Unchanged findings", data.unchanged_findings || []]
      ]) {
        const card = node("div", "comparison-delta");
        card.appendChild(node("strong", "", entry[0]));
        card.appendChild(node("p", "", entry[1].length ? entry[1].join(", ") : "None"));
        target.appendChild(card);
      }
    }

    $("compare-investigations").addEventListener("click", async () => {
      const baselineId = $("investigation-baseline").value;
      const currentId = $("investigation-current").value;
      const status = $("comparison-status");
      if (!baselineId || !currentId) {
        setLocalizedText(status, "Select both reports to compare.");
        status.className = "status visible error";
        return;
      }
      try {
        const result = await api("/api/investigations/compare", {
          method: "POST",
          headers: {"Content-Type":"application/json","X-HookStorm-Request":"1"},
          body: JSON.stringify({baseline_id:baselineId,current_id:currentId})
        });
        showComparison(result.comparison);
        setLocalizedText(status, "Comparison complete. Differences use saved report summaries and finding identifiers.");
        status.className = "status visible success";
      } catch (error) {
        setLocalizedText(status, error.message);
        status.className = "status visible error";
      }
    });
    $("refresh-investigations").addEventListener("click", () => {
      loadInvestigationHistory().catch((error) => showStatus(error.message, "error"));
    });

    function selectedInvestigationSources() {
      return Array.from(document.querySelectorAll('input[name="investigation-source"]:checked'))
        .map((input) => input.value);
    }

    function configureInvestigationSourceChecks() {
      const checks = Array.from(document.querySelectorAll('input[name="investigation-source"]'));
      const auto = checks.find((input) => input.value === "auto");
      for (const check of checks) {
        check.addEventListener("change", () => {
          if (check.value === "auto" && check.checked) {
            for (const other of checks) if (other !== auto) other.checked = false;
          } else if (check.checked && auto) {
            auto.checked = false;
          }
        });
      }
    }

    function investigationStatus(message, kind) {
      const box = $("investigation-status");
      setLocalizedText(box, message);
      box.className = "status visible " + kind;
    }

    function appendTextCard(parent, heading, body, className) {
      const card = node("section", className || "evidence-card");
      card.appendChild(node("h4", "", heading));
      if (body !== undefined && body !== null && body !== "") {
        card.appendChild(node("p", "", body));
      }
      parent.appendChild(card);
      return card;
    }

    function safeExportName(value) {
      return String(value || "event").replace(/[^A-Za-z0-9._-]+/g, "_").slice(0, 80) || "event";
    }

    function downloadInvestigationFile(filename, content, mimeType) {
      const blob = new Blob([content], {type: mimeType});
      const url = URL.createObjectURL(blob);
      const link = node("a");
      link.href = url;
      link.download = filename;
      link.hidden = true;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    function investigationMarkdown(data) {
      const report = data.investigation_report || {};
      const receiver = data.receiver_evidence || {};
      const integrity = receiver.evidence_integrity || {};
      const provider = data.provider_evidence || {};
      const evidence = report.evidence || {};
      const rootCause = report.root_cause || {};
      const confirmedFacts = Array.isArray(rootCause.confirmed_facts)
        ? rootCause.confirmed_facts.filter((item) => item && typeof item.fact === "string" && item.fact.trim())
        : [];
      const rootCauseConflicts = Array.isArray(rootCause.conflicts) ? rootCause.conflicts : [];
      const findings = Array.isArray(report.findings) ? report.findings : [];
      const limitations = Array.isArray(report.limitations) ? report.limitations : [];
      const nextSteps = report.actions && Array.isArray(report.actions.recommended_next_steps)
        ? report.actions.recommended_next_steps.filter((item) => typeof item === "string" && item.trim()) : [];
      const timeline = Array.isArray(data.timeline) ? data.timeline : [];
      const rootCauseStatus = rootCause.status || report.status || "unconfirmed";
      const unknownSummary = rootCauseStatus === "conflicted"
        ? "The sources disagree. Reconcile the conflicting records before naming one cause."
        : rootCauseStatus === "incomplete"
          ? "Some receiver evidence is incomplete, so the receiver-side cause cannot be confirmed yet."
          : rootCauseStatus === "confirmed"
            ? "The receiver log confirms the recorded failure, but this alone does not establish a wider infrastructure cause."
            : "The available evidence does not confirm a receiver-side root cause.";
      const unknownDetails = [
        ...rootCauseConflicts.map((item) => item && item.detail).filter((item) => typeof item === "string" && item.trim()),
        ...limitations.filter((item) => typeof item === "string" && item.trim())
      ];
      const lines = [
        "# HookStorm delivery investigation", "",
        "- Event ID: " + (report.event_id || data.event_id || "unknown"),
        "- Status: " + (report.status || "unconfirmed"),
        "- Read-only: " + (data.read_only ? "yes" : "no"), "",
        "## Summary", "",
        report.headline || "Investigation assembled", "",
        report.summary || "No summary was provided.", "",
        "## At a glance", "",
        "### What the sources confirm", ""
      ];
      if (confirmedFacts.length) {
        for (const item of confirmedFacts.slice(0, 3)) {
          lines.push("- " + item.fact + (item.source ? " (source: " + item.source + ")" : ""));
        }
      } else {
        lines.push("- No confirmed observations have been recorded yet.");
      }
      lines.push("", "### What remains unknown", "", unknownSummary);
      for (const item of [...new Set(unknownDetails)].slice(0, 2)) lines.push("- " + item);
      lines.push(
        "", "### Recommended next step", "",
        nextSteps[0] || "Review the detailed findings before taking action.",
        "", "## Evidence overview", "",
        "- Receiver records: " + (receiver.matching_record_count || 0),
        "- Receiver evidence complete: " + (integrity.complete === true ? "yes" : "no"),
        "- Receiver root cause confirmed: " + (((receiver.root_cause || {}).confirmed) ? "yes" : "no"),
        "- Provider: " + (provider.provider || "not queried"),
        "- Provider status: " + (provider.status || "not available"),
        "- Evidence consistency: " + (evidence.consistency_status || "insufficient_evidence"),
        "- Contradictions: " + (evidence.contradiction_count || 0),
        "- Divergences: " + (evidence.divergence_count || 0), "",
        "## Findings", ""
      );
      if (findings.length) {
        for (const finding of findings.slice(0, 30)) {
          lines.push("- **" + (finding.status || "observed") + "** — " +
            (finding.title || finding.id || "Finding") + ": " + (finding.detail || ""));
        }
      } else {
        lines.push("- No findings were reported.");
      }
      lines.push("", "## Limitations and proof boundaries", "");
      if (limitations.length) {
        for (const item of limitations.slice(0, 20)) lines.push("- " + item);
      } else {
        lines.push("- No limitations were listed.");
      }
      lines.push("", "## Recommended next steps", "");
      if (nextSteps.length) {
        for (const item of nextSteps.slice(0, 10)) lines.push("- " + item);
      } else {
        lines.push("- No next steps were listed.");
      }
      lines.push("", "## Unified timeline", "");
      if (timeline.length) {
        for (const item of timeline.slice(0, 100)) {
          const identity = [
            item.provider || "", item.event_type || "",
            item.event_id ? ("event " + item.event_id) : "",
            item.provider_delivery_id ? ("delivery " + item.provider_delivery_id) : "",
            item.request_id ? ("request " + item.request_id) : "",
            item.status_code != null ? ("HTTP " + item.status_code) : "",
            item.outcome || "", item.error_code || ""
          ].filter(Boolean).join(" · ");
          lines.push("- " + (item.timestamp || "Timestamp unavailable") + " — " +
            ([item.kind, item.source].filter(Boolean).join(" · ") || "Evidence record") +
            (identity ? " — " + identity : ""));
        }
      } else {
        lines.push("- No timeline records matched.");
      }
      if (timeline.length > 100 || data.timeline_truncated) {
        lines.push("", "Note: the exported timeline is bounded; not every source record is necessarily shown.");
      }
      lines.push("", "---", "Generated locally by HookStorm. Provider observations are not, by themselves, proof of receiver-side root cause.");
      return lines.join(String.fromCharCode(10)) + String.fromCharCode(10);
    }

    function renderInvestigation(data) {
      investigationResult.hidden = false;
      investigationResult.replaceChildren();
      const report = data.investigation_report || {};
      const evidence = report.evidence || {};
      const rootCause = report.root_cause || {};
      const state = report.status || "unconfirmed";
      const summary = node("section", "investigation-summary");
      summary.appendChild(node("span", "state-tag " + state, state.replaceAll("_", " ")));
      summary.appendChild(node("h3", "", report.headline || "Investigation assembled"));
      summary.appendChild(node("p", "", report.summary || "Review the evidence and proof boundaries below."));
      summary.appendChild(node("p", "detail-meta", "Event: " + (report.event_id || data.event_id || "—") + " · Read-only: " + (data.read_only ? "yes" : "no")));
      investigationResult.appendChild(summary);

      const confirmedFacts = Array.isArray(rootCause.confirmed_facts)
        ? rootCause.confirmed_facts.filter((item) => item && typeof item.fact === "string" && item.fact.trim())
        : [];
      const rootCauseConflicts = Array.isArray(rootCause.conflicts) ? rootCause.conflicts : [];
      const briefLimitations = Array.isArray(report.limitations) ? report.limitations : [];
      const briefSteps = report.actions && Array.isArray(report.actions.recommended_next_steps)
        ? report.actions.recommended_next_steps.filter((item) => typeof item === "string" && item.trim())
        : [];
      const rootCauseStatus = rootCause.status || state;
      investigationResult.appendChild(node("div", "subsection-title", "At a glance"));
      const brief = node("section", "investigation-brief");

      const knownCard = node("section", "investigation-brief-card");
      knownCard.appendChild(node("h4", "", "What the sources confirm"));
      if (confirmedFacts.length) {
        const knownList = node("ul");
        for (const item of confirmedFacts.slice(0, 3)) {
          const fact = node("li", "", item.fact);
          if (item.source) fact.appendChild(node("span", "investigation-brief-source", "Source: " + item.source));
          knownList.appendChild(fact);
        }
        knownCard.appendChild(knownList);
        if (confirmedFacts.length > 3) {
          knownCard.appendChild(node("p", "investigation-brief-more", "More confirmed observations are available in the detailed report."));
        }
      } else {
        knownCard.appendChild(node("p", "", "No confirmed observations have been recorded yet."));
      }
      brief.appendChild(knownCard);

      const unknownCard = node("section", "investigation-brief-card");
      unknownCard.appendChild(node("h4", "", "What remains unknown"));
      const unknownSummary = rootCauseStatus === "conflicted"
        ? "The sources disagree. Reconcile the conflicting records before naming one cause."
        : rootCauseStatus === "incomplete"
          ? "Some receiver evidence is incomplete, so the receiver-side cause cannot be confirmed yet."
          : rootCauseStatus === "confirmed"
            ? "The receiver log confirms the recorded failure, but this alone does not establish a wider infrastructure cause."
            : "The available evidence does not confirm a receiver-side root cause.";
      unknownCard.appendChild(node("p", "", unknownSummary));
      const unknownDetails = [];
      for (const item of rootCauseConflicts) {
        if (item && typeof item.detail === "string" && item.detail.trim()) unknownDetails.push(item.detail);
      }
      for (const item of briefLimitations) {
        if (typeof item === "string" && item.trim()) unknownDetails.push(item);
      }
      if (unknownDetails.length) {
        const unknownList = node("ul");
        for (const item of [...new Set(unknownDetails)].slice(0, 2)) {
          unknownList.appendChild(node("li", "", item));
        }
        unknownCard.appendChild(unknownList);
        if (unknownDetails.length > 2) {
          unknownCard.appendChild(node("p", "investigation-brief-more", "Additional limitations are listed in the detailed report."));
        }
      }
      brief.appendChild(unknownCard);

      const actionCard = node("section", "investigation-brief-card");
      actionCard.appendChild(node("h4", "", "Recommended next step"));
      actionCard.appendChild(node("p", "", briefSteps[0] || "Review the detailed findings before taking action."));
      if (briefSteps.length > 1) {
        actionCard.appendChild(node("p", "investigation-brief-more", "More recommendations are listed below."));
      }
      brief.appendChild(actionCard);
      investigationResult.appendChild(brief);

      const exportActions = node("div", "source-row");
      const jsonExport = node("button", "secondary", "Download JSON");
      jsonExport.type = "button";
      jsonExport.addEventListener("click", () => {
        const eventName = safeExportName(report.event_id || data.event_id);
        downloadInvestigationFile(
          "hookstorm-investigation-" + eventName + ".json",
          JSON.stringify(data, null, 2) + String.fromCharCode(10),
          "application/json;charset=utf-8"
        );
      });
      const markdownExport = node("button", "secondary", "Download Markdown");
      markdownExport.type = "button";
      markdownExport.addEventListener("click", () => {
        const eventName = safeExportName(report.event_id || data.event_id);
        downloadInvestigationFile(
          "hookstorm-investigation-" + eventName + ".md",
          investigationMarkdown(data),
          "text/markdown;charset=utf-8"
        );
      });
      const copyMarkdown = node("button", "secondary", "Copy Markdown investigation");
      copyMarkdown.type = "button";
      copyMarkdown.addEventListener("click", () => copyText(investigationMarkdown(data)));
      exportActions.append(jsonExport, markdownExport, copyMarkdown);
      investigationResult.appendChild(exportActions);

      const summaryGrid = node("div", "investigation-grid");
      const receiver = data.receiver_evidence || {};
      const integrity = receiver.evidence_integrity || {};
      appendTextCard(
        summaryGrid,
        "Receiver evidence",
        "Matching records: " + (receiver.matching_record_count || 0) +
          " · Complete: " + (integrity.complete === true ? "yes" : "no") +
          " · Root cause: " + ((receiver.root_cause || {}).confirmed ? "confirmed" : "not confirmed")
      );
      const provider = data.provider_evidence;
      appendTextCard(
        summaryGrid,
        "Provider observation",
        provider
          ? (provider.provider || "Provider") + " · " + (provider.status || "unknown") +
            " · Records: " + (provider.count == null ? 0 : provider.count) +
            (provider.delivery_attempt_history_available === false ? " · no endpoint delivery-attempt history" : "")
          : "No provider record was queried. Provider selection: " + (((data.provider_selection || {}).status) || "disabled")
      );
      const localHistory = data.local_history || {};
      const localLinks = Array.isArray(localHistory.runs) ? localHistory.runs : [];
      const correlationLabels = localLinks.map((item) => {
        const link = item.local_correlation || {};
        return (item.kind || "run") + ": " + (link.status || "not verified");
      });
      appendTextCard(
        summaryGrid,
        "Local run / scenario correlation",
        "Matching runs: " + (localHistory.matching_runs == null ? 0 : localHistory.matching_runs) +
          (correlationLabels.length ? " · " + correlationLabels.join("; ") : " · no exact local scenario link available") +
          " · This confirms identity linkage only, not receiver root cause."
      );
      appendTextCard(
        summaryGrid,
        "Evidence consistency",
        (evidence.consistency_status || "insufficient_evidence") +
          " · Contradictions: " + (evidence.contradiction_count || 0) +
          " · Divergences: " + (evidence.divergence_count || 0)
      );
      investigationResult.appendChild(summaryGrid);

      const findings = Array.isArray(report.findings) ? report.findings : [];
      if (findings.length) {
        investigationResult.appendChild(node("div", "subsection-title", "Findings"));
        const findingGrid = node("div", "investigation-grid");
        for (const finding of findings.slice(0, 30)) {
          const card = node("section", "evidence-card");
          card.appendChild(node("span", "state-tag " + (finding.status || "observed"), finding.status || "observed"));
          card.appendChild(node("h4", "", finding.title || finding.id || "Finding"));
          card.appendChild(node("p", "", finding.detail || ""));
          findingGrid.appendChild(card);
        }
        investigationResult.appendChild(findingGrid);
      }

      const sourceCards = [];
      for (const source of (receiver.source_reports || [])) {
        const card = node("section", "evidence-card");
        card.appendChild(node("h4", "", (source.name || source.source || "Receiver source") + " · " + (source.status || "unknown")));
        card.appendChild(node("p", "", "Complete: " + (source.complete === true ? "yes" : "no") +
          " · Matching: " + (source.matching_record_count || 0) +
          " · Returned: " + (source.returned_record_count || 0) +
          " · Truncated: " + (source.truncated ? "yes" : "no")));
        if (source.error) card.appendChild(node("p", "", source.error));
        sourceCards.push(card);
      }
      if (sourceCards.length) {
        investigationResult.appendChild(node("div", "subsection-title", "Receiver source coverage"));
        const sourceGrid = node("div", "investigation-grid");
        sourceCards.forEach((card) => sourceGrid.appendChild(card));
        investigationResult.appendChild(sourceGrid);
      }

      const limitations = Array.isArray(report.limitations) ? report.limitations : [];
      const nextSteps = report.actions && Array.isArray(report.actions.recommended_next_steps)
        ? report.actions.recommended_next_steps : [];
      if (limitations.length || nextSteps.length) {
        const notesGrid = node("div", "investigation-grid");
        const limitationCard = node("section", "evidence-card");
        limitationCard.appendChild(node("h4", "", "Limitations and proof boundaries"));
        const limitationList = node("ul");
        for (const item of limitations.slice(0, 20)) limitationList.appendChild(node("li", "", item));
        limitationCard.appendChild(limitationList);
        notesGrid.appendChild(limitationCard);
        const nextCard = node("section", "evidence-card");
        nextCard.appendChild(node("h4", "", "Recommended next steps"));
        const nextList = node("ul");
        for (const item of nextSteps.slice(0, 10)) nextList.appendChild(node("li", "", item));
        nextCard.appendChild(nextList);
        nextCard.appendChild(node("p", "", "Guarded replay: " + ((report.replay || {}).status || "not evaluated") + ". This screen never executes replay."));
        notesGrid.appendChild(nextCard);
        investigationResult.appendChild(notesGrid);
      }

      const sourceSelection = data.source_selection || {};
      const providerSelection = data.provider_selection || {};
      const selectionGrid = node("div", "investigation-grid");
      const sourceSelectionCard = node("section", "evidence-card");
      sourceSelectionCard.appendChild(node("h4", "", "Receiver source selection · " + (sourceSelection.status || sourceSelection.mode || "unknown")));
      const selectedNames = Array.isArray(sourceSelection.selected) ? sourceSelection.selected : [];
      sourceSelectionCard.appendChild(node("p", "", selectedNames.length
        ? "Selected: " + selectedNames.join(", ")
        : "No receiver evidence sources were selected."));
      const skippedSources = Array.isArray(sourceSelection.skipped) ? sourceSelection.skipped : [];
      if (skippedSources.length) {
        const skippedList = node("ul");
        for (const skipped of skippedSources.slice(0, 10)) {
          skippedList.appendChild(node("li", "", (skipped.source || "Source") + ": " + (skipped.reason || "Not selected")));
        }
        sourceSelectionCard.appendChild(skippedList);
      }
      selectionGrid.appendChild(sourceSelectionCard);
      const providerSelectionCard = node("section", "evidence-card");
      providerSelectionCard.appendChild(node("h4", "", "Provider source selection · " + (providerSelection.status || providerSelection.mode || "unknown")));
      providerSelectionCard.appendChild(node("p", "", "Selected: " + (providerSelection.selected || "none") +
        (Array.isArray(providerSelection.candidates) && providerSelection.candidates.length
          ? " · Candidates: " + providerSelection.candidates.join(", ")
          : "")));
      if (providerSelection.reason) providerSelectionCard.appendChild(node("p", "", providerSelection.reason));
      selectionGrid.appendChild(providerSelectionCard);
      investigationResult.appendChild(node("div", "subsection-title", "Source selection and coverage"));
      investigationResult.appendChild(selectionGrid);

      const timeline = Array.isArray(data.timeline) ? data.timeline : [];
      investigationResult.appendChild(node("div", "subsection-title", "Unified timeline · " + timeline.length + " event(s)"));
      if (!timeline.length) {
        investigationResult.appendChild(node("div", "empty", "No records matched the selected event and time window. The local run remains available above."));
      } else {
        const dated = [];
        const undated = [];
        timeline.forEach((item, index) => {
          const parsed = item && item.timestamp ? Date.parse(item.timestamp) : NaN;
          const record = {item, index, time: Number.isFinite(parsed) ? parsed : null};
          (record.time === null ? undated : dated).push(record);
        });
        dated.sort((a, b) => a.time - b.time || a.index - b.index);
        const visibleDated = dated.slice(0, 100);
        const visibleUndated = undated.slice(0, Math.max(0, 100 - visibleDated.length));
        const timelineList = node("ol", "timeline-list");
        timelineList.setAttribute("aria-label", "Chronological evidence timeline");
        const renderTimelineEntry = ({item, time}) => {
          const entry = node("li", "timeline-entry");
          const timeLabel = time === null
            ? "Timestamp unavailable"
            : new Date(time).toLocaleString(undefined, {dateStyle: "medium", timeStyle: "medium"});
          entry.appendChild(node("div", "timeline-time", timeLabel));
          const detail = node("div", "timeline-content");
          const kind = String(item.kind || "Evidence record").replaceAll("_", " ");
          const title = [kind, item.source].filter(Boolean).join(" · ");
          detail.appendChild(node("div", "timeline-title", title));
          const identity = [
            item.provider || "",
            item.event_type || "",
            item.event_id ? ("event " + item.event_id) : "",
            item.provider_delivery_id ? ("delivery " + item.provider_delivery_id) : "",
            item.request_id ? ("request " + item.request_id) : "",
            item.status_code != null ? ("HTTP " + item.status_code) : "",
            item.outcome || "",
            item.error_code || "",
            item.passed === true ? "PASS" : item.passed === false ? "FAIL" : "",
          ].filter(Boolean).join(" · ");
          detail.appendChild(node("div", "timeline-meta", identity || "Observation recorded; no additional identity fields."));
          if (item.diagnosis && item.diagnosis.next_step) {
            detail.appendChild(node("div", "timeline-next-step", "Next: " + item.diagnosis.next_step));
          }
          if (item.timestamp_basis) detail.appendChild(node("div", "timeline-meta", "Time source: " + item.timestamp_basis));
          entry.appendChild(detail);
          return entry;
        };
        visibleDated.forEach((record) => timelineList.appendChild(renderTimelineEntry(record)));
        if (visibleUndated.length) {
          const divider = node("li", "timeline-undated-label", "Additional evidence · timestamp unavailable");
          divider.setAttribute("aria-label", "Evidence without timestamps");
          timelineList.appendChild(divider);
          visibleUndated.forEach((record) => timelineList.appendChild(renderTimelineEntry(record)));
        }
        investigationResult.appendChild(timelineList);
        if (timeline.length > 100 || data.timeline_truncated) {
          investigationResult.appendChild(node("div", "help", "Showing the first 100 timeline entries. The source report remains bounded to 400 entries."));
        }
      }

      if (data.timeline_truncated) {
        investigationResult.appendChild(node("div", "help", "The combined timeline was truncated at the server safety limit."));
      }
      translatePage(investigationResult);
    }

    function setInvestigationWindowAround(timestamp, durationMs) {
      const parsed = new Date(timestamp || "");
      const center = Number.isFinite(parsed.getTime()) ? parsed : new Date();
      const duration = Math.max(0, Number(durationMs || 0));
      const padding = Math.min(15 * 60 * 1000, Math.max(2 * 60 * 1000, duration));
      const start = new Date(center.getTime() - padding);
      const end = new Date(center.getTime() + duration + padding);
      const localValue = (date) => {
        const shifted = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
        return shifted.toISOString().slice(0, 16);
      };
      $("investigation-start").value = localValue(start);
      $("investigation-end").value = localValue(end);
    }

    function prefillInvestigationFromRun(run, preferredEventId) {
      if (!run) return;
      $("investigation-run-id").value = run.run_id || "";
      const deliveries = Array.isArray(run.deliveries) ? run.deliveries : [];
      const preferred = deliveries.find((item) => item.event_id === preferredEventId);
      const selected = preferred || deliveries.find((item) => !item.passed && item.event_id) ||
        deliveries.find((item) => item.event_id);
      const datalist = $("investigation-event-options");
      datalist.replaceChildren();
      const seen = new Set();
      for (const delivery of deliveries) {
        if (!delivery.event_id || seen.has(delivery.event_id)) continue;
        seen.add(delivery.event_id);
        const option = node("option");
        option.value = delivery.event_id;
        option.label = (delivery.event_type || "event") + (delivery.passed ? " · PASS" : " · FAIL");
        datalist.appendChild(option);
      }
      if (selected) $("investigation-event-id").value = selected.event_id;
      const scenario = scenarioItems.find((item) => item.valid &&
        typeof run.scenario_fingerprint === "string" && item.fingerprint === run.scenario_fingerprint);
      if (scenario) $("investigation-scenario").value = scenario.file;
      else if (run.scenario) {
        const byName = scenarioItems.find((item) => item.valid && item.name === run.scenario);
        if (byName) $("investigation-scenario").value = byName.file;
      }
      setInvestigationWindowAround(run.started_at, run.duration_ms);
      investigationStatus(
        selected
          ? "Run details loaded. Review the suggested event and evidence window before building the report."
          : "Run loaded, but it contains no event ID. Enter the receiver event ID manually.",
        selected ? "info" : "warning"
      );
    }

    let investigationPrefillRequest = 0;
    $("investigation-run-id").addEventListener("change", async () => {
      const runId = $("investigation-run-id").value;
      if (!runId) return;
      const request = ++investigationPrefillRequest;
      try {
        const data = await api("/api/runs/" + encodeURIComponent(runId));
        if (request !== investigationPrefillRequest || $("investigation-run-id").value !== runId) return;
        prefillInvestigationFromRun(data.run);
      } catch (error) {
        investigationStatus("Could not load run details: " + error.message, "error");
      }
    });

    function setDefaultInvestigationWindow() {
      const end = new Date();
      const start = new Date(end.getTime() - 24 * 60 * 60 * 1000);
      const localValue = (date) => {
        const shifted = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
        return shifted.toISOString().slice(0, 16);
      };
      $("investigation-start").value = localValue(start);
      $("investigation-end").value = localValue(end);
    }

    $("investigation-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const eventId = $("investigation-event-id").value.trim();
      const runId = $("investigation-run-id").value;
      const scenario = $("investigation-scenario").value;
      if (!eventId || !runId || !scenario) {
        investigationStatus("Select an event ID, local run, and matching YAML scenario.", "error");
        return;
      }
      const selectedSources = selectedInvestigationSources();
      if (!selectedSources.length || (selectedSources.includes("auto") && selectedSources.length > 1)) {
        investigationStatus("Choose one or more receiver sources. Auto-select must be used by itself.", "error");
        return;
      }
      const startValue = $("investigation-start").value;
      const endValue = $("investigation-end").value;
      if (!startValue || !endValue || new Date(startValue) >= new Date(endValue)) {
        investigationStatus("The evidence window must have a valid start before its end.", "error");
        return;
      }
      const toIso = (value) => new Date(value).toISOString();
      const body = {
        event_id: eventId,
        run_id: runId,
        scenario,
        start: toIso(startValue),
        end: toIso(endValue),
        sources: selectedSources,
        provider_source: $("investigation-provider").value,
        evidence_path: $("investigation-evidence-path").value.trim() || null,
        otel_evidence_path: $("investigation-otel-path").value.trim() || null,
        request_id: $("investigation-request-id").value.trim() || null,
        provider_delivery_id: $("investigation-provider-delivery-id").value.trim() || null,
        github_owner: $("investigation-github-owner").value.trim() || null,
        github_repo: $("investigation-github-repo").value.trim() || null,
        github_hook_id: $("investigation-github-hook").value.trim() || null,
        github_delivery_id: $("investigation-github-delivery").value.trim() || null,
        shopify_store: $("investigation-shopify-store").value.trim() || null,
        shopify_since: $("investigation-shopify-since").value.trim() || "24h",
        shopify_until: $("investigation-shopify-until").value.trim() || null,
        shopify_status: $("investigation-shopify-status").value
      };
      const submit = $("investigation-submit");
      submit.disabled = true;
      investigationStatus("Querying selected read-only evidence sources and correlating the local run…", "info");
      investigationResult.hidden = true;
      try {
        const response = await api("/api/investigations", {
          method: "POST",
          headers: {"Content-Type": "application/json", "X-HookStorm-Request": "1"},
          body: JSON.stringify(body)
        });
        renderInvestigation(response.investigation);
        await loadInvestigationHistory();
        investigationStatus("Investigation saved locally. Review the proof boundaries before treating an explanation as confirmed.", "success");
      } catch (error) {
        investigationStatus(error.message, "error");
      } finally {
        submit.disabled = false;
      }
    });

    async function refreshAll() {
      try {
        const results = await Promise.all([api("/api/health"), api("/api/scenarios"), api("/api/runs")]);
        $("version").textContent = results[0].version;
        renderScenarios(results[1].scenarios);
        renderHistory(results[2].runs);
        updateSetupChecklist();
        await loadInvestigationHistory();
      } catch (error) {
        showStatus(error.message, "error");
      }
    }

    runButton.addEventListener("click", async () => {
      if (!scenarioSelect.value || !targetInput.value.trim()) return;
      runButton.disabled = true;
      lastSetupRunSuccess = null;
      updateSetupChecklist();
      const progress = $("run-progress");
      progress.hidden = false;
      progress.dataset.state = "running";
      navigateToPage("runs");
      document.title = (activeLanguage === "ru" ? "Выполняется тест · " : "Running test · ") + "HookStorm";
      showToast("Run in progress. This may take a little while.", "info");
      try {
        const data = await api("/api/runs", {
          method: "POST",
          headers: {"Content-Type": "application/json", "X-HookStorm-Request": "1"},
          body: JSON.stringify({scenario: scenarioSelect.value, target: targetInput.value.trim()})
        });
        await loadRuns();
        renderRun(data.run);
        lastSetupRunSuccess = !!data.run.summary.success;
        updateSetupChecklist();
        const completedMessage = data.run.summary.success
          ? "Run completed successfully."
          : "Run completed with failed assertions. Inspect the result below.";
        showStatus(completedMessage, data.run.summary.success ? "success" : "error");
        showToast(completedMessage, data.run.summary.success ? "success" : "error");
      } catch (error) {
        lastSetupRunSuccess = false;
        updateSetupChecklist();
        showStatus(error.message, "error");
        showToast(error.message, "error");
      } finally {
        progress.hidden = true;
        progress.dataset.state = "";
        document.title = activeLanguage === "ru" ? "HookStorm · Локальная консоль" : "HookStorm · Local Console";
        updateRunButton();
      }
    });

    let lastSetupPreflight = null;
    let lastSetupRunSuccess = null;
    let lastReceiverReachable = null;

    function setReceiverStatus(state, label) {
      const status = $("receiver-sidebar-status");
      if (status) status.dataset.state = state || "unknown";
      setLocalizedText($("receiver-sidebar-label"), label);
      setLocalizedText($("setup-receiver-state"), label);
    }

    function invalidateSetupForTargetChange() {
      lastSetupPreflight = null;
      lastSetupRunSuccess = null;
      lastReceiverReachable = null;
      renderSetupPreflight(null);
      setReceiverStatus("unknown", "Receiver not checked");
      updateSetupChecklist();
    }

    function updateSetupChecklist() {
      const selected = scenarioItems.find(item => item.file === scenarioSelect.value && item.valid);
      const network = lastSetupPreflight && Array.isArray(lastSetupPreflight.checks)
        ? lastSetupPreflight.checks.find(check => check.label === "Network")
        : null;
      const receiverReady = lastReceiverReachable === true || (!!network && ["PASS", "WARN"].includes(network.status));
      const scenarioStep = $("setup-step-scenario");
      const receiverStep = $("setup-step-receiver");
      const runStep = $("setup-step-run");
      if (scenarioStep) scenarioStep.dataset.state = selected ? "complete" : "pending";
      if (receiverStep) receiverStep.dataset.state = receiverReady ? "complete" : "pending";
      if (runStep) runStep.dataset.state = lastSetupRunSuccess === true ? "complete" : (lastSetupRunSuccess === false ? "failed" : "pending");
      setLocalizedText($("setup-scenario-state"), selected ? "Selected: " + selected.name : "No scenario selected yet");
      if (lastSetupRunSuccess === true) setLocalizedText($("setup-run-state"), "First test completed successfully");
      else if (lastSetupRunSuccess === false) setLocalizedText($("setup-run-state"), "First test failed");
      else setLocalizedText($("setup-run-state"), "No successful run yet");
      const completed = [!!selected, receiverReady, lastSetupRunSuccess === true].filter(Boolean).length;
      $("setup-progress").textContent = completed + "/3";
      const summary = $("setup-preflight-state");
      if (lastSetupPreflight && Array.isArray(lastSetupPreflight.checks)) {
        const ready = !!lastSetupPreflight.ready;
        summary.dataset.state = ready ? "ready" : "attention";
        setLocalizedText(summary, ready ? "Setup checks passed" : "Setup needs attention");
      } else {
        summary.dataset.state = "";
        setLocalizedText(summary, "Setup checks have not been run yet.");
      }
    }

    function renderSetupPreflight(result) {
      const container = $("setup-preflight-results");
      container.replaceChildren();
      if (!result || !Array.isArray(result.checks)) {
        container.hidden = true;
        return;
      }
      for (const check of result.checks) {
        const row = node("div", "preflight-row");
        row.dataset.state = String(check.status || "info").toLowerCase();
        const heading = node("strong", "", (check.label || "Check") + " · " + (check.status || "INFO"));
        const message = node("span", "", check.message || "");
        row.append(heading, message);
        for (const detail of Array.isArray(check.details) ? check.details : []) {
          row.append(node("span", "", detail));
        }
        container.append(row);
      }
      container.hidden = false;
    }

    async function checkLocalReceiver(includeScenario) {
      const target = targetInput.value.trim();
      const scenario = scenarioSelect.value;
      const button = includeScenario ? $("setup-preflight") : $("check-receiver");
      if (!target) {
        lastReceiverReachable = false;
        showStatus("Enter the local receiver URL first.", "error");
        setReceiverStatus("offline", "Receiver is unavailable");
        updateSetupChecklist();
        return;
      }
      if (includeScenario && !scenario) {
        showStatus("Choose a scenario first", "info");
        navigateToPage("tests");
        scenarioSelect.focus();
        return;
      }
      button.disabled = true;
      lastReceiverReachable = null;
      setReceiverStatus("checking", "Not checked yet");
      updateSetupChecklist();
      showStatus("Checking the local receiver and scenario configuration…", "info");
      try {
        const body = {target};
        if (includeScenario && scenario) body.scenario = scenario;
        const result = await api("/api/preflight", {
          method: "POST",
          headers: {"Content-Type": "application/json", "X-HookStorm-Request": "1"},
          body: JSON.stringify(body)
        });
        lastSetupPreflight = Array.isArray(result.checks) ? result : null;
        lastReceiverReachable = !!result.reachable;
        const reachable = lastReceiverReachable;
        setReceiverStatus(reachable ? "online" : "offline", reachable ? "Receiver is reachable" : "Receiver is unavailable");
        renderSetupPreflight(result);
        if (lastSetupPreflight) {
          showStatus(result.ready ? "Setup checks passed" : "Setup needs attention", result.ready ? "success" : "error");
        } else {
          showStatus(reachable ? "Receiver is reachable" : "Receiver is unavailable", reachable ? "success" : "error");
        }
        updateSetupChecklist();
      } catch (error) {
        lastSetupPreflight = null;
        lastReceiverReachable = null;
        renderSetupPreflight(null);
        setReceiverStatus("unknown", "Receiver not checked");
        updateSetupChecklist();
        showStatus(error.message, "error");
      } finally {
        button.disabled = false;
      }
    }

    $("check-receiver").addEventListener("click", () => checkLocalReceiver(false));
    $("setup-preflight").addEventListener("click", () => checkLocalReceiver(true));
    $("setup-choose-scenario").addEventListener("click", () => {
      navigateToPage("tests");
      scenarioSelect.focus();
    });
    $("setup-run-first").addEventListener("click", () => {
      if (!scenarioSelect.value) {
        showToast("Choose a scenario first", "info");
        navigateToPage("tests");
        scenarioSelect.focus();
        return;
      }
      if (!targetInput.value.trim()) {
        showToast("Enter the local receiver URL first.", "error");
        navigateToPage("tests");
        targetInput.focus();
        return;
      }
      navigateToPage("tests");
      runButton.click();
    });
    scenarioSelect.addEventListener("change", () => {
      lastSetupPreflight = null;
      lastSetupRunSuccess = null;
      renderSetupPreflight(null);
      setReceiverStatus(lastReceiverReachable === true ? "online" : "unknown", lastReceiverReachable === true ? "Receiver is reachable" : "Receiver not checked");
      updateSetupChecklist();
      renderScenarioLibrary();
    });
    targetInput.addEventListener("change", () => {
      lastSetupPreflight = null;
      lastSetupRunSuccess = null;
      lastReceiverReachable = null;
      renderSetupPreflight(null);
      setReceiverStatus("unknown", "Receiver not checked");
      updateSetupChecklist();
    });

    let nextScenarioEventNumber = 2;

    function updateEventRemoveButtons() {
      const cards = Array.from($("scenario-builder-events").querySelectorAll("[data-event-card]"));
      for (const card of cards) card.querySelector(".remove-event").disabled = cards.length <= 1;
    }

    function addScenarioEventCard(initial) {
      const data = initial || {};
      const container = $("scenario-builder-events");
      const card = node("section", "builder-event");
      card.dataset.eventCard = "1";
      const grid = node("div", "form-grid");
      const addInput = (labelText, field, value, type) => {
        const wrap = node("div");
        const label = node("label", "", labelText);
        const input = node("input");
        input.type = type || "text";
        input.maxLength = 256;
        input.required = true;
        input.dataset.field = field;
        input.value = value || "";
        wrap.append(label, input);
        grid.appendChild(wrap);
      };
      addInput("Event type", "event-type", data.id || "order.updated");
      addInput("Event ID", "event-id", data.event_id || ("evt_order_updated_" + nextScenarioEventNumber++));
      addInput("Expected HTTP status codes", "expect-status", (data.expect_status || [200]).join(", "));
      card.appendChild(grid);
      const payloadLabel = node("label", "", "JSON payload");
      const payload = node("textarea");
      payload.rows = 5;
      payload.spellcheck = false;
      payload.required = true;
      payload.dataset.field = "payload";
      payload.value = JSON.stringify(data.payload || {order_id:"order_demo_002",status:"updated"}, null, 2);
      card.append(payloadLabel, payload);
      const expectedLabel = node("label", "", "Expected JSON fields (optional)");
      const expected = node("textarea");
      expected.rows = 3;
      expected.spellcheck = false;
      expected.dataset.field = "expect-json";
      expected.placeholder = '{"accepted":true}';
      expected.value = data.expect_json ? JSON.stringify(data.expect_json, null, 2) : "";
      card.append(expectedLabel, expected);
      const actions = node("div", "event-actions");
      actions.appendChild(node("span", "field-help", "Event IDs must be unique."));
      const remove = node("button", "secondary", "Remove event");
      remove.type = "button";
      remove.className = "secondary remove-event";
      remove.addEventListener("click", () => {
        card.remove();
        updateEventRemoveButtons();
      });
      actions.appendChild(remove);
      card.appendChild(actions);
      container.appendChild(card);
      updateEventRemoveButtons();
    }

    function parseJsonValue(value, label) {
      try { return JSON.parse(value); }
      catch (_error) { throw new Error(label + " must be valid JSON."); }
    }

    function parseJsonObject(value, label, optional) {
      if (optional && !value.trim()) return undefined;
      const parsed = parseJsonValue(value, label);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error(label + " must be a JSON object.");
      }
      return parsed;
    }

    function collectScenarioEvents() {
      const cards = Array.from($("scenario-builder-events").querySelectorAll("[data-event-card]"));
      if (cards.length > 20) throw new Error("The visual builder supports up to 20 events. Use YAML for larger scenarios.");
      return cards.map((card, index) => {
        const field = (name) => card.querySelector('[data-field="' + name + '"]').value.trim();
        const statuses = field("expect-status").split(",").map((value) => Number(value.trim()));
        if (!statuses.length || statuses.some((value) => !Number.isInteger(value) || value < 100 || value > 599)) {
          throw new Error("Event " + (index + 1) + ": expected statuses must be HTTP codes from 100 to 599.");
        }
        const result = {
          id: field("event-type"),
          event_id: field("event-id"),
          payload: parseJsonValue(field("payload"), "Event " + (index + 1) + " payload"),
          expect_status: statuses
        };
        const expected = parseJsonObject(field("expect-json"), "Event " + (index + 1) + " expected JSON", true);
        if (expected) result.expect_json = expected;
        return result;
      });
    }

    $("scenario-add-event").addEventListener("click", () => {
      const count = $("scenario-builder-events").querySelectorAll("[data-event-card]").length;
      if (count >= 20) {
        scenarioCreateStatus("The visual builder supports up to 20 events. Use YAML for larger scenarios.", "error");
        return;
      }
      addScenarioEventCard();
    });
    $("scenario-create-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const submit = $("scenario-create-submit");
      submit.disabled = true;
      scenarioCreateStatus("Validating events and delivery behavior…", "info");
      try {
        const body = {
          name: $("scenario-builder-name").value.trim(),
          events: collectScenarioEvents(),
          delivery: {
            order: $("scenario-builder-order").value,
            duplicate_count: Number($("scenario-builder-duplicates").value),
            delay_ms: timeValueMs("scenario-builder-delay"),
            timeout_ms: timeValueMs("scenario-builder-timeout"),
            concurrency: Number($("scenario-builder-concurrency").value)
          },
          max_attempts: Number($("scenario-builder-attempts").value),
          backoff_ms: timeValueMs("scenario-builder-backoff")
        };
        body.delivery.signature_provider = $("scenario-builder-signature-provider").value;
        body.delivery.signature = $("scenario-builder-signature-mode").value;
        body.delivery.signature_timestamp_offset_seconds = Number($("scenario-builder-signature-offset").value);
        if ($("scenario-builder-verify-enabled").checked) {
          const verifyStatus = $("scenario-builder-verify-status").value.split(",").map((value) => Number(value.trim()));
          if (!verifyStatus.length || verifyStatus.some((value) => !Number.isInteger(value) || value < 100 || value > 599)) {
            throw new Error("Verification statuses must be HTTP codes from 100 to 599.");
          }
          const verify = {
            url: $("scenario-builder-verify-url").value.trim(),
            expect_status: verifyStatus,
            expect_json: parseJsonObject($("scenario-builder-verify-json").value, "Expected receiver state", false),
            timeout_ms: timeValueMs("scenario-builder-verify-timeout")
          };
          const authType = $("scenario-builder-verify-auth").value;
          const envName = $("scenario-builder-verify-env").value.trim();
          if (authType !== "none") {
            if (!envName) throw new Error("Enter the environment variable name for verification credentials.");
            verify.auth = authType === "bearer"
              ? {type: "bearer", token_env: envName}
              : {type: "api_key", key_env: envName, header: $("scenario-builder-verify-header").value.trim() || "X-API-Key"};
          }
          body.verify = verify;
        }
        const created = await api("/api/scenarios", {
          method: "POST",
          headers: {"Content-Type": "application/json", "X-HookStorm-Request": "1"},
          body: JSON.stringify(body)
        });
        scenarioCreateStatus("Saved " + created.scenario.events + " event(s) to " + created.scenario.file + ". The scenario is ready to run against your local receiver.", "success");
        await refreshAll();
        selectScenarioFile(created.scenario.file);
      } catch (error) {
        scenarioCreateStatus(error.message, "error");
      } finally {
        submit.disabled = false;
      }
    });

    $("refresh").addEventListener("click", refreshAll);
    $("runs-search").addEventListener("input", renderFilteredHistory);
    for (const id of ["runs-status", "runs-period", "runs-sort"]) {
      $(id).addEventListener("change", renderFilteredHistory);
    }
    $("runs-clear-filters").addEventListener("click", () => {
      $("runs-search").value = "";
      $("runs-status").value = "all";
      $("runs-period").value = "all";
      $("runs-sort").value = "newest";
      renderFilteredHistory();
    });
    scenarioSelect.addEventListener("change", updateRunButton);
    targetInput.addEventListener("input", updateRunButton);
    $("language-toggle").addEventListener("click", () => applyLanguage(activeLanguage === "en" ? "ru" : "en"));

    document.querySelectorAll("[data-nav-page]").forEach(button=>button.addEventListener("click",()=>navigateToPage(button.dataset.navPage)));
    window.addEventListener("hashchange",()=>applyActivePage(window.location.hash.slice(1)));
    $("command-open").addEventListener("click",()=>openCommandPalette(""));
    $("command-search").addEventListener("input",event=>renderCommandResults(event.target.value));
    $("show-shortcuts").addEventListener("click",showShortcutDialog);
    document.querySelectorAll("[data-close-dialog]").forEach(button=>button.addEventListener("click",()=>$(button.dataset.closeDialog).close()));
    for(const id of ["command-palette","shortcuts-dialog"])$(id).addEventListener("click",event=>{if(event.target===$(id))$(id).close();});
    document.addEventListener("click",event=>{const button=event.target.closest("[data-copy-value]");if(button){event.preventDefault();copyText(button.dataset.copyValue);}});
    document.addEventListener("keydown",event=>{
      const modifier=event.ctrlKey||event.metaKey;
      if(modifier&&event.key.toLowerCase()==="k"){event.preventDefault();openCommandPalette("");return;}
      if(modifier&&event.key==="Enter"&&!isTypingTarget(event.target)){event.preventDefault();navigateToPage("tests");if(!scenarioSelect.value||!targetInput.value.trim()){showToast("Choose a test in the Tests section first.","info");if(!scenarioSelect.value)scenarioSelect.focus();else targetInput.focus();return;}runButton.click();return;}
      if(isTypingTarget(event.target)||modifier||event.altKey)return;
      if(event.key.toLowerCase()==="n"){event.preventDefault();navigateToPage("tests");$("scenario-builder").open=true;$("scenario-builder-name").focus();}
      else if(event.key==="/"){event.preventDefault();openCommandPalette("");}
      else if(event.key==="?"){event.preventDefault();showShortcutDialog();}
    });
    $("settings-save").addEventListener("click",saveSettings);
    $("settings-reset").addEventListener("click",resetSettings);
    $("setting-theme").addEventListener("change",event=>applyTheme(event.target.value,false));
    $("setting-time-unit").addEventListener("change",event=>{convertTimeInputs(event.target.value);showToast("Time display updated. YAML values remain in milliseconds.","info");});
    $("setting-target").addEventListener("change",()=>{if($("setting-target").value.trim()){targetInput.value=$("setting-target").value.trim();updateRunButton();}});

    initializeSettings();
    applyLanguage(activeLanguage);
    applyActivePage(window.location.hash.slice(1)||"start");
    setDefaultInvestigationWindow();
    configureInvestigationSourceChecks();
    renderCommandResults("");
    refreshAll();
  </script>
</body>
</html>
"""





def _investigation_view(result: dict[str, Any]) -> dict[str, Any]:
    """Return only the bounded, privacy-safe investigation presentation model."""
    provider = result.get("provider_evidence")
    provider_view = None
    if isinstance(provider, dict):
        provider_view = {
            key: provider.get(key)
            for key in (
                "provider",
                "source",
                "status",
                "complete",
                "count",
                "searched_count",
                "delivery_attempt_history_available",
                "identity_match",
                "limitations",
                "error",
                "query",
                "correlation",
            )
            if key in provider
        }

    receiver = result.get("receiver_evidence")
    receiver_view = None
    if isinstance(receiver, dict):
        integrity = receiver.get("evidence_integrity")
        receiver_view = {
            "root_cause": receiver.get("root_cause"),
            "evidence_integrity": integrity if isinstance(integrity, dict) else {},
            "source_reports": receiver.get("source_reports", []),
            "source_evidence": receiver.get("source_evidence", []),
            "matching_record_count": receiver.get("matching_record_count", 0),
        }

    history = result.get("local_history")
    history_view = None
    if isinstance(history, dict):
        safe_runs = []
        for item in history.get("runs", []):
            if not isinstance(item, dict):
                continue
            correlation = item.get("local_correlation")
            safe_correlation = None
            if isinstance(correlation, dict):
                local_event = correlation.get("local_event")
                safe_correlation = {
                    "status": correlation.get("status"),
                    "scenario_matches_recorded_fingerprint": correlation.get(
                        "scenario_matches_recorded_fingerprint"
                    ),
                    "scenario_event_found": correlation.get("scenario_event_found"),
                    "local_delivery_found": correlation.get("local_delivery_found"),
                    "local_event": (
                        {
                            "event_type": local_event.get("event_type"),
                            "passed": local_event.get("passed"),
                            "attempt_count": local_event.get("attempt_count"),
                        }
                        if isinstance(local_event, dict)
                        else None
                    ),
                }
            safe_runs.append(
                {
                    "run_id": item.get("run_id"),
                    "kind": item.get("kind"),
                    "scenario": item.get("scenario"),
                    "started_at": item.get("started_at"),
                    "local_correlation": safe_correlation,
                }
            )
        history_view = {
            "lookback_runs": history.get("lookback_runs"),
            "searched_runs": history.get("searched_runs"),
            "matching_runs": history.get("matching_runs"),
            "lookback_may_be_incomplete": history.get("lookback_may_be_incomplete"),
            "runs": safe_runs[:100],
        }

    timeline_keys = (
        "timestamp",
        "timestamp_basis",
        "kind",
        "source",
        "provider",
        "run_id",
        "correlation_run_id",
        "event_id",
        "event_type",
        "duplicate_index",
        "passed",
        "attempt_count",
        "provider_delivery_id",
        "provider_record_id",
        "request_id",
        "trace_id",
        "span_id",
        "component",
        "severity",
        "outcome",
        "error_code",
        "status",
        "status_code",
        "duration_ms",
        "attempt",
        "redelivery",
        "pending_webhooks",
        "livemode",
        "within_receiver_query_window",
        "correlation_status",
        "diagnosis",
    )
    timeline = [
        {key: item[key] for key in timeline_keys if key in item}
        for item in result.get("timeline", [])
        if isinstance(item, dict)
    ]

    return {
        "event_id": result.get("event_id"),
        "investigation_report": result.get("investigation_report"),
        "receiver_evidence": receiver_view,
        "provider_evidence": provider_view,
        "local_history": history_view,
        "source_selection": result.get("source_selection"),
        "provider_selection": result.get("provider_selection"),
        "evidence_consistency": result.get("evidence_consistency"),
        "root_cause_explanation": result.get("root_cause_explanation"),
        "replay_recommendation": result.get("replay_recommendation"),
        "proof_boundaries": result.get("proof_boundaries"),
        "timeline": timeline[:400],
        "timeline_truncated": result.get("timeline_truncated") is True,
        "read_only": result.get("read_only") is True,
    }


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
                                "description": scenario.get("description", ""),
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
            scenario_prefix = "/api/scenarios/"
            if path.startswith(scenario_prefix):
                selected = unquote(path[len(scenario_prefix):])
                try:
                    scenario_path = self._scenario_path(selected)
                    with scenario_path.open("rb") as stream:
                        serialized = stream.read(_MAX_SCENARIO_EDITOR_BYTES + 1)
                    if len(serialized) > _MAX_SCENARIO_EDITOR_BYTES:
                        self._json(413, {
                            "error": "This scenario is too large to edit in the browser. Edit the YAML file locally instead."
                        })
                        return
                    source = serialized.decode("utf-8")
                except UnicodeDecodeError:
                    self._json(400, {"error": "Scenario file is not valid UTF-8."})
                    return
                except (OSError, ValueError) as exc:
                    self._json(400, {"error": str(exc)[:400]})
                    return
                document = {
                    "scenario": {
                        "file": scenario_path.name,
                        "name": scenario_path.name,
                        "description": "",
                        "events": 0,
                        "valid": False,
                    },
                    "yaml": source,
                    "sha256": hashlib.sha256(serialized).hexdigest(),
                }
                try:
                    scenario = load_scenario(scenario_path)
                except ValueError as exc:
                    document["validation_error"] = str(exc)[:400]
                else:
                    document["scenario"].update({
                        "name": scenario["name"],
                        "description": scenario.get("description", ""),
                        "events": len(scenario["events"]),
                        "fingerprint": scenario_fingerprint(scenario),
                        "valid": True,
                    })
                self._json(200, document)
                return
            if path == "/api/runs":
                try:
                    self._json(200, {"runs": list_runs(self.server.history_db, limit=30)})
                except HistoryError as exc:
                    self._json(500, {"error": str(exc)[:400]})
                return
            if path == "/api/investigations":
                try:
                    self._json(200, {"investigations": list_investigations(self.server.history_db)})
                except HistoryError as exc:
                    self._json(500, {"error": str(exc)[:400]})
                return
            if path == "/api/recurring-findings":
                try:
                    self._json(200, recurring_investigation_findings(self.server.history_db))
                except HistoryError as exc:
                    self._json(500, {"error": str(exc)[:400]})
                return
            investigation_prefix = "/api/investigations/"
            if path.startswith(investigation_prefix):
                investigation_id = unquote(path[len(investigation_prefix):])
                try:
                    self._json(200, get_investigation(investigation_id, self.server.history_db))
                except HistoryError:
                    self._json(404, {"error": "Investigation not found in local history."})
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
                    except HistoryError:
                        self._json(404, {"error": "Run not found in local history."})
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
                except HistoryError:
                    self._json(404, {"error": "Run not found in local history."})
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
            except (OSError, ValueError, HistoryError) as exc:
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
            except (HistoryError, ValueError, OSError) as exc:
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
                "/api/runs", "/api/scenarios", "/api/scenarios/duplicate",
                "/api/scenarios/update", "/api/investigations",
                "/api/investigations/compare", "/api/preflight",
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
            request_limit = (
                _MAX_EDITOR_REQUEST_BYTES
                if request_path == "/api/scenarios/update"
                else _MAX_REQUEST_BYTES
            )
            if length <= 0 or length > request_limit:
                limit_label = "6 MiB" if request_path == "/api/scenarios/update" else "16 KiB"
                self._json(413, {
                    "error": f"Request body must be between 1 byte and {limit_label}."
                })
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._json(400, {"error": "Request body must be valid UTF-8 JSON."})
                return
            if not isinstance(payload, dict):
                self._json(400, {"error": "Request body must be a JSON object."})
                return

            if request_path == "/api/scenarios/duplicate":
                source_name = payload.get("scenario")
                name = payload.get("name")
                if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
                    self._json(400, {"error": "Scenario name must contain 1 to 120 characters."})
                    return
                try:
                    source_path = self._scenario_path(source_name)
                    scenario = load_scenario(source_path)
                    scenario["name"] = name.strip()
                    validated = validate_scenario(scenario)
                    serialized = yaml.safe_dump(
                        validated,
                        allow_unicode=True,
                        sort_keys=False,
                        default_flow_style=False,
                    )
                    duplicate_path = scenario_root / _scenario_filename(validated["name"])
                    with duplicate_path.open("x", encoding="utf-8", newline="\n") as stream:
                        stream.write(serialized)
                except FileExistsError:
                    self._json(409, {"error": "A scenario with this name already exists. Choose a different name."})
                    return
                except (OSError, TypeError, ValueError, yaml.YAMLError) as exc:
                    self._json(400, {"error": str(exc)[:400]})
                    return
                saved = load_scenario(duplicate_path)
                self._json(201, {
                    "scenario": {
                        "file": duplicate_path.name,
                        "name": saved["name"],
                        "events": len(saved["events"]),
                        "fingerprint": scenario_fingerprint(saved),
                        "valid": True,
                    }
                })
                return

            if request_path == "/api/scenarios/update":
                source_name = payload.get("scenario")
                expected_sha256 = payload.get("expected_sha256")
                source_text = payload.get("yaml")
                if (
                    not isinstance(expected_sha256, str)
                    or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256)
                ):
                    self._json(400, {"error": "A valid scenario version token is required."})
                    return
                if not isinstance(source_text, str):
                    self._json(400, {"error": "Scenario YAML must be a string."})
                    return
                try:
                    encoded = source_text.encode("utf-8")
                except UnicodeEncodeError:
                    self._json(400, {"error": "Scenario YAML must be valid UTF-8."})
                    return
                if len(encoded) > _MAX_SCENARIO_EDITOR_BYTES:
                    self._json(413, {"error": "Scenario YAML exceeds the 1 MiB browser editor limit."})
                    return
                try:
                    scenario_path = self._scenario_path(source_name)
                    current_bytes = scenario_path.read_bytes()
                    current_hash = hashlib.sha256(current_bytes).hexdigest()
                    if current_hash != expected_sha256:
                        self._json(409, {
                            "error": "This scenario changed on disk since you opened it. Reload it before saving."
                        })
                        return
                    parse_scenario_text(
                        source_text, source_label=scenario_path.name
                    )
                    _write_scenario_atomically(
                        scenario_path,
                        source_text if source_text.endswith("\n") else source_text + "\n",
                    )
                    saved_bytes = scenario_path.read_bytes()
                    saved = load_scenario(scenario_path)
                except (OSError, TypeError, ValueError, yaml.YAMLError) as exc:
                    self._json(400, {"error": str(exc)[:400]})
                    return
                self._json(200, {
                    "scenario": {
                        "file": scenario_path.name,
                        "name": saved["name"],
                        "description": saved.get("description", ""),
                        "events": len(saved["events"]),
                        "fingerprint": scenario_fingerprint(saved),
                        "valid": True,
                    },
                    "sha256": hashlib.sha256(saved_bytes).hexdigest(),
                    "message": "Scenario saved and validated.",
                })
                return

            if request_path == "/api/scenarios":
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
                    scenario_file = scenario_root / _scenario_filename(validated["name"])
                except (TypeError, ValueError, yaml.YAMLError) as exc:
                    self._json(400, {"error": str(exc)[:400]})
                    return
                created_file = False
                try:
                    with scenario_file.open("x", encoding="utf-8", newline="\n") as stream:
                        created_file = True
                        stream.write(serialized)
                except FileExistsError:
                    self._json(409, {"error": "A scenario with this name already exists. Choose a different name."})
                    return
                except OSError:
                    if created_file:
                        scenario_file.unlink(missing_ok=True)
                    self._json(500, {"error": "HookStorm could not write the scenario file in the configured directory."})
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
                try:
                    comparison = compare_investigations(
                        baseline_id, current_id, self.server.history_db
                    )
                    self._json(200, {"comparison": comparison})
                except HistoryError as exc:
                    self._json(400, {"error": str(exc)[:400]})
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

            if not self.server.run_lock.acquire(blocking=False):
                self._json(409, {"error": "Another HookStorm UI run is already in progress."})
                return
            try:
                result = asyncio.run(
                    run_scenario(
                        scenario,
                        target.strip(),
                        allow_remote=False,
                        allow_insecure_http=False,
                        secret=os.getenv("HOOKSTORM_SECRET"),
                    )
                )
                run_id = save_run(result, self.server.history_db)
                stored = get_run(run_id, self.server.history_db)
                self._json(201, {"run": stored})
            except (HistoryError, ValueError, OSError) as exc:
                self._json(400, {"error": str(exc)[:400]})
            except Exception:
                logging.getLogger(__name__).exception("Unexpected local UI run failure")
                self._json(500, {"error": "HookStorm could not complete the run. Check the terminal output."})
            finally:
                self.server.run_lock.release()

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.scenario_root = scenario_root
    server.history_db = history_db
    server.mcp_scenario_root = mcp_scenario_root
    server.evidence_root = resolved_evidence_root
    server.investigation_server = None
    server.investigation_tool = None
    server.investigation_lock = threading.Lock()
    server.investigation_run_lock = threading.Lock()
    server.run_lock = threading.Lock()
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
