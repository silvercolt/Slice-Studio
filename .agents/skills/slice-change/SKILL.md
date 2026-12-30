---
name: slice-change
description: Plan, implement and validate a Slice Studio backlog increment, including architecture impact, DEV promotion and PR checks. Use for code, configuration and release engineering in this repository.
---

1. Read the root AGENTS.md and docs/architecture/README.md. Find the backlog ID and identify its prerequisite and acceptance evidence. If a new decision is needed, record it before editing runtime code.
2. Trace the affected C4 boundary and ASR failure case. Reproduce it with a disposable fixture. Preserve physical approvals and existing operator state.
3. Implement the smallest testable increment and update the matching guide. Run the repository checks and record the exact Git revision.
4. For a requested push, validate that revision in isolated DEV, then live DEV when idle. Use the existing maintainer integration. Never copy private configuration into a public checkout. If access is unavailable, report the unverified stage.
5. Report the PR checks, remaining review, rollback and publication status separately. Revalidate after every fix.
