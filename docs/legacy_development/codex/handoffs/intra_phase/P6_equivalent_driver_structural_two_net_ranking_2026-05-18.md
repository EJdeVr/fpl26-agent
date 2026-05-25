# P6 Equivalent-Driver Structural Two-Net Ranking

Date: 2026-05-18

## Scope

Prompt 3 replaced equivalent-driver rank truth with structural two-net ranking.
ED candidates now rank source relief against destination burden without
TimingModel ordering, pre-sandbox confidence rank, or the ED-only sandbox
confidence gate. Current input wiring is represented as an internal no-op
baseline; if it ranks above all ED mutations, ED emits no mutation and reports
`equivalent_driver_current_wiring_structural_baseline_wins`.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/StructuralImpact.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/StructuralRanker.java`
- `tests/unit/test_worker_feature_source.py`
- `docs/codex/repo_map.md`

## Implementation Notes

- Added ED destination-burden rank evidence:
  - destination fanout before/after/growth,
  - destination route span before/after/growth,
  - destination critical-path touch count,
  - moved sinks outside destination footprint.
- `EquivalentDriverPlanCandidate.compareRanked(...)` now delegates mutation
  ordering to `StructuralRanker.comparatorFor(EQUIVALENT_DRIVER_REWIRE)`.
- Removed ED rank use of:
  - `preSandboxConfidenceRank`,
  - `equivalent_driver_pre_sandbox_rank_score`,
  - `rw_timing_equivalent_driver_*`,
  - current-wiring TimingModel baseline comparison,
  - ED-only post-rewire sandbox confidence pruning.
- Kept old TimingModel files available for remaining diagnostic/non-ED paths,
  but ED envelopes pass zero timing budget and no timing callbacks.
- Added bounded logged structural rank identifiers so large sink partitions are
  emitted as stable SHA-256 digests instead of megabyte-scale tie-break strings.
- Replaced regex string-field extraction in `JsonSupport.optionalStringField`
  with a small scanner. This fixed a Java worker crash seen when apply parsed a
  large structural-rank plan payload.

## Tests And Compile

- `python -m pytest tests/unit/test_worker_feature_source.py -q`
  - Result: `122 passed, 34 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `243 passed, 95 subtests passed`
- Direct Java compile:
  - Command used `fpl26_agent.config.discover_rapidwright_jar()` and direct
    `javac` over `java/rw_worker/src/main/java/**/*.java`.
  - Final outside-sandbox result: pass, no output.
- `git diff --check`
  - Result: pass; only Windows CRLF warnings.

## Benchmark Evidence

### Infrastructure Failure Found And Fixed

Two early raw ED smokes failed before valid planner/Vivado evaluation:

- `tools/phase6/outputs/20260518T133514842917Z/...`
- `tools/phase6/outputs/20260518T134034879876Z/...`

Both rejected as `rw_replication_apply_response_invalid`. Timeline evidence
showed the RapidWright worker exited in Java regex matching while parsing the
large apply request. This was a code/infrastructure failure, not a valid planner
rejection. The fix was the scanner-based `JsonSupport.optionalStringField` plus
bounded structural rank summary identifiers.

### Original DCP, Raw ED, Sandbox Disabled

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always --disable-equivalent-driver-sandbox
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T134250914917Z.json`
- Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T134250914917Z.md`
- Plan: `tools/phase6/outputs/20260518T134250914917Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260518T134250914917Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Timeline: `tools/phase6/outputs/20260518T134250914917Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`

Result:

- Input Fmax: 270.929287 MHz
- Candidate Fmax: 237.586125 MHz
- Delta: -33.343162 MHz
- Outcome: rejected by `equivalent_driver_source_relief_no_fmax_gain`
- Apply status: `ok`
- Selected ED rewire: `p_512_in` -> `ram_reg_0_255_0_0_i_5_n_6`
- Structural rank evidence:
  - policy: `structural_rank_v1+two_net_repartition_no_timing_model_v1`
  - rank truth: `structural_two_net_repartition`
  - `timing_model_used_for_rank=false`
  - `sandbox_confidence_used_for_rank=false`
  - source fanout drop: 29
  - destination fanout growth: 29
  - destination span growth: 32000
  - moved outside destination footprint: 16

This is a valid planner/Vivado no-gain rejection. Raw ED can still create a bad
candidate when sandbox is disabled, but the final gate rejects it.

### Original DCP, Default ED

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T134639983684Z.json`
- Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T134639983684Z.md`
- Plan: `tools/phase6/outputs/20260518T134639983684Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260518T134639983684Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Timeline: `tools/phase6/outputs/20260518T134639983684Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`

