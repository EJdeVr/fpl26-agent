# P6 short-cone LUT output net fix handoff

## Scope Completed
- Started from clean checkpoint `61c6a99` (`Record LUT runtime regression benchmarks`); no pre-existing dirty worktree changes were present.
- Fixed the short-cone LUT output-source wiring bug exposed by forced `logicnets_jscl_2025.1`.
- Preserved the existing short-cone boundary-input behavior, post-apply topology checks, sink partition proof, certificate validation, and promotion gates.
- Added focused source/unit coverage for parent-scope short-cone LUT output nets and helper usage.
- Reran the requested `logicnets_jscl_2025.1` short-cone benchmark smoke. The final run promoted.

## Code Changes
- `LutCellReplication` now exposes reusable LUT output wiring helpers:
  - `replicaOutputNetName(...)`
  - `siblingLogicalNetName(...)`
  - `connectLutOutputPin(...)`
- `ShortConeReplication` now creates cloned LUT root/internal output nets in the source/clone parent hierarchy and drives them through `LutCellReplication.connectLutOutputPin(...)`.
- Short-cone output-side generic `ECOTools.connectNet(...)` usage was removed for LUT output source pins. Boundary input and internal sink connects remain on the existing generic path.
- Replica net local names are sanitized from the EDIF leaf instance name, so short-cone output/internal nets are not created below the cloned primitive leaf cell path.

## Certificate/Schema Follow-Up
- The benchmark exposed certificate schema drift after the wiring bug was fixed:
  - Java emitted `short_cone_actual_topology`, but the schema did not allow it.
  - Short-cone placement proof entries included `cone_copy_id` and `cone_cell_id`, but the schema did not allow them.
- Updated `schemas/replication_certificate.schema.json` and `src/fpl26_agent/validation/recipe_certificates.py` so rich short-cone actual-topology proof remains strict and certificate equivalence can validate it.
- `ReplicationCertificateBuilder` now normalizes a planner-only rejected pre-apply admission status to proof-stage `status: planned`, while preserving the raw value as `planner_pre_apply_admission_status`. This keeps certificate equivalence focused on the proven mutation topology instead of planner merit evidence.

## Tests
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Passed: `184 passed, 61 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/golden/test_replication_certificate_schema.py -q`
  - Passed: `192 passed, 65 subtests passed`
- `.\gradlew -p java\rw_worker compileJava` was unavailable at repo root.
- `gradle -p java\rw_worker compileJava` was unavailable on `PATH`.
- The benchmark `--compile-worker always` path compiled the Java worker successfully.

## Benchmark Smoke
- Command:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm short_cone_replication_v1 --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
- First sandbox attempt failed before Vivado startup with the known `load_features` issue, then was rerun outside the sandbox.
- Final promoted run:
  - Run ID: `20260513T193436886554Z`
  - Elapsed: `207.859s`
  - Candidates: `1`
  - Promoted: `1`
  - Vivado opens: `2`
  - RapidWright reloads: `2`
- Key result:
  - No `post_apply_replica_q_net_mismatch`.
  - No `Index 4 out of bounds`.
  - Route repair succeeded.
  - Hold gate passed: `hold_wns_ns=0.077`.
  - Contest improved: fmax `403.551251 -> 404.530744`, WNS `-0.978 -> -0.972`.
  - Equivalence passed with `failure_reason_code=recipe_certificate_match`.

## Important Artifacts
- Summary:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260513T193436886554Z.md`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260513T193436886554Z.json`
- Timeline:
  - `tools/phase6/outputs/20260513T193436886554Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
  - `tools/phase6/outputs/20260513T193436886554Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.json`
- Plan/apply:
  - `tools/phase6/outputs/20260513T193436886554Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - `tools/phase6/outputs/20260513T193436886554Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Candidate/certificate/equivalence:
  - `tools/phase6/outputs/20260513T193436886554Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260513T193436886554Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.candidate.json`
  - `tools/phase6/outputs/20260513T193436886554Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260513T193436886554Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
  - `tools/phase6/outputs/20260513T193436886554Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/equivalence/logicnets_jscl_2025.1/20260513T193436886554Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`

## Wiring Evidence
- Root output net in the final certificate/apply artifacts:
  - `layer0_inst/layer0_N25_inst/data_out[76]_i_19_cone_rep0_short_cone_root_fanout`
- Root output driver pin:
  - `layer0_inst/layer0_N25_inst/data_out[76]_i_19_cone_rep0/O`
- This proves the root output net is a parent-scope sibling logical net, not a child net under the cloned primitive leaf path.
- The output helper attaches both the EDIF output port and corresponding output site pin, including logical `O` to physical site-pin mapping.

## Cleanup
- Removed generated `.dcp` and `.edf` binaries from the current short-cone benchmark output/work roots after analysis.
- Kept JSON/MD/candidate/certificate/equivalence artifacts needed for handoff and future comparison.
- Older unrelated `_work` DCP files from prior runs were left untouched.

## Open Risks
- The schema update was discovered by the benchmark and is necessary for the richer short-cone certificate shape already emitted by Java. It broadens the allowed schema only for explicit short-cone actual-topology fields and keeps semantic validation strict.
- No TimingModel or post-route timing semantics were changed.
- No FF or standalone LUT replication behavior was changed beyond exposing the shared LUT output helper.

## Next Small Task
- Consider a tiny Java unit seam around `LutCellReplication.connectLutOutputPin(...)` if a future RapidWright test harness becomes available; current coverage is source-level plus promoted Vivado benchmark evidence.
