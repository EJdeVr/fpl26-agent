Prompt 2

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Cache Rejected-Attempt Feature Snapshots

Implement runtime-opt Prompt 2 from `docs/feature_extraction_reimplementation/runtime_opt_context.md`: avoid full feature re-extraction after rejected attempts when the official checkpoint has been restored and the only new information is `global_context.previous_attempts`.

This prompt is about the runtime optimization issue:

```text
High: Rejected attempts trigger a full feature re-extraction even when the checkpoint is unchanged.
Issue: loop.py remeasures when previous_attempt_record exists, even if the action was
rejected and the official checkpoint was restored. The expensive Vivado/RapidWright
evidence is identical except global_context.previous_attempts.
Fix: cache the checkpoint-stable feature snapshot by checkpoint identity and config; on
rejected attempts, overlay the new previous-attempt record without rerunning extraction.
```

The key rule for all scale/runtime optimization work applies here: if anything is truncated, capped, source-limited, reused from cache, overlaid instead of recomputed, lazily unavailable, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot so the LLM can know the evidence was reused or bounded. Do not silently make cached evidence look like freshly recomputed evidence.

This prompt depends on Prompts 0 through 17 and runtime-opt Prompt 1 being complete. If runtime measurement still produces the old flat feature snapshot, if `measure_current_best(...)` still performs the old eager contest critical-path query by default, if the feature extraction benchmark cannot produce `global_context` plus `candidate_path_group_snapshot`, or if physopt attempts do not produce stable-ID `previous_attempt_record` data, stop and report the prerequisite gap instead of preserving or adding a legacy fallback.

## What This Prompt Is For

The runtime loop currently does this after an action attempt:

- `run_optimizer_loop(...)` appends `result.previous_attempt_record` when the promotion gate returns one.
- It then remeasures when `result.promoted` is true or `result.previous_attempt_record is not None`.
- On a rejected physopt attempt, the promotion gate and checkpoint lifecycle restore the clean official checkpoint, so the checkpoint-stable feature evidence is the same as the pre-attempt measurement.
- The only LLM-facing difference required for the next planner iteration is that `global_context.previous_attempts` must include the new compact attempt record.

After this prompt:

- A rejected attempt that restores the same official checkpoint does not rerun expensive Vivado/RapidWright feature extraction just to add `previous_attempts`.
- Runtime keeps or constructs a checkpoint-stable feature measurement cache keyed by checkpoint identity and effective extraction configuration.
- On rejected attempts, runtime overlays the current `previous_attempt_records` onto the cached evidence-first feature snapshot.
- The overlaid feature snapshot remains schema-valid and contains the complete `global_context.previous_attempts` list.
- `CurrentMeasurement.metrics`, `critical_paths`, `fast_gate`, `feature_snapshot`, `worker_features`, and `feature_extraction_result` remain internally consistent.
- Promoted attempts still trigger a full measurement and full feature extraction on the new official checkpoint.
- If the checkpoint identity or extraction configuration changed, the cache is not reused.
- Logs/artifacts clearly distinguish `cache_hit_previous_attempt_overlay` from a fresh extraction.

This is a rejected-attempt cache/overlay seam. It is not the prompt for parallel Vivado/RapidWright extraction, checkpoint SHA caching, selector validation caching, path-group validation cleanup, or broader action/recipe rewrites.

## Relevant Architecture Context

Preserve these runtime and feature extraction requirements:

- Vivado owns timing truth, timing path ordering, setup/hold classification, legality, and promotion evidence.
- RapidWright provides physical/routing evidence for Vivado-selected candidate groups; RapidWright must not decide what Vivado considers critical.
- The promotion gate is the only path that can promote a scratch checkpoint to `official_output.dcp`.
- On rejection, dirty or stale engines must be restored to the clean official checkpoint before a cached measurement is reused.
- On promotion, official output and tool-state lifecycle are updated, and the next measurement must be taken from the promoted checkpoint.
- The LLM receives evidence, not deterministic root-cause labels, action scores, heuristic scores, or recommended actions.
- Runtime feature snapshots are evidence-first and contain `global_context` plus `candidate_path_group_snapshot`.
- Candidate path groups remain first-class objects ordered by current criticality and identified by stable `pg_...` IDs derived from canonical selectors.
- `current_most_critical_group_id` is the only special candidate marker.
- `previous_attempts` records must use stable candidate group IDs, not ranks or list positions.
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

The `previous_attempts` record shape remains:

```json
{
  "schema_version": "previous_attempt_record_v1",
  "iteration": 6,
  "target_candidate_group_ids": ["pg_13af0e919c"],
  "action": "phys_opt_design -routing_opt -path_groups {pg_13af0e919c}",
  "accepted": false,
  "global_wns_before_ns": -0.217,
  "global_wns_after_ns": -0.229,
  "global_tns_before_ns": -14.2,
  "global_tns_after_ns": -16.8,
  "per_group_result": [
    {
      "candidate_group_id": "pg_13af0e919c",
      "worst_slack_before_ns": -0.217,
      "worst_slack_after_ns": -0.192
    }
  ]
}
```

If you add cache/reuse metadata for the LLM, prefer a compact object under `global_context.analysis_scope` or another existing schema-valid field, for example a `measurement_reuse` or `feature_snapshot_cache` object. It should state whether evidence was freshly extracted or reused, the cache key basis, and the number of overlaid attempts. Keep it small and non-prescriptive.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, persistent sessions, checkpoint ownership, promotion authority, schema/config discipline, and benchmark expectations.
- `docs/feature_extraction_reimplementation/runtime_opt_context.md`: Prompt 2 boundary and adjacent runtime-opt issues that must remain out of scope.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, Vivado/RapidWright authority split, candidate group contracts, previous-attempt stable-ID expectations, and do/do-not list.
- `src/fpl26_agent/runtime/loop.py`: where previous attempt records are appended, where measurements are performed, tool-state snapshots, and promoted vs rejected handling.
- `src/fpl26_agent/runtime/measurement.py`: `CurrentMeasurement`, `feature_snapshot`, `worker_features`, and `feature_extraction_result` shape.
- `src/fpl26_agent/features/extraction.py`: immutable `EvidenceFeatureSnapshot`, `FeatureEvidenceExtractionResult`, artifacts, and operation logs.
- `src/fpl26_agent/features/global_context.py`: previous-attempt validation/normalization and global context shape.
- `src/fpl26_agent/validation/promotion_gate.py`: construction of `previous_attempt_record`, accepted boolean, and rejection cleanup behavior.
- `src/fpl26_agent/runtime/tool_state.py`: clean-best/dirty-candidate lifecycle state and restore/proote state snapshots.
- `src/fpl26_agent/types.py`: `CandidateResult.previous_attempt_record` and candidate outcome fields.
- `schemas/global_context.schema.json` and `schemas/previous_attempt_record.schema.json`: schema requirements for overlaid attempt history.
- `tools/feature_extraction/feature_extraction_benchmark.py`: current runtime/physopt smoke artifacts and any benchmark mode you extend to prove cache behavior.

Useful supporting files only if direct inspection shows they are needed:

- `tests/unit/test_runtime_loop_fake.py`: focused loop tests for promoted/rejected candidate behavior and measure-call counts.
- `tests/unit/test_measurement.py`: focused measurement tests if helper functions move into `measurement.py`.
- `tests/evidence_fixtures.py`: small evidence-first feature snapshot fixtures for overlay tests.
- `docs/runtime_loop.md`: update if the measurement/rejection flow changes.
- `docs/artifacts.md` or `docs/benchmarking.md`: update only if benchmark artifact names or retained evidence change.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

This prompt mostly changes local runtime control flow and evidence serialization. External Vivado/RapidWright research is normally not required.

If you change checkpoint/session behavior, engine restore assumptions, or any API calls to Vivado/RapidWright, verify the exact behavior before implementation. Use local docs first:

- `docs/api_refs/vivado/session_and_checkpointing.md`
- `docs/api_refs/rapidwright/checkpoint_io.md`
- `docs/api_refs/vivado/timing_reports.md`

You may use official documentation, installed tool help, upstream source references, API docs, tool manuals, issue trackers, examples, or other authoritative external sources whenever useful. Do not rely on memory for external APIs or tool behavior.

## Implementation Guidance

### 1. Define The Cache Boundary

Cache only checkpoint-stable evidence. The cache key must include enough information to prove the cached snapshot still belongs to the current measurement request:

- checkpoint identity, at least SHA-256 and byte count, and path if needed for diagnostics,
- target contest clock,
- benchmark id,
- effective `FeatureEvidenceExtractionConfig` or equivalent config dict,
- any feature extraction options that affect the evidence payload, including congestion report collection mode/path if it changes what is emitted,
- schema/producer versions if you introduce a durable cache object.

Do not include `previous_attempts` in the checkpoint-stable cache key. Those are the overlay payload. Do include them in a separate overlay identity or diagnostics object if useful.

