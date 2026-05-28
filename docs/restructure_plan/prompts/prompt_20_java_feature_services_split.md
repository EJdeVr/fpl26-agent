Prompt 20

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Phase 20, "Java Feature Services Split", from `docs/restructure_plan/implementation_plan.md`.

Split the candidate-group enrichment algorithms into cohesive Java services while keeping the `enrich_candidate_path_groups` RPC output compatible. This phase follows Phase 19, which should already have split `CandidateGroupFeatureService.java` into a thin facade plus parser, models, JSON writer, and possibly an interim enrichment engine.

This prompt is responsible for moving candidate mapping, placement geometry, fanout, route-branch feature extraction, route pressure, and congestion/pressure overlap into owned Java services. It may add a shared RapidWright design-analysis cache only if that cache preserves outputs, has a clear benefit, is keyed by loaded design identity and relevant config caps, and is covered by focused tests. Omitting the shared cache is acceptable if the service split is clean and the existing route-pressure cache behavior remains correct.

This is a production-code restructure, not a feature rewrite. Do not change path-group creation, generated Tcl semantics, Vivado signoff, DCP loading, checkpoint ownership, action behavior, promotion rules, Python feature algorithms, or the RPC contract.

## Prerequisite

Verify Phase 19 is present before implementing this phase:

- `CandidateGroupFeatureService.java` should be a thin facade with `public String enrichCandidatePathGroups(String paramsJson)`.
- Parser/model/writer responsibilities should already be outside the facade, for example in `CandidateGroupInputParser.java`, `CandidateGroupModels.java`, and `CandidateGroupJsonWriter.java`.
- If a temporary `CandidateGroupEnrichmentEngine.java` or similarly named orchestrator exists, it is the likely source to split in this phase.

If these Phase 19 boundaries are missing, stop and report that Phase 19 has not been implemented. Do not perform the Phase 19 facade/parser/model/writer split inside this prompt except for tiny compatibility fixes that are necessary to complete Phase 20 safely.

## Required Reading

Read these first:

- `AGENTS.md`
  - Runtime authority, RapidWright worker role, benchmark expectations, real-tool benchmark requirements, restricted directories, and test-maintenance policy.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 20 as the implementation boundary and acceptance criteria. Read Phase 19 only as prerequisite context and Phase 21 only to avoid premature wrapper removal.
- `docs/restructure_plan/context.md`
  - Focus on `Java Candidate Group Feature Code Is Too Monolithic`, `Java Worker Restructure`, the file-boundary rows for `CandidateGroupFeatureService.java` and `PathGroupBranchExtractionService.java`, `Non-Goals`, and `Completion Direction`.
- `docs/restructure_plan/prompts/prompt_19_java_split_facade_first.md`
  - Read only to understand the expected Phase 19 shape. Do not import Phase 19 scope into this phase.

Inspect these Java files as needed:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
  - Thin RPC facade. It should remain thin and keep the constructor/RPC method stable.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupEnrichmentEngine.java` or the current Phase 19 equivalent
  - Likely home of the remaining candidate-group algorithms to split.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupInputParser.java`
  - Request and option models; use its parsed request/options instead of re-parsing JSON.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupModels.java`
  - Shared model classes. Move or expose model types here only as needed by the new services.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupJsonWriter.java`
  - Response serialization. Feature services should return typed results and should not render JSON directly.
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
  - Existing JSON helper behavior. Do not introduce a new JSON library for this split.
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
  - Loaded checkpoint identity access. Read only to preserve current `requireCurrentForIdentity` behavior.
