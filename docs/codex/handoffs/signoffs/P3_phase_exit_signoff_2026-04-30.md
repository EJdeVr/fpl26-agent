# P3 phase exit signoff

Updated: 2026-05-03

## Current Phase 3 State
- Phase 3 now produces a schema-backed, deterministic `FeatureSnapshot` from Vivado contest-clock timing/path identity plus RapidWright physical support evidence.
- Vivado remains the timing and route-legality authority. RapidWright is used for placed/routed support data around Vivado-selected contest paths only.
- Final snapshot assembly rejects missing/zero contest-path evidence and requires `critical_path_source == "vivado_contest_paths"`.
- Branch-level evidence now uses aligned Vivado `nets`, `net_source_pins`, and `net_sink_pins`; detour is selected-branch node-chain length, not whole-net PIP count or arbitrary sink evidence.
- Endpoint resource mix is endpoint-only via `block_endpoint_mix`; hard-block route crossing is separately represented by `hard_block_crossing_score`.
- Feature extraction thresholds are config-governed, typed, and benchmark-overridable where appropriate.
- RapidWright worker timeouts are operation-specific: checkpoint load/write/reload/clone uses a long checkpoint timeout, feature extraction uses a medium feature timeout, and cheap protocol requests keep the short request timeout.
- The Phase 3 benchmark tool filters generated Output/Scratch DCPs by default, supports opt-in inclusion, closes the prior design between unrelated DCPs, and serializes snapshots generically.

## Feature Vector Additions
The live vector extends the original architecture PDF with five policy-facing fields:

- `critical_region_clb_site_headroom`
- `max_hot_net_fanout`
- `max_shared_net_path_count`
- `max_shared_cell_path_count`
- `fanout_cluster_score_max`

Bounded proxy contracts are enforced for the relevant `[0, 1]` fields, including `congestion_score`, `hard_block_crossing_score`, `route_fragility_score`, `critical_region_clb_site_headroom`, and `fanout_cluster_score_max`.

## Classifier State
- Pathology classification is deterministic and margin-aware.
- Near-ties and weak evidence produce `mixed`.
- `shared_fanout` requires repeated critical-net evidence plus hot-fanout or sink-cluster support.
- `block_endpoint` uses `max(block_endpoint_mix.dsp, block_endpoint_mix.bram, block_endpoint_mix.uram)`, not hard-block route crossing.
- Missing hold margin no longer contributes positive `clock_sensitive` evidence.

## Documentation
- Detailed feature semantics are now documented in `docs/codex/feature_extractor.md`.
- Detailed change history remains in the focused P3 handoffs, especially the selected-branch, endpoint/hard-block, pressure, classifier, benchmark, and feature-vector-shape handoffs.

## Acceptance Evidence
- Unit, golden, and integration suites have passed after the current feature-vector and classifier changes.
- Real-worker extraction has been covered on public DCPs through integration tests and focused benchmark runs.
- A full Phase 3 benchmark sweep succeeded after the benchmark-only Vivado reset and lazy segment-resolution fixes.
- The real baseline entry path now passes on large public `boom_soc_2025.1.dcp` with default RW timeout config after the operation-specific timeout correction.

## Boundaries Held
- No policy admission/ranking loop was added.
- No recipes, promotion gate, LLM behavior, or action execution behavior was added.
- No raw timing reports are exposed to policy consumers.
- Deferred on purpose: donor slack, full congestion component dumps, full route-fragility component dumps, and hard-block-specific legal-site headroom.

## Remaining Checkpoint
- P3 is ready for human review as the feature-extraction foundation before moving on to the next phase.
