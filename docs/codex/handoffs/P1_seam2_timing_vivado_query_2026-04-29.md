# P1 seam 2 handoff: timing math and Vivado/Tcl query path

## Scope completed
- Added contest-clock Fmax math using `1000.0 / (period_ns - wns_ns)`.
- Added Python parsers and dataclasses for contest-clock metrics and fast-gate results.
- Added a persistent Vivado Tcl process wrapper with bounded marker-based command execution.
- Added narrow Tcl helpers for contest-clock query and route/hold/pulse fast gate.
- Corrected contest-clock resolution to allow multiple matching contest clocks while ignoring unrelated clocks; period now comes from the selected timing path `REQUIREMENT`.
- Added unit tests, fake-process integration tests, and an opt-in real Vivado smoke test.

## Files changed
- `src/fpl26_agent/utils/timing_math.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/metrics/contest_clock.py`
- `src/fpl26_agent/metrics/route_status.py`
- `src/fpl26_agent/metrics/hold_pulse.py`
- `tcl/contest_clock.tcl`
- `tcl/fast_gate.tcl`
- `tests/unit/test_timing_math.py`
- `tests/unit/test_metrics_parsing.py`
- `tests/unit/test_vivado_session.py`
- `tests/unit/test_tcl_contracts.py`
- `tests/integration/fixtures/fake_vivado.py`
- `tests/integration/test_vivado_session_fake.py`
- `tests/integration/test_vivado_real_smoke.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`

## Commands and tests run
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> 19 tests passed.
- After the contest-clock resolution correction, `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> 20 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> 2 tests passed/skipped as expected (`real_vivado` skipped unless env is set).
- `$env:PYTHONPATH='src'; $env:FPL26_REAL_DCP='C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vexriscv_re-place_2025.1.dcp'; $env:FPL26_CONTEST_CLOCK='clk_fpl26contest'; $env:FPL26_VIVADO_EXECUTABLE='C:\Xilinx\2025.1\Vivado\bin\vivado.bat'; python -m unittest tests.integration.test_vivado_real_smoke` -> passed when run outside the sandbox.

## Observed external-tool facts
- Vivado 2025.1 is installed at `C:\Xilinx\2025.1\Vivado\bin\vivado.bat`.
- Running Vivado inside the sandbox failed at startup with `Failed to install all user apps`; running the same read-only smoke outside the sandbox passed.
- The real smoke opened `vexriscv_re-place_2025.1.dcp` read-only and did not save or modify it.
- The real smoke passed after switching contest-clock `period_ns` to the selected path `REQUIREMENT`.

## Accepted outcomes
- Fast-gate and contest-clock Tcl output use single-line `FPL26_*` key/value records.
- Python validates reported Fmax against the contest formula to catch parser/Tcl drift.
- The generic `run_tcl` primitive exists only as an internal bounded helper for repo-owned Tcl snippets.

## Open risks
- `fast_gate.tcl` pulse-width parsing is conservative text parsing and may need adjustment if Vivado report wording differs across designs.
- Later seams still need checkpoint ownership, controller baseline, result schema, and equivalence placeholder contracts.

## Next smallest bounded task
- P1 seam 3: implement checkpoint manager plus controller startup/canonicalization/promotion/rollback tests.
