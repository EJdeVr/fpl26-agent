Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado should be requested to run outside of the sandbox, otherwise it will not work.

## Objective

Implement Chunk 1 from `docs/feature_extraction/implementation_plan.md`: **Baseline And Call-Site Inventory**.

This is a baseline and proof chunk only. Its job is to lock down the current production behavior before later prompts delete or rewrite old feature-extraction paths. Do not remove blockers, congestion, old Tcl resolution, critical-path compatibility, or clustering code in this prompt.

Create a durable inventory/report under:

```text
docs/feature_extraction/baseline_inventory.md
```

Use that report to document:

- all current uses of the legacy contracts listed below,
- the current production feature-extraction flow,
- the small-design benchmark baseline,
- current emitted group count and coverage,
- current emit-through / Tcl-resolution outcomes,
- fallback group count,
- final feature matrix shape,
- whether blocker fields are required by planner selection,
- and whether the planner-visible path group list is small and bounded by the upstream path-group emission policy.

If the benchmark tool does not expose enough information to prove these facts, make the smallest targeted benchmark/tooling change needed to expose it. Keep changes narrow and do not touch DCP loading, checkpoint lifecycle, action execution, or unrelated runtime behavior.

## Context To Preserve

The larger optimization target is to make feature extraction use Vivado only for timing truth and sequential exact resolution of one selected `emit_through` candidate at a time. Later prompts will move static/physical work to RapidWright or Python and delete old feature-time Vivado probing.

The final target is **not** to validate only the selected `PG_AUTO_*` group after planning. The final target is to finalize every emitted `PG_AUTO_*` group during feature extraction, before the final feature snapshot is exposed to the planner.

In the final target:

- Vivado owns timing truth:
  - `open_checkpoint`
  - setup seed path selection with `get_timing_paths`
  - timing scalar properties
  - `STARTPOINT_PIN`
  - `ENDPOINT_PIN`
  - ordered timing pins via `get_pins -of_objects $path`
  - optional `report_timing_summary -return_string -no_detailed_paths`
- Vivado may exact-resolve one current `emit_through` candidate at a time.
- Vivado must not be used for:
  - branch extraction,
  - search-wide or per-anchor emit-through resolution,
  - congestion reports,
  - utilization reports,
  - blocker/property scans,
  - legacy critical-path compatibility exports,
  - `report_timing -group` checks.
- RapidWright owns physical evidence:
  - ordered cells from ordered pins,
  - adjacent inter-cell branch resolution,
  - net/source/sink derivation,
  - PIPs and nodes,
  - route geometry,
  - branch overlap evidence,
  - fanout,
  - route pressure/congestion proxy evidence.
- Python owns group construction:
  - combining Vivado seed paths and RapidWright branch reports,
  - computing resource-overlap indexes,
  - selecting the bounded emitted path-group set,
  - enforcing `MAX_GROUP_WIDTH`,
  - rendering final structured group specs and feature artifacts.

Do not implement those later changes in this prompt. This prompt only records the baseline needed to make those later changes safely.

## Current Behavior To Inventory

The current production path still builds the full production feature result before planning:

```text
run_optimizer_loop(...)
  -> _measure(...)
  -> MeasurementProvider.get_current_measurement(...)
  -> FeatureProvider.get_full_production_result(...)
  -> extract_feature_evidence(...)
```

The relevant current production workflow in `src/fpl26_agent/features/extraction.py` is:

```text
export_failing_seed_pool
extract_path_group_branches
resolve_path_group_anchors
create_path_group_clusters
render_generated_path_group_tcl
resolve_generated_path_group_tcl
validate_seed_clustering_checkpoint
build_global_context
enrich_candidate_path_groups
collect/apply blockers
build_cross_group_context
add_derived_evidence_flags
validate_evidence_bundle
write artifacts
```

Current known slow-path evidence from the large `boom_soc_2025.1` feature-only run:

```text
Vivado startup:                         3.253 s
Vivado open_checkpoint:                98.008 s
RapidWright reload_from:               43.753 s
export_failing_seed_pool:              77.198 s
extract_path_group_branches:            4.540 s
resolve_path_group_anchors:            21.420 s
create_path_group_clusters:           128.223 s
render_generated_path_group_tcl:        0.009 s
resolve_generated_path_group_tcl:     103.271 s
build_global_context:                   9.687 s
enrich_candidate_path_groups:         152.692 s
fast_gate:                              8.656 s
total case runtime:                   659.909 s
```

That run also produced:

```text
raw anchors:                  382,405
raw emit-through candidates: 1,912,025
semantic candidate pairs:      11,270
selected groups:                    3
```

The small-design baseline in this prompt does not need to reproduce those large numbers. It must prove where the current work happens and provide a small, repeatable baseline for later prompts.

## Inventory Items

Inventory all current uses of these names/contracts:

```text
path_group_tcl_resolution
cheap_resolve_generated_path_groups
resolve_emit_through_candidate_requests
vivado_blocker_report
vivado_congestion_summary
VivadoCriticalPathRecord
vivado_critical_paths.json
```

Also capture directly related Tcl procs and helpers when found:

```text
fpl26_resolve_generated_path_group_tcl
fpl26_resolve_path_group_emit_through_objects
fpl26_collect_candidate_group_blockers
fpl26_collect_vivado_congestion_report
fpl26_collect_global_context_utilization
fpl26_export_vivado_critical_paths
```

Categorize each hit in `baseline_inventory.md` as one of:

- production feature-extraction flow,
- Tcl/Vivado proc,
- schema/artifact contract,
- compatibility wrapper,
- benchmark/tooling,
- planner/action/provenance,
- unit/golden/integration test,
- fixture,
- docs/reference only.

For production call sites, include the file and function/class name. For tests and fixtures, summarize by file and behavior rather than dumping every assertion.

## Files To Inspect

Read only the files needed for this prompt. Start with:

- `docs/feature_extraction/implementation_plan.md`: prompt boundary.
- `docs/feature_extraction/context.md`: optimization context and constraints.
- `src/fpl26_agent/features/extraction.py`: production feature-extraction flow and current call sites.
- `src/fpl26_agent/features/vivado_path_groups.py`: old generated path-group Tcl resolution contract.
- `src/fpl26_agent/features/path_groups/anchor_resolution.py`: current emit-through candidate resolution path.
- `src/fpl26_agent/features/vivado_blockers.py`: blocker collection and snapshot/enrichment attachment.
- `src/fpl26_agent/features/vivado_congestion.py`: Vivado congestion report collection.
- `src/fpl26_agent/features/vivado_timing.py`: `VivadoCriticalPathRecord`, seed export, and compatibility timing export.
- `src/fpl26_agent/features/global_context.py`: timing/utilization/global context behavior.
- `src/fpl26_agent/features/contracts.py`: artifact names and contract mapping.
- `src/fpl26_agent/features/core/provider.py` and `src/fpl26_agent/features/core/bundle.py`: feature-provider/bundle dependencies.
- `src/fpl26_agent/planner_boundary/feature_gateway.py`: planner-facing feature views.
- `src/fpl26_agent/features/views/path_group_index_view.py` and `src/fpl26_agent/features/views/runtime_scope_view.py`: LLM/planner-visible group projections.
- `src/fpl26_agent/features/path_groups/models.py`: `N_GROUPS`, `MAX_GROUP_WIDTH`, group kinds, and generated group naming.
- `schemas/candidate_path_group_snapshot.schema.json`, `schemas/global_context.schema.json`, and `schemas/recipe_provenance.schema.json`: current schema references to old fields.
- `tcl/feature_extraction.tcl`: old Tcl procs.
- `tools/benchmark/README.md`, `tools/benchmark/run_recipe_portfolio_benchmark.py`, `tools/benchmark/runtime_bridge.py`, and `tools/benchmark/artifacts.py`: benchmark command, output shape, and feature artifact writing.

Use `rg` to find tests and fixtures that reference the inventory terms, but do not read unrelated test suites end to end.

## Required Report Content

`docs/feature_extraction/baseline_inventory.md` must contain:

1. **Production Flow**

   Summarize the current feature-extraction data flow from runtime measurement to feature artifacts. Include where Python, Vivado/Tcl, RapidWright, schemas, and benchmark artifacts interact.

2. **Call-Site Inventory**

   A table with columns:

   ```text
   Contract/name | Category | File/function or proc | Current role | Later disposition
   ```

   The later disposition should match the context:

   - `path_group_tcl_resolution`: removed/replaced by sequential emit-through diagnostic artifact in later prompts.
   - `cheap_resolve_generated_path_groups`: removed in later prompts.
   - `resolve_emit_through_candidate_requests`: removed from clustering in later prompts.
   - `vivado_blocker_report`: deleted in later prompts.
   - `vivado_congestion_summary`: deleted from Vivado feature extraction in later prompts.
   - `VivadoCriticalPathRecord` / `vivado_critical_paths.json`: removed if no non-feature caller still needs compatibility.

3. **Vivado/Tcl Baseline**

   List every current Vivado/Tcl proc or command path tied to the inventory terms. Include whether it runs once/few times or scales with candidate groups, emit-through candidates, blockers, congestion areas, or path count. Do not guess runtime cost if the code does not prove it; mark those as hypotheses.

4. **Planner/LLM Dependency Check**

   Explain whether blocker fields are required for planner selection. Inspect `feature_gateway.py` and the path-group/global/runtime views. The expected result is that blockers may be present as feature evidence but should not be required to select path groups. If you find a hard dependency, document it clearly.

