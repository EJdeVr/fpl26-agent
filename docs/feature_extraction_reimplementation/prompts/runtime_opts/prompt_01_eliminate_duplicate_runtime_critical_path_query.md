Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Eliminate Duplicate Runtime Critical-Path Query

Implement runtime-opt Prompt 1 from `docs/feature_extraction_reimplementation/runtime_opt_context.md`: remove the default legacy Vivado critical-path query from runtime measurement now that runtime features come from the evidence-first extractor.

This prompt is about the runtime optimization issue:

```text
High: Runtime measurement still does a legacy critical-path query before evidence extraction.
Issue: measurement.py calls query_contest_clock_and_critical_paths, then extraction.py
immediately runs the new Vivado critical-path export. This duplicates Vivado timing work
on every controller iteration, and the contest-clock Tcl path can run extra diversity
queries in contest_clock.tcl.
Fix: make critical_paths lazy or derive runtime metrics/legacy path summaries from the
evidence export; only run the old query for recipes that still explicitly need it.
```

The key rule for all scale/runtime optimization work applies here: if anything is truncated, capped, source-limited, derived from a bounded export, lazily unavailable, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot so the LLM can know the evidence was bounded or derived. Do not silently hide a missing legacy query behind empty data.

This prompt depends on Prompts 0 through 17 being complete. If runtime measurement still produces the old flat feature snapshot, if the feature extraction benchmark cannot produce `global_context` plus `candidate_path_group_snapshot`, or if the production extractor does not emit `vivado_critical_paths.json`, stop and report the prerequisite gap instead of reintroducing a legacy fallback.

## What This Prompt Is For

Runtime measurement currently does two Vivado timing-path flows:

- `src/fpl26_agent/runtime/measurement.py` calls `VivadoSession.query_contest_clock_and_critical_paths(...)` or separate `query_contest_clock(...)` plus `query_contest_critical_paths(...)`.
- `src/fpl26_agent/features/extraction.py` then calls `export_vivado_critical_paths(...)`, which invokes `tcl/feature_extraction.tcl` and emits the evidence-first `VivadoCriticalPathExport`.
- `tcl/contest_clock.tcl` can perform additional diversity logic and family queries before emitting legacy `FPL26_CONTEST_PATH` records.

After this prompt:

- The default `measure_current_best(...)` path does not call `query_contest_clock_and_critical_paths(...)` or `query_contest_critical_paths(...)` just to populate `CurrentMeasurement.critical_paths`.
- Runtime measurement reuses the evidence-first Vivado critical-path export already produced by `extract_feature_evidence(...)`.
- `CurrentMeasurement.metrics` remains populated with contest-clock metrics suitable for planner, promotion, summaries, and benchmark output.
- `CurrentMeasurement.critical_paths` remains compatible for code that still receives it, but its default source is either derived from `FeatureEvidenceExtractionResult.vivado_critical_path_export` or explicitly lazy. It must not trigger a legacy Vivado query unless a recipe/action path explicitly requests old critical-path objects and the need is documented in code/provenance.
- The final feature snapshot remains evidence-first and includes visible source/limit information showing that runtime measurement reused the bounded evidence export.
- Runtime smoke artifacts/logs make it obvious that only the evidence-first timing export ran for feature extraction; they must not hide an accidental legacy `contest_clock_and_critical_paths` query.

This is a runtime measurement deduplication seam. It is not the prompt for rejected-attempt feature snapshot caching, Vivado/RapidWright parallel extraction, checkpoint SHA caching, selector validation caching, or path-group validation cleanup; those are later runtime-opt prompts in `runtime_opt_context.md`.

## Relevant Architecture Context

Preserve these feature extraction requirements:

- Vivado owns timing truth, timing path ordering, setup/hold classification, and Vivado path-group semantics.
- RapidWright provides physical/routing evidence for Vivado-selected candidate groups; RapidWright must not decide what is critical.
- The LLM receives evidence, not deterministic root-cause labels, action scores, heuristic scores, or recommended actions.
- The old flat feature vector has been removed. Do not revive legacy flat fields or schemas to avoid this duplicate query.
- Runtime feature snapshots are evidence-first and contain `global_context` plus `candidate_path_group_snapshot`.
- Candidate path groups remain first-class objects ordered by current criticality and identified by stable `pg_...` IDs derived from canonical selectors.
- `current_most_critical_group_id` is the only special candidate marker.
- Cross-group context remains reference-to-other from `current_most_critical_group_id`; do not create an all-vs-all matrix here.
- Keep Vivado congestion evidence separate from RapidWright route-pressure evidence.
- Use `net_delay_percent`, not old `route_delay_percent` or flat delay-fraction fields.
- Do not expose legacy flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, `pathology_confidence`, `net_delay_fraction_top20_mean`, or `logic_delay_fraction_top20_mean`.
- Do not send full netlists, full PIP dumps, all constraints, all paths, or all high-fanout nets.

