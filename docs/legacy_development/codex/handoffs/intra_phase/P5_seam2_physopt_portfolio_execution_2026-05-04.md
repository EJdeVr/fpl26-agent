# P5 seam 2 physopt portfolio execution

## Scope completed
- Added schema-backed P5 recipe provenance artifacts.
- Implemented `physopt.runtime` and `physopt.explore` as bounded physical-only recipes.
- Added `tcl/physopt_presets.tcl` with named `physopt.runtime RuntimeOptimized` and `physopt.explore Explore` wrappers only.
- Added `VivadoSession.run_physopt_preset(...)` with checked success/error records and explicit timeouts.
- Marked only the two physopt actions as `IMPLEMENTED` in the default catalog; reroute and future actions remain blocked.
- Added `controller.run_phase5_control_loop(...)` for physopt scratch mutation followed by existing promotion-gate validation.
- Added same-run no-repeat suppression keyed by action ID, normalized params, and physopt scope digest.
- Added pytest `norecursedirs` for generated test work roots so full integration collection ignores inaccessible generated directories.

## Files changed
- `schemas/recipe_provenance.schema.json`
- `src/fpl26_agent/recipes/physopt_portfolio.py`
- `tcl/physopt_presets.tcl`
- `src/fpl26_agent/recipes/base.py`
- `src/fpl26_agent/recipes/__init__.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/history/candidate_store.py`
- `tests/unit/test_physopt_portfolio.py`
- `tests/unit/test_policy_actions.py`
- `tests/unit/test_history_artifacts.py`
- `tests/unit/test_vivado_session.py`
- `tests/unit/test_tcl_contracts.py`
- `tests/golden/test_recipe_provenance_schema.py`
- `tests/integration/test_controller_phase5_physopt.py`
- `tests/integration/test_vivado_real_smoke.py`
- `pyproject.toml`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/intra_phase/P5_seam2_physopt_portfolio_execution_2026-05-04.md`

## Tests run
- `python -m py_compile src\fpl26_agent\recipes\base.py src\fpl26_agent\recipes\physopt_portfolio.py src\fpl26_agent\history\candidate_store.py src\fpl26_agent\sessions\vivado_session.py src\fpl26_agent\policy\action_catalog.py src\fpl26_agent\controller.py`
- `python -m pytest -p no:cacheprovider tests/unit/test_physopt_portfolio.py tests/unit/test_policy_actions.py tests/unit/test_history_artifacts.py tests/unit/test_vivado_session.py tests/unit/test_tcl_contracts.py tests/golden/test_recipe_provenance_schema.py tests/integration/test_controller_phase5_physopt.py tests/integration/test_controller_baseline.py`
- `python -m pytest -p no:cacheprovider tests/integration/test_vivado_real_smoke.py`
- `python -m pytest -p no:cacheprovider tests/unit tests/golden`
- `python -m pytest -p no:cacheprovider tests/integration`

## Outcomes
- Targeted seam tests passed.
- Unit plus golden suite passed: 240 passed.
- Integration suite passed: 23 passed, 8 skipped.
- Real Vivado physopt smoke was added but skipped in this environment because the opt-in environment variables were not set.

## Open risks
- Selective reroute is still not implemented; `reroute.hot_branch` and `reroute.shared_subpath` remain blocked.
- Physopt exact logical hash behavior on representative real DCPs still needs an opt-in/live run. If a physopt preset changes logical EDIF on a real design, block or narrow that preset instead of weakening equivalence.
- P5 still needs route provenance and controller integration for selective reroute in later seams.

## Next smallest task
- P5 seam 3: implement selective reroute scope planning plus route Tcl contract without controller execution.
