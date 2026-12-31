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

## ADR-005 · Accepted · Explicit machine and actor scope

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

## ADR-008 · Accepted · Verify the publisher before local approval

**Problem.** ADR-007 establishes operator consent. A substituted tag could still be signed locally. A checksum beside an unsigned download shares the same distribution boundary.

**Decision.** The protected main release job signs a versioned manifest using a short-lived workflow identity. Pin the trusted issuer, repository, release workflow and main ref independently of the downloaded files. Bind the release version, source commit, platform, roles, registry manifest digests, image configuration digests and model hashes. Publish the signed bundle only after the eight checks and image validation. Branch builds retain dev- tags and cannot satisfy official policy.

The host verifier checks the signature and bundled evidence, schema, exact release and selected platform before trusting metadata. Fetch by digest and compare the local content IDs with the signed configurations. Record the manifest digest and provenance per role in the local catalog. Reject mixed versions, unknown roles and silent downgrades. Proprietary slicers, private models and source builds retain a clearly labeled local path with separate operator approval. Never silently convert a failed official verification into a local approval.

**Cost and recovery.** Maintain pinned trust roots, rotation tests and offline evidence. Stage the complete set before atomic replacement. Keep the previous approved set and bundle for deliberate, audited recovery while idle. Test tampering, identity mismatch and replay using fixtures before a nonpublishing rehearsal.

## ADR-009 · Accepted · Keep executable files outside mutable state

**Problem.** A writable checkout lets the web process alter code later executed by an operator. Making only the container root read-only leaves writable bind mounts exposed.

**Decision.** Run packaged code from a read-only image with no checkout mount. Inventory every read and write. Keep host launchers, Compose files, environment, keys and backups outside runtime data. Give each service only the named state directories it needs. Separate jobs, preferences, policy, calibration, evidence and transient scratch. Disable import and execution from writable paths, including presets and job directories. Keep credentials read-only and service-specific.

**Cost and recovery.** After R41, quiesce writers while idle, snapshot files and SQLite consistently, migrate a copy, check ownership, schema and content, then switch mounts as a unit. Preserve the original until validation succeeds. On interruption discard the incomplete migration and restore the matched code and data snapshot. Test fresh setup, existing jobs, approvals, refused writes and restart. Reconcile any intervening writes before restoring a previous snapshot.

## ADR-010 · Accepted · Use a dedicated execution account and engine

**Problem.** The broker currently controls the host daemon. A command allowlist reduces caller authority but leaves a compromised broker with host-wide privileges.

**Decision.** Run a dedicated rootless engine under a separate unprivileged account. Its host permissions cover only approved inputs, scoped work areas and its own runtime. Exclude host Docker group membership, operator home, signer, unrelated services and deployment files. Keep the fixed Unix protocol and validated file copies. Expose the private engine endpoint only to the broker at runtime. Pin the endpoint and deny host socket fallback. Run the connector and workers in this domain. Preserve network isolation for computation and restrict connector access to the configured printer.

**Cost and recovery.** Preflight user namespaces, UID mapping, cgroup limits, storage and connector reachability. Exercise real slicing and model loading on DEV. If unsupported, report unavailable and retain read-only diagnostics. Stop while idle and restore the prior installation from R41 only through a deliberate host operation. Never run competing connectors. Residual risk includes misuse of the dedicated account and its readable data.

## ADR-011 · Accepted · Use fresh work evidence for readiness

**Problem.** An installed model and a running process can coexist with stalled inference. Launching a new inference on every health request wastes resources and distorts the result.

**Decision.** Extend ADR-003 with a bounded in-memory record per service. Track expected activity, revision, instance generation, job identity when relevant, last successful completion, interval and a fixed reason code. Use monotonic receipt times and discard prior generations after restart. During active monitoring require completed observations, not just heartbeats. Expire after three missed expected intervals. For idle workers use a bounded local startup or self-test result tied to this instance. Display idle separately from observed processing. Disabled optional services do not block readiness.

Settings shows the affected component, age and recovery action. The header summarizes the worst required or enabled state. Missing evidence starts unknown. A hard failure degrades immediately. Fresh matching evidence clears stale state. Keep frames, prompts, private paths and credentials out of diagnostics. Health reads never change printer policy or trigger recovery.

**Cost and recovery.** Test delayed, stalled, disabled and restarted workers with a fake clock. R42 uses the same evidence for candidate promotion, plus a separate idle check. On timeout keep the previous version or restore it only after confirmed idle. Unknown printer state blocks disruptive recovery. Preserve basic diagnostics if the collector fails.

## ADR-012 · Accepted · Resolve printer identity and hardware at the point of use

**Context.** ADR-005 needs an implementation contract for [1.5.0](release-1.5.md). A display name, address or selected tab can change during a job. A valid material preset alone cannot establish hardware compatibility.

**Decision.** Assign a stable, opaque printer ID. Store revisioned, nonsecret settings by ID. Resolve endpoints and credentials through operator-approved bindings. Keep selection local to a session. Never infer a destination from mutable global state. Tag each observation with printer, instance generation and job identity. Route broker calls through an allowlisted binding per printer. Keep the worker engine shared and restrict mounts and connector access to the resolved printer.

