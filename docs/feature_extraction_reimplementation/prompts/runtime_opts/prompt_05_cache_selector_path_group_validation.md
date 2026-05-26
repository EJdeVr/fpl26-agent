Prompt 5

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Cache Selector And Path-Group Validation Within Extraction

Implement runtime-opt Prompt 5 from `docs/feature_extraction_reimplementation/runtime_opt_context.md`: add an extraction-local validation cache so unchanged candidate selectors and generated Vivado path groups are not revalidated multiple times during one evidence-first feature extraction.

This prompt is about the runtime optimization issue:

```text
Medium-High: Selector/path-group validation repeats work by selector instead of caching by canonical selector hash.
Issue: selector validation, generated group validation, and branch-split replacement can validate
unchanged groups multiple times in extraction.py (line 209) and extraction.py (line 338).
Why: Vivado pin resolution and timing queries dominate Python overhead.
Fix: introduce an extraction-local validation cache keyed by canonical selector hash plus
validation limits, and only validate new or changed split groups.
```

The key rule for all scale/runtime optimization work applies here: if anything is truncated, capped, source-limited, reused from cache, verified by a prior validation instead of a fresh Vivado query, lazily unavailable, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot so the LLM can know the evidence was reused or bounded. Do not silently make a cached selector or path-group validation look like a fresh Vivado query.

This prompt depends on Prompts 0 through 17 and runtime-opt Prompts 1 through 4 being complete. If runtime measurement still produces the old flat feature snapshot, if runtime measurement still performs the old eager contest critical-path query by default, if rejected-attempt history still forces full re-extraction on unchanged checkpoints, if Vivado/RapidWright evidence collection is still fully serialized, if checkpoint identity verification still rehashes unchanged DCPs on repeated feature requests, or if the feature extraction benchmark cannot produce evidence-first `global_context` plus `candidate_path_group_snapshot`, stop and report the prerequisite gap instead of preserving or adding a legacy fallback.

## What This Prompt Is For

The extractor currently validates candidate groups in several phases:

- Initial candidate groups are built from the Vivado critical-path export.
- `src/fpl26_agent/features/extraction.py` calls `validate_candidate_selectors(...)` to run capped Vivado `get_timing_paths` setup/hold queries for each emitted selector.
- It then calls `validate_vivado_path_groups(...)` to create temporary `group_path` objects, check Vivado path-group presence, run timing for those groups, and clean them up.
- Branch splitting can propose child groups, validate those child selectors, validate generated path groups for selector-valid children, and then replace parents with accepted children.
- If branch-split replacement changes the final emitted group set, `extraction.py` validates the final snapshot again, including groups that may already have valid selector and path-group evidence from an earlier phase.

After this prompt:

- A single `extract_feature_evidence(...)` call owns an extraction-local validation cache.
- Selector validation is keyed by canonical selector identity plus validation limits and validation implementation/source version.
- Generated path-group validation is keyed by canonical selector identity plus path-group validation limits and validation implementation/source version.
- Unchanged selectors reuse prior validation results within the same extraction instead of re-running Vivado pin resolution and timing queries.
- New or changed branch-split selectors are validated normally.
- The returned validation exports remain ordered and complete for the snapshot being materialized, even when some entries are cache hits.
- Cache hits do not recreate temporary Vivado path groups.
- Cache misses still use Vivado as the authority and preserve current validation semantics.
- Per-selector and per-path-group validation summaries, operation logs, benchmark artifacts, and the final LLM-facing feature snapshot clearly indicate cache hits, cache misses, limits, and truncation state.

This is an extraction-local validation cache seam. It is not the prompt for removing `report_timing -group` from path-group validation, changing selector semantics, changing branch-splitting heuristics, adding persistent cross-run caches, skipping Vivado validation entirely, or broadening path-group validation into a generic Tcl runner.

## Relevant Architecture Context

Preserve these feature extraction requirements:

- Vivado owns timing truth, timing path ordering, setup/hold classification, pin resolution, `group_path` definition, generated path-group validation, and path-group cleanup behavior.
- RapidWright provides physical/routing evidence only; it must not decide what Vivado considers critical or legal.
- The LLM receives evidence, not deterministic root-cause labels, action scores, heuristic scores, or recommended actions.
- Runtime feature snapshots are evidence-first and contain `global_context` plus `candidate_path_group_snapshot`.
- Candidate path groups remain first-class objects ordered by current criticality and identified by stable `pg_...` IDs derived from canonical selectors.
- A stable candidate group ID is `pg_` plus the SHA-256 prefix of canonical selector JSON.
- `generated_vivado_path_group_name` must equal `candidate_group_id`.
- `current_most_critical_group_id` is the only special candidate marker.
- Cross-group context is computed only after final enriched candidate groups are known.
- Keep Vivado congestion evidence separate from RapidWright route-pressure evidence.
- Use `net_delay_percent`, not old `route_delay_percent` or flat delay-fraction fields.
- Do not expose legacy flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, `pathology_confidence`, `net_delay_fraction_top20_mean`, or `logic_delay_fraction_top20_mean`.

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

