# P6 Final Seven-DCP Qualification Handoff

## Context
- Started from a clean tree at `03486e9` (`Run focused P6 regression smokes`).
- Read `AGENTS.md`, `docs/codex/README.md`, and latest focused-smoke handoff.
- Inspected the requested baseline/focused artifacts while qualifying the final clustered replication behavior.
- Ran the seven requested DCPs one at a time. Invalid outcomes were fixed and the same DCP rerun before continuing.

## Fixes During Qualification
- Added critical-path slack fallback evidence and critical-net exploration deduplication.
  - Fixes the `vtr_mcml_2025.1` planning timeout by collapsing duplicate source/net/pin/sink scopes.
  - Emits `critical_net_evidence_count`, `critical_net_exploration_scope_count`, `skipped_duplicate_critical_net_scope_count`, and `critical_net_scope_dedup_policy=source_net_pin_sink_v1`.
- Tightened FF name-only classifier softness.
  - HLS FSM/control sink evidence is now hard rejected unless sink evidence is clean data-path evidence.
  - Prevented `rosetta_digit-recognition_2025.1` from applying an invalid FSM FF candidate.
- Fixed Java canonical JSON number emission for plan digests.
  - Java now emits decimal-form floating numbers compatible with Python canonical JSON for normal magnitudes.
  - Prevented `replication_plan` digest mismatches on generated LUT plans.
- Made equivalent-driver sandbox enablement available before timing allocation.
  - Equivalent-driver rank leaders in mixed mode can no longer look sandbox-disabled merely because preliminary timing was skipped/deferred.
  - `rosetta_3d-rendering_2025.1` now rejects planner-side on complete sandbox regression instead of applying an unsafe equivalent-driver candidate.
- Added post-allocation rank selection pruning.
  - Complete/partial TimingModel candidates must have positive effective rank.
  - Planner-fallback candidates must clear the existing configured `cross_tactic_model_eligible_rank_penalty` margin.
  - Emits `cross_tactic_insufficient_rank_score`, `cross_tactic_min_selectable_rank_score`, and `cross_tactic_rank_score_margin`.
  - Prevented near-zero fallback candidates from spending Vivado attempts on `rosetta_digit-recognition_2025.1` and negative fallback FF attempts on `rosetta_3d-rendering_2025.1`.

