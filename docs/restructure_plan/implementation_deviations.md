# Implementation Deviations

## Phase 0 dry-run benchmark command

The prompt's sample combined dry-run command included `--max-iterations 1`, but the current benchmark contract requires `feature_extraction` scenarios to run with zero iterations. `tools/benchmark/manifest.py` normalizes `feature_extraction` to runtime loop, planner null, no action id, and `max_iterations = 0`; `tools/benchmark/runner.py` also enforces zero iterations for that scenario.

For the Phase 0 combined dry-run covering `feature_extraction,physopt.runtime`, the command omitted `--max-iterations 1` and used the current benchmark parser/manifest behavior. The dry-run succeeded and wrote the expected artifacts under `tools\benchmark\outputs\restructure_phase0_dry_run_20260528T183837\20260528T163838957369Z`. No production behavior was changed.

## Phase 2 final matrix benchmark inspection

The Phase 2 prompt requested inspection of `final_feature_matrix.json`, but the current general benchmark feature-only output layout does not emit a standalone file with that name. The real Phase 2 benchmark output was inspected through the emitted `feature_snapshot.summary` timeline event, and `build_llm_feature_matrix(...)` was run on that snapshot to verify that the compatibility matrix still contains only `global_context` and `candidate_path_group_snapshot`, uses the expected schema versions, and does not expose raw Tcl/debug fields in the compact candidate groups. No benchmark or production artifact behavior was changed.

## Phase 4 general benchmark artifact-file inspection

The Phase 4 prompt requested checking required feature artifact files in the general benchmark `feature_extraction` scenario. The current general benchmark still records feature evidence through runtime summaries and does not materialize standalone `FEATURE_EXTRACTION_ARTIFACT_FILENAMES` files in its per-scenario `artifacts/` directory. The real general feature-only smoke was still run and inspected for measure-only control flow. Required feature artifact filenames, schema contracts, `final_feature_matrix.json`, and `final_feature_extraction.json` were verified with the focused real `tools/feature_extraction/feature_extraction_benchmark.py` smoke, which is the current artifact-file-producing harness. The focused harness was adjusted so successful runs preserve the writer-produced `final_feature_extraction.json` snapshot instead of overwriting it with the benchmark case envelope.

## Phase 5 generated Tcl artifact inspection

The Phase 5 prompt requested inspecting generated group, generated Tcl, and Tcl resolution artifact files after the general `feature_extraction` benchmark. As in Phase 4, the current general benchmark records feature evidence through runtime summaries and does not materialize standalone feature artifact files. The general benchmark was still used for controller measure-only proof, and the focused real `tools/feature_extraction/feature_extraction_benchmark.py` smoke was used for file-level proof that `candidate_path_group_snapshot.json`, `path_group_generated_tcl.json`, and `path_group_tcl_resolution.json` remain present and compatible.

## Phase 6 path-group artifact inspection

The Phase 6 prompt requested inspecting generated path-group artifact files after the general `feature_extraction` benchmark. The current general benchmark still does not materialize standalone feature artifact files in its per-scenario `artifacts/` directory, so the general benchmark was used for controller measure-only proof and the focused real `tools/feature_extraction/feature_extraction_benchmark.py` smoke was used for file-level proof. That focused run verified the generated group snapshot, `path_group_generated_tcl.json`, and `path_group_tcl_resolution.json` after the path-group creation module split.
