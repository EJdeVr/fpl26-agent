Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Add `setup_clock_skew_ns` as a required field in the existing top-N Vivado setup timing-truth export.

This is the first chunk of the group-feature cleanup work. The final planner-facing group feature view will need setup skew in:

```text
worst_path.setup_clock_skew_ns
group_timing.setup_clock_skew_ns
```

This prompt only establishes the timing-truth source for that field. Do not implement hold slack, the new group feature output shape, Java worst-path geometry/routing, or planner-view rewrites in this prompt.

## Context To Preserve

The current group-feature cleanup target is to replace the old infrastructure-shaped group view with a compact LLM-facing group view. Setup skew is one of the timing facts needed for that future view, but it must originate from Vivado timing truth, not RapidWright.

Vivado owns signoff timing quantities:

- setup path slack,
- requirement,
- datapath/net/logic delay,
- logic levels,
- setup clock skew,
- hold slack.

RapidWright must not reconstruct setup skew from placement/routing data.

The existing timing-truth export already queries the top-N failing setup paths:

```tcl
get_timing_paths -setup \
  -group $target_clock \
  -max_paths $seed_pool_size \
  -nworst $seed_pool_nworst \
  -unique_pins \
  -sort_by slack \
  -slack_lesser_than 0.0 \
  -no_report_unconstrained
```

`setup_clock_skew_ns` should be batched into this same export by reading clock-delay properties from each existing timing path object. This should not introduce a new timing-path query, a `report_timing` parse, or any path-group query. Runtime impact should be negligible compared with the existing `get_timing_paths` call.

Local API reference material indicates these timing-path properties are relevant and verified:

```text
STARTPOINT_CLOCK_DELAY
ENDPOINT_CLOCK_DELAY
CLOCK_PESSIMISM
```

Vivado timing reports commonly define setup clock path skew as:

```text
destination clock delay - source clock delay + clock pessimism removal
```

Before implementing, verify the exact property names and sign convention against local API references, installed Vivado documentation, official AMD documentation, or a small real Vivado check. Do not rely on memory for the formula.

## Scope

This prompt is responsible for:

- adding `setup_clock_skew_ns` to Tcl `FPL26_FEATURE_TIMING_PATH` records,
- extending Python timing-truth and seed-pool dataclasses,
- parsing and validating `setup_clock_skew_ns` as required,
- copying `setup_clock_skew_ns` through `to_dict()` and `to_seed_pool_export()`,
- updating current fixtures/tests that instantiate timing seed path records,
- updating global-context behavior so setup skew is populated from timing truth rather than reported as unavailable when seed paths exist,
- proving the benchmark still runs through the normal feature-only production path.

This prompt is intentionally out of scope for:

- implementing `hold_slack_min_ns`,
- adding hold-risk Vivado queries or hold cache behavior,
- rewriting `get_group_features(...)` or `get_most_critical_group_features(...)`,
- adding `worst_path_geometry` or `worst_path_routing`,
- changing RapidWright Java enrichment,
- changing path-group creation, emit-through resolution, physopt, DCP loading, checkpoint ownership, or planner policy,
- adding new feature families or route-pressure behavior.

Keep changes narrowly scoped to the timing-truth export and its direct consumers/tests.

## Files To Inspect

Start with these files only, then inspect direct callers/tests as needed:

- `docs/feature_extraction/implementation_plan.md`
  - Read Chunk 1, "Add Setup Skew To Timing Truth."
- `docs/feature_extraction/context.md`
  - Read the target schema, Vivado ownership section, `worst_path.setup_clock_skew_ns`, `group_timing`, Chunk 1, and caveats around skew being Vivado timing truth.
- `docs/api_refs/vivado/timing_reports.md`
  - Reference for verified timing-path properties.
- `docs/api_refs/vivado/method_cards/timing_path_export.md`
  - Reference for the current property-based timing export pattern.
- `docs/api_refs/vivado/clock_constraints_and_clock_opt.md`
  - Reference for clock-delay and clock-pessimism timing-path properties.
- `tcl/feature_extraction.tcl`
  - Primary Tcl implementation target. Update `fpl26_feature_timing_truth_path_fields`.
- `src/fpl26_agent/features/vivado_timing.py`
  - Primary Python parser/model target. Update `TimingTruthSeedPathRecord`, `VivadoPathGroupSeedRecord`, parsing, validation, and seed-pool conversion.
