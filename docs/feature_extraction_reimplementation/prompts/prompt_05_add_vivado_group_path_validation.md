Prompt 5

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add Vivado group_path Validation

Implement Prompt 5 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add production support for generating temporary Vivado path groups from candidate selectors and validating that Vivado accepts and reports timing for those groups.

This seam depends on Prompts 0 through 4. If `src/fpl26_agent/features/contracts.py`, `src/fpl26_agent/features/vivado_timing.py`, `src/fpl26_agent/features/candidate_groups.py`, `tcl/feature_extraction.tcl`, or `tools/feature_extraction/feature_extraction_benchmark.py` is missing, stop and report that prerequisite prompts are incomplete instead of creating a parallel path.

Do not run the full recipe portfolio benchmark. Do not run the full unit test suite. Do not inspect existing test suites. Use compile checks and the feature extraction benchmark artifact as proof.

## What This Seam Is For

Prompt 4 validated candidate selectors with `get_timing_paths`. Prompt 5 proves those same selectors can become real Vivado user-defined path groups named by stable candidate group IDs. This is the bridge needed before later physopt integration can safely call `phys_opt_design ... -path_groups {pg_...}`.

After this seam:

- `src/fpl26_agent/features/vivado_path_groups.py` exists as the production helper for generated path-group Tcl.
- Each candidate selector can produce exact `group_path` Tcl using `-from`, optional ordered `-through`, and `-to`.
- Vivado creates temporary generated path groups named exactly by `candidate_group_id`.
- Vivado verifies each generated group with `get_path_groups` and `report_timing -group`.
- The benchmark writes real `vivado_path_group_validation.json`.
- The candidate snapshot includes `selector.generated_group_path_tcl` for each validated group.

Do not run `phys_opt_design`, mutate checkpoints permanently, implement accept/reject, add RapidWright enrichment, add global context, add branch splitting, add cross-group context, or add derived evidence flags. Those belong to later prompts.

## Relevant Context

From `context.md`, preserve these requirements:

- Vivado owns `group_path` definition, group validation, and all path-group timing semantics.
- Candidate group IDs are stable and must not depend on rank: `candidate_group_id = "pg_" + sha256(canonical_selector_json)[0:10]`.
- `generated_vivado_path_group_name` must equal `candidate_group_id`.
- A generated path group is built from the canonical selector, not from fuzzy hierarchy, module prefix, broad clock group, or criticality rank.
- For an exact source-to-endpoint selector, generated Tcl should look like:

```tcl
group_path -name pg_13af0e919c \
    -from [get_pins {u_top/u0/src_reg/Q}] \
    -to   [get_pins {u_top/u1/dst_reg/D}]
```

- For a selector with through anchors, generated Tcl should include ordered `-through` clauses:

```tcl
group_path -name pg_13af0e919c \
    -from    [get_pins {u_top/u0/src_reg/Q}] \
    -through [get_pins {u_top/u_mid/mux_i_12/I1}] \
    -to      [get_pins {u_top/u1/dst_reg/D}]
```

- `timing_startpoint_pin` and `first_data_source_pin` are different concepts. Use `first_data_source_pin` for the data-branch `-from` selector when possible.
- `timing_endpoint_pins` are exact Vivado timing endpoints. Use these for `-to`.
- Avoid full exact path chains. This prompt should only consume any `through_data_pins` already present; it must not invent new branch-split selectors.
- Create only the generated Vivado groups needed for the current validation.
- Avoid accumulating long-lived groups. Either reset group membership with `group_path -default` using the same selectors or reopen the checkpoint after validation.
- Verify groups with:

```tcl
get_path_groups pg_13af0e919c
report_timing -group pg_13af0e919c -max_paths 20 -nworst 20
```

