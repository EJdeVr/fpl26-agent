Prompt 3

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Bound Vivado Branch-Pair Extraction

Implement scale-opt Prompt 3 from `docs/feature_extraction_reimplementation/scale_opt_context.md`: bound the expensive branch extraction work inside Vivado timing-path export so long paths do not scan every adjacent pin pair or repeatedly query segmented nets without limit.

This prompt is about the scale issue:

```text
High: Branch extraction scans every adjacent pin pair and may query segmented nets repeatedly.
feature_extraction.tcl walks adjacent pins, while feature_extraction.tcl uses get_nets -segments.
Long paths and large routed nets can make this path expensive.
Fix: add a branch-pair budget, skip segment fallback after a small budget,
and prefer bounded selector anchors over full-path adjacency scans.
```

The key rule for all scale-opt work applies here: if anything is truncated, capped, skipped, source-limited, budget-limited, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot so the LLM can know the evidence was bounded. Do not make budget-limited branch evidence look complete.

This prompt assumes scale-opt Prompt 1 and Prompt 2 are complete:

- Prompt 1: user-facing feature extraction limits have production hard maximums or explicit clamp diagnostics.
- Prompt 2: bulky ordered Vivado timing-path object export has per-path cap/source-limit metadata visible in final feature evidence.

If those source-limit plumbing pieces are missing, stop and report the prerequisite gap instead of creating a parallel metadata family. Do not reintroduce old flat feature fields or build a benchmark-only workaround.

## What This Prompt Is For

The current Vivado critical-path export finds route branch records by deriving all pins on a timing path, then scanning adjacent pin pairs:

- `fpl26_feature_branch_records_for_path {pins}` loops over every adjacent pair in the full ordered pin collection.
- For each inter-cell pair, it orients the pair using pin directions.
- `fpl26_feature_branch_net_for_pair` first tries immediate `get_nets -quiet -of_objects`.
- If immediate net lookup is ambiguous or absent, it falls back to `get_nets -segments -quiet -of_objects` on both pins.
- The resulting branch records feed `ordered_nets`, `net_source_pins`, `net_sink_pins`, `first_data_source_pin`, and `capture_data_pin`.

Even if later prompts cap what is emitted, this path can still spend too much time discovering branch records before emission. Deep logic, long paths, and segmented/high-fanout routed nets can multiply Vivado object queries and Tcl work.

After this prompt:

- Branch-pair scanning has a deterministic per-path budget.
- Segment fallback has a deterministic per-path budget.
- Selector-critical branch anchors are found through bounded head/tail anchor searches rather than requiring a full adjacency scan.
- Branch records are emitted only from branch pairs actually scanned and resolved within budget.
- Skipped branch pairs and skipped segment fallback attempts are recorded with explicit counts, limits, and reasons.
- `ordered_nets`, `net_source_pins`, and `net_sink_pins` remain aligned.
- Candidate grouping, branch splitting, RapidWright mapping, and final feature evidence know when branch evidence is budget-limited.
- Budget-limited branch extraction is visible in `vivado_critical_paths.json`, `candidate_path_group_snapshot.json`, `final_feature_extraction.json`, and benchmark summaries/logs.

Do not implement the adjacent scale-opt prompts here:

- Do not add broad user-facing hard maximums; that belongs to Prompt 1.
- Do not cap ordered pins/cells/nets as a general object payload seam; that belongs to Prompt 2.
- Do not cap RapidWright per-group payloads before Java; that belongs to Prompt 4.
- Do not change Java route-branch candidate ranking or route traversal; that belongs to Prompts 5 and 6.
- Do not cap hot-net sink scans or cache route pressure; those belong to later prompts.
- Do not implement shared caches, parallel workers, physopt changes, planner changes, root-cause labels, action scores, or recommended actions.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, schema/config discipline, benchmark expectations, and code hygiene rules.
- `docs/feature_extraction_reimplementation/scale_opt_context.md`: Prompt 3 boundary and adjacent out-of-scope scale risks.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: original Prompts 2, 3, 7, 9, 12, and 15 only to understand branch evidence downstream use.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, candidate group contracts, Vivado/RapidWright authority split, branch splitting expectations, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/scale_opts/prompt_01_bound_feature_extraction_user_limits.md`: prior hard-limit policy and LLM-visible limit metadata expectations.
- `docs/feature_extraction_reimplementation/prompts/scale_opts/prompt_02_bound_vivado_timing_path_object_export.md`: prior per-path ordered-object cap/source-limit metadata expectations.
- `docs/api_refs/vivado/timing_reports.md`: local guidance for timing-path object queries and stable Tcl-generated rows.
- `docs/api_refs/vivado/method_cards/timing_path_export.md`: local timing-path export contract and caveats.

Inspect these implementation files:

- `tcl/feature_extraction.tcl`: `fpl26_feature_net_name_candidates_for_pin`, `fpl26_feature_branch_net_for_pair`, `fpl26_feature_branch_records_for_path`, `fpl26_feature_first_branch_source_pin_name`, `fpl26_feature_last_branch_sink_pin_name`, and `fpl26_feature_timing_path_fields`.
- `src/fpl26_agent/features/vivado_timing.py`: `VivadoCriticalPathRecord`, Tcl export invocation, timing path parsing, aligned branch array validation, and serialization.
- `src/fpl26_agent/features/extraction.py`: `FeatureEvidenceExtractionConfig`, config coercion, `to_dict`, and the production extraction orchestration.
- `src/fpl26_agent/features/candidate_groups.py`: selector matching, branch splitting, anchor candidate selection from route branches and exported sink pins, and source-limit diagnostics.
- `src/fpl26_agent/features/rapidwright_mapping.py`: mapping payload construction and `_route_branch_observations(...)` from `ordered_nets`, `net_source_pins`, and `net_sink_pins`.
- `schemas/candidate_path_group_snapshot.schema.json`: if adding or tightening explicit LLM-visible source-limit fields.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark CLI, artifact writing, producer-status summaries, and verification helpers.
- `tools/feature_extraction/README.md`: current focused benchmark command and artifact family.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/features/contracts.py`: artifact filenames if a diagnostics artifact is truly needed.
- `src/fpl26_agent/config.py`: runtime config only if new budgets must be project-configurable beyond the production extractor config.
- `src/fpl26_agent/runtime/measurement.py`: only to confirm runtime uses the same production extractor and final snapshot.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

Do not rely on memory for Vivado Tcl behavior. Use local docs first. If local docs do not answer a behavior question, use installed Vivado `help`, official AMD docs, or authoritative online references.

Before implementation, verify:

- Whether the current use of `get_pins -of_objects $path` preserves the path ordering needed for branch-pair scans.
- The semantics and cost implications of `get_nets -segments -of_objects $pin`.
- Whether immediate `get_nets -of_objects $pin` is sufficient for most branch records.
- How to safely skip or mark unresolved branch pairs without corrupting timing-path export records.

Relevant local docs:

- `docs/api_refs/vivado/timing_reports.md`
- `docs/api_refs/vivado/method_cards/timing_path_export.md`
- `docs/api_refs/vivado/session_and_checkpointing.md`

Relevant external docs, if needed:

- AMD Vivado Tcl Command Reference for `get_timing_paths`
- AMD Vivado Tcl Command Reference for `get_pins`
- AMD Vivado Tcl Command Reference for `get_nets`, especially `-segments`
- AMD Vivado Tcl Command Reference for timing path object properties

## Required Behavior

### 1. Add Branch Extraction Budgets

Add production budgets for the branch extraction work done per exported Vivado timing path. Use concept names, not implementation sequencing names. Reasonable names include:

- `timing_path_branch_pair_scan_limit`
- `timing_path_segment_fallback_limit`
- `timing_path_anchor_search_limit`

