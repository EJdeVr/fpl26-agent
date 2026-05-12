# P6 LUT Negative-Fmax Diagnosis - 2026-05-12

## Scope
- Added LUT-specific physical diagnosis for clean, certificate-valid candidates that lose contest-clock Fmax.
- Added pre-apply LUT pruning for candidate topologies that already have strong evidence of low value before paying for a Vivado repair/signoff roundtrip.
- Added LUT candidate search summary counters to plan artifacts.
- Kept route, hold, pulse, equivalence, and certificate gates strict.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutReplicationScoring.java`
  - Added explainable LUT pruning reasons:
    - `critical_sink_not_moved`
    - `replica_not_closer_to_critical_sink`
    - `input_boundary_cost_dominates_output_savings`
    - `clone_count_overhead_too_high`
    - `selected_moved_group_too_small_to_matter`
    - `control_like_input_risk_too_high`
  - Records the threshold values and score components used for each pruning decision in planner evidence.
  - Records `lut_output_benefit` and `lut_boundary_cost_dominates_output_savings`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplicationPlanner.java`
  - Carries `lut_search_summary` into ranked candidate plan metadata.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Tracks LUT sources, partitions, placement targets, evaluated/accepted/rejected topologies, and rejection buckets.
  - Adds `lut_search_summary` to no-plan responses and selected-plan metadata.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCertificateBuilder.java`
  - Copies LUT physical-score and threshold evidence into `pre_apply_admission` so promotion-gate diagnosis can use artifact-backed facts.
- `src/fpl26_agent/validation/promotion_gate.py`
  - Diagnoses LUT no-gain candidates from replication certificates instead of falling back to plain `no_contest_fmax_gain`.
  - New post-repair diagnoses include:
    - `critical_sink_not_moved`
    - `replica_not_closer_to_critical_sink`
    - `input_boundary_cost_dominates_output_savings`
    - `clone_count_overhead_too_high`
    - `selected_sinks_not_timing_relevant_after_repair`
    - `route_repair_changed_criticality_unfavorably`
    - `output_load_reduced_but_timing_path_shifted`
- `tests/unit/test_promotion_gate.py`
  - Added LUT certificate-based no-gain diagnosis coverage.
- `tests/unit/test_worker_feature_source.py`
  - Added source-level coverage for LUT pruning reasons, threshold evidence, certificate copying, and search summary counters.

## Validation
- Java compile:
  - `python -c "from pathlib import Path; from tests.integration.test_rw_worker_lifecycle import compile_worker; p=Path('tools/phase6/tmp/lut_diagnosis_compile/rw_worker_classes'); p.mkdir(parents=True, exist_ok=True); compile_worker(p); print('javac_compile_ok', p.resolve())"`
  - Result: passed.
  - Temporary compile output was removed after validation.
- Requested unit tests:
  - `python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `95 passed, 53 subtests passed`.
- Additional focused tests for touched Python/Java-source behavior:
  - `python -m pytest tests/unit/test_promotion_gate.py tests/unit/test_worker_feature_source.py -q`
  - Result: `86 passed, 9 subtests passed`.
- Direct Gradle note:
  - `.\gradlew -p java\rw_worker compileJava` could not run from the repo root because no `gradlew` script exists in this checkout. The project compile helper above is the same Java worker compile path used by recent Phase 6 handoffs.

## Behavior Notes
- LUT pre-apply pruning is now evidence-backed by named score components and logged thresholds.
- A clean LUT candidate that reaches promotion gate and loses Fmax can now report a physical diagnosis instead of only `no_contest_fmax_gain`.
- The planner summary includes zero-valued `applied` and `promoted` fields because planner-side artifacts are emitted before candidate apply/promotion. Apply/promotion truth remains in candidate result, timeline, and promotion artifacts.

## Open Risks / Next Smallest Task
- Run forced LUT benchmarks (`ispd16_example2`, `rosetta_3d-rendering`, `vtr_mcml`) to observe the new pruning/diagnosis against real candidate artifacts.
- If the new pruning is too conservative, move the current named thresholds into config-governed preset fields before tuning values.
- Consider adding post-apply timeline counters for LUT `applied` and `promoted` so search-summary style fields can be reconciled with lifecycle outcomes outside the planner.
