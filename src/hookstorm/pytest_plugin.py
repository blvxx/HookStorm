"""Optional pytest integration for running HookStorm scenarios."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from hookstorm.config import load_scenario, validate_scenario
from hookstorm.runner import run_scenario


class HookStormPytest:
    """Small helper exposed by the hookstorm pytest fixture."""

    def run(
        self,
        scenario: str | Path | Mapping[str, Any],
        *,
        target: str | None = None,
        allow_remote: bool | None = None,
        allow_insecure_http: bool | None = None,
        secret: str | None = None,
    ) -> dict[str, Any]:
        """Run a YAML file or scenario mapping and return the standard result document.

        Defaults are read from HOOKSTORM_TARGET (or HOOKSTORM_TARGET_URL),
        HOOKSTORM_ALLOW_REMOTE=1, HOOKSTORM_ALLOW_INSECURE_HTTP=1, and
        HOOKSTORM_SECRET. Remote access remains disabled unless explicitly enabled.
        """
        resolved_target = target or os.getenv("HOOKSTORM_TARGET") or os.getenv("HOOKSTORM_TARGET_URL")
        if not resolved_target:
            pytest.skip(
                "Set HOOKSTORM_TARGET (or HOOKSTORM_TARGET_URL) to run HookStorm integration tests"
            )

        if isinstance(scenario, (str, Path)):
            normalized = load_scenario(scenario)
        elif isinstance(scenario, Mapping):
            normalized = validate_scenario(dict(scenario))
        else:
            raise TypeError("scenario must be a YAML path or a scenario mapping")

        remote = os.getenv("HOOKSTORM_ALLOW_REMOTE") == "1" if allow_remote is None else allow_remote
        insecure = (
            os.getenv("HOOKSTORM_ALLOW_INSECURE_HTTP") == "1"
            if allow_insecure_http is None
            else allow_insecure_http
        )
        resolved_secret = os.getenv("HOOKSTORM_SECRET") if secret is None else secret
        return asyncio.run(
            run_scenario(
                normalized,
                resolved_target,
                allow_remote=remote,
                allow_insecure_http=insecure,
                secret=resolved_secret,
            )
        )


@pytest.fixture
def hookstorm() -> HookStormPytest:
    """Provide hookstorm.run(...) to a test module."""
    return HookStormPytest()
