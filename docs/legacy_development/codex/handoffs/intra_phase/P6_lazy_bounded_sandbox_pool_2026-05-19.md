# P6 Lazy Bounded Sandbox Pool - 2026-05-19

## Scope

Made clustered sandbox pool construction lazy, bounded, and deduplicated before
the final sandbox pool is counted.

The structural leader path remains separate:

- sandbox disabled or inconclusive: structural leader behavior is unchanged;
- sandbox enabled: the sandbox receives only the unique executable edit pool.

No tactic candidate generation or tactic ranking was intentionally changed in
this seam.

## Code Changes

- `FinalConsiderationSetBuilder.java`
  - Added `SandboxEntryResolver` and `buildSandboxPoolLazily(...)`.
  - The builder now resolves sandbox edit entries only while filling the hard
    bounded pool.
  - Operation-key dedupe happens during fill; duplicate slots are refilled by
    the next unique executable candidate.
  - Tactic leaders obey the hard global sandbox cap and omitted leaders are
    logged with `sandbox_global_cap_reached`.

- `SandboxCandidateEntry.java`
  - Now carries the selected envelope and plan JSON with the executable
    `SandboxEditPlan`, operation key, and structural rank.

- `ReplicationCandidateEnvelope.java`
  - Removed the eager all-ranked-candidate sandbox plan construction loop from
    the sandbox selection path.
  - The sandbox selector now supplies a lazy resolver to
    `FinalConsiderationSetBuilder.buildSandboxPoolLazily(...)`.

- `ClusteredReplicationService.java`
  - Sandbox rejection evidence now also preserves final consideration count,
    cap/pruned count, dedupe rows, omitted tactic leaders, and final
    consideration reasons.

- `tests/unit/test_clustered_replication.py`
  - Added a Java harness proving hard cap, dedupe-before-fill, refilled
    duplicate slots, omitted tactic leader logging, and lazy stop-after-cap.

- `tests/unit/test_worker_feature_source.py`
  - Added source-shape assertions for the lazy sandbox pool path and rejection
    evidence fields.

## Verification

Commands run:

```text
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py -q
152 passed, 66 subtests passed

javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main <all java/rw_worker sources>
exit code 0
```

The Java compiler still printed the known Windows RapidWright jar close
`AccessDeniedException` after compilation, but returned exit code 0 and emitted
no Java compile errors.

`git diff --check` returned exit code 0 with CRLF normalization warnings only.

## Benchmark

The first logicnets benchmark attempt failed before opening the DCP because
Vivado could not install user apps inside the sandboxed shell. It did not
exercise the code.

The rerun with approved external execution succeeded:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled --clustered-sandbox-worker-count 6
```

Artifacts:

- Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260519T214300354593Z.json`
- Summary: `tools/phase6/outputs/20260519T214300354593Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T214300354593Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Plan evidence:

- `final_consideration_candidate_count = 5`
- `final_consideration_global_cap = 5`
- `sandbox_candidate_count = 5`
- `sandbox_parallel_candidate_count = 6`
- `len(sandbox_results) = 5`
- `len(sandbox_deduped_candidates) = 2`
- both dedupe rows use `reason = duplicate_sandbox_operation`
- all five edit measurements completed with apply and route repair success
- sandbox was inconclusive by fixed-ensemble timing tie, so the structural
  leader proceeded and Vivado promoted `+0.979493 MHz`

This proves no candidate entered the final sandbox pool and then disappeared
after post-hoc dedupe in this logicnets run.

## Remaining Notes

- Current configured sandbox candidate cap is 5 in the dirty worktree.
- This seam does not address ED partition quality or FF physical-apply
  semantics; those are separate prompts.
