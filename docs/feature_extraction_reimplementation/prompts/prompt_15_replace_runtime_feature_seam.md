Prompt 15

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Replace Runtime Feature Seam

Implement Prompt 15 from `docs/feature_extraction_reimplementation/implementation_plan.md`: update the runtime measurement path so the old feature extraction call becomes the production evidence-first flow:

```text
Vivado timing export -> candidate groups -> validation -> RapidWright enrichment -> global context + candidate path group snapshot
```

Keep the external name `feature_snapshot` where that avoids churn in runtime/planning serialization, but the object behind that name must now be the new evidence-first snapshot, not the old flat feature vector.

This prompt depends on Prompts 0 through 14. If the production contracts, feature extraction benchmark, Vivado critical-path export, candidate group builder, selector validation, group-path validation, global context, RapidWright mapping/enrichment, branch splitting, cross-group context, or derived evidence flags are missing, stop and report the prerequisite gap. Do not create a parallel extractor or benchmark-only workaround.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks and the feature extraction benchmark, extended with a runtime-measurement smoke mode if needed, as proof.

## What This Prompt Is For

The current runtime path in `src/fpl26_agent/runtime/measurement.py` still follows the legacy model:

- Vivado collects contest metrics and a bounded critical-path sample.
- The RapidWright worker is asked for an old `FeatureResponse` via `get_feature_snapshot`.
- `features/snapshot.py` builds an old flat `FeatureSnapshot`.
- Downstream runtime objects serialize `measurement.feature_snapshot.to_dict()`.

After this prompt:

- `measure_current_best(...)` uses the production feature extraction modules from Prompts 0-14.
- The runtime and the feature extraction benchmark share the same extraction implementation.
- `CurrentMeasurement.feature_snapshot.to_dict()` returns the evidence-first output with `global_context` and `candidate_path_group_snapshot`.
- Existing runtime code that only needs `feature_snapshot.to_dict()` and `feature_snapshot.benchmark_id` keeps working.
- The old flat fields are not the source of truth for runtime measurement.
- No fallback to old `rw_worker.get_feature_snapshot(...)` or `build_feature_snapshot(...)` remains in the new runtime measurement path.

This prompt is an integration seam, not a cleanup seam. Do not remove the old flat dataclasses, old schema, old Java DTO, old Java `FeatureService`, or old pathology classifier here. That belongs to Prompt 16. Do not update physopt action execution to consume selected candidate path groups here. That belongs to Prompt 17.

## Relevant Architecture Context

Preserve these constraints from `context.md`:

- One target device and one target clock domain are assumed.
- Vivado owns timing truth, timing constraints, setup/hold classification, path groups, local validation, and post-action timing checks.
- RapidWright provides fast physical/routing evidence from the routed DCP: placement geometry, route geometry, detour metrics, fanout/load spread, route-pressure proxy, cross-group physical overlap, hard-block endpoint context, and local site headroom.
- RapidWright must not decide what is timing critical.
- The LLM receives evidence, not deterministic root-cause labels, action scores, heuristic scores, or recommended actions.
- The snapshot contains top-K deterministic candidate path groups in current criticality order.
- Candidate group IDs are stable across iterations and do not depend on rank.
- The only special candidate group marker is `current_most_critical_group_id`.
- Do not split the model into `anchor_candidate_group` and `related_candidate_groups`.
- Cross-group context compares only `current_most_critical_group_id` to each other emitted candidate group. Do not produce all-vs-all context.
- Use `net_delay_percent`, not `route_delay_percent`.
- Keep Vivado congestion evidence separate from RapidWright route-pressure evidence.
- Use explicit `source`, `collected`, `computed`, `status`, or `reason` fields where optional evidence may be unavailable.
- Do not send full netlists, full PIP dumps, all constraints, all paths, or all high-fanout nets.

The runtime `feature_snapshot` must preserve the production evidence objects below. It may wrap them for compatibility, but must not collapse them into a legacy flat vector.

## Evidence Objects To Preserve

`global_context` is small, source-backed, and non-prescriptive. It is sent once at chat/session start or exposed as part of the evidence bundle:

```json
{
  "schema_version": "llm_physopt_global_context_v2",
  "analysis_scope": {},
  "baseline_timing": {},
  "critical_sample_distribution": {},
  "physical_pressure": {},
  "vivado_congestion_summary": {},
  "rapidwright_routing_pressure_summary": {},
  "global_fanout_context": {},
  "optimization_blockers": {},
  "previous_attempts": []
}
```

Preserve these `global_context` field meanings:

- `analysis_scope`: `implementation_state`, `target_clock`, `single_clock_domain_only`, `checkpoint_id`.
- `baseline_timing`: Vivado timing truth for setup and hold, including WNS/TNS/failing endpoints and `clock_period_ns`.
- `critical_sample_distribution`: bounded Vivado top setup path statistics, including slack percentiles, logic-level summary, `net_delay_percent`, `logic_delay_percent`, and clock-skew summary.
- `physical_pressure`: utilization and broad placement context for target-clock logic.
- `vivado_congestion_summary`: Vivado congestion report summary, with `source`, `collected`, and bounded areas when available.
- `rapidwright_routing_pressure_summary`: RapidWright route-pressure proxy summary, kept separate from Vivado congestion.
- `global_fanout_context`: bounded high-fanout summary, not all high-fanout nets.
- `optimization_blockers`: bounded DONT_TOUCH, MARK_DEBUG, LOCK_PINS, fixed placement, and pblock context.
- `previous_attempts`: stable candidate group ID history when available. Prompt 15 may pass through existing records, but must not implement the closed-loop history writer.

`candidate_path_group_snapshot` is per decision cycle:

```json
{
  "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
  "iteration": 7,
  "target_clock": "clk_fpl26contest",
  "current_most_critical_group_id": "pg_13af0e919c",
  "candidate_path_groups": [],
  "cross_group_context": {}
}
```

Every emitted candidate group remains first class and must keep this shape:

```json
{
  "candidate_group_id": "pg_13af0e919c",
  "generated_vivado_path_group_name": "pg_13af0e919c",
  "original_vivado_clock_group": "clk_fpl26contest",
  "current_rank": 1,
  "contains_current_absolute_worst_path": true,
  "selector": {},
  "timing": {},
  "geometry": {},
  "route_branches": [],
  "fanout": {},
  "congestion_and_pressure_overlap": {},
  "blockers": {},
  "derived_evidence_flags": {}
}
```

Preserve these candidate-group contracts:

- Stable IDs: `candidate_group_id = "pg_" + sha256(canonical_selector_json)[0:10]`; `generated_vivado_path_group_name` equals the candidate group ID.
- `selector`: includes `selector_schema_version: "candidate_path_selector_v1"`, `target_clock`, `group_kind`, `selector_policy`, `timing_startpoint_pin`, `first_data_source_pin`, `through_data_pins`, `timing_endpoint_pins`, generated group-path Tcl, and validation results. Keep `timing_startpoint_pin` distinct from `first_data_source_pin`.
- `timing`: Vivado source, `path_count`, `worst_slack_ns`, `median_slack_ns`, `tns_ns`, `requirement_ns`, `datapath_delay_ns`, `net_delay_ns`, `logic_delay_ns`, `net_delay_percent`, `logic_delay_percent`, `logic_levels`, `setup_clock_skew_ns`, and `hold_slack_ns_for_selector`.
- `net_delay_percent = net_delay_ns / datapath_delay_ns * 100`.
- `logic_delay_percent = logic_delay_ns / datapath_delay_ns * 100`.
- `geometry`: explicit coordinate populations such as launch pin, capture centroid, endpoint midpoint, interior logic centroid, route centroid, cell and route bboxes, placement balance, detour shape, clock-region span, CLB site headroom, hard-block endpoint mix, and hard-block route crossing evidence.
- `route_branches`: bounded RapidWright branch evidence with net, source pin, sink pin, fanout, path-count occurrence, routed length, direct Manhattan distance, detour ratio, route tile count, route PIP count, alternate-routing richness if implemented, and `clock_like`.
- `fanout`: bounded hot-net and sink-clustering evidence.
- `congestion_and_pressure_overlap`: separate `vivado` and `rapidwright_pressure` sections.
- `blockers`: DONT_TOUCH, MARK_DEBUG, LOCK_PINS, fixed placement, and pblock overlap evidence.
- `derived_evidence_flags`: transparent boolean hints only: `route_dominated_by_delay_split`, `detour_supported_by_branch_geometry`, `congestion_overlap_present`, `high_fanout_branch_present`, `logic_depth_extreme_relative_to_sample`, and `hold_margin_available_for_selector`.

