# P7 Detour Move

## Phase 7 Completion Criteria

Phase 7 is complete only when all of the following are true.

Implementation:

- Both P7 actions are implemented through one shared movement engine:
  - `move.detour_guided`
  - `move.detour_guided_fence_aware`
- The two actions differ only by normalized params, caps, fence/search policy, and admission policy. They must not become two unrelated algorithms.
- Both actions have explicit presets in `configs/action_presets.yaml`.
- Both actions have normalized params, hard safety caps, and tests for invalid or unsafe params.
- The action catalog, policy rules, action ranker, controller, worker client, Java worker, recipe, benchmark, and tests all agree on the P7 action ids and parameter names.
- `run_phase7_control_loop` exists early and delegates through the normal lifecycle-backed control loop with `current_phase=7`.
- The controller is wired before the benchmark seam, so the P7 benchmark can run through the real controller instead of a direct-worker-only surrogate.
- P7 uses `EquivalenceMode.EXACT_LOGICAL_HASH` unless a dedicated, fully validated `detour_physical_move_v1` recipe-certificate path is implemented in the same phase.
- No P5 physical-only provenance or P6 clustered-replication certificate is reused as the P7 equivalence proof.
- Future P8/P9/P10 actions remain blocked.

Movement algorithm:

- The planner uses latest Vivado contest critical paths plus the current RapidWright feature snapshot.
- The planner selects high-detour timing branches and physically movable existing cells only.
- Supported moved cells are limited to already-existing movable CLB/SLICEL/SLICEM LUT and FF leaf cells unless a later seam explicitly proves a broader class.
- The planner rejects locked/fixed cells, hard macros, clock buffers, carry/dedicated chains, ambiguous macro/site packing, broad control/clock-risk cases, and any object whose impacted nets cannot be enumerated before mutation.
- Target search reuses existing `PlacementSearch` legality and placement-quality evidence.
- Target ranking uses detour relief, source-to-target distance reduction, target legality, local headroom, clock-region cost, hard-block penalty, route-fragility risk, and fence evidence for the fence-aware action.
- `move.detour_guided` remains conservative: tiny moved-cell count, short radius, empty-site-only by default, same clock region required or strongly preferred.
- `move.detour_guided_fence_aware` uses the same apply path but adds an explicit fence/window around the detoured timing region and ranks candidates by fence position, hard-block avoidance, route pressure, headroom, and clock-region span.
- Occupied-site/free-BEL targets are disabled by default for the conservative action and may be enabled for fence-aware only behind explicit caps and P6-quality site/BEL/control-set proof.

Plan/apply contract:

- P7 has explicit worker methods, such as `detour_move_plan` and `detour_move_apply`.
- The read-only planner returns a deterministic `movement_plan` or a structured rejection.
- The movement plan contains `plan_digest` and `scope_digest` with P7-specific prefixes, such as `detour-move-plan-sha256:` and `detour-move-scope-sha256:`.
- The plan includes source checkpoint identity, normalized params, selected critical-path/branch evidence, moved-cell before placement, target placement, target legality evidence, impacted nets, repair scope, fence evidence, score components, and rejection bucket summaries.
- The apply endpoint revalidates source checkpoint identity, plan digest, original site/BEL, target legality, caps, moved-cell scope, and repair-net scope.
- The apply endpoint explicitly unroutes only declared impacted nets. It must not rely on `Cell.unplace()` to remove route damage.
- The apply endpoint moves existing cells only, writes one candidate DCP to the lifecycle-provided path, and returns changed-object evidence and repair scope.
- The apply endpoint returns structured rejection reasons and cleans up or reloads cleanly on failure.

Recipe/lifecycle/signoff:

- `src/fpl26_agent/recipes/detour_local_move.py` exists and follows the lifecycle shape used by P6 clustered replication.
- The recipe calls read-only plan before mutation, validates the plan, calls apply, opens the candidate in Vivado, runs targeted route repair, saves the candidate, records movement proof/provenance, and returns a normal recipe result.
- Vivado repair is bounded to declared repair nets and uses the existing targeted route-repair path, initially `targeted_nets_delay`.
- Broad `place_design`, broad global `route_design`, broad legalization, silent pin repair, sink reassignment, logical duplication, retiming, resynthesis, and EDIF mutation are not allowed.
- The promotion gate remains the final authority for route status, hold, pulse width, contest-clock Fmax, exact logical equivalence, promotion, and rollback.
- Positive-gain candidates promote immediately through the existing official-output lifecycle.
- Rejected candidates preserve enough evidence to understand whether the failure came from planning, apply, Vivado repair, fast gate, exact hash, no-gain, or promotion.

Movement proof and certificate readiness:

- Every mutated movement attempt writes a movement proof/provenance artifact.
- The movement proof artifact includes enough information to become or validate a future `detour_physical_move_v1` certificate.
- If P7 remains on exact logical hash, the movement proof is audit evidence only and must not be passed to the promotion gate as a recipe certificate.
- If P7 changes either action to `RECIPE_CERTIFICATE`, the phase must also add a dedicated schema, writer, digest, and validator for `detour_physical_move_v1`.
- A valid movement proof records same logical cells, same logical nets, same logical connectivity, same moved-cell identity/properties, moved physical cells, target legality, impacted nets, repair scope, route-preservation claims, and final Vivado signoff references.

Benchmark:

- `tools/phase7/run_recipe_portfolio_benchmark.py` exists after the user copies the Phase 6 benchmark into `tools/phase7`.
- The copied benchmark is modified only after the minimal P7 controller, planner, apply, and recipe path can support a real full control-loop attempt.
- The P7 benchmark is a full-run benchmark, not only a planner diagnostic harness.
- The P7 benchmark can run forced scenarios for both movement actions and a P7 policy scenario.
- The benchmark records movement plan/apply artifacts such as `rw_detour_move_plan_0001.json` and `rw_detour_move_apply_0001.json`.
- The benchmark classifies P7 safety using exact-hash movement semantics, not P6 replication-certificate expectations.
- After the benchmark seam lands, every subsequent seam includes mandatory benchmark execution, result analysis, implementation fixes, and reruns until the seam's functionality is correct or a structured blocker is documented.

