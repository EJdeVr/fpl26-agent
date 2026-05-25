# P5 Initial Recipe Portfolio

## Purpose
This brief defines the implementation boundary for **Phase 5: the first safe real optimization layer**.

Phase 5 activates only the cheap physical recipe family planned for this point in the project: the Vivado post-route physopt portfolio and bounded selective reroute recipes. It must preserve the Phase 4 validation stack and must not pull in later recipe, history, bandit, specialist, or runtime LLM behavior.

Use `AGENTS.md` and `docs/codex/invariants_checklist.md` for the durable rules. This brief adds only the Phase 5 scope, seams, interfaces, and stop conditions.

## Resume Note After P5.5
P5 seam 1 and seam 2 were implemented before the intermediary P5.5 checkpoint-lifecycle phase. If continuing P5 from seam 3, treat the older scratch/reload wording in this brief as superseded where it conflicts with `P5.5_dcp_load_optimization.md`:

- The "Current-State Assumptions" and completed seam descriptions below are historical where they describe the repo before P5 seam 1, P5 seam 2, or P5.5; use current code and the latest handoffs for implemented physopt/lifecycle files.
- The remaining original P5 implementation work starts at seam 3 selective reroute scope planning, followed by seam 4 selective reroute execution and seam 5 verification.
- `official_output.dcp` remains the durable contest best, but tools may be on a lifecycle-proven working-best or saved candidate generation.
- Low-level Vivado/RapidWright open/reload APIs remain literal; lifecycle/controller code decides when a call can be avoided.
- Recipe execution should save an explicit candidate DCP for evidence/promotion, but should not assume every recipe starts by reopening a scratch copied from official.
- Promotion must go through `CheckpointLifecycle.promote_saved_candidate(...)` or `CheckpointManager.promote(...)`, never direct recipe/session mutation of `official_output.dcp`.
- Rejection cleanup reloads dirty/stale required engines according to lifecycle proof; it does not unconditionally reload both engines from official unless using the path-based fallback.

## Post-Implementation Update - 2026-05-08
This brief is historical where it requires `EXACT_LOGICAL_HASH` for every P5 recipe or describes selective reroute as Vivado-side route mutation. The current Phase 5 implementation is:

- P5 physical-only actions declare `RECIPE_CERTIFICATE` through `P5_PHYSICAL_ONLY_EQUIVALENCE`; the promotion gate validates the recipe-provenance certificate independently before promotion.
- The semantic EDIF logical fingerprint remains available for `EXACT_LOGICAL_HASH` users and fallback/audit paths. It canonicalizes EDIF semantically, including bus representation, property ordering, and interface port declarations/directions.
- P5 physopt certificates validate only the whitelisted scoped Vivado command lines: `-routing_opt -path_groups <contest_group>` and `-placement_opt -routing_opt -path_groups <contest_group>`.
- P5 reroute certificates validate RW route damage, net-only Vivado repair, matching net scope, and immediate `report_route_status` route-clean evidence.
- Selective reroute now sends a bounded ranked branch candidate pool to RapidWright. RapidWright validates the actual routed DCP, skips site-local/control/duplicate/invalid candidates, selects up to `max_branches`, and reports `candidate_scope` rejection counts plus selected branch evidence.

---

## Phase Objective
Add the first real candidate-producing recipes while keeping promotion conservative.

The end state should be:

- `physopt.runtime` and `physopt.explore` executable through bounded Tcl/Python wrappers.
- `reroute.hot_branch` and `reroute.shared_subpath` executable through bounded scope planning and Vivado route repair.
- Every Phase 5 recipe declares `RECIPE_CERTIFICATE`; the certificate must prove the attempted mutation stayed inside the physical-only P5 surface. Exact semantic EDIF hashing remains a slower fallback or audit path when explicitly requested.
- Candidate execution uses the P5.5 lifecycle working-best/candidate flow when lifecycle proof is available, validates through Vivado, and promotes only through the promotion gate plus checkpoint lifecycle/manager primitives.
- Recipe parameters and thresholds live in `configs/action_presets.yaml` or typed config, not hidden code.