- Do not emit root-cause labels, action recommendations, action scores, RapidWright fields, or old flat feature fields.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: working rules, scoped edits, and Vivado authority.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: item 5 only.
- `docs/feature_extraction_reimplementation/context.md`: authority split, candidate selector definition, generated `group_path` examples, path group lifecycle, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/prompt_04_add_vivado_selector_validation.md`: current selector validation and snapshot shape.
- `src/fpl26_agent/features/candidate_groups.py`: where selectors and candidate group IDs are represented.
- `src/fpl26_agent/features/vivado_timing.py`: selector validation result shape and timing helpers.
- `tcl/feature_extraction.tcl`: production Tcl helpers to extend or reuse.
- `tools/feature_extraction/feature_extraction_benchmark.py`: where to run path-group validation and write artifacts.

Useful only if blocked:

- `src/fpl26_agent/features/contracts.py`
- `schemas/candidate_path_group_snapshot.schema.json`
- `tcl/physopt_presets.tcl`, only for exact `get_path_groups` lookup style.
- `docs/api_refs/vivado/physopt.md`
- `docs/api_refs/vivado/method_cards/post_route_physopt.md`

Limit edits to files needed for this prompt. If a supporting file must be changed, keep it small and explain why in the final summary.

## Documentation and API Checks

Before coding, verify the Vivado behavior used by this prompt. Use local docs first, then official AMD documentation or other authoritative sources when useful. Do not rely on memory for Vivado Tcl behavior.

Check specifically:

- `group_path` supports `-name`, `-from`, `-through`, `-to`, and `-default`.
- If a path group name already exists, `group_path -name` can add paths to it, so this prompt must avoid accidental accumulation.
- `group_path -default` restores matching paths to their default/clock group and is independent of `reset_path`.
- `get_path_groups` returns current path groups and can be used for exact-name validation.
- `report_timing -group <group> -max_paths <n> -nworst <n>` reports timing for a path group.
- `report_timing -group` cannot be combined with `-of_objects`; avoid that combination.
- Exact pin selection should use `get_pins` with safe Tcl quoting.

Relevant official AMD pages if you need external references:

- `https://docs.amd.com/r/2021.2-English/ug835-vivado-tcl-commands/group_path`
- `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/get_path_groups`
- `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing`

## Implementation

Create or edit:

- `src/fpl26_agent/features/vivado_path_groups.py`
- `tcl/feature_extraction.tcl`
- `tools/feature_extraction/feature_extraction_benchmark.py`
- `src/fpl26_agent/features/candidate_groups.py` only if needed to attach `selector.generated_group_path_tcl`
- `schemas/candidate_path_group_snapshot.schema.json` only if the existing schema rejects generated group-path Tcl or validation artifacts

### Python Helper

Add `src/fpl26_agent/features/vivado_path_groups.py` as the owning production module for this seam.

It should expose helpers like:

```python
build_group_path_tcl(selector: Mapping[str, object], group_name: str) -> str
validate_vivado_path_groups(vivado_session, candidate_groups, *, max_paths: int = 20, nworst: int = 20) -> VivadoPathGroupValidationExport
```

The exact signatures can differ, but the data flow must be:

`candidate_path_group_snapshot` -> canonical selector -> generated `group_path` Tcl -> Vivado temporary group creation -> `get_path_groups`/`report_timing -group` validation -> `vivado_path_group_validation.json`.

Generated Tcl requirements:

- Group name is `generated_vivado_path_group_name`, which must equal `candidate_group_id`.
- `-from` uses `selector.first_data_source_pin`.
- `-to` uses every exact pin in `selector.timing_endpoint_pins`.
- Each `selector.through_data_pins` entry becomes an ordered `-through [get_pins {...}]` clause.
- Use safe Tcl quoting helpers. Do not string-concatenate unescaped names.
- Do not include timing values, rank, or validation results in the generated Tcl.
- Store the generated string in `selector.generated_group_path_tcl` for evidence.

### Tcl Validation

Extend `tcl/feature_extraction.tcl` with production procs for creating and validating generated groups.

The Tcl layer should:

- Resolve each referenced pin exactly with `get_pins -quiet`.
- Fail clearly if a required pin resolves to zero or multiple objects.
- Call `group_path -name <pg_id> -from ... -through ... -to ...`.
- Validate exact group presence with `get_path_groups`, using exact-name filtering rather than broad glob matches.
- Run `report_timing -group <pg_id> -max_paths <max_paths> -nworst <nworst>` and record whether the command succeeded.
- Prefer machine-readable summary records and bounded snippets over storing full timing reports in JSON.
- Provide cleanup support with `group_path -default` using the same selector, or make the benchmark reopen the checkpoint after validation. Choose one clear cleanup strategy and record it.

If cleanup uses `group_path -default`, verify the generated group is gone or empty afterward when Vivado exposes enough state to check. If cleanup uses checkpoint reopen, make sure the benchmark reloads from the same official checkpoint and does not carry generated groups into later steps.

Do not run `phys_opt_design` in this prompt.

### Artifact Shape