Verification:

- Unit tests cover params, policy gating, digest stability, worker-client validation, target scoring, target legality, route-scope validation, movement proof shape, and no-repeat keys.
- Java tests cover read-only planning, source-cell filtering, target search, apply revalidation, impacted-net unroute scope, and failure cleanup.
- Integration tests cover full controller attempts, apply response validation, recipe rejection paths, Vivado repair, exact-hash validation, candidate artifact writing, and controller selection.
- Existing P5 and P6 tests still pass for any shared helper touched by P7.
- The P7 benchmark has been run on at least one relevant benchmark DCP for each enabled movement scenario and on policy mode.
- Benchmark results are analyzed and summarized in the P7 handoff/signoff, including promoted gains, clean structured rejections, unresolved blockers, artifact paths, and remaining risks.

Documentation:

- Repo-memory docs are updated only for durable facts introduced by P7.
- The P7 handoff/signoff records exact commands, benchmark filters, benchmark output paths, test commands, results, blockers, and whether occupied-site movement and recipe-certificate mode are enabled or still blocked.
- Phase 7 does not leave future P8/P9/P10 actions enabled.

## Rewritten Phase 7 Brief

### Purpose

Phase 7 implements bounded, detour-guided physical movement of existing cells to relieve route detours on contest-critical timing paths. It is a local physical perturbation phase: move very little, prove exactly what changed, repair only declared damage, and let Vivado plus exact logical hash decide whether the candidate is real.

The benchmark should be implemented as soon as it can produce a real full run through the controller. That means the phase implements the controller skeleton first, then the minimum planner/apply/recipe path, then the benchmark. Planner quality and policy tuning happen after the benchmark exists and are driven by benchmark output.

This brief does not replace `AGENTS.md`; it narrows the P7 work. The current repository state is leading over the source PDFs where they differ.

### Design Direction

The P7 control flow follows the pattern used by timing-driven FPGA placers and the implementation tool guidance discussed before this rewrite:

- Rank timing-critical movement opportunities using criticality, detour evidence, and physical cost.
- Constrain legal move space with a local search window or explicit fence.
- Apply only a small local move.
- Repair incrementally rather than reimplementing placement or routing globally.
- Treat RapidWright placement checks as necessary but not sufficient.
- Treat Vivado as final authority for route legality, hold, pulse width, and contest-clock timing.

The P7 implementation should reuse the strongest current repo pattern: P6 clustered replication's plan-before-apply flow. Reuse the control-flow concepts, validation style, lifecycle integration, plan/scope digests, worker response validation, failed-scope suppression, and placement evidence. Do not reuse the P6 topology certificate, ECO/fanout editing, sink partitioning, or equivalent-driver rewiring.

### Current-State Assumptions

- P5 and P5.5 are signed off and must not regress.
- P6 clustered replication is implemented and is the best local example of plan/apply/lifecycle integration.
- P6 currently owns rich `PlacementSearch` target legality and placement diagnostic evidence. P7 should reuse it.
- `move.detour_guided` and `move.detour_guided_fence_aware` already exist in the action catalog as Phase 7 actions with `EXACT_LOGICAL_HASH` and `NOT_IMPLEMENTED`.
- `configs/action_presets.yaml` currently has only a rough `move.detour_guided` placeholder.
- `src/fpl26_agent/controller.py` currently supports implemented P5/P6 execution paths only.
- `src/fpl26_agent/recipes/base.py` and `schemas/recipe_provenance.schema.json` are P5-oriented and assume `RECIPE_CERTIFICATE`; P7 exact-hash movement proof needs new or generalized artifact handling.
- `tools/phase6/run_recipe_portfolio_benchmark.py` is a rich lifecycle and forensic benchmark. The P7 benchmark must adapt it after the P7 full-loop path exists.

### Include

- P7 movement params, presets, hard caps, and policy gates.
- Early `run_phase7_control_loop` skeleton.
- Controller recognition of P7 movement actions.
- Read-only movement planning.
- Minimal conservative movement planner before benchmark.
- Fence-aware movement parameters and minimal fence evidence before benchmark.
- P7 worker-client and worker-server plan/apply methods.
- Reuse of `PlacementSearch` target legality, bucket summaries, and BEL-local evidence.
- Bounded RapidWright unplace/place/unroute for selected moved cells and declared impacted nets.
- Targeted Vivado route repair of declared repair nets.
- Exact logical-hash validation.
- Movement proof/provenance artifacts.
- Controller and recipe integration for forced full P7 actions before benchmark.
- A P7 full-run benchmark harness adapted from Phase 6.
- Benchmark-driven planner tuning and policy integration after the benchmark seam.

### Exclude

- P8 localized pblock repack or pblock replacement.
- P9 bandit or online LLM selection.
- P10 final full benchmark campaign or release packaging.
- Broad `place_design`, broad global `route_design`, broad legalization, clock optimization, retiming, resynthesis, replication, LUT rewriting, EDIF mutation, or sink reassignment.
- P6 clustered-replication behavior changes unless a shared helper refactor is unavoidable and P6 regression tests cover it.
- P6 clustered-replication certificates as a P7 equivalence proof.
- Movement of hard macros, clock buffers, carry chains, dedicated cascades, or ambiguous packed macros without a new reviewed proof.
- A planner-only-only benchmark that cannot exercise controller, recipe, apply, Vivado repair, exact hash, and lifecycle artifacts. Planner-only diagnostics may be optional later, but the required benchmark seam is full-run.

### Required Interfaces

Movement params should include at least:

- `max_candidate_cells`
- `max_moved_cells`
- `max_candidate_sites_per_cell`
- `search_radius_tiles`
- `same_clock_region_required`
- `only_use_empty_sites`
- `allow_occupied_site_free_bel`
- `max_impacted_nets`
- `max_route_repair_nets`
- `min_detour_ratio`
- `min_predicted_route_span_reduction`
- `max_boundary_route_cost`
- `fence_mode`
- `fence_margin_tiles`
- `avoid_hard_block_columns`
- `repair_mode`
- `timeout_sec`
- `preserve_unaffected_route_claims`

Suggested initial conservative defaults:

- `move.detour_guided.max_moved_cells: 1`
- `move.detour_guided.only_use_empty_sites: true`
- `move.detour_guided.allow_occupied_site_free_bel: false`
- `move.detour_guided.same_clock_region_required: true`
- `move.detour_guided.search_radius_tiles`: small, initially tuned for fast local search
- `move.detour_guided_fence_aware.max_moved_cells`: 1 initially, widen only after full-run benchmark stability
- `move.detour_guided_fence_aware.only_use_empty_sites: true` initially
- `move.detour_guided_fence_aware.allow_occupied_site_free_bel: false` until empty-site movement is stable

Movement plan required fields:

- `schema_version`
- `plan_kind`, initially `detour_local_move_v1`
- `action_id`
- `preset_ref`
- `normalized_action_params`
- `selected_planner_caps`
- `source_checkpoint_identity`
- `selected_timing_evidence`
- `moved_cells`
- `target_placements`
- `target_legality_evidence`
- `fence_evidence`
- `impacted_nets`
- `repair_scope`
- `route_preservation_claims`
- `planner_score`
- `planner_score_components`
- `rejected_counts_by_reason`
- `rejected_candidate_summaries`
- `placement_bucket_summary`
- `scope_digest`
- `plan_digest`

Movement apply response required fields:

- `status`
- `candidate_dcp_path`
- `source_checkpoint_identity`
- `candidate_checkpoint_identity`
- `movement_plan`
- `changed_objects`
- `repair_scope`
- `movement_proof`
- `plan_digest`
- `scope_digest`

Movement proof required top-level fields:

- `schema_version`
- `proof_kind`, initially `detour_physical_move_v1`
- `candidate_id`
- `iteration`
- `action_id`
- `preset_ref`
- `action_params`
- `selected_planner_caps`
- `source_checkpoint_identity`
- `candidate_checkpoint_identity`
- `plan_digest`
- `scope_digest`
- `proof_digest`
- `movement_type`
- `reason_tags`
- `selected_actual_values`
- `planner_evidence`
- `moved_cell_proof`
- `target_legality_evidence`
- `fence_evidence`
- `logical_immutability_proof`
- `changed_objects`
- `vivado_repair_scope`
- `proof_stages`
- `final_signoff_authority`

Movement proof must distinguish physical changes from logical changes. For P7 movement, changed logical cells/nets should be empty, and the moved cell remains the same logical object.

Recommended `proof_stages`:

- `pre_apply_admission`
- `apply_revalidation`
- `post_apply_physical_move`
- `physical_repair`

## Benchmarking Policy

The benchmark seam is deliberately placed after the minimum full P7 control-loop path exists. That ordering makes the first P7 benchmark useful for end-to-end development: controller selection, worker plan, worker apply, Vivado repair, exact hash, promotion/rejection, artifacts, and lifecycle checks are all visible in one run.

Before the benchmark seam:

- Do not spend time building a separate planner-only benchmark as the main deliverable.
- Implement the controller skeleton, worker plan API, minimal planner, worker apply API, minimal recipe, and controller execution path as quickly and safely as possible.
- Tests before the benchmark seam should prove that each layer is callable and rejects safely.

At the benchmark seam:

- The copied Phase 6 benchmark must be adapted into a P7 full-run benchmark.
- Forced `move.detour_guided` and `move.detour_guided_fence_aware` scenarios must run through `run_phase7_control_loop`.
- The benchmark may produce clean structured rejection instead of a promotion, but it must exercise the real full path unless blocked by a documented missing dependency.

After the benchmark seam:

1. Every later seam must run the P7 benchmark.
2. The implementer must inspect the benchmark artifacts, not just the exit code.
3. The implementer must identify correctness, safety, runtime, and result-quality issues.
4. The implementer must fix issues introduced or exposed by that seam.
5. The implementer must rerun the benchmark.
6. The seam is not complete until the benchmark shows that the seam's functionality works correctly or the handoff records a structured blocker with artifact paths.

Benchmark results must be treated as implementation feedback. A clean structured rejection is acceptable; an unexplained crash, broad repair, missing artifact, hash mismatch without diagnosis, or lifecycle cleanup failure is not acceptable.

## Seams

### Seam 1: P7 Contracts, Presets, And Proof Shape

Purpose:

Define the public P7 shape without enabling mutation.

Implementation requirements:

- Add complete presets for both P7 movement actions.
- Add normalized params, hard caps, cap reason tags, and digest helpers for P7 movement.
- Add helpers such as `is_detour_move_action`, `detour_move_attempt_action_params`, `detour_move_plan_payload_digest`, and `detour_move_scope_digest`.
- Define the movement plan, apply response, and movement proof/provenance shapes.
- Decide the artifact path for movement proof. Prefer a new writer such as `write_movement_proof` or a generalized exact-hash provenance writer over forcing P7 into P5 `RecipeProvenance`.
- Keep both P7 actions blocked as `NOT_IMPLEMENTED`.
- Do not add mutation endpoints yet.

Code to inspect first:

- `configs/action_presets.yaml`
- `src/fpl26_agent/types.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/recipes/base.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/history/candidate_store.py`
- `schemas/recipe_provenance.schema.json`
- `schemas/replication_certificate.schema.json`

Code to reuse or partially reuse:

- Reuse P6 normalized-param and hard-cap style.
- Reuse P6 stable JSON digest style with new P7 prefixes.
- Reuse P6 worker-client validation style.
- Partially reuse CandidateStore append-only artifact naming.
- Do not reuse P5 `RecipeProvenance` as-is for P7 exact-hash movement.
- Do not duplicate P6 replication type fields, sink partitions, replica maps, or certificate schema.

Tests to run:

- Unit tests for preset loading and normalization.
- Unit tests for invalid caps and unsupported params.
- Unit tests proving P7 actions remain blocked.
- Unit tests for plan/scope digest stability.

Benchmark requirements:

- No benchmark is required before the benchmark seam exists.

Expected result:

- P7 has stable config and data contracts.
- Nothing can mutate a design yet.

Completion conditions:

- P7 actions remain non-executable.
- Params and digests are tested.
- Movement proof/certificate direction is documented in code and tests.

### Seam 2: Controller Skeleton And P7 Entry Point

Purpose:

Add the P7 controller entry point early so the later benchmark can use the real control loop.

Implementation requirements:

- Add `run_phase7_control_loop`.
- Delegate through `run_control_loop(..., current_phase=7)`.
- Extend `_control_loop_supports_action` or equivalent action support logic so P7 movement actions are recognized as phase-eligible only when their execution dependencies are enabled.
- Add placeholder movement planning and execution branches that reject with structured reasons while worker/recipe support is still missing.
- Add controller-level constants for movement planning failure reasons.
- Add a `PlannedControlAction` field for `movement_plan`, but do not require it to be populated yet.
- Keep P7 actions `NOT_IMPLEMENTED` or otherwise blocked from mutation until the recipe path is ready.
- Keep P5/P6 behavior unchanged.

Code to inspect first:

- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/types.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `tests/unit/test_*controller*`
- Existing phase wrappers such as `run_phase6_control_loop`
- Existing P6 clustered-replication preplanning and failure handling

Code to reuse or partially reuse:

- Reuse `run_phase6_control_loop` wrapper style.
- Reuse existing `PlannedControlAction` and attempt-key patterns.
- Partially reuse clustered-replication planning failure shape, but use P7 names and movement reasons.
- Do not call P6 recipe or P6 replication planner for P7 actions.

Tests to run:

- Unit tests that `run_phase7_control_loop` calls the normal loop with `current_phase=7`.
- Unit tests that P7 actions are recognized but still safely blocked before recipe support.
- Regression tests proving P5/P6 action support is unchanged.
- Unit tests proving future P8/P9/P10 actions remain blocked.

Benchmark requirements:

- No benchmark is required before the benchmark seam exists.

Expected result:

- The controller has a real P7 entry point.
- Forced or policy P7 attempts fail safely until worker/recipe seams provide execution.

Completion conditions:

- `run_phase7_control_loop` exists.
- Controller tests cover safe blocked behavior.
- No design mutation is possible from the controller yet.

### Seam 3: Worker Plan API Shell

Purpose:

Create the read-only plan endpoint that controller preplanning and the recipe will use.

Implementation requirements:

- Add `detour_move_plan` to the Python worker client.
- Add request/response validators for P7 plan responses.
- Add `detour_move_plan` routing in `RwWorkerServer`.
- Add a Java service entry point for read-only movement planning.
- The initial service may return structured rejection if no safe candidate exists.
- The planner endpoint must not mutate the loaded design.
- The endpoint must require source checkpoint identity.
- The endpoint must accept contest critical paths and feature snapshot evidence.

Code to inspect first:

- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- Existing worker-client unit tests and worker contract integration tests

Code to reuse or partially reuse:

- Reuse `plan_clustered_replication` request/response validation style.
- Reuse source checkpoint identity validation.
- Reuse worker dispatch and response formatting patterns.
- Partially reuse clustered-replication planner diagnostics, but rename P7 fields and reasons.
- Do not duplicate `PlacementSearch` legality logic in a new movement-only legality model.

Tests to run:

- Python worker-client tests for plan request shape.
- Python worker-client tests for plan response validation.
- Java tests showing the endpoint rejects missing source identity and malformed params.
- Java tests showing the read-only endpoint leaves the design unchanged.

Benchmark requirements:

- No benchmark is required before the benchmark seam exists.

Expected result:

- A caller can ask the worker for a P7 movement plan or structured rejection.
- No candidate DCP is written.

Completion conditions:

- Read-only plan API exists end to end.
- Plan/rejection response shape is deterministic and validated.
- P7 mutation remains impossible.

### Seam 4: Minimal Conservative Planner

Purpose:

Implement just enough real planning to feed the full controller benchmark.

Implementation requirements:

- Select candidate timing branches from contest critical paths with high detour evidence.
- Select movable existing LUT/FF cells from those branches.
- Reject unsupported objects before target search.
- Search only empty legal target sites/BELs initially.
- Use short-radius same-clock-region search for `move.detour_guided`.
- Add minimal fence/window computation for `move.detour_guided_fence_aware`, even if scoring remains conservative.
- Reuse `PlacementSearch` for legality and placement bucket evidence.
- Emit score components, rejection buckets, target legality evidence, impacted nets, repair scope, `scope_digest`, and `plan_digest`.
- Keep planner deterministic under stable inputs.
- Keep occupied-site/free-BEL targets disabled.

