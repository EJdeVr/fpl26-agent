Prompt 8

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Cache Or Bound Route Pressure

Implement scale-opt Prompt 8 from `docs/feature_extraction_reimplementation/scale_opt_context.md`: stop repeated full-design RapidWright route-pressure scans on the same unchanged checkpoint, and make any bounded/proxy route-pressure computation explicit in logs and final evidence.

This prompt is about the scale issue:

```text
Medium-High: Whole-design route-pressure scans every net/PIP each extraction.
CandidateGroupFeatureService.java loops all design nets and PIPs. extraction.py can trigger a second enrichment pass after branch splitting, recomputing unchanged global pressure.
Fix: cache route pressure per checkpoint identity or compute a bounded candidate-window proxy; avoid recomputation when the DCP is unchanged.
```

The key rule for all scale-opt work applies here: if anything is truncated, capped, sampled, skipped, source-limited, proxy-scoped, cache-reused, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot/final feature matrix so the LLM can know the evidence was bounded or reused. Do not make a candidate-window pressure proxy look like full-design route pressure.

This prompt assumes scale-opt Prompts 1 through 7 are complete:

- Prompt 1: user-facing feature extraction limits have production hard maximums or explicit clamp diagnostics.
- Prompt 2: bulky ordered Vivado timing-path object export has per-path cap/source-limit metadata visible in final feature evidence.
- Prompt 3: Vivado branch-pair extraction and segmented-net fallback are budgeted, with source-limit metadata visible in final feature evidence.
- Prompt 4: Python caps the RapidWright mapping payload per candidate group before calling the Java worker, and payload cap metadata is visible in final feature evidence.
- Prompt 5: Java cheaply ranks route branch candidates and evaluates only a bounded candidate window before the emitted-branch cap.
- Prompt 6: Java bounds per-branch route geometry by net PIP count and branch walk length, with full/partial/limited route-geometry status visible in final evidence.
- Prompt 7: Java bounds hot-net fanout evaluation and sink scans, with exact/sample/skip status visible in final evidence.

If the source-limit plumbing from these prompts is missing, stop and report the prerequisite gap instead of creating a parallel metadata family. Do not reintroduce old flat feature fields or build a benchmark-only workaround.

## What This Prompt Is For

The current Java enrichment flow computes route pressure by scanning the entire routed DCP:

- `computeRoutePressure(Design design)` loops over `design.getNets()`.
- It reads `net.getPIPs()` for every net with routed PIPs.
- It visits every PIP tile.
- For every PIP, it increments every route-pressure window that contains that tile.
- It then sorts candidate pressure windows and emits `MAX_ROUTE_PRESSURE_REGIONS` global pressure regions.

The Python production extractor can call RapidWright enrichment more than once for the same unchanged checkpoint:

- First enrichment runs after the initial candidate path groups are built.
- Branch splitting may replace broad groups with split groups.
- When replacement is applied, `_enrich_and_apply(...)` runs a second time against the same checkpoint to enrich the final candidate snapshot.
- The DCP has not changed, so global route-pressure summary should not need to scan the whole design again.

After this prompt:

- Route-pressure computation is not repeated for the same unchanged checkpoint identity and same route-pressure configuration within a warm worker/extraction flow.
- Route-pressure artifacts clearly say whether pressure was computed, reused from cache, or computed as a bounded proxy.
- If full-design route pressure is computed, it remains clearly separated from Vivado congestion and remains a RapidWright route-pressure proxy, not congestion truth.
- If a bounded candidate-window proxy is implemented instead of or in addition to full-design caching, its scope, limits, omitted counts, and non-global semantics are explicit in `rapidwright_routing_pressure_summary`, overlap evidence, benchmark logs, and final feature evidence.
- Branch-splitting re-enrichment can reuse cached route pressure or pass a prior pressure summary without recomputing unchanged global pressure.
- Per-group congestion/pressure overlap continues to use the same pressure-region IDs and remains deterministic.

Do not implement adjacent or unrelated work here:

- Do not change Vivado timing path export caps, branch-pair scanning, Python-to-Java payload caps, Java route-branch candidate evaluation, route-branch geometry budgets, or hot-net fanout sink scans; those belong to Prompts 2 through 7.
- Do not merge Vivado congestion and RapidWright route-pressure semantics.
- Do not reintroduce `congestion_score`, `route_fragility_score`, pathology labels, action scores, or recommended actions.
- Do not implement broad shared worker pools, parallel extraction, physopt changes, planner changes, or runtime action changes.

## Architecture Context To Preserve

Preserve the feature extraction architecture established by the reimplementation:

- Vivado owns timing truth, timing criticality order, path groups, selector validation, setup/hold classification, and post-action timing checks.
- RapidWright provides physical and routing evidence only. It must not decide what Vivado considers critical.
- The LLM receives evidence, not deterministic root-cause labels, action scores, heuristic scores, or recommended actions.
- Candidate snapshots contain top-K deterministic candidate path groups in current criticality order.
- Candidate group IDs are stable across iterations and do not depend on rank.
- `current_most_critical_group_id` remains the only special candidate group marker.
- Cross-group context compares only `current_most_critical_group_id` to each other emitted candidate group.
- Keep Vivado congestion evidence separate from RapidWright route-pressure evidence.
- RapidWright route pressure is a routed-resource usage proxy. It is not Vivado congestion and must not be renamed or treated as congestion truth.
- Optional, capped, sampled, reused, proxy-scoped, or unavailable evidence must carry explicit `source`, `scope`, `collected`, `computed`, `status`, `reason`, `cache_status`, `limit`, or count fields as appropriate.
- Do not send full netlists, full PIP dumps, all constraints, all paths, or all high-fanout nets.

The final evidence-first feature object must continue to be shaped around:

```json
{
  "global_context": {
    "schema_version": "llm_physopt_global_context_v2",
    "rapidwright_routing_pressure_summary": {}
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

You may add or extend compact evidence-limit/status fields in `rapidwright_routing_pressure_summary`, `route_pressure_diagnostics`, and per-group `congestion_and_pressure_overlap.rapidwright_pressure`. Use existing source-limit metadata patterns from earlier scale-opt prompts when available. Do not remove or weaken existing candidate-group fields.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, checkpoint/session discipline, schema/config discipline, benchmark expectations, and code hygiene rules.
- `docs/feature_extraction_reimplementation/scale_opt_context.md`: Prompt 8 boundary and adjacent out-of-scope scale risks.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: original Prompts 7, 9, 11, 12, 13, 14, and 15 only to understand RapidWright enrichment, route branches, route pressure vs Vivado congestion, branch splitting, cross-group context, derived flags, and runtime feature use.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, candidate group contracts, route-pressure/congestion separation, Vivado/RapidWright authority split, and do/do-not list.
- Prior scale-opt prompts under `docs/feature_extraction_reimplementation/prompts/scale_opts/`: especially Prompts 4 through 7, to reuse existing source-limit metadata, worker config plumbing, and benchmark CLI style.
- `docs/api_refs/rapidwright/design_netlist.md`: local notes for RapidWright `Design`, `Net`, `PIP`, and routed design lookup APIs.
- `docs/api_refs/rapidwright/checkpoint_io.md`: local notes for RapidWright checkpoint loading, DCP identity, and sidecar behavior.

Inspect these implementation files:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`: `enrichCandidatePathGroups(...)`, `buildEnrichmentReport(...)`, `computeRoutePressure(...)`, `appendRoutePressureSummary(...)`, `appendRoutePressureDiagnostics(...)`, `computeCongestionAndPressureOverlap(...)`, `appendCongestionAndPressureOverlap(...)`, `RoutePressureSummary`, `PressureWindowAccumulator`, `PressureRegion`, and checkpoint identity serialization.
- `src/fpl26_agent/features/extraction.py`: `extract_feature_evidence(...)`, branch-splitting re-enrichment around `_enrich_and_apply(...)`, `FeatureEvidenceExtractionConfig`, config coercion, operation logs, and global context update from `rapidwright_routing_pressure_summary`.
- `src/fpl26_agent/features/rapidwright_mapping.py`: `build_candidate_group_mapping_payload(...)` if route-pressure options or prior summary are passed to Java, `_validate_route_pressure_summary(...)`, `_validate_congestion_and_pressure_overlap(...)`, `validate_rapidwright_enrichment_report(...)`, and `apply_rapidwright_enrichment_to_snapshot(...)`.
- `src/fpl26_agent/sessions/rw_worker_client.py`: `enrich_candidate_path_groups(...)` request construction if cache/proxy options or previous route-pressure summaries need to be passed to the worker.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark CLI, extraction config construction, artifact writing, global context status, RapidWright enrichment producer status, final snapshot checks, and summary output.
- `schemas/global_context.schema.json` and `schemas/candidate_path_group_snapshot.schema.json`: if adding or tightening explicit route-pressure cache/proxy fields.
- `tools/feature_extraction/README.md`: current focused benchmark command and artifact family.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/features/contracts.py`: artifact filenames and schema constants.
- `src/fpl26_agent/config.py`: runtime config only if route-pressure cache/proxy controls must be project-configurable beyond the production extractor config.
- `src/fpl26_agent/runtime/measurement.py`: only to confirm runtime uses the same production extractor and final evidence snapshot.
- Java worker store/session classes under `java/rw_worker/src/main/java/com/fpl26/rw/`: only if cache invalidation must hook into checkpoint reload or DCP store behavior.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

This prompt touches RapidWright `Design.getNets()`, `Net.getPIPs()`, `PIP.getTile()`, DCP identity, and worker checkpoint lifecycle behavior. Verify exact APIs and checkpoint identity behavior before implementation if you add or change calls.

Use local docs before browsing:

- `docs/api_refs/rapidwright/design_netlist.md`
- `docs/api_refs/rapidwright/checkpoint_io.md`
- `docs/api_refs/vivado/session_and_checkpointing.md` only if you need to reason about checkpoint identity passed from Vivado/runtime into RapidWright.

If local docs are insufficient, use official RapidWright Javadocs or upstream source for `Design`, `Net`, `PIP`, and checkpoint reading/caching behavior. Do not rely on memory for external APIs or tool behavior.

## Required Behavior

### 1. Avoid Recomputing Unchanged Full-Design Route Pressure

Prefer a cache keyed by immutable checkpoint identity and route-pressure configuration. At minimum, the key must include:

- normalized checkpoint path or checkpoint identity label,
- checkpoint byte count,
- checkpoint SHA-256,
- route-pressure window dimensions,
- emitted pressure-region cap,
- route-pressure mode or proxy/full setting,
- any scan/sample limits if added.

The cache may be in-memory inside the warm Java worker. It does not need to persist across worker restarts unless the codebase already has a safe cache location. A cold worker cache miss is acceptable, but a warm worker second enrichment for the same unchanged DCP should not scan all nets/PIPs again.

When a candidate DCP changes, the cache must miss. Do not reuse pressure summaries across different checkpoint fingerprints, even if paths are similar. Checkpoint manager and worker reload behavior must remain literal; do not skip checkpoint loads or mutate DCP identity to get a cache hit.

The route-pressure summary and diagnostics must expose:

- `cache_status`: `computed`, `hit`, `miss`, `disabled`, or equivalent,
- cache key fingerprint fields that are safe to expose, such as checkpoint SHA-256 prefix and route-pressure config,
- whether the returned pressure regions came from a full scan or cache reuse,
- net/PIP scan counts from the original computation when cached,
- timestamp/order-free deterministic metadata; do not add nondeterministic wall-clock timestamps to the LLM-facing snapshot.

### 2. Preserve Full-Design Semantics When Full Route Pressure Is Used

If full-design route pressure is computed or reused from cache, keep the current semantics explicit:

- `source`: `routed_dcp`,
- `definition`: `Post-route routed-resource usage proxy; not Vivado congestion.`,
- `scope`: `full_routed_dcp` or equivalent,
- `computed: true`,
- `window_size_tiles`,
- bounded `top_pressure_regions`,
- diagnostics with `total_nets_visited`, `routed_nets_with_pips`, `routed_pips_considered`, `skipped_pips_without_tile`, candidate window count, emitted region count, and cache status.

Do not relabel RapidWright route pressure as Vivado congestion. Do not expose old flat `congestion_score`.

### 3. Optional Bounded Candidate-Window Proxy Must Be Explicit

The scale context allows a bounded candidate-window proxy if that is a better engineering fit than full-design cache. If you implement a proxy mode, it must be explicit and must not masquerade as full-design route pressure.

Proxy route pressure must expose:

- `scope`: `candidate_window_proxy` or equivalent,
- source candidate group IDs or route-branch/cell windows used,
- requested/source candidate group count,
- emitted/used candidate group count,
- route PIP/cell/window limits,
- omitted counts and reasons,
- `computed: true` only for the proxy scope, not for full design,
- `status`: `proxy_scoped` or equivalent,
- `reason` explaining why full-design route pressure was not computed.

Per-group `congestion_and_pressure_overlap.rapidwright_pressure` must reference proxy regions as proxy regions and must not imply all-design pressure context. Global context must also preserve the proxy scope so the LLM can interpret it correctly.

If you choose the cache approach and keep full-design route pressure as the default, a bounded proxy mode is not required for this prompt. Do not add a proxy just for novelty if cache solves the repeated-scan issue cleanly.

### 4. Reuse Pressure Across Branch-Splitting Re-Enrichment

The production extractor can enrich twice on the same checkpoint when branch splitting replaces groups. Update the flow so the second enrichment does not recompute unchanged route pressure.

Acceptable approaches include:

- Java worker cache: the second `enrich_candidate_path_groups` call receives the same checkpoint identity and route-pressure config, hits cache, and uses cached pressure regions while recomputing per-group geometry/fanout/overlap for new groups.
- Python pass-through: the first enrichment's `rapidwright_routing_pressure_summary` is passed into the second enrichment request and Java validates/reuses it against the same checkpoint identity/config instead of rescanning.
- A small shared production helper that owns route-pressure reuse across `_enrich_and_apply(...)` calls.

Whichever approach you choose, the second enrichment's `rapidwright_enrichment.json`, global context, operation log, and benchmark summary must make reuse visible.

Do not skip recomputing per-group evidence for the new split candidate groups. Only global route pressure is reusable across unchanged checkpoint identity/config.

### 5. Keep Overlap Evidence Consistent

Per-group `congestion_and_pressure_overlap.rapidwright_pressure` depends on pressure-region IDs from the route-pressure summary.

Requirements:

- Cached pressure regions must have the same deterministic region IDs and bbox values as the original computation.
- Validators must still ensure per-group overlap references valid global pressure-region IDs.
- If route pressure is cached, per-group overlap should report that the pressure regions came from cached full-design route pressure or equivalent metadata.
- If route pressure is proxy-scoped, per-group overlap must preserve proxy scope and must not imply all-design overlap.
- If route pressure is unavailable or disabled, per-group overlap must carry explicit `computed: false` and `reason`, not fake empty success.

### 6. Update Validators, Artifacts, And Final Evidence

Update Python validators and enrichment application logic so route-pressure cache/proxy metadata is accepted and preserved.

The following artifacts must expose route-pressure cache/proxy state:

- `rapidwright_enrichment.json`,
- `global_context.json` under `rapidwright_routing_pressure_summary`,
- `candidate_path_group_snapshot.json` through per-group `congestion_and_pressure_overlap` and any group-level evidence-limit metadata,
- `final_feature_extraction.json`,
- `feature_extraction_benchmark_summary.json` / producer statuses or logs.

If the route-pressure summary is cached, cached metadata must be visible in the final feature matrix. If the route-pressure computation is proxy-scoped or bounded, proxy scope and limit metadata must be visible in the final feature matrix.

All new JSON must be deterministic, finite, and bounded. Do not include full net names for every scanned net, all PIP keys, full PIP dumps, or unbounded diagnostic lists.

### 7. Keep Runtime And Benchmark On The Same Implementation

The feature extraction benchmark and runtime measurement must continue to use the same production extraction implementation. Do not add a benchmark-only cache or benchmark-only route-pressure bypass.

If you add new config fields, thread them through the production extraction config and benchmark CLI using the repository's existing config patterns. The benchmark must be able to exercise a repeated-enrichment cache hit or a deliberate proxy/limit mode, and the default runtime path must receive production defaults.

## Error Handling And Diagnostics

Fail loudly for prompt-related contract errors:

- missing or invalid route-pressure cache/proxy config,
- cache hit for a different checkpoint SHA-256, byte count, window size, region cap, or route-pressure mode,
- cache metadata missing from a cached route-pressure summary,
- proxy-scoped route pressure emitted without explicit proxy scope and limits,
- full-design route pressure summary emitted after a bounded/proxy scan,
- per-group pressure overlap referencing unknown pressure-region IDs,
- route-pressure summary counts negative or non-finite,
- second enrichment on unchanged checkpoint recomputing route pressure without an explicit reason,
- final global context or final feature extraction missing route-pressure cache/proxy metadata.

For optional RapidWright evidence unavailable after cache/proxy checks, preserve explicit diagnostic reasons. Do not turn unavailable route pressure into fake zeros, fake success, or generic congestion evidence.

## Benchmark And Verification

Use source checks, focused compile checks, Java compile proof, and the feature extraction benchmark. Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite unless you add a tiny prompt-specific unit check and need to run only that check.

Run focused source checks before and after implementation to understand the route-pressure path:

```powershell
rg -n "computeRoutePressure|RoutePressureSummary|appendRoutePressure|route_pressure|rapidwright_routing_pressure_summary|_enrich_and_apply|branch_splitting|validate_rapidwright_enrichment_report" java\rw_worker src\fpl26_agent tools\feature_extraction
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
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt08_route_pressure_default --compile-worker auto
```

Then run a lightweight route-pressure reuse smoke. Use the actual CLI flag name you add if you add one. The smoke must exercise two enrichment requests for the same unchanged checkpoint identity/config, preferably through the production branch-splitting re-enrichment path when replacement occurs. If branch splitting is not reliably triggered by the small DCP, add a narrow benchmark smoke mode that calls the production RapidWright enrichment path twice with the same snapshot/checkpoint and records route-pressure cache behavior. Example command shape:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt08_route_pressure_cache --compile-worker auto --exercise-route-pressure-cache
```

