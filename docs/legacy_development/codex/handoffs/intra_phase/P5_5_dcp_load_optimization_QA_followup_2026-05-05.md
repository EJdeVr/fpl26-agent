# P5.5 DCP load optimization QA follow-up

## Scope completed
- Fixed lifecycle-present path fallback so successful path-based rollback or promotion reconciles the supplied `CheckpointLifecycle` to the explicit official reload/promotion state.
- Kept fallback fail-closed: if path-based rollback/reload identity proof fails, lifecycle is marked unknown and `run_promotion_gate(...)` raises instead of returning a normal rejected result.
- Hardened `VivadoSession.tcl_word(...)` to reject both `{` and `}` plus LF/CR, while preserving safe braced words for normal paths with spaces.
- Quarantined future-facing lifecycle contract surface: RW-current candidates, RW dirty helpers, clean-reload-before-execution policy, and contracts that skip Vivado current-candidate signoff now fail closed in P5.5.

## Files changed
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `tests/unit/test_checkpoint_lifecycle.py`
- `tests/unit/test_promotion_gate.py`
- `tests/unit/test_vivado_session.py`
- `docs/codex/invariants_checklist.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/repo_map.md`
- `docs/api_refs/vivado/method_cards/checkpoint_loop.md`
- `docs/api_refs/vivado/session_and_checkpointing.md`
- `docs/codex/handoffs/intra_phase/P5_5_dcp_load_optimization_QA_followup_2026-05-05.md`

## Tests added or updated
- Promotion-gate tests cover lifecycle-present path fallback no-gain rejection, path-based promotion, and rollback identity mismatch.
- Checkpoint-lifecycle tests cover direct path-based official reload reconciliation, no-RW fallback leaving RW unknown, reserved reload policy failure, unsupported RW-current helper, unsupported RW dirty marking, and unsupported RW-current saved candidates.
- Vivado-session tests cover `tcl_word("bad{path")`, existing `}` rejection, and safe spaced-path quoting.

## Focused tests run while fixing
- `python -m pytest -p no:cacheprovider tests/unit/test_checkpoint_lifecycle.py tests/unit/test_promotion_gate.py -q` (35 passed, 3 subtests passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_vivado_session.py -q` (28 passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_checkpoint_lifecycle.py tests/integration/test_controller_phase5_physopt.py -q` (20 passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_promotion_gate.py tests/unit/test_checkpoint_lifecycle.py -q` (39 passed, 3 subtests passed)

## Final tests run
- `python -m pytest tests/unit/test_promotion_gate.py tests/unit/test_checkpoint_lifecycle.py tests/unit/test_vivado_session.py -q` (67 passed, 3 subtests passed; local pytest cache permission warning only)
- `python -m pytest tests/integration/test_controller_phase5_physopt.py tests/integration/test_controller_baseline.py -q` (14 passed; local pytest cache permission warning only)
- `python -m pytest tests/unit -q` (253 passed, 60 subtests passed; local pytest cache permission warning only)
- `python -m pytest tests/integration -q` (26 passed, 8 skipped, 2 subtests passed; local pytest cache permission warning only)
- `python -m pytest -p no:cacheprovider tests/integration/test_vivado_real_smoke.py -q` (3 skipped)

## Real-tool facts
- The opt-in real Vivado smoke skipped cleanly because the required real-tool environment variables were not set.
- No live Vivado/RapidWright proof has been claimed in this follow-up; deterministic proof is from unit tests and fake integration tests.

## Residual risk
- RW-current and hybrid lifecycle recipes remain intentionally unsupported in P5.5. Later P6/P7 work must implement their real reload/signoff semantics before relying on the reserved contract fields.
- Real Vivado behavior for the Tcl word rejection is not smoke-tested here; the unit contract prevents malformed scripts before Vivado receives them.
