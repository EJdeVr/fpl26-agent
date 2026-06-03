Prompt 2

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Introduce the first explicit feature view modules while keeping the existing final feature matrix compatibility path stable.

This prompt corresponds to Phase 2 in:

```text
docs/restructure_plan/implementation_plan.md
```

Phase 2 is a projection-boundary cleanup only. Move the global planner-facing projection out of `features/llm_matrix.py`, add separately callable path-group index and most-critical group views, and keep `llm_matrix.py` as a compatibility wrapper. Preserve existing feature extraction behavior and final matrix output byte-for-byte where practical.

Do not add `FeatureProvider`, stage cache, artifact writer movement, runtime loop migration, planner boundary modules, JSON schemas, or LLM client work in this prompt. Later prompts own those migrations.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, planner boundaries, benchmark expectations, docs policy, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 2 as this prompt's implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Overall restructure context. For this prompt, focus on the purpose, design principles, target module shape for `features/views`, feature-view requestability, production feature summaries, artifact policy, benchmark compatibility, Phase 2 acceptance criteria, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, the prompt sequence is out of order; stop and report that Phase 0 has not been completed.
- `src/fpl26_agent/features/core/`
  - Phase 1 core types should already exist. If the core package is missing, the prompt sequence is out of order; stop and report that Phase 1 has not been completed.

Inspect these current implementation files only as needed:

- `src/fpl26_agent/features/llm_matrix.py`
  - Current compatibility module for `build_llm_feature_matrix(...)`, `build_llm_global_context(...)`, `build_llm_candidate_path_group_snapshot(...)`, projection helpers, pruning rules, and current `LlmFeatureMatrixError`.
- `src/fpl26_agent/features/extraction.py`
  - Current `EvidenceFeatureSnapshot`, `final_feature_matrix_from_snapshot(...)`, and how the final matrix artifact is assembled. Do not move extraction orchestration in this prompt.
- `src/fpl26_agent/features/contracts.py`
  - Existing schema and artifact constants. Do not rename artifact contracts in this prompt.
- `src/fpl26_agent/features/__init__.py`
  - Existing public compatibility exports for `llm_matrix` helpers.
- `tests/evidence_fixtures.py`
  - Current fixture shapes for `global_context()`, `candidate_group()`, `candidate_path_group_snapshot()`, and `EvidenceFeatureSnapshot`.
- `tests/unit/test_feature_snapshot_pipeline.py`
  - Existing final feature matrix, pruning, schema, determinism, and separate builder tests.
- `tests/golden/test_feature_snapshot_schema.py`
  - Evidence schema coverage.
- `tests/golden/test_feature_snapshot_determinism.py`
  - Snapshot determinism coverage.

Useful optional references:

- `tests/unit/test_feature_extraction_limits.py`
  - If global context projection or limit evidence behavior is affected.
- `docs/architecture.md`, `docs/planning.md`, `docs/benchmarking.md`, `docs/artifacts.md`, `docs/testing.md`
  - Current production docs for architecture, planner boundaries, benchmarks, artifacts, and test policy.

Do not inspect broad historical docs or legacy implementation notes unless a focused failure requires it. Do not edit `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, or `tools/phase7`.

## Context

The restructure plan is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current `ActionRegistry` and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

The current problem relevant to this prompt is that the planner-facing feature matrix is projected from a debug-shaped full feature snapshot in `features/llm_matrix.py`. The desired model is:

- core computations return typed evidence objects,
- production feature views project only the fields needed by the caller,
- debug artifacts serialize additional internal detail only when requested.

The final system should support independently requesting:

- global design features,
- generated path-group index,
- most-critical group features,
- features for one specific path group,
- overlap statistics between two path groups,
- compact overlap summary across groups,
- runtime path-group scope for selected groups.

This prompt implements only the first part of that view split:

- global feature view,
- path-group index view,
- most-critical group view,
- `llm_matrix.py` compatibility wrapper.

Per-group feature views, overlap summary/pair views, runtime-scope views, `FeatureProvider`, planner boundary request/response modules, action gateway, cache behavior, diagnostics policy, and runtime integration are later phases.

The target module shape includes:

```text
src/fpl26_agent/features/views/
  global_view.py       # compact global feature view
  group_view.py        # later prompt
  overlap_view.py      # later prompt
  runtime_scope_view.py# later prompt
  planning_view.py     # later prompt unless a tiny wrapper is useful now
