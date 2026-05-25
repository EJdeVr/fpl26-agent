Prompt 4

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add Vivado Selector Validation

Implement Prompt 4 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add real Vivado selector validation for the candidate path groups produced by Prompt 3.

This seam depends on Prompts 0, 1, 2, and 3. If `src/fpl26_agent/features/contracts.py`, `src/fpl26_agent/features/vivado_timing.py`, `src/fpl26_agent/features/candidate_groups.py`, `tcl/feature_extraction.tcl`, or `tools/feature_extraction/feature_extraction_benchmark.py` is missing, stop and report that prerequisite prompts are incomplete instead of creating a parallel path.

Do not run the full recipe portfolio benchmark. Do not run the full unit test suite. Do not inspect existing test suites. Use compile checks and the feature extraction benchmark artifact as proof.

## What This Seam Is For

Prompt 3 built timing-only candidate groups from the bounded Vivado critical-path sample. This prompt asks Vivado to validate each emitted selector directly, using capped setup and hold queries. The result tells downstream seams whether the exact source-to-endpoint selector captures a small coherent path family or a broad/mixed family that may later need branch splitting.

After this seam:

- `tcl/feature_extraction.tcl` has production Tcl procs for capped selector setup and hold queries.
- `src/fpl26_agent/features/vivado_timing.py` can request and parse selector validation results.
- `candidate_path_group_snapshot.json` contains selector validation and validated local timing aggregates for each emitted candidate group.
- `selector_validation.json` is a real benchmark artifact, not a placeholder.
- Candidate group IDs remain stable hash IDs derived from canonical selector JSON.

Do not implement generated `group_path` creation or validation, branch splitting, RapidWright mapping/enrichment, global context, cross-group context, derived evidence flags, congestion parsing, or physopt integration. Those belong to later prompts.

## Relevant Context

From `context.md`, preserve these requirements:

- Vivado owns timing truth, including critical path discovery, per-path slack, requirement, data delay, net delay, logic delay, logic levels, setup/hold classification, clock skew, and selector validation.
- RapidWright must not decide what is critical and is not part of this prompt.
- A candidate path group is a deterministic, bounded set of setup timing paths in the target clock that share an exact canonical selector.
- Initial selectors are exact source-to-endpoint selectors:
  - `target_clock`
  - `timing_startpoint_pin`
  - `first_data_source_pin`
  - `through_data_pins`
  - `timing_endpoint_pins`
  - `selector_policy: "setup_same_clock_exact_pins"`
- Keep `timing_startpoint_pin` distinct from `first_data_source_pin`.
- Keep `timing_endpoint_pins` distinct from any physical `capture_data_pin`.
- Validate each top-K candidate selector with a capped setup query:

```tcl
get_timing_paths \
    -setup \
    -from [get_pins {...}] \
    -to   [get_pins {...}] \
    -max_paths 30 \
    -nworst 30
```

- If `through_data_pins` is non-empty, include exact ordered `-through [get_pins {...}]` selectors. Do not create branch-split selectors in this prompt.
- Record validation fields under `selector.validation`:
  - `source: "Vivado get_timing_paths"`
  - `max_paths_requested`
  - `nworst_requested`
  - `queried_path_count`
  - `truncated_by_cap`
  - `absolute_worst_path_rank_in_selector` when it can be determined
- `truncated_by_cap` is true exactly when `queried_path_count == max_paths_requested`.
- A selector that hits the cap is evidence that the group may be broad. Do not split it here.
- Local timing aggregates must come from Vivado selector queries and use `net_delay_percent`, not `route_delay_percent`.
- Add hold evidence with a separate hold query using the same selector:

```json
"hold_slack_ns_for_selector": {
  "source": "Vivado hold query with same selector",
  "collected": true,
  "min": 0.023
}
```

