# P5 legacy optimizer cleanup

Date: 2026-05-05

## Summary
- First preserved the large P5 hardening patch as commit `f3e555a` (`Harden P5 optimization recipes`).
- Removed optimizer code paths that were left only for tests or compatibility after P5 hardening:
  - Physopt `legacy_directive` support.
  - Directive-only physopt action params for `RuntimeOptimized` and `Explore`.
  - `VivadoSession.run_physopt_preset(...)` fallback from missing `physopt_mode` to legacy directives.
  - Tcl `phys_opt_design -directive ...` branches in `tcl/physopt_presets.tcl`.
  - Selective-reroute `preserve_runtime_repair` route mode and Tcl `route_design -preserve -directive RuntimeOptimized` branch.
  - Physopt `directive` fields from active recipe provenance schema and fixtures.

## Why These Paths Were Removed
- The active P5 action catalog now uses scoped physopt params:
  - `physopt.runtime`: `physopt_mode: scoped_routing_opt`
  - `physopt.explore`: `physopt_mode: scoped_placement_routing_opt`
- The controller passes normalized scoped params with the contest path group, so the legacy directive branches were not selected by the real optimizer.
- Broad Vivado physopt directives are less aligned with the P5 physical-only philosophy than explicit scoped `-path_groups` options, and keeping them as a silent fallback made accidental broad mutation easier.
- `preserve_runtime_repair` was not wired into a controller-owned partial-route recovery path. Normal P5 reroute fails closed and lifecycle cleanup restores dirty/stale engines, so the mode was an unused manually selectable escape hatch.

## Runtime Dependency Check
- Searched `src`, `tcl`, `schemas`, `tests`, and `configs` for removed symbols and modes.
- Remaining matches for `legacy_directive` and `preserve_runtime_repair` are negative assertions in `tests/unit/test_tcl_contracts.py`.
- `net_delay_individual` remains because it was explicitly requested for single-sink or very-low-fanout whole-net reroute and is still bounded by Vivado sink-count recheck.

## Updated Tests
- Physopt tests now exercise missing/wrong `physopt_mode`, scoped action params, scoped path-group provenance, and Tcl invalid-mode records.
- Controller integration custom physopt catalog fixtures now use scoped modes instead of legacy directives.
- Tcl contract tests assert the physopt helper has no legacy directive branch and the route helper has no preserve repair fallback.
- Provenance schema/golden/history fixtures no longer require physopt `directive`.
- Generic policy and recipe-base fixtures now use scoped physopt params rather than old directive params.

## Verification
- `python -m py_compile src\fpl26_agent\recipes\physopt_portfolio.py src\fpl26_agent\recipes\selective_reroute.py src\fpl26_agent\sessions\vivado_session.py` -> passed.
- `python -m pytest -p no:cacheprovider tests\unit\test_physopt_portfolio.py tests\unit\test_selective_reroute.py tests\unit\test_vivado_session.py tests\unit\test_tcl_contracts.py tests\golden\test_recipe_provenance_schema.py tests\integration\test_controller_phase5_physopt.py -q` -> `90 passed`.
- `python -m pytest -p no:cacheprovider tests\unit -q` -> first run found one stale `test_recipe_base.py` assertion; after updating the fixture assertion, rerun passed with `288 passed, 66 subtests passed`.
- `python -m pytest -p no:cacheprovider tests\golden -q` -> `38 passed, 12 subtests passed`.
- `python -m pytest -p no:cacheprovider tests\integration -q` -> `32 passed, 9 skipped, 2 subtests passed`.

## Real-Tool Smoke Status
- Real Vivado/RapidWright smoke tests were not run in this cleanup.
- The existing opt-in hooks still require `FPL26_REAL_DCP` plus `FPL26_REAL_P5_PHYSOPT_SMOKE=1` or `FPL26_REAL_P5_REROUTE_SMOKE=1`.

## Remaining Risks
- Live Vivado behavior for scoped physopt and selected-scope reroute still needs opt-in smoke evidence on representative DCPs.
- If partial-route preserve repair becomes useful later, it should be reintroduced only as a controller-owned recovery path after `report_route_status` proves partial routing remains, with lifecycle cleanup tests and real-tool evidence.
- If broad physopt directives are reconsidered later, they should enter as a new reviewed phase-owned preset, not as a compatibility fallback.
