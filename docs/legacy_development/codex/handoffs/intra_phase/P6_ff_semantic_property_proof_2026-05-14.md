# P6 FF Semantic Property Proof Handoff - 2026-05-14

## Summary
- Finished the FF proof hardening patch that was in progress.
- FF replica cells now copy a semantic property allowlist from the source FF instead of copying only `INIT`.
- Post-mutation evidence now verifies every copied semantic FF property on each replica.
- FF replication certificates now require `cell_property_preservation` rows proving source-vs-replica property equality.
- Python certificate validation rejects FF certificates where the preservation rows are missing, duplicated, stale, mismatched, or not proven.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PostMutationEvidence.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfControlledCloneApplier.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ff/FfDriverFanoutReplication.java`
- `schemas/replication_certificate.schema.json`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `tests/p6_replication_fixtures.py`
- `tests/unit/test_replication_certificates.py`

## Verification
- Targeted certificate/source/schema slice:
  - `python -m pytest tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py tests/golden/test_replication_certificate_schema.py -q`
  - Result: `156 passed, 40 subtests passed`.
- Broader clustered replication unit/source slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py -q`
  - Result: `206 passed, 63 subtests passed`.
- Direct Java worker compile:
  - Discovered RapidWright standalone jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled all `java/rw_worker/src/main/java/**/*.java` with `javac`.
  - Output directory: `java/rw_worker/build/classes/java/main`.
  - Sandboxed compile hit the known RapidWright jar `AccessDeniedException`; rerun outside sandbox succeeded.
- `git diff --check` passed with only CRLF normalization warnings.

## Notes
- No Vivado benchmark was run for this seam. The change is an FF apply/certificate proof hardening and the current user instruction was to avoid unnecessary reruns.
- This patch does not alter equivalent-driver logic, planner rank policy, Vivado promotion gates, route/hold/pulse checks, or RW TimingModel use.
- The semantic FF property allowlist currently covers `INIT`, inverted control/data pin properties, and `SRVAL`.

## Next
- Resume equivalent-driver post-rewire sandbox planning/implementation only after this committed checkpoint.
