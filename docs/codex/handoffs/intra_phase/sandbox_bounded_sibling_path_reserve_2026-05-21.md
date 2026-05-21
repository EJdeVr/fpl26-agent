# Sandbox Bounded Sibling-Path Reserve - 2026-05-21

## Scope Completed
- Added bounded sibling-path coverage to the affected-path resolver.
- Added sibling probe kinds:
  - `vivado_sibling_critical_path`
  - `edit_family_sibling_path`
- Kept the single external knob: `clustered_sandbox_probe_budget`.
- Derived sibling caps internally and logged them in `probe_coverage_summary.derived_caps`:
  - `sibling_path_reserve = min(16, budget / 32)`
  - `sibling_per_family_cap = 4`
  - `sibling_per_endpoint_cap = 4`

## Behavior
- Sibling paths are selected only from supplied critical-path skeletons. The resolver does not scan the design, enumerate fanout, or ask RapidWright for full-design max timing.
- Direct affected branches are resolved before sibling probes.
- Siblings are conservative indexed-family matches using bracketed vector-like names, e.g. `foo[16] -> foo[]`.
- Direct-context siblings require:
  - an affected seed resolving to a full path,
  - a sibling path in the same indexed family,
  - the same endpoint.
- Edit-family siblings are only selected from indexed families already present in the critical-path context and remain capped.
- High-fanout-style families do not expand unless the sibling path is already present in the supplied diverse critical-path context.

## Replay Observation
- Replay on `tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium` passed:
  - `tools/phase6/tmp/sandbox_replay_stage7_vtr_final_summary.json`
- The saved VTR artifact predates the affected-path/sibling model and still reports `physical_diff_probe_union_worst_rw_delay`.
- Its `critical_paths_0001.json` is non-diverse:
  - `path_count = 64`
  - `unique_startpoint_count = 1`
  - `unique_first_branch_count = 1`
  - all paths are bit 16.
- Therefore the artifact cannot prove bit-6 sibling selection. With a fresh diverse timing context containing bit 6, the resolver would consider it eligible through the indexed family `one__7_q_reg[]` / `one__7_q[]` and same endpoint, then apply the sibling caps.

## Verification
- Replay:
  - `python tools/phase6/tmp/replay_generic_sandbox.py --artifact-dir tools/phase6/outputs/20260520T203934865614Z/vtr_mcml_2025.1/replicate.clustered.medium --summary-only --output tools/phase6/tmp/sandbox_replay_stage7_vtr_final_summary.json`
- Tests:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_tcl_contracts.py -q`
  - Result: `167 passed, 84 subtests passed`
- Direct Java compile:
  - `javac` over all `java/rw_worker/src/main/java/**/*.java` with the discovered RapidWright standalone JAR.
  - Result: `javac_returncode 0`

## Caveats
- Sibling probes are coverage, not signoff proof.
- No benchmark was run in this seam.
- No benchmark-specific family name such as `one__7_q` was hardcoded.
- The resolver still cannot discover a sibling absent from the supplied critical-path context unless future bounded edit-family discovery is added deliberately.