Timing gain is desired, but Phase 5 is not complete merely because a command ran. It is complete when cheap recipes can produce candidates that either promote or roll back with complete evidence.

---

## Source Context Used
- `AGENTS.md`
- `docs/sources/2_full_initial_strategy.pdf`
- `docs/sources/2_full_concrete_architecture.pdf`
- `docs/sources/3_revised_per_phase_implementation_plan.pdf`
- `docs/sources/3_Codex Realization Manual.pdf`
- Existing phase briefs, especially `P3_feature_extraction.md` and `P4_control_loop_and_equivalence.md`
- P4 handoffs under `docs/codex/handoffs/intra_phase/`, especially seam 5 and QA hardening notes from 2026-05-04
- `docs/codex/repo_map.md`, `interface_inventory.md`, `dependency_map.md`, `module_ownership.md`, `test_inventory.md`, `assumptions_ledger.md`, and `open_issues_ledger.md`
- Current code in `controller.py`, `policy/*`, `validation/*`, `sessions/*`, `types.py`, `configs/*`, `tcl/*`, Java worker shells, and P4 tests/tools
- Local API refs for Vivado physopt and selective route repair; official AMD UG835 `route_design` docs were also checked to resolve `route_design -unroute` scope semantics: https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/route_design

---

## Current-State Assumptions
- `P5_initial_recipe_portfolio.md` was a `TBD` placeholder before this user-requested brief was written. This is the expected target of this task, not a project-scope mismatch.
- No dedicated P4 phase-exit signoff file was found. Treat the latest P4 seam and QA handoffs plus the Phase 4 benchmark output as transition evidence, but require human confirmation before starting P5 implementation.
- P4 delivered `run_phase4_control_loop(...)`, `p4.validation_noop`, deterministic catalog/admission/ranking, candidate/regression artifacts, exact logical EDIF hashing, promotion gate rollback cleanup, and official logical fingerprint cache reuse.
- `ActionId` and `configs/action_presets.yaml` already include the four Phase 5 action IDs.
- `policy/action_catalog.py` currently marks all real recipe actions `NOT_IMPLEMENTED`, and `rules.py` only admits the P4 scaffold as executable.
- Current P4 code has no phase-neutral "implemented recipe" status and the P4 controller intentionally refuses non-noop execution. P5 must add an explicit non-scaffold executable recipe state and a P5 execution path instead of reusing `P4_SCAFFOLD` for real recipes.
- `FeatureSnapshot` has aggregate pathology features. It does not carry the exact net/pin lists needed for selective reroute.
- `VivadoSession` has bounded helpers for checkpoint open/save, contest metrics, critical paths, fast gate, and logical EDIF export. It has no physopt or route-preset wrapper yet.
- No `src/fpl26_agent/recipes/` package exists yet.
- `java/rw_worker/EditService.java` is a shell only. P5 should not depend on Java edit expansion unless a documented blocker forces a re-scope.
- `tcl/physopt_presets.tcl` and `tcl/route_presets.tcl` do not exist.
- The Phase 4 benchmark summary for 12 public DCPs showed expected no-gain placeholder rejection, clean scratch cleanup, unchanged official hashes, and passing equivalence smoke.

---

## Uncertainty And Conservative Resolution
- The source PDFs describe selective reroute and sometimes mention RapidWright selective unroute support. This brief originally resolved P5 as a Vivado-side bounded route recipe. That decision was superseded: current P5 uses bounded RapidWright branch/subtree route damage followed by bounded Vivado net repair.
- Local API refs mention `route_design -nets` and `-preserve`; official UG835 also documents `route_design -unroute` with `-nets` or `-pins`. If implementation relies on `-unroute`, update the Vivado API ref in the implementation seam, because this brief-only task cannot edit API refs.
- Since `FeatureSnapshot` lacks exact route scope names, selective reroute may query fresh `ContestCriticalPath` objects through `VivadoSession.query_contest_clock_and_critical_paths(...)` before planning. Do not broaden `FeatureSnapshot` schema unless this narrow approach cannot work.
- If either `physopt.runtime` or `physopt.explore` broadens beyond the whitelisted physical-only command lines, reject the candidate and block or narrow that preset. Do not use the P5 physical-only certificate to bless arbitrary phys_opt topology changes.