```

For this prompt, create only the view modules needed for Phase 2. A small shared helper module under `features/views/` is allowed if it avoids duplicating validation/copy helpers, but do not build a full provider or request system.

The runtime/controller owns execution. Feature views are services used by future providers and boundaries; they do not own execution:

```text
RuntimeLoop
  -> MeasurementProvider / FeatureProvider
  -> PlannerBoundary / ActionGateway
  -> ActionRegistry
  -> Recipes
  -> Vivado / RapidWright sessions
```

External planner request path in the later architecture:

```text
PlannerBoundary
  -> FeatureProvider
  -> ActionGateway
       -> ActionRegistry
       -> RuntimeLoop execution path
```

Actual LLM JSON schemas, LLM client integration, and prompt policy are outside this restructure plan. This prompt must not add them.

## Required Behavior

### New view package

Create `src/fpl26_agent/features/views/` if it does not exist.

Expected files:

- `src/fpl26_agent/features/views/__init__.py`
- `src/fpl26_agent/features/views/global_view.py`
- `src/fpl26_agent/features/views/path_group_index_view.py`

Optional only if it keeps the split clean:

- `src/fpl26_agent/features/views/common.py`

Do not create `FeatureProvider`, `planner_boundary`, artifact writer, cache, path-group stage wrappers, or runtime-scope modules in this prompt.

### Global feature view

Move the global projection logic currently behind `build_llm_global_context(...)` into `features/views/global_view.py`.

Required behavior:

- Provide a planner-neutral function such as:

  ```python
  build_global_feature_view(
      snapshot_or_global_context: Mapping[str, Any] | Any,
      *,
      benchmark_id: str | None = None,
  ) -> dict[str, Any]
  ```

- Preserve the exact projected payload currently produced by `build_llm_global_context(...)`.
- Preserve schema/version values and output keys currently used by the final feature matrix.
- Continue accepting either:
  - a full `EvidenceFeatureSnapshot`-like object with `to_dict()`,
  - a full snapshot mapping containing `global_context` and `benchmark_id`,
  - or a raw global-context mapping plus explicit `benchmark_id`.
- Preserve current validation behavior for invalid input as closely as possible.
- Keep the projection compact:
  - include analysis scope fields currently projected,
  - include baseline timing fields currently projected,
  - include critical sample distribution fields currently projected,
  - include physical pressure utilization without the `source` field,
  - include compact Vivado congestion summary,
  - include compact RapidWright pressure summary table,
  - include compact global blocker counts.

Do not add raw Java reports, raw worker payloads, raw Tcl text, full critical path dumps, branch/PIP/node arrays, timelines, or other bulky diagnostics.

### Path-group index view

Add a compact path-group index builder in `features/views/path_group_index_view.py`.

Required behavior:

- Provide a function such as:

  ```python
  build_path_group_index_view(
      snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
  ) -> dict[str, Any]
  ```

- Accept either:
  - a full `EvidenceFeatureSnapshot`-like object with `to_dict()`,
  - a full snapshot mapping containing `candidate_path_group_snapshot`,
  - or a raw candidate path-group snapshot mapping.
- Return a compact view over existing `candidate_path_groups`.
- Include a local schema/version string for this view. This is a view schema, not a new production artifact contract.
- Include top-level planning context fields that are useful and already present, such as:
  - `iteration`,
  - `status`,
  - `target_clock` when present,
  - `current_most_critical_group_id`,
  - a compact `path_group_creation` summary if present.
- Include one compact entry per emitted candidate group. Each entry should be based only on existing snapshot fields and should avoid raw Tcl or debug construction payloads.
- At minimum, include these stable group facts when present:
  - `candidate_group_id`,
  - `generated_vivado_path_group_name`,
  - `criticality_rank` derived from `current_rank` with deterministic fallback to list order,
  - `group_kind`,
  - `contains_current_absolute_worst_path`,
  - `seed_rank`,
  - `seed_slack`,
  - `covered_seed_count`,
  - `group_width`,
  - `max_group_width`,
  - `match_anchor_kind`,
  - `emit_through_object_kind`,
  - `no_through_fallback`,
  - `object_fallback_evidence`,
  - compact generated-Tcl resolution status/counts from `generated_tcl_resolution` when present.
- Do not expose:
  - `generated_group_path_tcl`,
  - raw generated Tcl,
  - raw Vivado path-group Tcl,
  - full covered seed path records,
  - ordered pins/cells/nets,
  - raw branch/PIP/node records,
  - raw Java reports,
  - full diagnostics.

The path-group index view is not the full per-group feature view. Do not move per-group timing/route branch/geometry/fanout/overlap projection into this module; Phase 3 owns that.

### Most-critical group view

Add a compact most-critical group view builder in `features/views/path_group_index_view.py`.

Required behavior:

- Provide a function such as:

  ```python
  build_most_critical_path_group_view(
      snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
  ) -> dict[str, Any]
  ```

- Use `current_most_critical_group_id` from the candidate path-group snapshot.
- Return the matching compact group entry from the path-group index view.
- If `current_most_critical_group_id` is `None` and there are no candidate groups, return a valid empty view with `group` set to `None`.
- If `current_most_critical_group_id` is non-empty but does not name an emitted group, raise a clear view/projection error. Do not silently pick the first group.
- Do not require recomputing feature evidence or running Vivado/RapidWright.
- Do not expose raw Tcl or generated Tcl.

### `llm_matrix.py` compatibility wrapper

Keep `src/fpl26_agent/features/llm_matrix.py` as the public compatibility module for old callers.

Required behavior:

- Preserve these public names:
  - `LLM_GLOBAL_CONTEXT_SCHEMA_VERSION`,
  - `LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION`,
  - `LlmFeatureMatrixError`,
  - `build_llm_feature_matrix(...)`,
  - `build_llm_global_context(...)`,
  - `build_llm_candidate_path_group_snapshot(...)`.
- Make `build_llm_global_context(...)` delegate to the new global view builder.
- Keep `build_llm_feature_matrix(...)` returning exactly:

  ```python
  {
      "global_context": build_llm_global_context(snapshot),
      "candidate_path_group_snapshot": build_llm_candidate_path_group_snapshot(snapshot),
  }
  ```

- Leave the full candidate path-group snapshot projection compatibility path intact for now, except for small helper moves needed by the global view split.
- Avoid changing the output of `build_llm_candidate_path_group_snapshot(...)`; Phase 3 owns per-group and overlap view movement.
- If new view modules define a neutral error type, keep `LlmFeatureMatrixError` compatibility for old callers and tests.

Existing `final_feature_matrix_from_snapshot(...)` in `features/extraction.py` should continue to work through the compatibility functions. Do not move artifact assembly or extraction orchestration.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/views/__init__.py`
- `src/fpl26_agent/features/views/global_view.py`
- `src/fpl26_agent/features/views/path_group_index_view.py`
- `src/fpl26_agent/features/views/common.py` if useful
- `src/fpl26_agent/features/llm_matrix.py`
- `src/fpl26_agent/features/__init__.py` only if adding public exports is useful without creating import cycles
- `tests/unit/test_feature_views.py` or focused additions to `tests/unit/test_feature_snapshot_pipeline.py`

