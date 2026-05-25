# interface_inventory.md

## Purpose
This file records the stable interfaces and boundary contracts known before implementation begins. It is the reference point for schema updates, DTO mirrors, Tcl surface changes, config-key changes, and filesystem/run-artifact contracts.

A boundary is not “done” when code compiles. It is done when all mirrors agree: Python types, schemas, DTOs, config, tests, and calling code.

## Interface design rules
- Prefer explicit, versioned, schema-backed interfaces at every cross-language or external boundary.
- Keep interfaces compact and contest-specific.
- Do not expose raw timing reports, unrestricted Tcl, or broad mutable state when a compact, bounded contract will do.
- When an interface changes shape or semantics, update this inventory in the same seam.

## Interface index
1. CLI and process-start contract
2. Filesystem and checkpoint-state contract
3. Config contract
4. Python shared dataclass/enum contract
5. Python↔Tcl/Vivado contract
6. Python↔Java/RapidWright worker contract
7. Policy schema contract
8. Equivalence contract
9. Logging and artifact contract

---

## 1. CLI and process-start contract
### Planned entry point
- **Producer:** human/operator or contest harness
- **Consumer:** `src/fpl26_agent/main.py`
- **Create phase:** P1

### Planned required inputs
- input DCP path
- output DCP path
- contest clock name
- config path or default config location

### Concrete P1 seam 1 flags
- `--input-dcp` (required): existing implemented input checkpoint path. Seam 1 validates existence only.
- `--output-dcp` (required): normalized `.dcp` destination reserved for the authoritative output. Seam 1 does not write it.
- `--contest-clock` (required): explicit contest clock name for all timing-facing APIs.
- `--config` (optional): YAML config path, defaulting to `configs/default.yaml`.
- `--log-level` (optional): invocation-level override for configured log level.
- `--json-logs` (optional): emit JSON line logs for this invocation.

### Expected stable behavior
- start persistent sessions as required by the implemented phase
- never mutate the original input benchmark in place
- canonicalize accepted input to `official_output.dcp`
- exit with deterministic status code and logging

### P2 concrete process behavior
- `run_optimizer()` validates paths, initializes the official output checkpoint, opens that official output in Vivado, reloads the persistent RapidWright worker from the same checkpoint, queries contest-clock metrics, runs the fast gate, logs the baseline outcome, and exits without running optimization recipes.

### Open shape questions
- benchmark ID is still derived as `Path(input_dcp).stem` in the P3 baseline snapshot wiring. This is an explicit P3 deferral, not a final contest integration decision; benchmark override/ID infrastructure remains later-phase work.
- exact artifact-root path conventions

---

## 2. Filesystem and checkpoint-state contract
### Phase 0 benchmark input convention
- Public benchmark inputs live outside the repo under `C:\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\`.
- Original benchmark DCPs are read-only local inputs and must not be stored in the repo.
- `benchmarks/public/manifest.yaml` records official source URLs, checksums, file sizes, and the default contest clock.
- Mutable optimizer outputs belong under `C:\THESIS\fpl26-benchmarks\Output\<benchmark_id>\<run_id>\`.
- Trial scratch checkpoints belong under `C:\THESIS\fpl26-benchmarks\Scratch\<benchmark_id>\<run_id>\`.

### Canonical checkpoint files
- `official_output.dcp` — authoritative best legal checkpoint on disk
- `scratch_<iteration>.dcp` — iteration-local scratch clone in P4/path fallback; in the optimized P5.5 physopt path it is the saved current Vivado candidate output
- rejected `scratch_<iteration>.dcp` files are deleted after rollback/lifecycle restore cleanup

### Stable rules
- `official_output.dcp` remains the durable contest-facing best checkpoint on disk.
- Warm tool sessions may be on a byte-proven working-best or saved-candidate path for the current generation instead of the `official_output.dcp` path.
- Low-level Vivado/RapidWright load methods remain literal. Lifecycle-level callers decide whether a load is needed; `open_checkpoint(...)` and `reload_from(...)` do not silently skip explicit requests.
- Feature extraction and action selection require the needed engines to be on clean best for the current generation.
- Rejection reloads dirty/stale engines before another action is selected and then discards rejected scratch according to the cleanup policy.
- Promotion copies the saved candidate to `official_output.dcp` immediately, verifies byte identity, and reloads only engines that missed the mutation or are stale.

### P1 seam 3 concrete filesystem/checkpoint contract
- The CLI `--output-dcp` path is the authoritative official output path for the current run.
- Startup initialization copies `--input-dcp` to `--output-dcp`; the original input path and official output path must be different.
- `CheckpointManager.scratch_path(iteration)` produces `<scratch_root>/<scratch_prefix><iteration>.dcp`.
- `CheckpointManager.create_scratch(iteration)` clones the current official output into that scratch path.
- `CheckpointManager.promote(candidate_dcp, vivado_session)` backs up the previous official output, copies the candidate to the official path, reloads engines, and restores the previous official checkpoint if promotion reload fails.
- `CheckpointManager.rollback(vivado_session)` leaves the official output untouched and immediately reloads it in Vivado.
- `CheckpointManager.discard_scratch(scratch_dcp)` deletes rejected scratch checkpoints after rollback/reload cleanup. P5 pre-gate recipe cleanup attempts this discard even when rollback/reload raises, while preserving the rollback failure.
- Checkpoint copies intentionally produce writable outputs and can overwrite an existing read-only `official_output.dcp`; the original input benchmark remains untouched.
- P2 seam 3 synchronized reload adds `CheckpointManager.reload_engines(...)`, which computes a disk `CheckpointIdentity` for `official_output.dcp`, forces Vivado to `open_checkpoint` that exact path, forces the RW worker to `reload_from` that exact path, and rejects any RW path, byte-count, or SHA-256 mismatch.
- P2 checkpoint identity is `{path, byte_count, sha256}`. The SHA-256 is a file identity proof for disk and worker reload agreement, not a logical-equivalence proof and not a Vivado signoff substitute.

### Checkpoint lifecycle and tool-state contract
- Owner: `src/fpl26_agent/validation/checkpoint_lifecycle.py`.
- `CheckpointLifecycle` is the checkpoint-state coordinator above `CheckpointManager`, `VivadoSession`, and `RWWorkerClient`. It records `durable_best`, run-local `generation_id`, per-engine `EngineRole`, and an optional saved `CandidateHandle`.
- `src/fpl26_agent/runtime/tool_state.py` exposes final-shaped names over the same behavior: `ToolStateTracker`, `ActionToolContract`, `DesignEngine`, and `DesignLoadState`. New runtime/action code should prefer those names; the old lifecycle class remains the implementation core until the final runtime loop owns the control path.
- Engine roles are `clean_best`, `dirty_candidate`, `saved_candidate`, `stale`, and `unknown`. Action selection is blocked unless the selected recipe contract's required read engines are `clean_best` for the current generation.
- `load_initial_working_best(...)` copies `official_output.dcp` to `working_best_0.dcp`, verifies byte identity, opens that working best in Vivado, reloads RapidWright from the same working path when a worker is supplied, and records both engine identities.
- `RecipeEngineContract` and runtime `ActionToolContract` record which engines an action reads or mutates and whether the output candidate comes from Vivado current design, RapidWright current design, or an external DCP. Physopt maps to a Vivado-current mutation. Hybrid RW edit plus Vivado repair maps to RW damage plus Vivado repair with `output_source=VIVADO_CURRENT`; unsupported reload-policy/RW-current fields fail closed rather than pretending the lifecycle policy exists.
- `record_saved_candidate(...)` stores a candidate identity for the source engine without treating checkpoint SHA-256 as logical equivalence. The currently supported saved-candidate shape is `source_engine=VIVADO` plus `output_source=VIVADO_CURRENT`; external DCP and RapidWright-current shapes fail closed so the promotion gate cannot skip a candidate reopen for an unproven current design.
- `mark_candidate_rejected(...)` marks only engines resident on the rejected candidate as stale; `restore_after_rejection(...)` reloads those engines from the recorded clean-best path or durable best.
- `promote_saved_candidate(...)` is the loaded-candidate promotion primitive: it backs up the previous official output, copies the saved candidate to `official_output.dcp`, verifies byte identity, marks the source engine clean best for the new generation without a reload, can reload RapidWright once after a Vivado-sourced promotion, and restores lifecycle state plus the previous official output if promotion or the required RW reload fails. If a post-copy RW reload was attempted and then raises or reports mismatched identity, RapidWright is left `stale` for the restore checkpoint so rejection cleanup must reload it rather than claiming the previous clean-best resident state.
- `record_path_based_official_reload(...)` and `record_path_based_promotion(...)` reconcile lifecycle after the promotion gate falls back to `CheckpointManager` path-based rollback/promotion while a lifecycle object is present. They set engines clean best only after the explicit official reload/promotion has succeeded; if reconciliation or reload proof fails, `mark_path_based_state_unknown(...)` leaves lifecycle fail-closed.
- P4 remains path-based. P5.5 seam 2 wires this lifecycle into the P5 physical recipe controller/gate path while retaining the old path-based gate when lifecycle proof is absent, stale, or incomplete.

### Interface owner
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`

### Boundary dependencies
- controller
- Vivado session
- RW worker client
- validation gates
- logging/artifact paths

---

## 3. Config contract
### Files
- `configs/default.yaml`
- `configs/public_benchmarks.yaml`
- `configs/action_presets.yaml`

### Stable semantics
- all heuristic thresholds live in config
- all benchmark-specific exceptions live in `public_benchmarks.yaml`
- action presets, estimated risk, and estimated runtime metadata live in `action_presets.yaml`
- active threshold values must be logged into the run record
- P6 clustered replication action params now include config-governed FF/LUT/short-cone benefit thresholds plus shared admission-tier vocabulary fields. Defaults preserve the existing hard behavior until a later scoring seam changes gate modes.

### P1 seam 1 concrete default keys
- `schema_version`
- `contest_clock`
- `paths.output_root`
- `paths.scratch_root`
- `paths.artifact_root`
- `paths.log_root`
- `paths.official_output_name`
- `paths.scratch_prefix`
- `resources.logical_cores`
- `resources.reserve_cores`
- `vivado.executable`
- `vivado.startup_timeout_sec`
- `vivado.command_timeout_sec`
- `vivado.max_threads`
- `rw_worker.java_executable`
- `rw_worker.classpath`
- `rw_worker.jvm_args`
- `rw_worker.main_class`
- `rw_worker.startup_timeout_sec`
- `rw_worker.request_timeout_sec`
- `rw_worker.checkpoint_timeout_sec`
- `rw_worker.feature_timeout_sec`
- `logging.level`
- `logging.json`

Relative paths in `configs/default.yaml` are resolved against the repository root by `src/fpl26_agent/config.py`. `rw_worker.classpath` may be a string or a list of strings. The special `rapidwright` classpath entry resolves to the standalone RapidWright jar installed by the Python `rapidwright` package, or to `FPL26_RAPIDWRIGHT_JAR` when that environment variable is set. `rw_worker.jvm_args` is an optional string/list of strings inserted between the resolved Java executable and `-cp`; the default includes `-Xmx8g` so large-DCP RapidWright partial routing has an explicit heap budget. RapidWright worker timeouts are operation-specific: `request_timeout_sec` stays short for cheap protocol calls, `checkpoint_timeout_sec` covers DCP load/reload/write/clone operations, and `feature_timeout_sec` covers worker-side feature extraction after the checkpoint is loaded.

### P5 single-run resource contract
`resources.logical_cores` is either `auto` or a positive integer. `resources.reserve_cores` is a non-negative integer. `vivado.max_threads` is either `auto` or a positive integer. The optimizer, not Vivado, resolves `auto` at startup through `src/fpl26_agent/resources.py`: `logical_cores:auto` uses the OS-visible logical core count, `usable_logical_cores = visible_logical_cores - reserve_cores`, and `vivado.max_threads:auto` resolves to `usable_logical_cores`. Explicit `vivado.max_threads` must not exceed usable logical cores. This is a single-run deterministic resource plan, not a scheduler, process-affinity feature, multi-job knob, or RapidWright worker-pool policy.

### Required threshold keys by no later than P3
- `policy.shared_net_count_top20_min`
- `policy.fanout_cluster_score_min`
- `policy.routing_dominated_net_delay_fraction_min`
- `policy.detour_ratio_min`
- `policy.moderate_spread_tiles_mean_max`
- `policy.near_zero_wns_abs_ns_max`
- `policy.strong_hold_margin_ns_min`
- `policy.weak_pathology_confidence_max`
- `policy.llm_action_score_margin_max`
- `policy.llm_disable_time_remaining_sec`

### P3 seam 1 concrete threshold contract
`configs/default.yaml` now contains the complete `policy.*` threshold block with the P3-required defaults. `src/fpl26_agent/config.py` exposes it as `PolicyThresholds` on `AgentConfig.policy`; missing keys fail config loading instead of receiving hidden code defaults. `PolicyThresholds.to_dict()` is the loggable active-threshold representation for later run-record wiring.

### P3 QA hardening feature-extraction threshold contract
`configs/default.yaml` now also contains `feature_extraction.critical_path_count`, `feature_extraction.detour_top_n`, `feature_extraction.high_fanout_min`, `feature_extraction.route_fragility_detour_ratio_min`, `feature_extraction.site_headroom_margin_tiles`, and `feature_extraction.design_scale.{small_lut_ff_max,medium_lut_ff_max,large_lut_ff_max}`. `src/fpl26_agent/config.py` exposes them as `FeatureExtractionConfig` on `AgentConfig.feature_extraction`; missing keys fail config loading, and numeric policy/feature-extraction thresholds must be finite numbers. CLI startup logs `feature_extraction=<json>` so the active worker extractor bounds, design-scale buckets, route-fragility cutoff, site-headroom expansion margin, and high-fanout threshold are visible beside policy thresholds.

### High-risk config drift
- hidden thresholds in code
- preset names not matching action IDs
- benchmark-specific logic hard-coded outside config

### P3 benchmark override exception
`configs/public_benchmarks.yaml` exists as a prompt-approved Phase 3 exception. It has `schema_version: 1` and a `benchmarks` mapping keyed by benchmark ID. A matching benchmark entry may override `policy` thresholds and `feature_extraction` thresholds, including `feature_extraction.design_scale`; unknown benchmark IDs leave defaults unchanged. `load_config(..., benchmark_id=...)` records whether an override was applied, and CLI startup logs the benchmark ID, override file path, active feature-extraction config, and active policy thresholds.

### P3 seam 4 concrete action preset contract
`configs/action_presets.yaml` is a declarative data artifact with `schema_version: 1` and a `presets` list. Each preset contains only `action_id`, `params`, `estimated_runtime_sec`, and `estimated_risk`. P3 does not interpret this file for action admission, ordering, or ranking.

P5 hardening selective reroute preset update:
- `reroute.hot_branch` uses `max_branches`, `damage_mode: branch_subtree`, and `repair_mode: auto`.
- `reroute.shared_subpath` uses `max_branches`, `max_subpaths`, `damage_mode: branch_subtree`, and `repair_mode: auto`; shared-subpath planning requires repeated physical branch evidence such as repeated selected sink pins, not just a repeated net name.
- Python planning emits timing branch evidence for RW localization, not an executable Vivado string scope.
- Supported Vivado repair modes in the active P5 path are net-scoped: `repair_mode:auto` maps RW's net repair scope to one-net-at-a-time `targeted_nets_delay`, while explicit `targeted_nets_auto_delay` remains available only when the caller deliberately wants bounded constraint-driven repair. `targeted_pins_auto_delay` is no longer an accepted selective-reroute action mode because RW branch/subtree damage can remove multiple physical site pins for one logical Vivado pin. Arbitrary route directives and global reroute fallback remain disallowed.

P3 active-threshold logging:
- CLI startup logs `policy_thresholds=<json>` from `PolicyThresholds.to_dict()` after config load.
- This is logging only; it does not create policy admission behavior.

P3 classifier calibration update:
- The prompt-approved 2026-05-03 calibration changed only default threshold values, not keys or schema shape: `shared_net_count_top20_min=10`, `fanout_cluster_score_min=0.40`, `routing_dominated_net_delay_fraction_min=0.80`, `detour_ratio_min=2.5`, and `moderate_spread_tiles_mean_max=150`. The change reduces real-benchmark pathology saturation while preserving config-governed threshold ownership and benchmark override plumbing.

---

## 4. Python shared dataclass and enum contract
### Planned owner
- `src/fpl26_agent/types.py`

### Planned core enums
- `DesignScale = {"small", "medium", "large", "huge"}`
- `Pathology = {"shared_fanout", "routing_dominated", "detour_dominated", "spread_dominated", "block_endpoint", "clock_sensitive", "mixed"}`
- `ActionId = {`
  - `physopt.runtime`
  - `physopt.explore`
  - `reroute.hot_branch`
  - `reroute.shared_subpath`
  - `replicate.clustered.small`
  - `replicate.clustered.medium`
  - `move.detour_guided`
  - `move.detour_guided_fence_aware`
  - `blockreg.dsp`
  - `blockreg.bram`
  - `blockreg.uram`
  - `pblock.local_repack`
  - `clockopt.once`
  - `tighten_clock.bootstrap`
  - `}`

### Important admission rule
`clockopt.once` may exist in enums/schemas before it is policy-admitted, but it must not become an available action before Phase 10.

