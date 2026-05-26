Prompt 2

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Bound Vivado Timing-Path Object Export

Implement scale-opt Prompt 2 from `docs/feature_extraction_reimplementation/scale_opt_context.md`: cap the per-path ordered Vivado object evidence exported by `tcl/feature_extraction.tcl`, record exact truncation/source-limit diagnostics, and surface those diagnostics in both benchmark logs/artifacts and the final evidence-first feature snapshot that the LLM sees.

This prompt is about the scale issue:

```text
High: Vivado timing export materializes full ordered pins/cells/nets per path.
feature_extraction.tcl collects get_pins/get_cells for every timing path and emits full ordered object lists.
Deep logic or long paths can produce very large Tcl output and Python objects.
Fix: cap ordered pins/cells/nets and branch records per path, record truncation counts, and only preserve fields needed by candidate grouping/enrichment.
```

The key rule for this prompt is transparency: if anything is truncated, capped, sampled, skipped, source-limited, or not fully computed, it must be obvious in benchmark logs and must also be present in the final feature evidence sent to the LLM. Do not make a capped list look complete.

This prompt depends on the evidence-first feature extraction flow from Prompts 0 through 17:

```text
Vivado timing export -> candidate groups -> selector validation -> Vivado group_path validation
-> RapidWright enrichment -> branch splitting -> cross-group context -> derived evidence flags
-> runtime feature snapshot -> physopt integration
```

If the production evidence extractor, candidate path groups, selector validation, group-path validation, RapidWright enrichment, runtime feature seam, and physopt candidate-group integration are missing, stop and report the prerequisite gap. Do not reintroduce old flat feature fields or build a benchmark-only workaround.

## What This Prompt Is For

The current Vivado critical-path export emits full ordered object lists for every selected setup timing path:

- Tcl gets all pins with `get_pins -quiet -of_objects $path`.
- Tcl gets all cells with `get_cells -quiet -of_objects $path`.
- Tcl derives branch records from adjacent pin pairs.
- Tcl emits full `ordered_pins`, `ordered_cells`, `ordered_nets`, `net_source_pins`, and `net_sink_pins`.
- Python parses these into `VivadoCriticalPathRecord`.
- Candidate grouping, branch splitting, and RapidWright mapping consume those lists as if they are complete.

This is risky for large designs, high-fanout paths, deep logic, or long routed paths because the Tcl output and Python objects can grow with full path length across many exported paths.

After this prompt:

- Per-path ordered pins are bounded by a production cap.
- Per-path ordered cells are bounded by a production cap.
- Per-path branch/net records are bounded by a production cap, keeping `ordered_nets`, `net_source_pins`, and `net_sink_pins` aligned.
- The export still preserves the selector-critical anchors needed by candidate grouping:
  - `timing_startpoint_pin`
  - `timing_endpoint_pin`
  - `first_data_source_pin`
  - `capture_data_pin`
  - emitted branch source/sink pins that are used as through anchors
- Every cap has explicit metadata:
  - configured limit
  - observed total count when known
  - emitted count
  - omitted count
  - `complete` or `truncated_by_cap`
  - sampling/truncation policy
  - reason/status if the total cannot be known cheaply
- That metadata appears in:
  - `vivado_critical_paths.json`
  - `candidate_path_group_snapshot.json`
  - `final_feature_extraction.json`
  - benchmark summary / producer-status logs
- Downstream code treats capped evidence as source-limited instead of silently assuming absence of omitted pins/cells/nets.
- Existing evidence-first contracts remain intact: Vivado remains timing authority, RapidWright remains physical evidence only, and the LLM receives evidence, not root-cause labels or action scores.

Do not implement the adjacent scale-opt prompts here:

- Do not implement the broad user-facing hard maximums for all config knobs unless a small local cap field is required for this prompt.
- Do not solve the deeper adjacent branch-pair scan problem beyond bounding the emitted branch records. Segment fallback budgets and branch-pair traversal redesign belong to the next scale seam.
- Do not implement RapidWright per-group payload caps, Java route-branch traversal caps, high-fanout sink scan caps, route-pressure caching, shared caches, or parallel extraction here.
- Do not change physopt action behavior.
- Do not introduce old flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, `net_delay_fraction_top20_mean`, or `logic_delay_fraction_top20_mean`.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, schema discipline, benchmark expectations, and code hygiene rules.
- `docs/feature_extraction_reimplementation/scale_opt_context.md`: scale-opt Prompt 2 boundary and adjacent out-of-scope scale risks.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: Prompt 2 for the original Vivado critical-path export contract, plus Prompts 3, 7, 12, 15, and 17 only to understand downstream dependencies.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first data model, candidate group semantics, Vivado/RapidWright authority split, and do/do-not list.
- `docs/api_refs/vivado/timing_reports.md`: local notes for `get_timing_paths`, `get_property`, `get_pins`, and stable timing-path export.
- `docs/api_refs/vivado/method_cards/timing_path_export.md`: local timing-path export contract and caveats.

