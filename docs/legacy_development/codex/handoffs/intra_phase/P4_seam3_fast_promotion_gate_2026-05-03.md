# P4 seam 3 handoff: fast gate, promotion metrics, and promotion gate

## Scope completed
- Added `validation/fast_gate.py` to wrap `VivadoSession.run_fast_gate()` evidence and map route, hold, pulse-width, and tool errors to stable P4 rejection reasons.
- Added `metrics/promotion_metrics.py` to compare authoritative contest-clock `ContestClockMetrics` and reject candidates without contest-clock Fmax gain.
- Added `validation/promotion_gate.py` as the centralized P4 scratch-candidate gate: open scratch, fast-gate, query contest metrics, reject no-gain before equivalence, run declared equivalence, require equivalence evidence, then promote only through `CheckpointManager.promote(...)`.
- Proved rejection paths call `CheckpointManager.rollback(...)`, reloading Vivado and the RW worker from `official_output.dcp`.
- Did not add recipes, policy/ranking, controller loop integration, or a new Tcl promotion helper.

## Files changed
- `src/fpl26_agent/validation/fast_gate.py`
- `src/fpl26_agent/metrics/promotion_metrics.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `tests/unit/test_fast_gate.py`
- `tests/unit/test_promotion_metrics.py`
- `tests/unit/test_promotion_gate.py`
- `tests/integration/test_promotion_gate_fake.py`
- `docs/codex/repo_map.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Commands and tests run
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\validation\fast_gate.py src\fpl26_agent\metrics\promotion_metrics.py src\fpl26_agent\validation\promotion_gate.py tests\unit\test_fast_gate.py tests\unit\test_promotion_metrics.py tests\unit\test_promotion_gate.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_fast_gate tests.unit.test_promotion_metrics tests.unit.test_promotion_gate` -> 10 tests passed.
- `$env:PYTHONPATH='src'; python -m py_compile tests\integration\test_promotion_gate_fake.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_promotion_gate_fake` -> 2 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\unit` -> 157 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\golden` -> 14 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\integration` -> 20 tests passed, 6 skipped.

## Observed facts
- No new schema fields were required; the P4 seam 1 `CandidateResult` and `EquivalenceResult` contracts already covered the gate output.
- `tcl/promotion_gate.tcl` was not needed for this seam because Python can compose existing bounded Vivado session calls.
- No new config thresholds were introduced; promotion uses strict `delta_fmax_mhz > 0.0`.
- Candidate and regression persistence remains optional at the gate boundary and does not affect decisions.

## Open risks
- The gate currently relies on the existing fast-gate route/hold/pulse evidence. Broader promotion-side DRC checks are not added in this seam.
- Controller integration is still pending, so the full placeholder/no-op candidate loop has not yet been wired through policy/ranking and scratch creation.
- Real Vivado/RapidWright promotion-gate smoke remains optional; seam 3 coverage uses fake sessions and the existing real-tool skips.

## Next smallest bounded task
- P4 seam 4: implement deterministic action catalog, admission rules, and ranker without executing P5+ recipes or admitting `clockopt.once` before P10.