Code to inspect first:

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimatePruning.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationScoring.java`
- `src/fpl26_agent/features/detour.py`
- `src/fpl26_agent/features/geometry.py`
- Latest Phase 6 plan/apply artifacts for placement bucket examples

Code to reuse or partially reuse:

- Reuse `PlacementSearch` target legality, clock-region helpers, centroid/distance helpers, target maps, and placement bucket summaries.
- Reuse `GeometryService` route-fragility, hard-block, clock-region, and headroom concepts.
- Partially reuse P6 scoring evidence style and timing-estimate pruning vocabulary, but do not copy replication-specific benefit terms.
- Do not duplicate FF/LUT replication planners or topology candidate scoring.

Tests to run:

- Unit tests for movement candidate filters.
- Unit tests for target scoring determinism.
- Java tests for legal/rejected target bucket evidence.
- Java tests that fence-aware planning emits fence evidence.
- Existing P6 placement tests if `PlacementSearch` changes.

Benchmark requirements:

- No benchmark is required before the benchmark seam exists.

Expected result:

- The planner either selects a tiny legal move or produces a structured, informative rejection.

Completion conditions:

- Both movement methods can produce movement-shaped plan/rejection artifacts.
- Planner remains read-only.
- Empty-site conservative planning is stable enough for apply work.

### Seam 5: RapidWright Apply Primitive And Bounded Route Damage

Purpose:

Apply one prevalidated movement plan and write a candidate DCP with declared damage only.

Implementation requirements:

- Add `detour_move_apply` to the Python worker client.
- Add request/response validators for P7 apply responses.
- Add `detour_move_apply` routing in `RwWorkerServer`.
- Revalidate source checkpoint identity, plan digest, action id, normalized params, original site/BEL, target site/BEL legality, and caps.
- Explicitly enumerate incident/impacted nets before mutation.
- Explicitly unroute only declared impacted nets.
- Move existing cells using RapidWright placement APIs.
- Write the candidate DCP through the requested candidate path.
- Return candidate checkpoint identity, changed objects, repair scope, movement proof payload, and plan/scope digests.
- On failure, reload or leave the worker in a known clean state.

Code to inspect first:

- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`, especially `apply`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteLocalizationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteRepair.java`
- RapidWright usage already present for `Cell.unplace`, `Design.placeCell`, net unroute, site/BEL checks, and checkpoint writing
- Existing clustered-replication apply tests

Code to reuse or partially reuse:

- Reuse clustered-replication apply contract validation style.
- Reuse candidate checkpoint identity validation.
- Reuse selective-reroute unroute pattern for net/pin damage, adapted for moved-cell incident nets.
- Reuse P6 cleanup/recovery style after failed worker mutation.
- Do not reuse P6 ECO/fanout/topology edit flows.
- Do not create/delete logical cells or nets.

Tests to run:

- Python worker-client apply request/response tests.
- Java tests for stale source identity rejection.
- Java tests for stale original placement rejection.
- Java tests for target legality changing between plan and apply.
- Java tests for repair scope being a subset of impacted nets.
- Java tests for failed apply cleanup/reload.
- Existing P5/P6 route and lifecycle tests if shared helper code changes.

Benchmark requirements:

- No benchmark is required before the benchmark seam exists.

Expected result:

- Apply can either write a bounded candidate DCP or reject safely with useful evidence.

Completion conditions:

- Apply never mutates logical topology.
- Apply never broadens route damage beyond declared impacted nets.
- Candidate DCP writing and worker cleanup are tested before recipe integration.

### Seam 6: Minimal Python Recipe, Vivado Repair, Exact Hash, And Movement Proof

Purpose:

Execute a full movement attempt through Python while preserving lifecycle and signoff gates.

Implementation requirements:

- Add `src/fpl26_agent/recipes/detour_local_move.py`.
- Normalize P7 params.
- Accept a preplanned `movement_plan` when the controller has one; otherwise call read-only planner before mutation.
- Reject cleanly if the planner returns no plan.
- Call apply with a lifecycle-provided candidate path.
- Open the candidate DCP in Vivado.
- Run targeted route repair on declared repair nets only.
- Save the candidate.
- Emit movement proof/provenance artifacts.
- Ensure exact logical hash is cached or built before mutation when needed.
- Return a result compatible with `run_promotion_gate`.
- Reject route repair failures, route-scope overflow, hold failures, pulse failures, exact-hash mismatch, no-gain, and promotion failures with structured reasons.
- Keep official-output promotion fully owned by the existing promotion gate.

Code to inspect first:

- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/recipes/selective_reroute.py`
- `src/fpl26_agent/recipes/physopt_portfolio.py`
- `src/fpl26_agent/recipes/base.py`
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/history/candidate_store.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `tcl/route_repair.tcl`
- `schemas/candidate_result.schema.json`
- `schemas/equivalence_result.schema.json`

Code to reuse or partially reuse:

- Reuse P6 recipe plan/apply orchestration and cleanup shape.
- Reuse `RecipeEngineContract.rapidwright_damage_vivado_repair_candidate`.
- Reuse existing Vivado route repair wrapper and promotion gate.
- Reuse exact logical hash path from promotion/equivalence.
- Partially reuse CandidateStore, adding movement proof storage rather than forcing P7 into P5 provenance.
- Do not reuse P6 certificate finalization or pass movement proof as a certificate while catalog mode is exact hash.

Tests to run:

- Unit tests for recipe failures before mutation.
- Unit tests for malformed plan/apply responses.
- Integration tests for structured planner rejection.
- Integration tests for apply rejection.
- Integration tests for Vivado repair failure.
- Integration tests for exact-hash mismatch rejection.
- CandidateStore tests for movement proof artifact writing.
- Promotion gate tests if any equivalence path changes.

Benchmark requirements:

- No benchmark is required before the benchmark seam exists.

Expected result:

- A movement attempt can reach promotion gate or reject cleanly before it.

Completion conditions:

- Candidate lifecycle is clean after promoted and rejected attempts in tests.
- Movement proof artifacts are written for mutated attempts.
- Exact logical hash is the enforced equivalence mode.

### Seam 7: Controller Execution Integration For Forced P7 Actions

Purpose:

Connect the minimal recipe to the early P7 controller path so a forced full-run benchmark can be built next.

Implementation requirements:

- Instantiate the movement recipe in `run_control_loop`.
- Enable P7 actions through `_control_loop_supports_action` only when plan/apply/recipe support is available.
- Add controller preplanning for P7 movement actions using `detour_move_plan`.
- Store the preplanned `movement_plan` in `PlannedControlAction`.
- Execute planned P7 movement actions through `DetourLocalMoveRecipe`.
- Add failed movement scope suppression similar to failed replication scope suppression.
- Add P7 no-repeat keys based on action id, normalized params, moved cells, target placements, and scope digest.
- Mark P7 movement actions implemented only after forced controller tests pass.
- Keep P8/P9/P10 actions blocked.
- Keep P5/P6 action behavior unchanged.

Code to inspect first:

- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/recipes/detour_local_move.py`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/recipes/selective_reroute.py`
- `tests/unit/test_*controller*`
- `tests/unit/test_policy*`
- Existing P6 failed-scope suppression tests

Code to reuse or partially reuse:

- Reuse clustered-replication controller preplanning and failed-scope suppression concepts.
- Reuse feature admission patterns from reroute and replication.
- Reuse action ranking structure but add P7-specific attempt keys.
- Do not let P6 replication-specific scope digests or planning failure reasons leak into P7 names.

Tests to run:

- Unit tests for P7 `_control_loop_supports_action`.
- Unit tests for forced P7 scenario execution.
- Unit tests for failed movement scope suppression.
- Unit tests proving P8/P9/P10 remain blocked.
- Regression tests for P5/P6 action selection.
- Integration test that a forced P7 action reaches the recipe or rejects structurally through the controller.

Benchmark requirements:

- No benchmark is required before the benchmark seam exists.
- This seam must leave the controller ready for the full-run benchmark in Seam 8.

Expected result:

- The normal control loop can execute forced P7 movement actions end to end.

Completion conditions:

- Forced P7 controller paths are callable.
- Structured planning, apply, recipe, and promotion/rejection outcomes flow into normal candidate results.
- P5/P6 regressions are not introduced.

### Seam 8: Full-Run P7 Benchmark Harness

Purpose:

Convert the copied Phase 6 benchmark into a P7 benchmark once the real full controller path exists.

Implementation requirements:

- Work only in `tools/phase7` for the copied benchmark. Do not mutate `tools/phase6`.
- Import and call `run_phase7_control_loop`.
- Rename Phase 6 labels, output paths, records, summaries, duration buckets, and event names to Phase 7 movement terminology.
- Replace scenarios with:
  - `move.detour_guided`
  - `move.detour_guided_fence_aware`
  - `policy`, after policy support exists or as a structured `policy_not_ready` status until Seam 10
- For development, make forced movement scenarios the primary benchmark path.
- Remove clustered-replication algorithm flags.
- Add movement plan/apply tracing:
  - `detour_move_plan_calls`
  - `detour_move_apply_calls`
  - `rw_detour_move_plan_0001.json`
  - `rw_detour_move_apply_0001.json`
- Preserve failed candidate DCPs for route repair, exact-hash, hold, pulse, route status, promotion, and movement apply failures.
- Replace P6 certificate classification with P7 exact-hash and movement-proof classification.
- Add summaries for moved cell count, impacted net count, repair net count, plan digest, scope digest, target site/BEL, placement bucket summary, planner rejection reason, apply rejection reason, and exact-hash outcome.
- Add smoke-friendly options such as `--max-dcps 1`, `--filter`, `--scenarios`, and `--strict-policy`.
- Ensure the full benchmark run records controller, Vivado, RapidWright, candidate-store, route-repair, equivalence, and lifecycle artifacts.

Code to inspect first:

- `tools/phase6/run_recipe_portfolio_benchmark.py`
- `tools/phase5/run_recipe_portfolio_benchmark.py`
- `tools/phase4/run_control_loop_benchmark.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/history/candidate_store.py`
- `src/fpl26_agent/types.py`
- Current Phase 6 output artifacts under `tools/phase6/outputs/`

Code to reuse or partially reuse:

- Reuse `TimelineLogger`, `CountingVivadoSession`, `FailureDcpPreserver`, worker compilation, DCP discovery, isolated paths, record writing, markdown summaries, and resource reporting.
- Partially reuse `CountingRwWorker`, replacing clustered replication wrappers with detour movement wrappers.
- Partially reuse safety classification, but change equivalence and artifact expectations.
- Do not keep P6 replication-certificate checks, replication algorithm filters, sink/replica summaries, or P6 action allowlists.

Tests to run:

- `python -m py_compile tools/phase7/run_recipe_portfolio_benchmark.py`
- `python tools/phase7/run_recipe_portfolio_benchmark.py --help`
- Unit tests for any shared benchmark helper if added.
- One smoke full-run benchmark on a filtered DCP and a forced P7 scenario.

Benchmark requirements:

- Run the new P7 benchmark in a forced `move.detour_guided` scenario.
- Run the new P7 benchmark in a forced `move.detour_guided_fence_aware` scenario if the minimal fence-aware path is available; otherwise record a structured blocker.
- Inspect `timeline.md`, `timeline.json`, `rw_detour_move_plan_*.json`, `rw_detour_move_apply_*.json`, candidate JSON, movement proof artifacts, and equivalence artifacts.
- Fix missing P7 labels, broken scenario filtering, missing artifacts, incorrect safety classification, and lifecycle cleanup issues before closing the seam.

Expected result:

- The P7 benchmark can produce a real full-run result through controller, planner, apply, Vivado repair, exact hash, and candidate lifecycle.
- The script is no longer a renamed Phase 6 clustered-replication benchmark.

Completion conditions:

- Forced benchmark command runs or produces a structured, code-actionable blocker.
- Plan/apply artifacts are written when those stages execute.
- Output summaries identify P7 movement plans, rejections, exact-hash outcomes, and candidate lifecycle state.
- Phase 6 benchmark remains untouched.

### Seam 9: Benchmark-Driven Planner Quality And Fence-Aware Tuning

Purpose:

Use the full-run benchmark to make the planner and fence-aware action useful, not merely callable.

Implementation requirements:

- Improve detour branch selection using benchmark artifacts.
- Improve movable-cell filtering using observed rejection/failure reasons.
- Improve target scoring using detour relief, source-to-target distance reduction, target legality, local headroom, clock-region cost, hard-block penalty, route-fragility risk, and route-boundary cost.
- Strengthen fence/window evidence for `move.detour_guided_fence_aware`.
- Tune conservative caps and default presets based on full-run runtime and failure patterns.
- Keep occupied-site/free-BEL targets disabled unless empty-site benchmark results are stable and P6-quality proof exists.
- Preserve deterministic planning under stable inputs.

Code to inspect first:

- Latest P7 benchmark outputs.
- `tools/phase7/run_recipe_portfolio_benchmark.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimatePruning.java`
- `src/fpl26_agent/features/detour.py`
- `src/fpl26_agent/features/geometry.py`
- P6 placement/replication tests if shared placement helpers change

Code to reuse or partially reuse:

- Reuse P6 placement bucket summaries and diagnostics in benchmark analysis.
- Reuse existing feature extraction and geometry helpers.
- Partially reuse P6 scoring evidence style, but keep movement scoring physically local and non-topological.
- Do not introduce broad placement/routing, replication, or topology edits to chase benchmark gains.

Tests to run:

- Unit tests for changed planner scoring.
- Java tests for deterministic ranking and fence-aware target ordering.
- Regression tests for touched placement helpers.
- Any P7 worker-client/recipe tests affected by changed plan shape.

Benchmark requirements:

- Run the P7 benchmark after every planner/scoring change.
- Run forced `move.detour_guided`.
- Run forced `move.detour_guided_fence_aware`.
- Inspect candidate counts, selected targets, rejection buckets, plan/apply artifacts, route repair scope, exact-hash outcomes, runtime, and Fmax deltas.
- Fix correctness, lifecycle, or result-quality issues and rerun until outputs are stable and explainable.

Expected result:

- The planner either finds safe useful local moves or rejects cleanly for understandable reasons.
- Conservative and fence-aware methods show distinct, justified behavior while sharing the same engine.

Completion conditions:

- Benchmark output shows coherent planner choices or clean rejections.
- Planner changes do not weaken apply, repair, exact-hash, or lifecycle invariants.

### Seam 10: Policy Mode And Benchmark Classification Hardening

Purpose:

Enable normal P7 policy selection and harden benchmark classification around movement semantics.

Implementation requirements:

- Add P7 feature gates using detour evidence, hold margin, local headroom, route fragility, clock-region/hard-block exclusions, and placement availability.
- Add P7 ranking behavior for conservative and fence-aware actions.
- Ensure policy mode can choose P7 movement actions when evidence supports them.
- Keep P7-focused benchmark policy mode from being hidden by P5/P6 actions unless explicitly configured otherwise.
- Harden P7 benchmark safety classification.
- Check that input DCPs are not mutated.
- Check that official output changes only on promotion.
- Check that scratch/candidate cleanup follows lifecycle expectations.
- Check that P7 candidates use `EXACT_LOGICAL_HASH` unless a dedicated movement certificate validator exists.
- Check that movement proof artifacts exist for mutated attempts.
- Check that replication certificates are not expected or written for P7 movement.
- Check that repair nets are subsets of impacted nets.
- Check that broad placement/routing was not used.
- Check that exact-hash artifacts appear when the promotion gate reaches equivalence.
- Summarize planner quality and runtime: candidate counts, rejection buckets, target legality buckets, moved cell count, impacted net count, repair net count, route repair time, exact-hash time, Fmax delta.
- Add benchmark comparison fields that make it easy to compare P7 outcomes against P6 baselines without modifying P6 outputs.

Code to inspect first:

- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `tools/phase7/run_recipe_portfolio_benchmark.py`
- `tools/phase6/run_recipe_portfolio_benchmark.py`
- `tools/phase6/outputs/*/summary.md`
- `tools/phase6/outputs/*/logs/rw_clustered_replication_plan_*.json`
- `tools/phase6/outputs/*/logs/rw_clustered_replication_apply_*.json`
- `src/fpl26_agent/history/candidate_store.py`
- `src/fpl26_agent/types.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/validation/equivalence.py`

Code to reuse or partially reuse:

- Reuse policy admission/ranking structure.
- Reuse Phase 6 timeline, record, markdown, and preservation patterns.
- Partially reuse Phase 6 safety classifier structure.
- Do not reuse Phase 6 certificate expectations, replication action allowlists, or replication algorithm restrictions.

Tests to run:

- Unit tests for P7 policy gates and below-threshold rejections.
- Unit tests for P7 ranking.
- Unit tests for policy mode selection.
- `python -m py_compile tools/phase7/run_recipe_portfolio_benchmark.py`
- `python tools/phase7/run_recipe_portfolio_benchmark.py --help`
- Unit tests for benchmark classification helpers if extracted.
- Regression tests for P5/P6 action selection.

Benchmark requirements:

- Run the P7 benchmark after implementation.
- Run one forced scenario for each movement action.
- Run policy mode.
- Inspect top-level records, per-scenario summaries, timeline markdown, plan/apply artifacts, movement proof artifacts, candidate JSON, and equivalence JSON.
- Fix policy/ranking/classification issues and rerun until policy behavior is explainable.

Expected result:

- Policy mode can select P7 movement actions when evidence supports them.
- Benchmark output is trustworthy enough to guide final P7 signoff.

Completion conditions:

- Forced and policy benchmark modes behave correctly.
- Benchmark can distinguish promoted, rejected, skipped-no-scope, planner-rejected, apply-rejected, route-repair-failed, exact-hash-failed, and no-gain cases.
- Benchmark records all artifact paths needed for handoff.
- P5/P6 regressions are not introduced.

### Seam 11: Final Verification, Regression, And P7 Signoff

Purpose:

Prove the phase is ready to hand off.

Implementation requirements:

- Run the focused unit and integration test suite.
- Run P5/P6 regression tests for shared helper changes.
- Run the P7 benchmark on at least one relevant DCP per enabled scenario.
- Prefer multiple DCPs, including a detour-heavy DCP and at least one benchmark that cleanly rejects.
- Analyze all benchmark results and classify failures.
- Fix correctness/performance issues and rerun until results are stable.
- Update repo-memory docs for durable implementation facts only.
- Write P7 handoff/signoff with exact commands, outputs, promoted gains or structured rejections, known blockers, and artifact paths.

Code to inspect first:

- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/`
- Latest P7 benchmark outputs
- Latest P6 benchmark outputs for comparison
- Any files touched by P7 implementation

Code to reuse or partially reuse:

- Reuse existing handoff/signoff structure from P5, P5.5, and P6 handoffs.
- Reuse test inventory style.
- Do not rewrite unrelated docs or phase briefs.

Tests to run:

- All P7 unit tests.
- All P7 integration tests that are not blocked by unavailable Vivado/RapidWright fixtures.
- P5/P6 regression tests for modified shared modules.
- Java worker tests covering movement and any touched placement helpers.

Benchmark requirements:

- Run the P7 benchmark in forced `move.detour_guided`.
- Run the P7 benchmark in forced `move.detour_guided_fence_aware`.
- Run the P7 benchmark in policy mode.
- Inspect and summarize all outputs.
- Rerun after fixes until final results are stable or blockers are documented.

Expected result:

- Phase 7 has either legal promoted gains or clean structured rejections with complete evidence.
- No safety or lifecycle invariant is weakened.

Completion conditions:

- Tests and benchmarks are recorded in the handoff.
- Final verification checklist passes.
- Remaining risks are explicit and assigned to future phases or blockers.

## Final Verification Checklist

Use this checklist before declaring Phase 7 finished.

Implementation:

- [ ] Both movement actions have explicit presets.
- [ ] Both movement actions share one planner/apply/recipe path.
- [ ] P7 params are normalized and hard-capped.
- [ ] `run_phase7_control_loop` exists before the benchmark seam.
- [ ] P7 actions are marked implemented only after full recipe/controller support exists.
- [ ] Future P8/P9/P10 actions remain blocked.

Planning:

- [ ] Planner uses latest contest critical paths and feature snapshot.
- [ ] Planner is deterministic.
- [ ] Planner leaves the loaded design unchanged.
- [ ] Planner rejects unsupported cells before target search.
- [ ] Planner reuses `PlacementSearch` evidence.
- [ ] Planner emits useful score components and rejection buckets.
- [ ] Fence-aware mode emits fence evidence.

Apply:

- [ ] Apply revalidates source identity, plan digest, original placement, target legality, and caps.
- [ ] Apply moves existing cells only.
- [ ] Apply explicitly unroutes declared impacted nets.
- [ ] Apply writes one candidate DCP to the requested path.
- [ ] Apply returns changed objects, repair scope, plan digest, scope digest, and movement proof.
- [ ] Failed apply cleans up or reloads cleanly.

Recipe and signoff:

- [ ] Recipe uses `CheckpointLifecycle`.
- [ ] Vivado repair is targeted to declared nets.
- [ ] No broad placement or broad routing is used.
- [ ] Exact logical hash is enforced.
- [ ] Route status, hold, pulse width, and contest Fmax gates are preserved.
- [ ] Positive gains promote immediately through the existing promotion path.
- [ ] Rejections have structured reasons.

Benchmark:

- [ ] Benchmark is implemented after the minimum full P7 controller/recipe/apply path exists.
- [ ] P7 benchmark exists under `tools/phase7`.
- [ ] P7 benchmark supports forced movement scenarios and policy mode.
- [ ] P7 benchmark records plan/apply artifacts.
- [ ] P7 benchmark uses exact-hash movement safety classification.
- [ ] Every seam after the benchmark seam includes benchmark execution and analysis.
- [ ] Final benchmark outputs are linked in the handoff.

Movement proof/certificate:

- [ ] Movement proof artifact is written for mutated attempts.
- [ ] Movement proof records moved cells, target legality, impacted nets, repair scope, logical immutability evidence, proof stages, and signoff references.
- [ ] P6 replication certificate is not used for P7.
- [ ] If P7 uses `RECIPE_CERTIFICATE`, a dedicated `detour_physical_move_v1` schema, writer, digest, and validator exist and are tested.

Regression:

- [ ] P5 regression tests pass for any touched P5/shared code.
- [ ] P6 regression tests pass for any touched P6/shared placement or lifecycle code.
- [ ] Java worker tests pass for movement and touched placement helpers.
- [ ] No input DCP mutation is observed.
- [ ] `official_output.dcp` changes only on promotion.
- [ ] No surviving scratch/candidate artifacts violate lifecycle expectations.

Documentation:

- [ ] Repo-memory docs are updated only for durable facts.
- [ ] P7 handoff/signoff includes exact commands, outputs, results, blockers, and artifact paths.
- [ ] Known limitations, especially occupied-site movement and recipe-certificate status, are explicit.

## Stop Conditions

Stop and hand off instead of pushing forward if:

- A useful movement requires logical rewiring, replication, retiming, or EDIF mutation.
- Vivado repair requires broad placement or broad routing.
- Impacted nets cannot be enumerated before mutation.
- Exact logical hash cannot be computed reliably.
- Target legality depends only on heuristic site data rather than RapidWright/Vivado-verifiable evidence.
- Occupied-site movement is necessary but cannot prove BEL/site-wire/control-set compatibility.
- Shared placement helper changes break P6 clustered replication and the cause is not immediately understood.
- The P7 benchmark cannot produce trustworthy full-run artifacts after the benchmark seam.
- A candidate improves Fmax but lacks route, hold, pulse, exact-hash, or promotion evidence.

In those cases, leave the action blocked, record the structured blocker, preserve current durable outputs, and write a handoff.