The runtime feature object must remain shaped around:

```json
{
  "schema_version": "llm_physopt_feature_snapshot_v2",
  "benchmark_id": "example",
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

If you add runtime measurement source metadata for this prompt, prefer placing it under an existing evidence object such as `global_context.critical_sample_distribution`, because that subobject already describes the Vivado critical sample and is LLM-facing. If you add a new top-level field, update the relevant schema and contract validation. Keep the metadata compact.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, persistent sessions, checkpoint ownership, schema/config discipline, benchmark expectations, and code hygiene rules.
- `docs/feature_extraction_reimplementation/runtime_opt_context.md`: Prompt 1 boundary plus adjacent runtime-opt issues that must stay out of scope.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, Vivado authority for timing, RapidWright authority for physical evidence, candidate group contracts, and do/do-not list.
- `src/fpl26_agent/runtime/measurement.py`: current duplicate query, `CurrentMeasurement`, `worker_features`, and runtime evidence extraction call.
- `src/fpl26_agent/features/extraction.py`: `FeatureEvidenceExtractionResult`, `EvidenceFeatureSnapshot`, and the `vivado_critical_path_export` returned by `extract_feature_evidence(...)`.
- `src/fpl26_agent/features/vivado_timing.py`: `VivadoCriticalPathRecord`, `VivadoCriticalPathExport`, `export_vivado_critical_paths(...)`, and parser fields available for deriving compatibility critical-path objects.
- `src/fpl26_agent/metrics/contest_clock.py`: `ContestClockMetrics`, `ContestCriticalPath`, `contest_fmax_mhz` validation, and legacy parser shape.
- `src/fpl26_agent/features/global_context.py`: `baseline_timing`, `critical_sample_distribution`, and where runtime source metadata can be made visible to the LLM.
- `src/fpl26_agent/runtime/loop.py`: how measurements feed planning, action execution, promotion, and previous attempts.
- `tools/feature_extraction/feature_extraction_benchmark.py`: runtime measurement smoke mode and `runtime_measurement_summary.json`.
- `tools/feature_extraction/README.md`: focused benchmark command and artifact family.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/actions/base.py` and `src/fpl26_agent/recipes/base.py`: if you need to preserve or narrow the `critical_paths` compatibility surface passed to actions/recipes.
- `src/fpl26_agent/controller.py`: baseline measurement wrapper if its result model needs source metadata.
- `tools/benchmark/tool_tracing.py`: only if you need tracing support to prove the legacy Vivado query no longer runs in runtime measurement.
- `tests/unit/test_measurement.py`: focused measurement tests that currently expect the duplicate query.
- `tests/unit/test_runtime_loop_fake.py`: only if measurement/result shape changes affect loop tests.
- `schemas/global_context.schema.json`: only if you add or require new LLM-facing source metadata.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

This prompt should mostly reuse existing Vivado timing evidence and should not require new Vivado or RapidWright APIs.

Before changing any Vivado command behavior, verify the exact behavior locally and, where useful, externally. Use local docs first:

- `docs/api_refs/vivado/timing_reports.md`
- `docs/api_refs/vivado/method_cards/timing_path_export.md`
- `docs/api_refs/vivado/session_and_checkpointing.md`

You may use official documentation, installed tool help, upstream source references, API docs, tool manuals, issue trackers, examples, or other authoritative external sources whenever useful. Do not rely on memory for external APIs or tool behavior.

## Implementation Guidance

### 1. Remove The Default Legacy Critical-Path Query

Update `measure_current_best(...)` so the default runtime measurement path does not call:

- `vivado_session.query_contest_clock_and_critical_paths(...)`
- `vivado_session.query_contest_critical_paths(...)`
- `vivado_session.query_contest_clock_critical_paths_and_diversity(...)`
- `vivado_session.query_contest_critical_paths_with_diversity(...)`

