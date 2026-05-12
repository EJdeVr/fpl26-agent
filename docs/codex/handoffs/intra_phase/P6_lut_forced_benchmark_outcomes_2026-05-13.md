# P6 LUT Forced Benchmark Outcomes - 2026-05-13

## Scope
- Ran forced `lut_cell_replication_v1` medium benchmarks for:
  - `ispd16_example2_2025.1`
  - `rosetta_3d-rendering_2025.1`
  - `vtr_mcml_2025.1`
- Fixed two general issues exposed by benchmark artifacts:
  - LUT no-plan responses now surface the dominant LUT-specific rejection reason instead of the generic no-supported-candidate reason when the evidence is available.
  - LUT sink reassignment site-routing failures are now caught and reported as `post_apply_lut_sink_site_route_failed` instead of escaping as generic `replication_apply_failed`.
- Fixed a cross-language plan digest issue by making the critical-sink distance threshold exactly `0.0` and using a strict `<=` comparison. This avoids Java/Python float textual canonicalization drift for `1.0E-6` while preserving the real rule: the replica must be strictly closer to the critical sink.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Added `dominantLutRejectionReason()` so pre-apply no-plan responses report the dominant LUT source/sink/boundary/score reason.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplication.java`
  - Catches failed moved-sink site routing and turns it into proof evidence.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationContracts.java`
  - Adds `post_apply_lut_sink_site_route_failed` to explicit proof-failure reason mapping.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
  - Uses threshold `0.0` for strict critical-sink distance improvement.
- `src/fpl26_agent/validation/promotion_gate.py`
  - Mirrors the strict `<=` threshold rule for LUT no-gain diagnosis.
- `tests/unit/test_worker_feature_source.py`
  - Adds source-level coverage for dominant LUT rejection and sink-site route failure evidence.

## Benchmark Outcomes Inspected
- `ispd16_example2_2025.1`, final-code run `20260512T221351940646Z`
  - Outcome: rejected before mutation.
  - Reason: `replica_not_closer_to_critical_sink`.
  - Evidence: `lut_search_summary` showed `1080` score/diagnosis rejections, `20` sink-proof rejections, and `20` unsupported-driver rejections. No scratch candidate was applied.
- `rosetta_3d-rendering_2025.1`, final-code run `20260512T221757196782Z`
  - Outcome: rejected before mutation.
  - Reason: `lut_input_boundary_control_like`.
  - Evidence: `lut_search_summary` showed `2880` boundary-topology rejections, `60` sink-proof rejections, `20` source-class rejections, and `120` unsupported-driver rejections. No scratch candidate was applied.
- `vtr_mcml_2025.1`, final-code run `20260512T221102828472Z`
  - Outcome: rejected during controlled apply, before Vivado repair/signoff.
  - Reason: `post_apply_lut_sink_site_route_failed`.
  - Evidence: `rw_clustered_replication_apply_0001.json` reported the exact failed sink move:
    - unable to route pin `u_calc/dropSpin/scattererReflector/squareRoot1_6/denom0[31]_i_1/I1`
    - out of site `SLICE_X65Y75`
    - while moving replica group to the planned LUT replica output net.

## Validation
- Java worker compile:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/lut_final_compile/rw_worker_classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"`
  - Result: passed.
- Requested unit tests:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - Result: `149 passed, 59 subtests passed`.
- Additional touched-area test:
  - `python -m pytest tests/unit/test_promotion_gate.py -q`
  - Result: `32 passed, 3 subtests passed`.

## Cleanup Notes
- The interrupted rerun left Vivado/Python/Java processes running. Those processes were stopped manually.
- Generated DCP/EDF and temporary Java compile/debug directories from this benchmark/debug sequence were removed.
- During cleanup, generated JSON/Markdown benchmark artifacts from the temporary forced-run output directories were also removed. The inspected outcomes above are preserved in this handoff and the terminal transcript; no preserved candidate DCP remained needed for unresolved analysis.

## Remaining Gaps
- `vtr_mcml` shows a real LUT apply capability gap: the planner can find an attractive LUT split, but the current sink-move/apply path cannot reroute at least one selected sink out of its original site. Next work should either:
  - pre-prove movable sink site routing for LUT sink groups, or
  - route/debug the exact site-internal failure and prune such groups before apply.
- `rosetta_3d-rendering` currently rejects because LUT input boundaries are control-like; this is safe and evidence-backed, but it means LUT-only replication is not useful there under the current data-LUT tactic.
- `ispd16_example2` currently rejects because LUT replica placement is not closer to the critical sink; this is safe and evidence-backed.
