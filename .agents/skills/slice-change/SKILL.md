---
name: slice-change
description: Plan, implement and validate a Slice Studio backlog increment, including architecture impact, DEV promotion and PR checks. Use for code, configuration and release engineering in this repository.
---

1. Read the root AGENTS.md and docs/architecture/README.md. Find the backlog ID and identify its prerequisite and acceptance evidence. If a new decision is needed, record it before editing runtime code.
2. Trace the affected C4 boundary and ASR failure case. Reproduce it with a disposable fixture. Preserve physical approvals and existing operator state.
3. Complete the privacy check below before every commit and public update.
4. Implement the smallest testable increment and update the matching guide. Run the repository checks and record the exact Git revision.
5. For a requested push, validate that revision in isolated DEV, then live DEV when idle. Use the existing maintainer integration. Never copy private configuration into a public checkout. If access is unavailable, report the unverified stage.
6. Report the PR checks, remaining review, rollback and publication status separately. Revalidate after every fix.

## GitHub access

Use dedicated GitHub CLI commands first, including `gh pr`, `gh issue`, `gh run` and `gh workflow`. Use `gh api` only when a dedicated command cannot perform the operation. Do not use browser automation for GitHub.

## Privacy check before every commit and public update

- Inspect the full staged diff with `git diff --cached` and the file list with `git diff --cached --name-status`. Review source, comments, examples, fixtures, configuration, generated files and filenames. Inspect screenshots, image metadata and binary attachments separately. Check the proposed commit message too.
- Remove credentials, private keys, tokens, personal details, private network addresses, hostnames, account names, local paths, device identifiers, installed hardware details, private settings and deployment evidence. Use fictional fixtures, reserved example domains and generic descriptions such as “validated in development”. Keep private overrides and match lists outside the repository.
- Scan staged content for secrets using `gitleaks git --pre-commit --staged --redact` or an equivalent local redacting scanner. Check for environment identifiers separately, since secret scanners can miss them. Stop if a check fails or cannot run. Scrub or unstage affected files, stage the corrected content and repeat the review and scan before committing.
- Before pushing, review the complete branch diff and outgoing commit messages. Apply the same checks to PR titles, descriptions, review comments, issues, release notes, logs and artifacts before sharing them. Report only sanitized results. If a secret was exposed, stop publication, notify the owner privately and arrange revocation or rotation. A corrective commit leaves prior history accessible.