### P4 seam 4 action catalog and ranking contract
- `policy/action_catalog.py` introduces the scaffold-only action ID `p4.validation_noop`. It is not part of `ActionId`, not present in `configs/action_presets.yaml`, and not a public recipe family. It exists only to drive P4 validation-loop plumbing.
- Catalog entries carry `action_id`, `params`, `estimated_runtime_sec`, `estimated_risk`, `required_equivalence_mode`, `implementation_phase`, `implementation_status`, `preset_ref`, and `scaffold_only`.
- In P4, `p4.validation_noop` is the only executable catalog entry. It declares `EXACT_LOGICAL_HASH` equivalence and `implementation_status=P4_SCAFFOLD`.
- Real recipe action IDs are visible from the enum/presets but have `implementation_status=NOT_IMPLEMENTED` until their owning phase implements them. Visibility for reasoning does not imply execution.
- `clockopt.once` is explicitly blocked before P10 with reason `clockopt_blocked_until_p10`.
- `policy/rules.py` consumes only `FeatureSnapshot`, `PolicyThresholds`, catalog metadata, current phase, and optional compact failed action IDs. The optional failed-action input can suppress a repeated exact placeholder attempt but does not implement P8 stop rules.
- `policy/action_ranker.py` is deterministic and side-effect free. It does not parse tool reports, execute actions, read raw RapidWright/Vivado internals, call an LLM, or mutate checkpoint state.
- Seam 4 adds no new config thresholds; all feature predicates and scores use the existing typed `PolicyThresholds` fields.

### P5 seam 1 recipe interface and executable-status contract
- `src/fpl26_agent/recipes/base.py` introduces an internal, schema-versioned recipe interface: `RecipeExecutionRequest`, `RecipeExecutionResult`, `RecipeProvenance`, `RecipeMutationStatus`, `RecipeScopeKind`, and `stable_scope_digest(...)`.
- P5 recipe base objects are physical-only by default and now require `RECIPE_CERTIFICATE` through `P5_PHYSICAL_ONLY_EQUIVALENCE`. This is still a P5 physical-only proof surface, not a P6 topology-changing certificate.
- `ImplementationStatus` now has an explicit `IMPLEMENTED` value for real recipe seams. `P4_SCAFFOLD` remains reserved for `scaffold_only=true` entries such as `p4.validation_noop`; a real action marked `P4_SCAFFOLD` is blocked with `p4_scaffold_status_reserved`.
- The default catalog marks `physopt.runtime`, `physopt.explore`, `reroute.hot_branch`, and `reroute.shared_subpath` as implemented at `current_phase=5`; `replicate.clustered.small` and `replicate.clustered.medium` are implemented at `current_phase=6`. Future action families remain non-executable until their owning phases.
- `clockopt.once` remains blocked before P10 regardless of feature relevance or implementation metadata.

### P5 seam 2 physopt execution and provenance contract
- `physopt.runtime` and `physopt.explore` are `ImplementationStatus.IMPLEMENTED` catalog entries at phase 5.
- P5 hardening changed the default params to scoped physical-only modes: `physopt.runtime -> scoped_routing_opt` and `physopt.explore -> scoped_placement_routing_opt`. The recipe resolves the contest path group from current authoritative Vivado contest metrics and normalizes action params with `physopt_mode`, `path_group`, and `timeout_sec`.
- Legacy `RuntimeOptimized` and `Explore` directive params are not supported by the active P5 optimizer. Physopt actions must use the scoped modes in `configs/action_presets.yaml`.
- `schemas/recipe_provenance.schema.json` version 1 backs P5 recipe provenance artifacts. `CandidateStore.write_recipe_provenance(...)` validates and writes append-only `*.recipe_provenance.json` files under `artifacts/runs/<benchmark_id>/<run_id>/`, returning the exact allocated artifact path for the controller to retain.
- `RecipeProvenance.scope_kind=physopt_design` records `preset_ref`, `physopt_mode`, `path_group`, exact `options`, `timeout_sec`, and a stable `recipe-scope-sha256:<sha256>` digest. The digest is a no-repeat key component and not an equivalence proof.

### P5 hardening selective reroute planning contract
- `src/fpl26_agent/recipes/selective_reroute.py` plans `reroute.hot_branch` and `reroute.shared_subpath` from bounded structured Vivado contest-path branch evidence: net name, source pin, sink pin, path index, branch index, slack, delay fields, path group, route signature, and available checkpoint identity.
- Planning input is fresh structured `ContestCriticalPath` evidence from Vivado, not raw timing-report text or RapidWright timing.
- `reroute.hot_branch` selects branch evidence for RW route-tree localization; it no longer emits Vivado pin/net strings as the mutation primitive.
- `reroute.shared_subpath` requires repeated physical evidence such as repeated selected sink pins. Repeated net name alone is not enough. If repeated net evidence looks like high-fanout separable sink clusters, P5 records a later P6 replication candidate and skips mutation.
- Plans are bounded by capped `max_branches`; `reroute.shared_subpath` is also bounded by capped `max_subpaths`. Production caps are `max_branches <= 2`, `max_subpaths <= 16`, `max_paths_scanned <= 20`, and `max_candidate_branches <= 512`.
- Python planning ranks and prunes a bounded candidate pool; it does not decide the final physical reroute scope. RapidWright validates candidates against the loaded routed DCP, skips invalid/site-local/control/duplicate/no-PIP branches, and selects the final branch subset up to `max_branches`.
- Empty, unresolved, static/clock, site-local-only, and weak-hold-margin scopes fail before mutation in Python when cheap evidence is sufficient. RW localization returns stable rejection reasons for unresolved, ambiguous, fixed-route, static/clock, site-local, control-fanout, duplicate, and route-localization failures after inspecting the actual routed design.
- The RW request must include the lifecycle-proven `source_checkpoint_identity`. Java validates loaded path, byte count, and SHA-256 before branch resolution or route mutation and returns `rapidwright_checkpoint_identity_mismatch` on stale/wrong worker state. Python validates that the returned `candidate_dcp_path` is the requested scratch path and that `candidate_checkpoint_identity` matches the file bytes before Vivado opens the candidate.
- `SelectiveReroutePlan.scope_data()` records damage mode, repair mode, timeout, branch limits, source contest-path indexes, `branch_indexes`, selected branch evidence, route signatures, source checkpoint identity where available, reason tags, timing-evidence names, optional RW localization/damage details, and RW `candidate_scope` evidence when present. After a successful RW mutation, selected branch evidence comes from RW's final selected subset rather than the full candidate pool. `scope_digest()` uses the existing `recipe-scope-sha256:<sha256>` format and is suitable for same-run no-repeat guards, but it is not proof of legality or equivalence by itself.
- `schemas/recipe_provenance.schema.json` conditionally requires `scope_kind=selective_reroute` and reroute evidence fields for `reroute.hot_branch` and `reroute.shared_subpath`. Mutated reroute provenance must include non-empty source path indexes, branch indexes, branch evidence, route signatures, reason tags, timing-evidence net/sink names, and RW localization/damage details. Failed planning provenance may carry empty scope/source arrays with a stable failure reason; failed tool provenance with a valid plan preserves the real planned evidence.
- `controller.run_control_loop(..., current_phase=5)` executes implemented P5 physical recipes, loads a run-local `working_best_0.dcp` once through `CheckpointLifecycle`, runs physopt on the current loaded Vivado best, and runs selective reroute through RW damage plus Vivado candidate repair. Unsupported executable entries still fail closed as a defensive guard. `run_phase5_control_loop(...)` is only a compatibility delegate to the general loop.
- P5.5 rejection/provenance/pre-gate cleanup restores only dirty/stale lifecycle engines and discards the saved candidate. Hybrid reroute marks both Vivado and RW dirty; rejection reloads both from working best, while promotion immediately mirrors the repaired candidate to `official_output.dcp` and reloads RW from official.
- Failed physopt attempts are suppressed by `(action_id, normalized_params, scope_digest)` in the same run so a failed `physopt.runtime` does not block a different `physopt.explore` preset.

### P5 seam 4 selective reroute execution contract
- `reroute.hot_branch` and `reroute.shared_subpath` are `ImplementationStatus.IMPLEMENTED` catalog entries at phase 5 and require `RECIPE_CERTIFICATE`.
- `SelectiveRerouteRecipe.execute(...)` plans from fresh `ContestCriticalPath` evidence, calls `RWWorkerClient.localize_and_unroute_selective_reroute(...)`, opens the RW-written candidate in Vivado, maps the worker-provided net repair scope to the chosen Vivado repair mode, calls `VivadoSession.run_route_repair(...)`, saves the repaired candidate only after the Tcl helper reports success, and returns schema-backed `RecipeProvenance`.
- `controller.run_control_loop(..., current_phase=5)` can dispatch either physopt or selective-reroute recipes through the P5.5 lifecycle path. Reroute is treated as a hybrid mutation: RW becomes current on the damaged candidate it wrote, Vivado explicitly opens and repairs that candidate, RW is stale after Vivado repair until lifecycle restore or promotion reload, and promotion goes through `run_promotion_gate(...)` plus lifecycle promotion.
- Same-run failed-attempt suppression is keyed by `(action_id, normalized_params, scope_digest)`. For reroute, `scope_digest` includes the planned route scope, so a failed `reroute.hot_branch` on one bounded scope does not block a later distinct scope or parameterization for the same action ID.
- Planning failure, RW localization/unroute failure, Vivado repair failure, fast-gate failure, no-gain rejection, and equivalence failure all fail closed before selection continues; successful promotion immediately mirrors the saved candidate to `official_output.dcp` through lifecycle/manager primitives.

### P6 clustered-replication planning and primitive contract
- `src/fpl26_agent/recipes/clustered_replication.py` is present as the common P6 replication planning contract for `replicate.clustered.small` and `replicate.clustered.medium`. Seam 6 adds `ClusteredReplicationRecipe.execute_planned(...)` so the controller can preplan a replication scope, build the `(action_id, normalized_params, scope_digest)` no-repeat key before mutation, and apply that exact plan through the worker. `RwWorkerClientError` validation failures from real apply responses are classified before returning to the controller: candidate path/checkpoint identity/byte-count/SHA failures use `candidate_checkpoint_identity_mismatch`, while malformed success/certificate responses use `rw_replication_apply_response_invalid`. The older direct, non-controller `execute_direct(...)` path still plans internally for focused recipe tests and restores RW/Vivado itself on post-apply failures. Short-cone plans require `selected_replica_count * cone_cell_count` placement targets; every short-cone placement target must carry `replica_id`, matching `cone_copy_id`, `cone_cell_id`, `source_cell`, `site`, and `bel`, and when `cone_cells` is present every `(replica_i, cone cell)` pair must be present.
- The two action presets are cap profiles over the same `clustered_replication_v1` planner. Presets explicitly carry `allowed_replication_types`, candidate/path/sink/group/replica/cone/change caps, placement search radius, `cluster_policy=timing_region_balanced_v1`, `only_use_empty_sites`, `repair_mode=targeted_nets_delay`, `timeout_sec`, legacy timing-estimate-named geometry/diagnostic knobs (`timing_estimate_enabled`, `timing_estimate_use_for_pruning`, `timing_estimate_strong_unfavorable_margin_ps`, `timing_estimate_max_boundary_to_output_ratio`, `timing_estimate_geometry_slack_ratio`), and generic clustered-sandbox budget knobs (`clustered_sandbox_enabled`, `clustered_sandbox_worker_count`, `clustered_sandbox_global_candidate_cap`, `clustered_sandbox_probe_budget`, `clustered_sandbox_close_relief_ratio`, `clustered_sandbox_safer_destination_relief_ratio`). TimingModel ranking knobs and the ED-only sandbox flag are no longer accepted, and no Java pre-apply TimingModel rank/prune service remains. The sandbox budget knobs are consideration-set/probe policy, not structural rank truth; default presets keep the generic sandbox disabled with one worker, a global cap of 5, and a bounded affected-path probe budget of 512.
- Python normalization sorts/de-duplicates allowed replication types into the supported certificate order, validates only explicit P6 keys, and clamps values to documented hard safety caps by action profile. Medium has wider caps but the same algorithm; it may still choose the same actual edit as small. The FF-driver replica cap is not a separate "medium means N clones" heuristic: the effective `max_replicas` is also bounded by `max_sink_groups - 1`, `max_changed_cells`, and `max_changed_nets - 1`, so the planner chooses the actual replica count from the proven sink topology while changed-object caps still bound ECO damage.
- `ClusteredReplicationPlan` can express selected source object, replication type, sink clusters, selected replica count, placement targets, partition evidence, reason tags, source checkpoint identity, normalized params, selected caps, `replication-plan-sha256:<sha256>`, and `replication-scope-sha256:<sha256>`. Selected replica count must be exactly zero for `equivalent_driver_rewire_v1`; clone-style primitives still require at least one replica. Short-cone plans must carry `source_object_kind=short_cone`, `cone_root`, positive `cone_cell_count`, positive `cone_depth`, and may carry discovered `cone_cells` plus per-cone-cell placement targets. Python plan construction, Python worker-client payload validation, and Java apply contract validation enforce these primitive-specific rules before mutation. Selected planner caps are certificate-shaped and include allowed replication types, numeric caps, cluster policy, empty-site policy, repair mode, timeout, timing-pruning thresholds, and clustered-sandbox budget policy fields.
- `build_clustered_replication_plan_request(...)` requires lifecycle-proven source checkpoint identity and fresh structured `ContestCriticalPath` evidence. The scope digest includes selected object, replication type, partition evidence, placement/cluster data, selected caps, reason tags, and source checkpoint identity. The digest is a same-run no-repeat key component, not legality or equivalence proof.
- Policy admission reports replication relevance from existing feature fields: fanout cluster, hot fanout, or shared-fanout evidence. Both replication actions are `ImplementationStatus.IMPLEMENTED` at `current_phase=6`, remain feature-gated, and require `RECIPE_CERTIFICATE`.

### P6 seam 6 general lifecycle controller integration
- `controller.run_control_loop(..., current_phase=<explicit phase>)` is the general lifecycle-backed recipe loop for P5 and P6 implemented actions. The generic loop has no phase default, so direct callers must pass the intended phase; `run_phase5_control_loop(...)` and `run_phase6_control_loop(...)` are thin compatibility delegates at the bottom of `controller.py`.
- The general loop keeps the P5.5 working-best lifecycle, action admission/ranking, same-run attempt suppression, candidate store/regression log, and `run_promotion_gate(...)` as the only promotion decision point.
- For clustered replication, the controller preplans with `RWWorkerClient.plan_clustered_replication(...)` from lifecycle-proven source checkpoint identity and fresh contest critical paths. A successful plan supplies `replication-scope-sha256:<sha256>` for the same-run no-repeat key, then `ClusteredReplicationRecipe.execute_planned(...)` applies that exact plan, opens and repairs the RW-written candidate in Vivado, saves the repaired candidate, and writes an append-only replication certificate artifact through `CandidateStore.write_replication_certificate(...)`.
- Clustered-replication planning failures are auditable controller results, not ranking misses. A non-OK planning response records a rejected candidate with the worker rejection reason, while a planning exception records `clustered_replication_planning_failed`; neither path creates scratch, marks lifecycle dirty, calls the promotion gate, or reloads already-clean engines. The same planning-failure attempt key is suppressed so the loop does not spin, while other actions/scopes remain selectable.
- Post-plan clustered-replication failures that return `mutated=False` restore dirty lifecycle engines first; only after successful cleanup does the controller write a rejected candidate/regression record with the scratch checkpoint path, actual `failure_reason_code`, `rollback_source`, no promotion, and equivalence marked `NOT_RUN`. Cleanup failure still raises instead of returning a misleading rejected result.
- Replication uses the same hybrid lifecycle contract as selective reroute: both Vivado and RapidWright are marked dirty before mutation, Vivado is recorded as the saved current candidate after repair/save, rejected candidates restore every dirty/stale engine, and promoted candidates immediately copy the saved candidate to `official_output.dcp` through `CheckpointLifecycle.promote_saved_candidate(...)` while reloading RapidWright from official.
- The promotion gate receives the replication certificate artifact as `certificate_path`. For P6 certificate validation, `PromotionGateRequest.current_best_checkpoint` is the lifecycle source checkpoint path used by the worker, while official-output persistence still goes only through lifecycle/manager promotion primitives. No-gain and fast-gate failures reject before equivalence; gain candidates require the P6 certificate validator to pass.

### P7 seam 1 detour movement contract
- Historical seam 1 state: the detour movement actions were introduced with complete presets in `configs/action_presets.yaml` but remained non-executable while the contract was proof-only. Current seam 7 state: both entries are `IMPLEMENTED` at phase 7, remain `EXACT_LOGICAL_HASH`, and are admitted only through the P7 detour-feature gate.
- `src/fpl26_agent/recipes/detour_local_move.py` owns contract-only normalization for P7 movement params: `max_candidate_cells`, `max_moved_cells`, `max_candidate_sites_per_cell`, `search_radius_tiles`, `same_clock_region_required`, `only_use_empty_sites`, `allow_occupied_site_free_bel`, `max_impacted_nets`, `max_route_repair_nets`, `min_detour_ratio`, `min_predicted_route_span_reduction`, `max_boundary_route_cost`, `fence_mode`, `fence_margin_tiles`, `avoid_hard_block_columns`, `repair_mode`, `timeout_sec`, and `preserve_unaffected_route_claims`.
- Hard caps clamp numeric movement bounds by action profile. Current seam-1 caps keep `max_moved_cells=1`, require `repair_mode=targeted_nets_delay`, keep both actions empty-site-only, and reject `allow_occupied_site_free_bel=true` with `occupied_site_move_blocked`.
- Helper surface: `is_detour_move_action`, `normalize_detour_move_params`, `detour_move_attempt_action_params`, `detour_move_plan_payload_digest`, `detour_move_scope_digest`, `movement_proof_digest`, and `validate_movement_proof_schema`.
- `DetourMovePlan` records `plan_kind=detour_local_move_v1`, normalized params, selected planner caps, source checkpoint identity, required `feature_snapshot_evidence`, selected timing evidence, moved cells, target placements, target legality evidence, fence evidence, impacted nets, repair scope, route-preservation claims, planner score/components, rejection bucket summaries, placement bucket summary, `detour-move-plan-sha256:<sha256>`, and `detour-move-scope-sha256:<sha256>`.
- `DetourMoveApplyResponse` defines the future apply success/error response shape without adding worker endpoints in seam 1.
- `schemas/movement_proof.schema.json` backs append-only `detour_physical_move_v1` proof artifacts. These proofs are audit/provenance evidence for exact-hash movement attempts only; they are not P5 recipe provenance, are not P6 replication certificates, and are not passed to the promotion gate as `RECIPE_CERTIFICATE` proof. The logical immutability fields `same_logical_cells`, `same_logical_nets`, and `same_logical_connectivity` are affirmative-only (`true`) in both schema and Python validation; contradictory `false` evidence is rejected before `CandidateStore.write_movement_proof(...)` writes an artifact.
- `CandidateStore.write_movement_proof(...)` validates and writes `*.movement_proof.json` under the P4 run artifact directory convention.

