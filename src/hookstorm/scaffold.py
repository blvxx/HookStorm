"""Project scaffolding for a first HookStorm integration."""

from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path, PureWindowsPath

HOOKSTORM_INSTALL_REF = "2f9982a6321d012b1d6bc808d5ed60493dfb1d16"
_SIGNATURE_PROVIDERS = {"generic", "stripe", "github", "shopify", "standard_webhooks", "slack", "telegram"}
_SAFE_PATH = re.compile(r"^[A-Za-z0-9._/-]+$")
_INSTALL_REF_PATTERN = re.compile(
    r"(git\+https://github\.com/blvxx/HookStorm\.git@)([0-9a-f]{40})"
)
_TEMPLATES = {
    "generic": {
        "signature_provider": "generic",
        "event_type": "test.ping",
        "event_id": "evt_hookstorm_generic_001",
        "payload": {"test": True, "source": "hookstorm"},
    },
    "stripe": {
        "signature_provider": "stripe",
        "event_type": "payment_intent.succeeded",
        "event_id": "evt_hookstorm_stripe_001",
        "payload": {
            "id": "evt_hookstorm_stripe_001",
            "type": "payment_intent.succeeded",
            "data": {"object": {
                "id": "pi_hookstorm_test_001",
                "object": "payment_intent",
                "amount": 1250,
                "currency": "usd",
                "status": "succeeded",
            }},
        },
    },
    "github": {
        "signature_provider": "github",
        "event_type": "issues.opened",
        "event_id": "evt_hookstorm_github_001",
        "headers": {
            "X-GitHub-Event": "issues",
            "X-GitHub-Delivery": "72d3162e-cc78-11e3-81ab-4c9367dc0958",
            "X-GitHub-Hook-ID": "42",
            "X-GitHub-Hook-Installation-Target-Type": "repository",
            "X-GitHub-Hook-Installation-Target-ID": "123",
        },
        "payload": {
            "action": "opened",
            "issue": {"number": 42, "title": "HookStorm integration test", "state": "open"},
            "repository": {"full_name": "example/integration-tests"},
        },
    },
    "shopify": {
        "signature_provider": "shopify",
        "event_type": "orders/create",
        "event_id": "evt_hookstorm_shopify_001",
        "headers": {
            "X-Shopify-Topic": "orders/create",
            "X-Shopify-Webhook-Id": "545ebdd4-b7be-4d3d-b14e-54aa78e0e0f9",
            "X-Shopify-Event-Id": "59d6d79c-595f-4e7e-bc6f-72f5c3d0c66f",
            "X-Shopify-Shop-Domain": "hookstorm-demo.myshopify.com",
            "X-Shopify-API-Version": "2026-10",
            "X-Shopify-Triggered-At": "2026-11-01T00:00:00Z",
        },
        "payload": {
            "id": 1001,
            "email": "buyer@example.invalid",
            "total_price": "12.50",
            "currency": "USD",
            "financial_status": "paid",
        },
    },
    "slack": {
        "signature_provider": "slack",
        "event_type": "app_mention",
        "event_id": "evt_hookstorm_slack_001",
        "headers": {"X-Slack-Event": "app_mention"},
        "payload": {"type": "event_callback", "event": {"type": "app_mention", "text": "HookStorm test event"}},
    },
    "telegram": {
        "signature_provider": "telegram",
        "event_type": "message",
        "event_id": "evt_hookstorm_telegram_001",
        "payload": {"update_id": 100001, "message": {"message_id": 1, "date": 1700000000, "chat": {"id": 123456789, "type": "private"}, "text": "HookStorm test update"}},
    },
    "standard-webhooks": {
        "signature_provider": "standard_webhooks",
        "event_type": "invoice.created",
        "event_id": "evt_hookstorm_standard_001",
        "payload": {
            "type": "invoice.created",
            "data": {"invoice_id": "inv_hookstorm_test_001", "amount": 1250},
        },
    },
}


