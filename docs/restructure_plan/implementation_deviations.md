# Implementation Deviations

## Phase 0 dry-run benchmark command

The prompt's sample combined dry-run command included `--max-iterations 1`, but the current benchmark contract requires `feature_extraction` scenarios to run with zero iterations. `tools/benchmark/manifest.py` normalizes `feature_extraction` to runtime loop, planner null, no action id, and `max_iterations = 0`; `tools/benchmark/runner.py` also enforces zero iterations for that scenario.

For the Phase 0 combined dry-run covering `feature_extraction,physopt.runtime`, the command omitted `--max-iterations 1` and used the current benchmark parser/manifest behavior. The dry-run succeeded and wrote the expected artifacts under `tools\benchmark\outputs\restructure_phase0_dry_run_20260528T183837\20260528T163838957369Z`. No production behavior was changed.
