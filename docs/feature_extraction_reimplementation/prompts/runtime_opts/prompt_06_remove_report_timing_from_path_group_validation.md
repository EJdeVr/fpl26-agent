Prompt 6

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Remove Report Timing From Feature Path-Group Validation

Implement runtime-opt Prompt 6 from `docs/feature_extraction_reimplementation/runtime_opt_context.md`: remove the unused `report_timing -group` side effect from feature extraction generated path-group validation and validate generated groups with Vivado `get_timing_paths -group` only.

This prompt is about the runtime optimization issue:

```text
Medium-High: Path-group validation runs both report_timing and get_timing_paths.
Issue: feature_extraction.tcl (line 995) calls report_timing -group, then
feature_extraction.tcl (line 1001) calls get_timing_paths for the same group.
Why: the report text is not used for the snapshot, so this is an expensive
validation-only side effect.
Fix: validate with get_timing_paths only; reserve report generation for physopt/action
artifacts where the text is actually consumed.
```

The key rule for all scale/runtime optimization work applies here: if anything is truncated, capped, source-limited, reused from cache, validated through a cheaper query path, lazily unavailable, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot so the LLM can know the evidence was bounded, reused, or produced without full human-readable reports. Do not silently make `get_timing_paths`-only validation look like a fresh `report_timing -group` report was generated.

This prompt depends on Prompts 0 through 17 and runtime-opt Prompts 1 through 5 being complete. If runtime measurement still produces the old flat feature snapshot, if runtime measurement still performs the old eager contest critical-path query by default, if rejected-attempt history still forces full re-extraction on unchanged checkpoints, if Vivado/RapidWright evidence collection is still fully serialized, if unchanged checkpoint identity verification still rehashes repeatedly, if selector/path-group validation caching is missing, or if the feature extraction benchmark cannot produce evidence-first `global_context` plus `candidate_path_group_snapshot`, stop and report the prerequisite gap instead of preserving or adding a legacy fallback.

## What This Prompt Is For

Generated path-group validation currently performs two Vivado timing flows for each generated candidate group:

- `tcl/feature_extraction.tcl` creates a temporary `group_path -name pg_...`.
- It checks exact path-group presence with `get_path_groups`.
- It runs `report_timing -group <pg> -max_paths <N> -nworst <N>` and records only that the command succeeded.
- It then runs `get_timing_paths -group <pg> -setup -max_paths <N> -nworst <N>`, counts paths, reads `SLACK`, computes `worst_slack_ns`, and uses this structured data for the snapshot.
- It cleans up the temporary group with `group_path -default` and checks cleanup.

The `report_timing -group` text is not parsed or stored for the feature snapshot. It is useful for action artifacts, especially physopt post-run local timing reports, but it is unnecessary in feature extraction validation.

After this prompt:

- Feature extraction generated path-group validation creates and cleans up temporary `group_path` objects exactly as before.
- Feature extraction validates generated groups with `get_path_groups` plus `get_timing_paths -group` only.
- Feature extraction no longer runs `report_timing -group` during path-group validation.
- Path count, worst slack, created status, exact group count, cleanup status, timing-startpoint fallback status, and diagnostics remain available.
- Artifact/source labels and field names no longer falsely imply that `report_timing -group` ran.
- Any compatibility aliases that remain are clearly marked as deprecated aliases derived from `get_timing_paths`, not as evidence that report text was produced.
- Physopt/action artifacts remain allowed to run `report_timing -group` where the text output is actually consumed or retained.

This is a feature-extraction validation cleanup seam. It is not the prompt for changing physopt integration, removing local timing reports after physopt, changing generated selector semantics, changing validation caches, changing Vivado critical-path export, or replacing `group_path` with another grouping mechanism.

## Relevant Architecture Context

Preserve these feature extraction requirements:

- Vivado owns timing truth, timing path ordering, setup/hold classification, pin resolution, `group_path` definition, generated path-group validation, and path-group cleanup behavior.
- AMD documents `get_timing_paths` as returning timing path objects for custom reporting and analysis.
- AMD documents `group_path` as grouping paths for timing and cost-function calculations using `-from`, `-to`, and optional `-through` selectors.
- RapidWright provides physical/routing evidence only; it must not decide what Vivado considers critical or legal.
- The LLM receives evidence, not deterministic root-cause labels, action scores, heuristic scores, or recommended actions.
- Runtime feature snapshots are evidence-first and contain `global_context` plus `candidate_path_group_snapshot`.
- Candidate path groups remain first-class objects ordered by current criticality and identified by stable `pg_...` IDs derived from canonical selectors.
- `generated_vivado_path_group_name` must equal `candidate_group_id`.
- `current_most_critical_group_id` is the only special candidate marker.
- Keep Vivado congestion evidence separate from RapidWright route-pressure evidence.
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

Generated path-group validation remains per selector, compact, and LLM-visible through each candidate selector's `path_group_validation` block. The block must clearly state that the validation source is `get_timing_paths -group`, include the validation limits, and include whether the path count hit the cap if that condition is tracked.

Older feature-extraction planning context may mention `report_timing -group` as the original proof method. This prompt intentionally updates that validation proof to structured `get_timing_paths -group` because the report text is not consumed by the feature snapshot. Do not treat old prompt text as a reason to keep the duplicate report in this runtime-opt seam.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, persistent session expectations, checkpoint ownership, schema/config discipline, and benchmark/testing boundaries.
- `docs/feature_extraction_reimplementation/runtime_opt_context.md`: Prompt 6 boundary and adjacent runtime-opt issues that must remain out of scope.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, generated `group_path` contract, physopt/reporting distinction, and do/do-not list.
- `src/fpl26_agent/features/vivado_path_groups.py`: generated path-group validation source constants, result fields, parser, snapshot application, current-most-critical fail-closed behavior, and generated `group_path` Tcl construction.
- `tcl/feature_extraction.tcl`: `fpl26_begin_generated_path_group_validation`, `fpl26_validate_generated_path_group`, `report_timing -group`, `fpl26_feature_path_group_setup_paths`, and cleanup flow.
- `src/fpl26_agent/features/extraction.py`: final bundle validation checks that currently inspect `selector.path_group_validation`.
- `src/fpl26_agent/features/candidate_groups.py`: branch-split acceptance/rejection diagnostics that consume path-group validation fields.
- `src/fpl26_agent/recipes/physopt_portfolio.py`: only to preserve compatibility for action selection/selected-group validation if field names change; do not remove physopt report artifacts.
- `tools/feature_extraction/feature_extraction_benchmark.py`: path-group validation producer status, benchmark summaries, source labels, and invariant checks.
- `schemas/candidate_path_selector.schema.json` and `schemas/candidate_path_group_snapshot.schema.json`: schema flexibility for renamed or additional validation fields.

Useful supporting files only if direct inspection shows they are needed:

- `tests/evidence_fixtures.py`: fixture fields for validated candidate selectors.
- `tests/unit/test_feature_modules.py`: focused feature module checks.
- `tests/unit/test_feature_snapshot_pipeline.py`: focused end-to-end feature snapshot pipeline checks.
- `tests/unit/test_physopt_portfolio.py`: only if selected-group validation field names change.
- `tests/unit/test_vivado_session.py`: only if Tcl command wrappers or operation labels change.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

Use local docs first:

- `docs/api_refs/vivado/timing_reports.md`: project guidance says `get_timing_paths` and timing-path object properties are preferred for structured data, and `report_timing` text should be used only when human-readable detail is needed.
- `docs/api_refs/vivado/session_and_checkpointing.md`: persistent-session and object-handle cautions.
- `docs/api_refs/vivado/physopt.md`: only to preserve the distinction that physopt action artifacts may still use `report_timing -group` after mutation.

You may use online documentation, upstream source references, official API docs, tool manuals, issue trackers, examples, or other authoritative sources whenever useful. If you change any Vivado command behavior, `get_timing_paths -group` options, `group_path` cleanup behavior, artifact serialization, or field naming contracts, verify exact behavior before implementation. Do not rely on memory for external APIs or tool behavior.

## Implementation Guidance

### 1. Confirm the prerequisite path

