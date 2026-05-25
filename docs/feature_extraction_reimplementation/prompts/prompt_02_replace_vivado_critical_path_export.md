Prompt 2

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Replace Vivado Critical-Path Export

Implement Prompt 2 from `docs/feature_extraction_reimplementation/implementation_plan.md`: replace/add the real Vivado critical-path export. This seam depends on Prompt 0 and Prompt 1. If `src/fpl26_agent/features/contracts.py` or `tools/feature_extraction/feature_extraction_benchmark.py` is missing, stop and report that prerequisite prompt work is incomplete instead of creating a parallel path.

Do not run the full recipe portfolio benchmark. Do not run the full unit test suite. Do not inspect existing test suites. Use compile checks and the feature extraction benchmark artifact as proof.

## What This Seam Is For

Vivado owns timing truth. This seam makes the benchmark write real `vivado_critical_paths.json` from `get_timing_paths` for the target clock.

Relevant context rules from `context.md`:

- Vivado owns critical path discovery, setup timing values, path delay fields, logic levels, endpoint/startpoint identities, and original Vivado path group.
- RapidWright must not decide what is critical and must not provide timing truth in this seam.
- Export the bounded top-M setup sample for the target clock; do not export a diverse/family-sampled path set.
- Keep `timing_startpoint_pin` separate from `first_data_source_pin`.
- Keep `timing_endpoint_pin` separate from `capture_data_pin`.
- Use `net_delay_percent`, not `route_delay_percent`.
- Do not emit candidate group IDs, root-cause labels, action recommendations, or RapidWright physical fields in `vivado_critical_paths.json`.
- Downstream prompts rely on ordered pins/cells/nets and branch source/sink pins for deterministic grouping and later RapidWright mapping.

After this seam:

- `tcl/feature_extraction.tcl` exports top-M setup timing paths.
- `src/fpl26_agent/features/vivado_timing.py` parses and serializes that export.
- `tools/feature_extraction/feature_extraction_benchmark.py` runs the exporter and writes real `vivado_critical_paths.json`.

Do not implement candidate grouping, selector validation, generated path groups, global context, RapidWright enrichment, congestion, evidence flags, or physopt integration.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: working rules and Vivado/RapidWright authority split.
- `docs/feature_extraction_reimplementation/context.md`: "Authority split", "Candidate group construction algorithm / Step 1", timing field definitions, and do/do-not list.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: item 2 only.
- `docs/feature_extraction_reimplementation/prompts/prompt_00_production_contracts.md`: artifact contract and schema assumptions.
- `docs/feature_extraction_reimplementation/prompts/prompt_01_feature_extraction_benchmark_shell.md`: benchmark assumptions.
- `tcl/contest_clock.tcl`: only helper procs for escaping/object-name joins/branch records and the existing timing-path emit pattern. Do not reuse its diverse-path selection flow.
- `src/fpl26_agent/metrics/contest_clock.py`: only parser helpers and branch-array validation patterns.
- `src/fpl26_agent/sessions/vivado_session.py`: `run_tcl`, `tcl_word`, and existing query wrapper style.
- `tools/feature_extraction/feature_extraction_benchmark.py`: where to call the new exporter.
- `src/fpl26_agent/features/contracts.py`: artifact constants and finite JSON helpers from Prompt 0.

Useful only if blocked:

- `src/fpl26_agent/utils/json_io.py`
- `src/fpl26_agent/config.py`

Limit edits to the files named in the implementation section unless a small supporting edit is clearly necessary.

## API Checks

Before coding, verify the Vivado timing behavior this seam relies on. Use local docs first, and use the internet when useful to confirm tool behavior. Do not rely on memory for Vivado timing APIs or path properties.

Suggested targets:

- Local: `docs/api_refs/vivado/timing_reports.md`
- Local: `docs/api_refs/vivado/method_cards/timing_path_export.md`
- Official AMD `get_timing_paths` docs if local docs are insufficient.
- Official AMD `TIMING_PATH` property docs if local docs are insufficient.

Check specifically:

- `get_timing_paths` supports `-group`, `-setup`, `-max_paths`, and `-nworst`.
- `-setup` is setup/max-delay analysis.
- `TIMING_PATH` properties include the timing fields you plan to read.
- `DATAPATH_NET_DELAY` and `DATAPATH_LOGIC_DELAY` are available in the installed Vivado before relying on them. Existing Tcl uses them, but this prompt still requires verifying them in the real tool. If unavailable, fail with a clear diagnostic rather than fabricating delay splits.

## Implementation

Create or edit:

- `tcl/feature_extraction.tcl`
- `src/fpl26_agent/features/vivado_timing.py`
- `src/fpl26_agent/sessions/vivado_session.py` only if a small wrapper method keeps call sites clean
- `tools/feature_extraction/feature_extraction_benchmark.py`
- `docs/benchmarking.md`, `docs/testing.md`, or `docs/artifacts.md` only if they need a concise note about real `vivado_critical_paths.json`

### Tcl Exporter

Add production Tcl procs in `tcl/feature_extraction.tcl`. Use production names, not benchmark-specific names.

Primary query:

```tcl
set paths [get_timing_paths \
    -group $target_clock \
    -setup \
    -max_paths $max_paths \
    -nworst $nworst]
```

