# P6 short-cone depth-bounded discovery handoff

## Scope Completed
- Started from clean checkpoint `df781ce` (`Cache short-cone planning facts per pass`).
- Made `ShortConeBuilder.visit(...)` carry explicit current traversal depth.
- Added a pre-recursion depth guard before exploring an upstream supported LUT that would exceed `maxConeDepth`.
- Preserved the existing rejection reason `max_cone_depth_exceeded` and message `short-cone exceeds max_cone_depth`.
- Added stopped-at evidence for depth rejection: current cell, sink pin, input net, upstream cell, next depth, and max depth.

## Behavior Preserved
- Accepted shallow cones still recurse when `nextDepth <= maxConeDepth`.
- `max_cone_cells_exceeded` remains checked before the depth guard when the next upstream cell would exceed the cell cap.
- Ambiguous driver handling still runs before boundary/depth recursion.
- Unsupported upstream primitives still remain boundary inputs subject to existing unsafe-boundary checks.
- Unsafe boundary and combinational-cycle rejection reasons remain ahead of the new depth guard.
- Accepted-cone `topologicalOrder`, `coneCells`, `internalEdges`, and boundary maps are unchanged because the recursive edge/addition path is unchanged when the depth guard does not fire.
- The old post-compute `depth > maxConeDepth` rejection remains as a backstop.

## Verification
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py -q`
  - Passed: `111 passed, 17 subtests passed`
- Extra Java compile-oriented check:
  - `python -m pytest tests/integration/test_rw_worker_clustered_replication_contract.py -q`
  - Passed: `11 passed, 1 skipped, 13 subtests passed`
  - This also compiled the Java worker through the existing `javac`/RapidWright harness path.
- `git diff --check` passed, with only expected Windows line-ending notices.

## Open Risks
- This seam is source-test plus Java harness compile verified; no forced short-cone benchmark was requested.
- The next benchmark pass should confirm over-depth designs now report the same `max_cone_depth_exceeded` reason with less discovery work.

## Next Small Task
- Run a forced short-cone benchmark known to hit cone-depth limits and compare discovery time/counters and rejection evidence before versus after this guard.
