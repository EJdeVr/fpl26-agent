Prompt 17

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Update Physopt Integration

Implement Prompt 17 from `docs/feature_extraction_reimplementation/implementation_plan.md`: update the physopt action and recipe path so Vivado physical optimization targets the generated candidate path groups from the new evidence-first feature snapshot.

The implementation plan defines this boundary:

- update `physopt_portfolio.py` so physopt uses generated candidate path groups
- create selected `group_path` objects
- run explicit `phys_opt_design ... -path_groups {pg...}`
- report local group timing
- report global timing
- record previous attempts by stable candidate group ID

This prompt depends on Prompts 1 through 16 being complete. If the runtime still produces the old flat feature snapshot, if candidate groups do not contain validated Vivado path-group selectors, or if the feature extraction benchmark cannot produce `current_most_critical_group_id` plus `candidate_path_groups`, stop and report the prerequisite gap instead of reintroducing old fallback behavior.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites just to understand this prompt. Use focused source checks and the lightweight feature extraction benchmark path described below.

## What This Prompt Is For

Before this prompt, physopt still behaves as an old contest-group scoped action:

- `physopt.runtime` maps to a scoped routing optimization preset.
- `physopt.explore` maps to a broader placement plus routing optimization preset.
- `src/fpl26_agent/recipes/physopt_portfolio.py` resolves one path group from the contest clock or old snapshot shape.
- `tcl/physopt_presets.tcl` wraps `phys_opt_design` around that single resolved path group.
- The action parameters do not identify the stable candidate group IDs selected from the new evidence snapshot.

After this prompt, physopt must use the new candidate path-group contract:

- A planner or benchmark smoke path selects one or more stable `candidate_group_id` values from the current feature snapshot.
- The controller/action layer validates those IDs against the current snapshot before any tool mutation.
- The recipe creates only the selected generated Vivado `group_path` objects in the current design.
- The recipe runs exactly one explicit `phys_opt_design` command with `-path_groups {pg_... pg_...}`.
- The recipe reports local timing for each selected candidate group, global timing after the action, and `report_phys_opt`.
- The promotion gate remains the only path that can promote a scratch DCP to `official_output.dcp`.
- Runtime attempt history records the attempted stable group IDs and observed before/after timing, then makes that history available as `global_context.previous_attempts` in later feature snapshots.

Do not implement new feature extraction evidence fields in this prompt. Do not add arbitrary Tcl execution from the planner. Do not add deterministic root-cause labels, action scores, or recommended actions. Do not broaden physopt into a generic multi-command tool runner.

## Relevant Context From `context.md`

Vivado is the authority for timing and physical optimization:

- Vivado owns path slack, WNS/TNS, failing endpoints, path requirements, data/net/logic delays, setup/hold classification, clock skew/uncertainty/CPR when available, `group_path` definition and validation, `phys_opt_design -path_groups` execution, and post-action accept/reject evidence.
- AMD documents `get_timing_paths` as returning timing path objects for custom reporting and analysis.
- AMD documents `group_path` as grouping paths for timing and cost-function calculations using `-from`, `-to`, and optional `-through` selectors.
- AMD documents `phys_opt_design -path_groups` as restricting physical optimization to the specified path groups.
- RapidWright evidence can explain placement/routing shape, but RapidWright must not decide what Vivado considers critical or legal after mutation.

The LLM-facing feature object is evidence-first. It must not collapse critical paths into one flat vector, and it must not encode deterministic root-cause labels or action scores. The relevant top-level shape is:

```json
{
  "global_context": {
    "schema_version": "llm_physopt_global_context_v2",
    "analysis_scope": {},
    "baseline_timing": {},
    "critical_sample_distribution": {},
    "physical_pressure": {},
    "vivado_congestion_summary": {},
    "rapidwright_routing_pressure_summary": {},
    "global_fanout_context": {},
    "optimization_blockers": {},
    "previous_attempts": []
  },
  "candidate_path_group_snapshot": {
    "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
    "iteration": 0,
    "target_clock": "clk_fpl26contest",
    "current_most_critical_group_id": "pg_...",
    "candidate_path_groups": [],
    "cross_group_context": {}
  }
}
```

