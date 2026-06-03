Prompt 19

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Phase 19, "Java Split, Facade First", from `docs/restructure_plan/implementation_plan.md`.

Split the monolithic Java RapidWright candidate-group enrichment service into parser, model, JSON-writer, and thin facade classes while preserving the `enrich_candidate_path_groups` RPC behavior and response JSON compatibility. This is a mechanical production-code restructure, not a feature rewrite.

The facade must remain small: `CandidateGroupFeatureService.java` should own the public RPC method and orchestration only. Large parsing, serialization, model definitions, and existing feature algorithms must not live in the facade after this phase.

This prompt is responsible for the facade-first split only. It must not change path-group creation semantics, RapidWright feature semantics, DCP loading, benchmark DCP discovery, checkpoint ownership, Vivado signoff, promotion rules, action execution, generated Tcl semantics, or Python feature behavior.

## Required Reading

Read these first:

- `AGENTS.md`
  - Runtime authority, RapidWright worker expectations, real-tool benchmark requirements, restricted docs/directories, and sandbox notes.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 19 as the implementation boundary and acceptance criteria. Read Phase 20 only to understand what is intentionally deferred.
- `docs/restructure_plan/context.md`
  - Focus on `Java Candidate Group Feature Code Is Too Monolithic`, `Java Worker Restructure`, the file-boundary rows for `CandidateGroupFeatureService.java` and `PathGroupBranchExtractionService.java`, `Non-Goals`, and `Completion Direction`.

Inspect these implementation files only as needed:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
  - Current public RPC method, request parsing, constants, feature computation, internal models, and JSON rendering. This is the source of truth for behavior to preserve.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
  - RPC dispatch. The method name `enrich_candidate_path_groups` and call to `enrichCandidatePathGroups(request.paramsJson)` must remain compatible.
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
  - Existing JSON field extraction and string escaping helpers. Reuse these helpers; do not introduce a new JSON library just for this split.
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
  - Loaded-checkpoint identity access used by the service. Read only to preserve current `requireCurrentForIdentity` behavior.
- `java/rw_worker/src/main/java/com/fpl26/rw/PathGroupBranchExtractionService.java`
  - Separate branch extraction service. Use only as a boundary reference. Do not merge it into candidate-group enrichment or change its output.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Python client method `enrich_candidate_path_groups(...)`, request payload assembly, response validation, `mapping_only`, and `feature_timeout_sec`.
- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Mapping/enrichment schema constants and validators: `rapidwright_mapping_report_v1`, `rapidwright_enrichment_v1`, `validate_path_group_predicate_mapping_report(...)`, and `validate_path_group_predicate_enrichment_report(...)`.
- `tests/unit/test_worker_feature_source.py`
  - Existing worker source tests. Some assertions currently look for moved strings in `CandidateGroupFeatureService.java`; preserve the intent by updating them to inspect the new split files or concatenated Java worker sources, not by deleting coverage.
- `tools/benchmark/runner.py`
  - `prepare_worker_classpath(...)` and how benchmark runs compile all Java worker source with `javac` and the configured RapidWright jar.
- `tools/feature_extraction/README.md`
  - Focused feature-extraction benchmark command and artifacts.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Use only for the focused Java/RW compatibility benchmark or a narrow benchmark-control edit. Do not add new production controller requirements here.

Use `rg` to find exact local names before editing:

```text
enrichCandidatePathGroups
CandidateGroupFeatureService
parseGroupInput
appendGroup
appendSummary
appendGeometry
appendFanout
appendDiagnostics
MAPPING_SCHEMA_VERSION
ENRICHMENT_SCHEMA_VERSION
GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
GROUP_KIND_EXACT_SEED_BOUNDARY
RoutePressureSummary
RouteBranchObservation
VivadoCongestionSummary
GroupInput
GroupMapping
JsonSupport.requiredArrayField
JsonSupport.optionalObjectField
validate_path_group_predicate_mapping_report
validate_path_group_predicate_enrichment_report
```