Each candidate selector remains shaped around:

```json
{
  "selector_schema_version": "candidate_path_selector_v1",
  "target_clock": "clk_fpl26contest",
  "group_kind": "endpoint_cluster",
  "timing_startpoint_pin": "u_top/u0/src_reg/C",
  "first_data_source_pin": "u_top/u0/src_reg/Q",
  "through_data_pins": ["u_top/u_mid/mux_i_12/I1"],
  "timing_endpoint_pins": ["u_top/u1/dst_reg/D"],
  "selector_policy": "setup_same_clock_exact_pins",
  "canonical_selector_json_sha256_prefix": "13af0e919c",
  "generated_group_path_tcl": null,
  "validation": {},
  "path_group_validation": {}
}
```

Important nuance: some validation result fields are group-context overlays, not selector-intrinsic evidence. For example, `absolute_worst_path_rank_in_selector` is meaningful only when the current materialized group contains the current absolute worst path. Do not reuse a stale context-specific overlay from the cache if the same selector is materialized in a different context. Either include the relevant context in the cache key or store raw validation evidence separately and materialize context-specific fields when building each export/result.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, persistent session expectations, checkpoint ownership, schema/config discipline, and benchmark/testing boundaries.
- `docs/feature_extraction_reimplementation/runtime_opt_context.md`: Prompt 5 boundary and adjacent runtime-opt issues that must remain out of scope.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, candidate selector/group contracts, Vivado local validation phases, generated `group_path` validation requirements, and do/do-not list.
- `src/fpl26_agent/features/extraction.py`: current orchestration, repeated validation phases, branch-split replacement path, operation log, artifact assembly, and final bundle validation.
- `src/fpl26_agent/features/contracts.py`: `CandidatePathSelector`, canonical selector JSON, selector hash prefix, and generated group ID contract.
- `src/fpl26_agent/features/candidate_groups.py`: candidate snapshot build, branch-split child selector generation, selector-valid split filtering, and branch-split result application.
- `src/fpl26_agent/features/vivado_timing.py`: `validate_candidate_selectors(...)`, `_selector_inputs_from_snapshot(...)`, selector validation parsing, selector timing aggregation, hold summary, and truncation metadata.
- `src/fpl26_agent/features/vivado_path_groups.py`: `validate_vivado_path_groups(...)`, `build_group_path_tcl(...)`, path-group input validation, generated path-group parsing, path-group cleanup semantics, and snapshot application.
- `tcl/feature_extraction.tcl`: `fpl26_validate_candidate_selector`, `fpl26_feature_selector_timing_paths`, `fpl26_validate_generated_path_group`, temporary `group_path` creation, timing query, and cleanup flow.
- `schemas/candidate_path_selector.schema.json` and `schemas/candidate_path_group_snapshot.schema.json`: schema flexibility for cache/reuse metadata.
- `tools/feature_extraction/feature_extraction_benchmark.py`: validation status summaries, producer statuses, artifact writing, and benchmark invariants.

Useful supporting files only if direct inspection shows they are needed:

- `tests/unit/test_feature_snapshot_pipeline.py`: focused end-to-end feature snapshot pipeline checks.
- `tests/unit/test_feature_modules.py`: focused module-level feature helpers and validation shape tests.
- `tests/unit/test_feature_snapshot.py`: evidence-first snapshot shape checks.
- `tests/unit/test_vivado_session.py`: only if Tcl command execution or operation names change.
- `docs/api_refs/vivado/timing_reports.md`: Vivado timing query guidance.
- `docs/api_refs/vivado/session_and_checkpointing.md`: persistent-session and object-handle cautions.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

This prompt should mostly reuse existing Vivado Tcl procedures and Python parsing. External Vivado/RapidWright research is normally not required.

If you change any Vivado command behavior, `get_timing_paths` options, `group_path` creation/cleanup behavior, or persistent-session assumptions, verify the exact behavior before implementation. Use local docs first:

- `docs/api_refs/vivado/timing_reports.md`
- `docs/api_refs/vivado/session_and_checkpointing.md`
- `docs/api_refs/vivado/physopt.md` only for `group_path`/path-group semantics if local timing docs are insufficient.

You may use online documentation, upstream source references, official API docs, tool manuals, issue trackers, examples, or other authoritative sources whenever useful. Do not rely on memory for external APIs or tool behavior.

## Implementation Guidance

### 1. Confirm the prerequisite path

Before changing validation behavior, confirm the current production path is evidence-first:

- `measure_current_best(...)` calls `extract_feature_evidence(...)`.
- The final feature snapshot contains `global_context` and `candidate_path_group_snapshot`.
- Runtime and benchmark no longer request the old flat `FeatureSnapshot`/`FeatureResponse` contract.
- Runtime-opt Prompts 1 through 4 have not left a TODO or fallback that would require legacy feature extraction.

If these prerequisites are not true, stop and report the gap.

### 2. Define an extraction-local validation cache

Introduce a cache object local to one `extract_feature_evidence(...)` call. Do not make it process-global, cross-run, cross-checkpoint, or persistent on disk.

The cache key must include at least:

- validation kind, for example `selector_validation_v1` or `path_group_validation_v1`,
- canonical selector JSON SHA-256 prefix or full canonical selector JSON digest,
- target clock,
- selector schema version,
- selector policy,
- validation limits: `max_paths` and `nworst`,
- validation source/procedure version or a compact implementation key that changes if the Tcl/Python validation contract changes.

The cache must validate that:

- `candidate_group_id` matches `candidate_group_id_for_selector(selector)`,
- `generated_vivado_path_group_name == candidate_group_id`,
- `canonical_selector_json_sha256_prefix` matches the canonical selector,
- duplicate candidate group IDs in one snapshot are rejected or handled deterministically,
- target clock and limits match exactly before reuse,
- cached results are deep-copied before materialization so later code cannot mutate the cache.

Do not include rank or list position in the durable cache key. Rank is not selector identity.

### 3. Cache selector validation correctly

Update the selector validation flow so only cache misses call Vivado.

Recommended direction:

1. Extract selector inputs from the requested snapshot.
2. Partition inputs into cache hits and cache misses using the canonical selector key plus limits.
3. Call the existing Vivado Tcl selector validation only for cache misses.
4. Store successful and failed validation results in the cache, including diagnostics. Failed validations are also evidence and may be reused within the same extraction for the same selector and limits.
5. Materialize a `SelectorValidationExport` in the same order and completeness expected by the caller.
6. Add per-result metadata showing whether each result was `fresh_vivado_query` or `extraction_local_cache_hit`.

Preserve current selector validation semantics:

- setup paths are queried with Vivado `get_timing_paths`,
- hold summary is collected with the same selector,
- `queried_path_count <= max_paths`,
- `truncated_by_cap` is true exactly when `queried_path_count == max_paths`,
- no empty or failed selector is silently treated as valid,
- timing aggregates remain finite and schema-valid.

If a cached raw validation result is reused for a group that currently contains the absolute worst path, materialize any absolute-worst overlay consistently for the current group context. Do not let an earlier non-worst cache entry hide that fact.

### 4. Cache generated path-group validation correctly

Update generated path-group validation so unchanged selectors do not recreate temporary path groups.

Recommended direction:

1. Extract path-group inputs from the requested snapshot after selector validation has been applied.
2. Partition inputs into cache hits and cache misses using the canonical selector key plus path-group limits.
3. Call the existing Vivado generated path-group validation only for cache misses.
4. Store both successful and failed path-group validation results, including cleanup diagnostics.
5. Materialize a `VivadoPathGroupValidationExport` in the same order and completeness expected by the caller.
6. Add per-result metadata showing whether Vivado actually created/queried/cleaned the path group in this phase or whether the result was reused from the extraction-local cache.

Preserve current path-group validation semantics:

- `group_path` creation and cleanup are Vivado-owned for cache misses,
- `generated_vivado_path_group_name` equals `candidate_group_id`,
- the current most-critical group must still fail closed if path-group validation is not ready,
- cleanup failures remain hard failures,
- cache hits must not create or clean up groups again,
- `generated_group_path_tcl` is only exposed when the cached or fresh validation proves the generated group is usable,
- cached path-group results must make it clear that `created`, `report_timing_group_succeeded`, and path count fields describe the original validation event, not a fresh query in the current phase.