### P7 seam 2 controller skeleton
- `controller.run_phase7_control_loop(...)` is a thin compatibility delegate to `run_control_loop(..., current_phase=7)` and keeps the generic loop explicit-phase-only.
- `_control_loop_supports_action(...)` recognizes detour movement actions starting at phase 7 while all named post-P7 action families remain unsupported by the controller.
- Seam 2 originally kept catalog P7 movement blocked and recorded planning-unavailable placeholder rejections. Seam 7 supersedes that placeholder behavior: default P7 movement actions are now implemented, policy admission is detour-feature-gated, and `PlannedControlAction.movement_plan` is populated by controller preplanning.

### P7 seam 3 worker plan API shell
- `RWWorkerClient.detour_move_plan(...)` sends `action_id`, normalized `action_params`, required `source_checkpoint_identity`, a required schema-backed `FeatureSnapshot` payload, and optional `suppressed_scope_digests` over the existing stdio JSON transport method `detour_move_plan`. Vivado critical paths are no longer nested in method params; `_request(...)` attaches them once as top-level `timing_context={critical_path_source:"vivado_contest_paths", critical_paths:[...]}` so Java parses `WorkerTimingContext` before dispatch and can share the same path skeleton across feature extraction, clustered replication, detour movement, and generic sandbox timing. Python rejects P7 detour action params above the recipe hard caps before sending and validates `feature_snapshot` against `schemas/feature_snapshot.schema.json` before `_request`; Java repeats the hard-cap and schema-like required-field/scoring-field rejection at the raw worker boundary, including strict integer checkpoint `byte_count`, nested `contest` fields, `block_endpoint_mix` keys/ranges, and non-fractional integer counts. If `feature_snapshot` carries `checkpoint_sha256`, `source_checkpoint_sha256`, `checkpoint`, or `source_checkpoint_identity`, Python and Java require it to match the source checkpoint identity; the current top-level `FeatureSnapshot` does not carry identity, so missing identity fields are recorded as `snapshot_identity_status=not_declared` rather than treated as proof of freshness.
- Python validates P7 plan responses as either `{"status":"error","rejection_reason":...}` or `{"status":"ok","movement_plan":...}`. Successful `movement_plan` payloads must use `plan_kind=detour_local_move_v1`, `detour-move-plan-sha256:` and `detour-move-scope-sha256:` prefixes, source checkpoint identity, normalized params, selected planner caps, non-empty feature snapshot evidence with finite detour-pressure score, timing evidence, moved cells, target placements, target legality, fence evidence, impacted nets, repair scope, route-preservation claims, score components, rejection summaries, placement bucket summary, and a recomputed plan digest.
- Java `RwWorkerServer` dispatches `detour_move_plan` through `EditService.detourMovePlan(...)` to `DetourMoveService`. Seam 4 keeps the endpoint read-only but replaces the shell-only rejection with a minimal conservative planner: it parses contest critical paths, validates source and snapshot evidence, extracts RapidWright detour evidence, filters to already placed supported LUT/FF cells in slice sites, considers a branch net only for cells actually incident to that net, rejects unsafe/static/clock/fixed-route/control-like impacted nets before target search, searches empty legal targets through `PlacementSearch`, enforces same-clock-region and minimal fence/window evidence, records placement buckets/rejection summaries, includes snapshot-derived scoring evidence, and emits deterministic movement plans with P7 scope/plan digests when a tiny candidate survives.
- `detour_move_plan` remains read-only: it does not write candidate DCPs and does not call placement/unplacement APIs. P7 mutation is isolated to the explicit `detour_move_apply` endpoint added in seam 5.

### P7 seam 5 worker apply primitive
- `RWWorkerClient.detour_move_apply(...)` sends a normalized candidate path, action id/params, required source checkpoint identity, `plan_digest`, preplanned `movement_plan`, and optional candidate proof identity fields over the `detour_move_apply` stdio method. Python rejects detour apply candidate paths that equal the source checkpoint path or whose filename is `official_output.dcp` before `_request`.
- Python validates apply responses as structured errors or successful payloads with candidate checkpoint identity, movement plan, changed objects, repair scope, movement proof, plan digest, and scope digest. The validator recomputes movement plan/proof digests, enforces the plan/request source/action/params contract, requires empty logical changed-object arrays, checks repair-scope nets are a subset of impacted nets, rejects non-empty `repair_scope.pin_names` for `targeted_nets_delay`, requires logical immutability fields to be true, and keeps final authority tied to exact logical hash plus Vivado signoff.
- Java `RwWorkerServer` dispatches `detour_move_apply` through `EditService.detourMoveApply(...)` to `DetourMoveService.apply(...)`. Apply rejects candidate paths that equal the source checkpoint path or end in `official_output.dcp`, then revalidates source identity with strict integer `byte_count` parsing and `DcpStore.requireCurrentForIdentity(...)`, plan and scope digests, action params/hard caps, required feature snapshot evidence in the plan, original site/BEL, strong target legality using `PlacementSearch.belLocalPlacementQualityEvidence(...)`, same-clock constraints, current incident-net coverage, exact declared impacted-net equality, repair-scope subset, and impacted-net safety before mutation. P7 detour apply rejects unrelated branch/impacted nets, static/clock/fixed-route nets, and control-like reset/enable/valid/ready-style nets; it does not treat movement proof as a substitute for exact logical hash or Vivado signoff.
- The seam-5 apply primitive unroutes only declared impacted nets, moves one existing cell through RapidWright placement APIs, writes the candidate DCP, returns changed physical objects, repair scope, candidate identity, and schema-shaped audit movement proof. It reloads the source checkpoint if a mutation has started and apply fails.
- This seam still does not make movement proof a promotion substitute: promotion remains exact logical hash plus Vivado signoff, and controller/recipe execution remains for later seams.

### P7 seam 6 minimal movement recipe
- `DetourLocalMoveRecipe.execute_direct(...)` and `execute_planned(...)` provide the Python recipe path for a single P7 movement attempt. Seam 6 introduced the recipe before catalog/controller enablement; seam 7 now calls `execute_planned(...)` from the lifecycle controller. The direct path normalizes params, validates source checkpoint identity, calls `detour_move_plan(...)` when no preplanned movement plan is supplied, and returns structured planner rejections before mutation.
- The planned path calls `RWWorkerClient.detour_move_apply(...)` with the lifecycle-provided scratch candidate path, opens the returned candidate DCP in Vivado, runs `VivadoSession.run_route_repair(...)` with `repair_mode=targeted_nets_delay`, declared repair nets only, and empty pin scope, saves the candidate checkpoint, finalizes the worker movement proof with post-repair candidate identity and physical-repair stage status, and writes it through `CandidateStore.write_movement_proof(...)` or an equivalent writer.
- `DetourLocalMoveExecutionResult` is exact-logical-hash only and carries the candidate DCP path, normalized params, movement plan, movement proof, proof artifact path, RW apply response, and Vivado repair evidence. Movement proof remains audit evidence; `RECIPE_CERTIFICATE` is not used for P7 movement.
- On post-apply failures the direct recipe reloads RapidWright and, when Vivado opened the candidate, Vivado from the source checkpoint before returning a structured failure. Under controller execution, `cleanup_on_failure=False` leaves dirty/stale restore to the lifecycle controller.

### P7 seam 7 controller movement execution
- `run_phase7_control_loop(...)` now delegates to the lifecycle-backed `run_control_loop(..., current_phase=7)` with real P7 movement execution enabled for `move.detour_guided` and `move.detour_guided_fence_aware`. Both catalog entries are `IMPLEMENTED`, exact-logical-hash actions and are feature-gated on detour evidence; P8/P9/P10 actions remain unsupported by the controller.
- The controller preplans P7 movement through `RWWorkerClient.detour_move_plan(...)` before scratch creation or lifecycle dirty marking. It passes latest contest critical paths, the current schema-backed `FeatureSnapshot`, lifecycle source checkpoint identity, and same-run suppressed movement scope digests. Structured planner rejections are recorded as rejected candidates without mutation.
- Successful plans are stored on `PlannedControlAction.movement_plan`, keyed with `(action_id, normalized_params, scope_digest)`, and executed through `DetourLocalMoveRecipe.execute_planned(..., cleanup_on_failure=False)` so controller lifecycle cleanup owns dirty/stale restore. Movement proof artifacts are tracked separately from recipe provenance and replication certificates.
- Mutated P7 movement candidates enter the existing promotion gate with `EquivalenceMode.EXACT_LOGICAL_HASH` and no certificate path. Movement proof remains audit evidence only; promotion, rollback, official-output mutation, exact logical hash, route status, hold, pulse width, and contest-clock Fmax remain owned by the existing lifecycle/promotion gate.

### P7 seam 8 full-run movement benchmark
- `tools/phase7/run_recipe_portfolio_benchmark.py` is now a Phase 7 movement benchmark instead of a renamed Phase 6 replication harness. It imports `run_phase7_control_loop(...)`, supports only `move.detour_guided`, `move.detour_guided_fence_aware`, and P7 movement-only `policy` scenarios, and removes clustered-replication algorithm flags from the CLI.
- The benchmark wraps Vivado, the RapidWright worker, and `CandidateStore` to emit Phase 7 timeline events. RapidWright movement calls are traced as `rapidwright.detour_move.plan.*` and `rapidwright.detour_move.apply.*`, with `rw_detour_move_plan_0001.json` / `rw_detour_move_apply_0001.json` result artifacts when those stages execute.
- Scenario records and summaries report detour plan/apply counts plus movement details when available: moved cell count, impacted net count, repair net count, plan digest, scope digest, target site/BEL, placement bucket summary, planner/apply rejection reason, movement proof digest, and exact-logical-hash equivalence outcomes.
- Safety classification is P7-specific: candidates must be P7 movement actions, use `EXACT_LOGICAL_HASH`, keep movement proof as audit evidence only, validate `detour_physical_move_v1` proof artifacts when written, preserve failed candidate DCPs for movement apply, Vivado repair, route/hold/pulse/exact-hash/promotion failures, and continue to reject original-input mutation or surviving non-lifecycle scratch DCPs.
- The first outside-sandbox smoke commands reached the full controller loop on `ispd16_example2_2025.1`. Forced guided and fence-aware scenarios opened Vivado/RapidWright, queried timing/features, wrote `rw_detour_move_plan_0001.json`, and safely rejected before mutation with `detour_move_planning_no_supported_candidate`; policy mode completed with `no_executable_action` under normal thresholds. No apply/proof artifacts were expected because no movement candidate passed planning.

### P7 seam 9 benchmark-driven planner quality
- `configs/action_presets.yaml` keeps P7 movement empty-site-only and exact-hash, and seam 9 lowered detour thresholds (`move.detour_guided.min_detour_ratio=1.5`, `move.detour_guided_fence_aware.min_detour_ratio=1.25`) so small detour-heavy designs reach real target/scope analysis. Seam 10 supersedes the seam-9 four-net cap with a stricter two-net repair/impact cap.
- `PlacementSearch.lutOutputSitePinAvailable(...)` now requires a target LUT output BEL pin to expose a connected site pin before accepting a target, including empty target sites. This prevents P7 detour movement plans from selecting empty LUT sites whose output cannot be reached by Vivado route repair.
- Current seam-9 benchmark evidence is smoke-scale, not final signoff: small guided/fence-aware runs on `amd_mini-isp_2025.1` and `logicnets_jscl_2025.1`, guided runs on `vexriscv_re-place_2025.1` and `rosetta_3d-rendering_2025.1`, and one medium guided/fence-aware run on `rosetta_optical-flow_2025.1` all completed through the full controller benchmark with zero promotions and clean pre-mutation planner rejections. Rejection artifacts include control-like/unsafe impacted-net filters, non-incident branch-net filters, unsupported/non-CLB filters, detour/route-span thresholds, and placement bucket evidence; no successful P7 movement candidate or Vivado/Fmax gain has been demonstrated yet.

### P7 seam 10 policy and benchmark classification
- `policy/rules.py` admits P7 detour movement actions only when the current `FeatureSnapshot` has action-preset detour evidence, nonnegative hold margin, positive local CLB headroom, positive route-fragility evidence, and no broad hard-block or clock-region risk. These are policy admission gates only; Vivado signoff and exact logical hash remain the promotion authority.
- `policy/action_ranker.py` gives P7 movement actions a movement-specific deterministic score: conservative guided moves favor local headroom/hold margin, while fence-aware moves favor spread/fragility evidence. This does not enable P8 history, P9 LLM, or P10 clock optimization.
- Current P7 movement presets cap both `max_impacted_nets` and `max_route_repair_nets` at `2`.
- `tools/phase7/run_recipe_portfolio_benchmark.py` now requires evidence-backed planner rejection diagnostics for `detour_move_planning_no_supported_candidate` and includes rejected-count/placement-search evidence in scenario markdown.
- `NetSafety.clockLike(...)` treats tokenized `CLK` as clock-like, preventing plain `clk` nets from entering P7 impacted/repair scope.

### Planned core dataclasses
- `ContestClockMetrics`
- `FeatureSnapshot`
- `ActionPreset`
- `ActionHistoryEntry`
- `CandidateResult`
- `PolicyRequest`
- `PolicyDecision`
- `EquivalenceResult` (introduced concretely in P4)

### P4 seam 1 concrete `CandidateResult`
- Owner: `src/fpl26_agent/types.py`
- Schema mirror: `schemas/candidate_result.schema.json`
- Schema version: `1`
- Baseline factory: `CandidateResult.baseline(...)` remains schema-valid and records candidate ID `baseline`, iteration `0`, action ID `baseline`, no scratch DCP, identical `contest_before`/`contest_after`, zero deltas, baseline outcome, and explicit equivalence fields.
- Candidate attempts record `iteration`, `action_id`, `action_params`, `checkpoint_path`, `scratch_dcp`, `official_output`, authoritative `contest_before`, authoritative `contest_after`, `delta_fmax_mhz`, `delta_wns_ns`, `fast_gate`, `outcome`, `promoted`, `rejection_reason`, and `rollback_source`.
- Required equivalence fields in serialized output: `equivalence_required`, `equivalence_mode`, `equivalence_ok`, `equivalence_outcome`, and `equivalence_artifact_path`.
- Required rollback provenance field in serialized output: `rollback_source`.
- P1 baseline rows set `equivalence_required=false`, `equivalence_mode=NOT_RUN`, `equivalence_ok=null`, and `equivalence_outcome=NOT_RUN`; later candidates must not omit these fields.
- Schema hardening: when `promoted=true` and `equivalence_required=true`, the schema requires `equivalence_ok=true`, `equivalence_outcome=PASS`, and a non-null `equivalence_artifact_path`.
- Schema consistency hardening: promoted candidates must have `outcome=PROMOTED`, `rejection_reason=null`, and `rollback_source=null`; `outcome=PROMOTED` requires `promoted=true`; `outcome=REJECTED` requires `promoted=false` and a non-null rejection reason; baseline rows require no scratch and `NOT_RUN` equivalence fields; `equivalence_ok=true/false` requires `PASS/FAIL` respectively.

### P3 seam 1 concrete `FeatureSnapshot`
- Owner: `src/fpl26_agent/types.py`
- Schema mirror: `schemas/feature_snapshot.schema.json`
- Schema version: `1`
- `contest` is serialized from the existing authoritative `ContestClockMetrics` shape; RapidWright timing must not fill or override contest-clock truth.
- `design_scale` uses the existing compact enum values only: `small`, `medium`, `large`, `huge`. Exact bucketing remains owned by later P3 feature helpers.
- `pathology_guess` uses the existing compact taxonomy only.
- `block_endpoint_mix` is a compact JSON object with endpoint resource fractions keyed only by `clb`, `dsp`, `bram`, and `uram`. FF/LUT-style CLB endpoints contribute to `clb`; DSP/BRAM/URAM endpoints contribute to their hard-block categories. In P3 it is endpoint-only: values are derived from Vivado startpoint/endpoint cells, not from all interior path cells.
- `hold_margin_min_ns` is nullable in the schema and dataclass until a later P3 seam wires a cheap authoritative Vivado-side source; `null` means unavailable, not hold-clean.
- The P3 2026-05-03 feature-vector shape delta added exactly five policy-facing fields: `critical_region_clb_site_headroom`, `max_hot_net_fanout`, `max_shared_net_path_count`, `max_shared_cell_path_count`, and `fanout_cluster_score_max`.
- `critical_region_clb_site_headroom` is CLB/Slice site headroom in the critical region expanded by `feature_extraction.site_headroom_margin_tiles`; it is a compact local availability signal, not Vivado placement legality proof and not DSP/BRAM/URAM move freedom.
- `max_hot_net_fanout` is the maximum fanout among critical hot non-clock nets, not global design `max_net_fanout`.
- `max_shared_net_path_count` and `max_shared_cell_path_count` are path-dominance counts for the most repeated critical net/cell; they differ from `shared_net_count_top20` and `shared_cell_count_top20`, which remain distinct repeated-object counts.
- `fanout_cluster_score` remains the mean sink separability over critical hot nets, while `fanout_cluster_score_max` is the best single hot-net separability score.
- Contractually bounded `[0, 1]` feature scores are `net_delay_fraction_top20_mean`, `logic_delay_fraction_top20_mean`, `fanout_cluster_score`, `fanout_cluster_score_max`, `congestion_score`, `hard_block_crossing_score`, `critical_region_clb_site_headroom`, `block_endpoint_mix.*`, `route_fragility_score`, and `pathology_confidence`.

