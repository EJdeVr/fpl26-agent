# P6 FF-Driver Fanout Viable Candidate Handoff - 2026-05-11

## Scope Completed
- Tightened `ff_driver_fanout_replication_v1` planning so Java only plans supported FF-driver fanout splits with non-control source nets, complete logical sink recovery, meaningful fanout, site evidence, and safe data-boundary evidence.
- Fixed FF split count for `FanOutOptimization.cutFanOutOfRoutedNet(...)`: one requested replica now asks RapidWright for two driver clusters.
- Added post-FanOut evidence for actual replica FFs, placements, sink repartition, boundary pins, changed nets, and planner rejection diagnostics.
- Added a bounded RapidWright `PartialRouter` pass over only the unrouted pins induced by the FF fanout split before the candidate DCP is written. Apply artifacts now include `rapidwright_route_repair` with before/after unrouted-pin counts.
- Kept lifecycle, certificate validation, Vivado targeted repair, fast gate, promotion, and cleanup behavior intact.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P6_ff_driver_fanout_viable_candidate_2026-05-11.md`

## Tool Facts
- `amd_mini-isp_2025.1` earlier showed its obvious critical FF candidate was control/valid-like and unsuitable for this prototype.
- `rosetta_digit-recognition_2025.1` produced a real FF fanout split:
  - source FF: `grp_DigitRec_Pipeline_VITIS_LOOP_178_2_fu_776/global_training_set_load_reg_605_reg[83]`
  - source net: `grp_DigitRec_Pipeline_VITIS_LOOP_178_2_fu_776/global_training_set_load_reg_605_reg[255]_0[83]`
  - replica FF: `...global_training_set_load_reg_605_reg[83]_copy1`
  - replica placement in the passing run: `SLICE_X56Y61/AFF`
  - RapidWright partial routing reduced post-FanOut unrouted pins from 24 to 0 before writing the candidate.
- The root cause before the fix was not certificate validation or Vivado open. It was route damage on CE/static/reset and fanout sink pins after `FanOutOptimization`, while the old Vivado repair scope only covered the FF output/D-side nets.

## Verification
- `python -m pytest -p no:cacheprovider tests/unit/test_worker_feature_source.py tests/integration/test_rw_worker_clustered_replication_contract.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - `136 passed, 1 skipped, 72 subtests passed`
- Java compile:
  - `python -c "from tests.integration.test_rw_worker_lifecycle import compile_worker; from pathlib import Path; compile_worker(Path('tests/integration/work/p6_ff_final_compile'))"`
- Passing benchmark for the definition of done:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.small --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter rosetta_digit-recognition --max-dcps 1`
  - Run ID: `20260511T120748566355Z`
  - Outcome: benchmark succeeded, one candidate DCP written, Vivado opened and repaired it, certificate artifact written, fast gate passed with `route_ok=true`, `hold_ok=true`, `pulse_width_ok=true`, then candidate rejected only for `no_contest_fmax_gain`.
- Direct P6 certificate validation on the written artifact:
  - `validate_p6_replication_certificate(..., before_checkpoint=None, after_checkpoint=None)`
  - Result: `True p6_clustered_replication_valid recipe_certificate_match P6 clustered-replication certificate validated`
- Second benchmark check:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.small --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter rosetta_3d-rendering --max-dcps 1`
  - Run ID: `20260511T121150656419Z`
  - Outcome: benchmark succeeded with planning rejection `replication_planning_no_supported_replication_candidate`; diagnostics show ambiguous/unrecoverable logical sink identity on its high-fanout FF path, so no mutation was attempted.

## Open Risks
- `rapidwright_route_repair` is apply-artifact diagnostic evidence, not part of the strict P6 certificate schema. The certificate still proves topology and relies on Vivado route/hold/pulse gates for final physical legality.
- The FF planner remains intentionally conservative. Some true physical candidates, such as `rosetta_3d-rendering` FFs with ambiguous LUT/MUX site-pin mapping, are rejected until logical sink recovery can prove them unambiguously.
- The passing `rosetta_digit-recognition` candidate is physically viable but slower on contest-clock Fmax, so the next algorithmic step is better candidate ranking/placement/sink partitioning, not gate weakening.

## Next Small Task
- Improve FF candidate ranking and placement intent using real sink-region spread and post-FanOut placement evidence, while keeping the same certificate and lifecycle gates. A useful next target is to compare planned placement targets against actual FanOutOptimization replica sites and bias planning toward FF nets whose critical sink cluster is physically separable without excessive control-route repair.
