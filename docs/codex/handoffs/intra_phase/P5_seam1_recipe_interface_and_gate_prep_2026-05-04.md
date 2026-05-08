# P5 seam 1 recipe interface and gate preparation

Postscript 2026-05-08: this seam predates P5 physical-only recipe certificates. The original `EXACT_LOGICAL_HASH` default was later superseded by `P5_PHYSICAL_ONLY_EQUIVALENCE = RECIPE_CERTIFICATE` for implemented P5 recipes.

## Scope completed
- Added `src/fpl26_agent/recipes/base.py` and package export wiring for internal P5 recipe request/result/provenance objects.
- Added physical-only default enforcement for P5 recipe provenance/results via `EXACT_LOGICAL_HASH`.
- Added stable recipe scope digest helper for later no-repeat guards and provenance joins.
- Added `ImplementationStatus.IMPLEMENTED` for real recipe seams.
- Updated admission so `P4_SCAFFOLD` is reserved for `scaffold_only=true` entries; real actions marked as scaffold are blocked with `p4_scaffold_status_reserved`.
- Kept the default catalog conservative: all real P5 actions remain `NOT_IMPLEMENTED` and non-executable at `current_phase=5`.

## Files changed
- `src/fpl26_agent/recipes/__init__.py`
- `src/fpl26_agent/recipes/base.py`
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `tests/unit/test_recipe_base.py`
- `tests/unit/test_policy_actions.py`
- `tests/integration/test_controller_baseline.py`
- `.gitignore`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P5_seam1_recipe_interface_and_gate_prep_2026-05-04.md`

## Tests run
- `python -m py_compile src\fpl26_agent\recipes\base.py src\fpl26_agent\recipes\__init__.py src\fpl26_agent\policy\action_catalog.py src\fpl26_agent\policy\rules.py`
- `python -m pytest tests/unit/test_recipe_base.py tests/unit/test_policy_actions.py tests/unit/test_action_presets.py`

The pytest run passed with a sandbox warning that `.pytest_cache` could not be written.

## Outcomes
- P4 placeholder behavior remains compatible.
- P5 has a non-scaffold implementation status ready for later recipe execution seams.
- No recipe execution, Tcl surface, controller dispatch, schema, Java edit, or provenance artifact writer was introduced.

## Open risks
- Later P5 seams still need a schema-backed provenance artifact writer before mutated scratch candidates enter promotion.
- `physopt.runtime`, `physopt.explore`, `reroute.hot_branch`, and `reroute.shared_subpath` must remain blocked until their wrapper/controller seams are complete.

## Next smallest task
- P5 seam 2: implement the physopt portfolio wrapper, bounded Tcl preset, provenance artifact writing, and controller execution path for physopt candidates.
