Prompt 2

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Add required group hold-risk evidence for planner-facing group feature requests, using a bounded Vivado hold query over finalized generated group predicates and a cache that prevents recomputation for unchanged groups after rejected candidates.

By this prompt, Prompt 1 should already have added `setup_clock_skew_ns` to timing truth. This prompt is about `hold_slack_min_ns` only.

The immediate contract is:

- `get_most_critical_group_features()` must return group features with `hold_slack_min_ns` populated for the current most-critical generated group.
- `get_group_features(group_id)` must return group features with `hold_slack_min_ns` populated for the requested generated group.
- The first request for a non-most-critical group may lazily run one bounded Vivado hold query.
- Repeated requests for the same unchanged group must use cached hold evidence.
- Rejected candidates must not force recomputation for unchanged current-best groups.
- Promoted candidates must invalidate stale hold evidence because the current-best checkpoint changed.

Do not rewrite the full group feature schema in this prompt. Keep the current group feature view shape unless a small projection update is needed to expose the new scalar. The full new `get_group_features(...)` output shape is a later chunk.

## Context To Preserve

The final planner-facing group feature schema will contain:

```text
worst_path.hold_slack_min_ns
group_timing.hold_slack_min_ns
```

For this prompt, use one group-level hold query result for both concepts. A later prompt may refine the final view shape, but this prompt must establish the source, cache, and failure behavior for the scalar hold-risk value.

`hold_slack_min_ns` is a Vivado timing result. RapidWright must not estimate it. It cannot be recovered from setup timing truth or geometry/routing evidence. It must come from Vivado hold timing over the finalized generated group predicate.

Generated groups are planner-visible specs, not active Vivado path groups during feature extraction. Actual active `group_path` creation remains physopt action-time mutation. Therefore the hold query must not use:

```tcl
-group PG_AUTO_*
```

and must not create temporary or active `group_path` state.

The hold query must use finalized structured fields already present on candidate groups:

```text
from_set
to_set
emit_through object kind/name, or no through for exact seed-boundary fallback
group_width
generated_vivado_path_group_name
candidate_group_id
```

Expected Vivado query shape:

```tcl
get_timing_paths -hold \
  -from <final_from_set> \
  -to <final_to_set> \
  -through <final_emit_through_if_clustered> \
  -max_paths 1 \
  -nworst 1 \
  -sort_by slack \
  -no_report_unconstrained
```

For exact seed-boundary fallback groups, omit `-through`.

The helper must accept only structured group predicate fields and must quote every Tcl word through safe repository helpers such as `tcl_word(...)` / `tcl_list_word(...)`. It must not accept arbitrary planner Tcl, `group_path_command`, or raw command snippets as input.

## Hold Slack Cache Contract

`hold_slack_min_ns` is required in group feature responses. Do not silently omit it.

The LLM usually receives the most-critical group plus overlap data. Other group feature views are requested only if the LLM asks for them. Therefore:

1. The current most-critical group must have hold slack computed before `get_most_critical_group_features()` can return.
2. Other groups may compute hold slack lazily on the first `get_group_features(group_id)` call.
3. Once computed, the result must be cached and reused.
4. Repeated requests for the same group on the same unchanged current-best checkpoint must not rerun Vivado hold timing.
5. If the controller rejects an action, the current-best checkpoint and feature snapshot remain logically the same. The cache must remain valid so the next planner interaction does not recompute hold slack for the same group.
6. If a candidate is promoted, the cache must be invalidated because the current-best checkpoint and timing truth changed.

The cache key must include enough information to prevent stale reuse:

```text
current_best_checkpoint_identity or lifecycle-derived design state
target_clock
candidate_group_id
finalized_group_predicate_digest
timing_truth_snapshot/query identity
```

The finalized predicate digest must include:

```text
from_set
to_set
emit_through object kind/name, or no through for fallback groups
group_width
generated_vivado_path_group_name
```

The cache value should contain at least:

```json
{
  "hold_slack_min_ns": 0.08,
  "queried_at_iteration": 0,
  "query_mode": "finalized_generated_group_predicate",
  "candidate_group_id": "PG_AUTO_0",
  "predicate_digest": "..."
}
```

Planner-facing group views should expose only the scalar `hold_slack_min_ns`, not cache metadata. Cache metadata may appear in provider internals, tests, debug traces, or diagnostic artifacts if useful.

