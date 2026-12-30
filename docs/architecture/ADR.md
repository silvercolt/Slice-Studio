# Architecture decision records

Accepted decisions govern new work. Proposed decisions require validation before activation. IDs are permanent.

## ADR-001 · Accepted · Modular monolith first

**Context.** A single trusted operator runs the dashboard. Jobs and approvals already share local state. Independent network services for every settings category would add setup and failure modes.

**Decision.** Keep one Flask application and worker. Separate HTTP validation, application logic, persistence and UI by feature. Inject the private directory and read-only evidence sources. Keep browser modules small and use existing API and CSRF helpers. Preserve existing component processes and interfaces.

**Consequences.** A failed optional adapter can be isolated without operating a service registry. CPU-heavy work stays out of requests. Revisit when multi-host deployments require independent scaling. Roll back by redeploying the previous dashboard and matching connector. Covers ASR-01, 03, 05.

## ADR-002 · Accepted · SQLite for preferences

**Context.** Environment variables require restarts. Rewriting the checkout or importing all environment variables would expose credentials and introduce conflicting owners.

**Decision.** Use a schema-versioned SQLite file under the private dashboard monitor directory. Use one connection per operation, a bounded lock wait, a transaction for initialization, explicit allowed types and stale-write protection. Import a minimal nonsecret installation baseline once. Runtime security, endpoint and device configuration stay host-owned. Keep calibration, policy files, job history, slots, credentials and evidence in their existing stores. No second authority for pause policy.

**Consequences.** No new daemon or service port. A local writable filesystem is required. Disposable demo data follows the container lifetime. Reject incompatible schemas without reset. Stop while idle and back up the directory before upgrades. Older versions ignore the database. Revisit before multiple writers on shared network storage. Covers ASR-01, 02, 04.

## ADR-003 · Accepted · Evidence-based diagnostics

**Context.** Listing a container or loading a page does not prove hardware readiness. Active tests can move equipment or compete with supervision.

**Decision.** Present independent observations with scope and next actions. Reuse read-only telemetry and file or configuration checks. Never infer connector readiness from API reachability or score detector readiness from a flag. Treat absent evidence explicitly. Provide manual refresh. No shell, user-provided target, credentials or print controls in health APIs.

**Consequences.** Some checks remain unverified until a later supervised feature supplies reliable evidence. Remove a faulty probe independently. Covers ASR-03, 04.

## ADR-004 · Accepted · Restricted component management

**Context.** The current trusted LAN dashboard has host Docker socket privileges. Installing arbitrary images from the browser would extend that risk.

**Decision.** Before enabling installation, introduce a separate least-privilege broker with a signed compatible catalog, digest checks, fixed actions, audited requests, idle lock and rollback. Move Docker access behind it. Compare with continuing manual Compose and reject a generic socket proxy.

**Consequences.** Keep manual provisioning until denial tests pass for arbitrary mounts, images and commands. Retain an offline Compose recovery path. Covers ASR-06, 08.

## ADR-005 · Proposed · Explicit machine and actor scope

**Context.** Current global settings assume one Plus4. Chat can delegate preparation but cannot inspect the bed.

**Decision.** Scope profiles, calibration, queue, approval tokens and adapter permissions by machine before concurrency. Make chat read-only by default. Require separate authorization for writes and human confirmation for hardware actions.

**Consequences.** Migrate existing records to a verified default device before enabling another. Block ambiguous or stale requests. Keep single-device mode as rollback until round-trip migration tests pass. Covers ASR-04, 07.

## ADR-006 · Accepted · Resumable setup without device authority

**Context.** A browser can close between steps. Persisting live frames, credentials or approvals alongside progress could incorrectly carry a decision to a different camera or deployment.

**Decision.** W21 adds a single revisioned setup row to schema 1. Store only route, image source, step and lifecycle state. Keep existing preferences intact. W22 probes only server-configured origins on request with redirects disabled, time and response limits and operator identity checks. W23 previews full-resolution frames in browser memory. Export a private pair only after explicit review. The offline connector validates both files again and creates initial references only. The browser never changes active calibration.

**Trade-offs.** A separate host handoff is required until the restricted broker exists. Reject automatic reference replacement and browser-supplied URLs. Progress is installation-wide. Operators must recheck live evidence after a restart. An older 1.1 dashboard ignores the additive table. Preserve the prior checkout and calibration directory for rollback. Covers ASR-01 through ASR-05.

## ADR-007 · Accepted · Local trust and a narrow execution boundary

**Context.** M31 and M32 implement ADR-004 and ASR-06. A daemon proxy with endpoint filtering still accepts dangerous container parameters. A signed tag can also change underneath a running installation.

**Decision.** Only the broker service in the Compose deployment receives the host daemon socket. Share a private Unix socket with the LAN service. Use fixed verbs, never a generic execution endpoint. The broker runs its packaged code, with no writable source checkout. Copy validated jobs through a broker-owned scratch area. Workers use fixed commands, resource limits and local content IDs. Preserve the connector's independent approval and safety checks.

The operator is the trust authority for a private installation, including the proprietary local slicer. Pin the locally reviewed images by content ID in a version-specific Ed25519 catalog. Keep signing material outside the checkout and outside both running services. This is a local approval, not publisher provenance. No browser keys or user-selected image names. Verify the signature, version and component set before use. Model bytes require an independent SHA-256 check. Separate acquisition from activation and deny installs on busy or unknown equipment. Audit actions without recording inputs, credentials, prompts or job data.

**Consequences.** The broker remains a privileged trusted component. Protect the Linux host, signing directory and operator account. The manual native operator workflow remains host-managed. A new image requires renewed local trust. Keep the previous immutable image and version-specific catalog for manual recovery. Stop while idle and restore matching deployment files and images. No automatic update, removal or hardware control is added. Validate denied requests, altered catalogs, interrupted downloads, container mounts and real DEV connectivity before promotion.
