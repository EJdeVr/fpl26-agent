Prompt 3

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Overlap Vivado And RapidWright Evidence Collection

Implement runtime-opt Prompt 3 from `docs/feature_extraction_reimplementation/runtime_opt_context.md`: overlap independent Vivado and RapidWright feature-extraction work so controller runtime no longer waits for all Vivado global/context reports before starting RapidWright candidate-group enrichment.

This prompt is about the runtime optimization issue:

```text
High: Vivado and RapidWright evidence collection is serialized even though the engines are separate.
Issue: extraction.py (line 232) collects global context and congestion before
extraction.py (line 246) starts RapidWright enrichment.
Why: route geometry, fanout, and route pressure can run while Vivado collects
timing/utilization/congestion/blockers.
Fix: split enrichment into congestion-independent RW work plus a later overlap
pass, start RW enrichment as a future after path-group validation, and run the
Vivado report collection while RW is busy.
```

The key rule for all scale/runtime optimization work applies here: if anything is truncated, capped, source-limited, reused from cache, overlaid instead of recomputed, lazily unavailable, computed in a degraded mode, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot so the LLM can know the evidence was reused, bounded, parallelized, or unavailable. Do not silently make partially computed or placeholder evidence look equivalent to complete evidence.

This prompt depends on Prompts 0 through 17 and runtime-opt Prompts 1 and 2 being complete. If runtime measurement still produces the old flat feature snapshot, if `measure_current_best(...)` still performs the old eager contest critical-path query by default, if rejected-attempt history still forces full re-extraction on unchanged checkpoints, or if the feature extraction benchmark cannot produce evidence-first `global_context` plus `candidate_path_group_snapshot`, stop and report the prerequisite gap instead of adding a legacy fallback.

## What This Prompt Is For

The current evidence extractor is structurally correct but serialized:

1. Vivado exports critical paths.
2. Python builds candidate path groups.
3. Vivado validates selectors and generated path groups.
4. Vivado collects global context timing/utilization and congestion.
5. Only after that, RapidWright enriches candidate groups with placement geometry, route branches, fanout, route pressure, and congestion/pressure overlap.
6. Vivado then collects candidate-group blocker evidence.

The expensive part is that RapidWright work does not depend on most Vivado global-context reports. RapidWright has its own resident worker process and can compute geometry, route branches, fanout, and RapidWright route-pressure evidence while Vivado is collecting timing summary, utilization, congestion, and candidate blocker evidence from the open design.

After this prompt:

- RapidWright candidate-group enrichment begins as soon as candidate groups have passed the Vivado selector/path-group validation needed for a stable candidate snapshot.
- Vivado-only report collection runs while the RapidWright worker is busy.
- Congestion-independent RapidWright evidence is separated from Vivado-congestion overlap.
- Vivado congestion evidence remains separate from RapidWright route-pressure evidence.
- A later overlap pass combines the already collected Vivado congestion summary with already computed RapidWright route/pressure evidence without repeating the full geometry/fanout/route-pressure scan.
- The final `global_context`, `candidate_path_group_snapshot`, `rapidwright_enrichment.json`, and `final_feature_extraction.json` remain evidence-first and schema-valid.
- Logs and final feature evidence make parallel execution and any skipped/degraded/fallback behavior explicit.

This is a runtime optimization seam. Do not change candidate-group selection semantics, do not add new LLM-facing root-cause labels or action scores, and do not alter physopt/action behavior.

## Evidence-First Context To Preserve

Vivado is the authority for timing, path groups, and post-action legality. RapidWright provides physical/routing evidence only; it must not decide what Vivado considers critical or legal.

The LLM-facing feature object must keep this top-level shape:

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

Each emitted candidate group remains a first-class object:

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

Preserve these requirements while parallelizing:

- Candidate group IDs are stable `pg_...` IDs derived from canonical selectors. Do not key runtime behavior by rank or list index.
- `current_most_critical_group_id` is the only special candidate marker.
- Cross-group context is computed only between `current_most_critical_group_id` and each other emitted group.
- Use `net_delay_percent`, not `route_delay_percent` or old flat `net_delay_fraction_top20_mean`.
- Vivado congestion evidence and RapidWright route-pressure evidence must remain separate fields.
- `derived_evidence_flags` are transparent evidence hints only.
- Do not emit deterministic root-cause labels, heuristic action scores, recommended actions, or old flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, or `pathology_confidence`.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, persistent session expectations, schema discipline, and benchmark/testing boundaries.
- `docs/feature_extraction_reimplementation/runtime_opt_context.md`: Prompt 3 boundary, plus Prompts 1, 2, 4, 5, and 6 only to understand adjacent optimization work that must remain out of scope.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first feature object shape, authority split, and do/do-not list.
- `src/fpl26_agent/features/extraction.py`: current feature-extraction orchestration, `_enrich_and_apply(...)`, blocker application, branch-splitting replacement path, operation log, and artifact assembly.
- `src/fpl26_agent/features/rapidwright_mapping.py`: RapidWright payload construction, enrichment validation, congestion/pressure overlap validation, and `apply_rapidwright_enrichment_to_snapshot(...)`.
- `src/fpl26_agent/features/global_context.py`: Vivado global-context timing/utilization collection and final `global_context` shape.
- `src/fpl26_agent/features/vivado_congestion.py`: Vivado congestion collection, parse failure behavior, and raw report artifact.
- `src/fpl26_agent/features/vivado_blockers.py`: Vivado candidate-group blocker collection, which is Vivado-only and can run while RapidWright is busy.
- `src/fpl26_agent/features/cross_group.py`: downstream consumer of RapidWright enrichment, Vivado congestion, and route-pressure IDs.
- `src/fpl26_agent/sessions/rw_worker_client.py`: current synchronous worker request protocol and timeout behavior.
- `src/fpl26_agent/sessions/vivado_session.py`: current persistent Tcl session wrapper. Treat it as single-command-at-a-time unless you explicitly add safe serialization.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`: current Java enrichment implementation, especially `mapping_only`, optional `vivado_congestion_summary`, route pressure, and `computeCongestionAndPressureOverlap(...)`.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`: only if you add or rename a worker RPC method for the lightweight overlap pass.
- `schemas/global_context.schema.json` and `schemas/candidate_path_group_snapshot.schema.json`: where visible metadata can be placed without violating current schema shape.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark entry point, artifact writing, producer-status checks, and operation/status summaries.

Useful supporting files if the direct files above show you need them:

- `src/fpl26_agent/runtime/measurement.py`: runtime entry point for production feature extraction and measurement summary.
- `tests/unit/test_feature_snapshot_pipeline.py`, `tests/unit/test_measurement.py`, and existing feature-module tests: patterns for narrow evidence-shape checks.

Keep changes narrowly scoped. If you need an additional file, make the reason explicit in the final summary.

## Documentation And API Verification

Use local docs first:

- `docs/api_refs/vivado/session_and_checkpointing.md`: persistent-session lifecycle, object-handle cautions, and single-session command discipline.
- `docs/api_refs/vivado/timing_reports.md`: timing report/query authority and object-query expectations.
- `docs/api_refs/rapidwright/checkpoint_io.md`: resident RapidWright DCP assumptions and checkpoint identity considerations.

You may use online documentation, upstream source references, official API docs, tool manuals, issue trackers, examples, or other authoritative sources whenever useful. If you touch external tool behavior, generated artifact formats, worker protocol behavior, Java concurrency behavior, Vivado Tcl session behavior, or RapidWright APIs, verify exact behavior before implementation. Do not rely on memory for external tool APIs.

## Implementation Guidance

### 1. Confirm the prerequisite path

Before changing orchestration, confirm the current production path is evidence-first:

- `measure_current_best(...)` calls `extract_feature_evidence(...)`.
- The final feature snapshot contains `global_context` and `candidate_path_group_snapshot`.
- Runtime and benchmark no longer request the old flat `FeatureSnapshot`/`FeatureResponse` contract.
- The benchmark can produce `current_most_critical_group_id` plus emitted `candidate_path_groups`.

If these prerequisites are not true, stop and report the gap.

### 2. Split the current enrichment dependency

The current `_enrich_and_apply(...)` sends `vivado_congestion_summary` into `RwWorkerClient.enrich_candidate_path_groups(...)`, and Java computes both:

- congestion-independent evidence: mapping, geometry, route branches, fanout, RapidWright route pressure,
- overlap evidence: Vivado congestion overlap plus RapidWright pressure-region overlap.

This prompt requires the full RapidWright geometry/fanout/route-pressure pass to start before Vivado global-context and congestion reports complete. Do not merely omit `vivado_congestion_summary` and leave final Vivado-overlap evidence permanently reported as `not_provided` when Vivado congestion was actually collected.

Implement a real split using one of these approaches:

- Python post-processing: have RapidWright return enough bounded route/pressure evidence to compute only the Vivado congestion overlap after `collect_vivado_congestion(...)` returns, then validate and attach the completed overlap.
- Lightweight Java overlap RPC: keep the expensive resident-design geometry/fanout/route-pressure pass as the first request, then add a small worker method that computes only congestion/pressure overlap from the already resolved group evidence and the Vivado congestion summary. Do not rerun the full candidate-group enrichment scan for this pass.
- Internal Java refactor: expose a two-stage enrichment response where the first stage is congestion-independent and the final stage adds overlap from the collected Vivado summary without rebuilding all expensive evidence.

