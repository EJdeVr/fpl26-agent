Prompt 17

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Phase 17, "Gate Bulky Diagnostics", from `docs/restructure_plan/implementation_plan.md`.

Move optional feature, runtime, tool, Java, and benchmark dumps behind `RunDiagnosticsPolicy`. Production mode must keep compact summaries and required provenance, but avoid raw stage dumps, raw Tcl dumps, raw Java reports, full branch/PIP/node lists, and uncapped traces. Debug and benchmark profiles must be able to opt into the noisy diagnostics they need.

This prompt is about diagnostic/artifact emission only. It must not change production optimization behavior, DCP loading, checkpoint ownership, action execution, promotion rules, path-group creation, generated Tcl semantics, contest-clock calculation, or RapidWright/Vivado tool semantics.

## Required Reading

Read these first:

- `AGENTS.md` for project invariants, benchmark expectations, and restricted directories.
- `docs/restructure_plan/implementation_plan.md`, Phase 17 only. Use Phase 16 as immediate context and Phase 18 only as a boundary for what not to implement.
- `docs/restructure_plan/context.md`, specifically:
  - `Run Diagnostics Policy`
  - `Diagnostics Sub-Policies`
  - `Production Feature Summaries`
  - `Artifact Policy`
  - `Non-Goals`
  - file-boundary rows for benchmark tools, history/provenance, validation/equivalence/certificates, feature artifacts, runtime diagnostics, and Java worker output.

Inspect only directly relevant implementation files. Likely starting points:

- `src/fpl26_agent/diagnostics/policy.py`, `src/fpl26_agent/diagnostics/retention.py`, or equivalent modules from Phase 16: policy types, profile constructors, caps, and serialization.
- `src/fpl26_agent/runtime/context.py`: how `RunDiagnosticsPolicy` is carried in `RunContext`.
- `src/fpl26_agent/runtime/loop.py`: current full `planner_records`, `_action_prepared_record`, `_action_execution_record`, `tool_state_snapshots`, and `_artifact_index(...)` behavior.
- `src/fpl26_agent/runtime/diagnostics.py` if present: projection helpers for compact versus verbose runtime records.
- `src/fpl26_agent/runtime/measurement.py` or provider modules from earlier phases: how feature snapshots and compact measurement evidence enter runtime results.
- `src/fpl26_agent/features/extraction.py` and any split feature artifact/view modules from earlier phases: raw stage artifacts, operation logs, branch/PIP/node diagnostics, anchor diagnostics, generated Tcl text, raw Java reports, fanout/overlap diagnostics, and compact summaries.
- `tools/benchmark/runtime_bridge.py`: `TimelineLogger`, feature snapshot summary event, planner traces, artifact collection, DCP retention wiring, and scenario record fields.
- `tools/benchmark/artifacts.py`: scenario summary, timeline JSONL, planner trace JSONL, tool call JSON, and artifact writing contracts.
- `tools/benchmark/tool_tracing.py`: critical-path artifacts, detour move raw result artifacts, Vivado/RapidWright timeline details, raw result payloads, stdout/Tcl/raw line fields, and failure-forensics DCP preservation.
- `tools/benchmark/dcp_retention.py`, `tools/benchmark/manifest.py`, `tools/benchmark/run_recipe_portfolio_benchmark.py`, and `tools/benchmark/dry_run.py`: profile/retention CLI and manifest plumbing.
- Focused tests under `tests/` that already mention diagnostics, runtime artifacts, benchmark artifacts, DCP retention, feature snapshots, or runtime loop behavior.

