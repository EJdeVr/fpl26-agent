# P4 Control Loop And Equivalence

## Purpose
This brief defines the exact implementation boundary for **Phase 4: deterministic control loop, promotion gating, and concrete equivalence**.

Use this file to keep Codex inside the approved P4 scope. This phase is where the optimizer first becomes an executable loop, but only with deterministic rules and placeholder/no-op candidate cycles. It is not the phase for real optimization recipes.

Phase 4 should turn the P1-P3 infrastructure into a guarded candidate pipeline:

- feature snapshot -> deterministic action admission/ranking,
- scratch candidate -> fast rejection,
- promotion gate -> equivalence gate,
- promote or rollback -> durable candidate/regression record.

The main risk in this phase is accepting an invalid candidate, not failing to improve timing.

Post-P5 note: this brief remains authoritative for Phase 4 behavior. Later P5 work implemented physical-only recipe-certificate validation for the four P5 physopt/reroute recipes and upgraded exact logical hashing to semantic EDIF canonicalization. P6 still owns topology-changing certificate semantics.

---

## Phase Objective
Build the first complete deterministic loop and validation stack without adding real recipe transforms.

This phase exists to:

- make candidate validation and promotion a real subsystem,
- make equivalence a concrete promotion gate instead of a placeholder,
- prove rejection and promotion both reload Vivado and RapidWright from the correct checkpoint,
- introduce deterministic action catalog/ranking scaffolding without executing P5+ recipes,
- record candidate outcomes and regression reasons in durable artifacts.

The end state should be a conservative loop that can run one or more placeholder iterations safely. It may find no improvement; that is acceptable. It must never promote a candidate that lacks legality, contest-clock gain, and equivalence evidence.

---

## Current Incoming State
Phase 4 starts from the Phase 3 signoff state:

- `controller.run_baseline_harness(...)` initializes `official_output.dcp`, loads both warm engines, queries Vivado contest-clock metrics/critical paths, runs the fast gate, and returns a schema-valid classified `FeatureSnapshot`.
- `FeatureSnapshot` is the policy-facing state object. P4 policy must consume it, not raw Vivado reports or raw RapidWright support data.
- `configs/action_presets.yaml` exists as declarative preset data only.
- `CandidateResult` already carries baseline equivalence fields, but does not yet represent full before/after candidate attempts.
- `validation/equivalence.py` contains placeholder constructors only.
- `CheckpointManager` already owns `official_output.dcp`, scratch path generation, promotion, rollback, and synchronized reload into Vivado plus RapidWright.
- No `policy/*`, `history/*`, `validation/fast_gate.py`, `validation/promotion_gate.py`, `metrics/promotion_metrics.py`, or `schemas/equivalence_result.schema.json` implementation exists yet.
- Exact logical-netlist fingerprinting is still a P4-owned open decision.

Do not regress any of those P3 contracts while adding P4.

---

## Phase Outcome
At the end of this phase, the repo should contain a deterministic, no-LLM candidate loop that can:

1. build or receive the current `FeatureSnapshot`,
2. admit and rank only phase-appropriate actions,
3. create a scratch candidate from `official_output.dcp`,
4. run fast rejection on the candidate checkpoint,
5. compute before/after promotion metrics against the current best,
6. run an equivalence check appropriate to the candidate's declared equivalence mode,
7. reject legal-but-nonequivalent candidates,
8. reject legal/equivalent candidates with no contest-clock Fmax gain,
9. promote only candidates that pass every gate,
10. reload both engines after every rejection or promotion,
11. persist candidate results and regression/failure reason codes.

The expected real-tool P4 behavior may be "no gain, rolled back" for placeholder/no-op candidates. That is still useful if every gate and artifact is correct.

---

## Required Pre-Task Context
Before editing code for P4, load the smallest repo-native bundle that covers the seam:

- `AGENTS.md`
- `docs/codex/invariants_checklist.md`
- this phase brief
- `docs/codex/handoffs/signoffs/P3_phase_exit_signoff_2026-04-30.md`
- `docs/codex/feature_extractor.md`
- the relevant P4 rows of `docs/codex/repo_map.md`
- the relevant policy, validation, checkpoint, Tcl, and schema sections of `docs/codex/interface_inventory.md`
- `docs/codex/module_ownership.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- the latest P4 handoff memo, if one exists

Do not reload the source PDFs during ordinary P4 implementation unless a genuine ambiguity remains after this bundle.

---

## Operating Model
- One primary mutable implementation thread.
- A separate read-only reviewer is required before merge.
- Human mid-phase review is advisable after the equivalence and promotion-gate semantics are implemented, before controller integration expands around them.
- Human phase-exit signoff is mandatory.

Separate review is required because this phase touches promotion, rollback, schemas, equivalence, and controller orchestration.

---

## Allowed Runtime Files In This Phase
### Create-Only Runtime Scope
Create these files in Phase 4:

- `schemas/equivalence_result.schema.json`
- `src/fpl26_agent/metrics/promotion_metrics.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `src/fpl26_agent/validation/fast_gate.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/history/candidate_store.py`
- `src/fpl26_agent/history/regression_log.py`
- `tcl/promotion_gate.tcl` only if a bounded Tcl helper is needed for promotion-side authoritative checks

Minimal `__init__.py` files under newly created package directories are allowed only if required by local import/test behavior.

### Edit-Only Runtime Scope
Only these existing runtime files may be edited in Phase 4:

- `schemas/candidate_result.schema.json`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/types.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `configs/default.yaml`
- `src/fpl26_agent/config.py` only if P4 introduces typed config keys that would otherwise become hidden code thresholds

Read but do not edit these P3 artifacts unless a human explicitly approves a corrective scope:

- `schemas/feature_snapshot.schema.json`
- `src/fpl26_agent/features/*`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/*`
- `configs/action_presets.yaml`
- `configs/public_benchmarks.yaml`

### Test Files Allowed In This Phase
Tests are in scope even if not listed above. Create or edit only the minimum required files under:

- `tests/unit/`
- `tests/integration/`
- `tests/golden/`

Do not create `tests/benchmarks/` in P4 unless a human explicitly approves a narrow smoke harness.

### Allowed Repo-Memory And Handoff Updates
During actual P4 implementation, update repo-memory artifacts only when code changes make them stale:

- `docs/codex/repo_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/`

Do not rewrite `AGENTS.md` unless a durable repo rule truly changes.

---

## Explicitly Out Of Scope
Do **not** implement or partially prepare these in Phase 4 unless a human explicitly re-approves the boundary:

- `src/fpl26_agent/recipes/*`
- `src/fpl26_agent/policy/bandit.py`
- `src/fpl26_agent/policy/llm_policy.py`
- `src/fpl26_agent/sessions/llm_client.py`
- `schemas/policy_request.schema.json`
- `schemas/policy_response.schema.json`
- `tcl/physopt_presets.tcl`
- `tcl/route_presets.tcl`
- any Java `EditService` expansion
- any real physopt, selective reroute, replication, detour move, block-register, pblock, clock-opt, or tightened-clock recipe
- any online LLM usage
- any contextual bandit, learned ranking, or P8 stop-rule system
- any topology-changing recipe-certificate format beyond fail-closed plumbing
- any benchmark qualification matrix
- any action-preset catalog edits except a human-approved correction to an existing P3 data error
- any admission of `clockopt.once` as executable
- any broad Tcl surface that accepts free-form runtime policy commands

Phase 4 must not become a hidden Phase 5, 6, 8, 9, or 10.

---

## Phase-Specific Non-Negotiable Rules
### Validation Is The Main Product
If P4 produces no real Fmax gain but proves that every invalid candidate is rejected and both engines reload correctly, it has done its job.

### Placeholder Actions Are Not Recipes
P4 may use a validation-only no-op/placeholder action to drive the loop through scratch creation, gates, rejection, and rollback. That placeholder must be clearly marked as P4 scaffolding and must not appear as a public recipe family, LLM action, or benchmark tactic.

The action catalog may rank future action IDs from existing presets for deterministic reasoning tests, but the controller must not execute unimplemented P5+ actions.

### Every Executable Action Has An Equivalence Declaration
Any action that can reach `promotion_gate()` must carry an explicit equivalence mode before execution:

- physical-only placeholder/no-op and future physical-only recipes use `EXACT_LOGICAL_HASH`,
- topology-changing future recipes use `RECIPE_CERTIFICATE`,
- baseline/non-candidate measurement uses `NOT_RUN`.

If the action has no declared mode, it is not admissible for execution.

### Equivalence Fails Closed
`RECIPE_CERTIFICATE` mode may be represented in P4, but recipe-specific certificate validation is not complete until P6. In P4, missing, malformed, unsupported, or unimplemented certificate evidence must block promotion.

`EXACT_LOGICAL_HASH` must compare the logical netlist before and after a physical-only action. A checkpoint byte hash is not a logical equivalence proof.

### Promotion Gate Owns Final Acceptance
Fast gate can reject candidates early. It cannot promote them.

Promotion requires all of:

- route legality,
- hold cleanliness,
- pulse-width cleanliness,
- contest-clock Fmax improvement over the current best,
- successful equivalence verdict,
- successful promotion of the scratch checkpoint to `official_output.dcp`,
- synchronized reload of both engines from the promoted checkpoint.

### Rejection Always Reloads
Every rejection after a scratch checkpoint may have been opened or touched must call the rollback path that reloads both Vivado and RapidWright from `official_output.dcp`. This includes no-gain candidates, equivalence failures, fast-gate failures, Tcl/tool errors, and unimplemented-action fallbacks after scratch creation.

### History Records, But Does Not Decide Yet
`candidate_store.py` and `regression_log.py` are durable recorders in P4. They may provide recent records to deterministic rules for simple "already failed this exact placeholder" tests, but they must not become P8 stop rules, learned bandits, or benchmark-specific policy.

### Policy Consumes Features Only
P4 policy/ranker code consumes `FeatureSnapshot`, config thresholds, action presets, and compact history records. It must not parse raw timing reports, raw Tcl output, or raw RapidWright internals.

---

## Required Contracts To Define In Phase 4
### CandidateResult Contract
`src/fpl26_agent/types.py` and `schemas/candidate_result.schema.json` must evolve from baseline-only result rows into candidate-attempt rows.

At minimum, candidate attempts must record:

- `schema_version`
- `candidate_id`
- `iteration`
- `action_id`
- `action_params`
- `checkpoint_path`
- `scratch_dcp`
- `official_output`
- `contest_before`
- `contest_after`
- `delta_fmax_mhz`
- `delta_wns_ns`
- `fast_gate`
- `outcome`
- `promoted`
- `rejection_reason`
- `rollback_source`
- `equivalence_required`
- `equivalence_mode`
- `equivalence_ok`
- `equivalence_outcome`
- `equivalence_artifact_path`

Do not embed the full `FeatureSnapshot` in every `CandidateResult`. If needed, store a compact feature snapshot hash, artifact path, or benchmark/run reference.

The existing baseline factory must remain valid and schema-valid after the expansion.

### EquivalenceResult Contract
`schemas/equivalence_result.schema.json` and `src/fpl26_agent/types.py` must define a concrete equivalence result.

At minimum, the serialized result must cover:

- `schema_version`
- `candidate_id`
- `iteration`
- `action_id`
- `required`
- `mode`
- `ok`
- `outcome` or `verdict`
- `artifact_path`
- `failure_reason_code`
- for exact-hash mode: before and after logical fingerprint identifiers or hashes
- for certificate mode: certificate path and validation status, even if P4 can only fail closed

Allowed P4 failure reason codes should be stable strings, including at least:

- `not_required`
- `logical_hash_match`
- `logical_hash_mismatch`
- `logical_fingerprint_failed`
- `missing_certificate`
- `malformed_certificate`
- `unsupported_certificate_mode`
- `unsupported_equivalence_mode`

Do not let equivalence results become free-form prose.

### Logical Fingerprint Contract
P4 must settle and document the exact logical-netlist fingerprint method before promotion gate integration depends on it.

The chosen method must:

- operate on explicit checkpoint paths,
- ignore physical placement, routing, PIPs, sites, and timing artifacts,
- include logical cell/module identity, logical connectivity, ports, pins, and properties that can affect function,
- canonicalize ordering so the same logical netlist hashes identically across repeated extraction,
- write enough artifact evidence under `artifacts/equivalence/` to debug a mismatch,
- be covered by a negative mismatch test,
- be recorded in `docs/codex/interface_inventory.md` and close or narrow the P4 fingerprint issue in `open_issues_ledger.md`.

Do not use checkpoint file SHA-256, checkpoint byte count, Vivado timing output, or RapidWright physical route state as the logical-equivalence fingerprint.

### Action Catalog Contract
`src/fpl26_agent/policy/action_catalog.py` must define the catalog of actions known to deterministic policy.

Each catalog entry or admitted action must carry:

- `action_id`
- params or preset reference
- estimated runtime and risk
- required equivalence mode
- implementation phase or implementation status
- admission status
- rejection/block reason when not executable

P4 executable scope is limited to a validation-only placeholder/no-op path. P5+ action IDs may be visible as future catalog entries, but they must be marked non-executable until their recipe phase.

`clockopt.once` must remain blocked before P10 even if it exists in enums.

### Deterministic Rules Contract
`src/fpl26_agent/policy/rules.py` owns deterministic action admission predicates from `FeatureSnapshot` and typed/config-governed thresholds.

It may use the P3 threshold keys already exposed on `AgentConfig.policy`.

If P4 adds any new threshold, it must be:

- added to `configs/default.yaml`,
- exposed through typed config loading,
- logged in the run record,
- tested for missing/invalid values.

Do not hide words such as *moderate*, *strong*, *weak*, or *near zero* in policy code unless they map to named config keys.

### Action Ranker Contract
`src/fpl26_agent/policy/action_ranker.py` owns deterministic scoring and tie-breaking.

Required behavior:

- stable result for the same `FeatureSnapshot`, catalog, config, and compact history input,
- no randomness unless an explicit fixed seed is supplied and logged,
- no online LLM call,
- no raw tool-output parsing,
- no execution of unimplemented actions.

The ranker can return "no executable action" in P4. That is a valid outcome.

### Fast Gate Module Contract
`src/fpl26_agent/validation/fast_gate.py` wraps the existing Vivado/Tcl fast-gate evidence into candidate rejection decisions.

It must:

- operate on the currently opened candidate checkpoint,
- preserve the Tcl helper's route/hold/pulse semantics,
- assign stable reason codes,
- not compute final promotion,
- not duplicate or weaken `tcl/fast_gate.tcl`.

Required fast-gate reason codes include at least:

- `route_not_clean`
- `hold_failed`
- `pulse_width_failed`
- `fast_gate_tool_error`

### Promotion Metrics Contract
`src/fpl26_agent/metrics/promotion_metrics.py` owns before/after contest metric comparison.

It must:

- compare only authoritative Vivado `ContestClockMetrics`,
- compute `delta_fmax_mhz` and `delta_wns_ns`,
- treat contest-clock Fmax improvement as the primary gain check,
- expose a stable no-gain reason code,
- avoid generic overall WNS.

If a floating-point tolerance is introduced for "improved", it must be a named config key.

### Promotion Gate Contract
`src/fpl26_agent/validation/promotion_gate.py` owns final candidate acceptance.

Inputs must be explicit:

- iteration and candidate identity,
- action identity/params and equivalence declaration,
- current best checkpoint and current best contest metrics,
- candidate scratch checkpoint,
- Vivado session,
- RapidWright worker,
- `CheckpointManager`,
- artifact/candidate store handles or output paths.

Outputs must include:

- a schema-valid `CandidateResult`,
- an `EquivalenceResult` or path to one when equivalence was required,
- promotion/rollback provenance,
- stable rejection reason.

The promotion gate must:

1. ensure Vivado is validating the scratch candidate,
2. run fast legality checks or consume fresh fast-gate evidence,
3. query authoritative contest-clock metrics for the candidate,
4. reject no-gain candidates before promotion,
5. run equivalence before promotion,
6. promote by calling `CheckpointManager.promote(...)`,
7. rollback by calling `CheckpointManager.rollback(...)` for every rejection after scratch validation begins,
8. persist candidate/regression evidence after the decision.

It must not call recipes, mutate original inputs, or directly overwrite `official_output.dcp` outside `CheckpointManager`.

### Tcl Promotion Helper Contract
If `tcl/promotion_gate.tcl` is created, it must be narrow and parseable.

Allowed responsibilities:

- gather promotion-side route/hold/pulse/contest-clock evidence from the currently opened checkpoint,
- emit stable `FPL26_PROMOTION_GATE ...` records or error records,
- source existing bounded helpers where useful.

Forbidden responsibilities:

- action ranking,
- equivalence decisions,
- checkpoint promotion,
- recipe execution,
- arbitrary Tcl passthrough.

### Candidate Store Contract
`src/fpl26_agent/history/candidate_store.py` stores candidate results durably.

P4 should settle a stable generated-artifact convention. The preferred convention is:

- candidate records under `artifacts/runs/<benchmark_id>/<run_id>/`,
- equivalence evidence under `artifacts/equivalence/<benchmark_id>/<run_id>/`,
- no generated candidate/equivalence evidence committed to git.

The store must be append-only or versioned enough that repeated candidates do not silently overwrite unrelated earlier evidence.

### Regression Log Contract
`src/fpl26_agent/history/regression_log.py` stores compact failure/no-gain records for later P8 history logic.

Each record should include:

- iteration,
- action ID,
- candidate ID,
- rejection reason code,
- legality booleans,
- equivalence mode and verdict,
- delta Fmax/WNS where available,
- whether rollback was performed,
- timestamp or run-relative ordering field.

It must not implement P8 stop rules or learned ranking.

### Controller Loop Contract
`src/fpl26_agent/controller.py` must evolve from baseline-only orchestration to a minimal deterministic loop.

The P4 controller must:

- initialize the official checkpoint exactly as before,
- load both engines from `official_output.dcp`,
- build a `FeatureSnapshot`,
- call deterministic catalog/rules/ranker code,
- create scratch from the current official best before a candidate attempt,
- run only the P4 placeholder/no-op candidate path unless a future recipe is explicitly implemented in its own phase,
- call promotion gate for candidate validation,
- update current best only from a promoted `CandidateResult`,
- stop cleanly when no executable action is available,
- stop cleanly when time/iteration bounds say to stop,
- never leave either engine on a rejected scratch checkpoint.

Do not turn the controller into recipe logic. It orchestrates modules; it does not implement transforms.

---

## P4-Owned Decision Points That Must Not Be Settled Implicitly
If work touches any of these, record the decision explicitly in repo memory:

- exact logical-netlist fingerprint method for `EXACT_LOGICAL_HASH`,
- exact generated-artifact locations for run records, candidate records, regression records, and equivalence artifacts,
- exact concrete `EquivalenceResult` schema fields and reason-code taxonomy,
- exact expanded `CandidateResult` schema fields for before/after candidate attempts,
- whether `tcl/promotion_gate.tcl` is necessary or whether Python can compose existing bounded Vivado session methods,
- how P4 represents the validation-only placeholder/no-op action without polluting the public recipe/action catalog,
- whether any new P4 config thresholds are needed or existing P3 policy thresholds are sufficient.

Update `interface_inventory.md`, `open_issues_ledger.md`, and `assumptions_ledger.md` in the same seam when these are resolved.

---

## Recommended Bounded Seams
Do not land Phase 4 as one large patch. Split it by validation boundary.

### Seam 1 - result contracts and artifact conventions
Target files:

- `src/fpl26_agent/types.py`
- `schemas/candidate_result.schema.json`
- `schemas/equivalence_result.schema.json`
- `src/fpl26_agent/history/candidate_store.py`
- `src/fpl26_agent/history/regression_log.py`
- golden/schema/unit tests

Goal:

- freeze the P4 candidate/equivalence result shapes and generated artifact conventions before gate logic depends on them

This seam must not touch controller loop logic beyond imports needed for tests.

### Seam 2 - logical fingerprint and equivalence engine
Target files:

- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/sessions/vivado_session.py` if the fingerprint method needs a bounded Vivado helper
- `tcl/promotion_gate.tcl` only if the chosen helper also belongs there
- `src/fpl26_agent/types.py` only for small result-field refinements
- unit/integration tests for exact-hash match and mismatch

Goal:

- make `EXACT_LOGICAL_HASH` real and make `RECIPE_CERTIFICATE` fail closed until recipe-specific validation exists

This seam must resolve the logical fingerprint open issue before promotion-gate integration.

### Seam 3 - fast gate, promotion metrics, and promotion gate
Target files:

- `src/fpl26_agent/validation/fast_gate.py`
- `src/fpl26_agent/metrics/promotion_metrics.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `tcl/promotion_gate.tcl` if not already created
- unit/integration tests for promote, reject, rollback, and reason codes

Goal:

- prove promotion and rejection decisions are centralized, fail closed, and always reload the correct checkpoint state

This seam may use fake sessions for improved/equivalent and legal-but-nonequivalent cases. It must not require real recipes.

### Seam 4 - deterministic action catalog, rules, and ranker
Target files:

- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `configs/default.yaml` and `src/fpl26_agent/config.py` only if new typed P4 config keys are necessary
- unit tests for admission, ranking, non-executable P5+ actions, and `clockopt.once` blocking

Goal:

- make deterministic action selection testable without executing recipes or calling an LLM

This seam must be able to return "no executable action" or the P4 validation placeholder deterministically.

### Seam 5 - controller placeholder loop integration
Target files:

- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/types.py` only for integration polish
- `tests/integration/`
- repo-memory and P4 handoff updates

Goal:

- prove one full placeholder/no-op iteration from feature extraction through ranking, scratch creation, validation, rejection/promotion decision, reload, and durable records

This seam depends on seams 1-4. Do not start it before result contracts, equivalence, gates, and deterministic ranking are stable.

If any seam starts needing `recipes/*`, Java edit implementation, policy schemas, LLM clients, bandit logic, or real physopt/reroute Tcl wrappers, stop and split into the correct later phase.

---

## Required Tests
### Unit Tests
Must cover at least:

- `EquivalenceResult` serialization and schema validation,
- expanded `CandidateResult` serialization and schema validation for baseline, rejected, and promoted examples,
- logical fingerprint match/mismatch dispatch for physical-only actions,
- certificate-mode fail-closed behavior in P4,
- promotion metric delta math using contest-clock metrics,
- fast-gate reason-code mapping,
- promotion-gate decision matrix for fast-gate failure, no gain, equivalence failure, and pass,
- candidate-store/regression-log helper behavior,
- deterministic action admission and ranking from fixed `FeatureSnapshot` fixtures,
- non-executable status for P5+ recipe actions in P4,
- `clockopt.once` not admitted before P10.

### Integration Tests
Must cover at least:

- a full placeholder/no-op iteration with fake Vivado and fake RW worker, including scratch creation and rollback,
- a candidate that is legal and has fake Fmax gain but fails equivalence, proving promotion is blocked,
- a candidate that passes fake legality, gain, and equivalence, proving promotion calls `CheckpointManager.promote(...)` and reloads both engines,
- rejection paths that leave neither engine on the scratch checkpoint,
- candidate/equivalence artifacts written under the configured generated-artifact root.

Use real Vivado/RapidWright integration only where the test can stay bounded and stable.

### Golden Tests
Must cover at least:

- one rejected `CandidateResult`,
- one promoted `CandidateResult`,
- one passing exact-hash `EquivalenceResult`,
- one failing exact-hash `EquivalenceResult`.

### Negative Tests
Must cover at least:

- logical hash mismatch blocks promotion,
- missing equivalence artifact blocks promotion when equivalence is required,
- malformed certificate blocks promotion in `RECIPE_CERTIFICATE` mode,
- unimplemented P5+ action cannot be executed by the P4 controller,
- no-gain candidate is rejected even when legal and equivalent,
- route/hold/pulse failure rejects before promotion,
- rollback is called after every rejection that opened or touched scratch.

### Tcl Contract Tests
If `tcl/promotion_gate.tcl` is created, tests must prove:

- output is parseable,
- route/hold/pulse/contest fields are present,
- Tcl-side errors emit a distinct error record,
- no policy/action/equivalence decisions are encoded in Tcl.

### Benchmark-Facing Tests
Optional in P4:

- one representative real-tool smoke that proves the placeholder loop can initialize, validate, and roll back on a public DCP.

Do not build a benchmark qualification matrix in P4.

---

## Acceptance Checks
Phase 4 is complete only when all of the following are true:

- A schema-valid concrete `EquivalenceResult` exists.
- `CandidateResult` represents full candidate attempts without losing baseline compatibility.
- Exact logical-netlist fingerprinting exists for physical-only actions.
- `RECIPE_CERTIFICATE` mode fails closed until recipe-specific validators are implemented.
- The controller can run a full deterministic placeholder/no-op candidate iteration.
- Legal-but-nonequivalent candidates are rejected.
- Legal/equivalent/no-gain candidates are rejected.
- Passing candidates promote only through `CheckpointManager.promote(...)`.
- Every rejection after scratch validation reloads both Vivado and RapidWright from `official_output.dcp`.
- Candidate and regression artifacts explain each decision with stable reason codes.
- Deterministic policy consumes `FeatureSnapshot` and config thresholds only.
- No P5+ recipe, P8 bandit/stop-rule, P9 LLM, or P10 specialist action has leaked into the phase.

P4 is not complete merely because a loop function exists.

---

## Review Focus
The separate P4 reviewer should prioritize these failure modes:

- a legal-but-nonequivalent candidate can still promote,
- checkpoint file SHA-256 is confused with logical equivalence,
- `RECIPE_CERTIFICATE` mode accidentally passes without recipe-specific proof,
- fast gate and promotion gate responsibilities blur,
- `official_output.dcp` is overwritten outside `CheckpointManager`,
- rejection reloads only Vivado or only RapidWright,
- controller continues from rejected scratch state,
- no-gain candidates are promoted due to metric sign mistakes,
- action catalog executes future recipe IDs,
- `clockopt.once` is admitted early,
- policy reads raw tool reports instead of `FeatureSnapshot`,
- history/regression logging starts making P8-style policy decisions,
- schema/dataclass/golden fixtures drift.

---

## Repo-Memory Updates Required During P4
After any bounded seam that changes repo truth, update the relevant repo-memory artifacts in the same seam.

Minimum expected updates during P4:

- `docs/codex/repo_map.md` when P4 files are created,
- `docs/codex/module_ownership.md` when policy/validation/history ownership becomes concrete,
- `docs/codex/dependency_map.md` when promotion/equivalence/checkpoint coupling becomes concrete,
- `docs/codex/interface_inventory.md` for `CandidateResult`, `EquivalenceResult`, logical fingerprinting, promotion gate, artifact paths, and action catalog contracts,
- `docs/codex/test_inventory.md` if P4 test obligations are refined materially,
- `docs/codex/assumptions_ledger.md` when logical fingerprint feasibility is confirmed or narrowed,
- `docs/codex/open_issues_ledger.md` when the P4 fingerprint/artifact/schema decisions are resolved,
- `docs/codex/handoffs/` after each bounded seam and before any pause in work.

If P4 gate behavior changed and repo memory still describes the old placeholder contracts, the seam is not complete.

---

## Stop Conditions
Stop immediately and re-plan instead of widening the patch when any of the following happens:

- the patch now requires `recipes/*`,
- the patch now requires Java `EditService` real edit behavior,
- the patch now requires `tcl/physopt_presets.tcl` or `tcl/route_presets.tcl`,
- the patch now requires `policy/bandit.py`,
- the patch now requires `schemas/policy_request.schema.json` or `schemas/policy_response.schema.json`,
- the patch now requires `sessions/llm_client.py`,
- the controller begins executing P5+ action IDs,
- exact logical fingerprinting cannot be made stable enough for a negative mismatch test,
- promotion-gate code starts directly copying to `official_output.dcp`,
- rollback semantics become ambiguous after a failure path,
- policy thresholds are being hidden in code,
- history logging starts implementing P8 stop-rule behavior,
- the same high-risk files keep churning without converging test evidence.

If a later-phase dependency appears, finish only the current clean seam or prepare a smaller retry scope that stays inside P4.

---

## Human Checkpoint For Phase Exit
Before merging Phase 4, a human should verify:

- the chosen logical fingerprint method is credible for physical-only equivalence,
- legal-but-nonequivalent candidates cannot promote,
- no-gain candidates cannot promote,
- a promoted candidate immediately becomes the official output and both engines reload it,
- a rejected candidate leaves both engines on the previous official output,
- action catalog and ranking are deterministic and phase-gated,
- generated candidate/equivalence/regression artifacts are understandable,
- no recipe or LLM behavior was implemented early.

---

## Definition Of Done
Phase 4 is done when the repo has a test-backed deterministic candidate loop that establishes:

- concrete candidate-attempt result serialization,
- concrete equivalence result serialization,
- exact logical-hash equivalence for physical-only candidates,
- fail-closed certificate-mode plumbing for later topology-changing recipes,
- centralized fast and promotion gates,
- deterministic action admission/ranking scaffolding,
- durable candidate and regression records,
- correct promotion and rollback reload semantics across both engines,

and **nothing more** that belongs to later recipe, history/bandit, LLM, specialist, or benchmark-qualification phases.
