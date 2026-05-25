# P6 Equivalent-Driver Candidate Scoring And Caps Handoff - 2026-05-14

## Scope Completed
- Replaced first-match equivalent-driver planning with bounded indexed candidate enumeration.
- Added cap-safe sink partitioning and deterministic scoring for equivalent-driver rewire candidates.
- Kept equivalent-driver apply mutation semantics unchanged, relying on the richer certificate/apply proof shape from the previous seam.
- Forced equivalent-driver mode remains callable.

## Implementation Notes
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverRewire.java`
  - Added `EquivalentDriverIndex` keyed by LUT primitive type, INIT, and connected input-net map.
  - Added deterministic candidate lookup that skips the source LUT and unsafe alternative nets.
  - Added `EquivalentDriverScore` with score components:
    - source fanout reduction,
    - source route-span reduction,
    - critical sink moved to alternative,
    - alternative-driver distance benefit,
    - moved-cluster distance benefit,
    - alternative-net fanout growth penalty,
    - changed-net cost,
    - structural proof tier.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Reuses LUT source classification for equivalent-driver sources, including forced equivalent-driver mode.
  - Builds one equivalent-driver structural index per planning pass.
  - Generates `SinkPartitionPlan` candidates with one moved group and zero replicas.
  - Rejects equivalent-driver candidates when full sink proof exceeds `max_candidate_sinks * max_sink_groups`.
  - Rejects moved groups exceeding `max_candidate_sinks` before apply.
  - Emits real envelope fields: planner score, admission tier, soft flags, critical-sink moved, moved sink count, changed cell count `0`, changed net count `2`.
  - Lets equivalent-driver cap-safe large-fanout partitions pass apply validation when the bounded planner proof is present.
- `tests/unit/test_worker_feature_source.py`
  - Updated source guards for bounded scored equivalent-driver envelopes and cap-safe admission.

## Benchmark Smoke
- Command, run outside sandbox as required:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_digit-recognition_2025.1 --max-dcps 1 --compile-worker always`
- Output:
  - Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260514T145202731407Z.json`
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260514T145202731407Z.md`
  - Scenario: `tools/phase6/outputs/20260514T145202731407Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/`
- Result:
  - Plan/apply both succeeded for `equivalent_driver_rewire_v1`; previous `replication_change_scope_invalid` over-cap apply failure is gone.
  - Selected plan moved 18 sinks with `max_candidate_sinks=96`; original full proof had 135 sinks, within the full proof cap `96 * 19`.
  - Candidate was rejected by Vivado contest Fmax regression: `366.972477 -> 356.506239 MHz`, delta `-10.466238 MHz`.
  - Fast gate after repair was route/hold/pulse clean.
  - Vivado opens: 3, corresponding to baseline open, candidate open, rollback open.

## Verification
- `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `196 passed, 63 subtests passed`
- Direct Java compile:
  - Compile all `java/rw_worker/src/main/java/**/*.java` with `javac`, RapidWright jar discovered by `fpl26_agent.config.discover_rapidwright_jar()`, output to `java/rw_worker/build/classes/java/main`.
  - Result: passed outside the sandbox.
  - Note: sandbox compile still hits the known RapidWright standalone jar `AccessDeniedException`.

## Open Risks
- Equivalent-driver still has no local TimingModel estimate, so cross-tactic ranking falls back to planner score. The forced rosetta smoke selected a MODEL_ELIGIBLE candidate with `alternative_driver_not_closer_to_critical_sink` and then lost Fmax.
- The next seam should add equivalent-driver no-gain diagnosis and decide whether to add RW TimingModel/geometry calibration before spending Vivado attempts.
- Mixed-mode seven-DCP validation still needs a rerun after the next equivalent-driver calibration seam.

## Next Smallest Task
- Add equivalent-driver TimingModel or stronger geometry ranking so candidates with negative route-span and worse alternative-driver critical distance are demoted before Vivado, while preserving cap-safe admission and certificate proof.
