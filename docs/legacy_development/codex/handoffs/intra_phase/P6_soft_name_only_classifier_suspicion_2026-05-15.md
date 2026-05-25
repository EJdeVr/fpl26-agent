# P6 Soft Name-Only Classifier Suspicion Handoff

## Context
- Started from clean git status at `1259a5f` (`Admit strict geometric load relief`).
- Prior FF/LUT/short-cone source classifiers treated state/valid/ready/control-ish naming as a hard rejection even when structural sink and boundary proof were clean.
- Goal: keep structural control/reset/clock/static and unsafe-boundary proof as hard gates, but convert name-only classifier suspicion into soft scoring evidence for clean data-path candidates.

## Code Changes
- FF/LUT/short-cone source classifiers
  - Added `source_classification_name_only_suspicion`, `source_classification_structural_hard_reject`, and `source_classification_structural_data_sink_proof` evidence.
  - Added `isNameOnlySuspicion()`, `isStructuralHardReject()`, and `structurallyAdmissibleDataPath()` helpers.
  - Name-only state/protocol/control-ish matches become soft only when there is no structural control/reset/clock/static evidence; unsupported source types and actual control-like topology remain structural hard rejects.
- Planner hard gates
  - Replaced pre-plan and apply-side `!isDataDriver()` checks with structural hard-reject checks for FF, LUT, and short-cone paths.
  - Short-cone pre-cone pruning still records and prunes definite structural hazards before discovery, without returning early from the pass.
  - FF name-only suspicion still requires proven pre-apply admission before scoring.
- Scoring and plan evidence
  - FF scoring adds `name_only_control_suspicion` as a soft flag only when the controlled-FF boundary proof is clean.
  - LUT scoring adds `addNameOnlySourceSuspicionEvidence(...)`, which emits the soft flag and keeps the candidate `MODEL_ELIGIBLE` only when the LUT boundary is structurally clean.
  - Short-cone scoring treats name-only source suspicion as a small risk, emits `source_classification_structural_gate`, and maps the soft flag through legacy summary reasons.

## Verification
- Requested unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py -q`
  - Result: `126 passed, 17 subtests passed`.
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Sandboxed compile produced the known RapidWright jar access-denied teardown diagnostic; outside-sandbox direct compile passed cleanly.
- `git diff --check` passed, with only CRLF conversion warnings.

## Notes
- No benchmark-specific exceptions were added.
- Clock/reset/static nets, source-net structural control-like checks, actual control-pin sink evidence, unsupported source types, unresolved/unsafe boundary proof, certificates, Vivado gates, route, hold, pulse, and equivalence checks remain hard.
- Name-only suspicion is now explainable in plan evidence through `name_only_control_suspicion` and the structural gate fields instead of disappearing into a hard source-class rejection.
