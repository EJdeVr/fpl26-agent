Prompt 16

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Phase 16: diagnostics policy skeleton.

This prompt corresponds to Phase 16 in:

```text
docs/restructure_plan/implementation_plan.md
```

Add run-level diagnostics and artifact-retention policy types, then thread the policy through `RunContext`, measurement/provider construction, and benchmark setup without changing default production or benchmark outputs. Correctness evidence must remain always enabled and must not be suppressible by this policy.

This phase introduces the policy boundary only. It does not gate bulky diagnostics yet.

Do not implement Phase 17 artifact gating, benchmark boundary migration, Java worker splits, production documentation refresh, actual LLM JSON schemas, prompt templates, or an LLM client in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Runtime invariants, checkpoint ownership, promotion authority, planner boundaries, action registry authority, docs policy, benchmark expectations, artifact retention expectations, and real-tool benchmark requirements.
- `docs/restructure_plan/implementation_plan.md`
  - Use Phase 16 as the implementation boundary and acceptance criteria.
- `docs/restructure_plan/context.md`
  - Focus on diagnostics scattered across feature/runtime/tool/benchmark code, run diagnostics policy, diagnostics sub-policies, artifact policy, runtime-loop integration, file-boundary table, Phase 16/17 acceptance criteria, and non-goals.
- `docs/restructure_plan/current_state_inventory.md`
  - Phase 0 baseline and caller inventory. If this file is missing, stop and report that Phase 0 has not been completed.
- Existing Phase 9 through Phase 15 code:
  - `src/fpl26_agent/features/core/provider.py`
  - `src/fpl26_agent/features/core/cache.py`
  - `src/fpl26_agent/runtime/measurement_provider.py`
  - Phase 14 runtime-loop provider integration.
  - Phase 15 rejected/no-design-change cache reuse.
  - If these prior phase modules are missing, stop and report which prior phase appears missing. Do not rebuild earlier phases inside this prompt.

Inspect these implementation files only as needed:

- `src/fpl26_agent/runtime/context.py`
  - `RunContext`, `RunContext.from_config(...)`, `RunContext.to_json_dict()`, runtime paths, and current construction compatibility.
- `src/fpl26_agent/runtime/loop.py`
  - Current planner records, action prepared/execution records, tool-state snapshots, candidate artifact indexing, and result assembly. Read for policy threading only; do not gate these outputs in this phase.
- `src/fpl26_agent/runtime/measurement_provider.py`
  - Provider construction and where a diagnostics policy should be accepted and stored.
- `src/fpl26_agent/runtime/measurement.py`
  - `measure_current_best(...)` compatibility wrapper and measurement-provider construction path.
- `src/fpl26_agent/features/core/provider.py`
  - Feature provider constructor and feature/artifact projection points where the policy should be carried, not yet used for gating.
- `src/fpl26_agent/features/extraction.py`
  - Existing diagnostic-like config fields, `FeatureEvidenceExtractionConfig`, `FeatureEvidenceExtractionResult`, `operation_log`, artifacts, and current extraction compatibility.
- `src/fpl26_agent/config.py` and `configs/default.yaml`
  - Existing feature extraction limits with diagnostic names and config load behavior. Do not change config semantics unless a small optional policy profile field is truly needed.
- `src/fpl26_agent/history/candidate_store.py` and `src/fpl26_agent/history/regression_log.py`
  - Required candidate/provenance/regression evidence. Do not make this evidence suppressible.
- `src/fpl26_agent/validation/promotion_gate.py`, `validation/equivalence.py`, and `validation/recipe_certificates.py`
  - Correctness evidence authorities. Do not gate or suppress their required evidence.
