# P5 seam 1/2 review fixes

## Scope completed
- Tightened P5 selection so seam 2 normally executes only implemented physopt actions; non-physopt executable entries are skipped and exhaustion stops with `no_executable_action`.
- Aligned Vivado checkpoint persistence with the verified API refs by using `write_checkpoint -force <path>` through `VivadoSession.save_checkpoint(...)`.
- Added rollback/reload cleanup around recipe provenance writing and pre-gate request setup so failures after scratch mutation leave both engines on `official_output.dcp` and discard scratch before re-raising.
- Retained the exact append-only recipe provenance artifact path returned by `CandidateStore.write_recipe_provenance(...)` on the P5 loop result.
- Refreshed repo-memory rows/sections for P5 handoffs, candidate-store provenance artifacts, controller cleanup/selection, and checkpoint command wording.

## Files changed
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/history/candidate_store.py`
- `tests/integration/test_controller_phase5_physopt.py`
- `tests/integration/fixtures/fake_vivado.py`
- `tests/unit/test_vivado_session.py`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P5_seam1_2_review_fixes_2026-05-04.md`

## Tests run
- `python -m py_compile src\fpl26_agent\controller.py src\fpl26_agent\sessions\vivado_session.py src\fpl26_agent\recipes\physopt_portfolio.py src\fpl26_agent\history\candidate_store.py`
- `python -m pytest -p no:cacheprovider tests\integration\test_controller_phase5_physopt.py tests\unit\test_vivado_session.py tests\unit\test_physopt_portfolio.py tests\unit\test_history_artifacts.py tests\unit\test_tcl_contracts.py tests\unit\test_policy_actions.py tests\golden\test_recipe_provenance_schema.py tests\integration\test_controller_baseline.py`
- `python -m pytest -p no:cacheprovider tests\integration\test_vivado_real_smoke.py`

## Outcomes
- Fake integration now covers two failed/suppressed physopt presets followed by clean termination without selecting `p4.validation_noop`.
- Unit coverage verifies the Vivado save wrapper emits `write_checkpoint -force`.
- Fake integration covers provenance-store failure rollback/reload of both engines and scratch discard.
- Integration coverage verifies returned recipe provenance artifact paths, including append-only suffix allocation.
- Targeted Python/unit/integration/golden coverage passed: 56 passed. Real Vivado smoke was collected but skipped: 3 skipped because opt-in real-tool environment variables were not set.

## Open risks
- Real Vivado physopt behavior on representative DCPs remains opt-in/live-tool evidence only; skipped tests are availability skips, not proof of physopt improvement or exact-logical preservation on real designs.
- Selective reroute remains unimplemented and blocked for later P5 seams.

## Next smallest task
- P5 seam 3: implement selective reroute scope planning and route Tcl contract without controller execution.
