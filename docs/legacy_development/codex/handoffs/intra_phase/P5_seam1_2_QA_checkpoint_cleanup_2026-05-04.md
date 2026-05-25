# P5 seam 1/2 QA checkpoint cleanup

## Scope completed
- Made `VivadoSession.open_checkpoint(...)` fail closed with a bounded Tcl `catch` wrapper and required `FPL26_CHECKPOINT` success/error records.
- Made `VivadoSession.save_checkpoint(...)` fail closed with the same checked record contract while preserving `write_checkpoint -force`.
- Updated P5 pre-gate cleanup so scratch discard is attempted even when rollback/reload raises; rollback remains the primary surfaced failure.
- Kept the scope limited to existing P5 physopt seam behavior. No selective reroute, LLM, P6/P7/P10, or clockopt behavior was added.

## Files changed
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/controller.py`
- `tests/unit/test_vivado_session.py`
- `tests/integration/test_controller_phase5_physopt.py`
- `tests/integration/fixtures/fake_vivado.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P5_seam1_2_QA_checkpoint_cleanup_2026-05-04.md`

## Tests run
- `python -m py_compile src\fpl26_agent\sessions\vivado_session.py src\fpl26_agent\controller.py src\fpl26_agent\recipes\physopt_portfolio.py`
- `python -m pytest -p no:cacheprovider tests\unit\test_vivado_session.py tests\integration\test_vivado_session_fake.py tests\integration\test_controller_phase5_physopt.py tests\unit\test_physopt_portfolio.py tests\golden\test_recipe_provenance_schema.py`
- `python -m pytest -p no:cacheprovider tests\integration\test_vivado_real_smoke.py`

## Outcomes
- Unit coverage now proves checkpoint open/save wrappers raise on explicit Tcl error records and on missing success records.
- Unit coverage still proves save persistence uses `write_checkpoint -force`, not legacy `save_checkpoint`.
- Fake P5 integration coverage now proves provenance failure plus rollback failure still deletes scratch before re-raising.
- Targeted Python/unit/integration/golden coverage passed: 33 passed. Real Vivado smoke was collected but skipped: 3 skipped because opt-in real-tool environment variables were not set.

## Open risks
- Real Vivado smoke remains opt-in. If skipped, that is environment availability, not proof of real-tool physopt correctness.
- Selective reroute remains unimplemented and blocked for later P5 seams.

## Next smallest task
- P5 seam 3: selective reroute scope planning and route Tcl contract without controller execution.