Do not edit DCP loading, checkpoint lifecycle, `runtime/loop.py`, `runtime/measurement.py`, `actions/`, `recipes/`, `sessions/`, Java worker code, benchmark control flow, or production docs unless a focused Phase 2 test proves a tiny compatibility adjustment is required.

Any additional file change must be justified in the final response and must remain strictly tied to Phase 2.

## Testing Requirements

Add focused tests for the new view modules.

Minimum test coverage:

- `build_global_feature_view(...)` can be imported and called without importing `fpl26_agent.features.llm_matrix`.
- `build_global_feature_view(...)` returns the same payload as the old `build_llm_global_context(...)` compatibility wrapper for:
  - a full `EvidenceFeatureSnapshot` object,
  - a raw global context plus `benchmark_id`.
- `build_path_group_index_view(...)` can be imported and called without importing `llm_matrix.py`.
- Path-group index entries are deterministic and contain compact group facts such as ID, generated Vivado group name, rank, kind, seed coverage, width, fallback flags, anchor/emit kinds, and generated-Tcl resolution summary.
- Path-group index entries do not contain raw Tcl or debug construction fields such as `generated_group_path_tcl`, `covered_seed_paths`, `ordered_pins`, `ordered_cells`, `ordered_nets`, `route_branch_observations`, `route_branches`, `selector`, or raw Java/RW diagnostics.
- `build_most_critical_path_group_view(...)` returns the index entry for `current_most_critical_group_id`.
- `build_most_critical_path_group_view(...)` returns `group: None` for a zero-failing-seed snapshot with no current group and no emitted groups.
- `build_most_critical_path_group_view(...)` rejects a stale/nonexistent `current_most_critical_group_id`.
- `build_llm_global_context(...)` delegates to the new view builder.
- `build_llm_feature_matrix(...)` and `final_feature_matrix_from_snapshot(...)` remain compatible with existing expected output.