- `src/fpl26_agent/features/global_context.py`
  - Update critical-sample clock-skew projection so valid timing-truth snapshots with paths no longer report `setup_clock_skew_ns_not_available_in_vivado_export`.
- `tests/unit/test_vivado_timing_seed_pool.py`
  - Main focused parser/Tcl-shape coverage.
- `tests/evidence_fixtures.py`
  - Fixture updates if seed/timing payloads embed setup skew.

Likely direct caller/fixture tests to update if dataclass signatures change:

- `tests/unit/test_measurement.py`
- `tests/unit/test_measurement_provider.py`
- `tests/unit/test_main.py`
- `tests/unit/test_path_group_seed_clustering_checkpoint.py`
- `tests/unit/test_feature_views.py`
- `tests/unit/test_feature_snapshot_pipeline.py`
- `tests/golden/test_feature_snapshot_schema.py`

Do not inspect or rewrite broad unrelated suites unless a targeted test failure points there.

## Required Behavior

### Tcl Timing Export

In `tcl/feature_extraction.tcl`, extend `fpl26_feature_timing_truth_path_fields` so each emitted `FPL26_FEATURE_TIMING_PATH` record includes:

```text
setup_clock_skew_ns <numeric value>
```

The field must be computed from timing-path object properties read from the same `$path` already returned by the existing setup seed-pool query.

Expected shape:

```tcl
set startpoint_clock_delay_ns [fpl26_feature_required_numeric_path_property $path STARTPOINT_CLOCK_DELAY]
set endpoint_clock_delay_ns [fpl26_feature_required_numeric_path_property $path ENDPOINT_CLOCK_DELAY]
set clock_pessimism_ns [fpl26_feature_required_numeric_path_property $path CLOCK_PESSIMISM]
set setup_clock_skew_ns [expr { ... verified sign convention ... }]
```

Then emit:

```tcl
setup_clock_skew_ns [format %.6f $setup_clock_skew_ns]
```

Do not:

- call `report_timing`,
- parse human-readable timing reports,
- add another `get_timing_paths` query,
- call `report_timing -group`,
- create active `group_path` state,
- change seed-pool filtering or path ordering.

### Python Timing Models

Update `src/fpl26_agent/features/vivado_timing.py` so `setup_clock_skew_ns` is a required field on both:

```python
TimingTruthSeedPathRecord
VivadoPathGroupSeedRecord
```

Update:

- `to_dict()` methods,
- `_parse_timing_truth_path(...)`,
- `_seed_record_from_timing_path(...)`,
- validation as appropriate.

The parser should reject timing path records that omit `setup_clock_skew_ns`; do not keep old current-artifact compatibility where valid timing-truth paths can lack setup skew.

The seed-pool export produced by `VivadoTimingTruthSnapshot.to_seed_pool_export()` must preserve the field for every path.

### Global Context

`src/fpl26_agent/features/global_context.py` currently treats setup skew as optional and can emit:

```json
{
  "clock_skew_ns": {
    "available": false,
    "reason": "setup_clock_skew_ns_not_available_in_vivado_export"
  }
}
```

After this prompt, valid timing-truth snapshots with seed paths should carry setup skew. Update the code/tests so global context reports clock skew distribution from the required field:

```json
"clock_skew_ns": {
  "min": ...,
  "median": ...,
  "max": ...,
  "sample_path_count": ...
}
```

Keep the existing no-failing-seed behavior if there are no paths.

### Schemas And Fixtures

There may not be a standalone timing-truth JSON schema. Do not invent one just for this prompt.

Update schemas only if a current schema directly models timing seed paths or requires examples that now need `setup_clock_skew_ns`. Update fixtures and dataclass construction sites that instantiate `TimingTruthSeedPathRecord` or `VivadoPathGroupSeedRecord`.

Do not add stale optional compatibility fields or legacy fallbacks.

## External Verification

Internet usage is allowed. Use local API references, official AMD Vivado documentation, upstream/source references, examples, or other authoritative sources whenever useful.

Before implementing the Tcl formula, verify:

- `STARTPOINT_CLOCK_DELAY` is the source clock delay property on timing path objects,
- `ENDPOINT_CLOCK_DELAY` is the destination/capture clock delay property,
- `CLOCK_PESSIMISM` sign convention for setup clock path skew,
- the correct formula for `setup_clock_skew_ns`.

