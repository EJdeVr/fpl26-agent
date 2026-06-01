Prompt 9

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox; otherwise they will not work.

## Objective

Delete legacy feature-extraction contracts and run a small real stress verification of the rewritten path.

This is the cleanup/proof chunk after the earlier runtime optimization chunks. By this point the implementation should already have:

- removed Vivado blockers,
- removed Vivado congestion/utilization,
- consolidated Vivado timing truth,
- removed Vivado from intermediate clustering,
- replaced eager anchor materialization with routed-resource overlap indexing,
- replaced old generated Tcl resolution with sequential single-candidate `emit_through` exact resolution,
- simplified physopt generated-group consumption.

Your job is to remove remaining compatibility clutter and prove the new path holds on a small real design. Do not preserve old wrapper names, old artifact names, old schema fields, or old tests when their only purpose is compatibility with the removed implementation.

## Context To Preserve

The target feature-extraction behavior is:

- Vivado feature-extraction calls are limited to:
  - timing-truth export,
  - sequential exact resolution of actually attempted `emit_through` candidates for emitted groups.
- Vivado feature extraction must not call:
  - search-wide or per-anchor emit-through resolution,
  - old generated Tcl bulk resolution,
  - blocker/property scans,
  - congestion reports,
  - utilization reports,
  - legacy critical-path compatibility export.
- Path groups remain based on shared routed resources from RapidWright-backed branch evidence.
- Clustered groups exposed to the planner have exact-resolved `emit_through` handles.
- Exact seed-boundary fallback groups have no `emit_through`.
- `from_set` and `to_set` are Vivado-derived timing seed pins.
- `group_width = len(from_set) * len(to_set)` is a Python invariant.
- Actual active `group_path` creation remains action-time mutation inside physopt.

The current accepted artifacts are:

```text
timing_truth_snapshot.json
path_group_seed_pool_export.json, if retained as compatibility for timing truth
path_group_branch_extraction.json
path_group_overlap_index_diagnostics.json
path_group_generated_specs.json
path_group_emit_through_resolution.json
candidate_path_group_snapshot.json
rapidwright_enrichment.json
final_feature_matrix.json
final_feature_extraction.json
```

The removed artifacts/contracts are:

```text
vivado_critical_paths.json
path_group_tcl_resolution.json
vivado_blocker_report.json or embedded vivado_blocker_report
vivado_congestion_summary raw report artifacts
```

Candidate groups exposed to the planner should include:

```text
candidate_group_id
generated_vivado_path_group_name
group_kind
from_set
to_set
emit_through
group_width
max_group_width
covered_seed_path_ids
match_anchor / selected resource evidence
group_path_command
cleanup_group_path_command
rapidwright geometry/fanout/route-pressure evidence
cross-group evidence
derived evidence flags
```

Candidate groups should not include:

```text
blockers
generated_tcl_resolution
vivado_congestion overlap evidence
legacy critical path records
large raw generated Tcl text unless diagnostics policy explicitly asks for it
```

Do not edit `docs/legacy*`, `docs/api_refs/`, `docs/sources/`, `tools/phase6`, or `tools/phase7`. Historical docs may still mention old artifacts. Current runtime docs, schemas, tests, and production source should not depend on them.

## Scope

This prompt is responsible for:

- deleting compatibility wrappers that only preserve old path-group stage names,
- deleting or rewriting tests that only preserve old generated Tcl resolution contracts,
- deleting old artifact references from current docs and schema references,
- updating benchmark artifact expectations for the new artifact set,
- verifying production source no longer calls removed APIs,
- compiling the Java RapidWright worker,
- running unit/golden tests relevant to the cleaned contracts,
- running a real feature-only benchmark on a small design,
- inspecting timeline/artifacts to prove feature extraction uses only timing-truth Vivado export plus sequential emit-through exact-resolution calls.

This prompt is intentionally out of scope for:

- implementing the earlier chunks from scratch,
- changing DCP loading,
- changing the runtime loop lifecycle,
- changing the planner boundary beyond stale-field cleanup,
- running large-design hardening on `boom_soc_2025.1`,
- introducing fallback paths to old Vivado blockers, old congestion, old Tcl resolution, or old critical-path exports.

If an earlier chunk was not actually completed, do the minimal cleanup needed to finish this prompt's acceptance criteria. Do not reintroduce legacy behavior to make tests pass.

## Files To Inspect

Start with these files and direct callers/tests only:

- `docs/feature_extraction/implementation_plan.md`
  - Read Chunk 9, "Delete Legacy Contracts And Stress Verify."
- `docs/feature_extraction/context.md`
  - Read "Artifact Contract," "Tests To Rewrite," "Acceptance Criteria," "Caveats," and the Chunk 9 section.
- `src/fpl26_agent/features/contracts.py`
  - Artifact names and contract map. Remove old artifact names.
- `src/fpl26_agent/features/extraction.py`
  - Ensure the extraction result, artifact build, validation, and timeline stages no longer reference old contracts.