Internet usage is allowed when useful. If you rely on Java language behavior, RapidWright APIs, JSON escaping/number formatting, `javac`, benchmark CLI behavior, or external tool behavior, verify exact details from local docs, official Java/RapidWright/Xilinx documentation, upstream source references, or another authoritative source. Do not rely on memory for external APIs.

## Relevant Context To Preserve

`CandidateGroupFeatureService.java` is currently a large service containing:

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

The long-term Java split described in `context.md` is:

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

Phase 19 implements only the facade-first portion:

- `CandidateGroupFeatureService.java` as a thin RPC/service facade,
- `CandidateGroupInputParser.java` for request parsing and validation,
- `CandidateGroupModels.java` for shared model/data classes,
- `CandidateGroupJsonWriter.java` for response serialization,
- optionally one internal orchestration/engine class, such as `CandidateGroupEnrichmentEngine.java`, if needed to keep the facade thin while deferring the full Phase 20 service split.

Phase 20 owns the cohesive split of group mapping, placement geometry, fanout, route-branch features, route pressure, congestion overlap, and any shared design-analysis cache. Do not create `PlacementGeometryService`, `FanoutFeatureService`, `RouteBranchFeatureService`, `RoutePressureService`, `CongestionOverlapService`, `CandidateGroupMapper`, or `RapidWrightDesignAnalysisCache` in this prompt unless the current code already has a tiny equivalent and a mechanical move is necessary for compilation. If you do add an interim engine/orchestrator, keep it explicitly temporary in structure but do not add stale TODO comments in implemented code paths.

Preserve current behavior. This is a move/split cleanup, not a logic rewrite. The current output JSON contracts are consumed by Python validators and benchmark artifacts:

- mapping-only report schema: `rapidwright_mapping_report_v1`,
- enrichment report schema: `rapidwright_enrichment_v1`,
- source strings and all existing field names,
- `candidate_group_count` and `candidate_groups` semantics,
- group ID/order compatibility,
- `generated_vivado_path_group_name == candidate_group_id`,
- mapping payload limits and representative-path count fields,
- unresolved/resolved/availability blocks,
- geometry, endpoint mix, CLB headroom, route branches, fanout, route pressure, and congestion/pressure overlap blocks,
- diagnostic counts and cap/limited status fields,
- current optional-field behavior and error handling where callers/tests depend on it.

Keep the RPC contract stable:

```text
Python RwWorkerClient.enrich_candidate_path_groups(...)
  -> RPC method "enrich_candidate_path_groups"
  -> Java RwWorkerServer
  -> CandidateGroupFeatureService.enrichCandidatePathGroups(String paramsJson)
  -> JSON object validated by validate_path_group_predicate_mapping_report(...)
     or validate_path_group_predicate_enrichment_report(...)
```

`PathGroupBranchExtractionService.java` remains separate. It owns branch-extraction diagnostics and route-walk support for seed branches. Candidate-group enrichment may continue to use its own existing internal route-branch logic until Phase 20, but do not move branch extraction service behavior into the candidate-group split or change branch extraction output.

Non-goals from `context.md` that matter here:

- do not change path-group clustering decisions,
- do not broaden path-group membership beyond failing seed paths,
- do not change RapidWright branch extraction semantics,
- do not change generated Tcl semantics,
- do not change Vivado signoff or promotion rules,
- do not change contest-clock Fmax calculation,
- do not change action semantics,
- do not let external planners bypass `ActionRegistry`,
- do not change checkpoint ownership,
- do not use debug output as production state,
- do not add broad logging or raw dumps by default,
- do not restructure benchmark code solely for cleanliness.

## Implementation Scope

Make the smallest clean Java split that satisfies Phase 19:

1. Keep `CandidateGroupFeatureService.java` public and package `com.fpl26.rw`.
2. Keep its constructor compatible with `new CandidateGroupFeatureService(DcpStore store)`.
3. Keep `public String enrichCandidatePathGroups(String paramsJson)` as the RPC entry point.
4. Move request parsing and validation into `CandidateGroupInputParser.java`.
5. Move shared request/result/model classes into `CandidateGroupModels.java`, or package-private top-level classes if that is more idiomatic for the current Java source.
6. Move all response JSON construction helpers into `CandidateGroupJsonWriter.java`.
7. Move or delegate the existing large feature algorithm body out of the facade. A single interim package-private engine/orchestrator is acceptable for Phase 19; decomposing algorithm services is Phase 20.
8. Preserve constants, defaults, caps, schema versions, source strings, sorting/comparator behavior, numeric formatting, string escaping, and output field ordering as much as practical.
9. Update focused tests so they assert the same contracts across the new split files.