Before changing path-group validation, confirm the current production path is evidence-first:

- `measure_current_best(...)` calls `extract_feature_evidence(...)`.
- The final feature snapshot contains `global_context` and `candidate_path_group_snapshot`.
- Runtime and benchmark no longer request the old flat `FeatureSnapshot`/`FeatureResponse` contract.
- Runtime-opt Prompts 1 through 5 have not left a TODO or fallback that would require legacy feature extraction.

If these prerequisites are not true, stop and report the gap.

### 2. Remove the unused feature-extraction report command

In `tcl/feature_extraction.tcl`, update `fpl26_validate_generated_path_group` so the feature extraction path no longer runs:

```tcl
report_timing -group $resolved_path_group -max_paths $max_paths -nworst $nworst
```

Keep the structured validation:

```tcl
set setup_paths [get_timing_paths -group $resolved_path_group -setup -max_paths $max_paths -nworst $nworst]
```

The validation must still:

- resolve selector pins,
- create the generated temporary `group_path`,
- allow the existing timing-startpoint fallback when the first data source pin cannot create the group,
- verify exactly one matching path group exists,
- query setup timing paths with the configured limits,
- fail if the generated group returns no setup timing paths,
- compute `worst_slack_ns` from timing-path object properties,
- clean up the temporary group with `group_path -default`,
- verify cleanup,
- return diagnostics for creation, query, and cleanup failures.

Do not add raw report text to feature artifacts as a replacement. The optimization is to avoid generating the unused report.

### 3. Rename misleading fields and sources

Update Python and Tcl labels so the emitted evidence accurately describes what happened.

Preferred direction:

- Change the validation source from `Vivado group_path + report_timing -group` to something like `Vivado group_path + get_timing_paths -group`.
- Change top-level query metadata from `report_timing_query` to `timing_path_query` or another accurate name.
- Change per-result fields such as `report_timing_group_succeeded` and `report_timing_path_count` to accurate fields such as `timing_path_query_succeeded` and `timing_path_count`.

If you keep legacy aliases for compatibility, they must be:

- documented as deprecated compatibility aliases,
- derived from the `get_timing_paths` result,
- not used as the primary authority in new code,
- and not allowed to make the final snapshot imply that report text was generated.

Because the artifact meaning changes, consider whether `VIVADO_PATH_GROUP_VALIDATION_SCHEMA` should be bumped from `vivado_path_group_validation_v1` to a new version. If you do not bump it, the compatibility story must be explicit and tests must prove no consumer misinterprets the fields.

### 4. Update downstream consumers narrowly

Update only consumers that directly depend on generated path-group validation fields.

Likely consumers:

- `apply_path_group_validation_to_snapshot(...)`: readiness and current-most-critical fail-closed checks.
- `_path_group_validation_summary(...)`: final selector `path_group_validation` block.
- `src/fpl26_agent/features/extraction.py`: final evidence bundle validation that requires a usable generated group path.
- `src/fpl26_agent/features/candidate_groups.py`: branch-split acceptance diagnostics and path-group result readiness.
- `src/fpl26_agent/recipes/physopt_portfolio.py`: selected candidate group validation before physopt, if it still reads the old `report_timing_*` fields.
- `tools/feature_extraction/feature_extraction_benchmark.py`: producer status, status labels, and invariant checks.
- fixtures/tests that assert old field names.

Do not update broad planner/action behavior unless a direct field rename requires it. Do not remove physopt `report_timing -group` post-run checks; those are action artifacts where the text output is intentionally consumed or retained.

### 5. Preserve validation-cache behavior from Prompt 5

Runtime-opt Prompt 5 introduced extraction-local selector/path-group validation caching. This prompt must preserve it.

If a path-group validation result is a cache hit:

- do not create a temporary `group_path`,
- do not run `report_timing -group`,
- do not run a fresh `get_timing_paths -group`,
- preserve cache-hit metadata,
- and make the final snapshot state clearly that validation was reused from the extraction-local cache.

If a path-group validation result is a cache miss:

- create the temporary `group_path`,
- query `get_timing_paths -group`,
- clean up,
- record fresh-query metadata,
- and do not generate the unused `report_timing -group` text.

