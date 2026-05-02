# P3 phase exit signoff

## Scope completed
- P3 seams 1 through 4 are implemented and committed.
- `FeatureSnapshot` is schema-backed and serializes deterministically.
- Policy thresholds are explicit in `configs/default.yaml`, exposed as typed config, and logged at CLI startup.
- The persistent Java worker exposes a real `get_feature_snapshot` boundary through the existing stdio JSON transport.
- `controller.run_baseline_harness(...)` builds a schema-valid, classified `FeatureSnapshot` from Vivado contest metrics plus RapidWright-derived worker support data.
- Python feature calculators and deterministic pathology classification are present and unit-tested.
- `configs/action_presets.yaml` exists as declarative preset data only.
- Golden coverage includes repeatable high-fanout and detour-heavy classified snapshots.

## Commits
- `f20d53f` - Implement P3 seam1 feature snapshot contract
- `c0a387c` - Implement P3 seam2 worker feature boundary
- `100a5c4` - Implement P3 seam3 Python feature modules
- `c9bbf8d` - Implement P3 seam4 presets and determinism
- This commit - Harden P3 feature snapshot pipeline

## Phase 3 acceptance evidence
- Current QA hardening evidence:
  - `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> passed, 58 tests.
  - `$env:PYTHONPATH='src'; python -m unittest discover -s tests/golden` -> passed, 6 tests.
  - `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> passed, 13 tests, 2 skipped.
- Targeted real-worker evidence:
  - `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_feature_snapshot` -> passed, 2 tests. This covers repeated worker extraction and full snapshot assembly on public `vexriscv_re-place_2025.1.dcp` and `amd_mini-isp_2025.1.dcp`.
  - `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_controller_baseline` -> passed, 2 tests.

## Boundary notes
- The P3 `RwWorkerServer.java` edit stayed minimal: it constructs feature services and adds one `get_feature_snapshot` dispatch case. The transport architecture remains line-delimited JSON over stdin/stdout.
- Intra-phase cross-seam edits were used only where needed to preserve contracts: `types.py` for the Python DTO mirror, `DcpStore.java` for resident loaded-checkpoint feature access, `main.py` for active-threshold logging, and `controller.py` for baseline snapshot construction.
- No policy admission/ranking, recipe execution, promotion gate, benchmark override, or LLM code was added.
- RapidWright-derived values remain feature/ranking support only; Vivado remains the authoritative timing/signoff oracle.

## 2026-05-02 QA hardening addendum
- Worker-side feature support values are now extractor-backed instead of synthetic proxies: RapidWright timing graph paths, timing edges, repeated critical objects, routed PIPs, endpoint tiles, clock regions, and real fabric/site resources replace the previous whole-design fanout and count formulas.
- `feature_extraction.critical_path_count`, `feature_extraction.detour_top_n`, and `feature_extraction.high_fanout_min` are typed config keys and are logged at startup.
- The prompt-approved P3 exception for `features/snapshot.py` and minimal `controller.py` snapshot wiring is recorded in repo memory; this remains feature extraction only.
- Benchmark ID derivation remains explicitly deferred as `Path(input_dcp).stem` until later benchmark/contest integration work.

## Remaining checkpoint
- P3 brief calls for human review at phase exit before merge.