### P3 seam 3 concrete feature helper contract
- `features/baseline.py` owns resource-count packaging and config-governed design-scale bucketing using `feature_extraction.design_scale`; the default thresholds preserve `small < 50k`, `medium < 200k`, `large < 750k`, and `huge >= 750k`, where size is `lut_count + ff_count`.
- `features/path_signature.py` owns delay-fraction means and repeated critical net/cell counts from already-normalized path records. Distinct repeated-object counts and max path-count dominance are separate semantics.
- `features/fanout.py` owns hot-net counting, critical hot-net max fanout, cluster-score averaging, and best-single-candidate cluster score from already-normalized net records. Worker-side `fanout_cluster_score` now means mean physical sink-cluster separability for critical high-fanout non-clock nets, not the fraction of top paths containing the hottest net; `fanout_cluster_score_max` is the best single hot-net separability.
- `features/detour.py` owns detour ratios from explicit ratios or actual/ideal path lengths.
- `features/geometry.py` owns spread, clock-region coordinate span, hard-block crossing score, CLB/Slice site headroom, and endpoint block mix from already-normalized path geometry records. `path_spread_tiles_mean` and `path_spread_tiles_max` are mean/max per-critical-path bounding-box spans in tile units over timing-path cells plus selected Vivado source-to-sink branch-route tiles only; unrelated branches of multisink nets are excluded. `critical_region_clb_site_headroom` is computed from SLICE-like available/occupied sites in the expanded critical region. `clock_region_span_mean` is the mean coordinate span `(max_cr_x - min_cr_x) + (max_cr_y - min_cr_y)`, so one clock region contributes `0`. `hard_block_crossing_score` means selected critical branches crossing DSP/BRAM/URAM route columns, not endpoint hard-block involvement and not IO/delay-heavy column traversal.
- `features/congestion.py` owns bounded congestion and route-fragility proxy aggregation from selected critical branch route-resource pressure. Zero-PIP/site-local branches do not become fragile merely because alternate-route richness is unavailable. Congestion includes selected-branch tile/PIP reuse plus local thin-route pressure from low alternate-routing richness combined with detour, hard-block crossing, clock-region span, or nontrivial route extent; site occupancy density may contribute only as a minor subcomponent.
- `features/pathology_classifier.py` owns deterministic classification from a completed `FeatureSnapshot` plus `PolicyThresholds`; it does not talk to Vivado or the RW worker. The classifier ranks pathologies with magnitude-aware internal scores while keeping emitted `pathology_confidence` bounded in `[0, 1]`; `mixed` confidence reflects the strength of near-tied pathology evidence. Shared-fanout classification requires repeated critical-net evidence plus graded hot-fanout or sink-cluster evidence, one hot net alone does not saturate the score, detour dominance requires both peak and mean detour support, spread dominance uses clock-region span only as bounded support for tile spread, non-mixed confidence includes margin over the runner-up pathology, and block-endpoint classification is derived from `block_endpoint_mix` endpoint fractions rather than `hard_block_crossing_score`. Near-zero WNS with `hold_margin_min_ns=None` is not positive clock-sensitive evidence; unknown hold margin contributes `0.0` to that classifier score.

### Synchronization rule
Any shape change here must be mirrored in:
- relevant JSON schema(s)
- relevant Java DTO(s), if part of the Python↔Java boundary
- relevant tests
- this inventory

### P2 seam 4 admitted DTO shells
- `CheckpointIdentity`: `path`, `byte_count`, `sha256`
- `FeatureRequest`: `request_id`, `checkpoint`
- `FeatureResponse`: P2 placeholder shell only; superseded in P3 by the worker-side feature support subset documented below.
- `EditRequest`: `edit_id`, `checkpoint`, `action`
- `EditResponse`: `edit_id`, `accepted`, `changed_objects`, `message`
- `PlacementCandidate`: `site`, `bel`, `score`, `reason`

These shells are for checkpoint persistence and service stability only. They do not define Phase 3 feature snapshot content or later recipe edit semantics.

---

## 5. Python↔Tcl/Vivado contract
### Owners
- `src/fpl26_agent/sessions/vivado_session.py`
- `tcl/*.tcl`

### Planned Tcl files
- `contest_clock.tcl`
- `fast_gate.tcl`
- `promotion_gate.tcl`
- `physopt_presets.tcl`
- `route_repair.tcl`

### Stable contract principles
- Python invokes bounded Tcl helpers, not arbitrary free-form Tcl synthesized by runtime model policy
- contest-clock measurement must be explicit and authoritative
- Tcl helper output must be parseable and stable enough for tests
- Vivado remains the only signoff authority

### Planned Vivado session methods
- `start()`
- `open_checkpoint(dcp_path)`
- `run_tcl(cmd, timeout_sec=...)`
- `save_checkpoint(dcp_path)`
- `query_contest_clock(clock_name)`
- `report_route_status_bool()`
- `report_hold_pulse_quick()`
- `route_incremental(directive=None)`
- `physopt(preset_name)`

### P1 seam 2 concrete Vivado/Tcl contract
- `VivadoSession.start()` launches a persistent `vivado -mode tcl -nojournal -nolog` process and verifies command responsiveness with a marker.
- When constructed with a resolved `max_threads`, `VivadoSession.start()` applies the session-level Vivado budget once after the ready marker with `set_param general.maxThreads <N>`, immediately queries `get_param general.maxThreads`, emits/parses `FPL26_VIVADO_THREADS schema_version=1 status=ok requested=<N> actual=<M>`, and stores the result as `thread_budget`. Error or missing-success records fail startup. This does not add per-command physopt options or process affinity.
- On Windows, the configured executable name is resolved through Python path lookup before launch so `vivado` can resolve to the installed `vivado.bat`.
- `VivadoSession.run_tcl(script, timeout_sec=None)` is a bounded internal primitive that appends a unique marker and captures stdout until that marker. Runtime policy must not synthesize arbitrary scripts for this method.
- `VivadoSession.open_checkpoint(dcp_path)` emits a bounded Tcl wrapper that checks `current_design`, closes any existing design through a checked `close_design`, then calls literal `open_checkpoint <path>`; it requires a `FPL26_CHECKPOINT ... status=ok operation=open_checkpoint` record and raises on close/open error records or a missing success record.
- `VivadoSession.save_checkpoint(dcp_path)` emits a bounded Tcl wrapper around the verified Vivado persistence command `write_checkpoint -force <path>`, requires a `FPL26_CHECKPOINT ... status=ok operation=write_checkpoint` record, and raises on `FPL26_CHECKPOINT_ERROR` or a missing success record.
- Checkpoint and logical-EDIF status records are emitted through a Tcl record helper with fixed field names and encoded values; raw path/message text is not interpolated into double-quoted `puts` strings.
- `tcl_word(...)` uses conservative braced Tcl words for command arguments and rejects `{`, `}`, LF, and CR rather than generating malformed Tcl.
- `VivadoSession.write_logical_edif_current(edif_path)` emits a bounded current-design `write_edif -force -security_mode all <path>` wrapper without `close_design` or `open_checkpoint`, requires a `FPL26_LOGICAL_EDIF_CURRENT ... status=ok` record, and raises on `FPL26_LOGICAL_EDIF_CURRENT_ERROR` or a missing success record.
- `VivadoSession.query_contest_clock(clock_name)` sources `tcl/contest_clock.tcl` and parses exactly one `FPL26_CONTEST_CLOCK ...` line.
- `VivadoSession.query_contest_critical_paths(clock_name, max_paths)` sources `tcl/contest_clock.tcl`, scopes setup paths to `-from/-to` the resolved contest clock, and parses one `FPL26_CONTEST_PATH ...` line per path with Vivado `DATAPATH_NET_DELAY`, `DATAPATH_LOGIC_DELAY`, escaped startpoint/endpoint pins, pins, cells, nets, and positional per-net `net_source_pins` / `net_sink_pins`.
- `VivadoSession.run_fast_gate()` sources `tcl/fast_gate.tcl` and parses exactly one `FPL26_FAST_GATE ...` line on success.
- `tcl/contest_clock.tcl` exposes `fpl26_query_contest_clock clock_name`, requires at least one matching contest clock, allows multiple matching contest clocks, scopes setup timing to that matching clock collection, and returns `schema_version`, `clock_name`, `clock_count`, `period_ns`, `wns_ns`, `fmax_mhz`, and `path_group`. `period_ns` comes from the selected timing path `REQUIREMENT` to avoid ambiguity when the matching contest-clock collection has more than one clock object.
- `tcl/contest_clock.tcl` separates authoritative contest-clock scoring from critical-path context export. `fpl26_query_worst_contest_clock_path` obtains the direct worst setup path with `-nworst 1 -max_paths 1`; combined clock-and-path queries use that path for `FPL26_CONTEST_CLOCK` and also pass it as a mandatory seed so path index 1 in the emitted `FPL26_CONTEST_PATH` rows remains the true worst path. Additional path rows are a bounded diverse context: raw paths are selected with a capped `-nworst`, duplicate start/end/first-branch paths are de-duplicated, indexed startpoint families are expanded through capped one-path-per-start-pin queries, and oversized indexed families are sampled instead of skipped wholesale. Huge-family sampling spends the first slots on the seed and nearest indexed siblings, then uses sparse spread samples for the remaining budget. Family per-pin timing expansion is capped by `min(max_paths, max(8, max_paths / 2), 32)`. The helper emits `FPL26_CONTEST_DIVERSE_PATHS schema_version=3` as diagnostic evidence with explicit `raw_seed_count`, `mandatory_count`, `family_pin_count`, `family_path_query_count`, `combined_candidate_count`, `emitted_count`, `duplicate_skipped_count`, `duplicate_group_count`, `max_duplicate_group_size`, `dominant_duplicate_startpoint`, `dominant_duplicate_endpoint`, `dominant_duplicate_first_branch`, `dominant_duplicate_slack_min_ns`, `dominant_duplicate_slack_max_ns`, `family_sampled_large`, and `family_skipped_unresolved` fields. Python parses this into `ContestCriticalPathDiversityEvidence` via `parse_contest_critical_path_diversity_output`; `parse_contest_critical_paths_output` intentionally consumes only `FPL26_CONTEST_PATH` rows. `VivadoSession` keeps the existing two-return methods compatible and adds `query_contest_critical_paths_with_diversity` plus `query_contest_clock_critical_paths_and_diversity`; phase benchmark wrappers persist the evidence in `critical_paths_*.json` under `critical_path_diversity`.
- `tcl/contest_clock.tcl` exports one branch source and one branch sink for every emitted critical-path net. Branch records are derived from adjacent different-cell pins in the Vivado timing pin sequence, following the official contest `extract_critical_path_pins` convention, oriented by Vivado pin direction where available, and resolved to a net from the same source/sink pin pair. The resolver compares full Vivado net segments from `get_nets -segments -of_objects <pin>` so hierarchical source/sink pin names such as producer-local and consumer-local segments remain one aligned timing branch; when a source/sink immediate net belongs to the shared segment set, that endpoint-local name is emitted deterministically. The Tcl helper must not build `nets` from an independently ordered path-level `get_nets -of_objects $path` list, because that can shift `nets[i]` away from `net_source_pins[i]` / `net_sink_pins[i]` on site-local or multisink timing branches. Ambiguous branch-net resolution errors before emitting an invalid `FPL26_CONTEST_PATH` row.
- `tcl/fast_gate.tcl` exposes `fpl26_fast_gate` and returns `schema_version`, `route_ok`, `hold_ok`, `pulse_width_ok`, `hold_wns_ns`, and `pulse_width_violations`.
- `tcl/fast_gate.tcl` computes `route_ok` from explicit `report_route_status -boolean_check PLACED_FULLY`, `ROUTED_FULLY`, `PARTIALLY_ROUTED`, and `ERRORS_IN_ROUTES` checks. It computes hold margin from `get_timing_paths -hold -max_paths 1 -nworst 1 -sort_by slack` plus timing-path `SLACK`, not from `report_timing_summary` text.
- Fast-gate infrastructure failures emit `FPL26_FAST_GATE_ERROR schema_version=1 stage=<route|hold|pulse_width> message=<token>` and do not emit a normal `FPL26_FAST_GATE` candidate result. Python parsing raises on this error record.
- `ContestClockMetrics.fmax_mhz` is validated in Python as `1000.0 / (period_ns - wns_ns)`.

### P5 hardening physopt Tcl/Vivado contract
- `tcl/physopt_presets.tcl` exposes `fpl26_physopt_preset preset_name physopt_mode path_group`.
- The scoped defaults are `physopt.runtime scoped_routing_opt` -> `phys_opt_design -routing_opt -path_groups <contest_group>` and `physopt.explore scoped_placement_routing_opt` -> `phys_opt_design -placement_opt -routing_opt -path_groups <contest_group>`.
- The helper exact-resolves the path group for scoped modes and emits `FPL26_PHYSOPT_PRESET ... status=ok` on success, or `FPL26_PHYSOPT_PRESET_ERROR ... status=error` on invalid preset, mode, path group, or command failure.
- The helper does not expose arbitrary options and does not use `-retime`, `-force_replication_on_nets`, clock optimization, tightened-clock flows, or specialist physopt wrappers.

### P5 hybrid route repair Tcl/Vivado contract
- `tcl/route_repair.tcl` exposes `fpl26_route_repair repair_mode net_names pin_names`.
- The only accepted repair modes are `targeted_nets_auto_delay` and `targeted_nets_delay`. RapidWright owns initial route damage; this helper never runs `route_design -unroute`.
- The helper uses glob-escaped `get_nets -quiet`, `get_pins -quiet`, and exact `get_property NAME <object>` equality against the supplied string. Empty, duplicate, unresolved exact-name, ambiguous exact-name, invalid repair mode, and invalid mode-specific scope inputs emit `FPL26_ROUTE_REPAIR_ERROR`.
- `targeted_nets_auto_delay` runs one bounded `route_design -nets $resolved_nets -auto_delay` command and then immediately checks whole-design route cleanliness with `report_route_status -boolean_check`.
- `targeted_nets_delay` runs `route_design -nets $one_net -delay` one net at a time; `-delay` nets are not batched. The same immediate route-clean check applies after the repair command(s).
- `VivadoSession.run_route_repair(...)` sources only `route_repair.tcl`, passes Tcl-list encoded net/pin names, requires an explicit timeout, raises on `FPL26_ROUTE_REPAIR_ERROR`, and requires a bounded `FPL26_ROUTE_REPAIR schema_version=1 status=ok ...` success record.
- `VivadoSession.run_physopt_preset(preset_name, physopt_mode, path_group, timeout_sec)` sources the helper, requires a success record, raises on error or missing success, and always passes an explicit timeout from the normalized action params.
- `PhysoptPortfolioRecipe` saves the optimized scratch through `VivadoSession.save_checkpoint(...)`, which persists with `write_checkpoint -force <scratch.dcp>`. In path-based fallback, the promotion gate opens that candidate scratch before validation. In the P5.5 lifecycle-proven path, the lifecycle records the saved current Vivado candidate and the gate skips the reopen only when proof is valid.

### P5.5 seam 1 current-design EDIF contract
- `write_logical_edif_current(...)` is a Vivado current-state evidence helper for later lifecycle-proven promotion/equivalence paths. It does not prove that the current design belongs to any candidate by itself; lifecycle state must provide that proof before seam 2 uses it.
- `write_logical_edif(checkpoint_path, edif_path)` remains the explicit path-based fallback that closes/reopens the requested checkpoint. The current-design wrapper does not change that literal behavior.

### Known contract risks
- multi-clock ambiguity if generic timing-summary logic is used
- stale tool state after rollback/promotion
- Tcl surface drift causing parser mismatch

---