---

## Phase Boundary
### Include
- Recipe base interface and recipe result/provenance objects internal to Python.
- Versioned recipe provenance artifacts for P5 physical-only attempts. For current P5 these artifacts are also the validated physical-only recipe certificates; they are not P6 topology-changing certificates.
- Vivado post-route physopt wrappers for `physopt.runtime` and `physopt.explore`.
- Selective reroute wrappers for `reroute.hot_branch` and `reroute.shared_subpath`.
- Bounded Tcl preset files for physopt and route operations.
- P5-only action catalog/admission/ranking updates for those four action IDs.
- Controller recipe dispatch from selected action to scratch mutation, save, gate, promote, or rollback.
- Unit, integration, golden/negative, and bounded real-tool smoke coverage for the new recipe families.
- Repo-memory and handoff updates during implementation when code changes make them stale.

### Exclude
- Online LLM calls, LLM schemas, or OpenRouter client code.
- Clustered replication, topology-changing certificates beyond existing fail-closed handling, Java replication/edit services, and sink reassignment.
- Detour-guided movement, fence-aware movement, pblock repack, block-register recipes, tightened-clock bootstrap, clock optimization, or clock-sensitive physopt wrappers.
- Persistent history, contextual bandit, benchmark-specific policy overrides, learned ranking, or P8 stop-rule systems.
- Broad implementation reruns, global re-place, unrestricted Tcl, arbitrary ECO commands, or full benchmark qualification matrix.
- Other schema/dataclass/DTO changes unless a seam proves they are strictly necessary and documents the boundary.

---

## Operating Model
- One primary mutable implementation thread is normally enough.
- Human review is required at phase exit.
- Separate read-only QA is optional for normal P5 seams, but becomes necessary if a seam touches schemas, Java DTO/edit behavior, promotion/equivalence semantics, checkpoint ownership, or a broader Tcl command surface.
- Keep P4 test compatibility. Existing P4 placeholder behavior should not regress while P5 adds a new control path.

---

## Files Likely In Scope
- `src/fpl26_agent/recipes/base.py`
- `src/fpl26_agent/recipes/physopt_portfolio.py`
- `src/fpl26_agent/recipes/selective_reroute.py`
- optional `src/fpl26_agent/recipes/__init__.py`
- `tcl/physopt_presets.tcl`
- `tcl/route_presets.tcl`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `src/fpl26_agent/history/candidate_store.py` only for append-only recipe provenance artifact writing
- `schemas/recipe_provenance.schema.json`
- `configs/action_presets.yaml`
- `configs/default.yaml` and `src/fpl26_agent/config.py` only for named P5 recipe parameters or timeouts that must be typed
- `tests/unit/`, `tests/integration/`, and `tests/golden/`
- repo-memory and handoff files during implementation, as required by `AGENTS.md`

## Files Out Of Scope Unless Blocked
- `schemas/policy_request.schema.json`
- `schemas/policy_response.schema.json`
- `src/fpl26_agent/policy/bandit.py`
- `src/fpl26_agent/policy/llm_policy.py`
- `src/fpl26_agent/sessions/llm_client.py`
- `src/fpl26_agent/history/action_history.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- Java DTO files
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/recipes/detour_local_move.py`
- `src/fpl26_agent/recipes/block_register_opt.py`
- `src/fpl26_agent/recipes/localized_pblock_repack.py`
- `src/fpl26_agent/recipes/tightened_clock_bootstrap.py`
- `src/fpl26_agent/recipes/clock_opt.py`
- `configs/public_benchmarks.yaml`
- `tests/benchmarks/`
- `tcl/promotion_gate.tcl`, unless P5 exposes a proven gap in the existing Python-composed promotion gate

---

## Required Interface Contracts
### Recipe Base Contract
Each recipe takes explicit inputs:

- selected catalog entry or action ID plus params,
- current `FeatureSnapshot`,
- explicit candidate checkpoint path managed by the controller/lifecycle path, with path-based fallback allowed to clone from `official_output.dcp`,
- contest clock name,
- config thresholds/presets,
- the bounded Vivado session interface,
- optional fresh contest critical paths for selective reroute.

