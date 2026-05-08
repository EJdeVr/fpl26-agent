# P5 seam 3 selective reroute scope planning and route Tcl contract

Historical note: this handoff predates the hybrid RW-local-damage implementation, P5 physical-only recipe certificates, RW-side candidate-pool validation, and the removal of `run_route_preset(...)`/`max_nets`/Vivado unroute surfaces. Use `P5_selective_reroute_hybrid_reimplementation_QA_fixes_2026-05-05.md`, `P5_post_signoff_equivalence_reroute_scope_docs_2026-05-08.md`, and `interface_inventory.md` for the current reroute contract.

## Scope completed
- Added `src/fpl26_agent/recipes/selective_reroute.py` with bounded planning for `reroute.hot_branch` and `reroute.shared_subpath`.
- Added provenance-ready `SelectiveReroutePlan.scope_data()` and stable scope digests for same-run no-repeat keys in seam 4.
- Added `tcl/route_presets.tcl` with named route presets only; it resolves supplied nets/pins, fails closed on invalid or unresolved scope, and runs selected-scope unroute/reroute commands only.
- Historical at this seam: added `VivadoSession.run_route_preset(...)` and `max_nets` to the `reroute.shared_subpath` action preset. These surfaces were later superseded by hybrid RW damage plus `VivadoSession.run_route_repair(...)`.
- Updated repo memory and Vivado API refs for selective route repair and `route_design -unroute` scope semantics.

## Files changed
- `configs/action_presets.yaml`
- `src/fpl26_agent/recipes/selective_reroute.py`
- `src/fpl26_agent/recipes/__init__.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `tcl/route_presets.tcl`
- `tests/unit/test_selective_reroute.py`
- `tests/unit/test_vivado_session.py`
- `tests/unit/test_tcl_contracts.py`
- `docs/api_refs/API_INDEX.md`
- `docs/api_refs/vivado/incremental_routing.md`
- `docs/api_refs/vivado/method_cards/selective_route_repair.md`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/intra_phase/P5_seam3_selective_reroute_scope_planning_2026-05-05.md`

## Boundary decisions
- `reroute.hot_branch` and `reroute.shared_subpath` remain `NOT_IMPLEMENTED` in the action catalog. Seam 3 added planning and route Tcl contracts only; seam 4 owns controller execution and promotion-gate integration.
- Selective reroute scope comes from structured Vivado `ContestCriticalPath` evidence. No raw timing-report parser, Java edit service, or RapidWright timing dependency was introduced.
- `route_mode` is `targeted`; `route_directive` normalizes to `Default` and non-default directives fail closed until a later reviewed seam adds explicit directive support.
- Tcl route repair has no global route fallback, no `-preserve`, and no arbitrary route directive.

## Tests run
- `python -m py_compile src\fpl26_agent\recipes\selective_reroute.py src\fpl26_agent\sessions\vivado_session.py`
- `python -m pytest -p no:cacheprovider tests/unit/test_selective_reroute.py tests/unit/test_vivado_session.py tests/unit/test_tcl_contracts.py tests/unit/test_action_presets.py`
- `python -m pytest -p no:cacheprovider tests/unit/test_selective_reroute.py tests/unit/test_vivado_session.py tests/unit/test_tcl_contracts.py tests/unit/test_action_presets.py tests/unit/test_policy_actions.py tests/unit/test_recipe_base.py tests/golden/test_recipe_provenance_schema.py`
- `python -m pytest -p no:cacheprovider tests/unit tests/golden`
- `python -m pytest -p no:cacheprovider tests/integration`

## Outcomes
- Focused seam tests passed: 46 passed.
- Focused policy/schema regression passed: 64 passed.
- Full unit plus golden passed: 301 passed.
- Integration passed: 27 passed, 8 skipped.
- Opt-in real Vivado route execution was not added in seam 3 because controller execution is seam 4; existing real-tool smoke remains skipped unless its environment variables are set.

## Open risks
- Historical at this seam: Vivado `route_design -unroute -pins` was documented as partial API-ref surface. Current P5 reroute does not use Vivado unroute as the mutation primitive.
- Planning currently emits net scopes from contest paths; pin scope is supported by the Tcl/session contract for later bounded use, but no planner selects pins yet.
- Reroute actions must remain non-executable until seam 4 adds lifecycle-aware mutation, saved-candidate evidence, promotion-gate validation, rollback cleanup, exact logical hash, and no-repeat suppression.

## Next smallest task
- Historical next step at this seam: integrate `SelectiveReroutePlan` into the P5 lifecycle/controller path, execute selected-scope route repair, persist recipe provenance, and route candidates through the promotion gate. Current P5 uses hybrid RW damage, Vivado repair, recipe-certificate equivalence, and lifecycle cleanup.
