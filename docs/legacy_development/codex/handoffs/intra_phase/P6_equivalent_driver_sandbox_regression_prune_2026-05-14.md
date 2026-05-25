# P6 Equivalent-Driver Sandbox Regression Prune Handoff - 2026-05-14

## Summary
- Added the equivalent-driver sandbox regression selection rule.
- Mixed-mode ranking is otherwise unchanged:
  - generate the normal shared FF/equivalent-driver/short-cone/LUT candidate pool,
  - allocate the existing bounded TimingModel evidence,
  - rank with the existing cross-tactic comparator,
  - only if the initially selected leader is `equivalent_driver_rewire_v1`, inspect its post-rewire sandbox timing evidence.
- If the leader has:
  - `equivalent_driver_post_rewire_sandbox_enabled = true`,
  - `equivalent_driver_sandbox_status = complete`,
  - `equivalent_driver_sandbox_regression_detected = true`,
  then all equivalent-driver envelopes in that planning pass are timing-pruned with reason `equivalent_driver_post_rewire_sandbox_regression`.
- The selector then reranks the remaining already-generated candidate pool. It does not run sandbox timing for the second-best equivalent-driver candidate.
- Forced equivalent-driver mode now fails planning cleanly with `equivalent_driver_post_rewire_sandbox_regression` when sandbox regression prunes the entire forced pool.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tests/unit/test_worker_feature_source.py`

## Evidence Fields
- `equivalent_driver_sandbox_candidate_checked`
- `equivalent_driver_sandbox_pruned`
- `equivalent_driver_sandbox_prune_reason`
- `equivalent_driver_sandbox_pruned_all_equivalent_driver_candidates`
- `equivalent_driver_sandbox_pruned_equivalent_driver_count`
- `equivalent_driver_sandbox_pruned_index`
- `equivalent_driver_sandbox_leader_evidence`
- `cross_tactic_rank_before_sandbox`
- `cross_tactic_rank_after_sandbox`

## Verification
- Unit/source/schema slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py -q`
  - Result: `207 passed, 63 subtests passed`.
- Direct Java worker compile:
  - Discovered RapidWright standalone jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled all `java/rw_worker/src/main/java/**/*.java` with `javac`.
  - Output directory: `java/rw_worker/build/classes/java/main`.
  - Sandboxed compile hit the known RapidWright jar `AccessDeniedException`; rerun outside sandbox succeeded.
- `git diff --check` passed with only CRLF normalization warnings.

## Lifecycle Notes
- No new config keys were added.
- No FF/LUT/short-cone ranking behavior was changed.
- The prune rule consumes the planner-only sandbox evidence added in the previous seam; it does not add any Vivado signoff usage.
- Promotion gate remains free of `rw_timing` decisions.
- No lifecycle scratch DCP is created by this seam.

## Benchmark Notes
- No benchmark was rerun for this seam. The user asked not to rerun long benchmarks unless diagnostics are needed.
- A future targeted smoke can validate the behavior on the Rosetta equivalent-driver failures if the code path needs real-DCP confirmation.

## Open Risks
- The selector relies on sandbox evidence attached during the existing bounded timing-allocation pass. If the initially ranked equivalent-driver leader has incomplete sandbox evidence, this seam intentionally does not infer regression.
- If a complete sandbox regression prunes equivalent-driver, mixed mode falls back to the existing non-equivalent candidate pool; forced equivalent-driver fails cleanly.

