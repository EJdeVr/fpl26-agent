# P1 fast-gate corrective fix handoff

## Scope completed
- Corrected the P1 Vivado fast-gate helper to use explicit `report_route_status -boolean_check` arguments for placement, routing completeness, partial routing, and route errors.
- Replaced hold-summary text parsing with a hold timing-path object query and `SLACK` property extraction.
- Changed fast-gate command/parser failures into `FPL26_FAST_GATE_ERROR` infrastructure errors instead of normal failed-candidate rows.
- Preserved the raw successful fast-gate line in the Phase 3 feature benchmark JSONL output for later diagnosis.

## Files changed
- `tcl/fast_gate.tcl`
- `src/fpl26_agent/metrics/route_status.py`
- `tools/phase3/run_feature_extractor_benchmark.py`
- `tests/integration/test_fast_gate_tcl_contract.py`
- `tests/unit/test_metrics_parsing.py`
- `tests/unit/test_phase3_benchmark_serialization.py`
- `docs/api_refs/vivado/route_status_and_legality.md`
- `docs/api_refs/vivado/dcp_promotion_signoff.md`
- `docs/api_refs/vivado/method_cards/route_legality_gate.md`
- `docs/api_refs/vivado/method_cards/candidate_signoff.md`
- `docs/api_refs/vivado/method_cards/pulse_width_and_hold_gate.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P1_fast_gate_corrective_fix_2026-05-03.md`

## Commands/tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_metrics_parsing tests.integration.test_fast_gate_tcl_contract` -> passed, 10 tests, 5 skipped because `tclsh` is unavailable in this shell.
- `python -m py_compile src/fpl26_agent/metrics/route_status.py tools/phase3/run_feature_extractor_benchmark.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_phase3_benchmark_serialization tests.unit.test_metrics_parsing tests.integration.test_fast_gate_tcl_contract` -> passed, 11 tests, 5 skipped because `tclsh` is unavailable in this shell.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_vivado_session tests.unit.test_metrics_parsing tests.unit.test_candidate_result tests.unit.test_feature_snapshot_pipeline tests.unit.test_phase3_benchmark_serialization tests.integration.test_vivado_session_fake tests.integration.test_controller_baseline tests.integration.test_fast_gate_tcl_contract` -> passed, 29 tests, 5 skipped because `tclsh` is unavailable in this shell.
- Opt-in real Vivado smoke on `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vexriscv_re-place_2025.1.dcp` -> passed outside the sandbox after the sandboxed Vivado startup hit the known user-app load failure.
- Targeted real Vivado fast-gate query on the same DCP -> `FPL26_FAST_GATE schema_version=1 route_ok=1 hold_ok=1 pulse_width_ok=1 hold_wns_ns=0.042 pulse_width_violations=0`.

## Observed external-tool facts
- In the sandboxed shell, Vivado exits at startup with `ERROR: [Common 17-356] Failed to install all user apps.` and `ERROR: [Common 17-39] 'load_features' failed due to earlier errors.`
- Running the same opt-in smoke outside the sandbox succeeds.
- The corrected fast gate passes a real routed public DCP and reports a concrete positive hold margin.

## Open risks
- Local `tclsh` is unavailable, so Tcl mock tests remain skipped in this shell even though the real Vivado path exercised the helper.
- Pulse-width remains conservative text parsing; unparseable report text now raises an infrastructure error rather than silently reporting `pulse_width_ok=0`.
- The latest full Phase 3 feature benchmark JSONL predates this fix; rerunning it is needed to regenerate benchmark-wide fast-gate evidence with raw lines.

## Next smallest bounded task
- Rerun the Phase 3 feature benchmark on the public DCP set and confirm successful records now carry believable `route_ok`, `hold_ok`, `hold_margin_min_ns`, `pulse_width_ok`, and `raw_line` fields.
