# AI-Assisted Development Workflow

## Before changing code

1. Confirm repository, active branch, branch head and latest main commit.
2. Read AGENTS.md, the current docs/ROADMAP.md phase and docs/architecture.md.
3. Check open issues and pull requests for overlapping work.
4. Read the relevant source, tests, configuration/schema contracts and downstream consumers.
5. State the problem, intended behavior, non-goals, compatibility risks and acceptance criteria.
6. For non-trivial work, write a short implementation plan before editing.

## Change discipline

- Work on a dedicated branch; do not commit directly to main.
- Keep changes small and focused. Avoid unrelated formatting churn and giant rewrites.
- Add regression tests for bug fixes and tests for new behavior.
- Cover boundaries and failure paths, including concurrency/cancellation where relevant.
- Update user documentation and the roadmap execution log only when evidence supports the update.
- Never silently drop unknown configuration fields or change a public contract without a deliberate migration/versioning plan.

## Verification sequence

Run the narrowest relevant tests first, then the repository gates available in the environment:

~~~bash
python -m pip install -e '.[dev]'
ruff check .
pytest
python -m build --sdist --wheel
python -m twine check dist/*
python scripts/smoke_wheel.py --all
~~~

Some checks require optional dependencies, platform-specific runners or network-enabled CI. Do not claim they passed unless their actual output or a successful CI run is available. If a command cannot be run, report it as not run and explain why.

## Review before commit/PR

- Inspect the complete diff and changed-file list.
- Check for secrets, payloads, customer data, generated artifacts and unrelated changes.
- Confirm safety invariants and backwards compatibility.
- Confirm documentation matches implemented behavior.
- Report exact test commands, results, skipped checks and unresolved risks.
- Prefer a pull request with a concise summary and acceptance checklist for review.

## Status vocabulary

Use these terms precisely:

- Planned: described, not implemented.
- Implemented: code exists; verification may be incomplete.
- Tested locally: named tests ran successfully in a local environment.
- CI-verified: named GitHub Actions checks passed for the exact commit.
- Released: a published release exists and is linked.

These statuses are not interchangeable.
