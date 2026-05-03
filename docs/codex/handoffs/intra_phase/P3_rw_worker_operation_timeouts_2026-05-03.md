# P3 RW Worker Operation Timeouts - 2026-05-03

## Scope
- Fixed the Phase 3 exit QA blocker where the real optimizer baseline path still used the short generic RapidWright worker request timeout for large checkpoint loads.
- Kept the change to timeout plumbing only; no `FeatureSnapshot` fields, Java DTOs, Tcl contracts, policy, recipes, promotion, rollback semantics, or LLM behavior changed.

## Changes
- Added `rw_worker.checkpoint_timeout_sec` and `rw_worker.feature_timeout_sec` to typed config.
- Preserved `rw_worker.request_timeout_sec` as the short timeout for cheap worker RPCs.
- `RWWorkerClient` now uses:
  - `checkpoint_timeout_sec` for `load_current`, `write_current`, `reload_from`, and `clone_to_scratch`
  - `feature_timeout_sec` for `get_feature_snapshot`
  - `request_timeout_sec` for cheap default requests such as `health`
- Wired the new timeout values through the controller and Phase 3 benchmark worker construction.

## Files Changed
- `configs/default.yaml`
- `src/fpl26_agent/config.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/controller.py`
- `tools/phase3/run_feature_extractor_benchmark.py`
- `tests/unit/test_config.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/fixtures/*.yaml`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/signoffs/P3_phase_exit_signoff_2026-04-30.md`
- `docs/codex/handoffs/intra_phase/P3_rw_worker_operation_timeouts_2026-05-03.md`

## Tests Run
- `python -m unittest tests.unit.test_config tests.unit.test_rw_worker_client` -> passed, 26 tests.
- `python -m py_compile src\fpl26_agent\config.py src\fpl26_agent\sessions\rw_worker_client.py src\fpl26_agent\controller.py tools\phase3\run_feature_extractor_benchmark.py` -> passed.
- `python -m unittest discover -s tests\unit` -> passed, 124 tests.
- `python -m unittest tests.integration.test_controller_baseline` -> passed, 2 tests.
- `python -m unittest tests.unit.test_main` -> passed, 3 tests.
- `python -m unittest tests.unit.test_phase3_benchmark_tool` -> passed, 3 tests.

## Acceptance Check
- Sandboxed real-entry acceptance initially failed before tool launch because the sandbox could not create `C:\fpl26\THESIS\fpl26-benchmarks\Output\phase3_timeout_acceptance`.
- Outside sandbox: `python -m fpl26_agent.main --input-dcp ..\fpl26-benchmarks\Input\fpl26_contest_benchmarks\boom_soc_2025.1.dcp --output-dcp ..\fpl26-benchmarks\Output\phase3_timeout_acceptance\boom_soc_2025.1\official_output.dcp --contest-clock clk_fpl26contest` -> passed.
- The real baseline entry path reached `startup_complete`, wrote the official output checkpoint, reported `contest_fmax_mhz=48.236940`, and `fast_gate_ok=True`.

## Remaining Risks
- The real acceptance check covered one large public DCP. The Phase 3 benchmark evidence still covers the broader public set, but the default real-entry timeout correction was validated directly on `boom_soc_2025.1.dcp`.
