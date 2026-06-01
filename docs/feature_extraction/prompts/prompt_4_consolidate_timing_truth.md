Prompt 4

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox; otherwise they will not work.

## Objective

Consolidate feature-extraction timing into one Vivado timing-truth snapshot.

After this prompt, feature extraction should call one timing Tcl proc that exports:

- failing setup seed paths,
- timing scalar properties for those seed paths,
- ordered timing pins,
- clock period,
- optional global timing summary from `report_timing_summary -return_string -no_detailed_paths`.

The new Tcl proc is:

```tcl
fpl26_export_timing_truth_snapshot \
  target_clock \
  seed_pool_size \
  seed_pool_nworst \
  max_ordered_pins \
  include_timing_summary
```

This prompt is responsible for replacing the current split between seed-pool export, old critical-path compatibility export, and separate global timing-summary collection. It must not implement emit-through resolution, clustering rewrites, anchor indexing, physopt consumption changes, or large-design hardening.

## Context To Preserve

This work is part of the feature-extraction runtime optimization. The target ownership is:

- Vivado owns timing truth.
- RapidWright owns physical/routing/static evidence.
- Python owns path-group construction.

Vivado timing truth includes:

- `open_checkpoint(...)`, owned by the session/lifecycle outside this prompt,
- setup seed-path selection with `get_timing_paths`,
- timing path ordering by slack,
- timing scalar properties:
  - `SLACK`,
  - `REQUIREMENT`,
  - `DATAPATH_DELAY`,
  - `DATAPATH_NET_DELAY`,
  - `DATAPATH_LOGIC_DELAY`,
  - `LOGIC_LEVELS`,
  - `GROUP`,
  - `STARTPOINT_PIN`,
  - `ENDPOINT_PIN`,
- ordered timing pins via `get_pins -of_objects $path`,
- optional global timing summary:
  - clock period,
  - setup WNS/TNS/failing endpoints,
  - hold WHS/THS/failing endpoints.

Do not try to make RapidWright find timing paths or reproduce Vivado timing. RapidWright does not replace Vivado timing analysis.

The target feature-extraction flow begins with:

1. Vivado opens the DCP.
2. Vivado exports one timing-truth snapshot:
   - failing setup seed paths,
   - ordered timing pins,
   - slack/requirement/delay/logic-level fields,
   - optional global timing summary.
3. Python packages seed paths.
4. RapidWright resolves branch evidence from those ordered pins.

For this prompt, only implement step 2 and the direct Python/schema/test fallout from consuming that snapshot. Later prompts will remove Vivado from clustering and replace the old generated Tcl resolution path.

## Current Behavior To Replace

Use the implementation plan and current source to verify exact names before editing, but the expected current shape is:

- `tcl/feature_extraction.tcl` contains:
  - `fpl26_export_path_group_seed_pool`,
  - `fpl26_export_vivado_critical_paths`,
  - `fpl26_collect_global_context_timing`,
  - helper code that uses `list_property $path` before per-path `get_property`.
- `src/fpl26_agent/features/vivado_timing.py` contains:
  - `VivadoPathGroupSeedPoolExport`,
  - `VivadoPathGroupSeedRecord`,
  - `VivadoCriticalPathRecord`,
  - `VivadoCriticalPathExport`,
  - `export_path_group_seed_pool(...)`,
  - `export_vivado_critical_paths(...)`,
  - parsers for the old exports.
- `src/fpl26_agent/features/path_groups/seed_pool.py` wraps the old seed-pool export.
- `src/fpl26_agent/features/extraction.py` currently calls `export_failing_seed_pool(...)`, then builds a fake/compatibility `VivadoCriticalPathExport` via `_critical_path_export_from_seed_pool(...)`, then later calls `build_global_context(...)`, which calls Vivado again for baseline timing.
- `src/fpl26_agent/features/global_context.py` currently calls `fpl26_collect_global_context_timing` through `collect_baseline_timing(...)` and builds `critical_sample_distribution` from `VivadoCriticalPathExport`.
- `src/fpl26_agent/runtime/measurement.py` and `src/fpl26_agent/runtime/measurement_provider.py` derive contest critical paths and worker feature metadata from `vivado_critical_path_export`.
- `src/fpl26_agent/features/contracts.py` still names `vivado_critical_paths.json`.
- Tests and fixtures may still construct `VivadoCriticalPathRecord` or expect timeline operation names such as `export_vivado_critical_paths`, `export_path_group_seed_pool`, or `collect_global_context_timing`.

If Prompts 2 and 3 have already landed, blocker/congestion/utilization references may already be gone. Do not reintroduce them.

## Required Timing Snapshot Contract