If local docs are sufficient, cite them in the final response. If local docs are ambiguous, verify with official AMD documentation or a small Vivado Tcl check during the benchmark phase.

## Tests

Run focused tests first:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_vivado_timing_seed_pool.py -q
```

Then run narrow affected tests based on actual edits. Likely useful:

```powershell
python -m pytest tests\unit\test_feature_extraction_limits.py tests\unit\test_measurement.py tests\unit\test_measurement_provider.py tests\unit\test_main.py tests\unit\test_path_group_seed_clustering_checkpoint.py tests\unit\test_feature_views.py tests\unit\test_feature_snapshot_pipeline.py tests\golden\test_feature_snapshot_schema.py -q
```

Add or update tests that prove:

- parser accepts `setup_clock_skew_ns`,
- parser rejects timing path records missing `setup_clock_skew_ns`,
- `to_seed_pool_export()` preserves `setup_clock_skew_ns`,
- Tcl timing-truth proc still uses the same read-only failing setup query shape,
- Tcl timing-truth proc emits setup skew without `report_timing` or additional `get_timing_paths`,
- global context clock skew no longer reports `setup_clock_skew_ns_not_available_in_vivado_export` for valid snapshots with paths.

Do not delete failing tests merely to make the suite pass. Rewrite a test only when it asserts intentionally changed behavior, and keep equivalent or better coverage for the new required setup-skew contract.

## Benchmark Verification

Run a real feature-only benchmark on a small design after implementation. Use one of:

- `vexriscv_re-place_2025.1`
- `amd_mini-isp_2025.1`

Preferred command:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Request this command outside the sandbox because it starts Vivado and Java/RapidWright.

Inspect the resulting benchmark output, especially:

- `feature_extraction/logs/timeline.md`,
- `feature_extraction/logs/timeline.json`,
- `timing_truth_snapshot.json`,
- `path_group_seed_pool_export.json`,
- `final_feature_extraction.json` or benchmark summaries that include global context.

The benchmark proves success when:

- feature-only scenario completes,
- timeline still has the existing timing-truth export and does not show new `report_timing` or extra setup path queries for skew,
- every timing-truth seed path contains numeric `setup_clock_skew_ns`,
- every seed-pool export path contains numeric `setup_clock_skew_ns`,
- global context contains a populated `clock_skew_ns` distribution when seed paths exist,
- no current artifact reports `setup_clock_skew_ns_not_available_in_vivado_export` for a non-empty timing-truth seed pool.

A regression includes:

- adding report parsing for skew,
- adding extra timing-path queries for skew,
- missing setup skew in seed-pool export,
- silently accepting current timing-truth records without setup skew,
- feature-only benchmark failing because downstream fixtures/schemas were not updated,
- changing DCP loading, checkpoint ownership, path-group creation, or planner behavior.

Benchmark failures must be investigated. Do not hand-wave failures that affect this prompt's required behavior.

## Completion Criteria

You may finish only after:

- `setup_clock_skew_ns` is emitted by `FPL26_FEATURE_TIMING_PATH`,
- `setup_clock_skew_ns` is required by `TimingTruthSeedPathRecord`,
- `setup_clock_skew_ns` is required by `VivadoPathGroupSeedRecord`,
- parser validation rejects missing setup skew,
- `to_dict()` and `to_seed_pool_export()` preserve setup skew,
- global context uses the populated setup-skew field for non-empty timing-truth snapshots,
- changes are limited to files needed for this prompt,
- focused tests pass,
- the lightweight real feature-only benchmark has run outside the sandbox, or an exact environment blocker is reported,
- benchmark outputs/logs/artifacts have been inspected for this prompt's invariants,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what docs/sources were used, and what remains intentionally deferred.

## General Implementation Guidance

Keep code changes as small as possible while preserving clean, modular structure. Avoid broad refactors, enormous log dumps, compatibility clutter, unused fallback fields, or convoluted control paths.

Do not bypass established repository contracts. This prompt should stay limited to the timing-truth path needed for future group features. It must not touch DCP loading or unrelated path-group creation behavior.

Editing `tools/benchmark` is allowed if needed to expose enough artifact/log information to verify setup skew, as long as it does not break other benchmark functionality or hide failures.

Never finish when tests or benchmark artifacts do not prove this prompt's behavior is working correctly.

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