# P6 Ranker Units And Config Cleanup Handoff

## Context
- Started from clean git status at `5e2a29f` (`Allow proven occupied-site replication targets`).
- Latest prior handoff was `P6_occupied_site_bel_legality_2026-05-15.md`; medium occupied-site admission proof is implemented, so `only_use_empty_sites: false` remains valid for medium.
- Goal: make cross-tactic ranking explainable in normalized TimingModel units, remove arbitrary changed-object score penalties, and align medium clustered-replication caps with the current evidence flow.

## Code Changes
- `ReplicationCandidateEnvelope`
  - Replaced the policy label with `normalized_timing_benefit_with_confidence_tiebreak_v3`.
  - Uses valid `rw_timing_candidate_ordering_score` as the primary score in `normalized_timing_benefit_dimensionless` units.
  - Uses planner score only when TimingModel evidence is absent, with fallback penalty `0.15`.
  - Records confidence bucket/label: `complete_timing`, `partial_timing`, or `planner_fallback`; confidence is a tie-break rather than the score unit.
  - Reduced the model-eligible score penalty default to `0.02`.
  - Changed cell/net rank-penalty defaults to `0.0`; changed cell/net counts remain deterministic tie-breakers after score/confidence/critical-sink checks.
  - Candidate summaries and selected-plan diagnostics now expose ranker policy, score units, active config, primary signal, confidence bucket, and tie-breaker order.
- Config/defaults
  - `replicate.clustered.small` and `medium` ranker params now use:
    - `cross_tactic_incomplete_timing_fallback_penalty: 0.15`
    - `cross_tactic_model_eligible_rank_penalty: 0.02`
    - changed cell/net rank penalties `0.0`
  - `replicate.clustered.medium` now uses `max_candidate_objects: 32`, `max_paths_scanned: 32`, `timing_estimate_max_candidates: 12`, `max_candidate_sinks: 96`, `only_use_empty_sites: false`, and `load_relief_requires_timing_model: false`.
  - Java fallback/test action-param JSON and Python/unit/integration fixtures were updated to match.
- Repo memory
  - `docs/codex/interface_inventory.md` now records the v3 cross-tactic ranker contract and emitted evidence.

## Cap Diagnostics
- Reviewed the recent seven-DCP handoffs and artifacts:
  - Final qualification noted bounded Vivado attempts and `logicnets_jscl` TimingModel budgeting at 12 estimated / 204 skipped candidates.
  - The known FF over-cap Rosetta 3D case had 174 sinks, so raising `max_candidate_sinks` from 96 to 128 would still not admit it.
  - Equivalent-driver now caps moved groups separately and uses the full-proof cap `max_candidate_sinks * max_sink_groups`; the cap-safe Rosetta digit smoke moved 18 sinks with `max_candidate_sinks=96`.
- Decision: keep medium `max_candidate_sinks` at 96 rather than widening to 128.

## Verification
- Requested unit suite:
  - `python -m pytest tests/unit/test_action_presets.py tests/unit/test_clustered_replication.py tests/unit/test_worker_feature_source.py tests/unit/test_rw_worker_client.py -q`
  - Result: `159 passed, 33 subtests passed`.
- Direct Java compile:
  - Discovered RapidWright jar with `fpl26_agent.config.discover_rapidwright_jar()`.
  - Compiled `java/rw_worker/src/main/java/**/*.java` to `java/rw_worker/build/classes/java/main` with direct `javac`.
  - Result: passed outside sandbox.
  - Note: the sandboxed compile still prints the known RapidWright standalone jar `AccessDeniedException` at close even with exit code 0, so the recorded compile is the clean outside-sandbox run.
- `git diff --check` passed with only CRLF conversion warnings.

## Safety Notes
- No Vivado attempt count was increased.
- TimingModel evidence remains planner-only and is not treated as signoff.
- Hard caps, certificate validation, equivalence, route, hold, pulse, and promotion gates were not weakened.

## Next Smallest Task
- Re-run a focused mixed-mode benchmark only if a future change alters cross-tactic selection semantics again; otherwise prefer targeted tactic smokes to avoid extra Vivado time.
