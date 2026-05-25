# P1_baseline_harness.md

## Purpose
This brief defines the exact implementation boundary for **Phase 1: baseline harness, contest semantics, and validation contracts**.

Use this file to keep Codex inside the approved Phase 1 scope. Do not let convenience changes silently pull in Phase 2+ behavior. This brief is phase-local; durable repo rules remain in `AGENTS.md`, `docs/codex/invariants_checklist.md`, and `docs/codex/interface_inventory.md`.

---

## Phase objective
Build the minimum deterministic harness that can:

- open an implemented input DCP,
- query the **contest clock** authoritatively,
- compute contest-clock `Fmax` correctly,
- perform quick legality checks for routing, hold, and pulse-width,
- establish canonical `official_output.dcp` and rollback semantics,
- define the initial equivalence contract fields that later phases must honor.

This phase exists to establish **measurement truth, durable output ownership, and rollback correctness** before any RapidWright worker, feature extraction, policy, or recipe logic is added.

---

## Phase outcome
At the end of this phase, the repo should contain a working baseline control-plane path that can:

1. accept input/output/checkpoint configuration,
2. start a persistent Vivado session,
3. open a DCP and query the designated contest clock explicitly,
4. reject obviously illegal or invalid candidates quickly,
5. initialize and maintain `official_output.dcp` deterministically,
6. promote or roll back deterministically,
7. serialize a baseline `CandidateResult` that already carries the required equivalence fields.

This is **not** yet an optimization loop.

---

## Required pre-task context
Before editing code, load only the smallest repo-native bundle needed for P1:

- `AGENTS.md`
- `docs/codex/invariants_checklist.md`
- this phase brief
- the relevant P1 slice of `docs/codex/repo_map.md`
- the relevant P1 slice of `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/open_issues_ledger.md`
- the last P1 handoff note, if one exists

Do **not** reload the source PDFs during ordinary implementation unless a genuine ambiguity remains after consulting repo-native artifacts.

---

## Operating model
- One fresh worktree for Phase 1.
- One primary mutable implementation thread.
- Same-agent QA is acceptable by default for this phase.
- Human review at phase exit is mandatory.
- Escalate to a read-only reviewer if Vivado/Tcl wrapper behavior becomes unexpectedly messy or if the patch widens into a larger schema/interface problem.

---

## Allowed runtime files in this phase
### Create-only runtime scope
Create these runtime files in Phase 1 and keep them within the approved boundary:

- `pyproject.toml`
- `README.md`
- `configs/default.yaml`
- `schemas/candidate_result.schema.json`
- `tcl/contest_clock.tcl`
- `tcl/fast_gate.tcl`
- `src/fpl26_agent/main.py`
- `src/fpl26_agent/config.py`
- `src/fpl26_agent/types.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/metrics/contest_clock.py`
- `src/fpl26_agent/metrics/route_status.py`
- `src/fpl26_agent/metrics/hold_pulse.py`
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/utils/logging.py`
- `src/fpl26_agent/utils/timing_math.py`
- `src/fpl26_agent/utils/json_io.py`

### Test files allowed in this phase
Tests are in scope even if not listed above. Create only the minimum test files needed under:

- `tests/unit/`
- `tests/integration/`
- optionally `tests/golden/` if needed for stable schema serialization checks

### Allowed repo-memory and handoff updates
Update repo-memory artifacts only when the code change makes them stale:

- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/`

Do not rewrite `AGENTS.md` unless a true durable repo rule changed.

---

## Explicitly out of scope
Do **not** implement or partially “prepare” these in Phase 1 unless the work is blocked and the boundary is explicitly re-approved:

- anything under `java/`
- `src/fpl26_agent/features/`
- `src/fpl26_agent/policy/`
- `src/fpl26_agent/recipes/`
- `src/fpl26_agent/history/`
- `schemas/feature_snapshot.schema.json`
- `schemas/policy_request.schema.json`
- `schemas/policy_response.schema.json`
- `schemas/equivalence_result.schema.json`
- `src/fpl26_agent/validation/promotion_gate.py`
- `tcl/promotion_gate.tcl`
- `tcl/physopt_presets.tcl`
- `tcl/route_presets.tcl`
- any RapidWright worker client/server surface
- any action catalog, bandit, LLM gating, or runtime model calls
- any feature extraction beyond contest timing and quick legality
- any optimization recipe execution beyond reading/writing checkpoints
- any benchmark-override machinery in `configs/public_benchmarks.yaml`
- any action preset catalog in `configs/action_presets.yaml`

This phase must not become a hidden Phase 2, 3, or 4.

---

## Phase-specific non-negotiable rules
### Contest semantics
- Every timing-facing API must accept the contest clock name explicitly.
- Do not use generic overall WNS as the optimization objective.
- Compute contest-clock `Fmax` from the contest-clock period and WNS only.
- Do not assume the first line of a generic timing summary is the contest answer on multi-clock designs.