Add a new timing-truth snapshot model and parser in `src/fpl26_agent/features/vivado_timing.py`.

Use clear names such as:

- `TIMING_TRUTH_SNAPSHOT_SCHEMA = "timing_truth_snapshot_v1"`,
- `TIMING_TRUTH_SNAPSHOT_ARTIFACT = "timing_truth_snapshot.json"`,
- `VivadoTimingTruthSnapshot`,
- `TimingTruthSeedPathRecord`,
- `TimingTruthSummary`,
- `export_timing_truth_snapshot(...)`,
- `parse_timing_truth_snapshot_output(...)`.

Exact names may follow the codebase style, but do not keep the old `VivadoCriticalPathRecord` / `VivadoCriticalPathExport` names as feature-extraction compatibility clutter.

Each seed-path record in the snapshot must contain:

```text
path_rank
path_id
slack_ns
requirement_ns
datapath_delay_ns
net_delay_ns
logic_delay_ns
net_delay_percent
logic_delay_percent
logic_levels
original_vivado_clock_group
timing_startpoint_pin
timing_endpoint_pin
ordered_pins
```

The snapshot must not contain:

```text
ordered_cells from Vivado
ordered_nets from Vivado
net_source_pins from Vivado
net_sink_pins from Vivado
branch_extraction from Vivado
blockers
Vivado congestion
Vivado utilization
legacy critical path records
```

The snapshot query metadata must preserve enough information for existing path-group and planner evidence:

- `target_clock`,
- setup analysis,
- requested seed-pool size,
- requested `nworst`,
- `unique_pins`,
- `sort_by slack`,
- `slack_lesser_than 0.0`,
- `no_report_unconstrained`,
- `timing_path_max_ordered_pins`,
- queried/failing/filtered path counts.

Keep failing-seed semantics equivalent to the current seed pool:

```tcl
get_timing_paths \
  -setup \
  -group $target_clock \
  -max_paths $seed_pool_size \
  -nworst $seed_pool_nworst \
  -unique_pins \
  -sort_by slack \
  -slack_lesser_than 0.0 \
  -no_report_unconstrained
```

`from_set` / `to_set` downstream depends on `STARTPOINT_PIN` / `ENDPOINT_PIN` from these timing paths, so preserve exact Vivado names and ordering.

If `include_timing_summary` is true, include a parsed global timing summary in the same Tcl output. It should contain the same information currently exposed through `global_context.baseline_timing`:

- source equivalent to `Vivado report_timing_summary`,
- setup WNS,
- setup TNS,
- setup number of failing endpoints,
- hold WHS,
- hold THS,
- hold number of failing endpoints,
- target clock period from `get_clocks` + `get_property PERIOD`.

If `include_timing_summary` is false, the snapshot should still contain clock period if it is needed for contest metrics. Do not add a second Vivado call to recover it.

## Tcl Requirements

Implement `fpl26_export_timing_truth_snapshot` in `tcl/feature_extraction.tcl` or a new timing-focused Tcl file sourced by Python. Keep it read-only.

It should do only:

- `get_timing_paths -setup`,
- `get_pins -of_objects $path`,
- direct timing `get_property` calls,
- `get_clocks`,
- `get_property PERIOD`,
- optional `report_timing_summary -return_string -no_detailed_paths`.

Remove per-path `list_property $path`. Required properties should be read with guarded direct `get_property` calls. Missing required properties must be an error. Do not scan all properties on each path just to check whether a known property exists.

Be careful with typed validation: numeric properties may legitimately be zero in some fields, so validate according to the field rather than using one generic "non-empty" rule for every property.

The timing proc must not call:

- `get_nets -segments`,
- branch extraction helpers,
- blocker helpers,
- congestion reports,
- utilization reports,
- old generated path-group resolution,
- `report_timing -group`.

## Python Integration Requirements

Update `extract_feature_evidence(...)` so the first feature stage is a single timing-truth export, with a timeline operation name like `export_timing_truth_snapshot`.

The timing-truth snapshot becomes the single source for:

- failing seed paths,
- branch-extraction input,
- path-group creation input,
- global baseline timing if included,
- critical sample distribution,
- contest critical paths derived by measurement.

Do not run both the old seed-pool export and the new timing-truth export. Do not run a separate `collect_global_context_timing` call after the timing snapshot has already collected the summary.

Update `build_global_context(...)` or replace its timing entry point so it consumes the timing snapshot/summary rather than a `VivadoSession` timing call. After this prompt, global context construction should not call Vivado for timing. It may still consume the already exported timing snapshot.

