Prompt 5

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Bound Java Route-Branch Candidate Evaluation

Implement scale-opt Prompt 5 from `docs/feature_extraction_reimplementation/scale_opt_context.md`: stop the RapidWright Java worker from running expensive route-branch geometry traversal for every unique branch candidate before applying the emitted-branch cap.

This prompt is about the scale issue:

```text
High: Java computes route-branch evidence for all candidates before applying the emit cap.
CandidateGroupFeatureService.java builds all branch candidates and computes evidence, but only limits to MAX_ROUTE_BRANCHES_PER_GROUP afterward.
Fix: cheaply rank candidates first, then run expensive route traversal only for a bounded candidate window.
```

The key rule for all scale-opt work applies here: if anything is truncated, capped, sampled, skipped, source-limited, evaluation-limited, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot/final feature matrix so the LLM can know the evidence was bounded. Do not make a route-branch evidence subset look complete.

This prompt assumes scale-opt Prompts 1 through 4 are complete:

- Prompt 1: user-facing feature extraction limits have production hard maximums or explicit clamp diagnostics.
- Prompt 2: bulky ordered Vivado timing-path object export has per-path cap/source-limit metadata visible in final feature evidence.
- Prompt 3: Vivado branch-pair extraction and segmented-net fallback are budgeted, with source-limit metadata visible in final feature evidence.
- Prompt 4: Python caps the RapidWright mapping payload per candidate group before calling the Java worker, and payload cap metadata is visible in final feature evidence.

If those source-limit plumbing pieces are missing, stop and report the prerequisite gap instead of creating a parallel metadata family. Do not reintroduce old flat feature fields or build a benchmark-only workaround.

## What This Prompt Is For

The current Java enrichment flow builds route branch candidates from `route_branch_observations`, computes full RapidWright route evidence for every unique candidate, and only then limits the emitted route branch list to `MAX_ROUTE_BRANCHES_PER_GROUP`.

That means a candidate group with many unique branch observations can still trigger many expensive operations before the final cap applies:

- resolving RapidWright nets and pins,
- reading net fanout and routed PIPs,
- building or reusing routed-net graphs,
- walking route graph nodes from sink back toward source,
- collecting route tiles and route PIPs,
- computing detour shape and route geometry,
- only afterward sorting and emitting the top bounded list.

After this prompt:

- Java still observes all unique route branch candidates produced by the bounded Python payload.
- Java cheaply ranks those candidates before any expensive route traversal.
- Java evaluates only a bounded candidate window per candidate group.
- Java emits existing route branch evidence only from evaluated candidates.
- Java records how many candidates were available, selected for expensive evaluation, successfully computed, omitted before evaluation, and omitted after computation by the emitted-branch cap.
- The Java enrichment artifact, benchmark summary/logs, and final `candidate_path_group_snapshot` / `final_feature_extraction` expose the evaluation-window limit and omission counts.
- Downstream evidence consumers can distinguish "not observed", "not evaluated due to cap", "evaluated but not emitted", and "unavailable because RapidWright could not resolve or compute it."

Do not implement adjacent scale-opt prompts here:

- Do not change Vivado timing path export caps or branch-pair scanning; those belong to Prompts 2 and 3.
- Do not change Python-to-Java mapping payload caps; that belongs to Prompt 4.
- Do not bound Java routed-net graph construction by PIP count or cap the branch graph walk length; that belongs to Prompt 6. Prompt 5 limits how many branch candidates can reach that expensive path.
- Do not cap Java hot-net sink scans; that belongs to Prompt 7.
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
- Route branch evidence is bounded, source-backed, and diagnostic-rich. Do not send full PIP dumps, full netlists, all constraints, all paths, or all high-fanout nets.
- Optional, capped, sampled, or unavailable evidence must carry explicit `source`, `collected`, `computed`, `status`, `reason`, `limit`, or count fields as appropriate.
- Do not infer that a route branch is absent merely because it was outside the evaluation window. Treat omitted-before-evaluation evidence as unknown/bounded.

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

