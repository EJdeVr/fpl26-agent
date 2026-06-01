Prompt 2

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado should be requested to run outside of the sandbox, otherwise it will not work.

## Objective

Implement Chunk 2 from `docs/feature_extraction/implementation_plan.md`: **Delete Blockers Completely**.

Remove the Vivado blocker evidence path from production feature extraction, schemas, artifacts, fixtures, and planner/LLM feature views. This prompt is intentionally narrow: delete blocker evidence only. Do not start the later congestion/utilization deletion, timing-truth consolidation, sequential emit-through resolution rewrite, anchor-index rewrite, or physopt cleanup.

The end state for this prompt:

- feature extraction no longer calls Vivado to collect candidate-group blocker/property evidence,
- `vivado_blocker_report` is not part of the extraction result, evidence bundle, artifacts, schemas, fixtures, or views,
- candidate groups no longer carry a `blockers` field,
- global context no longer carries `optimization_blockers`,
- the Tcl blocker procs are gone,
- tests and fixtures are updated to the new contract,
- and no replacement `optimization_constraints` or RapidWright blocker path is added.

## Context To Preserve

The larger optimization target is to make feature extraction use Vivado only for timing truth and sequential exact resolution of one selected `emit_through` candidate at a time. Later prompts will handle those changes. In this prompt, delete only the blocker evidence bucket.

Current "blockers" are not timing truth. They are repo-defined static constraint/friction hints near emitted candidate path groups:

- `DONT_TOUCH`,
- `MARK_DEBUG`,
- `LOCK_PINS`,
- `IS_LOC_FIXED`,
- `IS_BEL_FIXED`,
- pblock overlap placeholders.

These are not hard blockers, and the evidence is not currently worth a Vivado pass. Do not move this bucket to RapidWright. Do not add `optimization_constraints`. If constraint evidence becomes useful later, it should be added as a separate feature with separate decision-value justification.

The current slow path mixes this blocker collection into `enrich_candidate_path_groups`. Deleting it should remove a feature-time Vivado pass but preserve path-group creation semantics:

- path groups are still based on shared routed resources,
- `PG_AUTO_0` should still contain the absolute worst failing seed path when failing seeds exist,
- `from_set` and `to_set` still come from Vivado timing seed start/end pins,
- `group_width` is still `len(from_set) * len(to_set)`,
- final planner-facing groups are still generated before planner action selection.

Vivado remains timing/signoff truth. RapidWright remains physical analysis. This prompt must not touch DCP loading, checkpoint lifecycle, promotion, action execution, or route/timing truth.

## Current Blocker Flow To Remove

The current production flow in `src/fpl26_agent/features/extraction.py`:

1. Builds `candidate_snapshot`.
2. Calls `_collect_and_apply_blockers(...)`.
3. Calls `_apply_candidate_group_blocker_summary(...)` to write `global_context["optimization_blockers"]`.
4. Calls `attach_vivado_blockers_to_enrichment(...)`.
5. Calls `apply_vivado_blockers_to_snapshot(...)`.
6. Carries `vivado_blocker_report` through `FeatureEvidenceExtractionResult` and `DesignEvidenceBundle`.

The current blocker module is `src/fpl26_agent/features/vivado_blockers.py`. It:

- builds candidate group specs from `ordered_cells` and `ordered_nets`,
- sources `tcl/feature_extraction.tcl`,
- calls `fpl26_collect_candidate_group_blockers`,
- parses `FPL26_FEATURE_BLOCKERS` and `FPL26_FEATURE_BLOCKER_DIAGNOSTIC` records,
- validates the blocker report,
- attaches `blockers` into candidate snapshots and RapidWright enrichment reports.

The Tcl blocker path in `tcl/feature_extraction.tcl` includes:

```text
fpl26_feature_blocker_exact_filter
fpl26_feature_blocker_add_diagnostic
fpl26_feature_blocker_resolve_cells
fpl26_feature_blocker_resolve_nets
fpl26_feature_blocker_object_name
fpl26_feature_blocker_property
fpl26_feature_blocker_bool_true
fpl26_feature_blocker_lut_size
fpl26_feature_blocker_join_list
fpl26_feature_blocker_emit_diagnostics
fpl26_collect_candidate_group_blockers
```

