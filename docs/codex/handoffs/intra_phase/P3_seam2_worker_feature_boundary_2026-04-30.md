# P3 seam 2 handoff: worker feature boundary

## Scope completed
- Added `RWWorkerClient.get_feature_snapshot(...)` and strict Python-side worker feature response validation.
- Added the minimal `RwWorkerServer.java` dispatch path for `get_feature_snapshot` through the existing stdio JSON transport.
- Expanded Java/Python `FeatureResponse` to a P3 worker-side feature subset.
- Added `TimingGraphService.java` for fanout summary support only.
- Extended `FeatureService.java` to validate requested checkpoint identity against the resident worker checkpoint and return stable RapidWright-derived counts/features.
- Extended `GeometryService.java` only with site-inst counting.

## Scope exceptions used
- The user approved editing `RwWorkerServer.java` for minimal seam-2 dispatch. The edit only constructs the P3 feature services and adds one `get_feature_snapshot` case; it does not redesign transport or broaden the RPC model.
- The user approved intra-phase cross-seam implementation when needed. This seam updated `src/fpl26_agent/types.py` because the Python `FeatureResponse` DTO mirror had to stay synchronized with the Java DTO, and `DcpStore.java` because feature extraction had to prove it reads the loaded resident checkpoint. No cross-phase work was implemented.

## Files changed
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/types.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_p2_dto_mirrors.py`
- `tests/integration/test_rw_worker_feature_snapshot.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/open_issues_ledger.md`

## Tests run
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_rw_worker_client tests.unit.test_p2_dto_mirrors` -> passed, 10 tests.
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\sessions\rw_worker_client.py src\fpl26_agent\types.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_feature_snapshot` -> passed, 2 tests.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_lifecycle tests.integration.test_rw_worker_checkpoint_roundtrip tests.integration.test_rw_worker_feature_snapshot` -> passed, 8 tests.

## Boundary notes
- Worker features are not Vivado signoff truth and do not include contest-clock timing.
- Full `FeatureSnapshot` assembly, design-scale bucketing, pathology classification, and threshold interpretation remain later P3 seams.
- No policy, recipe, controller decision logic, promotion logic, benchmark override, or LLM code was added.

## Open risks / next seam
- Seam 3 should consume the worker-side subset through Python feature modules and build deterministic calculators/classifier without talking directly to tools from the classifier.
