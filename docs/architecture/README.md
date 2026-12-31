# Architecture and delivery

[Requirements](ASR.md) · [Decisions](ADR.md) · [C4 models](C4.md) · [Ordered backlog](backlog.md) · [Contributor contract](../../AGENTS.md)

Slice Studio is a human-supervised print workstation. A chat client may prepare and preview work. A person reviews the exact job, material and machine, and separately authorizes transfer and start. Neither a successful check nor a model recommendation grants that authority.

## Reading and changing the design

1. Pick a work ID from the backlog. Check its predecessors and GitHub issue. A merged prerequisite needs passing checks on the integrated revision before dependent deployment.
2. Map the change to an ASR and a C4 element. For new trust boundaries, irreversible state, process changes or compatibility breaks, propose an ADR first. Include alternatives, costs, rollback and test evidence. Preserve superseded decisions with a link to their replacement.
3. Implement a vertical slice with an observable acceptance test. Review the affected diagrams and security assumptions. Link the issue, decision and exact tested revision in the PR.
4. Treat the backlog as the versioned plan and GitHub as the execution record. New items go after their prerequisites. Only a published release establishes availability.

## Next release

The [1.6.0 release plan](release-1.6.md) covers a single prepared Core launch, three-screen onboarding, shared repair actions in Settings and scoped chat access. See ADR-014, ADR-015 and the [candidate verification matrix](verification-1.6.md). The [1.5.0 plan](release-1.5.md) describes the baseline.

## Transition

The current architecture uses one dashboard worker and local files. 1.1 adds an embedded preferences store and read-only diagnostics. 1.2 uses those contracts for interactive setup. 1.3 introduces the restricted component manager before enabling installation buttons. 1.4 prepares reversible lifecycle operations through the sequence below. 1.5 makes machine identity explicit across persistent records before supporting concurrent printers. 1.6 adds a constrained chat adapter. Proposed containers in the target model are not running services.

Repository automation uses a portable Git hook, a Codex skill and the existing CI jobs. A new privileged plugin would duplicate GitHub CLI and the existing printer integrations. Introduce a plugin only after a separate boundary and authorization review.

## 1.5.0 planning

Review the [proposed release plan](release-1.5.md) for printer profiles, concurrent monitoring, safe targeting and recovery. ADR-005 and ADR-012 govern delivery.

## 1.4 implementation order

The accepted design extends ADR-007. The 1.3 operator signature remains local approval. These safeguards merged in PRs #54–#59. Publication is separate.

1. **R41 · [#40](https://github.com/silvercolt/Slice-Studio/issues/40)** establishes a tested recovery point before any change to trust or storage. Include operator-managed key recovery separately from runtime backups.
2. **H41 · [#49](https://github.com/silvercolt/Slice-Studio/issues/49)** defines the verified inventory and trust artifacts that must stay outside writable state.
3. **H42 · [#50](https://github.com/silvercolt/Slice-Studio/issues/50)** separates code, data and credentials so the next execution account can receive a minimal set of mounts.
4. **H43 · [#51](https://github.com/silvercolt/Slice-Studio/issues/51)** moves workloads to a dedicated engine and establishes worker identities for diagnostics.
5. **H44 · [#52](https://github.com/silvercolt/Slice-Studio/issues/52)** binds health to those identities and supplies the readiness contract.
6. **R42 · [#41](https://github.com/silvercolt/Slice-Studio/issues/41)** rehearses promotion and rollback with the same evidence. Keep the existing D51, D52 and C61 dependencies.

Deliver each row as a separate reviewed increment. The order is a promotion sequence. Fixture design may proceed earlier. See the [target deployment diagram](C4.md) and [acceptance criteria](backlog.md).
