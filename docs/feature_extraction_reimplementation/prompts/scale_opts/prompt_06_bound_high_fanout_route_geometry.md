Prompt 6

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Bound High-Fanout Route Geometry

Implement scale-opt Prompt 6 from `docs/feature_extraction_reimplementation/scale_opt_context.md`: prevent RapidWright route-branch geometry extraction from building full routed-net graphs or walking unbounded branch paths for very large routed nets.

This prompt is about the scale issue:

```text
High: Route geometry can build full graphs for high-fanout nets.
CandidateGroupFeatureService.java builds a routed-net graph from every PIP in a net, and routedBranchWalk walks upstream nodes until source. High-fanout control nets can dominate extraction time.
Fix: add max_net_pips_for_branch_geometry and max_branch_walk_pips; degrade oversized nets to bounded bbox/direct-distance evidence with explicit status.
```

The key rule for all scale-opt work applies here: if anything is truncated, capped, sampled, skipped, source-limited, graph-limited, walk-limited, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot/final feature matrix so the LLM can know the evidence was bounded. Do not make bounded direct-distance fallback evidence look like full routed PIP traversal.

This prompt assumes scale-opt Prompts 1 through 5 are complete:

- Prompt 1: user-facing feature extraction limits have production hard maximums or explicit clamp diagnostics.
- Prompt 2: bulky ordered Vivado timing-path object export has per-path cap/source-limit metadata visible in final feature evidence.
- Prompt 3: Vivado branch-pair extraction and segmented-net fallback are budgeted, with source-limit metadata visible in final feature evidence.
- Prompt 4: Python caps the RapidWright mapping payload per candidate group before calling the Java worker, and payload cap metadata is visible in final feature evidence.
- Prompt 5: Java cheaply ranks route branch candidates and evaluates only a bounded candidate window before the emitted-branch cap.

If the Prompt 5 route-branch evaluation window is missing, stop and report the prerequisite gap instead of implementing a partial workaround. Prompt 6 limits the cost of each evaluated route branch; it is not a substitute for bounding how many branch candidates are evaluated.

## What This Prompt Is For

The current Java route-branch evidence path in `CandidateGroupFeatureService.java` can still become expensive even after candidate-window caps:

- `computeRouteBranchEvidence(...)` resolves the branch net and endpoint pins.
- It reads `net.getPIPs()`.
- When PIPs exist, it constructs or reuses a `RoutedNetGraph`.
- `RoutedNetGraph(Net net)` iterates every PIP in the net and builds a downstream-to-upstream map.
- `routedBranchWalk(...)` walks upstream nodes from sink to source until it reaches the source, detects a cycle, or fails.
- Route tile keys, route PIP keys, detour ratio, and route PIP coordinates are derived from that walk.

High-fanout control nets or long routed branches can dominate extraction time and memory. Prompt 5 limits how many branch candidates reach this path, but a single oversized net can still be costly.

After this prompt:

- Java checks a per-net routed PIP budget before building `RoutedNetGraph`.
- Java checks a per-branch walk PIP budget while walking from sink toward source.
- Oversized nets do not build full route graphs.
- Walks that exceed the branch-walk budget stop deterministically.
- Oversized or walk-limited branches degrade to bounded direct-distance and endpoint/bbox evidence, with explicit `status`, `reason`, limits, and counts.
- Full route traversal evidence remains available for nets and walks within budget.
- The Java enrichment artifact, benchmark summary/logs, and final `candidate_path_group_snapshot` / `final_feature_extraction` expose graph-limit and walk-limit metadata.
- Downstream consumers can distinguish full route-geometry evidence from partial direct-distance fallback and unavailable evidence.

Do not implement adjacent scale-opt prompts here:

- Do not change Vivado timing path export caps, branch-pair scanning, or Python-to-Java payload caps; those belong to Prompts 2 through 4.
- Do not change Java route-branch candidate pre-ranking or evaluation-window semantics except as needed to use its existing summary fields; that belongs to Prompt 5.
- Do not cap hot-net fanout sink scans; that belongs to Prompt 7.
- Do not cache whole-design route pressure; that belongs to Prompt 8.
- Do not implement shared caches, parallel workers, physopt changes, planner changes, root-cause labels, action scores, or recommended actions.

## Architecture Context To Preserve

Preserve the feature extraction architecture established by the reimplementation:

- Vivado owns timing truth, timing criticality order, path groups, selector validation, setup/hold classification, and post-action timing checks.
- RapidWright provides physical and routing evidence only. It must not decide what Vivado considers critical.
- The LLM receives evidence, not deterministic root-cause labels, action scores, heuristic scores, or recommended actions.
- Candidate snapshots contain top-K deterministic candidate path groups in current criticality order.
- Candidate group IDs are stable across iterations and do not depend on rank.
- `current_most_critical_group_id` remains the only special candidate group marker.
- Cross-group context compares only `current_most_critical_group_id` to each other emitted candidate group.
- Keep Vivado congestion evidence separate from RapidWright route-pressure and route-geometry evidence.
- Route branch evidence is bounded, source-backed, and diagnostic-rich. Do not send full PIP dumps, full netlists, all constraints, all paths, or all high-fanout nets.
- Optional, capped, sampled, or unavailable evidence must carry explicit `source`, `collected`, `computed`, `status`, `reason`, `limit`, or count fields as appropriate.
- Do not infer that a branch lacks detour simply because route geometry was graph-limited or walk-limited. Unknown because capped is not evidence against detour.

The final evidence-first feature object must continue to be shaped around:

```json
{
  "global_context": {
    "schema_version": "llm_physopt_global_context_v2"
  },
  "candidate_path_group_snapshot": {
    "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
    "current_most_critical_group_id": "pg_...",
    "candidate_path_groups": []
  }
}
```

Each candidate group must remain first class and keep its existing evidence fields:

```json
{
  "candidate_group_id": "pg_...",
  "generated_vivado_path_group_name": "pg_...",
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

You may add or extend a small evidence-limit/status object such as `route_branch_summary`, `route_geometry_limits`, `evidence_limits`, or an existing source-limit metadata family from earlier scale-opt prompts. Use the existing local pattern if one already exists. Do not remove or weaken existing candidate-group fields.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, schema/config discipline, benchmark expectations, and code hygiene rules.
- `docs/feature_extraction_reimplementation/scale_opt_context.md`: Prompt 6 boundary and adjacent out-of-scope scale risks.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: original Prompts 7, 9, 10, 11, 12, 13, 14, and 15 only to understand RapidWright enrichment, route branch evidence, fanout/overlap consumers, branch splitting, cross-group context, derived flags, and runtime feature use.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, candidate group contracts, route branch evidence expectations, Vivado/RapidWright authority split, and do/do-not list.
- Prior scale-opt prompts under `docs/feature_extraction_reimplementation/prompts/scale_opts/`: especially Prompts 4 and 5, to reuse existing source-limit metadata, worker config plumbing, and benchmark CLI style.
- `docs/api_refs/rapidwright/design_netlist.md`: local notes for RapidWright `Design`, `Net`, `SitePinInst`, and route/netlist lookup APIs.
- `docs/api_refs/rapidwright/checkpoint_io.md`: local notes for RapidWright checkpoint loading and identity if worker request behavior changes.

Inspect these implementation files:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`: `computeRouteBranchEvidence(...)`, `RoutedNetGraph`, `routedBranchWalk(...)`, `BranchWalk`, `RouteBranchEvidence`, `RouteBranchResult`, `routeDiagnostic(...)`, `appendRouteBranches(...)`, `appendRouteBranchDiagnostics(...)`, `appendGroupFields(...)`, `route_branch_summary` serialization, and any request/config parsing for enrichment options.
- `src/fpl26_agent/features/rapidwright_mapping.py`: enrichment report validation, route branch and diagnostic validation, `apply_rapidwright_enrichment_to_snapshot(...)`, and any config fields passed to the Java worker.
- `src/fpl26_agent/features/extraction.py`: `FeatureEvidenceExtractionConfig`, config coercion, `_enrich_and_apply(...)`, operation logs, and final artifact/result assembly.
- `src/fpl26_agent/sessions/rw_worker_client.py`: `enrich_candidate_path_groups(...)` request construction if the net-PIP and branch-walk budgets need to be passed to Java.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark CLI, extraction config construction, artifact writing, RapidWright enrichment producer status, final snapshot checks, and summary output.
- `schemas/candidate_path_group_snapshot.schema.json`: if adding or tightening explicit LLM-visible route-geometry limit fields.
- `tools/feature_extraction/README.md`: current focused benchmark command and artifact family.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/features/contracts.py`: artifact filenames and candidate snapshot constants.
- `src/fpl26_agent/config.py`: runtime config only if the route-geometry budgets must be project-configurable beyond the production extractor config.
- `src/fpl26_agent/runtime/measurement.py`: only to confirm runtime uses the same production extractor and final evidence snapshot.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

This prompt touches RapidWright `Net`, `PIP`, `Node`, and `Tile` behavior. Verify exact APIs before implementation if you add or change calls.

Use local docs before browsing:

- `docs/api_refs/rapidwright/design_netlist.md`
- `docs/api_refs/rapidwright/checkpoint_io.md`

If local docs are insufficient, use official RapidWright Javadocs or upstream source for `Net.getPIPs()`, `PIP.getStartNode()`, `PIP.getEndNode()`, `PIP.isReversed()`, `Node.getTile()`, and `Tile.getManhattanDistance(...)`. Do not rely on memory for external APIs or tool behavior.

## Required Behavior

### 1. Add Route Geometry Budgets

Add production budgets for the expensive per-branch route geometry path:

- `max_net_pips_for_branch_geometry`: maximum routed PIPs in a net before Java refuses to build a full `RoutedNetGraph` for branch geometry.
- `max_branch_walk_pips`: maximum PIPs/nodes a single branch walk may traverse before the walk stops and degrades to partial evidence.

Use existing config and benchmark CLI patterns. Reasonable names include:

- `rw_max_net_pips_for_branch_geometry`
- `rw_max_branch_walk_pips`
- `max_net_pips_for_branch_geometry`
- `max_branch_walk_pips`

Validate both budgets as positive integers. If Prompt 1 established hard maximum/clamp diagnostics, follow that pattern. The benchmark must be able to intentionally lower these values to tiny numbers to prove graph-limited and walk-limited behavior.

The production defaults should preserve useful evidence for normal branches while bounding worst-case cost. Do not use unbounded defaults such as `Integer.MAX_VALUE` unless there is a separate hard maximum that still prevents pathological work.

### 2. Skip Full Graph Construction For Oversized Nets

In `computeRouteBranchEvidence(...)`, after resolving the net and endpoint pins and reading `net.getPIPs()`, check the net PIP count before constructing `RoutedNetGraph`.

If `pips.size() > max_net_pips_for_branch_geometry`:

- Do not call `new RoutedNetGraph(net)`.
- Do not iterate all PIPs to build graph state.
- Do not emit fake full route traversal metrics.
- Emit bounded fallback evidence or a diagnostic with explicit status and counts.

The required fallback is bounded direct-distance/endpoint evidence. It should include:

- source and sink pins,
- fanout and `clock_like`,
- `appears_in_path_count`,
- `direct_distance_tiles`,
- endpoint tile keys or a tiny endpoint bbox when available,
- `net_pip_count`,
- `max_net_pips_for_branch_geometry`,
- `route_geometry_status: "net_pip_limited"` or equivalent,
- `computed: false` or `route_geometry_computed: "partial"` for full route traversal,
- `reason: "net_pip_limit_exceeded"` or equivalent.

Do not report a detour ratio, routed length, full route tile count, or full route PIP count as if it were computed. If existing route branch objects require numeric fields, change the schema/validators/consumers to allow explicit unavailable or partial-status fields rather than stuffing in fake `0`, fake `1.0`, or endpoint-only counts as full routed geometry.

If the code chooses to put oversized-net branches in diagnostics rather than `route_branches`, the final snapshot must still make the direct-distance fallback and omission reason visible enough for the LLM. A branch silently disappearing because its net was too large is not acceptable.

### 3. Bound Branch Walks

Modify `routedBranchWalk(...)` or its call path so a branch walk cannot traverse more than `max_branch_walk_pips` PIPs.

When the limit is exceeded:

- Stop deterministically.
- Return a structured partial/limited result or diagnostic that distinguishes "walk exceeded budget" from "walk unavailable".
- Preserve bounded prefix information only if it is clearly marked as partial.
- Do not treat partial routed length as exact routed length.
- Do not use partial PIP count as full route PIP count without a `partial` status.

The resulting evidence should include:

- `max_branch_walk_pips`,
- emitted/visited walk PIP count up to the limit,
- `route_geometry_status: "branch_walk_limited"` or equivalent,
- `reason: "branch_walk_pip_limit_exceeded"` or equivalent,
- source and sink direct distance,
- source/sink endpoint coordinates or tiny bbox when available.

If the branch walk reaches a cycle, missing step, missing tile, or unresolved node before the limit, preserve existing diagnostic reasons where possible. The new budget limit should not hide real route-graph failures.

### 4. Preserve Full Evidence When Within Budget

For nets with PIP count at or below `max_net_pips_for_branch_geometry` and branch walks at or below `max_branch_walk_pips`, keep the existing full route branch evidence behavior:

- routed length,
- direct Manhattan distance,
- detour ratio,
- route tile count,
- route PIP count,
- bounded/private route tile and PIP key details as currently emitted,
- source/sink resolution modes,
- `clock_like`.

Add an explicit full-status marker if that is the local pattern, for example:

```json
"route_geometry_status": "full"
```

The status marker should make downstream logic simple: full evidence can support detour-derived flags, while partial/limited evidence cannot.

### 5. Update Summaries, Diagnostics, And Final Evidence

Extend the route branch summary and diagnostics so graph and walk limits are visible in all relevant artifacts.

A reasonable summary shape is:

```json
"route_branch_summary": {
  "candidate_branch_count": 18,
  "candidate_evaluation_limit": 24,
  "candidate_evaluation_count": 18,
  "max_emitted_branches": 12,
  "max_net_pips_for_branch_geometry": 512,
  "max_branch_walk_pips": 128,
  "full_route_geometry_branch_count": 9,
  "net_pip_limited_branch_count": 3,
  "branch_walk_limited_branch_count": 2,
  "route_geometry_unavailable_branch_count": 1,
  "partial_route_geometry_branch_count": 5,
  "route_geometry_limited": true,
  "status": "route_geometry_limited"
}
```

The exact shape may differ, but it must answer:

- What were the route-geometry budgets?
- How many evaluated branches had full route geometry?
- How many branches were degraded because the net PIP budget was exceeded?
- How many branches were degraded because the branch-walk budget was exceeded?
- How many route branches were unavailable for other reasons?
- Should downstream consumers treat detour metrics as full, partial, unavailable, or unknown?

Diagnostics should include bounded entries or aggregate counts for:

- `net_pip_limit_exceeded`,
- `branch_walk_pip_limit_exceeded`,
- any diagnostic list cap if one is introduced.

If emitting one diagnostic per limited branch would become too large, cap the diagnostic list and expose omitted diagnostic counts. Do not solve one scale problem by dumping unbounded diagnostics.

`candidate_path_group_snapshot.json` and `final_feature_extraction.json` must expose these route-geometry limit fields per candidate group. It is not enough for the information to appear only in private Java logs or only in `rapidwright_enrichment.json`.

### 6. Update Validators And Consumers Without Faking Metrics

Update Python validators and enrichment application logic so partial route geometry is accepted and preserved.

Important requirements:

- Full route branch evidence may keep the current numeric fields.
- Limited/partial route geometry must not use fake exact `routed_length_tiles`, `detour_ratio`, `route_tile_count`, or `route_pip_count`.
- If fields become nullable or status-wrapped, update validators and downstream code deliberately.
- Branch splitting, cross-group route overlap, congestion/pressure overlap, fanout, and derived flags must not treat partial route geometry as full PIP traversal evidence.
- `detour_supported_by_branch_geometry` must only use full route geometry or explicitly documented sufficient evidence. A net-pip-limited or walk-limited branch should generally be unknown for detour support, not false and not true.
- Cross-group route overlap based on route PIP keys must not use incomplete prefix PIPs as complete overlap evidence unless the status says it is partial and downstream metadata preserves that limitation.

If an existing downstream path cannot consume partial branch objects safely, keep partial fallback in a separate explicit object or diagnostic while leaving `route_branches` to contain only full evidence. In that case, the final candidate group must still expose the partial/limited direct-distance evidence and counts in a first-class, LLM-visible place.

### 7. Keep Runtime And Benchmark On The Same Implementation

The feature extraction benchmark and runtime measurement must continue to use the same production extraction implementation. Do not add a benchmark-only route-geometry limiter.

If you add new config fields, thread them through the production extraction config and benchmark CLI using the repository's existing config patterns. The benchmark must be able to run with deliberately tiny budgets to prove diagnostics, and the default runtime path must receive the production defaults.

## Error Handling And Diagnostics

Fail loudly for prompt-related contract errors:

- missing or invalid route-geometry budgets,
- negative or non-finite summary counts,
- branch walk result marked full after exceeding the walk budget,
- oversized net branch marked full after skipping graph construction,
- limited branch evidence containing fake exact detour metrics,
- emitted route branch count greater than `max_emitted_branches`,
- route branch summary counts inconsistent with evaluated/emitted branch counts,
- final candidate snapshot missing route-geometry limit metadata,
- benchmark summary/logs not reflecting an intentionally triggered graph or walk limit.

For optional RapidWright evidence unavailable after budget checks, preserve explicit diagnostic reasons. Do not turn unavailable route geometry into fake zeros, fake success, or empty "complete" evidence.

All new JSON must be deterministic, finite, and bounded. Preserve sorted/stable behavior used by existing artifact writers.

## Benchmark And Verification

Use source checks, focused compile checks, Java compile proof, and the feature extraction benchmark. Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite unless you add a tiny prompt-specific unit check and need to run only that check.

Run focused source checks before and after implementation to understand the route geometry path:

```powershell
rg -n "computeRouteBranchEvidence|routedBranchWalk|RoutedNetGraph|RouteBranchEvidence|route_branch_summary|route_branch_diagnostics|apply_rapidwright_enrichment_to_snapshot" java\rw_worker src\fpl26_agent tools\feature_extraction
```

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If Java worker files changed, compile the Java worker with the repository's existing Gradle setup if available:

```powershell
gradle -p java\rw_worker compileJava
```

If `gradle` is unavailable, the feature extraction benchmark's `--compile-worker auto` path may be used as Java compile proof, but the final response must state what was actually run.

Run a small normal-default feature extraction benchmark on one routed DCP. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if the first input is unavailable:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt06_route_geometry_default --compile-worker auto
```

