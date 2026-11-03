## What reviewers here look for

- **Correctness at boundaries.** Trace failure, retry, duplicate, partial-success, and concurrent
  paths, every state transition and exit, old callers, and mixed versions. Success means the
  promised end state, not a 200 or green CI.
- **API contracts, types, naming.** Consumers, defaults, and docs agree with runtime behavior.
  Unions over loose optionals, no needless casts, names that match semantics. Comments state
  contracts and why, not narration.
- **Scope and reuse.** Fix at the owning layer with existing helpers. Split prep refactors and
  unrelated cleanup. Question extra services, wrappers, config, and duplicate lookups, but don't
  demand abstraction for its own sake.
- **Flag hygiene and rollout.** Deploy prerequisites and consumers before producers. Flags or staged
  exposure only where behavior is genuinely new; check flag-off paths and defaults. Read plans for
  destruction. Name rollback and owner; merged is not verified.
- **Test realism.** Tests exercise the real boundary and would fail on the claimed regression. Mocks
  must not hide it. Ask for a test only for a specific uncovered risk. No telemetry assertions.
- **Perf at scale and observability.** Bounded fan-out, queries, payloads, and metric cardinality.
  Errors attributed correctly and actionable; alerts catch the known failure and page an owner. Ask
  for a baseline before optimizing.
- **Access and data.** Effective permissions, scoped short-lived credentials, no secrets or sensitive
  IDs in logs or user errors.

Calibrate by consequence: blocker means demonstrated breakage or unsafe access; uncertainty is a
specific question, not a bug. Accept bounded, owned stopgaps. Verify at the reviewed revision and
don't invent nits. Comments are brief and direct: the concern, its consequence, the smallest fix.
