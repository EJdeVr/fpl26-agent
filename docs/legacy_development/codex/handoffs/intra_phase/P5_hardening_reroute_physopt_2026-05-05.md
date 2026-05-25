# P5 hardening: selective reroute and physopt presets

Date: 2026-05-05

Historical note: this handoff describes the pre-hybrid hardening state. It is superseded for selective reroute by `P5_selective_reroute_hybrid_reimplementation_QA_fixes_2026-05-05.md` and for equivalence by `P5_post_signoff_equivalence_reroute_scope_docs_2026-05-08.md`; do not use the Vivado `route_design -unroute` bullets below or the "no certificate validation" statement as the current implementation contract.

## Scope Completed
- Hardened `reroute.hot_branch` from whole-net-first planning to branch/pin-first planning using structured Vivado contest-path evidence: net name, source pin, sink pin, path index, branch index, slack, delay fields, route signatures, and available checkpoint identity.
- Added explicit route modes:
  - `pin_auto_delay`: `route_design -unroute -pins <sink_pin>` then `route_design -pins <sink_pin> -auto_delay`.
  - `net_delay_individual`: `route_design -unroute -nets <one_net>` then `route_design -nets <one_net> -delay`, one net at a time.
- Hardened `reroute.shared_subpath` so a repeated net name alone is no longer enough. It now requires repeated physical branch evidence, currently repeated selected sink pins. Distinct-sink high-fanout evidence is recorded as a later P6 replication candidate and skipped in P5.
- Added pre-mutation rejection for unresolved/ambiguous names, clock/static/fixed-route Tcl scopes, site-local-only planning scopes, and weak hold margin. Tcl lookups now escape glob metacharacters before exact `NAME` filtering so bus and special-character names remain exact scopes. Whole-net `-delay` reroute also rechecks actual Vivado sink-pin count and rejects multi-sink nets before mutation.
- Moved default physopt presets to scoped physical-only options:
  - `physopt.runtime`: `phys_opt_design -routing_opt -path_groups <contest_group>`.
  - `physopt.explore`: `phys_opt_design -placement_opt -routing_opt -path_groups <contest_group>`.
- The active physopt wrapper exposes only scoped P5 modes. Legacy `RuntimeOptimized`/`Explore` directive fallback support was removed in the follow-up cleanup because it was not selected by the optimizer and was broader than the P5 physical-only intent. No retime, forced replication option, clock optimization, or specialist topology-changing physopt option was added.
- Tightened policy admission so implemented P5 actions still need relevant feature triggers, and reroute additionally requires strong hold margin.

## Why The Old Logic Was Unsafe
- Whole-net-first hot-branch routing could perturb unrelated sinks on multi-sink nets when the timing evidence identified only one bad branch.
- `shared_subpath` treated repeated net names as shared physical bottlenecks, which can confuse separable high-fanout sink clusters with an actually repeated route trunk.
- Batched timing-driven net routing can make selected nets compete for the same route resources; UG835 guidance favors one-net-at-a-time use for `-delay`.
- Broad directive physopt was a larger hammer than the P5 brief intended when the contest path group is known.

## Why The New Flow Is Faster And More Correct
- Pin-scoped `-auto_delay` repairs the selected sink branch without forcing the rest of a multi-sink net to move.
- Individual `-delay` net repair remains available for single-sink evidence without batching, with Vivado sink-count proof immediately before mutation.
- Scoped physopt limits work to the contest path group, reducing broad tool effort while keeping Vivado in charge of real mutation.
- Policy gating avoids spending iterations on implemented-but-irrelevant recipes.

## Vivado / RapidWright Authority Split
- Historical for this handoff: RapidWright was read-only planning/ranking support at this point. Current P5 selective reroute now uses Java `EditService` for bounded local route damage after source checkpoint identity validation.
- Current invariant retained: Vivado remains the sole authority for route legality, timing, hold, pulse width, logical-hash equivalence export, and promotion acceptance.

## P5.5 Lifecycle Preservation
- Recipes still run on the lifecycle-proven current Vivado best when available, save explicit candidate DCPs, and hand acceptance to `run_promotion_gate(...)`.
- Promotion still goes through `CheckpointLifecycle` or `CheckpointManager` primitives; recipes never write `official_output.dcp`.
- Rejection cleanup continues through dirty/stale lifecycle restoration. No unconditional reload habit or low-level smart-open shortcut was introduced.

## P6 Boundary
- High-fanout distinct-sink evidence is recorded as `p6_clustered_replication` follow-up in failed reroute provenance.
- No clustered replication, sink reassignment, topology-changing certificate, Java mutation, or `RECIPE_CERTIFICATE` validation was implemented.

## Tests Run
- `python -m py_compile src\\fpl26_agent\\recipes\\selective_reroute.py src\\fpl26_agent\\recipes\\physopt_portfolio.py src\\fpl26_agent\\policy\\rules.py src\\fpl26_agent\\controller.py src\\fpl26_agent\\sessions\\vivado_session.py` -> passed.
- `python -m pytest -p no:cacheprovider tests/unit/test_selective_reroute.py tests/unit/test_physopt_portfolio.py tests/unit/test_tcl_contracts.py tests/unit/test_vivado_session.py tests/unit/test_policy_actions.py tests/golden/test_recipe_provenance_schema.py` -> 91 passed.
- Review follow-up focused run: `python -m pytest -p no:cacheprovider tests/unit/test_tcl_contracts.py tests/unit/test_physopt_portfolio.py tests/unit/test_selective_reroute.py tests/unit/test_vivado_session.py tests/unit/test_policy_actions.py tests/golden/test_recipe_provenance_schema.py` -> 92 passed.
- `python -m pytest -p no:cacheprovider tests/integration/test_controller_phase5_physopt.py` -> 12 passed.
- `python -m pytest -p no:cacheprovider tests/unit/test_selective_reroute.py tests/unit/test_physopt_portfolio.py tests/unit/test_tcl_contracts.py tests/unit/test_vivado_session.py tests/unit/test_policy_actions.py tests/unit/test_history_artifacts.py tests/golden/test_recipe_provenance_schema.py tests/integration/test_controller_phase5_physopt.py` -> 109 passed.
- `python -m pytest -p no:cacheprovider tests/unit` -> latest run 290 passed.
- `python -m pytest -p no:cacheprovider tests/golden` -> 38 passed.
- `python -m pytest -p no:cacheprovider tests/integration` -> first run caught a Phase 4 guard fixture that no longer crossed the new honest physopt trigger threshold; after tightening the fixture, rerun passed with 32 passed, 9 skipped.

## Skipped Real-Tool Smoke
- Real Vivado/RapidWright smokes were not run in this seam. The existing opt-in hooks still require `FPL26_REAL_DCP` plus `FPL26_REAL_P5_PHYSOPT_SMOKE=1` or `FPL26_REAL_P5_REROUTE_SMOKE=1`.

## Remaining Risks And Follow-Up
- Live Vivado property names for clock/static/fixed-route detection should be smoke-tested on representative DCPs because unit tests verify the bounded contract, not device-specific property coverage.
- Site-local-only rejection is conservative from branch pin names; richer RapidWright route-resource signatures could improve this without changing Vivado signoff authority.
- `shared_subpath` now uses repeated sink pins as the available physical bottleneck proof. Later phases can add read-only corridor/trunk/hard-block crossing signatures for better selection.
- AMD UG835 notes broad physopt directives can run wider optimization, including high-fanout replication behavior. They are intentionally outside the active P5 optimizer surface after cleanup.
- Run the opt-in real physopt and reroute smokes before treating this as real-tool signed off.
