# P6 Tactic-Owned Sandbox Plan Factories

## Context

Prompt 9 asked to remove production dependence on plan-JSON-to-sandbox inference. The important boundary is now:

- Tactics own official apply plan construction through `CandidatePlanFactory`.
- Tactics own sandbox edit plan construction through `CandidateSandboxPlanFactory`.
- Shared generic clustered clone/rewire sandbox op construction lives in `ClusteredSandboxEditPlanFactory`.
- `SandboxPlanLowering` is only a JSON adapter for transitional replay/tests and is not called by production sandbox selection.

## Changes

- Added `ClusteredSandboxEditPlanFactory` as the production field-based sandbox edit-plan builder for LUT, short-cone, and equivalent-driver clustered candidates.
- Reduced `SandboxPlanLowering` to a JSON adapter that delegates parsed maps to `ClusteredSandboxEditPlanFactory.fromPlanMap(...)`.
- Updated LUT, short-cone, and ED candidate factories to call `ClusteredSandboxEditPlanFactory.fromClusteredPlanFields(...)`.
- Left FF on the dedicated controlled-FF sandbox plan path through `ControlledFfCloneOp`; it does not use generic `PinConnectOp` lowering.
- Made `ClusteredCandidate` expose `sandboxFamilyKey()` and `sandboxOperationKeyHint()` metadata. Exact operation dedupe still uses the materialized `SandboxEditPlan` operation key in `SandboxCandidateEntry`.
- Updated source-level tests to assert production does not call `SandboxPlanLowering.fromPlanJson` or `SandboxPlanLowering.fromClusteredPlanFields`.

## Verification

- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_rw_worker_client.py tests/unit/test_worker_feature_source.py -q`
  - `194 passed, 86 subtests passed`
- Direct Java worker compile passed outside the sandbox after the known RapidWright jar access restriction.

## Benchmarks

- Logicnets clustered medium sandbox enabled:
  - Run: `tools/phase6/outputs/20260519T225154647302Z/logicnets_jscl_2025.1/replicate.clustered.medium/`
  - Result: succeeded, promoted 1 candidate, +0.979493 MHz in summary.
  - Sandbox evidence: 5 edit candidates + 1 shared no-op; sandbox tied and structural leader was used.
  - Dedupe evidence present for duplicate LUT/short-cone physical operations.
- VTR clustered medium sandbox enabled:
  - Run: `tools/phase6/outputs/20260519T225554924525Z/vtr_mcml_2025.1/replicate.clustered.medium/`
  - Result: succeeded, no promotion because sandbox no-op won.
  - Sandbox evidence: 5 edit candidates + 1 shared no-op; all edit jobs applied/routed cleanly, no FF connected-site-pin exception.
  - This verifies the prompt boundary; it does not claim VTR quality is fixed.

## Remaining Notes

- `ClusteredSandboxEditPlanFactory.fromPlanMap(...)` is package-private so the JSON adapter can reuse the same parsing semantics without making JSON inference part of the production candidate path.
- The VTR no-op decision is a current model/planner outcome, not a plan-lowering failure in this run: final consideration contained LUT candidates only, and they measured worse than the shared no-op under the fixed Vivado-path ensemble.
