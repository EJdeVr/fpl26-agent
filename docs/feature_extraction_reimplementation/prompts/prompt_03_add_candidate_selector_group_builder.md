Prompt 3

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add Candidate Selector + Group Builder

Implement Prompt 3 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add deterministic candidate selectors and a timing-only candidate path group builder.

This seam depends on Prompt 0, Prompt 1, and Prompt 2. If `src/fpl26_agent/features/contracts.py`, `src/fpl26_agent/features/vivado_timing.py`, or `tools/feature_extraction/feature_extraction_benchmark.py` is missing, stop and report that the prerequisite prompts are incomplete instead of creating a parallel contract, parser, or benchmark path.

Do not run the full recipe portfolio benchmark. Do not run the full unit test suite. Do not inspect existing test suites. Use compile checks and the feature extraction benchmark artifact as proof.

## What This Seam Is For

Prompt 2 produced `vivado_critical_paths.json`: a bounded top-M setup timing-path export from Vivado for the target clock. Prompt 3 converts those path records into deterministic candidate path groups.

After this seam:

- `src/fpl26_agent/features/candidate_groups.py` builds exact source-to-endpoint candidate groups from the Vivado path export.
- Candidate group IDs are stable hashes of canonical selector JSON, not rank-based names.
- `tools/feature_extraction/feature_extraction_benchmark.py` writes a real timing-only `candidate_path_group_snapshot.json`.
- The snapshot names the group containing the current absolute worst setup path as `current_most_critical_group_id`.
- The emitted `candidate_path_groups` list is ordered by current criticality.

Do not implement Vivado selector validation, hold queries, generated `group_path` creation, RapidWright mapping/enrichment, global context, cross-group context, derived evidence flags, branch splitting, or physopt integration. Those belong to later prompts.

## Relevant Context

From `context.md`, preserve these requirements:

- A candidate path group is a deterministic, bounded set of setup timing paths in the target clock that share an exact canonical selector.
- A candidate path group is not simply Vivado's original clock path group.
- Initial grouping is exact source-to-endpoint:
  - `target_clock`
  - `timing_startpoint_pin`
  - `first_data_source_pin`
  - `timing_endpoint_pin` as a single-item `timing_endpoint_pins` list
- Do not group by module prefix, fuzzy hierarchy, whole clock group, or broad wildcard.
- Keep `timing_startpoint_pin` distinct from `first_data_source_pin`.
- Keep `timing_endpoint_pins` distinct from any later physical `capture_data_pin`.
- Initial `group_kind` is `exact_source_to_endpoint`.
- `selector_policy` is `setup_same_clock_exact_pins`.
- `candidate_group_id = "pg_" + sha256(canonical_selector_json)[0:10]`.
- `generated_vivado_path_group_name = candidate_group_id`.
- Include `canonical_selector_json_sha256_prefix` in the emitted selector so downstream artifacts can audit the stable ID derivation.
- The selector hash input must not include criticality rank, timing values, generated Tcl, validation data, or benchmark metadata.
- Emit top-K candidate groups in current criticality order.
- Rank groups by `worst_slack_ns`, then local TNS, then number of failing paths.
- Mark the group containing rank-1 global worst path with `contains_current_absolute_worst_path: true`.
- Set top-level `current_most_critical_group_id` to that group's stable ID.
- Do not use `anchor_candidate_group` or `related_candidate_groups`.
- Do not send all-vs-all cross-group context in this prompt.
- Use `net_delay_percent`, not `route_delay_percent`.
- Do not emit root-cause labels, recommended actions, action scores, congestion fields, RapidWright physical fields, or old flat feature fields.

Timing in this prompt is based only on the bounded exported Vivado sample. Do not claim selector-local full path counts or local validation; Prompt 4 adds capped selector validation.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: working rules and scoped edits.
- `docs/feature_extraction_reimplementation/context.md`: candidate path group definition, candidate construction steps 2/5/6, snapshot structure, selector/timing field definitions, do/do-not list.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: item 3 only.
- `docs/feature_extraction_reimplementation/prompts/prompt_00_production_contracts.md`: selector contract and artifact names.
- `docs/feature_extraction_reimplementation/prompts/prompt_01_feature_extraction_benchmark_shell.md`: benchmark artifact writing assumptions.
- `docs/feature_extraction_reimplementation/prompts/prompt_02_replace_vivado_critical_path_export.md`: `vivado_critical_paths.json` contract.
- `src/fpl26_agent/features/contracts.py`: canonical selector JSON and stable ID helpers.
- `src/fpl26_agent/features/vivado_timing.py`: Vivado export dataclasses and JSON shape.
- `tools/feature_extraction/feature_extraction_benchmark.py`: where to write the real candidate snapshot.