Update runtime measurement code so contest critical paths and worker metadata derive from the timing-truth snapshot. If runtime still needs a compact critical-path object, define it from timing-truth paths plus RapidWright branch segments. Do not keep `VivadoCriticalPathRecord` as a feature-extraction compatibility layer.

Current critical-path derivation can use RapidWright branch extraction as it does today when ordered nets/source/sink pins are not present in the timing path record. Preserve that behavior: timing truth provides ordered pins and scalar timing, while RapidWright branch extraction provides net/source/sink segment evidence.

## Artifact And Schema Requirements

Remove `vivado_critical_paths.json` from feature-extraction artifact contracts if no non-feature caller still requires it.

Add or use:

```text
timing_truth_snapshot.json
```

Keep `path_group_seed_pool_export.json` only if it is still a necessary derived compatibility artifact for immediate downstream code. If retained, it must be derived from the timing-truth snapshot in Python and must not trigger another Vivado call. Prefer moving downstream consumers to the new timing-truth snapshot where feasible within this prompt.

Feature-extraction result/bundle/provider types should not expose `vivado_critical_path_export` after this prompt unless a concrete current non-feature caller requires it. If a temporary internal derived seed-pool view is kept for branch extraction, name it as seed-pool/timing-truth data, not as Vivado critical-path compatibility.

Update schema contracts, artifact writers, fixtures, and tests so they refer to `timing_truth_snapshot` instead of `vivado_critical_paths`.

The final artifacts must contain no detailed branch fields in the timing-truth artifact. Branch details belong in RapidWright branch-extraction artifacts.

## Likely Files To Edit

Inspect these files only as needed for this prompt. Keep changes narrowly scoped and justify any additional files touched.

- `tcl/feature_extraction.tcl`: add the timing-truth proc; remove old timing procs if they become unused by feature extraction; remove per-path `list_property $path`.
- `src/fpl26_agent/features/vivado_timing.py`: replace old export/parser/model names with timing-truth snapshot models and parser.
- `src/fpl26_agent/features/path_groups/seed_pool.py`: either adapt to the new snapshot or remove/rename the wrapper if downstream consumers move to timing truth.
- `src/fpl26_agent/features/extraction.py`: call the new timing export once; remove `_critical_path_export_from_seed_pool(...)`; thread timing truth into global context, branch extraction, artifacts, and validation.
- `src/fpl26_agent/features/global_context.py`: build baseline timing and critical sample distribution from the timing-truth snapshot, not from a separate Vivado Tcl call.
- `src/fpl26_agent/runtime/measurement.py` and `src/fpl26_agent/runtime/measurement_provider.py`: derive contest metrics/critical paths and worker feature metadata from timing truth instead of `vivado_critical_path_export`.
- `src/fpl26_agent/features/core/bundle.py`, `src/fpl26_agent/features/core/provider.py`, and `src/fpl26_agent/features/contracts.py`: update exposed bundle fields and artifact contract names.
- `schemas/global_context.schema.json` if critical-sample source metadata changes.
- `tests/unit/test_vivado_timing_seed_pool.py` or its replacement timing-truth test.
- Focused tests that import `VivadoCriticalPathRecord`, `VivadoCriticalPathExport`, `export_vivado_critical_paths`, or expect `vivado_critical_paths.json`.
- `tools/benchmark/*`: editing is allowed if needed to keep benchmark artifact writing aligned with production or to add a small diagnostic check. Do not break other benchmark functionality.

Avoid editing `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, `tools/phase7`, generated benchmark outputs, or legacy-development output archives.

## Out Of Scope

Do not implement:

- Sequential emit-through exact resolution.
- Deletion of the old generated Tcl resolution contract unless it directly blocks timing-truth artifact wiring.
- Removing Vivado from intermediate clustering.
- Anchor/materialization optimization.
- Physopt generated-group consumption changes.
- New RapidWright static facts or route-pressure features.
- Fast-gate measurement cleanup.
- Large-design stress verification.
- DCP/session/lifecycle changes.

This prompt may update measurement code only where measurement currently depends on `vivado_critical_path_export` and must consume timing truth instead.

## Internet And Documentation

Internet usage is allowed. Use official documentation, upstream source, local API references, vendor documentation, or tool manuals whenever useful to verify exact Tcl/Vivado behavior.

If you rely on external Vivado behavior, verify it rather than relying on memory. Relevant facts include:

- `get_timing_paths` option semantics,
- `get_pins -of_objects $path`,
- timing path property names,
- `get_clocks` and `PERIOD`,
- `report_timing_summary -return_string -no_detailed_paths`,
- Tcl string/list escaping behavior for names with hierarchy separators or spaces.

Keep notes for any sources consulted so the final response can summarize them.

## Verification

Before editing, run or inspect enough of the current small-design output to compare seed-path behavior. If a Prompt 1 baseline artifact exists, use it. Otherwise, run a small feature-extraction benchmark before the change and keep the relevant artifact path for comparison.

Use one small DCP such as `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`. Prefer the current benchmark harness:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Run real Vivado benchmarks outside the sandbox. If the exact CLI has changed, inspect `tools/benchmark` and use the smallest current feature-extraction mode for one of those designs.

After implementation, run focused tests. Choose the exact set based on touched files, but start with:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_vivado_timing_seed_pool.py tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py tests\unit\test_measurement.py tests\unit\test_measurement_provider.py tests\unit\test_feature_core_types.py tests\unit\test_feature_provider.py -q
```

