# P5.5 DCP load optimization QA fixes

## Scope completed
- Fixed the loaded-current exact-hash bug where a cache-miss before export could reopen official output and make the current-design after export compare official against itself.
- Hardened failed loaded-candidate promotion cleanup so attempted RW reload exceptions or identity mismatches leave RW stale for required restore instead of falsely clean.
- Hardened VivadoSession checkpoint/logical-EDIF Tcl wrappers so status records do not interpolate untrusted path/message text inside double-quoted `puts` strings.
- Updated `VivadoSession.open_checkpoint(...)` to close an existing current design through a checked `close_design` step before the literal requested open.
- Updated stale Vivado signoff API notes to document the P5.5 lifecycle-proven loaded-current exception while keeping path-based reopen as the default fallback.
- Removed the unused controller `_measure_current_snapshot()` helper that called the old unconditional baseline reload path.

## Files changed
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/sessions/vivado_session.py`
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
- `src/fpl26_agent/validation/equivalence.py`
- `docs/api_refs/vivado/dcp_promotion_signoff.md`
- `docs/api_refs/vivado/method_cards/candidate_signoff.md`
- `docs/api_refs/vivado/method_cards/checkpoint_loop.md`
- `docs/api_refs/vivado/session_and_checkpointing.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/repo_map.md`
- `tests/integration/test_controller_phase5_physopt.py`
- `tests/unit/test_checkpoint_lifecycle.py`
- `tests/unit/test_controller_p55_source.py`
- `tests/unit/test_docs_p55_api_refs.py`
- `tests/unit/test_equivalence.py`
- `tests/unit/test_promotion_gate.py`
- `tests/unit/test_vivado_session.py`

## Tests added or updated
- Exact-hash regression tests model a Vivado EDIF exporter where path-based before export changes current design; loaded-current equivalence now fails closed without a cache hit and rejects stale cache evidence.
- Promotion-gate regression tests reject loaded candidates without before-cache evidence and raise if required RW restore after a failed promotion reload cannot be proven.
- Controller integration tests prove current-best logical fingerprint cache build runs before lifecycle recipe start and physopt mutation.
- Lifecycle tests cover same-worker RW reload exception and identity mismatch after promotion copy, then verify rejection restore reloads RW from the restore checkpoint.
- VivadoSession tests inspect generated Tcl for unsafe path characters in status records, checked close-before-open order, and close/open error handling.
- Documentation/source tests cover updated P5.5 signoff notes and the absence of the stale `_measure_current_snapshot()` helper.

## Focused tests run while fixing
- `python -m pytest -p no:cacheprovider tests/unit/test_equivalence.py tests/unit/test_promotion_gate.py tests/integration/test_controller_phase5_physopt.py -q` (49 passed, 3 subtests passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_checkpoint_lifecycle.py tests/unit/test_promotion_gate.py -q` (30 passed, 3 subtests passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_vivado_session.py -q` (26 passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_docs_p55_api_refs.py -q` (2 passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_controller_p55_source.py tests/integration/test_controller_phase5_physopt.py -q` (7 passed)
- `python -m pytest -p no:cacheprovider tests/unit/test_docs_p55_api_refs.py tests/unit/test_controller_p55_source.py -q` (3 passed)

## Final tests run
- `python -m pytest tests/unit/test_equivalence.py tests/unit/test_promotion_gate.py tests/unit/test_checkpoint_lifecycle.py tests/unit/test_vivado_session.py tests/unit/test_physopt_portfolio.py -q` (85 passed, 3 subtests passed; local pytest cache permission warning only)
- `python -m pytest tests/integration/test_controller_phase5_physopt.py tests/integration/test_controller_baseline.py -q` (14 passed; local pytest cache permission warning only)
- `python -m pytest tests/unit -q` (242 passed, 60 subtests passed; local pytest cache permission warning only)
- `python -m pytest tests/integration -q` (26 passed, 8 skipped, 2 subtests passed; local pytest cache permission warning only)
- `python -m pytest -p no:cacheprovider tests/integration/test_vivado_real_smoke.py -q` (3 skipped)

## Real-tool facts
- The opt-in real Vivado smoke skipped cleanly because `FPL26_REAL_DCP` and the real-tool opt-in environment were not set.
- No live Vivado/RapidWright P5.5 lifecycle smoke was forced in this repair pass. The deterministic evidence for the repaired behavior is from unit tests and fake integration tests.

## Residual risk
- Real Vivado/RW behavior for close-before-open and loaded-current promotion remains environment-dependent until the opt-in smoke is run with real tool paths.
- The Tcl status record helper percent-encodes unsafe field values for parser safety; callers that display those values should treat the record as machine evidence rather than user-facing prose.

## Out of scope preserved
- No selective reroute, Java edit-service behavior, LLM behavior, clock optimization, later-phase policy behavior, or topology-changing certificate semantics were added.
- Low-level `VivadoSession.open_checkpoint(...)` remains literal: every successful call opens the explicitly requested path.
- The P4 path-based promotion/equivalence fallback remains available.