### Signoff authority
- Vivado is the only legality and signoff oracle in this phase.
- No RapidWright timing estimate or router output is available or relevant yet.
- Quick legality checks may reject obvious failures, but they are not permission to invent later-phase promotion logic.

### Checkpoint ownership
- `official_output.dcp` is the authoritative best legal checkpoint on disk.
- Original benchmark inputs must remain untouched.
- The phase must define stable `promote()` and `rollback()` semantics now.
- In Phase 1, rollback correctness means both **disk state** and the **loaded Vivado in-memory state** return to the prior best checkpoint.

### Equivalence
- Equivalence is already a contract in Phase 1 even though the strong engine arrives later.
- Do not defer equivalence fields “until Phase 4.”
- Phase 1 must carry explicit equivalence-related fields in the candidate/result data model.
- `validation/equivalence.py` is a placeholder interface in this phase, not the full equivalence engine.

### Fast gate vs promotion logic
- Keep fast legality checking separate from any future promotion-gate logic.
- Do not create `promotion_gate.py` early.
- Do not let `fast_gate.tcl` accrete full promotion semantics.

---

## Required contracts to define in Phase 1
### CLI and process-start contract
Define the baseline CLI surface for:

- input DCP path
- output DCP path
- contest clock name
- config path or default config location

The implementation must:

- start the persistent Vivado session required by this phase,
- never mutate the original input benchmark in place,
- canonicalize the accepted working checkpoint to `official_output.dcp`,
- exit cleanly and deterministically on repeated invocations.

### Vivado session contract
`src/fpl26_agent/sessions/vivado_session.py` must own:

- session startup,
- explicit checkpoint open/save behavior,
- bounded Tcl execution,
- timeout handling,
- stdout/stderr capture,
- clean shutdown.

Tcl interaction must remain **bounded and parseable**. Do not create a general arbitrary-Tcl surface.

### Tcl helper contracts
#### `tcl/contest_clock.tcl`
Must provide a stable, parseable query path for:

- contest clock period
- contest clock WNS or equivalent timing result needed for Fmax computation

#### `tcl/fast_gate.tcl`
Must provide a stable, parseable quick-check path for:

- route completeness / routing failure
- hold failure
- pulse-width failure

These helpers must be intentionally narrow.

### Checkpoint manager contract
`src/fpl26_agent/validation/checkpoint_manager.py` must define stable semantics for:

- initializing the authoritative working checkpoint,
- promoting a new best checkpoint,
- rolling back to the prior best checkpoint,
- path generation for official and scratch artifacts,
- provenance fields required in results/logging.

This contract is one of the most sensitive in the whole repo. Keep it small, explicit, and stable.

### Candidate/result contract
`src/fpl26_agent/types.py` and `schemas/candidate_result.schema.json` must define a baseline `CandidateResult` that already includes the Phase 1 equivalence fields.

At minimum, include fields covering:

- contest timing result
- legality / fast-gate result
- promotion or rejection outcome
- rollback provenance
- `equivalence_required`
- `equivalence_mode`
- `equivalence_ok`
- `rollback_source`

Do not expand this schema with Phase 3+ policy or feature fields yet.

### Equivalence placeholder contract
`src/fpl26_agent/validation/equivalence.py` should define the baseline interface and taxonomy only.

Acceptable placeholder outcomes in this phase include:

- `NOT_RUN`
- `PHYSICAL_ONLY_REQUIRED`
- `CERTIFICATE_REQUIRED`

Do not implement physical-only fingerprinting or certificate validation yet.

---

## P1-owned decision points that must not be settled implicitly
If any of these are touched, record the decision explicitly in repo memory rather than letting code choose by accident:

- exact CLI flag names and benchmark-ID derivation
- exact destination/structure for run logs and artifact outputs
- any new filesystem convention needed by checkpoint promotion/rollback
- any narrowing or clarification of the baseline equivalence placeholder API

If unresolved after a bounded seam, update `docs/codex/open_issues_ledger.md` or `docs/codex/interface_inventory.md` in the same seam.

---

## Recommended bounded seams
Do not try to land Phase 1 as one large patch. Prefer these seams:

### Seam 1 — packaging and entry skeleton
Target files:
- `pyproject.toml`
- `README.md`
- `configs/default.yaml`
- `src/fpl26_agent/main.py`
- `src/fpl26_agent/config.py`
- `src/fpl26_agent/utils/logging.py`
- `src/fpl26_agent/utils/json_io.py`
- unit tests for config/path handling

Goal:
- establish executable entry, config loading, baseline logging, and deterministic startup/shutdown shape

### Seam 2 — timing math and Vivado/Tcl query path
Target files:
- `src/fpl26_agent/utils/timing_math.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/metrics/contest_clock.py`
- `src/fpl26_agent/metrics/route_status.py`
- `src/fpl26_agent/metrics/hold_pulse.py`
- `tcl/contest_clock.tcl`
- `tcl/fast_gate.tcl`
- unit/integration tests for timing query and fast legality