All emitted groups are first-class candidate groups ordered from most to least critical. Do not split the model into `anchor_candidate_group` and `related_candidate_groups`. The only special field is `current_most_critical_group_id`, which identifies the group containing the current absolute worst setup path. Cross-group context is only between `current_most_critical_group_id` and other emitted groups.

Each candidate group remains shaped like this:

```json
{
  "candidate_group_id": "pg_13af0e919c",
  "generated_vivado_path_group_name": "pg_13af0e919c",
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

The stable group ID is not a rank. It is derived from the canonical selector JSON:

```text
candidate_group_id = "pg_" + sha256(canonical_selector_json)[0:10 or 12]
generated_vivado_path_group_name = candidate_group_id
```

The selector fields relevant to this prompt are:

```json
{
  "selector_schema_version": "candidate_path_selector_v1",
  "target_clock": "clk_fpl26contest",
  "group_kind": "endpoint_cluster",
  "timing_startpoint_pin": "u_top/u0/src_reg/C",
  "first_data_source_pin": "u_top/u0/src_reg/Q",
  "through_data_pins": ["u_top/u_mid/mux_i_12/I1"],
  "timing_endpoint_pins": ["u_top/u1/dst_reg/D"],
  "selector_policy": {},
  "generated_group_path_tcl": "group_path -name pg_13af0e919c -from [get_pins {u_top/u0/src_reg/Q}] -through [get_pins {u_top/u_mid/mux_i_12/I1}] -to [get_pins {u_top/u1/dst_reg/D}]",
  "validation": {},
  "canonical_selector_json_sha256_prefix": "13af0e919c"
}
```

Keep `timing_startpoint_pin` distinct from `first_data_source_pin`; `group_path -from` should target the first data source pin used by the validated selector, not the clock pin. Good `-through` anchors are meaningful selected anchors, not full exact through chains.

A local Vivado run should follow this pattern, using the selected group IDs from the current snapshot:

```tcl
group_path -name pg_13af0e919c \
    -from    [get_pins {isp_int/skidbuffer2_inst/skid_tvalid_reg/Q}] \
    -through [get_pins {isp_int/ccm_inst/pipe_3_tlast_i_1/I1}] \
    -to      [get_pins {isp_int/demosaic_inst/ram_reg_bram_1/ENBWREN}]

group_path -name pg_8ab22c1a93 \
    -from [get_pins {...}] \
    -to   [get_pins {...}]