- Benchmark files:
  - `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - `tools/benchmark/manifest.py`
  - `tools/benchmark/runner.py`
  - `tools/benchmark/runtime_bridge.py`
  - `tools/benchmark/dcp_retention.py`
  - `tools/benchmark/artifacts.py`
  - `tools/benchmark/dry_run.py`
  - `tools/benchmark/tool_tracing.py`
- Relevant tests:
  - `tests/unit/test_runtime_context.py`
  - `tests/unit/test_runtime_loop_fake.py`
  - Phase 11-15 provider/runtime tests
  - `tests/unit/test_benchmark_dcp_retention.py`
  - `tests/unit/test_benchmark_dry_run.py`
  - `tests/unit/test_benchmark_artifacts.py`
  - `tests/unit/test_benchmark_tool.py`

Use `rg` to find additional direct references to:

```text
RunContext.from_config
RunContext(
MeasurementProvider
FeatureProvider
measure_current_best
tool_state_snapshots
planner_records
action_prepared
action_execution
DcpRetentionOptions
save_output_dcp
save_scratch_dcps
TimelineLogger
SafetyClassification
operation_log
raw
diagnostic
diagnostics
artifact_retention
```

Keep the context set focused. Do not inspect or edit broad unrelated feature algorithms, Vivado session execution, RapidWright transport, Java worker code, DCP loading, action recipes, planner logic, or benchmark scenario syntax unless a narrow Phase 16 issue requires it.

## Relevant Context From The Restructure Plan

This restructure is a boundary cleanup, not an algorithm rewrite. Preserve:

- current path-group creation semantics,
- current Vivado and RapidWright evidence semantics,
- current physopt recipe behavior,
- current action registry and promotion-gate authority,
- current checkpoint/lifecycle ownership model,
- current contest-clock Fmax calculation,
- current benchmark ability to exercise production behavior.

Production code should compute and return only the information needed by its caller. Do not add logs, timers, Java dumps, raw Tcl dumps, raw worker payload dumps, or debug artifacts merely because they are easy to add. Verbose observability must be gated behind explicit diagnostics policy.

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

Diagnostics are currently scattered across feature, runtime, tool, and benchmark code. Current benchmark and runtime code records feature evidence, runtime traces, tool calls, candidate/provenance artifacts, promotion-gate evidence, DCP retention, and safety classification. These are different concerns.

A feature-only debug policy is too narrow. The system needs a run-level diagnostics/evidence policy with feature diagnostics as one sub-policy.

Design principles that matter here:

- Gate verbose diagnostics and bulky artifacts behind explicit policy.
- Keep production runs quiet and compact by default.
- Keep benchmarks compatible with the public boundary once it exists, without making benchmark refactoring a goal by itself.

Target module shape from the plan:

```text
src/fpl26_agent/runtime/
  measurement_provider.py # cached measurement facade over FeatureProvider
  diagnostics.py          # runtime diagnostics policy/projection helpers

src/fpl26_agent/diagnostics/
  policy.py            # run-level diagnostics/evidence policy
  events.py            # compact event model, if needed
  retention.py         # output/scratch/failure artifact retention policy
```

For this phase, prefer one small policy module unless a tiny `__init__.py` or compatibility import is needed. Do not create extra event or runtime diagnostics modules unless they are needed to keep the policy boundary clean.

The runtime loop should keep authority for:

- registered action validation,
- tool-state readiness checks,
- candidate execution,
- candidate recording,
- promotion/rejection,
- rollback/restore,
- final run result assembly.

It should depend on feature/measurement providers and diagnostics policy rather than directly owning every feature and trace concern. This phase only threads the policy through; it does not move control authority or gate existing outputs.

## Run Diagnostics Policy

Do not make feature debug the master switch. The policy must be run-level because feature evidence, runtime traces, tool calls, benchmark timelines, DCP retention, and promotion evidence are separate concerns.

Suggested shape from `context.md`:

```python
@dataclass(frozen=True)
class RunDiagnosticsPolicy:
    profile: Literal["production", "audit", "debug", "benchmark"] = "production"
    feature: FeatureDiagnosticsPolicy = FeatureDiagnosticsPolicy()
    runtime: RuntimeDiagnosticsPolicy = RuntimeDiagnosticsPolicy()
    tool: ToolDiagnosticsPolicy = ToolDiagnosticsPolicy()
    benchmark: BenchmarkDiagnosticsPolicy = BenchmarkDiagnosticsPolicy()
    retention: ArtifactRetentionPolicy = ArtifactRetentionPolicy()
```

Use `field(default_factory=...)` for nested dataclass defaults.

The important distinction:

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
- final official-output identity,
- benchmark pass/fail summary.

Debug/observability evidence should be gated in Phase 17, not here:

- raw timing path dumps beyond selected compact summaries,
- full branch segments,
- PIP and node lists,
- raw generated Tcl text,
- raw Java reports,
- full route-pressure windows,
- full anchor candidates,
- exhaustive rejection samples,
- full planner traces,
- full Vivado/RapidWright stdout tails.

Retention should be separate:

- output DCPs,
- scratch DCPs,
- rejected candidate DCPs,
- failure-forensics DCPs,
- raw logs.

## Diagnostics Sub-Policies

Use sub-policy dataclasses that are small, typed, serializable, and production-safe by default.

Example feature sub-policy fields from `context.md`:

```python
@dataclass(frozen=True)
class FeatureDiagnosticsPolicy:
    write_stage_artifacts: bool = False
    include_operation_timeline: bool = False
    include_raw_seed_paths: bool = False
    include_branch_segments: bool = False
    include_branch_pips_and_nodes: bool = False
    include_anchor_candidates: bool = False
    include_anchor_rejection_samples: bool = False
    include_emit_resolution_attempts: bool = False
    include_generated_tcl_text: bool = False
    include_route_branch_diagnostics: bool = False
    include_fanout_diagnostics: bool = False
    include_overlap_diagnostics: bool = False
    include_java_raw_reports: bool = False
```

Example runtime/tool/benchmark sub-policy fields from `context.md`:

```python
@dataclass(frozen=True)
class RuntimeDiagnosticsPolicy:
    include_planner_trace: bool = False
    include_action_prepared_record: bool = False
    include_action_execution_record: bool = False
    include_tool_state_snapshots: bool = False

@dataclass(frozen=True)
class ToolDiagnosticsPolicy:
    include_vivado_tcl_scripts: bool = False
    include_vivado_stdout_tail: bool = False
    include_rw_raw_requests: bool = False
    include_rw_raw_responses: bool = False
    include_tool_timeline: bool = False

@dataclass(frozen=True)
class BenchmarkDiagnosticsPolicy:
    include_case_timeline: bool = True
    include_safety_classification: bool = True
    include_full_feature_snapshot_summary: bool = False
    include_per_call_artifacts: bool = False
```

Prefer booleans plus caps instead of unlimited dumps. Add caps where they correspond to these policy booleans and future Phase 17 gating will need them:

```python
max_branch_segments: int = 0
max_anchor_candidates: int = 0
max_rejection_samples: int = 0
max_tcl_chars: int = 0
max_stdout_tail_chars: int = 0
max_raw_payload_bytes: int = 0
```

Keep caps non-negative. A disabled boolean should normally imply no verbose data even if a cap is nonzero, but Phase 17 will enforce that behavior.

Production views should always include compact evidence that callers need:

- global timing and route status,
- compact path-group index,
- per-group timing summary,
- group IDs and generated path-group names,
- selected anchor summary,
- compact route-pressure summary,
- compact fanout summary,
- compact overlap counts,
- derived evidence flag summary,
- runtime/action scope summary when requested.

Gate these behind diagnostics policy in Phase 17:

- full branch segment lists,
- PIP and node arrays,
- full anchor candidate lists,
- all rejected anchor samples,
- all emit-through resolution attempts,
- raw generated Tcl in planning views,
- raw Java enrichment reports,
- route branch diagnostics,
- fanout sink samples,
- full overlap region diagnostics,
- benchmark timelines in production runs,
- large Java dumps and raw worker payloads.

Generated Tcl may still be needed internally by runtime scope execution. It should live in the runtime scope/cache, not in the default planning feature view.

Artifact writing target direction:

```python
FeatureArtifactWriter.write_production_bundle(bundle, views)
FeatureArtifactWriter.write_debug_bundle(bundle, diagnostics_policy)
```

Production artifacts should be compact and stable. Debug artifacts may preserve verbose branch, anchor, Tcl, and Java details only when explicitly requested. The core pipeline should return evidence. It should not decide which bulky debug files to write.

Phase 16 does not need to implement `FeatureArtifactWriter` or move artifact writing. It only establishes the policy objects and carries them through the right construction paths.

## Implementation Scope

Implement only the diagnostics/retention policy skeleton and threading.

Likely files to create:

```text
src/fpl26_agent/diagnostics/__init__.py
src/fpl26_agent/diagnostics/policy.py
```

Possible production files to edit:

```text
src/fpl26_agent/runtime/context.py
src/fpl26_agent/runtime/measurement_provider.py
src/fpl26_agent/runtime/measurement.py
src/fpl26_agent/features/core/provider.py
src/fpl26_agent/features/extraction.py
```

Possible benchmark files to edit:

```text
tools/benchmark/manifest.py
tools/benchmark/runner.py
tools/benchmark/runtime_bridge.py
tools/benchmark/dcp_retention.py
tools/benchmark/dry_run.py
tools/benchmark/run_recipe_portfolio_benchmark.py
```

Likely tests to add or update:

```text
tests/unit/test_diagnostics_policy.py
tests/unit/test_runtime_context.py
tests/unit/test_measurement_provider.py
tests/unit/test_feature_provider.py
tests/unit/test_benchmark_dcp_retention.py
tests/unit/test_benchmark_dry_run.py
tests/unit/test_benchmark_tool.py
tests/unit/test_runtime_loop_fake.py
```

Only edit other files when required for imports, constructor compatibility, focused tests, or a narrow docs update. If you touch any additional production file, explain why it was necessary.

Do not edit DCP loading, checkpoint lifecycle semantics, Vivado session execution, RapidWright transport, Java worker code, action registry semantics, physopt recipe behavior, promotion gate behavior, or path-group creation internals.

## Required Behavior

### Policy Module

Add a single policy module that exposes the canonical policy types from one import location.

Expected public import path:

```python
from fpl26_agent.diagnostics.policy import (
    ArtifactRetentionPolicy,
    BenchmarkDiagnosticsPolicy,
    FeatureDiagnosticsPolicy,
    RunDiagnosticsPolicy,
    RuntimeDiagnosticsPolicy,
    ToolDiagnosticsPolicy,
)
```

It is also fine to re-export these from `fpl26_agent.diagnostics`.

Policy type requirements:

- Frozen dataclasses.
- Typed fields.
- Production-safe defaults.
- `profile` limited to `"production"`, `"audit"`, `"debug"`, and `"benchmark"`.
- Nested dataclass defaults use `field(default_factory=...)`.
- `to_dict()` methods for stable JSON-compatible summaries.
- Optional `from_profile(...)`, `production()`, `audit()`, `debug()`, and `benchmark()` constructors if they make threading cleaner.
- Clear validation for non-bool booleans and negative caps.
- No file I/O.
- No global mutable singleton.
- No logs, traces, timelines, or artifact writes.
- No dependency on Vivado, RapidWright, benchmark code, or runtime sessions.

The policy must not have a switch such as `include_correctness_evidence=False`. Correctness evidence cannot be disabled.

Recommended retention policy:

```python
@dataclass(frozen=True)
class ArtifactRetentionPolicy:
    save_output_dcp: bool = False
    save_scratch_dcps: bool = False
    save_rejected_candidate_dcps: bool = False
    save_failure_forensics_dcps: bool = False
    include_raw_logs: bool = False
```

This retention policy is the production-level policy object. Keep the current benchmark `DcpRetentionOptions` interface compatible, either by mapping it to/from `ArtifactRetentionPolicy` or by leaving it as a benchmark wrapper that carries equivalent values. Do not break existing benchmark CLI flags or manifests.

### Thread Through `RunContext`

Add a diagnostics policy field to `RunContext`.

Expected behavior:

- `RunContext.from_config(...)` accepts an optional `diagnostics_policy` or `diagnostics` argument.
- If omitted, it uses `RunDiagnosticsPolicy.production()`, or an equivalent production default.
- Existing callers continue to work with no argument changes.
- `RunContext` stores the policy so runtime loop, measurement/provider construction, and future diagnostics gating can access it.
- `RunContext.to_json_dict()` may include a compact diagnostics policy summary only if that does not change default benchmark artifacts unexpectedly. If any existing tests assert exact context serialization, update them only to reflect the documented new field.

Do not change `RunPaths`, checkpoint manager construction, budget semantics, contest clock, action registry, planner, Vivado session, or RapidWright worker behavior.

### Thread Through Measurement And Feature Providers

Update measurement/provider constructors so the policy can be carried without behavior changes.

Expected behavior:

- `MeasurementProvider` accepts a `RunDiagnosticsPolicy` or relevant sub-policy and stores it.
- `FeatureProvider` accepts the same run policy or a feature sub-policy and stores it.
- `measure_current_best(...)` compatibility wrapper can accept an optional diagnostics policy if needed, but existing callers must continue to work unchanged.
- Provider default behavior with no policy argument is identical to production defaults.
- No feature output, artifact names, final matrix fields, cache keys, or measurement result fields change just because the policy exists.
- Do not put diagnostics policy into expensive design-feature cache keys unless a specific future gated output changes the computed value. In Phase 16 it should not change computed design facts.

If Phase 15 introduced provider cache hit/miss correctness evidence, keep it available regardless of diagnostics policy.

### Thread Through Benchmark Setup

Benchmark setup should be able to carry the policy without changing default output.

Expected behavior:

- The general benchmark can construct or carry a `RunDiagnosticsPolicy`.
- Current CLI flags `--save-output-dcp` and `--save-scratch-dcps` keep working.
- Current manifest fields `save_output_dcp` and `save_scratch_dcps` keep working.
- Dry-run and real-run default outputs are unchanged.
- If you add a CLI or manifest field for `diagnostics_profile`, default it so current output remains unchanged. Prefer `benchmark` for benchmark harness internals and `production` for runtime defaults, but do not use profile naming to change outputs in this phase.
- `DcpRetentionOptions` either remains unchanged or gains explicit conversion helpers to `ArtifactRetentionPolicy`; existing tests and code should not break.
- Benchmark safety classification, required timeline/summary files, candidate records, metrics files, planner traces, tool call summaries, DCP cleanup summaries, and required provenance remain present as they are today.

Do not gate benchmark timelines, tool tracing, planner traces, or per-call artifacts yet. Phase 17 owns gating optional feature, runtime, tool, Java, and benchmark dumps behind `RunDiagnosticsPolicy`.

### Correctness Evidence Cannot Be Disabled

Make this invariant explicit in policy and tests.

The following must remain available regardless of policy profile or boolean values:

- checkpoint identity,
- lifecycle generation/design state,
- cache key and cache hit/miss status where providers expose it as correctness evidence,
- contest-clock metrics,
- action params after validation,
- prepared action ID and attempt key,
- candidate result,
- recipe certificate/provenance,
- promotion-gate result,
- equivalence result,
- final official-output identity,
- benchmark pass/fail summary.

Do not add fields that imply these can be disabled. If a policy profile has `runtime.include_planner_trace=False`, that should mean future optional verbose planner traces, not the required compact records currently needed by tests/artifacts. Actual gating is Phase 17.

## Compatibility Requirements

- Existing `RunContext.from_config(...)` callers keep working.
- Existing `run_optimizer_loop(...)` callers keep working.
- Existing `measure_current_best(...)` callers keep working.
- Existing `MeasurementProvider` and `FeatureProvider` callers keep working.
- Existing benchmark CLI flags and manifest fields keep working.
- Existing benchmark dry-run output shape remains compatible.
- Existing runtime result fields remain compatible:
  - baseline/current/final metrics,
  - final feature snapshot,
  - candidate records,
  - iterations,
  - action attempts,
  - promotion summary,
  - action catalog,
  - planner/action trace records,
  - tool-state snapshots,
  - artifact paths.
- Existing feature snapshot and final matrix schemas remain compatible.
- No raw Tcl, raw Java reports, raw worker payloads, cache timelines, or bulky debug artifacts are newly emitted by default.

## Testing Requirements

Prefer narrow prompt-specific tests over broad suites.

Add focused diagnostics policy tests proving:

- all policy dataclasses are importable from `fpl26_agent.diagnostics.policy`,
- `RunDiagnosticsPolicy()` or `RunDiagnosticsPolicy.production()` has production-safe defaults,
- profile validation rejects unknown profiles,
- boolean validation rejects non-bool values,
- cap validation rejects negative values,
- `to_dict()` is deterministic and JSON-compatible,
- nested defaults are independent between instances,
- correctness evidence cannot be disabled by any public policy field,
- `ArtifactRetentionPolicy` defaults do not retain DCPs/raw logs,
- debug/audit/benchmark constructors, if added, only enable documented sub-policy values.

Add threading tests proving:

- `RunContext.from_config(...)` defaults to production diagnostics policy,
- `RunContext.from_config(..., diagnostics_policy=...)` preserves the supplied policy,
- `RunContext.to_json_dict()` remains stable or includes only the compact documented policy summary,
- `MeasurementProvider` and `FeatureProvider` can receive and expose/store the policy without changing measurement/provider outputs,
- `measure_current_best(...)` remains backward compatible when no policy is supplied,
- policy presence does not change feature cache keys or force recomputation,
- runtime loop fake behavior is unchanged under the default policy,
- a non-default policy can be carried through context/provider construction without changing action validation, promotion/rejection, or result shape.

Add benchmark tests proving:

- existing `DcpRetentionOptions` behavior is unchanged,
- conversion between `DcpRetentionOptions` and `ArtifactRetentionPolicy`, if added, preserves `save_output_dcp` and `save_scratch_dcps`,
- benchmark run settings can carry a diagnostics policy or profile without changing defaults,
- dry-run default artifact filenames and required records remain unchanged,
- correctness evidence remains present in benchmark summary/contract files.

Suggested focused commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark tests
```

```powershell
python -m pytest `
  tests\unit\test_diagnostics_policy.py `
  tests\unit\test_runtime_context.py `
  -q
```

```powershell
python -m pytest `
  tests\unit\test_measurement_provider.py `
  tests\unit\test_feature_provider.py `
  tests\unit\test_runtime_loop_fake.py `
  -q
```

```powershell
python -m pytest `
  tests\unit\test_benchmark_dcp_retention.py `
  tests\unit\test_benchmark_dry_run.py `
  tests\unit\test_benchmark_artifacts.py `
  tests\unit\test_benchmark_tool.py `
  -q
```

If the repository uses different focused test filenames after earlier phases, run the actual focused files and explain the substitution.

## Benchmark Verification

This phase should not change default production or benchmark output, so benchmark verification must focus on output stability and policy carrying.

Run a dry-run scripted physopt smoke inside the sandbox:

```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --dry-run `
  --runtime loop `
  --planner scripted `
  --scenarios physopt.runtime `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 1 `
  --output-dir "tools\benchmark\outputs\restructure_phase16_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase16_dry_run_$stamp"
```

Run a dry-run feature-only smoke:

```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --dry-run `
  --runtime loop `
  --planner null `
  --scenarios feature_extraction `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 0 `
  --output-dir "tools\benchmark\outputs\restructure_phase16_feature_dry_run_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase16_feature_dry_run_$stamp"
```

When Vivado, Java/RapidWright, and the small DCPs are available, request outside-sandbox execution for one real physopt smoke through the normal loop:

```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
python tools\benchmark\run_recipe_portfolio_benchmark.py `
  --manifest tools\benchmark\benchmark_manifest.example.yaml `
  --runtime loop `
  --planner scripted `
  --scenarios physopt.runtime `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --max-iterations 1 `
  --output-dir "tools\benchmark\outputs\restructure_phase16_physopt_$stamp" `
  --work-dir "tools\benchmark\_work\restructure_phase16_physopt_$stamp"
```

`amd_mini-isp_2025.1` is also an acceptable small representative DCP if `vexriscv_re-place_2025.1` is unavailable.

Inspect benchmark outputs, not just exit codes. Verify:

- the run executed through `runtime=loop`,
- default artifact filenames and required files are unchanged,
- benchmark summary still includes safety classification and DCP retention/cleanup,
- current `--save-output-dcp` and `--save-scratch-dcps` behavior is unchanged,
- candidate/provenance/equivalence evidence remains present when produced,
- planner/action/tool-state records remain present as they were before Phase 16,
- no new raw Tcl dump, raw Java report, raw worker payload, cache timeline, or bulky diagnostics directory appears by default,
- if a diagnostics profile/policy is exposed in benchmark output, it is compact and does not replace required correctness evidence.

A regression includes changed default artifact output, missing correctness evidence, changed DCP retention behavior, changed runtime result shape, policy fields disabling required evidence, benchmark CLI/manifest compatibility failure, feature extraction scenario failure, official-output hash changes without promotion, or new bulky default artifacts.

If real tools or DCPs are unavailable, clearly report the environment blocker and the exact command that should be rerun. Do not claim real-tool proof from dry runs.

## Handling Failing Tests Or Benchmarks

Do not delete failing tests, checks, or benchmark validations just to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed in Phase 16,
- the new intended behavior is documented in this prompt and in code/docs where appropriate,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect diagnostics policy threading, default output compatibility, DCP retention, runtime control flow, promotion/rejection, planner compatibility, benchmark artifacts, or correctness evidence.

## Documentation

Update production docs only where the new policy API is now real and user-visible.

Likely candidates:

- `docs/architecture.md`
  - Mention run-level diagnostics policy as the owner for future diagnostics/retention decisions.
- `docs/runtime_loop.md`
  - Mention that `RunContext` carries diagnostics policy but Phase 16 does not change runtime output.
- `docs/benchmarking.md`
  - Mention any new diagnostics profile CLI/manifest field only if you add one.
- `docs/artifacts.md`
  - Mention `ArtifactRetentionPolicy` only if it becomes part of current public behavior.

Keep docs concise. Do not do the final all-docs stale-content pass here; a later documentation phase owns that.

Do not edit `docs/legacy*`, `docs/api_refs/`, `docs/sources/`, `tools/phase6`, or `tools/phase7`.

## Out Of Scope

Do not implement later phases:

- no Phase 17 gating of bulky diagnostics,
- no Phase 18 benchmark boundary migration,
- no Java worker split,
- no compatibility-wrapper removal,
- no final production docs stale-content sweep,
- no LLM JSON schemas,
- no LLM client integration.

Also do not change:

- path-group clustering decisions,
- path-group membership semantics,
- RapidWright branch extraction semantics,
- generated Tcl semantics,
- Vivado signoff or promotion rules,
- contest-clock Fmax calculation,
- action registry or action schemas,
- physopt recipe behavior,
- checkpoint ownership,
- DCP loading,
- Java/RW RPC payload contracts.

## Completion Criteria

You may finish only after:

- diagnostics policy types are available from one module,
- policy defaults are production-safe,
- policy profiles are validated,
- `RunContext`, measurement/provider construction, and benchmark setup can carry the policy,
- default artifact output is unchanged,
- correctness evidence cannot be disabled by policy fields,
- DCP retention defaults and current CLI/manifest behavior are unchanged,
- runtime loop control authority remains unchanged,
- scripted and null planner behavior remains compatible,
- action validation still goes through `ActionRegistry`,
- changes are limited to necessary files and any extra file changes are justified,
- all relevant context from `context.md` has been respected,
- existing runtime result and artifact shapes remain compatible,
- no raw Tcl, raw Java reports, raw worker payloads, cache timelines, or bulky debug artifacts are emitted by default,
- any external API or tool behavior used by the implementation has been verified from local or authoritative documentation,
- focused unit tests pass,
- lightweight benchmark checks pass or real-tool blockers are reported honestly,
- outputs, logs, or artifacts have been inspected for correctness,
- no prompt-related regression remains unexplained,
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