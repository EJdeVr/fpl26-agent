Prompt 4

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Cache Checkpoint Identity Verification

Implement runtime-opt Prompt 4 from `docs/feature_extraction_reimplementation/runtime_opt_context.md`: avoid repeated full-DCP SHA-256 hashing during runtime measurement, checkpoint reload, and RapidWright feature requests while preserving checkpoint correctness.

This prompt is about the runtime optimization issue:

```text
High: Checkpoint SHA-256 verification is repeatedly recomputed from disk.
Issue: Python fingerprints at checkpoint_manager.py (line 143), and Java rehashes
the loaded DCP in DcpStore.java (line 92) for feature requests. Why: large DCPs
make repeated full-file hashing a real controller cost. Fix: carry the known
CheckpointIdentity from reload/promote, cache Java's current loaded identity,
and only rehash when path/mtime/size changes or when crossing a trust boundary
that truly needs disk verification.
```

The key rule for all scale/runtime optimization work applies here: if anything is truncated, capped, source-limited, reused from cache, verified by cheap metadata instead of a full recompute, lazily unavailable, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot so the LLM can know the evidence was reused or bounded. Do not silently make a cached checkpoint identity look like a freshly rehashed checkpoint identity.

This prompt depends on Prompts 0 through 17 and runtime-opt Prompts 1 through 3 being complete. If runtime measurement still produces the old flat feature snapshot, if runtime measurement still performs the old eager contest critical-path query by default, if rejected-attempt history still forces full re-extraction on unchanged checkpoints, if Vivado/RapidWright evidence collection has not been split according to runtime-opt Prompt 3, or if the feature extraction benchmark cannot produce evidence-first `global_context` plus `candidate_path_group_snapshot`, stop and report the prerequisite gap instead of preserving or adding a legacy fallback.

## What This Prompt Is For

The runtime currently recomputes full-file checkpoint fingerprints more often than necessary:

- Python `src/fpl26_agent/validation/checkpoint_manager.py` computes `fingerprint_checkpoint(...)` by streaming the whole DCP from disk.
- `CheckpointManager.reload_engines(...)` fingerprints `official_output.dcp` before reloading Vivado and the RapidWright worker.
- `src/fpl26_agent/validation/checkpoint_lifecycle.py` also fingerprints initial official/working copies, saved candidates, promoted official checkpoints, path-based reloads, and path-based promotions.
- Java `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java` recomputes file size and SHA-256 in `stateForPath(...)`.
- Java `DcpStore.requireCurrentForFeatures(...)` and `DcpStore.requireCurrentForIdentity(...)` rehash the loaded current DCP for feature and planning requests even when the worker already loaded that exact checkpoint.
- Python passes `CheckpointIdentity` through runtime measurement and feature extraction, but the worker protocol does not consistently use that known identity to avoid repeated hashing.

After this prompt:

- Python carries known `CheckpointIdentity` values across initialize/copy/reload/promote/restore paths instead of rehashing the same DCP whenever a trusted identity is already available.
- Java caches the current loaded checkpoint identity and returns or validates it without rehashing when the resolved path plus cheap file metadata still match.
- Python and Java still rehash when crossing a real trust boundary, when no trusted identity is available, when path/mtime/size metadata changed, or when a mismatch must fail closed.
- RapidWright feature requests validate against the cached loaded identity instead of rehashing the current DCP on every request.
- Runtime logs, worker responses, benchmark artifacts, and the final LLM-facing feature snapshot clearly indicate whether checkpoint identity was freshly hashed, reused from a trusted lifecycle value, or validated by cheap metadata.
- Promotion/rejection, rollback, official checkpoint ownership, and exact logical equivalence gates remain authoritative and are not weakened.

This is a checkpoint identity verification cache seam. It is not the prompt for selector/path-group validation caching, path-group validation report cleanup, broader feature extraction data caching, skipping Vivado/RapidWright reloads, logical equivalence caching, or changing promotion-gate semantics.

## Relevant Architecture Context

Preserve these runtime and feature extraction requirements:

