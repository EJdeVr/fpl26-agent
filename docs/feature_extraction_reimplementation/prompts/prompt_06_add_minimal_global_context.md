Prompt 6

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add Minimal Global Context

You are implementing Prompt 6 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add the minimal production `global_context` output for the new feature extraction system.

This prompt is part of the feature extraction reimplementation. Earlier prompts should already have created the production contracts, the feature extraction benchmark shell, Vivado critical-path export, deterministic candidate group construction, Vivado selector validation, and Vivado `group_path` validation. Your job is to add the once-per-run/global evidence header that gives the LLM design-level situational awareness without action recommendations, root-cause labels, or legacy flat feature fields.

The benchmark must produce a real `global_context.json` artifact using the repository's real Vivado session methods and the existing feature extraction benchmark. Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite unless you discover a narrow, prompt-specific reason.

## Required Context

The new architecture has two top-level evidence layers:

- `global_context`, sent once at chat/session start.
- `candidate_path_group_snapshot`, sent every decision cycle.

This prompt implements only the minimal `global_context` layer. The candidate snapshot already exists from prior prompts and should only be touched if integration requires it.

The global context is situational awareness only. It must not include:

- allowed actions,
- device compatibility tables,
- root-cause labels,
- recommended actions,
- heuristic action scores,
- legacy flat pathology fields.

The authority split must be preserved:

- Vivado owns timing truth: WNS/TNS/failing endpoints, setup/hold timing, clock period, timing summaries, and timing path sample distributions.
- RapidWright owns physical and routing evidence in later prompts. Do not fake RapidWright placement, fanout, congestion, or route-pressure values in this prompt.

The target assumptions from `context.md` still apply:

- one target device,
- one target clock domain,
- Vivado path-group semantics are authoritative,
- the LLM receives evidence, not deterministic diagnoses,
- use `net_delay_percent`, not `route_delay_percent`,
- do not mix Vivado congestion with RapidWright route-pressure proxy.

The target top-level global context shape is:

```json
{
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
}
```

### `analysis_scope`

Emit:

```json
{
  "implementation_state": "fully_placed_and_routed",
  "target_clock": "clk_fpl26contest",
  "single_clock_domain_only": true,
  "checkpoint_id": "iter_00_start"
}
```

Use the actual configured target clock and checkpoint/run identity from the benchmark. The meaning is:

- `implementation_state`: this is routed/post-route physopt context.
- `target_clock`: the only timing domain under consideration.
- `single_clock_domain_only`: tells downstream consumers not to reason about CDC unless local evidence later contradicts this.
- `checkpoint_id`: traceability for the DCP/timing state.

### `baseline_timing`

Source this from Vivado timing truth. The required shape is:

```json
{
  "source": "Vivado report_timing_summary",
  "setup": {
    "wns_ns": -1.686,
    "tns_ns": -42.8,
    "num_failing_endpoints": 164
  },
  "hold": {
    "whs_ns": 0.023,
    "ths_ns": 0.0,
    "num_failing_endpoints": 0
  },
  "clock_period_ns": 1.57
}
```

The values must come from the open routed checkpoint, not from stale files. Use Vivado for setup and hold summary values. Get `clock_period_ns` from the target clock, for example by verifying and using the Vivado clock `PERIOD` property. If the exact timing summary parsing needs Tcl helpers, implement those helpers conservatively in the feature extraction Tcl, and fail with a clear benchmark diagnostic rather than silently emitting made-up values.

### `critical_sample_distribution`

Source this from the Vivado top setup path export produced by the earlier critical-path seam. It summarizes the bounded sample, not all paths in the design.

Required shape:

```json
{
  "source": "Vivado top setup paths",
  "sample_definition": "top 200 setup paths in clk_fpl26contest",
  "setup_slack_ns": {
    "min": -1.686,
    "p10": -1.51,
    "median": -0.84,
    "p90": -0.12
  },
  "logic_levels": {
    "min": 2,
    "median": 5,
    "max": 9
  },
  "net_delay_percent": {
    "median": 84.9,
    "p90": 91.2
  },
  "logic_delay_percent": {
    "median": 15.1,
    "p90": 38.5
  },
  "clock_skew_ns": {
    "min": -0.08,
    "median": -0.02,
    "max": 0.04
  }
}
```

Use only finite numeric values. Define one deterministic percentile method in code and use it consistently. A reasonable implementation is: sort values ascending, compute `rank = (n - 1) * percentile / 100`, and linearly interpolate between the floor and ceiling ranks. Use the same method for p10, median, and p90.

