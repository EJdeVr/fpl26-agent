# P6 Clustered Replication

## Purpose
This brief defines **Phase 6: the complete clustered-replication subsystem and topology-changing recipe certificates**.

Phase 6 is the first phase allowed to change logical topology. Its job is not just to expose a single fanout-splitting helper. Its job is to finish the replication recipe family the final optimizer needs, with both existing action IDs executable through the same planner and safety path:

- `replicate.clustered.small`
- `replicate.clustered.medium`

`small` and `medium` are cap profiles over one replication algorithm. They are not separate algorithms, and medium must not mean "always replicate more." The planner chooses the actual replication type, cluster count, replica count, placement targets, and sink reassignment below the active preset caps.

Because replication changes logical and physical structure, P6 must introduce a generalized replication certificate path. Do not treat the current P5 physical-only recipe certificates as sufficient. P5 certificates prove a whitelisted physical mutation surface; P6 certificates must prove intent-preserving topology change for each supported replication variant.

Use `AGENTS.md` and `docs/codex/invariants_checklist.md` for durable rules. This brief adds only the Phase 6 scope, seams, interfaces, and stop conditions.

---

## Phase Objective
Add a complete transactional clustered-replication recipe family without weakening the current P5/P5.5 validation stack.

The end state should be:

- A schema-backed generalized replication certificate format exists and is validated fail-closed by the equivalence subsystem.
- A clustered-replication planner can choose among all supported replication variants from current best state, fresh contest critical paths, and RapidWright geometry/connectivity evidence.
- The Java worker can plan and apply all P6 replication primitives listed in this brief, or reject before mutation with stable reason codes.
- `replicate.clustered.small` and `replicate.clustered.medium` are both executable by phase exit through the same recipe, certificate, lifecycle, and promotion path.
- `small` and `medium` differ only by preset caps and risk limits; both use the same planner and certificate semantics.
- Vivado remains the authority for route cleanliness, placement legality, hold, pulse width, contest-clock gain, and final promotion.
- Every replication variant either emits certificate evidence strong enough for promotion-gate validation or fails closed before becoming executable.
- No replication algorithm, primitive, or certificate proof needed by the final optimizer is deferred beyond P6.

Timing gain is desired, but Phase 6 is not complete merely because a replicated candidate was written. It is complete only when replication can promote or reject with complete topology-certificate evidence and deterministic cleanup in both engines.

---

## Source Context Used
- `AGENTS.md`
- `docs/sources/2_full_initial_strategy.pdf`
- `docs/sources/2_full_concrete_architecture.pdf`
- `docs/sources/3_revised_per_phase_implementation_plan.pdf`
- `docs/sources/3_Codex Realization Manual.pdf`
- `docs/codex/phase_briefs/P5_initial_recipe_portfolio.md`
- `docs/codex/phase_briefs/P5.5_dcp_load_optimization.md`
- `docs/codex/handoffs/signoffs/P5_phase_exit_signoff_2026-05-05.md`
- `docs/codex/handoffs/signoffs/P5_5_phase_exit_signoff_2026-05-05.md`
- Current repo-memory files under `docs/codex/`, especially interface, dependency, test, assumptions, and open-issues ledgers
- Current code in `controller.py`, `policy/*`, `recipes/*`, `validation/*`, `sessions/*`, `java/rw_worker/*`, `schemas/*`, and `configs/*`
- Local API refs for RapidWright fanout replication, ECOTools, physical cells/nets, placement, checkpoint I/O, Vivado selective route repair, Vivado ECO netlist editing, and local placement repair

---

## Current-State Assumptions
- Phase 5 and Phase 5.5 are signed off as the current baseline, including later P5 hardening through RapidWright candidate-scope validation and P5 physical-only recipe certificates.
- Current P5 actions use `RECIPE_CERTIFICATE` for physical-only evidence. That does not satisfy P6 topology-changing equivalence.
- `replicate.clustered.small` and `replicate.clustered.medium` exist in `ActionId` and default catalog metadata as Phase 6 `RECIPE_CERTIFICATE` actions, but they are still `NOT_IMPLEMENTED`.
- `configs/action_presets.yaml` currently has no replication presets.
- `schemas/recipe_provenance.schema.json` currently allows only the four P5 physical-only actions and the P5 scope kinds.
- `validation/recipe_certificates.py` currently validates only P5 physopt and selective-reroute physical-only certificates. Replication actions still fail as unsupported certificate mode.
- `FeatureSnapshot` contains aggregate fanout and sink-cluster signals, including `fanout_cluster_score`, `fanout_cluster_score_max`, `fanout_hot_net_count`, `max_hot_net_fanout`, `shared_net_count_top20`, and max shared-object counts. It does not contain exact sink partitions or route/tree objects.
- P5 selective reroute already records `p6_replication_candidate` for repeated distinct-sink evidence that looks like high-fanout separable fanout. P6 may use that as optional evidence, but must not require a P5 reroute attempt to have failed first.
- `CheckpointLifecycle` already supports the hybrid pattern needed by P6: both engines can be marked dirty, Vivado can open/sign off a worker-written candidate, and rejection restores dirty/stale engines. Pure RapidWright-current candidate promotion remains fail-closed and out of scope unless a seam explicitly implements the missing lifecycle proof.
- Java `EditService` currently implements selective-reroute route localization/damage only. No replication endpoint exists.
- Local RapidWright API refs verify `FanOutOptimization.cutFanOutOfRoutedNet(...)` for routed FF-driven nets, but RapidWright BEL-placement guidance makes exact FF clone placement/control-set proof a first-class P6 concern. The current FF-driver path therefore prefers a controlled `FDRE`/`FDSE`/`FDCE`/`FDPE` clone when site/BEL, boundary nets, and exact sink ownership can be proven, and keeps `FanOutOptimization` only as a tagged conservative fallback. Broader LUT, equivalent-driver, and short-cone replication require explicit worker implementation, evidence, and certificate validation.

---