- `java/rw_worker/src/main/java/com/fpl26/rw/PathGroupBranchExtractionService.java`
  - Branch-extraction service boundary. Keep it branch-extraction focused and preserve `rapidwright_path_group_branch_extraction_v1`.
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java` and `TimingGraphService.java`
  - Local Java style and existing RapidWright geometry/route-walk helper patterns. Use as reference only; do not fold candidate-group enrichment into these services unless a very small shared helper is clearly appropriate.

Inspect these Python files/tests only for contracts and verification:

- `src/fpl26_agent/sessions/rw_worker_client.py`
  - `enrich_candidate_path_groups(...)` RPC method and response validation.
- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Mapping/enrichment schema constants and validators.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Branch extraction schema and cache-metric validation if you touch shared route-walk code.
- `tests/unit/test_worker_feature_source.py`
  - Existing source-level Java worker tests. Update intent-preserving assertions to inspect the new service files.
- `tests/unit/test_rapidwright_fanout_limits.py`
- `tests/unit/test_rapidwright_route_branch_evaluation_limits.py`
- `tests/unit/test_rapidwright_route_geometry_limits.py`
- `tests/unit/test_rapidwright_route_pressure_cache.py`
- `tests/unit/test_path_group_branch_extraction.py`
  - Focused validator/contracts around the enrichment and branch-extraction output shapes.
- `tools/benchmark/runner.py`
  - `prepare_worker_classpath(...)`, the existing `javac` compile path for all worker Java sources.
- `tools/feature_extraction/README.md` and `tools/feature_extraction/feature_extraction_benchmark.py`
  - Focused real-tool Java/RW benchmark command, predicate-enrichment artifacts, and route-pressure cache smoke.

Use `rg` to find exact current names before editing:

```text
CandidateGroupEnrichmentEngine
CandidateGroupModels
CandidateGroupJsonWriter
GroupMapping
GroupInput
EnrichmentOptions
computePlacementGeometry
computeClbHeadroom
computeEndpointMix
mapGroup
resolvePin
includeCellPlacement
includeSitePin
includeNetRoute
computeFanout
fanoutAccumulators
computeHotNetEvidence
sinkClusterScore
computeRouteBranches
computeRouteBranchEvidence
RoutedNetGraph
routedBranchWalk
RouteBranchResult
routePressureForCheckpoint
computeRoutePressure
RoutePressureSummary
RoutePressureCacheKey
computeCongestionAndPressureOverlap
OverlapResult
PathGroupBranchExtractionService
rapidwright_mapping_report_v1
rapidwright_enrichment_v1
rapidwright_path_group_branch_extraction_v1
```

Internet usage is allowed when useful. If the implementation depends on Java language behavior, RapidWright APIs, `javac`, command-line behavior, benchmark artifact behavior, JSON serialization details, or file-format details, verify exact behavior from local references, official docs, upstream source/API references, vendor docs, or another authoritative source. Do not rely on memory for external APIs.

## Relevant Context To Preserve

`context.md` identifies `CandidateGroupFeatureService.java` as a large service that historically contained:

- RPC entry logic,
- input parsing,
- group mapping,
- placement geometry,
- fanout,
- route-branch feature extraction,
- route pressure,
- congestion/pressure overlap,
- JSON rendering,
- many internal model classes.

Phase 19 should have separated RPC facade, request parsing, models, and JSON rendering. Phase 20 now completes the algorithm ownership split. The target Java structure from `context.md` is:

```text
CandidateGroupFeatureService.java      # thin RPC/service facade
CandidateGroupInputParser.java         # request parsing and validation
CandidateGroupMapper.java              # predicate/group object mapping
PlacementGeometryService.java          # geometry and placement balance
FanoutFeatureService.java              # fanout and hot-net evidence
RouteBranchFeatureService.java         # route branch geometry/evidence
RoutePressureService.java              # full-design route pressure and cache
CongestionOverlapService.java          # Vivado/RW overlap computation
CandidateGroupJsonWriter.java          # response serialization
CandidateGroupModels.java              # shared model classes
RapidWrightDesignAnalysisCache.java    # per-loaded-design reusable indices
```

Preserve current behavior. This is a move/split cleanup, not a logic rewrite.

The Java worker may maintain an explicit design-analysis cache for reusable internal lookups:

- net to routed graph,
- `(net, source_pin, sink_pin)` to branch walk result,
- logical pin to candidate site pins,
- cell/pin coordinates,
- route pressure windows,
- macro/site classification.

The cache must be keyed by loaded checkpoint identity and relevant config caps. It must not return stale evidence for a changed checkpoint. If you cannot prove those properties cleanly, omit the broader shared cache and keep only the existing route-pressure caching behavior inside `RoutePressureService`.

Current output contracts consumed by Python validators and benchmark artifacts must remain compatible:

- mapping-only report schema: `rapidwright_mapping_report_v1`,
- enrichment report schema: `rapidwright_enrichment_v1`,
- branch extraction schema if touched: `rapidwright_path_group_branch_extraction_v1`,
- source strings and field names,
- `candidate_group_count == len(candidate_groups)`,
- candidate group order and IDs,
- `generated_vivado_path_group_name == candidate_group_id`,
- mapping payload limits and representative-path count fields,
- `input_object_counts`, `resolved`, `route_object_availability`, and `unresolved`,
- `geometry`, `endpoint_mix`, `clb_site_headroom_in_expanded_bbox`, `route_branch_details`, `route_branch_summary`, `fanout`, `route_pressure_summary`, and `congestion_and_pressure_overlap`,
- diagnostic counts, cap status fields, limited/source-limited flags, cache metadata, and omission counts.

Keep this RPC path stable:

```text
Python RwWorkerClient.enrich_candidate_path_groups(...)
  -> RPC method "enrich_candidate_path_groups"
  -> Java RwWorkerServer
  -> CandidateGroupFeatureService.enrichCandidatePathGroups(String paramsJson)
  -> JSON object validated by validate_path_group_predicate_mapping_report(...)
     or validate_path_group_predicate_enrichment_report(...)
