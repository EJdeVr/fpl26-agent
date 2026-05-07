# P5 phase exit signoff

Updated: 2026-05-05

Superseding note: the selective-reroute details below are historical where they describe Vivado-side unroute/pin-first mutation or RapidWright as read-only. Current P5 reroute is the hybrid RapidWright-local-damage plus Vivado-repair implementation described in `docs/codex/handoffs/intra_phase/P5_selective_reroute_hybrid_reimplementation_QA_fixes_2026-05-05.md`, with the later delay-default/control-scope update in `docs/codex/handoffs/intra_phase/P5_reroute_delay_default_control_scope_guard_2026-05-07.md`.

## Current Phase 5 State
- Phase 5 implements the first cheap physical-only recipe portfolio.
- Exactly these P5 action IDs are executable at `current_phase=5`: `physopt.runtime`, `physopt.explore`, `reroute.hot_branch`, and `reroute.shared_subpath`.
- Every P5 recipe declares `EXACT_LOGICAL_HASH` and must pass Vivado fast gate, contest-clock gain, exact logical-hash equivalence, and promotion gate checks before promotion.
- Candidate execution uses the P5.5 lifecycle working-best/candidate path when proof is valid, with path-based fallback still available in the promotion gate.
- `official_output.dcp` remains the durable contest-facing best and is updated only through lifecycle or checkpoint-manager promotion primitives.
- Post-exit QA fix `cf1830a` is included in this signoff state. Later P5 hardening changed physopt defaults to scoped path-group modes and selective-reroute defaults to RapidWright branch/subtree damage plus bounded net repair; see `docs/codex/handoffs/intra_phase/P5_hardening_reroute_physopt_2026-05-05.md` and `docs/codex/handoffs/intra_phase/P5_reroute_delay_default_control_scope_guard_2026-05-07.md`.

## Implemented Recipe Families
- `physopt.runtime` defaults to bounded post-route `phys_opt_design -routing_opt -path_groups <contest_group>`.
- `physopt.explore` defaults to bounded post-route `phys_opt_design -placement_opt -routing_opt -path_groups <contest_group>`.
- Legacy broad `RuntimeOptimized` and `Explore` directive modes are no longer part of the active P5 optimizer surface.
- `reroute.hot_branch` and `reroute.shared_subpath` plan bounded branch evidence from fresh structured contest critical-path evidence. RapidWright validates the source checkpoint identity, localizes/removes precise branch/subtree route resources, and writes the candidate DCP; Vivado opens that candidate and performs bounded repair, defaulting `repair_mode:auto` to `targeted_nets_delay`.
- `reroute.shared_subpath` requires repeated physical branch evidence rather than repeated net name alone.

## Boundaries Held
- No online LLM, OpenRouter client, policy schema, bandit/history policy, benchmark-specific policy branch, topology-changing certificate, clustered replication, detour movement, pblock, tightened-clock, specialist clock optimization, or `clockopt.once` admission was introduced.
- Tcl helpers expose named presets only. They do not accept arbitrary Tcl, global reroute fallback, route directives beyond `Default`, clock optimization, retiming, or force replication options.
- RapidWright is allowed to perform bounded local route damage for P5 selective reroute, but it is not signoff truth. Vivado remains the authority for timing, route legality, hold, pulse width, exact logical-hash export, and promotion signoff.
- `FeatureSnapshot` was not widened to carry raw route/timing reports.

## Artifact And Evidence State
- P5 recipe provenance is schema-backed by `schemas/recipe_provenance.schema.json` and written append-only through `CandidateStore`.
- Candidate, equivalence, regression, and recipe provenance artifacts are joinable by `candidate_id`.
- Reroute provenance records damage/repair modes, timeout, source path indexes, branch indexes, branch evidence, route signatures, timing-evidence names, source checkpoint identity, RW localization/damage details, reason tags, and stable scope digest.
- Mutated reroute provenance remains strict about concrete scope and source evidence; failed planning provenance may truthfully record empty net/pin/source evidence with a stable failure reason.
- Same-run failed-attempt suppression uses `(action_id, normalized_params, scope_digest)`, not action ID alone.

## Verification Evidence
- Seam 5 full discovery at `5ea408e` passed: unit discovery `276 passed`, golden discovery `36 passed`, and integration discovery `32 passed, 9 skipped`.
- Post-exit QA fix `cf1830a` changed route Tcl, selective-reroute provenance code/schema, tests, Vivado API refs, and repo-memory docs.
- Focused current-HEAD regression after `cf1830a` passed:
  - `python -m pytest -p no:cacheprovider tests/unit/test_tcl_contracts.py tests/unit/test_vivado_session.py` -> `38 passed`
  - `python -m pytest -p no:cacheprovider tests/unit/test_selective_reroute.py tests/golden/test_recipe_provenance_schema.py` -> `24 passed`
  - `python -m pytest -p no:cacheprovider tests/unit/test_tcl_contracts.py tests/unit/test_vivado_session.py tests/unit/test_selective_reroute.py tests/golden/test_recipe_provenance_schema.py tests/integration/test_controller_phase5_physopt.py` -> `74 passed`
- Full unit/golden/integration discovery was not rerun after `cf1830a`; the current deterministic evidence is seam5 full discovery plus the focused current-HEAD QA regression above.
- P5 hardening follow-up verification passed: `python -m pytest -p no:cacheprovider tests/unit` -> `290 passed`, `python -m pytest -p no:cacheprovider tests/golden` -> `38 passed`, `python -m pytest -p no:cacheprovider tests/integration` -> `32 passed, 9 skipped`, and a final combined unit+golden sweep -> `328 passed`.
- Opt-in real Vivado tests skipped cleanly because the required real-tool environment variables were not set.

## Real-Tool Status
- No live Phase 5 physopt or selective-reroute candidate attempt was executed during seam 5.
- Available opt-in smoke hooks:
  - `FPL26_REAL_DCP` plus `FPL26_REAL_P5_PHYSOPT_SMOKE=1` for physopt.
  - `FPL26_REAL_DCP` plus `FPL26_REAL_P5_REROUTE_SMOKE=1` for selective reroute.
- The current signoff therefore rests on unit, golden, Tcl-contract, and fake integration evidence unless a reviewer runs those real-tool smokes.

## Remaining Risks
- Live Vivado behavior for selected-scope reroute and physopt mutation remains environment-dependent evidence, not proven by the skipped smokes.
- Live Vivado behavior for scoped physopt and selected-scope reroute remains the key skipped-smoke risk; broad legacy physopt directives are not exposed by P5.
- Future non-default route directives and specialist wrappers remain phase-owned and must not be enabled without a later reviewed phase.

## Exit Decision
- Phase 5 implementation and focused deterministic verification are current through `cf1830a`.
- Phase 5 is ready for human phase-exit review, with the skipped real-tool smoke limitation and post-QA focused-regression limitation called out explicitly.