phys_opt_design -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}
report_timing -group pg_13af0e919c -max_paths 20 -nworst 20
report_timing -group pg_8ab22c1a93 -max_paths 20 -nworst 20
report_timing_summary
report_phys_opt
```

Use checkpoints for accept/reject. Avoid accumulating many long-lived groups. If the implementation stays in one open design session, reset selected group membership before recreating a selected group, or rely on checkpoint rollback/reopen to clear temporary group state.

The decision/action interface may contain:

```json
{
  "selected_action": "routing_opt",
  "target_path_group_ids": ["pg_13af0e919c", "pg_8ab22c1a93"],
  "vivado_tcl": "phys_opt_design -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}",
  "evidence_used": [
    "candidate_path_groups[0].timing.net_delay_percent.max",
    "candidate_path_groups[0].route_branches[0].detour_ratio",
    "cross_group_context.relationships[0].shared_nets"
  ],
  "expected_risks": ["..."],
  "post_run_checks": [
    "report_timing -group pg_13af0e919c -max_paths 20 -nworst 20",
    "report_timing_summary",
    "report_phys_opt"
  ]
}
```

The controller must validate action and group IDs. Treat any planner-supplied `vivado_tcl` as provenance or an audit string only. The implementation must construct and execute the actual Vivado command from validated action mode plus validated `target_path_group_ids`.

Runtime closed-loop behavior must become:

1. Open or preserve the current best checkpoint in the existing runtime tool-state discipline.
2. Create only the selected `group_path` objects.
3. Run one explicit `phys_opt_design` command.
4. Report local group timing.
5. Report global timing.
6. Report physopt actions.
7. Save a scratch candidate checkpoint.
8. Let the promotion gate accept or reject the candidate.
9. Record the attempt history by stable group ID.

The `previous_attempts` records must use stable candidate group IDs:

```json
{
  "iteration": 6,
  "target_candidate_group_ids": ["pg_13af0e919c", "pg_8ab22c1a93"],
  "action": "phys_opt_design -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}",
  "accepted": false,
  "global_wns_before_ns": -0.217,
  "global_wns_after_ns": -0.229,
  "global_tns_before_ns": -14.2,
  "global_tns_after_ns": -16.8,
  "per_group_result": [
    {
      "candidate_group_id": "pg_13af0e919c",
      "worst_slack_before_ns": -0.217,
      "worst_slack_after_ns": -0.192
    }
  ]
}
```

If TNS is not already available in existing metrics, collect it from `report_timing_summary` or a structured Vivado query. Do not fake TNS values. If a value cannot be collected after using the available Vivado APIs, record an explicit unavailable/null diagnostic in private run artifacts and explain it in the final summary, but do not silently omit required attempt-history fields from the LLM-facing schema.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado authority, RapidWright authority, persistent tool sessions, promotion gate, checkpoint discipline, action registry boundaries, and schema discipline.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 17, plus Prompt 15 and Prompt 16 only as prerequisites.
- `docs/feature_extraction_reimplementation/context.md`: authority split, candidate group and selector fields, local `group_path`/`phys_opt_design` execution pattern, closed-loop runner expectations, and `previous_attempts` shape.
- `src/fpl26_agent/recipes/physopt_portfolio.py`: current single contest path-group implementation and provenance shape.
- `src/fpl26_agent/actions/physopt.py`: action parameter schema, preset merge, attempt key, and recipe invocation.
- `src/fpl26_agent/sessions/vivado_session.py`: existing Tcl execution, checkpoint open/save, timing queries, and physopt helper style.
- `tcl/physopt_presets.tcl`: current Tcl wrapper for scoped physopt; either adapt it carefully or replace it with a narrower helper used by `VivadoSession`.
- `src/fpl26_agent/runtime/loop.py`: where prepared actions execute, promotion results are recorded, and later measurements receive previous attempt evidence.
- `src/fpl26_agent/runtime/measurement.py`: how feature snapshots are requested and where `previous_attempts` can be supplied to the new extractor.
- `src/fpl26_agent/types.py`: candidate result fields and any current feature snapshot types.
- `tools/feature_extraction/feature_extraction_benchmark.py`: existing lightweight benchmark entry point and artifact layout.

Useful supporting files if the direct files above show you need them:

- `src/fpl26_agent/recipes/base.py`: recipe request/result/provenance types.
- `src/fpl26_agent/actions/registry.py`: action validation behavior.
- `src/fpl26_agent/runtime/tool_state.py`: runtime checkpoint/session state assumptions.
- `src/fpl26_agent/validation/promotion_gate.py`: promotion and rejection behavior.
- `configs/action_presets.yaml`: physopt preset defaults.

Keep changes narrowly scoped to the files required for this prompt. If you must edit an additional file, make the reason explicit in your final summary.

## Documentation And API Verification

Before implementing any Vivado command behavior, verify exact syntax and behavior locally and, where useful, externally. Do not rely on memory for external tool APIs.

Use local API-reference material first:

- `docs/api_refs/vivado/physopt.md`: local notes for `phys_opt_design`, `-routing_opt`, `-placement_opt`, and `-path_groups`.
- `docs/api_refs/vivado/method_cards/post_route_physopt.md`: post-route physopt expectations, timing recomputation, and legality checks.
- `docs/api_refs/vivado/timing_reports.md`: local guidance for `get_timing_paths`, `report_timing`, `report_timing_summary`, and timing path properties.
- `docs/api_refs/vivado/session_and_checkpointing.md`: checkpoint/session lifecycle expectations.

Use official documentation or installed Vivado help for any details not covered locally:

- AMD Vivado Tcl Command Reference, `phys_opt_design`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/phys_opt_design`
- AMD Vivado Tcl Command Reference, `group_path`: use the matching UG835 page for the installed Vivado version, or `help group_path` inside Vivado.
- AMD Vivado Tcl Command Reference, `report_timing`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing`
- AMD Vivado Tcl Command Reference or installed Vivado help for `report_timing_summary` and `report_phys_opt`.

RapidWright should not need new behavior in this prompt. If you discover a direct RapidWright call is necessary, verify it against `docs/api_refs/rapidwright/` and official RapidWright docs or upstream source before using it.

## Implementation Guidance

### 1. Extend physopt action parameters without allowing arbitrary Tcl

Update the physopt action specs so planner/benchmark params can identify selected candidate groups. Preserve the existing `physopt.runtime` and `physopt.explore` action IDs unless there is already a newer local convention.

The schema should accept:

- `physopt_mode`: still constrained to the expected mode for the action.
- `target_path_group_ids`: required array of stable candidate group IDs, minimum length 1, bounded to a small maximum such as 4 or the existing candidate-group cap if one exists.
- Optional evidence/provenance strings or arrays such as `evidence_used`, `expected_risks`, `post_run_checks`, or `vivado_tcl` only if existing planner code already emits them or the benchmark smoke path needs them.

The schema must reject:

- unknown candidate group IDs
- empty selection
- duplicate IDs
- IDs that do not match the generated candidate-group naming contract
- arbitrary raw Tcl fields used as command authority

If `vivado_tcl` is accepted as an optional field, validate that it exactly matches the deterministic command you construct from mode plus `target_path_group_ids`; otherwise ignore it for execution and record a validation error.

### 2. Resolve selected groups from the current snapshot

In `PhysOptAction.execute(...)` or `PhysoptPortfolioRecipe.execute(...)`, resolve `target_path_group_ids` against `request.measurement_before.feature_snapshot`.

The implementation must:

- find the current `candidate_path_group_snapshot`
- build a mapping from `candidate_group_id` to candidate group
- verify each selected ID exists in that map
- verify `generated_vivado_path_group_name == candidate_group_id`
- verify each selected group has a selector with a generated `group_path` command or enough structured selector fields to reconstruct it
- verify each selected selector passed the Vivado validation status produced by the earlier group-path validation prompt
- default smoke/benchmark selection to `current_most_critical_group_id`

For normal runtime actions, require the selected groups to include `current_most_critical_group_id` unless existing planner policy explicitly documents why a secondary-only attempt is valid. Additional selected groups are allowed only if they are present in the emitted `candidate_path_groups` list. Do not use rank or list position as the durable identity.

### 3. Create selected Vivado group_path objects

Add a narrow helper in `VivadoSession` or the physopt recipe that creates temporary Vivado path groups for the selected candidate groups.

Prefer reconstructing the `group_path` command from structured selector fields if the codebase already has a safe helper for Tcl list/word quoting. If you use `selector.generated_group_path_tcl`, treat it as trusted only because it was generated and validated by the production feature extractor, and still check that:

- it starts with `group_path`
- its `-name` matches the selected `candidate_group_id`
- it uses `get_pins` selectors rather than arbitrary command bodies
- it does not contain planner-supplied raw Tcl

Create only the selected groups, not all emitted groups. Avoid group accumulation across attempts by using a fresh checkpoint/design state or by resetting the selected group membership before recreating a group, using the Vivado behavior you verified in documentation or `help group_path`.

### 4. Run one explicit scoped physopt command

Replace the single contest path-group execution with an explicit selected-group command.

For `physopt.runtime` / `scoped_routing_opt`, run:

```tcl
phys_opt_design -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}
```

For `physopt.explore` / `scoped_placement_routing_opt`, run:

```tcl
phys_opt_design -placement_opt -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}
```

Construct the path-group list deterministically from the validated selected IDs. Preserve input order after duplicate removal, or sort if the existing action key/provenance discipline prefers sorted deterministic params; whichever choice you make, use the same order consistently in action params, attempt keys, Tcl command, logs, and `previous_attempts`.

The recipe must still write only the scratch candidate checkpoint. Promotion to the official checkpoint remains the responsibility of the existing promotion gate.

### 5. Collect local and global evidence

Before the physopt command, collect baseline local worst slack for each selected group using a verified Vivado query or report flow. After the command, collect local worst slack again for the same groups.

At minimum, the recipe artifacts/provenance should record:

- selected `target_candidate_group_ids`
- generated `group_path` commands actually created
- exact `phys_opt_design` command actually executed
- per-group worst slack before and after
- global WNS before and after
- global TNS before and after, if available from `report_timing_summary` or existing structured timing metrics
- `report_timing -group ... -max_paths 20 -nworst 20` output location or summary for each selected group
- `report_timing_summary` output location or parsed summary
- `report_phys_opt` output location or parsed summary
- scratch checkpoint path
- enough error details to distinguish validation failure from Vivado tool failure

Do not turn the LLM snapshot into a log dump. Large timing reports and `report_phys_opt` text should live in run artifacts/provenance, with only compact previous-attempt evidence sent back to future feature snapshots.

### 6. Record previous_attempts by stable group ID

Update the runtime path so, after a physopt action attempt finishes and promotion accepts or rejects it, the next feature extraction call can include a compact attempt record in `global_context.previous_attempts`.

The record must use this shape:

```json
{
  "iteration": 6,
  "target_candidate_group_ids": ["pg_13af0e919c", "pg_8ab22c1a93"],
  "action": "phys_opt_design -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}",
  "accepted": false,
  "global_wns_before_ns": -0.217,
  "global_wns_after_ns": -0.229,
  "global_tns_before_ns": -14.2,
  "global_tns_after_ns": -16.8,
  "per_group_result": [
    {
      "candidate_group_id": "pg_13af0e919c",
      "worst_slack_before_ns": -0.217,
      "worst_slack_after_ns": -0.192
    }
  ]
}
```

If the existing `CandidateResult` record remains broader than this, keep it for runtime bookkeeping, but add a separate compact previous-attempt projection for the feature snapshot. Do not expose old flat feature fields to satisfy this requirement.

For rejected actions, make sure the runtime reopens or restores the previous checkpoint cleanly before later measurement. For accepted actions, make sure the new official checkpoint is measured and the attempt record marks `accepted: true`.

### 7. Preserve compatibility and determinism

Preserve these compatibility expectations:

- Existing action IDs and preset names continue to work.
- Existing promotion-gate acceptance/rejection behavior remains authoritative.
- Existing checkpoint manager and tool-state cleanup remain responsible for official/scratch DCP state.
- JSON/provenance output remains deterministic: sorted keys where local helpers already require that, finite numbers only, and stable group ID ordering.
- All validation errors should be explicit and actionable.

Deferred behavior:

- Do not implement new candidate-group extraction fields.
- Do not implement a new planner or LLM client.
- Do not execute planner-supplied raw Tcl.
- Do not add route editing, placement editing, or RapidWright mutation in this prompt.
- Do not change contest-clock signoff semantics.

## Focused Verification

Do not run the full benchmark portfolio. Do not run the full unit-test suite.

Run focused compile checks for touched Python modules, for example:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Add or update narrow checks only where they directly prove this prompt:

- parameter validation accepts `target_path_group_ids` and rejects empty, duplicate, malformed, and unknown IDs
- action preparation/attempt keys include stable selected group IDs deterministically
- recipe normalization maps runtime/explore modes to the expected `phys_opt_design` options
- previous-attempt projection preserves stable IDs and required before/after fields
- Tcl command construction cannot execute arbitrary planner-supplied Tcl

Use the feature extraction benchmark as the primary proof. Inspect `tools/feature_extraction/feature_extraction_benchmark.py` and use its existing CLI style. If it does not already have a physopt smoke mode, add a narrow mode that:

1. runs feature extraction for one small DCP
2. selects `current_most_critical_group_id` from the emitted snapshot
3. runs one `physopt.runtime` attempt against that selected group
4. writes artifacts for group creation, physopt command, local timing, global timing, `report_phys_opt`, promotion result, and next-snapshot `previous_attempts`

Use a small representative DCP such as:

- `vexriscv_re-place_2025.1`
- `amd_mini-isp_2025.1`

Example command shape, adapted to the actual benchmark CLI:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --iterations 1 --exercise-physopt-integration --physopt-action physopt.runtime
```