The existing `FeatureStageCache` and `FeatureDesignState` already provide design-state-aware cache invalidation: generation/checkpoint/target-clock changes produce different cache keys, while rejected candidates preserve the current-best design state. Prefer reusing or carefully extending this cache path instead of inventing a parallel cache with different lifecycle semantics.

## Scope

This prompt is responsible for:

- adding a structured Vivado hold-risk helper,
- parsing a compact hold-risk response,
- computing hold slack for the current most-critical group before `get_most_critical_group_features()` returns,
- lazily computing hold slack for any other group when `get_group_features(group_id)` is called,
- caching hold results by finalized group predicate and design state,
- preserving the cache across rejected candidates,
- invalidating or missing the cache after promotion/design-state changes,
- exposing `hold_slack_min_ns` in current group feature responses without rewriting the final schema,
- adding targeted tests and a real small feature-only benchmark proof.

This prompt is intentionally out of scope for:

- adding or changing `setup_clock_skew_ns`,
- rewriting the full `get_group_features(...)` target schema,
- implementing `worst_path_geometry` or `worst_path_routing`,
- changing RapidWright Java enrichment,
- changing path-group creation, emit-through resolution, physopt execution, DCP loading, checkpoint ownership, or planner policy,
- creating active Vivado path groups during feature extraction,
- using raw Tcl snippets or final `group_path_command` text as hold-query input.

Keep changes narrowly scoped. If you need to touch a file not listed below, justify why it is directly required for this prompt.

## Files To Inspect

Start with these files only, then inspect direct callers/tests as needed:

- `docs/feature_extraction/implementation_plan.md`
  - Read Chunk 2, "Add Group Hold-Risk Helper And Cache."
- `docs/feature_extraction/context.md`
  - Read the Vivado ownership section, Hold Slack Cache Contract, `worst_path.hold_slack_min_ns`, Implementation Chunks Chunk 2, tests, acceptance criteria, and caveats.
- `src/fpl26_agent/features/core/provider.py`
  - Main provider/cache integration point. Inspect `get_group_features(...)`, `get_most_critical_group_features()`, `_cached_view(...)`, `_stage_key(...)`, `refresh_design_state()`, and existing feature-stage cache behavior.
- `src/fpl26_agent/features/core/cache.py`
  - Existing in-memory cache implementation.
- `src/fpl26_agent/features/core/design_state.py`
  - Existing design-state and stable fingerprinting helpers.
- `src/fpl26_agent/features/views/group_view.py`
  - Current group feature projection. Add only the small projection needed to expose `hold_slack_min_ns` in the current shape; do not rewrite the whole target schema.
- `src/fpl26_agent/features/views/path_group_index_view.py`
  - Reference for locating the current most-critical group.
- `src/fpl26_agent/features/views/runtime_scope_view.py`
  - Reference for structured generated group fields (`from_set`, `to_set`, `emit_through`, `no_through_fallback`).
- `src/fpl26_agent/sessions/vivado_session.py`
  - Reference for `run_tcl(...)`, `tcl_word(...)`, `tcl_list_word(...)`, and existing safe Tcl command construction.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Reference for validating finalized generated group predicate shape and safe object-kind handling.
- `tests/evidence_fixtures.py`
  - Candidate group fixtures.
- `tests/unit/test_feature_provider.py`
  - Main cache-behavior coverage.
- `tests/unit/test_feature_views.py`
  - Group view projection coverage.
- `tests/unit/test_planner_boundary_feature_gateway.py`
  - Gateway response coverage.
- `tests/unit/test_runtime_loop_provider_migration.py`
  - Runtime provider/cache lifecycle coverage if needed.
- `tools/benchmark/benchmark_manifest.example.yaml`
  - Benchmark request scenario. Editing this file or benchmark tooling is allowed if needed to request group features and inspect hold behavior, as long as existing benchmark functionality remains intact.

Useful local API references:

- `docs/api_refs/vivado/timing_reports.md`
- `docs/api_refs/vivado/method_cards/timing_path_export.md`

Use official AMD Vivado documentation or a small Tcl check if exact `get_timing_paths -hold` option behavior needs confirmation.

## Implementation Guidance

### Structured Hold Helper

Create a small owning helper for hold-risk queries. A reasonable location is a new focused module such as:

```text
src/fpl26_agent/features/vivado_hold_risk.py
```

or a narrowly scoped helper inside an existing Vivado feature module if that better matches local style.

The helper should accept:

```text
vivado_session
candidate_group_id
generated_vivado_path_group_name
target_clock, if useful for diagnostics
from_set
to_set
emit_through or None
no_through_fallback
group_width
```

