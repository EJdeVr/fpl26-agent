Prompt 10

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox; otherwise they will not work.

## Objective

Prove the rewritten feature-extraction path works on a large contest-like design and fix scale/correctness bugs before calling the runtime optimization complete.

This prompt is not another planned rewrite chunk. It is the large-design hardening pass after the earlier feature-extraction optimization chunks. Run the real feature-only benchmark on `boom_soc_2025.1` or the largest available design, inspect the resulting timeline/artifacts/views, fix bugs found by the large run, and rerun the same large design until the feature snapshot and generated path groups are valid.

Do not reintroduce legacy Vivado fallbacks, blocker collection, congestion reports, utilization reports, old critical-path exports, eager anchor explosion, or bulk Tcl-resolution artifacts to make the large design pass.

## Context To Preserve

The target feature-extraction flow is:

1. Vivado opens the DCP.
2. Vivado exports one timing-truth snapshot:
   - failing setup seed paths,
   - ordered timing pins,
   - slack/requirement/delay/logic-level fields,
   - optional global timing summary.
3. Python packages seed paths.
4. RapidWright resolves branch evidence from ordered pins:
   - ordered cells,
   - logical net/source/sink segments,
   - routed PIPs and nodes,
   - route geometry diagnostics.
5. Python builds compact overlap indexes:
   - resource key -> seed path bitmask,
   - resource key -> representative segments,
   - resource key -> possible Vivado through handles.
6. Python greedily emits the bounded final path-group set:
   - prioritize the worst uncovered seed path,
   - select resources with high overlap and high criticality,
   - admit paths under `MAX_GROUP_WIDTH`,
   - try ordered `emit_through` handles for the chosen anchor/resource one at a time.
7. Vivado exact-resolves only the current candidate `emit_through` handle:
   - one candidate per Vivado query,
   - no batched multi-candidate resolution,
   - on failure, Python tries the next `emit_through` candidate,
   - if no candidate resolves, Python tries the next ranked anchor/resource or emits an exact seed-boundary fallback,
   - no branch extraction,
   - no congestion,
   - no blockers,
   - no `report_timing -group` checks.
8. RapidWright enriches finalized group specs:
   - geometry,
   - fanout,
   - route pressure,
   - cross-group overlap.
9. Python writes the final feature snapshot for the LLM/planner.

The intended path-group definition is:

```text
a candidate path group is a bundle of failing critical seed paths that share a
routing resource or routed branch somewhere on the timing path
```

The physical overlap proof comes from RapidWright:

- routed branch segments,
- PIPs,
- nodes,
- branch signatures,
- net/source/sink relationships.

The final Vivado path group uses logical objects such as pins, cells, and nets. PIPs/nodes prove overlap; they are not the final Vivado `group_path` predicate handles.

The large-design reference runtime to compare against is the `boom_soc_2025.1` feature-only run from `20260529T185408506523Z`:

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

That run created:

```text
raw anchors:                  382,405
raw emit-through candidates: 1,912,025
semantic candidate pairs:      11,270
selected groups:                    3
```

The optimized path should be clearly lower than the 659 s reference, or any remaining bottleneck must be identified with enough detail to become the next optimization task.

## Scope

This prompt is responsible for:

- running the real feature-only benchmark on `boom_soc_2025.1` or the largest available design,
- inspecting timeline, schemas, candidate path-group snapshot, final feature matrix, final feature extraction artifact, and planner-facing views,
- fixing correctness, scaling, naming, artifact, schema, timeout, or diagnostics bugs found by the large run,
- rerunning the same large design after each fix until the feature snapshot and path groups are valid,
- recording the final runtime and comparing it with the current 659 s reference case,
- preserving all new runtime-optimization invariants.

This prompt is intentionally out of scope for:

- reintroducing old Vivado resolution/congestion/blocker/critical-path code,
- broad architecture refactors unrelated to the failing large-design proof,
- changing DCP loading or checkpoint lifecycle,
- changing planner policy,
- adding new feature families,
- doing physopt action optimization beyond what is required for feature-only benchmark correctness,
- using a small design as the final proof. Small designs are allowed only as quick preflight or regression checks.

## Files To Inspect

Start with these files and the benchmark outputs from the new run:

- `docs/feature_extraction/implementation_plan.md`
  - Read Chunk 10, "Large-Design Correctness And Runtime Hardening."
- `docs/feature_extraction/context.md`
  - Read "Measured Motivation," "Path-Group Semantics," "Target Feature-Extraction Flow," "Artifact Contract," "Acceptance Criteria," "Caveats," and the Chunk 10 section.