Run focused tests:

```powershell
python -m pytest tests\unit\test_feature_views.py -q
```

If you add assertions to `tests/unit/test_feature_snapshot_pipeline.py` instead of a new test file, run that file directly.

Run compatibility tests proving final matrix behavior did not drift:

```powershell
python -m pytest `
  tests\unit\test_feature_snapshot_pipeline.py `
  tests\golden\test_feature_snapshot_schema.py `
  tests\golden\test_feature_snapshot_determinism.py `
  -q
```

Run narrow runtime/measurement compatibility tests because the final matrix remains part of measurement artifacts:

```powershell
python -m pytest `
  tests\unit\test_measurement.py `
  tests\unit\test_runtime_loop_fake.py `
  -q
```

Run compile checks for the touched package:

```powershell
python -m compileall -q src\fpl26_agent\features
```

Do not run the full suite unless a focused failure indicates broader fallout.

## Lightweight Benchmark Requirement

Because this prompt must not change production feature extraction behavior, run a small general benchmark feature-only smoke after tests pass.

Dry-run first:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --dry-run `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker never `
  --scenarios feature_extraction `
  --runtime loop `
  --planner null `
  --output-dir "tools\benchmark\outputs\restructure_phase2_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase2_dry_run_$stamp"
```

Then run the real feature-only benchmark:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --scenarios feature_extraction `
  --runtime loop `
  --planner null `
  --output-dir "tools\benchmark\outputs\restructure_phase2_feature_only_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase2_feature_only_$stamp"