def template_defaults(template: str) -> dict:
    """Return a defensive copy of the selected starter template defaults."""
    try:
        defaults = _TEMPLATES[template]
    except KeyError as exc:
        choices = ", ".join(sorted(_TEMPLATES))
        raise ValueError(f"Unknown template '{template}'. Choose: {choices}") from exc
    return json.loads(json.dumps(defaults))




def _relative_project_path(value: str, label: str) -> Path:
    if not value or not _SAFE_PATH.fullmatch(value):
        raise ValueError(
            f"{label} must be a relative path containing only letters, digits, '.', '_', '-', and '/'"
        )
    path = Path(value)
    windows_path = PureWindowsPath(value)
    if path.is_absolute() or windows_path.is_absolute() or ".." in path.parts:
        raise ValueError(f"{label} must stay inside the current project directory")
    if "." in path.parts:
        raise ValueError(f"{label} must not contain a standalone '.' path segment")
    return path


def _bounded_integer(value: object, label: str, *, minimum: int, maximum: int) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not minimum <= value <= maximum
    ):
        raise ValueError(f"{label} must be an integer between {minimum} and {maximum}")
    return value


def render_scenario(
    *,
    template: str = "generic",
    event_type: str | None = None,
    event_id: str | None = None,
    signature_provider: str | None = None,
    payload: dict | None = None,
    headers: dict | None = None,
    signature: str = "valid",
    max_attempts: int = 1,
    duplicate_count: int = 0,
) -> str:
    if signature not in {"none", "valid", "invalid"}:
        raise ValueError("signature must be 'none', 'valid', or 'invalid'")
    defaults = template_defaults(template)
    event_type = event_type or defaults["event_type"]
    event_id = event_id or defaults["event_id"]
    signature_provider = signature_provider or defaults["signature_provider"]
    payload = defaults["payload"] if payload is None else payload
    headers = dict(defaults.get("headers", {}) if headers is None else headers)
    if "X-GitHub-Event" in headers:
        headers["X-GitHub-Event"] = event_type.split(".", 1)[0]
    if "X-GitHub-Delivery" in headers:
        headers["X-GitHub-Delivery"] = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"hookstorm:{template}:{event_id}:github-delivery",
            )
        )
    if "X-Shopify-Topic" in headers:
        headers["X-Shopify-Topic"] = event_type
    if "X-Shopify-Webhook-Id" in headers:
        headers["X-Shopify-Webhook-Id"] = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"hookstorm:{template}:{event_id}:shopify-delivery",
            )
        )
    if "X-Shopify-Event-Id" in headers:
        headers["X-Shopify-Event-Id"] = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"hookstorm:{template}:{event_id}:shopify-event",
            )
        )
    if signature_provider not in _SIGNATURE_PROVIDERS:
        choices = ", ".join(sorted(_SIGNATURE_PROVIDERS))
        raise ValueError(f"Unsupported signature provider '{signature_provider}'. Choose: {choices}")
    if not event_type or len(event_type) > 256 or any(ch in event_type for ch in "\r\n"):
        raise ValueError("event type must contain 1–256 characters and no line breaks")
    if not event_id or len(event_id) > 256 or any(ch in event_id for ch in "\r\n"):
        raise ValueError("event ID must contain 1–256 characters and no line breaks")
    max_attempts = _bounded_integer(
        max_attempts, "max_attempts", minimum=1, maximum=10
    )
    duplicate_count = _bounded_integer(
        duplicate_count, "duplicate_count", minimum=0, maximum=100
    )

    duplicate_setting = (
        f"  duplicate_count: {duplicate_count}\n" if duplicate_count else ""
    )
    backoff_setting = "  backoff_ms: 100\n" if max_attempts > 1 else ""
    payload_json = json.dumps(payload, ensure_ascii=False, indent=2)
    payload_block = "\n".join(f"      {line}" for line in payload_json.splitlines())
    headers_block = ""
    if headers:
        headers_block = "\n    headers:\n" + "\n".join(
            f"      {json.dumps(key, ensure_ascii=False)}: "
            f"{json.dumps(value, ensure_ascii=False)}"
            for key, value in headers.items()
        )

    return f"""version: 1
name: HookStorm {template} webhook contract
description: Review the sample payload and assertions, then adapt them to your receiver.
delivery:
  signature: {signature}
  signature_provider: {signature_provider}
  timeout_ms: 5000
{duplicate_setting}retry:
  max_attempts: {max_attempts}
{backoff_setting}events:
  - id: {json.dumps(event_type, ensure_ascii=False)}
    event_id: {json.dumps(event_id, ensure_ascii=False)}{headers_block}
    payload:
{payload_block}
    expect_status: [200, 201, 202]
    expect_json:
      accepted: true
"""


