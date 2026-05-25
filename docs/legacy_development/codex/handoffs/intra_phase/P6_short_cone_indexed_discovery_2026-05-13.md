# P6 Short-Cone Indexed Discovery - 2026-05-13

## Scope
- Added shared Java `LogicalNetIndex` as a reusable read-only RapidWright design index for topology tactics.
- Updated short-cone discovery to use indexed logical driver lookups instead of scanning `design.getCells()` for every cone input net.
- Enriched `ShortConeModel` and short-cone `selected_object` extras with root output pin/net, boundary pin-net map, internal net graph, topological order, per-cell primitive/INIT/logical-pin mapping summaries, and discovery status/rejection evidence.
- Preserved existing short-cone selection/apply limits: no planner selection/ranking change, no broader cone size/depth limits, and unsupported single upstream primitives still become boundary inputs subject to the existing unsafe-boundary-net checks.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/LogicalNetIndex.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeBuilder.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeModel.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`

## Verification
- `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tests/integration/work/short_cone_index_compile/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"`
  - Passed; worker sources compiled with the repo integration `javac` helper.
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py -q`
  - Passed: 135 tests, 45 subtests.

## External References Checked
- RapidWright `Design` Javadoc confirms `Design.getCells()` is the design-wide physical cell collection and supports direct `getCell(...)`/`getNet(...)` lookups.
- RapidWright `Cell` Javadoc confirms logical-pin to site-wire lookup with `getSiteWireNameFromLogicalPin(...)`.
- RapidWright `Net` Javadoc confirms `getSinkPins()` returns sink pins only and `getSource()` returns the source pin.
- RapidWright `TimingModel` Javadoc rechecked that `calcDelay(...)` is an estimated-delay API; this seam did not move TimingModel evidence into certificate truth.

## Notes
- No repo-root `.\gradlew` exists in this checkout, so `.\gradlew -p java\rw_worker compileJava` was not available; the existing integration compile helper remains the Java worker compile path.
- `LogicalNetIndex` evidence is planner/debug evidence only. The strict short-cone certificate contract from the previous seam remains the production proof boundary.
- Short-cone apply still supports one selected cone replica; multi-copy apply/ranking remains a follow-up.

## Next Smallest Task
- Teach the short-cone planner to rank and select candidate cone-copy topologies using this indexed evidence while continuing to emit the strict pre/post certificate shape.