Choose the smallest implementation that preserves correctness. If exact overlap cannot be computed without repeating full RapidWright work, stop and report the architectural gap rather than faking complete evidence or silently dropping overlap.

### 3. Start RapidWright work as a future

In `extract_feature_evidence(...)`, after selector validation and path-group validation have produced a stable candidate snapshot:

1. Build an immutable/deep-copied input payload for the congestion-independent RapidWright enrichment.
2. Start the RapidWright enrichment in a `concurrent.futures.ThreadPoolExecutor` or equivalent narrow helper.
3. While that future is running, execute Vivado-only report collection on the main thread:
   - `build_global_context(...)`,
   - `collect_vivado_congestion(...)`,
   - `collect_candidate_group_blockers(...)` when its inputs are ready.
4. Join the RapidWright future, propagate errors fail-closed, and only then merge evidence into the final snapshot.

Thread-safety constraints:

- Do not call `vivado_session.run_tcl(...)` concurrently from multiple threads. Keep Vivado commands serialized on the main thread unless you first add an explicit lock and prove the wrapper supports it.
- Do not issue multiple concurrent requests to the same `RwWorkerClient`. This prompt needs one background RapidWright request while the main thread uses Vivado; it does not need parallel RapidWright requests.
- Do not let the main thread use `rw_worker` while the future owns it.
- Always wait for or cancel futures before returning or raising. Do not leave a background worker request running after extraction failure.
- Use existing worker timeouts. Do not add an unbounded wait around `Future.result()`.

### 4. Preserve final evidence shape

After both engines finish:

- Attach `global_context.vivado_congestion_summary` from Vivado.
- Attach `global_context.rapidwright_routing_pressure_summary` from RapidWright.
- Attach `global_context.global_fanout_context` from RapidWright summaries.
- Apply RapidWright geometry, route branches, fanout, and completed `congestion_and_pressure_overlap` to each candidate group.
- Attach Vivado blockers to the snapshot and to the RapidWright enrichment report.
- Build cross-group context and derived evidence flags exactly as before.
- Validate the final `global_context` and `candidate_path_group_snapshot`.

If branch splitting replaces the emitted candidate groups, preserve correctness for the final group set too. Use the same two-stage helper for final enrichment when possible. If there is no meaningful Vivado-only work left to overlap in the replacement path, do not invent a pointless thread, but still avoid repeating expensive stages solely to add Vivado congestion overlap.

### 5. Make parallel/degraded behavior visible

Add compact metadata that is visible in both logs/artifacts and the final feature snapshot. A suitable place is `global_context.analysis_scope`, because the schema currently allows additional properties there.

The metadata should make these facts explicit without dumping large logs into the LLM-facing snapshot:

- whether parallel evidence collection was enabled,
- which RapidWright stage ran in the background,
- which Vivado stages ran while RapidWright was in flight,
- whether a later overlap pass was run,
- whether any stage was skipped, source-limited, degraded, or not fully computed,
- whether final evidence was fully computed from current Vivado/RapidWright data,
- compact stage timing or ordering evidence sufficient to prove overlap.

Also update `FeatureEvidenceExtractionResult.operation_log` or add a narrow benchmark artifact so the benchmark can verify the ordering. For example, operation entries may include `started_at_monotonic_sec`, `ended_at_monotonic_sec`, `duration_sec`, `parallel_group`, and `status`. Keep this deterministic enough for tests: do not use timestamps as semantic snapshot IDs or stable cache keys.

Do not put full raw Vivado reports, PIP dumps, full netlists, all constraints, or all high-fanout nets into the feature snapshot. Large diagnostics belong in artifacts.

### 6. Preserve determinism and compatibility

Preserve:

- stable candidate group ordering,
- stable JSON keys where existing helpers already sort keys,
- finite JSON numbers only,
- exact schema versions,
- current artifact filenames,
- current benchmark CLI style,
- existing worker protocol compatibility where possible.

If you add a worker RPC, keep it versioned/narrow and update only the Python client/server dispatch needed for this evidence split. Do not broaden the worker into a generic command runner.

## Likely Files To Change

Likely implementation files:

- `src/fpl26_agent/features/extraction.py`: main orchestration, futures, operation metadata, final evidence merge.
- `src/fpl26_agent/features/rapidwright_mapping.py`: two-stage enrichment payload/validation/apply helpers and overlap validation if needed.
- `src/fpl26_agent/sessions/rw_worker_client.py`: only if a new lightweight overlap RPC or request mode is needed.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`: only if overlap cannot be computed correctly in Python without new Java support.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`: only if you add a new worker method.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark diagnostics and invariant checks for parallel execution.
- Narrow unit tests under `tests/unit/` for the new extraction scheduling/merge behavior.

Avoid editing unrelated actions, recipes, planners, historical docs, or broad benchmark harnesses.

