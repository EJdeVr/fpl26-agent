Prompt 16

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Remove Legacy Feature Code

Implement Prompt 16 from `docs/feature_extraction_reimplementation/implementation_plan.md`: remove or replace the old flat feature extraction contract now that runtime measurement uses the new evidence-first feature extraction path from Prompts 0-15.

The implementation plan names this cleanup boundary explicitly:

- remove or replace old flat `FeatureSnapshot`
- remove or replace old `FeatureResponse`
- remove `features/pathology_classifier.py`
- remove old `schemas/feature_snapshot.schema.json`
- remove old Java `dto/FeatureResponse.java`
- remove old Java `FeatureService.getFeatureSnapshot`
- remove old flat fields such as `congestion_score`, `route_fragility_score`, and `pathology_guess`

This prompt depends on Prompts 0 through 15. If runtime measurement still depends on the old flat snapshot, stop and report the prerequisite gap instead of preserving legacy fallbacks. Do not implement Prompt 17's physopt `-path_groups` execution here.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks, source absence checks, and the feature extraction benchmark as proof.

## What This Prompt Is For

Before the reimplementation, the feature path collapsed selected critical paths into one flat feature vector:

- Python `FeatureResponse` carried RapidWright worker support data with flat aggregate fields.
- Java `FeatureResponse.java` mirrored that old worker response.
- `RwWorkerClient.get_feature_snapshot(...)` called the Java worker RPC method `get_feature_snapshot`.
- `FeatureService.getFeatureSnapshot(...)` computed resource counts, timing summaries, geometry summaries, and old route-pressure proxies.
- `features/snapshot.py` combined worker support data with Vivado contest metrics.
- `features/pathology_classifier.py` assigned deterministic `pathology_guess` and `pathology_confidence`.
- `schemas/feature_snapshot.schema.json` validated the old flat LLM-facing shape.

The new architecture must not keep that legacy contract alive as a fallback. After this prompt:

- There is no production code path that builds, validates, transports, or requests the old flat feature snapshot.
- No LLM-facing or runtime feature object exposes `congestion_score`, `route_fragility_score`, `pathology_guess`, `pathology_confidence`, or old `*_fraction_top20_mean` flat summary fields as a primary contract.
- Python code uses the evidence-first snapshot object established by Prompts 0-15.
- Java worker code no longer exposes the `get_feature_snapshot` RPC method or `FeatureResponse` DTO.
- The old schema file is removed or replaced by the new schema names from Prompt 0; do not leave `schemas/feature_snapshot.schema.json` as a stale contract.
- Any code that still needs feature evidence consumes `global_context` and `candidate_path_group_snapshot`, not the old flat vector.

This is a cleanup/removal seam. Do not add root-cause labels, heuristic action scores, or recommended actions while removing the old code.

## Relevant Architecture Context

Preserve these requirements from `context.md`:

- Vivado owns timing truth and Vivado path-group semantics.
- RapidWright provides physical/routing evidence only; it must not decide what is critical.
- The LLM receives evidence, not deterministic root-cause labels or heuristic scores.
- The old extractor's main flaw was collapsing selected critical paths into one flat feature vector.
- The current RapidWright `congestion_score` was only a route-pressure proxy, not Vivado congestion, so it must not survive as a generic congestion truth field.
- Candidate snapshots contain top-K deterministic candidate path groups in current criticality order.
- Candidate group IDs are stable across iterations and do not depend on criticality rank.
- The only special candidate marker is `current_most_critical_group_id`.
- Do not split the data model into `anchor_candidate_group` and `related_candidate_groups`.
- Cross-group context is computed only between `current_most_critical_group_id` and each other emitted group.
- Use `net_delay_percent`, not `route_delay_percent` or old `net_delay_fraction_top20_mean`.
- Keep Vivado congestion evidence separate from RapidWright route-pressure evidence.
- Use `derived_evidence_flags` only as transparent evidence hints.
- Do not emit root-cause labels, action scores, or recommended actions as primary fields.
- Do not send full netlists, full PIP dumps, all constraints, all paths, or all high-fanout nets.

The evidence-first runtime feature object must remain shaped around:

```json
{
  "global_context": {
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
  },
  "candidate_path_group_snapshot": {
    "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
    "iteration": 0,
    "target_clock": "clk_fpl26contest",
    "current_most_critical_group_id": "pg_...",
    "candidate_path_groups": [],
    "cross_group_context": {}
  }
}
```

Each candidate group remains a first-class object with these fields:

```json
{
  "candidate_group_id": "pg_...",
  "generated_vivado_path_group_name": "pg_...",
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

Do not weaken these new contracts while deleting the old code.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, schema discipline, and current runtime boundaries.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 16, plus Prompt 15 and Prompt 17 only to understand prerequisites and deferred work.
- `docs/feature_extraction_reimplementation/context.md`: authority split, new evidence object shapes, old flat-vector problem, do/do-not list, and previous-attempt stable-ID expectations.
- `src/fpl26_agent/runtime/measurement.py`: confirm Prompt 15 replaced the old extraction path.
- `src/fpl26_agent/types.py`: old `FeatureResponse`, old `FeatureSnapshot`, `Pathology`, and any remaining type annotations.
- `src/fpl26_agent/features/snapshot.py`: old builder/validator to remove or replace.
- `src/fpl26_agent/features/pathology_classifier.py`: old deterministic root-cause classifier to remove.
- `src/fpl26_agent/sessions/rw_worker_client.py`: `get_feature_snapshot(...)`, `validate_feature_response(...)`, schema validator helpers, and stale feature-snapshot request validation.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`: old `get_feature_snapshot` dispatch.
- `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`: old worker-side feature service.
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`: old DTO to remove.
- `schemas/feature_snapshot.schema.json`: old flat schema to remove.
- `tools/feature_extraction/feature_extraction_benchmark.py`: current benchmark proof path and generated artifact names.

Useful only if source absence checks reveal stale references:

- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/recipes/base.py`
- `src/fpl26_agent/recipes/detour_local_move.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/DetourMoveService.java`
- `tools/benchmark/tool_tracing.py`
- `tools/benchmark/runtime_bridge.py`
- `configs/default.yaml`
- `configs/public_benchmarks.yaml`

Keep changes narrowly scoped to removal/replacement of the old feature contract and directly necessary references. Do not walk old test suites or historical docs looking for cleanup targets.

## Documentation And API Checks

This prompt mostly removes local contracts, so external Vivado/RapidWright research is not normally required. Do not browse a large documentation set just to delete stale code.

If removal touches a current Vivado/RapidWright API call, worker checkpoint loading, or session protocol behavior, verify the exact behavior before implementation using local docs first:

- `docs/api_refs/vivado/session_and_checkpointing.md`
- `docs/api_refs/rapidwright/checkpoint_io.md`
- `docs/api_refs/rapidwright/design_netlist.md`

Use official Vivado/RapidWright documentation or upstream source references only when the local docs are insufficient. Do not rely on memory for external tool behavior.

## Implementation Guidance

### 1. Confirm the new path owns runtime features

Before deleting anything, confirm `src/fpl26_agent/runtime/measurement.py` no longer imports or calls:

- `features.snapshot.build_feature_snapshot`
- `RwWorkerClient.get_feature_snapshot`
- old `FeatureSnapshot` as the concrete flat type

If those references still exist, do not preserve them as fallback behavior. Either complete the missing Prompt 15 integration if it is clearly present but incomplete, or stop and report that Prompt 16 cannot safely run because the runtime still depends on legacy features.

### 2. Remove old Python feature contracts

In `src/fpl26_agent/types.py`, remove or replace:

- old `FeatureResponse`
- old flat `FeatureSnapshot`
- `Pathology` if it is no longer referenced after removing the classifier
- helper validation that exists only to validate the old flat feature snapshot

Keep unrelated types such as `CheckpointIdentity`, `FeatureRequest` if still used for other non-legacy protocol purposes, action IDs, candidate results, equivalence types, and runtime/result types.

Where type annotations currently require the old flat `FeatureSnapshot`, update them to the new evidence-first result type from Prompts 0-15 or to a narrow protocol/mapping that requires only the fields actually used:

- `benchmark_id`
- `to_dict()`
- `global_context`
- `candidate_path_group_snapshot`

Do not replace old types with a compatibility class that keeps old flat fields alive.

Delete `src/fpl26_agent/features/pathology_classifier.py`.

Delete or replace `src/fpl26_agent/features/snapshot.py`. If the module name is still imported from stable public code, replace it with a small compatibility error or redirect only if absolutely necessary, but do not expose `build_feature_snapshot(...)` or old schema validation as a working path.

### 3. Remove old schema and schema references

Delete `schemas/feature_snapshot.schema.json`.

Update code that reads this schema. Known legacy references include:

- `features/snapshot.py`
- `RwWorkerClient._feature_snapshot_schema_validator()`
- detour-move request validation if it still validates old flat snapshots

If current code still needs to validate the evidence-first object, point it at the new schema files from Prompt 0, such as:

- `schemas/global_context.schema.json`
- `schemas/candidate_path_group_snapshot.schema.json`
- `schemas/candidate_path_selector.schema.json`
- `schemas/previous_attempt_record.schema.json`

Do not create a new `feature_snapshot.schema.json` wrapper unless Prompts 0-15 already established a versioned evidence wrapper schema and runtime depends on that exact file. If a wrapper is required, give it an evidence-first name and shape; do not reuse the old flat schema name.

### 4. Remove old RapidWright feature RPC

In Python:

- Remove `RwWorkerClient.get_feature_snapshot(...)`.
- Remove `validate_feature_response(...)` and helpers that only validate old `FeatureResponse`.
- Remove stale imports of `FeatureExtractionConfig`, `ContestCriticalPath`, or jsonschema if they become unused after deletion.
- Keep `reload_from`, `command`, edit planning/apply methods, and other worker methods that are still used by current runtime or feature extraction.

In Java:

- Remove `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`.
- Remove `FeatureService.getFeatureSnapshot(...)`.
- Remove `get_feature_snapshot` dispatch from `RwWorkerServer`.
- Remove the `FeatureService` field and constructor wiring if no other current code uses it.
- Delete `FeatureService.java` entirely if its only public purpose is old flat feature extraction and Prompts 0-14 already moved reusable RapidWright enrichment into production feature modules/services.

Do not remove RapidWright worker services used by new enrichment, checkpoint reload, or current action execution. If a Java class contains both old flat feature extraction and new reusable object lookup/geometry support, extract or keep only the new support code under a non-legacy name.

### 5. Remove stale flat-field consumers

Run focused source searches and remove or replace production references to:

```text
FeatureSnapshot
FeatureResponse
get_feature_snapshot
build_feature_snapshot
validate_feature_response
feature_snapshot.schema.json
pathology_guess
pathology_confidence
congestion_score
route_fragility_score
net_delay_fraction_top20_mean
logic_delay_fraction_top20_mean
```

Treat results carefully:

- Current prompt docs, historical docs, and this prompt file may mention legacy names as instructions; those do not need code changes.
- New evidence diagnostics may mention legacy terms only as "not allowed" checks; keep that if intentional.
- Production Python and Java code should not require old fields.
- If an action/recipe still depends on old flat fields and cannot be made evidence-first in this prompt, disable or mark that path unsupported with an explicit reason rather than synthesizing old fields. Do not broaden this prompt into implementing new action behavior.

Likely direct cleanup areas are:

- `src/fpl26_agent/controller.py` old type annotations
- `src/fpl26_agent/recipes/base.py` old snapshot type annotations
- `src/fpl26_agent/sessions/rw_worker_client.py` old schema validators
- Java worker server/service/DTO files
- `tools/benchmark/tool_tracing.py` and `tools/benchmark/runtime_bridge.py` old feature tracing or fake result fields, if they still compile against removed APIs
- config fields that exist only for pathology classification, if no current code uses them after cleanup

Keep config fields that are still part of the new extraction path or current action policy. For example, a detour threshold may still be useful for route-branch evidence even though `route_fragility_score` is removed.

### 6. Preserve the evidence-first artifacts

The feature extraction benchmark must still emit the new artifact family:

- `schema_contracts.json`
- `vivado_critical_paths.json`
- `candidate_path_group_snapshot.json`
- `selector_validation.json`
- `vivado_path_group_validation.json`
- `global_context.json`
- `rapidwright_mapping_report.json`
- `rapidwright_enrichment.json`
- `final_feature_extraction.json`

`final_feature_extraction.json` must contain `global_context` and `candidate_path_group_snapshot`. It must not contain old flat fields as primary fields.

## Verification

Use source absence checks plus the feature extraction benchmark. Do not run the full recipe portfolio benchmark or full unit-test suite.

Run focused absence checks after implementation. Adjust the excluded paths to avoid historical docs and generated outputs, but do not exclude production source:

```powershell
rg -n "FeatureResponse|class FeatureSnapshot|build_feature_snapshot|validate_feature_response|get_feature_snapshot|feature_snapshot\.schema\.json|pathology_guess|pathology_confidence|congestion_score|route_fragility_score|net_delay_fraction_top20_mean|logic_delay_fraction_top20_mean" src java schemas tools\feature_extraction tools\benchmark configs
```

Expected result:

- No hits in production code for removed classes, functions, RPC methods, schema paths, or old flat fields.
- If a hit remains, it must be clearly documented as non-production text, an intentional negative assertion, or a deferred unsupported path with a reason.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If Java worker files changed, compile the Java worker with the repository's existing Gradle setup if available:

```powershell
gradle -p java\rw_worker compileJava
```

If `gradle` is unavailable, the feature extraction benchmark's `--compile-worker auto` path may be used as the Java compile proof, but the final response must state what was actually run.

Run a small feature extraction benchmark on one routed DCP. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if the first is unavailable or if a second small confirmation is useful:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\prompt16_legacy_cleanup_smoke --compile-worker auto
```

If Prompt 15 added a runtime-measurement smoke flag, run it here too:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\prompt16_runtime_smoke --compile-worker auto --exercise-runtime-measurement
```

Inspect artifacts and logs. Passing behavior requires:

- `final_feature_extraction.json` exists.
- It contains `global_context.schema_version == "llm_physopt_global_context_v2"`.
- It contains `candidate_path_group_snapshot.schema_version == "llm_physopt_candidate_path_group_snapshot_v2"`.
- Candidate groups still contain stable `pg_...` IDs and evidence-first fields.
- No emitted feature artifact contains old flat primary fields:
  - `congestion_score`
  - `route_fragility_score`
  - `pathology_guess`
  - `pathology_confidence`
  - `net_delay_fraction_top20_mean`
  - `logic_delay_fraction_top20_mean`
- Benchmark logs do not show a `get_feature_snapshot` worker RPC call.
- Runtime smoke, if run, shows `measurement.feature_snapshot.to_dict()` as evidence-first.

Regression examples:

- The benchmark or runtime silently falls back to the old flat snapshot.
- Java worker still advertises or handles `get_feature_snapshot`.
- Python still validates `schemas/feature_snapshot.schema.json`.
- A legacy flat field is preserved to keep an old action from failing.
- `congestion_score` is renamed but still used as a generic congestion truth field.
- New candidate group evidence or schema files are deleted while removing old code.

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

Benchmark failures must be investigated. Do not ignore failures that affect evidence-first extraction, runtime measurement, worker protocol compatibility, or stale legacy-field absence.

## Completion Criteria

You may finish only after:

- The old flat Python `FeatureSnapshot`/`FeatureResponse` contract is removed or replaced by the evidence-first contract.
- The old pathology classifier is removed.
- The old flat schema is removed.
- The old Java `FeatureResponse` DTO and `get_feature_snapshot` RPC path are removed.
- No production source still depends on old flat fields such as `congestion_score`, `route_fragility_score`, or `pathology_guess`.
- Changes are limited to files required for this cleanup seam.
- Relevant context from `context.md` has been respected.
- Any external tool/API behavior touched by the cleanup has been verified against local docs or authoritative docs.
- Focused compile checks pass.
- Lightweight feature extraction benchmark checks pass.
- Benchmark outputs/logs/artifacts have been inspected for the invariants above.
- No known prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred to Prompt 17.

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