```

`PathGroupBranchExtractionService.java` remains branch-extraction focused. It owns seed-branch extraction diagnostics and route-walk support for `extract_path_group_seed_branches`. Do not move candidate-group enrichment orchestration into it. If you extract a genuinely shared route-walk/cache helper that it uses, preserve its JSON fields including `cache_metrics.route_map_cache_hits`, `route_map_cache_misses`, `branch_cache_hits`, `branch_cache_misses`, and `pips_inspected`.

Non-goals from `context.md` that matter here:

- do not change path-group clustering decisions,
- do not broaden path-group membership beyond failing seed paths,
- do not change RapidWright branch extraction semantics,
- do not change generated Tcl semantics,
- do not change Vivado signoff or promotion rules,
- do not change contest-clock Fmax calculation,
- do not change action semantics,
- do not integrate custom RapidWright edit recipes into the planner boundary,
- do not let external planners bypass `ActionRegistry`,
- do not let external planners provide raw Tcl as an execution substitute,
- do not change checkpoint ownership,
- do not use debug output as production state,
- do not add broad logging or raw dumps by default,
- do not restructure benchmark code solely for cleanliness.

## Implementation Scope

Make the smallest clean split that satisfies Phase 20. Likely files to create or edit:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupMapper.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/PlacementGeometryService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/FanoutFeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/RouteBranchFeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/RoutePressureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CongestionOverlapService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/RapidWrightDesignAnalysisCache.java`, only if the cache is justified and tested
- the current Phase 19 engine/orchestrator, likely `CandidateGroupEnrichmentEngine.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupJsonWriter.java`, only for type/package updates required by moved models
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`, only to preserve thin orchestration if needed
- `java/rw_worker/src/main/java/com/fpl26/rw/PathGroupBranchExtractionService.java`, only if you extract a shared helper and preserve branch output
- focused tests listed in this prompt

Changes should remain limited to files required for the Java candidate-group service split. Do not edit DCP loading, runtime loop, action registry, promotion gate, Vivado session code, Python feature extraction semantics, or broad benchmark infrastructure. Editing `tools/feature_extraction/feature_extraction_benchmark.py` is allowed only to keep its worker control flow aligned with production or to add narrow verification details, and must not break other benchmark functionality.

## Service Responsibilities

Implement or refine these boundaries. Class names may vary slightly if Phase 19 established different names, but the responsibilities must be clear.

`CandidateGroupFeatureService.java`:

- public facade only,
- keeps constructor compatible with `new CandidateGroupFeatureService(DcpStore store)`,
- keeps `public String enrichCandidatePathGroups(String paramsJson)`,
- delegates parsing, design identity check, computation, and writing through owned collaborators,
- contains no large feature algorithms.

Current Phase 19 engine/orchestrator:

- coordinates services,
- preserves current group order and summary accumulation,
- remains readable and not a dumping ground for moved algorithms,
- owns no JSON rendering except by calling `CandidateGroupJsonWriter`.

`CandidateGroupMapper.java`:

- maps each parsed candidate group to a `GroupMapping` or equivalent typed model,
- preserves supported group kinds and existing validation from Phase 19 parser/model behavior,
- resolves pins/cells/nets/sites/tiles using the same RapidWright methods as before,
- preserves unresolved reason strings,
- preserves route object availability counting,
- preserves helpers such as logical pin normalization, physical/site-wire pin mapping, cell placement inclusion, site-pin inclusion, net route inclusion, `tileKey(...)`, `pipKey(...)`, endpoint pin/cell name extraction, and ordered unique/sorted collection behavior where applicable.

`PlacementGeometryService.java`:

- owns candidate-group placement geometry and balance,
- preserves `computePlacementGeometry(...)`, cell bounding boxes, cell/route BBox behavior, interior/endpoint balance semantics, clock region span/count behavior, CLB headroom, endpoint mix, hard-block endpoint classification, and diagnostics,
- preserves `rw_clb_headroom_expansion_tiles` behavior and output field `clb_site_headroom_in_expanded_bbox`,
- does not render JSON.

`FanoutFeatureService.java`:

- owns fanout and hot-net evidence,
- preserves `high_fanout_min`, hot-net evaluation limit, emitted hot-net cap, sink-pin scan cap, fanout diagnostic cap, and all limited/source-limited statuses,
- preserves fanout accumulation from input observations and resolved route branches,
- preserves clock-like filtering, `Math.max(0, net.getFanOut())` behavior, hot-net sorting, sink-cluster scoring, farthest-apart sink-point logic, load geometry status, sampled/exact metrics flags, and diagnostics,
- does not render JSON.

`RouteBranchFeatureService.java`:

- owns route-branch feature extraction for candidate-group enrichment,
- preserves branch candidate construction, ranking comparator, representative rank/index tie-breakers, evaluation limits, emit caps, diagnostic caps, net-PIP caps, branch-walk caps, fallback behavior, route geometry status strings, alternate/partial/unavailable counts, and diagnostics,
- preserves pin-resolution modes and reasons,
- may use a shared design-analysis cache for routed net graphs or branch walks only if identity/cap keying and compatibility are covered,
- does not change `PathGroupBranchExtractionService` semantics.

`RoutePressureService.java`:

- owns full-design route pressure and cache behavior,
- preserves route pressure source/definition/scope/mode strings,
- preserves windowing behavior, window size fields, max-region cap, region ordering, top pressure region content, diagnostics, and summary counts,
- preserves cache-hit semantics: a cache hit should report `cache_status == "hit"`, `cache_lookup_status == "hit"`, `cache_reused == true`, and status `cache_reused` or `cache_reused_unavailable` as appropriate,
- preserves cache-miss/computed semantics and computed-count summary behavior,
- keys cached results by loaded checkpoint identity and relevant route-pressure config caps. Existing keys include checkpoint path, byte count, sha prefix, route-pressure window width/height, max regions, and mode; retain equivalent or stronger keying.

`CongestionOverlapService.java`:

- owns Vivado congestion and RapidWright pressure overlap computation,
- preserves Vivado congestion summary semantics and strings:
  - source `report_design_analysis -congestion`,
  - definition that level is a Vivado-reported square side length,
  - not-collected fallback behavior,
- preserves RapidWright route-pressure overlap source string,
- preserves region sorting/capping, path-group pip counts, worst-path pip fractions, overlap diagnostics, `groups_with_*_overlap` summaries, and cache metadata propagation from route pressure,
- does not render JSON.

`RapidWrightDesignAnalysisCache.java`, if added:

- must be package-private or narrowly exposed,
- must be keyed by loaded checkpoint identity and relevant caps/config,
- must not rely only on object identity or net name for cross-request reuse,
- must be reset or missed when checkpoint path, byte count, sha, route-pressure caps, or branch-walk caps change,
- must not return mutable cached objects that later services can corrupt,
- must have focused tests or source checks proving the keying/invalidation behavior,
- should not add broad log output.

## Data Flow

Keep the production data flow equivalent to the pre-split path:

```text
CandidateGroupFeatureService.enrichCandidatePathGroups(paramsJson)
  -> CandidateGroupInputParser.parse(paramsJson)
  -> DcpStore.requireCurrentForIdentity(...)
  -> CandidateGroupMapper.mapGroups(design, parsed groups)
  -> if mapping_only:
       CandidateGroupJsonWriter.writeMappingReport(...)
     else:
       RouteBranchFeatureService.compute(...)
       FanoutFeatureService.compute(...)
       PlacementGeometryService.compute(...)
       RoutePressureService.forCheckpoint(...)
       CongestionOverlapService.compute(...)
       CandidateGroupJsonWriter.writeEnrichmentReport(...)
