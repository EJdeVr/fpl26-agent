# P5 post-signoff equivalence and reroute-scope documentation refresh

Date: 2026-05-08

## Scope
- Reconciled P5 and P5.5 documentation with post-signoff code changes through `4b223e8`.
- Documented that P5 physical-only recipes now use validated `RECIPE_CERTIFICATE` equivalence rather than exact logical hash on the promotion hot path.
- Documented the semantic EDIF exact-hash fallback/audit path and the interface-port preservation fix.
- Documented the current selective-reroute scope contract: Python ranks a bounded candidate pool, then RapidWright validates the actual routed DCP and selects the final physically reroutable branch subset.

## Code State Reflected
- `98d0c7b Implement semantic equivalence and P5 certificates`
- `03d8b3d Preserve EDIF interface ports in exact equivalence`
- `4b223e8 Validate reroute candidate scopes in RapidWright`

## Current Interface Summary
- P5 action catalog entries for `physopt.runtime`, `physopt.explore`, `reroute.hot_branch`, and `reroute.shared_subpath` declare `RECIPE_CERTIFICATE`.
- P5 recipe provenance artifacts are the physical-only certificate payloads consumed by `validation/recipe_certificates.py`.
- P5 physopt certificates validate scoped mode, path group, timeout, source/scratch identity, recomputed scope digest, and exact whitelisted Vivado option lists.
- P5 reroute certificates validate selected branch evidence, RW `status=ok`, net-only repair scope, matching Vivado repair net names, empty pin names, whitelisted repair mode, and immediate route-clean validation evidence.
- `EXACT_LOGICAL_HASH` still exists and now uses semantic EDIF canonicalization with interface port declarations/directions preserved.
- RW selective reroute returns `selected_branch_evidence` and `candidate_scope` so provenance records how many candidate branches were inspected, selected, and rejected by reason.

## Verification Evidence Captured From Prior Commits
- `98d0c7b`: `python -m pytest tests` -> `367 passed, 9 skipped`; previously failing logicnets and rosetta reroute artifacts matched under the semantic EDIF fingerprint.
- `03d8b3d`: `python -m pytest tests/unit/test_equivalence.py -q` -> `30 passed`; `python -m pytest tests` -> `371 passed, 9 skipped`.
- `4b223e8`: focused reroute/RW/client/source tests -> `60 passed`; expanded reroute/client/worker/golden/equivalence tests -> `101 passed`; Phase 5 controller integration tests -> `12 passed`.
- Real Vivado/RapidWright reroute run on `rosetta_spam-filter_2025.1`: both reroute actions produced one candidate after RW skipped a site-local branch and selected a valid branch; Vivado repair succeeded and promotion rejected only for `no_contest_fmax_gain`.

## Boundaries
- This documentation refresh made no runtime or test-code changes.
- P5 physical-only certificates do not validate P6 topology-changing rewrites such as clustered replication.
- Vivado remains the authority for route cleanliness, hold, pulse width, timing, and promotion signoff.
