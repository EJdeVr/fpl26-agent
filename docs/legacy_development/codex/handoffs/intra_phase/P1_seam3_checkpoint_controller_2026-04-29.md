# P1 seam 3 handoff: checkpoint ownership and controller baseline

## Scope completed
- Added `CheckpointManager` for official-output initialization, scratch clone generation, promotion, and rollback.
- Added controller baseline harness that initializes official output, opens it in Vivado, queries contest-clock metrics, and runs the fast gate.
- Updated `run_optimizer()` to execute the baseline harness.
- Added unit and integration coverage for deterministic checkpoint ownership and controller startup.

## Files changed
- `.gitignore`
- `src/fpl26_agent/controller.py`
- `src/fpl26_agent/main.py`
- `src/fpl26_agent/validation/checkpoint_manager.py`
- `tests/unit/test_checkpoint_manager.py`
- `tests/unit/test_main.py`
- `tests/integration/test_controller_baseline.py`
- `tests/integration/fixtures/fake_vivado.py`
- `tests/integration/work/.gitkeep`
- `docs/codex/repo_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`

## Commands and tests run
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/unit` -> 25 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover -s tests/integration` -> 3 tests passed/skipped as expected (`real_vivado` skipped unless env is set).
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\controller.py src\fpl26_agent\validation\checkpoint_manager.py src\fpl26_agent\main.py tests\unit\test_checkpoint_manager.py tests\integration\test_controller_baseline.py` -> passed.

## Observed external-tool facts
- Seam 3 tests use fake Vivado sessions by default; no benchmark DCP is mutated.
- The checkpoint manager copies with `shutil.copy2` and rejects identical input/official output paths.

## Accepted outcomes
- `--output-dcp` is the official output path for P1 runs.
- Startup overwrites official output from input, matching P1 baseline harness semantics.
- Promotion and rollback both reload the official output in Vivado.

## Open risks
- P1 still needs the `CandidateResult` schema and equivalence placeholder contract from seam 4.
- P2 must extend reload semantics to RapidWright; P1 only owns Vivado reload.

## Next smallest bounded task
- P1 seam 4: add result dataclasses/schema, equivalence placeholder taxonomy, serialization/schema tests.