Inspect these implementation files:

- `tcl/feature_extraction.tcl`: `fpl26_feature_timing_path_fields`, `fpl26_feature_branch_records_for_path`, `fpl26_feature_branch_net_for_pair`, and timing-path export record emission.
- `src/fpl26_agent/features/vivado_timing.py`: `VivadoCriticalPathRecord`, `VivadoCriticalPathExport`, Tcl record parsing, validation of aligned branch arrays, and serialization.
- `src/fpl26_agent/features/extraction.py`: `FeatureEvidenceExtractionConfig` and the production orchestrator that calls `export_vivado_critical_paths`.
- `src/fpl26_agent/features/candidate_groups.py`: selector matching, broad-group/branch-splitting logic, and consumers of `ordered_pins`, `ordered_cells`, `ordered_nets`, `net_source_pins`, and `net_sink_pins`.
- `src/fpl26_agent/features/rapidwright_mapping.py`: construction of the RapidWright worker payload from matching path records, route-branch observations, and validation of aligned net/source/sink arrays.
- `schemas/candidate_path_group_snapshot.schema.json`: candidate group schema shape if adding an explicit LLM-visible `evidence_limits` or `source_limitations` field.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark CLI, artifact writing, producer-status summaries, and verification helpers.
- `tools/feature_extraction/README.md`: current focused benchmark command and artifact family.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/features/contracts.py`: artifact filenames if a diagnostics artifact is truly needed.
- `src/fpl26_agent/config.py`: runtime feature-extraction config only if the new caps must be runtime-configurable.
- `src/fpl26_agent/runtime/measurement.py`: only to confirm runtime still uses the production extractor and gets the same final snapshot.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

Do not rely on memory for Vivado behavior. Use local docs first. If local docs do not answer a behavior question, use authoritative online documentation, installed Vivado `help`, or upstream references.

Verify before implementation:

- Whether `get_pins -of_objects $path` and `get_cells -of_objects $path` preserve a useful ordering for the current export.
- How expensive it is to obtain counts with the current Tcl object collections.
- Whether any Tcl command you use for bounded slicing changes timing-path semantics.
- That `get_timing_paths` remains the timing authority and RapidWright is not used to decide criticality.

Relevant local docs:

- `docs/api_refs/vivado/timing_reports.md`
- `docs/api_refs/vivado/method_cards/timing_path_export.md`

Relevant external docs, if needed:

- AMD Vivado Tcl Command Reference for `get_timing_paths`
- AMD Vivado Tcl Command Reference for `get_pins`, `get_cells`, and `get_nets`

## Required Behavior

### 1. Add Bounded Export Controls

Add production caps for per-path timing evidence. Use names that describe concepts, not implementation sequencing. Reasonable names include:

- `timing_path_max_ordered_pins`
- `timing_path_max_ordered_cells`
- `timing_path_max_branch_records`

Use existing config patterns. Defaults should be high enough that normal small benchmark behavior is not accidentally degraded, but finite enough to protect large paths. The benchmark must be able to override them with intentionally tiny values so truncation behavior is provable.

Validate the caps as positive integers. If Prompt 1 has already added broader hard maximum enforcement, integrate with that instead of adding a parallel validation family.

### 2. Preserve Selector-Critical Evidence

Do not truncate away fields required to construct stable selectors or validated Vivado path groups:

- `timing_startpoint_pin` remains the Vivado timing startpoint pin.
- `first_data_source_pin` remains distinct from `timing_startpoint_pin` and remains suitable for `group_path -from`.
- `timing_endpoint_pin` remains the path endpoint pin.
- `capture_data_pin` remains available when branch records exist.
- `ordered_nets`, `net_source_pins`, and `net_sink_pins` remain aligned arrays after any cap.

If a path has more branch records than the cap, emit a deterministic subset and explicitly mark the branch evidence as incomplete. Prefer a policy that keeps early selector-useful branch evidence and endpoint/capture evidence visible where practical. If preserving both head and tail requires a compact sample policy, record that policy explicitly.

Do not emit a through anchor or branch split candidate from evidence that was omitted. If downstream code cannot prove a through pin is present because the source path evidence was capped, it must record source-limited diagnostics rather than treating the omitted evidence as a negative fact.

### 3. Add Per-Path Limit Metadata

Each serialized path in `vivado_critical_paths.json` must include a structured object describing source limits. Use a name such as `evidence_limits` or `source_limitations`.

The object must include entries for at least:

- `ordered_pins`
- `ordered_cells`
- `branch_records`

Each entry must include:

- `limit`
- `observed_count` or `total_count` when known
- `emitted_count`
- `omitted_count` when known
- `complete` boolean
- `truncated_by_cap` boolean
- `policy`
- `reason` when not fully computed or when counts are unknown

Do not encode source-limited evidence as plain `false` without explanation. Missing source fields must be explicit in diagnostics and final artifacts.

### 4. Propagate Source Limits To Candidate Groups

The final LLM-facing `candidate_path_group_snapshot` must expose source-limit information for each emitted candidate group. This can be a compact group-level field such as:

```json
"evidence_limits": {
  "source": "Vivado timing path export",
  "paths_considered": 12,
  "paths_with_truncated_ordered_pins": 2,
  "paths_with_truncated_ordered_cells": 1,
  "paths_with_truncated_branch_records": 3,
  "max_observed_ordered_pin_count": 184,
  "max_observed_branch_record_count": 93,
  "source_limited": true,
  "notes": [
    "Some route branch evidence is a capped sample; omitted branches are not negative evidence."
  ]
}
```

Use the existing local schema style and field names that fit the codebase. The exact shape can differ, but the information must be present in `candidate_path_group_snapshot.json` and therefore in `final_feature_extraction.json`.

The LLM-facing snapshot must still contain:

- `global_context`
- `candidate_path_group_snapshot`
- stable `pg_...` candidate IDs
- `current_most_critical_group_id`
- per-group selector/timing/geometry/route/fanout/congestion/blocker/derived-flag evidence

Do not create `anchor_candidate_group` or `related_candidate_groups`.

### 5. Update Python Contracts And Parsers

Update `VivadoCriticalPathRecord` and its parser in `vivado_timing.py` so capped evidence is validated and serialized deterministically.

Validation must catch:

- invalid cap metadata
- negative counts
- `emitted_count` greater than the configured limit
- `ordered_nets`, `net_source_pins`, and `net_sink_pins` length drift
- branch records marked complete when `observed_count > emitted_count`
- non-finite numeric values in serialized output

Keep JSON deterministic and finite.

### 6. Update Downstream Consumers

Audit the direct consumers of timing-path ordered objects and make them source-limit aware:

- Candidate grouping may still use exact source-to-endpoint grouping and stable selector IDs.
- Branch splitting must not assume a capped branch list is complete.
- RapidWright mapping may send capped path evidence to Java, but must include source-limit metadata so mapping/enrichment diagnostics can report when geometry or branch evidence came from a capped sample.
- Route branch observations must be built only from emitted aligned branch records and must be marked as source-limited when branch records were capped.

Do not broaden this prompt into the separate RapidWright per-group payload cap seam. This prompt may pass through source-limit metadata to RapidWright mapping, but it should not redesign Java route traversal or whole-design pressure computation.

### 7. Make Truncation Visible In Benchmark Logs

The feature extraction benchmark must summarize source limits loudly enough that a reviewer cannot miss them. Update producer-status or summary helpers so the run summary records counts such as:

- paths with capped ordered pins
- paths with capped ordered cells
- paths with capped branch records
- candidate groups with source-limited Vivado path evidence
- configured caps

If the benchmark console output already prints a compact record, make sure the generated summary JSON contains the same information. Do not hide source limits only in a deep private artifact.

## Edge Cases To Handle

- A timing path with zero branch records should remain explicit and valid if no data branch could be derived.
- A path with many pins but few cells must cap each population independently.
- A path with branch records over cap must keep net/source/sink arrays aligned.
- A candidate group whose representative paths include both complete and truncated path evidence must be marked source-limited.
- If all paths for a group are source-limited, downstream route/branch/fanout evidence should remain present where available but include a clear source-limit note.
- Through-pin matching must not silently reject a path solely because a through pin may be in an omitted portion of capped evidence.
- Tiny benchmark caps used for verification should still allow at least the current most critical group to be built and validated, or fail with an actionable diagnostic explaining which required selector evidence was lost.

## Benchmark And Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite unless you add narrow tests and need to run that specific file. Do not inspect broad test suites.

Run a focused compile check:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Run a small real-tool feature extraction benchmark. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` only if the first input is unavailable or if you need a second small confirmation.