## Verification
- Python/unit/golden:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py tests/golden/test_replication_certificate_schema.py -q`
  - Result: `222 passed, 67 subtests passed`.
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Result: passed.

## Final Qualification Artifacts
All runs used:
`python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter <DCP> --max-dcps 1 --compile-worker always`

| DCP | Run ID | Outcome | Evidence |
|---|---:|---|---|
| `logicnets_jscl_2025.1` | `20260515T030840003770Z` | PROMOTED, `+0.979493 MHz`, `+0.006 ns` | `short_cone_replication_v1`; route/hold/pulse clean; equivalence PASS; certificate written |
| `amd_mini-isp_2025.1` | `20260515T031233786105Z` | REJECTED | planner-side `pre_apply_lut_control_source`; no apply; control/protocol source evidence |
| `vtr_mcml_2025.1` | `20260515T031335777172Z` | PROMOTED, `+0.155375 MHz`, `+0.040 ns` | `ff_driver_fanout_replication_v1`; target `SLICE_X58Y87/BFF`; BEL-local placement quality evidence; route/hold/pulse clean; equivalence PASS; certificate written |
| `ispd16_example2_2025.1` | `20260515T031846914904Z` | PROMOTED, `+0.383732 MHz`, `+0.033 ns` | `ff_driver_fanout_replication_v1`; target `SLICE_X158Y297/CFF2`; route/hold/pulse clean; equivalence PASS; certificate written |
| `rosetta_digit-recognition_2025.1` | `20260515T033721977177Z` | REJECTED | planner-side `pre_apply_state_or_fsm_source`; no apply; equivalent-driver sandbox regression and insufficient-rank evidence also present |
| `rosetta_3d-rendering_2025.1` | `20260515T034025232133Z` | REJECTED | planner-side `equivalent_driver_post_rewire_sandbox_regression`; no apply; complete sandbox evidence |
| `boom_soc_2025.1` | `20260515T034206787232Z` | REJECTED | planner-side `pre_apply_reset_or_clock_like_source`; no apply; reset/clock/control source evidence |

Note: the final planner-fallback selection margin was added during the `rosetta_digit-recognition_2025.1` rerun. Earlier promoted selections are above that new floor (`logicnets` `0.260802`, `vtr_mcml` `0.171093`, `ispd16_example2` `0.444099` effective rank score), and `amd_mini-isp` is a hard pre-rank control-source rejection.

Key artifact paths:
- Summary JSONs: `tools/phase6/outputs/phase6_recipe_benchmark_<run_id>.json`.
- Timelines: `tools/phase6/outputs/<run_id>/<dcp>/replicate.clustered.medium/logs/timeline.md`.
- Plan JSONs: `tools/phase6/outputs/<run_id>/<dcp>/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`.
- Apply JSONs for promoted runs: same directory, `rw_clustered_replication_apply_0001.json`.
- Certificates for promoted runs:
  - `tools/phase6/outputs/20260515T030840003770Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/runs/logicnets_jscl_2025.1/20260515T030840003770Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
  - `tools/phase6/outputs/20260515T031335777172Z/vtr_mcml_2025.1/replicate.clustered.medium/artifacts/runs/vtr_mcml_2025.1/20260515T031335777172Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
  - `tools/phase6/outputs/20260515T031846914904Z/ispd16_example2_2025.1/replicate.clustered.medium/artifacts/runs/ispd16_example2_2025.1/20260515T031846914904Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.replication_certificate.json`
- Equivalence PASS artifacts for promoted runs:
  - `tools/phase6/outputs/20260515T030840003770Z/logicnets_jscl_2025.1/replicate.clustered.medium/artifacts/equivalence/logicnets_jscl_2025.1/20260515T030840003770Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`
  - `tools/phase6/outputs/20260515T031335777172Z/vtr_mcml_2025.1/replicate.clustered.medium/artifacts/equivalence/vtr_mcml_2025.1/20260515T031335777172Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`
  - `tools/phase6/outputs/20260515T031846914904Z/ispd16_example2_2025.1/replicate.clustered.medium/artifacts/equivalence/ispd16_example2_2025.1/20260515T031846914904Z_replicate.clustered.medium/0001_0001_replicate-clustered-medium.equivalence.json`

## Invalid Runs Fixed
- `vtr_mcml_2025.1` at `20260515T011429883972Z`: planner timeout. Fixed by critical-net scope dedup.
- `rosetta_digit-recognition_2025.1` at `20260515T021411018559Z`: invalid FF apply on HLS FSM source. Fixed by stricter FF structural data proof.
- `rosetta_digit-recognition_2025.1` at `20260515T022034515534Z` / `20260515T023125861767Z`: plan digest mismatch. Fixed by Java/Python canonical numeric compatibility.
- `rosetta_3d-rendering_2025.1` at `20260515T024714026661Z`: equivalent-driver applied with sandbox evidence disabled. Fixed by initializing sandbox config on equivalent-driver envelopes.
- `rosetta_3d-rendering_2025.1` at `20260515T025243628710Z`: sandbox pruned equivalent-driver, but negative-rank FF fallback still consumed Vivado. Fixed by rank selection floor.
- `rosetta_digit-recognition_2025.1` at `20260515T033119864191Z`: near-zero planner fallback LUT consumed Vivado and was rejected post-repair. Fixed by requiring planner-fallback candidates to clear the configured confidence margin.

## Result
- Seven DCPs completed with valid outcomes.
- Promotions: 3 (`logicnets`, `vtr_mcml`, `ispd16_example2`).
- Structured planner rejections: 4 (`amd_mini-isp`, `rosetta_digit-recognition`, `rosetta_3d-rendering`, `boom_soc`).
- No code/infrastructure failures remain in the final artifact set.
- No route, hold, pulse-width, equivalence, certificate, or Vivado promotion gate was weakened.