## 6. Python↔Java/RapidWright worker contract
### Owners
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/...`
- Java DTO classes

### Stable architecture requirement
The Java side is a persistent local service, not a one-shot CLI wrapper.

### Planned worker methods
- `readCheckpoint(String dcpPath)`
- `getFeatureSnapshot(FeatureRequest req)`
- `planReplication(EditRequest req)`
- `applyReplication(EditRequest req)`
- `planDetourMoves(EditRequest req)`
- `applyDetourMoves(EditRequest req)`
- `planSelectiveUnroute(EditRequest req)`
- `applySelectiveUnroute(EditRequest req)`
- `writeCheckpoint(String dcpPath)`

### Planned Python-side methods
- `start()`
- `read_checkpoint(dcp_path)`
- `get_feature_snapshot(req)`
- `apply_edit(edit_req)`
- `write_checkpoint(dcp_path)`
- `reload_from(dcp_path)`

### Planned Java ownership
- `DcpStore` — current loaded `Design` and checkpoint metadata
- `FeatureService` — path/fanout/detour/geometry/congestion features
- `EditService` — bounded ECO applications and changed-object summaries
- `GeometryService` — site searches and fence-aware movement candidates
- `TimingGraphService` — physical support extraction around Vivado contest critical paths
- `CheckpointService` — scratch DCP writes and reload support

### Unresolved transport detail
Resolved in P2 seam 1: the worker uses line-delimited JSON over stdin/stdout of a persistent local Java subprocess.

Request shape:
- `schema_version`: integer, currently `1`
- `id`: non-empty request ID generated by Python
- `method`: method name
- `params`: object

The Java worker validates `schema_version == 1` and requires `params` to be present before dispatching a request. Checkpoint methods read path fields only from `params`, not from the raw top-level request.

Response shape:
- `schema_version`: integer, currently `1`
- `id`: matching request ID
- `ok`: boolean
- `result`: object when `ok=true`
- `error`: string when `ok=false`

P2 seam 1 admitted methods:
- `health` returns `status`, `worker`, and `protocol`
- `shutdown` returns shutdown acknowledgement and lets the Java process exit

P2 seam 2 admitted checkpoint methods:
- `load_current` with `dcp_path`: loads the checkpoint into the warm worker mirror and returns `path`, `current_path`, `byte_count`, `generation`, and `action`.
- `write_current` with `dcp_path`: writes the currently loaded checkpoint mirror to the destination path and returns the same metadata fields.
- `reload_from` with `dcp_path`: replaces the worker mirror from an explicit checkpoint path and returns the same metadata fields.
- `clone_to_scratch` with `source_dcp` and `scratch_dcp`: copies source to scratch, makes scratch the worker mirror, and returns the same metadata fields.

P3 timeout correction:
- Python `RWWorkerClient` uses `checkpoint_timeout_sec` for `load_current`, `write_current`, `reload_from`, and `clone_to_scratch` because public large DCP `Design.readCheckpoint(...)` calls can exceed the cheap RPC timeout.
- Python `RWWorkerClient.get_feature_snapshot(...)` uses `feature_timeout_sec`; cheap methods such as `health` keep using `request_timeout_sec`.

Path normalization rule in P2: Python sends absolute POSIX-style path strings generated with `Path(...).resolve().as_posix()`. Java consumes them with `Path.of(...).toAbsolutePath().normalize()`. The canonical optimizer checkpoint owner remains Python `CheckpointManager`; Java `DcpStore` is only a warm worker-side RapidWright mirror.

P2 seam 2 backend: `DcpStore` keeps a resident `com.xilinx.rapidwright.design.Design` loaded with `Design.readCheckpoint(Path)` and writes through `Design.writeCheckpoint(Path)`. The worker classpath must include both the compiled worker classes and the RapidWright standalone jar. Tests use the jar installed by the Python `rapidwright` package and override `APPDATA` / `LOCALAPPDATA` plus `user.home` to keep RapidWright support-data writes in test scratch.

P2 seam 3 reload identity: checkpoint responses include `path`/`current_path`, `byte_count`, and `sha256`; Python compares those fields against the local `CheckpointIdentity` after `reload_from`. A mismatch is a hard boundary error.

P2 seam 4 DTO mirror shape: Python and Java request DTOs use a nested `checkpoint` object with `path`, `byte_count`/`byteCount`, and `sha256`; the boundary is intentionally not flattened into separate checkpoint path/hash fields.

P2 seam 4 Java service shells, superseded where noted by P3:
- `FeatureService.describeShell(...)` existed as a P2 placeholder only. P3 replaced the feature response with the worker-side support subset documented below.
- `EditService.describeShell(...)` returns an unaccepted response noting later phases own edit planning.
- `GeometryService.describeShell(...)` returns a placeholder placement candidate without geometry ranking.

The Java server must write protocol responses to stdout only. Diagnostics belong on stderr so the Python client can treat stdout as the bounded transport stream. Rich feature extraction, real edit planning, and geometry ranking remain outside Phase 2.

P3 seam 2 admitted feature method:
- `get_feature_snapshot` with nested `checkpoint` object (`path`, `byte_count`, `sha256`) and nested `feature_extraction` object (`critical_path_count`, `detour_top_n`, `high_fanout_min`, `route_fragility_detour_ratio_min`, `site_headroom_margin_tiles`, and logged Python-side `design_scale` thresholds) returns a worker-side feature subset from the requested checkpoint through the existing stdio JSON transport. The Vivado contest critical paths are carried beside params in top-level `timing_context`, parsed by Java as `WorkerTimingContext`, and then converted into `TimingGraphService.ContestPath` evidence.
- The approved `RwWorkerServer.java` change is limited to constructing the P3 feature services and dispatching `get_feature_snapshot`; the transport shape and checkpoint methods are unchanged.
- Python `RWWorkerClient.get_feature_snapshot(...)` validates required fields, schema version, path, byte count, SHA-256, and all bounded proxy ranges before returning the response.
- `FeatureResponse` is a worker-side support response rather than the full `FeatureSnapshot`: checkpoint identity, resource counts, cell/net/site-inst counts, `critical_path_count`/`critical_path_source`, fanout/path-signature support fields, max shared-object path dominance, critical hot-net max fanout, detour/spread/congestion/fragility proxies, CLB/Slice critical-region site headroom, and endpoint block mix. It deliberately does not own Vivado contest metrics, benchmark ID, design scale, hold margin, or pathology classification. Endpoint mix uses the schema-compatible keys `clb`, `dsp`, `bram`, and `uram`; the old `lut` key is retired.
- `FeatureService` reads the resident `DcpStore` design only after `DcpStore.requireCurrentForFeatures(...)` verifies that the requested checkpoint path, byte count, and SHA-256 match the currently loaded worker checkpoint. This is feature extraction only; it is not a signoff, promotion, edit, or policy path.
- `TimingGraphService` is present only for physical/routing support data around Vivado contest critical paths and does not claim Vivado timing truth. Its P3 corrected values use Vivado contest path identity and Vivado path net/logic delay split, then use RapidWright only for repeated critical nets/cells, max repeated-object path dominance, selected-branch route walks from aligned `net_source_pins[i]` / `net_sink_pins[i]`, endpoint/cell tiles, clock-region coordinates, selected-branch hard-block route-column crossing, alternate-route richness, config-backed high-fanout thresholds, and max fanout among critical hot nets. `fanout_cluster_score` is the mean sink separability of critical high-fanout non-clock nets and `fanout_cluster_score_max` is the best single hot-net separability; both are normalized in `[0, 1]` at the Java DTO, Python worker-response validation, final assembly, and schema boundary. Placed sink tiles are split into two deterministic clusters seeded by the farthest-apart sink locations; centroid separation is normalized by sink bounding-box span, then reduced by imbalance and within-cluster spread. No hot nets, fewer than two placed sinks, or one sink location return `0.0`. Detour ratios are contest-style: select aligned `net_source_pins[i]` / `net_sink_pins[i]` for `nets[i]`, build an end-node to start-node map from `net.getPIPs()`, walk from the selected sink pin connected node back to the source node, sum tile-to-tile Manhattan distances along the actual routed chain, and divide by direct source/sink tile Manhattan distance. Detour, spread, clock span, hard-block crossing, congestion, and route fragility must not use global `pins[2*i]` ordering, PIP count, shortest hop count, corridor fallback, whole-net fallback, or an arbitrary first sink. Endpoint mix is derived from startpoint/endpoint cells only. Missing contest critical-path evidence is a worker error, not an all-zero snapshot; parser/client/worker checks reject branch-pin lists whose counts do not match `nets`, and routed nets whose exact source/sink node chain cannot be resolved fail instead of returning proxy detour evidence. Zero-PIP site-wire branches are represented only from the selected branch source/sink cell tiles and do not introduce whole-net route evidence. Source mechanics are adapted from the Apache-2.0 official contest repo primitives `get_critical_high_fanout_nets`, `extract_critical_path_pins` / `extract_critical_path_cells`, `analyze_critical_path_spread`, and `analyze_net_detour`.
- `GeometryService` exposes analysis-only geometry/congestion support data, not site ranking or edit planning. Its P3 QA-hardened spread, clock-region span, hard-block crossing, CLB/Slice site headroom, congestion, and route-fragility values come from selected critical-branch tile/PIP evidence and real fabric/site resources in the critical-path region, using the same official contest repo mechanics documented for `analyze_critical_path_spread`, `analyze_fabric_for_pblock`, `get_tile_info`, and `search_sites`. Spread is measured as per-path critical bounding-box span rather than max sequential cell-to-cell distance; `critical_region_clb_site_headroom` counts available and occupied SLICE-like sites in the critical region expanded by `site_headroom_margin_tiles`; hard-block crossing is a bounded selected-branch DSP/BRAM/URAM hard-block-column and clear interface-route crossing severity that still excludes endpoints and IO-only columns; congestion is a route-pressure proxy from branch tile/PIP reuse, branch sharing, local thin-route pressure, hard-block column pressure, and a minor occupancy-density component; route fragility combines detour, route pressure, alternate-routing richness only for inter-site routed branches, hard-block crossing, clock-region span, and fanout/shared critical pressure. Headroom is not Vivado legal-placement proof and CLB headroom does not represent DSP/BRAM/URAM move freedom.

P5 selective-reroute edit method:
- `selective_reroute_localize_unroute` takes `candidate_dcp_path`, `action_id`, `damage_mode`, `repair_mode`, `branch_evidence`, `max_branches`, and `source_checkpoint_identity`. `branch_evidence` is a bounded ranked candidate pool; Java owns final physical validation and selection.
- `source_checkpoint_identity` is required for normal controller calls and must contain `path`, `byte_count`, and `sha256`. Java calls `DcpStore.requireCurrentForIdentity(...)` before resolving branches or calling RapidWright unroute APIs; mismatches return `status:error`, `rejection_reason: rapidwright_checkpoint_identity_mismatch`, and a diagnostic message.
- On success, Java returns `candidate_dcp_path`, `resolved_scope`, `disturbed_route`, `repair_scope`, `selected_branch_evidence`, `candidate_scope`, `source_checkpoint_identity`, and `candidate_checkpoint_identity`. Python rejects any candidate path other than the requested scratch path, requires non-empty `selected_branch_evidence`, and fingerprints the returned candidate before Vivado opens it.
- `candidate_scope` records `candidate_count`, `selected_branch_count`, `selected_route_signatures`, and `rejected_counts_by_reason`.
- A zero-disturbance or no-reroutable-branch route scope returns a stable no-scope reason such as `site_local_reroute_scope` and does not create a candidate DCP when RapidWright can detect zero removed PIPs before writing.

P6 clustered-replication worker methods:
- `clustered_replication_plan` takes `action_id`, normalized `action_params`, `source_checkpoint_identity`, and optional compact `feature_snapshot` evidence in method params. Vivado critical paths are supplied through the shared top-level `timing_context`; Java uses the same `WorkerTimingContext` both for clustered structural path evidence and, when enabled, for generic sandbox `vivado_path_skeleton_delta` timing. Python requires source identity before sending. Java validates the loaded RW design identity through `DcpStore.requireCurrentForIdentity(...)` before returning any planning result.
- Seam 5 planner support can synthesize bounded plans for `ff_driver_fanout_replication_v1`, `lut_cell_replication_v1`, `equivalent_driver_rewire_v1`, and bounded acyclic LUT-only `short_cone_replication_v1` from current RW design evidence and Vivado contest critical-path nets. FF-driver planning is now intentionally narrow: the source must be an `FDRE`/`FDSE`/`FDCE`/`FDPE`, the source net must not be clock/static/control-like/fixed-route, the complete sink set must recover to exact logical sink pins with site evidence, fanout must be nontrivial, and dominant control-pin sink sets are rejected before mutation. A dedicated FF source classifier runs before partition/site search and classifies candidates as `data_ff_driver`, `state_or_fsm_driver`, `valid_ready_protocol_driver`, `enable_or_control_driver`, `reset_or_clock_like_driver`, or `unknown_control_risk`; non-data classes reject with `pre_apply_state_or_fsm_source`, `pre_apply_valid_protocol_source`, `pre_apply_control_enable_source`, `pre_apply_reset_or_clock_like_source`, or `pre_apply_unknown_control_risk`. The exact sink resolver cross-checks physical site pin, exact site wire, BEL pin occupancy, cell logical/physical pin mapping, site-wire net, and EDIF/net membership. If multiple logical pins survive for one physical site pin and all surviving pins have strict site-wire plus source-net proof, they are accepted as a grouped logical sink set with `grouped_sink_proofs`; if not, the candidate remains `sink_ownership_unproven` with `multi_logical_sink_behind_site_pin_unresolved` evidence. Within those limits the FF planner searches bounded source/partition/site topologies: multiple critical-sink partitions, multiple same-region legal FF site/BEL targets, planning-stage controlled-clone D/C/CE/SR boundary proof, and full-topology score components for Q-side benefit versus D/control boundary cost. D-boundary diagnostics now include `data_source_topology_evidence` classifying site-local D sources as `local_lut_source`, `local_mux_source`, `carry_or_arithmetic_source`, `hard_block_or_memory_source`, `constant_or_static_source`, `ordinary_inter_site_net`, `rapidwright_evidence_gap`, or `unknown_uncloneable_site_local_source`; planner decisions distinguish `controlled_lone_ff_clone_allowed`, `controlled_multi_ff_clone_allowed`, `site_local_d_try_then_prove`, `compound_ff_clone_required`, `lone_ff_clone_physically_invalid`, `sink_ownership_unproven`, source-class out-of-scope decisions, `large_fanout_cluster_partition_found`, `large_fanout_no_beneficial_partition`, and `large_fanout_sink_proof_exceeds_runtime_cap`. A failed controlled topology is recorded as a candidate-level rejection such as `unproven_d_boundary_physical_evidence` or `site_local_or_unrouted_d_boundary`, while the planner continues through remaining bounded alternatives; if no controlled topology survives but a generic FF split is still useful as evidence, the planner may emit a tagged `fanout_optimization_fallback_baseline_candidate` so signoff can record whether RapidWright's fallback is legal and physically beneficial. Short-cone discovery walks backward from the selected root through supported LUT primitives until boundary inputs, proves caps/depth/acyclic topology, and rejects unsafe boundary nets before they enter cone proof evidence. Short-cone is preferred over LUT clone when valid multi-cell evidence exists. The shared sink partitioner uses `timing_region_balanced_v1` to keep the critical sink's clock-region group on the replica/alternative side when site evidence is available, while medium and small remain cap profiles over the same algorithm. Default short-cone reachability is behavior-tested through a deterministic Java planner seam that returns the same production plan JSON shape from multi-cell cone and placement facts; real-DCP planner smoke remains opt-in. If no supported candidate is found it fails before mutation with `replication_planning_no_supported_replication_candidate` and a `planner_contract`, `ff_search_summary`, candidate summaries, and rejection summaries for physical debugging.
- Short-cone discovery now uses shared Java `LogicalNetIndex` evidence built once per planning pass instead of scanning `design.getCells()` for every cone input. The index records logical output drivers by net, logical sink pins by net, supported LUT output pin mapping, and ambiguity evidence; `ShortConeBuilder` rejects ambiguous logical drivers, keeps unsupported single upstream primitives as boundary inputs under the existing boundary-net safety checks, and enriches `selected_object` extras with root output pin/net, boundary pin-net map, internal net graph, topological order, per-cell primitive/INIT/logical-pin mapping summaries, and discovery status/rejection evidence.
- LUT-cell planning uses a per-source indexed placement path plus an explicit candidate-topology budget. The worker computes a deterministic per-partition placement alternative cap from `max_candidate_objects`, generated LUT partition count, and replica limits, then spends one shared LUT candidate-topology budget across partitions and sources during the planning pass. Budget caps are recorded as planner-budget evidence (`lut_candidate_budget_evidence`, `lut_candidate_topologies_budget_capped`) and planner decisions, not legality/proof rejections. Plan artifacts report `lut_partition_count`, `lut_max_candidate_objects`, `lut_max_placement_alternatives_per_partition`, `lut_candidate_topology_budget`, and `lut_candidate_topologies_evaluated`; selected LUT candidates are ordered by structural impact/source relief/placement-boundary evidence rather than pre-apply TimingModel rank or pruning.
- Short-cone planning now has a pre-apply admission contract before selection: `ShortConeSourceClassifier` classifies roots as `data_short_cone_driver`, control/protocol/state/reset-like, `unknown_control_risk`, or unsupported, and non-data classes reject before placement search. A cheap `preConeSourceClassEvidence(...)` gate runs before cone discovery and rejects only cone-independent, target-independent non-data evidence: unsafe/static/clock/control/fixed source nets, obvious source cell/net FSM/state/protocol/valid/ready/reset/clock/control names, dominant recovered FF control sink mix, or dominant recovered sink-name classes. Ambiguous sources still proceed through `ShortConeReplication.discoverShortCone(...)` and the full `shortConeSourceClassEvidence(...)`, which keeps cone-name/boundary/depth/cell evidence semantics unchanged. `ShortConeBoundaryPlanner` records one evidence row per cone boundary input net with logical/physical driver evidence, sink/site-pin/PIP evidence from `BoundaryEvidence`, `NetSafety` static/clock/control/fixed/safe-repair flags, class (`ordinary_routed`, `site_local`, `hard_unextendable`, `broad_control`, or `unresolved`), and TimingModel planner hooks marked `not_signoff_truth`; unresolved, fixed, broad-control, site-local/unrouted, unsafe-repair, and hard/unextendable boundary decisions reject before plan emission. Short-cone planning uses shared `SinkPartitionPlan.candidatePartitions(...)` so recovered atomic site-wire sink groups are not split, sets `selected_replica_count` to the number of cone copies, and emits sink-cluster cone placement evidence with copy/cell/source/site/BEL fields. Selected short-cone plans carry `short_cone_pre_apply_admission` in both `selected_object` extras and top-level plan metadata; this evidence is planning/admission proof only and not a Vivado Fmax/WNS or signoff-timing claim.
- Short-cone diagnostic artifacts now include `short_cone_search_summary`, `short_cone_candidate_score_components`, `short_cone_boundary_evidence`, `short_cone_timing_estimate`, `short_cone_pre_apply_admission`, and post-apply `short_cone_actual_topology`. Search summaries expose bounded counters for sources searched, cones discovered/rejected by source/discovery/boundary, sink-recovery/cache/discovery calls, unique discovery keys, depth/cell-cap discovery rejects, pre-cone reject count/classification/reason/evidence, source-classification/discovery/placement/boundary elapsed time, partitions and placements evaluated, timing estimates evaluated, timing-pruned candidates, accepted/rejected candidate topologies, and applied/promoted/rejected placeholders. Rejection reasons are short-cone-specific (`short_cone_source_control_like`, `short_cone_boundary_unresolved`, `short_cone_boundary_fixed_route`, `short_cone_boundary_cost_unfavorable`, `short_cone_timing_estimate_strongly_unfavorable`, `short_cone_internal_cost_dominates_output_savings`, `short_cone_clone_count_no_marginal_benefit`, `short_cone_no_legal_cone_placement`) while the underlying TimingModel estimates remain comparative pre-Vivado planner evidence only. No-gain short-cone promotion-gate rejections can now diagnose clean topology, boundary cost, internal cost, clone marginal benefit, control/source risk, or exact post-apply topology failure instead of returning only `no_contest_fmax_gain`.
- No-plan clustered-replication error payloads include top-level `short_cone_search_summary` beside the existing FF/LUT search summaries, so forced short-cone benchmark rejections expose counters, active caps, timing-estimate params, and representative short-cone rejection samples before mutation.
- FF-driver planning also has explicit runtime guardrails in the RapidWright worker: candidates whose source primitive cannot feed any enabled clustered-replication tactic are rejected before expensive exact sink recovery, FF legal site/BEL targets are indexed once per supported source by clock region, and placement alternatives per sink partition are bounded by the existing `max_candidate_objects` budget instead of multiplying every partition by every nearby legal site. These pruning steps must not bypass source classification, sink-ownership proof, boundary proof, post-apply topology proof, certificate validation, Vivado route repair, hold, pulse, or equivalence gates.
- Equivalent-driver planning uses structural two-net rank evidence instead of preliminary TimingModel or ED-only sandbox confidence. The public `equivalent_driver_post_rewire_sandbox_enabled` action param has been removed rather than mapped to the generic sandbox. ED candidate evidence may still preserve diagnostic pre-apply timing facts, but those facts are not rank truth and cannot keep an ED candidate ahead of structural destination-burden evidence. When `clustered_sandbox_enabled` is true, the same generic RapidWright sandbox final chooser used for all clustered tactics compares original no-op plus the structural final consideration set; no ED-only sandbox selection path remains.
- Equivalent-driver structural indexing is lazy and scoped to one clustered-replication planning pass. When `equivalent_driver_rewire_v1` is enabled, `ClusteredReplicationService` defers `EquivalentDriverRewire.buildEquivalentDriverIndex(design)` until the first supported LUT source reaches equivalent-driver candidate collection with recovered sinks and remaining candidate budget. Early source/protocol/reset/control rejects therefore do not pay the all-cell equivalent-driver index scan. Once built, the index and candidate generation are unchanged; ED-specific sandbox pruning has been removed in favor of the generic clustered sandbox final chooser. Plan artifacts emit `equivalent_driver_index_summary` plus flat evidence fields including `equivalent_driver_index_policy=lazy_on_first_structurally_eligible_lut_source_v1`, build deferred/called status, build ms, candidate-key count, and skip reason.
- Equivalent-driver structural key construction reuses the planning-pass `LogicalNetIndex` instead of recomputing all LUT input/output pin net lookups through a separate scan. `LogicalNetIndex` provides a read-only pin-net cache, supported-LUT input net map, supported-LUT output net, and equivalent-driver structural key cache using the same required semantics: same LUT primitive type, same INIT, and exact connected input-net map. Missing cache facts fall back to the same strict RapidWright pin-net lookup. Plan artifacts include diagnostic-only `logical_connectivity_cache_policy`, logical connectivity hit/miss counts, and equivalent-driver structural-key cache hit/miss counts. These fields are runtime evidence only and do not relax structural equivalence, sandbox policy, certificates, or Vivado signoff.
- Clustered-replication apply caches the ECOTools topology edit precondition per loaded `Design`/checkpoint identity for the duration of one immutable apply state. `EcotoolsPreconditionCache` computes the unfolded/uniqueified EDIF proof once before topology mutation, passes that result into FF controlled clone, LUT clone, equivalent-driver rewire, short-cone clone, and cached sink-group move callbacks, and marks the cache invalid after mutation. The original direct precondition path remains for sandbox-only helper calls. Apply artifacts emit `ecotools_precondition_cache` with policy, hit/miss counts, scan milliseconds, cached result, design identity/object id, and invalidation status. This is proof reuse only; it does not weaken ECOTools uniqueness proof, certificates, route/hold/pulse/equivalence gates, or Vivado signoff.
- Cross-tactic selection is structural-only. `ReplicationCandidateEnvelope` converts safe tactic candidates into `ClusteredCandidate` records, ranks by impact class, moved critical sinks, source fanout/span relief, added burden, edit size, and deterministic key, then builds one final consideration set. The consideration set always includes the structural leader, tactic-close candidates, and nondominated lower-risk alternatives, pruned only by `clustered_sandbox_global_candidate_cap`; there is no per-tactic cap and no TimingModel allocation for rank.
- `java/rw_worker/src/main/java/com/fpl26/rw/sandbox/` contains the generic sandbox operation model and optional final chooser. The package accepts tactic-agnostic edit records, loads a separate RapidWright `Design` per original/no-op and edited candidate, and can run a bounded `clustered_sandbox_worker_count` fixed-thread executor with no shared mutable `Design`/`Cell`/`Net`/`SiteInst` objects between workers. It repairs declared affected nets with RW route repair and scores `sandbox_score_ps` as the worst resolved full-path RapidWright delay across the bounded affected-path probe set. `SandboxAffectedPathResolver` resolves diverse Vivado critical paths, tactic-owned `SandboxAffectedBranchSeed` records, scoped repair-audit seeds, and the small sibling-path reserve into full worker critical-path probes that cross an affected branch or eligible sibling context; unresolved seeds become coverage evidence and are not scored as timing. The only exposed resolver knob is `clustered_sandbox_probe_budget`; it derives internal Vivado-path, semantic-seed, endpoint, high-fanout-sample, repair-audit, sibling-reserve, and final-full-path caps and logs them under `probe_coverage_summary`. The resolver does not ask RapidWright for full-design max delay and does not enumerate all fanout sinks. After each edit apply and repair, `SandboxRepairScopeAudit` compares only `repairScope.affectedNetNames()` before/after repair for source, sink-set, and PIP-set changes, logs unresolved pins from route repair evidence, and emits bounded `repair_scope_branch` affected-branch seeds for changed scoped branches. It does not scan unrelated nets. Sandbox results emit worker/execution/parallel-candidate evidence, per-candidate order/start/end/duration/failure classification, route/unrouted-pin evidence plus `repair_scope_audit` and `probe_coverage_summary`, selected probe path indices, resolved/unresolved full-path and segment counts, cap evidence, worst full-path probe kind/key, and root-level `sandbox_rejection_evidence` when no-op wins or infrastructure fails. The package must not import FF/LUT/short-cone/equivalent-driver tactic packages and never uses WNS for selection.
- FF/LUT/short-cone boundary planning emits structured `boundary_proofs` rather than only coarse pass/fail strings. Each row records `boundary_tactic`, source/target site/BEL context, boundary input pin, source/physical/logical net names, driver pin/cell, route class (`external`, `site_local`, `unrouted`, `fixed`, `static`, `clock_like`, `reset_like`, `control_like`, or `ambiguous`), repairability status, site-local reproducibility status, BEL pin compatibility status, required/conflicting site wires, exact rejection reason, confidence/evidence completeness, and soft flags. Candidate summaries mirror aggregate fields such as `boundary_proof_status`, `boundary_repairability`, `boundary_route_class`, `boundary_rejection_reason`, and site-wire arrays. This proof is functional reconnect evidence only; it is explicitly not post-route signoff, not a TimingModel timing claim, and not a substitute for clustered-replication certificates or Vivado route/hold/pulse/equivalence gates.
- FF/LUT/short-cone scoring emits shared branch-level load-relief evidence through `LoadReliefProof`. Candidate summaries and selected/rejected plan rows include `path_impact_proof_kind`, `critical_sink_moved`, `critical_sink_retained`, `load_relief_original_fanout`, retained critical-branch and moved-branch fanout, `load_relief_fanout_drop`, original/retained route-span proxies, `load_relief_route_span_reduction`, `load_relief_moved_branch_outlier_score`, threshold values, `load_relief_boundary_proof_status`, soft flags, and `load_relief_rejection_reason`. Critical-sink movement remains direct path-impact proof; critical-sink-retained moves are admitted only by strict fanout/span/outlier/boundary evidence. This interface is planner eligibility evidence only and cannot promote a candidate or override TimingModel pruning, certificates, Vivado route/hold/pulse, equivalence, or final Fmax validation.
- BEL/site-wire/control-set placement legality proof canonicalizes FF logical control pins onto the target slice FF BEL's physical pin names before checking availability: `C/CLK -> CLK`, `CE -> CE`, and reset/set/clear/preset variants -> `SR`. This prevents legal FDRE/FDSE/FDCE/FDPE targets from being rejected because the source cell lacks an explicit physical reset/set pin mapping. FF/LUT placement indexes keep compact rank-only placement evidence for all indexed targets and refresh full BEL-local evidence only for returned target alternatives, so occupied-site medium mode can preserve selected-target proof without retaining full evidence maps for every indexed BEL. Placement evidence now disambiguates score units: target maps use `placement_quality_score_scope=bel_local_target` plus `target_placement_quality_score`, while candidate components use `placement_quality_score_scope=geometry_bel_blended_candidate`, `combined_placement_quality_score`, and `placement_quality_score_units=normalized_0_to_1`.
- Placement search emits structured proof buckets for FF/LUT/short-cone targets without relaxing legality. `PlacementTargetEvidence` carries target site/BEL/site type, occupied-site/BEL-free status, BEL type compatibility, required/conflicting site wires, FF control-set and clock-region compatibility, boundary route cost, RapidWright legality status, placement quality score, and a machine-readable `placement_bucket`. Legal buckets are `empty_site_legal` and `occupied_site_legal_bel_available`; hard rejection buckets include `occupied_bel`, `incompatible_bel_type`, `site_wire_unavailable`, `ff_control_set_mismatch`, `clock_region_mismatch`, `boundary_route_cost_too_high`, `target_outside_search_radius`, `rapidwright_legality_failure`, and `unknown_or_unclassified_failure`. Plan/tactic summaries expose streaming `placement_bucket_summary` counts plus capped `placement_failure_bucket_samples`; these diagnostics do not make illegal targets legal and do not replace apply/certificate/Vivado signoff.
- Placement bucket accounting is split into lightweight rejected-target counting and full selected/legal-target evidence. `PlacementSearch` probes basic BEL/site-wire/control-set legality before materializing full `PlacementTargetEvidence`; rejected targets update aggregate counts and capped samples through `PlacementBucketCollector.recordLightweight(...)`, while legal targets and selected/returned alternatives still refresh full BEL-local evidence for ranking, candidate summaries, apply proof, and certificate evidence. The emitted `placement_bucket_collection_mode=lightweight_rejected_bucket_counts_full_legal_evidence_capped_samples` distinguishes this runtime-only accounting path from signoff or legality relaxation.
- Placement target indexes are now cached lazily inside one immutable clustered-replication planning pass. The cache is owned by `PlacementSearch`, started/ended by `ClusteredReplicationService`, and is discarded before apply or checkpoint reload. Cache keys include design identity, tactic, `only_use_empty_sites`, source primitive/BEL/site family, source pin-mapping digest, connected boundary/control-net digest, and compatible placement digest. Cache hits reuse only structurally equivalent FF/LUT indexes; target lookup still excludes the current source site and refreshes full BEL-local evidence for returned targets. Plan/tactic summaries emit `placement_index_cache_summary`, `placement_index_cache_policy=planning_pass_lazy_per_design_signature_v1`, hit/miss/key/saved-build counts, per-tactic hit/miss maps, and actual index build calls/ms. This is runtime evidence only: it does not change legality, ranking rules, Vivado attempts, certificates, or signoff gates.
- Short-cone cone-cell placement uses the same LUT placement index machinery through a region-scoped lookup when sink evidence provides a dominant clock region. Region scoping is part of the runtime contract: it avoids materializing unrelated clock-region targets while preserving root-cell anchoring, upstream anchoring, multi-cell uniqueness, BEL/site-wire/control proof, and target ordering. Returned indexed targets still refresh full BEL-local evidence before scoring/apply. If no target region is available, the old centroid search remains the fallback. `short_cone_search_summary` emits `short_cone_indexed_placement_summary`, `short_cone_indexed_placement_enabled`, cone-cell index hit/miss counts, cone-cell placement search ms, rejected target count, and `short_cone_cone_cell_fallback_search_used`; these fields are diagnostics only.
- FF-driver multi-replica scoring records `critical_sink_moved_to_replica`, `critical_sink_replica_index`, `marginal_route_reduction_per_replica`, `moved_sink_fraction`, `average_boundary_route_cost_per_replica`, `raw_total_boundary_route_cost`, and `boundary_dominance_over_q_savings`. Large-fanout controlled FF candidates are rejected before apply when they do not move the critical sink, when the critical replica is not closer, when clone-count overhead dominates marginal Q benefit, or when boundary cost dominates Q-side savings; the corresponding rejection reasons are `critical_sink_not_moved_for_large_fanout`, `critical_sink_replica_not_closer`, `clone_count_overhead_too_high`, and `large_fanout_boundary_cost_dominates_q_savings`.
- `clustered_replication_apply` takes `candidate_dcp_path`, `action_id`, normalized `action_params`, `source_checkpoint_identity`, `plan_digest`, `replication_plan`, and certificate identity fields (`candidate_id`, `iteration`, optional `preset_ref`). It revalidates source identity before mutation, recomputes `replication-plan-sha256:<sha256>` from the supplied semantic plan payload excluding `plan_digest`/`scope_digest`, rejects digest mismatches with `replication_plan_digest_mismatch`, rejects embedded plan/source/action/params/cap mismatches with `replication_plan_contract_mismatch`, proves the requested driver pin drives the selected source net, derives the full pre-mutation source-net logical sink set from `sourceNet.getSinkPins()` before mutation, rejects plan partitions that do not match that full set, rejects unsupported FF/LUT/equivalent-driver/short-cone primitives, clock/static/fixed-route sources, and broad/control-like sources derived from actual net name plus recovered sink-pin evidence, applies the selected seam-5 primitive, writes the explicit candidate DCP, and returns a certificate-shaped payload plus changed-object and net-scoped repair metadata. FF-driver fanout now prefers `controlled_ff_clone_v1` when strict legality evidence is available: supported `FDRE`/`FDSE`/`FDCE`/`FDPE` source, exact planned site/BEL, free FF BEL, compatible clock region, supported primitive placement, provable D/C/CE/reset-or-set boundary nets, static reset equivalence where applicable, exact Q sink partition, and bounded changed-net/site evidence. The controlled path creates and places the replica FF at the planned BEL, preserves INIT, connects D/C/CE/SR boundary pins, creates a sibling replica Q net, moves exactly the selected logical sink pins with ECOTools, and runs RapidWright partial repair over only induced unrouted pins before Vivado targeted repair/signoff. It still fails closed before mutation when target BEL/control set/sink ownership cannot be proven or when D is unknown, control-like, hard/site-local-only, carry/arithmetic, or otherwise uncloneable. A same-site `local_lut_source` D boundary may instead be admitted as scratch-only `site_local_d_try_then_prove`; that candidate is accepted only if post-apply topology proves exact boundary wiring and exact sink partition. `FanOutOptimization.cutFanOutOfRoutedNet(...)` remains the conservative fallback/baseline when controlled preconditions fail in a way that is still safe to delegate to the RapidWright helper; fallback evidence is explicitly tagged as `fanout_optimization_cut_fanout_v1`. LUT/equivalent/short-cone ECOTools paths first prove a read-only unfolded/uniqueified EDIF precondition or fail with `ecotools_topology_precondition_failed`. LUT clone creates a placed LUT replica, preserves INIT/properties/actual physical-to-logical pin mapping/boundary inputs, reports the replica cell in `replica_map` and changed cells, reports the replica output net in `replica_map` and changed/repair nets, and moves selected sinks with ECOTools. Equivalent-driver apply rejects same-net, static/static-like, clock/clock-like, control-like, and fixed-route alternative nets before structural proof or reconnect, then structurally proves exact LUT type, INIT, the complete connected input-pin net map with no extra alternative inputs, and no state divergence before moving selected sinks to the alternative net. Short-cone apply recomputes the bounded cone from the design before mutation, rejects plan/discovery mismatches, clones every cone LUT for every selected `replica_i` cone copy, preserves INIT and physical-to-logical pin mapping per cell, creates unique replica internal nets for internal cone edges, defensively rejects static, clock, fixed-route, or control-like boundary nets before `ECOTools.connectNet(...)`, records touched boundary/internal/root nets in changed objects and Vivado repair scope, creates one root output net per cone copy, and moves the exact planned sink group to each root output net through the atomic sink mover. Post-apply evidence proves per-copy clone maps, internal-net maps, root-output driver/net maps, actual placements, boundary preservation, and original-plus-copy sink partition before candidate acceptance. If mutation starts and later validation/write fails, the worker attempts to reload the source checkpoint and reports recovery failure distinctly if reload fails or reload identity does not match; incomplete pre/post-mutation evidence fails before candidate acceptance with `replication_certificate_evidence_incomplete`.
- Python `RWWorkerClient.plan_clustered_replication(...)` and `apply_clustered_replication(...)` validate `status`, stable rejection reasons, plan payload fields, recomputed plan digest, embedded plan source/action/params/cap agreement with the request, candidate path/identity on success, schema-valid replication certificate shape, and the common apply response fields (`replication_plan`, `replication_certificate`, `repair_scope`, and `changed_objects`). Extra apply evidence fields such as `rapidwright_route_repair`, `ff_clone_method_evidence`, `placement_intent_evidence`, and `proof_stage_evidence` are accepted as diagnostics but are not certificate substitutes.
- If an already-started RapidWright worker process exits before a later request, `RWWorkerClient` restarts it on the next request. This preserves lifecycle cleanup/reload behavior after fail-closed worker crashes without masking callers that never started the worker.

P3 QA hardening:
- `features/snapshot.py` is the final Python assembly boundary for Phase 3. It combines authoritative Vivado contest metrics, fast-gate hold margin, validated RW worker support data, and deterministic pathology classification.
- `critical_path_source` is an enum-like P3 contract value and must be exactly `vivado_contest_paths`; `RWWorkerClient` and `features/snapshot.py` reject missing, empty, or alternate values before a final snapshot is assembled.
- The assembled `FeatureSnapshot` is validated against `schemas/feature_snapshot.schema.json`.
- `controller.run_baseline_harness(...)` now constructs and returns the classified `FeatureSnapshot` after the official checkpoint is loaded in both Vivado and the RW worker.
- Prompt-approved P3 scope exception: `src/fpl26_agent/features/snapshot.py` and the minimal `controller.py` baseline snapshot wiring remain admitted P3 runtime files. They are a feature-extraction boundary only and do not introduce policy admission/ranking, recipe execution, promotion gates, history, benchmark overrides, or LLM behavior.

---

## 7. Policy schema contract
### Local action registry seam
- Owner: `src/fpl26_agent/actions/`.
- Prompt 04 introduces a final-shaped local action metadata registry before LLM integration. It is not the executor and does not change controller dispatch.
- `ActionSpec` exposes `action_id`, `name`, `description`, JSON-schema-like `params_schema`, `ActionToolContract`, `equivalence_mode`, optional `estimated_runtime_sec`, tags, and optional `legacy_catalog_id`.
- `ActionToolContract` is phase-free and records only whether Vivado/RapidWright are required or mutated plus the candidate source (`vivado`, `rapidwright`, `none`, or `unknown`).
- First-class physopt specs cover `physopt.runtime` and `physopt.explore` with Vivado-only mutation, `RECIPE_CERTIFICATE` equivalence, preset-derived runtime estimates, and permissive smoke params (`{}`) while rejecting unknown keys or the wrong `physopt_mode`.
- `build_default_action_registry(...)` includes metadata-only wrappers for existing non-noop legacy catalog entries so benchmark manifests can be validated against a final-shaped action surface while execution still flows through the current controller.
- Prompt 09 extends the registry to carry executable action objects. `ActionRegistry.get_spec(...)` returns metadata; `get_action(...)` returns an executable `Action` only for supported runtime-loop actions and raises for metadata-only actions. `PreparedAction` carries normalized params, a stable attempt key, rationale, and metadata. `ActionExecutionRequest` carries the `RunContext`, current measurement, active sessions, candidate path, critical paths, policy thresholds, and source checkpoint identity. `ActionExecutionResult` returns generic mutation status, candidate path/source, recipe provenance/evidence, action params, and failure reason.
- `actions.physopt.PhysOptAction` is the first executable action object. It validates planner params against the physopt `ActionSpec`, merges `{}` smoke params with the legacy catalog preset defaults, computes a stable attempt key from the effective params, declares a Vivado-current candidate contract, delegates tool mutation to `PhysoptPortfolioRecipe`, and returns `ActionExecutionResult` without duplicating Tcl or recipe internals.
- `tools/benchmark/run_recipe_portfolio_benchmark.py` validates manifest `action_id` and scripted action params through the registry before starting Vivado or RapidWright and emits compact selected action-spec summaries in `planner_trace.jsonl`.

### Files
- `schemas/policy_request.schema.json`
- `schemas/policy_response.schema.json`

### Admission timing
- request/response schemas are created in P9
- online LLM use is forbidden before P9

### Stable policy request fields
- schema version
- benchmark ID
- time remaining
- LLM budget remaining
- feature snapshot
- allowed actions
- recent history
- best delta Fmax

### Stable policy response fields
- selected action ID
- selected params
- confidence
- rationale tags
- batch-with actions
- stop-after-if-no-gain threshold
- forbid-following-actions

### Stable LLM constraints
- only bounded action selection and escalation arbitration
- no raw timing-report parsing by the model
- no unrestricted Tcl or free-form transform generation
- invalid model output must not affect optimizer state

---

## 8. Equivalence contract
### Owners
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/validation/edif_semantics.py`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `schemas/equivalence_result.schema.json`
- `schemas/candidate_result.schema.json`
- recipe-local certificate producers for physical-only and topology-changing actions

