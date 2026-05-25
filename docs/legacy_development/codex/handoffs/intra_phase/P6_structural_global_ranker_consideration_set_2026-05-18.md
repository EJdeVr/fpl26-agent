# P6 Structural Global Ranker And Consideration Set Handoff

## Scope

Prompt 4 replaced clustered replication final selection with structural global ranking and a final consideration set. The selector no longer uses TimingModel allocation, cross-tactic effective rank score, rank floors, or ED sandbox confidence as final ranking inputs. The selected plan root now emits digest-valid structural and final-consideration evidence.

## Changed Files

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
  - Final selector now converts envelopes to `ClusteredCandidate`, ranks with `StructuralRanker.rankGlobally`, builds `FinalConsiderationSetBuilder.defaultBuilder().build(...)`, and selects the structural leader.
  - Root plan JSON is augmented with structural rank and final-consideration evidence, then `plan_digest` is recomputed.
  - Old TimingModel allocation/rank-floor/fallback selection calls are not invoked from final selection.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/FinalConsiderationSetBuilder.java`
  - Emits compact final-consideration evidence, global cap, pruned count, close ratios, leader id, candidate summaries, and inclusion reasons.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/StructuralRanker.java`
  - Global comparator is structural-only: impact class, moved critical sinks, critical path rank, source fanout drop, added burden, edit size, then source span/tactic/deterministic tie-breaks.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/{ff,lut,shortcone}/...` and `ClusteredReplicationService.java`
  - Plan factories stamp `cross_tactic_candidate_ranker=structural_ranker_final_consideration_v1`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/lut/LutCellReplication.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/shortcone/ShortConeReplication.java`
  - LUT/short-cone replica pin-map validation now requires every source physical-to-logical mapping to be preserved; extra RapidWright-added replica mappings are allowed.
- `src/fpl26_agent/validation/recipe_certificates.py`
  - Short-cone certificate validation now matches the apply proof: replica pin mapping may be a superset only if all source mappings are preserved.
- `tests/unit/test_worker_feature_source.py`
- `tests/unit/test_replication_certificates.py`
  - Added source guards for structural final selection/root evidence/digest recomputation and certificate tests for pin-map superset/missing-source-pin behavior.

## Eliminated Legacy Selection Paths

Final plan selection no longer calls:

- `allocateGlobalTimingEstimates`
- `markInsufficientRankCandidates`
- old `ranked(envelopes)` comparator selection
- `crossTacticSummaryCounters`
- `attachCrossTacticSelectionDiagnostics`
- cross-tactic rank floor pruning

Old helper methods still exist in `ReplicationCandidateEnvelope.java` for non-final legacy diagnostics/internal code paths, but there is no hidden fallback from the final selector to the old ranker.

## Verification Commands

Python unit suite:

```powershell
python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q
```

Result: `248 passed, 95 subtests passed in 4.39s`.

Direct Java compile:

```powershell
$rw = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"; $sources = Get-ChildItem -Path java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }; javac -cp $rw $sources
```

Result: passed with no compiler output. The command required outside-sandbox execution so `javac` could access the RapidWright jar without Windows sandbox `AccessDeniedException`.

## Benchmark Evidence

All final benchmark commands were run outside the sandbox with `--compile-worker always`.

### `ispd16_example2_2025.1`

Command:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter ispd16_example2_2025.1 --max-dcps 1 --compile-worker always
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T153930556572Z.json`
- Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T153930556572Z.md`
- Plan: `tools/phase6/outputs/20260518T153930556572Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260518T153930556572Z/ispd16_example2_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`

Result: `PROMOTED`, selected `short_cone_replication_v1`, Fmax `107.642626 -> 108.026358 MHz`, delta `+0.383732 MHz`, equivalence `PASS`, apply `ok`.

Root evidence: `structural_rank_policy=structural_rank_v1`, `structural_rank=1`, `structural_ranked_candidate_count=128`, `final_consideration_candidate_count=8`, `final_consideration_global_cap=8`, `final_consideration_pruned_count=40`, rank flags `timing_model_used_for_rank=false`, `proof_completeness_used_for_rank=false`, `sandbox_confidence_used_for_rank=false`, no root `cross_tactic_effective_rank_score`.

### `logicnets_jscl_2025.1`

Command:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker always
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T155156163902Z.json`
- Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T155156163902Z.md`
- Plan: `tools/phase6/outputs/20260518T155156163902Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260518T155156163902Z/logicnets_jscl_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`

Result: `PROMOTED`, selected `lut_cell_replication_v1`, Fmax `403.551251 -> 404.530744 MHz`, delta `+0.979493 MHz`, equivalence `PASS`, apply `ok`.

Root evidence: `structural_ranked_candidate_count=96`, consideration count/cap/pruned `8/8/88`, rank flags all false, no root old cross-tactic score/penalty fields.

### `vtr_mcml_2025.1`

Command:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter vtr_mcml_2025.1 --max-dcps 1 --compile-worker always
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T155457493429Z.json`
- Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T155457493429Z.md`
- Plan: `tools/phase6/outputs/20260518T155457493429Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260518T155457493429Z/vtr_mcml_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`

Result: valid no-promotion, selected `lut_cell_replication_v1`, apply `ok`, Fmax `62.247121 -> 61.728395 MHz`, delta `-0.518726 MHz`, rejected by Vivado gate reason `route_repair_changed_criticality_unfavorably`.

Root evidence: `structural_ranked_candidate_count=54`, consideration count/cap/pruned `8/8/14`, rank flags all false, no root old cross-tactic score/penalty fields.

### Forced ED `rosetta_3d-rendering_2025.1`

Command:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always
```

Artifacts:

- Record: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T155959474096Z.json`
- Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260518T155959474096Z.md`
- Plan: `tools/phase6/outputs/20260518T155959474096Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Apply: `tools/phase6/outputs/20260518T155959474096Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_apply_0001.json`

Result: valid no-promotion, selected `equivalent_driver_rewire_v1`, apply `ok`, Fmax `270.929287 -> 237.586125 MHz`, delta `-33.343162 MHz`, rejected by Vivado gate reason `equivalent_driver_source_relief_no_fmax_gain`.

Root evidence: `structural_ranked_candidate_count=12`, consideration count/cap/pruned `4/8/0`, rank flags all false, no root old cross-tactic score/penalty fields.

## Issues Found And Fixed

- First root-evidence implementation changed the plan payload after the digest was computed. `ispd16_example2_2025.1` run `20260518T153435577751Z` failed planning with `Clustered replication plan_digest mismatch for replication_plan payload`. Fixed by recomputing `plan_digest` after root evidence injection.
- The structural selector exposed a short-cone apply/certificate mismatch when RapidWright added an extra replica pin mapping. Fixed by aligning Java apply validation and Python certificate validation around source pin-map preservation instead of exact map equality.

## Remaining Risks

- TimingModel configuration keys are still present in action params and TimingModel evidence may still be logged for tactic diagnostics/pruning. They are not used for final global ranking; selected plan roots explicitly report `timing_model_used_for_rank=false`.
- Old helper methods for prior TimingModel allocation/rank-floor behavior remain in `ReplicationCandidateEnvelope.java`, but source tests assert the final selection overload does not call them.

## Commit

Commit required after cleanup.
