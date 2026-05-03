# P3 Feature Extraction Runtime Optimizations - 2026-05-02

## Scope
- Implemented bounded runtime optimizations for the Phase 3 feature extraction path without changing the `FeatureSnapshot` public contract, schema fields, DTO field names, policy, recipes, promotion logic, or LLM behavior.

## Changes
- Added a combined Vivado helper `fpl26_query_contest_clock_and_critical_paths` that emits the existing `FPL26_CONTEST_CLOCK` and `FPL26_CONTEST_PATH` rows from one `get_timing_paths` call.
- Added `VivadoSession.query_contest_clock_and_critical_paths(...)`; controller and the Phase 3 benchmark tool use it when available and keep a compatibility fallback to the older separate methods.
- Added per-stage timing records to `tools/phase3/run_feature_extractor_benchmark.py` and a checkpoint-content-keyed fast-gate cache for identical DCP fingerprints.
- Cached selected-branch routed net graphs inside `TimingGraphService.extractCriticalPathSummary(...)` so repeated branch walks on the same RapidWright net do not rebuild the PIP upstream map.
- Made `sinkClusterScore(net)` lazy: it is only computed for critical high-fanout, non-clock nets that can actually contribute to `fanout_cluster_score`.
- Replaced O(fanout squared) farthest sink selection with exact O(fanout) Manhattan extreme selection.
- Bounded alternate-routing richness sampling to at most 32 route nodes per selected branch; short branches still evaluate all nodes.

## Contract Notes
- The Tcl combined helper preserves the existing parseable output row formats rather than introducing new row schemas.
- The fast-gate cache is used only by the standalone Phase 3 benchmark tool and only when checkpoint byte count and SHA-256 match.
- Alternate-route richness is now a deterministic sample for long branches, so `congestion_score` and `route_fragility_score` may shift slightly on very long selected branches.

## Tests Run
- `python -m unittest tests.unit.test_worker_feature_source tests.unit.test_vivado_session tests.unit.test_tcl_contracts tests.unit.test_timing_math`
- `python -m py_compile tools\phase3\run_feature_extractor_benchmark.py src\fpl26_agent\sessions\vivado_session.py src\fpl26_agent\controller.py`
- `python -m unittest discover -s tests\unit`
- `python -m unittest discover -s tests\golden`
- `python tools\phase3\run_feature_extractor_benchmark.py --help`
- `python -m unittest discover -s tests\integration`

## External Tool Notes
- A bounded benchmark smoke was attempted with `python tools\phase3\run_feature_extractor_benchmark.py --filter vexriscv_re-place --max-dcps 1 --rw-request-timeout-sec 600 --vivado-command-timeout-sec 600`.
- The smoke did not reach DCP extraction because Vivado 2025.1 failed during startup with `ERROR: [Common 17-356] Failed to install all user apps` followed by `ERROR: [Common 17-39] 'load_features' failed due to earlier errors.`
- Existing benchmark DCPs remained read-only.

## Remaining Risks
- Full wall-clock improvement still needs a live Vivado environment that starts cleanly so the new stage timing can quantify per-stage savings.
- The combined timing query depends on the first path from `get_timing_paths -nworst N -max_paths N` matching the result from the previous separate `-nworst 1 -max_paths 1` call for the same contest clock. This is the intended Vivado ordering, and Python still validates the Fmax formula.
