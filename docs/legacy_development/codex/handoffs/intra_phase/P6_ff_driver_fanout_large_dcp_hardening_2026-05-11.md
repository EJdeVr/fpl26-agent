# P6 FF-Driver Fanout Large-DCP Hardening - 2026-05-11

## Scope
- Target algorithm: `ff_driver_fanout_replication_v1`.
- Scenario: `replicate.clustered.medium` with FF-only forced.
- DCPs covered:
  - `vtr_mcml_2025.1.dcp`
  - `ispd16_example2_2025.1.dcp`

## Implementation changes
- FF planner rejection summaries were expanded from 16 to 96 entries so larger designs expose the real rejected physical candidate pool, not just the first few timing objects.
- `rw_worker.jvm_args` is now a typed config field and is passed through both the controller and the Phase 6 benchmark harness. `configs/default.yaml` sets `-Xmx8g`.
- `RWWorkerClient` now restarts an already-started worker if the Java process exited before a later request. This keeps lifecycle cleanup/reload usable after fail-closed worker crashes.
- The Phase 6 benchmark timeline logs effective `rw_worker.jvm_args`.

## Validation
- Unit tests:
  - `python -m pytest tests/unit/test_config.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py`
  - Result: `109 passed`.
- Python compile:
  - `python -m compileall src/fpl26_agent/config.py src/fpl26_agent/controller.py src/fpl26_agent/sessions/rw_worker_client.py tools/phase6/run_recipe_portfolio_benchmark.py`
  - Result: passed.
- Java compile:
  - `javac -cp <rapidwright-2025.2.1-standalone-win64.jar> -d tools/phase6/_work/rw_worker_classes <rw worker sources>`
  - Result: exit code 0. Java 21 still reports a ZipFileSystem `AccessDeniedException` while closing the RapidWright jar, but class files are emitted.

## Benchmark evidence
### `vtr_mcml_2025.1`
- Run ID: `20260511T131038955883Z`.
- Result: `succeeded`, `no_executable_action`, 1 planning rejection, 0 promoted.
- Planner candidate pool: 64 summarized candidate objects.
- Rejection counts:
  - `unrecoverable_source_net_sinks: 1100`
  - `unsupported_replication_driver: 180`
- Exact FF-driver evidence:
  - Only FF-like source in the expanded summary: `u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q_reg[16]`.
  - Source net: `u_calc/dropSpin/scattererReflector/squareRoot1_6/one__7_q[16]`.
  - Primitive: `FDRE`, fanout `22`, data-like.
  - Rejected as `unrecoverable_source_net_sinks`; detailed message: `ambiguous logical sink identity for source-net site pin: A2`.
- Physical interpretation:
  - The dominant critical fanout objects are arithmetic CARRY/LUT/DSP structures, not FF-driver fanout. Top rejected fanouts include CARRY8 nets at fanout 294, 255, and 127 plus LUT6 fanouts at 123 and below.
  - Under the strict FF-driver certificate model, there is no safely recoverable FF data fanout to split. This is an artifact-backed final rejection for FF-driver fanout replication on this DCP; LUT/short-cone-style ECOs are the relevant future class.

### `ispd16_example2_2025.1`
- First run ID: `20260511T131320177008Z`.
  - Failed during apply because Java exhausted heap in RapidWright partial routing: `OutOfMemoryError: Java heap space` in `PartialRouter.routeDesignPartialNonTimingDriven`.
  - Plan was otherwise real and physically plausible: source `inst_672/Q`, net `net_519`, fanout 9, 4 original sinks / 5 replica sinks, planned target `SLICE_X158Y298/AFF`.
- Hardened rerun ID: `20260511T132550064795Z`.
  - The command timeout cut off iteration 2, so no top-level benchmark JSON was written, but candidate 0001 completed promotion before the timeout.
  - Timeline confirms `rw_worker.jvm_args: ["-Xmx8g"]`.
- Candidate 0001:
  - Outcome: `PROMOTED`.
  - Contest Fmax: `107.642626 MHz` -> `108.026358 MHz`, delta `+0.383732 MHz`.
  - WNS: `-7.752 ns` -> `-7.719 ns`, delta `+0.033 ns`.
  - Fast gate: route clean, hold clean (`hold_wns_ns = 0.003`), pulse-width clean (`0` violations).
  - Equivalence: `PASS`, reason `recipe_certificate_match`.
  - Certificate artifact: `0001_0001_replicate-clustered-medium.replication_certificate.json`.
- Physical split evidence:
  - Source FF: `inst_672`, source net `net_519`, driver pin `inst_672/Q`.
  - Planner pool: 4 candidate objects; selected candidate rank `1`, score `0.817223`.
  - Planned partition: 4 original sinks / 5 replica sinks.
  - Planned placement: `SLICE_X158Y298/AFF`; actual replica placement after `FanOutOptimization`: `inst_672_copy1` at `SLICE_X154Y293/AFF`, same clock region, 9 site units from intent.
  - Changed nets: `net_519`, `net_519_copy1`, `net_450386`, plus preserved FF boundary nets `clk1`, `net_46161`, and `net_13663`.
  - Vivado repair scope was bounded to `net_519`, `net_519_copy1`, and `net_450386`.
  - RapidWright partial route repair reduced split-induced unrouted pins from 17 to 0 before Vivado repair.

## Disk cleanup
- Deleted generated DCP/EDF files from run IDs:
  - `20260511T131038955883Z`
  - `20260511T131320177008Z`
  - `20260511T132550064795Z`
- No generated DCP/EDF files are intentionally kept for these runs.
- JSON/Markdown/log/candidate/certificate/equivalence artifacts remain under `tools/phase6/outputs/...`.

## Current conclusion
- `vtr_mcml_2025.1` is a precise FF-driver no-scope case: the timing/fanout pressure is arithmetic fabric, and the only FF-like candidate cannot be certified because sink recovery is ambiguous.
- `ispd16_example2_2025.1` now has a real positive-Fmax FF-driver fanout split with route/hold/pulse cleanliness and certificate-valid promotion evidence.
- The next production target is not basic viability on these two DCPs; it is improving broader candidate quality and avoiding second-iteration long-tail runtime on large designs.
