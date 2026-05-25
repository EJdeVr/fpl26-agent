# P6 Scoring Revamp Seven-DCP Benchmark Handoff - 2026-05-14

## Summary
- Ran the requested mixed-mode `replicate.clustered.medium` scoring-revamp benchmark sweep across all seven listed DCPs, one DCP per command, outside the sandbox.
- The current code produced two clean promotions and five evidence-backed rejections.
- No safety gates were weakened. Vivado route/hold/pulse/equivalence/certificate checks remain final truth, and RapidWright TimingModel evidence remains planner-only.

## Tests
- Requested unit/source/action-preset slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py -q`
  - Result: `196 passed, 61 subtests passed`.

## Benchmark Runs
| DCP | Run ID | Outcome | Selected/Reason | Key Evidence |
|---|---|---|---|---|
| `logicnets_jscl_2025.1` | `20260514T120606750859Z` | promoted | `short_cone_replication_v1`, one-cell cone | Fmax `403.551251 -> 404.530744 MHz`, route/hold/pulse OK, equivalence PASS, `cross_tactic_final_rank=1`, `cross_tactic_ranked_candidate_count=216` |
| `amd_mini-isp_2025.1` | `20260514T120820383643Z` | rejected before mutation | `pre_apply_valid_protocol_source` | no apply artifact; planner rejected protocol/control-like sources with source-class evidence |
| `vtr_mcml_2025.1` | `20260514T120909720956Z` | rejected after clean topology attempt | `route_repair_changed_criticality_unfavorably` | selected `lut_cell_replication_v1`, route/hold/pulse OK but Fmax delta `-0.408026 MHz`; LUT index/budget/source-cache evidence active |
| `ispd16_example2_2025.1` | `20260514T121429557295Z` | promoted | `ff_driver_fanout_replication_v1` | Fmax `29.629630 -> 30.013362 MHz`, route/hold/pulse OK, equivalence PASS, `cross_tactic_ranked_candidate_count=1920` |
| `rosetta_digit-recognition_2025.1` | `20260514T122749173722Z` | rejected at apply boundary | `replication_change_scope_invalid` | selected `equivalent_driver_rewire_v1`; apply rejected `candidate sink count exceeds max_candidate_sinks`; equivalent-driver follow-up explicitly deferred |
| `rosetta_3d-rendering_2025.1` | `20260514T122917818414Z` | rejected after clean topology attempt | `no_contest_fmax_gain` | selected certificate-clean `equivalent_driver_rewire_v1`, route/hold/pulse OK but Fmax delta `-33.343162 MHz`; equivalent-driver no-gain diagnosis deferred |
| `boom_soc_2025.1` | `20260514T123145186211Z` | rejected before mutation | `pre_apply_reset_or_clock_like_source` | no apply artifact; planner rejected reset/clock-like sources with exact source-class evidence |

## Runtime / Scoring Evidence
- Vivado attempts stayed bounded: one candidate per DCP.
- Timeline open/reload counts:
  - `logicnets_jscl`: 2 Vivado opens, 2 RW reloads, 1 route repair.
  - `amd_mini-isp`: 1 Vivado open, 1 RW reload, 0 route repairs.
  - `vtr_mcml`: 3 Vivado opens, 2 RW reloads, 1 route repair.
  - `ispd16_example2`: 2 Vivado opens, 2 RW reloads, 1 route repair.
  - `rosetta_digit-recognition`: 2 Vivado opens, 2 RW reloads, 0 route repairs.
  - `rosetta_3d-rendering`: 3 Vivado opens, 2 RW reloads, 1 route repair.
  - `boom_soc`: 1 Vivado open, 1 RW reload, 0 route repairs.
- TimingModel stayed bounded and planner-only:
  - `logicnets_jscl` short-cone estimated 8 candidates, pruned 0.
  - `vtr_mcml` selected LUT had `rw_timing_model_status=complete`, `rw_timing_pruned=false`, and a rank penalty rather than a hard TimingModel prune.
  - `ispd16_example2` selected FF had incomplete TimingModel evidence and was not pruned.
- LUT runtime counters remained active on `vtr_mcml`:
  - `lut_placement_search_mode=indexed_by_region`
  - `lut_candidate_topologies_evaluated=24`
  - `lut_candidate_topologies_budget_capped=320`
  - `lut_source_fact_cache_hits=418`
  - Remaining runtime gap: `lut_placement_index_build_calls=120`, so repeated per-source LUT index reuse is still an actionable optimization.

## Artifacts
- Benchmark summary JSON/MD:
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T120606750859Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T120820383643Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T120909720956Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T121429557295Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T122749173722Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T122917818414Z.json`
  - `tools/phase6/outputs/phase6_recipe_benchmark_20260514T123145186211Z.json`
- Per-design timeline/plan/apply/candidate/certificate/equivalence artifacts remain under:
  - `tools/phase6/outputs/<run_id>/<dcp>/replicate.clustered.medium/`

## Cleanup
- Removed 10 generated `.dcp`/`.edf` binaries from the seven current-code benchmark output roots after analysis.
- Kept JSON/MD/candidate/certificate/equivalence artifacts.

## Follow-Up Notes
- Per user direction, no equivalent-driver rewire logic was changed in this seam.
- Equivalent-driver findings are recorded in `docs/codex/open_issues_ledger.md` as later work:
  - planner should avoid apply-invalid equivalent-driver scopes over `max_candidate_sinks`,
  - promotion diagnostics should eventually replace generic equivalent-driver `no_contest_fmax_gain` with certificate-backed no-gain reasons.
- A non-final exploratory rerun of `rosetta_digit-recognition` after an in-progress equivalent-driver cap guard was discarded from the final result set because that code was reverted.
