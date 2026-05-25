# P5.5 DCP load optimization lifecycle primitives

## Scope completed
- Added `CheckpointLifecycle` as the P5.5 generation/engine-state coordinator above `CheckpointManager`, Vivado, and RapidWright.
- Added engine roles for `clean_best`, `dirty_candidate`, `saved_candidate`, `stale`, and `unknown`, plus recipe engine contracts for future Vivado/RW/hybrid integration.
- Added initial working-best load support: copy `official_output.dcp` to `working_best_0.dcp`, verify byte identity, open Vivado from the working path, and reload RapidWright from that same working path.
- Added primitive Vivado-only candidate transitions: mark dirty, record saved candidate, mark rejected, restore only dirty/stale engines, and promote a loaded Vivado candidate without reopening Vivado while reloading RW once.
- Added `VivadoSession.write_logical_edif_current(...)` as a bounded current-design EDIF export wrapper. Existing `open_checkpoint(...)`, `save_checkpoint(...)`, and path-based `write_logical_edif(...)` remain literal.
- No controller, promotion-gate, equivalence-engine, recipe-execution, Java, or selective-reroute integration was changed in this seam.

## Files changed
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `tests/unit/test_checkpoint_lifecycle.py`
- `tests/unit/test_vivado_session.py`
- `docs/api_refs/API_INDEX.md`
- `docs/api_refs/vivado/session_and_checkpointing.md`
- `docs/api_refs/vivado/method_cards/checkpoint_loop.md`
- `docs/codex/invariants_checklist.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/repo_map.md`
- `docs/codex/handoffs/intra_phase/P5_5_dcp_load_optimization_lifecycle_primitives_2026-05-05.md`

## Lifecycle decisions made
- `official_output.dcp` is durable best, while per-engine clean-best state may point at a working-best or promoted-candidate path with matching bytes.
- Same checkpoint bytes at a different path are not enough to skip a requested low-level open/reload; lifecycle state must provide provenance.
- A saved Vivado candidate remembers the previous clean-best checkpoint for rejection restore, so a Vivado-only rejection reloads Vivado from `working_best_0.dcp` and leaves RW untouched.
- A Vivado-only promotion copies the saved candidate to official, verifies byte identity, marks Vivado clean best for the new generation without reload, and reloads RW from official when a worker is supplied.

## Tests run
- `python -m py_compile src\fpl26_agent\validation\checkpoint_lifecycle.py src\fpl26_agent\sessions\vivado_session.py`
- `python -m pytest -p no:cacheprovider tests\unit\test_checkpoint_lifecycle.py tests\unit\test_vivado_session.py`
- `python -m pytest -p no:cacheprovider tests\unit\test_checkpoint_lifecycle.py tests\unit\test_vivado_session.py tests\unit\test_checkpoint_manager.py`
- `python -m pytest -p no:cacheprovider tests\unit\test_checkpoint_lifecycle.py tests\unit\test_vivado_session.py tests\unit\test_checkpoint_manager.py tests\unit\test_equivalence.py tests\unit\test_promotion_gate.py tests\unit\test_physopt_portfolio.py tests\integration\test_controller_phase5_physopt.py tests\integration\test_controller_baseline.py` (99 passed)
- `python -m pytest -p no:cacheprovider tests\unit` (225 passed)

## Open/reload count evidence
- Initial working-best load: one Vivado `open_checkpoint(working_best_0.dcp)` and one RW `reload_from(working_best_0.dcp)`.
- Vivado-only rejection: one additional Vivado open of `working_best_0.dcp`; no additional RW reload.
- Vivado-only promotion: no additional Vivado open; exactly one RW reload from `official_output.dcp`.

## Real-tool facts
- No opt-in real Vivado/RW smoke was run for seam 1 because controller/gate integration is intentionally deferred. The current-design EDIF wrapper is unit-tested for bounded Tcl shape and parse behavior only.

## Accepted outcomes
- Lifecycle primitives can express P5 physopt and later RW/hybrid recipe dirty/stale state without making low-level sessions smart.
- Current-design EDIF export is available for lifecycle-proven candidates in seam 2 while path-based fallback remains unchanged.

## Open risks
- P5.5 seam 2 still must wire lifecycle proof through physopt execution, promotion gate, current-design equivalence export, and minimal cleanup.
- Real Vivado behavior for current-design EDIF export and loaded-candidate promotion still needs opt-in smoke once seam 2 provides an executable path.
- Existing P4/P5 controller paths still use unconditional reload behavior until the integration seam lands.

## Next smallest task
- P5.5 seam 2: migrate P5 physopt to run on the current loaded best, validate lifecycle-proven saved candidates without reopening scratch, use current-design after EDIF export when safe, and reload only dirty/stale engines on reject/promote.