```

The exact method names do not matter, but the ownership and compatibility do. Preserve deterministic output order:

- input group order remains output group order,
- sorted lists remain sorted by the same comparators,
- linked/ordered maps and sets should stay ordered where the old output depended on insertion order,
- summary totals must be calculated from the same per-group results as before.

## Compatibility Requirements

Before large edits, capture a small baseline when feasible:

- current focused source-test behavior,
- a normalized `rapidwright_mapping_report.json`,
- a normalized `rapidwright_enrichment.json`,
- `route_pressure_cache_smoke.json` if route-pressure cache proof already exists locally.

After the split:

- Java source must compile,
- Python validators must accept the same mapping/enrichment shapes,
- focused benchmark artifacts must prove semantic compatibility,
- route-pressure cache proof must still show miss/computed followed by hit/reuse on unchanged checkpoint/config,
- branch-extraction output must remain compatible if any shared helper touched it.

Do not change calculations, weights, thresholds, caps, sorting, status strings, source strings, schema versions, omitted counts, or diagnostics unless an existing test proves the old value was impossible and the new intended behavior is documented. This phase should not have intentional behavior changes.

## Testing

Run focused checks rather than broad suites.

Compile Java worker sources through the existing benchmark helper:

```powershell
python -c "import sys; from pathlib import Path; sys.path.insert(0, 'tools/benchmark'); from runner import prepare_worker_classpath; prepare_worker_classpath(Path('tools/benchmark/_work'), 'always')"
```

This uses `javac` over all worker Java sources and the configured RapidWright jar. If `javac` or the RapidWright jar is unavailable, document the blocker and do not claim Java compile proof.

Run focused Java worker source tests:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py
```

