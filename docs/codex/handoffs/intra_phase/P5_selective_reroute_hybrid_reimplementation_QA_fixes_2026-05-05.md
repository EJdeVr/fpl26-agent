# P5 selective reroute hybrid reimplementation QA fixes

Date: 2026-05-05

Postscript 2026-05-08: this handoff predates P5 physical-only recipe certificates and RW-side final candidate-pool validation. The hybrid RW-damage/Vivado-repair boundary remains current, but exact logical hash is no longer the P5 reroute promotion hot path.

## Scope Completed
- Hardened the hybrid selective-reroute boundary after QA review.
- Vivado remains the source of authoritative contest timing evidence and signoff.
- RapidWright now validates the lifecycle-proven source checkpoint identity before local route damage, localizes branch/subtree damage, and writes only the requested candidate DCP.
- Python rejects worker responses that return an unexpected candidate path or a candidate identity that does not match the candidate file bytes.
- `repair_mode:auto` defaults to Vivado `targeted_nets_delay`. Later 2026-05-07 hardening removed explicit `targeted_pins_auto_delay` from the active surface and kept only net-scoped delay/auto-delay repair; see `P5_reroute_delay_default_control_scope_guard_2026-05-07.md`.
- The opt-in real P5 reroute smoke now uses the current hybrid recipe path instead of stale Vivado-only route-preset APIs.

## Files Changed
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `src/fpl26_agent/recipes/selective_reroute.py`
- `tests/unit/test_rw_worker_client.py`
- `tests/unit/test_selective_reroute.py`
- `tests/integration/test_controller_phase5_physopt.py`
- `tests/integration/test_vivado_real_smoke.py`
- `docs/codex/interface_inventory.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/handoffs/signoffs/P5_phase_exit_signoff_2026-05-05.md`
- historical P5 handoffs with superseding notes

## Boundary Decisions
- Exact checkpoint identity is mandatory across the Python/Java boundary. Empty or partial source identities are not accepted for normal P5 reroute calls.
- Candidate DCP identity is verified before Vivado can open or repair the candidate.
- No legacy Vivado unroute mutation path, preserve/global reroute fallback, compatibility shim, or broad repair fallback is reintroduced.
- Route/hold/pulse gates, the required equivalence mode, lifecycle rollback/promotion, and `official_output.dcp` semantics remain mandatory. Current P5 reroute uses validated physical-only recipe certificates; exact semantic hash remains available for fallback/audit.
- RapidWright is a bounded mutation tool for local physical damage only; Vivado remains timing, legality, equivalence-export, and promotion authority.

## Tests Run So Far
- `python -m pytest -p no:cacheprovider tests/unit/test_rw_worker_client.py tests/unit/test_selective_reroute.py tests/integration/test_controller_phase5_physopt.py` -> 39 passed.
- `python -m pytest -p no:cacheprovider tests/unit/test_rw_worker_client.py tests/unit/test_selective_reroute.py` -> 30 passed.
- `python -m pytest -p no:cacheprovider tests/unit/test_selective_reroute.py tests/unit/test_tcl_contracts.py tests/unit/test_rw_worker_client.py tests/integration/test_controller_phase5_physopt.py` -> 51 passed.
- `python -m pytest -p no:cacheprovider tests/integration/test_vivado_real_smoke.py` -> 4 skipped because opt-in real-tool environment variables were not set.

## Open Risks
- Real Vivado/RapidWright reroute behavior is still opt-in evidence and was not exercised in this environment.
- A failed Python `tempfile.TemporaryDirectory` experiment created unreadable scratch directories under `tests/unit/work`; that tree is now ignored and new tests use the existing ignored `tests/unit/_tmp_*` convention.

## Next Smallest Task
- Finish the zero-disturbance no-scope write avoidance, then run the requested final compile and pytest verification matrix.