## Focused Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite just to satisfy this prompt.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If Java worker files changed, compile the Java worker with the repository's existing Gradle setup:

```powershell
gradle -p java\rw_worker compileJava
```

If `gradle` is unavailable, the feature extraction benchmark's `--compile-worker auto` path may be used as Java compile proof, but the final response must state what was actually run.

Add or update narrow checks that directly prove this prompt:

- a fake/sleeping RapidWright enrichment starts before Vivado global/congestion/blocker collection finishes,
- Vivado calls are not made concurrently against the same `VivadoSession`,
- no second RapidWright request is sent while the enrichment future is running,
- RapidWright future errors propagate and do not leave partial complete-looking evidence,
- the final feature snapshot contains visible parallel/degraded metadata,
- final `congestion_and_pressure_overlap` is complete when Vivado congestion was collected,
- final evidence remains schema-valid and finite.

Suggested focused tests, adapted to the actual tests you add or update:

```powershell
python -m pytest tests\unit\test_feature_snapshot_pipeline.py -q
python -m pytest tests\unit\test_measurement.py -q
```

If you add a dedicated scheduler test file, run that file directly rather than a broad suite.

Run a single-DCP feature extraction benchmark:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\runtime_opt_prompt03_parallel_evidence_smoke --compile-worker auto --exercise-runtime-measurement
```

Use `amd_mini-isp_2025.1` instead if `vexriscv_re-place_2025.1` is unavailable or if you need one additional small confirmation.

Inspect the output directory and logs. Passing behavior requires:

- `final_feature_extraction.json` exists and contains evidence-first `global_context` plus `candidate_path_group_snapshot`.
- `global_context.analysis_scope` or an equivalent LLM-visible compact field says parallel evidence collection was used and names any degraded or not-fully-computed stage.
- The operation log or benchmark artifact shows RapidWright enrichment began before at least one independent Vivado global/congestion/blocker collection stage completed.
- `vivado_congestion_summary` is still present and truthful.
- `rapidwright_routing_pressure_summary` is still present and distinguishes route-pressure evidence from Vivado congestion.
- Every emitted candidate group still has `geometry`, `route_branches`, `fanout`, `congestion_and_pressure_overlap`, `blockers`, and `derived_evidence_flags`.
- If Vivado congestion was collected, candidate-group Vivado overlap is not left as `reason: not_provided` or another stale placeholder.
- `cross_group_context` is still computed from the final enriched snapshot.
- Benchmark logs do not show a second full RapidWright enrichment solely to add Vivado congestion overlap.
- No old flat feature fields reappear.

A regression includes:

- serialized collection remains unchanged,
- concurrent calls are made against the same Vivado process,
- multiple simultaneous requests are sent through one `RwWorkerClient`,
- future failures are swallowed or converted into zero/empty evidence,
- complete-looking final fields are emitted after a skipped/degraded stage,
- Vivado congestion overlap is lost while Vivado congestion was available,
- final snapshot or artifacts become nondeterministic in group order or schema shape.

## Handling Failing Checks Or Benchmark Failures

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

Benchmark failures must be investigated. Do not ignore failures that affect parallel execution, worker protocol compatibility, Vivado/RapidWright authority split, schema validity, candidate group enrichment, congestion/pressure overlap, or final LLM-visible diagnostics.

## Completion Criteria

You may finish only after:

- RapidWright congestion-independent enrichment starts before independent Vivado global/congestion/blocker report collection completes.
- The final overlap pass preserves Vivado congestion overlap and RapidWright pressure overlap without rerunning full geometry/fanout/route-pressure enrichment solely for overlap.
- Final `global_context` and `candidate_path_group_snapshot` remain evidence-first and schema-valid.
- Any truncated, capped, source-limited, cached, parallelized, degraded, or not-fully-computed behavior is visible in logs/artifacts and in the final feature snapshot.
- Changes are limited to the files required for this prompt.
- Relevant context from `runtime_opt_context.md` and `context.md` has been respected.
- Any external API/tool behavior touched by the implementation has been verified against local docs or authoritative docs.
- Focused compile checks pass.
- Focused unit checks for the new scheduling/merge behavior pass.
- The lightweight feature extraction benchmark passes on at least one small DCP.
- Benchmark outputs, logs, and artifacts have been inspected for the invariants above.
- No known prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred to later runtime/scale optimization prompts.

## Deferred Behavior

Do not implement runtime-opt Prompt 4 checkpoint SHA-256 caching here.

Do not implement runtime-opt Prompt 5 selector/path-group validation caching here.

Do not implement runtime-opt Prompt 6 path-group validation report removal here.

Do not implement broad per-group parallel RapidWright enrichment, multiple worker pools, new planner behavior, physopt changes, route editing, placement editing, or generic Tcl/RapidWright command execution in this prompt.
