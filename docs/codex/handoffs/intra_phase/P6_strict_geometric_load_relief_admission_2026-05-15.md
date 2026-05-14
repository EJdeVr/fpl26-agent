# P6 Strict Geometric Load-Relief Admission Handoff

## Context
- Started from clean git status at `a3d8dc5` (`Rank FF timing candidates by effective value`).
- Prior load-relief admission could require TimingModel proof when the critical sink stayed on the original net.
- Goal: admit only strictly proven geometric load-relief for FF/LUT/short-cone before TimingModel, without weakening route, hold, pulse, equivalence, certificate, boundary, or Vivado gates.

## Code Changes
- `LoadReliefPathImpact`
  - Added a moved-branch outlier proof term: the replica branch centroid must be farther from the retained critical branch than the retained branch itself, normalized by sink span.
  - Strict pre-timing load relief now requires: critical sink remains original, source fanout drops, route/span reduction clears the configured threshold, moved branch outlier score clears the configured threshold, and boundary proof is clean.
  - Emits `load_relief_moved_branch_outlier_score` alongside existing `path_impact_proof_kind`, `load_relief_route_span_reduction`, and `load_relief_fanout_drop`.
  - Keeps the old TimingModel-gated code path available when `load_relief_requires_timing_model` is explicitly enabled.
- FF/LUT/short-cone scoring
  - Strict geometric load-relief candidates now receive the `strict_geometric_load_relief` soft flag, making them `MODEL_ELIGIBLE` instead of fully green Vivado candidates.
  - Non-proven non-critical moves still hard reject through the existing no-path-impact reasons.
  - Tactic-local load-relief evidence and timing threshold maps include the new outlier score/threshold.
- Planner contract/config
  - Added `load_relief_min_moved_branch_outlier_score` to action params, selected planner caps, worker validation, certificate schema, and fixtures.
  - Set small/medium `load_relief_requires_timing_model: false` after adding the strict geometric proof.

## Verification
- Requested unit slice:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Result: `180 passed, 47 subtests passed`.
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Sandboxed compile hit the known RapidWright jar access-denied failure; outside-sandbox direct compile passed.
- `git diff --check` passed, with only existing CRLF conversion warnings.

## Notes
- TimingModel remains planner-only. It can still rank/demote these candidates, but it is not admission truth or signoff.
- No benchmark-specific code was added.
- No FF/LUT/short-cone boundary safety, apply, certificate, route, hold, pulse, or equivalence semantics were weakened.