## Existing Systems P6 Must Reuse
P6 is a new recipe family on the existing control spine. Do not rebuild these systems:

- Action admission and ranking should continue to use `FeatureSnapshot`, policy rules, and action catalog entries.
- Fresh contest critical paths should be queried through the existing controller pattern used by P5 selective reroute.
- Same-run no-repeat should reuse the existing attempt-key pattern: `(action_id, normalized_params, scope_digest)`.
- Candidate lifecycle should reuse `CheckpointLifecycle`, especially the hybrid RapidWright-mutation plus Vivado-current-candidate flow.
- Promotion, rejection, rollback, fast gate, hold, pulse width, contest-clock comparison, and candidate persistence should continue through `run_promotion_gate(...)`, `CandidateStore`, and `RegressionLog`.
- RapidWright checkpoint identity validation should reuse the existing worker protocol, `DcpStore`, source checkpoint identity, candidate checkpoint identity, and fingerprinting helpers.
- Vivado should remain the signoff authority; RapidWright planning and mutation evidence is never timing or legality signoff by itself.

P6 may extend these contracts where necessary, for example to pass a dedicated replication certificate path to the promotion gate. Such extensions must be minimal, tested, and documented in repo memory.

---

## Complete Replication Scope Resolution
P6 implements all replication forms needed by the final optimizer:

- `ff_driver_fanout_replication_v1`: replicate a routed high-fanout FF driver and repartition sinks. This variant prefers controlled FF clone placement/reconnect when exact target site/BEL, boundary D/C/CE/SR nets, and sink partition proof are available; it may use RapidWright `FanOutOptimization.cutFanOutOfRoutedNet(...)` only as a tagged fallback/baseline when its assumptions match.
- `lut_cell_replication_v1`: duplicate a LUT or similarly bounded critical combinational primitive, preserve functional properties such as INIT and pin mapping, place the replica legally, and reconnect selected sinks.
- `equivalent_driver_rewire_v1`: use an already equivalent driver and reconnect selected sinks when equivalence can be proven structurally and recorded in the certificate.
- `short_cone_replication_v1`: duplicate a bounded acyclic combinational cone, preserve all boundary inputs and primitive parameters, place replicas legally, and reconnect a selected sink group.

In this brief, "replication subsystem" means transformations admitted through `replicate.clustered.small` and `replicate.clustered.medium`. P10 block-register specialist wrappers remain a separate action family unless a human explicitly reclassifies them.

Macro, SLR, clock-region, and hard-block-aware replication are not separate action IDs. They are clustering, placement, and scoring policies used by the same planner and primitives.

If a replication variant cannot produce exact sink coverage, preserved-boundary proof, changed-object evidence, and bounded repair scope, P6 is not complete. Do not silently downgrade the requirement or smuggle the unsupported variant through a weaker certificate.

---

## Action Preset Meaning
`replicate.clustered.small` and `replicate.clustered.medium` are cap profiles over the same planner.

Recommended semantics:

- `small`: lower cap, for example max 1 replica, max 2 sink groups, smaller cones, tighter changed-cell/net caps, shorter placement search radius, and lower runtime.
- `medium`: wider cap, for example max 2-4 replicas, max 3-5 sink groups, larger but still bounded cones, wider placement search radius, and higher runtime.
- The planner chooses the actual replica count and sink-group count below the cap.
- Medium may choose the same edit as small if extra replicas or larger cones are not justified.
- Both presets must use the same certificate kind and validation path.

Action presets should contain explicit P6 parameters such as:

- `allowed_replication_types`
- `max_candidate_objects`
- `max_paths_scanned`
- `max_candidate_sinks`
- `max_sink_groups`
- `max_replicas`
- `max_cone_cells`
- `max_cone_depth`
- `max_changed_cells`
- `max_changed_nets`
- `placement_search_radius_tiles`
- `cluster_policy`
- `only_use_empty_sites`
- `repair_mode`
- `timeout_sec`

Do not hide these values in Python or Java constants unless they are hard safety caps also documented in code and tests.

---

## Phase Boundary
### Include
- A P6 topology-changing replication certificate format and schema.
- Certificate validation for every supported replication type and both replication action IDs.
- Clustered-replication planning from current best state, fresh contest critical paths, existing feature signals, and RapidWright exact geometry/connectivity.
- Physical-region-aware sink clustering across geometry, timing criticality, clock region, SLR, hard-block/macro locality, congestion, placement headroom, and hold risk where evidence is available.
- Replica-count selection below preset caps.
- RapidWright worker plan/apply endpoints and backend primitives for FF-driver fanout, LUT/critical-cell clone, equivalent-driver rewire, and bounded short-cone clone.
- Python recipe wrapper `src/fpl26_agent/recipes/clustered_replication.py`.
- Controller integration through the existing P5.5 lifecycle and promotion gate.
- Action presets and deterministic admission/ranking updates for the two replication action IDs.
- Candidate, equivalence, replication-certificate, and optional recipe-provenance artifacts joined by `candidate_id`.
- Unit, integration, golden/schema, negative, and bounded real-tool or synthetic evidence for every replication primitive.
- Repo-memory and handoff updates during implementation when code changes make them stale.

### Exclude
- Online LLM calls, OpenRouter client code, policy request/response schemas, or LLM arbitration.
- P7 detour-guided local movement and fence-aware movement as standalone actions.
- P8 persistent history, contextual bandit, benchmark-specific policy branches, or learned ranking.
- Broad pblock repack, tightened-clock bootstrap, clock optimization, block-register specialist recipes, or `clockopt.once`.
- Global reroute, unrestricted `place_design`, broad implementation fallback, or arbitrary Tcl fallback after replication.
- Benchmark-wide qualification matrix. Use bounded representative evidence only.
- Changing low-level Vivado/RapidWright load methods into smart-open methods.
- Treating exact logical hash as the proof for topology-changing replication.

---