Do not inspect or edit broad historical directories just to understand this prompt. Do not edit `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, or `tools/phase7`.

Internet usage is allowed when useful. If you depend on external tool behavior, file format behavior, Vivado/RapidWright API behavior, or command-line semantics, verify it from local API references, official/vendor documentation, upstream source, or other authoritative sources instead of relying on memory.

## Relevant Context To Preserve

The desired final architecture keeps feature extraction as cached stage services; lifecycle remains the source of truth for design state; artifacts and planning views are projections of typed evidence; diagnostics are controlled by a run-level policy; debug data is opt-in; production runs are compact, deterministic, and not cluttered with diagnostic dumps.

`RunDiagnosticsPolicy` is run-level. Do not make feature debug flags the master switch, because feature evidence, runtime traces, tool calls, benchmark timelines, DCP retention, and promotion evidence are separate concerns. The suggested shape from `context.md` is:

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

Keep this distinction:

- Always keep correctness evidence.
- Gate observability/debug evidence.
- Gate artifact retention separately.

Correctness evidence must remain available in production:

- checkpoint identity
- lifecycle generation/design state
- cache key and cache hit/miss status
- contest-clock metrics
- action params after validation
- prepared action ID and attempt key
- candidate result
- recipe certificate/provenance
- promotion-gate result
- equivalence result
- final official checkpoint identity

Debug/observability evidence must be opt-in:

- timelines
- raw feature stage dumps
- full critical path dumps
- full branch/PIP/node records
- raw Java reports
- raw worker payloads
- raw Tcl text
- full planner traces
- full Vivado/RapidWright stdout tails

Retention is separate from diagnostics:

- output DCPs
- scratch DCPs
- rejected candidate DCPs
- failure-forensics DCPs
- raw logs

The sub-policy fields from `context.md` should be respected. If Phase 16 already implemented them, use those types. If a field is missing and needed for this prompt, add it narrowly.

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

Prefer booleans plus caps instead of unlimited dumps:

```python
max_branch_segments: int = 0
max_anchor_candidates: int = 0
max_rejection_samples: int = 0
max_stdout_tail_lines: int = 50
max_raw_payload_bytes: int = 0
```

Production feature summaries stay compact and must include the relevant existing production evidence:

- design identity and cache status
- contest-clock Fmax, WNS, TNS, and clock period
- seed count and worst path identity
- generated group IDs, kinds, counts, widths, and coverage
- current most-critical group ID
- emit-through object summary
- generated Tcl resolution status
- cross-group summary
- derived evidence flag summary
- runtime/action scope summary when requested

Gate these behind diagnostics policy:

- full branch segment lists
- PIP and node arrays
- full anchor candidate lists
- all rejected anchor samples
- all emit-through resolution attempts
- raw generated Tcl in planning views
- raw Java enrichment reports
- route branch diagnostics
- fanout sink samples
- full overlap region diagnostics
- benchmark timelines in production runs
- large Java dumps and raw worker payloads

Generated Tcl may still be needed internally by runtime scope execution. It should live in the runtime scope/cache, not in the default planning feature view.

Artifact writing should separate production and debug bundles:

```python
FeatureArtifactWriter.write_production_bundle(bundle, views)
FeatureArtifactWriter.write_debug_bundle(bundle, diagnostics_policy)
```

Production artifacts should be compact and stable. Debug artifacts may preserve verbose branch, anchor, Tcl, and Java details only when explicitly requested. The core pipeline should return evidence; it should not decide which bulky debug files to write.

Candidate/provenance artifacts and retention are correctness evidence. Required provenance is always retained. `promotion_gate`, `equivalence`, and `recipe_certificates` are correctness authorities; do not gate or suppress required promotion, equivalence, or certificate evidence.

## Implementation Scope

This phase is responsible for policy-driven diagnostic emission, not broader cleanup.

Likely edits:

- Diagnostics policy/profile constructors, only if needed to expose production/debug/benchmark flags and caps from Phase 16.
- Runtime projection helpers and `runtime/loop.py` artifact indexing so production stores compact correctness evidence while debug/benchmark can include full planner/action/tool-state traces.
- Feature artifact/view writers or compatibility projections so raw feature diagnostics are omitted from production bundles and included only by explicit policy.
- Benchmark CLI/manifest/runtime bridge plumbing so a diagnostics profile can be chosen, and production benchmark runs do not emit bulky debug-only artifacts.
- Tool-tracing artifact writers so full critical path dumps, detour raw result artifacts, raw worker payloads, raw Tcl/scripts, stdout tails, and per-call timeline payloads respect `RunDiagnosticsPolicy`.
- Focused tests for production versus debug/benchmark artifact behavior.
- Current docs only if user-facing commands, benchmark flags, artifact layout, or runtime/control-flow documentation changes.

If Phase 16 policy plumbing is absent in the branch you receive, add only the minimal missing pieces needed for this phase. Do not reimplement unrelated earlier phases or turn this into a broad policy redesign.

Out of scope:

- Phase 18 general benchmark boundary compatibility.
- Java service splitting.
- LLM client integration or JSON-schema planner protocol work.
- Changing path-group clustering, anchor ranking, fallback behavior, generated Tcl semantics, Vivado/RapidWright RPC semantics, action recipes, promotion/equivalence behavior, DCP loading, or checkpoint ownership.
- Using debug output as production state.
- Broad benchmark cleanup solely for neatness.

Keep code changes as small as possible while maintaining a clean modular structure. Do not bypass established contracts. Do not touch DCP loading or anything unrelated to diagnostic/artifact gating. Editing the feature extraction benchmark or general benchmark is allowed only for focused verification/logging or to keep benchmark control flow aligned with production code, without breaking other benchmark functionality.

## Required Behavior

Production profile behavior:

- Production mode is compact by default.
- Production must not write raw feature stage dumps, raw Tcl dumps, raw Java reports, full branch/PIP/node lists, full anchor/rejection/emit-attempt lists, full planner traces, full tool-state snapshots, full Vivado/RapidWright stdout tails, raw worker payloads, full overlap diagnostics, or uncapped timelines/traces.
- Production must still write compact summaries and correctness evidence: candidate records, recipe provenance/certificates, promotion evidence, equivalence evidence, compact feature/measurement summaries, action identity/validated params, cache/design-state identity, and final official checkpoint identity.
- Production must not retain bulky DCPs unless the retention policy or existing explicit CLI/manifest retention flags require it.

Debug and benchmark profile behavior:

- Debug/benchmark profiles must be able to opt into the verbose evidence needed by developers and benchmarks.
- Benchmark profile may preserve current developer-oriented benchmark diagnostics, but production profile must prove the gated behavior.
- Debug/benchmark output must still be capped where caps exist. Do not introduce new uncapped dumps.

Runtime behavior:

- `planner_records`, full `PlannerDecision.to_json_dict()`, full prepared-action records, full action-execution records, and `tool_state_snapshots` are runtime diagnostics. Keep compact correctness records in production, but put verbose forms behind `RuntimeDiagnosticsPolicy`.
- Do not remove data needed for promotion/rejection/equivalence/candidate correctness. If a full object is needed internally, keep it in memory and project compact output for production artifacts.
- Runtime action execution and measurement flow must not change.

Feature behavior:

- Raw stage artifacts, operation timelines, raw seed paths, branch segments, PIP/node arrays, full anchor candidates, rejected-anchor samples, emit-through resolution attempts, route branch diagnostics, fanout sink samples, overlap region details, generated Tcl text in planning views, and raw Java reports must be gated by `FeatureDiagnosticsPolicy`.
- Compact production summaries must remain available and schema-compatible with current planner/runtime callers.
- Runtime scope may still carry generated Tcl needed to execute registered actions. Do not expose raw/generated Tcl through default planning views or external planner boundaries.
- Preserve existing path-group IDs, generated path-group names, sanity checks, feature values, and compatibility fields.

Tool and benchmark behavior:

- Raw Tcl scripts, raw worker requests/responses, raw Vivado/RapidWright stdout tails, and per-call raw artifacts must be controlled by `ToolDiagnosticsPolicy` and caps.
- `BenchmarkDiagnosticsPolicy.include_case_timeline` controls production benchmark timeline emission. Production benchmark runs should either omit timeline files/events or write only a compact bounded timeline, depending on the existing artifact contract. Pick the smallest compatibility-preserving approach and test it.
- `BenchmarkDiagnosticsPolicy.include_full_feature_snapshot_summary` controls whether `feature_snapshot.summary` includes the full snapshot. Production should use a compact summary.
- `BenchmarkDiagnosticsPolicy.include_per_call_artifacts` controls optional per-call artifacts such as full critical-path JSON and raw RapidWright detour result JSON. Required movement proof, recipe provenance, candidate records, metrics, and pass/fail evidence must remain.
- Existing DCP retention flags such as `--save-output-dcp` and `--save-scratch-dcps` must keep working and should map cleanly into retention policy. Production default should not retain bulky DCP bundles.

Error handling:

- Missing or disabled diagnostics should never crash production code paths.
- When verbose diagnostics are requested but unavailable, emit a compact status/reason instead of silently pretending they exist.
- If a policy cap truncates data, include a compact count/status so the user can tell truncation happened.

## Tests

Add focused tests rather than broad suite churn. Useful test targets include:

- Policy/profile tests proving production defaults disable verbose feature/runtime/tool/benchmark diagnostics, while debug/benchmark profiles can enable them.
- Runtime loop fake tests proving production `RuntimeRunResult.artifacts` or scenario records do not contain full `planner_records`, full prepared/action execution records, or `tool_state_snapshots`, while correctness evidence remains present.
- Feature projection/artifact tests proving production output omits raw Tcl, branch/PIP/node arrays, full anchor diagnostics, raw Java reports, and stage dumps but retains compact group/timing/summary data.
- Benchmark artifact tests using dry-run or fake tools proving production profile does not write timeline/planner-trace/per-call raw artifacts unless the policy allows them, and debug/benchmark profile can opt in.
- DCP retention tests proving diagnostics gating does not break existing `--save-output-dcp` and `--save-scratch-dcps` behavior.

Do not delete failing tests, checks, or benchmark validations merely to make the run pass. Preserve failing checks when they still represent intended behavior and fix the implementation. Rewrite a check only when it asserts intentionally changed behavior, the new intended behavior is documented, the rewritten check gives equivalent or better coverage, and the reason is explained. Remove a check only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

Suggested focused commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests -q -k "diagnostics or artifact or runtime_loop or benchmark or dcp_retention or feature_snapshot"
```