Each recipe returns explicit outputs:

- mutated scratch checkpoint path, or a fail-closed recipe failure before promotion,
- exact action params actually used,
- declared equivalence mode, currently `RECIPE_CERTIFICATE` for P5 physical-only recipes,
- recipe provenance object plus append-only artifact path,
- optional reject-only fast-gate evidence if freshly produced,
- stable reason code on recipe failure.

Recipes must not:

- mutate the original input DCP,
- overwrite `official_output.dcp`,
- call promotion/equivalence directly,
- parse raw timing reports outside existing parser surfaces,
- leave Vivado or RapidWright intentionally on a rejected scratch checkpoint.

### Recipe Provenance Contract
P5 must not hide scope evidence inside free-form logs or overload `CandidateResult.action_params` with large recipe data.

Required default approach:

- add a small versioned `recipe_provenance` JSON artifact, schema-backed by `schemas/recipe_provenance.schema.json`,
- write it through `CandidateStore` or an equivalent append-only run-artifact writer before calling promotion gate for a mutated scratch,
- use the candidate ID as the stable join key between candidate, regression, equivalence, and recipe provenance artifacts,
- keep `CandidateResult.action_params` to the exact normalized action parameters used by the recipe,
- avoid changing `CandidateResult` unless the seam explicitly chooses a schema update and runs the required schema/golden/interface tests.

The provenance artifact must include at least:

- `schema_version`, `candidate_id`, `iteration`, `action_id`, `preset_ref`, and `equivalence_mode`,
- normalized action params actually used,
- scratch checkpoint path and mutation status,
- recipe name and implementation version/tag if available,
- scope kind and bounded scope data, such as net names, pin names, source contest-path indexes, reason tags, route mode/directive, and timeout used,
- a stable scope digest suitable for in-run no-repeat guards,
- stable failure reason code when planning or mutation fails.

The artifact must not include raw timing reports, unbounded Tcl text, or topology-changing equivalence certificate semantics. Current P5 uses the same provenance artifact as a physical-only certificate; P6 still owns replicated-cone and other topology-changing certificate shapes.

### Tcl Preset Contract
Tcl files expose named procedures, not arbitrary command pass-through.

Required behavior:

- emit stable `FPL26_PHYSOPT_PRESET ...` or `FPL26_ROUTE_PRESET ...` records,
- fail with stable error records when preset names, directives, nets, or pins are invalid,
- log the exact directive/options/net/pin scope used,
- avoid policy decisions and promotion decisions.

### Action Catalog And Policy Contract
Only these actions may become executable in P5:

- `physopt.runtime`
- `physopt.explore`
- `reroute.hot_branch`
- `reroute.shared_subpath`

They must declare `RECIPE_CERTIFICATE` in the current catalog. Future actions may remain visible for ranking tests, but must stay non-executable with explicit block reasons. `clockopt.once` remains blocked until P10.

P5 must introduce an explicit non-scaffold executable recipe state, for example `IMPLEMENTED`, or an equivalently clear recipe-available state in the action catalog. Do not mark real P5 recipes as `P4_SCAFFOLD`.

Only a recipe whose implementation seam is complete may be marked executable. Earlier P5 seams may add the action metadata and recipe interface, but the action must remain non-executable until the matching wrapper, provenance, tests, and controller dispatch exist.

Admission for P5 execution must use `current_phase=5` or an equivalent explicit phase argument. P4 placeholder behavior must remain compatible: existing P4 tests/tools should still run a validation-only no-op path and must not accidentally execute real P5 actions.

If `ImplementationStatus` expands, update policy tests and interface inventory in the same seam.

### Controller Contract
The controller should orchestrate recipes; it should not contain recipe logic.

Required behavior:

- initialize the P5.5 working-best lifecycle state before P5 recipe selection,
- select only executable Phase 5 actions,
- create or reserve the explicit candidate path before a recipe mutates state,
- run the selected recipe on the lifecycle-proven current design when available, or on an explicitly opened scratch in path-based fallback,
- save the mutated candidate before promotion gate,
- call `run_promotion_gate(...)`,
- update current best only from a promoted `CandidateResult`,
- rebuild feature state from lifecycle-proven clean best after promotion before making another recipe decision,
- avoid retrying the exact same failed action preset/scope in the same run,
- preserve `run_phase4_control_loop(...)` behavior or provide compatibility for existing P4 tests/tools.

