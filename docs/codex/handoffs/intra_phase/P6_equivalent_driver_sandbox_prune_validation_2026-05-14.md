# P6 Equivalent-Driver Sandbox Prune Validation Handoff - 2026-05-14

## Summary
- Ran the focused equivalent-driver validation seam on the two Rosetta designs that previously showed equivalent-driver optimism/regression.
- Found and fixed one certificate schema integration bug:
  - `equivalent_driver_no_gain_diagnosis` already emitted sandbox summary fields,
  - `schemas/replication_certificate.schema.json` did not allow those fields,
  - the first smoke therefore failed apply-response validation before Vivado signoff.
- After the schema fix, both forced equivalent-driver smokes completed and wrote valid candidate/certificate artifacts.
- The new sandbox evidence was recorded and lifecycle-safe in both real-DCP runs, but the prune rule did not fire because sandbox timing was `unavailable`, not complete regression.

## Files Changed
- `schemas/replication_certificate.schema.json`
- `tests/unit/test_replication_certificates.py`

## Verification
- Unit/source/golden slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py tests/golden/test_replication_certificate_schema.py -q`
  - Result: `215 passed, 67 subtests passed`.
- Direct Java worker compile:
  - Discovered RapidWright standalone jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Sandboxed compile hit the known RapidWright jar `AccessDeniedException`.
  - Rerun outside sandbox succeeded.
- Benchmark worker compile:
  - Both focused smokes used `--compile-worker always` and compiled the worker successfully before running.
- `git diff --check` passed with only the known CRLF normalization warning for the edited Python test file.

## Benchmark Artifacts
- Initial schema-failure diagnostic run:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T192615540640Z.json`
  - `tools/phase6/outputs/20260514T192615540640Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`
  - Outcome: rejected as `rw_replication_apply_response_invalid`.
  - Root cause: certificate schema rejected sandbox fields inside `equivalent_driver_no_gain_diagnosis`.
- Post-fix forced equivalent-driver rosetta_3d:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T192923903337Z.json`
  - `tools/phase6/outputs/20260514T192923903337Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`
  - Outcome: one candidate, no promotion, rejected as `equivalent_driver_source_relief_no_fmax_gain`.
  - Vivado opens: 3 (`working_best_0.dcp`, `scratch_1.dcp`, rollback to `working_best_0.dcp`).
  - RW reloads: 2.
- Post-fix forced equivalent-driver rosetta_digit-recognition:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T193208050756Z.json`
  - `tools/phase6/outputs/20260514T193208050756Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/`
  - Outcome: one candidate, no promotion, rejected as `equivalent_driver_source_relief_no_fmax_gain`.
  - Vivado opens: 3 (`working_best_0.dcp`, `scratch_1.dcp`, rollback to `working_best_0.dcp`).
  - RW reloads: 2.

## Sandbox Evidence
- Both post-fix runs recorded:
  - `equivalent_driver_post_rewire_sandbox_enabled = true`,
  - `equivalent_driver_sandbox_candidate_checked = true`,
  - `equivalent_driver_sandbox_written_checkpoint = false`,
  - `equivalent_driver_sandbox_mutated_store_design = false`,
  - `equivalent_driver_sandbox_pruned_all_equivalent_driver_candidates = false`,
  - `equivalent_driver_sandbox_pruned_equivalent_driver_count = 0`.
- Both runs also recorded:
  - `equivalent_driver_sandbox_status = unavailable`,
  - `equivalent_driver_sandbox_status_reason = sandbox_rwroute_failed: RapidWright partial route repair failed after clustered replication edit: Index 0 out of bounds for length 0`.

## Safety And Lifecycle
- Route/hold/pulse fast-gate checks stayed clean for both post-fix candidates.
- Equivalence was not run because both candidates regressed contest Fmax before the equivalence gate.
- Certificate artifacts were written successfully after the schema fix.
- No RW TimingModel evidence entered the promotion gate.
- Sandbox evidence confirms it did not write a checkpoint and did not mutate `DcpStore`.
- No mixed-mode smoke was run because the forced smokes already exposed the remaining blocking diagnostic.

## Remaining Gap
- The prune rule itself is implemented, but these two real-DCP Rosetta cases do not exercise it because sandbox affected-net RWRoute fails before post-rewire TimingModel can produce a complete estimate.
- Rosetta-style equivalent-driver optimism is now precisely diagnosed as:
  - preliminary equivalent-driver TimingModel remains optimistic,
  - post-rewire sandbox is attempted exactly once,
  - sandbox route repair fails with the bounded RapidWright diagnostic above,
  - candidate then falls through to the existing Vivado attempt and is rejected by contest Fmax.
- Next actionable fix: make equivalent-driver sandbox affected-net routing robust enough to produce complete post-rewire timing, or define a stricter selection policy for forced/mixed equivalent-driver when sandbox timing is unavailable.

