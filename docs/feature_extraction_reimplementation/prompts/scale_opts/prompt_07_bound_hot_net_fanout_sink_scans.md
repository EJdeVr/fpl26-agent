Prompt 7

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Bound Hot-Net Fanout Sink Scans

Implement scale-opt Prompt 7 from `docs/feature_extraction_reimplementation/scale_opt_context.md`: prevent RapidWright hot-net fanout evidence from scanning every sink pin on every hot net before applying the emitted-hot-net cap.

This prompt is about the scale issue:

```text
Medium-High: Hot-net fanout evidence scans every sink before emission caps apply.
CandidateGroupFeatureService.java iterates all sink pins for each hot net, but only emits the top hot nets later.
Fix: cap sink scans, expose sampled/exact status, and skip or summarize extremely large fanout nets deterministically.
```

The key rule for all scale-opt work applies here: if anything is truncated, capped, sampled, skipped, source-limited, scan-limited, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot/final feature matrix so the LLM can know the evidence was bounded. Do not make sampled hot-net load geometry look exact.

This prompt assumes scale-opt Prompts 1 through 6 are complete:

- Prompt 1: user-facing feature extraction limits have production hard maximums or explicit clamp diagnostics.
- Prompt 2: bulky ordered Vivado timing-path object export has per-path cap/source-limit metadata visible in final feature evidence.
- Prompt 3: Vivado branch-pair extraction and segmented-net fallback are budgeted, with source-limit metadata visible in final feature evidence.
- Prompt 4: Python caps the RapidWright mapping payload per candidate group before calling the Java worker, and payload cap metadata is visible in final feature evidence.
- Prompt 5: Java cheaply ranks route branch candidates and evaluates only a bounded candidate window before the emitted-branch cap.
- Prompt 6: Java bounds per-branch route geometry by net PIP count and branch walk length, with full/partial/limited route-geometry status visible in final evidence.

If the source-limit plumbing from these prompts is missing, stop and report the prerequisite gap instead of creating a parallel metadata family. Do not reintroduce old flat feature fields or build a benchmark-only workaround.

## What This Prompt Is For

The current Java fanout evidence path in `CandidateGroupFeatureService.java` can still become expensive:

- `computeFanout(...)` builds candidate nets from route branch observations, emitted route branch evidence, or ordered nets.
- It resolves each candidate net and gets exact `net.getFanOut()`.
- For every non-clock net at or above `high_fanout_min`, it calls `computeHotNetEvidence(...)`.
- `computeHotNetEvidence(...)` calls `net.getSinkPins()` and iterates every sink pin.
- It builds a full `SinkPoint` list, full load bbox, full load centroid, unresolved-load count, driver-to-load centroid distance, and sink cluster score.
- Only after all hot-net evidence is computed does `computeFanout(...)` sort and emit at most `MAX_HOT_NETS_PER_GROUP`.

High-fanout data/control nets can have hundreds or thousands of sinks. Scanning every sink for every hot net can dominate extraction time and memory even though the final snapshot emits only a small top-hot-net list.

After this prompt:

- Java ranks hot-net candidates cheaply before expensive sink geometry scans.
- Java computes detailed load geometry only for a bounded hot-net evaluation window.
- Java caps sink-pin scans per evaluated hot net.
- Java distinguishes exact fanout counts from exact, sampled, skipped, or unavailable load geometry.
- Extremely large fanout nets are summarized deterministically when full sink geometry is too expensive.
- The Java enrichment artifact, benchmark summary/logs, and final `candidate_path_group_snapshot` / `final_feature_extraction` expose hot-net evaluation and sink-scan limits.
- Downstream consumers can distinguish exact fanout evidence from sampled load spread evidence.

Do not implement adjacent scale-opt prompts here:

- Do not change Vivado timing path export caps, branch-pair scanning, Python-to-Java payload caps, Java route-branch candidate evaluation, or route-branch geometry budgets; those belong to Prompts 2 through 6.
- Do not cache whole-design route pressure or change global route-pressure scanning; that belongs to Prompt 8.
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
- Keep Vivado congestion evidence separate from RapidWright route-pressure, route-geometry, and fanout evidence.
- Hot-net evidence is bounded, source-backed, and diagnostic-rich. Do not send all high-fanout nets, all sink pins, full netlists, or full PIP dumps.
- Optional, capped, sampled, or unavailable evidence must carry explicit `source`, `collected`, `computed`, `status`, `reason`, `limit`, or count fields as appropriate.
- Do not infer that a high-fanout net has clustered or unclustered loads simply because sink geometry was sampled or skipped. Unknown because capped is not evidence against clustering.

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

You may add or extend a small evidence-limit/status object such as `fanout_summary`, `fanout_limits`, `evidence_limits`, or an existing source-limit metadata family from earlier scale-opt prompts. Use the existing local pattern if one already exists. Do not remove or weaken existing candidate-group fields.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, schema/config discipline, benchmark expectations, and code hygiene rules.
- `docs/feature_extraction_reimplementation/scale_opt_context.md`: Prompt 7 boundary and adjacent out-of-scope scale risks.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: original Prompts 7, 9, 10, 11, 12, 13, 14, and 15 only to understand RapidWright enrichment, route branch evidence, fanout evidence, route-pressure separation, branch splitting, cross-group context, derived flags, and runtime feature use.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, candidate group contracts, fanout evidence expectations, Vivado/RapidWright authority split, and do/do-not list.
- Prior scale-opt prompts under `docs/feature_extraction_reimplementation/prompts/scale_opts/`: especially Prompts 4 through 6, to reuse existing source-limit metadata, worker config plumbing, and benchmark CLI style.
- `docs/api_refs/rapidwright/design_netlist.md`: local notes for RapidWright `Net`, `SitePinInst`, and netlist lookup APIs.
- `docs/api_refs/rapidwright/checkpoint_io.md`: local notes for RapidWright checkpoint loading and identity if worker request behavior changes.

Inspect these implementation files:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`: `computeFanout(...)`, `fanoutAccumulators(...)`, `computeHotNetEvidence(...)`, `fanoutDriverTile(...)`, `sinkClusterScore(...)`, `HotNetEvidence`, `FanoutResult`, `FanoutDiagnostic`, `appendFanout(...)`, `appendFanoutDetails(...)`, `appendHotNets(...)`, and `appendFanoutDiagnostics(...)`.
- `src/fpl26_agent/features/rapidwright_mapping.py`: `build_candidate_group_mapping_payload(...)` if new Java request options are needed, enrichment report validation, `_validate_fanout_block(...)`, `apply_rapidwright_enrichment_to_snapshot(...)`, and any config fields passed to the Java worker.
- `src/fpl26_agent/features/extraction.py`: `FeatureEvidenceExtractionConfig`, config coercion, `_enrich_and_apply(...)`, operation logs, and final artifact/result assembly.
- `src/fpl26_agent/sessions/rw_worker_client.py`: `enrich_candidate_path_groups(...)` request construction if hot-net evaluation or sink-scan limits need to be passed to Java.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark CLI, extraction config construction, artifact writing, RapidWright enrichment producer status, final snapshot checks, and summary output.
- `schemas/candidate_path_group_snapshot.schema.json`: if adding or tightening explicit LLM-visible fanout limit fields.
- `tools/feature_extraction/README.md`: current focused benchmark command and artifact family.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/features/contracts.py`: artifact filenames and candidate snapshot constants.
- `src/fpl26_agent/config.py`: runtime config only if fanout budgets must be project-configurable beyond the production extractor config.
- `src/fpl26_agent/runtime/measurement.py`: only to confirm runtime uses the same production extractor and final evidence snapshot.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

This prompt touches RapidWright `Net.getFanOut()`, `Net.getSinkPins()`, `Net.getSource()`, and `SitePinInst.getTile()` behavior. Verify exact APIs before implementation if you add or change calls.

Use local docs before browsing:

- `docs/api_refs/rapidwright/design_netlist.md`
- `docs/api_refs/rapidwright/checkpoint_io.md`

If local docs are insufficient, use official RapidWright Javadocs or upstream source for `Net.getFanOut()`, `Net.getSinkPins()`, `Net.getSource()`, `SitePinInst.getTile()`, and related classes. Do not rely on memory for external APIs or tool behavior.

## Required Behavior

### 1. Add Hot-Net Fanout Budgets

Add production budgets for hot-net fanout evidence:

- A bounded number of hot-net candidates per candidate group that may receive sink-geometry evaluation. Reasonable names include `hot_net_evaluation_limit`, `rw_hot_net_evaluation_limit`, or `max_hot_nets_to_evaluate_per_group`.
- A bounded number of sink pins per evaluated hot net that may be inspected for load geometry. Reasonable names include `max_sink_pins_per_hot_net`, `rw_max_hot_net_sink_pins`, or `max_hot_net_sink_scan_pins`.

The hot-net evaluation limit should be at least `MAX_HOT_NETS_PER_GROUP` by default, preferably a small multiple, so unresolved or skipped geometry does not starve emitted evidence. The sink-pin scan limit should be large enough to preserve useful spread evidence on normal nets while bounding pathological high-fanout nets.

Validate budgets as positive integers. If Prompt 1 established hard maximum/clamp diagnostics, follow that pattern. The benchmark must be able to intentionally lower these values to tiny numbers to prove evaluation and sink-scan diagnostics.

If an existing `high_fanout_min` config prevents a small benchmark from producing hot nets, add a narrow benchmark override for `high_fanout_min` only if needed for verification. Do not change production default semantics just to make the smoke run easier.

### 2. Rank Hot-Net Candidates Before Sink Scans

Build the set of candidate fanout nets as today, but do not scan sink pins to decide which nets deserve expensive load-geometry work.

Use cheap pre-scan fields:

- candidate-group coverage from `FanoutAccumulator`,
- exact fanout from `net.getFanOut()`,
- clock-like status from `net.isClockNet()`,
- representative path rank and net index when available,
- source pin availability when already known,
- net name as a deterministic tie-breaker.

Filter out clock-like nets and nets below `high_fanout_min` before sink scans. Then rank remaining hot-net candidates deterministically, for example:

1. `critical_group_coverage` descending,
2. `fanout` descending,
3. `representative_path_rank` ascending,
4. `representative_net_index` ascending,
5. `netName` ascending.

Evaluate sink geometry only for the first `hot_net_evaluation_limit` ranked candidates. For hot-net candidates outside that window, emit bounded diagnostics or aggregate counts with a reason such as `hot_net_evaluation_window_omitted`.

After evidence is computed for the evaluation window, keep the existing emitted list cap (`MAX_HOT_NETS_PER_GROUP`) distinct from the evaluation window. Do not conflate "not evaluated", "evaluated but not emitted", and "emitted".

### 3. Cap Sink-Pin Scans Per Hot Net

In `computeHotNetEvidence(...)`, cap the number of sink pins inspected for load geometry.

The implementation must preserve exact fanout count separately from geometry sample count:

- `fanout` should remain the net's fanout from RapidWright, not the number of sampled sinks.
- `resolved_load_tile_count` should describe resolved sampled or exact load tiles according to status.
- `sink_scan_source_count` or equivalent should describe how many sink pins were available when known.
- `sink_scan_emitted_count`, `sink_scan_sampled_count`, or equivalent should describe how many were inspected.
- `sink_scan_omitted_count` should describe how many were not inspected when known.

Use one of these explicit statuses:

- `exact`: all sink pins were inspected and load bbox/centroid/cluster evidence is exact for the net.
- `sampled`: only a bounded subset of sink pins was inspected; load bbox/centroid/cluster evidence is sampled and must not be treated as exact.
- `skipped_due_to_fanout`: the net is too large to scan, so only fanout and driver/source summary are emitted.
- `unavailable`: sink pins or tiles could not be inspected for a non-cap reason.