The no-repeat guard above is a local safety guard, not P8 history/bandit behavior. Its key must be at least `(action_id, normalized_params)` and must include the recipe provenance scope digest when the recipe has a scope. Do not use action ID alone, because later phases may add multiple presets or scopes for the same recipe family.

P5 wrappers must pass explicit per-action or per-recipe timeouts to Vivado commands. Do not let an action whose configured or estimated runtime exceeds `vivado.command_timeout_sec` silently inherit the default session timeout.

### Validation And Rollback Contract
P5 must reuse Phase 4 gate semantics:

- Vivado fast gate and promotion gate remain authoritative.
- No recipe bypasses hold, pulse-width, route-status, contest-clock gain, or equivalence checks.
- Rejected candidates restore through lifecycle dirty/stale cleanup or path-based `CheckpointManager.rollback(...)`, and delete scratch/candidate files only after cleanup succeeds.
- Promotion occurs only through `CheckpointLifecycle.promote_saved_candidate(...)` or path-based `CheckpointManager.promote(...)`.
- Physical-only P5 equivalence uses a validated recipe certificate. Exact semantic EDIF hashing is still available for actions or fallback paths that explicitly request `EXACT_LOGICAL_HASH`.

---

## Recipe Behavior
### Physopt Portfolio
Initial presets:

- `physopt.runtime`: use the configured directive from `configs/action_presets.yaml`, currently `RuntimeOptimized`.
- `physopt.explore`: use the configured directive from `configs/action_presets.yaml`, currently `Explore`.

Rules:

- In the P5.5 optimized path, run on the lifecycle-proven current Vivado best and save the current design to the candidate path. Path-based fallback may still open an explicit scratch.
- Use post-route `phys_opt_design` through `tcl/physopt_presets.tcl`.
- Save the optimized design to the explicit candidate DCP before promotion gate.
- Use an explicit timeout from action params or typed config. `physopt.explore` must not inherit the current 300-second default Vivado command timeout while its configured estimated runtime is longer.
- Do not use `-retime`, `-force_replication_on_nets`, clock optimization, or clock/tightened-clock flows in P5.
- Any additional physopt option must be named in config/action presets and justified as physical-only before admission.
- If the physical-only certificate cannot validate the scoped command line, reject and block/narrow the offending preset instead of weakening equivalence. If the semantic exact-hash fallback is used and detects a logical change, reject.

### Selective Reroute
Historical note: this subsection predates the hybrid RW-local-damage implementation. Current selective reroute uses `max_branches`/`max_subpaths`, `damage_mode`, and `repair_mode`; Vivado `route_mode` and `max_nets` wording below is retained only as original planning context and is superseded by the current interface inventory.
Initial presets:

- `reroute.hot_branch`: choose a small net or pin scope from the worst contest paths.
- `reroute.shared_subpath`: choose a small scope from nets or path branches repeated across top contest paths.

Rules:

- Scope comes from fresh structured contest critical path evidence, not free-form reports.
- Historical original scope limits mentioned `max_nets`, `max_subpaths`, `route_mode`, and route directive. Current P5 reroute scope limits are `max_branches` and, for shared-subpath, `max_subpaths`; repair behavior is selected by RW-provided `repair_scope`.
- Persist the exact net/pin names, source path indexes, reason tags, and route command mode.
- Empty, unresolved, duplicate-only, or over-limit scope fails before route mutation.
- Prefer `route_design -unroute` plus bounded `route_design` on selected nets or pins only after command semantics are verified against the installed Vivado version.
- Treat targeted `route_design -nets` or `-pins` modes as explicit route modes, not a generic "timing repair" claim. Vivado's targeted net/pin routing has mode-specific timing behavior, so any use of `-delay`, `-auto_delay`, `-directive`, or default quick routing must be named in params/provenance and tested.
- Do not run broad global reroute as a substitute for selective reroute.
- Do not fix routes globally or mark unrelated nets fixed unless explicitly configured and reviewed.
- Save the repaired design back to scratch before promotion gate.