Update tests that only looked in `CandidateGroupFeatureService.java` so they inspect the appropriate new service file or concatenated Java worker source. Preserve the test intent. Good Phase 20 source checks include:

- facade remains thin,
- `CandidateGroupMapper` owns candidate group mapping/resolution,
- `PlacementGeometryService` owns placement geometry/CLB headroom/endpoint mix,
- `FanoutFeatureService` owns fanout and hot-net evidence,
- `RouteBranchFeatureService` owns candidate-group route branch extraction,
- `RoutePressureService` owns full-design pressure/cache behavior,
- `CongestionOverlapService` owns Vivado/RapidWright overlap,
- `CandidateGroupJsonWriter` remains the JSON renderer,
- `PathGroupBranchExtractionService` remains branch-extraction focused.

Run focused Python validator and branch-extraction checks:

```powershell
python -m pytest tests/unit/test_rapidwright_fanout_limits.py tests/unit/test_rapidwright_route_branch_evaluation_limits.py tests/unit/test_rapidwright_route_geometry_limits.py tests/unit/test_rapidwright_route_pressure_cache.py tests/unit/test_path_group_branch_extraction.py tests/unit/test_rw_worker_client.py
```

If this exact list is too broad for the actual touched files, run the narrow subset that exercises the moved contracts and explain why. If you add `RapidWrightDesignAnalysisCache`, add or update tests proving identity/cap keying and no stale reuse.

## Lightweight Benchmark

Because actual production logic should not change, the benchmark proof matters. Use a small DCP: `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`.