Persist the effective machine, process, slot materials, nozzle, filament, plate and preset digests alongside the artifact hash. Bind each single-use approval to actor, action, printer, binding revision, job, artifact, configuration and calibration revisions. Recheck under the printer lock before dispatch. Reject stale targets or evidence and never retry an uncertain physical write automatically.

**Alternatives and cost.** One global selector races simultaneous sessions. A full stack per printer duplicates maintenance and splits history. Scoped state in one installation adds migration, per-device locks and resource scheduling. Keep the shared broker and its failure domain explicit. Block fleet-wide changes on any uncertain idle state.

**Recovery and evidence.** Use verified copies and an idempotent migration journal. Retain the original single-printer snapshot and reconcile new history before reverting. Require the two-device tests in the release plan for ASR-07, ASR-13 and ASR-14.

## ADR-013 · Accepted · Register prepared printer destinations through Core

**Context.** The operator wants browser setup after the first Compose launch. ADR-006 required offline calibration import. ADR-012 considered a shared broker. The application still uses process-local job paths and device configuration.

**Decision.** Use one isolated LAN process and broker per approved origin, with a shared read-only destination inventory and bounded fleet summaries. The operator provisions and approves each trust domain before onboarding. The broker starts only a packaged Compose project on the pinned rootless engine with the signed connector ID. The registration interface cannot choose URLs, images or mounts. The browser never receives engine credentials.

For managed Core only, extend ADR-006 with a one-time receiver. Require two recent live captures, physical confirmation, an idle printer and an independently verified binding. Only the receiver can create the first reference set. The connector reads it without write access. Keep offline import for manual installations. Neither flow grants permission to start a print.

**Cost, alternatives and recovery.** Per-printer processes consume more memory than a shared process. They isolate existing global state and keep each session on one authenticated destination. Switching a global URL would allow in-flight calls to move to another printer. A privileged web installer would violate ADR-010. On failure preserve the original installation. Disable the destination, restore its matching state and reverify before enabling it. Test disconnects, wrong targets, concurrent jobs, lock contention and interrupted initialization using fixtures. Covers ASR-07, ASR-13 through ASR-15.

## ADR-014 · Accepted · One Core launch and shared setup checks

**Context.** ADR-006 and ADR-013 preserve operator control. The current setup path repeats known configuration and leaves installation failures for the operator to interpret. The [1.6 plan](release-1.6.md) targets ASR-15 through ASR-17.

**Decision.** Package one versioned Compose entry point per approved destination. Resolve only approved inputs. Keep host trust establishment outside the UI. A shared read-only browser module consuming authenticated application endpoints derives required steps from registration, hardware, calibration and component evidence. The wizard and Settings use the same result and the same authenticated action handlers. Checks return a stable code, state, required flag, freshness, owner and an allowlisted action identifier. No arbitrary command, endpoint or raw diagnostic enters the browser.

Persist only a versioned progress hint and existing operator choices. Map older step indices to the first unmet requirement. Invalidate stale progress on binding changes. Never persist a fresh check, confirmation or live image as progress. Make retries idempotent and reconcile uncertain outcomes before retry. The optional module panel cannot grant itself image trust or disable existing monitoring.

**Alternatives and cost.** A privileged all-in-one installer removes prerequisites at the cost of host authority. A second setup-only configuration store drifts from Settings. Shared checks require explicit migration tests and maintenance of a packaged deployment definition.

**Recovery and evidence.** Retain manual installation and the previous compatible project definition. Restore paired application and state snapshots while idle. See the [verification matrix](verification-1.6.md) for launch, interruption, stale evidence and component failure checks. Include a keyboard-only walkthrough in release review.

## ADR-015 · Accepted · Scoped chat access and separate human execution

**Context.** ADR-005 and ADR-012 require unambiguous ownership. A shared conversation can refer to jobs on different installations. A selected tab, prompt or filename cannot convey authority. Covers ASR-07, ASR-18 and ASR-19.

**Decision.** Add an optional authenticated MCP adapter using the existing application contracts. Each destination authorizes its own client grant. The adapter combines only authorized summaries and has no direct printer or engine access. Use an established authenticated client flow with a one-use, expiring pairing challenge confirmed in Settings. The adapter runs locally over stdio. It connects only to operator-configured HTTPS origins with certificate checks and redirects disabled. Each destination gets a separate random verifier. Only its digest appears in the private pairing file. Studio exchanges the verifier once and retains only a token digest. Credentials stay in memory. Restart, revocation, expiry and changed registration invalidate access. Default to read access. Require a separately granted preparation scope for slicing and staging. Check scope at dispatch and again at the destination. Refuse ambiguous targets, stale grants and automatic fallback.

A review reference locates work only. The authenticated dashboard reloads authoritative evidence and retains separate transfer and start approvals. Tie operator, client, grant revision, destination binding, job, hardware and artifact to the review. Recheck before each action. Require a fresh review after revocation or a changed binding. Keep sanitized outcomes and request IDs for reconciliation. Never log credentials, prompts or camera content.

**Alternatives and cost.** Direct connector access would bypass destination policy. Shared long-lived credentials prevent independent revocation. Per-destination grants require pairing, expiry, revocation and explicit reconciliation after interrupted requests.

**Recovery and evidence.** Disable the adapter, invalidate grants and pending reviews, and retain the existing single-printer path. Restores start with chat access disabled. The [verification matrix](verification-1.6.md) covers isolation, revocation, duplicate requests, disconnected peers and simulated human approval boundaries.
