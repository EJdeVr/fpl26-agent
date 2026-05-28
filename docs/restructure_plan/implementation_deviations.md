# Implementation Deviations

## Phase 0 dry-run benchmark command

The prompt's sample combined dry-run command included `--max-iterations 1`, but the current benchmark contract requires `feature_extraction` scenarios to run with zero iterations. `tools/benchmark/manifest.py` normalizes `feature_extraction` to runtime loop, planner null, no action id, and `max_iterations = 0`; `tools/benchmark/runner.py` also enforces zero iterations for that scenario.

For the Phase 0 combined dry-run covering `feature_extraction,physopt.runtime`, the command omitted `--max-iterations 1` and used the current benchmark parser/manifest behavior. The dry-run succeeded and wrote the expected artifacts under `tools\benchmark\outputs\restructure_phase0_dry_run_20260528T183837\20260528T163838957369Z`. No production behavior was changed.

## Phase 2 final matrix benchmark inspection

The Phase 2 prompt requested inspection of `final_feature_matrix.json`, but the current general benchmark feature-only output layout does not emit a standalone file with that name. The real Phase 2 benchmark output was inspected through the emitted `feature_snapshot.summary` timeline event, and `build_llm_feature_matrix(...)` was run on that snapshot to verify that the compatibility matrix still contains only `global_context` and `candidate_path_group_snapshot`, uses the expected schema versions, and does not expose raw Tcl/debug fields in the compact candidate groups. No benchmark or production artifact behavior was changed.