If `clock_skew_ns` is not available in the current Vivado path export, do not invent it. Either add it to the Vivado export using verified Vivado properties, or emit an explicit unavailable/diagnostic status for that subsection that makes the missing source clear.

The distribution must use `net_delay_percent`. Do not emit `route_delay_percent`.

### `physical_pressure`

This prompt should add only cheap, truthful global physical pressure fields. The intended final shape is:

```json
{
  "source": "RapidWright DCP + optional Vivado utilization",
  "utilization": {
    "lut_percent": 72.1,
    "ff_percent": 48.6,
    "bram_percent": 63.0,
    "dsp_percent": 81.5,
    "uram_percent": 0.0
  },
  "placement": {
    "target_clock_logic_bbox_tiles": {
      "xmin": 12,
      "xmax": 187,
      "ymin": 34,
      "ymax": 292,
      "area_tiles2": 45584
    },
    "num_loc_fixed_cells_in_target_clock": 18,
    "num_bel_fixed_cells_in_target_clock": 6
  }
}
```

For this prompt, populate utilization percentages from Vivado or another verified real source if available. Percentages must be percentages, not raw counts renamed as percentages.

Do not fake target-clock logic bboxes before RapidWright name/object mapping and placement geometry exist. If the bbox is not available yet, emit an explicit status/reason for the placement field instead of a synthetic bbox. Similarly, do not report whole-design LOC/BEL fixed counts under `*_in_target_clock` names unless the target-clock scope is actually verified. If only a narrower critical-sample scope is available, name and diagnose that scope honestly.

### `vivado_congestion_summary`

Vivado congestion parsing is not part of this prompt. Emit the explicit not-run status:

```json
{
  "source": "report_design_analysis -congestion",
  "collected": false,
  "reason": "not_run"
}
```

Do not emit `congestion_available`. Do not emit vague `low`, `medium`, or `high` labels. Do not mix this with RapidWright route pressure.

### `rapidwright_routing_pressure_summary`

RapidWright route pressure is a post-route routed-resource usage proxy, not Vivado congestion. This prompt does not implement route-pressure windows. Emit an explicit not-computed status, for example:

```json
{
  "source": "routed_dcp",
  "computed": false,
  "reason": "rapidwright_route_pressure_not_implemented_yet",
  "definition": "Post-route routed-resource usage proxy; not Vivado congestion."
}
```

Keep this section separate from `vivado_congestion_summary`.

### `global_fanout_context`

The final architecture expects:

```json
{
  "source": "RapidWright netlist/connectivity",
  "num_nets_fanout_gt_100": 17,
  "num_nets_fanout_gt_500": 2,
  "top_high_fanout_nets": [
    {
      "net": "u_top/u_ctrl/enable_all",
      "fanout": 942,
      "load_bbox_area_tiles2": 38422,
      "appears_in_critical_sample": true
    }
  ]
}
```

Do not implement or fake this yet unless a real, already-verified source exists. Otherwise emit an explicit not-computed status and reason. Full fanout enrichment belongs to a later prompt.

### `optimization_blockers`

The final architecture expects:

```json
{
  "source": "Vivado properties + RapidWright DCP metadata where available",
  "dont_touch_objects_in_target_clock": 12,
  "mark_debug_objects_in_target_clock": 31,
  "lock_pins_luts_in_target_clock": 88,
  "loc_fixed_cells_in_target_clock": 18,
  "bel_fixed_cells_in_target_clock": 6,
  "num_pblocks_touching_target_clock_logic": 2
}
```

Use Vivado properties where possible and verify every property name before use. Candidate properties to verify include `DONT_TOUCH`, `MARK_DEBUG`, `LOCK_PINS`, `IS_LOC_FIXED`, and `IS_BEL_FIXED`. Count pblocks only if the query is real and scoped correctly.

The field names say `in_target_clock`, so preserve that meaning. If you cannot determine target-clock membership robustly in this seam, do not silently substitute whole-design counts. Either compute a documented critical-sample-scoped count with an explicit scope diagnostic, or mark the unavailable counts clearly.

### `previous_attempts`

Default to:

```json
[]
```

Keep the final schema compatible with stable candidate group IDs. A previous attempt record has this intended shape:

```json
{
  "iteration": 6,
  "target_candidate_group_ids": [
    "pg_13af0e919c",
    "pg_8ab22c1a93"
  ],
  "action": "phys_opt_design -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}",
  "accepted": true,
  "global_wns_before_ns": -1.82,
  "global_wns_after_ns": -1.69,
  "global_tns_before_ns": -48.2,
  "global_tns_after_ns": -42.8,
  "per_group_result": [
    {
      "candidate_group_id": "pg_13af0e919c",
      "worst_slack_before_ns": -1.82,
      "worst_slack_after_ns": -1.69
    }
  ]
}
```

You may add a small benchmark option to load previous attempts from JSON if it is straightforward, but do not build the closed-loop physopt runner in this prompt.

## Files To Inspect

Keep context gathering focused. Inspect these files for the specific reasons listed:

- `docs/feature_extraction_reimplementation/implementation_plan.md`: read Prompt 6 only and keep the implementation boundary there.
- `docs/feature_extraction_reimplementation/context.md`: read the global context sections and the do/do-not constraints relevant to global evidence.
- `src/fpl26_agent/features/contracts.py`: understand existing schema constants, JSON helpers, and artifact naming from Prompt 0.
- `src/fpl26_agent/features/vivado_timing.py`: understand the critical path export dataclasses and JSON shape from Prompt 2.
- `src/fpl26_agent/features/candidate_groups.py`: understand how the snapshot currently consumes timing export data.
- `tools/feature_extraction/feature_extraction_benchmark.py`: integrate `global_context.json` into the benchmark artifacts and summary.
- `src/fpl26_agent/sessions/vivado_session.py`: use existing Vivado session execution helpers; do not create a parallel Vivado launcher.
- `tcl/feature_extraction.tcl`: add any narrowly required Vivado Tcl helpers for timing summary, utilization, or property counts.

Useful references if you are blocked:

- `docs/api_refs/vivado/timing_reports.md`: local notes about timing summaries and report parsing.
- `docs/api_refs/vivado/contest_clock_timing.md`: local notes about using the contest target clock rather than generic design WNS.
- `docs/api_refs/vivado/hold_and_pulse_width.md`: local notes about hold timing summary behavior.
- `docs/api_refs/vivado/eco_placement_and_legalization.md`: local notes about fixed placement properties.
- `src/fpl26_agent/metrics/contest_clock.py`: older parser patterns for timing metrics. Treat it as reference only; do not route the new global context through the legacy flat feature extractor.

Limit code changes to the files needed for this prompt. If you must touch an additional file, explain why in the final summary.

## API And Documentation Verification

Do not rely on memory for Vivado APIs or report formats. Before implementing a command or parser, verify the exact behavior using local API references and, when useful, official AMD documentation.

At minimum, verify:

- how this repository should call Tcl through `VivadoSession`,
- `report_timing_summary` setup and hold behavior,
- how to obtain the target clock period, such as `get_property PERIOD [get_clocks ...]`,
- whether the current Vivado version can provide the needed utilization numbers through `report_utilization` or structured Tcl queries,
- the exact Vivado properties used for blockers: `DONT_TOUCH`, `MARK_DEBUG`, `LOCK_PINS`, `IS_LOC_FIXED`, `IS_BEL_FIXED`,
- any pblock query you use.

Relevant documentation targets include:

- local `docs/api_refs/vivado/*.md`,
- AMD Vivado Tcl command documentation for `report_timing_summary`: `https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing_summary`,
- AMD Vivado Tcl command documentation for any other command you decide to use, such as `report_utilization`, `get_property`, `get_cells`, `get_nets`, or `get_pblocks`.

If a report format is too brittle to parse safely, prefer a Tcl helper that returns a small JSON-serializable dictionary of checked values, or fail with a clear diagnostic.

## Implementation Requirements

Create `src/fpl26_agent/features/global_context.py` and integrate it into the feature extraction benchmark.

Recommended architecture:

- `build_global_context(...)`: pure-ish coordinator that returns the JSON-serializable global context dictionary.
- `build_analysis_scope(...)`: emits the scope block.
- `collect_baseline_timing(vivado_session, target_clock)`: asks Vivado for setup/hold timing summary and clock period.
- `build_critical_sample_distribution(vivado_path_export)`: computes deterministic distributions from the bounded critical-path sample.
- `collect_physical_pressure(...)`: emits real utilization and honest placement/fixed-cell status.
- `collect_optimization_blockers(...)`: queries verified blocker properties or emits explicit unavailable diagnostics.
- small helpers for finite-number validation and deterministic percentiles.

Use existing JSON-writing helpers from the feature extraction contracts if available. Keep outputs deterministic: stable key ordering, finite JSON, no NaN/Infinity, and reproducible percentile calculations.

Data flow:

1. The feature extraction benchmark opens/reloads the routed DCP through existing repository methods.
2. The Vivado critical path export is produced as in Prompt 2.
3. Candidate snapshot artifacts are produced as in Prompts 3 to 5.
4. `global_context.py` consumes the target clock, checkpoint identity, critical path export, optional previous attempts, and live Vivado session queries.
5. The benchmark writes `global_context.json`.
6. The benchmark includes the global context in the final combined feature extraction output, while preserving the existing snapshot artifact.

Error handling expectations:

- Missing target clock is a benchmark failure with a clear error.
- Missing or empty critical path export should produce a clear failure or explicit diagnostic, not a misleading complete distribution.
- Non-finite numeric values must not be serialized.
- If a section cannot be collected in this seam, use explicit `collected: false`, `computed: false`, `available: false`, or similarly clear status plus `reason`. Prefer the exact status vocabulary already used in the contracts if one exists.
- Do not silently downgrade target-clock-scoped counts to whole-design counts.

Out of scope for this prompt:

- RapidWright name/object lookup,
- RapidWright geometry,
- route branches and detour metrics,
- global high-fanout extraction unless it already exists as a verified real source,
- Vivado congestion parsing,
- RapidWright route-pressure windows,
- branch splitting,
- cross-group context,
- derived evidence flags,
- LLM decision JSON,
- closed-loop physopt action execution,
- replacing the full legacy feature extractor.

Do not introduce `phase`-specific wording or phase-specific code paths. This prompt is an implementation seam, not a runtime concept.

## Testing And Benchmark Requirements

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite.

Use lightweight verification centered on the feature extraction benchmark.

First run a narrow compile check:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Then run the feature extraction benchmark on one small DCP first:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If that passes and runtime is reasonable, also run:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

Inspect the generated benchmark output directory. Passing behavior requires:

- `global_context.json` exists.
- The final combined feature extraction artifact includes `global_context`.
- JSON parses cleanly and contains no NaN/Infinity.
- `schema_version` is `llm_physopt_global_context_v2`.
- `analysis_scope.target_clock` matches the benchmark target clock.
- `analysis_scope.implementation_state` is `fully_placed_and_routed`.
- `analysis_scope.single_clock_domain_only` is `true`.
- `baseline_timing.source` is `Vivado report_timing_summary`.
- setup and hold timing values are present, finite, and sourced from the current Vivado checkpoint.
- `clock_period_ns` is positive and comes from the target clock.
- `critical_sample_distribution.source` is `Vivado top setup paths`.
- `critical_sample_distribution.sample_definition` names the top setup path sample and target clock.
- `critical_sample_distribution` includes `setup_slack_ns`, `logic_levels`, `net_delay_percent`, and `logic_delay_percent`.
- `critical_sample_distribution` does not include `route_delay_percent`.
- `physical_pressure.utilization` contains real finite percentages or an explicit unavailable diagnostic for any value that cannot be collected.
- placement/fixed-cell fields are not fake whole-design stand-ins for target-clock fields.
- `vivado_congestion_summary` is exactly an explicit not-run status for this seam.
- `rapidwright_routing_pressure_summary` is separate from Vivado congestion and explicitly not computed if route pressure is not implemented.
- `global_fanout_context` is either real and source-backed or explicitly not computed.
- `previous_attempts` is present, defaulting to `[]` unless a valid input source is provided.
- No root-cause labels, recommended actions, action scores, `congestion_available`, `congestion_score`, `pathology_guess`, or legacy flat feature-vector fields appear in the new global context.

A regression is any benchmark failure, missing artifact, non-finite JSON value, misleading source/status field, fake physical value, use of `route_delay_percent`, conflation of congestion and route pressure, or reintroduction of legacy diagnosis/recommendation fields.

## Handling Failing Checks

Do not delete failing checks or benchmark validations merely to make the run pass.

Fix the implementation when a failing check still represents intended behavior. Rewrite a check only when it asserts behavior that has intentionally changed, the new intended behavior is documented, and the rewritten check provides equivalent or better coverage. Remove a check only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect this prompt's required behavior.

## Completion Criteria

You may finish only after:

- `global_context.py` and benchmark integration are implemented,
- changes are limited to the necessary files,
- all relevant global-context requirements from `context.md` are respected,
- any Vivado API or report behavior used by the implementation has been verified,
- the compile check passes,
- the lightweight feature extraction benchmark run passes on at least one small DCP,
- benchmark artifacts and logs are inspected for the invariants above,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, which docs or sources were used, and what remains intentionally deferred.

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
