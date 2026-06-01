Prompt 3

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox; otherwise they will not work.

## Objective

Delete the non-timing Vivado congestion and utilization reporting path from feature extraction.

After this prompt, feature extraction must not call Vivado for:

- `report_design_analysis -congestion`
- Vivado congestion summaries
- `report_utilization`
- Vivado-derived global utilization / physical-pressure evidence

RapidWright-backed route pressure / congestion-proxy evidence must remain. The intended model is:

- Vivado is used for timing truth and later exact emit-through resolution work.
- RapidWright owns static physical evidence, routed-resource pressure, and congestion proxy evidence.
- No legacy fallback, stale schema field, compatibility wrapper, or fake Vivado placeholder should remain for deleted congestion/utilization data.

Keep the implementation scoped to this prompt. Do not touch DCP loading, controller lifecycle, timing-truth export, emit-through validation, blocker deletion, or path-group clustering beyond what is required to remove Vivado congestion/utilization inputs cleanly.

## Context To Preserve

This work is part of the feature-extraction runtime optimization. The larger direction is to minimize Vivado usage while preserving correctness:

1. Vivado provides timing truth.
2. RapidWright derives static and physical facts from the DCP.
3. Python builds path groups from shared routed-resource overlap.
4. Final path-group creation remains action-time state mutation.

For this prompt, do not implement the broader timing-truth consolidation or emit-through candidate fallback flow. Only remove Vivado congestion/utilization reporting from the feature-extraction data path.

The current code has a Vivado congestion path that is not timing truth. It collects or represents `vivado_congestion_summary`, passes that summary into RapidWright enrichment payloads, and projects it into global context / views / fixtures. That should be removed.

The current code also has Vivado utilization collection in global context. This is also not timing truth. Remove the Vivado utilization collection instead of preserving it as a fallback. If some downstream field only exists to expose `report_utilization` output, delete that field and update schemas/tests accordingly. Do not replace it with fake zero utilization or a `not_run` placeholder.

Keep RapidWright route-pressure/congestion evidence. Existing wording in the code/docs treats that evidence as a "post-route routed-resource usage proxy; not Vivado congestion." That is the right model. Candidate groups may still expose RapidWright pressure/proxy signals, but must not expose Vivado congestion-area overlap.

## Current Behavior To Remove

Use the implementation plan and current source to verify exact names before editing, but the expected current shape is:

- `src/fpl26_agent/features/vivado_congestion.py` implements Vivado congestion parsing/collection.
- `tcl/feature_extraction.tcl` contains:
  - `fpl26_collect_vivado_congestion_report`
  - `fpl26_collect_global_context_utilization`
  - helpers around `report_utilization`
- `src/fpl26_agent/features/extraction.py` imports/calls `collect_vivado_congestion(...)`, stores `vivado_congestion_summary`, accepts `vivado_congestion_report_path`, and passes congestion into enrichment.
- `src/fpl26_agent/features/global_context.py` collects Vivado utilization via Tcl and emits Vivado-derived `physical_pressure` / utilization data plus a `vivado_congestion_summary` placeholder.
- `src/fpl26_agent/features/enrichment/rapidwright_mapping.py` accepts and validates `vivado_congestion_summary`.
- `src/fpl26_agent/sessions/rw_worker_client.py` may pass `vivado_congestion_summary` to the worker.
- `src/fpl26_agent/features/enrichment/cross_group.py` may create relationships such as `shared_vivado_congestion_area` from global Vivado congestion areas.
- Feature views and schemas may expose:
  - `vivado_congestion_summary`
  - Vivado utilization / `physical_pressure`
  - `congestion_and_pressure_overlap.vivado`
  - `vivado_congestion_area_ids`
  - `shared_vivado_congestion_area_count`
  - source strings such as `overlap with vivado_congestion_summary areas`
- Configuration/limits may expose `vivado_congestion_max_areas` or `feature_extraction.vivado_congestion.max_areas`.
- Runtime measurement/provider/core paths may pass `vivado_congestion_report_path` only for this deleted feature.

These references should be removed when they only support Vivado congestion/utilization.

## Required End State

Implement the smallest clean change set that establishes all of the following:

- `src/fpl26_agent/features/vivado_congestion.py` is deleted if it has no remaining non-Vivado purpose.
- `fpl26_collect_vivado_congestion_report` and its helper Tcl are deleted.
- `fpl26_collect_global_context_utilization` and its helper Tcl are deleted.
- Feature extraction does not call Vivado for congestion or utilization.
- `vivado_congestion_summary` is removed from global context, schemas, fixtures, views, enrichment payloads, worker-client request payloads, and artifact validation.
- Vivado utilization / `report_utilization`-derived `physical_pressure` is removed from global context and schemas if it has no RapidWright replacement in the current code.
- Candidate path-group schemas and views no longer include Vivado congestion overlap evidence.
- Cross-group relationships no longer include Vivado congestion-area sharing.
- RapidWright route-pressure/congestion-proxy evidence remains available and validated wherever it is already produced independently of Vivado congestion.
- Configuration keys and limit metadata for `vivado_congestion_max_areas` are removed if they only configure the deleted Vivado pass.
- No stale artifact name, schema definition, source string, test fixture, or compatibility field remains for the deleted Vivado congestion/utilization path.

Do not keep legacy fallbacks. Do not keep old fields as optional clutter unless a current, non-Vivado producer and consumer still needs them.

## Likely Files To Edit

Inspect these files only as needed for this prompt. Keep changes limited to the files required to delete the Vivado congestion/utilization path and repair directly affected tests/contracts.

- `tcl/feature_extraction.tcl`: delete congestion and utilization Tcl procs/helpers. Do not edit unrelated timing or path-group Tcl.
- `src/fpl26_agent/features/vivado_congestion.py`: delete this module if it only contains deleted Vivado congestion behavior.
- `src/fpl26_agent/features/extraction.py`: remove imports, config fields, call sites, artifact validation, and enrichment payload wiring for `vivado_congestion_summary` / `vivado_congestion_report_path`.
- `src/fpl26_agent/features/global_context.py`: remove Vivado utilization collection and the `vivado_congestion_summary` placeholder. Remove `VivadoSession`/Tcl dependencies if they become unused.
- `src/fpl26_agent/features/enrichment/rapidwright_mapping.py`: stop accepting or requiring `vivado_congestion_summary`. Remove Vivado congestion constants, validation, and overlap-source fields.
- `src/fpl26_agent/sessions/rw_worker_client.py`: remove the deleted enrichment request field/argument if present.
- `src/fpl26_agent/features/enrichment/cross_group.py`: remove Vivado congestion-area relationship logic and keep non-Vivado overlap/pressure relationships.
- `src/fpl26_agent/features/views/*.py`: remove projection of deleted Vivado congestion/utilization fields. Keep RapidWright pressure/proxy projections.
- `schemas/global_context.schema.json` and `schemas/candidate_path_group_snapshot.schema.json`: remove deleted fields and required properties.
- `src/fpl26_agent/config.py` and `src/fpl26_agent/feature_extraction_limits.py`: remove deleted Vivado congestion configuration/limit surface.
- `src/fpl26_agent/runtime/measurement.py`, `src/fpl26_agent/runtime/measurement_provider.py`, and `src/fpl26_agent/features/core/provider.py`: remove `vivado_congestion_report_path` only if it exists solely for the deleted report output.
- `tests/evidence_fixtures.py` and focused unit tests that assert the old Vivado congestion/utilization contracts.
- `tools/benchmark/*`: editing is allowed if needed to keep benchmark control flow aligned with production or to add a small diagnostic check. Do not break other benchmark functionality.

Avoid editing legacy-development docs or generated historical outputs. If broad `rg` finds old strings under historical documentation or generated benchmark outputs, do not churn those files unless the implementation plan explicitly requires it.

## Implementation Guidance

Work from production call sites outward:

1. Remove the production calls that collect Vivado congestion and utilization.
2. Remove data fields that only existed to carry those Vivado results.
3. Remove schema requirements and fixture data for those fields.
4. Remove enrichment payload requirements for `vivado_congestion_summary`.
5. Remove view/projection/test expectations that depended on Vivado congestion areas or Vivado utilization.
6. Keep or repair RapidWright route-pressure evidence without adding a Vivado fallback.

When removing global-context fields, prefer deleting the whole field when its only source is Vivado. For example, do not keep a `physical_pressure` object populated with fake numbers if it previously meant "Vivado report_utilization plus candidate-group placement context." If a field now has a real RapidWright-only producer, rename or document its source through the existing local data model instead of pretending it is Vivado utilization.

When removing candidate congestion overlap, remove only the Vivado part. Do not delete independently computed RapidWright pressure fields just because they share a parent object with old Vivado fields. If the parent object becomes awkward after deleting the Vivado half, simplify it cleanly and update schemas/tests accordingly.

Update tests instead of bypassing them. A test may be rewritten when it asserted the intentionally removed Vivado congestion/utilization contract and the replacement test proves the new RW-only behavior. Delete a test only when it exists solely to preserve obsolete Vivado congestion behavior and no replacement assertion is meaningful.

## Out Of Scope