### 6. Make the reduced validation path visible

Add compact metadata visible in both artifacts/logs and the final feature snapshot.

The final LLM-facing snapshot must make these facts clear:

- generated path-group validation used `get_timing_paths -group`,
- no human-readable `report_timing -group` report was generated for feature extraction validation,
- validation limits were `max_paths` and `nworst`,
- path counts and cap/truncation state are visible if tracked,
- cache hits from Prompt 5 remain visible,
- failures or unavailable validation are explicit and not silently defaulted.

A suitable place for a global summary is `global_context.analysis_scope.path_group_validation` or another schema-valid compact metadata object. Per-candidate truth should remain in `selector.path_group_validation`.

Do not put full timing reports, full timing paths beyond existing caps, all pins/nets, or large debug logs into the LLM-facing snapshot.

### 7. Preserve determinism and compatibility

Preserve:

- stable candidate group ordering,
- stable `pg_...` IDs,
- generated `group_path` Tcl construction,
- temporary group cleanup,
- current-most-critical fail-closed behavior,
- finite JSON numbers only,
- existing artifact filenames unless a schema/version change requires an additional artifact,
- current benchmark CLI style,
- Vivado authority for all validation facts,
- final snapshot validation in `_validate_evidence_bundle(...)`.

Do not touch Java worker code, RapidWright enrichment, physopt recipe execution reports, or checkpoint lifecycle unless a direct field compatibility issue requires a narrow edit.

## Likely Files To Change

Likely implementation files:

- `tcl/feature_extraction.tcl`: remove `report_timing -group` from generated path-group validation and emit accurate source/query/result fields.
- `src/fpl26_agent/features/vivado_path_groups.py`: update constants, dataclass fields, parser, validation summary, readiness checks, cache metadata compatibility, and snapshot application.
- `src/fpl26_agent/features/extraction.py`: update final candidate validation checks for renamed path-group validation fields.
- `src/fpl26_agent/features/candidate_groups.py`: update branch-split diagnostics/readiness if they use old path-group field names.
- `tools/feature_extraction/feature_extraction_benchmark.py`: update producer status, labels, and invariants.
- `tests/evidence_fixtures.py` and narrow unit tests under `tests/unit/`: update fixtures and prompt-specific checks.

Possible supporting edit:

- `src/fpl26_agent/recipes/physopt_portfolio.py`: only if selected-group validation reads renamed feature path-group validation fields. Keep physopt's own local `report_timing -group` artifacts intact.

Avoid editing unrelated actions, planners, Java worker code, checkpoint lifecycle code, broad benchmark harnesses, historical docs, or old generated output artifacts.

## Focused Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite just to satisfy this prompt.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Add or update narrow checks that directly prove this prompt:

- `tcl/feature_extraction.tcl` generated path-group validation no longer contains a feature-extraction `report_timing -group` call.
- Generated path-group validation still calls `get_timing_paths -group`.
- Parser/tests accept the new source/query/result fields and reject misleading stale report-only fields when they are not marked as compatibility aliases.
- `apply_path_group_validation_to_snapshot(...)` still fails closed for the current most-critical group when no setup paths are returned.
- Path-group cleanup failures still fail the extraction path.
- Branch-split acceptance still rejects children whose generated path-group validation fails.
- Physopt/action report generation is not removed.
- Final feature snapshot exposes `get_timing_paths`-only validation source and limits.
- No old flat feature fields appear.

Suggested focused tests, adapted to the actual test files you add or update:

```powershell
python -m pytest tests\unit\test_feature_modules.py tests\unit\test_feature_snapshot_pipeline.py -q
```

If selected-group validation or physopt compatibility changes, run:

```powershell
python -m pytest tests\unit\test_physopt_portfolio.py -q
```

Run focused source checks after implementation:

```powershell
rg -n "report_timing -group|report_timing_group_succeeded|report_timing_path_count|report_timing_query|Vivado group_path \\+ report_timing -group" tcl\feature_extraction.tcl src\fpl26_agent\features tools\feature_extraction tests\evidence_fixtures.py tests\unit
```

