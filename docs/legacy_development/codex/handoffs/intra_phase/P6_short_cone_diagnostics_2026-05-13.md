# P6 Short-Cone Diagnostics, Pruning Evidence, And Search Summaries - 2026-05-13

## Context
- Continued from `P6_short_cone_controlled_apply_2026-05-13.md`.
- Goal: make short-cone planning/apply/no-gain outcomes explainable, so benchmark artifacts do not collapse to a vague `no_contest_fmax_gain`.
- TimingModel evidence remains comparative planner evidence only. It is not certificate truth and is not comparable to Vivado Fmax/WNS.

## Changes
- Added short-cone search counters and artifact aliases:
  - `short_cone_search_summary`
  - `short_cone_candidate_score_components`
  - `short_cone_boundary_evidence`
  - `short_cone_timing_estimate`
  - `short_cone_pre_apply_admission`
  - `short_cone_actual_topology`
- Search summaries now expose sources searched, cones discovered, cones rejected by source/discovery/boundary, partitions evaluated, placements evaluated, timing estimates evaluated, timing-pruned candidates, accepted/rejected candidate topologies, applied/promoted/rejected placeholders, active caps, and timing-estimate params.
- Short-cone scoring now records active topology thresholds, active caps, boundary/internal/marginal-benefit diagnostics, geometry slack status, and short-cone-specific rejection reasons:
  - `short_cone_source_control_like`
  - `short_cone_boundary_unresolved`
  - `short_cone_boundary_fixed_route`
  - `short_cone_boundary_cost_unfavorable`
  - `short_cone_timing_estimate_strongly_unfavorable`
  - `short_cone_internal_cost_dominates_output_savings`
  - `short_cone_clone_count_no_marginal_benefit`
  - `short_cone_no_legal_cone_placement`
- Timing-pruned short-cone candidates retain shared `rw_timing_*` planner evidence but also get short-cone-facing aliases; incomplete TimingModel estimates continue to log not-pruned evidence.
- Short-cone post-apply proof now nests `short_cone_actual_topology` inside the variant proof for promotion/diagnostic consumers.
- Promotion gate can diagnose `short_cone_replication_v1` no-gain certificates with short-cone physical reasons instead of returning only `no_contest_fmax_gain`. It still does not inspect generic `rw_timing` keys and does not treat TimingModel evidence as signoff truth.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCertificateBuilder.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationPlanner.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationScoring.java`
- `src/fpl26_agent/validation/promotion_gate.py`
- `tests/unit/test_worker_feature_source.py`
- `tests/unit/test_promotion_gate.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/repo_map.md`

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_promotion_gate.py -q` -> passed, 108 tests, 9 subtests.
- `python -m unittest tests.integration.test_rw_worker_lifecycle -q` -> passed, 4 tests; this compiled and launched the Java worker through the existing `javac` helper.
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py tests/unit/test_promotion_gate.py -q` -> passed, 209 tests, 64 subtests.
- `.\gradlew -p java\rw_worker compileJava` -> unavailable in this checkout: repo root has no `gradlew`.

## Notes For Next Seam
- `short_cone_search_summary` is generated before promotion, so `promoted` remains a placeholder until a higher-level benchmark artifact annotates final promotion outcome.
- The promotion gate now has short-cone no-gain diagnosis, but it intentionally only uses certificate/proof-stage aliases, not raw TimingModel keys.
- No post-RWRoute timing probe was added.
