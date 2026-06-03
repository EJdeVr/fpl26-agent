Prompt 22

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Phase 22, "Production Documentation Refresh", from `docs/restructure_plan/implementation_plan.md`.

Audit and update current production-facing documentation so it describes the final implemented runtime, feature/provider, planner-boundary, diagnostics, artifact, benchmark, and Java/RapidWright worker structure. This is a documentation-only phase. Do not change production code, schemas, tests, generated artifacts, DCP loading, tool behavior, action behavior, path-group behavior, or benchmark logic.

The refreshed docs must describe current behavior, not planned future work and not the historical migration path. If the implemented code does not match the expected final restructure shape, document the current truth and report the mismatch; do not implement missing code in this prompt.

## Required Reading

Read these first:

- `AGENTS.md`
  - Repository operating contract, live-doc list, docs editing policy, benchmark expectations, historical-directory restrictions, and outside-sandbox requirement for real Vivado/Java benchmarks.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 22 as the implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Focus on the final target state and documentation-relevant requirements: target production stack, target module shape, `FeatureProvider`, `MeasurementProvider`, planner boundary, diagnostics policy, artifact policy, benchmark compatibility, Java/RapidWright worker split, non-goals, and completion direction.

Then inspect the current production docs that may need edits:

- `README.md`
  - Repository overview, current CLI and benchmark commands, repository shape, current docs list, and real-tool caveats.
- `docs/architecture.md`
  - System split across runtime, providers, planner boundary, action registry, recipes, Vivado, RapidWright, validation, history, and artifacts.
- `docs/runtime_loop.md`
  - Current control-loop shape, measurement/provider flow, planner/action dispatch, promotion/rejection, rollback, result model, and tool-state behavior.
- `docs/action_registry.md`
  - Registered action contracts, executable action objects, boundary-safe planner expectations, schema validation, and raw Tcl restrictions.
- `docs/planning.md`
  - Planner interfaces, current null/scripted planners, planner boundary, future LLM boundary, and no-live-LLM status.
- `docs/benchmarking.md`
  - General benchmark harness, scenario modes, feature-only controller smoke, manifest/CLI flags, real-tool smoke commands, outputs, and DCP retention.
- `docs/testing.md`
  - Current compile/test/benchmark commands, real-tool expectations, and test rewrite/delete policy.
- `docs/artifacts.md`
  - Checkpoint ownership, candidate/provenance/equivalence evidence, feature artifacts, benchmark artifacts, diagnostics/retention policy, and what not to store.
- `tools/benchmark/README.md`
  - Benchmark module map, quick commands, planner/runtime modes, per-scenario artifacts, and DCP retention.
- `tools/benchmark/benchmark_manifest.example.yaml`
  - Public example manifest. Treat it primarily as a reference for docs; edit only if it is intentionally documentation-like and stale relative to implemented benchmark modes.
- `docs/codex/README.md`
  - Routing note only. Update only if links to current production docs are wrong.

Inspect implementation files only to verify current doc facts. Keep this focused:

- `src/fpl26_agent/features/core/provider.py`
  - Current `FeatureProvider` methods, cache behavior exposed to callers, planning context access, and runtime-scope behavior.
- `src/fpl26_agent/runtime/measurement_provider.py` and `src/fpl26_agent/runtime/measurement.py`
  - Current measurement provider behavior and whether any compatibility wrapper remains.
- `src/fpl26_agent/runtime/loop.py`, `src/fpl26_agent/runtime/context.py`, and `src/fpl26_agent/runtime/results.py`
  - Actual loop flow, context fields, result fields, diagnostics/retention policy threading, and promotion/rejection behavior.
- `src/fpl26_agent/planner_boundary/requests.py`, `responses.py`, `dispatcher.py`, `feature_gateway.py`, `action_gateway.py`, and `physopt_actions.py`
  - Current feature/action request types, response envelope shape, safe physopt target modes, and rejection behavior.
- `src/fpl26_agent/diagnostics/` and `src/fpl26_agent/runtime/diagnostics.py`
  - Current run-level diagnostics and retention policy names, defaults, and production/debug behavior.