You may add a small evidence-limit/status object, such as `route_branch_summary`, `route_branch_evaluation_limits`, `evidence_limits`, or an existing source-limit metadata family from earlier scale-opt prompts. Use the existing local pattern if one already exists. Do not remove or weaken existing candidate-group fields.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, schema/config discipline, benchmark expectations, and code hygiene rules.
- `docs/feature_extraction_reimplementation/scale_opt_context.md`: Prompt 5 boundary and adjacent out-of-scope scale risks.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: original Prompts 7, 9, 12, 13, 14, and 15 only to understand RapidWright enrichment, route branch evidence, branch splitting, cross-group context, derived flags, and runtime feature use.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, candidate group contracts, route branch evidence expectations, Vivado/RapidWright authority split, and do/do-not list.
- Prior scale-opt prompts under `docs/feature_extraction_reimplementation/prompts/scale_opts/`: especially Prompt 4, to reuse existing source-limit metadata and benchmark CLI style.
- `docs/api_refs/rapidwright/design_netlist.md`: local notes for RapidWright `Design`, `Net`, and netlist lookup APIs if you touch Java lookup behavior.
- `docs/api_refs/rapidwright/checkpoint_io.md`: local notes for RapidWright checkpoint loading and identity if worker request behavior changes.

Inspect these implementation files:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`: `computeRouteBranches(...)`, `computeRouteBranchEvidence(...)`, `routeDiagnostic(...)`, `appendRouteBranchDiagnostics(...)`, `appendGroupFields(...)`, `appendRouteBranches(...)`, `BranchAccumulator`, `RouteBranchResult`, and any request/config parsing for enrichment options.
- `src/fpl26_agent/features/rapidwright_mapping.py`: enrichment report validation, route branch diagnostics validation, `apply_rapidwright_enrichment_to_snapshot(...)`, and any config fields passed to the Java worker.
- `src/fpl26_agent/features/extraction.py`: `FeatureEvidenceExtractionConfig`, config coercion, `_enrich_and_apply(...)`, operation logs, and final artifact/result assembly.
- `src/fpl26_agent/sessions/rw_worker_client.py`: `enrich_candidate_path_groups(...)` request construction if the evaluation window needs to be passed to Java.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark CLI, extraction config construction, artifact writing, RapidWright enrichment producer status, final snapshot checks, and summary output.
- `schemas/candidate_path_group_snapshot.schema.json`: if adding or tightening explicit LLM-visible route-branch evaluation limit fields.
- `tools/feature_extraction/README.md`: current focused benchmark command and artifact family.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/features/contracts.py`: artifact filenames and candidate snapshot constants.
- `src/fpl26_agent/config.py`: runtime config only if the route-branch evaluation window must be project-configurable beyond the production extractor config.
- `src/fpl26_agent/runtime/measurement.py`: only to confirm runtime uses the same production extractor and final evidence snapshot.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

This prompt mainly changes local Java candidate ordering and diagnostics. External RapidWright research is normally not required unless you change RapidWright object lookup, route graph construction, PIP traversal, checkpoint loading, or worker process behavior.

If you change RapidWright API usage, verify exact APIs first. Use local docs before browsing:

- `docs/api_refs/rapidwright/design_netlist.md`
- `docs/api_refs/rapidwright/checkpoint_io.md`

You may use official documentation, upstream RapidWright Javadocs/source, API docs, tool manuals, issue trackers, examples, or other authoritative external sources whenever useful. Do not rely on memory for external APIs or tool behavior.

## Required Behavior

### 1. Add A Bounded Route-Branch Evaluation Window

Add a production route-branch candidate evaluation window that limits the number of unique branch candidates per candidate group that may enter `computeRouteBranchEvidence(...)`.

Use clear concept names. Reasonable names include:

- `rw_route_branch_candidate_evaluation_limit`
- `route_branch_candidate_evaluation_limit`
- `MAX_ROUTE_BRANCH_CANDIDATES_TO_EVALUATE_PER_GROUP`