Use the existing benchmark CLI style. If the cap flags do not exist yet, add them and then run a command shaped like:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt02_vivado_path_caps --compile-worker auto --max-paths 20 --nworst 5 --top-k-candidate-groups 3 --timing-path-max-ordered-pins 12 --timing-path-max-ordered-cells 8 --timing-path-max-branch-records 6
```

If those tiny caps make the selected DCP unable to form a valid candidate group, do not weaken the implementation. Increase only the tiny cap values enough to preserve selector-critical anchors, and keep a second narrower parser/unit check or benchmark config that proves truncation metadata is generated.

Inspect outputs, not just command exit codes. Passing behavior requires:

- `vivado_critical_paths.json` exists and contains per-path source-limit metadata.
- At least one path in the tiny-cap smoke shows `truncated_by_cap: true`, unless the design genuinely has no path longer than the tiny limits; if not, use a smaller cap or a second DCP to prove truncation.
- `ordered_nets`, `net_source_pins`, and `net_sink_pins` remain aligned in every path.
- `candidate_path_group_snapshot.json` contains group-level source-limit/evidence-limit metadata.
- `final_feature_extraction.json` contains the same LLM-visible source-limit/evidence-limit metadata.
- Candidate groups still have stable `pg_...` IDs.
- `current_most_critical_group_id` names an emitted group when candidates exist.
- Selector validation and Vivado path-group validation still run and remain source-backed.
- Branch splitting does not create through anchors from omitted evidence.
- RapidWright mapping/enrichment does not crash on capped path evidence and records source-limit diagnostics where relevant.
- Benchmark summary or producer statuses include visible truncation/source-limit counts and configured caps.
- No old flat fields are emitted as primary LLM-facing fields.

Also run a normal-cap small benchmark to confirm the default path remains healthy:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt02_default_smoke --compile-worker auto
```