The first measurement on a checkpoint should populate the cache. A promoted candidate should create or replace the cache entry only after the full post-promotion measurement succeeds. A rejected candidate should reuse the existing cache entry only after tool-state lifecycle confirms the official checkpoint is restored.

### 2. Overlay Previous Attempts Without Re-Extraction

Add a narrow helper that takes a cached/current `CurrentMeasurement` plus the complete current `previous_attempt_records` list and returns a new `CurrentMeasurement` with an updated evidence-first feature snapshot.

The helper must:

- deep-copy JSON-like payloads before mutating them,
- validate and normalize `previous_attempts` using the same rules as `build_global_context(...)`,
- replace `global_context.previous_attempts` with the complete list, not just append blindly,
- keep `candidate_path_group_snapshot` unchanged for a rejected unchanged checkpoint,
- keep metrics, fast gate, checkpoint identity, benchmark id, contest clock, and derived critical-path compatibility data unchanged,
- update `worker_features` or operation logs to show the snapshot was reused and previous attempts were overlaid,
- update `feature_extraction_result.feature_snapshot` and relevant artifacts, especially `global_context.json` and any final feature snapshot artifact if present,
- preserve finite JSON validation and schema versions,
- avoid mutating the cached base object in place.

If existing validation helpers are private, either expose a small public normalizer in the owning module or create a local helper with equivalent coverage. Do not duplicate a weak partial validator that accepts malformed previous-attempt records.

### 3. Integrate With The Runtime Loop

Update `run_optimizer_loop(...)` so behavior is outcome-aware:

- On promotion, always perform a full remeasurement on the promoted official checkpoint.
- On rejection with a valid `previous_attempt_record`, if the feature checkpoint identity equals the cached/current measurement checkpoint identity and tool state is clean-best, use the overlay helper instead of `measure_fn(...)`.
- On rejection without a `previous_attempt_record`, do not remeasure just for history. Keep the current measurement unless another correctness condition requires remeasurement.
- If cache validation fails, fail closed or perform a full measurement only when the checkpoint identity and tool-state lifecycle prove the design is safe to measure. Do not silently ignore the failed cache invariant.
- Record a tool-state/planner/runtime trace entry such as `after_attempt_history_cache_overlay` so artifacts show why extraction did not rerun.

Do not add action-specific logic outside the existing action/promotion boundaries. The loop may own the cache/overlay decision because it owns measurement and previous-attempt history.

### 4. Preserve Planner And LLM Semantics

The next `PlanningRequest` must see:

- the same candidate groups for the unchanged checkpoint,
- `global_context.previous_attempts` with the rejected attempt included,
- stable `target_candidate_group_ids`,
- unchanged metrics for the official current best,
- no old flat feature fields,
- no deterministic root-cause labels or recommended actions.

Make the cache/reuse status visible to the LLM in the final feature snapshot. Suggested compact metadata:

```json
"measurement_reuse": {
  "feature_evidence_source": "checkpoint_stable_cache",
  "reused_checkpoint_sha256": "abc...",
  "previous_attempt_overlay_count": 1,
  "fresh_extraction_required": false,
  "reason": "rejected_attempt_restored_clean_best"
}
```

The exact location and field name are up to the implementation, but it must be schema-valid, compact, and present in `measurement.feature_snapshot.to_dict()`.

### 5. Preserve Artifacts And Diagnostics

When cache overlay is used, artifacts should make the behavior obvious:

- runtime result/tool-state snapshots should include a cache-overlay label or trace record,
- `worker_features.operation_log` should include an explicit cache/overlay operation,
- benchmark summaries should distinguish `fresh_extraction` from `cache_overlay`,
- `final_feature_extraction.json`, `runtime_measurement_summary.json`, or any new smoke artifact should show the final `previous_attempts` list and cache reuse metadata.

Do not write large duplicate reports just to document the cache hit. Compact diagnostics are enough.

### 6. Keep Adjacent Optimizations Out Of Scope

Do not implement these later runtime-opt prompts here:

- parallel Vivado/RapidWright evidence collection,
- checkpoint SHA-256 verification caching,
- selector/path-group validation caching,
- removal of `report_timing` from path-group validation,
- Java worker identity caching,
- broad action/recipe behavior changes.

Do not weaken promotion/rejection checkpoint discipline to make caching easier. The cache is valid only because the checkpoint identity and tool-state lifecycle prove the design is unchanged.