- `src/fpl26_agent/features/artifacts/`, `src/fpl26_agent/features/contracts.py`, and any current schema/manifests files
  - Current feature artifact names, schema versions, production/debug artifact split, and validation evidence contracts.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`, `tools/benchmark/manifest.py`, `tools/benchmark/runtime_bridge.py`, `tools/benchmark/artifacts.py`, `tools/benchmark/dcp_retention.py`, and `tools/benchmark/summary.py`
  - Implemented CLI flags, scenario IDs, runtime/planner modes, feature-only scenario, output files, retained evidence, and cleanup behavior.
- `java/rw_worker/src/main/java/com/fpl26/rw/`
  - Current Java/RapidWright service names after the split. Inspect only the source files needed to name the final worker structure accurately.

Do not require the implementing agent to inspect every source file, every old prompt, every historical document, or broad test suites. Use `rg` and targeted reads.

Do not edit:

- `docs/restructure_plan/prompts/`
- `docs/restructure_plan/context.md`
- `docs/restructure_plan/implementation_plan.md`
- `docs/legacy*`
- `docs/api_refs/`
- `docs/sources/`
- archived benchmark outputs or generated run directories
- `tools/phase6`
- `tools/phase7`

Historical/legacy docs may be left stale by design. Touch them only if a current production doc link is broken and the smallest correct fix is a link to current docs.

Internet usage is allowed when useful. If docs mention external command-line behavior, Vivado/RapidWright usage, JSON/YAML syntax, Markdown behavior, or other external APIs/tools, verify exact behavior from local references, official documentation, upstream source, vendor docs, or another authoritative source. Do not rely on memory for external APIs or tools.

## Context To Preserve

This restructure is a boundary cleanup, not an algorithm rewrite. Documentation must not imply that Phase 22 changes behavior. Preserve these truths:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current action registry and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

The runtime/controller owns execution. Feature and planner-boundary modules are services it uses; they are not above the runtime loop in the execution authority hierarchy.

Runtime execution path:

```text
RuntimeLoop
  -> MeasurementProvider / FeatureProvider
  -> PlannerBoundary / ActionGateway
  -> ActionRegistry
  -> Recipes
  -> Vivado / RapidWright sessions
```

External planner request path:

```text
PlannerBoundary
  -> FeatureProvider
  -> ActionGateway
       -> ActionRegistry
       -> RuntimeLoop execution path
```

Feature extraction should be documented as cached, separately callable stage/provider services. Callers ask `FeatureProvider` for information by intent rather than treating a debug-shaped snapshot or final matrix as the internal bus. Current views should be described accurately, including global features, group index, most-critical group, per-group features, pair/summary overlap, runtime scope, and planning context if those APIs exist in code.

Measurement should be documented around `MeasurementProvider` as the runtime-facing facade over current design measurement and feature/provider access. If a compatibility `measure_current_best(...)` wrapper remains, describe it as compatibility/public API only and make clear whether the runtime uses it or the provider directly.

Lifecycle remains the source of truth for design state. Previous attempts are planner overlay data, not part of cached design facts. Rejected/no-design-change attempts should reuse clean-best evidence when implemented; promoted candidates advance lifecycle generation/checkpoint identity and invalidate/recompute design facts naturally.

The planner boundary is narrow and explicit. It is not a live LLM integration. External planners should not call internal modules, recipes, Vivado, RapidWright, checkpoints, raw Tcl, generated path-group Tcl, or arbitrary path-group names directly. They should produce structured Python requests. Actual LLM JSON schemas, LLM client integration, and prompt policy are outside this restructure plan unless they have since been implemented; do not document them as present if they are not in code.

Boundary feature request examples from `context.md`, if still current in code:

```python
GetGlobalFeatures()
ListPathGroups()
GetMostCriticalGroupFeatures()
GetPathGroupFeatures(group_id="PG_AUTO_0")
GetOverlapFeatures(left_group_id="PG_AUTO_0", right_group_id="PG_AUTO_1")
GetOverlapSummary()
GetRuntimeScope(group_ids=["PG_AUTO_0"])
```

Boundary physopt target modes from `context.md`, if still current in code:

```text
global
  -> no target_path_group_ids

