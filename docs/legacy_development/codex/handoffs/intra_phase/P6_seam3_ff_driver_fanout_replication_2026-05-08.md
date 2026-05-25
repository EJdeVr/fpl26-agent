# P6 seam 3 FF-driver fanout replication

Updated: 2026-05-08

## What Changed
- Added worker apply support for `ff_driver_fanout_replication_v1` using RapidWright `FanOutOptimization.cutFanOutOfRoutedNet(...)`.
- The Java apply endpoint now revalidates source checkpoint identity before mutation, recomputes the supplied plan digest, rejects unsupported non-FF drivers, writes the candidate DCP to the requested path, emits changed-object and bounded net repair scope metadata, and returns a schema-shaped replication certificate payload.
- Post-QA hardening reconstructs worker certificate evidence from the mutated RapidWright `Design`: original sink evidence, sink partition, replica map, FF boundary-pin preservation, changed objects, and repair scope are derived from post-mutation connectivity. Incomplete proof now fails closed with `replication_certificate_evidence_incomplete` before accepting/writing certificate evidence.
- Follow-up QA hardening now derives the full pre-mutation source-net sink set from the actual RapidWright net before calling `FanOutOptimization.cutFanOutOfRoutedNet(...)`; the plan partition must match that complete set before mutation, so stale plans cannot omit real sinks and still certify.
- Java apply now proves the selected FF driver pin is the physical/logical driver of the selected source net before mutation, and rejects source-cell/net/driver-pin mismatches with `replication_source_driver_mismatch`.
- Java apply now rejects broad/control-like FF-driver replication sources before mutation using actual source-net and recovered sink-pin evidence. The certificate `source_object.is_broad_control` flag is derived from the same checked source-safety evidence rather than hardcoded.
- Python and Java apply now compare the embedded plan source identity, action ID, normalized action params, and selected planner caps against the top-level request before mutation/request dispatch can proceed.
- Added recovery handling after started RW mutations: if later validation or candidate write fails, the worker attempts to reload the source checkpoint and reports `rapidwright_recovery_failed` if recovery itself fails.
- Added a direct, non-controller Python execution harness in `ClusteredReplicationRecipe.execute_direct(...)`: plan/apply via the RW worker, open the candidate in Vivado, run net-scoped route repair, save the repaired candidate, finalize candidate identity/digest, and write the replication certificate artifact. Post-QA hardening restores RW after any apply request that might have reached the worker and later rejects, including structured `status!="ok"` apply responses, restores Vivado once it may have opened/touched the candidate, verifies restored source checkpoint identity when the worker/disk provides evidence, and raises `ClusteredReplicationCleanupError` if cleanup fails or identity proof mismatches.
- Python and Java now recompute `replication-plan-sha256:<sha256>` from the semantic plan payload with `plan_digest` and `scope_digest` excluded; stale or tampered plan content is rejected with `replication_plan_digest_mismatch`.
- P6 certificate validation now requires complete FF boundary-pin evidence for every replica FF: `D`, `C`, `CE`, and the primitive-specific reset/set/clear/preset pin. Missing primitive type or proof for only one replica fails closed.
- `replicate.clustered.small` and `replicate.clustered.medium` remain non-executable in the action catalog; controller lifecycle/promotion integration remains a later seam.

