# P6 seam 3 FF-driver fanout replication

Updated: 2026-05-08

## What Changed
- Added worker apply support for `ff_driver_fanout_replication_v1` using RapidWright `FanOutOptimization.cutFanOutOfRoutedNet(...)`.
- The Java apply endpoint now revalidates source checkpoint identity before mutation, rejects unsupported non-FF drivers, writes the candidate DCP to the requested path, emits changed-object and bounded net repair scope metadata, and returns a schema-shaped replication certificate payload.
- Added recovery handling after started RW mutations: if later validation or candidate write fails, the worker attempts to reload the source checkpoint and reports `rapidwright_recovery_failed` if recovery itself fails.
- Added a direct, non-controller Python execution harness in `ClusteredReplicationRecipe.execute_direct(...)`: plan/apply via the RW worker, open the candidate in Vivado, run net-scoped route repair, save the repaired candidate, finalize candidate identity/digest, and write the replication certificate artifact.
- `replicate.clustered.small` and `replicate.clustered.medium` remain non-executable in the action catalog; controller lifecycle/promotion integration remains a later seam.

## Files Touched
- `src/fpl26_agent/recipes/clustered_replication.py`
- `src/fpl26_agent/recipes/__init__.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
- `tests/unit/test_clustered_replication.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_worker_feature_source.py`
- repo-memory docs under `docs/codex/`

## Validation
- `python -m py_compile src\fpl26_agent\recipes\clustered_replication.py src\fpl26_agent\sessions\rw_worker_client.py`
- `python -m pytest -p no:cacheprovider tests\unit\test_clustered_replication.py tests\unit\test_rw_worker_client.py tests\unit\test_worker_feature_source.py -q` -> `60 passed, 28 subtests passed`
- `python -m pytest -p no:cacheprovider tests\unit -q` -> `342 passed, 88 subtests passed`
- `python -m pytest -p no:cacheprovider tests\golden -q` -> `42 passed, 16 subtests passed`
- `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_lifecycle.py tests\integration\test_rw_worker_checkpoint_roundtrip.py -q` -> `6 passed`
- `python -m pytest -p no:cacheprovider tests\integration\test_rw_worker_feature_snapshot.py -q` -> `3 passed, 2 subtests passed`
- `python -m pytest -p no:cacheprovider tests\integration -q` -> `32 passed, 9 skipped, 2 subtests passed`
- `javac -cp <rapidwright-2025.2.1-standalone-win64.jar> -d tests\integration\work\p6_seam3_compile <worker sources>` exited `0` and emitted classes. The local JDK still prints the known Windows RapidWright jar close `AccessDeniedException` diagnostic after compilation.

## Boundaries Held
- No LUT clone, equivalent-driver rewire, short-cone clone, controller admission/execution, lifecycle promotion, or global Vivado repair fallback was added.
- Java planning still returns `replication_planning_not_implemented`; seam 3 implements the apply primitive and direct fake-testable recipe path.
- Vivado remains the authority for route repair cleanliness, legality, hold, pulse width, and timing signoff.
- The worker certificate payload is schema-shaped at apply time; the Python direct path finalizes candidate identity and digest after Vivado save before artifact write.

## Next Seam Notes
- The controller seam should wire replication certificate artifact paths to promotion/equivalence instead of overloading P5 recipe provenance.
- The Java planner still needs a real candidate-selection algorithm before controller admission can use live timing evidence without a prebuilt plan.
- Real-tool smoke for the primitive remains pending a configured routed high-fanout DCP environment.