It should validate:

- `candidate_group_id` is a non-empty string,
- `from_set` and `to_set` are non-empty string sequences,
- `group_width == len(from_set) * len(to_set)`,
- clustered groups with `emit_through` use a supported object kind (`pin`, `net`, or `cell` if current code supports cells),
- exact seed-boundary fallback groups have no `emit_through`,
- Tcl words are safely quoted through existing helpers,
- no raw command text is accepted.

Tcl should:

- resolve `from_set` through `get_pins -quiet`,
- resolve `to_set` through `get_pins -quiet`,
- resolve `emit_through` through the object getter matching `object_kind`, if present,
- fail clearly if `from_set`, `to_set`, or `emit_through` resolution is empty or ambiguous in a way that makes the hold query invalid,
- call `get_timing_paths -hold ... -max_paths 1 -nworst 1 -sort_by slack -no_report_unconstrained`,
- emit one machine-readable status line with a schema/version, status, group id, and `hold_slack_min_ns`.

If no hold path exists for the predicate, decide and document the deterministic behavior. Prefer a clear structured status such as `no_hold_path` and have the provider fail the group feature request unless the local timing convention supports treating no path as safe. Do not silently use `0.0` or omit the field.

### Provider Integration

Add a provider-level method or internal helper that ensures a group has cached hold risk before building group features.

Required behavior:

- `get_most_critical_group_features()` must identify the current most-critical group and ensure hold risk for that group before returning.
- `get_group_features(group_id)` must ensure hold risk for the requested group before returning.
- Repeated calls for the same group must hit cache.
- Different group ids or different predicate digests must miss cache.
- A design-state/generation/checkpoint change must miss cache.
- Previous-attempt overlays after rejected candidates must not poison or invalidate clean design hold cache entries.

Avoid mutating the durable feature extraction result in a way that changes cached clean design artifacts unpredictably. A clean approach is to compute a small overlay/copy of the candidate snapshot or group before calling `build_group_feature_view(...)`, with `timing.hold_slack_min_ns` injected. Keep this scoped and deterministic.

The current group view still has the old shape:

```json
{
  "schema_version": "group_feature_view_v1",
  "iteration": 0,
  "group": {
    "candidate_group_id": "PG_AUTO_0",
    "timing": { ... }
  }
}
```

For this prompt, it is enough that the current old-shape response includes:

```json
"timing": {
  "hold_slack_min_ns": 0.08
}
```

Do not rewrite to the final top-level target schema yet.

### Cache Key And Invalidation

Use `FeatureStageCache` / `FeatureDesignState` where possible. The hold cache should be keyed with:

- stage name such as `group_hold_risk`,
- schema version for the hold-risk result,
- config containing `candidate_group_id`, target clock, and finalized predicate digest,
- dependency fingerprints including timing-truth query identity or candidate snapshot identity as needed.

The current runtime calls `FeatureProvider.refresh_design_state()` after promotion; this should make future hold-risk keys miss because the design generation/checkpoint changed. Rejected candidates normally preserve current-best design state and only add previous-attempt overlay data; hold-risk keys must not depend on previous-attempt overlays.

### Planner Boundary

`FeatureGateway` should not need broad changes. It should continue routing:

```python
get_most_critical_group_features()
get_group_features(group_id)
```

to the provider. If provider errors because hold risk cannot be computed, surface a clear failure through the existing boundary response path or let tests define the local exception handling. Do not accept arbitrary Tcl or planner-provided hold query parameters.

## Tests

