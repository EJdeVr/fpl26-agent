# P2 RW Worker

## Purpose
This brief defines the exact implementation boundary for **Phase 2: persistent RapidWright worker and synchronized checkpoint ownership**.

Use this file to keep Codex inside the approved Phase 2 scope. This phase is the first true cross-language and multi-process synchronization seam in the repo. The worker itself is not the hard part; the hard part is ensuring that **disk state, Vivado state, and RapidWright state never diverge silently**.

This brief is phase-local. Durable repo rules remain in `AGENTS.md`, `docs/codex/invariants_checklist.md`, `docs/codex/interface_inventory.md`, and the other repo-memory artifacts.

---

## Phase objective
Introduce the long-lived Java RapidWright worker, its local transport layer, and the reload discipline that keeps Python, Vivado, and RapidWright synchronized around the same authoritative checkpoint.

This phase exists to:

- remove repeated DCP load overhead on the RapidWright side,
- establish a stable Python↔Java boundary before feature extraction begins,
- eliminate the ambiguous “current design vs current best” state model,
- make later feature extraction and ECO work start from a warm, synchronized physical model.

This is still infrastructure. It is **not** yet rich feature extraction, recipe execution, or policy.

---

## Phase outcome
At the end of this phase, the repo should contain a working baseline worker path that can:

1. start a persistent Java RapidWright worker from Python,
2. load the authoritative checkpoint once and keep it warm,
3. write and reload checkpoints without cold restarts,
4. prove that both Vivado and RapidWright were reloaded from the same checkpoint after promote/rollback,
5. keep scratch clone ownership explicit and logged,
6. expose minimal stable DTOs and service surfaces that later phases can extend without redesign.

The end state is a synchronized two-engine baseline, not an optimizer loop.

---

## Required pre-task context
Before editing code, load only the smallest repo-native bundle needed for P2:

- `AGENTS.md`
- `docs/codex/invariants_checklist.md`
- this phase brief
- the relevant P2 slice of `docs/codex/repo_map.md`
- the relevant P2 slice of `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- the last P2 handoff memo, if one exists

Do **not** reload the source PDFs during ordinary implementation unless a genuine ambiguity remains after consulting repo-native artifacts.

---

## Operating model
- One fresh worktree for Phase 2.
- One primary mutable implementation thread.
- One separate **read-only** reviewer is required before merge.
- Human signoff at phase exit is mandatory.

This phase touches a high-risk boundary:

- Python ↔ Java,
- subprocess/service lifecycle,
- checkpoint ownership,
- synchronized reload semantics.

Same-agent-only QA is not sufficient here.

---

## Allowed runtime files in this phase
### Create-only runtime scope
Create these files in Phase 2:

- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/build.gradle`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CheckpointService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureRequest.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/EditRequest.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/EditResponse.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/PlacementCandidate.java`

### Edit-only runtime scope
Only these existing runtime files may be edited in Phase 2:

- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/config.py`
- `src/fpl26_agent/types.py`
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `README.md`

### Test files allowed in this phase
Tests are in scope even if not listed above. Create or edit only the minimum required files under:

- `tests/unit/`
- `tests/integration/`
- optionally `tests/golden/` if needed for DTO or checkpoint-fingerprint stability checks

### Allowed repo-memory updates
Update repo-memory artifacts only when the code change makes them stale:

- `docs/codex/repo_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/`

Do not rewrite `AGENTS.md` unless a true durable repo rule changed.

---

## Explicitly out of scope
Do **not** implement or partially “prepare” these in Phase 2 unless blocked and explicitly re-approved:

