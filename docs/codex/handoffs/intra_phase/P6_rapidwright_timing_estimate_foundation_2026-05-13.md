# P6 RapidWright Timing Estimate Foundation - 2026-05-13

## Scope
- Added a shared Java RapidWright timing-estimate foundation for future clustered-replication ranking artifacts.
- Kept the seam artifact-only: no FF/LUT planner scoring, promotion, certificate, equivalence, or signoff behavior consumes the new estimates.
- The estimate API is tactic-neutral around generic driver splits: source driver cell/pin/net, original sink pins, moved sink groups, replica placement targets, boundary input net evidence, and optional critical sink pin.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateService.java`
  - Adds `estimateDriverSplit(...)`, caches built device-level `TimingModel` objects by part/device identity, and avoids design-level `TimingManager`/`TimingGraph` caching.
  - Resolves current source/sink pins conservatively, creates only transient replica site-pin objects for no-mutation estimates, and returns incomplete status/counts for missing ordinary evidence.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/TimingEstimateModels.java`
  - Adds `DriverSplitTimingRequest`, `DriverSplitTimingEstimate`, per-sink/per-net estimate records, and boundary evidence summary output.
  - Emits `model_status`, unresolved pin/net counts, and explicit comparative/not-signoff scope.
- `tests/unit/test_worker_feature_source.py`
  - Adds source-level regression coverage proving the service/models exist, use `TimingModel`, call `build()`, emit `model_status`, and remain unwired from FF/LUT scoring.
- `docs/codex/repo_map.md`, `docs/codex/dependency_map.md`, `docs/codex/test_inventory.md`
  - Records the new artifact-only timing-estimate seam and coverage obligations.

## Tool/API Facts
- Installed RapidWright jar inspected locally:
  - `C:\Users\emiel\AppData\Local\Programs\Python\Python313\Lib\site-packages\rapidwright\rapidwright-2025.2.1-standalone-win64.jar`
- `javap` confirmed `TimingModel(Device)`, `TimingModel.build()`, and `TimingModel.calcDelay(...)` overloads are present in the installed dependency.
- `SitePinInst` supports transient construction with `(boolean, String, SiteInst)`, which the service uses for replica driver-side no-mutation estimates.

## Validation
- Java worker compile through existing integration helper:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/timing_estimate_compile/classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"`
  - Result: passed.
- Exact requested Gradle command:
  - `.\gradlew -p java\rw_worker compileJava`
  - Result: failed because this checkout has no repo-root `gradlew`.
- Repo-local Gradle fallback:
  - `C:\fpl26\THESIS\tools\gradle-9.5.0\bin\gradle.bat -p java\rw_worker compileJava`
  - Result: failed before compilation because Gradle could not find a Java 17 toolchain; only `C:\Program Files\Java\jdk-21` is installed.
- Focused source regression:
  - `python -m pytest tests/unit/test_worker_feature_source.py::WorkerFeatureSourceTests::test_shared_timing_estimate_service_is_artifact_only_foundation -q`
  - Result: passed.
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py -q`
  - Result: `82 passed, 17 subtests passed`.

## Accepted Outcomes
- Timing estimates are explicitly comparative pre-Vivado ranking artifacts, not Vivado Fmax, signoff truth, certificate proof, route legality, hold, pulse-width, or promotion evidence.
- Missing pins/nets fail closed as `model_status: incomplete` with unresolved counts and null delay fields rather than fake zero delays.
- Device-level timing-model lifecycle is separated from design-level timing-analysis state.

## Remaining Risks / Next Task
- The service is not yet wired into planner candidate ranking. A future bounded seam should decide where to persist timing-estimate artifacts and how to compare same-assumption candidates without changing certificate/signoff semantics.
- Replica-side estimates depend on RapidWright accepting transient site-pin objects for approximate `TimingModel.calcDelay(...)`; real-DCP artifact smoke should be added before using these values for ranking.