The default should be large enough to preserve useful evidence while bounding worst-case cost. A reasonable default is at least `MAX_ROUTE_BRANCHES_PER_GROUP` and preferably a small multiple of it, such as 2x or 3x, so unresolved candidates do not starve emitted evidence. The benchmark must be able to intentionally lower this value to a tiny number to prove evaluation-window diagnostics.

Validate the limit as a positive integer. If Prompt 1 established hard maximum/clamp diagnostics, follow that pattern. When a tiny benchmark override is lower than `MAX_ROUTE_BRANCHES_PER_GROUP`, allow it only if the resulting source-limited/evaluation-limited status is explicit in artifacts and final evidence.

### 2. Cheaply Rank Candidates Before Expensive Route Traversal

In Java, build the unique `BranchAccumulator` map as today, then rank candidates using only cheap fields already known before expensive RapidWright traversal.

Use deterministic ordering, for example:

1. `appearsInPathCount` descending
2. `representativePathRank` ascending
3. `representativeNetIndex` ascending
4. `netName` ascending
5. `sourcePinName` ascending
6. `sinkPinName` ascending

Do not call `computeRouteBranchEvidence(...)`, build `RoutedNetGraph`, walk PIPs, or inspect routed graph structure to decide the pre-evaluation rank. The point is to avoid expensive work for candidates that will not be evaluated.

Then:

- Evaluate only the first `route_branch_candidate_evaluation_limit` ranked candidates.
- Add diagnostics for candidates outside that window without computing route evidence for them.
- Continue to sort successfully computed evidence for final emission using the existing evidence-rich ordering where appropriate, including `detour_ratio` after it is computed.
- Apply `MAX_ROUTE_BRANCHES_PER_GROUP` after computation, as today, to bound the emitted route branch list.

The final emitted route branches may be fewer than both the evaluation limit and emit cap when candidates fail resolution or route evidence is unavailable. Do not synthesize replacement branches.

### 3. Distinguish Evaluation Cap From Emit Cap

The Java result must distinguish these stages:

- Unique candidate branches available from the bounded Python payload.
- Candidate branches selected for expensive evaluation.
- Candidate branches omitted before evaluation because of the evaluation window.
- Candidate branches evaluated but unavailable or diagnostic-only.
- Candidate branches with computed evidence.
- Candidate branches emitted in `route_branches`.
- Candidate branches computed but omitted from the snapshot because of `MAX_ROUTE_BRANCHES_PER_GROUP`.

Do not overload one count field to mean multiple stages. Preserve existing fields where possible and add new fields where needed.

A reasonable route branch summary shape is:

```json
"route_branch_summary": {
  "definition": "Unique candidate timing branches keyed by net, source pin, and sink pin.",
  "candidate_branch_count": 73,
  "candidate_evaluation_limit": 24,
  "candidate_evaluation_count": 24,
  "candidate_omitted_before_evaluation_count": 49,
  "computed_branch_count": 19,
  "emitted_branch_count": 12,
  "computed_branch_omitted_by_emit_cap_count": 7,
  "diagnostic_count": 61,
  "max_emitted_branches": 12,
  "evaluation_limited": true,
  "source_limited": true,
  "status": "evaluation_limited"
}
```

The exact shape may differ, but it must answer:

- How many candidate branches existed?
- How many were allowed into expensive RapidWright route evidence computation?
- How many were skipped before expensive traversal?
- How many were computed and emitted?
- Which cap or limit caused each omission?
- Should downstream consumers treat the route branch list as complete, capped, or unavailable?

### 4. Emit Diagnostics For Omitted-Before-Evaluation Candidates

For every candidate omitted before expensive evaluation, emit a bounded diagnostic entry or aggregate diagnostics that make the cap visible.

Use a reason such as:

- `route_branch_candidate_evaluation_window_omitted`
- `not_evaluated_due_to_route_branch_candidate_limit`

Diagnostics must remain bounded. If emitting one diagnostic per omitted candidate would become too large, emit a capped diagnostic list plus aggregate counts. If a diagnostic list is itself capped, that cap must also be visible in the route branch summary. Do not dump all omitted object names if doing so defeats the scale optimization.