- If hold cannot be collected, use an explicit `collected: false` status and reason. Do not fake hold slack.
- Do not emit root-cause labels, action recommendations, action scores, RapidWright geometry, congestion fields, or old flat feature fields.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: working rules and the Vivado/RapidWright authority split.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: item 4 only.
- `docs/feature_extraction_reimplementation/context.md`: authority split, candidate construction step 3, selector field definitions, timing field definitions, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/prompt_02_replace_vivado_critical_path_export.md`: current Vivado export and Tcl record style.
- `docs/feature_extraction_reimplementation/prompts/prompt_03_add_candidate_selector_group_builder.md`: current selector and snapshot shape.
- `tcl/feature_extraction.tcl`: production Tcl procs from Prompt 2 to extend.
- `src/fpl26_agent/features/vivado_timing.py`: exporter parser and timing dataclasses to extend.
- `src/fpl26_agent/features/candidate_groups.py`: snapshot builder and update point for validated timing.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark artifact flow.

Useful only if blocked:

- `src/fpl26_agent/features/contracts.py`
- `schemas/candidate_path_group_snapshot.schema.json`
- `docs/api_refs/vivado/timing_reports.md`
- `docs/api_refs/vivado/method_cards/timing_path_export.md`
- `docs/api_refs/vivado/hold_and_pulse_width.md`

Limit edits to the files needed for this prompt. If a supporting file must be changed, keep it small and explain why in the final summary.

## Documentation and API Checks

Before coding, verify the Vivado behavior used by this prompt. Use local docs first, then official AMD documentation or other authoritative sources when useful. Do not rely on memory for Vivado Tcl behavior.

Check specifically:

- `get_timing_paths` returns timing path objects suitable for `get_property`.
- `get_timing_paths` supports `-setup`, `-hold`, `-from`, `-to`, `-through`, `-max_paths`, and `-nworst`.
- `-setup` corresponds to max-delay setup analysis, and `-hold` corresponds to min-delay hold analysis.
- `-through` order matters when multiple through points are used.
- `-max_paths` and `-nworst` must be positive integers.
- Exact pin selection should use `get_pins` with safe Tcl quoting.
- The installed Vivado exposes the timing path properties used for aggregates. If a property is unavailable, use a verified fallback or record an explicit unavailable diagnostic.

Relevant official AMD page if you need an external reference:

- `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/get_timing_paths`

## Implementation

Create or edit:

- `tcl/feature_extraction.tcl`
- `src/fpl26_agent/features/vivado_timing.py`
- `src/fpl26_agent/features/candidate_groups.py`
- `tools/feature_extraction/feature_extraction_benchmark.py`
- `schemas/candidate_path_group_snapshot.schema.json` only if the Prompt 1 schema is too narrow for selector validation fields

### Tcl Selector Query

Add production Tcl procs in `tcl/feature_extraction.tcl`; do not use benchmark-specific names.

The Tcl layer should:

- Resolve the selector's `first_data_source_pin` with `get_pins -quiet`.
- Resolve each `timing_endpoint_pins` entry with `get_pins -quiet`.
- Resolve any `through_data_pins` entries with `get_pins -quiet`.
- Use `first_data_source_pin` as `-from`. Use `timing_startpoint_pin` only as a documented fallback if the source pin cannot be resolved and the fallback is verified.
- Run a setup query with `-setup -from ... -to ... -max_paths $cap -nworst $nworst`.
- Run a hold query with the same selector and `-hold`.
- Emit machine-readable records using the same escaping conventions as Prompt 2.
- Emit clear error records for missing pins, invalid caps, malformed selectors, or unsupported timing properties.

Do not call `group_path`, `report_timing -group`, `phys_opt_design`, or RapidWright from this prompt.

### Python API

Extend `src/fpl26_agent/features/vivado_timing.py` with a production API such as:

```python
validate_candidate_selectors(
    vivado_session,
    candidate_groups,
    *,
    max_paths: int = 30,
    nworst: int = 30,
) -> SelectorValidationExport
```

The exact signature can differ, but the data flow must be:

`candidate_path_group_snapshot` or candidate group objects -> Vivado selector queries -> parsed validation records -> updated snapshot.

The validation export should include:

- `selector_validation_schema`, for example `"vivado_selector_validation_v1"`
- `source: "Vivado get_timing_paths"`
- `target_clock`
- `setup_query` caps
- one result per emitted candidate group
- per-selector validation fields
- per-selector timing aggregates
- per-selector hold summary
- explicit diagnostics for any selector that could not be queried

For setup timing aggregates, compute from the local setup paths returned by the selector query:

- `path_count`
- `worst_slack_ns`
- `median_slack_ns`
- `tns_ns`, the sum of negative slacks
- `requirement_ns`
- `datapath_delay_ns.median` and `.max`
- `net_delay_ns.median` and `.max`
- `logic_delay_ns.median` and `.max`
- `net_delay_percent.median` and `.max`
- `logic_delay_percent.median` and `.max`
- `logic_levels.median` and `.max`
- `setup_clock_skew_ns.median` and `.max_abs` when available

For hold timing, collect the minimum hold slack for the same selector when available. Use:

```json
{
  "source": "Vivado hold query with same selector",
  "collected": true,
  "min": 0.023
}
```

If no hold path is returned or Vivado cannot provide the data, set `collected: false` with a clear `reason`.

### Snapshot Update

Extend `src/fpl26_agent/features/candidate_groups.py` or a closely owned helper so that Prompt 3 snapshots can be updated with selector validation.

Requirements:

- Preserve every `candidate_group_id`.
- Preserve `generated_vivado_path_group_name == candidate_group_id`.
- Preserve selector canonical JSON and hash inputs. Do not include validation fields in the hash.
- Put validation under `candidate_path_groups[*].selector.validation`.
- Replace sample-only timing with validated selector timing, or clearly mark validated timing as the active `timing` block with `source: "Vivado get_timing_paths"`.
- Recompute `current_rank` using validated `worst_slack_ns`, then validated `tns_ns`, then failing path count, then stable ID as tie-breaker.
- Keep `current_most_critical_group_id` tied to the group containing the current absolute worst global setup path.
- Keep `contains_current_absolute_worst_path` accurate after any reordering.
- Leave cross-group context empty or explicitly not computed.

If a non-reference candidate fails validation, record diagnostics and keep the benchmark artifact useful. If the current most-critical group fails validation, fail the benchmark run with a clear error.

### Benchmark Hook

Update `tools/feature_extraction/feature_extraction_benchmark.py`:

- Add `--selector-validation-max-paths`, default `30`.
- Add `--selector-validation-nworst`, default `30`.
- After `candidate_path_group_snapshot.json` is produced, run selector validation for emitted groups.
- Write real `selector_validation.json`.
- Update and rewrite `candidate_path_group_snapshot.json` with validated timing.
- Update `final_feature_extraction.json` with selector validation status, emitted group count, queried selector count, and any diagnostics.

Keep later artifacts as explicit not-yet-available records. Do not fabricate RapidWright or path-group validation output.

## Validation

Do not run pytest. Do not run the recipe portfolio benchmark.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Then run the feature extraction benchmark on one or both small DCPs:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30
```