Expected facade shape:

```java
public final class CandidateGroupFeatureService {
    private final DcpStore store;
    private final CandidateGroupInputParser parser;
    private final CandidateGroupEnrichmentEngine engine;
    private final CandidateGroupJsonWriter writer;

    public CandidateGroupFeatureService(DcpStore store) { ... }

    public String enrichCandidatePathGroups(String paramsJson) {
        CandidateGroupRequest request = parser.parse(paramsJson);
        // preserve existing loaded-checkpoint identity behavior
        // delegate existing computation
        // serialize through writer
    }
}
```

The exact class names may differ if you find a stronger local convention, but keep the responsibilities clear and explain any deviation in the final summary.

Keep changes narrowly scoped to Java worker candidate-group enrichment and focused tests. Likely files to edit/create:

- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupInputParser.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupModels.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupJsonWriter.java`
- optionally `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupEnrichmentEngine.java`
- `tests/unit/test_worker_feature_source.py`

Do not edit DCP loading, runtime loop, feature extraction algorithms in Python, action registry, promotion gate, Vivado session code, or broad benchmark infrastructure unless a tiny compatibility adjustment is required to run the prompt-specific benchmark. Editing `tools/feature_extraction/feature_extraction_benchmark.py` is allowed only for focused verification/log information or to keep its worker control flow aligned with production, and must not break other benchmark functionality.

## Compatibility Requirements

Before large edits, establish a small baseline when possible:

- Capture the current relevant source-test expectations.
- If real tools are available, run a tiny `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1` predicate-enrichment benchmark once before the split and keep the `rapidwright_mapping_report.json` and `rapidwright_enrichment.json` artifacts for normalized comparison.
- If a pre-split real-tool baseline is impossible, compensate with stronger post-split source tests plus post-split benchmark artifact inspection. Do not claim byte-for-byte compatibility without a baseline.

The post-split JSON must be compatible with pre-split output:

- Prefer exact string equality for a controlled mapping-only/enrichment request if you can capture the same request against the same checkpoint before and after.
- At minimum, compare parsed JSON semantically for the focused benchmark artifacts and confirm schema validators pass.
- Field order should remain stable unless a local writer/test proves consumers do not depend on order. Avoid unnecessary reordering because many benchmark artifacts are human-diffed.
- Numeric output must remain finite and formatted consistently with the old `numberJson(...)` behavior.
- Error handling for missing required fields, unsupported `group_kind`, duplicate candidate group IDs, and mismatched `generated_vivado_path_group_name` must remain compatible.

Do not delete or weaken validations merely to make the split compile. If a validation needs to move, move it with equivalent coverage.

## Testing

Run focused checks rather than broad suites:

1. Java worker source compile through the existing benchmark compile helper:

```powershell
python -c "import sys; from pathlib import Path; sys.path.insert(0, 'tools/benchmark'); from runner import prepare_worker_classpath; prepare_worker_classpath(Path('tools/benchmark/_work'), 'always')"
```

This uses `javac` over all worker Java sources and the configured RapidWright jar. If `javac` or the RapidWright jar is unavailable, document the blocker and do not claim Java compile proof.

2. Existing focused worker source tests:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py
```

If assertions break only because code moved out of `CandidateGroupFeatureService.java`, rewrite them to inspect the new specific file or the concatenated Java worker source while preserving the contract they were checking.

3. Focused Python validator tests that cover mapping/enrichment report compatibility, as applicable:

```powershell
python -m pytest tests/unit/test_rw_worker_client.py tests/unit/test_rapidwright_fanout_limits.py tests/unit/test_rapidwright_route_branch_evaluation_limits.py tests/unit/test_rapidwright_route_geometry_limits.py tests/unit/test_rapidwright_route_pressure_cache.py
```