- Vivado owns timing truth, checkpoint opening, post-action legality, and promotion evidence.
- RapidWright owns physical/routing evidence from the loaded checkpoint but must not decide what Vivado considers critical or legal.
- The promotion gate is the only path that can promote a scratch checkpoint to `official_output.dcp`.
- On rejection, dirty or stale engines must be restored to the clean official checkpoint before later measurement.
- On promotion, official output and tool-state lifecycle are updated, and the next measurement must use the promoted checkpoint.
- Low-level reload/open methods remain literal: do not skip `VivadoSession.open_checkpoint(...)` or RapidWright `reload_from(...)` merely because a hash matches if the lifecycle says the engine must reload.
- Checkpoint identity caching optimizes verification cost only; it must not become a permission to reuse stale in-memory designs.
- The LLM receives evidence, not deterministic root-cause labels, action scores, heuristic scores, or recommended actions.
- Runtime feature snapshots are evidence-first and contain `global_context` plus `candidate_path_group_snapshot`.
- Candidate path groups remain first-class objects ordered by current criticality and identified by stable `pg_...` IDs derived from canonical selectors.
- `previous_attempts` records must continue to use stable candidate group IDs, not ranks or list positions.
- Keep Vivado congestion evidence separate from RapidWright route-pressure evidence.
- Do not expose legacy flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, `pathology_confidence`, `net_delay_fraction_top20_mean`, or `logic_delay_fraction_top20_mean`.

The runtime feature object must remain shaped around:

```json
{
  "schema_version": "llm_physopt_feature_snapshot_v2",
  "benchmark_id": "example",
  "global_context": {
    "schema_version": "llm_physopt_global_context_v2",
    "analysis_scope": {},
    "baseline_timing": {},
    "critical_sample_distribution": {},
    "physical_pressure": {},
    "vivado_congestion_summary": {},
    "rapidwright_routing_pressure_summary": {},
    "global_fanout_context": {},
    "optimization_blockers": {},
    "previous_attempts": []
  },
  "candidate_path_group_snapshot": {
    "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
    "iteration": 0,
    "target_clock": "clk_fpl26contest",
    "current_most_critical_group_id": "pg_...",
    "candidate_path_groups": [],
    "cross_group_context": {}
  }
}
```

If you add identity-verification metadata for the LLM, prefer a compact object under `global_context.analysis_scope` or another existing schema-valid evidence object. It should state the verification source, whether a full SHA-256 was computed for this measurement, the cheap metadata guard used, and whether any trust boundary forced a rehash. Keep it small and non-prescriptive.

## Trust Boundary Rules

Do not optimize away full-file hashing when the run crosses a boundary where the bytes are not already trusted.

Hash or fail closed when:

- an external input DCP first enters the run,
- an official or candidate DCP path appears without a trusted `CheckpointIdentity`,
- a copied destination does not match the expected byte count or cheap file metadata guard,
- the path, size, modification time, or other available file identity metadata differs from the cached record,
- a worker restart loses its resident cached identity and no trusted identity is supplied,
- a checkpoint is written by RapidWright and no trusted identity for the resulting bytes exists,
- recovery/restore state is uncertain,
- or exact logical equivalence/promotion code explicitly requires a fresh disk verification.

Reuse a known identity only when:

- the identity was produced by a previous trusted full hash, by a tracked lifecycle copy from that identity, or by a tracked promoted candidate handle,
- the checkpoint path is the expected resolved path,
- cheap metadata such as file size and modification time still matches the cached record,
- the caller records that this was a cached or cheap-stat-guarded verification,
- and mismatches fail with an actionable error rather than silently falling back to stale state.

