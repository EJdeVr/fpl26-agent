# Planning Root Diagnostics Checkpoint - No Selector Yet - 2026-05-21

## Scope

Created a diagnostic checkpoint for the LogicNets clustered replication planning
timeout after the diverse Vivado critical-path export widened timing context.
This checkpoint does **not** contain a working bounded planning-root selector.

The intended next architecture remains:

- keep broad/diverse Vivado critical paths for timing context,
- group candidate-generation roots by source,
- rank and bound selected planning roots before expensive FF/LUT/short-cone/ED
  planning,
- keep sandbox evaluation independent from planning-root selection.

## Process Cleanup

Checked for live `java`, `javaw`, `vivado`, `python`, and `python3`
processes before and after the diagnostic work. No matching live processes were
found, so nothing was killed.

## Diagnostic Findings

Latest LogicNets timeout artifact:

- `tools/phase6/outputs/20260521T135234707070Z/logicnets_jscl_2025.1/replicate.clustered.medium`

The timeout artifact has no `rw_clustered_replication_plan_*.json`, confirming
that the run died before plan JSON was emitted and before candidate apply or
sandbox measurement.

New diagnostic output showed:

- emitted critical paths: 49
- raw branch evidence: 274
- dedup branch scopes using `source_cell|net|source_pin|sink_pin`: 201
- coarse planning roots using `source_cell|net|source_pin`: 192
- unique source cells: 192

This supports the current diagnosis: diverse timing context is useful, but it is
being consumed too directly as candidate-generation roots.

For comparison, latest replayable artifacts showed:

- LogicNets `20260521T003826874090Z`: 60 paths, 345 branch evidence, 161 branch
  scopes, 122 planning roots.
- VTR `20260521T004955209575Z`: 2 paths, 128 branch evidence, 66 branch scopes,
  65 planning roots.

## Files Added

- `tools/phase6/tmp/planning_root_diagnostics/inspect_critical_path_roots.py`
  - read-only diagnostic script,
  - parses `critical_paths_0001.json`,
  - reports branch-scope and coarse planning-root counts,
  - does not start Vivado, RapidWright, sandbox replay, or benchmarks.

Generated JSON reports were left under the ignored tmp diagnostics directory
for local inspection and are not intended to be committed.

## Verification

Ran:

- `python tools/phase6/tmp/planning_root_diagnostics/inspect_critical_path_roots.py --artifact-dir tools/phase6/outputs/20260521T135234707070Z/logicnets_jscl_2025.1/replicate.clustered.medium --output-json tools/phase6/tmp/planning_root_diagnostics/logicnets_20260521T135234_roots.json`
- `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260521T003826874090Z/logicnets_jscl_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/planning_root_diagnostics/replay_logicnets_20260521T003826_summary.json`
- `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260521T004955209575Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/planning_root_diagnostics/replay_vtr_20260521T004955_summary.json`
- `python -m py_compile tools/phase6/tmp/planning_root_diagnostics/inspect_critical_path_roots.py`
- `python -m pytest tests/unit/test_tcl_contracts.py tests/unit/test_metrics_parsing.py tests/unit/test_vivado_session.py -q`

Focused test result:

- `57 passed, 3 subtests passed`

## Next Work

Implement the real bounded planning-root selector in production Java:

- aggregate `CriticalNetEvidence` by `source_cell|net|source_pin`,
- rank roots by cheap fmax-impact evidence,
- select a bounded root set independent of sandbox candidate cap,
- preserve broad critical-path context for timing/sandbox evidence,
- add planner evidence proving selected/pruned roots and runtime value.

Do not treat this checkpoint as a working runtime fix for the LogicNets planning
timeout.
