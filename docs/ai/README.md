# HookStorm AI Development Kit

This directory provides a compact, durable context pack for AI coding assistants.

## Required reading order

1. AGENTS.md — safety, compatibility, scope and implementation constraints.
2. docs/ROADMAP.md — the only source of truth for active phase and priorities.
3. docs/architecture.md — current modules and security boundaries.
4. CURRENT_TASK.md — the next bounded engineering focus; refresh it when priorities change.
5. DEVELOPMENT_WORKFLOW.md — how to plan, change, test and report work.
6. Relevant source files, tests and domain documents.

## Source-of-truth hierarchy

- AGENTS.md governs engineering and safety rules.
- docs/ROADMAP.md governs phase order and product priorities.
- Domain specifications govern their own bounded subjects.
- This directory is an index and working aid. It must not duplicate or override authoritative requirements.

Never infer that a task is complete from a plan, checklist, source-code inspection or local-only test. Record exactly what was implemented and what was verified.

## Working agreement

- Prefer one small, reviewable change over broad rewrites.
- Preserve the single Python execution core and all existing safety boundaries.
- Inspect the active branch and current GitHub work before starting.
- Do not duplicate an existing issue or open pull request.
- Do not publish packages, releases, contact users, enable external integrations or change repository settings without explicit authorization.
- When context is missing, inspect the repository rather than inventing implementation details.