Do not weaken `OfficialLogicalFingerprintCache` stale-cache guards or exact logical equivalence behavior unless direct inspection proves a change is necessary and equally safe. This prompt is about physical checkpoint SHA verification, not logical design equivalence shortcuts.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, persistent Vivado/RapidWright sessions, checkpoint ownership, promotion authority, schema/config discipline, and benchmark expectations.
- `docs/feature_extraction_reimplementation/runtime_opt_context.md`: Prompt 4 boundary and adjacent runtime-opt issues that must remain out of scope.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, Vivado/RapidWright authority split, candidate group contracts, previous-attempt expectations, and do/do-not list.
- `src/fpl26_agent/types.py`: `CheckpointIdentity` shape and JSON serialization.
- `src/fpl26_agent/validation/checkpoint_manager.py`: `fingerprint_checkpoint(...)`, `CheckpointManager.initialize_official(...)`, `promote(...)`, `rollback(...)`, and `reload_engines(...)`.
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`: durable official/working-best/candidate identities, promotion/rejection state, and reload/proote lifecycle tracking.
- `src/fpl26_agent/runtime/tool_state.py`: clean-best/dirty/stale tool-state discipline and checkpoint lifecycle wrapper.
- `src/fpl26_agent/runtime/measurement.py`: how `CurrentMeasurement.checkpoint_identity` is supplied to feature extraction.
- `src/fpl26_agent/features/extraction.py`: where checkpoint identity and operation logs enter the final feature evidence.
- `src/fpl26_agent/sessions/rw_worker_client.py`: `reload_from(...)`, feature-enrichment request payloads, and response validation.
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`: current loaded DCP state, hashing, `CheckpointState`, `stateForPath(...)`, `requireCurrentForFeatures(...)`, and `requireCurrentForIdentity(...)`.
- `java/rw_worker/src/main/java/com/fpl26/rw/CheckpointService.java`: load/write/reload/clone worker methods and response shape.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`: worker RPC dispatch for checkpoint operations if you extend request parameters.
- `tools/feature_extraction/feature_extraction_benchmark.py`: runtime measurement smoke artifacts and benchmark summary fields where identity verification diagnostics can be checked.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/validation/equivalence.py`: logical equivalence fingerprint cache and stale-cache guards that must not be weakened accidentally.
- `tests/unit/test_checkpoint_manager.py`: focused manager reload/promote identity behavior.
- `tests/unit/test_checkpoint_lifecycle.py`: focused lifecycle identity and tool-state behavior.
- `tests/unit/test_tool_state.py`: focused state wrapper behavior if lifecycle APIs change.
- `tests/unit/test_rw_worker_client.py`: focused Python worker protocol checks if checkpoint RPC parameters change.
- `tests/unit/test_worker_feature_source.py`: source-level Java checks for worker feature and identity safety.
- `schemas/global_context.schema.json`: only if you add or require new LLM-facing identity-verification metadata.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

Use local docs first:

- `docs/api_refs/vivado/session_and_checkpointing.md`: checkpoint/session lifecycle, literal reload/open expectations, persistent-session caveats, and object-handle invalidation after reload.
- `docs/api_refs/rapidwright/checkpoint_io.md`: `Design.readCheckpoint(...)`, `Design.writeCheckpoint(...)`, resident design assumptions, and rollback/reload behavior.
- `docs/api_refs/vivado/timing_reports.md`: only if measurement artifacts or timing evidence are touched.

You may use online documentation, upstream source references, official API docs, tool manuals, issue trackers, examples, or other authoritative sources whenever useful. If you touch Java file metadata APIs, filesystem timestamp behavior, RapidWright checkpoint I/O, Vivado checkpoint behavior, worker protocol serialization, or generated artifact formats, verify exact behavior before implementation. Do not rely on memory for external APIs or tool behavior.

## Implementation Guidance

### 1. Confirm the prerequisite path

Before changing identity verification, confirm the current production path is evidence-first:

- `measure_current_best(...)` calls `extract_feature_evidence(...)`.
- The final feature snapshot contains `global_context` and `candidate_path_group_snapshot`.
- Runtime and benchmark no longer request the old flat `FeatureSnapshot`/`FeatureResponse` contract.
- Runtime-opt Prompts 1 through 3 have not left a TODO or fallback that would require legacy feature extraction.

If these prerequisites are not true, stop and report the gap.

### 2. Define a checkpoint identity verification record

Introduce a narrow, JSON-friendly verification record or equivalent metadata that can travel through Python logs/artifacts and Java worker responses. It should capture compact fields such as:

- `checkpoint_path`
- `byte_count`
- `sha256`
- `verification_source`, for example `full_sha256`, `trusted_lifecycle_identity`, `trusted_copy_identity`, `worker_current_identity_cache`, or `cheap_stat_guard`
- `full_hash_computed`
- `cheap_stat_checked`
- `cheap_stat_match`
- `cache_hit`
- `trust_boundary_rehash_required`
- `reason`

