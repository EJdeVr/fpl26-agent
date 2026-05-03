# P3 FeatureSnapshot QA polish handoff

## Scope completed
- Tightened `fanout_cluster_score` as a normalized `[0, 1]` feature across the Java DTO output, Python worker-response validator, final `FeatureSnapshot` assembly, and JSON schema.
- Replaced worker-side sink clustering from mean pairwise dispersion with deterministic two-cluster sink separability.
- Rejected non-finite numeric policy and feature-extraction config thresholds.
- Preserved Phase 3 scope: no policy ranking, recipes, promotion gates, LLM calls, or action admission were added.

## Formula
- Collect placed sink tile coordinates for each critical high-fanout non-clock net.
- Return `0.0` for no hot nets, fewer than two placed sinks, or one sink location.
- Sort points deterministically, seed two clusters with the farthest-apart sink points, and assign every sink to the nearest seed.
- Compute centroid separation normalized by sink bounding-box span.
- Multiply by a balance penalty and a compactness penalty based on within-cluster centroid distance, then bound to `[0, 1]`.
- The `policy.fanout_cluster_score_min` threshold remains `0.65`; the feature semantics were corrected instead of masking the issue by changing policy config.

## Files changed
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/features/snapshot.py`
- `src/fpl26_agent/config.py`
- `schemas/feature_snapshot.schema.json`
- `tests/unit/test_worker_feature_source.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_feature_snapshot_pipeline.py`
- `tests/unit/test_config.py`
- `tests/golden/test_feature_snapshot_schema.py`
- `tests/unit/fixtures/invalid_config_inf_feature_threshold.yaml`
- `tests/unit/fixtures/invalid_config_nan_policy_threshold.yaml`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P3_feature_snapshot_QA_polish_2026-05-02.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_worker_feature_source tests.unit.test_rw_worker_client tests.unit.test_feature_snapshot_pipeline tests.unit.test_config` -> passed, 46 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 95 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 11 tests.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 14 tests, 2 skipped.
- `gradle -p java/rw_worker test` -> unavailable: `gradle` is not installed or not on `PATH`; no Gradle wrapper is present.

## External-tool limits and remaining risks
- Java was exercised through the existing Python integration tests, which compile and run the worker with `javac`/`java`; no direct Java unit harness exists for synthetic sink coordinates in this repo.
- The sink-cluster algorithm is covered by executable Python formula regression plus Java source guards.