- `schemas/feature_snapshot.schema.json`
- any `schemas/policy_*.json`
- `src/fpl26_agent/features/*`
- `src/fpl26_agent/policy/*`
- `src/fpl26_agent/recipes/*`
- `src/fpl26_agent/history/*`
- `src/fpl26_agent/sessions/llm_client.py`
- `src/fpl26_agent/validation/fast_gate.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/metrics/promotion_metrics.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- any feature snapshot schema or rich feature calculator
- any action catalog, policy rules, bandit, or LLM gating
- any ECO recipe implementation
- any promotion logic beyond synchronized reload and checkpoint ownership
- any benchmark override logic in `configs/public_benchmarks.yaml`
- any action preset catalog in `configs/action_presets.yaml`

P2 must not become a hidden Phase 3 or Phase 4.

---

## Phase-specific non-negotiable rules
### Canonical ownership still lives on disk
- `official_output.dcp` remains the authoritative best legal checkpoint on disk.
- `scratch_<iteration>.dcp` remains the only checkpoint RapidWright may edit in that iteration.
- The Java worker does **not** become the new source of truth.
- `DcpStore` is a worker-side mirror and service utility, not the canonical owner of optimizer state.

### No shared mutable-state assumptions
- The controller must never assume RapidWright state is current unless:
  - the worker has just loaded from an explicit checkpoint path, or
  - a worker edit path completed successfully and the resulting state is known.
- After any `promote()` or `rollback()`, both engines must reload from the same checkpoint path before the next step begins.
- No code may continue from a rejected scratch state in RapidWright memory.

### Persistent-session discipline
- The RapidWright worker must be long-lived.
- Repeated cold starts are a fallback, not the normal path.
- The service contract must support load, write, and reload operations explicitly.
- The Python client must treat worker startup/health failure as a first-class boundary error, not as an implicit “just retry forever” case.

### Phase boundary discipline
- DTOs in this phase are for **checkpoint persistence and service stability**, not for full feature extraction.
- `FeatureService`, `EditService`, and `GeometryService` may exist as narrow service shells, but they must not smuggle in Phase 3 or recipe logic.
- Do not build `TimingGraphService` early.
- Do not invent a full general RPC framework if a small local transport is sufficient and testable.

### Tool-truth discipline
- Vivado remains the legality and signoff oracle.
- RapidWright in this phase exists to hold warm physical state and perform checkpoint I/O efficiently.
- Do not use RapidWright timing or worker-held state as signoff evidence.
- The worker may expose metadata and fingerprint support, but not a replacement legality oracle.

---

## Required contracts to define in Phase 2
### Python↔Java transport contract
`src/fpl26_agent/sessions/rw_worker_client.py` and `RwWorkerServer.java` must define one explicit, stable, local-only transport.

Requirements:

- persistent, local, and testable,
- bounded request/response structure,
- robust startup and shutdown,
- explicit error propagation,
- deterministic timeout behavior,
- no hidden dependence on future schema families.

Do not leave the transport as an undocumented subprocess side effect. Record the chosen mechanism explicitly in `docs/codex/interface_inventory.md`.

### RWWorkerClient contract
`src/fpl26_agent/sessions/rw_worker_client.py` must own:

- worker process startup,
- health-check,
- local request/response serialization,
- error handling and timeout handling,
- explicit checkpoint read/write/reload operations,
- clean shutdown,
- stale-state detection hooks or equivalent guard behavior.

Keep the Python surface narrow. It should expose only what Phase 2 needs.

### Java server contract
`RwWorkerServer.java` must be the persistent local service entry point.

At minimum, the service surface must support:

- read/load checkpoint,
- write checkpoint,
- reload from checkpoint,
- health-check,
- minimal request/response handling for the DTOs admitted in this phase.

Do not implement recipe planning or feature-rich calls yet just because the future architecture mentions them.

### DcpStore contract
`DcpStore.java` is the most important Java-side contract in P2.

It must define stable semantics for:

- `load_current`
- `write_current`
- `reload_from`
- `clone_to_scratch`

The key point is not the method names; it is the ownership rule they enforce.

Required behavior:

- the currently loaded RapidWright design is tied to an explicit checkpoint path,
- reloading from the authoritative best is always possible on demand,
- scratch cloning is explicit,
- any write path is logged with enough provenance to reconstruct what happened.

### Checkpoint synchronization contract
`src/fpl26_agent/validation/checkpoint_manager.py` must be extended, not redesigned.

It still owns canonical checkpoint semantics from Phase 1. P2 adds:

- synchronized reload coordination,
- explicit worker reload calls,
- checkpoint-fingerprint or equivalent identity checks,
- logging of both disk path and engine state transitions.

Do not move best/scratch authority out of `CheckpointManager`.

### Checkpoint fingerprint contract
P2 owns the first concrete answer to the checkpoint-fingerprint problem.

This phase must define one stable method sufficient to prove:

- Vivado reloaded checkpoint X,
- RapidWright reloaded checkpoint X,
- both engines refer to the same intended design state after rollback/promotion.

Whatever fingerprint method is chosen, it must be:

- explicit,
- testable,
- documented in `docs/codex/interface_inventory.md`,
- covered by negative tests where mismatch is detected.

Do not leave fingerprint identity as an implicit assumption.

### DTO mirror contract
`types.py` and the Java DTO classes must remain synchronized for the interfaces admitted in this phase.

Allowed P2 DTO scope:

- feature request/response shells,
- edit request/response shells,
- placement candidate shell,
- checkpoint identity / provenance fields needed by the client.

Do not turn `types.py` into the full FeatureSnapshot model yet. P3 owns that.

---

## P2-owned decision points that must not be settled implicitly
If work touches any of these, record the decision explicitly instead of letting code decide by accident:

- exact local transport mechanism between Python and Java
- exact checkpoint fingerprint method
- worker startup command and environment contract
- path normalization rules across Python and Java on the primary Windows implementation surface
- the minimum admitted DTO fields for Phase 2
- whether any worker-side service shell needs to exist now versus remain absent until P3

Update `docs/codex/interface_inventory.md` and `docs/codex/open_issues_ledger.md` in the same seam when these are resolved.

---

## Recommended bounded seams
Do not attempt P2 as one large patch. Split by interface seam.

### Seam 1 — worker bootstrap and client lifecycle
Target files:
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/build.gradle`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `src/fpl26_agent/config.py`
- `README.md`

Goal:
- prove deterministic startup, health-check, shutdown, and basic local transport

