# Slice Studio engineering contract

Read [the architecture](docs/architecture/README.md) and select the relevant [work item](docs/architecture/backlog.md). Keep changes focused and traceable. Use the repository skill `slice-change` for the delivery workflow.

- Prefer cohesive feature modules with explicit dependencies. Keep HTTP, storage, device adapters and rendering separate. Reuse the existing authenticated API helpers. No shell interpolation, user-selected Docker targets, browser secrets, committed evidence or raw exceptions in responses.
- Use Python 3.12-compatible dashboard code, Ruff formatting and complexity at most 15. Respect the separate connector and inference runtimes. Use native ES modules, semantic HTML, keyboard navigation and safe DOM text. Keep new runtime files in both Docker build allowlists.
- Give state changes a schema, validation, failure behavior and recovery path. Document operator-facing changes and preserve existing jobs and approval boundaries. A successful test never authorizes a physical action.
- Test successful behavior and realistic failures. Use offline fixtures for machine actions. Do not relax coverage, security, dependency pins or quality gates to obtain a pass.
- Run `python tools/architecture.py`, `python deploy/release.py`, lint and the tests in [development](docs/DEVELOPMENT.md). On the maintainer workstation retain the private pre-push hook and validate the exact committed revision on the designated live DEV host before each push. Test isolated first. Require idle state, verified recovery and healthy deployment. Stop on drift or failure.
- Use a focused PR. Include work IDs, design impact, tests, migration, risks and rollback. Check all eight workflows and Sonar findings, then run Release with the branch selected and publishing disabled. Respect review and release authorization. No token or machine-specific configuration belongs in the repository.
