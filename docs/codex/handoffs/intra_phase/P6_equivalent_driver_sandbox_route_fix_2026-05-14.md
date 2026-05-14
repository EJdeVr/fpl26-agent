# P6 Equivalent-Driver Sandbox PartialRouter Fix - 2026-05-14

## Summary

Fixed the equivalent-driver post-rewire sandbox route path so it uses the same topology shape as real equivalent-driver apply without touching the P5.5 checkpoint lifecycle:

1. Load an independent RapidWright `Design` from the current-best checkpoint with `Design.readCheckpoint(...)`.
2. Apply the equivalent-driver rewire to that disposable design only.
3. Call `PartialRouter.preprocess(design)` and `PartialRouter.getUnroutedPins(design)`.
4. Filter canonical unrouted pins to the affected source/alternative nets.
5. Run timing-driven `PartialRouter.routeDesignPartialTimingDriven(...)` only for those genuinely unrouted pins.
6. Run TimingModel on the sandbox topology and discard the sandbox.

The selected-net sandbox path no longer calls `Net.unroute()` and no longer uses `RWRoute.routeDesignFullTimingDriven(...)`. Sandbox unavailable/incomplete evidence is non-blocking: it does not reject or prune equivalent-driver candidates. Only a complete sandbox timing estimate with `equivalent_driver_sandbox_effective_benefit_ps <= 0.0` prunes equivalent-driver candidates for that planning pass.

I also checked the other clustered replication methods. The direct `PartialRouter` use is centralized in `RouteRepair.java`: FF apply calls the global `repairFanoutUnroutedPinsWithRwRoute(...)` helper after controlled clone/fanout split, while LUT and short-cone apply build topology and rely on the normal Vivado repair/signoff path. Equivalent-driver sandbox is the only selected-net partial-route caller.

## Files Changed

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteRepair.java`
  - Added selected-net repair over canonical `PartialRouter.getUnroutedPins(...)` output after preprocess.
  - Removed selected-net net rip-up semantics.
  - Removed full-design RWRoute fallback.
  - Added bounded attempt diagnostics and selected/global unrouted pin counts.
  - Treats `PartialRouter` exceptions that leave selected pins repaired as clean, but only after a successful post-repair inspection.
  - Does not allow failed post-repair inspection to masquerade as clean.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverPostRewireSandboxTiming.java`
  - Uses selected-net actual-unrouted repair.
  - Emits route diagnostics, route status, global/selected pin counts, and lifecycle-isolation evidence.
  - Marks incomplete selected-net repair as sandbox unavailable, but non-blocking.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationCandidateEnvelope.java`
  - Removed `equivalent_driver_post_rewire_sandbox_unavailable` pruning.
  - Keeps sandbox unavailable/incomplete as `equivalent_driver_sandbox_incomplete_non_blocking_fallback`.
  - Prunes equivalent-driver only on complete sandbox regression.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Removed sandbox unavailable as a final rejection reason.
  - Fixed equivalent-driver existing alternative sink identity to use full site-pin identity, preventing same pin-name collisions like `H6`/`D3`.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ReplicationModels.java`
  - Added optional route-repair diagnostics to `RwRouteRepairEvidence`.

- `tests/unit/test_worker_feature_source.py`
  - Added source guards for lifecycle isolation, no selected-net unroute, no full RWRoute fallback, preprocess-before-getUnroutedPins, sandbox unavailable non-blocking behavior, and post-repair inspection-failure handling.

## Verification

Unit/source tests:

```powershell
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py tests/unit/test_action_presets.py -q
```

Result: `207 passed, 63 subtests passed`.

Java compile:

```powershell
$jar = python -c "from fpl26_agent.config import discover_rapidwright_jar; print(discover_rapidwright_jar())"
$build = 'java/rw_worker/build/classes/java/main'
New-Item -ItemType Directory -Force -Path $build | Out-Null
$sources = Get-ChildItem -Path 'java/rw_worker/src/main/java' -Recurse -Filter '*.java' | ForEach-Object { $_.FullName }
javac -cp $jar -d $build $sources
```

Result: passed outside sandbox. The in-sandbox compile hit the known RapidWright jar `AccessDeniedException`.

Focused equivalent-driver benchmarks run outside sandbox:

1. `rosetta_3d-rendering_2025.1`
   - Artifact: `tools/phase6/outputs/20260514T211335349293Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/`
   - Forced equivalent-driver selected one candidate.
   - Sandbox completed:
     - `equivalent_driver_sandbox_status = complete`
     - `equivalent_driver_sandbox_route_status = partial_repair_run`
     - selected affected unrouted pins `29 -> 0`
     - existing alternative sinks counted as `50` after full site-pin identity fix
     - `equivalent_driver_sandbox_effective_benefit_ps = 189.8`
   - Vivado remained final truth and rejected no-gain:
     - Fmax `270.929287 -> 237.586125 MHz`
     - delta `-33.343162 MHz`
   - This proves the sandbox route path can produce complete routed TimingModel evidence, but also confirms TimingModel remains planner-only and can miss whole-design Fmax effects.

2. `rosetta_digit-recognition_2025.1`
   - Artifact: `tools/phase6/outputs/20260514T211648782470Z/rosetta_digit-recognition_2025.1/replicate.clustered.medium/`
   - Forced equivalent-driver produced no apply/Vivado candidate after the top equivalent-driver sandbox showed complete regression.
   - Planning failed cleanly with `equivalent_driver_post_rewire_sandbox_regression`.
   - Deferred lower-ranked equivalent-driver candidates were pruned by the top-candidate regression rule; no second equivalent-driver sandbox was chased.

## Notes

- RapidWright `PartialRouter` is still the only in-Java routing mechanism used here. Full RWRoute reroute is intentionally absent because it would reroute the whole design and would not match the bounded sandbox question.
- The selected-net helper now follows RapidWright's documented call order: `PartialRouter.preprocess(design)`, `PartialRouter.getUnroutedPins(design)`, then partial routing.
- The `Index 0 out of bounds` failure was observed in `PartialRouter` even when the selected pins were repaired. The helper now verifies the routed state afterward; it does not trust the exception or ignore it blindly.
- LUT and short-cone do not currently call the Java PartialRouter repair helper in apply. They create topology and rely on Vivado route/hold/pulse/certificate gates. FF uses the global unrouted-pin helper, and this seam only added an after-route preprocess there.