The exact names can follow local conventions, but the concepts must be explicit:

- A limit on how many inter-cell adjacent pin pairs are inspected for emitted branch records.
- A limit on how many pairs or pin lookups are allowed to use `get_nets -segments` fallback per path.
- A bounded way to find selector-critical first and last branch anchors without scanning every pair when the path is long.

Validate budgets as positive integers or non-negative integers as appropriate. For example, segment fallback budget may reasonably allow `0` to prove fallback skipping behavior. Enforce Prompt 1 hard maximums if they are already implemented.

### 2. Preserve Selector-Critical Anchors With Bounded Work

Do not make parent source-to-endpoint candidate groups depend on a full path branch scan.

Preserve these fields whenever Vivado can derive them within bounded work:

- `timing_startpoint_pin`
- `timing_endpoint_pin`
- `first_data_source_pin`
- `capture_data_pin`
- `original_vivado_clock_group`
- timing delay fields and logic-level fields

Prefer bounded anchor searches:

- Search from the path head only until the first inter-cell data branch needed for `first_data_source_pin`, up to a configured head/anchor limit.
- Search from the path tail only until the last inter-cell data branch needed for `capture_data_pin`, up to a configured tail/anchor limit.
- Record `anchor_search_limited` or equivalent if the head/tail search limit is exhausted.

If an anchor cannot be found within budget, preserve a `null` or unavailable value only with explicit status/reason diagnostics. Do not turn unavailable anchor evidence into a misleading empty success.

### 3. Bound Segment Fallback

Immediate net lookup should remain the cheap first path. Segment fallback should be used only while the per-path segment fallback budget remains available.

When the segment fallback budget is exhausted:

- Do not call `get_nets -segments` for additional branch pairs.
- Do not fabricate a net name.
- Either omit the unresolved branch from emitted branch arrays or emit a separate bounded diagnostic, but keep `ordered_nets`, `net_source_pins`, and `net_sink_pins` aligned.
- Record the skipped fallback count, unresolved branch-pair count, and reason.

Differentiate these cases:

- `resolved_immediate`: branch net resolved without segment fallback.
- `resolved_with_segments`: branch net resolved using segment fallback within budget.
- `segment_fallback_skipped_budget`: branch could not be resolved because fallback budget was exhausted.
- `unresolved_no_common_net`: branch could not be resolved even after allowed lookup.
- true malformed ambiguity or Tcl errors that should still fail loudly.

Use local naming conventions, but the status distinction must be visible in diagnostics and final evidence.

### 4. Emit Branch Extraction Diagnostics

Each path in `vivado_critical_paths.json` must include structured branch extraction budget metadata. A reasonable shape is:

```json
"branch_extraction": {
  "source": "Vivado timing path adjacent pin pairs",
  "branch_pair_scan_limit": 64,
  "candidate_inter_cell_pair_count": 143,
  "branch_pairs_scanned": 64,
  "branch_pairs_skipped_by_budget": 79,
  "segment_fallback_limit": 8,
  "segment_fallback_attempted_count": 8,
  "segment_fallback_skipped_by_budget": 12,
  "resolved_immediate_count": 41,
  "resolved_with_segments_count": 7,
  "unresolved_branch_pair_count": 16,
  "source_limited": true,
  "status": "budget_limited"
}
```

The exact shape may differ, but it must answer:

- How many branch pairs existed or were considered, when known?
- How many branch pairs were scanned?
- How many branch pairs were skipped by budget?
- What was the segment fallback budget?
- How many segment fallbacks were attempted?
- How many were skipped due to budget?
- How many branch records were emitted?
- Is branch evidence complete or source-limited?
- Why is it incomplete, if incomplete?

Do not dump omitted branch names, full pin lists, full route tile lists, full PIP lists, full netlists, or all constraints.

### 5. Propagate Source-Limited Branch Evidence To Candidate Groups