`cross_group_context` must stay reference-to-other only:

```json
{
  "reference_group_id": "pg_13af0e919c",
  "definition": "Relationships are measured only between the current most critical group and each other emitted candidate group.",
  "relationships": [
    {
      "other_candidate_group_id": "pg_8ab22c1a93",
      "relationship_reasons": [],
      "timing_comparison": {},
      "shared_data_sources": [],
      "shared_nets": [],
      "route_overlap": {},
      "shared_physical_regions": {}
    }
  ]
}
```

Runtime serialization must preserve the evidence-first field names. Do not expose legacy flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, `pathology_confidence`, or old aggregate delay fractions as the new LLM-facing snapshot.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, persistent sessions, checkpoint ownership, and code hygiene rules.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 15, plus Prompt 16 and Prompt 17 only to understand what is deferred.
- `docs/feature_extraction_reimplementation/context.md`: authority split, top-level data model, candidate group contracts, previous-attempt expectations, and do/do-not list.
- `src/fpl26_agent/runtime/measurement.py`: current `CurrentMeasurement` and `measure_current_best(...)` behavior.
- `src/fpl26_agent/runtime/loop.py`: how `measurement.feature_snapshot.to_dict()` is used to build planner requests and final run results.
- `src/fpl26_agent/runtime/results.py`: `_measurement_summary(...)` and final result serialization.
- `src/fpl26_agent/planning/base.py`: `PlanningRequest.feature_snapshot` type and serialization.
- The production feature extraction modules created by Prompts 0-14 under `src/fpl26_agent/features/`: inspect the public orchestrator, contracts, result objects, and diagnostics only.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark entry point and artifact writing, so runtime and benchmark can exercise the same production implementation.

Useful only if you are blocked:

- `src/fpl26_agent/types.py`: old `FeatureSnapshot` shape and compatibility expectations. Do not remove old types in this prompt.
- `src/fpl26_agent/sessions/vivado_session.py` and `src/fpl26_agent/sessions/rw_worker_client.py`: existing session APIs if you need to wire the extractor to already-open sessions.
- `src/fpl26_agent/validation/checkpoint_manager.py`: checkpoint reload/identity handling if runtime measurement needs to prove Vivado and RapidWright are on the same DCP.

Keep changes narrowly scoped to this prompt and justify any additional file changes in the final response.

## API And Documentation Checks

Do not rely on memory for Vivado, RapidWright, checkpoint, Tcl, or serialization behavior. Verify exact APIs before using or changing them.

Use local docs first:

- `docs/api_refs/vivado/session_and_checkpointing.md`: persistent Tcl shell and checkpoint lifecycle.
- `docs/api_refs/vivado/timing_reports.md`: timing path/report behavior used by the production extractor.
- `docs/api_refs/vivado/method_cards/timing_path_export.md`: local notes for Vivado timing export.
- `docs/api_refs/rapidwright/checkpoint_io.md`: RapidWright checkpoint I/O and EDIF sidecar behavior.
- `docs/api_refs/rapidwright/design_netlist.md`: RapidWright design/netlist lookup conventions if runtime integration needs object identity checks.

Use authoritative online docs when useful, especially if you add or change calls across the Vivado/RapidWright boundary:

- AMD Vivado Tcl `report_timing`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing`
- AMD Vivado implementation docs for checkpoint/physopt context, if needed: `https://docs.amd.com/r/2023.2-English/ug904-vivado-implementation/phys_opt_design`
- RapidWright `Design` Javadoc for `Design.readCheckpoint(...)`: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html`
- RapidWright timing-model notes, if any code risks treating RapidWright timing as authoritative: `https://www.rapidwright.io/docs/ReportTimingExample.html`

The important facts for this prompt are: Vivado remains timing authority; RapidWright checkpoint loading can depend on EDIF sidecars; runtime must keep Vivado and RapidWright sessions synchronized to the same official checkpoint; and no RapidWright timing model should replace Vivado critical-path ordering.

## Implementation Guidance

