# Architecture and delivery

[Requirements](ASR.md) · [Decisions](ADR.md) · [C4 models](C4.md) · [Ordered backlog](backlog.md) · [Contributor contract](../../AGENTS.md)

Slice Studio is a human-supervised print workstation. A chat client may prepare and preview work. A person reviews the exact job, material and machine, and separately authorizes transfer and start. Neither a successful check nor a model recommendation grants that authority.

## Reading and changing the design

1. Pick a work ID from the backlog. Check its predecessors and GitHub issue. A merged prerequisite needs passing checks on the integrated revision before dependent deployment.
2. Map the change to an ASR and a C4 element. For new trust boundaries, irreversible state, process changes or compatibility breaks, propose an ADR first. Include alternatives, costs, rollback and test evidence. Preserve superseded decisions with a link to their replacement.
3. Implement a vertical slice with an observable acceptance test. Review the affected diagrams and security assumptions. Link the issue, decision and exact tested revision in the PR.
4. Treat the backlog as the versioned plan and GitHub as the execution record. New items go after their prerequisites. Only a published release establishes availability.

## Transition

The current architecture uses one dashboard worker and local files. 1.1 adds an embedded preferences store and read-only diagnostics. 1.2 uses those contracts for interactive setup. 1.3 introduces the restricted component manager before enabling installation buttons. 1.4 adds reversible lifecycle operations. 1.5 makes machine identity explicit across persistent records before supporting concurrent printers. 1.6 adds a constrained chat adapter. Proposed containers in the target model are not running services.

Repository automation uses a portable Git hook, a Codex skill and the existing CI jobs. A new privileged plugin would duplicate GitHub CLI and the existing printer integrations. Introduce a plugin only after a separate boundary and authorization review.