The final LLM-facing candidate group evidence must expose when its Vivado branch evidence is budget-limited. Use an existing source-limit/evidence-limit object from Prompt 2 if present. Add branch extraction fields to it rather than inventing a parallel structure.

At group level, the LLM must be able to tell:

- whether any representative path had branch-pair budget limits,
- whether any representative path had segment fallback budget limits,
- how many representative paths were affected,
- whether route-branch observations are complete or source-limited,
- whether branch splitting decisions were constrained by budget-limited evidence.

Candidate groups must still retain their existing fields:

```json
{
  "candidate_group_id": "pg_...",
  "generated_vivado_path_group_name": "pg_...",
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

Do not remove or rename these fields.

### 6. Keep Branch Splitting Honest

Branch splitting may only use emitted and resolved branch evidence. If branch-pair budget or segment fallback budget prevents complete branch evidence, branch splitting must not treat omitted branch pairs as absent branches.

Required behavior:

- Through anchors can be selected only from resolved/emitted branch evidence or RapidWright evidence that exists.
- If a parent group looks broad but branch evidence is source-limited, record a diagnostic such as `branch_extraction_budget_limited` or `segment_fallback_budget_limited`.
- If branch splitting declines to split because evidence is incomplete, that reason must appear in `branch_splitting_report.json` and in the group-level LLM-facing source-limit metadata.
- Do not create synthetic through pins or selectors from unverified omitted branch pairs.

### 7. Keep RapidWright Mapping Honest

RapidWright mapping may use the emitted aligned branch arrays, but it must know they are a budgeted sample when branch extraction was limited.

Required behavior:

- `_route_branch_observations(...)` must continue to use only aligned emitted arrays.
- Mapping/enrichment diagnostics must indicate when route branch observations are source-limited by Vivado branch extraction budgets.
- Java enrichment must not be asked to interpret omitted branch pairs as negative evidence.

This prompt does not implement Prompt 4's per-group payload caps before Java. It only propagates branch extraction source-limit status so downstream consumers do not misinterpret the bounded Vivado branch evidence.

### 8. Make Budget Limits Visible In Benchmark Logs

The feature extraction benchmark must summarize branch extraction limits loudly enough that a reviewer cannot miss them. Update producer-status or summary helpers so the run summary records counts such as:

- paths with branch-pair scan budget reached,
- paths with segment fallback budget reached,
- total branch pairs skipped by budget,
- total segment fallbacks skipped by budget,
- candidate groups with source-limited branch evidence,
- configured budgets.

If the benchmark console output is compact, the generated summary JSON must still contain this information. Do not hide source limits only in a deep private artifact.

## Edge Cases To Handle

- A path with no inter-cell data branch remains valid but must say no branch records were available.
- A path with many adjacent pins but few inter-cell branches should count candidate pairs correctly.
- A path whose first data branch is near the head and last data branch is near the tail should preserve both anchors without scanning all middle pairs.
- A path that exhausts segment fallback budget should still emit branch records resolved by immediate lookup.
- `ordered_nets`, `net_source_pins`, and `net_sink_pins` must remain aligned no matter how many branch pairs are skipped.
- Ambiguous immediate nets and ambiguous segment nets should remain explicit failures or diagnostics according to existing correctness expectations; budget exhaustion must not hide a true malformed result.
- Tiny benchmark budgets used for verification must force budget-limited diagnostics without corrupting candidate group construction.

## Benchmark And Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite unless you add or update a focused test file and need to run that file. Do not inspect broad test suites.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Add or update narrow prompt-specific checks for:

- branch arrays remain aligned when branch-pair scanning is budget-limited,
- segment fallback budget exhaustion records diagnostics and does not call further segment lookup,
- selector-critical head/tail anchors are preserved when within anchor budget,
- parser rejects malformed branch extraction metadata,
- group-level source-limit metadata aggregates path-level branch budget limits,
- branch splitting records source-limited reasons and does not create anchors from omitted evidence,
- final feature snapshot exposes branch budget/source-limit metadata.

Run a small real feature extraction benchmark with intentionally tiny branch budgets to force source-limited branch evidence. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` only if the first input is unavailable or if you need a second small confirmation.