## Operating Model
- Use one implementation thread plus separate read-only QA for any seam that changes certificates, promotion/equivalence, Java worker edit behavior, schemas, DTOs, checkpoint lifecycle, or action admission.
- Human phase-exit signoff is mandatory.
- Do not mark either replication action `IMPLEMENTED` until the matching recipe, Java worker endpoints, certificate validator, promotion-gate path, cleanup behavior, and tests are all present.
- `replicate.clustered.small` may become executable before `medium` during implementation, but P6 exit requires both executable or an explicit human-approved scope decision that revises this brief.
- During intermediate seams, backend primitives that are not implemented yet must fail before mutation with stable unsupported-primitive reasons. Phase exit requires every primitive listed in Complete Replication Scope Resolution to be implemented and certificate-backed unless this brief is revised by a human.

---

## Files Likely In Scope
Core runtime:

- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/recipes/base.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `src/fpl26_agent/validation/promotion_gate.py` only if certificate dispatch requires request plumbing beyond the existing `certificate_path`
- `src/fpl26_agent/validation/checkpoint_lifecycle.py` only if the existing hybrid lifecycle contract cannot safely express P6 rejection/promotion
- `src/fpl26_agent/history/candidate_store.py`
- `src/fpl26_agent/types.py` only for new schema/DTO-backed dataclasses or enums

Java worker:

- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java` only if replication recovery/identity bookkeeping requires it
- Java DTO/helper classes under `java/rw_worker/src/main/java/com/fpl26/rw/` as needed for replication plans, clusters, primitive responses, and certificate payloads

Schemas/config:

- `schemas/replication_certificate.schema.json`
- `schemas/recipe_provenance.schema.json` if P6 attempt provenance is added to the existing recipe-provenance artifact family
- `schemas/equivalence_result.schema.json` only if new serialized equivalence fields are required; prefer using existing `certificate_path` and `certificate_validation_status`
- `configs/action_presets.yaml`
- `configs/default.yaml` and `src/fpl26_agent/config.py` only for named P6 thresholds or caps that cannot live in action presets

Tests:

- `tests/unit/test_recipe_base.py`
- `tests/unit/test_policy_actions.py`
- `tests/unit/test_action_presets.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_equivalence.py`
- `tests/unit/test_promotion_gate.py`
- new or existing unit tests for clustered-replication planning and certificate validation
- `tests/golden/` schema/certificate tests
- `tests/integration/test_controller_phase5_physopt.py` or a new P6 controller integration test, whichever keeps scope clearer
- `tests/integration/test_rw_worker_*` for real/fake worker boundary coverage
- opt-in real Vivado/RapidWright smoke where available

Docs and memory during implementation:

- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/`
- relevant `docs/api_refs/` files if tool-facing contracts are corrected or added

## Files Out Of Scope Unless Blocked
- `src/fpl26_agent/recipes/detour_local_move.py`
- `src/fpl26_agent/recipes/block_register_opt.py`
- `src/fpl26_agent/recipes/localized_pblock_repack.py`
- `src/fpl26_agent/recipes/tightened_clock_bootstrap.py`
- `src/fpl26_agent/recipes/clock_opt.py`
- `src/fpl26_agent/policy/bandit.py`
- `src/fpl26_agent/policy/llm_policy.py`
- `src/fpl26_agent/sessions/llm_client.py`
- `schemas/policy_request.schema.json`
- `schemas/policy_response.schema.json`
- `configs/public_benchmarks.yaml`
- `tests/benchmarks/`
- `tcl/physopt_presets.tcl` unless a post-replication polish step is separately reviewed and kept physical-only
- `tcl/route_repair.tcl` unless P6 exposes a proven missing bounded repair mode; prefer the existing net-scoped repair contract first

---

## Required Interface Contracts
### Replication Certificate Contract
P6 must introduce a topology-changing certificate that is distinct from the P5 physical-only recipe certificate.

Preferred artifact:

- `schemas/replication_certificate.schema.json`
- an append-only JSON certificate under the run artifact tree, written before promotion-gate equivalence evaluation
- `candidate_id` as the join key to candidate, equivalence, regression, and recipe artifacts

Required common fields:

- `schema_version`
- `certificate_kind`, for example `clustered_replication_v1`
- `replication_type`, one of the supported P6 variant IDs
- `candidate_id`, `iteration`, `action_id`, and `preset_ref`
- normalized action params actually used
- selected planner caps and selected actual values, including `selected_replica_count` and `selected_sink_group_count`
- `cluster_policy` and cluster reason tags
- source checkpoint identity and candidate checkpoint identity
- source object identity, including `source_object_kind` such as `ff`, `lut`, `equivalent_driver`, or `short_cone`
- source net identity, logical driver identity, driver pin identity, and physical driver site pin when available
- original sink set before replication, using stable logical sink pins and physical site pins when available
- sink partition after replication, proving every original sink appears exactly once
- selected sink groups, group centroids/regions where available, and timing-criticality summaries
- replica map, including original driver, replica driver cells, replica nets, replica placement sites/BELs when available, and source-to-replica relationship
- preserved boundary pins for every replicated driver or cone input/control pin
- changed logical cells, changed logical nets, changed physical cells, changed physical nets, changed site instances, and Vivado repair scope
- worker method/version evidence, such as `fanout_optimization_cut_fanout_v1`, `lut_cell_clone_v1`, `equivalent_driver_rewire_v1`, or `short_cone_clone_v1`
- stable certificate digest over the semantic proof fields

Required variant proof fields:

- FF-driver fanout: original FF driver identity, clock/control/data pins, sink repartition, and replica FF identities.
- LUT/critical-cell clone: primitive type, INIT/properties, logical pin mapping, boundary input preservation, selected output sink reassignment, and replica placement.
- Equivalent-driver rewire: original driver and alternative driver identities, structural equivalence proof, shared or equivalent boundary inputs, selected sink reassignment, and no state-divergence proof for sequential drivers.
- Short-cone clone: bounded cone root, cone cell list, cone net list, acyclic/topological proof, per-cell primitive/property preservation, cone boundary inputs, clone mapping, and selected sink reassignment.

