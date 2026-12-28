# Slice Studio 9.1.0 · local review

Prepared on December 28, 2026. These are local observations from the publication candidate. GitHub Actions and the SonarQube Cloud quality gate have not run for this candidate.

| Check | Result | Scope |
| --- | --- | --- |
| pytest | 12 passed | Linux, Python 3.12. Synthetic model, checksum, session, origin, replay identity, frame retention, staging, delete and reprint tests |
| Node test runner | 4 passed | Status, lineage, restage requirements and printer-only history |
| Browser smoke test | Passed | Chromium with mocked API responses at mobile and desktop sizes. Checked replay and the disabled-to-enabled reprint transition |
| Python line coverage | 25.89% overall | 947 of 3,658 measured statements. Jobs API 42%, preview module 79% |
| JavaScript line coverage | 24 of 174 lines | Node unit tests for the Jobs module. Browser exercise excluded |
| Ruff | Blocking checks passed | 11 functions over the configured complexity threshold of 15. Review the Jobs and staging route installers first |
| Bandit | 0 high, 0 medium, 33 low | Runtime Python source and extensionless slicer. Two documented B108 exclusions for Docker tmpfs arguments |
| Gitleaks | No matches | Local source directory scanned with redaction enabled |
| Dependency audit | **Open finding** | pip-audit checked 59 resolved packages in a combined Python 3.12 environment. CI resolves each runtime separately on Linux |
| Actionlint | Passed | All seven workflow definitions. This validates workflow syntax and references, not hosted execution |

## Initial dependency finding

The audit reported [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) against Pillow 13.0.0 in the optional image-processing dependencies. The advisory covers integer operations in ImageMath. The reviewed source has no direct call to ImageMath. This observation does not rule out indirect exposure. The audit returned no fixed version at review time. Keep the advisory visible, review the dependency before deployment and retest when a fix is available. The first hosted run reproduced the finding. The connector and vision requirements now pin the [upstream fix](https://github.com/python-pillow/Pillow/pull/10641) by commit and digest until a fixed wheel is available. CI passes every resolved version to OSV and fails on skipped dependencies. Check the latest workflow results separately from this snapshot.

## Before publishing or deploying

- Review the staged source, original CC0 dedication, AI attribution and bundled Three.js notice.
- Configure the [Sonar secret and analysis method](../SECURITY.md). Public project metadata showed zero analyses and no gate result at review time.
- Run the hosted workflows and inspect the reports. CodeQL, OWASP ZAP, Sonar analysis and Docker builds were not executed locally. The local Docker daemon was unavailable.
- Verify the public installation with your own vendor profiles and equipment. No physical print, printer upload or camera calibration was performed for this review. The printer screen still needs a visual check on the next supervised upload.
- The public distribution uses configurable endpoints and example slots. It excludes private runtime state, prior print exceptions, host-specific service orchestration, third-party model weights and calibration files.