Then run one or two tiny-budget smokes that intentionally trigger the new route-geometry budgets. Use the actual CLI flag names you add, following the benchmark's style. Example:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt06_route_geometry_limited --compile-worker auto --rw-max-net-pips-for-branch-geometry 1 --rw-max-branch-walk-pips 1
```

If the selected DCP does not produce route branches with routed PIPs, try `amd_mini-isp_2025.1` or use a slightly broader but still lightweight extraction configuration, such as more exported paths or candidate groups. Do not use the full benchmark portfolio.

Inspect artifacts and logs. Passing behavior requires:

- `rapidwright_enrichment.json` exists and contains per-group route-geometry budget fields.
- `candidate_path_group_snapshot.json` and `final_feature_extraction.json` contain the same LLM-visible route-geometry limit metadata for each enriched candidate group.
- With tiny budgets, at least one group reports net-pip-limited or branch-walk-limited route geometry when suitable routed branches are present.
- Oversized nets do not build full `RoutedNetGraph` state before being degraded.
- Branch walks do not traverse more than the configured `max_branch_walk_pips`.
- Limited/partial branch evidence does not present fake exact detour ratio, route tile count, route PIP count, or routed length.
- Full route branch evidence remains present for branches within budget.
- Diagnostics or aggregate diagnostics make net-PIP and walk limits visible without dumping unbounded omitted data.
- Logs or benchmark summary include budget values, full route geometry count, partial/limited count, and unavailable count.
- Final evidence does not contain old flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, or `pathology_confidence`.
- Runtime-facing extraction still uses the production feature extractor; no benchmark-only limiter or old feature fallback is introduced.

Regression examples:

- Java still builds `RoutedNetGraph` for a net whose PIP count exceeds `max_net_pips_for_branch_geometry`.
- `routedBranchWalk(...)` can loop over an unbounded number of PIPs.
- A net-pip-limited or walk-limited branch emits `detour_ratio: 1.0` or `routed_length_tiles: 0` as if full geometry was computed.
- The route-geometry limit is only visible in logs but missing from `final_feature_extraction.json`.
- Downstream branch splitting or derived flags treat partial route geometry as full evidence.
- Benchmark tiny-limit mode silently passes without proving a graph or walk limit was hit.
- Prompt 7 hot-net sink scan or Prompt 8 whole-design route-pressure caching is mixed into this prompt without a clear necessity.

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

Benchmark failures must be investigated. Do not ignore failures that affect route-geometry budget enforcement, partial evidence serialization, final snapshot visibility, diagnostics, Java worker protocol compatibility, or evidence-first serialization.

## Completion Criteria

You may finish only after:

- Java route-branch geometry checks `max_net_pips_for_branch_geometry` before building full routed-net graphs.
- Java branch walks are bounded by `max_branch_walk_pips`.
- Oversized nets and over-budget walks degrade to bounded direct-distance/endpoint evidence or explicit diagnostics without fake full-route metrics.
- Full route geometry remains available for branches within budget.
- `rapidwright_enrichment.json`, `candidate_path_group_snapshot.json`, and `final_feature_extraction.json` expose route-geometry budget/status metadata.
- Benchmark logs or summary make graph-limited and walk-limited behavior obvious.
- Downstream branch splitting, fanout/overlap, cross-group context, and derived evidence flags do not treat limited route geometry as complete.
- Changes are limited to the necessary files for this prompt, and any additional files are justified.
- Relevant context from `context.md` and `scale_opt_context.md` has been respected.
- Any external API or tool behavior used by the implementation has been verified against local docs or authoritative sources.
- Focused Python compile checks pass.
- Java compile proof passes through Gradle or the benchmark's worker compile path.
- Lightweight feature extraction benchmark checks pass for a normal default run and an intentionally limited route-geometry run.
- Outputs, logs, and artifacts have been inspected for the invariants above.
- No known prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what docs or sources were used, and what remains intentionally deferred to Prompts 7 and 8.

## Implementation Guidance

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Use judgment to implement the intended route-geometry bounds correctly, not to redesign unrelated systems.

Before doing implementation work, check whether previous agents documented any deviations here:

```text
docs/feature_extraction_reimplementation/implementation_deviations.md
```

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

```text
docs/feature_extraction_reimplementation/implementation_deviations.md
```

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. Passing commands alone are not enough if produced artifacts hide capped evidence, contain suspicious always-zero metrics, or make limited route geometry look complete.
