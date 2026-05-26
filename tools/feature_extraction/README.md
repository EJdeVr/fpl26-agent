# Feature Extraction Benchmark

`feature_extraction_benchmark.py` is the focused real-tool smoke harness for the feature extraction reimplementation. It launches Vivado and RapidWright through the repository session wrappers, initializes a case-local `official_output.dcp`, verifies both tools load the same checkpoint identity, and calls the production evidence extractor used by runtime measurement. It writes the Prompt 0 artifact filenames, emits real Vivado setup critical paths in `vivado_critical_paths.json`, builds candidate groups in `candidate_path_group_snapshot.json`, runs capped Vivado setup/hold selector validation in `selector_validation.json`, validates generated Vivado `group_path` groups in `vivado_path_group_validation.json`, adds global context in `global_context.json`, writes RapidWright geometry/route/fanout/pressure evidence in `rapidwright_enrichment.json`, records branch-splitting decisions in `branch_splitting_report.json`, populates `cross_group_context` with bounded diagnostics in `cross_group_context_diagnostics.json`, and adds transparent per-group evidence hints with trace diagnostics in `derived_evidence_flags_diagnostics.json`. Each case also writes `logs/timeline.json`, a flushed JSON timeline with config/checkpoint/tool startup, Vivado Tcl script, RapidWright request, Python extraction-step, artifact-write, cleanup, and case-end duration events so slow benchmark phases can be identified directly.

Run a small smoke:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20 --timing-path-branch-pair-scan-limit 128 --timing-path-segment-fallback-limit 16 --timing-path-anchor-search-limit 64
```

Add `--exercise-runtime-measurement` to write `runtime_measurement_summary.json`, a narrow smoke artifact proving `measure_current_best(...).feature_snapshot.to_dict()` has the same evidence-first shape.

Add `--exercise-physopt-integration --physopt-action physopt.runtime` to select the current most-critical generated candidate group, run one scoped `phys_opt_design ... -path_groups {pg_...}` attempt, write local/global timing and `report_phys_opt` artifacts, pass the result through the promotion gate, and prove the next feature snapshot carries `global_context.previous_attempts`.

Generated DCPs are deleted by default after artifact evidence is recorded. Use `--save-output-dcp` only when you need to inspect the case-local `official_output.dcp`.
