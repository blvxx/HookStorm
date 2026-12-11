"""Run HookStorm's local CI-equivalent development checks."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent
Runner = Callable[..., subprocess.CompletedProcess]


def _run_step(
    label: str,
    command: Sequence[str],
    *,
    runner: Runner = subprocess.run,
) -> bool:
    print(f"\n==> {label}", flush=True)
    print("$ " + " ".join(command), flush=True)
    result = runner(list(command), cwd=ROOT, check=False)
    if result.returncode != 0:
        print(f"FAILED: {label} (exit code {result.returncode})", flush=True)
        return False
    print(f"PASSED: {label}", flush=True)
    return True


def run_pipeline(*, runner: Runner = subprocess.run) -> int:
    """Run the same lint, test, build and package checks as the main CI workflow."""
    steps = [
        ("Lint", [sys.executable, "-m", "ruff", "check", "."]),
        ("Tests", [sys.executable, "-m", "pytest"]),
    ]
    for label, command in steps:
        if not _run_step(label, command, runner=runner):
            return 1

    dist_dir = ROOT / "dist"
    dist_dir.mkdir(exist_ok=True)
    # Remove only this project's previous artifacts so stale packages cannot
    # accidentally satisfy the exact-one-wheel/source-distribution smoke gate.
    for pattern in ("hookstorm-*.whl", "hookstorm-*.tar.gz"):
        for artifact in dist_dir.glob(pattern):
            artifact.unlink()

    if not _run_step(
        "Build wheel and source distribution",
        [
            sys.executable,
            "-m",
            "build",
            "--sdist",
            "--wheel",
            "--outdir",
            str(dist_dir),
        ],
        runner=runner,
    ):
        return 1

    distributions = sorted(dist_dir.glob("hookstorm-*.whl")) + sorted(
        dist_dir.glob("hookstorm-*.tar.gz")
    )
    wheels = [path for path in distributions if path.suffix == ".whl"]
    source_archives = [path for path in distributions if path.name.endswith(".tar.gz")]
    if len(wheels) != 1 or len(source_archives) != 1:
        print(
            "FAILED: expected exactly one HookStorm wheel and one source distribution "
            f"in {dist_dir}; found {len(wheels)} wheel(s) and "
            f"{len(source_archives)} source archive(s).",
            flush=True,
        )
        return 1

    if not _run_step(
        "Validate distribution metadata",
        [sys.executable, "-m", "twine", "check", *(str(path) for path in distributions)],
        runner=runner,
    ):
        return 1

    if not _run_step(
        "Smoke-test installed wheel and source distribution",
        [sys.executable, "scripts/smoke_wheel.py", "--all"],
        runner=runner,
    ):
        return 1

    print("\nAll HookStorm development checks passed.", flush=True)
    return 0


def main() -> int:
    return run_pipeline()


if __name__ == "__main__":
    raise SystemExit(main())
