# Security and review

## Reporting

Use the repository’s private vulnerability reporting feature if enabled, or contact the maintainer privately. Include the release, affected component, impact and a sanitized reproduction with synthetic input. Keep IP addresses, printer credentials, session URLs, camera frames, job files and grant data out of public issues.

## Trust boundaries

Slice Studio is a single-operator application for a trusted Linux host. Run it on loopback or a restricted network with TLS. Keep the printer, Docker socket and connector private. A dashboard account can control physical equipment. The service account’s access to Docker is privileged. Use a dedicated host or VM, an unprivileged service user and host firewall rules.

- The loopback launcher makes a temporary session key. Keep its URL private. The LAN wrapper uses a password hash, network and Host checks, HTTPS, an API header and POST origin checks.
- A G-code digest identifies file contents. It does not prove that a toolpath is appropriate for the machine. Review the preview, machine and spool settings and physically check the printer before approval.
- Retain operator confirmation. The review and upload paths are separate from print approval. Never publish staging, approvals, images or calibration data. Monitor alerts can be wrong or delayed.
- Model parsers and container runtimes process untrusted data. Use trusted inputs, maintain dependency patches and run isolated from other sensitive workloads. No scanner can certify a print.
- Delete in Jobs is a recoverable removal from the dashboard. It does not erase source files, detector records or printer files. Backups need the same access controls as the host.
- Detector inference runs locally. Enabling Gmail or browser push may send alert details or photos to third parties. Keep these features off until you have reviewed the destination.

## GitHub and SonarQube Cloud

The project is [silvercolt_Slice-Studio](https://sonarcloud.io/dashboard?id=silvercolt_Slice-Studio) in organization `silvercolt-1`. These are public identifiers. The project starts without a quality result.

1. In [SonarQube Cloud configuration](https://sonarcloud.io/project/configuration?id=silvercolt_Slice-Studio), choose GitHub Actions for CI analysis. If Automatic Analysis is on, turn it off before running the CI scanner to avoid duplicate analysis.
2. Create a SonarQube Cloud token with permission to analyze this project. In [GitHub Actions secrets](https://github.com/silvercolt/Slice-Studio/settings/secrets/actions), add it as `SONAR_TOKEN`. Use a Sonar token here. A GitHub personal access token cannot authorize Sonar analysis.
3. Run the SonarQube Cloud workflow on main after publication. Check the project key, file counts, imported Python XML and JavaScript LCOV coverage and returned quality gate. The scanner waits up to five minutes for the gate. Missing credentials fail the check. Fork and Dependabot PRs skip the secret-bearing job.
4. Keep GitHub code scanning in **advanced setup** for the provided CodeQL workflow. Resolve a conflicting default setup before enabling this workflow. Review the Security tab independently of the workflow badge. Configure required checks after you have seen their exact names and first results.

The workflows use GitHub-hosted runners. Keep production connectivity and printer credentials out of CI. CI tests use temporary files and synthetic models. OWASP ZAP performs a passive baseline against an isolated loopback fixture. Its report covers the unauthenticated web surface. Warnings remain visible and configured failures fail the job. It does not assess authenticated equipment controls or establish OWASP compliance.

## Review policy

Dashboard changes require a session-bound Flask-WTF token in X-CSRFToken. The browser first requests /api/csrf with X-Session and retains the same session cookie for the POST. Keep the exact Origin and same-origin HTTPS Referer intact when proxying. The loopback launcher verifies the session secret. The LAN gateway requires HTTP Basic credentials and uses a secure cookie. Restarting the single worker invalidates existing tokens. Keep cross-origin access disabled. ZAP scans a disposable fixture and cannot validate physical printer readiness.

Review Bandit low-severity findings even when the blocking checks succeed. The code quality workflow enforces the Ruff complexity limit in `pyproject.toml`. Two B108 annotations identify Docker tmpfs mount arguments in the slicers. The paths refer to an isolated container filesystem. Dependency auditing uses OSV for every resolved package version, including upstream development builds. It has no advisory allowlist. If it reports a vulnerable version, inspect the affected path and test a patched release before deployment.

References include [SonarQube Cloud and GitHub Actions](https://docs.sonarsource.com/sonarqube-cloud/advanced-setup/ci-based-analysis/github-actions-for-sonarcloud), [automatic analysis](https://docs.sonarsource.com/sonarqube-cloud/advanced-setup/automatic-analysis), [CodeQL](https://github.com/github/codeql-action) and the [ZAP baseline](https://www.zaproxy.org/docs/docker/baseline-scan/).


## Merge checks

The main branch requires both full CodeQL scans, lint, dependencies, security scans, OWASP, unit tests, Sonar and the four Docker compatibility jobs. The CodeQL workflow checks the raw Python and JavaScript SARIF reports for the entire candidate, including unchanged code. Missing reports, unsuccessful analysis and any finding block the job. Keep job names synchronized with the repository ruleset. GitHub additionally enforces all CodeQL and Code Quality severities. Review security findings before merging. A skipped third-party scan does not establish a clean result.
