# P6 FF Driver Source Classifier + Grouped Sink Handoff - 2026-05-11

## Scope

Hardened `ff_driver_fanout_replication_v1` as a strict data-FF fanout tactic. The change does not loosen certificates or equivalence. It makes the planner smarter about what it may try:

- Adds pre-partition FF source classification: `data_ff_driver`, `state_or_fsm_driver`, `valid_ready_protocol_driver`, `enable_or_control_driver`, `reset_or_clock_like_driver`, `unknown_control_risk`.
- Adds grouped logical sink proof for shared physical site pins when all surviving logical pins have strict site-wire plus source-net proof.
- Replaces blunt large-fanout cap evidence with bounded sample/cluster reporting: `large_fanout_cluster_partition_found`, `large_fanout_no_beneficial_partition`, `large_fanout_sink_proof_exceeds_runtime_cap`.
- Adds certificate-driven no-gain diagnosis in the promotion gate for FF-driver candidates; it still rejects, but can report physical causes beyond plain `no_contest_fmax_gain`.

Touched files:

- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `src/fpl26_agent/validation/promotion_gate.py`
- `tests/unit/test_worker_feature_source.py`
- `tests/unit/test_promotion_gate.py`
- `docs/codex/interface_inventory.md`

## Verification

- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_promotion_gate.py tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py tests/golden/test_candidate_result_schema.py -q`
  - Passed: 185 tests, 62 subtests.
- Java worker compile:
  - `javac -cp rapidwright-2025.2.1-standalone-win64.jar -d java/rw_worker/build/classes/java/main ...`
  - Passed outside the sandbox. Inside sandbox, `javac` hit access denied on the RapidWright jar.

Vivado did not start correctly in the sandbox (`Failed to install all user apps`), so benchmarks were run outside the sandbox.

## Benchmark Outcomes

All runs used:

`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter <bench> --max-dcps 1`

| DCP | Run | Outcome | Main evidence |
| --- | --- | --- | --- |
| `rosetta_digit-recognition_2025.1` | `20260511T203555826202Z` | Rejected before mutation | 4 FF sources searched. 8 state/FSM/control sources rejected, 6 enable/control sources rejected. The remaining data FF topology around `global_training_set_load_reg_605_reg[83]` rejected as `compound_ff_clone_required`: D source `global_training_set_q0[83]` is site-local/local-mux-like via `FFMUXF2_OUT2`, so lone remote FF clone is not physically justified. |
| `amd_mini-isp_2025.1` | `20260511T204454005219Z` | Rejected before mutation | `skid_tvalid` rejected as `valid_ready_protocol_driver` / `pre_apply_valid_protocol_source`. Control/valid replication remains out of scope for this data-FF tactic. |
| `rosetta_3d-rendering_2025.1` | `20260511T204343039205Z` | Rejected before mutation | Large fanout is no longer a silent blunt cap. Planner recorded 20 large-fanout cluster attempts as `large_fanout_no_beneficial_partition` / `large_fanout_sink_proof_exceeds_runtime_cap`, plus 120 sink-ownership failures. This is safer and clearer, but not a full production answer for large fanout yet. |
| `vtr_mcml_2025.1` | `20260511T203702823773Z` | Rejected after controlled scratch apply | Shared site-pin `F5` resolved as a grouped logical sink proof, unlocking controlled clone planning. Selected `one__7_q_reg[16]/Q -> one__7_q[16]`, target `SLICE_X57Y81/AFF`, exact placement and post-apply topology proof. RapidWright partial repair routed all induced pins, but Vivado targeted `route_design -nets ... -delay` failed. Preserved forensic candidate kept. |
| `ispd16_example2_2025.1` | `20260511T204626088159Z` | Promoted | Controlled clone still promotes: `inst_672/Q -> net_519`, target `SLICE_X158Y298/AFF`, `site_local_d_try_then_prove` with D source `net_450386` classified `local_lut_source`, post-apply topology proven, RW repair OK, Vivado fast gate/equivalence clean, Fmax `107.642626 -> 108.026358 MHz`. |

## Step Durations

| DCP | Total | Open DCP | RW reload | Timing/critical paths | RW plan | RW apply | Vivado repair/save/promotion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rosetta digit | 52.777s | 30.713s | 3.203s | 6.068s | 7.201s | n/a | n/a |
| vtr_mcml | 385.084s | 104.488s | 7.102s | 45.143s | 171.746s | 7.439s | failed Vivado repair 42.606s |
| rosetta 3D | 58.743s | 29.292s | 2.494s | 7.408s | 14.430s | n/a | n/a |
| amd mini | 58.710s | 25.757s | 1.976s | 2.753s | 23.700s | n/a | n/a |
| ispd16 | 779.805s | 248.874s | 48.089s | 65.938s | 99.681s | 43.677s | fast gate 91.353s + save 83.629s |

Most expensive parts were Vivado checkpoint open/reopen, RW planning on `vtr_mcml`, and full candidate signoff/save on `ispd16`.

## Remaining Gaps

I would not call `ff_driver_fanout_replication_v1` fully production-ready yet.

- `vtr_mcml` is the most important new gap: grouped sink proof now works well enough to create an exact controlled topology, but Vivado targeted route repair fails. Need a targeted route-failure probe on the preserved candidate to classify whether this is a bad site/BEL choice, missing route-repair scope, over-aggressive grouped sink movement, or a genuine unroutable topology.
- `rosetta_3d` still lacks a true large-fanout implementation. It now reports bounded large-fanout evidence instead of a blunt cap, but it does not yet construct a provable bounded moved/rest partition for the 174-sink case.
- `rosetta_digit` is a good lone-FF rejection, not a proof that all clustered replication fails. The useful data case now points to compound source+FF cloning, not lone FF cloning.
- Runtime is high on large DCPs, especially `vtr_mcml` planning. The grouped sink resolver is correct-first; it may need caching/indexing by site/net before calling this production at scale.

## Cleanup

Deleted unneeded generated DCPs from rejected run outputs and `_work` scratch. Kept:

- `tools/phase6/outputs/20260511T203702823773Z/vtr_mcml_2025.1/replicate.clustered.medium/preserved_candidates/0001_vivado_route_repair_failed_scratch_1.dcp`
- `tools/phase6/outputs/20260511T203702823773Z/vtr_mcml_2025.1/replicate.clustered.medium/preserved_candidates/0001_vivado_route_repair_failed_scratch_1.edf`
- `tools/phase6/outputs/20260511T204626088159Z/ispd16_example2_2025.1/replicate.clustered.medium/official_output.dcp`
- `tools/phase6/outputs/20260511T204626088159Z/ispd16_example2_2025.1/replicate.clustered.medium/official_output.edf`

The vtr preserved pair is kept because it is the only artifact that can explain the unresolved Vivado route-repair failure. The ispd16 official output is kept because it is the promoted positive-Fmax result.