Use the existing benchmark CLI style. If the budget flags do not exist yet, add them and then run a command shaped like:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt03_branch_budget --compile-worker auto --max-paths 20 --nworst 5 --top-k-candidate-groups 3 --timing-path-branch-pair-scan-limit 4 --timing-path-segment-fallback-limit 0 --timing-path-anchor-search-limit 16
```

Also run a normal-budget small benchmark to confirm default behavior remains healthy:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt03_default_smoke --compile-worker auto
```

Inspect outputs, not just command exit codes. Passing behavior requires:

- `vivado_critical_paths.json` exists and contains per-path branch extraction budget metadata.
- The tiny-budget run shows at least one branch-pair or segment-fallback budget-limited path, unless the selected design genuinely has no path exceeding the tiny budgets. If not, use a smaller budget or a second small DCP.
- `ordered_nets`, `net_source_pins`, and `net_sink_pins` remain aligned in every path.
- `candidate_path_group_snapshot.json` contains group-level source-limit/evidence-limit metadata for branch extraction.
- `final_feature_extraction.json` contains the same LLM-visible metadata.
- `branch_splitting_report.json` records budget-limited reasons when branch evidence constrains split decisions.
- Candidate groups still have stable `pg_...` IDs.
- `current_most_critical_group_id` names an emitted group when candidates exist.
- Selector validation and Vivado path-group validation still run and remain source-backed.
- RapidWright mapping/enrichment does not crash on budget-limited branch evidence and records source-limit diagnostics where relevant.
- Benchmark summary or producer statuses include visible branch budget counts and configured budgets.
- No old flat fields are emitted as primary LLM-facing fields.

If real Vivado/RapidWright tools or DCPs are unavailable, report that as an environment blocker. Do not claim real-tool benchmark proof from dry runs, skipped runs, or synthetic mocks.

## Regression Examples

These are regressions:

- Tcl still scans every adjacent pin pair before applying any branch cap.
- Tcl still calls `get_nets -segments` without a per-path budget.
- Segment fallback budget exhaustion is indistinguishable from a resolved branch.
- A budget-limited branch list is emitted without count/limit metadata.
- Branch arrays drift in length.
- Candidate grouping treats omitted branch pairs as proof that branches do not exist.
- Branch splitting creates through anchors from omitted or unresolved branch pairs.
- RapidWright mapping silently treats budgeted branch observations as complete.
- Budget-limited evidence is visible only in private logs and not in `final_feature_extraction.json`.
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

Benchmark failures must be investigated. Do not ignore failures that affect branch budget enforcement, segment fallback behavior, selector construction, candidate group stability, RapidWright mapping, artifact writing, or LLM-facing source-limit visibility.

## Completion Criteria

You may finish only after:

- branch-pair extraction has a production per-path budget,
- segment fallback has a production per-path budget,
- selector-critical branch anchors are found through bounded work or explicit unavailable diagnostics,
- branch extraction budget metadata is emitted for timing paths,
- group-level branch source-limit metadata is present in the final LLM-facing feature snapshot,
- benchmark logs/summaries make branch budget limits and any budget exhaustion visible,
- branch splitting and RapidWright mapping do not present budget-limited branch evidence as complete,
- changes are limited to files required for this prompt,
- all relevant context from `scale_opt_context.md` has been respected,
- any Vivado API behavior used by the implementation has been verified against local docs or authoritative sources,
- focused compile checks pass,
- focused prompt-specific checks pass,
- the lightweight feature extraction benchmark passes with tiny budgets that demonstrate source-limited branch evidence,
- the lightweight feature extraction benchmark passes with default budgets,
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
