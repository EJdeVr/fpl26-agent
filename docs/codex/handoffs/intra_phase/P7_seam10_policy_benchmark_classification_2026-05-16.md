# P7 Seam 10 Policy And Benchmark Classification Handoff

Date: 2026-05-16

## Scope

Implemented P7 policy-mode and benchmark-classification hardening for detour movement.

Preserved invariants:
- P7 movement proof remains audit-only.
- Promotion still requires exact logical hash plus Vivado signoff.
- `official_output.dcp` changes only through lifecycle/promotion primitives.
- RapidWright/feature evidence remains planner evidence only.
- No P8/P9/P10, LLM, or clock optimization behavior was enabled.

## Changes

- `policy/rules.py`
  - P7 detour admission now uses action-preset `min_detour_ratio`.
  - P7 detour admission now also requires nonnegative hold margin, positive local CLB headroom, route-fragility evidence, and no broad hard-block/clock-region risk.
- `policy/action_ranker.py`
  - Added movement-specific deterministic scoring that distinguishes conservative guided moves from fence-aware spread/fragility cases.
- `configs/action_presets.yaml`
  - Tightened both P7 movement presets to `max_impacted_nets=2` and `max_route_repair_nets=2`.
- `NetSafety.java`
  - `clockLike(...)` now treats tokenized `CLK` as clock-like, preventing plain `clk` nets from entering impacted/repair scope.
- `tools/phase7/run_recipe_portfolio_benchmark.py`
  - Preserves worker `planner_contract` rejection diagnostics in plan call summaries.
  - Fails thin `detour_move_planning_no_supported_candidate` outcomes unless rejected-count or placement evidence is present.
  - Emits rejected-count/placement-search evidence in scenario markdown.

## Benchmark Loop

All benchmark commands were run outside the sandbox.

1. `logicnets_jscl_2025.1` policy canary:
   - Command: `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios policy --filter logicnets_jscl_2025.1 --max-dcps 1 --compile-worker auto`
   - Initial run: `tools/phase7/outputs/20260516T152723745622Z`
   - Diagnosis: planner rejection was clean but top-level record flattened rejection evidence away.
   - Fix: benchmark now carries `planner_contract.rejected_counts_by_reason` into event records and markdown.

2. `vexriscv_re-place_2025.1` policy after preset-threshold admission:
   - Run: `tools/phase7/outputs/20260516T153515745363Z`
   - Diagnosis: unacceptable Vivado repair failure because `clk` entered the repair scope.
   - Fix: `NetSafety.clockLike(...)` now catches tokenized `CLK`.

3. `vexriscv_re-place_2025.1` policy after clock-like fix:
   - Run: `tools/phase7/outputs/20260516T153836058109Z`
   - Diagnosis: still unacceptable Vivado repair failure on a three-net scope.
   - Fix: current P7 movement presets use two-net repair/impact caps.

4. Final small `vexriscv_re-place_2025.1` policy:
   - Run: `tools/phase7/outputs/20260516T154120364207Z`
   - Result: succeeded, `2` candidates, `0` promotions, `0` apply calls, `0` Vivado route repair calls, stable input/official hashes, evidence-backed planner rejections.

5. Final small `logicnets_jscl_2025.1` policy:
   - Run: `tools/phase7/outputs/20260516T154215699660Z`
   - Result: succeeded, `2` candidates, `0` promotions, `0` apply calls, `0` Vivado route repair calls, stable input/official hashes, evidence-backed planner rejections.

6. Medium `rosetta_optical-flow_2025.1` policy:
   - Run: `tools/phase7/outputs/20260516T154315955441Z`
   - Result: succeeded, `2` candidates, `0` promotions, `0` apply calls, `0` Vivado route repair calls, stable input/official hashes, evidence-backed planner rejections.

## Tests Run

- `python -m py_compile tools/phase7/run_recipe_portfolio_benchmark.py tests/unit/test_phase7_benchmark_tool.py`
  - passed
- `python -m pytest tests/unit/test_phase7_benchmark_tool.py -q`
  - `5 passed`
- `python -m py_compile src/fpl26_agent/policy/rules.py src/fpl26_agent/policy/action_ranker.py tests/unit/test_policy_actions.py`
  - passed
- `python -m pytest tests/unit/test_policy_actions.py -q`
  - `20 passed, 45 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -k "detour_move_apply_rejects_control_like_impacted_nets or detour_move_planner_rejects_unsafe_impacted_nets_before_candidates" -q`
  - `2 passed, 119 deselected, 7 subtests passed`
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_policy_actions.py -q`
  - `23 passed, 45 subtests passed`

## Remaining Risks

- No P7 movement candidate promoted in this seam.
- No huge-design benchmark was run after the small and medium final-code runs were clean.
- The two-net cap is intentionally conservative. It may reject DCPs that need a wider local repair scope, but those wider scopes were not acceptable under the current benchmark-quality bar.
- Benchmark evidence is still smoke-level and is not Phase 7 final signoff.
