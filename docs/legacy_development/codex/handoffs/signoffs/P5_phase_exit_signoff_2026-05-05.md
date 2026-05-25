# P5 phase exit signoff

Updated: 2026-05-08

Superseding note: the selective-reroute details below are historical where they describe Vivado-side unroute/pin-first mutation or RapidWright as read-only. Current P5 reroute is the hybrid RapidWright-local-damage plus Vivado-repair implementation described in `docs/codex/handoffs/intra_phase/P5_selective_reroute_hybrid_reimplementation_QA_fixes_2026-05-05.md`, with later updates for delay-default/control-scope guards, P5 physical-only recipe certificates, semantic EDIF exact-hash fallback, and RapidWright-side final candidate-scope validation.

## Current Phase 5 State
- Phase 5 implements the first cheap physical-only recipe portfolio.
- Exactly these P5 action IDs are executable at `current_phase=5`: `physopt.runtime`, `physopt.explore`, `reroute.hot_branch`, and `reroute.shared_subpath`.
- Every P5 recipe declares `RECIPE_CERTIFICATE` and must pass Vivado fast gate, contest-clock gain, validated P5 physical-only recipe-certificate equivalence, and promotion gate checks before promotion.
- Candidate execution uses the P5.5 lifecycle working-best/candidate path when proof is valid, with path-based fallback still available in the promotion gate.
- `official_output.dcp` remains the durable contest-facing best and is updated only through lifecycle or checkpoint-manager promotion primitives.
- Post-exit QA fix `cf1830a` is included in this signoff state. Later P5 hardening changed physopt defaults to scoped path-group modes, selective-reroute defaults to RapidWright branch/subtree damage plus bounded net repair, P5 equivalence to recipe certificates, and final reroute scope selection to RapidWright validation against the actual routed DCP.

## Implemented Recipe Families
- `physopt.runtime` defaults to bounded post-route `phys_opt_design -routing_opt -path_groups <contest_group>`.
- `physopt.explore` defaults to bounded post-route `phys_opt_design -placement_opt -routing_opt -path_groups <contest_group>`.
- Legacy broad `RuntimeOptimized` and `Explore` directive modes are no longer part of the active P5 optimizer surface.
- `reroute.hot_branch` and `reroute.shared_subpath` plan bounded branch candidate pools from fresh structured contest critical-path evidence. RapidWright validates the source checkpoint identity, rejects non-reroutable candidates such as site-local/no-PIP/control/duplicate scopes, selects up to `max_branches`, localizes/removes precise branch/subtree route resources, and writes the candidate DCP; Vivado opens that candidate and performs bounded net repair, defaulting `repair_mode:auto` to one-net-at-a-time `targeted_nets_delay`.
- `reroute.shared_subpath` requires repeated physical branch evidence rather than repeated net name alone.

## Boundaries Held
- No online LLM, OpenRouter client, policy schema, bandit/history policy, benchmark-specific policy branch, topology-changing certificate, clustered replication, detour movement, pblock, tightened-clock, specialist clock optimization, or `clockopt.once` admission was introduced. P5 physical-only recipe certificates are validation evidence for existing physopt/reroute mutation surfaces, not P6 topology-changing certificates.
- Tcl helpers expose named presets only. They do not accept arbitrary Tcl, global reroute fallback, route directives beyond `Default`, clock optimization, retiming, or force replication options.
- RapidWright is allowed to perform bounded local route damage for P5 selective reroute, but it is not signoff truth. Vivado remains the authority for timing, route legality, hold, pulse width, route-clean validation, semantic exact-hash export when used, and promotion signoff.
- `FeatureSnapshot` was not widened to carry raw route/timing reports.

