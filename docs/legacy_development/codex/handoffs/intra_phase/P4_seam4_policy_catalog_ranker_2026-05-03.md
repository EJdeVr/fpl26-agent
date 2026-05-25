# P4 seam 4 handoff: deterministic action catalog, rules, and ranker

## Scope completed
- Added `policy/action_catalog.py` with deterministic catalog construction from the scaffold-only P4 validation no-op plus declarative `configs/action_presets.yaml` and known `ActionId` metadata.
- Added `policy/rules.py` with phase-gated admission decisions from `FeatureSnapshot`, typed `PolicyThresholds`, catalog metadata, current phase, and optional compact failed action IDs.
- Added `policy/action_ranker.py` with deterministic, side-effect-free scoring and tie-breaking.
- Kept every real recipe action non-executable in P4, including feature-relevant P5+ entries.
- Kept `clockopt.once` visible but blocked before P10 with a distinct reason code.
- Represented `p4.validation_noop` as scaffold-only metadata, not as an enum, preset, public recipe, LLM action, or benchmark tactic.
- Added no new config thresholds and did not edit `configs/default.yaml` or `src/fpl26_agent/config.py`.

## Files changed
- `src/fpl26_agent/policy/action_catalog.py`
- `src/fpl26_agent/policy/rules.py`
- `src/fpl26_agent/policy/action_ranker.py`
- `tests/unit/test_policy_actions.py`
- `docs/codex/repo_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`

## Commands and tests run
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\policy\action_catalog.py src\fpl26_agent\policy\rules.py src\fpl26_agent\policy\action_ranker.py` -> passed.
- `$env:PYTHONPATH='src'; python -m py_compile src\fpl26_agent\policy\action_catalog.py src\fpl26_agent\policy\rules.py src\fpl26_agent\policy\action_ranker.py tests\unit\test_policy_actions.py` -> passed.
- `$env:PYTHONPATH='src'; python -m unittest tests.unit.test_policy_actions` -> 7 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\unit` -> 164 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\golden` -> 14 tests passed.
- `$env:PYTHONPATH='src'; python -m unittest discover tests\integration` -> 20 tests passed, 6 skipped.

## Observed facts
- The only executable P4 admission is `p4.validation_noop` unless compact history marks that exact placeholder action already failed.
- Blocked future actions can still be ranked for deterministic reasoning tests, but they remain `executable=false`.
- `clockopt.once` is blocked by policy before generic implementation-status checks so the P10 guardrail stays explicit.
- The ranker uses only `FeatureSnapshot`, `PolicyThresholds`, and admission metadata; it does not parse tool output, execute actions, or call an LLM.
- The ranker uses ratios against existing config thresholds and deterministic tie breakers; seam 4 does not introduce new score-weight config.

## Open risks
- Controller integration is still pending; seam 4 only produces action decisions and does not create scratch candidates or call the promotion gate.
- Future recipe phases must change implementation status deliberately when they add real executable actions.
- The score weights are deterministic scaffolding for ordering, not P8 learned policy or benchmark-tuned stop logic.

## Next smallest bounded task
- P4 seam 5: integrate the controller placeholder loop so a no-op action can flow from feature snapshot through ranking, scratch creation, promotion gate validation, rollback/promotion, and durable records.