If this list is too broad for the actual touched behavior, choose the narrow subset that exercises the moved contracts and explain why.

4. If you add parser/writer unit checks, keep them narrow and prompt-specific. Prefer fixture JSON that exercises both `mapping_only=true` and enrichment-request parsing. Do not build a large fake RapidWright model.

## Lightweight Benchmark

Because actual production logic should not change, a successful benchmark must prove the Java split still works through the production worker path. Use a small DCP: `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`.

Run the focused feature-extraction benchmark with predicate enrichment. This launches Vivado/RapidWright, so request outside-sandbox execution:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker always --max-paths 80 --nworst 5 --top-k-candidate-groups 3 --timing-path-branch-pair-scan-limit 64 --timing-path-segment-fallback-limit 8 --rw-route-branch-candidate-evaluation-limit 32 --rw-max-emitted-route-branches-per-group 8 --rw-route-branch-diagnostic-emit-limit 8 --rw-max-net-pips-for-branch-geometry 4096 --rw-max-branch-walk-pips 1024 --rw-hot-net-evaluation-limit 8 --rw-max-emitted-hot-nets-per-group 5 --rw-max-hot-net-sink-pins 256 --rw-fanout-diagnostic-emit-limit 8 --rw-max-route-pressure-regions 8 --rw-max-overlap-regions-per-group 4 --exercise-path-group-predicate-enrichment
```

If `vexriscv_re-place_2025.1` is missing or unsuitable locally, use `amd_mini-isp_2025.1` with the same small limits. Do not run an excessive benchmark suite for this prompt.

Inspect the benchmark output directory and logs, not just the exit code. Required artifacts/invariants:

- `rapidwright_mapping_report.json` exists, has `schema_version == "rapidwright_mapping_report_v1"`, `candidate_group_count == len(candidate_groups)`, and validates through Python without schema errors.
- `rapidwright_enrichment.json` exists, has `schema_version == "rapidwright_enrichment_v1"`, `candidate_group_count == len(candidate_groups)`, and validates through Python without schema errors.
- Every report group keeps `candidate_group_id == generated_vivado_path_group_name`.
- Mapping-only fields such as `input_object_counts`, `mapping_payload_limits`, `resolved`, `route_object_availability`, and `unresolved` are still present.
- Enrichment fields such as `geometry`, `endpoint_mix`, `clb_site_headroom_in_expanded_bbox`, `route_branch_details`, `route_branch_summary`, `fanout`, `route_pressure_summary`, and `congestion_and_pressure_overlap` are still present when expected by the validator.
- `final_feature_matrix.json` and `final_feature_extraction.json` are written and include candidate group evidence rather than empty/stub output.
- `logs/timeline.json` or `logs/timeline.md` shows the RapidWright request completed without Java exceptions, schema-validation failures, or worker restarts caused by the split.

Success means the compile and focused tests pass, the benchmark completes, and the artifacts prove the new split still serves mapping and enrichment through the same RPC contract. A regression includes any missing/renamed field, changed schema/source string, changed candidate group order/count, failed validator, Java exception, missing artifact, empty candidate group evidence where the pre-split path produced evidence, or benchmark control-flow change unrelated to this Java split.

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

Benchmark failures must be investigated. Do not ignore or hand-wave failures that affect candidate-group enrichment, JSON compatibility, Java worker startup, or feature extraction artifacts.

## Completion Criteria

You may finish only after:

- Phase 19 implementation is complete,
- changes are limited to the necessary files,
- all relevant context from `context.md` has been respected,
- external API/tool behavior used by the implementation has been verified where relevant,
- Java worker source compiles through the existing worker compile path,
- focused worker source tests pass,
- relevant mapping/enrichment validator tests pass or documented blockers are real environment blockers,
- the lightweight feature-extraction benchmark has passed outside the sandbox and artifacts/logs were inspected, or the exact environment blocker is documented,
- RPC request/response JSON compatibility is proven by normalized pre/post comparison or by focused validator/artifact proof,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred to Phase 20.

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
