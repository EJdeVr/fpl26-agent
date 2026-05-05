# P5.5 DCP load optimization physopt integration

## Scope completed
- Wired `CheckpointLifecycle` into `controller.run_phase5_control_loop(...)` for P5 physopt while leaving baseline/P4 path-based behavior intact.
- P5 physopt now loads `working_best_0.dcp` once in Vivado and RW, measures the already-loaded best, runs physopt on the current Vivado design, and saves that current design to `scratch_<iteration>.dcp`.
- Added a recipe request flag so legacy/path fallback can still open scratch before execution, while the optimized P5.5 path skips that open.
- Promotion gate now accepts optional lifecycle proof. When Vivado is proven to be on the saved candidate, the gate skips scratch reopen, runs fast gate/timing on the current design, exports exact-hash after EDIF from the current design, and promotes/rejects through lifecycle dirty/stale state.
- Exact logical hash now supports current-design after export through `write_logical_edif_current(...)` while preserving path-based before/after fallback.
- Loaded Vivado-candidate promotion now restores the previous official output and lifecycle state if the candidate copy, identity check, or required RW reload fails.
- Post-promotion feature extraction uses the already-current Vivado design and the one required RW reload; it does not call a second full `reload_engines(...)`.

## Files changed
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/recipes/base.py`
- `src/fpl26_agent/recipes/physopt_portfolio.py`
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`
- `src/fpl26_agent/validation/equivalence.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `tests/integration/test_controller_phase5_physopt.py`
- `tests/unit/test_checkpoint_lifecycle.py`
- `tests/unit/test_equivalence.py`
- `tests/unit/test_physopt_portfolio.py`
- `tests/unit/test_promotion_gate.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/repo_map.md`
- `docs/codex/handoffs/intra_phase/P5_5_dcp_load_optimization_physopt_integration_2026-05-05.md`

## Open/reload count evidence
- Initial optimized P5 load: one Vivado `open_checkpoint(working_best_0.dcp)` and one RW `reload_from(working_best_0.dcp)`.
- No-gain Vivado-only rejection: no recipe scratch open, no promotion-gate scratch reopen, one Vivado restore open of `working_best_0.dcp`, and no additional RW reload.
- Successful Vivado-only promotion: no Vivado reload after promotion, exactly one RW reload from `official_output.dcp`, and no immediate second full reload before post-promotion feature extraction.
- Pre-gate provenance failure after Vivado mutation: lifecycle cleanup reloads Vivado working best and does not reload RW when RW remained clean best.

## Tests run
- `python -m py_compile src/fpl26_agent/controller.py src/fpl26_agent/validation/promotion_gate.py src/fpl26_agent/validation/equivalence.py src/fpl26_agent/validation/checkpoint_lifecycle.py src/fpl26_agent/recipes/base.py src/fpl26_agent/recipes/physopt_portfolio.py tests/unit/test_equivalence.py tests/unit/test_promotion_gate.py tests/unit/test_checkpoint_lifecycle.py tests/unit/test_physopt_portfolio.py tests/integration/test_controller_phase5_physopt.py`
- `python -m pytest tests/unit/test_physopt_portfolio.py tests/unit/test_equivalence.py tests/unit/test_promotion_gate.py tests/unit/test_checkpoint_lifecycle.py tests/integration/test_controller_phase5_physopt.py -q` (60 passed, 3 subtests passed)
- `python -m pytest tests/integration/test_controller_baseline.py -q` (8 passed)
- `python -m pytest tests/unit -q` (229 passed, 60 subtests passed)
- `python -m pytest tests/integration -q` (26 passed, 8 skipped, 2 subtests passed)

## Real-tool facts
- No opt-in real Vivado/RW smoke was forced in this seam. The existing `tests/integration/test_vivado_real_smoke.py` cases skipped under the current environment unless the required real-tool environment variables are supplied.

## Compatibility notes
- `CheckpointManager`, `VivadoSession.open_checkpoint(...)`, and `RWWorkerClient.reload_from(...)` remain literal explicit-load APIs; no hidden smart-open behavior was added.
- Path-based promotion/equivalence remains available and covered by existing promotion-gate tests.
- P4 placeholder loop still uses the old `CheckpointManager.reload_engines(...)`, `create_scratch(...)`, and path-based promotion-gate flow.

## Remaining work
- P5.5 seam 3 documentation/compatibility hardening can further audit repo memory and optional real-tool smoke notes.
- Selective reroute and Java edit-service expansion remain out of scope until after P5.5 is complete.