If real Vivado/RapidWright tools or DCPs are unavailable, report that as an environment blocker. Do not claim real-tool benchmark proof from dry runs or skipped runs.

## Regression Examples

These are regressions:

- Full ordered path object lists are still emitted without caps.
- A capped list is emitted without count/limit metadata.
- Capped branch records cause `ordered_nets`, `net_source_pins`, and `net_sink_pins` to drift in length.
- Candidate grouping treats omitted pins/nets as proof that evidence is absent.
- Branch splitting selects through anchors from omitted or unknown evidence.
- RapidWright mapping silently treats capped branch observations as complete.
- Truncation is visible only in private logs and not in `final_feature_extraction.json`.
- Benchmark summary says `status: succeeded` while source-limit metadata is missing or contradictory.
- The implementation introduces root-cause labels, action scores, recommended actions, or legacy flat feature fields.

## Handling Failing Checks Or Benchmark Failures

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

Benchmark failures must be investigated. Do not ignore failures that affect Vivado timing-path export, selector construction, candidate group stability, RapidWright mapping, source-limit visibility, or final snapshot schema compatibility.

## Completion Criteria

You may finish only after:

- per-path ordered pins/cells/branch records are bounded by production caps,
- cap/truncation/source-limit metadata is present in Vivado path artifacts,
- group-level source-limit metadata is present in the final LLM-facing feature snapshot,
- benchmark logs or summaries make truncation/source-limit counts visible,
- candidate grouping and branch splitting remain correct under capped evidence,
- RapidWright mapping/enrichment handles capped evidence without pretending it is complete,
- changes are limited to the files required for this prompt,
- all relevant context from `scale_opt_context.md` and feature extraction docs has been respected,
- any Vivado API behavior used by the implementation has been verified against local docs or authoritative sources,
- focused compile checks pass,
- the lightweight feature extraction benchmark passes with tiny caps that demonstrate truncation,
- the lightweight feature extraction benchmark passes with default caps,
- generated outputs have been inspected for the invariants above,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred to later scale-opt prompts.

## Implementation Guidance

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for this implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment leads when there is a clear conflict, ambiguity, or evidence from the codebase that this prompt is incomplete or slightly incorrect.

Before doing implementation work, check whether previous agents documented deviations here:

```text
docs/feature_extraction_reimplementation/implementation_deviations.md
```

If this file exists, read it and account for any relevant prior deviations. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in `implementation_deviations.md` before continuing with implementation work that depends on the deviation. The note should be short but specific: what changed or was not followed, why it was necessary, and what evidence supports the decision.

Implement everything explicitly requested in this prompt. Do not treat required behavior as optional or defer it unless this prompt explicitly marks it out of scope.
