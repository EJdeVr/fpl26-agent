# P6 Equivalent-Driver Sandbox Confidence Handoff

## Context
- Started from clean git status at commit `f737704` (`Rank replication targets by BEL-local quality`) and the latest equivalent-driver sandbox handoffs from 2026-05-14.
- The prior behavior intentionally let an equivalent-driver rank leader continue when post-rewire sandbox timing was incomplete/unavailable, tagging `equivalent_driver_sandbox_incomplete_non_blocking_fallback`.
- This seam makes enabled sandbox confidence mandatory only for equivalent-driver rank leaders. FF/LUT/short-cone are unchanged and are not sandboxed.

## Code Changes
- `ReplicationCandidateEnvelope`
  - Added planner-confidence prune reason `equivalent_driver_post_rewire_sandbox_confidence_incomplete`.
  - If the mixed/forced rank leader is `equivalent_driver_rewire_v1` and `equivalent_driver_post_rewire_sandbox_enabled=true`, deferred sandbox timing is forced before the rank is trusted.
  - Complete positive sandbox evidence proceeds.
  - Complete sandbox regression still prunes all equivalent-driver envelopes with `equivalent_driver_post_rewire_sandbox_regression`.
  - Incomplete/unavailable sandbox evidence now prunes all equivalent-driver envelopes for the planning pass with `equivalent_driver_post_rewire_sandbox_confidence_incomplete`, then reranks remaining selectable FF/LUT/short-cone envelopes. In forced equivalent-driver mode this leaves no plan and fails cleanly.
  - Candidate summaries and selected evidence now include sandbox confidence fields plus sandbox route repair/diagnostic evidence.
- `ClusteredReplicationService`
  - Added the new confidence prune reason to final no-plan/timing-pruning diagnostics.
  - Rejected-candidate messages now distinguish complete regression from missing complete sandbox confidence.
- `RouteRepair` and `EquivalentDriverPostRewireSandboxTiming`
  - Selected-net sandbox repair diagnostics now report affected-net present/source/sink/PIP counts, selected unrouted pins before/after, per-net route status, and exception class/message where applicable.
  - Removed the stale non-blocking route status reason; incomplete selected-net repair is now `sandbox_selected_net_repair_incomplete`.
- Docs updated: `repo_map.md`, `dependency_map.md`, `interface_inventory.md`, and `test_inventory.md`.

## Verification
- Unit slice:
  - `python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q`
  - Result: `207 passed, 63 subtests passed`.
- Direct Java compile:
  - Discovered jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Result: passed.
- Focused outside-sandbox smoke:
  - `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always`
  - Run ID: `20260514T222200916659Z`.
  - Records: `tools/phase6/outputs/phase6_recipe_benchmark_20260514T222200916659Z.json`.
  - Summary: `tools/phase6/outputs/phase6_recipe_benchmark_20260514T222200916659Z.md`.
  - Result: scenario succeeded, one candidate, zero promoted, no mutation/apply. Planning failed cleanly with `equivalent_driver_post_rewire_sandbox_regression`.
  - Smoke evidence showed sandbox confidence required/status complete, effective benefit `-526.4 ps`, selected unrouted pins `29 -> 0`, route status `partial_repair_run`, and regression pruning reason/message.

## Notes
- The smoke exercised the complete-regression branch. The new incomplete/unavailable branch is covered by source tests that require `sandboxEnabled && !sandboxComplete` to call `pruneEquivalentDriverCandidates(...)` with `EQUIVALENT_DRIVER_SANDBOX_CONFIDENCE_INCOMPLETE`, and assert the old non-blocking fallback is gone.
- No new config keys were added; the only controlling flag remains `equivalent_driver_post_rewire_sandbox_enabled`.
- RapidWright TimingModel and RW route evidence remain planner diagnostics only, not Vivado signoff or certificate substitutes.
