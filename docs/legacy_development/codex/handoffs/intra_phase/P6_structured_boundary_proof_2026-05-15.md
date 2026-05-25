# P6 Structured Boundary Proof Deepening - 2026-05-15

## Scope
- Added shared Java `BoundaryProof` planner evidence for FF/LUT/short-cone boundary reconnect decisions.
- Kept the proof functional-only: it says a clone boundary can be reconnected or reproduced, not that timing improves.
- Left equivalent-driver sandbox pruning unchanged; no extra sandbox or Vivado attempts were added.

## Code Changes
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/BoundaryProof.java` converts existing bounded `BoundaryEvidence` rows into structured route class, repairability, site-local reproducibility, BEL pin compatibility, site-wire, confidence, soft-flag, and rejection fields.
- `FfBoundaryPlanner` emits structured proof for D/C/CE/SR boundary pins. The D input remains the functional data-boundary proof; safe FF control-boundary pins are marked reconnectable without softening true unsafe D-boundary cases.
- `LutBoundaryPlanner` emits one proof row per used LUT input, and `LutReplicationScoring` rejects candidates whose proof summary is not functionally repairable/reproducible.
- `ShortConeBoundaryPlanner` emits one proof row per external cone boundary input, and `ShortConeReplicationScoring` carries the proof summary into plan evidence.
- `ReplicationCandidateEnvelope` now forwards boundary proof aggregate fields and proof rows into candidate summaries.

## Verification
- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - `105 passed, 6 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - `214 passed, 63 subtests passed`
- Direct Java compile with `javac` and `fpl26_agent.config.discover_rapidwright_jar()` passed outside the sandbox after the known sandbox-only RapidWright jar `AccessDeniedException`.

## Focused Benchmark Evidence
- Forced FF smoke:
  - Run: `20260515T113540224181Z`
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm ff_driver_fanout_replication_v1 --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T113540224181Z.json`
  - Plan: `tools/phase6/outputs/20260515T113540224181Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Outcome: valid no-apply rejection by `cross_tactic_insufficient_rank_score`; the representative FF candidate has `boundary_proof_status=proven`, D route class `external`, and C/CE/R boundary pins marked reconnectable, so the rejection is not a coarse boundary-proof failure.
- Mixed short-cone smoke:
  - Run: `20260515T113829185439Z`
  - Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260515T113829185439Z.json`
  - Timeline: `tools/phase6/outputs/20260515T113829185439Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/timeline.md`
  - Plan: `tools/phase6/outputs/20260515T113829185439Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
  - Apply: `tools/phase6/outputs/20260515T113829185439Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
  - Certificate: `tools/phase6/outputs/20260515T113829185439Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260515T113829185439Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
  - Equivalence: `tools/phase6/outputs/20260515T113829185439Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/equivalence/logicnets_jscl_2025.1/20260515T113829185439Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`
  - Outcome: promoted short-cone candidate, Fmax `403.551251 -> 404.530744 MHz` (`+0.979493 MHz`), fast-gate route/hold/pulse clean, certificate written, equivalence `PASS`. Plan evidence includes six external, externally repairable boundary proofs and aggregate `boundary_proof_status=proven`.

## Remaining Notes
- Boundary proof still fails closed if the existing bounded evidence cannot prove external repairability or site-local reproducibility. This is intentional to avoid heuristic unlocking and runtime blow-up.
- The vtr forced-FF smoke confirms the new proof is emitted for FF targets, but the candidate is still filtered by existing timing/rank confidence. That is a planner ranking decision, not a boundary-connectivity failure.