Run focused tests first:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_feature_provider.py tests\unit\test_feature_views.py tests\unit\test_planner_boundary_feature_gateway.py -q
```

Add or update narrow tests that prove:

- the hold helper builds a `get_timing_paths -hold` query using structured `from_set`, `to_set`, and optional `emit_through`,
- the hold helper does not use `-group PG_AUTO_*`,
- the hold helper does not create active `group_path` state,
- unsupported or malformed predicates fail clearly,
- `get_most_critical_group_features()` returns a payload containing `hold_slack_min_ns`,
- `get_group_features(group_id)` returns a payload containing `hold_slack_min_ns`,
- repeated `get_group_features("PG_AUTO_0")` calls reuse cached hold risk,
- requesting a different group computes a separate hold risk entry,
- previous-attempt overlays/rejections do not force recomputation for unchanged groups,
- promotion/design-state changes cause a cache miss,
- missing or malformed Vivado hold output fails clearly.

Likely additional tests after cache/runtime edits:

```powershell
python -m pytest tests\unit\test_runtime_loop_provider_migration.py tests\unit\test_planner_boundary_dispatcher.py -q
```

Do not delete failing tests merely to make the suite pass. Rewrite a test only when it asserts intentionally changed behavior and replacement coverage proves the new required hold-risk behavior.

## Benchmark Verification

Run a real feature-only benchmark on a small design after implementation. Use one of:

- `vexriscv_re-place_2025.1`
- `amd_mini-isp_2025.1`

Preferred command:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Request this command outside the sandbox because it starts Vivado and Java/RapidWright.

The existing feature-extraction scenario requests `get_most_critical_group`, which maps to `get_most_critical_group_features`. If the benchmark output does not expose enough detail to prove hold-risk behavior, add a narrow benchmark request, scenario, trace field, or artifact summary that records the relevant planner-boundary response/cache evidence. Editing `tools/benchmark` is allowed for this verification purpose as long as other benchmark functionality is not broken.

Inspect:

- `feature_extraction/logs/timeline.md`,
- `feature_extraction/logs/timeline.json`,
- planner-boundary request trace / benchmark summary,
- candidate path-group snapshot,
- any hold-risk diagnostic artifact or trace added for this prompt.

The benchmark proves success when:

- feature-only scenario completes,
- the most-critical group feature response contains numeric `hold_slack_min_ns`,
- the Vivado timeline shows a bounded hold-risk query for the requested group,
- the hold query uses finalized predicates and not `-group PG_AUTO_*`,
- no active `group_path` creation is moved into feature extraction,
- repeated same-group group-feature requests, if exercised by the benchmark, use cached hold risk rather than rerunning Vivado hold timing.

A regression includes:

- accepting arbitrary Tcl or raw `group_path_command` text for hold queries,
- using `-group PG_AUTO_*`,
- creating active path-group state during feature extraction,
- silently omitting `hold_slack_min_ns`,
- returning fake/default hold values,
- recomputing hold risk for the same unchanged group after rejection,
- invalidating hold cache on previous-attempt overlays,
- failing to invalidate after promotion/design-state changes,
- changing DCP loading, checkpoint lifecycle, path-group creation, emit-through resolution, or physopt semantics.

Benchmark failures must be investigated. Do not hand-wave failures that affect this prompt's required behavior.

## External Verification

Internet usage is allowed. Use local API references, official AMD Vivado documentation, upstream source references, examples, issue trackers, or other authoritative sources whenever useful.

Before finalizing the Tcl helper, verify exact Vivado behavior for:

- `get_timing_paths -hold`,
- using `-from`, `-to`, and optional `-through` with object collections,
- `-max_paths 1`, `-nworst 1`, `-sort_by slack`, and `-no_report_unconstrained`,
- behavior when no hold path exists for the predicate,
- timing-path `SLACK` property for hold paths.

Do not rely on memory for external APIs or tool behavior.

## Completion Criteria

You may finish only after:

- a structured hold-risk helper exists and rejects malformed predicates,
- the helper uses `get_timing_paths -hold` with structured `from_set`, `to_set`, and optional `emit_through`,
- the helper does not use `-group PG_AUTO_*`,
- the helper does not create active `group_path` state,
- `get_most_critical_group_features()` always returns `hold_slack_min_ns` for the current most-critical group when groups exist,
- `get_group_features(group_id)` returns `hold_slack_min_ns` for the requested group,
- repeated requests for the same unchanged group hit cache,
- rejected candidates/previous-attempt overlays do not force recomputation for unchanged groups,
- promoted candidates/design-state changes invalidate or miss the old cache entry,
- missing or malformed Vivado hold output fails clearly,
- changes are limited to files needed for this prompt,
- focused tests pass,
- the lightweight real feature-only benchmark has run outside the sandbox, or an exact environment blocker is reported,
- benchmark outputs/logs/artifacts have been inspected for this prompt's invariants,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what docs/sources were used, and what remains intentionally deferred.

## General Implementation Guidance

Keep code changes as small as possible while preserving clean, modular structure. Avoid broad refactors, enormous log dumps, compatibility clutter, unused fallback fields, or convoluted control paths.

Do not bypass established repository contracts. This prompt should stay limited to group hold-risk evidence for planner-facing group features. It must not touch DCP loading or unrelated path-group creation behavior.

Editing `tools/benchmark` is allowed if needed to expose enough artifact/log information to verify hold-risk behavior, as long as it does not break other benchmark functionality or hide failures.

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