## Artifact And Evidence State
- P5 recipe provenance is schema-backed by `schemas/recipe_provenance.schema.json` and written append-only through `CandidateStore`.
- Candidate, equivalence, regression, and recipe provenance artifacts are joinable by `candidate_id`.
- P5 recipe provenance is also the P5 physical-only equivalence certificate consumed by `validation/recipe_certificates.py`.
- Physopt certificate validation checks action identity, mutation status, source/scratch checkpoint identity, recomputed scope digest, scoped mode, path group, timeout, and exact whitelisted Vivado options.
- Reroute certificate validation checks action identity, mutation status, source/scratch checkpoint identity, recomputed scope digest, selected branch evidence, RW `status=ok`, net-only repair scope, Vivado `route_design` repair evidence, matching net names, empty pin names, whitelisted repair mode, and immediate route-clean validation evidence.
- Reroute provenance records damage/repair modes, timeout, source path indexes, branch indexes, RW-selected branch evidence, route signatures, timing-evidence names, source checkpoint identity, RW localization/damage details, `candidate_scope` rejection counts, reason tags, and stable scope digest.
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
- P5 semantic-equivalence and certificate implementation verification at `98d0c7b` passed `python -m pytest tests` -> `367 passed, 9 skipped`. Rechecks of the previously failing logical-hash artifacts showed semantic matches for `logicnets_jscl_2025.1` hot/shared reroute and `rosetta_3d-rendering_2025.1` hot/shared reroute. The semantic exact-hash path is usable but non-trivial on large EDIFs; P5 avoids it on the hot path through physical-only recipe certificates.
- EDIF interface-port preservation fix at `03d8b3d` passed `python -m pytest tests/unit/test_equivalence.py -q` -> `30 passed`, and full `python -m pytest tests` -> `371 passed, 9 skipped`.
- RapidWright candidate-scope validation at `4b223e8` passed focused reroute/RW/client/source coverage (`60 passed`), expanded reroute/client/worker/golden/equivalence coverage (`101 passed`), and Phase 5 controller integration coverage (`12 passed`).
- Real Vivado/RapidWright benchmark verification after `4b223e8` on the previously failing `rosetta_spam-filter_2025.1` DCP produced one candidate each for `reroute.hot_branch` and `reroute.shared_subpath`. RapidWright rejected one site-local scope, selected a valid branch, disturbed 12 PIPs, Vivado repair succeeded, and promotion rejected for `no_contest_fmax_gain`, not route cleanliness or scope failure.

## Real-Tool Status
- During the original seam 5 signoff no live Phase 5 physopt or selective-reroute candidate attempt was executed.
- Later real-tool reroute evidence exists for selected public benchmarks. The `rosetta_spam-filter_2025.1` post-fix run verified the RW candidate-pool validation path, candidate creation, Vivado repair, and clean no-gain rejection. Separate logicnets reroute runs reached Vivado repair with `targeted_nets_delay` and route-clean fast-gate success before later promotion gating.
- Available opt-in smoke hooks:
  - `FPL26_REAL_DCP` plus `FPL26_REAL_P5_PHYSOPT_SMOKE=1` for physopt.
  - `FPL26_REAL_DCP` plus `FPL26_REAL_P5_REROUTE_SMOKE=1` for selective reroute.
- Physopt live-tool evidence still depends on the opt-in smoke. Reroute now has targeted real Vivado/RW benchmark evidence in addition to unit, golden, Tcl-contract, and fake integration coverage.

## Remaining Risks
- Live Vivado behavior for scoped physopt mutation remains environment-dependent evidence, not proven by the skipped physopt smoke.
- Reroute has targeted real-tool evidence, but runtime remains design-dependent; large DCPs can still be expensive, and no-gain or fail-closed no-scope outcomes remain normal recipe results.
- Future non-default route directives and specialist wrappers remain phase-owned and must not be enabled without a later reviewed phase.

## Exit Decision
- Phase 5 implementation and focused deterministic/real-reroute verification are current through `4b223e8`.
- Phase 5 remains ready for human phase-exit review, with the skipped physopt real-tool smoke limitation and design-dependent reroute runtime limitation called out explicitly.
