# Architecturally significant requirements

Each scenario has a measurable response and a verification method. The release in parentheses is the first planned enforcement point. Later releases inherit earlier constraints.

| ID | Stimulus and environment | Required response and evidence |
| --- | --- | --- |
| ASR-01 | A user opens settings over an untrusted session or submits a cross-origin mutation (1.1) | Reject without a write. Exercise the real session, origin and CSRF handlers. No host secrets, private paths, raw exceptions or arbitrary URLs in diagnostics. |
| ASR-02 | A 1.0 installation upgrades twice or restarts during configuration (1.1) | Transactionally initialize one schema and one baseline. Preserve operator choices on repeat. Reject future schemas and invalid values. Verify restart, rollback and unchanged legacy data using disposable fixtures. |
| ASR-03 | Camera, printer or optional detection is unavailable (1.1) | Render independent status, evidence and next action. Unknown, disabled and stale data never claim readiness. One failed source must not prevent editing preferences. Probe only existing trusted interfaces, with bounded waits and no machine commands. |
| ASR-04 | A human selects Settings, runs setup or receives AI advice (all) | Zero implicit uploads, starts or policy changes. Keep confirmation on policy changes and independent job, bed and spool approvals. Assert request history and test cancellation. |
| ASR-05 | An operator uses a keyboard or 390 px viewport (1.1) | Reach both gear entries, save or recover from an error and leave without losing the current job. Test accessible names, dismissal and readable controls in Chromium. |
| ASR-06 | A component is installed, upgraded or rolled back (1.3–1.4) | Allow only manifest-listed, verified images and bounded operations. Reject arbitrary Docker commands and defer disruptive operations while busy or unknown. Test failed install, incompatible versions and rollback before real deployment. |
| ASR-07 | Two printers or chat clients refer to the same job name (1.5–1.6) | Bind job, history, approval and evidence to stable printer and job IDs. Reject stale or mismatched targets. Test simultaneous sessions and replay attempts on fixtures. |
| ASR-08 | A revision is promoted (all) | Require an idle, healthy DEV deployment of that SHA before maintainer push, meaningful branch-inclusive coverage above 80% per language, zero open smells and security A on integrated main. Require eight successful workflows and a nonpublishing release verification for the exact candidate. No production publish from this process. |
