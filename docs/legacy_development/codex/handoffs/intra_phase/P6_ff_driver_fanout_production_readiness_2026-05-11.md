# P6 FF-Driver Fanout Production Readiness - 2026-05-11

## Scope
- Target algorithm: `ff_driver_fanout_replication_v1`.
- Main scenario: `replicate.clustered.medium` with FF-only forced.
- DCPs covered:
  - `amd_mini-isp_2025.1.dcp`
  - `rosetta_digit-recognition_2025.1.dcp`
  - `rosetta_3d-rendering_2025.1.dcp`

## Implementation changes
- RW planner now ranks all viable FF-driver fanout candidates instead of returning the first viable critical-path FF scope.
- Controller records failed clustered-replication `scope_digest` values per action and passes them back as `suppressed_scope_digests`, allowing medium search to try the next ranked FF scope after a clean-but-rejected mutation.
- FF planner records diagnostic fields in successful plans: `planner_score`, `candidate_rank`, `candidate_object_pool_count`, and `planner_score_components`.
- FF planner now classifies unsafe clock/static/control-like/fixed-route source nets before sink recovery, so control fanouts are not hidden behind ambiguous LUT-site sink recovery.
- FF placement target search prefers same physical placement family for fabric sources. This prevents SLICE FF candidates from being scored against LAGUNA register sites.
- FF apply payloads now include diagnostic-only `placement_intent_evidence`, comparing planned placement targets to the actual replica placement chosen by RapidWright `FanOutOptimization`.

## Validation
- Unit tests:
  - `python -m pytest tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py`
  - Result: `95 passed`.
- Python compile:
  - `python -m compileall src/fpl26_agent/sessions/rw_worker_client.py src/fpl26_agent/controller.py src/fpl26_agent/recipes/clustered_replication.py`
  - Result: passed.
- Java compile:
  - `javac -cp <rapidwright-2025.2.1-standalone-win64.jar> -d tools/phase6/_work/rw_worker_classes <rw worker sources>`
  - Result: exit code 0. Java 21 still prints a ZipFileSystem `AccessDeniedException` while closing the RapidWright JAR; classes are emitted.

## Benchmark evidence
### `rosetta_digit-recognition_2025.1`
- Run ID: `20260511T125423118381Z`.
- Result: `succeeded`, `no_executable_action`, 2 candidates, 0 promoted.
- Candidate 1:
  - Real FF split on `grp_DigitRec_Pipeline_VITIS_LOOP_178_2_fu_776/global_training_set_load_reg_605_reg[83]`.
  - Source net: `...global_training_set_load_reg_605_reg[255]_0[83]`.
  - Route/hold/pulse clean. Hold WNS `0.028 ns`, pulse violations `0`.
  - Certificate written and schema-valid before promotion rejection.
  - Fmax delta: `-80.931287 MHz`, WNS delta `-0.771 ns`.
- Artifact-backed physical reason:
  - Plan intended a 20-sink fanout split with a 2-sink critical replica cluster in clock region `X2Y0`.
  - Planned target after fabric filtering: `SLICE_X55Y8/AFF`.
  - RapidWright `FanOutOptimization` actually placed the replica at `SLICE_X58Y117/AFF`, clock region `X2Y1`, 112 site units from the planned target.
  - Planned partition was 18 original / 2 replica. Actual certificate partition was 8 original / 12 replica.
  - Vivado repair scope was correct and bounded to the original source net, replica net, and safe data boundary net `global_training_set_q0[83]`.
  - The failure is not route legality or certificate validity. The only unique safe FF scope is physically unhelpful because the available `FanOutOptimization` API chooses its own placement and sink repartitioning, which did not match the critical cluster the planner identified.
- Candidate 2:
  - Planner suppressed the already-attempted scope and found no second unique viable FF scope.
  - Rejection counts: `suppressed_replication_scope: 2`, `unrecoverable_source_net_sinks: 30`, `unsafe_replication_source_net: 6`, `unsupported_replication_driver: 12`.

### `amd_mini-isp_2025.1`
- Run ID: `20260511T125717865299Z`.
- Result: `succeeded`, `no_executable_action`, 1 planning rejection, 0 promoted.
- Planner rejection counts:
  - `unsafe_replication_source_net: 80`
  - `unrecoverable_source_net_sinks: 24`
  - `unsupported_replication_driver: 20`
- Exact top FF evidence:
  - `isp_int/skidbuffer2_inst/skid_tvalid_reg` drives `isp_int/skidbuffer2_inst/skid_tvalid`.
  - Primitive `FDRE`, fanout `184`, name class `control_like`.
  - Rejected before sink recovery as unsafe for FF fanout replication.
- Final interpretation:
  - The critical fanout available to FF-driver replication is valid/ready/control-like, not data fanout. Replicating it would add control routing and hold risk outside the intended FF data-fanout split.

### `rosetta_3d-rendering_2025.1`
- Run ID: `20260511T125801986580Z`.
- Result: `succeeded`, `no_executable_action`, 1 planning rejection, 0 promoted.
- Planner rejection counts:
  - `unrecoverable_source_net_sinks: 200`
  - `unsupported_replication_driver: 20`
- Exact top FF evidence:
  - `grp_zculling_fu_2040/grp_zculling_Pipeline_ZCULLING_fu_1074/fragments_x_load_reg_6451_reg[1]_rep__1`
  - Source net `...fragments_x_load_reg_6451_reg[1]_rep__1_n_6`
  - Primitive `FDRE`, fanout `174`, name class `data_like`.
  - Rejected because routed site pin `A6` maps to ambiguous logical sink identities.