Result:

- Input Fmax: 270.929287 MHz
- Candidate Fmax: 237.586125 MHz
- Delta: -33.343162 MHz
- Outcome: rejected by `equivalent_driver_source_relief_no_fmax_gain`
- Apply status: `ok`
- Selected ED rewire: `p_512_in` -> `ram_reg_0_255_0_0_i_5_n_6`
- Evidence confirms old ED-only sandbox rank path is gone:
  - `equivalent_driver_sandbox_policy=ed_only_sandbox_confidence_gate_removed_structural_rank_v1`
  - no `equivalent_driver_post_rewire_sandbox_status`
  - `timing_model_used_for_rank=false`
  - `sandbox_confidence_used_for_rank=false`

### Degraded DCP From Preserved Candidate Root

Command:

```text
python tools/phase6/run_recipe_portfolio_benchmark.py --benchmarks-root tools/phase6/outputs/20260516T191204810141Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/preserved_candidates --include-output-dcps --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --max-dcps 1 --compile-worker always
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T134927894739Z.json`
- Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T134927894739Z.md`
- Plan: `tools/phase6/outputs/20260518T134927894739Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260518T134927894739Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`
- Timeline: `tools/phase6/outputs/20260518T134927894739Z/0001_pending_gate_candidate_scratch_1__0001_replicate-clustered-medium__equivalent_driver_source_relief_no_fmax_gain/replicate.clustered.medium/logs/timeline.md`

Result:

- Input Fmax: 255.754476 MHz
- Candidate Fmax: 266.240682 MHz
- Delta: +10.486206 MHz
- Outcome: promoted
- Equivalence: `PASS`
- Selected ED rewire: `ram_reg_0_255_0_0_i_5_n_6` ->
  `ram_reg_0_255_0_0_i_5__0_n_6`
- Structural rank evidence:
  - policy: `structural_rank_v1+two_net_repartition_no_timing_model_v1`
  - rank truth: `structural_two_net_repartition`
  - `timing_model_used_for_rank=false`
  - `sandbox_confidence_used_for_rank=false`
  - source fanout drop: 26
  - destination fanout: 58 -> 84
  - destination span growth: 9000
  - moved outside destination footprint: 17
- Rank trace:
  - rank 1 selected `ram_reg_0_255_0_0_i_5__0_n_6`
  - rank 2 restorative `p_512_in`
  - rank 3 higher-burden `ram_reg_0_255_0_0_i_5__1_n_6`

The degraded DCP is recoverable by the new structural ED ordering without using
hidden provenance or TimingModel rank evidence.

## Remaining Notes

- The current-wiring no-op baseline did not win in these three required smokes;
  all selected mutation candidates had direct critical sink movement and source
  fanout relief. The baseline path is present in code and emits
  `equivalent_driver_current_wiring_structural_baseline_wins` if it wins.
- Some `rw_timing_*` fields remain as diagnostics with null/unavailable values
  and zero ED timing budget. They are not rank truth for ED.
- The default ED run now behaves like the raw run because this prompt removed
  the old ED-only sandbox confidence gate by design. Future generic sandbox work
  should add the tactic-agnostic optional final chooser discussed separately.

