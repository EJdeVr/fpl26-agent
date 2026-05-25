# P6 Equivalent-Driver Bad-DCP Experiment

Date: 2026-05-16

## Scope

Added benchmark-harness-only experiment switches so rejected equivalent-driver
candidate checkpoints can be preserved and reused as benchmark inputs. Defaults
are unchanged:

- `--keep-rejected-candidates` keeps all rejected candidate DCPs instead of only
  forensic failure artifacts.
- `--disable-equivalent-driver-sandbox` overrides the clustered-replication
  action preset for one benchmark invocation by setting
  `equivalent_driver_post_rewire_sandbox_enabled=false`.

This does not change planner legality, ranking, promotion, certificate, Vivado,
or sandbox defaults.

## Files Changed

- `tools/phase6/run_recipe_portfolio_benchmark.py`
- `tests/unit/test_phase6_benchmark_tool.py`

## Tests

- `python -m pytest tests/unit/test_phase6_benchmark_tool.py -q`
- `python -m py_compile tools/phase6/run_recipe_portfolio_benchmark.py`

## Experiment Runs

### Create degraded DCP

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always --disable-equivalent-driver-sandbox --keep-rejected-candidates
```

Artifacts:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T172213846680Z.json`
- Summary: `tools/phase6/outputs/20260516T172213846680Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260516T172213846680Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- Preserved DCP: `tools/phase6/outputs/20260516T172213846680Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/preserved_candidates/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain.dcp`

Result:

- Input Fmax: 270.929287 MHz
- Candidate Fmax: 255.819903 MHz
- Delta: -15.109384 MHz
- Candidate fast gate: route clean, hold clean, pulse-width clean
- Rejection: `equivalent_driver_source_relief_no_fmax_gain`

### Reuse degraded DCP with normal sandbox

Command used the preserved DCP directory as `--benchmarks-root`, forced
equivalent-driver, and left sandbox enabled.

Artifacts:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T172509167659Z.json`
- Summary: `tools/phase6/outputs/20260516T172509167659Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260516T172509167659Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/timeline.md`

Result:

- Input Fmax: 255.819903 MHz
- No apply roundtrip
- Rejection: `equivalent_driver_post_rewire_sandbox_regression`

### Reuse degraded DCP without sandbox

Command used the preserved DCP directory as `--benchmarks-root`, forced
equivalent-driver, disabled sandbox, and preserved rejected candidates.

Artifacts:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260516T172628870478Z.json`
- Summary: `tools/phase6/outputs/20260516T172628870478Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260516T172628870478Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/timeline.md`
- Preserved DCP: `tools/phase6/outputs/20260516T172628870478Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/preserved_candidates/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain.dcp`

Result:

- Input Fmax: 255.819903 MHz
- Candidate Fmax: 242.424242 MHz
- Delta: -13.395661 MHz
- Candidate fast gate: route clean, hold clean, pulse-width clean
- Rejection: `equivalent_driver_source_relief_no_fmax_gain`

## Conclusion

The experiment successfully created a route/hold/pulse-clean but timing-degraded
equivalent-driver DCP and reused it as input. The current sandboxed equivalent
driver rejected the degraded input before apply due to sandbox regression. Raw
no-sandbox equivalent-driver rewire worsened the degraded input again rather
than repairing it.