Expected result:

- no feature-extraction validation path still runs or labels itself as `report_timing -group`,
- remaining hits, if any, are explicit compatibility aliases or tests that assert old fields are absent/deprecated.

Also check that physopt/action artifacts still contain `report_timing -group` where appropriate:

```powershell
rg -n "report_timing -group" src\fpl26_agent\recipes src\fpl26_agent\sessions docs\feature_extraction_reimplementation\prompts\prompt_17_update_physopt_integration.md
```

Expected result:

- physopt/action reporting paths may still use `report_timing -group`,
- feature extraction generated path-group validation does not.

Use the feature extraction benchmark as the real-tool proof. Prefer one small DCP:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\runtime_opt_prompt06_get_timing_paths_group_smoke --compile-worker auto --exercise-runtime-measurement
```

Use `amd_mini-isp_2025.1` instead if the preferred DCP is unavailable or if one additional small confirmation is useful.

Inspect the output directory and artifacts. Passing behavior requires:

- `vivado_path_group_validation.json` exists and uses a source label such as `Vivado group_path + get_timing_paths -group`.
- The validation artifact and final snapshot contain path-group timing-path query limits and path counts.
- The validation artifact and final snapshot do not imply that `report_timing -group` text was generated.
- Every emitted candidate with ready path-group validation has `generated_group_path_tcl`.
- Current-most-critical group validation still succeeds or fails closed with explicit diagnostics.
- Cleanup success/failure remains visible.
- If Prompt 5 cache hits occur, cache reuse remains visible.
- `global_context.analysis_scope` or equivalent compact metadata makes the reduced validation path visible to the LLM.
- Operation logs or benchmark producer statuses show the path-group validation producer and source accurately.
- No old flat primary fields appear in emitted feature artifacts.

A regression includes:

- feature extraction still running `report_timing -group` during generated path-group validation,
- feature artifacts still labeling validation as `report_timing -group` without producing a report,
- losing generated path-group cleanup checks,
- treating an empty `get_timing_paths -group` result as valid,
- losing current-most-critical fail-closed behavior,
- breaking physopt/action local timing reports,
- hiding capped/reused/reduced validation mode from the final feature snapshot,
- weakening branch-split path-group validation,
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

Benchmark failures must be investigated. Do not ignore failures that affect generated path-group validation, Vivado timing truth, path-group cleanup, selector readiness, branch-split replacement, physopt report artifacts, schema validity, final feature artifacts, or reduced-validation diagnostics.

## Completion Criteria

You may finish only after:

- feature extraction generated path-group validation no longer runs `report_timing -group`,
- generated path groups are still validated with `get_path_groups` plus `get_timing_paths -group`,
- path count, worst slack, cleanup, timing-startpoint fallback, and diagnostics remain available,
- field names and source labels accurately describe `get_timing_paths`-only validation,
- any retained compatibility aliases are explicit and not used as the primary new contract,
- Prompt 5 validation cache behavior remains intact,
- physopt/action local timing report generation remains intact,
- capped/reused/reduced validation behavior is visible in logs/artifacts and in the final LLM-facing feature snapshot,
- changes are limited to files required for this prompt,
- all relevant context from `runtime_opt_context.md` and `context.md` has been respected,
- any external API/tool behavior touched by the implementation has been verified against local docs or authoritative docs,
- focused compile checks pass,
- focused unit checks for path-group validation and compatibility pass,
- the lightweight feature extraction benchmark passes on at least one small DCP,
- benchmark outputs, logs, and artifacts have been inspected for the invariants above,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, which docs/sources were used, and what remains intentionally deferred to later runtime/scale optimization prompts.

## Deferred Behavior

Do not implement new validation caching here beyond preserving Prompt 5 behavior.

Do not remove `report_timing -group` from physopt/action artifacts, post-run checks, or human-readable local timing reports.

Do not change candidate-group selection semantics, branch-splitting heuristics, Vivado critical-path export limits, RapidWright enrichment behavior, planner behavior, checkpoint lifecycle, route editing, placement editing, Java worker behavior, or generic Vivado/RapidWright command execution in this prompt.