## Files Touched
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/recipes/__init__.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/validation/recipe_certificates.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_replication_certificates.py`
- `tests/unit/test_worker_feature_source.py`
- `tests/p6_replication_fixtures.py`
- repo-memory docs under `docs/codex/`

## Validation
- `python -m py_compile src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py`
- `python -m pytest -p no:cacheprovider tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py tests\unit\test_worker_feature_source.py -q` -> `60 passed, 28 subtests passed`
- `python -m pytest -p no:cacheprovider tests\unit -q` -> `342 passed, 88 subtests passed`
- `python -m pytest -p no:cacheprovider tests\golden -q` -> `42 passed, 16 subtests passed`
- `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_lifecycle.py tests\integration\test_rw_worker_checkpoint_roundtrip.py -q` -> `6 passed`
- `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_feature_snapshot.py -q` -> `3 passed, 2 subtests passed`
- `python -m pytest -p no:cacheprovider tests\integration -q` -> `32 passed, 9 skipped, 2 subtests passed`

Follow-up QA issue set rerun:
- Issue 1 focused: `python -m pytest -p no:cacheprovider tests/unit/test_worker_feature_source.py -q` -> `29 passed, 6 subtests passed`; after source-driver additions -> `30 passed, 6 subtests passed`.
- Issue 3 focused: `python -m pytest -p no:cacheprovider tests/unit/test_clustered_replication.py -q` -> `11 passed, 9 subtests passed`.
- Issue 4 focused: `python -m pytest -p no:cacheprovider tests/unit/test_rw_worker_client.py -q` -> `30 passed, 16 subtests passed`; Java source guards with `test_worker_feature_source.py` -> `31 passed, 6 subtests passed`.
- Issue 5 focused: `python -m pytest -p no:cacheprovider tests/unit/test_replication_certificates.py -q` -> `12 passed, 8 subtests passed`; `python -m pytest -p no:cacheprovider tests/golden/test_replication_certificate_schema.py -q` -> `4 passed, 4 subtests passed`.
- Issue 6 focused: `python -m pytest -p no:cacheprovider tests/unit/test_clustered_replication.py -q` -> `13 passed, 9 subtests passed`; `python -m pytest -p no:cacheprovider tests/unit/test_worker_feature_source.py -q` -> `32 passed, 6 subtests passed`.
- Java worker compile: `javac -cp <rapidwright-2025.2.1-standalone-win64.jar> -d tests\integration\work\p6_qa_compile <worker sources>` exited `0`; known Windows RapidWright jar close `AccessDeniedException` diagnostic printed after compilation.
- P6 focused suite: `python -m pytest -p no:cacheprovider tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py tests/unit/test_equivalence.py tests/unit/test_history_artifacts.py tests/golden/test_replication_certificate_schema.py -q` -> `130 passed, 43 subtests passed`.
- Broader unit discovery: `python -m pytest -p no:cacheprovider tests/unit -q` -> `360 passed, 95 subtests passed`.
- Broader golden discovery: `python -m pytest -p no:cacheprovider tests/golden -q` -> `42 passed, 16 subtests passed`.
- Broader integration discovery: `python -m pytest -p no:cacheprovider tests/integration -q` -> `32 passed, 9 skipped, 2 subtests passed`.
- Structured apply-error/broad-control follow-up:
  - `python -m pytest -p no:cacheprovider tests/unit/test_clustered_replication.py -q` -> `15 passed, 9 subtests passed`.
  - `python -m pytest -p no:cacheprovider tests/unit/test_worker_feature_source.py tests/unit/test_replication_certificates.py -q` -> `46 passed, 14 subtests passed`.
  - `javac -cp <rapidwright-2025.2.1-standalone-win64.jar> -d tests\integration\work\p6_followup_compile <worker sources>` exited `0`; known Windows RapidWright jar close `AccessDeniedException` diagnostic printed after compilation.
  - `python -m pytest -p no:cacheprovider tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py tests/unit/test_equivalence.py tests/unit/test_history_artifacts.py tests/golden/test_replication_certificate_schema.py -q` -> `134 passed, 43 subtests passed`.
  - `python -m pytest -p no:cacheprovider tests/unit -q` -> `364 passed, 95 subtests passed`.
  - `python -m pytest -p no:cacheprovider tests/golden -q` -> `42 passed, 16 subtests passed`.
- `javac -cp <rapidwright-2025.2.1-standalone-win64.jar> -d tests\integration\work\p6_seam3_compile <worker sources>` exited `0` and emitted classes. The local JDK still prints the known Windows RapidWright jar close `AccessDeniedException` diagnostic after compilation.

Post-QA rerun:
- `python -m pytest -p no:cacheprovider tests\unit\test_worker_feature_source.py tests\unit\test_replication_certificates.py tests\unit\test_clustered_replication.py -q` -> `45 passed, 16 subtests passed`
- `javac -cp <rapidwright-2025.2.1-standalone-win64.jar> -d tests\integration\work\p6_qa_compile_issue1 <worker sources>` exited `0`; known Windows RapidWright jar close `AccessDeniedException` diagnostic printed after compilation.
- `python -m pytest -p no:cacheprovider tests\unit\test_clustered_replication.py -q` -> `10 passed, 9 subtests passed`
- `python -m pytest -p no:cacheprovider tests\unit\test_rw_worker_client.py tests\unit\test_clustered_replication.py tests\unit\test_worker_feature_source.py -q` -> `65 passed, 31 subtests passed`
- `javac -cp <rapidwright-2025.2.1-standalone-win64.jar> -d tests\integration\work\p6_qa_compile_issue3 <worker sources>` exited `0`; known Windows RapidWright jar close `AccessDeniedException` diagnostic printed after compilation.
- `python -m pytest -p no:cacheprovider tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_replication_certificates.py tests/unit/test_equivalence.py tests/unit/test_history_artifacts.py tests/golden/test_replication_certificate_schema.py -q` -> `88 passed, 33 subtests passed`
- `python -m pytest -p no:cacheprovider tests\unit -q` -> `347 passed, 91 subtests passed`
- `python -m pytest -p no:cacheprovider tests\golden -q` -> `42 passed, 16 subtests passed`
- `python -m pytest -p no:cacheprovider tests\integration -q` -> `32 passed, 9 skipped, 2 subtests passed`

## Boundaries Held
- No LUT clone, equivalent-driver rewire, short-cone clone, controller admission/execution, lifecycle promotion, or global Vivado repair fallback was added.
- Java planning still returns `replication_planning_not_implemented`; seam 3 implements the apply primitive and direct fake-testable recipe path.
- Vivado remains the authority for route repair cleanliness, legality, hold, pulse width, and timing signoff.
- The worker certificate payload is schema-shaped at apply time; the Python direct path finalizes candidate identity and digest after Vivado save before artifact write.
- The direct harness cleanup is local to this seam and does not add controller admission, phase-exit behavior, global placement/route repair, LLM behavior, P7/P8/P9/P10 behavior, or `clockopt.once`.

## Remaining Risks
- Real-tool smoke for FF fanout replication is still pending a configured routed high-fanout DCP; current evidence is unit/golden/integration discovery plus Java compilation.
- Java planning still has no candidate-selection algorithm, so live controller admission remains blocked.
- The pre/post-mutation certificate evidence now fails closed when RapidWright does not expose enough connectivity proof to recover full source-net sinks, prove sink reassignment, or prove FF boundary preservation; such failures are expected until more real designs characterize the helper behavior.
- No real FF fanout DCP smoke was run in this follow-up pass; skipped real-tool evidence should remain treated as availability-limited rather than proof of live QoR/legality. Real Vivado smoke still requires outside-sandbox launch approval in this workspace.

## Next Seam Notes
- The controller seam should wire replication certificate artifact paths to promotion/equivalence instead of overloading P5 recipe provenance.
- The Java planner still needs a real candidate-selection algorithm before controller admission can use live timing evidence without a prebuilt plan.
- Real-tool smoke for the primitive remains pending a configured routed high-fanout DCP environment.
