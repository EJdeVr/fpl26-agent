# Rosetta/VTR QA + Sandbox Segment Budget - 2026-05-21

## Scope

Ran `replicate.clustered.medium` with clustered sandbox on, one benchmark at a time:

- `rosetta_3d-rendering_2025.1`
- `vtr_mcml_2025.1`

## Fixes Made

1. Reused baseline critical paths inside the controller.
   - `vivado.contest_clock_and_critical_paths` already returns timing and path context.
   - The controller was calling standalone `vivado.critical_paths` again before replication planning.
   - VTR hit the 300s Tcl timeout on that duplicate query.
   - Fix: carry `BaselineRunResult.contest_critical_paths` into `_select_next_untried_action`, and refresh it only after a promotion remeasurement.

2. Made sandbox full-path segment guarding budgeted instead of fatal.
   - VTR no-op resolved full-path probes, but the selected segment count exceeded the hard guard.
   - Before: no-op timing became unavailable and the run rejected as `clustered_sandbox_infrastructure_failure`.
   - After: lower-priority probes are skipped with `selected_full_path_segment_budget_exceeded` evidence while selected probes still score.

## Verification

Commands:

```powershell
python -m pytest tests/integration/test_controller_phase6_replication.py tests/unit/test_vivado_session.py tests/unit/test_phase6_benchmark_tool.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q
python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/planning_root_diagnostics/javac_vtr_segment_budget'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"
```

Results:

- `265 passed, 106 subtests passed`
- `javac_compile_ok C:\fpl26\THESIS\fpl26-agent\tools\phase6\tmp\planning_root_diagnostics\javac_vtr_segment_budget`

## Rosetta Result

Artifact:

`tools/phase6/outputs/20260521T191116617712Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`

Result:

- status: succeeded
- candidates: 1
- promoted: 0
- selected tactic: `equivalent_driver_rewire_v1`
- before: `270.929287 MHz`, WNS `-2.153 ns`
- after: `237.586125 MHz`, WNS `-2.671 ns`
- delta: `-33.343162 MHz`
- rejection reason: `equivalent_driver_source_relief_no_fmax_gain`

Notes:

- Final Vivado signoff/rollback behaved correctly.
- Sandbox selected an ED candidate that RW believed improved affected paths, but Vivado signoff strongly rejected it.
- ED seed coverage remained thin/unresolved for high-fanout burden. This is a model limitation, not a quick safe bug fix.

## VTR Result

First VTR attempt:

`tools/phase6/outputs/20260521T191635166583Z/vtr_mcml_2025.1/replicate.clustered.medium/`

- failed during duplicate standalone `vivado.critical_paths`
- fixed by reusing baseline paths

Second VTR attempt:

`tools/phase6/outputs/20260521T192847242934Z/vtr_mcml_2025.1/replicate.clustered.medium/`

- duplicate critical-path query removed
- sandbox no-op failed due hard segment guard
- fixed by budgeted probe skipping

Final VTR attempt after fixes:

`tools/phase6/outputs/20260521T194051844767Z/vtr_mcml_2025.1/replicate.clustered.medium/`

Result:

- status: succeeded
- candidates: 1
- promoted: 0
- selected tactic: `ff_driver_fanout_replication_v1`
- source: `u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q_reg[16]`
- clone placement: `SLICE_X57Y87/AFF`
- before: `62.247121 MHz`, WNS `-14.527 ns`
- after: `57.006043 MHz`, WNS `-16.004 ns`
- delta: `-5.241078 MHz`
- rejection reason: `clean_topology_no_fmax_gain`

Sandbox evidence:

- decision: `affected_path_edit_winner`
- no-op score: `7781.999954 ps`
- selected edit score: `7571.999939 ps`
- delta: `-210.000015 ps`
- worst selected edit probe: `vivado_critical_path`, path index `17`, `one__7_q_reg[6]/C -> .../pipeReg36/o_uxQuotient_reg[17]/D`
- no-op selected probes: `127`
- no-op timing graph resolved probes: `127`
- skipped lower-priority probes: `26`, reason `selected_full_path_segment_budget_exceeded`

Notes:

- The improved Vivado path export did include the VTR bit-6 sibling-style path.
- The sandbox scored that sibling as the edit's worst path but still predicted improvement.
- Vivado signoff rejected the candidate badly, so this is now a RW/Vivado timing-model disagreement rather than missing sibling coverage.
- Final signoff prevented promotion.

## Remaining Limitations

- Rosetta ED high-fanout source/destination burden remains approximate and coverage-limited.
- VTR FF sibling coverage is present, but RW affected-path delay still predicted a false improvement against Vivado.
- No benchmark-specific probe injection or random caps were added.
