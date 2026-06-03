Prompt 21

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Phase 21, "Remove Compatibility Wrappers", from `docs/restructure_plan/implementation_plan.md`.

Remove old direct snapshot, matrix, and provider compatibility paths only after current runtime code, tests, and benchmarks no longer depend on them. This is the cleanup phase for migration shims introduced by earlier restructure phases. It is not permission to remove public artifacts, validation evidence, action contracts, DCP loading, Vivado/RapidWright behavior, path-group creation behavior, or benchmark proof.

The result should be a cleaner production call graph where runtime/controller behavior flows through the provider and planner-boundary stack established by prior phases:

```text
RuntimeLoop
  -> MeasurementProvider / FeatureProvider
  -> PlannerBoundary / ActionGateway
  -> ActionRegistry
  -> Recipes
  -> Vivado / RapidWright sessions
```

Keep `final_feature_matrix.json`, `final_feature_extraction.json`, required correctness evidence, promotion/equivalence evidence, and compact production summaries available to current workflows.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, runtime invariants, planner/action boundaries, artifact retention, benchmark expectations, test maintenance policy, and the requirement to request real Vivado benchmark runs outside the sandbox.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 21 as the implementation boundary and acceptance criteria. Do not expand into Phase 22 documentation refresh.
- `docs/restructure_plan/context.md`
  - Focus on `Target Production Stack`, `Target Module Shape`, `FeatureProvider API`, `Measurement Provider`, `Planner Request Boundary`, `Artifact Policy`, diagnostics/correctness evidence policy, `Benchmark Compatibility`, `Non-Goals`, and `Completion Direction`.
- `docs/restructure_plan/current_state_inventory.md`, if present from Phase 0
  - Use it as the baseline caller map for old feature extraction and measurement entry points. If the file is expected by prior phases but missing, rebuild the minimal caller inventory with `rg` instead of reading old prompt files.

Inspect only the implementation files needed to prove and perform this cleanup. Likely files include:

- `src/fpl26_agent/features/extraction.py`
  - Legacy `extract_feature_evidence(...)`, `FeatureEvidenceExtractionResult`, `EvidenceFeatureSnapshot`, any direct final-matrix helper, and any remaining wrapper path over the provider/pipeline/artifact writer.
- `src/fpl26_agent/features/llm_matrix.py`
  - Any compatibility projection that should now be replaced by `features/views/*` or `FeatureProvider` calls.
- `src/fpl26_agent/features/__init__.py`
  - Public exports that may still expose removed wrappers.
- `src/fpl26_agent/features/core/provider.py`
  - Current `FeatureProvider` API and the intended replacement for direct feature/snapshot/matrix calls.
- `src/fpl26_agent/features/core/pipeline.py`, `src/fpl26_agent/features/core/cache.py`, `src/fpl26_agent/features/views/*`, and `src/fpl26_agent/features/artifacts/*`
  - Use these as the production paths that should remain after compatibility wrappers are removed.
- `src/fpl26_agent/runtime/measurement.py` and `src/fpl26_agent/runtime/measurement_provider.py`
  - Current measurement wrapper/provider split. Remove or shrink compatibility only when all callers have migrated to `MeasurementProvider` or another current provider API.
- `src/fpl26_agent/runtime/loop.py` and `src/fpl26_agent/runtime/context.py`
  - Read only to verify runtime uses providers and preserves authority over measurement, planning, action validation, candidate execution, promotion/rejection, rollback, and result assembly.
- `src/fpl26_agent/planner_boundary/*`
  - Boundary request/feature/action gateway paths that should replace old direct benchmark/planner access.
- `tools/benchmark/runtime_bridge.py`, `tools/benchmark/manifest.py`, `tools/benchmark/run_recipe_portfolio_benchmark.py`, and `tools/benchmark/artifacts.py`
  - General benchmark feature-only and physopt paths. The general benchmark is the controller/runtime proof.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Legacy developer-stage harness. Update only when removal of old wrappers would otherwise break useful developer tooling. Do not add new production requirements here.
- Focused tests for feature/provider, measurement provider, planner boundary, runtime loop, benchmark runtime bridge, artifacts, feature snapshot schema/determinism, and golden contracts.

Use `rg` to locate exact local names before editing. Start with searches like:

```powershell
rg -n "extract_feature_evidence|FeatureEvidenceExtractionResult|EvidenceFeatureSnapshot|final_feature_matrix_from_snapshot|llm_matrix|measure_current_best|MeasurementProvider|FeatureProvider|run_compatible_control_loop|runtime compat|legacy wrapper|compatibility wrapper" src tools tests -g "*.py"
```