Goal:
- prove the authoritative contest-clock path and fast legality path

### Seam 3 — checkpoint ownership and controller baseline
Target files:
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/validation/checkpoint_manager.py`
- integration tests for official-output initialization, promote, rollback

Goal:
- make checkpoint ownership deterministic and testable

### Seam 4 — result schema and equivalence placeholder
Target files:
- `src/fpl26_agent/types.py`
- `src/fpl26_agent/validation/equivalence.py`
- `schemas/candidate_result.schema.json`
- schema/unit/golden tests

Goal:
- make equivalence a non-optional data-model contract from the start

If a seam starts to require Phase 2+ machinery, stop and split.

---

## Required tests
### Unit tests
Must cover at least:

- config parsing
- timing math for contest-clock Fmax
- checkpoint-path generation
- `CandidateResult` serialization/validation
- equivalence placeholder mode handling

### Integration tests
Must cover at least:

- Vivado session startup
- DCP open
- explicit contest-clock query
- official-output initialization/promotion semantics
- rollback semantics after forced failed validation

### Negative tests
Must show that the fast gate rejects at least these classes of failure when they are presented:

- unrouted / routing-invalid candidate
- hold failure
- pulse-width failure

### Benchmark-facing tests
None are required in Phase 1 beyond bounded smoke/integration coverage.

Do not add public-benchmark qualification logic yet.

---

## Acceptance checks
Phase 1 is complete only when all of the following are true:

- `run_optimizer()` can open a DCP and exit cleanly on repeated invocations.
- The contest-clock query path is explicit and authoritative.
- Contest-clock `Fmax` math matches a manual check.
- The fast legality gate rejects broken routing, hold failures, and pulse-width failures.
- `official_output.dcp` is initialized and managed deterministically.
- Rollback returns both the on-disk best checkpoint and the loaded Vivado state to the prior best checkpoint.
- `CandidateResult` serializes and validates with the equivalence fields present.
- No RapidWright worker, feature extraction layer, policy engine, or recipe family has leaked into the phase.

A phase is not complete merely because the code runs once.

---

## Review focus
When reviewing P1, prioritize these failure modes:

- contest-clock query accidentally falling back to generic timing-summary logic
- fast-gate Tcl output not being stably parseable
- rollback restoring files but not in-memory Vivado state
- `official_output.dcp` ownership ambiguity
- input benchmark mutation
- schema drift between `types.py` and `candidate_result.schema.json`
- equivalence fields omitted because “not implemented yet”
- hidden future-phase behavior appearing in `controller.py`

---

## Repo-memory updates required during P1
After any bounded seam that changes repo truth, update the relevant repo-memory artifacts in the same seam.

Minimum expected updates during P1:

- `docs/codex/repo_map.md` when P1 files are created
- `docs/codex/interface_inventory.md` when the CLI, Tcl, checkpoint, or schema contract becomes concrete
- `docs/codex/test_inventory.md` if P1 test obligations are refined materially
- `docs/codex/assumptions_ledger.md` when a working assumption is confirmed or narrowed
- `docs/codex/open_issues_ledger.md` when a P1 ambiguity is resolved or a new one appears
- `docs/codex/handoffs/` after each bounded seam and before any pause in work

If code changed and repo memory is now stale, the seam is not complete.

---

## Stop conditions
Stop immediately and re-plan instead of widening the patch when any of the following happens:

- the patch now requires `java/` or any RapidWright worker surface
- the patch now requires `features/`, `policy/`, `recipes/`, or `history/`
- the patch starts to invent a full optimization loop rather than a baseline harness
- a schema or checkpoint-ownership change is no longer small and explicit
- the Vivado wrapper needs a broad generic Tcl command surface instead of bounded helpers
- tests are not converging and the same files keep churning
- the benchmark input/output/artifact convention from Phase 0 turns out not to be settled after all

If a later-phase dependency appears, stop, explain it, and either:
- finish only the current clean seam, or
- prepare a smaller retry scope that stays inside P1.

---

## Human checkpoint for phase exit
Before merging Phase 1, a human should verify:

- the manual contest-clock check agrees with the implementation result,
- the original input benchmark is still untouched,
- `official_output.dcp` behaves as the canonical best checkpoint,
- rollback truly restores the prior best state,
- the schema/result contract already carries equivalence requirements,
- no later-phase subsystems were implemented early.

---

## Definition of done
Phase 1 is done when the repo has a stable, test-backed baseline harness that establishes:

- contest-aligned measurement,
- quick legality rejection,
- deterministic checkpoint ownership,
- deterministic rollback,
- explicit baseline result serialization,
- explicit equivalence contract placeholders,

and **nothing more** that belongs to later phases.