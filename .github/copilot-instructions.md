# GitHub Copilot repository instructions

Read these files before making changes:

- AGENTS.md — mandatory project-wide engineering and safety rules.
- docs/ROADMAP.md — authoritative product direction, active phase and acceptance criteria.
- docs/architecture.md — current architecture and security boundaries.
- CONTRIBUTING.md — contribution and verification workflow.

Determine the current phase from the roadmap every time; never rely on a phase label copied into an assistant-specific instruction file. Keep the Python core as the only execution engine. Preserve loopback defaults, explicit remote opt-ins, DNS pinning, replay safeguards, privacy filtering and backwards compatibility. New behavior requires tests and compatibility analysis. Do not claim a task is complete without verification evidence.
