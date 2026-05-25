# P5 seam 4/5 QA scope and provenance fixes

## Scope completed
- Fixed read-only QA finding that selective reroute Tcl scope resolution used Vivado pattern-style lookup as proof.
- Fixed read-only QA finding that failed selective-reroute planning fabricated source path evidence.
- Kept Phase 5 scope bounded to named selective-reroute presets, targeted route mode, `Default` directive, physical-only exact-hash recipes, and P5.5 lifecycle behavior.

## Files changed
- `tcl/route_presets.tcl`
- `src/fpl26_agent/recipes/selective_reroute.py`
- `schemas/recipe_provenance.schema.json`
- `tests/unit/test_tcl_contracts.py`
- `tests/unit/test_selective_reroute.py`
- `tests/golden/test_recipe_provenance_schema.py`
- `docs/api_refs/vivado/incremental_routing.md`
- `docs/api_refs/vivado/method_cards/selective_route_repair.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/repo_map.md`
- `docs/codex/handoffs/intra_phase/P5_seam4_5_QA_scope_provenance_fixes_2026-05-05.md`

## Tests run
- `python -m pytest -p no:cacheprovider tests/unit/test_tcl_contracts.py tests/unit/test_vivado_session.py`
  - Result: 38 passed.
- `python -m pytest -p no:cacheprovider tests/unit/test_selective_reroute.py tests/golden/test_recipe_provenance_schema.py`
  - Result: 24 passed.
- `python -m pytest -p no:cacheprovider tests/unit/test_tcl_contracts.py tests/unit/test_vivado_session.py tests/unit/test_selective_reroute.py tests/golden/test_recipe_provenance_schema.py tests/integration/test_controller_phase5_physopt.py`
  - Result: 74 passed.

## Accepted and rejected outcomes
- Route helper now treats `get_nets -quiet` and `get_pins -quiet` as candidate queries only, then requires exactly one candidate with `get_property NAME` exactly equal to the supplied persisted string.
- Exact-name failures now emit distinct unresolved or ambiguous reasons before any unroute/reroute mutation.
- Failed planning provenance from missing contest paths now records empty `net_names`, `pin_names`, `source_path_indexes`, and `branch_indexes`, plus a stable failure reason.
- Failed tool provenance with a valid plan still preserves the real planned scope evidence.
- Mutated reroute provenance remains strict: it still requires a concrete net or pin scope, targeted mode, `Default` directive, bounds, source path evidence, and reason tags.
- No global route fallback, `-preserve`, arbitrary directive, Java edit expansion, P6/P7/P10 behavior, benchmark policy, or `clockopt.once` admission was added.

## Real-tool observations
- No opt-in real Vivado reroute smoke was run in this QA fix.
- Remaining live-tool evidence still depends on `FPL26_REAL_DCP` plus `FPL26_REAL_P5_REROUTE_SMOKE=1`.

## Open risks
- Deterministic tests prove the Tcl contract text and Python/schema behavior, but they do not prove live Vivado selected-scope behavior on a real DCP.
- Exact filtering prevents accepting pattern-expanded wrong objects. If Vivado candidate lookup fails to return a legitimate object whose literal name contains pattern metacharacters, the helper fails closed before mutation.

## Next smallest task
- Commit the coherent checkpoint, then run the opt-in real Vivado reroute smoke when a configured real-tool environment is available.