- Final interpretation:
  - This DCP has an attractive high-fanout FF data net, but the current certificate model requires full logical sink recovery before mutation. The physical sink site pin aliases multiple logical LUT inputs, so the planner cannot prove exact pre/post sink coverage without weakening equivalence evidence.

## Remaining production boundary
- `ff_driver_fanout_replication_v1` is route viable and certificate valid on real hardware state, but positive-Fmax promotion was not found on these three DCPs.
- The main algorithmic limit is the official RapidWright `FanOutOptimization.cutFanOutOfRoutedNet(...)` contract: it exposes `splitByCount` and `onlyUseEmptySites`, not caller-selected sink groups or replica placement.
- A future improvement would be a separate controlled FF-clone ECO path using explicit `ECOTools` disconnect/connect plus planned placement. That is a broader topology-edit implementation and must carry the same certificate, route repair, hold, pulse, and equivalence gates.

## Addendum - controlled-clone search hardening
- Later on 2026-05-11 the controlled FF-clone path was added and the planner was hardened so controlled-clone failures are candidate-level rejections, not whole-algorithm exits.
- Latest `rosetta_digit-recognition_2025.1` run `20260511T160159153910Z`: 12 source objects considered; 32 controlled FF-clone topologies for the only recoverable data FDRE fanout were rejected before mutation with `unproven_d_boundary_physical_evidence` for D net `global_training_set_q0[83]`. A tagged `FanOutOptimization` fallback baseline then ran; it stayed route/hold/pulse clean and produced certificate evidence, but actual replica placement landed at `SLICE_X54Y102/AFF` instead of planned `SLICE_X55Y7/AFF` and Fmax was unchanged. This is a bounded FF-driver rejection plus fallback-baseline result, not merely the first bad controlled placement.
- Latest `amd_mini-isp_2025.1` run `20260511T160454544160Z`: still correctly rejects `skid_tvalid` as control/valid-like (`unsafe_replication_source_net`) before mutation.
- Latest `rosetta_3d-rendering_2025.1` run `20260511T160539571629Z`: still correctly rejects the top data-like FDRE fanout because sink ownership is ambiguous at site pin `A6`.
- The remaining algorithmic work is not to accept `no_contest_fmax_gain`; it is to improve provable D-boundary evidence or ambiguous sink recovery when the DCP state can actually prove those nets/pins.

## Addendum - boundary evidence refinement
- Later run `20260511T163545098425Z` refined the `rosetta_digit-recognition_2025.1` D-boundary failure from generic `unproven_d_boundary_physical_evidence` to `site_local_or_unrouted_d_boundary`. The D net `global_training_set_q0[83]` has no physical source pins, no physical sink pins, no PIPs, source site wire `FFMUXF2_OUT2`, and no inter-site route evidence in RapidWright. The planner rejected all 32 controlled topologies before mutation and suppressed the generic `FanOutOptimization` fallback for this proven D-boundary condition.
- Run `20260511T163709182984Z` kept `amd_mini-isp_2025.1` safely rejected as control/valid-like (`skid_tvalid`), with no data-FF mutation attempted.
- Run `20260511T163755331008Z` kept `rosetta_3d-rendering_2025.1` rejected for exact sink-ownership ambiguity, now with a `sink_recovery_ambiguity` report listing candidate logical pins, checked evidence sources, and per-candidate BEL/site-wire/EDIF evidence for site pin `A6`.

## Addendum - five-DCP FF-only production-readiness pass
- `rosetta_digit-recognition_2025.1`, run `20260511T180311341215Z`: controlled search considered 4 FF sources, 40 sink partitions, and 160 legal site/BEL choices. All controlled candidates for the real data fanout reject on `global_training_set_q0[83]` as `site_local_or_unrouted_d_boundary`; D-source evidence classifies it as `local_mux_source` at `FFMUXF2_OUT2`, planner decision `compound_ff_clone_required`.
- `amd_mini-isp_2025.1`, run `20260511T172932269165Z`: still a correct data-FF rejection. Top FF opportunity is `skid_tvalid`, planner decision `control_or_valid_source_out_of_scope`; no controlled candidates are evaluated.
- `rosetta_3d-rendering_2025.1`, run `20260511T173139652037Z`: stricter site-wire/BEL/EDIF sink recovery resolves the old `A6` over-counting issue enough to recover the full FDRE fanout, but the recovered source has 174 logical sinks and exceeds the medium FF-only `max_candidate_sinks=96` cap, so planning rejects before mutation with `ff_candidate_sink_count_exceeds_cap`.
- `ispd16_example2_2025.1`, run `20260511T180422350400Z`: real FDRE fanout `inst_672/Q -> net_519` evaluates 80 sink partitions and 320 legal site/BEL choices. All reject on D net `net_450386`, now classified as a site-local `local_lut_source` driven by same-site `LUT6` `inst_447899`, planner decision `compound_ff_clone_required`.
- `vtr_mcml_2025.1`, run `20260511T175259651253Z`: no controlled FF candidate. The top FDRE source remains `sink_ownership_unproven`; after strict site-wire/BEL/EDIF cross-check, physical site pin `F5` still has two surviving logical candidates, so mutation remains unsafe.
- Net conclusion: the FF-driver data-fanout tactic is safer and more explainable, but it has not produced a positive-Fmax candidate on these five DCPs. The strongest remaining next step is not looser certificates; it is either compound source+FF cloning for local D-source cases or separate tactics for non-FF/CARRY/LUT/control-dominated pressure.