If the focused `-k` expression becomes too broad or misses the tests you add, run the exact new/changed test files plus the nearest existing runtime/benchmark artifact tests. Do not require unrelated historical test suites just to understand this prompt.

## Benchmark Verification

Use the general benchmark harness. If this phase adds a CLI or manifest diagnostics-profile option, verify both production and debug/benchmark behavior. If the exact flag name differs after implementation, use the implemented equivalent and document it.

Dry-run checks do not require Vivado and should be run first:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1 --diagnostics-profile production --output-dir .tmp\bench_diag_production
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --dry-run --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1 --diagnostics-profile benchmark --output-dir .tmp\bench_diag_benchmark
```

Inspect the production output directory, not just exit status. Confirm:

- scenario summary, metrics, candidate/correctness evidence, and compact summaries are present;
- raw stage dumps, raw Tcl files/text dumps, raw Java reports, full branch/PIP/node lists, full planner traces, full tool-state snapshots, per-call raw RapidWright result JSON, full critical-path JSON dumps, and uncapped timeline traces are absent or replaced by compact bounded summaries;
- DCP cleanup/retention behavior matches the retention policy and existing flags;
- no required provenance, promotion/equivalence, movement proof, or compact metric evidence disappeared.

Inspect the benchmark/debug output and confirm requested diagnostics are present where the policy enables them and remain capped.

Then run one small real-tool smoke outside the sandbox when Vivado, Java/RapidWright, and benchmark DCPs are available. Prefer one of these small DCPs:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1 --diagnostics-profile production
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter amd_mini-isp_2025.1 --scenarios physopt.runtime --max-dcps 1 --max-iterations 1 --diagnostics-profile production
```

Request outside-sandbox execution for Vivado benchmark runs; otherwise Vivado will not work. If real tools or DCPs are unavailable, report the environment blocker clearly and do not claim real-tool proof from dry runs.

Benchmark failures must be investigated. Do not ignore or hand-wave failures that affect diagnostic gating, correctness evidence, retention, or runtime behavior.

## Completion Criteria

Finish only after:

- Phase 17 implementation is complete and narrowly scoped.
- Production profile gates bulky optional feature/runtime/tool/Java/benchmark diagnostics.
- Debug/benchmark profiles can opt into needed diagnostics.
- Correctness evidence, compact summaries, recipe provenance/certificates, promotion evidence, equivalence evidence, and required candidate records remain available.
- No DCP loading, checkpoint ownership, action execution, path-group creation, generated Tcl semantics, Vivado/RapidWright semantics, promotion rules, or contest-clock calculation changed.
- Any external API, command, serialization, or tool behavior relied on by the implementation has been verified.
- Focused tests pass.
- Lightweight benchmark checks pass, and outputs/logs/artifacts are inspected for the invariants above.
- No prompt-related regression remains unexplained.
- No stale TODOs remain in implemented code paths.
- Final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred.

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