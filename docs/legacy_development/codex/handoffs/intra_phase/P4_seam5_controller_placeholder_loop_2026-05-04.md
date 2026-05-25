# P4 seam 5 handoff: controller placeholder loop integration

## Scope completed
- Added `controller.run_phase4_control_loop(...)` and `Phase4LoopResult`.
- Kept `run_baseline_harness(...)` available and sharing the same baseline measurement helper.
- Wired the P4 scaffold action from `FeatureSnapshot` through deterministic admission/ranking, scratch creation, `run_promotion_gate(...)`, rollback/promotion, and durable candidate/regression records.
- Kept executable scope to `p4.validation_noop`; any non-noop executable selection raises `unsupported_executable_action` before scratch creation.
- Passed compact failed placeholder action IDs into the next admission pass so a second P4 iteration can stop cleanly with `no_executable_action`.
- Did not add real recipes, Java edit behavior, Tcl promotion helper, LLM policy, bandit logic, benchmark qualification, or CLI contract changes.

## Files changed
- `src/fpl26_agent/controller.py`
- `tests/integration/test_controller_baseline.py`
- `docs/codex/repo_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/intra_phase/P4_seam5_controller_placeholder_loop_2026-05-04.md`

## Commands and tests run
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\controller.py src\fpl26_agent\main.py tests\integration\test_controller_baseline.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.integration.test_controller_baseline` -> 6 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_main` -> 3 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_promotion_gate tests.unit.test_policy_actions tests.integration.test_promotion_gate_fake` -> 14 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\unit` -> 164 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\golden` -> 14 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\integration` -> 24 tests passed, 6 skipped.

## Observed facts
- A fake no-gain placeholder iteration creates scratch, rejects before equivalence, rolls back both engines to `official_output.dcp`, and writes candidate/regression artifacts.
- A fake legal/gain/equivalent placeholder promotes only through `CheckpointManager.promote(...)` and reloads both engines from the promoted official output.
- A second iteration after a failed placeholder can stop with `no_executable_action` using seam 4 compact failed-action suppression.
- A misconfigured non-noop executable catalog entry is refused before scratch creation.

## Open risks
- The P4 loop reuses the initial `FeatureSnapshot`; later real recipe phases should rebuild or refresh feature state deliberately after promotions if they need multi-iteration policy to react to changed design features.
- `run_id` currently defaults to `run-001`; richer contest run identity remains tied to the already-deferred benchmark/run identity issue.
- Phase-exit review is still required because this seam touches controller, promotion, rollback, equivalence, and history boundaries.

## Next smallest bounded task
- P4 phase-exit review/signoff: verify the complete deterministic loop plus existing result/equivalence/gate/policy seams, with special attention to no P5+ recipe execution, rollback state, and artifact clarity.