If you replace `test_vivado_timing_seed_pool.py` with a new timing-truth test file, run the replacement. If tests fail because they assert the deleted `VivadoCriticalPathRecord` / `vivado_critical_paths.json` contract, rewrite them to assert the timing-truth contract instead. Do not delete failures just to get green tests.

Run the small feature-extraction benchmark again outside the sandbox and inspect artifacts/logs, not just the exit code.

Required artifact invariants:

- The timeline contains one timing-truth export operation for feature extraction, such as `export_timing_truth_snapshot`.
- The timeline does not contain `export_vivado_critical_paths`, `export_path_group_seed_pool`, or `collect_global_context_timing` as separate feature-extraction Vivado operations.
- The new `timing_truth_snapshot.json` exists and validates against the new parser/schema expectations.
- The seed path count and order match the pre-change seed pool for the same DCP/config.
- For each matching seed path, these fields match the old seed pool:
  - `path_rank`,
  - `slack_ns`,
  - `timing_startpoint_pin`,
  - `timing_endpoint_pin`,
  - `ordered_pins`.
- Timing scalar fields remain present and finite:
  - `requirement_ns`,
  - `datapath_delay_ns`,
  - `net_delay_ns`,
  - `logic_delay_ns`,
  - `net_delay_percent`,
  - `logic_delay_percent`,
  - `logic_levels`.
- If timing summary is retained, `global_context.baseline_timing` matches the old separate global timing call for clock period, setup WNS/TNS/failing endpoints, and hold WHS/THS/failing endpoints within the existing rounding tolerance.
- The timing-truth artifact has no Vivado-derived branch details:
  - no `ordered_cells`,
  - no `ordered_nets`,
  - no `net_source_pins`,
  - no `net_sink_pins`,
  - no `branch_extraction`.
- No `vivado_critical_paths.json` artifact is emitted unless a current non-feature contract explicitly still requires it and the final summary explains why.

Run a production/test-path search similar to:

```powershell
rg -n "VivadoCriticalPathRecord|VivadoCriticalPathExport|export_vivado_critical_paths|parse_vivado_critical_paths_output|vivado_critical_paths\\.json|fpl26_export_vivado_critical_paths|collect_global_context_timing|fpl26_collect_global_context_timing|list_property \\$path" src tcl schemas tests tools\benchmark
```

Expected result:

- No production feature-extraction path uses old critical-path compatibility.
- No timing Tcl path uses per-path `list_property $path`.
- Any remaining references are intentionally outside this prompt, non-feature runtime APIs with a documented reason, or historical docs not searched by this command.

A regression includes:

- More than one Vivado timing query for the base feature-extraction timing evidence.
- Losing failing seed-path order or omitting the absolute worst seed path.
- Losing `STARTPOINT_PIN` / `ENDPOINT_PIN` provenance for downstream `from_set` / `to_set`.
- Adding Vivado branch fields back into timing truth.
- Replacing exact Vivado timing values with RapidWright estimates.
- Keeping stale `VivadoCriticalPathRecord` or `vivado_critical_paths.json` solely for compatibility.

## Completion Criteria

Finish only when:

- Feature extraction uses one timing-truth Tcl invocation for seed paths and optional timing summary.
- Per-path `list_property $path` is removed from timing export.
- Old critical-path compatibility is removed unless a current non-feature caller truly requires a small replacement, and any replacement is not named as legacy critical-path export.
- Global context timing is built from the timing snapshot, not a second Vivado timing-summary Tcl call.
- Seed path count/order and key fields match the old seed pool on a small real design.
- Focused tests pass or any remaining failures are unrelated and clearly explained.
- A small real feature-extraction benchmark has passed outside the sandbox and its timing artifacts/timeline have been inspected.
- Changes remain limited to the files required for this timing-truth prompt.
- No stale TODOs, old schema clutter, fake compatibility fields, or unused legacy timing exports remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what external/local docs were consulted, and what remains intentionally deferred.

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