def render_workflow(*, scenario_path: str, workflow_path: str) -> str:
    scenario = json.dumps(scenario_path, ensure_ascii=False)
    workflow = json.dumps(workflow_path, ensure_ascii=False)
    install = (
        "git+https://github.com/blvxx/HookStorm.git@"
        f"{HOOKSTORM_INSTALL_REF}"
    )
    return f"""name: Webhook regression

on:
  push:
    branches: [main]
    paths:
      - {scenario}
      - {workflow}
  pull_request:
    branches: [main]
    paths:
      - {scenario}
      - {workflow}
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: hookstorm-webhook-regression-${{{{ github.ref }}}}
  cancel-in-progress: false

jobs:
  validate-scenario:
    # Pull requests may contain untrusted code. Validate YAML only, without staging access.
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-latest
    steps:
      - name: Check out application
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false

      - name: Set up Python
        uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0
        with:
          python-version: "3.12"

      - name: Install HookStorm
        run: >-
          python -m pip install
          "{install}"

      - name: Validate scenario without staging access
        run: hookstorm validate {scenario}

  webhook-regression:
    # Staging credentials and endpoint are available only to trusted main-branch runs.
    if: >-
      github.ref == 'refs/heads/main' &&
      (github.event_name == 'push' || github.event_name == 'workflow_dispatch')
    runs-on: ubuntu-latest
    environment: staging
    env:
      HOOKSTORM_SCENARIO: ${{{{ vars.HOOKSTORM_SCENARIO || '{scenario_path}' }}}}
      HOOKSTORM_TARGET_URL: ${{{{ vars.HOOKSTORM_TARGET_URL }}}}
      HOOKSTORM_SECRET: ${{{{ secrets.HOOKSTORM_SECRET }}}}
      HOOKSTORM_ALLOW_INSECURE_HTTP: ${{{{ vars.HOOKSTORM_ALLOW_INSECURE_HTTP || '0' }}}}
      HOOKSTORM_LATENCY_THRESHOLD_PCT: ${{{{ vars.HOOKSTORM_LATENCY_THRESHOLD_PCT || '20' }}}}
      HOOKSTORM_HISTORY_DB: .hookstorm/history.sqlite3
      HOOKSTORM_BASELINE_FILE: .hookstorm-baselines/webhook.json
    steps:
      - name: Check out application
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false

      - name: Set up Python
        uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0
        with:
          python-version: "3.12"

      - name: Install HookStorm
        run: >-
          python -m pip install
          "{install}"

      - name: Preflight staging endpoint
        shell: bash
        run: |
          ALLOW_INSECURE_HTTP_ARGS=()
          if [[ "${{HOOKSTORM_ALLOW_INSECURE_HTTP:-0}}" == "1" ]]; then
            ALLOW_INSECURE_HTTP_ARGS+=(--allow-insecure-http)
          fi
          hookstorm doctor "$HOOKSTORM_SCENARIO" --connect --secret-env HOOKSTORM_SECRET "${{ALLOW_INSECURE_HTTP_ARGS[@]}}"

      - name: Restore main-branch baseline
        uses: actions/cache/restore@0057852bfaa89a56745cba8c7296529d2fc39830
        with:
          path: .hookstorm-baselines/
          key: hookstorm-baseline-main-${{{{ github.sha }}}}-${{{{ github.run_id }}}}
          restore-keys: |
            hookstorm-baseline-main-

      - name: Run webhook scenario and compare with baseline
        shell: bash
        run: |
          set -euo pipefail
          mkdir -p .hookstorm .hookstorm-baselines test-results
          ALLOW_INSECURE_HTTP_ARGS=()
          if [[ "${{HOOKSTORM_ALLOW_INSECURE_HTTP:-0}}" == "1" ]]; then
            ALLOW_INSECURE_HTTP_ARGS+=(--allow-insecure-http)
          fi

          hookstorm run "$HOOKSTORM_SCENARIO" \
            --target "$HOOKSTORM_TARGET_URL" \
            --allow-remote "${{ALLOW_INSECURE_HTTP_ARGS[@]}}" \
            --secret-env HOOKSTORM_SECRET \
            --history-db "$HOOKSTORM_HISTORY_DB" \
            --format junit \
            --output test-results/webhook-regression.xml

          is_trusted_main_run() {{
            [ "$GITHUB_REF" = "refs/heads/main" ] && {{
              [ "$GITHUB_EVENT_NAME" = "push" ] ||
              [ "$GITHUB_EVENT_NAME" = "workflow_dispatch" ]
            }}
          }}

          if [ -f "$HOOKSTORM_BASELINE_FILE" ]; then
            hookstorm history compare-file "$HOOKSTORM_BASELINE_FILE" \
              --db "$HOOKSTORM_HISTORY_DB" \
              --latency-threshold-pct "$HOOKSTORM_LATENCY_THRESHOLD_PCT"
            if is_trusted_main_run; then
              hookstorm history export latest \
                --output "$HOOKSTORM_BASELINE_FILE" \
                --db "$HOOKSTORM_HISTORY_DB"
            fi
          elif is_trusted_main_run; then
            echo "No baseline exists yet; creating the initial main-branch baseline."
            hookstorm history export latest \
              --output "$HOOKSTORM_BASELINE_FILE" \
              --db "$HOOKSTORM_HISTORY_DB"
          else
            echo "::error::No main-branch baseline found. Run this workflow successfully on main first."
            exit 1
          fi

      - name: Save refreshed main-branch baseline
        if: >-
          success() &&
          github.ref == 'refs/heads/main' &&
          (github.event_name == 'push' || github.event_name == 'workflow_dispatch')
        uses: actions/cache/save@0057852bfaa89a56745cba8c7296529d2fc39830
        with:
          path: .hookstorm-baselines/
          key: hookstorm-baseline-main-${{{{ github.sha }}}}-${{{{ github.run_id }}}}

      - name: Upload JUnit report
        if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
        with:
          name: hookstorm-webhook-regression
          path: test-results/*.xml
          if-no-files-found: warn
          retention-days: 14
"""