Certificate validation must check at least:

- schema validity and candidate/action/iteration match
- supported action ID and supported `replication_type`
- source and candidate identities match the DCP paths supplied to equivalence
- source object and source net are not clock, static, constant, unresolved, or unsupported broad control scope
- original sink set is nonempty and bounded
- sink partition covers each original sink exactly once, with no missing or duplicate sinks
- selected replica count, sink groups, changed cells, changed nets, cone size, and cone depth are within preset caps
- every replica references the original source object and records preserved boundary pins
- variant-specific proof fields are complete and self-consistent
- repair scope is limited to changed original/replica nets and changed replica cells
- certificate digest recomputes

The certificate does not replace Vivado signoff. It proves the rewrite shape; Vivado still proves legality, routing, hold, pulse width, and contest-clock gain.

### Replication Recipe And Planner Contract
`ClusteredReplicationRecipe` owns the common P6 planner and execution wrapper. It should not create a separate global optimizer subsystem.

The recipe takes explicit inputs:

- selected catalog entry or action ID plus normalized params
- current `FeatureSnapshot`
- fresh structured `ContestCriticalPath` objects for contest-clock evidence
- lifecycle-proven source checkpoint identity
- explicit candidate checkpoint path reserved by the controller
- contest clock name
- policy thresholds and action preset caps
- `RWWorkerClient`
- `VivadoSession` for post-worker candidate open, bounded repair, save, and signoff preparation

The planner should:

- scan fresh contest paths supplied by the controller
- use existing snapshot fanout/shared-path/pathology fields as coarse gates and ranking priors
- ask the RapidWright worker for exact candidate object, net, sink, placement, and region evidence
- score candidates by criticality, fanout, net delay, sink spread, clock-region/SLR span, macro/hard-block mix, congestion, placement headroom, route fragility, and hold risk where available
- choose the replication type from supported primitive families
- cluster sinks using geometry plus timing criticality, clock region, SLR, hard-block/macro locality, congestion, and site availability
- choose actual sink-group count and replica count below preset caps
- choose legal/resource-aware placement targets for replicas
- assign each sink to exactly one driver with timing-aware cost, not simple nearest-distance only
- emit stable plan digest and scope digest

The recipe returns explicit outputs:

- saved candidate checkpoint path, or fail-closed planning/mutation failure
- exact normalized action params used
- replication certificate artifact payload or path
- optional recipe provenance for scope/no-repeat evidence
- stable scope digest suitable for same-run no-repeat suppression
- stable failure reason code

The recipe must not:

- mutate the original input DCP
- overwrite `official_output.dcp`
- call promotion directly
- claim equivalence without a validated replication certificate
- use RapidWright timing as signoff
- hide changed sink/cell/net evidence in free-form logs only
- continue after Java reports a partial or uncertain edit result

If the current `RecipeExecutionResult` and controller path can only pass P5 provenance as the certificate, extend them minimally so P6 can pass the dedicated replication certificate path. Do not overload a P5 physical-only provenance artifact as the P6 topology certificate unless that artifact itself conforms to `replication_certificate.schema.json`.

If P6 keeps recipe provenance for attempt/no-repeat metadata, extend `RecipeScopeKind` and `schemas/recipe_provenance.schema.json` with a `clustered_replication` scope. That provenance remains attempt metadata; the dedicated replication certificate remains the equivalence proof.

### Java Worker And Backend Primitive Contract
The Java worker owns exact physical/logical inspection and bounded replication edits. It does not own signoff or promotion.

Required worker surfaces may be one plan/apply method or split methods, but they must expose these concepts explicitly:

- source checkpoint identity `{path, byte_count, sha256}`
- action ID and normalized params
- bounded critical-path evidence from Vivado
- candidate object/net pool and rejected counts by reason
- selected replication type
- selected high-fanout net, LUT/cell, equivalent driver, or short cone
- selected sink clusters and actual replica count
- placement targets and only-use-empty-sites behavior
- candidate DCP output path
- changed logical nets/cells and physical nets/cells/site instances
- repair scope
- replication certificate payload
- candidate checkpoint identity
- stable rejection reason for no candidate, unsupported driver, unsupported primitive, identity mismatch, placement uncertainty, route uncertainty, helper failure, or certificate evidence insufficiency

Backend primitive registry:

- `ff_driver_fanout`: use RapidWright `FanOutOptimization.cutFanOutOfRoutedNet(...)` only when the selected routed net is driven by a supported FF and the helper can expose or reconstruct enough sink partition and replica evidence for the certificate.
- `lut_cell_clone`: duplicate a bounded LUT/critical cell, preserve primitive type/properties/INIT and pin mapping, place the replica near the selected cluster, reconnect selected sinks, and emit changed-object evidence.
- `equivalent_driver_rewire`: reconnect selected sinks to an existing structurally equivalent driver only when the worker can prove equivalence through shared or equivalent boundary inputs and no state divergence.
- `short_cone_clone`: duplicate a bounded acyclic combinational cone, preserve all primitive parameters and boundary inputs, place the clone near the selected cluster, reconnect selected sinks, and emit clone mapping evidence.

Every primitive must return the same common response shape:

- `status`
- `rejection_reason` on failure
- `candidate_dcp_path` on success
- `source_checkpoint_identity`
- `candidate_checkpoint_identity`
- `replication_plan`
- `replication_certificate`
- `repair_scope`
- `changed_objects`

The worker must validate the current resident design identity before planning or mutation. If identity mismatches, return a stable error and do not mutate.

Initial implementation may use split plan/apply endpoints for clarity:

- planning endpoint: read-only, returns a bounded candidate plan and rejection counts
- apply endpoint: revalidates source identity and plan digest, mutates the current RW design, writes the candidate DCP, and emits the certificate payload