Do not add large file metadata dumps to the LLM-facing snapshot. Keep detailed diagnostics in artifacts if needed.

### 3. Carry known identities through Python checkpoint lifecycle

Update the Python checkpoint management path so trusted identities are carried instead of recomputed:

- When `initialize_official(...)` copies the external input to `official_output.dcp`, hash the external input or official output once as the trust-boundary entry point. Reuse that identity for later official reloads when cheap metadata still matches.
- When creating or copying a working-best checkpoint from a known official identity, reuse the known SHA-256 after the copy succeeds and the destination byte count matches. If cheap checks fail, rehash or fail closed.
- When promoting a tracked candidate with a known `CandidateHandle.identity`, copy it to official and reuse the candidate identity for the official checkpoint after verifying destination cheap metadata.
- When rolling back or reloading engines from unchanged official output, pass the known official identity into the reload path rather than streaming `official_output.dcp` again.
- When a path-based promotion or reload is invoked without a known trusted identity, keep the full hash. That path is a trust boundary unless the caller proves otherwise.

Preserve all existing recovery behavior. If reload after promotion fails, restoration must still restore disk state and reload engines according to current lifecycle rules.

### 4. Extend the RapidWright checkpoint protocol safely

Extend the Python worker client and Java checkpoint service only as much as needed for trusted identity reuse.

Recommended direction:

- Let `RwWorkerClient.read_checkpoint(...)` and `reload_from(...)` accept an optional expected `CheckpointIdentity`.
- Include the identity in the checkpoint RPC payload as a structured object, not as loose unrelated fields.
- In Java `CheckpointService`/`DcpStore`, accept an optional expected identity for `loadCurrent(...)` and `reloadFrom(...)`.
- If a trusted identity is supplied, load the DCP normally, store the trusted identity as the current loaded identity, and verify cheap path/size/mtime metadata before returning. Do not rehash solely to echo the same identity back.
- If no identity is supplied, compute a full hash once and cache it with the current loaded path metadata.
- Include identity verification diagnostics in the response so Python can distinguish a full hash from a cache/cheap-stat path.

Do not execute arbitrary worker commands or broaden the checkpoint service into a generic filesystem API.

### 5. Cache Java's current loaded identity

Update `DcpStore` so the resident current design has a cached identity and cheap file metadata guard.

The Java implementation must:

- cache the current resolved path, byte count, SHA-256, and cheap metadata after `loadCurrent(...)`, `reloadFrom(...)`, `writeCurrent(...)`, and `cloneToScratch(...)`,
- avoid recomputing SHA-256 in `state()`, `stateForPath(currentPath)`, `requireCurrentForFeatures(...)`, and `requireCurrentForIdentity(...)` when the cached record still matches,
- rehash or fail closed when the current path is different, the cached metadata is missing, the file size changed, the modification time changed, or the caller's expected identity disagrees,
- invalidate or replace the cache after any write, clone, source recovery, or reload that changes `currentDesign` or `currentPath`,
- preserve existing source checkpoint identity checks in planning/apply endpoints,
- return identity mismatch errors before any mutation that depends on the source checkpoint identity.

Use Java filesystem metadata carefully. File size plus last-modified time is an acceptable cheap guard if no stable file key is available on the platform, but record which guard was used. Do not assume nanosecond timestamp precision is always available; treat ambiguous or missing metadata as a reason to rehash or fail closed.

### 6. Keep logical equivalence and promotion gates authoritative

Do not remove or weaken:

- promotion-gate acceptance/rejection behavior,
- exact logical equivalence checks,
- checkpoint lifecycle dirty/stale/clean-best state,
- Vivado/RapidWright reload after promotion/rejection when required,
- source checkpoint identity validation before RapidWright mutations.

If an existing full hash is part of a logical equivalence stale-cache guard, leave it in place unless you can prove the same trust boundary is preserved. A smaller, safer implementation may optimize the feature/reload path while leaving logical-equivalence hashes untouched.

### 7. Make identity reuse visible to the LLM and artifacts

Add compact visibility in both human-facing artifacts and the final feature snapshot.

Suggested LLM-facing shape under `global_context.analysis_scope`:

```json
"checkpoint_identity_verification": {
  "checkpoint_sha256": "abc...",
  "byte_count": 123456,
  "verification_source": "trusted_lifecycle_identity",
  "full_hash_computed_for_measurement": false,
  "cheap_stat_guard": "path_size_mtime",
  "cheap_stat_match": true,
  "worker_identity_cache_hit": true,
  "trust_boundary_rehash_required": false
}
```

The exact field names are up to the implementation, but the final `measurement.feature_snapshot.to_dict()` must make the reuse/verification status visible and schema-valid. Benchmark artifacts should also include enough detail to prove that repeated feature requests did not trigger repeated full Java DCP hashes.

## Likely Files To Change

Likely implementation files:

- `src/fpl26_agent/types.py`: only if `CheckpointIdentity` or a small companion metadata type needs to represent verification source/diagnostics.
- `src/fpl26_agent/validation/checkpoint_manager.py`: Python fingerprint/reload/promote identity reuse.
- `src/fpl26_agent/validation/checkpoint_lifecycle.py`: durable official/candidate identity propagation and copy/reload reuse.
- `src/fpl26_agent/runtime/tool_state.py`: only if tool-state snapshots need to expose identity verification diagnostics.
- `src/fpl26_agent/runtime/measurement.py` and/or `src/fpl26_agent/features/extraction.py`: pass identity diagnostics into final evidence and artifacts.
- `src/fpl26_agent/sessions/rw_worker_client.py`: optional expected-identity checkpoint RPC payload and response validation.
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`: current loaded identity cache and cheap-stat verification.
- `java/rw_worker/src/main/java/com/fpl26/rw/CheckpointService.java`: optional expected-identity checkpoint method parameters.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`: checkpoint RPC dispatch if parameters change.
- `tools/feature_extraction/feature_extraction_benchmark.py`: smoke diagnostics and invariant checks for identity reuse.
- Narrow unit tests under `tests/unit/` for Python lifecycle, worker protocol, and Java source-level safety.

Avoid editing unrelated actions, recipes, planners, historical docs, broad benchmark harnesses, or feature-evidence algorithms.

## Focused Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite just to satisfy this prompt.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If Java worker files changed, compile the Java worker with the repository's existing Gradle setup:

```powershell
gradle -p java\rw_worker compileJava
```

If `gradle` is unavailable, the feature extraction benchmark's `--compile-worker auto` path may be used as Java compile proof, but the final response must state what was actually run.

Add or update narrow checks that directly prove this prompt:

- Python reload/promotion can pass a known `CheckpointIdentity` without calling `fingerprint_checkpoint(...)` again for unchanged official output.
- Python still performs a full hash when an external or unknown DCP crosses a trust boundary.
- Copied checkpoint identity reuse verifies at least byte count and fails closed on mismatch.
- `RwWorkerClient.reload_from(...)` and/or `read_checkpoint(...)` can pass optional expected identity data.
- Java `DcpStore` caches current loaded identity and does not call `sha256(currentPath)` for every `requireCurrentForFeatures(...)` or `requireCurrentForIdentity(...)` when metadata still matches.
- Java rehashes or fails closed when cheap metadata changes or expected identity mismatches.
- Worker responses expose whether identity verification used a full hash or cache/cheap-stat guard.
- Final feature snapshot contains compact checkpoint identity verification metadata.
- No old flat feature fields appear.

Suggested focused tests, adapted to the actual tests you add or update:

```powershell
python -m pytest tests\unit\test_checkpoint_manager.py tests\unit\test_checkpoint_lifecycle.py -q
python -m pytest tests\unit\test_rw_worker_client.py tests\unit\test_worker_feature_source.py -q
```

If `tool_state` or measurement helpers change, run the narrow affected files too:

```powershell
python -m pytest tests\unit\test_tool_state.py tests\unit\test_measurement.py -q
```

Run focused source checks after implementation:

```powershell
rg -n "fingerprint_checkpoint\\(|sha256\\(|requireCurrentForFeatures|requireCurrentForIdentity|checkpoint_identity_verification|full_hash_computed" src\fpl26_agent java\rw_worker\src\main\java tools\feature_extraction tests\unit
```

Expected result:

- remaining full-hash calls are trust-boundary paths, candidate write paths without trusted identity, logical equivalence paths, or explicit fail-closed recovery paths,
- repeated feature request paths use cached/current identity metadata,
- diagnostics and tests prove the distinction.

Use the feature extraction benchmark as the real-tool proof. Prefer one small DCP:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\runtime_opt_prompt04_checkpoint_identity_smoke --compile-worker auto --exercise-runtime-measurement
```

If the existing benchmark cannot prove repeated worker identity validation, add a narrow benchmark smoke option that performs one real runtime measurement plus one repeated evidence/worker feature request against the unchanged loaded checkpoint. Keep it single-DCP and lightweight. Do not fake feature evidence or bypass schema validation.

Inspect the output directory and artifacts. Passing behavior requires:

- `runtime_measurement_summary.json` and `final_feature_extraction.json` exist.
- The final feature snapshot contains evidence-first `global_context` plus `candidate_path_group_snapshot`.
- `global_context.analysis_scope` or an equivalent schema-valid location contains checkpoint identity verification metadata.
- Initial trust-boundary hashing is recorded as a full hash where appropriate.
- Unchanged-checkpoint reload/feature paths record trusted identity reuse or worker identity cache hits instead of repeated full Java DCP hashes.
- Cheap metadata guard fields are present and indicate a match.
- Any full rehash after the initial trust boundary has a clear reason.
- Candidate groups still contain stable `pg_...` IDs and evidence-first fields.
- No benchmark artifact hides identity reuse as fresh extraction.
- No emitted feature artifact contains old flat primary fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, `pathology_confidence`, `net_delay_fraction_top20_mean`, or `logic_delay_fraction_top20_mean`.

A regression includes:

- rehashing `official_output.dcp` on every runtime measurement reload despite a known trusted identity,
- Java rehashing the current loaded DCP on every feature request,
- reusing cached identity after path/size/mtime changed,
- reusing identity across an unknown external checkpoint boundary,
- skipping required Vivado/RapidWright reloads because identity matched,
- weakening promotion, rollback, source identity, or exact logical equivalence checks,
- hiding cached/cheap-stat verification from logs or the final feature snapshot,
- swallowing identity mismatch errors and continuing with stale state,
- or reintroducing old flat feature fields.

## Handling Failing Checks Or Benchmark Failures

Do not delete failing tests, checks, or benchmark validations merely to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed,
- the new intended behavior is documented,
- the rewritten check provides equivalent or better coverage,
- and the reason for the rewrite is explained.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect checkpoint identity, trusted identity propagation, worker identity caching, promotion/rejection lifecycle, schema validity, final feature artifacts, or cache/reuse diagnostics.

## Completion Criteria

You may finish only after:

- Python carries trusted `CheckpointIdentity` values through reload/promote/restore paths where safe,
- Java caches the current loaded checkpoint identity and avoids repeated full-DCP hashing for unchanged feature requests,
- full SHA-256 hashing still happens at real trust boundaries and on stale/mismatched cheap metadata,
- Vivado/RapidWright reload and checkpoint lifecycle discipline remain intact,
- promotion/rejection and exact logical equivalence behavior are not weakened,
- identity reuse or cheap-stat verification is visible in logs/artifacts and in the final LLM-facing feature snapshot,
- changes are limited to the files required for this prompt,
- all relevant context from `runtime_opt_context.md` and `context.md` has been respected,
- any external API/tool behavior touched by the implementation has been verified against local docs or authoritative docs,
- focused compile checks pass,
- focused unit checks for Python lifecycle, worker protocol, and Java identity safety pass,
- the lightweight feature extraction benchmark passes on at least one small DCP,
- benchmark outputs, logs, and artifacts have been inspected for the invariants above,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, which docs/sources were used, and what remains intentionally deferred to later runtime/scale optimization prompts.

## Deferred Behavior

Do not implement runtime-opt Prompt 5 selector/path-group validation caching here.

Do not implement runtime-opt Prompt 6 path-group validation report removal here.

Do not implement new feature extraction evidence fields beyond compact identity verification metadata.

Do not implement broad persistent artifact caches, cross-run feature snapshot caches, planner changes, physopt changes, route editing, placement editing, or generic Vivado/RapidWright command execution in this prompt.