## Focused Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Run or update narrow tests that directly prove this prompt. At minimum, cover:

- a rejected candidate with a valid `previous_attempt_record` does not call `measure_fn(...)` a second time,
- the final `feature_snapshot.global_context.previous_attempts` includes the rejected attempt,
- the final metrics/checkpoint identity remain those of the restored official checkpoint,
- a promoted candidate still calls `measure_fn(...)` again,
- cache key mismatch triggers full measurement or an explicit fail-closed error,
- the cached base snapshot is not mutated in place,
- malformed previous-attempt records are rejected,
- cache/reuse metadata appears in the final feature snapshot and runtime diagnostics.

Example focused tests:

```powershell
python -m pytest tests\unit\test_runtime_loop_fake.py -q
python -m pytest tests\unit\test_measurement.py -q
```

Run focused source checks after implementation:

```powershell
rg -n "after_attempt_history_remeasurement|after_attempt_history_cache|cache_overlay|previous_attempts" src\fpl26_agent\runtime tools\feature_extraction tests\unit\test_runtime_loop_fake.py
```

Expected result:

- rejected-attempt history uses a cache/overlay path,
- promoted candidates still use fresh remeasurement,
- remaining `after_attempt_history_remeasurement` wording, if any, is intentionally updated or documented.

Use the feature extraction benchmark as the real-tool proof. Prefer one small DCP:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\runtime_opt_prompt02_rejected_cache_smoke --compile-worker auto --exercise-physopt-integration --physopt-action physopt.runtime
```

If the existing benchmark cannot deterministically exercise a rejected physopt result, add a narrow benchmark smoke mode that proves the cache overlay with a real initial feature extraction and a valid stable-ID previous-attempt record. Keep it single-DCP and single-iteration. Do not fake feature evidence or bypass schema validation. If the physopt attempt promotes on the selected DCP, the benchmark should still prove that promoted attempts remeasure and should clearly state that the rejected cache path was covered by focused unit checks.

Inspect the benchmark output directory and artifacts. Passing behavior requires:

- the initial feature snapshot contains `global_context` and `candidate_path_group_snapshot`,
- the selected attempt produces or validates a `previous_attempt_record` with stable `target_candidate_group_ids`,
- when the attempt is rejected and the checkpoint identity is unchanged, no second full feature extraction occurs,
- `global_context.previous_attempts` in the next/final feature snapshot contains the rejected attempt,
- cache/reuse metadata is present in the final LLM-facing snapshot,
- `worker_features` or benchmark diagnostics show cache overlay rather than fresh extraction for rejected unchanged checkpoints,
- promoted attempts, if they occur, still run full post-promotion measurement,
- tool-state artifacts show clean-best restoration after rejection,
- no raw stale candidate evidence is exposed as the current-best snapshot,
- no old flat feature fields appear in emitted feature artifacts.

A regression includes:

- rerunning Vivado/RapidWright feature extraction after a rejected unchanged-checkpoint attempt,
- reusing cached evidence after a promoted attempt,
- reusing cached evidence when checkpoint identity or effective config changed,
- mutating the cached base snapshot in place,
- appending duplicate or malformed previous-attempt records,
- losing candidate group IDs or previous-attempt stable IDs,
- hiding cache reuse from logs and the final feature snapshot,
- leaving Vivado or RapidWright sessions pointed at the rejected candidate,
- or reintroducing old flat feature fields.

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

Benchmark failures must be investigated. Do not ignore or hand-wave failures that affect checkpoint identity, rejected-attempt restore, cache validity, previous-attempt overlay, schema validation, or final feature artifacts.

## Completion Criteria

You may finish only after:

- rejected unchanged-checkpoint attempts overlay `previous_attempts` without full feature re-extraction,
- promoted attempts still trigger full remeasurement on the promoted checkpoint,
- cache keys include checkpoint identity and effective extraction configuration,
- cache reuse is visible in logs/artifacts and in the final LLM-facing feature snapshot,
- previous-attempt records remain schema-valid and stable-ID based,
- cached base snapshots are not mutated in place,
- changes are limited to files required for this prompt,
- all relevant context from `runtime_opt_context.md` and `context.md` has been respected,
- any external API or tool behavior used by the implementation has been verified,
- focused compile/checks pass,
- the lightweight feature extraction benchmark smoke passes on at least one small DCP,
- benchmark outputs, logs, and artifacts have been inspected for the invariants above,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, which docs/sources were used, and what remains intentionally deferred to later runtime-opt prompts.

