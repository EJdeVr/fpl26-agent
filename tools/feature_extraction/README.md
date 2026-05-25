# Feature Extraction Benchmark

`feature_extraction_benchmark.py` is the focused real-tool smoke harness for the feature extraction reimplementation. It launches Vivado and RapidWright through the repository session wrappers, initializes a case-local `official_output.dcp`, verifies both tools load the same checkpoint identity, writes the Prompt 0 artifact filenames, emits real Vivado setup critical paths in `vivado_critical_paths.json`, and builds the timing-only `candidate_path_group_snapshot.json`.

Run a small smoke:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5
```

Generated DCPs are deleted by default after artifact evidence is recorded. Use `--save-output-dcp` only when you need to inspect the case-local `official_output.dcp`.