Exclude generated benchmark work directories from your reasoning. Do not inspect or edit broad Java worker code, Vivado session internals, RapidWright transport, recipes, DCP loading, `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, or `tools/phase7` unless a narrow remaining caller makes it necessary.

Internet usage is allowed when useful. If you rely on external API, command-line, serialization, JSON schema, Vivado, RapidWright, or pytest behavior, verify it from local API references, official documentation, upstream source, vendor docs, or another authoritative source. Do not rely on memory for external tool behavior.

## Context To Preserve

This restructure is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current action registry and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

Feature extraction should now be a set of cached, separately callable stage services. Lifecycle remains the source of truth for design state. Previous attempts are planner overlay data, not part of design-feature identity. Artifacts and planning views are projections of typed evidence, not the internal source of truth. Diagnostics are controlled by run-level policy, and debug data is opt-in.

The planner boundary is a narrow Python dispatcher over feature views and registered actions. It is not an LLM integration phase. External planners and controller-style benchmark scenarios must not call recipes, Vivado, RapidWright, checkpoints, raw Tcl, or internal generated path-group Tcl directly. They should use structured feature/action requests and `ActionRegistry` validation.

Production correctness evidence must remain available:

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

Do not use debug output as production state. Do not add broad logs, timers, raw Tcl dumps, raw Java reports, raw worker payloads, full branch/PIP/node dumps, or full planner traces by default. Production output should stay compact and deterministic.

The general benchmark under `tools/benchmark/` is the controller/runtime proof. Its `feature_extraction` scenario is the controller-compatible feature-only mode. The legacy `tools/feature_extraction/feature_extraction_benchmark.py` harness is developer tooling only; do not make it the proof of production controller behavior.

## Scope

This prompt is responsible for:

- Identifying compatibility wrappers and aliases whose only purpose was to bridge earlier migration phases.
- Proving, with `rg`, that each removed wrapper has no remaining production, test, or benchmark callers after any narrow caller migrations.
- Removing or shrinking obsolete direct snapshot/matrix/provider paths.
- Updating narrow callers to current provider, view, artifact-writer, measurement-provider, planner-boundary, or benchmark-boundary APIs when the migration is directly part of removing a wrapper.
- Updating tests that permanently protect provider/boundary behavior instead of wrapper existence.
- Keeping public artifact names, schemas, and required validation evidence available.

This prompt is intentionally out of scope for:

- Changing feature algorithms, path-group clustering, generated Tcl semantics, anchor resolution, RapidWright enrichment, Java RPC output, Vivado signoff, promotion rules, action semantics, checkpoint ownership, DCP loading, or contest-clock Fmax calculation.
- Reworking benchmark code solely for cleanliness.
- Retiring the legacy feature extraction benchmark wholesale unless all useful developer-stage behavior already has replacement coverage and the removal is necessary for this phase.
- Removing `compat`, `legacy`, or old-sounding names outside the snapshot/matrix/provider migration boundary. For example, recipe `legacy_mode` aliases, Vivado helper compatibility names, Java output compatibility fields, and benchmark manifest compatibility must stay unless they are proven to be the exact obsolete wrappers covered by Phase 21.
- Performing the Phase 22 production documentation refresh. Update documentation only when a local README or test fixture would become directly wrong because of a code/API removal.

Changes should stay as small as possible while preserving clean modular structure. Do not bypass established contracts. Keep the work limited to compatibility-wrapper removal around feature/provider/measurement/planner-boundary paths, and absolutely do not touch DCP loading or unrelated runtime/tool internals.

## Implementation Plan

1. Build a removal inventory.
   - Search `src`, `tools/benchmark`, `tools/feature_extraction`, and `tests` for old direct feature extraction, final matrix, measurement, provider, and runtime compatibility names.
   - For each candidate wrapper, record its callers and classify them as current production caller, current test/benchmark caller, legacy developer-only caller, stale documentation/comment, or no caller.
   - Do not remove a wrapper based on its name alone. Removal requires caller proof.

2. Choose the minimum safe removals.
   - A wrapper may be removed only when all production/test/benchmark callers are gone or can be migrated in this prompt without changing behavior.
   - If a current caller remains but belongs to a later or unrelated phase, leave the wrapper and document why it is intentionally deferred.
   - If a wrapper still represents a public artifact contract or validation evidence contract, keep the contract and remove only the obsolete direct implementation path behind it.

3. Migrate narrow callers.
   - Runtime measurement should use `MeasurementProvider` rather than direct feature extraction fallback paths, unless a small compatibility facade is still the documented public API.
   - Feature and planner callers should use `FeatureProvider`, view modules, and planner-boundary requests instead of importing direct snapshot/matrix internals.
   - Benchmark controller scenarios should use the boundary-compatible general benchmark path. The feature-only scenario should still run through the controller-compatible path, not the legacy developer feature harness.
   - Keep existing scripted planner compatibility behavior if it is still required, but do not let it bypass `ActionRegistry` or raw Tcl restrictions.

4. Remove obsolete code and exports.
   - Remove unused wrapper functions, aliases, compatibility branches, public exports, and tests that only assert obsolete wrapper availability.
   - Keep dataclasses or types that are still current public result contracts.
   - Keep artifact writer/manifests and constants for required production artifacts.
   - If a removed name appears only in docs or old prompts, do not perform a broad documentation rewrite in this phase.

5. Preserve artifact and evidence contracts.
   - Ensure production feature extraction and benchmark outputs still include required artifact contracts, especially:
     - `final_feature_matrix.json`,
     - `final_feature_extraction.json`,
     - feature snapshot/global/path-group artifacts required by current schemas,
     - candidate result artifacts,
     - recipe provenance/certificates,
     - promotion-gate evidence,
     - equivalence evidence,
     - final official checkpoint identity.
   - Required validation evidence is correctness evidence and must not be hidden behind debug-only diagnostics policy.

6. Keep tests honest.
   - Rewrite tests that currently assert wrapper existence so they assert current provider/boundary behavior instead.
   - Delete tests only when they protect obsolete wrapper names rather than permanent behavior, and only after equivalent or better provider/boundary coverage exists.
   - Add a small static assertion test if useful to keep the removed wrapper from reappearing as an import path.

## Verification

Run focused static checks while editing, then finish with the full focused unit/golden suite required by Phase 21.

Recommended static proof:

```powershell
rg -n "REMOVED_WRAPPER_NAME_1|REMOVED_WRAPPER_NAME_2|REMOVED_WRAPPER_NAME_3" src tools tests -g "*.py"
```

For every removed wrapper name, the final result should show no production/test/benchmark callers. If a name is kept as a public API, do not include it in the "removed wrapper" proof; instead explain why it remains.

Recommended Python checks:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark tools\feature_extraction
python -m pytest tests\unit tests\golden -q
```