The exact status names may differ, but their meaning must be clear in final JSON.

If `Net.getSinkPins()` itself materializes a complete sink list and there is no cheaper API for bounded iteration, verify that behavior. If retrieving the list is unavoidable, still cap all downstream processing and record that sink list materialization remains a known RapidWright API limitation. Do not hide that limitation.

### 4. Do Not Fake Exact Geometry From Samples

For sampled or skipped sink geometry:

- Do not report `load_bbox_area_tiles2` as exact unless all sinks were inspected.
- Do not report `load_centroid_xy` as exact unless all sinks were inspected.
- Do not report `driver_to_load_centroid_distance_tiles` as exact unless the centroid is exact.
- Do not roll sampled `sink_cluster_score` into `sink_cluster_score_max` as if it were exact unless the top-level fanout object clearly marks the aggregate as sampled.

Prefer explicit status-wrapped fields where needed, for example:

```json
"load_geometry": {
  "status": "sampled",
  "sampled_sink_pin_count": 64,
  "source_sink_pin_count": 742,
  "omitted_sink_pin_count": 678,
  "sampling_policy": "rapidwright_sink_order_prefix",
  "load_bbox_area_tiles2": 1240,
  "load_centroid_xy": {"x": 142.5, "y": 87.0},
  "sampled_metrics_are_exact": false
}
```

If the existing schema is flatter, use explicit companion fields such as `load_geometry_status`, `sink_scan_status`, `sink_scan_limit`, and `sampled_metrics_are_exact`. The important rule is that the LLM can tell exact geometry from sampled geometry.

### 5. Summarize Extremely Large Fanout Nets Deterministically

For extremely large nets where even bounded sampling is not appropriate or not reliable:

- Preserve exact `fanout`, `critical_group_coverage`, `clock_like` filtering result, driver/source pin evidence when available, and the reason load geometry was skipped.
- Mark `load_geometry_status` or equivalent as `skipped_due_to_fanout`.
- Include the configured sink-scan limit and the net fanout.
- Emit a bounded diagnostic such as `hot_net_sink_scan_skipped_due_to_fanout_limit`.
- Do not enumerate omitted sink pins.

If a deterministic sampling policy is used, document it in the artifact, such as `rapidwright_sink_order_prefix`. Do not sort all sink pins merely to sample deterministically if sorting requires scanning the entire sink list and defeats the cap.

### 6. Update Fanout Summaries, Diagnostics, And Final Evidence

Extend fanout summary and diagnostics so evaluation and sink-scan limits are visible in all relevant artifacts.

A reasonable `fanout` shape is:

```json
"fanout": {
  "source": "RapidWright netlist/connectivity",
  "hot_net_count": 7,
  "max_fanout": 742,
  "sink_cluster_score_max": {
    "status": "sampled",
    "value": 0.63,
    "reason": "one_or_more_top_hot_nets_sampled"
  },
  "hot_net_evaluation_limit": 8,
  "max_emitted_hot_nets": 5,
  "max_sink_pins_per_hot_net": 64,
  "hot_net_candidates_count": 15,
  "hot_net_evaluation_count": 8,
  "hot_net_omitted_before_sink_scan_count": 7,
  "sink_scan_exact_hot_net_count": 3,
  "sink_scan_sampled_hot_net_count": 4,
  "sink_scan_skipped_hot_net_count": 1,
  "sink_scan_limited": true,
  "top_hot_nets": []
}
```

The exact shape may differ, but it must answer:

- How many candidate hot nets existed?
- How many received sink-geometry evaluation?
- How many were omitted before sink scanning?
- What was the sink-pin scan limit?
- Which emitted hot nets have exact load geometry?
- Which emitted hot nets have sampled or skipped load geometry?
- Should downstream consumers treat load bbox, centroid, driver distance, or sink cluster score as exact, sampled, unavailable, or unknown?

`fanout_diagnostics` should include bounded entries or aggregate counts for:

- hot-net candidates omitted before sink scanning,
- sink scan limit hit,
- skipped due to extreme fanout,
- diagnostic list cap if one is introduced.

If emitting one diagnostic per omitted hot net would become too large, cap the diagnostic list and expose omitted diagnostic counts. Do not solve one scale problem by dumping unbounded diagnostics.

`candidate_path_group_snapshot.json` and `final_feature_extraction.json` must expose the fanout evaluation and sink-scan limit fields per candidate group. It is not enough for the information to appear only in private Java logs, `fanout_details`, or `rapidwright_enrichment.json`.

### 7. Update Validators And Consumers Without Losing Semantics

Update Python validators and enrichment application logic so exact, sampled, skipped, and unavailable fanout evidence is accepted and preserved.

Important requirements:

- Exact fanout count remains valid and useful even when load geometry is sampled or skipped.
- `top_hot_nets` remains bounded and deterministically sorted.
- If `sink_cluster_score_max` or hot-net load geometry becomes status-wrapped, update validators and downstream code deliberately.
- Derived evidence flag `high_fanout_branch_present` may still use exact fanout and route-branch evidence, but it must not imply exact sink clustering when sink geometry was sampled.
- Branch splitting and cross-group context must not treat sampled load bbox/centroid as exact physical spread evidence unless metadata preserves that limitation.
- Do not expose old flat fields such as `route_fragility_score`, `congestion_score`, `pathology_guess`, or `pathology_confidence`.

If a downstream path cannot safely consume sampled load geometry, keep sampled metrics in a separate explicit object while retaining existing exact fields only for exact evidence. In that case, the final candidate group must still expose sampled/skipped status and counts in a first-class, LLM-visible place.

### 8. Keep Runtime And Benchmark On The Same Implementation

The feature extraction benchmark and runtime measurement must continue to use the same production extraction implementation. Do not add a benchmark-only fanout limiter.

If you add new config fields, thread them through the production extraction config and benchmark CLI using the repository's existing config patterns. The benchmark must be able to run with deliberately tiny budgets to prove diagnostics, and the default runtime path must receive the production defaults.

## Error Handling And Diagnostics

Fail loudly for prompt-related contract errors:

- missing or invalid hot-net evaluation or sink-scan budgets,
- negative or non-finite summary counts,
- sink scan count greater than configured sink scan limit,
- hot-net evaluation count greater than configured evaluation limit,
- sampled/skipped load geometry emitted without explicit status,
- sampled load bbox/centroid/cluster score presented as exact,
- emitted hot-net count greater than `MAX_HOT_NETS_PER_GROUP`,
- fanout summary counts inconsistent with candidate/evaluation/emitted counts,
- final candidate snapshot missing fanout evaluation or sink-scan limit metadata,
- benchmark summary/logs not reflecting an intentionally triggered sink-scan limit.

For optional RapidWright evidence unavailable after budget checks, preserve explicit diagnostic reasons. Do not turn unavailable or sampled fanout geometry into fake zeros, fake exact values, or empty "complete" evidence.

All new JSON must be deterministic, finite, and bounded. Preserve sorted/stable behavior used by existing artifact writers.

## Benchmark And Verification

Use source checks, focused compile checks, Java compile proof, and the feature extraction benchmark. Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite unless you add a tiny prompt-specific unit check and need to run only that check.

Run focused source checks before and after implementation to understand the fanout path:

```powershell
rg -n "computeFanout|computeHotNetEvidence|HotNetEvidence|FanoutResult|appendFanout|appendHotNets|_validate_fanout_block|apply_rapidwright_enrichment_to_snapshot" java\rw_worker src\fpl26_agent tools\feature_extraction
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
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt07_fanout_default --compile-worker auto
```