- `tools/benchmark/benchmark_manifest.example.yaml`
  - Confirm the `feature_extraction` scenario uses the production loop and planner-boundary feature requests:
    - `get_global_features`,
    - `list_path_groups`,
    - `get_most_critical_group`,
    - `get_overlap_summary`.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`, `tools/benchmark/runner.py`, and `tools/benchmark/artifacts.py`
  - Inspect only if benchmark invocation, artifact retention, summary extraction, or output inspection fails.
- `src/fpl26_agent/features/extraction.py`
  - Inspect if feature extraction fails, writes malformed artifacts, or emits wrong timeline stages.
- `src/fpl26_agent/features/path_groups/*`
  - Inspect if path-group creation, overlap indexing, emit-through finalization, fallback behavior, or `PG_AUTO_0` coverage is wrong.
- `src/fpl26_agent/features/enrichment/*`
  - Inspect if RapidWright enrichment, route pressure, fanout, geometry, or cross-group evidence fails at scale.
- `src/fpl26_agent/features/views/*` and `src/fpl26_agent/planner_boundary/feature_gateway.py`
  - Inspect if planner-facing views fail or expose stale/removed fields.
- `schemas/*.schema.json`
  - Inspect if current artifacts fail schema validation.
- `tests/evidence_fixtures.py` and targeted unit tests only if the bug fix changes contracts or fixtures.
- Existing reference output, if present:
  - `tools/benchmark/outputs/20260529T185408506523Z/boom_soc_2025.1/feature_extraction/logs/timeline.md`
  - Use it only as the old baseline for runtime comparison, not as current contract truth.

Do not inspect broad historical docs unless a current failure points there.

## Required Large-Design Benchmark

Run the real feature-only benchmark on `boom_soc_2025.1` if available:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter boom_soc_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

If `boom_soc_2025.1` is unavailable, choose the largest available design and record the design ID, size/rationale, and command used.

Request the command outside the sandbox because it starts Vivado and Java/RapidWright. If a timeout is clearly due to benchmark command timeout rather than a hang, use the existing benchmark timeout option judiciously, for example:

```powershell
--vivado-command-timeout-sec <seconds>
```

Do not hide an actual infinite loop or runaway algorithm by only increasing timeouts.

You may run a small preflight first when debugging:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

or:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter amd_mini-isp_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Small-design success is not completion for this prompt. The large design is the required proof.

## Artifacts And Invariants To Inspect

Inspect the large run output. At minimum, review:

- `feature_extraction/logs/timeline.md`,
- `feature_extraction/logs/timeline.json`,
- candidate path-group snapshot artifact or benchmark summary,
- final feature matrix artifact or benchmark summary,
- final feature extraction artifact or benchmark summary,
- planner-facing view responses for:
  - global features,
  - path-group index/list,
  - most-critical group,
  - overlap summary,
- `path_group_overlap_index_diagnostics.json` if emitted,
- `path_group_emit_through_resolution.json` if emitted,
- schema validation results or any schema errors surfaced by the benchmark.

The large run is valid only if:

- feature-only benchmark completes,
- feature artifacts validate against current schemas,
- all emitted path groups are planner-visible finalized groups:
  - clustered groups have exact-resolved `emit_through` handles,
  - fallback groups are exact seed-boundary groups with no `-through`,
- `PG_AUTO_0` covers the absolute worst failing seed path when failing seeds exist,
- path groups retain routed-resource overlap evidence,
- planner-facing views do not expose removed fields,
- final feature matrix is finite JSON and contains the current group snapshot shape,
- RapidWright enrichment records route geometry/fanout/route-pressure evidence without requiring Vivado congestion,
- no blocker evidence exists in production schemas or artifacts,
- no legacy `vivado_critical_paths.json` compatibility artifact is emitted,
- `create_path_group_clusters` no longer materializes hundreds of thousands of full anchor objects,
- sequential emit-through diagnostics record only actually attempted candidates.

Allowed feature-extraction Vivado operations:

```text
open_checkpoint
timing-truth export
single-candidate emit-through exact resolution
optional report_timing_summary -no_detailed_paths, if still retained
```

Disallowed feature-extraction operations:

```text
resolve_generated_path_group_tcl
resolve_path_group_emit_through_objects
collect_candidate_group_blockers
collect_vivado_congestion_report
collect_global_context_utilization
export_vivado_critical_paths
report_timing -group checks
search-wide or per-anchor emit-through resolution
```

If any disallowed operation appears in the timeline or source path used by the run, fix it and rerun.

## Runtime Analysis

Record final runtime and key stage timings. Compare against the 659.909 s reference case.

Include at least:

- total feature-only runtime,
- Vivado startup/open checkpoint,
- RapidWright reload,
- timing-truth export,
- branch extraction,
- overlap index build,
- path-group clustering,
- emit-through exact resolution,
- global context,
- RapidWright enrichment,
- cross-group context / derived flags,
- final matrix/artifact write.

If runtime is not clearly lower than the reference, identify the remaining bottleneck precisely:

- which stage,
- how long it took,
- what it scales with,
- whether it is Vivado/Tcl, RapidWright, Python algorithmic work, file I/O, serialization, schema validation, or benchmark overhead,
- what evidence supports the diagnosis,
- what should be the next optimization task.

Do not guess. Use timeline/artifact data, diagnostics, logs, or targeted profiling.

## Fix Strategy

When the large run fails:

1. Classify the failure:
   - correctness,
   - schema/artifact naming,
   - stale removed field,
   - stale old Vivado call,
   - path-group finalization,
   - RapidWright scale issue,
   - Python algorithmic scaling,
   - file I/O/serialization,
   - timeout/tool invocation,
   - planner-facing view projection.
2. Make the smallest clean fix in the owning module.
3. Add or update a focused test if the failure represents a reusable contract.
4. Run the targeted test or small preflight needed to confirm the fix.
5. Rerun the same large design.
6. Repeat until the large feature snapshot and path groups are valid.

Do not delete checks, schemas, benchmark validations, or diagnostics merely to make the run pass. Rewrite checks only when they assert intentionally removed behavior and replacement coverage proves the current behavior.

## Tests And Supporting Checks

Run focused checks for changed code. Useful commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit tests\golden -q
```

If a large-run bug touches only a narrow module, run the targeted test first, then the relevant broader suite. If real tools or DCPs are unavailable, report that as an environment blocker; do not claim real-tool proof from dry runs or skipped tests.

Run `rg` checks if stale contracts appear:

```powershell
rg -n "resolve_generated_path_group_tcl|resolve_path_group_emit_through_objects|collect_candidate_group_blockers|collect_vivado_congestion_report|collect_global_context_utilization|export_vivado_critical_paths" src tcl schemas tools tests
rg -n "path_group_tcl_resolution|generated_tcl_resolution|vivado_blocker_report|vivado_congestion_summary|vivado_critical_paths.json" src schemas tools tests docs\artifacts.md docs\benchmarking.md docs\testing.md
```

Historical docs and previous prompt files may still contain removed names. Current production source, schemas, tests, benchmark expectations, and current docs should not depend on them.

## External References

Internet usage is allowed. Use online documentation, upstream source references, API docs, vendor docs, examples, or issue trackers whenever useful.

If you depend on exact Vivado Tcl behavior, RapidWright APIs, Gradle/worker behavior, benchmark command behavior, JSON schema behavior, or artifact format details, verify the exact behavior from local API references, official documentation, upstream source, or authoritative external sources before implementation. Do not rely on memory for external APIs.

## Completion Criteria

You may finish only after:

- the real feature-only benchmark completes on `boom_soc_2025.1` or the largest available design,
- every correctness, schema, naming, artifact, timeout, or scale bug found by that large run is fixed or explicitly classified as an external environment blocker,
- the same large design has been rerun after fixes until the feature snapshot and path groups are valid,
- all emitted path groups are planner-visible finalized groups:
  - clustered groups have exact-resolved `emit_through` handles,
  - fallback groups are exact seed-boundary groups with no `-through`,
- `PG_AUTO_0` covers the absolute worst failing seed path when failing seeds exist,
- feature artifacts validate against current schemas,
- planner-facing views used by the `feature_extraction` scenario are valid,
- the timeline contains only timing-truth Vivado export and sequential single-candidate emit-through exact-resolution calls during feature extraction,
- no removed Vivado calls or legacy artifacts reappear,
- final runtime is recorded and compared with the 659.909 s reference case,
- remaining bottlenecks, if any, are identified with evidence and enough detail to seed a later optimization task,
- relevant tests pass,
- outputs/logs/artifacts have been inspected for correctness,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- changes are limited to files needed for this prompt,
- the final response summarizes what changed, how it was verified, what sources/docs were used, the final large-design runtime comparison, and any remaining intentionally deferred work.
