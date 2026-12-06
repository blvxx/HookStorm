# GitHub Copilot repository instructions

Read these files before making changes:

- [AGENTS.md](../AGENTS.md) — project-wide AI agent rules; authoritative.
- [docs/ROADMAP.md](../docs/ROADMAP.md) — product direction, active phase, and acceptance criteria.
- [docs/architecture.md](../docs/architecture.md) — architecture and security boundaries.
- [CONTRIBUTING.md](../CONTRIBUTING.md) — test and contribution requirements.

Current phase: **Phase 1 — Core hardening**. Keep the Python core as the only execution engine. Do not weaken loopback defaults, explicit remote opt-ins, DNS pinning, replay safeguards, or privacy filtering. New behavior requires tests and compatibility analysis. Do not mark planned work as implemented or tested without evidence.