Do not implement:

- Timing-truth Tcl consolidation.
- Emit-through exact-resolution fallback.
- Selected group validation or physopt generated-group consumption changes.
- Blocker deletion unless Prompt 2 has not landed and a direct import conflict blocks this work.
- Anchor-explosion optimization.
- Large-design stress verification.
- DCP loading/lifecycle/cache changes.

If you discover unrelated stale code, leave it alone unless it directly blocks this prompt.

## Internet And Documentation

Internet usage is allowed. Use official documentation, upstream source, local API references, or vendor tool manuals whenever useful to verify exact API behavior.

If you need to confirm Tcl command behavior, Vivado report command behavior, RapidWright payload expectations, JSON-schema behavior, or benchmark CLI behavior, verify it rather than relying on memory. Keep citations or notes for any external sources used so the final response can summarize them.

## Verification

Use narrow, prompt-specific verification first.

Run a production/test-path search similar to:

```powershell
rg -n "vivado_congestion|collect_vivado_congestion|fpl26_collect_vivado_congestion_report|collect_global_context_utilization|fpl26_collect_global_context_utilization|report_design_analysis -congestion|report_utilization|vivado_congestion_summary|shared_vivado_congestion_area|vivado_congestion_area" src tcl schemas tests tools/benchmark
```

Expected result:

- No production code, Tcl, schemas, fixtures, benchmark flow, or focused tests depend on deleted Vivado congestion/utilization fields.
- Remaining matches, if any, are only intentional references in docs/prompts or comments explaining removed behavior. Prefer no production comments with obsolete names.

Run focused local checks that cover the changed contracts. Choose the exact tests based on the files touched, but the expected starting set is:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_feature_views.py tests\unit\test_feature_snapshot_pipeline.py tests\unit\test_feature_provider.py tests\unit\test_path_group_predicate_cross_group.py tests\unit\test_rapidwright_route_branch_evaluation_limits.py tests\unit\test_feature_modules.py -q
```

If schema tests or artifact-validation tests fail because they still assert deleted Vivado fields, rewrite them to validate the new no-Vivado-congestion contract. Do not delete failures blindly.

Then run a small feature-extraction benchmark outside the sandbox. Use one small DCP such as `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`. Prefer the repository's current benchmark command shape after inspecting `tools/benchmark`, but use a small run equivalent to:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

If that exact CLI is outdated, inspect the benchmark tool and use the smallest current feature-extraction mode that runs one of those small designs. Request outside-sandbox execution for Vivado.

Inspect the benchmark outputs, not just the exit code:

- `logs/timeline.md` / `logs/timeline.json` must contain no `collect_vivado_congestion_report`, no `collect_global_context_utilization`, no `report_design_analysis -congestion`, and no `report_utilization` feature-extraction operation.
- `global_context.json` must not contain `vivado_congestion_summary` or Vivado utilization/`report_utilization`-derived `physical_pressure`.
- Candidate snapshot / feature matrix artifacts must not contain `congestion_and_pressure_overlap.vivado`, `vivado_congestion_area_ids`, `shared_vivado_congestion_area_count`, or the source string `overlap with vivado_congestion_summary areas`.
- RapidWright pressure/proxy evidence should still appear where the current RW enrichment can produce it, or be explicitly absent/unavailable according to the existing RW-only contract.
- Feature extraction should still complete and produce planner-facing path-group evidence.

A regression includes:

- Any Vivado congestion or utilization query during feature extraction.
- Any schema/fixture/artifact that still requires `vivado_congestion_summary`.
- Any RapidWright enrichment request that still requires a Vivado congestion summary.
- Loss of independently computed RapidWright route-pressure evidence.
- Fake placeholder congestion/utilization values kept only to satisfy old contracts.

## Completion Criteria

Finish only when:

- The Vivado congestion/utilization collection path is removed from production code and Tcl.
- Schemas, fixtures, views, tests, config, and benchmark flow no longer depend on deleted fields.
- RapidWright route-pressure/congestion-proxy evidence remains intact.
- Focused tests/checks pass or any remaining failure is unrelated and clearly explained.
- A small feature-extraction benchmark has been run outside the sandbox and its artifacts have been inspected for the required invariants.
- No stale TODOs, legacy fallbacks, fake placeholders, or unused compatibility fields remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what external/local docs were consulted if any, and what remains intentionally deferred.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction//implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction/prompts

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
Example: If you have buckets containing things like; sink_pin_unresolved, source_pin_unresolved and net_unresolved then non zero counts should be a RED flag, especially when these counts are high. Treat this as a potential issue, find the root cause and argue if any improvements can be made.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.