If real Vivado proves `-group $target_clock` is not valid for a contest DCP, do not silently switch behavior. Either fail clearly, or use a documented same-clock fallback only if you verify it is equivalent for that DCP and record the fallback in the artifact's `query.mode`.

Emit deterministic machine-readable records, not human `report_timing` text. Suggested record names:

- `FPL26_FEATURE_TIMING_EXPORT`
- `FPL26_FEATURE_TIMING_PATH`
- `FPL26_FEATURE_TIMING_ERROR`

Path fields to export:

- `path_rank`
- `slack_ns`
- `requirement_ns`
- `datapath_delay_ns`
- `net_delay_ns`
- `logic_delay_ns`
- `net_delay_percent`
- `logic_delay_percent`
- `logic_levels`
- `original_vivado_clock_group`
- `timing_startpoint_pin`
- `timing_endpoint_pin`
- `startpoint_clock`, if available
- `endpoint_clock`, if available
- `setup_clock_skew_ns`, if available
- `clock_uncertainty_ns`, if available
- `clock_pessimism_ns`, if available
- `ordered_pins`
- `ordered_cells`
- `ordered_nets`
- `net_source_pins`
- `net_sink_pins`
- `first_data_source_pin`
- `capture_data_pin`

Keep the names semantically distinct:

- `timing_startpoint_pin` is the Vivado timing path startpoint.
- `first_data_source_pin` is the first physical/data branch source pin for later RapidWright route geometry.
- `timing_endpoint_pin` is the Vivado timing endpoint.
- `capture_data_pin` is the final physical/data branch sink pin when branch records exist.

Do not call the old diverse-path selection logic. Export the bounded current Vivado critical sample.

### Python Parser and Entry Point

Create `src/fpl26_agent/features/vivado_timing.py`.

Include:

- `VivadoCriticalPathRecord`
- `VivadoCriticalPathExport`
- parser for the Tcl records
- JSON serialization helpers
- `export_vivado_critical_paths(vivado_session, target_clock, max_paths=200, nworst=10)` or equivalent

Recommended `vivado_critical_paths.json` shape:

```json
{
  "vivado_path_export_schema": "vivado_critical_paths_v1",
  "source": "Vivado get_timing_paths",
  "target_clock": "clk_fpl26contest",
  "query": {
    "mode": "group",
    "setup": true,
    "max_paths_requested": 200,
    "nworst_requested": 10,
    "queried_path_count": 0
  },
  "paths": []
}
```

Parser requirements:

- Reject missing header or error records.
- Reject non-finite numbers.
- Preserve path order.
- Ensure `ordered_nets`, `net_source_pins`, and `net_sink_pins` align by index.
- Decode Tcl-escaped names into normal JSON strings.
- Verify or compute delay percentages with a small tolerance.
- Keep optional unavailable fields as explicit `null` or diagnostics, not fake values.

### Benchmark Hook

Update `tools/feature_extraction/feature_extraction_benchmark.py`:

- Add `--max-paths` default `200`.
- Add `--nworst` default `10`.
- After Vivado opens the official checkpoint, call the new exporter.
- Write real `vivado_critical_paths.json`.
- Update `final_feature_extraction.json` to mark the artifact as real/ok with path count and worst slack.
- Keep later artifacts as non-synthetic "not available yet" records.

## Validation

Do not run pytest. Do not run the recipe portfolio benchmark.

Run:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Then run the feature extraction benchmark on one or both small DCPs:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10
```

If the default benchmark root is wrong, add `--benchmarks-root <path>`.

Inspect `vivado_critical_paths.json`. Passing behavior:

- JSON is finite and parseable.
- `vivado_path_export_schema == "vivado_critical_paths_v1"`.
- `source == "Vivado get_timing_paths"`.
- `query.max_paths_requested` and `query.nworst_requested` match the CLI/defaults.
- `query.queried_path_count == len(paths)`.
- `paths` is non-empty for normal routed contest DCPs.
- `paths[0].path_rank == 1`.
- Path order follows current Vivado criticality order.
- Timing numbers are finite.
- `net_delay_percent` and `logic_delay_percent` are present and sensible when datapath delay is positive.
- `ordered_pins` and `ordered_cells` are present.
- `ordered_nets`, `net_source_pins`, and `net_sink_pins` align.
- `first_data_source_pin` and `capture_data_pin` are populated when branch records exist.
- No candidate group IDs, root-cause labels, action recommendations, RapidWright geometry, or old pathology fields appear.

## Failure Rules

Do not hide Vivado export failures by writing fake path records. If Vivado, Java/RapidWright, or DCPs are unavailable, report an environment blocker. If a TIMING_PATH property is unavailable, either use a verified explicit fallback or fail with a clear diagnostic.

Do not delete or weaken checks just to pass. Rewrite a check only when it asserts behavior that intentionally changed, the new behavior is documented, and equivalent or better coverage remains. Remove a check only when it is obsolete and the final summary explains why replacement coverage is sufficient or unnecessary.

## Completion Criteria

You are done only when:

- Tcl exporter is implemented,
- Python parser/export entry point is implemented,
- benchmark writes real `vivado_critical_paths.json`,
- changes are limited to the files needed for this prompt or extra edits are justified,
- compile check passes,
- feature extraction benchmark has run or a real environment blocker is documented,
- artifact contents are inspected,
- relevant context from `context.md` has been respected,
- API docs checked are named in the final summary,
- no synthetic timing paths are present,
- no unrelated later-seam functionality is introduced,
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