---

## Recommended Bounded Seams
### Seam 1 - Recipe interface and P5 gate preparation
Inputs:

- P4 catalog/admission/ranking behavior
- current `ActionId` and action presets

Outputs:

- `recipes/base.py` with a small internal recipe interface
- explicit action-catalog executable status design for real recipes
- tests proving real P5 actions remain non-executable until their recipe implementation seams mark them executable

Files in scope:

- `src/fpl26_agent/recipes/base.py`
- optional `src/fpl26_agent/recipes/__init__.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py` if needed for non-scaffold executable status
- `tests/unit/`

Files out of scope:

- `controller.py`
- Tcl presets
- Java
- schemas

Acceptance checks:

- recipe result/provenance shape is explicit and physical-only by default for P5
- real P5 recipes cannot be made executable by reusing `P4_SCAFFOLD`
- catalog still blocks all real actions at the end of this seam unless a recipe has been implemented in the same seam
- P4 placeholder tests still pass

Tests:

- unit tests for recipe base objects and catalog metadata
- unit tests for the new executable recipe status and `current_phase=5` admission
- regression test that `clockopt.once` stays blocked

Stop conditions:

- the interface needs schema/DTO changes
- the seam starts executing recipes
- future actions become executable accidentally
- real recipes need to be represented as P4 scaffold actions

### Seam 2 - Physopt portfolio execution
Inputs:

- recipe base from Seam 1
- `physopt.runtime` / `physopt.explore` action presets
- P5.5 lifecycle working-best/candidate state, with path-based scratch fallback when lifecycle proof is unavailable

Outputs:

- `physopt_portfolio.py`
- `tcl/physopt_presets.tcl`
- bounded `VivadoSession` physopt wrapper if needed
- controller path that can execute physopt candidates and hand them to promotion gate

Files in scope:

- `src/fpl26_agent/recipes/physopt_portfolio.py`
- `tcl/physopt_presets.tcl`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `src/fpl26_agent/history/candidate_store.py`
- `schemas/recipe_provenance.schema.json`
- `configs/action_presets.yaml`
- tests

Files out of scope:

- selective reroute
- Java edit files
- policy schemas and LLM code
- specialist physopt/clock/tightened-clock wrappers

Acceptance checks:

- `physopt.runtime` can execute end-to-end through fake integration and at least one bounded real-tool smoke when available
- `physopt.explore` is callable deterministically or remains explicitly blocked with a reason
- recipe output records exact directive/options used
- recipe provenance artifact is written and schema-valid for every mutated candidate
- recipe wrapper uses an explicit timeout that can cover the configured action runtime
- recipe-certificate equivalence is required before promotion
- rejection restores dirty/stale required engines and keeps path-based official reload fallback available

Tests:

- unit tests for directive validation and preset parsing
- unit tests for timeout selection and provenance payload shape
- Tcl contract tests for parseable success/error records
- fake integration tests for promote and reject paths
- opt-in real Vivado smoke on one public DCP or benchmark-like DCP

Stop conditions:

- Vivado option support cannot be verified
- physopt certificate evidence cannot prove the whitelisted physical-only command line on representative DCPs
- hold or pulse-width failures are ignored instead of rejected
- controller begins implementing recipe logic inline

### Seam 3 - Selective reroute scope planning and route Tcl contract
Inputs:

- current `FeatureSnapshot`
- fresh `ContestCriticalPath` objects from Vivado
- `reroute.hot_branch` / `reroute.shared_subpath` action params

Outputs:

- bounded reroute plan object or artifact
- `tcl/route_presets.tcl` command contract
- no controller execution yet

Files in scope:

- `src/fpl26_agent/recipes/selective_reroute.py`
- `tcl/route_presets.tcl`
- `src/fpl26_agent/sessions/vivado_session.py` only for bounded route helper parsing
- `configs/action_presets.yaml` only for explicit route params
- tests

Files out of scope:

- Java edit service
- promotion/equivalence changes
- broad controller loop changes
- benchmark overrides

Acceptance checks:

- `hot_branch` scope is bounded by configured max net/pin count
- `shared_subpath` scope is bounded by configured max subpath/net count
- unresolved or empty scopes fail before mutation
- exact scope and reason tags are persisted
- scope digest is stable and is suitable for the no-repeat guard
- Tcl wrapper can unroute/route only the supplied scope or fail closed

Tests:

- unit tests for hot-branch and shared-subpath scope builders
- unit tests for normalized scope digest stability
- negative tests for empty, duplicate, unresolved, and over-limit scope
- Tcl contract tests for route preset output and error records

Stop conditions:

- fresh contest path evidence is insufficient to identify scope
- route commands require global reroute to make progress
- route command behavior cannot be verified against installed Vivado
- planning starts depending on Java edit behavior

### Seam 4 - Selective reroute execution and controller integration
Inputs:

- reroute plan from Seam 3
- P5.5 lifecycle working-best/candidate state, with path-based scratch fallback when lifecycle proof is unavailable
- bounded route Tcl wrapper

Outputs:

- executable `reroute.hot_branch` and/or `reroute.shared_subpath`
- saved scratch candidate routed through `run_promotion_gate(...)`
- candidate/regression/equivalence artifacts with scope provenance

Files in scope:

- `src/fpl26_agent/recipes/selective_reroute.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `src/fpl26_agent/history/candidate_store.py`
- `schemas/recipe_provenance.schema.json`
- `tcl/route_presets.tcl`
- tests

Files out of scope:

- physopt behavior beyond preserving Seam 2
- Java edit expansion
- P8 history/bandit logic
- P6/P7/P10 recipes

Acceptance checks:

- at least one selective reroute action executes end-to-end with fake sessions
- bounded real-tool smoke is attempted or a documented tool blocker is recorded
- route/hold/pulse failures reject and roll back
- P5 physical-only certificate validates for promoted candidates; if exact semantic hashing is used as an audit/fallback, the logical fingerprint must match
- rejected scratch cleanup remains deterministic
- repeated failed scoped attempts are suppressed by `(action_id, params, scope_digest)`, not action ID alone

Tests:

- fake integration tests for route success, no-gain rejection, fast-gate failure, and equivalence failure
- fake integration tests proving a failed scoped attempt does not block a different scope for the same action ID
- regression tests that unrelated future actions remain blocked
- opt-in real Vivado smoke on a DCP where a bounded reroute scope exists

Stop conditions:

- selective route scope expands beyond configured limits
- unrelated routing is intentionally disturbed without explicit approval
- P5 physical-only certificate validation fails, or exact semantic logical hash changes when that fallback/audit path is used
- cleanup/reload failure is swallowed

### Seam 5 - Phase verification and handoff
Inputs:

- completed physopt and selective reroute seams

Outputs:

- updated repo memory and handoff memo
- full targeted test evidence
- concise phase-exit summary of promoted/rejected real-tool candidates

Files in scope:

- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/`
- `schemas/recipe_provenance.schema.json` only for final schema/doc consistency fixes
- tests only as needed for final regression fixes

Files out of scope:

- new recipe families
- new benchmark qualification matrix
- new runtime policy systems

Acceptance checks:

- repo memory reflects actual P5 interfaces and file status
- handoff records commands, real-tool observations, accepted/rejected outcomes, and remaining risks
- no generated DCPs or large artifacts are committed

Tests:

- full unit discovery
- golden discovery
- integration discovery, with real-tool tests skipped cleanly unless configured
- at least one documented real-tool Phase 5 candidate attempt per recipe family, or explicit blocker

Stop conditions:

- final verification exposes schema/checkpoint/equivalence drift
- a later-phase dependency is required to make Phase 5 pass
- test fixes start changing recipe scope instead of correcting the implemented seams

---

## Required Tests
### Unit
- recipe base serialization/provenance helpers
- action preset parsing for all four P5 actions
- explicit executable recipe status without reusing `P4_SCAFFOLD`
- no-repeat guard keys that distinguish action ID, normalized params, and scope digest
- per-action timeout selection for physopt and route wrappers
- physopt directive allowlist/blocklist behavior
- reroute scope planning for hot branch and shared subpath
- action admission/ranking with `current_phase=5`
- future action blocking, especially `clockopt.once`