If a single plan-apply endpoint is used for implementation simplicity, it must still include the same plan digest and rejection evidence in the returned certificate/provenance.

### Policy And Catalog Contract
Only these actions may become executable in P6:

- `replicate.clustered.small`
- `replicate.clustered.medium`

Rules:

- Both actions require `RECIPE_CERTIFICATE`.
- Both actions remain `NOT_IMPLEMENTED` until their seam proves end-to-end behavior.
- `small` may be marked executable before `medium` during implementation, but P6 exit requires both.
- Feature gates must use existing or newly named config keys, not prose thresholds.
- A replication action should be feature-relevant when high-fanout, shared-fanout, sink spread, or repeated contest-path evidence is present, especially `fanout_cluster_score_max`, `fanout_hot_net_count`, `max_hot_net_fanout`, `shared_net_count_top20`, and repeated contest-path evidence.
- Future non-replication actions remain blocked, and `clockopt.once` remains blocked until P10.

### Controller And Lifecycle Contract
P6 should reuse the P5.5 lifecycle model through a hybrid flow:

1. Assert Vivado and RapidWright are on clean best for the current generation.
2. Query fresh contest critical paths when planning needs exact path/net evidence.
3. Compute normalized params and a same-run attempt key using action ID, params, and scope digest.
4. Mark a hybrid recipe started with both Vivado and RapidWright dirty.
5. Ask RapidWright to plan/apply replication and write the candidate DCP.
6. Open the worker-written candidate in Vivado.
7. Run bounded placement repair only on changed replica cells if required and explicitly supported.
8. Run bounded route repair only on changed original/replica nets when needed.
9. Save the repaired current Vivado design to the explicit candidate path.
10. Record the saved candidate as Vivado-current for promotion-gate validation.
11. Write the replication certificate artifact.
12. Call `run_promotion_gate(...)` with `EquivalenceMode.RECIPE_CERTIFICATE` and the replication certificate path.
13. On rejection, restore every dirty/stale required engine before selecting another action.
14. On promotion, mirror to `official_output.dcp` through lifecycle/manager primitives and reload only engines that missed the promoted mutation.

Do not implement pure RapidWright-current promotion unless the lifecycle coordinator is explicitly extended and tested for that source/output shape. The safer P6 path is RW mutation followed by Vivado open/repair/save/signoff.

### Vivado Repair Contract
Vivado repair is bounded and signoff-oriented.

Allowed behavior:

- open the RW-written candidate DCP
- repair only changed replica cells through explicit local placement repair when required and schema-recorded
- repair only changed original/replica nets using existing net-scoped route repair helpers where possible
- run fast gate and promotion gate through existing validation paths
- fail closed if repair needs global reroute, unrestricted `place_design`, unrestricted Tcl, broad placement legalization, pin repair outside the certificate, or implementation-wide optimization

If replication produces a candidate that requires local placement repair, add the smallest bounded Vivado helper only after checking the local placement repair API ref and adding parseable Tcl records. Do not route around placement uncertainty with a broad implementation pass.

### Equivalence Contract
`RECIPE_CERTIFICATE` dispatch must support P6 replication certificates while preserving existing P5 physical-only validation.

Required behavior:

- missing certificate -> `missing_certificate`
- malformed certificate -> `malformed_certificate`
- unsupported action/certificate kind/replication type -> `unsupported_certificate_mode`
- invalid replication certificate -> `recipe_certificate_invalid`
- valid replication certificate -> `recipe_certificate_match` with status such as `p6_clustered_replication_valid`

Do not run `EXACT_LOGICAL_HASH` as the required proof for replication; successful replication intentionally changes the logical netlist. Exact hash may remain an audit/debug tool only when requested separately and must not be interpreted as the P6 equivalence proof.

---

## Recommended Bounded Seams
### Seam 1 - Generalized replication certificate schema and equivalence dispatch
Inputs:

- current `EquivalenceResult` and promotion-gate certificate plumbing
- current P5 physical-only certificate validators
- open issue O05 / assumption A06

Outputs:

- `schemas/replication_certificate.schema.json`
- validator for all P6 replication variants
- equivalence dispatch that can validate supported P6 replication certificates while preserving P5 behavior
- candidate-store or recipe-result helper for writing/passing dedicated certificate artifacts if needed
- replication actions still non-executable

Files in scope:

- `schemas/replication_certificate.schema.json`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/history/candidate_store.py`
- `src/fpl26_agent/recipes/base.py` only if a dedicated certificate path must be represented
- `tests/unit/`
- `tests/golden/`

Files out of scope:

- Java edit mutation
- controller recipe execution
- action catalog implementation status changes
- Vivado repair changes

Acceptance checks:

- valid representative certificates pass for all four P6 replication types
- missing, malformed, wrong-action, mismatched identity, unsupported replication type, duplicate-sink, missing-sink, missing-boundary-pin, unsupported source object, over-cap cone, and digest-mismatch certificates fail closed
- P5 physopt/reroute certificate tests still pass unchanged
- replication actions remain blocked by implementation status

Tests:

- unit tests for certificate validator helpers
- golden/schema tests for valid and invalid certificate payloads
- equivalence dispatch tests for P6 certificate pass/fail and P5 regression

Stop conditions:

- certificate cannot prove exact sink coverage and preserved boundary semantics
- validation needs to trust free-form worker messages
- adding certificate fields requires broad `CandidateResult` schema churn not justified by the proof

### Seam 2 - Common replication recipe, params, scope digest, and worker plan/apply DTOs
Inputs:

- `FeatureSnapshot` fanout/shared-path/pathology signals
- fresh `ContestCriticalPath` evidence
- RapidWright current design identity
- action preset draft values
- certificate contract from Seam 1

Outputs:

- `clustered_replication.py` planning objects, param normalization, action-param helpers, and scope digest
- action presets for `replicate.clustered.small` and `replicate.clustered.medium`
- Python client methods for replication plan/apply
- Java worker plan/apply DTO shape or equivalent JSON contract
- stable plan digest and no-repeat scope digest
- no candidate mutation yet

Files in scope:

- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- Java DTO/helper classes as needed
- `configs/action_presets.yaml`
- `schemas/recipe_provenance.schema.json` if P6 provenance is represented there
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- tests

Files out of scope:

- candidate DCP writes
- primitive mutation logic
- marking actions implemented
- lifecycle mutation integration

Acceptance checks:

- params normalize deterministically and enforce small/medium caps
- `small` and `medium` are represented as cap profiles, not separate algorithms
- planner request requires source checkpoint identity and rejects stale RW state
- planner contract can express selected object, replication type, sink clusters, replica count, placement targets, and reason tags
- scope digest is stable and includes selected object, replication type, partition-relevant evidence, and source checkpoint identity

Tests:

- unit tests for param normalization, cap clamping, and plan digest stability
- unit tests for feature/admission relevance without executability
- unit tests for dedicated replication certificate-path plumbing if `RecipeExecutionResult` changes
- worker/client contract tests for plan/apply request and response shape
- Java source or integration tests for planning rejection reasons

Stop conditions:

- exact sink identities needed for certificates cannot be recovered from RW current design
- planning needs a `FeatureSnapshot` schema expansion just to carry raw route reports
- planner depends on a previous P5 reroute failure rather than current best evidence

### Seam 3 - FF-driver fanout primitive with controlled clone preferred
Inputs:

- certificate validator from Seam 1
- common plan/apply contract from Seam 2
- RapidWright controlled ECO and fanout-replication API refs
- existing Vivado net-scoped route repair wrapper

Outputs:

- worker apply support for `ff_driver_fanout_replication_v1`
- bounded FF-driver planning across multiple source/partition/site candidates before mutation
- planning-stage controlled-clone boundary proof and cost evidence so a D/C/CE/SR failure rejects the specific topology instead of terminating the whole medium search; D-boundary evidence distinguishes unproven physical source/sink structure from proven site-local/unrouted nets and now classifies the D source topology as local LUT, local mux, arithmetic/carry, hard-block/memory, static, ordinary inter-site, RapidWright evidence gap, or unknown site-local
- two-stage FF proof for narrow site-local D cases: pre-apply admission may explicitly mark a bounded scratch-only `site_local_d_try_then_prove` candidate when the source is a supported data FF, Q sink ownership and moved-sink subset are exact, planned site/BELs are bounded, and D is classified as a same-site cloneable local LUT source; post-apply topology proof must then prove exact replica count, primitive/INIT preservation, actual site/BEL, D/C/CE/SR boundary connectivity, exact Q sink partition, and bounded changed objects before certificate acceptance
- strict sink recovery cross-checks physical site pin, exact site wire, BEL pin occupancy, RapidWright logical/physical pin mapping, site-wire net, and EDIF net membership; unresolved multi-pin cases remain fail-closed as `sink_ownership_unproven`
- FF search summaries report source/partition/site counts, planner-decision counts, cap exceedance, D-boundary topology, sink-ambiguity, and fallback/baseline status on both planned and no-plan outcomes
- controlled `FDRE`/`FDSE`/`FDCE`/`FDPE` clone apply path when strict site/BEL, control-set, boundary-net, and sink-partition preconditions are proven
- tagged `FanOutOptimization.cutFanOutOfRoutedNet(...)` fallback/baseline when no controlled topology survives and the helper can still provide useful legal/physical evidence under full signoff; suppress fallback when exact boundary evidence proves the D input topology is not physically meaningful for a controlled FF clone
- candidate DCP written to the explicit path
- replication certificate payload with source/candidate identity
- Python recipe direct execution path for this primitive
- action catalog still not marked executable until controller seam

Files in scope:

- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- Java helper/DTO classes as needed
- `src/fpl26_agent/sessions/vivado_session.py` only if existing route repair call shape is insufficient
- tests

Files out of scope:

- LUT/cell clone
- equivalent-driver rewire
- short-cone clone
- controller loop admission/execution
- global route or placement repair

Acceptance checks:

- worker revalidates source identity before mutation
- worker rejects unsupported non-FF drivers for this primitive
- worker records candidate-level FF controlled-clone rejection evidence such as unproven D-boundary physical evidence, site-local/unrouted D-boundary evidence, and ambiguous sink-ownership evidence, then continues through bounded alternatives
- worker either writes a candidate DCP plus certificate or returns a stable failure before promotion
- certificate sink partition covers every original sink exactly once
- changed net scope is bounded to original/replica nets
- Vivado repair is bounded to changed nets and fails closed on route-clean failure

Tests:

- client request/response validation for apply endpoint
- Java worker/source-regression tests around controlled FF clone evidence, `FanOutOptimization` fallback retention, and unsupported-driver rejection
- recipe unit/fake tests for success, worker failure, Vivado open failure, route repair failure, save failure, and certificate write failure
- schema validation for emitted certificate

Stop conditions:

- RapidWright helper mutates more topology than the certificate can describe
- candidate DCP can be written but certificate evidence is incomplete
- route repair requires global reroute
- worker leaves its resident design in an unknown partially mutated state without a reload/recovery path

### Seam 4 - LUT/critical-cell replication and equivalent-driver rewiring
Inputs:

- common planner and certificate contracts
- RapidWright ECOTools connect/disconnect and physical-cell API refs
- placement compatibility/empty-site evidence

Outputs:

- worker planning/apply support for `lut_cell_replication_v1`
- worker planning/apply support for `equivalent_driver_rewire_v1`
- certificate proof blocks for LUT properties and equivalent-driver equivalence
- recipe direct execution support for both primitives

Files in scope:

- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- Java helper/DTO classes as needed
- `schemas/replication_certificate.schema.json`
- tests

Files out of scope:

- short-cone clone
- controller executable status
- broad Vivado ECO editing

Acceptance checks:

- LUT clone preserves primitive type, INIT/properties, pin mapping, and boundary input semantics
- equivalent-driver rewire proves structural equivalence and no state divergence before reconnecting any sink
- selected sinks are reassigned exactly once
- changed-object and repair scopes stay within preset caps
- unsupported RAM/DSP/BRAM/clock/control primitives reject before mutation

Tests:

- certificate positive and negative tests for LUT and equivalent-driver proof blocks
- worker/client tests for success and stable rejection reasons
- recipe fake tests for success, certificate failure, and repair failure

Stop conditions:

- ECOTools edits cannot preserve or expose enough logical mapping evidence
- equivalent-driver proof becomes heuristic rather than structural
- placement legality requires broad legalization

### Seam 5 - Bounded short-cone replication and region-aware clustering policy
Inputs:

- common planner and primitive contracts
- LUT/cell clone support from Seam 4
- RapidWright logical hierarchy and ECOTools API refs
- existing feature and critical-path signals

Outputs:

- worker planning/apply support for `short_cone_replication_v1`
- final region-aware clustering policy used by all primitives
- cone proof block in certificate validation
- planner chooses actual replication type, cluster count, and replica count below preset caps

Files in scope:

- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- Java helper/DTO classes as needed
- `schemas/replication_certificate.schema.json`
- tests

Files out of scope:

- P7 movement action implementation
- broad pblock or placement optimization
- learned policy/history

Acceptance checks:

- short cone is bounded by cell count, depth, changed nets, changed cells, and supported primitive set
- cone is acyclic and has explicit boundary input pins/nets
- cloned cone preserves primitive parameters and boundary connectivity
- clustering respects timing criticality plus physical regions, not just equal-sized or nearest-only groups
- replica placement uses legal/resource-aware targets and fails closed on uncertainty
- same planner can choose FF, LUT, equivalent-driver, or short-cone primitive from evidence

Tests:

- cone discovery/normalization and cap tests
- certificate positive and negative tests for cone mapping, boundary pins, and over-cap cones
- worker/client tests for supported and unsupported cone cases
- planner tests showing medium can choose the same replica count as small when evidence does not justify widening

Stop conditions:

- logical hierarchy edits require unsafe unfolding/uniqueification not covered by API proof
- short-cone certificate cannot prove boundary semantics
- region-aware clustering becomes a separate action family instead of shared planner policy

### Seam 6 - Controller integration for both replication actions
Inputs:

- all primitive execution paths from Seams 3-5
- P5.5 hybrid lifecycle pattern
- P6 certificate equivalence dispatch

Outputs:

- controller can select and execute `replicate.clustered.small` and `replicate.clustered.medium` at `current_phase=6`
- action catalog marks both replication actions implemented
- promotion gate consumes the P6 replication certificate artifact
- rejected candidates restore both engines when both were dirtied
- promoted candidates immediately update `official_output.dcp`
- same-run no-repeat uses `(action_id, normalized_params, scope_digest)`

Files in scope:

- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/validation/promotion_gate.py` only if required
- `src/fpl26_agent/validation/checkpoint_lifecycle.py` only if required
- tests

