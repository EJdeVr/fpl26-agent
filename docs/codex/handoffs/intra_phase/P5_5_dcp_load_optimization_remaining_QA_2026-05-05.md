# P5.5 DCP load optimization remaining QA

## Scope completed
- Tightened `CheckpointLifecycle.record_saved_candidate(...)` so P5.5 accepts only `source_engine=VIVADO` with `output_source=VIVADO_CURRENT`.
- Added defense-in-depth to loaded-candidate proof so current Vivado proof also requires `CandidateOutputSource.VIVADO_CURRENT`.
- Added `PromotionPersistenceError` for artifact persistence failures after successful promotion. The policy is explicit: official output and lifecycle/tool state remain promoted, the gate raises, and no normal candidate result is returned.
- Updated repo memory so physopt no longer reads as if the promotion gate always reopens the candidate scratch.

## Why it changed
- A Vivado source plus `EXTERNAL_DCP` contradicted the loaded-current proof model and could let the gate sign off current Vivado state while promoting a different scratch file.
- A post-promotion persistence failure must not be mistaken for a normal rejected candidate or silently allow the controller to continue without an auditable promoted record.
- P5.5 exists to avoid unnecessary DCP opens; stale docs saying physopt always reaches a gate reopen were misleading.

## Files changed
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `tests/unit/test_checkpoint_lifecycle.py`
- `tests/unit/test_promotion_gate.py`
- `tests/integration/test_controller_phase5_physopt.py`
- `tests/unit/test_docs_p55_api_refs.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P5_5_dcp_load_optimization_remaining_QA_2026-05-05.md`

## Tests added or updated
- Lifecycle test for rejecting `source_engine=VIVADO` plus `output_source=EXTERNAL_DCP` without recording a gate-loadable candidate.
- Promotion-gate test proving invalid lifecycle proof falls back to path-based `open_checkpoint(scratch)`.
- Promotion-gate tests for path-based and loaded-candidate promoted persistence failures raising `PromotionPersistenceError` while official output remains promoted.
- P5 controller integration test proving promoted persistence failure stops the loop after promotion rather than continuing.
- Docs test proving `interface_inventory.md` no longer says physopt always reaches a gate candidate reopen.

## Tests run
- `python -m pytest -p no:cacheprovider tests/unit/test_checkpoint_lifecycle.py tests/unit/test_promotion_gate.py -q` (41 passed, 3 subtests passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_promotion_gate.py tests/integration/test_controller_phase5_physopt.py -q` (35 passed, 3 subtests passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_docs_p55_api_refs.py -q` (3 passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_checkpoint_lifecycle.py tests/unit/test_promotion_gate.py tests/unit/test_vivado_session.py tests/unit/test_equivalence.py tests/unit/test_physopt_portfolio.py -q` (100 passed, 3 subtests passed)
- `python -m pytest -p no:cacheprovider tests/integration/test_controller_phase5_physopt.py tests/integration/test_controller_baseline.py -q` (15 passed)
- `python -m pytest -p no:cacheprovider tests/unit -q` (258 passed, 60 subtests passed)
- `python -m pytest -p no:cacheprovider tests/integration -q` (27 passed, 8 skipped, 2 subtests passed)
- `python -m pytest -p no:cacheprovider tests/integration/test_vivado_real_smoke.py -q` (3 skipped)

## Real-tool facts
- The opt-in real Vivado smoke skipped cleanly because the required real-tool environment variables were not set.
- No live Vivado/RapidWright proof is claimed by this handoff.

## Remaining risks
- `PromotionPersistenceError` intentionally leaves the official output promoted and stops the controller. A future recovery policy could persist a minimal emergency record, but this repair does not add new artifact channels.
- Real Vivado/RapidWright lifecycle proof remains opt-in smoke territory; these fixes are covered by unit and fake integration tests.