### Stable equivalence modes
- `EXACT_LOGICAL_HASH` for exact logical-netlist comparison when a recipe has no stronger local certificate or when an audit/fallback path requests it.
- `RECIPE_CERTIFICATE` for recipe-local proofs. Current P5 uses this for physical-only physopt/reroute certificates. P6 seam 1 adds a distinct clustered-replication certificate shape for topology-changing replication actions.

### Concrete CandidateResult equivalence fields
- `equivalence_required`
- `equivalence_mode`
- `equivalence_ok`
- `equivalence_outcome`
- `equivalence_artifact_path`
- rollback provenance/source field(s)

### P4 seam 1 concrete `EquivalenceResult`
- Owner: `src/fpl26_agent/types.py`
- Schema mirror: `schemas/equivalence_result.schema.json`
- Schema version: `1`
- Required serialized fields: `candidate_id`, `iteration`, `action_id`, `required`, `mode`, `ok`, `outcome`, `artifact_path`, `failure_reason_code`, `before_logical_fingerprint`, `after_logical_fingerprint`, `certificate_path`, and `certificate_validation_status`.
- Reason-code taxonomy is stable and schema-enforced: `not_required`, `logical_hash_match`, `logical_hash_mismatch`, `logical_fingerprint_failed`, `recipe_certificate_match`, `recipe_certificate_invalid`, `missing_certificate`, `malformed_certificate`, `unsupported_certificate_mode`, and `unsupported_equivalence_mode`.
- Exact-hash mode uses the before/after logical fingerprint fields. Certificate mode records certificate path and validation status; P5 physical-only certificate validation is implemented, while P6 topology-changing certificate semantics remain phase-owned.
- Schema hardening: `mode=EXACT_LOGICAL_HASH` with `ok=true` requires non-null `artifact_path`, `before_logical_fingerprint`, and `after_logical_fingerprint`.
- Schema consistency hardening: `ok=true/false` requires `outcome=PASS/FAIL` respectively; `required=false` requires `mode=NOT_RUN`, `ok=null`, `outcome=NOT_RUN`, and `failure_reason_code=not_required`. In P4, `mode=RECIPE_CERTIFICATE` remains fail-closed; in P5, supported physical-only certificates may pass.

