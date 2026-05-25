# P6 Clustered Replication Final Qualification Handoff - 2026-05-14

## Scope
- Ran the final seven-DCP mixed-mode clustered replication qualification pass.
- Fixed two qualification blockers found during artifact inspection:
  - Equivalent-driver certificates could carry structured `equivalent_driver_no_gain_diagnosis` evidence, but the schema only allowed scalar `topology_score_components`.
  - Cross-tactic summary counters counted timing-budget-skipped candidates as `total_timing_estimated_candidates`, making bounded TimingModel use look unbounded.
- Did not rerun every benchmark after the diagnostics-only counter fix per user direction. Only rerun when evidence was needed:
  - reran both Rosetta equivalent-driver cases after the certificate schema fix,
  - reran `logicnets_jscl_2025.1` and `amd_mini-isp_2025.1` after the counter fix before the user stopped the rerun loop.

## Files Changed
- `schemas/replication_certificate.schema.json`
  - Added `equivalentDriverScoreComponents`.
  - Added structured `equivalentDriverNoGainDiagnosis`.
  - Kept arbitrary equivalent-driver topology score entries scalar; only `equivalent_driver_no_gain_diagnosis` is structured.
- `tests/unit/test_replication_certificates.py`
  - Added regression coverage for structured equivalent-driver no-gain diagnosis.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
  - Split TimingModel counter semantics into attempted vs skipped.
  - Added `timing_skipped_per_tactic` and `total_timing_skipped_candidates`.
- `tests/unit/test_worker_feature_source.py`
  - Added source-level checks for the new bounded counter fields.

## Verification
- Focused certificate/schema/source tests:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_replication_certificates.py tests/golden/test_replication_certificate_schema.py -q`
  - Result: `155 passed, 40 subtests passed`.
- Full requested unit/source/schema suite:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py tests/golden/test_replication_certificate_schema.py -q`
  - Result: `213 passed, 67 subtests passed`.
- Promotion gate check:
  - `rg -n "rw_timing" src/fpl26_agent/validation/promotion_gate.py`
  - Result: no matches; RapidWright timing is still not a promotion-gate input.
- Java compile:
  - Discovered RapidWright jar through `fpl26_agent.config.discover_rapidwright_jar()`.
  - Sandbox compile hit the known RapidWright jar `AccessDeniedException` on close.
  - Reran direct `javac` outside the sandbox; compile succeeded.

## Qualification Artifacts

| Benchmark | Run | Outcome | Selected tactic / reason | Delta MHz | Opens | RW reloads |
|---|---|---|---|---:|---:|---:|
| `logicnets_jscl_2025.1` | `20260514T172108298509Z` | promoted | `short_cone_replication_v1` | `+0.979493` | 2 | 2 |
| `amd_mini-isp_2025.1` | `20260514T172355878442Z` | rejected | `pre_apply_valid_protocol_source` | `0.000000` | 1 | 1 |
| `vtr_mcml_2025.1` | `20260514T164127227007Z` | promoted | `ff_driver_fanout_replication_v1` | `+0.132019` | 2 | 2 |
| `ispd16_example2_2025.1` | `20260514T164654690961Z` | promoted | `ff_driver_fanout_replication_v1` | `+0.383732` | 2 | 2 |
| `rosetta_digit-recognition_2025.1` | `20260514T171013332013Z` | rejected | `equivalent_driver_source_relief_no_fmax_gain` | `-10.466238` | 3 | 2 |
| `rosetta_3d-rendering_2025.1` | `20260514T171255254280Z` | rejected | `equivalent_driver_source_relief_no_fmax_gain` | `-33.343162` | 3 | 2 |
| `boom_soc_2025.1` | `20260514T170240150802Z` | rejected | `pre_apply_reset_or_clock_like_source` | `0.000000` | 1 | 1 |

## Safety Findings
- Promoted candidates:
  - `logicnets_jscl_2025.1`: route clean, hold clean, pulse-width clean, certificate/equivalence PASS.
  - `vtr_mcml_2025.1`: route clean, hold clean, pulse-width clean, certificate/equivalence PASS.
  - `ispd16_example2_2025.1`: route clean, hold clean, pulse-width clean, certificate/equivalence PASS.
- Pre-apply rejections:
  - `amd_mini-isp_2025.1`: protocol/control-like sources; no mutation or Vivado candidate attempt.
  - `boom_soc_2025.1`: reset/clock-like sources; no mutation or Vivado candidate attempt.
- Equivalent-driver no-gain rejections:
  - Both Rosetta cases now pass apply-response certificate schema validation and reach the Vivado candidate path.
  - Both reject safely after route/hold/pulse checks remain clean but contest Fmax regresses.
  - Equivalence is not run for these rejected candidates because the promotion gate rejects on no contest Fmax gain first.

## Baseline Comparison
- `logicnets_jscl_2025.1` still matches the known short-cone promotion shape: `+0.979493 MHz`.
- `ispd16_example2_2025.1` still matches the known FF promotion shape: `+0.383732 MHz`.
- `vtr_mcml_2025.1` promotes again in mixed mode using FF. This confirms the cross-tactic ranker no longer loses solely to a complete-but-bad LUT estimate.
- `rosetta_digit-recognition_2025.1` improved from the old `replication_change_scope_invalid` failure to a real equivalent-driver attempt with concrete no-gain diagnosis.
- `rosetta_3d-rendering_2025.1` still no-gains, but the rejection is now `equivalent_driver_source_relief_no_fmax_gain` with equivalent-driver diagnosis rather than a vague generic no-gain.

## Runtime / Boundedness
- Vivado candidate attempts stayed bounded: one candidate per DCP.
- Vivado opens:
  - promotions use two opens: baseline plus candidate,
  - pre-apply no-plan rejections use one open,
  - equivalent-driver no-gain rejections use three opens: baseline, candidate, rollback/reopen best.
- `logicnets_jscl_2025.1` after the counter fix reports:
  - `total_timing_estimated_candidates=12`,
  - `total_timing_skipped_candidates=204`,
  - `planned_vivado_attempts_from_ranker=1`.
- Older pre-counter-fix artifacts may show inflated `total_timing_estimated_candidates` because skipped candidates were counted as estimated. This was a diagnostic counter bug, not a candidate explosion; the code now reports attempted and skipped separately.

## Open Risks
- Equivalent-driver RapidWright timing appears over-optimistic on both Rosetta cases:
  - `rosetta_digit-recognition_2025.1`: RW estimated `+309.3 ps` effective benefit, Vivado Fmax regressed by `-10.466238 MHz`.
  - `rosetta_3d-rendering_2025.1`: RW estimated `+537.2 ps` effective benefit, Vivado Fmax regressed by `-33.343162 MHz`.
- Safety is intact because Vivado rejected both, but equivalent-driver ranking likely needs calibration:
  - stronger alternative-net fanout-growth penalties,
  - stronger route-span relief requirement,
  - or historical suppression after equivalent-driver no-gain on similar scopes.
- Final counter-corrected artifacts are not available for `vtr_mcml`, `ispd16_example2`, both Rosetta runs, or `boom_soc` because the user explicitly stopped the full rerun loop to avoid spending more Vivado time. Their behavioral artifacts remain valid.

## Next Smallest Task
- Calibrate equivalent-driver rank policy against the two Rosetta no-gain cases while preserving the current certificate/apply safety proof.
- Avoid rerunning all seven DCPs unless the change affects non-equivalent-driver tactics or cross-tactic selection behavior.
