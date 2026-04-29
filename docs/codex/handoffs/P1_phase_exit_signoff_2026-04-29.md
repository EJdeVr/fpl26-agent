# P1 phase exit signoff handoff

## Scope completed
- Phase 1 seams 1 through 4 are implemented and committed.
- The baseline harness can initialize `official_output.dcp`, open it in Vivado, query the explicit contest clock, run the fast gate, and exit without starting any optimization loop.
- The candidate result schema and equivalence placeholder fields are present from Phase 1.
- Windows launch and checkpoint overwrite hardening was added after real CLI acceptance exposed two issues:
  - `vivado` is resolved through Python path lookup before `subprocess.Popen`.
  - checkpoint copies overwrite read-only official outputs and leave copied outputs writable.

## Phase 1 acceptance evidence
- Unit suite: `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 31 tests.
- Golden/schema suite: `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 2 tests.
- Integration suite: `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 3 tests, 1 skipped.
- Real Vivado smoke: `python -m unittest tests.integration.test_vivado_real_smoke` with `FPL26_REAL_DCP` set to the local `vexriscv_re-place_2025.1.dcp` -> passed.
- Real CLI baseline run completed twice against the same output path:
  - input: `C:\fpl26\THESIS\fpl26-benchmarks\Input\fpl26_contest_benchmarks\vexriscv_re-place_2025.1.dcp`
  - output: `C:\fpl26\THESIS\fpl26-benchmarks\Output\phase1_signoff\vexriscv_re-place_2025.1\official_output.dcp`
  - contest clock: `clk_fpl26contest`
  - reported contest Fmax: `310.173697 MHz`
  - reported fast gate: `false`

## Boundary notes
- The benchmark input was not edited.
- The real CLI signoff path writes only under the benchmark `Output` area.
- No `java/`, RapidWright worker, feature extraction, policy, recipe, promotion gate, or history subsystem was added.
- Human review is still required before merging Phase 1, per the phase brief.