### P4 seam 2 logical fingerprint method
- Owner: `src/fpl26_agent/validation/equivalence.py`
- Vivado wrapper: `VivadoSession.write_logical_edif(checkpoint_path, edif_path)`
- Current-design wrapper available for P5.5+: `VivadoSession.write_logical_edif_current(edif_path)`
- Current method ID: `vivado_write_edif_logical_semantic_v3`
- Exact-hash equivalence normally operates on explicit before/after DCP paths. Vivado closes any currently open design, opens the requested checkpoint, and exports the full logical netlist with `write_edif -force -security_mode all`.
- The Vivado wrapper is fail-closed: Tcl `close_design`, `open_checkpoint`, and `write_edif` are individually wrapped with `catch`; the wrapper emits a bounded `FPL26_LOGICAL_EDIF ... status=ok` record on success or `FPL26_LOGICAL_EDIF_ERROR ... step=<step>` on failure. Python raises `VivadoSessionError` if an error record appears or if the success record is absent.
- P5.5 seam 2 adds current-design after-fingerprint support for lifecycle-proven candidates. The before fingerprint is built or reused from the current loaded best before the first physical-only mutation of a generation; the after fingerprint can be exported through `write_logical_edif_current(...)` without reopening the saved candidate. The loaded-current exact-hash path requires an official/current-best fingerprint cache hit or equivalent precomputed before fingerprint before using current-design after export. If that cache is missing or stale, it fails closed with `LOGICAL_FINGERPRINT_FAILED` instead of running a path-based before export that could reopen official and destroy current-candidate proof. Path-based before/after export remains the fallback when lifecycle proof is absent.
- The Python equivalence engine hashes semantic EDIF canonicalization derived from the exported EDIF text, not the checkpoint file bytes. Canonicalization strips EDIF writer metadata and normalizes benign serialization differences such as scalar bus bits versus EDIF array/member forms and property ordering, while preserving logical values such as LUT/RAM INIT strings and interface port declarations/directions/properties.
- Before an exact-hash comparison attempts an export, the Python equivalence engine removes the expected raw `.logical.edn` and canonical `.logical.canonical.edn` files for the labels it is about to rebuild. `build_logical_fingerprint()` repeats the same per-label cleanup so direct calls remain fail-closed. If export fails, writes nothing, or cannot overwrite the path, the fingerprint builder raises `LogicalFingerprintError` rather than consuming stale evidence.
- Runtime-safety optimization: `OfficialLogicalFingerprintCache` may cache only the current official checkpoint's `LogicalFingerprint`. The cache key is the explicit `fingerprint_checkpoint(...)` identity `{path, byte_count, sha256}` and is used only to reject stale cache entries; the checkpoint SHA is never used as equivalence evidence. A cache hit is allowed only when the identity matches and both cached raw and canonical EDIF evidence files still exist and are non-empty. Path-based fallback exports scratch candidates from disk; lifecycle-proven P5.5 candidates export the after fingerprint from the current Vivado design only after that before-fingerprint cache hit has already been established.
- Promotion-gate cache lifecycle: rejected candidates keep the official logical cache after rollback succeeds because `official_output.dcp` did not change. After a successful promotion, the gate updates the official cache from the promoted candidate's exact-hash after-fingerprint evidence when that artifact and raw/canonical EDIF evidence are safely available; otherwise it invalidates the cache so the next candidate rebuilds the official fingerprint.
- Evidence written under the configured equivalence artifact directory includes raw `.logical.edn` exports, `.logical.canonical.edn` normalized token streams, before/after logical fingerprint IDs, method ID, verdict, and stable reason code.
- The hash identifier format is `logical-edif-sha256:<sha256>`.
- This method intentionally ignores placement, routing, PIPs, sites, timing reports, and checkpoint file identity because those are not present in the logical EDIF export. It includes the logical EDIF netlist content exported by Vivado, including logical cells/modules, ports, connectivity, and logical properties represented in EDIF.
- `tests.integration.test_vivado_real_smoke` includes an opt-in repeated-export stability smoke for this method. Set `FPL26_REAL_DCP` and optionally `FPL26_VIVADO_EXECUTABLE` to run it; CI without Vivado skips it cleanly.
- `RECIPE_CERTIFICATE` remains fail-closed for unsupported actions: missing certificates return `missing_certificate`, invalid JSON returns `malformed_certificate`, unsupported action IDs return `unsupported_certificate_mode`, and invalid P5 physical-only certificates return `recipe_certificate_invalid`.

### P6 seam 1 replication certificate contract
- Owner: `src/fpl26_agent/validation/recipe_certificates.py`.
- Schema mirror: `schemas/replication_certificate.schema.json`.
- Certificate kind: `clustered_replication_v1`.
- Supported action IDs: `replicate.clustered.small` and `replicate.clustered.medium`.
- Supported replication types: `ff_driver_fanout_replication_v1`, `lut_cell_replication_v1`, `equivalent_driver_rewire_v1`, and `short_cone_replication_v1`.
- The artifact records candidate/action identity, selected planner caps, selected actual replica/group/cone/change counts, source/candidate checkpoint identities, source object flags, original sinks, exact sink partition, replica map, preserved boundary pins, changed objects, bounded Vivado repair scope, worker method evidence, mandatory `worker_evidence.proof_stages`, variant-specific proof blocks, and a `replication-certificate-sha256:<sha256>` digest over the semantic proof payload.
- `RECIPE_CERTIFICATE` dispatch now preserves the P5 physical-only path and routes replication action IDs to the P6 validator. Valid P6 certificates return `recipe_certificate_match` with status `p6_clustered_replication_valid`; invalid proofs return `recipe_certificate_invalid` with status `p6_clustered_replication_invalid`; unsupported certificate kind or replication type returns `unsupported_certificate_mode`.
- The P6 validator checks source/candidate file identity against supplied before/after checkpoint paths, exact sink coverage with no duplicate sinks, source-object safety flags, selected values within certificate-recorded caps, changed logical/physical object set equality before changed-object counts/caps are trusted, replica/source relationships, bounded repair scope, worker method/version alignment, `worker_evidence.proof_stages`, and digest recomputation. The required proof stages are `pre_apply_admission`, `post_apply_topology`, and `physical_repair`; speculative pre-apply admission is allowed only as recorded evidence, while post-apply topology must be `proven`. FF-driver method evidence accepts either `controlled_ff_clone_v1` or the conservative `fanout_optimization_cut_fanout_v1` fallback. Variant proof checks include FF-driver boundary proof completeness for every replica FF (`D`, `C`, `CE`, and primitive-specific reset/set/clear/preset pins), LUT primitive/INIT/actual physical-to-logical source and replica pin mappings plus preserved boundary-input and placement evidence, equivalent-driver structural proof fields (`method`, `primitive_type`, `init`, `input_net_by_pin`, recomputed `structural-sha256`) plus preserved equivalent boundary pins and structural no-state-divergence evidence, and short-cone root/cell/depth consistency, unique topological order, complete LUT input coverage from logical pin mappings, boundary-input membership in those mappings, internal connectivity driven only by output logical pins proven by that cell's preserved source and replica logical-pin mapping values, `planned_replica_count`, planned placement rows for every cone cell in every cone copy, per-copy clone maps, per-copy internal-net maps, root output net/driver-pin maps for every cone copy, actual placement proof for every cloned cone cell, grouped sink proofs for `original` plus every copy root output, proof-local changed-object echo, topology score components, and TimingModel planner evidence marked `not_signoff_truth`. Internal replica nets must remain distinct from every root output net, source fanout net, original cone net, and boundary/preserved-boundary net; selected sink reassignment must use only the original root driver and every cloned root driver. The JSON Schema mirrors certificate shape; these same-set changed-object, output-pin mapping, non-identity pin-map, proof-stage, multi-copy placement, and replica-net alias/disjointness requirements are semantic validator checks.
- `CandidateStore.write_replication_certificate(...)` can write append-only schema-valid replication certificate artifacts under the run artifact directory. It does not make replication executable and does not replace promotion-gate validation.
- Exact logical hash is not the required proof for clustered replication; it remains available only as a separate audit/debug equivalence mode.