Files out of scope:

- detour movement
- history/bandit stop rules
- benchmark-specific overrides
- non-replication future actions

Acceptance checks:

- both replication actions execute end-to-end in fake integration and either promote or reject through the normal gate
- missing or invalid certificate blocks promotion even with timing gain
- no-gain rejects before equivalence where current gate semantics require it; gain candidates still require certificate validation
- rejection reloads both dirty/stale engines before the next action
- failed replication attempt does not block a different object/scope for the same action ID
- P5 physical-only actions still work and future actions stay blocked

Tests:

- fake integration for promoted small and medium replication
- fake integration for no-gain rejection, fast-gate rejection, certificate rejection, worker failure, and cleanup failure
- policy tests for phase 6 admission and feature gates
- regression tests that `clockopt.once`, P7 movement, P8/P9/P10 actions remain blocked

Stop conditions:

- controller needs to bypass `run_promotion_gate(...)`
- lifecycle cannot express the hybrid dirty/restore path without ambiguous state
- promotion copies `official_output.dcp` outside lifecycle/manager primitives
- replication action becomes executable before the certificate path is complete

### Seam 7 - Phase verification, real/synthetic evidence, repo memory, and signoff
Inputs:

- completed certificate, planner, worker primitives, recipe, controller, and small/medium integration

Outputs:

- updated repo memory
- P6 handoff and phase-exit signoff
- targeted test evidence
- concise real-tool or synthetic evidence summary for every replication primitive

Files in scope:

- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/`
- relevant `docs/api_refs/`
- tests only for final consistency fixes

Files out of scope:

- new runtime behavior
- non-replication recipe families
- broad qualification matrix

Acceptance checks:

- O05/A06 are resolved or narrowed with explicit artifacts
- repo memory describes P6 certificate semantics, planner behavior, primitives, and lifecycle behavior
- handoff records commands, tests, real-tool/synthetic observations, accepted/rejected outcomes, and remaining risks
- no generated DCPs or large artifacts are committed

Tests:

- full unit discovery
- golden/schema discovery
- integration discovery, with opt-in real-tool tests skipped cleanly unless configured
- focused P6 replication smoke on synthetic or public cases covering FF fanout, LUT clone, equivalent-driver rewire, and short-cone clone

Stop conditions:

- docs still claim P6 certificates are the same as P5 physical-only certificates
- current code and repo memory disagree about executable replication actions
- final verification exposes equivalence, checkpoint, schema, or primitive-coverage drift

---

## Required Tests
### Unit
- replication certificate schema validation for every replication type
- certificate sink-coverage proof, duplicate/missing sink rejection, boundary-pin rejection, unsupported source-object rejection, identity mismatch rejection, over-cap rejection, and digest mismatch rejection
- variant-specific proof validation for FF, LUT, equivalent-driver, and short-cone replication
- action-preset parsing for replication params and small/medium caps
- policy admission and ranking for `replicate.clustered.small` / `medium` at `current_phase=6`
- no-repeat key includes action ID, normalized params, and scope digest
- planner normalization, candidate scoring, clustering, replica-count selection, and stable plan digest
- worker-client request/response validation for plan/apply
- recipe success/failure handling and stable reason codes
- lifecycle readiness blocks action selection when either required engine is dirty/stale/unknown

### Integration
- Java worker planning with current checkpoint identity
- Java worker apply writes a candidate and returns candidate identity plus certificate payload for every primitive
- fake-controller end-to-end small and medium replication promote paths
- fake-controller no-gain rejection
- fake-controller fast-gate rejection
- fake-controller invalid certificate rejection
- cleanup failure raises instead of returning a misleading rejected result
- promotion immediately updates official output through lifecycle/manager primitives
- P5 physopt/reroute regression coverage still passes

### Golden And Negative
- valid `replication_certificate` fixtures for FF fanout, LUT clone, equivalent-driver rewire, and short-cone clone
- malformed certificate fixture
- duplicate-sink and missing-sink negative fixtures
- unsupported action/certificate-kind/replication-type negative fixtures
- unsupported source object negative fixtures
- over-cap cone and missing-boundary negative fixtures
- `EquivalenceResult` fixture showing `RECIPE_CERTIFICATE` pass for P6
- `CandidateResult` fixture for promoted/rejected P6 candidates if serialized fields change

### Benchmark-Facing
- At least one representative high-fanout public or synthetic DCP case for clustered replication.
- Evidence should cover all P6 primitive families. Synthetic micro-DCPs are acceptable when public benchmarks do not naturally expose a safe variant.
- If real Vivado/RapidWright is unavailable, opt-in smoke tests must skip cleanly and the signoff must distinguish skipped real-tool evidence from proof.
- Do not create the P8/P10 benchmark qualification matrix in Phase 6.

---

## Exit Criteria
Phase 6 is complete when:

- P6 topology-changing replication certificate format is schema-backed, validated, and consumed by the equivalence subsystem.
- P5 physical-only certificate validation still works and remains distinct from P6 topology-changing validation.
- `src/fpl26_agent/recipes/clustered_replication.py` exists and is tested.
- The common replication planner chooses replication type, sink clusters, replica count, and placement targets below preset caps.
- RapidWright worker can plan/apply FF-driver fanout replication, LUT/critical-cell replication, equivalent-driver rewiring, and bounded short-cone replication, or fail closed with stable reasons before mutation.
- The recipe writes or returns a candidate DCP and replication certificate artifact joined by `candidate_id`.
- `replicate.clustered.small` and `replicate.clustered.medium` both execute through lifecycle, Vivado repair/signoff, promotion gate, certificate validation, and promote/rollback.
- Exact logical hash is not required or interpreted as the proof for topology-changing replication.
- Rejected replication candidates restore dirty/stale Vivado and RapidWright state before any next action.
- Real or synthetic evidence covers every replication primitive.
- Future P7/P8/P9/P10 actions remain blocked.
- No online LLM, bandit/history policy, detour movement action, specialist wrapper, global route/placement fallback, broad implementation pass, or undocumented replication TODO is introduced.

---

## Review Guidance
Review P6 diffs for:

- replication actions marked `IMPLEMENTED` before certificate validation, primitive coverage, and controller tests exist
- P6 certificates reusing P5 physical-only provenance as proof without topology-specific fields
- certificate validation trusting free-form worker messages
- missing sink coverage or duplicate sink assignment
- replica cells whose boundary pins, primitive parameters, or source-driver relationship are not proven
- LUT INIT/property preservation omitted from certificate proof
- equivalent-driver rewiring based on heuristic similarity instead of structural proof
- short-cone cloning without acyclic/cone-boundary proof
- small/medium implemented as hardwired algorithms instead of preset caps over one planner
- medium always forcing more replicas instead of letting the planner choose below cap
- broad or global route/placement repair after replication
- `official_output.dcp` copied outside lifecycle or checkpoint-manager primitives
- promotion gate bypassed by recipe or controller code
- RapidWright timing used as signoff truth
- Java worker mutating after source identity mismatch
- RW-current candidate promotion implemented without lifecycle proof
- hidden split-count, sink-count, cone-size, or fanout thresholds in code
- `FeatureSnapshot` widened to carry raw timing or route reports unnecessarily
- future non-replication actions becoming executable
- exact logical hash treated as the required equivalence proof for topology-changing replication

Separate QA is required for this phase because it touches topology-changing equivalence, schemas, Java edit behavior, lifecycle cleanup, promotion, policy admission, and multiple mutation primitives.

---

## Failure Modes And Stop Conditions
Stop and re-plan instead of weakening scope when:

- exact certificate fields needed to prove replication equivalence are unavailable
- any replication primitive mutates topology beyond the certificate's ability to describe it
- selected objects are clock, static, constant, unresolved, unsupported-driver, unsupported-primitive, or broad control scopes
- LUT/critical-cell replication cannot prove primitive properties and pin mapping
- equivalent-driver rewiring cannot prove structural equivalence and no state divergence
- short-cone replication cannot prove cone boundaries, acyclic structure, or primitive preservation
- candidate repair requires global reroute, broad placement legalization, unrestricted `place_design`, or arbitrary Tcl
- Java worker state may be partially mutated after failure and cannot be safely reloaded
- lifecycle state cannot prove clean best before action or restore both engines after rejection
- promotion would need to skip Vivado fast gate, hold, pulse-width, or contest-clock gain checks
- implementation starts adding P7 movement, P8 history, P9 LLM, or P10 specialist behavior
- schema/DTO/dataclass mirrors drift
- `medium` cannot remain within the same certificate semantics as `small`
- any replication-related algorithm remains deferred to a later phase without a human-approved scope revision

If a small inconsistency appears, resolve conservatively by blocking the offending action or primitive and recording the issue. Do not weaken equivalence, route repair bounds, placement bounds, or checkpoint cleanup to make replication appear to work.