Write `vivado_path_group_validation.json` with a compact production shape such as:

```json
{
  "schema_version": "vivado_path_group_validation_v1",
  "source": "Vivado group_path + report_timing -group",
  "target_clock": "clk_fpl26contest",
  "report_timing_query": {
    "max_paths_requested": 20,
    "nworst_requested": 20
  },
  "cleanup_strategy": "group_path_default",
  "groups": []
}
```

Each group result should include:

- `candidate_group_id`
- `generated_vivado_path_group_name`
- `generated_group_path_tcl`
- `created`
- `get_path_groups_exact_count`
- `report_timing_group_succeeded`
- `report_timing_path_count` if available
- `worst_slack_ns` if available without fragile report scraping
- `cleanup_succeeded`
- `diagnostics` when anything is unusual

Keep the artifact bounded. Do not store full timing reports, all paths, full netlists, all constraints, or full Tcl transcripts.

### Benchmark Hook

Update `tools/feature_extraction/feature_extraction_benchmark.py`:

- Add `--path-group-validation-max-paths`, default `20`.
- Add `--path-group-validation-nworst`, default `20`.
- After selector validation and snapshot update, validate generated Vivado path groups for emitted candidate groups.
- Write real `vivado_path_group_validation.json`.
- Update `candidate_path_group_snapshot.json` with `selector.generated_group_path_tcl`.
- Update `final_feature_extraction.json` with path-group validation status, validated group count, and cleanup strategy.
- Ensure the Vivado design state after the benchmark is not polluted by generated path groups.

Keep later artifacts as explicit not-yet-available records. Do not fabricate RapidWright or physopt output.

## Validation

Do not run pytest. Do not run the recipe portfolio benchmark.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Then run the feature extraction benchmark on one or both small DCPs:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If the default benchmark root is wrong, add `--benchmarks-root <path>`.

Inspect `vivado_path_group_validation.json` and `candidate_path_group_snapshot.json`. Passing behavior:

- JSON is finite and parseable.
- `vivado_path_group_validation.json` has one result per emitted candidate group.
- Every group name equals the candidate group ID and starts with `pg_`.
- Every generated Tcl string uses exact `group_path -name`, `-from`, optional ordered `-through`, and `-to`.
- `get_path_groups_exact_count == 1` for each created group before cleanup.
- `report_timing_group_succeeded` is true for each current emitted candidate group.
- The current most-critical group has a nonzero report timing path count when available.
- Cleanup succeeds and the benchmark does not leave generated groups accumulated in the open design.
- Candidate group IDs and selector hashes do not change.
- `selector.generated_group_path_tcl` appears in the snapshot.
- No `phys_opt_design`, RapidWright enrichment, branch splitting, cross-group relationships, root-cause labels, action recommendations, or old flat feature fields appear as real data.

A regression is any breakage in Prompt 0-4 artifact contracts, selector hash stability, direct benchmark invocation, or old runtime importability caused by this prompt and not explained.

## Failure Rules

Do not hide Vivado group creation or report failures by writing fake success records. Do not silently ignore cleanup failures. If a selector cannot resolve to exact pins, fail the affected group with diagnostics; if it is the current most-critical group, fail the benchmark run clearly.

Rewrite a check only when it asserts behavior that intentionally changed, the new behavior is documented, and equivalent or better coverage remains. Remove a check only when it is obsolete and the final summary explains why replacement coverage is sufficient or unnecessary.

If Vivado, RapidWright startup from the benchmark shell, or benchmark DCPs are unavailable, report a real environment blocker. Do not claim real-tool proof from skipped runs.

## Completion Criteria

You are done only when:

- `features/vivado_path_groups.py` is implemented,
- generated `group_path` Tcl is produced from canonical selectors,
- Vivado creates and validates temporary groups with `get_path_groups` and `report_timing -group`,
- benchmark writes real `vivado_path_group_validation.json`,
- benchmark updates the snapshot with `selector.generated_group_path_tcl`,
- generated groups are reset or checkpoint state is reloaded to avoid accumulation,
- changes are limited to files required for this prompt or extra edits are justified,
- compile check passes,
- feature extraction benchmark has run or a real environment blocker is documented,
- artifact contents are inspected against the invariants above,
- relevant context from `context.md` has been respected,
- Vivado API behavior used by the implementation has been verified and sources are named in the final summary,
- no synthetic group-path validation is present,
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
