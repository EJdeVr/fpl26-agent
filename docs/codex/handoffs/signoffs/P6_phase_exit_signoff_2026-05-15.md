# P6 Phase Exit Signoff - 2026-05-15

## Status

Phase 6 clustered replication is signed off for the current repo state.

P6 delivered a bounded topology-changing clustered replication action with RapidWright planning/apply, replication certificates, Vivado route/hold/pulse/timing signoff, and certificate-backed equivalence promotion. The final P6 implementation was completed through commit `1262d49` (`Cache ECOTools topology precondition`). Later commits have started P7 on top of this state; this signoff records the P6 baseline and evidence so later work can compare against it.

The final worktree was clean before this signoff file was added.

## Scope Completed

- `replicate.clustered.small` and `replicate.clustered.medium` execute through the Phase 6 controller path.
- Java RapidWright worker can plan/apply, or fail closed, for:
  - `ff_driver_fanout_replication_v1`
  - `lut_cell_replication_v1`
  - `equivalent_driver_rewire_v1`
  - `short_cone_replication_v1`
- Topology-changing edits produce P6 replication certificates consumed by the recipe-certificate equivalence path.
- Vivado remains final signoff truth for route, hold, pulse width, contest-clock timing, and promotion.
- RW TimingModel, RWRoute, boundary proof, placement proof, load-relief proof, equivalent-driver sandbox evidence, and planner rank evidence remain planner evidence only.
- Equivalent-driver keeps the strict one-sandbox policy: only the top-ranked equivalent-driver leader is sandboxed, and complete regression or incomplete confidence prunes all equivalent-driver candidates for the current planning pass.

## Final Seven-DCP Qualification

Final sequential qualification artifacts:

| DCP | Run ID | Outcome | Method / Reason | Delta Fmax MHz | Signoff / Rejection Evidence |
|---|---|---:|---|---:|---|
| `logicnets_jscl_2025.1` | `20260515T154753817002Z` | Promoted | `short_cone_replication_v1` | `+0.979493` | Route/hold/pulse clean, certificate equivalence PASS. Summary: `tools/phase6/outputs/20260515T154753817002Z/logicnets_jscl_2025.1/replicate.clustered.medium/summary.md` |
| `amd_mini-isp_2025.1` | `20260515T155259927776Z` | Rejected | `pre_apply_lut_control_source` | `0.000000` | Structured planner rejection before mutation from control-like LUT source evidence. Summary: `tools/phase6/outputs/20260515T155259927776Z/amd_mini-isp_2025.1/replicate.clustered.medium/summary.md` |
| `vtr_mcml_2025.1` | `20260515T155433731444Z` | Promoted | `ff_driver_fanout_replication_v1` | `+0.155375` | Route/hold/pulse clean, certificate equivalence PASS. Summary: `tools/phase6/outputs/20260515T155433731444Z/vtr_mcml_2025.1/replicate.clustered.medium/summary.md` |
| `ispd16_example2_2025.1` | `20260515T160056727322Z` | Promoted | `ff_driver_fanout_replication_v1` | `+0.383732` | Route/hold/pulse clean, certificate equivalence PASS. Summary: `tools/phase6/outputs/20260515T160056727322Z/ispd16_example2_2025.1/replicate.clustered.medium/summary.md` |
| `rosetta_digit-recognition_2025.1` | `20260515T161616228319Z` | Rejected | `route_repair_changed_criticality_unfavorably` | `-13.365688` | Candidate applied and route/hold/pulse fast gate passed, then contest-clock Fmax regressed before equivalence gate. Summary: `tools/phase6/outputs/20260515T161616228319Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/summary.md` |
| `rosetta_3d-rendering_2025.1` | `20260515T162449791792Z` | Rejected | `critical_sink_not_moved_for_large_fanout` | `-23.220592` | Candidate applied and route/hold/pulse fast gate passed, then contest-clock Fmax regressed before equivalence gate. Summary: `tools/phase6/outputs/20260515T162449791792Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md` |
| `boom_soc_2025.1` | `20260515T162842797944Z` | Rejected | `pre_apply_reset_or_clock_like_source` | `0.000000` | Structured planner rejection before mutation from reset/clock-like source evidence. Summary: `tools/phase6/outputs/20260515T162842797944Z/boom_soc_2025.1/replicate.clustered.medium/summary.md` |

Signoff interpretation:

- Three DCPs promoted with clean Vivado and certificate gates: `logicnets_jscl`, `vtr_mcml`, and `ispd16_example2`.
- Four DCPs produced valid non-promotions:
  - Two rejected before mutation on hard structural source safety (`amd_mini-isp`, `boom_soc`).
  - Two applied candidates but correctly refused promotion after verified contest-clock regression (`rosetta_digit-recognition`, `rosetta_3d-rendering`).
- No final seven-DCP outcome was a Java/RapidWright/Vivado crash, missing artifact, invalid script, lifecycle drift, or vague planner failure.

## Later Focused Runtime Smokes

After the seven-DCP qualification, runtime-only P6 optimizations were added and checked with focused smokes. They preserved the relevant selected candidates/outcomes and added runtime evidence.