most_critical_group
  -> ask FeatureProvider for current-most-critical candidate group ID

groups
  -> validate group IDs against FeatureProvider.get_group_index()

action_id
  -> must be executable, registered, and tagged physopt

final params
  -> validated through ActionRegistry.validate_params(...)
```

External planners never supply raw Tcl. They never supply generated path-group Tcl. They do not invent Vivado path-group names. They only choose a registered physopt action and a legal target scope. Internal/manual action params may still exist outside the boundary; document that distinction if it matters.

Diagnostics docs must preserve the important distinction:

- Always keep correctness evidence.
- Gate observability/debug evidence.
- Gate artifact retention separately.

Correctness evidence should remain available in production:

- checkpoint identity,
- lifecycle generation/design state,
- cache key and cache hit/miss status,
- contest-clock metrics,
- action params after validation,
- prepared action ID and attempt key,
- candidate result,
- recipe certificate/provenance,
- promotion-gate result,
- equivalence result,
- final official checkpoint identity.

Debug/observability evidence should be opt-in, including timelines, raw feature stage dumps, full critical path dumps, full branch/PIP/node records, raw Java reports, raw worker payloads, raw Tcl text, full planner traces, and full Vivado/RapidWright stdout tails. Production should be compact and deterministic.

Production feature summaries should stay compact:

- design identity and cache status,
- contest-clock Fmax, WNS, TNS, and clock period,
- seed count and worst path identity,
- generated group IDs, kinds, counts, widths, and coverage,
- current most-critical group ID,
- emit-through object summary,
- generated Tcl resolution status,
- cross-group summary,
- derived evidence flag summary,
- runtime/action scope summary when requested.

Generated Tcl may be needed internally by runtime scope execution. It should not appear in default planning summaries unless the current diagnostics/runtime-scope API explicitly requests it.

Artifact docs must keep public artifact contracts and required validation evidence accurate. Production artifacts should be compact and stable; debug artifacts may preserve verbose branch, anchor, Tcl, Java, or benchmark details only when explicitly requested. Required recipe provenance, certificates, promotion evidence, equivalence evidence, and compact summaries must not be described as optional debug-only output.

Benchmark docs must make clear:

- `tools/benchmark/run_recipe_portfolio_benchmark.py` is the current controller/runtime proof path.
- The general benchmark `feature_extraction` scenario is the controller-compatible feature-only mode.
- The legacy `tools/feature_extraction/feature_extraction_benchmark.py` harness is developer/stage tooling only and should not be described as production controller proof.
- Controller-level benchmark scenarios should drive the same boundary/runtime path used by production behavior.
- Real Vivado/Java/RapidWright benchmark runs must be requested outside restrictive sandboxes.

Java/RapidWright docs must describe the final implemented worker structure without implying that RapidWright is signoff truth. Preserve that Vivado remains the signoff oracle for timing, legality, repair, hold, pulse-width, and promotion.

## Scope

This prompt is responsible for:

- Auditing current production docs for stale module names, stale artifact names, obsolete feature extraction flow descriptions, outdated measurement/provider descriptions, old planner/action boundary language, old benchmark guidance, stale diagnostics policy language, stale Java/RapidWright worker structure, and docs examples that no longer match CLI/API names.
- Updating only current production docs and public benchmark docs/examples that describe current behavior.
- Making docs consistent with the implemented final structure after Phase 21.
- Keeping docs concise, current, and architecture-focused.
- Updating cross-links between current docs when needed.

This prompt is intentionally out of scope for:

- Any production code change.
- Any schema/test change.
- Any generated artifact change.
- Any DCP loading or benchmark behavior change.
- Broad rewrites of historical prompt files, legacy-development notes, old design records, API reference mirrors, source-material archives, or archived benchmark output.
- Writing new historical narratives or migration logs.
- Implementing LLM JSON schemas, an LLM client, OpenRouter integration, or prompt policy.
- Expanding benchmark functionality solely to make docs nicer.

If you discover an implementation defect while refreshing docs, do not fix it in Phase 22. Document the current behavior accurately and report the defect or mismatch in the final response.

## Documentation Audit

Start with a production-doc file list:

```powershell
rg --files README.md docs tools\benchmark | rg -v "docs[\\/]legacy|docs[\\/]api_refs|docs[\\/]sources|docs[\\/]restructure_plan[\\/]prompts|tools[\\/]benchmark[\\/]outputs|tools[\\/]benchmark[\\/]_work"
```

Then run targeted audits. Review the output and update only production-facing docs that are stale:

```powershell
rg -n "extract_feature_evidence|measure_current_best|llm_matrix|FeatureEvidenceExtractionResult|EvidenceFeatureSnapshot|compatibility wrapper|legacy wrapper|FeatureProvider|MeasurementProvider|PlannerBoundary|planner boundary|ActionGateway|RunDiagnosticsPolicy|diagnostics policy|final_feature_matrix|final_feature_extraction|feature_extraction_benchmark|current-policy|runtime: compat|CandidateGroupFeatureService|PathGroupBranchExtractionService|raw Tcl|vivado_tcl|vivado_path_groups" README.md docs tools\benchmark -g "*.md" -g "*.yaml"
```

Use the results carefully:

- Some words such as `legacy`, `compat`, or `current-policy` may still be valid if they describe a current compatibility label accurately.
- Some artifact names such as `final_feature_matrix.json` and `final_feature_extraction.json` are required public contracts and should not be removed merely because they were introduced before the restructure.
- Do not rewrite `docs/restructure_plan/*`, historical docs, prompts, or archived outputs to satisfy a grep.
- If a stale claim appears in current production docs, replace it with a concise current-truth description backed by code.

Verify CLI/API names from local code rather than memory:

```powershell
python -m fpl26_agent.main --help
python tools\benchmark\run_recipe_portfolio_benchmark.py --help
```

If these commands fail for an environment/import reason, inspect the parser/source directly and report the blocker. Do not invent command examples.

## Implementation Guidance

Refresh docs by topic, not by appending changelogs.

1. Update repository overview and architecture docs.
   - Ensure `README.md` and `docs/architecture.md` describe the current provider/boundary stack.
   - Mention `FeatureProvider`, `MeasurementProvider`, planner boundary/action gateway, diagnostics/retention policy, general benchmark, and split Java/RapidWright worker structure only as implemented.
   - Keep Vivado as signoff truth and RapidWright as analysis/edit helper.

2. Update runtime and measurement docs.
   - `docs/runtime_loop.md` should describe the actual runtime loop after provider migration.
   - Make clear where measurement is obtained, where feature/planning context comes from, how previous attempts are overlaid, and what still remains as compatibility API if anything.
   - Preserve runtime authority over action validation, tool-state readiness, candidate execution, promotion/rejection, rollback, remeasurement, and final result assembly.

3. Update planning/action boundary docs.
   - `docs/planning.md` and `docs/action_registry.md` should describe planner-visible choices, planner-boundary request/response behavior, safe physopt target modes, `ActionRegistry` validation, and raw Tcl restrictions accurately.
   - Do not claim live LLM integration exists unless code implements it. Future LLM docs should remain explicitly future-facing and bounded.

4. Update diagnostics and artifact docs.
   - `docs/artifacts.md` should distinguish required correctness evidence, optional debug/observability evidence, and DCP/artifact retention.
   - Include current feature artifact names and any production/debug writer/manifests behavior that exists.
   - Do not describe required promotion/equivalence/provenance evidence as optional diagnostics.

5. Update benchmark docs.
   - `docs/benchmarking.md` and `tools/benchmark/README.md` should match current CLI flags, scenario names, runtime/planner modes, feature-only controller smoke, output layout, and DCP cleanup defaults.
   - State that the general benchmark is the controller/runtime proof.
   - Treat `tools/feature_extraction/feature_extraction_benchmark.py` as legacy developer/stage tooling unless current code removed or replaced it.
   - Keep examples small and runnable. Prefer `vexriscv_re-place_2025.1` and `amd_mini-isp_2025.1` in real-smoke examples.

6. Update testing docs.
   - `docs/testing.md` should list current compile/test/dry-run/real-smoke commands and make clear that skipped real-tool tests are not proof.
   - Keep rewrite/delete policy aligned with current permanent behavior: runtime loop, action registry, planner boundary, measurement/provider, checkpoint/tool state, promotion/rejection/rollback, equivalence, feature snapshots, configs/resources, Vivado/RapidWright protocols, benchmark artifacts.

7. Keep the edit set narrow.
   - Prefer updating existing docs in place.
   - Do not create a new doc unless the current docs truly have no suitable home for a current production topic.
   - Do not add long migration histories, prompt summaries, or broad file inventories.

## Verification

Because this is docs-only work, verification should prove two things:

- docs match implemented command/API names and current production structure,
- no code, tests, schemas, generated artifacts, or benchmark logic changed.

Run:

```powershell
python -m fpl26_agent.main --help
python tools\benchmark\run_recipe_portfolio_benchmark.py --help
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --records tools\benchmark\outputs\phase22_docs_dry_records.json --summary tools\benchmark\outputs\phase22_docs_dry_summary.md
```

Also run a targeted feature-only dry-run if the benchmark supports it in the final code:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --dry-run --records tools\benchmark\outputs\phase22_feature_dry_records.json --summary tools\benchmark\outputs\phase22_feature_dry_summary.md
```

Inspect the generated dry-run records/summaries. Success means:

- the documented CLI examples parse,
- the benchmark writes aggregate JSON/Markdown outputs,
- scenario records use current runtime/planner/action field names,
- no documented artifact path or scenario name is stale,
- dry-run output is clearly not presented as real FPGA proof.

If you changed real-smoke benchmark examples, benchmark scenario docs, or the example manifest in a way that depends on Vivado/RapidWright behavior, request the following outside the sandbox and inspect the outputs:

Feature-only smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker always --records tools\benchmark\outputs\phase22_feature_records.json --summary tools\benchmark\outputs\phase22_feature_summary.md
```

Physopt smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1 --compile-worker always --records tools\benchmark\outputs\phase22_physopt_records.json --summary tools\benchmark\outputs\phase22_physopt_summary.md
```

If `vexriscv_re-place_2025.1` is unavailable, use `amd_mini-isp_2025.1`. If real tools or DCPs are unavailable, report the environment blocker and do not claim real-tool proof.

Re-run the stale-term audits after edits. It is acceptable for current docs to contain terms that are still current; record why any suspicious remaining term is valid.

Finally verify the diff:

```powershell
git diff --name-only
```

The diff should contain only current production documentation or public benchmark documentation/example files required for this prompt. It must not contain source code, tests, schemas, generated benchmark outputs, generated DCPs, scratch checkpoints, worker build output, `docs/restructure_plan/prompts`, historical docs, API refs, source archives, or archived outputs.

## Handling Failing Checks

Do not delete failing checks, benchmark validations, or documentation assertions merely to make the run pass.

A failing check should generally be preserved and the docs or examples corrected when it still represents intended current behavior.

A check may be rewritten only when:

- it asserts behavior or command names that have intentionally changed,
- the new intended behavior is documented,
- the rewritten check provides equivalent or better coverage,
- and the final summary explains the rewrite.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore or hand-wave failures that affect documented benchmark commands or this prompt's required doc accuracy.

## Completion Criteria

Finish only after:

- production-facing docs describe the implemented final structure accurately,
- edits are documentation-only and limited to necessary files,
- all relevant `context.md` constraints have been respected,
- external command/API/tool behavior mentioned in docs has been verified from local code or authoritative docs,
- stale-term `rg` audits have been reviewed and suspicious current-doc hits are fixed or justified,
- benchmark dry-run verification has passed and outputs/summaries have been inspected,
- real Vivado/RapidWright benchmark examples have been run outside the sandbox when those examples were materially changed and tools are available,
- no generated artifacts, source code, tests, or schemas are included in the final diff,
- no known prompt-related documentation regressions remain unexplained,
- no stale TODOs or "future planned" claims remain in implemented-code documentation paths unless they truly describe deferred work,
- and the final response summarizes what docs changed, how they were verified, what sources/docs were used, and what remains intentionally deferred.

Keep the work small and precise. Do not let a docs refresh become a code refactor, benchmark refactor, historical rewrite, or broad knowledge dump.