### Integration
- fake-session physopt candidate promote/reject paths
- fake-session selective reroute candidate promote/reject paths
- controller creates or reserves the candidate path before mutation and calls promotion gate after save
- rejected candidates restore only dirty/stale required engines, with path-based fallback still reloading official output
- candidate/regression/equivalence artifacts are joined with a schema-valid recipe provenance artifact

### Golden And Negative
- schema-valid `CandidateResult` examples for rejected and promoted P5 physical-only candidates
- schema-valid `recipe_provenance` examples for physopt and selective reroute attempts
- P5 physical-only certificates validate for cheap physical recipes
- certificate failure, malformed proof, or semantic logical-hash mismatch blocks promotion
- unresolved reroute net/pin scope fails before mutation
- unsupported Tcl preset or directive fails closed

### Benchmark-Facing
- Representative, bounded real-tool smoke on a public or benchmark-like DCP for physopt.
- Representative, bounded real-tool smoke for selective reroute when a safe scope exists.
- Do not create a broad public benchmark qualification matrix in P5.

---

## Exit Criteria
Phase 5 is complete when:

- `recipes/base.py`, `physopt_portfolio.py`, and `selective_reroute.py` exist and are tested.
- `tcl/physopt_presets.tcl` and `tcl/route_presets.tcl` expose bounded, parseable procedures.
- Exactly the four P5 action IDs can be executable; future actions remain blocked.
- Recipe parameters and route/physopt directives are config or action-preset driven.
- At least one physopt recipe and one selective reroute recipe can run through candidate mutation, save, fast gate, promotion gate, recipe-certificate equivalence, and promote/rollback.
- Rejections leave required engines clean on the current best generation and clean rejected scratch/candidate files when rollback succeeds.
- Candidate/regression/equivalence artifacts are joinable with recipe provenance artifacts that explain action params, recipe scope, gate verdicts, and certificate/equivalence evidence.
- No online LLM, bandit/history policy, topology-changing recipe, detour movement, specialist wrapper, pblock, tightened-clock, or clock optimization behavior is introduced.

---

## Review Guidance
Review P5 diffs for:

- P5 actions admitted before their recipe seam proves execution and tests
- real recipes marked as `P4_SCAFFOLD` instead of a P5 executable recipe status
- `official_output.dcp` copied outside `CheckpointLifecycle` or `CheckpointManager`
- recipe code running promotion/equivalence directly
- Tcl wrappers accepting arbitrary command strings
- physopt presets that can change logical topology
- route scopes that silently become global
- route/physopt commands inheriting too-short default Vivado timeouts
- hidden constants in route/physopt selection
- recipe scope evidence hidden only in free-form logs or oversized `action_params`
- failed-action suppression keyed only by action ID
- `FeatureSnapshot` schema changes used to smuggle raw path reports
- Java edit expansion without explicit re-scope
- future recipe IDs becoming executable
- `clockopt.once` admitted early

Separate QA becomes necessary if any of those risks touch schema, Java, promotion/equivalence, checkpoint cleanup, or broad Tcl behavior.

---

## Failure Modes And Stop Conditions
Stop and re-plan instead of widening scope when:

- a recipe needs topology-changing equivalence
- a P5 physical-only certificate cannot independently validate the mutation surface
- selective reroute needs Java edit service changes
- Vivado cannot verify the requested physopt or route command semantics
- a route scope cannot be bounded by config/action preset limits
- a recipe changes the semantic logical EDIF hash when exact-hash fallback/audit is used
- rejected scratch cleanup or engine reload becomes ambiguous
- controller changes break P4 placeholder-loop compatibility
- P5 executable status cannot be added without weakening P4 no-op isolation
- provenance requires P6 topology-changing certificate semantics or P8 history enrichment
- action selection starts using persistent history, bandit rewards, benchmark overrides, or LLM arbitration
- implementation requires P6, P7, P8, P9, or P10 files

If a small inconsistency appears, resolve conservatively by blocking the risky preset/action and recording the issue. If the inconsistency changes Phase 5 scope, record it as an open issue and stop for human direction.