If the existing benchmark uses different flag names, use the existing naming style. Keep the run single-DCP and single-iteration unless you need a second lightweight iteration to prove `previous_attempts` appears in the next snapshot or that path groups do not accumulate. Do not substitute the full recipe portfolio benchmark for this proof.

Inspect the benchmark output directory and logs. Passing behavior requires:

- the initial feature snapshot contains `candidate_path_group_snapshot.current_most_critical_group_id`
- the selected target ID exists in `candidate_path_groups`
- only the selected group path object is created for the smoke run
- the executed command is exactly the expected scoped `phys_opt_design ... -path_groups {pg_...}` command for the action mode
- local per-group timing before and after is present for every selected ID
- global timing before and after is present
- `report_phys_opt` was run and its artifact is findable
- the scratch candidate DCP is written
- the promotion gate accepts or rejects the candidate with an explained outcome
- rejected actions restore the previous checkpoint before later measurement
- accepted actions update the official checkpoint before later measurement
- `global_context.previous_attempts` contains stable `target_candidate_group_ids`, action string, accepted boolean, WNS/TNS fields, and `per_group_result`
- no raw planner Tcl is executed
- no old flat feature fields or contest-group-only fallback path are used for physopt selection

A regression includes:

- physopt running on the old contest path group instead of selected candidate groups
- executing a planner-provided raw Tcl string
- selected IDs validated by rank rather than stable ID
- missing local group timing or global timing artifacts
- missing `report_phys_opt`
- previous attempts recorded without stable candidate group IDs
- path groups accumulating across repeated attempts in the same session
- promotion/rejection leaving Vivado or RapidWright sessions pointed at the wrong checkpoint

