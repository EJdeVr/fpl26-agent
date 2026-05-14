# P6 Equivalent-Driver Sandbox Route Fix - 2026-05-14

## Summary

Fixed the equivalent-driver post-rewire sandbox route path so it no longer forcibly unroutes the source and alternative nets before sandbox timing. The sandbox now follows the real apply shape: load an independent RapidWright `Design`, apply equivalent-driver rewire, inspect only selected affected-net sink pins, repair only pins that are genuinely unrouted, and discard the sandbox.

The planner also now spends the single sandbox check on the equivalent-driver rank leader, not on an earlier timing-allocation candidate. If the leader sandbox is unavailable or selected-net repair is incomplete, all equivalent-driver envelopes are pruned for that planning pass and forced equivalent-driver mode fails cleanly.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteRepair.java`
  - Added `repairUnroutedPinsOnSelectedNetsWithRwRoute(...)`.
  - Removed selected-net `Net.unroute()` behavior by delegating the old helper to the new actual-unrouted-only helper.
  - Uses selected affected-net `SitePinInst.isRouted()` state instead of ripping up nets.
  - Converts selected-net PartialRouter failure into structured repair evidence instead of throwing a raw planner failure.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverPostRewireSandboxTiming.java`
  - Uses the new selected-unrouted-only helper.
  - Emits affected-net diagnostics, selected unrouted pin counts, route status, and route exception fields.
  - Marks sandbox timing unavailable when selected-net repair is failed/incomplete, preventing optimistic TimingModel evidence on unrepaired affected nets.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
  - Defers equivalent-driver sandbox timing until an equivalent-driver candidate is the rank leader.
  - Forces one sandbox check for that rank leader.
  - Prunes all equivalent-driver candidates when the sandbox is complete-regressing or unavailable/incomplete.
  - Adds bounded sandbox evidence fields to candidate envelopes.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Defers non-leader equivalent-driver sandbox work with `deferred_until_equivalent_driver_rank_leader`.
  - Surfaces `equivalent_driver_post_rewire_sandbox_unavailable` ahead of generic LUT/sink-recovery reasons when it prunes the equivalent-driver tactic.

- `tests/unit/test_worker_feature_source.py`
  - Added source guards for no selected-net `unroute()`, lifecycle isolation, rank-leader sandbox forcing, unavailable prune reason, and route-status diagnostics.

## Verification

Unit/source tests:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q
```

Result: `205 passed, 63 subtests passed`.

Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"
$out = 'java/rw_worker/build/classes/java/main'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$sources = Get-ChildItem java/rw_worker/src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }
javac -cp $jar -d $out $sources
```

Result: passed outside sandbox. Initial in-sandbox compile hit the known RapidWright jar `AccessDeniedException`; the outside-sandbox compile succeeded.

Focused benchmark smoke, outside sandbox:

```powershell
python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always
```

Final artifact:

- `tools/phase6/outputs/20260514T202301882463Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- `tools/phase6/outputs/20260514T202301882463Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- `tools/phase6/outputs/phase6_recipe_benchmark_20260514T202301882463Z.json`

Result:

- `Vivado opens: 1`, `RW reloads: 1`.
- No candidate apply/Vivado roundtrip was consumed.
- Top-level rejection: `equivalent_driver_post_rewire_sandbox_unavailable`.
- Sandbox evidence:
  - `equivalent_driver_sandbox_status = unavailable`
  - `equivalent_driver_sandbox_status_reason = sandbox_selected_net_repair_incomplete`
  - `equivalent_driver_sandbox_route_status = partial_repair_failed`
  - `equivalent_driver_sandbox_selected_unrouted_pin_count_before = 127`
  - `equivalent_driver_sandbox_selected_unrouted_pin_count_after = 127`
  - affected nets are present, sourced, and have PIP evidence.
- The old raw planner reason `sandbox_rwroute_failed: Index 0 out of bounds` is gone.

## Remaining Notes

This fix intentionally fails closed when equivalent-driver sandbox selected-net repair is incomplete. That avoids trusting positive TimingModel estimates on an unrepaired affected-net topology. A future improvement can investigate why this Rosetta equivalent-driver rewire creates 127 selected affected-net pins marked unrouted in the sandbox and whether the mutation helper should preserve route state differently.

