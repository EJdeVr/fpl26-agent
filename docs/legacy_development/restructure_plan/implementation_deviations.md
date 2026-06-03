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

## Phase 7 anchor artifact inspection

The Phase 7 prompt requested inspecting `path_group_anchor_resolution.json` and generated path-group artifact files after the general `feature_extraction` benchmark. The current general benchmark still records feature evidence through runtime summaries and does not materialize standalone feature artifact files in its per-scenario `artifacts/` directory. The general benchmark was used for controller measure-only proof, and the focused real `tools/feature_extraction/feature_extraction_benchmark.py` smoke was used for file-level proof that `path_group_anchor_resolution.json`, generated group snapshots, generated Tcl, and Tcl resolution artifacts remain present and compatible after the anchor-resolution split.

## Phase 8 enrichment artifact inspection

The Phase 8 prompt requested inspecting RapidWright predicate payload, enrichment, cross-group, derived-flag, and final-matrix artifacts. The current general benchmark records feature evidence through runtime summaries and does not materialize standalone feature artifact files in its per-scenario `artifacts/` directory. The general benchmark was used for controller/runtime proof, and the focused real `tools/feature_extraction/feature_extraction_benchmark.py` smoke was used for file-level proof that the RapidWright payload/enrichment artifacts, cross-group context, derived evidence flags, and final feature matrix remain present and compatible after the Phase 8 split.

## Phase 9 provider artifact inspection

The Phase 9 prompt requested inspecting `final_feature_matrix.json`, `candidate_path_group_snapshot.json`, `global_context.json`, and generated path-group artifacts after the general `feature_extraction` benchmark. The current general benchmark records the real measure-only control path but still does not materialize standalone feature artifact files in its per-scenario output directory. The corrected real general benchmark was used for one-DCP controller proof (`feature_extraction`, `stop_reason=measure_only`, zero candidates), and the focused real `tools/feature_extraction/feature_extraction_benchmark.py` smoke was used for file-level proof that final matrix, snapshot, global context, generated Tcl, Tcl resolution, and related feature artifacts remain present and compatible after adding `FeatureProvider`.

## Phase 10 cache benchmark inspection

The Phase 10 prompt's sample benchmark commands include `--manifest tools\benchmark\benchmark_manifest.example.yaml` together with CLI `--scenarios feature_extraction` and `--max-dcps 1`. In the current benchmark parser, a manifest with explicit `benchmarks` and `scenarios` owns those selections, so using that sample would run the manifest's broader smoke list instead of a one-DCP feature-only scenario. The Phase 10 dry-run and real smoke therefore omitted `--manifest` and used the CLI selections directly; both ran exactly one `feature_extraction` scenario for `vexriscv_re-place_2025.1`. As in Phases 4 through 9, the general benchmark does not materialize standalone feature JSON artifacts, so the focused real `tools/feature_extraction/feature_extraction_benchmark.py` smoke was used for file-level proof that final matrix, snapshot, global context, generated Tcl, Tcl resolution, and related feature artifacts remain present and compatible after adding the provider cache.

## Phase 11 measurement-provider benchmark inspection

The Phase 11 prompt repeats the manifest-plus-CLI feature-only benchmark examples. As documented in Phase 10, the current manifest owns its own benchmark/scenario selections, so the Phase 11 dry-run and real one-DCP feature-only smokes again omitted `--manifest` and used direct CLI selection for `vexriscv_re-place_2025.1`. The focused real `tools/feature_extraction/feature_extraction_benchmark.py --exercise-physopt-integration` smoke was used for file-level proof that the post-physopt measurement snapshot carries the expected `previous_attempts` overlay without adding measurement/provider cache dumps or raw Java/RapidWright payload artifacts.

## Phase 12 planner-boundary benchmark command

The Phase 12 prompt repeats manifest-plus-CLI examples for one-DCP feature-only and scripted physopt dry-run smokes. As documented for Phases 10 and 11, the current example manifest owns benchmark and scenario selections and would run its broader list instead of the requested single scenario. Phase 12 benchmark smokes therefore used direct CLI selection without `--manifest`: one dry-run `feature_extraction`, one dry-run `physopt.runtime`, and one real one-DCP `feature_extraction`. This changed only verification command selection; production benchmark control flow was not changed.

## Phase 13 action-gateway benchmark command

The Phase 13 prompt repeats manifest-plus-CLI examples for one-DCP physopt and feature-only smokes. The current example manifest still owns benchmark and scenario selections, so Phase 13 verification uses direct CLI selection without `--manifest` to run exactly one dry-run `physopt.runtime`, one dry-run `feature_extraction`, and one real one-DCP `physopt.runtime`. This changes only verification command selection; production benchmark control flow is unchanged.

## Phase 14 runtime-loop benchmark command

The Phase 14 prompt repeats the same manifest-plus-CLI examples for one-DCP runtime-loop smokes. The current example manifest still owns benchmark and scenario selections, so Phase 14 verification uses direct CLI selection without `--manifest` to run exactly one dry-run `physopt.runtime`, one dry-run `feature_extraction`, and one real one-DCP `physopt.runtime`. This changes only verification command selection; production benchmark control flow is unchanged.

## Phase 15 cache-reuse benchmark command

The Phase 15 prompt repeats the same manifest-plus-CLI examples for one-DCP runtime-loop smokes. The current example manifest still owns benchmark and scenario selections, so Phase 15 verification uses direct CLI selection without `--manifest` to run exactly one dry-run `physopt.runtime`, one dry-run `feature_extraction`, and one real one-DCP `physopt.runtime`. This changes only verification command selection; production benchmark control flow is unchanged.

## Phase 16 diagnostics-policy benchmark command

The Phase 16 prompt repeats the same manifest-plus-CLI examples for one-DCP runtime-loop smokes. The current example manifest still owns benchmark and scenario selections, so Phase 16 verification uses direct CLI selection without `--manifest` to run exactly one dry-run `physopt.runtime`, one dry-run `feature_extraction`, and one real one-DCP `physopt.runtime`. This changes only verification command selection; production benchmark control flow is unchanged.

## Phase 17 diagnostics-gating benchmark command

The Phase 17 dry-run examples also combine the example manifest with one-DCP CLI selections. The current manifest still owns its configured benchmark/scenario selections, so exact one-DCP verification uses direct CLI selections without `--manifest` when necessary. This changes only verification command selection; diagnostics-profile plumbing and production benchmark control flow are unchanged.