Do not delete those `VivadoSession` helper methods in this prompt. They may still be useful for old tests, direct debugging, integration fixtures, or explicit legacy recipe support.

Prefer this data flow:

1. Build the `FeatureEvidenceExtractionConfig`.
2. Call `extract_feature_evidence(...)` once.
3. Use `feature_result.vivado_critical_path_export` and `feature_result.feature_snapshot.global_context` to populate runtime measurement compatibility fields.
4. Run or preserve the existing fast legality gate.
5. Return `CurrentMeasurement` with evidence-first `feature_snapshot`, `feature_extraction_result`, and explicit source metadata in `worker_features`.

If you keep a separate `query_contest_clock(...)` call for metrics, make sure the implementation still removes the duplicate critical-path query and document why that remaining single-path timing query is needed. A stronger implementation may derive `ContestClockMetrics` from `global_context.baseline_timing` using the contest Fmax formula, but only do that if the available fields are authoritative enough and the result matches existing expectations.

### 2. Preserve Runtime Metrics Correctly

`CurrentMeasurement.metrics` is used by planning, promotion summaries, benchmark summaries, and candidate records. It must remain finite and contest-clock-specific.

If deriving metrics from evidence:

- Use `global_context.baseline_timing.clock_period_ns`.
- Use `global_context.baseline_timing.setup.wns_ns`.
- Compute `fmax_mhz` with the same contest formula used by `fpl26_agent.utils.timing_math.contest_fmax_mhz`.
- Set `clock_name` and `path_group` consistently with the target contest clock.
- Validate that required fields are present, finite, and positive where appropriate.

Do not silently substitute zero, `None`, or fake TNS/WNS values when evidence is missing. Fail with an actionable error.

### 3. Preserve Or Narrow Legacy Critical-Path Compatibility

Some older action/recipe surfaces still accept `critical_paths`. Do not reintroduce an eager legacy Vivado query just for them.

Preferred compatibility path:

- Add a small converter from `VivadoCriticalPathExport.paths` to `ContestCriticalPath` objects.
- Map fields directly:
  - `path_rank` -> `path_index`
  - `slack_ns`, `requirement_ns`, `datapath_delay_ns`, `net_delay_ns`, `logic_delay_ns`, `logic_levels`
  - `original_vivado_clock_group` -> `group`
  - `timing_startpoint_pin` -> `startpoint_pin`
  - `timing_endpoint_pin` -> `endpoint_pin`
  - `ordered_pins`, `ordered_cells`, `ordered_nets`
  - `net_source_pins`, `net_sink_pins`
- Validate alignment of nets/source pins/sink pins the same way the legacy parser does.
- Preserve bounded/truncation metadata from the evidence export. If the evidence export says lists were capped or a sample was bounded, make that visible in logs and in the final feature snapshot. Do not pretend the derived legacy tuple is a full uncapped path set.

If a recipe truly needs the old diversity-query semantics and cannot operate from the evidence export, add an explicit lazy/opt-in fetch path with a clear name and provenance. That path must be invoked by the recipe/action that needs it, not by default runtime measurement. If no current production action needs it, do not add the lazy fetch.

### 4. Make Source Reuse Visible

Update `worker_features`, operation logs, benchmark status, or a compact LLM-facing metadata field so a reviewer can tell:

- runtime measurement used the evidence-first feature snapshot,
- legacy flat features are not used,
- the runtime critical-path compatibility tuple was derived from `vivado_critical_path_export` or was intentionally not materialized,
- the evidence export `max_paths_requested`, `nworst_requested`, and `queried_path_count` bounded the sample,
- and no legacy contest critical-path diversity query was run in the default measurement path.

The final feature snapshot should expose bounded-source information through `global_context.critical_sample_distribution` or another schema-valid evidence object. Logs/benchmark summaries should make the same condition obvious to humans.

### 5. Keep Adjacent Optimizations Out Of Scope

Do not implement these later runtime-opt prompts here:

- rejected-attempt feature snapshot caching or previous-attempt overlay,
- parallel Vivado/RapidWright evidence collection,
- checkpoint SHA-256 identity caching,
- selector/path-group validation caching,
- removal of `report_timing` from path-group validation,
- broad recipe rewrites to make all old actions evidence-first.

You may make small compatibility edits only when they are directly required to remove the default duplicate runtime query.

## Focused Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Run or update narrow tests that directly prove this prompt. At minimum, cover:

- `measure_current_best(...)` does not call `query_contest_clock_and_critical_paths(...)` or `query_contest_critical_paths(...)` on the default path.
- `CurrentMeasurement.metrics` remains populated and finite.
- `CurrentMeasurement.critical_paths` is derived from the evidence export or is explicitly lazy/unavailable with documented diagnostics.
- `worker_features` or equivalent runtime smoke metadata records the critical-path source.
- `extract_feature_evidence(...)` is still called exactly once per measurement.
- no raw legacy flat feature fallback appears.

Example focused test command:

```powershell
python -m pytest tests\unit\test_measurement.py -q
```

If loop/result shape changes require it, run only the narrow additional tests that cover the touched behavior, for example:

```powershell
python -m pytest tests\unit\test_runtime_loop_fake.py -q
```

Run focused source checks after implementation:

```powershell
rg -n "query_contest_clock_and_critical_paths|query_contest_critical_paths|query_contest_clock_critical_paths_and_diversity|query_contest_critical_paths_with_diversity" src\fpl26_agent\runtime src\fpl26_agent\controller.py tools\feature_extraction
```

Expected result:

- No default runtime measurement or feature extraction benchmark path calls the legacy critical-path query.
- Remaining hits, if any, are explicit helper definitions, tests, debugging/tracing support, or a documented lazy/opt-in path.

Use the feature extraction benchmark as the real-tool proof. Prefer one small DCP:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\runtime_opt_prompt01_measurement_smoke --compile-worker auto --exercise-runtime-measurement
```

Use `amd_mini-isp_2025.1` only if the preferred DCP is unavailable or if a second lightweight confirmation is useful.

Inspect the output directory and artifacts. Passing behavior requires:

- `runtime_measurement_summary.json` exists.
- `final_feature_extraction.json` exists and contains `global_context` plus `candidate_path_group_snapshot`.
- `global_context.schema_version == "llm_physopt_global_context_v2"`.
- `candidate_path_group_snapshot.schema_version == "llm_physopt_candidate_path_group_snapshot_v2"`.
- The runtime measurement artifact shows evidence-first source metadata and no legacy flat feature source.
- The runtime measurement artifact or operation log shows exactly one evidence-first `export_vivado_critical_paths` operation for the measurement.
- Benchmark logs or tracing do not show a default `query_contest_clock_and_critical_paths` or `query_contest_critical_paths` call before extraction.
- `critical_sample_distribution` and/or related source metadata makes bounded sample size visible to the LLM.
- Candidate groups still contain stable `pg_...` IDs and evidence-first fields.
- No emitted feature artifact contains old flat primary fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, `pathology_confidence`, `net_delay_fraction_top20_mean`, or `logic_delay_fraction_top20_mean`.

A regression includes:

- runtime measurement still calling the legacy contest critical-path query by default,
- reintroducing old flat feature contracts,
- silently emptying `CurrentMeasurement.critical_paths` without diagnostics,
- fake or zero timing metrics,
- evidence export running more than once per measurement because of this change,
- losing `global_context.previous_attempts`,
- losing candidate path-group IDs or selector validation evidence,
- or hiding capped/derived evidence from the final feature snapshot.

## Handling Failing Checks Or Benchmark Failures

Do not delete failing tests, checks, or benchmark validations merely to make the run pass.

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

Benchmark failures must be investigated. Do not ignore or hand-wave failures that affect runtime measurement, evidence-first extraction, Vivado timing truth, benchmark artifacts, or source/cap diagnostics.

## Completion Criteria

You may finish only after:

- the default runtime measurement path no longer runs the legacy contest critical-path query before evidence extraction,
- runtime metrics remain finite and contest-clock-specific,
- `CurrentMeasurement.critical_paths` compatibility is derived, lazy, or explicitly unavailable with diagnostics instead of silently queried,
- source/limit/derived evidence is visible in logs and in the final LLM-facing feature snapshot,
- changes are limited to files required for this prompt,
- all relevant context from `runtime_opt_context.md` and `context.md` has been respected,
- any external API or tool behavior used by the implementation has been verified,
- focused compile/checks pass,
- the lightweight feature extraction benchmark runtime measurement smoke passes on at least one small DCP,
- benchmark outputs, logs, and artifacts have been inspected for the invariants above,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, which docs/sources were used, and what remains intentionally deferred to later runtime-opt prompts.

