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