Then run a tiny-budget smoke that intentionally triggers hot-net evaluation and sink-scan limits. Use the actual CLI flag names you add, following the benchmark's style. Example:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt07_fanout_limited --compile-worker auto --rw-hot-net-evaluation-limit 1 --rw-max-hot-net-sink-pins 2 --high-fanout-min 1
```

If the selected DCP does not produce hot nets, try `amd_mini-isp_2025.1` or use a slightly broader but still lightweight extraction configuration, such as more exported paths or candidate groups. Do not use the full benchmark portfolio.

Inspect artifacts and logs. Passing behavior requires:

- `rapidwright_enrichment.json` exists and contains per-group fanout evaluation and sink-scan budget fields.
- `candidate_path_group_snapshot.json` and `final_feature_extraction.json` contain the same LLM-visible fanout limit/status metadata for each enriched candidate group.
- With tiny budgets and suitable hot nets, at least one group reports sink-scan-limited, sampled, or skipped fanout load geometry.
- Hot-net sink processing does not inspect more sinks than the configured sink-scan limit per evaluated hot net.
- Hot-net candidate geometry evaluation does not exceed the configured hot-net evaluation limit per group.
- Exact fanout count remains separate from sampled sink geometry count.
- Sampled or skipped load geometry does not present bbox, centroid, driver distance, or sink cluster score as exact.
- Diagnostics or aggregate diagnostics make omitted-before-sink-scan and sink-scan-limited behavior visible without dumping unbounded sink data.
- Logs or benchmark summary include budget values, hot-net candidate count, evaluation count, emitted count, exact/sampled/skipped count, and sink-scan-limited status.
- Final evidence does not contain old flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, or `pathology_confidence`.
- Runtime-facing extraction still uses the production feature extractor; no benchmark-only limiter or old feature fallback is introduced.

Regression examples:

- Java still scans every sink pin on every hot net before applying any cap.
- A sampled load bbox/centroid is emitted without a sampled status.
- `fanout` is replaced with sampled sink count.
- The sink-scan limit is only visible in logs but missing from `final_feature_extraction.json`.
- Derived flags or branch splitting treat sampled load geometry as exact spread evidence.
- Benchmark tiny-limit mode silently passes without proving a fanout scan limit was hit.
- Prompt 8 whole-design route-pressure caching is mixed into this prompt without a clear necessity.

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

Benchmark failures must be investigated. Do not ignore failures that affect fanout budget enforcement, sampled/skipped evidence serialization, final snapshot visibility, diagnostics, Java worker protocol compatibility, or evidence-first serialization.

## Completion Criteria

You may finish only after:

- Java ranks hot-net candidates cheaply before expensive sink geometry scans.
- Java bounds the number of hot-net candidates per group that receive sink geometry evaluation.
- Java bounds sink-pin scans per evaluated hot net.
- Exact fanout remains separate from exact, sampled, skipped, or unavailable load geometry.
- Sampled/skipped hot-net load evidence is never presented as exact.
- `rapidwright_enrichment.json`, `candidate_path_group_snapshot.json`, and `final_feature_extraction.json` expose fanout budget/status metadata.
- Benchmark logs or summary make hot-net evaluation-limited and sink-scan-limited behavior obvious.
- Downstream branch splitting, fanout/overlap consumers, cross-group context, and derived evidence flags do not treat sampled load geometry as complete.
- Changes are limited to the necessary files for this prompt, and any additional files are justified.
- Relevant context from `context.md` and `scale_opt_context.md` has been respected.
- Any external API or tool behavior used by the implementation has been verified against local docs or authoritative sources.
- Focused Python compile checks pass.
- Java compile proof passes through Gradle or the benchmark's worker compile path.
- Lightweight feature extraction benchmark checks pass for a normal default run and an intentionally limited fanout run.
- Outputs, logs, and artifacts have been inspected for the invariants above.
- No known prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what docs or sources were used, and what remains intentionally deferred to Prompt 8.

## Implementation Guidance

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Use judgment to implement the intended fanout sink-scan bounds correctly, not to redesign unrelated systems.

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

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. Passing commands alone are not enough if produced artifacts hide capped evidence, contain suspicious always-zero metrics, or make sampled fanout geometry look exact.