Each emitted diagnostic should include the same stable fields used by existing route branch diagnostics when available:

- `candidate_group_id`
- `net`
- `source_pin`
- `sink_pin`
- `reason`
- `omitted_from_snapshot: true`
- `appears_in_path_count`
- `representative_path_rank`
- optional `representative_net_index`

Do not report route tile counts, PIP counts, detour ratio, or route geometry for candidates that were not evaluated.

### 5. Keep Final LLM-Facing Evidence Transparent

The LLM-facing candidate group in `candidate_path_group_snapshot.json` and `final_feature_extraction.json` must expose the route-branch evaluation-window metadata. It is not enough for this information to appear only in private Java logs or only in `rapidwright_enrichment.json`.

At minimum, the final candidate group must make clear:

- `route_branches` is a bounded subset,
- what the candidate evaluation limit was,
- whether the candidate window was hit,
- how many candidate branches were omitted before evaluation,
- how many computed branches were omitted by the emitted-branch cap,
- whether earlier Vivado/Python payload limits also limited source data.

If prior scale-opt prompts added `evidence_limits`, `source_limitations`, or `mapping_payload_limits`, integrate route-branch evaluation limits into that structure. Otherwise add a compact `route_branch_summary` or `route_branch_evaluation_limits` object. Use names that read as evidence provenance, not heuristic conclusions.

Derived evidence flags must remain transparent boolean hints only. Do not turn an omitted-before-evaluation branch into a false `detour_supported_by_branch_geometry` conclusion. Unknown because capped is not the same as evidence against.

### 6. Preserve Downstream Evidence Semantics

Route branch evidence feeds fanout, congestion/pressure overlap, branch splitting, cross-group context, and derived evidence flags. Keep those call paths consistent:

- Fanout and overlap logic may continue to consume emitted/evaluated route branches.
- If route branch evidence is evaluation-limited, downstream summaries should not imply complete coverage.
- Branch splitting must not assume every candidate branch was evaluated.
- Cross-group route overlap must remain based on emitted/evaluated bounded evidence and should preserve source-limit status where current metadata supports it.
- Do not change candidate group ID generation, selector validation, Vivado path-group validation, or current criticality ordering.

### 7. Keep Runtime And Benchmark On The Same Implementation

The feature extraction benchmark and runtime measurement must continue to use the same production extraction implementation. Do not add a benchmark-only route-branch limiter.

If you add a new config field, thread it through the production extraction config and benchmark CLI using the repository's existing config patterns. The benchmark must be able to run with a deliberately small evaluation limit to prove diagnostics, and the default runtime path must receive the production default.

## Error Handling And Diagnostics

Fail loudly for prompt-related contract errors:

- missing or invalid route-branch evaluation limit,
- negative or non-finite summary counts,
- emitted branch count greater than `max_emitted_branches`,
- evaluation count greater than `candidate_evaluation_limit`,
- evaluation count greater than candidate branch count,
- omitted-before-evaluation count inconsistent with candidate count and evaluation count,
- final candidate snapshot missing route-branch evaluation-limit metadata,
- benchmark summary/logs not reflecting an intentionally triggered evaluation cap.

For optional RapidWright evidence unavailable after evaluation, preserve existing explicit diagnostic reasons. Do not turn unresolved route evidence into fake zeros or fake successful empty evidence.

All new JSON must be deterministic, finite, and bounded. Preserve sorted/stable behavior used by existing artifact writers.

## Benchmark And Verification

Use source checks, focused compile checks, Java compile proof, and the feature extraction benchmark. Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite unless you add a tiny prompt-specific unit check and need to run only that check.

Run focused source checks before and after implementation to understand the route branch path:

```powershell
rg -n "computeRouteBranches|computeRouteBranchEvidence|MAX_ROUTE_BRANCHES_PER_GROUP|route_branch_summary|route_branch_diagnostics|apply_rapidwright_enrichment_to_snapshot" java\rw_worker src\fpl26_agent tools\feature_extraction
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
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt05_route_branch_default --compile-worker auto
```