Run the focused feature-extraction benchmark with predicate enrichment and route-pressure cache smoke. This launches Vivado/RapidWright, so request outside-sandbox execution:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker always --max-paths 80 --nworst 5 --top-k-candidate-groups 3 --timing-path-branch-pair-scan-limit 64 --timing-path-segment-fallback-limit 8 --rw-route-branch-candidate-evaluation-limit 32 --rw-max-emitted-route-branches-per-group 8 --rw-route-branch-diagnostic-emit-limit 8 --rw-max-net-pips-for-branch-geometry 4096 --rw-max-branch-walk-pips 1024 --rw-hot-net-evaluation-limit 8 --rw-max-emitted-hot-nets-per-group 5 --rw-max-hot-net-sink-pins 256 --rw-fanout-diagnostic-emit-limit 8 --rw-route-pressure-window-width-tiles 5 --rw-route-pressure-window-height-tiles 5 --rw-max-route-pressure-regions 8 --rw-max-overlap-regions-per-group 4 --exercise-path-group-predicate-enrichment --exercise-route-pressure-cache
```

If `vexriscv_re-place_2025.1` is missing or unsuitable locally, use `amd_mini-isp_2025.1` with the same small limits. Do not run an excessive benchmark suite for this prompt.

Inspect the benchmark output directory and logs, not just the exit code. Required artifacts/invariants:

- `rapidwright_mapping_report.json` exists, has `schema_version == "rapidwright_mapping_report_v1"`, `candidate_group_count == len(candidate_groups)`, and validates through Python.
- `rapidwright_enrichment.json` exists, has `schema_version == "rapidwright_enrichment_v1"`, `candidate_group_count == len(candidate_groups)`, and validates through Python.
- Every report group keeps `candidate_group_id == generated_vivado_path_group_name`.
- Mapping fields still include `input_object_counts`, `mapping_payload_limits`, `resolved`, `route_object_availability`, and `unresolved`.
- Enrichment fields still include `geometry`, `endpoint_mix`, `clb_site_headroom_in_expanded_bbox`, `route_branch_details`, `route_branch_summary`, `fanout`, `rapidwright_routing_pressure_summary`, `route_pressure_diagnostics`, and `congestion_and_pressure_overlap`.
- `route_pressure_cache_smoke.json` exists, has `schema_version == "route_pressure_cache_smoke_v1"`, `status == "ok"`, `request_count == 2`, at least one cache miss/computed request and at least one cache hit/reused request on the unchanged checkpoint/config.
- `path_group_branch_extraction.json` exists for the path-group branch stage and still has `schema_version == "rapidwright_path_group_branch_extraction_v1"` plus valid `cache_metrics`.
- `final_feature_matrix.json` and `final_feature_extraction.json` are written and include candidate group evidence rather than empty/stub output.
- `logs/timeline.json` or `logs/timeline.md` shows RapidWright requests completed without Java exceptions, schema-validation failures, stale-cache errors, or worker restarts caused by the split.

Success means compile, focused tests, and the benchmark pass, and the inspected artifacts prove that the new service split still serves mapping, enrichment, route-pressure cache reuse, and branch extraction compatibility through the same production worker path.

A regression includes any missing/renamed field, changed schema/source string, changed candidate group order/count, changed cache semantics, failed validator, Java exception, branch-extraction JSON change, missing artifact, empty candidate evidence where the pre-split path produced evidence, stale cache reuse across checkpoint/config changes, or benchmark control-flow change unrelated to this Java split.

If real Vivado/RapidWright tools are unavailable, run every non-real-tool check you can, document the exact blocker, and leave clear instructions for the required outside-sandbox benchmark. Do not present the implementation as fully verified without the real-tool benchmark or an explicitly accepted equivalent.

## Handling Failing Checks

Do not delete failing tests, checks, or benchmark validations merely to make the run pass.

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

Benchmark failures must be investigated. Do not ignore or hand-wave failures that affect candidate-group enrichment, JSON compatibility, route-pressure cache behavior, branch extraction compatibility, Java worker startup, or feature extraction artifacts.

## Completion Criteria

You may finish only after:

- Phase 20 implementation is complete,
- changes are limited to the necessary files,
- all relevant context from `context.md` has been respected,
- any external API or tool behavior used by the implementation has been verified,
- Java worker source compiles through the existing worker compile path,
- focused worker source tests pass,
- relevant mapping/enrichment/cache/branch-extraction tests pass or documented blockers are real environment blockers,
- the lightweight feature-extraction benchmark has passed outside the sandbox and artifacts/logs were inspected, or the exact environment blocker is documented,
- candidate-group enrichment output compatibility is proven by normalized pre/post comparison or by focused validator/artifact proof,
- `PathGroupBranchExtractionService.java` remains branch-extraction focused and output-compatible,
- any shared Java cache is keyed by loaded design identity and relevant caps and is covered by tests, or no shared cache was added,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred.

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
