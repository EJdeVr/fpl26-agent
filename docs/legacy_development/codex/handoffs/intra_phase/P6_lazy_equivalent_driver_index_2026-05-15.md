# P6 Lazy Equivalent-Driver Index - 2026-05-15

## Scope

Implemented Prompt 20: make equivalent-driver index construction lazy so designs that never reach equivalent-driver candidate collection do not pay the full structural index scan.

This is a runtime-only change. It does not alter equivalent-driver structural matching, candidate generation after the index is built, pre-sandbox ranking, sandbox confidence policy, FF/LUT/short-cone behavior, TimingModel budgets, Vivado attempts, certificates, equivalence, route, hold, pulse, or promotion gates.

## Code Changes

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/ClusteredReplicationService.java`
  - Replaced planner-startup `EquivalentDriverRewire.buildEquivalentDriverIndex(design)` with `EquivalentDriverIndexLazyCache`.
  - The cache is planner-scoped and builds only when equivalent-driver is enabled and a source enters `collectEquivalentDriverCandidateEnvelopes(...)` with remaining equivalent-driver candidate budget and recovered sinks below the existing proof cap.
  - Existing cap checks still run before the index build; a full-sink proof cap rejection records a skip reason without building the index.
  - Added `equivalent_driver_index_summary` and flat equivalent-driver index fields to no-plan payloads, planner contract, FF/LUT/short-cone summaries, runtime counters, and candidate metadata.

- `java/rw_worker/src/main/java/com/fpl26/rw/edit/equivalent/EquivalentDriverRewire.java`
  - Added `EquivalentDriverIndex.candidateKeyCount()` for runtime evidence.

- `tests/unit/test_worker_feature_source.py`
  - Added source coverage proving the build call is absent from planner startup and present only behind the lazy cache.
  - Added diagnostics coverage for the emitted index policy/build/skip fields.

- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
  - Documented the lazy equivalent-driver index contract and verification evidence.

## Verification

Unit/source tests:

```text
python -m pytest tests/unit/test_worker_feature_source.py tests/unit/test_clustered_replication.py tests/unit/test_replication_certificates.py tests/unit/test_rw_worker_client.py -q
219 passed, 63 subtests passed
```

Direct Java compile:

```text
javac -cp <discover_rapidwright_jar()> -d java/rw_worker/build/classes/java/main java/rw_worker/src/main/java/**/*.java
passed outside sandbox after the known Windows RapidWright jar AccessDenied issue
```

## Focused Smokes

### boom_soc_2025.1 mixed

- Run: `20260515T184529452612Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --filter boom_soc_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T184529452612Z/boom_soc_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T184529452612Z/boom_soc_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan: `tools/phase6/outputs/20260515T184529452612Z/boom_soc_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: same structured rejection as baseline, `pre_apply_reset_or_clock_like_source`, no apply/certificate/equivalence needed.
- Lazy-index evidence:
  - `equivalent_driver_index_policy=lazy_on_first_structurally_eligible_lut_source_v1`
  - `equivalent_driver_index_build_deferred=true`
  - `equivalent_driver_index_build_called=false`
  - `equivalent_driver_index_build_ms=0.0`
  - `equivalent_driver_index_candidate_key_count=0`
  - `equivalent_driver_index_skip_reason=no_equivalent_driver_eligible_source_reached_collection`
- Runtime comparison against baseline `20260515T162842797944Z`:
  - `rw_clustered_replication_plan`: `10.192s -> 5.896s`

### rosetta_3d-rendering_2025.1 forced equivalent-driver

- Run: `20260515T184955215305Z`
- Command: `python tools/phase6/run_recipe_portfolio_benchmark.py --scenarios replicate.clustered.medium --clustered-replication-algorithm equivalent_driver_rewire_v1 --filter rosetta_3d-rendering_2025.1 --max-dcps 1 --compile-worker always`
- Summary: `tools/phase6/outputs/20260515T184955215305Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/summary.md`
- Timeline: `tools/phase6/outputs/20260515T184955215305Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/timeline.md`
- Plan: `tools/phase6/outputs/20260515T184955215305Z/rosetta_3d-rendering_2025.1/replicate.clustered.medium/logs/rw_clustered_replication_plan_0001.json`
- Result: same clean forced equivalent-driver rejection as baseline, `equivalent_driver_post_rewire_sandbox_regression`.
- Lazy-index evidence:
  - `equivalent_driver_index_build_called=true`
  - `equivalent_driver_index_build_ms=147.0752`
  - `equivalent_driver_index_candidate_key_count=4718`
  - `equivalent_driver_index_skip_reason=""`
- Sandbox evidence:
  - one checked sandbox candidate at rank `1`
  - sandbox status `complete`
  - route repair status `partial_repair_run`
  - selected unrouted pins `12 -> 0`
  - effective sandbox benefit `-55.0ps`
  - prune reason `equivalent_driver_post_rewire_sandbox_regression`
- Runtime comparison against forced equivalent-driver baseline `20260515T154304062325Z`:
  - `rw_clustered_replication_plan`: `4.817s -> 4.807s`
  - same no-promotion outcome, no extra Vivado attempts.

## Notes

- The optimization deliberately does not skip sandbox work based on incomplete pre-sandbox evidence; that shortcut was rejected by the user.
- The only behavior difference is when the equivalent-driver index is constructed. If an equivalent-driver candidate is actually collected, the same index builder and downstream logic are used.
- The unrelated pre-existing worktree change in `docs/codex/phase_briefs/P7_detour_move.md` was not touched.