Then run a tiny-limit smoke that intentionally triggers the new evaluation window. Use the actual CLI flag name you add, following the benchmark's style. Example:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt05_route_branch_limited --compile-worker auto --rw-route-branch-candidate-evaluation-limit 2
```

If the selected DCP does not produce enough route branch candidates to hit the limit, try `amd_mini-isp_2025.1` or use a slightly broader but still lightweight extraction configuration, such as more exported paths or candidate groups. Do not use the full benchmark portfolio.

Inspect artifacts and logs. Passing behavior requires:

- `rapidwright_enrichment.json` exists and contains per-group route branch summary/evaluation-limit fields.
- `candidate_path_group_snapshot.json` and `final_feature_extraction.json` contain the same LLM-visible route-branch evaluation-limit metadata for each enriched candidate group.
- With the tiny evaluation limit, at least one group with more candidate branches than the limit reports `evaluation_limited: true` or equivalent.
- The tiny-limit run reports omitted-before-evaluation count greater than zero when candidate count exceeds the evaluation limit.
- Emitted `route_branches` count never exceeds `MAX_ROUTE_BRANCHES_PER_GROUP`.
- Candidate evaluation count never exceeds the configured evaluation window.
- Diagnostics or aggregate diagnostics make omitted-before-evaluation candidates visible without dumping unbounded omitted data.
- Logs or benchmark summary include route branch candidate count, evaluation count, omitted-before-evaluation count, emitted branch count, and evaluation-limit status.
- Final evidence does not contain old flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, or `pathology_confidence`.
- Runtime-facing extraction still uses the production feature extractor; no benchmark-only limiter or old feature fallback is introduced.

Regression examples:

- Java still calls `computeRouteBranchEvidence(...)` for every unique branch candidate before capping.
- The evaluation cap is only visible in logs but missing from `final_feature_extraction.json`.
- The summary says route branches are complete when candidates were omitted before evaluation.
- Candidates omitted before evaluation receive fake detour ratios, route tile counts, or route PIP counts.
- The emitted branch cap and the candidate evaluation cap are conflated into one ambiguous count.
- Benchmark tiny-limit mode silently passes without proving the cap was hit.
- Branch splitting, cross-group context, fanout, or derived flags interpret capped evidence as complete evidence.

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

Benchmark failures must be investigated. Do not ignore failures that affect route-branch candidate ranking, evaluation-window enforcement, final snapshot visibility, diagnostics, Java worker protocol compatibility, or evidence-first serialization.

## Completion Criteria

You may finish only after:

- Java route-branch enrichment cheaply ranks candidates before expensive RapidWright route traversal.
- Expensive route-branch evidence computation is bounded by a per-group candidate evaluation window.
- The emitted route branch cap remains in place and distinct from the evaluation window.
- Omitted-before-evaluation candidates are reflected in bounded diagnostics and aggregate counts.
- `rapidwright_enrichment.json`, `candidate_path_group_snapshot.json`, and `final_feature_extraction.json` expose route-branch evaluation-limit/source-limit metadata.
- Benchmark logs or summary make capped/evaluation-limited behavior obvious.
- Changes are limited to the necessary files for this prompt, and any additional files are justified.
- Relevant context from `context.md` and `scale_opt_context.md` has been respected.
- Any external API or tool behavior used by the implementation has been verified against local docs or authoritative sources.
- Focused Python compile checks pass.
- Java compile proof passes through Gradle or the benchmark's worker compile path.
- Lightweight feature extraction benchmark checks pass for a normal default run and an intentionally limited route-branch evaluation run.
- Outputs, logs, and artifacts have been inspected for the invariants above.
- No known prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what docs or sources were used, and what remains intentionally deferred to Prompts 6 through 8.

## Implementation Guidance

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Use judgment to implement the intended route-branch evaluation bound correctly, not to redesign unrelated systems.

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

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. Passing commands alone are not enough if produced artifacts hide capped evidence, contain suspicious always-zero metrics, or make incomplete route-branch traversal look complete.
