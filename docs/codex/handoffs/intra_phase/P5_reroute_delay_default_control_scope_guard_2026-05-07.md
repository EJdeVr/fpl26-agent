# P5 reroute delay default and control-scope guard

Date: 2026-05-07

Postscript 2026-05-08: this handoff predates P5 physical-only recipe-certificate equivalence and RW-side final candidate-pool validation. The route repair default and control-scope guard remain current; mentions of later exact logical-hash rejection are historical because current P5 reroute promotion uses validated `RECIPE_CERTIFICATE`.

## Scope
- Changed selective reroute `repair_mode:auto` back to one-net-at-a-time `targeted_nets_delay`.
- Kept `targeted_nets_auto_delay` as an explicit action parameter only; Python maps that request to RW net damage and then asks Vivado for the opt-in auto-delay repair.
- Added a Python selection penalty for control-like nets and a RapidWright-side pre-unroute rejection for control-like branches that resolve to broad physical sink bundles.
- Preserved immediate route-clean validation in `tcl/route_repair.tcl`.

## Files
- `src/fpl26_agent/recipes/selective_reroute.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `schemas/recipe_provenance.schema.json`
- `tests/unit/test_selective_reroute.py`
- `tests/integration/test_controller_phase5_physopt.py`
- `docs/api_refs/vivado/incremental_routing.md`
- `docs/api_refs/vivado/method_cards/selective_route_repair.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/open_issues_ledger.md`

## Verification
- `python -m py_compile src\fpl26_agent\recipes\selective_reroute.py tests\unit\test_selective_reroute.py tests\integration\test_controller_phase5_physopt.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_selective_reroute tests.integration.test_controller_phase5_physopt tests.unit.test_tcl_contracts tests.unit.test_vivado_session tests.golden.test_recipe_provenance_schema` -> 77 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_rw_worker_lifecycle` -> 4 tests passed, including Java worker compile/startup.
- Real benchmark, amd_mini only:
  - `reroute.hot_branch` and `reroute.shared_subpath` both failed cleanly before mutation with `control_fanout_reroute_scope`.
  - No Vivado repair calls were made for that known broad `skid_tvalid`-style control scope.
- Real benchmark, logicnets_jscl only:
  - Both reroute actions reached Vivado repair with `targeted_nets_delay`.
  - Both route-repair calls reported `status=succeeded`.
  - Both candidates had `fast_gate.route_ok=true`, `hold_ok=true`, and `pulse_width_ok=true`.
  - At the time of this handoff, both candidates were later rejected by exact logical hash equivalence, not by route cleanliness. Current P5 reroute uses validated physical-only recipe certificates on the promotion hot path.

## Notes
- This does not add retry loops or additional candidate variants.
- The control-scope guard lives in RW before unroute because RW can see the real physical site-pin expansion; Python timing evidence alone cannot prove that scope safely.
- `targeted_nets_auto_delay` remains available for deliberate experiments, but it is no longer the default for `auto`.