If you implement a bounded proxy mode, add and run a tiny proxy/limit smoke using the actual CLI flags. Example:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt08_route_pressure_proxy --compile-worker auto --rw-route-pressure-mode candidate-window-proxy --rw-route-pressure-max-pips 64
```

Do not use the full benchmark portfolio.

Inspect artifacts and logs. Passing behavior requires:

- `rapidwright_enrichment.json` exists and contains `rapidwright_routing_pressure_summary`.
- `global_context.json` and `final_feature_extraction.json` contain route-pressure cache/proxy metadata.
- Normal default full-design mode keeps route pressure separate from Vivado congestion and reports full-design scope.
- Repeated enrichment on the same unchanged checkpoint/config records a cache hit or explicit reuse for route pressure.
- Cache hits reuse the same deterministic pressure-region IDs and bbox values.
- Route-pressure diagnostics include cache status, safe cache key/fingerprint info, full-scan counts from the original computation, and emitted region count.
- Per-group `congestion_and_pressure_overlap.rapidwright_pressure` references valid pressure-region IDs and preserves cache/proxy scope.
- If proxy mode is implemented, proxy summary and overlap evidence clearly say `candidate_window_proxy` or equivalent and expose limits/omitted counts.
- Benchmark summary or logs include route-pressure computed count, cache hit count, cache miss count, and proxy/limited count when relevant.
- Final evidence does not contain old flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, or `pathology_confidence`.
- Runtime-facing extraction still uses the production feature extractor; no benchmark-only route-pressure bypass or old feature fallback is introduced.

Regression examples:

- Branch-splitting re-enrichment scans all design nets/PIPs again for unchanged checkpoint/config without an explicit reason.
- Route-pressure cache hits are possible across different checkpoint fingerprints.
- A candidate-window proxy is labeled as full-design route pressure.
- RapidWright route pressure is merged with or renamed to Vivado congestion.
- Per-group overlap references pressure-region IDs that are not in the global route-pressure summary.
- Cache/proxy status is only visible in logs but missing from `final_feature_extraction.json`.
- Benchmark cache smoke silently passes without proving a route-pressure cache hit or explicit reuse.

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

Benchmark failures must be investigated. Do not ignore failures that affect route-pressure cache correctness, checkpoint identity, proxy scope, final snapshot visibility, diagnostics, Java worker protocol compatibility, or evidence-first serialization.

## Completion Criteria

You may finish only after:

- Full-design RapidWright route pressure is not recomputed for the same unchanged checkpoint identity and same route-pressure config in a warm repeated-enrichment flow, or a bounded candidate-window proxy is implemented with explicit proxy scope and limits.
- Route-pressure cache/proxy status is visible in `rapidwright_enrichment.json`, `global_context.json`, `candidate_path_group_snapshot.json`/per-group overlap where relevant, and `final_feature_extraction.json`.
- Branch-splitting re-enrichment reuses route pressure or gives an explicit validated reason for recomputation.
- Full-design route pressure remains separate from Vivado congestion and remains labeled as a RapidWright routed-resource pressure proxy.
- Per-group pressure overlap remains deterministic and references valid global/proxy pressure-region IDs.
- Benchmark logs or summary make route-pressure computation, cache hits, misses, reuse, and proxy/limited behavior obvious.
- Changes are limited to the necessary files for this prompt, and any additional files are justified.
- Relevant context from `context.md` and `scale_opt_context.md` has been respected.
- Any external API or tool behavior used by the implementation has been verified against local docs or authoritative sources.
- Focused Python compile checks pass.
- Java compile proof passes through Gradle or the benchmark's worker compile path.
- Lightweight feature extraction benchmark checks pass for a normal default run and a route-pressure cache/reuse smoke; proxy smoke also passes if proxy mode is implemented.
- Outputs, logs, and artifacts have been inspected for the invariants above.
- No known prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what docs or sources were used, and what remains intentionally deferred.

## Implementation Guidance

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Use judgment to implement the intended route-pressure reuse or bounded-proxy behavior correctly, not to redesign unrelated systems.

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

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. Passing commands alone are not enough if produced artifacts hide capped evidence, contain suspicious always-zero metrics, recompute unchanged route pressure unnecessarily, or make proxy route pressure look like full-design evidence.