During iteration, it is fine to run narrower tests first, such as provider, measurement, planner-boundary, benchmark-runtime-bridge, runtime-loop, and feature-snapshot schema/determinism tests. The final verification for this prompt must include the full focused unit/golden command above unless an environment issue blocks it.

Also run the general benchmark dry-run:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --records tools\benchmark\outputs\phase21_dry_records.json --summary tools\benchmark\outputs\phase21_dry_summary.md
```

For real Vivado/RapidWright proof, request execution outside the sandbox. Use one small feature-only controller smoke and one small physopt smoke. Prefer `vexriscv_re-place_2025.1`; if unavailable, use `amd_mini-isp_2025.1`.

Feature-only smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker always --records tools\benchmark\outputs\phase21_feature_records.json --summary tools\benchmark\outputs\phase21_feature_summary.md
```

Physopt smoke:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1 --compile-worker always --records tools\benchmark\outputs\phase21_physopt_records.json --summary tools\benchmark\outputs\phase21_physopt_summary.md
```

Inspect, do not merely run:

- `phase21_feature_records.json` and summary show a successful `feature_extraction` scenario through the loop/controller-compatible path, with measure-only/feature-only stop behavior and no fallback to removed direct wrappers.
- Feature-only output still contains compact feature snapshot evidence, final feature matrix/extraction artifact references, contest-clock metrics, and cache/provider evidence where applicable.
- `phase21_physopt_records.json` and summary show normal runtime loop execution, action validation through `ActionRegistry`, candidate/provenance records when an action is attempted, promotion/rejection evidence from the promotion gate, equivalence evidence when applicable, and final official checkpoint identity.
- Benchmark logs/artifacts do not show unexpected raw Tcl dumps, raw Java reports, full worker payload dumps, or new bulky debug output in production mode.

Success means:

- Removed wrappers have no remaining production, test, or benchmark callers according to `rg`.
- Runtime/controller behavior uses current provider and boundary paths.
- Public artifact names and required validation evidence remain available.
- Unit/golden tests pass.
- General benchmark feature-only and one physopt scenario pass when tools and DCPs are available.

Regressions include:

- Missing `final_feature_matrix.json`, `final_feature_extraction.json`, candidate result, recipe provenance, promotion, equivalence, or final checkpoint evidence.
- Any path-group IDs, group kinds, generated Tcl semantics, branch extraction, anchor resolution, RapidWright enrichment, or derived-evidence semantics changing without an explicit intended requirement and equivalent coverage.
- Runtime or benchmark code silently falling back to a removed direct extraction/matrix/provider path.
- Benchmark proof relying only on `tools/feature_extraction/feature_extraction_benchmark.py`.
- New broad logs or raw debug dumps in production output.
- Any DCP loading, checkpoint ownership, signoff, promotion, equivalence, or action semantics change.

Editing the feature extraction benchmark is allowed only for focused compatibility with removed wrappers or extra local verification. Do not break other benchmark functionality, and do not make it the production controller proof.

## Handling Failing Tests Or Benchmarks

Do not delete failing tests, checks, or benchmark validations merely to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts wrapper behavior that has intentionally been removed,
- the new intended provider/boundary behavior is documented in the test or nearby code,
- the rewritten check provides equivalent or better coverage,
- and the final summary explains the rewrite.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore or hand-wave failures that affect this prompt's required behavior. If real tools or DCPs are unavailable, report that as an environment blocker and do not claim real-tool proof from dry runs or skipped tests.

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

