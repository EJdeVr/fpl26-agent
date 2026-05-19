# P6 Admission Tier Sandbox Contract - 2026-05-20

## Scope

Verified and pinned down the sandboxability contract for clustered replication
candidates.

Admission tier semantics are:

- `HARD_REJECT`: not rankable and cannot enter structural selection or sandbox.
- `MODEL_ELIGIBLE`: emitted with soft scoring/risk flags and still selectable.
- `VIVADO_ELIGIBLE`: emitted with no soft scoring flags and selectable.

Sandboxability is not based on `VIVADO_ELIGIBLE`. It is based on the candidate
being emitted/rankable and being able to build an exact `SandboxEditPlan` for
its real apply method.

## Code Changes

- `FinalConsiderationSetBuilder.java`
  - Final consideration summaries now include `planner_admission_tier` when the
    candidate evidence provides it. This makes sandbox pool tier behavior
    auditable in plan JSON without using the tier as a sandbox gate.

- `tests/unit/test_clustered_replication.py`
  - Extended the sandbox pool harness to prove:
    - `MODEL_ELIGIBLE` ED candidates with exact sandbox plans enter the pool.
    - missing/unknown admission tier does not starve an otherwise sandboxable
      candidate.
    - hard-rejected candidates remain excluded by being non-rankable.
    - sandbox pool evidence reports `planner_admission_tier=MODEL_ELIGIBLE`.

- `tests/unit/test_worker_feature_source.py`
  - Added source-shape checks that the selector rejects only `HARD_REJECT` and
    does not gate sandbox candidates on `VIVADO_ELIGIBLE`.

## Trace Findings

- Admission tiers are defined in `ReplicationModels.PlannerAdmissionTier`.
- FF/LUT/short-cone scoring assign `HARD_REJECT` for hard pre-apply rejection,
  `MODEL_ELIGIBLE` for emitted candidates with soft flags, and
  `VIVADO_ELIGIBLE` for emitted candidates without soft flags.
- ED assigns `MODEL_ELIGIBLE` for soft destination/source-risk flags such as
  destination burden; that does not mean the edit is impossible.
- `ReplicationCandidateEnvelope.isSelectable()` now gates only on
  `HARD_REJECT`.
- The lazy sandbox pool resolves exact `SandboxEditPlan`s while filling the
  bounded pool. A missing exact plan makes a candidate unsandboxable, but
  `MODEL_ELIGIBLE` does not.

## Verification

Commands run:

```text
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py -q
152 passed, 66 subtests passed

javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main <all java/rw_worker sources>
passed
```

The direct Java compile was run with approved access to the installed
RapidWright jar.

## Benchmark

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/tmp/regressed_rosetta_3d_k96 --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d_rendering_regressed_2025_1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6 --include-output-dcps
```

Artifacts:

- Summary: `tools/phase6/outputs/20260519T221750137098Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T221750137098Z/rosetta_3d_rendering_regressed_2025_1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Benchmark status: succeeded.
- Promotion: `+0.065427 MHz`.
- Sandbox status: `ok`.
- Sandbox candidates: 5 edit jobs plus 1 shared no-op job.
- All five final sandbox candidates were `equivalent_driver_rewire_v1`.
- All five final sandbox candidates reported
  `planner_admission_tier=MODEL_ELIGIBLE`.
- All five edit measurements completed and routed successfully.
- No sandbox candidate was starved by admission-tier metadata.

## Remaining Notes

No new heuristic or soft-risk sandbox filter was added. This seam only records
the tier in final consideration evidence and strengthens tests around the
existing contract.
