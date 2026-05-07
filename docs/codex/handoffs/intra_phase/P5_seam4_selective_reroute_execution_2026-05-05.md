# P5 seam 4 selective reroute execution and controller integration

Historical note: the boundary decision that selective reroute remained Vivado-only is superseded by `P5_selective_reroute_hybrid_reimplementation_QA_fixes_2026-05-05.md`. Current P5 selective reroute is hybrid: Vivado extracts timing evidence, RapidWright validates and performs local route damage, and Vivado repairs/signs off.

## Scope completed
- Added `SelectiveRerouteRecipe.execute(...)` for `reroute.hot_branch` and `reroute.shared_subpath`.
- Marked both selective-reroute actions `IMPLEMENTED` in the P5 catalog while keeping later action families blocked.
- Integrated selective reroute into `run_phase5_control_loop(...)` through the P5.5 lifecycle path: current-best fingerprint, Vivado dirty/saved candidate state, recipe provenance writing, promotion-gate validation, promotion, and rejection cleanup.
- Added scoped same-run no-repeat suppression for reroute using `(action_id, normalized_params, scope_digest)`.
- Added an opt-in real Vivado reroute smoke behind `FPL26_REAL_DCP` and `FPL26_REAL_P5_REROUTE_SMOKE=1`.

## Files changed
- `src/fpl26_agent/recipes/selective_reroute.py`
- `src/fpl26_agent/recipes/__init__.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `schemas/recipe_provenance.schema.json`
- `tests/unit/test_selective_reroute.py`
- `tests/unit/test_policy_actions.py`
- `tests/integration/test_controller_phase5_physopt.py`
- `tests/integration/test_vivado_real_smoke.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/module_ownership.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/intra_phase/P5_seam4_selective_reroute_execution_2026-05-05.md`

## Boundary decisions
- Historical for this handoff: selective reroute was still Vivado-only. Current P5 selective reroute uses the Java edit service for bounded local route damage, while remaining physical-only with exact logical-hash equivalence. No topology-changing certificate, P8 history/bandit logic, or future recipe family was introduced.
- Mutated reroute provenance still requires concrete net or pin scope. Failed planning/tool provenance may carry empty scope arrays with a stable failure reason so fail-closed attempts can be recorded before cleanup.
- The controller queries fresh structured contest critical paths for reroute attempt-key planning and passes the same evidence into the recipe execution request.

## Tests run
- `python -m py_compile src\fpl26_agent\recipes\selective_reroute.py src\fpl26_agent\controller.py`
- `python -m pytest -p no:cacheprovider tests/unit/test_selective_reroute.py tests/golden/test_recipe_provenance_schema.py tests/unit/test_policy_actions.py tests/integration/test_controller_phase5_physopt.py`
- `python -m py_compile src\fpl26_agent\recipes\selective_reroute.py src\fpl26_agent\controller.py src\fpl26_agent\policy\action_catalog.py`
- `python -m pytest -p no:cacheprovider tests/unit tests/golden`
- `python -m pytest -p no:cacheprovider tests/integration`

## Outcomes
- Focused seam tests passed: 44 passed.
- Full unit plus golden passed: 312 passed.
- Full integration passed: 32 passed, 9 skipped.
- Opt-in real Vivado reroute smoke skipped cleanly because the required environment variables were not set.

## Open risks
- Live Vivado evidence for selective reroute remains opt-in; deterministic evidence is from unit and fake integration tests unless `FPL26_REAL_P5_REROUTE_SMOKE=1` is configured.
- P5 seam 5 still needs phase-level verification/handoff across physopt and reroute together, including real-tool candidate observations or explicit blockers.

## Next smallest task
- P5 seam 5: final Phase 5 verification and signoff memory cleanup, with targeted reruns and any available real-tool smoke for both recipe families.