### Seam 2 — DcpStore and checkpoint I/O roundtrip
Target files:
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CheckpointService.java`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- integration tests for load/write/reload roundtrip

Goal:
- prove a warm worker can load, hold, and rewrite a checkpoint without cold restart

### Seam 3 — synchronized reload and checkpoint manager extension
Target files:
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/types.py`
- integration tests for forced rollback reload in both engines

Goal:
- prove both engines can be forced back to the same checkpoint on demand

### Seam 4 — DTO mirrors and negative boundary tests
Target files:
- `src/fpl26_agent/types.py`
- `java/rw_worker/.../dto/*`
- unit/golden/negative tests for DTO shape and mismatch handling

Goal:
- freeze the admitted P2 boundary without overbuilding P3 data structures

If a seam starts needing `features/*`, policy, recipes, or promotion gating, stop and split.

---

## Required tests
### Unit tests
Must cover at least:

- Python client request/response helper behavior
- worker-launch configuration parsing
- checkpoint-fingerprint helper behavior
- DTO serialization / mirror sanity for admitted P2 DTOs
- path normalization and command-construction logic where applicable

### Integration tests
Must cover at least:

- Python ↔ Java worker startup and health-check
- load → write → reload checkpoint roundtrip
- synchronized rollback reload in both engines
- explicit reload after promotion/rollback through the controller/checkpoint-manager path

### Negative tests
Must cover at least:

- worker startup failure surfaced cleanly
- DTO mismatch or malformed response detected cleanly
- stale-state or fingerprint mismatch detected rather than ignored
- forced rollback leaves neither engine on rejected scratch state

### Benchmark-facing tests
None are required yet beyond bounded integration/smoke coverage.

Do not add public-benchmark qualification behavior in this phase.

---

## Acceptance checks
Phase 2 is complete only when all of the following are true:

- the RapidWright worker stays warm across repeated checkpoint operations,
- the worker can load, hold, write, and reload checkpoints without cold restart,
- the controller can force both Vivado and RapidWright to reload the same checkpoint on demand,
- scratch clone ownership is explicit and logged,
- checkpoint identity agreement between both engines is test-backed,
- the Python↔Java boundary is documented and narrow,
- no feature extraction schema or recipe logic has leaked into the phase.

P2 is not complete merely because the worker launches once.

---

## Review focus
The read-only reviewer for P2 should prioritize these failure modes:

- canonical ownership drifting from disk to in-memory Java state
- `CheckpointManager` being bypassed or weakened
- Python and Java DTO drift
- promote/rollback reloading only one engine
- implicit stale RapidWright state after controller actions
- path normalization or quoting bugs on the primary Windows surface
- creation of a broad generic RPC framework instead of a bounded service contract
- premature P3 feature logic hidden inside service shells
- worker cold restart loops replacing a real persistence design

---

## Repo-memory updates required during P2
After any bounded seam that changes repo truth, update the relevant repo-memory artifacts in the same seam.

Minimum expected updates during P2:

- `docs/codex/repo_map.md` when P2 files are created
- `docs/codex/module_ownership.md` when worker-side service ownership becomes concrete
- `docs/codex/dependency_map.md` because the Python↔Java seam is now real
- `docs/codex/interface_inventory.md` when transport, DTO, checkpoint, and fingerprint contracts become concrete
- `docs/codex/test_inventory.md` if P2 test obligations are narrowed materially
- `docs/codex/assumptions_ledger.md` when transport or fingerprint assumptions are resolved
- `docs/codex/open_issues_ledger.md` when P2-owned ambiguities are resolved or new ones appear
- `docs/codex/handoffs/` after each bounded seam and before any pause in work

If the boundary changed and repo memory is stale, the seam is not complete.

---

## Stop conditions
Stop immediately and re-plan instead of widening the patch when any of the following happens:

- the patch now requires `schemas/feature_snapshot.schema.json`
- the patch now requires `src/fpl26_agent/features/*`
- the patch now requires `policy/*`, `recipes/*`, or `history/*`
- the worker API starts carrying rich feature semantics instead of persistence/synchronization semantics
- the Java service wants to become a second control plane
- the checkpoint fingerprint method is still unclear after the seam has already expanded across multiple files
- the same Python/Java files keep churning without converging integration evidence
- transport work begins to imply a broader architecture rewrite

If a later-phase dependency appears, stop, explain it, and either:

- finish only the current clean seam, or
- prepare a smaller retry scope that stays inside P2.

---

## Human checkpoint for phase exit
Before merging Phase 2, a human should verify:

- the worker remains warm across repeated operations,
- `official_output.dcp` is still the canonical best checkpoint on disk,
- both engines really reload the same checkpoint after rollback,
- the chosen transport is explicit and reasonable,
- the fingerprint proof is convincing and test-backed,
- no Phase 3 feature schema or extractor logic was implemented early.

---

## Definition of done
Phase 2 is done when the repo has a stable, test-backed persistent RapidWright worker path that establishes:

- warm Java-side checkpoint persistence,
- explicit Python↔Java transport,
- synchronized reload semantics across both engines,
- explicit scratch clone ownership,
- documented checkpoint identity verification,

and **nothing more** that belongs to later phases.