def render_gitlab_workflow(*, scenario_path: str) -> str:
    """Render a GitLab CI pipeline restricted to the default branch.

    Protected staging variables are therefore not exposed to untrusted feature
    branches or merge-request pipelines by this generated starter configuration.
    """
    install = (
        "git+https://github.com/blvxx/HookStorm.git@"
        f"{HOOKSTORM_INSTALL_REF}"
    )
    return f"""workflow:
  rules:
    - if: '$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages:
  - test

webhook-regression:
  stage: test
  image: python:3.12-slim
  resource_group: hookstorm-webhook-regression-baseline
  environment:
    name: staging
  variables:
    HOOKSTORM_SCENARIO: "{scenario_path}"
    HOOKSTORM_LATENCY_THRESHOLD_PCT: "20"
    HOOKSTORM_HISTORY_DB: ".hookstorm/history.sqlite3"
    HOOKSTORM_BASELINE_FILE: ".hookstorm-baselines/webhook.json"
    PIP_DISABLE_PIP_VERSION_CHECK: "1"
  cache:
    key: "hookstorm-baseline-$CI_DEFAULT_BRANCH"
    paths:
      - .hookstorm-baselines/
  script:
    - |
      set -e
      python -m pip install --disable-pip-version-check "{install}"
      mkdir -p .hookstorm .hookstorm-baselines test-results
      : "${{HOOKSTORM_TARGET_URL:?Set HOOKSTORM_TARGET_URL in GitLab CI/CD variables}}"

      if [ "${{HOOKSTORM_ALLOW_INSECURE_HTTP:-0}}" = "1" ]; then
        hookstorm doctor "$HOOKSTORM_SCENARIO" --connect --secret-env HOOKSTORM_SECRET --allow-insecure-http
        hookstorm run "$HOOKSTORM_SCENARIO" --target "$HOOKSTORM_TARGET_URL" --allow-remote --allow-insecure-http \
          --secret-env HOOKSTORM_SECRET --history-db "$HOOKSTORM_HISTORY_DB" \
          --format junit --output test-results/webhook-regression.xml
      else
        hookstorm doctor "$HOOKSTORM_SCENARIO" --connect --secret-env HOOKSTORM_SECRET
        hookstorm run "$HOOKSTORM_SCENARIO" --target "$HOOKSTORM_TARGET_URL" --allow-remote \
          --secret-env HOOKSTORM_SECRET --history-db "$HOOKSTORM_HISTORY_DB" \
          --format junit --output test-results/webhook-regression.xml
      fi

      if [ -f "$HOOKSTORM_BASELINE_FILE" ]; then
        hookstorm history compare-file "$HOOKSTORM_BASELINE_FILE" \
          --db "$HOOKSTORM_HISTORY_DB" \
          --latency-threshold-pct "$HOOKSTORM_LATENCY_THRESHOLD_PCT"
      else
        echo "No baseline exists yet; creating the initial default-branch baseline."
      fi

      # Advance the cached baseline only after delivery assertions and comparison pass.
      hookstorm history export latest --output "$HOOKSTORM_BASELINE_FILE" \
        --db "$HOOKSTORM_HISTORY_DB"
  artifacts:
    when: always
    expire_in: 14 days
    reports:
      junit: test-results/webhook-regression.xml
    paths:
      - test-results/webhook-regression.xml
"""