5. **Group Bound Check**

   Document how the planner-visible generated path group list is bounded today. Inspect `N_GROUPS`, `MAX_GROUP_WIDTH`, generated group names, and path-group index views. Do not hard-code a new cap; just document the current upstream policy.

6. **Small Benchmark Baseline**

   Record one small real feature-extraction benchmark result. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if that is the available small design.

   Record:

   - command used,
   - benchmark ID,
   - scenario ID,
   - status,
   - total runtime,
   - relevant timeline durations,
   - candidate group count,
   - current most critical group ID,
   - fallback group count,
   - group coverage summary,
   - generated Tcl resolution status/outcomes,
   - final feature matrix top-level keys and group count/shape,
   - artifact paths inspected.

7. **Regression Risks For Later Prompts**

   Short list of facts later prompts must preserve, such as:

   - path groups are based on shared routed resources,
   - `PG_AUTO_0` should contain the absolute worst failing seed path when failing seeds exist,
   - `from_set` and `to_set` come from Vivado timing seed start/end pins,
   - `group_width` is `len(from_set) * len(to_set)`,
   - final planner-facing groups must be generated before planner action selection.

## Benchmark Requirements

First run a dry-run shape check if useful:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --dry-run
```

Then run a small real feature-extraction benchmark outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

If `vexriscv_re-place_2025.1` is unavailable, use:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter amd_mini-isp_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Inspect the produced scenario directory under:

```text
tools/benchmark/outputs/<timestamp>/<benchmark_id>/feature_extraction/
```

Expected files include:

```text
summary.json
summary.md
timeline.jsonl
logs/timeline.md
artifacts/candidate_path_group_snapshot.json
artifacts/path_group_tcl_resolution.json
artifacts/path_group_object_fallback_clusters.json
artifacts/final_feature_matrix.json
artifacts/final_feature_extraction.json
```

The benchmark proves success only if the feature-extraction scenario completes and the report records the inspected artifact evidence. Do not claim proof from dry run alone.

If the real benchmark fails, investigate. Do not ignore failures that affect this prompt. If the failure is environmental, record the exact blocker and still complete the static inventory, but do not claim benchmark proof.

## Testing Requirements

Use narrow checks:

- Run `python -m compileall -q src\fpl26_agent tools\benchmark` if you edit Python.
- Run focused tests for any touched benchmark/helper/report code.
- Use `rg` checks to verify the inventory terms were searched and categorized.

Do not delete failing tests or benchmark validations merely to get green output.

Rewrite a check only when:

- it asserts behavior intentionally changed by this prompt,
- the new intended behavior is documented,
- the replacement gives equivalent or better coverage,
- and the final summary explains the rewrite.

Remove a check only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

This prompt should not need broad test-suite execution unless you touch code that warrants it.

## External Documentation

Internet usage is allowed. You may use online documentation, upstream source references, API docs, tool manuals, issue trackers, examples, local API references, and vendor documentation whenever useful.

Do not rely on memory for external APIs or tool behavior. If you use or describe exact Vivado, Tcl, RapidWright, benchmark CLI, serialization, or file-format behavior beyond what is obvious from local code, verify it from local references or authoritative documentation first.

This prompt is mostly a local inventory/report task, so external documentation is optional unless you need to clarify a tool or API fact.

## Out Of Scope

Do not implement later chunks:

- Do not delete `vivado_blockers.py`.
- Do not delete `vivado_congestion.py`.
- Do not remove `path_group_tcl_resolution` yet.
- Do not replace Tcl resolution with sequential emit-through resolution.
- Do not change `VivadoCriticalPathRecord` or timing truth export behavior.
- Do not rewrite anchor materialization.
- Do not change RapidWright branch extraction.
- Do not change physopt group consumption.
- Do not touch DCP loading, checkpoint ownership, promotion, runtime loop lifecycle, or action execution.
- Do not add legacy fallbacks, schema clutter, compatibility wrappers, or stale TODOs.

Small benchmark/report helper edits are allowed if they are necessary to prove this prompt, but keep them minimal and explain why they were needed.

## Completion Criteria

You may finish only after:

- `docs/feature_extraction/baseline_inventory.md` exists and contains the required sections.
- The current production path and inventory call sites are documented with file/function/proc references.
- The blocker planner-dependency check is documented.
- The current path-group bound and planner-visible group list behavior are documented.
- A small real feature-extraction benchmark has run outside the sandbox and its artifacts were inspected, or an exact environmental blocker is recorded without claiming proof.
- Any code/tooling edits are limited to necessary files and have been verified.
- No prompt-related benchmark/test failure remains unexplained.
- No stale TODOs or legacy fallback code were introduced.
- The final response summarizes:
  - what changed,
  - what files were created or edited,
  - what benchmark/tests were run,
  - what artifacts were inspected,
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