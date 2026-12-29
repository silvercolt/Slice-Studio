# SonarQube improvement plan

[← Slice Studio](../README.md) · [Live dashboard](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio) · [Open issues](https://sonarcloud.io/project/issues?id=silvercolt_Slice-Studio) · [Run the tests](DEVELOPMENT.md)

**Target for the entire main branch** — security A, zero vulnerabilities, zero code smells, reliability A, zero bugs and at least 80% combined coverage. Keep maintainability A, review every new hotspot and keep new duplication at or below 3%. These are proposed completion criteria. The current green gate applies to new code.

## Baseline

The figures below are historical. The remediation adds branch-aware Python coverage, merged browser and Node LCOV, request and connector hardening, and hash-checked CI dependencies. See [development and testing](DEVELOPMENT.md#development-and-testing) to reproduce the checks. No quality result is final until the matching main analysis completes.

The Sonar workflow checks both local reports before upload. On main pushes it also compares the latest analysis revision with the GitHub commit before and after reading whole-project measures. Missing, stale or failing metrics stop the workflow and therefore block release validation. This check enforces coverage strictly above 80%, all three A ratings, zero open vulnerabilities, bugs and smells, 100% hotspot review and at most 3% duplication.

SonarQube Cloud analysis of [v1.0.0](https://github.com/silvercolt/Slice-Studio/commit/503110cfb037a12411a6ab9f1e518a539e1f91c943625b71b6150fba87039000), December 28, 2026 (US Central). The [analysis run](https://github.com/silvercolt/Slice-Studio/actions/runs/52422488520) passed. The 64 open findings below are scanner classifications pending engineering review.

| Measure | Whole project | New code | Current gate on new code |
| --- | --- | --- | --- |
| Security | D · 20 vulnerabilities | A | A |
| Reliability | C · 35 bugs | A | A |
| Maintainability | A · 9 smells | A | A |
| Coverage | 21.3% | 96.1% | ≥80% |
| Duplicated lines | 0% | 0% | ≤3% |
| Hotspots reviewed | 100% · none open | 100% | 100% |

A maintainability rating of A still permits smells. Track their count separately. Of 6,720 executable lines, 5,307 were uncovered. Sonar counted only 26 conditions, four uncovered. At a fixed denominator, reaching 80% takes about **3,962 more covered lines or conditions**. Enabling more complete branch measurement will change that estimate. Recalculate after the first milestone.

## Delivery sequence

Use a separate reviewed PR for each row. Split large areas by user action, starting with the paths that can move equipment or expose data. Each PR should link its Sonar findings, include failure and success tests, and record the next main-branch analysis. The suggested owners are roles.

| Order and owner | Scope and change | Evidence before closing |
| --- | --- | --- |
| 1 · Test infrastructure | Compare the Python XML and JS LCOV files with Sonar's file list. Enable Python branch coverage. Collect browser coverage for the real dashboard with source paths mapped to repository files. Merge Node and browser coverage without counting a file twice. | Demonstrate a previously uncovered branch in both reports and Sonar. Fail CI if either report is empty or a core module disappears. Rebaseline overall coverage and retain the 80% new-code gate. |
| 2 · Dashboard and connector | Resolve all six application security findings listed below. Start with session protection and printer-facing operations. | Regression tests demonstrate rejection before any file change, outgoing request or printer action. Verified normal operations still succeed. |
| 3 · Build and release | Resolve all 14 workflow findings below. Review lock changes separately from application changes. | Clean-runner builds succeed, all eight checks pass, and Sonar reports security A with zero vulnerabilities. |
| 4 · UI and runtime | Resolve all 35 reliability findings and nine smells below in small groups. | Verify user-visible outcomes, keyboard access and errors. Reach reliability A, zero bugs and zero smells. |
| 5 · Component maintainers | Run the coverage workstreams below alongside fixes, then close remaining behavior gaps. | Verify ≥80% overall and on new code in two successive main analyses. All safety-critical scenarios must pass regardless of percentage. |
| 6 · Maintainer | Add a required whole-project check after convergence. Query Sonar measures for the analyzed SHA and enforce the targets above, including counts. Keep the existing gate. | A fixture for a stale or missing analysis, a new smell, a dropped rating or coverage below target fails the check. A matching compliant result passes. Include this check in release validation. |

## Finding inventory

These groups account for every open finding in the baseline. Use the rule IDs in the [issue list](https://sonarcloud.io/project/issues?id=silvercolt_Slice-Studio) to locate current lines.

### Security · 20

- **1 critical · Python S4502** — review [Flask request handling](../dashboard/app.py) and the LAN wrapper. Confirm the existing session and origin checks protect every state-changing route, including uploads. Test missing, stale and mismatched credentials on both launch modes. Add framework protection wherever the checks fall short.
- **3 client requests · JS security S7044 and S8476** — centralize allowed API routes in [app.js](../dashboard/static/app.js). Validate identifiers and destinations before dispatch. Test valid job URLs and rejection of unexpected paths or origins.
- **2 local boundaries · Python security S6350 and S8707** — validate allowed argument values in [local inference](../dashboard/v62/local.py) and constrain [calibration output](../connector/calibrate.py) to the intended storage root. Test invalid inputs, links outside that root and safe failures with mocked executors.
- **12 installs · GitHub Actions S8541 and S8544** — six pairs in dependencies, OWASP, quality, security, Sonar and tests. Lock direct and transitive CI dependencies with hashes for each supported interpreter and use verified wheels. Confirm incompatible or altered packages fail installation. Preserve the separate connector compatibility test.
- **2 runner settings · GitHub Actions S2612 and S6506** — replace the [world-writable ZAP report directory](../.github/workflows/owasp.yml) with narrowly scoped write access for the scanner. Enforce HTTPS on the [Gitleaks download](../.github/workflows/security.yml) and redirects while retaining checksum verification. Check that both reports still upload.

### Reliability · 35

- **33 unhandled promises · JS S9383** — 31 in [app.js](../dashboard/static/app.js) and two in [jobs91.js](../dashboard/static/jobs91.js). Await dependent work and handle background failures. Test timeouts, rejected actions and stale replies. Verify the operator sees a useful error and controls recover without duplicate requests.
- **1 numeric comparison · Python S1244** — define the intended precision in [box42.py](../box42.py) and test values on both sides of the limit.
- **1 missing label · Web InputWithoutLabelCheck** — connect the input to an accessible label in [index.html](../dashboard/static/index.html). Assert its accessible name in a browser test.

### Maintainability · 9

- **5 JS S7773** — use `Number.NaN` in path review and tool modeling. Check malformed coordinates cannot become valid geometry.
- **2 JS S8786** — simplify the two expressions in app.js. Test ordinary and long invalid inputs against the intended parsing behavior.
- **2 Web S6850** — provide meaningful initial headings in index.html. Verify headings before data loads and after rendering.

## Coverage that protects users

Use synthetic jobs, recorded telemetry fixtures and a simulated Moonraker service. Never send test actions to a live printer. Mock hardware and network boundaries while exercising real application logic. The percentages are planning checkpoints for **overall** coverage, subject to the new baseline.

| Checkpoint | Largest measured gaps in uncovered lines | Required behavior |
| --- | --- | --- |
| 35% · authorization and transfer | connector/server.py 622, bridge.py 213, dispatch89.py 91, guard89.py 72, LAN wrapper 56 | Exercise valid approval, expiry, checksum mismatch, duplicate start, disconnect and failed upload. Assert the exact action count, target, saved state and visible error. |
| 55% · operator workflow | app.js 1,090, center79.js 189, jobs91.js 151, jobs91.py 103 | Drive the dashboard through import, slice, review, staging, replay and restaging. Check stale responses and reprint eligibility. Verify a rejected operation leaves the last good job intact. |
| 70% · monitoring | vision.py 360, v6monitor.py 291, review66.py 264, stream66.py 177, notify.py 100 | Replay timestamped frames with good, missing and stale evidence. Verify alerts-only operation, pause eligibility, deduplication, recovery and unavailable LLM behavior. |
| ≥80% · slicing and recovery | multi88.py 198, toolmodel66.js 122, graph86.py 105, pathreview66.js 99, box42.py 99 plus remaining gaps | Check tool mappings, material limits, corrupt projects, invalid paths, layer previews, interrupted writes and restart recovery. Compare expected artifacts and persisted state. |

For each critical scenario, deliberately change the guarded decision in a local test copy and confirm the test fails. Restore the code before review. A test that merely imports a module or confirms a mock was called is insufficient.

## Track progress

After each merge, compare [main measures](https://sonarcloud.io/component_measures?id=silvercolt_Slice-Studio) and [analysis history](https://sonarcloud.io/project/activity?id=silvercolt_Slice-Studio) with the previous SHA. Record the SHA, open counts by severity, overall and new coverage, lines and conditions covered, and newly protected behaviors. Require an explanation for any drop. Keep an interim check informational until the existing backlog meets the target.

Do not lower thresholds, exclude first-party files or suppress rules to improve a score. For a genuine false positive, attach the relevant control, regression test and independent review to the Sonar finding. Recheck the result on main before closing the work.