If the default benchmark root is wrong, add `--benchmarks-root <path>`.

Inspect `selector_validation.json` and `candidate_path_group_snapshot.json`. Passing behavior:

- JSON is finite and parseable.
- `selector_validation.json` has one result per emitted candidate group.
- Every result has `max_paths_requested == 30`, `nworst_requested == 30`, and `queried_path_count <= 30`.
- `truncated_by_cap` is true exactly when `queried_path_count == 30`.
- The current most-critical group validates successfully and has at least one setup path.
- The group containing the rank-1 global worst setup path remains identified by `current_most_critical_group_id`.
- Candidate group IDs do not change after validation.
- Snapshot order and `current_rank` reflect validated timing.
- `selector.validation.source == "Vivado get_timing_paths"`.
- `timing.source == "Vivado get_timing_paths"`.
- Timing aggregates are finite when path count is nonzero.
- `net_delay_percent` is used, and `route_delay_percent` is absent.
- `hold_slack_ns_for_selector` is present with either collected data or an explicit false status and reason.
- No generated `group_path`, RapidWright enrichment, branch splitting, cross-group relationships, root-cause labels, action recommendations, or old flat feature fields appear as real data.

A regression is any breakage in Prompt 1-3 artifact contracts, selector hash stability, direct benchmark invocation, or old runtime importability caused by this prompt and not explained.

## Failure Rules

Do not hide Vivado selector failures by writing fake validation records. Do not silently drop candidate groups without a diagnostic. Do not weaken benchmark checks just to pass.

Rewrite a check only when it asserts behavior that intentionally changed, the new behavior is documented, and equivalent or better coverage remains. Remove a check only when it is obsolete and the final summary explains why replacement coverage is sufficient or unnecessary.

If Vivado, RapidWright startup from the benchmark shell, or benchmark DCPs are unavailable, report a real environment blocker. Do not claim real-tool proof from skipped runs.

## Completion Criteria

You are done only when:

- Tcl selector validation procs are implemented,
- Python selector validation API and parser are implemented,
- benchmark writes real `selector_validation.json`,
- benchmark updates `candidate_path_group_snapshot.json` with validated timing,
- changes are limited to files required for this prompt or extra edits are justified,
- compile check passes,
- feature extraction benchmark has run or a real environment blocker is documented,
- artifact contents are inspected against the invariants above,
- relevant context from `context.md` has been respected,
- Vivado API behavior used by the implementation has been verified and sources are named in the final summary,
- no synthetic selector validation is present,
- no unrelated later-prompt functionality is introduced,
- no prompt-related regression remains unexplained,
- no stale TODOs remain in implemented code paths,
- final summary explains changed files, verification, docs/sources used, intentionally deferred behavior, and any blocker.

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
