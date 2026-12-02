"""Local-only browser interface for HookStorm."""

from __future__ import annotations

import asyncio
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
from hookstorm.config import load_scenario, scenario_fingerprint, validate_scenario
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
_RUN_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
_SCENARIO_SUFFIXES = {".yaml", ".yml"}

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
    .evidence-card { min-width: 0; border: 1px solid #293751; border-radius: 11px; padding: 13px; background: rgba(13,22,40,.58); }
    .evidence-card h4 { margin: 0 0 8px; font-size: 12px; }
    .evidence-card p { margin: 5px 0 0; color: #a7b6cd; font-size: 11px; line-height: 1.55; overflow-wrap: anywhere; }
    .evidence-card ul { margin: 8px 0 0; padding-left: 17px; color: #a7b6cd; font-size: 11px; line-height: 1.65; }
    .timeline-list { display: grid; gap: 7px; margin-top: 10px; }
    .timeline-entry { display: grid; grid-template-columns: minmax(125px,.38fr) minmax(0,1fr); gap: 12px; border: 1px solid #27344b; border-radius: 9px; padding: 10px 11px; background: rgba(8,15,28,.45); }
    .timeline-time { color: #8497b4; font-size: 10px; line-height: 1.55; overflow-wrap: anywhere; }
    .timeline-title { color: #e2eaf7; font-size: 11px; font-weight: 700; overflow-wrap: anywhere; }
    .timeline-meta { color: #90a1bb; font-size: 10px; line-height: 1.55; margin-top: 4px; overflow-wrap: anywhere; }
    .subsection-title { margin: 19px 0 8px; font-size: 12px; font-weight: 800; letter-spacing: .35px; color: #cbd7e8; }
    .read-only-note { color: #8293ac; font-size: 10px; line-height: 1.5; margin-top: 8px; }
    footer { margin-top: 22px; color: #6f809b; font-size: 11px; line-height: 1.6; }
    @media (max-width: 850px) { .workspace { grid-template-columns: 1fr; } header { align-items: flex-start; flex-direction: column; } }
    @media (max-width: 560px) {
      .shell { padding: 22px 15px 40px; }
      .stats { grid-template-columns: 1fr; gap: 9px; }
      .stat { padding: 14px 16px; } .stat-value { font-size: 23px; } .panel { padding: 17px; }
      .form-grid, .investigation-grid { grid-template-columns: 1fr; }
      .quickstart { grid-template-columns: 1fr; gap: 12px; }
      .quick-step { border-left: 0; border-top: 1px solid #34435d; padding: 10px 0 0; }
      .timeline-entry { grid-template-columns: 1fr; gap: 4px; }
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
  </style>
</head>
<body data-theme="minimal">
  <main class="shell">
    <header>
      <div class="brand">
        <div class="mark">H</div>
        <div>
          <h1>HookStorm <span style="color:#7e9bc6;font-weight:500">/ Local Console</span></h1>
          <p class="subhead">Webhook reliability testing · version <span id="version">—</span></p>
        </div>
      </div>
      <div class="header-actions">
        <button class="lang-toggle" id="language-toggle" type="button" aria-label="Switch language to Russian">RU</button>
        <div class="local-pill"><span class="dot"></span> LOOPBACK ONLY · THIS MACHINE</div>
      </div>
    </header>

    <p class="intro">Create a simple webhook scenario with the guided form or select an existing YAML file, then run it against a local receiver and inspect sanitized history. Every run uses HookStorm's existing Python core.</p>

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

    <section class="stats" aria-label="Recent activity">
      <div class="stat"><div class="stat-label">Runs in recent history</div><div class="stat-value" id="stat-runs">—</div><div class="stat-note">Latest 30 entries</div></div>
      <div class="stat"><div class="stat-label">Successful runs</div><div class="stat-value" id="stat-pass">—</div><div class="stat-note">Within this view</div></div>
      <div class="stat"><div class="stat-label">HTTP attempts</div><div class="stat-value" id="stat-attempts">—</div><div class="stat-note">Across recent runs</div></div>
    </section>

    <section class="workspace">
      <div class="panel">
        <div class="panel-head"><div><div class="eyebrow">01 / Run a test</div><h2 style="margin-top:5px">Scenario runner</h2></div></div>
        <label for="scenario">YAML scenario</label>
        <select id="scenario"><option value="">Loading scenarios…</option></select>
        <div class="help" id="scenario-help">Choose a scenario from the configured directory.</div>
        <div class="scenario-empty" id="scenario-empty" role="status" hidden></div>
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

      <div class="right-stack">
        <div class="panel">
          <div class="panel-head">
            <div><div class="eyebrow">02 / Local database</div><h2 style="margin-top:5px">Recent runs</h2></div>
            <button class="secondary" id="refresh" type="button">Refresh</button>
          </div>
          <div id="history" class="history-list"><div class="empty">Loading run history…</div></div>
          <div id="detail" class="detail" hidden></div>
        </div>
      </div>
    </section>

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
          <h2 style="margin-top:5px">Unified delivery investigation</h2>
          <p class="subhead">Join receiver evidence, provider-side observations, and a selected local HookStorm run.</p>
        </div>
      </div>
      <form id="investigation-form">
        <div class="form-grid">
          <div>
            <label for="investigation-event-id">Event ID</label>
            <input id="investigation-event-id" type="text" maxlength="256" placeholder="evt_… or your receiver event ID" autocomplete="off" required>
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

    <footer>Local-only preview. The server binds to 127.0.0.1, rejects unexpected Host/Origin headers, and exposes no CORS API. Runs are serialized. Use a development receiver or an isolated staging receiver you are authorized to test.</footer>
  </main>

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
      "run": "запуск"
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
      let match;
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
        match = trimmed.match(/^(.+) · ([A-Za-z0-9_-]+) · (\\d+)\\/(\\d+)$/);
        if (match) translated = (RU_TRANSLATIONS[match[1]] || match[1]) + " · " + match[2] + " · " + match[3] + "/" + match[4];
        match = trimmed.match(/^(.+) · (\\d+)\\/(\\d+) passed · ([\\d.]+) ms$/);
        if (match) translated = match[1] + " · пройдено " + match[2] + "/" + match[3] + " · " + match[4] + " мс";
        match = trimmed.match(/^Event: (.+) · Read-only: (yes|no)$/);
        if (match) translated = "Событие: " + match[1] + " · Только чтение: " + (match[2] === "yes" ? "да" : "нет");
        match = trimmed.match(/^Business-state verification: (PASS|FAIL) · HTTP (.+)$/);
        if (match) translated = "Проверка состояния: " + (match[1] === "PASS" ? "УСПЕХ" : "ОШИБКА") + " · HTTP " + match[2];
        match = trimmed.match(/^([\\d]+) occurrence\\(s\\) across ([\\d]+) event ID\\(s\\)$/);
        if (match) translated = match[1] + " повторов для " + match[2] + " ID событий";
        match = trimmed.match(/^Unified timeline · (\\d+) event\\(s\\)$/);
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

    function renderScenarios(items) {
      const previousScenario = scenarioSelect.value;
      scenarioSelect.replaceChildren();
      const validCount = items.filter((item) => item.valid).length;
      $("scenario-builder").open = validCount === 0;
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
    }

    function renderHistory(items) {
      $("stat-runs").textContent = String(items.length);
      $("stat-pass").textContent = String(items.filter((item) => item.success).length);
      $("stat-attempts").textContent = String(items.reduce((sum, item) => sum + Number(item.attempts || 0), 0));
      const runSelect = $("investigation-run-id");
      const selectedRun = runSelect.value;
      runSelect.replaceChildren();
      const runPlaceholder = node("option", "", items.length ? "Select a local run…" : "No local runs yet");
      runPlaceholder.value = "";
      runSelect.appendChild(runPlaceholder);
      for (const item of items) {
        const option = node("option", "", (item.scenario || "Run") + " · " + item.run_id + " · " + (item.passed || 0) + "/" + (item.total_deliveries || 0));
        option.value = item.run_id;
        runSelect.appendChild(option);
      }
      if (selectedRun) runSelect.value = selectedRun;
      historyBox.replaceChildren();
      if (!items.length) {
        historyBox.appendChild(node("div", "empty", "No runs in local history yet. Select a scenario and run it against your local receiver."));
        return;
      }
      for (const item of items) {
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

    function renderRun(run) {
      detailBox.hidden = false;
      detailBox.replaceChildren();
      const summary = run.summary || {};
      const heading = node("div", "detail-title");
      heading.appendChild(node("strong", "", (run.scenario || "Run") + " · " + (summary.success ? "PASS" : "FAIL")));
      heading.appendChild(node("span", "result-tag " + (summary.success ? "pass" : "fail"), summary.success ? "PASS" : "FAIL"));
      detailBox.appendChild(heading);
      detailBox.appendChild(node("div", "detail-meta", "Run ID: " + run.run_id + " · " + run.started_at));
      detailBox.appendChild(node("div", "detail-meta", "Deliveries: " + summary.passed + "/" + summary.total_deliveries + " · HTTP attempts: " + summary.attempts + " · Duration: " + Number(run.duration_ms || 0).toFixed(0) + " ms"));
      const downloads = node("div", "download-links");
      for (const [format, label, extension] of [["html", "Download HTML report", "html"], ["json", "Download JSON", "json"], ["junit", "Download JUnit XML", "xml"]]) {
        const link = node("a", "download-link", label);
        link.href = "/api/runs/" + encodeURIComponent(run.run_id) + "/report." + format;
        link.download = "hookstorm-" + run.run_id + "." + extension;
        downloads.appendChild(link);
      }
      detailBox.appendChild(downloads);
      for (const delivery of (run.deliveries || [])) {
        const card = node("div", "delivery");
        const top = node("div", "delivery-top");
        const title = node("div");
        title.appendChild(node("div", "delivery-name", delivery.event_type || "delivery"));
        title.appendChild(node("div", "delivery-id", "Event ID: " + (delivery.event_id || "—") + " · duplicate " + (delivery.duplicate_index || 0)));
        top.append(title, node("span", "result-tag " + (delivery.passed ? "pass" : "fail"), delivery.passed ? "PASS" : "FAIL"));
        card.appendChild(top);
        const attempts = node("div", "attempts");
        for (const attempt of (delivery.attempts || [])) {
          const label = "Attempt " + attempt.attempt + " · HTTP " + (attempt.status_code == null ? "ERR" : attempt.status_code) + " · " + Number(attempt.latency_ms || 0).toFixed(1) + " ms";
          attempts.appendChild(node("span", "attempt " + (attempt.passed ? "" : "bad"), label));
        }
        card.appendChild(attempts);
        const latest = (delivery.attempts || []).slice(-1)[0];
        if (latest && latest.error) card.appendChild(node("div", "help", latest.error));
        const investigateButton = node("button", "secondary", "Investigate this event");
        investigateButton.type = "button";
        investigateButton.style.marginTop = "10px";
        investigateButton.addEventListener("click", () => {
          $("investigation-event-id").value = delivery.event_id || "";
          $("investigation-run-id").value = run.run_id || "";
          const scenarioOptions = Array.from($("investigation-scenario").options);
          const matchingScenario = typeof run.scenario_fingerprint === "string"
            ? scenarioOptions.find((option) => option.dataset.fingerprint === run.scenario_fingerprint)
            : scenarioOptions.find((option) => option.dataset.name === run.scenario);
          if (matchingScenario) $("investigation-scenario").value = matchingScenario.value;
          revealInvestigationPanel();
          $("investigation-event-id").focus();
        });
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
      const findings = Array.isArray(report.findings) ? report.findings : [];
      const limitations = Array.isArray(report.limitations) ? report.limitations : [];
      const nextSteps = report.actions && Array.isArray(report.actions.recommended_next_steps)
        ? report.actions.recommended_next_steps : [];
      const timeline = Array.isArray(data.timeline) ? data.timeline : [];
      const lines = [
        "# HookStorm delivery investigation", "",
        "- Event ID: " + (report.event_id || data.event_id || "unknown"),
        "- Status: " + (report.status || "unconfirmed"),
        "- Read-only: " + (data.read_only ? "yes" : "no"), "",
        "## Summary", "",
        report.headline || "Investigation assembled", "",
        report.summary || "No summary was provided.", "",
        "## Evidence overview", "",
        "- Receiver records: " + (receiver.matching_record_count || 0),
        "- Receiver evidence complete: " + (integrity.complete === true ? "yes" : "no"),
        "- Receiver root cause confirmed: " + (((receiver.root_cause || {}).confirmed) ? "yes" : "no"),
        "- Provider: " + (provider.provider || "not queried"),
        "- Provider status: " + (provider.status || "not available"),
        "- Evidence consistency: " + (evidence.consistency_status || "insufficient_evidence"),
        "- Contradictions: " + (evidence.contradiction_count || 0),
        "- Divergences: " + (evidence.divergence_count || 0), "",
        "## Findings", ""
      ];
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
      exportActions.append(jsonExport, markdownExport);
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
        const timelineList = node("div", "timeline-list");
        for (const item of timeline.slice(0, 100)) {
          const entry = node("div", "timeline-entry");
          entry.appendChild(node("div", "timeline-time", item.timestamp || "Timestamp unavailable"));
          const detail = node("div");
          const title = [item.kind, item.source].filter(Boolean).join(" · ") || "Evidence record";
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
          if (item.diagnosis && item.diagnosis.next_step) detail.appendChild(node("div", "timeline-meta", item.diagnosis.next_step));
          entry.appendChild(detail);
          timelineList.appendChild(entry);
        }
        investigationResult.appendChild(timelineList);
        if (timeline.length > 100 || data.timeline_truncated) {
          investigationResult.appendChild(node("div", "help", "Showing the first 100 timeline entries. The source report remains bounded to 400 entries."));
        }
      }

      if (data.timeline_truncated) {
        investigationResult.appendChild(node("div", "help", "The combined timeline was truncated at the server safety limit."));
      }
    }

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
        await loadInvestigationHistory();
      } catch (error) {
        showStatus(error.message, "error");
      }
    }

    runButton.addEventListener("click", async () => {
      if (!scenarioSelect.value || !targetInput.value.trim()) return;
      runButton.disabled = true;
      showStatus("Running the selected scenario through HookStorm core…", "info");
      try {
        const data = await api("/api/runs", {
          method: "POST",
          headers: {"Content-Type": "application/json", "X-HookStorm-Request": "1"},
          body: JSON.stringify({scenario: scenarioSelect.value, target: targetInput.value.trim()})
        });
        await loadRuns();
        renderRun(data.run);
        showStatus(data.run.summary.success ? "Run completed successfully." : "Run completed with failed assertions. Inspect the result below.", data.run.summary.success ? "success" : "error");
      } catch (error) {
        showStatus(error.message, "error");
      } finally {
        updateRunButton();
      }
    });

    $("check-receiver").addEventListener("click", async () => {
      const button = $("check-receiver");
      const target = targetInput.value.trim();
      if (!target) {
        showStatus("Enter the local receiver URL first.", "error");
        return;
      }
      button.disabled = true;
      showStatus("Checking the local receiver TCP connection…", "info");
      try {
        const result = await api("/api/preflight", {
          method: "POST",
          headers: {"Content-Type": "application/json", "X-HookStorm-Request": "1"},
          body: JSON.stringify({target})
        });
        showStatus("TCP connection succeeded at " + result.host + ":" + result.port + ". This confirms that a process is listening; the scenario run will test the route and expected response.", "success");
      } catch (error) {
        showStatus(error.message, "error");
      } finally {
        button.disabled = false;
      }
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
            delay_ms: Number($("scenario-builder-delay").value),
            timeout_ms: Number($("scenario-builder-timeout").value),
            concurrency: Number($("scenario-builder-concurrency").value)
          },
          max_attempts: Number($("scenario-builder-attempts").value),
          backoff_ms: Number($("scenario-builder-backoff").value)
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
            timeout_ms: Number($("scenario-builder-verify-timeout").value)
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
        scenarioSelect.value = created.scenario.file;
        updateRunButton();
      } catch (error) {
        scenarioCreateStatus(error.message, "error");
      } finally {
        submit.disabled = false;
      }
    });

    $("refresh").addEventListener("click", refreshAll);
    scenarioSelect.addEventListener("change", updateRunButton);
    targetInput.addEventListener("input", updateRunButton);
    $("language-toggle").addEventListener("click", () => {
      applyLanguage(activeLanguage === "en" ? "ru" : "en");
    });
    applyLanguage(activeLanguage);
    setDefaultInvestigationWindow();
    configureInvestigationSourceChecks();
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
            if request_path not in {"/api/runs", "/api/scenarios", "/api/investigations", "/api/investigations/compare", "/api/preflight"}:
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
            if length <= 0 or length > _MAX_REQUEST_BYTES:
                self._json(413, {"error": "Request body must be between 1 byte and 16 KiB."})
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._json(400, {"error": "Request body must be valid UTF-8 JSON."})
                return
            if not isinstance(payload, dict):
                self._json(400, {"error": "Request body must be a JSON object."})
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
                    slug = re.sub(r"[^a-z0-9]+", "-", validated["name"].lower()).strip("-")[:48].strip("-")
                    if not slug:
                        slug = "scenario"
                    scenario_file = scenario_root / f"{slug}.yaml"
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