## Handling Failing Checks Or Benchmark Failures

Do not delete failing checks or benchmark validations merely to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed
- the new intended behavior is documented
- the rewritten check provides equivalent or better coverage
- the reason for the rewrite is explained

A check may be removed only when:

- it is obsolete
- it no longer corresponds to a valid requirement
- replacement coverage exists where appropriate
- the final summary explains why removal was correct

Benchmark failures must be investigated. Do not ignore failures that affect selected group validation, Vivado command construction, checkpoint state, promotion/rejection, local/global timing evidence, or `previous_attempts`.

## Completion Criteria

You may finish only after:

- implementation is complete for Prompt 17
- changes are limited to the necessary files and any extra edits are justified
- all relevant `context.md` requirements above are respected
- Vivado command/API behavior used by the implementation has been verified against local docs and official docs or installed Vivado help
- focused compile/checks pass
- the lightweight feature extraction benchmark physopt smoke path passes on at least one small DCP
- benchmark outputs, logs, and artifacts are inspected for the invariants above
- no prompt-related regression remains unexplained
- no stale TODOs remain in implemented code paths
- final response summarizes what changed, how it was verified, which docs/sources were used, and what remains intentionally deferred

## Implementation guidance
Important implementation guidance:

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction_reimplementation/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction_reimplementation/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction_reimplementation/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction_reimplementation/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the feature extraction benchmark in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Do not treat “we collected the unresolved cases” as completion. Any unresolved cases must either be properly handled, explicitly justified as out of scope with evidence from the implementation plan, neighboring prompts, or documented deviations, or converted into actionable failures/tests so they cannot be silently ignored.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.
