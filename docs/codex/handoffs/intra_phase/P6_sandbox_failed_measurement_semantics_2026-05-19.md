# P6 Sandbox Failed-Measurement Semantics - 2026-05-19

## Scope

Fixed the generic clustered sandbox comparator so failed edit jobs cannot be
silently filtered out and converted into a valid no-op win.

The sandbox still has one timing story:

- Vivado supplies the fixed critical-path ensemble.
- RapidWright measures no-op and edit copies on that ensemble.
- The comparator chooses edit, no-op, tie/inconclusive, or failed sandbox
  execution.

No alternate timing mode, admission-tier gate, or structural fallback was added
inside the comparator.

## Root Cause

`SandboxWorker` and `SandboxRunner` already preserved failed edit jobs as
`SandboxMeasurement.failure(...)`.

The leak was in `SandboxComparator.chooseWinner(...)`: it built
`completeEdits(...)`, ignored incomplete edit measurements, and then allowed
the shared no-op to beat the remaining complete edits. That made the VTR-style
failure mode possible:

- one intentionally sandboxed edit fails during apply/repair/timing,
- another edit measures worse than no-op,
- comparator reports `clustered_sandbox_original_noop_wins`.

That is not valid evidence that no-op is better.

## Code Changes

- `SandboxComparator.java`
  - Checks all non-noop edit measurements before selecting the best complete
    edit.
  - If any executable edit measurement is not complete/routed, returns
    `SandboxResult.STATUS_FAILED` with
    `clustered_sandbox_edit_measurement_failed`.
  - Keeps valid no-op wins only for fully measured edit pools.

- `ReplicationCandidateEnvelope.java`
  - Preserves the failed edit candidate id in sandbox diagnostics.
  - Uses the failed edit measurement, not the shared no-op measurement, when
    surfacing sandbox infrastructure/apply failure evidence.
  - Marks failed sandbox execution as `selected_by=sandbox_failed`.

- `tests/unit/test_clustered_replication.py`
  - Added a Java comparator harness test:
    - failed edit + worse clean edit => sandbox failed, not no-op win;
    - all clean edits worse than no-op => valid no-op win.

## Verification

Commands run:

```text
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py -q
70 passed, 31 subtests passed

python -m pytest tests/unit/test_worker_feature_source.py -q -k generic_sandbox
2 passed, 121 deselected

javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main <all java/rw_worker sources>
passed
```

The direct compile was run with approved access to the installed RapidWright jar
under Python site-packages.

## Benchmark

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always --clustered-sandbox-enabled
```

Artifacts:

- Summary: `tools/phase6/outputs/20260519T212650455216Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md`
- Plan: `tools/phase6/outputs/20260519T212650455216Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`

Outcome:

- Benchmark status: succeeded.
- Candidate outcome: rejected by `clustered_sandbox_original_noop_wins`.
- Sandbox status: `ok`.
- Sandbox candidates: 5 edit jobs plus 1 shared no-op job.
- All five edit jobs had:
  - `complete_and_routed=true`
  - `apply_succeeded=true`
  - `route_repair_succeeded=true`
  - `failure_classification=none`
  - empty exception fields
- No-op worst RW delay: `9534.300003051758 ps`.
- Best edit worst RW delay: `9618.69995880127 ps`.
- Delta: `+84.39995574951172 ps`.

This benchmark proves the no-op win was valid under the new comparator rule for
this VTR run: no failed edit job was ignored. The synthetic comparator harness
covers the inverse case where a failed edit is present and verifies that it now
returns sandbox failure instead of no-op.

## Remaining Notes

- The old VTR artifact at
  `tools/phase6/outputs/20260519T202807638737Z/vtr_mcml_2025.1/replicate.clustered.medium/`
  remains useful as historical evidence for the previous bad behavior.
- This seam does not fix route/apply failures themselves. It fixes the decision
  semantics so such failures cannot be used as timing evidence for no-op.