- `src/fpl26_agent/features/core/bundle.py` and `src/fpl26_agent/features/core/provider.py`
  - Remove old bundle/provider fields and view plumbing.
- `src/fpl26_agent/features/path_groups/__init__.py`, `service.py`, and `generated_tcl.py`
  - Delete or rewrite wrappers that only re-export old generated Tcl resolution APIs.
- `src/fpl26_agent/features/path_group_anchor_resolution.py`
  - Remove compatibility exports for old batch emit-through resolution if they remain.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Keep only current deterministic group spec/command rendering and single-candidate emit-through resolution APIs, if this module still owns them.
- `src/fpl26_agent/features/vivado_timing.py`
  - Ensure old `export_vivado_critical_paths(...)` compatibility is gone unless a clearly non-feature production caller still needs it.
- `src/fpl26_agent/features/vivado_blockers.py` and `src/fpl26_agent/features/vivado_congestion.py`
  - These should already be deleted. If still present and unused, delete them.
- `src/fpl26_agent/features/views/*`
  - Remove stale projections of `generated_tcl_resolution`, `vivado_congestion_summary`, blockers, or legacy critical-path records.
- `src/fpl26_agent/features/enrichment/*`
  - Ensure RapidWright enrichment no longer requires or carries `vivado_congestion_summary`.
- `schemas/*.schema.json`
  - Remove old required fields and artifact/contract references.
- `tests/evidence_fixtures.py`
  - Remove removed fields from fixtures.
- Targeted tests named in context:
  - `tests/unit/test_vivado_path_group_resolution.py`
  - `tests/unit/test_tcl_contracts.py`
  - `tests/unit/test_feature_core_types.py`
  - `tests/unit/test_feature_provider.py`
  - `tests/unit/test_physopt_portfolio.py`
  - `tests/unit/test_equivalence.py`
  - path-group wrapper/compatibility tests if they still assert old wrapper names.
- Current docs:
  - `docs/artifacts.md`
  - `docs/benchmarking.md`
  - `docs/testing.md`
  - `README.md` and `docs/architecture.md` only if they still describe removed current behavior.
- `tools/benchmark/`
  - Update artifact expectations or summary fields if the benchmark still expects old artifacts.
- `java/rw_worker/build.gradle`
  - Use this to identify the Java worker compile command.

Do not inspect or rewrite broad historical material unless a current test or current doc depends on it.

## Required Cleanup

Remove production calls and compatibility shims for:

```text
cheap_resolve_generated_path_groups
resolve_emit_through_candidate_requests
collect_candidate_group_blockers
collect_vivado_congestion
export_vivado_critical_paths
```

Remove production data fields and artifacts for:

```text
path_group_tcl_resolution
generated_tcl_resolution
vivado_blocker_report
blockers
optimization_blockers
vivado_congestion_summary
vivado_critical_paths
vivado_critical_paths.json
path_group_tcl_resolution.json
```

Remove Tcl procs if they remain:

```text
fpl26_resolve_generated_path_group_tcl
fpl26_resolve_path_group_emit_through_objects
fpl26_collect_candidate_group_blockers
fpl26_collect_vivado_congestion_report
fpl26_collect_global_context_utilization
fpl26_export_vivado_critical_paths
generated path-group pin cache helpers
fpl26_feature_blocker_*
```

Current Tcl should keep only current timing-truth export and single-candidate emit-through exact resolution, plus shared status-line helpers needed by those current procs.

Update current docs and schemas so they describe the new artifact set. Do not list removed artifacts as expected current outputs.

## Test Rewrite Policy

Delete tests only when they preserve removed development wording, historical source shape, obsolete wrapper names, or the old bulk Tcl-resolution contract.

Rewrite tests when they protect real intended behavior but assert removed fields. Replacement coverage should prove the current behavior instead.

Add or keep tests for:

- feature extraction does not call search-wide or per-anchor emit-through Vivado resolution,
- emitted groups try `emit_through` candidates sequentially, one Vivado query at a time,
- failed `emit_through` candidate resolution falls through to the next ordered candidate,
- unresolved selected anchors fall back to the next ranked anchor/resource or exact seed-boundary fallback,
- feature extraction does not call Vivado blockers,
- feature extraction does not call Vivado congestion/utilization,
- feature extraction does not revalidate `from_set`, `to_set`, or `group_width` in Vivado,
- clustered groups exposed to the planner have exact-resolved `emit_through` handles,
- physopt consumes finalized group commands/specs without reading emit-through resolution diagnostics,
- overlap-index clustering preserves routed-resource grouping semantics,
- benchmark timeline has only timing-truth export and sequential emit-through exact-resolution as feature-extraction Vivado calls.

Do not broad-skip tests to get a green run. A failing check that still represents intended behavior should be preserved and the implementation fixed.

## Required Grep Proof

Run targeted `rg` checks after cleanup.

Production source, schemas, and current docs should have no live references to removed contracts except deliberate migration notes in the feature-extraction plan/context/prompts or historical docs.

At minimum, prove no production calls remain in `src`, `tcl`, `schemas`, and `tools/benchmark` for:

```text
cheap_resolve_generated_path_groups
resolve_emit_through_candidate_requests
collect_candidate_group_blockers
collect_vivado_congestion
export_vivado_critical_paths
```

Also check removed data/artifact names:

```text
path_group_tcl_resolution
generated_tcl_resolution
vivado_blocker_report
vivado_congestion_summary
vivado_critical_paths.json
```

If `rg` still finds these names in historical docs, previous prompt files, or a current migration note, do not edit those blindly. Explain why the remaining reference is historical or intentional. Current production source/schema/benchmark expectations should be clean.

## Tests And Build Commands

Run focused tests first, then the relevant broader suite if the focused checks pass.

Useful commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_vivado_path_group_resolution.py tests\unit\test_tcl_contracts.py tests\unit\test_feature_core_types.py tests\unit\test_feature_provider.py tests\unit\test_feature_snapshot_pipeline.py tests\unit\test_feature_views.py tests\unit\test_physopt_portfolio.py tests\unit\test_equivalence.py tests\golden\test_feature_snapshot_schema.py tests\golden\test_recipe_provenance_schema.py -q
python -m pytest tests\unit tests\golden -q
```

Adjust the exact focused list to files that still exist after cleanup.

Compile the Java worker. Determine the exact command from local files. It will likely be one of:

```powershell
cd java\rw_worker
gradle build
```

or:

```powershell
cd java\rw_worker
.\gradlew build
```

Use the locally valid command. If dependencies/tools are missing, report the environment blocker clearly and do not claim Java proof.

## Benchmark Verification

Run a real feature-only benchmark on a small design. Use one of:

- `amd_mini-isp_2025.1`
- `vexriscv_re-place_2025.1`

Example command:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Request this benchmark outside the sandbox because it starts Vivado and Java/RapidWright.

Inspect the resulting output, especially:

- `feature_extraction/logs/timeline.md`,
- `feature_extraction/logs/timeline.json`,
- candidate path-group snapshot artifacts or summaries,
- `path_group_emit_through_resolution.json` if emitted,
- `path_group_overlap_index_diagnostics.json` if emitted,
- final feature matrix / final feature extraction artifacts or benchmark summaries.

The benchmark proves success when:

- the feature-only scenario completes on the small design,
- timeline contains timing-truth Vivado export,
- timeline contains only sequential emit-through exact-resolution calls as feature-time Vivado path-group finalization,
- timeline does not contain old operations such as:
  - `resolve_generated_path_group_tcl`,
  - `resolve_path_group_emit_through_objects`,
  - `collect_candidate_group_blockers`,
  - `collect_vivado_congestion_report`,
  - `export_vivado_critical_paths`,
  - Vivado utilization collection,
- clustered planner-visible groups have exact-resolved `emit_through` handles,
- fallback groups have no `emit_through`,
- `PG_AUTO_0` covers the absolute worst failing seed path when failing seeds exist,
- artifacts validate against current schemas,
- removed artifacts are not emitted.

A regression includes:

- any removed Vivado call appearing in the feature-extraction timeline,
- old artifacts still emitted as current outputs,
- old schema fields still required,
- path groups losing routed-resource overlap evidence,
- unresolved clustered groups reaching planner-visible snapshots,
- feature extraction falling back to old compatibility wrappers.

Benchmark failures must be investigated. Do not hand-wave failures that affect this prompt's required behavior.

## External References

Internet usage is allowed. Use online documentation, upstream source references, API docs, vendor docs, examples, or issue trackers whenever useful.

If you depend on exact Vivado Tcl behavior, RapidWright/Gradle build behavior, benchmark command behavior, JSON schema behavior, or artifact format details, verify the exact behavior from local API references, official documentation, upstream source, or authoritative external sources before implementation. Do not rely on memory for external APIs.

## Completion Criteria

You may finish only after:

- compatibility wrappers that only preserve old path-group stage names are deleted or rewritten to current APIs,
- old generated Tcl resolution tests are deleted or rewritten,
- current docs/schema/benchmark expectations no longer list removed artifacts as current outputs,
- `rg` proves no production calls remain to:
  - `cheap_resolve_generated_path_groups`,
  - `resolve_emit_through_candidate_requests`,
  - `collect_candidate_group_blockers`,
  - `collect_vivado_congestion`,
  - `export_vivado_critical_paths`,
- production source/schema no longer requires:
  - `path_group_tcl_resolution`,
  - `generated_tcl_resolution`,
  - `vivado_blocker_report`,
  - `vivado_congestion_summary`,
  - `vivado_critical_paths.json`,
- targeted tests pass,
- relevant unit/golden tests pass,
- Java worker compile has passed or an environment blocker is clearly reported,
- a real feature-only benchmark has run outside the sandbox on a small design,
- benchmark outputs/logs/artifacts have been inspected for the required timeline and artifact invariants,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- changes are limited to files needed for this prompt,
- the final response summarizes what changed, how it was verified, what docs/sources were used, what historical references remain intentionally untouched, and what remains deferred to the large-design hardening chunk.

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