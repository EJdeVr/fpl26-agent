# P5.5 DCP load optimization documentation and verification

## Scope completed
- Audited P5.5 repo memory against the implemented lifecycle model and the phase brief's seam 3 acceptance checks.
- Updated durable `AGENTS.md` checkpoint ownership guidance so it no longer requires every tool to reload `official_output.dcp` after each rejection or promotion.
- Recorded seam 3 verification expectations in `test_inventory.md` and updated `repo_map.md` for the `AGENTS.md` durable-rule change.
- Confirmed the existing P5.5 seam 1/2 tests already cover lifecycle state transitions, loaded-candidate gate behavior, current-design EDIF export, fallback path-based promotion/equivalence, and open/reload minimization.

## Files changed
- `AGENTS.md`
- `docs/codex/repo_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P5_5_dcp_load_optimization_documentation_verification_2026-05-05.md`

## Lifecycle decisions made
- `official_output.dcp` remains the durable contest-facing best checkpoint, but durable guidance now permits lifecycle-proven working-best and saved-candidate resident tool states.
- Low-level `VivadoSession.open_checkpoint(...)` and `RWWorkerClient.reload_from(...)` remain literal explicit-load APIs; the optimization is documented as a lifecycle-level decision only.
- P4/P5 path-based historical notes remain valid for their original seams, while P5.5 and later checkpoint work should use the generation/engine-role model.

## Tests run
- `python -m pytest tests/unit/test_checkpoint_lifecycle.py tests/unit/test_vivado_session.py tests/unit/test_equivalence.py tests/unit/test_promotion_gate.py tests/unit/test_physopt_portfolio.py tests/integration/test_controller_phase5_physopt.py tests/integration/test_controller_baseline.py -q` (89 passed, 3 subtests passed; pytest emitted a local `.pytest_cache` permission warning only)
- `python -m pytest -p no:cacheprovider tests/integration/test_vivado_real_smoke.py -q` (3 skipped)
- `python -m pytest -p no:cacheprovider tests/unit -q` (229 passed, 60 subtests passed)
- `python -m pytest -p no:cacheprovider tests/integration -q` (26 passed, 8 skipped, 2 subtests passed)

## Open/reload count evidence
- Existing automated tests assert:
  - Initial optimized P5 load: one Vivado `open_checkpoint(working_best_0.dcp)` and one RW `reload_from(working_best_0.dcp)`.
  - No-gain Vivado-only rejection: no recipe scratch open, no promotion-gate scratch reopen, one Vivado restore open of `working_best_0.dcp`, and no additional RW reload.
  - Successful Vivado-only promotion: no Vivado reload after promotion, exactly one RW reload from `official_output.dcp`, and no immediate second full `reload_engines(...)` before feature extraction.
  - Pre-gate provenance failure after Vivado mutation: lifecycle cleanup reloads Vivado working best and does not reload RW when RW remained clean best.

## Real-tool facts
- `tests/integration/test_vivado_real_smoke.py` skipped cleanly because the required opt-in environment variables were not set.
- No live Vivado/RapidWright P5.5 lifecycle smoke was forced in this seam. The deterministic evidence for open/reload minimization is from fake integration tests.

## Accepted outcomes
- P5.5 seam 3 closes the main documentation compatibility gap: root durable guidance now matches the lifecycle model used by the code and focused repo-memory files.
- No selective reroute, Java edit-service, schema, DTO, LLM, or later-phase recipe behavior was introduced.

## Open risks
- Real Vivado/RW lifecycle smoke remains opt-in and environment-dependent; fake integration tests provide deterministic open/reload count evidence, not live tool runtime proof.
- Older P4/P5 handoffs and phase briefs still describe their historical path-based behavior. Future agents should prefer the newer P5.5 brief and this handoff for checkpoint lifecycle decisions.

## Next smallest task
- Resume original Phase 5 selective reroute work under the P5 brief. Keep the P5.5 lifecycle model as the checkpoint baseline for new controller/gate integration.
