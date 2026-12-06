"""Install HookStorm distributions and exercise each installed CLI in isolation."""

from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
import venv
from pathlib import Path


def _distribution_paths(
    value: str | None,
    project_root: Path,
    *,
    include_all: bool = False,
) -> list[Path]:
    if include_all:
        if value is not None:
            raise SystemExit("Do not pass a distribution path together with --all.")
        distributions: list[Path] = []
        for pattern, label in (
            ("hookstorm-*.whl", "wheel"),
            ("hookstorm-*.tar.gz", "source distribution"),
        ):
            matches = sorted((project_root / "dist").glob(pattern))
            if len(matches) != 1:
                raise SystemExit(
                    f"Expected exactly one HookStorm {label} in dist/, found {len(matches)}."
                )
            distributions.append(matches[0].resolve())
        return distributions

    if value is None:
        matches = sorted((project_root / "dist").glob("hookstorm-*.whl"))
        if len(matches) != 1:
            raise SystemExit(
                "Expected exactly one HookStorm wheel in dist/, "
                f"found {len(matches)}. Pass a wheel or source archive explicitly."
            )
        distribution = matches[0]
    else:
        distribution = Path(value).expanduser()

    distribution = distribution.resolve()
    if not distribution.is_file():
        raise SystemExit(f"HookStorm distribution does not exist: {distribution}")
    if not (distribution.name.endswith(".whl") or distribution.name.endswith(".tar.gz")):
        raise SystemExit(
            "Expected a HookStorm wheel (.whl) or source distribution (.tar.gz), "
            f"got: {distribution.name}"
        )
    return [distribution]


def _smoke_distribution(distribution: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="hookstorm-package-smoke-") as temporary:
        environment = Path(temporary) / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)

        scripts = environment / ("Scripts" if os.name == "nt" else "bin")
        python = scripts / ("python.exe" if os.name == "nt" else "python")
        cli = scripts / ("hookstorm.exe" if os.name == "nt" else "hookstorm")

        subprocess.run(
            [str(python), "-m", "pip", "install", str(distribution)],
            check=True,
        )
        # Verify the static console ships in the installed artifact, not only the checkout.
        subprocess.run(
            [
                str(python),
                "-c",
                (
                    "from importlib.resources import files; "
                    "page = files('hookstorm').joinpath('web', 'index.html'); "
                    "assert page.is_file(); "
                    "html = page.read_text(encoding='utf-8'); "
                    "assert 'Local Console' in html; "
                    "assert 'Minimal, airy light interface' in html"
                ),
            ],
            check=True,
            cwd=temporary,
        )
        subprocess.run([str(cli), "--version"], check=True, cwd=temporary)
        subprocess.run(
            [
                str(cli),
                "init",
                "--no-workflow",
                "--signature-provider",
                "generic",
                "--scenario-path",
                "smoke-scenario.yaml",
            ],
            check=True,
            cwd=temporary,
        )

        scenario = Path(temporary) / "smoke-scenario.yaml"
        if not scenario.is_file():
            raise SystemExit(
                f"Installed HookStorm CLI did not create its starter scenario for {distribution.name}"
            )

        subprocess.run(
            [str(cli), "validate", scenario.name],
            check=True,
            cwd=temporary,
        )

        # Exercise the one-command first-run flow from the installed artifact.
        quickstart_scenario = Path(temporary) / "quickstart-scenario.yaml"
        quickstart_report = Path(temporary) / "quickstart-report.html"
        subprocess.run(
            [
                str(cli),
                "quickstart",
                "--scenario-path",
                quickstart_scenario.name,
                "--report",
                str(quickstart_report),
            ],
            check=True,
            cwd=temporary,
        )
        if not quickstart_scenario.is_file() or not quickstart_report.is_file():
            raise SystemExit(
                f"Installed HookStorm quickstart did not create its files for {distribution.name}"
            )
        subprocess.run(
            [
                str(python),
                "-c",
                (
                    "import sys; "
                    "from hookstorm.config import load_scenario; "
                    "scenario = load_scenario(sys.argv[1]); "
                    "assert scenario['delivery']['signature'] == 'none'; "
                    "assert len(scenario['events']) == 1"
                ),
                str(quickstart_scenario),
            ],
            check=True,
            cwd=temporary,
        )

        # Exercise the report-only demo command as a separate installed CLI path.
        demo_report = Path(temporary) / "demo-report.json"
        subprocess.run(
            [
                str(cli),
                "demo",
                "--format",
                "json",
                "--output",
                str(demo_report),
            ],
            check=True,
            cwd=temporary,
        )
        if not demo_report.is_file():
            raise SystemExit(
                f"Installed HookStorm demo did not create its report for {distribution.name}"
            )
        subprocess.run(
            [
                str(python),
                "-c",
                (
                    "import json, sys; "
                    "report = json.loads(open(sys.argv[1], encoding='utf-8').read()); "
                    "summary = report['summary']; "
                    "assert summary['success'] is True; "
                    "assert summary['passed'] == 2; "
                    "assert summary['total_deliveries'] == 2; "
                    "assert summary['attempts'] == 4"
                ),
                str(demo_report),
            ],
            check=True,
            cwd=temporary,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install HookStorm distributions and smoke-test the installed CLI."
    )
    parser.add_argument(
        "distribution",
        nargs="?",
        help="wheel or source archive to install (defaults to the sole wheel in dist/)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="smoke-test exactly one wheel and one source distribution from dist/",
    )
    args = parser.parse_args(argv)

    project_root = Path(__file__).resolve().parents[1]
    distributions = _distribution_paths(
        args.distribution,
        project_root,
        include_all=args.all,
    )
    for distribution in distributions:
        print(f"Smoke-testing {distribution.name}")
        _smoke_distribution(distribution)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