def initialize_project(
    *,
    root: str | Path = ".",
    scenario_path: str = "scenarios/webhook.yaml",
    workflow_path: str | None = None,
    ci_provider: str = "github",
    template: str = "generic",
    event_type: str | None = None,
    event_id: str | None = None,
    signature_provider: str | None = None,
    signature: str = "valid",
    max_attempts: int = 1,
    duplicate_count: int = 0,
    include_workflow: bool = True,
    force: bool = False,
) -> list[Path]:
    """Create a starter scenario and optional GitHub Actions or GitLab CI workflow."""
    if ci_provider not in {"github", "gitlab"}:
        raise ValueError("ci_provider must be 'github' or 'gitlab'")
    if workflow_path is None:
        workflow_path = (
            ".github/workflows/webhook-regression.yml"
            if ci_provider == "github"
            else ".gitlab-ci.yml"
        )
    scenario_rel = _relative_project_path(scenario_path, "scenario path")
    workflow_rel = _relative_project_path(workflow_path, "workflow path")
    if scenario_rel == workflow_rel:
        raise ValueError("Scenario and workflow paths must be different")
    if include_workflow and ci_provider == "github" and not workflow_rel.as_posix().startswith(".github/workflows/"):
        raise ValueError("GitHub Actions workflow path must be inside .github/workflows/")
    if include_workflow and ci_provider == "gitlab" and workflow_rel.as_posix() != ".gitlab-ci.yml":
        raise ValueError("GitLab CI configuration must be written to the project root as .gitlab-ci.yml")
    if scenario_rel.suffix.lower() not in {".yaml", ".yml"}:
        raise ValueError("scenario path must end in .yaml or .yml")
    if include_workflow and workflow_rel.suffix.lower() not in {".yaml", ".yml"}:
        raise ValueError("workflow path must end in .yaml or .yml")

    project_root = Path(root).resolve()
    scenario_file = (project_root / scenario_rel).resolve()
    workflow_file = (project_root / workflow_rel).resolve()
    if not scenario_file.is_relative_to(project_root) or (
        include_workflow and not workflow_file.is_relative_to(project_root)
    ):
        raise ValueError("Generated files must stay inside the current project directory")
    outputs = [(scenario_file, render_scenario(
        template=template,
        event_type=event_type,
        event_id=event_id,
        signature_provider=signature_provider,
        signature=signature,
        max_attempts=max_attempts,
        duplicate_count=duplicate_count,
    ))]
    if include_workflow:
        outputs.append((
            workflow_file,
            (
                render_workflow(
                    scenario_path=scenario_rel.as_posix(),
                    workflow_path=workflow_rel.as_posix(),
                )
                if ci_provider == "github"
                else render_gitlab_workflow(scenario_path=scenario_rel.as_posix())
            ),
        ))

    existing = [path for path, _ in outputs if path.exists()]
    if existing and not force:
        names = ", ".join(str(path.relative_to(project_root)) for path in existing)
        raise FileExistsError(
            f"Refusing to overwrite existing file(s): {names}. Use --force to replace them."
        )

    written = []
    try:
        for path, contents in outputs:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents, encoding="utf-8")
            written.append(path)
    except OSError:
        if not force:
            for path in written:
                try:
                    path.unlink()
                except OSError:
                    pass
        raise
    return written



