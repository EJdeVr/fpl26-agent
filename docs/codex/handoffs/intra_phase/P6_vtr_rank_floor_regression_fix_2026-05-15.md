# P6 VTR Rank-Floor Regression Fix - 2026-05-15

## Scope
- Investigated the `vtr_mcml_2025.1` regression where FF driver fanout replication promoted before Prompt 11 but stopped before Vivado after structured boundary proof evidence.
- Fixed the ranker behavior that let non-signoff partial TimingModel evidence hard-prune structurally legal FF/LUT/short-cone candidates.
- Preserved true hard gates: structural safety, boundary/placement legality, configured strong TimingModel pruning, certificates, Vivado route/hold/pulse/equivalence, and final Fmax.
- Left equivalent-driver sandbox pruning unchanged.

## Root Cause
- Pre-Prompt-11 promoting run `20260515T094508473776Z` selected a critical-sink-moved FF candidate using planner fallback evidence because RW TimingModel was unavailable/incomplete. Vivado proved `62.247121 -> 62.402496 MHz` (`+0.155375 MHz`).
- Prompt 11 structured boundary proof made more machine-readable boundary facts available. The same class of vtr FF candidate then produced partial TimingModel evidence: `rw_timing_output_model_status=complete`, `rw_timing_boundary_model_status=incomplete`, `rw_timing_confidence=output_complete_boundary_incomplete`, `rw_timing_candidate_ordering_score=-0.445833`, `unresolved_count=3`.
- `ReplicationCandidateEnvelope` incorrectly treated output-only partial evidence as `complete_timing` and converted rank score below zero into `rw_timing_pruned=true` with `cross_tactic_insufficient_rank_score`. That was a planner/ranker regression, not a hard FPGA safety proof.

## Code Changes
- `ReplicationCandidateEnvelope` now treats the cross-tactic rank floor as diagnostic evidence for otherwise selectable FF/LUT/short-cone candidates:
  - emits `cross_tactic_rank_score_below_selection_floor`,
  - records score/margin/floor evidence,
  - does not set `rw_timing_pruned`,
  - does not call the pruned-candidate recorder for `cross_tactic_insufficient_rank_score`.
- Output-only TimingModel evidence with incomplete boundary timing is labeled `rw_timing_output_model_partial_boundary_normalized_benefit` and `partial_timing`, not `complete_timing`.
- Source tests assert the diagnostic-only rank-floor behavior and guard against reintroducing the old hard prune path.

## Verification
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - `217 passed, 63 subtests passed`
- Direct Java compile with `javac` and `fpl26_agent.config.discover_rapidwright_jar()` passed outside the sandbox.

## Benchmark Evidence
- Forced FF vtr:
  - Run: `20260515T132926802459Z`
  - Outcome: promoted `ff_driver_fanout_replication_v1`, Fmax `62.247121 -> 62.402496 MHz` (`+0.155375 MHz`), route/hold/pulse clean, equivalence `PASS`.
- Mixed vtr:
  - Run: `20260515T133615758080Z`
  - Outcome: promoted `ff_driver_fanout_replication_v1`, Fmax `62.247121 -> 62.402496 MHz` (`+0.155375 MHz`), route/hold/pulse clean, equivalence `PASS`.
- Mixed logicnets:
  - Run: `20260515T134204260345Z`
  - Outcome: promoted `short_cone_replication_v1`, Fmax `403.551251 -> 404.530744 MHz` (`+0.979493 MHz`), route/hold/pulse clean, equivalence `PASS`.
- Mixed ispd16:
  - Run: `20260515T134618404731Z`
  - Outcome: promoted `ff_driver_fanout_replication_v1`, Fmax gain `+0.383732 MHz`, route/hold/pulse clean, equivalence `PASS`.
- Structured/non-promoting checks:
  - `amd_mini-isp_2025.1`, run `20260515T135952073727Z`: valid no-promotion by `pre_apply_lut_control_source`.
  - `rosetta_digit-recognition_2025.1`, run `20260515T140046740294Z`: candidate attempted after widened rank-floor behavior, rejected by Vivado route-repair timing regression (`route_repair_changed_criticality_unfavorably`), route/hold/pulse clean.
  - `rosetta_3d-rendering_2025.1`, run `20260515T140508267955Z`: candidate attempted after widened rank-floor behavior, rejected by timing/benefit evidence (`critical_sink_not_moved_for_large_fanout`) with route/hold/pulse clean.
  - `boom_soc_2025.1`, run `20260515T140816296103Z`: valid no-promotion by `pre_apply_reset_or_clock_like_source`.

## Notes
- The fix intentionally widens candidate scope: rank floor can demote/order but cannot prove a safe candidate impossible.
- Partial RW TimingModel remains planner-only evidence. It can rank candidates and configured strong complete TimingModel pruning can still reject, but partial/output-only evidence cannot replace Vivado signoff.
- The unrelated `docs/codex/phase_briefs/P7_detour_move.md` dirty file was present before this task and remains untouched.