| Optimization | Evidence Run | Baseline | Result |
|---|---|---|---|
| Lazy/cached placement target index | `rosetta_digit-recognition_2025.1`, `20260515T174536769485Z` | `20260515T161616228319Z` | Same LUT candidate/no-promotion path; LUT index builds reduced `4 -> 2`, build time `53270.9525ms -> 27870.3236ms`. |
| Lightweight placement bucket aggregation | `rosetta_digit-recognition_2025.1`, `20260515T180710137494Z` | `20260515T174536769485Z` | Same LUT candidate/no-promotion path; plan bucket `69.882s -> 47.210s`. |
| Indexed short-cone cone-cell placement | `logicnets_jscl_2025.1`, `20260515T182957023822Z` | `20260515T154753817002Z` | Same short-cone promotion and `+0.979493 MHz`; plan bucket `126.959s -> 63.894s`. |
| Lazy equivalent-driver index | `boom_soc_2025.1`, `20260515T184529452612Z` | `20260515T162842797944Z` | Same `pre_apply_reset_or_clock_like_source`; equivalent-driver index skipped, plan bucket `10.192s -> 5.896s`. |
| Equivalent-driver LogicalNetIndex reuse | forced `rosetta_3d-rendering_2025.1`, `20260515T190405410975Z` | `20260515T184955215305Z` | Same `equivalent_driver_post_rewire_sandbox_regression`, same sandboxed source/net, one sandbox candidate; ED index build `147.0752ms -> 95.1589ms`. |
| ECOTools precondition cache | `ispd16_example2_2025.1`, `20260515T191744728261Z`; `logicnets_jscl_2025.1`, `20260515T193208372776Z` | `20260515T160056727322Z`; `20260515T154753817002Z` | Same promotions and gains. `logicnets` proved cache reuse with `misses=1`, `hits=2`, apply bucket `2.849s -> 2.775s`. `ispd16` had evidence but no hits because the selected FF path needed one scan. |

Approximate measured RapidWright planner/apply bucket savings across the representative runtime smokes: `~114.6s`. Most of this came from placement-target indexing, lightweight placement bucket aggregation, and indexed short-cone placement.

## Test And Compile Evidence

Representative final verification after the last P6 runtime seam:

```text
python -m pytest tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_worker_feature_source.py tests/unit/test_rw_worker_client.py -q
220 passed, 63 subtests passed
```

Direct Java worker compile with discovered RapidWright jar passed outside the sandbox:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main java/rw_worker/src/main/java/**/*.java
passed
```

The sandboxed Java compile path can still trip the known Windows RapidWright jar close `AccessDeniedException`; this is an environment/sandbox issue, not a Java source compile failure.

## Safety Invariants Preserved

- No route/hold/pulse/equivalence/certificate gate was weakened.
- No benchmark-specific planner code was introduced.
- Vivado attempt limits and TimingModel candidate caps remained bounded.
- Equivalent-driver sandbox count remained one per planning pass.
- Hard source safety gates for real reset/clock/static/control topology remain hard.
- Occupied-site placement remains legal only through BEL/site-wire/control-set proof.
- TimingModel and sandbox evidence remain planner confidence evidence, not signoff truth.
- On promotion, official output is updated only after normal fast gate, contest-clock, and equivalence/certificate checks.

## Remaining Gaps And P7 Handoff Notes

- The four valid P6 non-promotions do not prove no possible future candidate can ever help those DCPs. They prove the current bounded clustered-replication planner either found a hard unsafe source class or found a candidate whose Vivado-checked timing regressed.
- The best next proof-deepening opportunities remain bounded and local:
  - more complete boundary proof recovery without relaxing hard control/reset/clock gates,
  - more placement evidence aggregation for dominant failure buckets,
  - better protocol/bundle structural proof for name-suspicious data nets,
  - further equivalent-driver indexing/runtime cleanup without changing one-sandbox policy.
- P7 work has already started in later commits. Treat this file as the P6 baseline when comparing future detour-move or shared-worker changes.

## Artifact Pointers

- Final seven-DCP summary roots:
  - `tools/phase6/outputs/20260515T154753817002Z/`
  - `tools/phase6/outputs/20260515T155259927776Z/`
  - `tools/phase6/outputs/20260515T155433731444Z/`
  - `tools/phase6/outputs/20260515T160056727322Z/`
  - `tools/phase6/outputs/20260515T161616228319Z/`
  - `tools/phase6/outputs/20260515T162449791792Z/`
  - `tools/phase6/outputs/20260515T162842797944Z/`
- Runtime-smoke summary roots:
  - `tools/phase6/outputs/20260515T174536769485Z/`
  - `tools/phase6/outputs/20260515T180710137494Z/`
  - `tools/phase6/outputs/20260515T182957023822Z/`
  - `tools/phase6/outputs/20260515T184529452612Z/`
  - `tools/phase6/outputs/20260515T190405410975Z/`
  - `tools/phase6/outputs/20260515T191744728261Z/`
  - `tools/phase6/outputs/20260515T193208372776Z/`
- Recent P6 runtime handoffs:
  - `docs/codex/handoffs/intra_phase/P6_lazy_placement_target_index_cache_2026-05-15.md`
  - `docs/codex/handoffs/intra_phase/P6_lightweight_placement_bucket_aggregation_2026-05-15.md`
  - `docs/codex/handoffs/intra_phase/P6_short_cone_indexed_placement_2026-05-15.md`
  - `docs/codex/handoffs/intra_phase/P6_lazy_equivalent_driver_index_2026-05-15.md`
  - `docs/codex/handoffs/intra_phase/P6_equivalent_driver_logical_index_reuse_2026-05-15.md`
  - `docs/codex/handoffs/intra_phase/P6_ecotools_precondition_cache_2026-05-15.md`