### 1. Expose a production extraction entry point

If Prompts 0-14 already created a production orchestrator, use it. If extraction logic still lives only inside `tools/feature_extraction/feature_extraction_benchmark.py`, refactor the reusable part into a production module under `src/fpl26_agent/features/` and make both runtime and benchmark call it.

The public entry point should accept the already-open runtime sessions and current checkpoint identity rather than launching duplicate tool processes. A reasonable shape is:

```python
extract_feature_evidence(
    *,
    benchmark_id: str,
    iteration: int,
    target_clock: str,
    checkpoint_identity: CheckpointIdentity,
    vivado_session: VivadoSession,
    rw_worker: RwWorkerClient,
    feature_config: Mapping[str, Any] | None,
    previous_attempts: Sequence[Mapping[str, Any]] = (),
) -> EvidenceFeatureSnapshot
```

Use the actual class names and config objects already established by earlier prompts. Do not invent a second schema family. The result object must provide:

- `benchmark_id`
- `global_context`
- `candidate_path_group_snapshot`
- `to_dict()`

If a wrapper is needed for runtime compatibility, keep it minimal. It should serialize to the same shape as `final_feature_extraction.json` from the benchmark, or to the existing production final-extraction wrapper if Prompt 1 created one. Do not create a wrapper that hides `global_context` or `candidate_path_group_snapshot`.

### 2. Update `measure_current_best(...)`

In `src/fpl26_agent/runtime/measurement.py`:

- Keep existing metric collection, critical-path collection, and fast-gate behavior unless the production extractor already owns the same Vivado timing query and can share results safely.
- Replace the old feature path with the production evidence extractor.
- Do not call `rw_worker.get_feature_snapshot(...)` as the new primary path.
- Do not call `features.snapshot.build_feature_snapshot(...)` as the new primary path.
- Preserve `CurrentMeasurement.benchmark_id`.
- Preserve `CurrentMeasurement.feature_snapshot` as the external attribute name, but change its value to the evidence-first result object.
- If you add fields such as `global_context`, `candidate_path_group_snapshot`, or `feature_extraction_artifacts` to `CurrentMeasurement`, give them defaults or update all direct constructors.
- Keep `worker_features` only as a compatibility/diagnostic field if necessary; it must not be interpreted as the new feature source of truth.

The runtime should use the current official checkpoint that `CheckpointManager` has opened/reloaded for Vivado and RapidWright. Do not copy or mutate the immutable input DCP.

### 3. Keep runtime serialization compatible

Inspect `src/fpl26_agent/runtime/loop.py`, `src/fpl26_agent/runtime/results.py`, and `src/fpl26_agent/planning/base.py` for assumptions about the old feature object.

Required behavior:

- Planner requests still include a `feature_snapshot` mapping.
- The mapping now contains evidence-first fields:
  - `global_context`
  - `candidate_path_group_snapshot`
- Final runtime summaries still serialize without custom JSON errors.
- `benchmark_id` remains available either on `feature_snapshot.benchmark_id` or through `CurrentMeasurement.benchmark_id`.
- JSON serialization remains deterministic and finite. Preserve sorted/stable JSON behavior if earlier prompts established it.

If a legacy action recipe still expects the old flat `FeatureSnapshot`, do not silently feed it fake flat values. Either leave that old action path untouched and document that Prompt 17 will update physopt integration, or add a clearly isolated temporary adapter only where absolutely needed to avoid import/runtime crashes. The LLM-facing runtime `feature_snapshot` must remain evidence-first.

### 4. Preserve candidate-group and history semantics

Runtime integration must not change group construction semantics:

- Candidate groups remain emitted in current criticality order.
- Group IDs remain hash-based and rank-independent.
- `current_most_critical_group_id` names the group containing the absolute worst Vivado setup path.
- `previous_attempts` must use stable group IDs when present.
- Prompt 15 may pass existing previous-attempt records into extraction if they already exist in runtime context, but it must not implement action accept/reject history recording. That belongs to Prompt 17.

### 5. Error handling and diagnostics

Fail loudly for prompt-related contract errors:

- Missing production extractor from Prompts 0-14.
- Extractor returns old flat fields instead of evidence objects.
- Missing `global_context`.
- Missing `candidate_path_group_snapshot`.
- Missing or invalid `candidate_path_groups`.
- `current_most_critical_group_id` does not match an emitted group when candidates exist.
- Non-finite numeric values in serialized output.
- Vivado/RapidWright checkpoint identity mismatch.

For optional evidence unavailable from Vivado or RapidWright, preserve explicit status/reason fields produced by earlier prompts. Do not turn unavailable source data into fake zeros, fake empty success, or legacy scores.

## Benchmark And Verification

Use the feature extraction benchmark as the main proof. Do not run the full recipe portfolio benchmark or full unit-test suite.

First run a compile/import check over the touched code:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Then run a small feature extraction benchmark on one representative routed DCP. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` only if the first input is unavailable or if you need a second small confirmation.

Example command, adjusted only for the local benchmark root or DCP path:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\prompt15_runtime_smoke --compile-worker auto
```

Extend the feature extraction benchmark with a narrow runtime-measurement smoke mode if it does not already have one. For example:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\prompt15_runtime_smoke --compile-worker auto --exercise-runtime-measurement
```

Use the existing CLI style if earlier prompts chose a different flag name. The benchmark smoke must use real Vivado and RapidWright sessions through repository session methods, not mocks.

Inspect the produced artifacts. Passing behavior requires:

- `final_feature_extraction.json` exists and has `global_context` and `candidate_path_group_snapshot`.
- Runtime smoke output, such as `runtime_measurement_summary.json` or the benchmark's equivalent summary, shows `measurement.feature_snapshot.to_dict()` with the same evidence-first structure.
- `global_context.schema_version == "llm_physopt_global_context_v2"`.
- `candidate_path_group_snapshot.schema_version == "llm_physopt_candidate_path_group_snapshot_v2"`.
- Candidate groups are top-K in current criticality order and keep stable `pg_...` IDs.
- `current_most_critical_group_id` names an emitted group when any candidate group exists.
- `cross_group_context.reference_group_id` equals `current_most_critical_group_id`.
- `derived_evidence_flags` remains boolean and traceable to raw fields.
- No LLM-facing feature snapshot contains old flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, or `pathology_confidence`.
- Logs or diagnostics show the runtime path used the production extractor, not old `rw_worker.get_feature_snapshot(...)`.
- Existing runtime metrics, fast-gate status, checkpoint identity, and critical-path count still serialize in measurement summaries.

Regression examples:

- Runtime measurement still calls the old RapidWright `get_feature_snapshot` method as its feature source.
- The planner receives a flat legacy feature vector.
- The benchmark and runtime produce different schema shapes for the same checkpoint.
- The runtime launches duplicate Vivado/RapidWright sessions when compatible sessions were already provided.
- The implementation strips optional source/status fields from earlier prompt outputs.
- A failure is hidden by falling back to old flat features.

## Handling Failing Checks

Do not delete failing checks or benchmark validations merely to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed,
- the new intended behavior is documented,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect runtime measurement, checkpoint synchronization, evidence-object serialization, or schema compatibility.

## Completion Criteria

You may finish only after:

- Runtime measurement uses the production evidence-first feature extractor.
- Changes are limited to the necessary files for this prompt.
- `feature_snapshot` remains externally usable while containing the new evidence-first snapshot.
- Benchmark and runtime smoke outputs agree on the evidence object shape.
- All relevant context from `context.md` for this runtime seam is respected.
- Any Vivado/RapidWright/session behavior used by the implementation has been verified against local docs and authoritative external docs when needed.
- Focused compile checks pass.
- The lightweight feature extraction benchmark, including the runtime-measurement smoke mode if needed, passes on a small DCP.
- Outputs, logs, and artifacts have been inspected for the invariants above.
- No known prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what docs or sources were used, and what remains intentionally deferred to Prompt 16 and Prompt 17.

## Implementation guidance
Important implementation guidance:

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction_reimplementation/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction_reimplementation/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction_reimplementation/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction_reimplementation/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the feature extraction benchmark in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Do not treat “we collected the unresolved cases” as completion. Any unresolved cases must either be properly handled, explicitly justified as out of scope with evidence from the implementation plan, neighboring prompts, or documented deviations, or converted into actionable failures/tests so they cannot be silently ignored.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.
