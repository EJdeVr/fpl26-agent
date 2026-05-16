# P7 Seam 9 Benchmark-Driven Planner Quality Handoff

Date: 2026-05-16

## Scope

Implemented the first benchmark-driven P7 planner-quality tuning pass for `move.detour_guided` and `move.detour_guided_fence_aware`.

Preserved invariants:
- P7 movement proof remains audit-only.
- Promotion still requires exact logical hash plus Vivado route/hold/pulse/timing signoff.
- `official_output.dcp` changes only through lifecycle/promotion primitives.
- Occupied-site/free-BEL movement remains disabled.
- No P8/P9/P10, LLM, or clock optimization behavior was enabled.

## Code Changes

- `configs/action_presets.yaml`
  - Lowered `move.detour_guided.min_detour_ratio` from `2.5` to `1.5`.
  - Lowered `move.detour_guided_fence_aware.min_detour_ratio` from `2.5` to `1.25`.
  - Tightened both P7 actions to `max_impacted_nets=4` and `max_route_repair_nets=4`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/PlacementSearch.java`
  - Tightened LUT target legality so the target output BEL pin must have a connected site pin before accepting a target, including empty sites.
  - Kept site-wire/site-pin occupancy helpers tolerant of empty sites after the physical output connectivity proof exists.
- `tests/unit/test_action_presets.py`
  - Added assertions pinning the tuned P7 detour thresholds and four-net repair/impact caps.
- `tests/unit/test_worker_feature_source.py`
  - Added source-level assertions for the output-site-pin legality guard and its ordering before site-wire checks.

## Benchmark Loop

All benchmark commands were run outside the sandbox because Vivado/RapidWright need real DCP/tool access.

1. Baseline small guided canary:
   - Command: `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios move.detour_guided --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto`
   - Run: `tools/phase7/outputs/20260516T145408746847Z`
   - Result: pre-mutation no-candidate rejection, only `detour_ratio_below_minimum:72`.
   - Diagnosis: not acceptable; threshold was too high for a DCP whose feature snapshot reported `max_detour_ratio=1.8888888888888888`.

2. After lowering guided threshold:
   - Run: `tools/phase7/outputs/20260516T145541940138Z`
   - Result: one apply attempt, rejected at Vivado repair.
   - Diagnosis: not acceptable; preserved candidate repair transcript reported Vivado pin mapping failure: the selected empty LUT target had no routable output site pin.

3. After output-site-pin legality fix:
   - Run: `tools/phase7/outputs/20260516T150409494325Z`
   - Result: clean pre-mutation rejection on `vexriscv_re-place_2025.1`, `0` applies, `placement_targets_considered=66060`, `placement_targets_legal=0`, and samples showing `LUT target output site pin is unavailable` / required site-wire conflicts.

4. Small `logicnets_jscl_2025.1` guided after threshold tuning:
   - Run: `tools/phase7/outputs/20260516T150509948750Z`
   - Result: one apply attempt, rejected at Vivado repair with route not clean.
   - Diagnosis: not acceptable; the candidate used a seven-net repair scope, too broad for the conservative P7 local move.

5. After four-net repair/impact cap:
   - Guided run: `tools/phase7/outputs/20260516T150906413246Z`
   - Fence-aware run: `tools/phase7/outputs/20260516T151052248545Z`
   - Result: both clean pre-mutation no-candidate rejections with branch-incidence, control-like, detour-threshold, and unsupported-cell buckets.

6. Additional small guided smoke:
   - Command: `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios move.detour_guided --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker auto`
   - Run: `tools/phase7/outputs/20260516T151158832856Z`
   - Result: clean pre-mutation no-candidate rejection with non-incident, unsupported-cell, and detour-threshold buckets.

7. Additional small two-scenario smoke:
   - Command: `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios move.detour_guided,move.detour_guided_fence_aware --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto`
   - Run: `tools/phase7/outputs/20260516T151503663689Z`
   - Result: both scenarios clean pre-mutation no-candidate rejections with control-like, non-incident, non-CLB, and detour-threshold buckets.

8. First medium two-scenario smoke after small results were stable:
   - Command: `python tools/phase7/run_recipe_portfolio_benchmark.py --scenarios move.detour_guided,move.detour_guided_fence_aware --filter rosetta_optical-flow_2025.1 --max-dcps 1 --compile-worker auto`
   - Run: `tools/phase7/outputs/20260516T151750946892Z`
   - Result: both scenarios clean pre-mutation no-candidate rejections. Guided considered `280536` targets with `72` legal empty-site targets; fence-aware considered `1604200` targets with `120` legal empty-site targets. Rejections were unsafe impacted nets, no legal empty target for selected scopes, predicted span reduction below minimum, non-incident branch nets, detour threshold, and unsupported cells.

## Tests Run

- `python -m pytest tests/unit/test_config.py tests/unit/test_policy_actions.py -q`
  - `31 passed, 37 subtests passed`
- `python -m pytest tests/unit/test_detour_local_move.py -q`
  - `14 passed, 3 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -k "lut_placement_target_legality or detour_move" -q`
  - `10 passed, 111 deselected, 13 subtests passed`
- `python -m pytest tests/unit/test_action_presets.py -q`
  - `3 passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -k "detour_move or lut_placement_target_legality" -q`
  - `10 passed, 111 deselected, 13 subtests passed`

Final broader verification after repo-memory edits:
- `python -m py_compile src/fpl26_agent/sessions/rw_worker_client.py src/fpl26_agent/recipes/detour_local_move.py tools/phase7/run_recipe_portfolio_benchmark.py`
  - passed
- `python -m pytest tests/unit/test_action_presets.py tests/unit/test_config.py tests/unit/test_policy_actions.py -q`
  - `34 passed, 37 subtests passed`
- `python -m pytest tests/unit/test_worker_feature_source.py -k "detour_move or lut_placement_target_legality" -q`
  - `10 passed, 111 deselected, 13 subtests passed`
- `python -m pytest tests/unit/test_detour_local_move.py tests/unit/test_rw_worker_client.py -k "detour_move or Detour" -q`
  - `26 passed, 30 deselected, 7 subtests passed`
- `python -m pytest tests/integration/test_rw_worker_lifecycle.py -q`
  - `5 passed, 4 subtests passed`
- `python -m pytest tests/integration/test_controller_phase7_detour_move.py -q`
  - `5 passed, 2 subtests passed`
- `python -m pytest tests/unit/test_history_artifacts.py -q`
  - `9 passed`

## Remaining Risks

- No P7 movement candidate promoted in this seam.
- No large-design benchmark was run in this pass; expansion stopped after small designs were stable and one medium design produced clean evidence-backed rejections.
- Occupied-site/free-BEL movement remains disabled. The current empty-site method can reject designs that might need an occupied-site-local move, but enabling that requires a later proof seam.
- Benchmark evidence is smoke-level and should not be treated as Phase 7 final signoff.