Remove those blocker-specific Tcl procs. Do not remove unrelated Tcl helpers in this prompt. In particular, do not delete Vivado congestion/utilization procs yet; those belong to Chunk 3.

## Likely Files To Edit

Keep changes limited to files required by the blocker deletion. Justify any additional file changes in the final summary.

Likely production files:

- `src/fpl26_agent/features/vivado_blockers.py`
  - Delete this module outright.
- `src/fpl26_agent/features/extraction.py`
  - Remove blocker imports.
  - Remove `_collect_and_apply_blockers(...)`.
  - Remove `_apply_candidate_group_blocker_summary(...)`.
  - Remove `vivado_blocker_report` from `FeatureEvidenceExtractionResult`.
  - Remove the blocker collection/attachment calls in the enrichment stage.
  - Remove any required `blockers` checks from final candidate-group validation.
  - Stop inserting empty `blockers` into candidate groups.
- `src/fpl26_agent/features/core/bundle.py`
  - Remove `vivado_blocker_report` from `DesignEvidenceBundle`.
- `src/fpl26_agent/features/global_context.py`
  - Remove `optimization_blockers` from the global context payload.
  - Remove `collect_optimization_blockers()` if it becomes unused.
- `src/fpl26_agent/config.py`
  - Remove `optimization_blockers` configuration and `optimization_blocker_pblock_sample_limit` only if they are now used solely by deleted blocker code.
  - Do not keep stale config surface for removed behavior.
- `src/fpl26_agent/features/views/group_view.py`
  - Remove `blockers` from group feature projection.
  - Delete `_project_blockers(...)` and blocker constants/helpers if unused.
- `src/fpl26_agent/features/views/global_view.py`
  - Remove `optimization_blockers` from global feature projection.
  - Delete `_project_global_blockers(...)` if unused.
- `src/fpl26_agent/features/llm_matrix.py`
  - Usually no direct edit is needed, but tests may need updated expectations because group/global projections stop exposing blockers.
- `tcl/feature_extraction.tcl`
  - Delete blocker-only procs listed above.

Likely schema/fixture/test files:

- `schemas/candidate_path_group_snapshot.schema.json`
  - Remove `blockers` from required candidate-group fields and properties.
- `schemas/global_context.schema.json`
  - Remove `optimization_blockers` from required global context fields and properties.
- `tests/evidence_fixtures.py`
  - Remove fixture `blockers` and `optimization_blockers` payloads.
- `tests/unit/test_feature_core_types.py`
  - Remove `vivado_blocker_report` from expected result/bundle fields.
- `tests/unit/test_feature_provider.py`
  - Remove fake blocker fixtures from `FeatureEvidenceExtractionResult`.
- `tests/unit/test_feature_views.py`
  - Update expected group/global views to omit blocker evidence.
- `tests/unit/test_feature_snapshot_pipeline.py`
  - Update final feature matrix expectations to omit blocker evidence.
- Any focused schema/golden tests that require `blockers` or `optimization_blockers`.

Use `rg "blockers|vivado_blocker|optimization_blockers|collect_candidate_group_blockers|fpl26_feature_blocker"` after edits. Production references should be gone. Remaining references should be only historical docs or deliberate migration notes.

## Required Behavior

After this prompt:

- `extract_feature_evidence(...)` must not import or call any blocker collector.
- No Vivado command with operation `collect_candidate_group_blockers` should be issued.
- `tcl/feature_extraction.tcl` must no longer define blocker-specific procs.
- `FeatureEvidenceExtractionResult` and `DesignEvidenceBundle` must not expose `vivado_blocker_report`.
- `candidate_path_group_snapshot.json` and `final_feature_matrix.json` must not contain candidate-group `blockers`.
- `global_context.json` and `final_feature_matrix.json` must not contain `optimization_blockers`.
- RapidWright enrichment reports must not receive attached Vivado blockers or `blocker_diagnostics`.
- LLM/planner path-group views must remain usable without blockers.
- Global feature views must remain usable without `optimization_blockers`.

Do not replace blocker fields with empty objects. The point is to remove the contract, not preserve placeholder clutter.

## Out Of Scope

Do not implement later chunks:

- Do not remove `vivado_congestion.py`.
- Do not remove `vivado_congestion_summary`.
- Do not remove Vivado utilization or `fpl26_collect_global_context_utilization`.
- Do not change `path_group_tcl_resolution`.
- Do not change `cheap_resolve_generated_path_groups`.
- Do not change `resolve_emit_through_candidate_requests`.
- Do not change `VivadoCriticalPathRecord` or `vivado_critical_paths.json`.
- Do not rewrite anchor materialization.
- Do not change RapidWright branch extraction.
- Do not change physopt group consumption.
- Do not touch DCP loading, checkpoint lifecycle, promotion, runtime loop lifecycle, or action execution.
- Do not add legacy fallbacks, replacement blocker schemas, replacement blocker fields, stale config knobs, or stale TODOs.

## Verification Strategy

Use focused tests first, then a small real feature-extraction benchmark. Keep proof centered on the benchmark artifacts.

### Static Checks

Run:

```powershell
rg "blockers|vivado_blocker|optimization_blockers|collect_candidate_group_blockers|fpl26_feature_blocker" src tcl schemas tests tools
```

Expected:

- no production code references to deleted blocker paths,
- no schema requirement for `blockers` or `optimization_blockers`,
- no fixture/test expectation that blocker fields exist,
- no Tcl blocker procs,
- remaining matches only in docs/prompts or deliberate migration notes.

### Focused Tests

Run at minimum:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_feature_core_types.py tests\unit\test_feature_provider.py tests\unit\test_feature_views.py tests\unit\test_feature_snapshot_pipeline.py -q
```

If schema/golden tests fail because they still require blocker fields, update those tests or schemas to the new intended behavior and rerun the focused checks.

Do not delete failing tests merely to pass. Rewrite a test only when it asserts the old blocker contract and the replacement test verifies the new no-blocker contract. Remove a test only when it existed solely to preserve deleted blocker behavior and replacement coverage exists where useful.

### Benchmark

Run a small real feature-extraction benchmark outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

If `vexriscv_re-place_2025.1` is unavailable, use:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter amd_mini-isp_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Inspect the produced scenario directory:

```text
tools/benchmark/outputs/<timestamp>/<benchmark_id>/feature_extraction/
```

Required artifact/timeline checks:

- `summary.json` reports success for the feature-extraction scenario.
- `logs/timeline.md` or `timeline.jsonl` has no `collect_candidate_group_blockers` operation.
- `artifacts/candidate_path_group_snapshot.json` has no `blockers` key under any candidate group.
- `artifacts/final_feature_matrix.json` has no `blockers` key under any candidate group.
- `artifacts/global_context.json` has no `optimization_blockers`.
- `artifacts/final_feature_matrix.json` has no `optimization_blockers`.
- Candidate groups are still emitted when failing seeds exist.
- The current most critical group is still present in the planner-facing snapshot.

Dry runs are useful for artifact-shape checks, but do not claim real proof from dry run alone.

If the real benchmark fails, investigate. If it is an environment/tool availability blocker, record the exact blocker and do not claim benchmark proof. If it is a prompt-related behavior failure, fix it before finishing.

## External Documentation

Internet usage is allowed. You may use online documentation, upstream source references, API docs, tool manuals, issue trackers, examples, local API references, and vendor documentation whenever useful.

Do not rely on memory for external APIs or tool behavior. If you modify or describe exact Vivado/Tcl behavior, benchmark CLI behavior, schema behavior, or generated artifact behavior beyond what local code proves, verify it from local references or authoritative documentation first.

This prompt is mostly local code deletion and contract cleanup, so external documentation is optional unless a tool/API detail is unclear.

## Completion Criteria

You may finish only after:

- blocker collection code is removed from production feature extraction,
- `vivado_blocker_report`, candidate-group `blockers`, and global `optimization_blockers` are removed from current schemas, artifacts, fixtures, bundles, and planner/LLM views,
- Tcl blocker procs are deleted,
- no replacement blocker/optimization-constraints feature or stale config surface is introduced,
- focused tests pass or any failures are clearly unrelated and documented,
- a small real feature-extraction benchmark has passed outside the sandbox, or an exact environment blocker is recorded without claiming proof,
- benchmark artifacts and timeline were inspected for the required no-blocker invariants,
- changes remain limited to the blocker deletion boundary,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes:
  - what changed,
  - which files were edited/deleted,
  - what tests and benchmark ran,
  - what artifacts/logs were inspected,
  - what sources/docs were used,
  - and what remains intentionally deferred to later prompts.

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