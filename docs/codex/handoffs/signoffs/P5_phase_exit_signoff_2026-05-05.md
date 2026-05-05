# P5 phase exit signoff

Updated: 2026-05-05

## Current Phase 5 State
- Phase 5 implements the first cheap physical-only recipe portfolio.
- Exactly these P5 action IDs are executable at `current_phase=5`: `physopt.runtime`, `physopt.explore`, `reroute.hot_branch`, and `reroute.shared_subpath`.
- Every P5 recipe declares `EXACT_LOGICAL_HASH` and must pass Vivado fast gate, contest-clock gain, exact logical-hash equivalence, and promotion gate checks before promotion.
- Candidate execution uses the P5.5 lifecycle working-best/candidate path when proof is valid, with path-based fallback still available in the promotion gate.
- `official_output.dcp` remains the durable contest-facing best and is updated only through lifecycle or checkpoint-manager promotion primitives.

## Implemented Recipe Families
- `physopt.runtime` runs bounded post-route `phys_opt_design -directive RuntimeOptimized`.
- `physopt.explore` runs bounded post-route `phys_opt_design -directive Explore`.
- `reroute.hot_branch` plans a bounded net scope from fresh structured contest critical-path evidence and runs targeted selected-scope unroute/reroute.
- `reroute.shared_subpath` plans bounded repeated-net scope from top contest paths and runs the same targeted selected-scope route helper.

## Boundaries Held
- No online LLM, OpenRouter client, policy schema, bandit/history policy, benchmark-specific policy branch, topology-changing certificate, Java edit-service expansion, clustered replication, detour movement, pblock, tightened-clock, specialist clock optimization, or `clockopt.once` admission was introduced.
- Tcl helpers expose named presets only. They do not accept arbitrary Tcl, global reroute fallback, route directives beyond `Default`, clock optimization, retiming, or force replication options.
- RapidWright remains analysis support only. Vivado remains the authority for timing, route legality, hold, pulse width, and promotion signoff.
- `FeatureSnapshot` was not widened to carry raw route/timing reports.

## Artifact And Evidence State
- P5 recipe provenance is schema-backed by `schemas/recipe_provenance.schema.json` and written append-only through `CandidateStore`.
- Candidate, equivalence, regression, and recipe provenance artifacts are joinable by `candidate_id`.
- Reroute provenance records route mode, directive, timeout, net/pin names, source path indexes, branch indexes, reason tags, and stable scope digest.
- Same-run failed-attempt suppression uses `(action_id, normalized_params, scope_digest)`, not action ID alone.

## Verification Evidence
- Unit discovery passed: 276 passed.
- Golden discovery passed: 36 passed.
- Integration discovery passed: 32 passed, 9 skipped.
- Opt-in real Vivado tests skipped cleanly because the required real-tool environment variables were not set.

## Real-Tool Status
- No live Phase 5 physopt or selective-reroute candidate attempt was executed during seam 5.
- Available opt-in smoke hooks:
  - `FPL26_REAL_DCP` plus `FPL26_REAL_P5_PHYSOPT_SMOKE=1` for physopt.
  - `FPL26_REAL_DCP` plus `FPL26_REAL_P5_REROUTE_SMOKE=1` for selective reroute.
- The current signoff therefore rests on unit, golden, Tcl-contract, and fake integration evidence unless a reviewer runs those real-tool smokes.

## Remaining Risks
- Live Vivado behavior for selected-scope reroute and physopt mutation remains environment-dependent evidence, not proven by the skipped smokes.
- Pin-scoped reroute is supported by the Tcl/session contract, but current planning emits net scopes from contest paths.
- Future non-default route directives and specialist wrappers remain phase-owned and must not be enabled without a later reviewed phase.

## Exit Decision
- Phase 5 implementation and deterministic verification are complete.
- Phase 5 is ready for human phase-exit review, with the skipped real-tool smoke limitation called out explicitly.
