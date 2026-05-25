# P6 Review QA Cleanup - 2026-05-15

## Scope
- Follow-up from review-only QA of the first four clustered-replication seams.
- Fixed the two actionable low-risk issues found:
  - placement quality evidence could be misread because `placement_quality_score` meant target BEL-local quality in target maps but blended geometry/BEL quality in candidate components;
  - BEL-local and FF-local ranker tests relied too heavily on source-order checks without a direct synthetic ordering assertion.

## Code Changes
- `ReplicationModels.PlacementTarget.toMap(...)`
  - Adds `target_placement_quality_score`.
  - Adds `placement_quality_score_scope=bel_local_target` for target maps.
- `PlacementSearch.putPlacementQualityEvidence(...)`
  - Adds `combined_placement_quality_score`.
  - Adds `target_placement_quality_score`.
  - Adds `placement_quality_score_scope`, using `geometry_bel_blended_candidate` when scoring already supplied the candidate-level blended score and `bel_local_target_mean` otherwise.
  - Adds `placement_quality_score_units=normalized_0_to_1`.
- `ReplicationCandidateEnvelope`
  - Candidate summaries now expose the same explicit score-scope fields.
- `tests/unit/test_worker_feature_source.py`
  - Adds synthetic same-distance target ordering proof where lexicographic order would choose `AFF2`, but BEL-local quality chooses the better target.
  - Adds synthetic FF local ranking proof where an incomplete-but-better effective score ranks above a complete-but-poor candidate, with completeness retained as tie-break evidence.
- Repo memory updated:
  - `docs/codex/interface_inventory.md`
  - `docs/codex/dependency_map.md`
  - `docs/codex/test_inventory.md`

## Verification
- Focused source test:
  - `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Result: `103 passed, 6 subtests passed`.
- Full clustered-replication unit/golden slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py tests/golden/test_replication_certificate_schema.py -q`
  - Result: `222 passed, 67 subtests passed`.
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Result: passed outside sandbox. The first sandboxed compile reproduced the known RapidWright standalone jar `AccessDeniedException`; approved outside-sandbox compile passed.
- Focused benchmark smoke:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
  - Run ID: `20260515T094508473776Z`.
  - Result: succeeded, `Candidates: 1`, `Promoted: 1`, delta Fmax `+0.155375 MHz`, equivalence PASS.
  - Plan evidence:
    - target `SLICE_X58Y87/BFF`
    - target map `placement_quality_score_scope=bel_local_target`, `target_placement_quality_score=0.925`
    - candidate components `placement_quality_score_scope=geometry_bel_blended_candidate`, `combined_placement_quality_score=0.986072`, `placement_quality_score_units=normalized_0_to_1`
    - FF local rank policy `effective_timing_value_before_completeness_v1`, effective score `0.171093`
  - Gate evidence:
    - route/hold/pulse fast gate clean
    - equivalence PASS
    - certificate written

## Notes
- No placement/ranking semantics were intentionally changed; the patch clarifies evidence units and tightens tests around the already-implemented rank ordering.
- No Vivado/certificate/hold/pulse/equivalence gates were weakened.