```

Use `vexriscv_re-place_2025.1` if `amd_mini-isp_2025.1` is unavailable.

Real Vivado/RapidWright benchmark runs must be requested outside the sandbox. If real tools or DCPs are unavailable, document the environment blocker. Do not claim real-tool proof from dry runs.

Inspect and summarize:

- benchmark exit status,
- aggregate `control_loop_benchmark.json`,
- Markdown summary,
- scenario `summary.json`,
- scenario timeline,
- event counts,
- final metrics,
- `stop_reason == measure_only`,
- zero candidates,
- no physopt attempt,
- normal feature measurement artifacts still present,
- `final_feature_matrix.json` still contains only `global_context` and `candidate_path_group_snapshot`,
- `global_context` payload matches the compatibility projection,
- `candidate_path_group_snapshot` payload remains compact and does not gain raw Tcl/debug fields.

Regression indicators:

- final feature matrix schema/version changes unexpectedly,
- final matrix keys or pruning behavior drift,
- path-group index or most-critical view requires importing `llm_matrix.py`,
- feature-only benchmark no longer reaches `measure_only`,
- candidates are produced during `feature_extraction`,
- artifacts are renamed or missing,
- feature extraction stages run differently,
- runtime loop promotion/rejection behavior changes,
- raw Tcl/debug payloads appear in default planning-facing views.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to make Phase 2 pass.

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

Benchmark failures must be investigated. Do not ignore failures that affect imports, feature views, final matrix construction, schema/determinism, measurement artifacts, runtime measure-only behavior, benchmark scenario parsing, or existing production control flow.

## Out Of Scope

Do not implement later phases:

- no per-group feature view beyond the compact index entry,
- no overlap summary or pair-overlap views,
- no runtime-scope view,
- no `FeatureProvider`,
- no provider integration into `extract_feature_evidence(...)`,
- no `MeasurementProvider`,
- no cache storage,
- no artifact writer movement,
- no path-group stage wrappers,
- no path-group creation split,
- no anchor resolution split,
- no enrichment split,
- no planner boundary modules,
- no action gateway,
- no diagnostics policy,
- no runtime loop migration,
- no Java split,
- no compatibility-wrapper removal,
- no LLM JSON schemas,
- no LLM client integration.

Do not touch DCP loading, checkpoint ownership, promotion gate semantics, path-group clustering, Vivado Tcl behavior, RapidWright evidence semantics, action schemas, recipes, sessions, or benchmark control flow.

Code changes should stay as small as possible while keeping the new view modules clean and modular. Do not add logs, timers, raw dumps, or debug artifacts. Do not bypass established contracts in the repo. This prompt must stay limited to feature view projection over existing path-group snapshot data.

Editing the feature extraction benchmark is allowed only to test this behavior or collect focused verification output, and only if it does not break other benchmark functionality. Do not add new production requirements to the legacy feature extraction benchmark.

## Internet And Documentation

Internet use is allowed whenever useful, but this prompt should be implementable from local code and docs. If you rely on external API behavior for JSON/schema handling, serialization, command-line behavior, or Python standard library behavior, verify it against authoritative documentation and mention the source in the final response.

Prefer local current docs first:

- `docs/planning.md`
- `docs/architecture.md`
- `docs/benchmarking.md`
- `docs/artifacts.md`
- `docs/testing.md`

Do not rely on memory for external APIs or tool behavior.

## Completion Criteria

You may finish only when:

- `features/views` exists and exposes the Phase 2 view builders without circular imports,
- global feature projection lives in `features/views/global_view.py`,
- path-group index and most-critical group views are separately callable without importing `llm_matrix.py`,
- `llm_matrix.py` remains a compatibility wrapper and delegates global projection to the new view builder,
- `build_llm_feature_matrix(...)` and `final_feature_matrix_from_snapshot(...)` remain compatible,
- final matrix/schema/determinism tests pass or any intentional output difference is documented and covered,
- no feature extraction stage behavior has changed,
- changes are limited to necessary Phase 2 files or clearly justified,
- focused tests pass,
- dry-run benchmark passes,
- real feature-only benchmark passes on a small DCP, or real tool/DCP blockers are investigated and documented,
- benchmark outputs/logs/artifacts have been inspected for correctness,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred to later phases.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/restructure_plan/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/restructure_plan/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/restructure_plan/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/restructure_plan/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the benchmark tool in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

benchmark tool logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.