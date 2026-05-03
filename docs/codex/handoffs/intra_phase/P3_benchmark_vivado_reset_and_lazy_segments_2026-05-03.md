# P3 Benchmark Vivado Reset and Lazy Segment Resolution - 2026-05-03

## Scope
- Fixed the Phase 3 benchmark timeout mode where a long multi-DCP Vivado session could stall during late contest timing queries.
- Kept real optimizer warm-session behavior unchanged; the Vivado design reset is implemented only in `tools/phase3/run_feature_extractor_benchmark.py`.
- Kept `FPL26_CONTEST_PATH`, `FeatureSnapshot`, DTO, schema, policy, recipe, validation, promotion, and LLM contracts unchanged.

## Root Cause
- The full Phase 3 benchmark opens many unrelated DCPs in one Vivado process. Without closing the previous design, Vivado can accumulate enough per-design state that a late large design, observed on `vtr_mcml_2025.1.dcp` at DCP 12/13, times out waiting for the command marker during `vivado_query_contest_timing`.
- The branch-net resolver in `contest_clock.tcl` also called `get_nets -segments` for every branch pin pair, even when the immediate source and sink pin nets already matched. Segment lookup is still required for hierarchical cases such as `amd_mini-isp_2025.1.dcp`, but doing it unconditionally made the timing-path export heavier than necessary.

## Changes
- `tools/phase3/run_feature_extractor_benchmark.py` now runs `catch {close_design -quiet}` before each benchmark DCP `open_checkpoint`. This is benchmark-only cleanup between unrelated DCPs; it does not change `VivadoSession`, controller behavior, checkpoint manager behavior, promotion, rollback, or the real optimizer's warm single-design session discipline.
- `tcl/contest_clock.tcl` now resolves branch nets from immediate pin nets first and returns immediately when the source/sink immediate nets match.
- `tcl/contest_clock.tcl` falls back to `get_nets -segments` only when immediate nets are insufficient, preserving the hierarchical branch fix.
- `tcl/contest_clock.tcl` caches immediate and segment net-name candidates per pin during one critical-path query to avoid repeated Vivado object queries across repeated branch pins.
- Added source-level unit coverage for lazy segment ordering, per-query net-name caching, and benchmark-only `close_design -quiet` before checkpoint open.

## Tests Run
- `python -m unittest tests.unit.test_tcl_contracts tests.unit.test_phase3_benchmark_tool tests.unit.test_vivado_session`
- `python -m py_compile tools\phase3\run_feature_extractor_benchmark.py`
- `python -m unittest discover -s tests\unit`
- `python -m unittest discover -s tests\golden`
- `python -m unittest discover -s tests\integration`
- Outside sandbox: `python tools\phase3\run_feature_extractor_benchmark.py --filter vtr_mcml --max-dcps 1 --rw-request-timeout-sec 600 --vivado-command-timeout-sec 600`
- Outside sandbox: `python tools\phase3\run_feature_extractor_benchmark.py --filter amd_mini-isp --max-dcps 1 --rw-request-timeout-sec 600 --vivado-command-timeout-sec 600`
- Outside sandbox: `python tools\phase3\run_feature_extractor_benchmark.py --rw-request-timeout-sec 600`

## External Tool Results
- Sandboxed live Vivado startup still fails in this workspace with the known user-app startup issue, so live Vivado verification was run outside the sandbox.
- Bounded `vtr_mcml_2025.1.dcp` smoke succeeded with `vivado_query_contest_timing` around 45 seconds.
- Bounded `amd_mini-isp_2025.1.dcp` smoke succeeded, proving the lazy resolver still uses segment fallback for hierarchical branch nets.
- The full 13-DCP benchmark succeeded with default Vivado command timeout; `vtr_mcml_2025.1.dcp` at position 12 succeeded with `vivado_query_contest_timing` around 48 seconds instead of timing out at 300 seconds.

## Remaining Risks
- `close_design -quiet` is a benchmark-matrix cleanup cost and is now included in per-DCP stage timings as `vivado_close_previous_design`. This makes the benchmark more representative for a many-DCP sweep, but it is not part of the real optimizer's steady single-design loop.
- Segment fallback still depends on Vivado exposing a shared segment set for hierarchical source/sink endpoints. If multiple shared segments appear and neither immediate endpoint net is in the set, the helper still fails visibly rather than guessing.