### P6 replication plan/apply DTO contract
- Plan success payloads must carry `replication_plan` with `plan_digest`, `scope_digest`, `source_checkpoint_identity`, `selected_object`, `replication_type`, `sink_clusters`, `selected_replica_count`, `selected_sink_group_count`, `placement_targets`, `partition_evidence`, and `reason_tags`. For `short_cone_replication_v1`, Python plan construction and worker-client response validation require `len(placement_targets) >= selected_replica_count * selected_object.cone_cell_count`; if `selected_object.cone_cells` is present, each listed cone cell must have one placement target per selected replica with matching `source_cell`.
- Short-cone plan `selected_object` remains backward-compatible for existing keys (`cone_root`, `cone_cell_count`, `cone_depth`, `cone_cells`, `cone_nets`, `cone_boundary_inputs`, `cone_boundary_input_nets`, and `cone_internal_connectivity`) and may now carry discovery evidence keys from the indexed model: `cone_root_output_pin`, `cone_root_output_net`, `cone_boundary_input_pin_net_map`, `cone_internal_net_graph`, `cone_topological_order`, `cone_cell_summaries`, `cone_discovery_status`, and `cone_discovery_rejection_evidence`. These keys are planner evidence for admission/debugging; the strict replication certificate remains the production proof after mutation.
- P6 clustered-replication planning uses structural rank evidence for FF-driver, LUT, short-cone, and equivalent-driver candidates. Plan artifacts expose `structural_rank_policy`, `structural_ranked_candidates`, `structural_leader_candidate_id`, `final_consideration_set`, and selected-candidate structural impact fields such as critical-impact class, source fanout/span relief, destination fanout/span burden for equivalent-driver, placement/boundary classes, and edit size. `planner_score`, `candidate_rank`, and tactic summaries may remain as diagnostics for search/debug context, but removed TimingModel rank fields such as `ff_local_effective_rank_score`, `rw_timing_candidate_ordering_score`, and `cross_tactic_effective_rank_score` are not part of clustered selection.
- P6 equivalent-driver planning ranks candidates as a structural two-net repartition and may expose diagnostic `equivalent_driver_pre_sandbox_evidence` for selected/affected-net facts, sink partition proof status, selected-net route status, and destination-burden evidence. There is no ED-only post-rewire sandbox selector and no public `equivalent_driver_post_rewire_sandbox_enabled` action parameter. When `clustered_sandbox_enabled` is true, the generic `com.fpl26.rw.sandbox` final chooser compares original no-op plus the unified final consideration set for all tactics using isolated RapidWright design copies and paired `sandbox_score_ps` full-path affected-probe scores; Vivado route/hold/pulse/timing and the P6 certificate remain the promotion truth.
- Apply success payloads must carry the requested `candidate_dcp_path`, source and candidate checkpoint identities, the `replication_plan`, a schema-valid `replication_certificate`, bounded `repair_scope`, and `changed_objects`. FF-driver apply responses now also carry diagnostic `proof_stage_evidence` mirroring certificate `worker_evidence.proof_stages`: pre-apply admission, post-apply topology proof, and physical repair proof. Seam 6 admits this shape through the general lifecycle controller for FF fanout, LUT clone, equivalent-driver rewire, and bounded short-cone clone after preplanning supplies the no-repeat scope digest.
- FF-driver plan/apply payloads may include diagnostic-only `ff_search_summary`, `ff_clone_method_evidence`, `placement_intent_evidence`, and `proof_stage_evidence`. `ff_search_summary` records bounded controlled-clone topology counts and candidate-level rejection samples before mutation, including separate counts for fully proven `controlled_lone_ff_clone_allowed`, `controlled_multi_ff_clone_allowed`, and scratch-only `site_local_d_try_then_prove` admissions, source-class rejection counts, grouped site-pin sink proof counts, and large-fanout bounded-cluster outcomes. Controlled FF-clone planning samples may include `planner_score_components.ff_source_classification`, `grouped_sink_proofs`, and `boundary_pin_evidence`, with per-pin D/C/CE/SR logical/physical net names, source/sink/PIP evidence, site-wire evidence, route classification, repair-scope safety, and target site/BEL. Sink-recovery failures may include `sink_recovery_ambiguity`, with the ambiguous physical site pin, candidate logical pins, checked evidence sources, and per-candidate BEL/site-wire/EDIF evidence. These diagnostics do not weaken the certificate contract: exact sink ownership and exact boundary nets remain mandatory. For controlled FF clone, planned and actual replica site/BEL are expected to match exactly for every replica, and the certificate carries the exact multi-driver sink partition and preserved boundary pins. A same-site `local_lut_source` D boundary may be admitted only as `site_local_d_try_then_prove`; promotion still requires post-apply topology proof, bounded physical repair proof, Vivado fast gate, and certificate equivalence. Clean no-gain FF-driver candidates may use certificate proof-stage evidence to replace `no_contest_fmax_gain` with a physical diagnosis such as `wrong_source_class_after_apply`, `boundary_cost_dominates_q_savings`, `source_side_topology_not_lone_ff_friendly`, `selected_sinks_not_timing_relevant_after_repair`, or `clean_topology_no_fmax_gain`; this remains a rejection and does not bypass fast gate or equivalence. For fallback `FanOutOptimization`, `placement_intent_evidence` compares planned targets with the helper's actual replica placement; this is not certificate proof and Vivado repair/fast-gate/certificate validation remain authoritative.
- `replication-plan-sha256:<sha256>` is recomputed by both Python and Java from the semantic plan payload with `plan_digest` and `scope_digest` excluded, using sorted-key compact JSON semantics. `replication-scope-sha256:<sha256>` identifies the no-repeat planning scope. Neither digest is a replacement for the P6 replication certificate or Vivado signoff.

### P1 seam 4 concrete placeholder API
- `validation/equivalence.py` preserves placeholder result constructors `not_run()`, `physical_only_required()`, and `certificate_required()` for action declaration plumbing.
- `NOT_RUN` is valid only when no equivalence check is required, such as the baseline candidate.
- `PHYSICAL_ONLY_REQUIRED` is the older placeholder for physical-only exact-hash actions. Current P5 physical-only recipes use `P5_PHYSICAL_ONLY_EQUIVALENCE = RECIPE_CERTIFICATE`.
- `CERTIFICATE_REQUIRED` marks actions that must provide a recipe certificate before promotion.
- P4 seam 2 implements `EXACT_LOGICAL_HASH`; P5 implements physical-only recipe-certificate validation; P6 owns topology-changing certificate semantics and seam 6 wires those certificates into controller promotion gating.

### Stable promotion rule
Legality, hold, pulse width, contest-clock gain, and equivalence are all mandatory. Improvement without equivalence is still failure.

### P4 seam 3 fast gate and promotion metrics
- `validation/fast_gate.py` calls the existing Vivado fast-gate surface and assigns stable P4 rejection reasons: `route_not_clean`, `hold_failed`, `pulse_width_failed`, and `fast_gate_tool_error`.
- Tool/infrastructure errors fail closed by producing non-passing fast-gate evidence with reason `fast_gate_tool_error`; fast gate never promotes.
- `metrics/promotion_metrics.py` compares only authoritative `ContestClockMetrics` for the same contest clock. It records `delta_fmax_mhz = after.fmax_mhz - before.fmax_mhz` and `delta_wns_ns = after.wns_ns - before.wns_ns`.
- Contest-clock Fmax gain is the promotion metric. No gain uses stable reason `no_contest_fmax_gain`.

### P4 seam 3 promotion gate
- `validation/promotion_gate.py` accepts an explicit `PromotionGateRequest` with candidate identity, action identity/params, equivalence mode, contest clock, current best checkpoint/metrics, scratch checkpoint, equivalence artifact directory, and optional `fast_gate_evidence`.
- The path-based gate first opens the scratch checkpoint in Vivado. In P4, optional `fast_gate_evidence` is reject-only because `FastGateResult` has no checkpoint identity or freshness proof: failing supplied evidence maps through the same stable fast-gate reason logic and rejects before timing/equivalence, while clean supplied evidence is advisory at most and still falls through to `VivadoSession.run_fast_gate()` on the currently opened scratch checkpoint. Promotion still requires current-scratch Vivado fast-gate pass, contest-clock query, gain, equivalence, `CheckpointManager.promote(...)`, and synchronized reload. `scratch_open_failed` is a stable fail-closed rejection reason for scratch-open failures and ignores any provided fast-gate evidence.
- P5.5 seam 2 allows callers to pass `CheckpointLifecycle` proof that Vivado is already on the saved candidate. In that loaded-candidate path the gate skips the scratch open, runs fast gate/timing on the current design, evaluates exact-hash after EDIF through current-design export only when the current-best logical fingerprint was prebuilt or cached, rejects via lifecycle dirty/stale restore, and promotes through `CheckpointLifecycle.promote_saved_candidate(...)`.
- After fast-gate pass/evidence pass, the gate queries candidate contest-clock metrics, rejects no-gain candidates before equivalence, evaluates the declared equivalence mode, and requires a present equivalence artifact when equivalence is required.
- Every path-based rejection after scratch may have been opened or touched calls rollback/reload cleanup, records `rollback_source` as the official output path in the returned `CandidateResult`, and deletes the rejected scratch only when rollback reload succeeds. If a lifecycle object was supplied but proof was missing/stale, the successful path-based rollback is recorded back into lifecycle as a clean-best official reload; rollback or reconciliation failure marks lifecycle unknown and raises. Lifecycle-proven rejections call `mark_candidate_rejected(...)` and `restore_after_rejection(...)` instead. If cleanup fails, `run_promotion_gate(...)` raises `RejectionCleanupError` after best-effort scratch deletion and does not return or persist a normal rejected candidate that claims rollback success. Persistence errors are deferred until after cleanup on rejected candidates.
- Success paths call either `CheckpointManager.promote(...)` for path-based candidates or `CheckpointLifecycle.promote_saved_candidate(...)` for loaded candidates; when a lifecycle object was present but proof was missing/stale, successful path-based promotion is reconciled back into lifecycle as a new clean-best generation. The promotion gate never copies directly to `official_output.dcp`.
- Candidate/equivalence persistence is required before a normal promoted result is returned. If artifact persistence fails after promotion has already completed, `run_promotion_gate(...)` raises `PromotionPersistenceError` with the promoted official output and lifecycle/tool state left on the promoted design; it does not attempt a risky rollback or return a rejected candidate record.
- Optional `CandidateStore` and `RegressionLog` handles persist candidate, equivalence, and rejection evidence but do not decide outcomes.
- No `tcl/promotion_gate.tcl` was needed in seam 3; Python composes the existing bounded Vivado session methods.

### P4 seam 5 controller placeholder loop
- `controller.run_phase4_control_loop(...)` initializes `official_output.dcp`, loads both warm engines through `CheckpointManager.reload_engines(...)`, builds the P3 `FeatureSnapshot`, admits/ranks deterministic actions, and executes only `p4.validation_noop`.
- The P4 loop creates each scratch checkpoint through `CheckpointManager.create_scratch(...)` before calling `run_promotion_gate(...)`. It does not mutate scratch directly because the placeholder action is validation-only.
- The P4 loop owns one `OfficialLogicalFingerprintCache` for the current official checkpoint and passes it through each promotion-gate call. This is only an EDIF export runtime optimization; the controller still rejects no-gain candidates before equivalence and never treats checkpoint identity as proof.
- Non-noop executable selections are fail-closed with `unsupported_executable_action` before scratch creation. This guards against accidental execution of P5+ recipes in P4 even if a catalog entry is misconfigured.
- Candidate records and regression records are persisted through `CandidateStore` and `RegressionLog` under `artifacts/runs/<benchmark_id>/<run_id>/`; equivalence evidence is written under `artifacts/equivalence/<benchmark_id>/<run_id>/` when promotion-gate equivalence runs.
- Rejected placeholder actions are added to the compact failed-action input for the next admission pass, allowing a second P4 iteration to stop with `no_executable_action` without introducing P8 stop-rule behavior.
- `runtime.measurement.measure_current_best(...)` is the phase-free current-best measurement boundary introduced by restructuring Prompt 05. It requires already-loaded Vivado and RapidWright sessions plus a checkpoint identity, queries contest-clock metrics and critical paths, runs the fast gate, asks the RW worker for feature support data using the Vivado path context, builds the Python `FeatureSnapshot`, and returns a `CurrentMeasurement` carrying the checkpoint identity, metrics, critical paths, fast-gate result, worker features, and snapshot. It imports sessions/metrics/features/config types only and does not depend on controller, policy admission/ranking, planners, actions, recipes, or benchmark tooling.
- `runtime.context` is the final-shaped explicit runtime-state boundary introduced by restructuring Prompt 06. `RunIdentity`, `RunPaths`, `RunBudget`, and `RunContext` collect run identity, contest clock, config thresholds, optional resource plan, checkpoint manager, paths, optional live sessions, optional action registry, optional planner, and iteration/time budget without forcing the old controller to consume the object yet. JSON conversion omits live session objects and records only their presence.
- `runtime.results` is the final-shaped runtime-result boundary introduced by restructuring Prompt 06. `RuntimeRunResult`, `RuntimeIteration`, `RuntimeArtifactIndex`, `PromotionSummary`, `ToolCallSummary`, and `ActionAttemptRecord` wrap existing candidate records and benchmark artifacts without renaming/deleting `CandidateResult`. `runtime.compat.RunSummary` aliases `RuntimeRunResult`, so the benchmark still sees the same summary properties while future runtime-loop code can use phase-free result names.
- `runtime.loop.run_optimizer_loop(...)` is the final-shaped loop skeleton introduced by restructuring Prompt 08 and cleaned in Prompt 09. It initializes the official checkpoint, loads Vivado/RapidWright through `ToolStateTracker`, measures the current best through `measure_current_best(...)`, builds `PlanningRequest` records for the configured planner, validates actions through `ActionRegistry`, gets executable actions with `get_action(...)`, calls `prepare()`/`execute()`, records `action_prepared` and `action_execution` traces, and passes mutated candidates through the existing promotion gate. It does not call `controller.run_control_loop(...)`. Unsupported metadata-only actions fail before tool mutation.
- `controller.run_baseline_harness(...)` remains available and returns the same baseline result shape; its private measurement helpers now delegate to `runtime.measurement.measure_current_best(...)` after checkpoint reload or lifecycle loading.
- `Phase4LoopResult` reports the baseline, last admissions/ranked actions, candidate results, run/equivalence artifact directories, stop reason, current best metrics, promoted count, any P5 recipe-provenance artifact paths, and any P6 replication-certificate artifact paths retained by the loop.

### P5.5 seam 2 controller physical-recipe loop
- `controller.run_control_loop(...)` now uses `CheckpointLifecycle.load_initial_working_best(...)` instead of the P4 baseline reload path. It loads Vivado and RW once from `working_best_0.dcp`, measures the already-loaded best, and keeps `official_output.dcp` as the durable disk best.
- Before a physical-only mutation, the P5.5 path builds or reuses the official logical fingerprint from the current loaded best through `write_logical_edif_current(...)` before `CheckpointLifecycle.mark_recipe_started(...)` and recipe mutation. Physopt is a Vivado-current mutation; selective reroute is a hybrid RW-damage plus Vivado-repair mutation.
- After a physopt rejection, the loop/gate reloads Vivado from the working best and does not reload RW when RW remained clean best for the same generation. After a hybrid reroute rejection, both engines are restored because both were marked dirty/stale. After promotion, the lifecycle copies the candidate to `official_output.dcp`, verifies identity, does not reload Vivado, reloads RW once from official, and rebuilds the next `FeatureSnapshot` from the already-current Vivado state plus the freshly reloaded RW state.
- P4 placeholder behavior remains isolated in `run_phase4_control_loop(...)`; that function still refuses non-noop executable actions.

---

## 9. Logging and artifact contract
### Stable logging obligations
Every candidate should log enough information to explain:
- what action was attempted
- what parameters/presets were used
- what checkpoint path was touched
- whether legality passed
- whether equivalence passed
- contest-clock metrics before/after
- why the candidate was rejected, promoted, or abandoned
- active threshold values that materially affected the decision
- effective runtime resource values that materially affect timing evidence, including requested/effective/actual Vivado thread budget

### Artifact areas
Phase 0 reserves these repo-local generated-evidence roots:
- `artifacts/env/` for environment and setup smoke outputs
- `artifacts/logs/` for general run logs
- `artifacts/runs/<benchmark_id>/<run_id>/` for P4 candidate JSON records and compact `regressions.jsonl`
- `artifacts/runs/<benchmark_id>/<run_id>/` for P5 `*.recipe_provenance.json` records joined by `candidate_id`
- `artifacts/runs/<benchmark_id>/<run_id>/` for P6 `*.replication_certificate.json` records joined by `candidate_id`
- `artifacts/equivalence/` for equivalence evidence
- `artifacts/equivalence/<benchmark_id>/<run_id>/` for P4 equivalence artifacts
- `artifacts/qualification/` for benchmark qualification outputs

Generated contents under these directories are ignored by git except `.gitkeep` placeholders.

Large mutable checkpoint outputs do not belong under `artifacts/`; they belong under the sibling benchmark `Output` and `Scratch` roots. The general `tools/benchmark/run_recipe_portfolio_benchmark.py` harness records final checkpoint identities before deleting DCP bundles by default. `--save-output-dcp` keeps per-scenario `official_output.dcp`; `--save-scratch-dcps` keeps scratch, lifecycle working-best, and preserved forensic candidate DCPs. Equivalent manifest booleans are `run.save_output_dcp` and `run.save_scratch_dcps`. Each benchmark invocation creates one timestamped directory under the configured output root; aggregate `control_loop_benchmark.json` / `control_loop_benchmark.md` and per-scenario artifact directories all live inside that run directory by default.

JSON artifact writes use a temp-file replace helper that retries transient Windows `PermissionError` during the final replace. This retry does not change artifact contents or promote/reject semantics; it prevents late log/timeline flush races from marking an already completed run failed.

### P1 seam 1 concrete logging surface
`src/fpl26_agent/utils/logging.py` configures root logging to stderr, with optional JSON-line formatting and optional file output for later seams. The CLI skeleton logs normalized startup inputs and exits without writing checkpoint outputs.

### P5 benchmark resource evidence
`tools/phase5/run_recipe_portfolio_benchmark.py` records `resources` in the `config.effective` timeline event and in the final scenario record. The resource record includes `logical_cores_source`, `visible_logical_cores`, `reserve_cores`, `usable_logical_cores`, `vivado_max_threads_requested`, `vivado_max_threads_effective`, and `vivado_max_threads_actual` when Vivado startup reached the thread-budget handshake. The Vivado startup timeline event also includes the parsed `thread_budget`.

### Important distinction
Logs and artifacts are evidence. They do not replace the authoritative checkpoint or the authoritative tool state.

---

## Interface update triggers
Update this file when:
- a dataclass, schema, DTO, or Tcl surface changes,
- a new config key becomes semantically important,
- an artifact path contract becomes stable,
- the filesystem/checkpoint contract changes,
- a boundary method is added, removed, or reinterpreted,
- a versioned contract is introduced or retired.