Do not implement runtime-opt Prompt 6 here. Keep the existing `report_timing -group` validation behavior unless the code already changed in a prior prompt.

### 5. Integrate cache with branch splitting

The branch-split path is the main reason this prompt exists.

Update `extract_feature_evidence(...)` so the same validation cache is reused across:

- initial candidate selector validation,
- initial generated path-group validation,
- branch-split child selector validation,
- branch-split child generated path-group validation,
- final candidate selector validation after replacement,
- final generated path-group validation after replacement.

Only new or changed branch-split selectors should become Vivado validation misses. Parent groups that remain in the final snapshot, accepted child groups already validated during split filtering, and unchanged final groups should be cache hits.

Make sure the final exported `selector_validation_export` and `path_group_validation_export` still describe the final emitted candidate snapshot. Intermediate branch-split validation artifacts may be recorded in branch diagnostics or operation logs, but the primary final artifacts must remain about the final snapshot.

### 6. Make cache behavior visible

Add compact metadata visible in both artifacts/logs and the final feature snapshot.

Suggested places:

- per selector: `selector.validation.validation_cache` with fields such as `cache_hit`, `cache_key`, `fresh_vivado_query`, `source_phase`, `max_paths_requested`, and `nworst_requested`,
- per selector path group: `selector.path_group_validation.validation_cache` with equivalent fields,
- global compact summary: `global_context.analysis_scope.validation_cache` or another schema-valid location,
- `FeatureEvidenceExtractionResult.operation_log`: entries for cache hits/misses and validation calls,
- benchmark producer statuses: hit/miss/query counts for selector and path-group validation.

The final LLM-facing snapshot must make the following visible:

- whether selector validation was fresh or reused for each candidate,
- whether generated path-group validation was fresh or reused for each candidate,
- validation limits and any `truncated_by_cap` status,
- total cache hit/miss counts or equivalent summary,
- any degraded, failed, capped, or not-fully-computed validation state.

Do not dump raw Vivado report text, full timing paths beyond existing caps, all pins/nets, or large debug logs into the LLM-facing snapshot. Large diagnostics belong in artifacts.

### 7. Preserve determinism and compatibility

Preserve:

- stable candidate group ordering,
- stable `pg_...` IDs,
- current schema versions unless a schema change is necessary,
- finite JSON numbers only,
- existing artifact filenames,
- current benchmark CLI style,
- Vivado authority for all validation facts,
- final snapshot validation in `_validate_evidence_bundle(...)`.

If you add fields to dataclass `to_dict()` payloads, keep them JSON-friendly, deterministic, and backward-compatible with existing schema `additionalProperties` behavior.

## Likely Files To Change

Likely implementation files:

- `src/fpl26_agent/features/extraction.py`: create and pass the extraction-local validation cache across validation phases; operation log and global summary metadata.
- `src/fpl26_agent/features/vivado_timing.py`: selector validation cache helpers, result materialization, cache metadata, and cache-aware validation wrapper.
- `src/fpl26_agent/features/vivado_path_groups.py`: path-group validation cache helpers, result materialization, cache metadata, and cache-aware validation wrapper.
- `src/fpl26_agent/features/candidate_groups.py`: only if branch-split application needs to preserve or surface cache metadata.
- `src/fpl26_agent/features/contracts.py`: only if a shared canonical selector cache-key helper belongs there.
- `tools/feature_extraction/feature_extraction_benchmark.py`: validation cache diagnostics and invariant checks.
- Narrow unit tests under `tests/unit/` for selector/path-group cache behavior and extraction pipeline integration.

Avoid editing unrelated actions, recipes, planners, Java worker code, checkpoint lifecycle code, broad benchmark harnesses, or historical docs.

## Focused Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite just to satisfy this prompt.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Add or update narrow checks that directly prove this prompt:

- duplicate or repeated canonical selectors are validated by Vivado once per extraction/local cache key,
- final validation after branch-split replacement reuses parent or accepted-child validation where selectors are unchanged,
- new branch-split selectors are cache misses and are validated normally,
- cache keys include validation limits, so changing `max_paths` or `nworst` forces a fresh query,
- cache keys include validation kind, so selector validation and path-group validation cannot collide,
- cache hits are deep-copied and cannot mutate cached source results,
- context-specific fields such as absolute-worst markers are materialized correctly on cache hits,
- per-candidate and global cache metadata appears in the final feature snapshot,
- cached failed validations remain failed and are not silently converted to valid evidence,
- no old flat feature fields appear.

Suggested focused tests, adapted to the actual test files you add or update:

```powershell
python -m pytest tests\unit\test_feature_modules.py tests\unit\test_feature_snapshot_pipeline.py -q
```

If snapshot contract helpers change, run:

```powershell
python -m pytest tests\unit\test_feature_snapshot.py -q
```

Run focused source checks after implementation:

```powershell
rg -n "validation_cache|cache_hit|fresh_vivado_query|validate_candidate_selectors|validate_vivado_path_groups|validate_branch_split|validate_final" src\fpl26_agent\features tools\feature_extraction tests\unit
```

Expected result:

- extraction uses one validation cache across initial, branch-split, and final validation phases,
- cache metadata is emitted in final evidence/artifacts,
- remaining direct validation calls are cache-aware or intentionally low-level helpers.

Use the feature extraction benchmark as the real-tool proof. Prefer one small DCP:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\runtime_opt_prompt05_validation_cache_smoke --compile-worker auto --exercise-runtime-measurement
```

Use `amd_mini-isp_2025.1` instead if the preferred DCP is unavailable or if one additional small confirmation is useful.

Inspect the output directory and artifacts. Passing behavior requires:

- `final_feature_extraction.json` exists and contains evidence-first `global_context` plus `candidate_path_group_snapshot`.
- Candidate groups still contain stable `pg_...` IDs and validated selector/path-group evidence.
- `global_context.analysis_scope` or an equivalent schema-valid location contains validation cache summary metadata.
- Every emitted candidate selector shows whether selector validation was fresh or reused and includes the validation limits.
- Every emitted candidate selector shows whether generated path-group validation was fresh or reused and includes the validation limits.
- Any selector whose `queried_path_count` hit the cap still exposes `truncated_by_cap`.
- Operation logs or benchmark producer statuses show selector/path-group cache hit and miss counts.
- If branch splitting produced replacements, final validation does not repeat Vivado validation for unchanged parent or already accepted child selectors.
- If branch splitting produced no replacements, the cache summary still shows correct miss/hit behavior and does not fabricate hits.
- Cache hits do not produce extra temporary Vivado path groups.
- No old flat primary fields appear in emitted feature artifacts.

A regression includes:

- validating the same canonical selector multiple times with identical limits during one extraction,
- keying cache by rank, list index, or mutable display order,
- reusing cached validation across different limits or validation kinds,
- hiding cache reuse from the final feature snapshot,
- treating cached failed validation as successful,
- dropping path-group cleanup failures,
- accumulating temporary path groups because cache misses/cleanup are mishandled,
- losing `current_most_critical_group_id` validation safety,
- removing `report_timing -group` behavior in this prompt,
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

Benchmark failures must be investigated. Do not ignore failures that affect selector validation, path-group validation, branch-split replacement, Vivado authority, path-group cleanup, schema validity, final feature artifacts, or cache/reuse diagnostics.

## Completion Criteria

You may finish only after:

- extraction-local selector validation caching avoids repeated Vivado selector queries for unchanged canonical selectors and identical limits,
- extraction-local generated path-group validation caching avoids repeated temporary `group_path` validation for unchanged canonical selectors and identical limits,
- new or changed branch-split selectors still run fresh Vivado validation,
- final validation exports describe the final emitted snapshot and remain complete,
- cache hits, misses, limits, truncation, failed validation, and reuse source are visible in logs/artifacts and in the final LLM-facing feature snapshot,
- Vivado remains the authority for all fresh validation facts,
- path-group cleanup semantics and current-most-critical fail-closed behavior remain intact,
- changes are limited to files required for this prompt,
- all relevant context from `runtime_opt_context.md` and `context.md` has been respected,
- any external API/tool behavior touched by the implementation has been verified against local docs or authoritative docs,
- focused compile checks pass,
- focused unit checks for validation caching and branch-split integration pass,
- the lightweight feature extraction benchmark passes on at least one small DCP,
- benchmark outputs, logs, and artifacts have been inspected for the invariants above,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, which docs/sources were used, and what remains intentionally deferred to later runtime/scale optimization prompts.

## Deferred Behavior

Do not implement runtime-opt Prompt 6 path-group validation report removal here.

Do not implement persistent cross-run validation caches, shared multi-process caches, broad feature snapshot caches, planner changes, physopt changes, route editing, placement editing, Java worker changes, or generic Vivado/RapidWright command execution in this prompt.

Do not change candidate-group selection semantics, branch-splitting heuristics, Vivado critical-path export limits, or RapidWright enrichment behavior except where cache metadata must flow through final evidence.