def update_workflow_install_ref(
    path: str | Path = ".github/workflows/webhook-regression.yml",
    *,
    install_ref: str = HOOKSTORM_INSTALL_REF,
) -> bool:
    """Refresh only the pinned HookStorm VCS reference in a generated workflow.

    Returns True when the file changed and False when it was already current.
    The operation preserves every other byte of the workflow.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", install_ref):
        raise ValueError("install_ref must be a full 40-character lowercase Git commit SHA")
    workflow_path = Path(path)
    try:
        with workflow_path.open("r", encoding="utf-8", newline="") as source:
            original = source.read()
    except OSError as exc:
        raise ValueError(f"Cannot read workflow file {workflow_path}: {exc}") from exc
    matches = list(_INSTALL_REF_PATTERN.finditer(original))
    if not matches:
        raise ValueError(
            "Expected exactly one pinned HookStorm install URL "
            f"in {workflow_path}, found 0"
        )
    if len(matches) > 2:
        raise ValueError(
            "Expected at most two pinned HookStorm install URLs "
            f"in {workflow_path}, found {len(matches)}"
        )
    if all(match.group(2) == install_ref for match in matches):
        return False
    # New workflows have a separate validation and staging job, each with its own
    # pinned installation. Older generated workflows contain one pin; update both
    # supported shapes while preserving every other byte.
    updated = _INSTALL_REF_PATTERN.sub(rf"\g<1>{install_ref}", original)
    temporary_path = workflow_path.with_name(workflow_path.name + ".hookstorm.tmp")
    try:
        with temporary_path.open("w", encoding="utf-8", newline="") as destination:
            destination.write(updated)
        os.replace(temporary_path, workflow_path)
    except OSError as exc:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise ValueError(f"Cannot update workflow file {workflow_path}: {exc}") from exc
    return True
