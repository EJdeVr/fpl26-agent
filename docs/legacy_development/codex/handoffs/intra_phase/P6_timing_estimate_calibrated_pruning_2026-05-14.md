# P6 TimingModel Calibrated Pruning Handoff

Date: 2026-05-14

## Summary
- Changed TimingModel pruning policy values from the previous `hard`/`rank_only`/`artifact_only` placeholder set to:
  - `strong_only`
  - `boundary_hard`
  - `score_only`
- Updated small/medium clustered-replication presets to default to `timing_estimate_pruning_mode: strong_only`.
- Reworked `TimingEstimatePruning` so complete strongly unfavorable estimates still hard-prune by default, while boundary-cost and no-marginal-benefit TimingModel concerns become ranking penalties under `strong_only`.
- Added shared evidence fields:
  - `rw_timing_pruning_mode`
  - `rw_timing_rank_penalty_reason`
  - `rw_timing_rank_penalty_score`
  - `rw_timing_rank_penalty_applied`
  - `rw_timing_candidate_ordering_score_before_rank_penalty`
- Preserved existing pre-apply/not-signoff evidence (`rw_timing_design_state`, `rw_timing_not_post_route_signoff`, `rw_timing_baseline_status`, `not_signoff_truth`, `approximate_planner_evidence`) and kept TimingModel out of promotion/certificate signoff gates.

## Files Touched
- `configs/action_presets.yaml`
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `schemas/replication_certificate.schema.json`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimatePruning.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplicationScoring.java`
- Focused unit fixture/source tests and repo memory.

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Result: `162 passed, 45 subtests passed`
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_rw_worker_client.py -q`
  - Result: `32 passed, 16 subtests passed`
- Direct Java worker compile with `javac`, RapidWright jar discovered by `fpl26_agent.config.discover_rapidwright_jar()`, classes output to `java/rw_worker/build/classes/java/main`
  - Sandboxed compile first exposed a Java refactor slip, then hit the known RapidWright jar `AccessDenied` close-path issue.
  - Reran outside the sandbox with approval.
  - Result: passed cleanly.

## Notes
- No Vivado benchmark/smoke was run for this seam; this was a planner-evidence/config behavior change.
- `boundary_hard` retains the old broad-hard behavior for teams that want it explicitly.
- `score_only` keeps TimingModel fully non-pruning and uses rank penalties only.
- `promotion_gate.py`, RouteRepair, certificates, equivalence, Vivado route/hold/pulse/Fmax gates remain unchanged.
