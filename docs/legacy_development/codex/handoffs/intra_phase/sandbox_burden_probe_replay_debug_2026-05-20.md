# Sandbox Burden Probe Replay Debug - 2026-05-20

## Scope

Updated `tools/phase6/tmp/replay_generic_sandbox.py` so it matches the current sandbox evidence model and can debug burden probe coverage:

- staged replay now uses one shared no-op and merged batch timing intent,
- lowered plans log timing-intent counts and burden probe samples,
- staged measurements log relief/burden/worst ensemble fields,
- `--inspect-nets-only` logs plan-net diagnostics and explicit burden probe endpoint diagnostics.

Also fixed two sandbox timing coverage issues found with the replay harness:

- controlled FF sandbox plans now include FF boundary nets from placement evidence in repair/timing intent,
- `SandboxTimingMeasurement` resolves logical pins through exact `SitePinInst`, site-wire name, and normalized site-pin name matching.

## Debug Findings

Replay before the pin-name fix showed the FF boundary data net existed:

- net: `layer0_inst/layer0_N7_inst/M1[0]`
- fanout: 4
- source: `OUT SLICE_X36Y266.BMUX`

But the logical resolver compared `SLICE_X36Y266.BMUX` with cell evidence `BMUX`, so the source logical pin did not resolve. After normalizing site pin names, boundary probes entered the ensemble.

Replay output:

- `tools/phase6/tmp/sandbox_replay_logicnets_after_normalized_pin_fix.json`
- no-op burden probes: 32 resolved
- edit burden probes: 31 resolved
- no-op burden worst: 1186.0 ps
- edit burden worst: 1490.199951 ps
- final worst path still relief, not burden.

## Verification

Commands run:

- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py -q`
  - `153 passed, 66 subtests passed`
- Java worker direct compile with `javac` against the discovered RapidWright jar
  - passed
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/golden/test_replication_certificate_schema.py -q`
  - `261 passed, 120 subtests passed`

Final benchmark run:

- `python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/outputs --include-output-dcps --filter logicnets_jscl_2025.1 --max-dcps 1 --scenarios replicate.clustered.medium --clustered-sandbox-enabled --compile-worker never`
- artifact: `tools/phase6/outputs/20260520T143927647877Z/official_output/replicate.clustered.medium/`
- status: succeeded
- promoted: 0
- rejection: `large_fanout_boundary_cost_dominates_q_savings`

Final sandbox evidence:

- `sandbox_score_mode`: `lowest_worst_bounded_ensemble_delay`
- `sandbox_timing_mode`: `bounded_relief_burden_ensemble_worst_rw_delay`
- `sandbox_candidate_count`: 5
- `sandbox_parallel_candidate_count`: 6
- `noop_score_ps`: 2330.000061
- `best_edit_score_ps`: 2260.600098
- `sandbox_delta_ps`: -69.399963
- no-op burden probes: 226 resolved, 0 unresolved
- best FF edit burden probes: 227 resolved, 0 unresolved
- no-op burden worst: 1623.600098 ps
- best FF edit burden worst: 1623.600098 ps
- best FF edit relief/worst: 2260.600098 ps

## Remaining Limitation

The burden side is no longer empty or unmapped. It materially expands from tens of probes to more than 200 probes in the final benchmark. The selected FF candidate still wins because RapidWright reports the relieved Vivado skeleton as the worst bounded path and does not predict the Vivado Fmax regression. This looks like a remaining limitation of the bounded RW approximation and/or missing post-edit Vivado-critical path coverage, not a zero-burden-probe implementation bug.