Useful only if blocked:

- `schemas/candidate_path_group_snapshot.schema.json`
- `schemas/candidate_path_selector.schema.json`
- `src/fpl26_agent/utils/json_io.py`

Limit edits to the files named in the implementation section unless a small supporting edit is clearly necessary.

## Documentation and API Checks

This prompt mostly uses Python data modeling and deterministic JSON. There is no new Vivado or RapidWright tool API to call here beyond consuming the Prompt 2 export and running the existing benchmark.

Before coding, verify:

- the current local schema files from Prompt 0 allow a timing-only candidate snapshot,
- `features/contracts.py` canonicalizes selector JSON deterministically and uses finite JSON,
- `features/vivado_timing.py` provides enough fields for grouping.

You may use local API refs, official documentation, upstream source references, or internet sources if a serialization, JSON schema, or hashing behavior is unclear. Do not rely on memory for external APIs or file formats, but do not browse broadly when the local code already defines the needed contract.

## Implementation

Create or edit:

- `src/fpl26_agent/features/candidate_groups.py`
- `src/fpl26_agent/features/contracts.py` only if Prompt 1's selector helpers need a small extension
- `schemas/candidate_path_group_snapshot.schema.json` only if it is too narrow for the timing-only snapshot
- `tools/feature_extraction/feature_extraction_benchmark.py`
- `docs/benchmarking.md`, `docs/testing.md`, or `docs/artifacts.md` only if they need a concise note about real `candidate_path_group_snapshot.json`

### Candidate Group Builder

Add a production module, preferably `src/fpl26_agent/features/candidate_groups.py`.

It should expose a pure function like:

```python
build_candidate_path_group_snapshot(
    vivado_export,
    *,
    iteration: int,
    top_k: int,
) -> dict[str, object]
```

Exact signature can differ, but the data flow must be:

`VivadoCriticalPathExport` or its JSON dictionary -> exact selectors -> grouped timing aggregates -> top-K snapshot JSON.

Selector construction:

- `selector_schema_version`: `candidate_path_selector_v1`
- `target_clock`: from the Vivado export
- `group_kind`: `exact_source_to_endpoint`
- `timing_startpoint_pin`: from the path record
- `first_data_source_pin`: from the path record
- `through_data_pins`: empty list
- `timing_endpoint_pins`: single-item list containing the path `timing_endpoint_pin`
- `selector_policy`: `setup_same_clock_exact_pins`
- `canonical_selector_json_sha256_prefix`: the same hash prefix used in `candidate_group_id`, without the `pg_` prefix

If a path has no `first_data_source_pin`, do not invent a fake source. Either exclude the path with an explicit diagnostic in the benchmark artifact or use a documented fallback to `timing_startpoint_pin` only if the existing Prompt 2 export contract already defines that fallback. The behavior must be deterministic and visible.

Group paths by canonical selector JSON, not by rank, module prefix, hierarchy string, original clock group alone, or broad clock group.

For each group, compute timing aggregates from the exported sample paths in the group:

- `path_count`
- `worst_slack_ns`
- `median_slack_ns`
- `tns_ns`: sum of negative slacks in the group sample
- `requirement_ns`: use a deterministic representative value or aggregate
- `datapath_delay_ns.median` and `.max`
- `net_delay_ns.median` and `.max`
- `logic_delay_ns.median` and `.max`
- `net_delay_percent.median` and `.max`
- `logic_delay_percent.median` and `.max`
- `logic_levels.median` and `.max`
- optional setup skew/clock fields only if present in the export

Make the source explicit, for example:

```json
"timing": {
  "source": "Vivado critical path export",
  "sample_scope": "top_setup_paths_export_only",
  ...
}
```

Do not include selector validation fields as real data. Prompt 4 owns validation. If the schema or snapshot shape needs a placeholder, use an explicit unavailable status such as `{"collected": false, "reason": "selector_validation_not_implemented_yet"}`.

Rank candidate groups:

1. Most negative `worst_slack_ns` first.
2. More negative local sample `tns_ns` first.
3. Higher failing path count first.
4. Stable deterministic tie-breaker, such as `candidate_group_id`.

Build the snapshot:

```json
{
  "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
  "iteration": 0,
  "target_clock": "clk_fpl26contest",
  "current_most_critical_group_id": "pg_...",
  "candidate_path_groups": [],
  "cross_group_context": {
    "reference_group_id": "pg_...",
    "definition": "Cross-group context is not computed until the cross-group prompt.",
    "relationships": []
  }
}
```

Each candidate group should include timing-only fields that are real now:

- `candidate_group_id`
- `generated_vivado_path_group_name`
- `original_vivado_clock_group`
- `current_rank`
- `contains_current_absolute_worst_path`
- `selector`
- `timing`

Leave RapidWright-derived or later-prompt fields absent or explicitly unavailable. Do not fabricate empty geometry as if it were computed.

### Benchmark Hook

Update `tools/feature_extraction/feature_extraction_benchmark.py`:

- Add `--top-k-candidate-groups`, default small value such as `5`.
- After writing real `vivado_critical_paths.json`, build the timing-only snapshot.
- Write real `candidate_path_group_snapshot.json`.
- Update `final_feature_extraction.json` so this artifact is marked `ok` with `top_k`, emitted group count, and `current_most_critical_group_id`.
- Keep `selector_validation.json`, `vivado_path_group_validation.json`, `global_context.json`, `rapidwright_mapping_report.json`, and `rapidwright_enrichment.json` as non-synthetic not-yet-available records.

## Validation

Do not run pytest. Do not run the recipe portfolio benchmark.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Then run the feature extraction benchmark on one or both small DCPs:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5
```

If the default benchmark root is wrong, add `--benchmarks-root <path>`.

Inspect `candidate_path_group_snapshot.json`. Passing behavior:

- JSON is finite and parseable.
- `schema_version == "llm_physopt_candidate_path_group_snapshot_v2"`.
- `target_clock` matches `vivado_critical_paths.json`.
- `candidate_path_groups` is non-empty when `vivado_critical_paths.json.paths` is non-empty.
- Groups are ordered by current criticality.
- `current_most_critical_group_id` is the stable ID of the group containing the rank-1 Vivado path.
- Exactly one emitted group has `contains_current_absolute_worst_path: true`.
- Every `candidate_group_id` starts with `pg_` and is derived from canonical selector JSON, not rank.
- Running the builder twice on the same `vivado_critical_paths.json` produces identical group IDs and ordering.
- Selectors use `exact_source_to_endpoint`, empty `through_data_pins`, and single endpoint lists.
- Selectors include `canonical_selector_json_sha256_prefix`, and it matches the suffix of `candidate_group_id`.
- No group is created from module prefix, fuzzy hierarchy, or whole clock group alone.
- Timing aggregates are finite and match the exported path sample.
- `cross_group_context.relationships` is empty or explicitly not computed.
- No RapidWright geometry, route branches, selector validation, group_path validation, root-cause labels, action recommendations, or old flat feature fields appear as real data.

A regression is any breakage in Prompt 1/2 artifact contracts, direct benchmark invocation, stable selector hashing, or old runtime importability that is caused by this prompt and not explained.

## Failure Rules

Do not hide missing source pins, malformed exports, or grouping failures by writing fake groups. If the Vivado export is empty, write a valid empty snapshot with a clear diagnostic only if the benchmark can explain why no paths were returned. If prerequisite Prompt 1/2 artifacts are missing, stop and report that prerequisite instead of patching around it.

Do not delete or weaken checks just to pass. Rewrite a check only when it asserts behavior that intentionally changed, the new behavior is documented, and equivalent or better coverage remains. Remove a check only when it is obsolete and the final summary explains why replacement coverage is sufficient or unnecessary.

## Completion Criteria

You are done only when:

- candidate group builder is implemented,
- benchmark writes real timing-only `candidate_path_group_snapshot.json`,
- changes are limited to the files needed for this prompt or extra edits are justified,
- compile check passes,
- feature extraction benchmark has run or a real environment blocker is documented,
- artifact contents are inspected,
- relevant context from `context.md` has been respected,
- any external API/tool behavior used is verified,
- group IDs are deterministic and rank-independent,
- no synthetic candidate groups are present,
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
