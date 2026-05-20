# Sandbox Bounded Affected-Path Resolver - 2026-05-21

## Scope Completed
- Added the bounded affected-path resolver foundation:
  - `SandboxAffectedPathResolver`
  - `SandboxResolvedPathProbe`
  - `SandboxProbeCoverageSummary`
- Wired resolver output into `SandboxTimingMeasurement` before existing skeleton timing selection.
- Added `probe_coverage_summary` evidence under sandbox route/timing evidence without changing `SandboxComparator` policy.
- Added one public/config action knob: `clustered_sandbox_probe_budget`.
- Propagated the new knob through:
  - action presets
  - Python normalization and worker-client validation
  - Java `ReplicationActionParams`
  - sandbox request/context plumbing
  - certificate schema and fixture/test payloads

## Design Notes
- The resolver is bounded and semantic-seed-driven:
  - input is diverse Vivado/RW critical skeletons plus `SandboxAffectedBranchSeed` records from tactic plans and repair-scope audit.
  - only full worker critical paths that cross an affected branch become resolved probes.
  - unresolved seeds are coverage evidence, not timing evidence.
- The resolver does not call full-design RapidWright max-delay APIs and does not enumerate all fanout sinks.
- `clustered_sandbox_probe_budget` is the only external knob. Derived internal caps are logged in coverage evidence:
  - Vivado path reserve
  - semantic seed cap
  - endpoint cap per branch
  - high-fanout sample cap
  - repair-audit cap
  - final full-path cap
- The comparator still chooses by existing bounded ensemble score. This seam adds coverage-bearing resolver input, not a new ranking policy.

## Verification
- Replay baseline:
  - `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage5_vtr_prechange_summary.json`
  - `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage5_vtr_post_resolver_summary.json`
- Focused resolver harness:
  - `python -m pytest tests/unit/test_clustered_replication.py::ClusteredReplicationPlanningTests::test_sandbox_affected_path_resolver_is_bounded_and_evidence_bearing -q`
- Required prompt suite:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py tests/unit/test_action_presets.py -q`
  - Result: `202 passed, 104 subtests passed`
- Direct Java compile:
  - `javac` over all `java/rw_worker/src/main/java/**/*.java` with the discovered RapidWright standalone JAR.
  - Result: `javac_returncode 0`

## Replay Observation
- The post-change replay still parses the latest replayable VTR artifact.
- That artifact predates this resolver model and still reports the older `physical_diff_probe_union_worst_rw_delay` evidence from its saved plan JSON. It is useful as a backward-compatible parsing check, not as evidence of new resolver behavior.
- The artifact’s baseline critical paths remain non-diverse: all 64 paths share the same startpoint, endpoint, and first branch.

## Open Risks / Next Step
- This resolver currently resolves affected branch seeds only when an existing critical-path skeleton crosses the branch. It does not yet discover new endpoints outside the supplied skeleton set.
- The next bounded seam should exercise a fresh sandbox-enabled plan to confirm new `probe_coverage_summary` evidence appears, then decide whether sibling/cone reserve expansion is needed on top of diverse Vivado paths and semantic seeds.
- No benchmark was run in this seam.
