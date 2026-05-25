# P3 Feature Extraction

## Purpose
This brief defines the exact implementation boundary for **Phase 3: compact feature extraction and executable threshold infrastructure**.

Use this file to keep Codex inside the approved Phase 3 scope. This phase is where the optimizer’s future decision logic gets its **compact deterministic state object** and where qualitative policy language becomes explicit, configurable, and testable.

This phase is about **state extraction and threshold formalization**, not optimization, not promotion logic, and not recipe execution.

---

## Phase objective
Build the `FeatureSnapshot` pipeline and the threshold/config infrastructure that later deterministic policy and bounded LLM policy will consume.

This phase exists to:

- turn raw tool state into a stable, compact, reproducible feature object,
- ensure later phases consume `FeatureSnapshot` instead of ad hoc timing reports,
- make key qualitative triggers explicit in config,
- keep feature extraction deterministic, schema-backed, and testable.

This phase must not become a hidden deterministic policy phase, recipe phase, or promotion-gate phase.

---

## Phase outcome
At the end of this phase, the repo should contain a working feature-extraction path that can:

1. read the authoritative current checkpoint state through the existing Vivado + RapidWright wrappers,
2. construct a schema-valid `FeatureSnapshot`,
3. classify coarse pathology deterministically with a confidence score,
4. load and expose the named threshold block from config,
5. log the active threshold values used for the run,
6. produce repeatable feature output across repeated runs of the same checkpoint.

The result is a reproducible **state representation**, not yet a next-action decision.

---

## Required pre-task context
Before editing code, load only the smallest repo-native bundle needed for P3:

- `AGENTS.md`
- `docs/codex/invariants_checklist.md`
- this phase brief
- the relevant P3 slice of `docs/codex/repo_map.md`
- the relevant P3 slice of `docs/codex/interface_inventory.md`
- `docs/codex/module_ownership.md`
- `docs/codex/dependency_map.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- the last P3 handoff memo, if one exists

Do **not** reload the source PDFs during ordinary implementation unless a genuine ambiguity remains after consulting repo-native artifacts.

---

## Operating model
- One fresh worktree for Phase 3.
- One primary mutable implementation thread.
- Same-agent QA is acceptable by default.
- Human review at phase exit is mandatory.
- Use a separate read-only reviewer only if the phase widens into:
  - schema-family drift beyond `FeatureSnapshot`,
  - unexpected Python↔Java DTO churn,
  - or a hidden policy/recipe boundary crossing.

This phase is cross-language, but the planned scope is still narrow enough that a separate reviewer is optional unless the seam expands.

---

## Allowed runtime files in this phase
### Create-only runtime scope
Create these files in Phase 3:

- `configs/action_presets.yaml`
- `schemas/feature_snapshot.schema.json`
- `src/fpl26_agent/features/baseline.py`
- `src/fpl26_agent/features/path_signature.py`
- `src/fpl26_agent/features/fanout.py`
- `src/fpl26_agent/features/detour.py`
- `src/fpl26_agent/features/geometry.py`
- `src/fpl26_agent/features/congestion.py`
- `src/fpl26_agent/features/pathology_classifier.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`

### Edit-only runtime scope
Only these existing runtime files may be edited in Phase 3:

- `configs/default.yaml`
- `src/fpl26_agent/config.py`
- `src/fpl26_agent/types.py`
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/GeometryService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/dto/FeatureResponse.java`

### Test files allowed in this phase
Tests are in scope even if not listed above. Create or edit only the minimum required files under:

- `tests/unit/`
- `tests/integration/`
- `tests/golden/` only if needed for stable `FeatureSnapshot`/classification fixtures

### Allowed repo-memory and handoff updates
Update repo-memory artifacts only when the code change makes them stale:

- `docs/codex/repo_map.md`
- `docs/codex/module_ownership.md`
- `docs/codex/dependency_map.md`
- `docs/codex/interface_inventory.md`
- `docs/codex/test_inventory.md`
- `docs/codex/assumptions_ledger.md`
- `docs/codex/open_issues_ledger.md`
- `docs/codex/handoffs/`

Do not rewrite `AGENTS.md` unless a true durable repo rule changed.

---

## Explicitly out of scope
Do **not** implement or partially “prepare” these in Phase 3 unless blocked and explicitly re-approved:

- `src/fpl26_agent/policy/*`
- `src/fpl26_agent/recipes/*`
- `src/fpl26_agent/history/*`
- `src/fpl26_agent/sessions/llm_client.py`
- `schemas/policy_request.schema.json`
- `schemas/policy_response.schema.json`
- `schemas/equivalence_result.schema.json`
- `src/fpl26_agent/validation/fast_gate.py`
- `src/fpl26_agent/validation/promotion_gate.py`
- `src/fpl26_agent/metrics/promotion_metrics.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/EditService.java`
- `configs/public_benchmarks.yaml` unless a human explicitly approves a phase-alignment exception
- any recipe planning or edit-application logic
- any action admission/ranking logic
- any candidate promotion or rollback redesign
- any online LLM usage
- any benchmark qualification harness
- any broad Tcl additions

Phase 3 must not become a hidden Phase 4 or Phase 5.

---

## Phase-specific non-negotiable rules
### FeatureSnapshot is the only policy-facing state object
- Every later recipe and policy phase must consume `FeatureSnapshot`, not raw timing reports.
- Do not let downstream code depend on ad hoc Tcl text, raw Vivado summaries, or raw RapidWright timing dumps.
- `FeatureSnapshot` must be compact enough to log, diff, serialize, and pass across boundaries cleanly.

### Authoritative timing still comes from Vivado
- `FeatureSnapshot.contest` must be filled from the existing authoritative contest-clock measurement path from Phase 1.
- Do not recompute the contest objective from RapidWright approximations in a way that can drift from Vivado truth.
- RapidWright timing in this phase is for localization, ranking, and feature construction only.

### Approximate timing remains approximate
- `TimingGraphService` may compute approximate path families, repeated-object counts, detour evidence, and ranking-oriented quantities.
- It must not become a signoff substitute.
- Do not infer hold-clean status from RapidWright timing; RapidWright does not model hold as the signoff oracle does.

### Geometry remains analysis-only in this phase
- `GeometryService` in P3 is for spread, region, and clock-region-span features.
- Do not implement fence-aware move search, site ranking for edits, or optimization planning here; those belong later.

### Thresholds must be explicit and testable
- Terms such as *moderate*, *near zero*, *strong*, and *weak* must be backed by named config keys.
- No threshold may be hidden inside future `rules.py`.
- Threshold loading must be deterministic and logged.

### Action presets are data, not yet policy
- `configs/action_presets.yaml` may be created in this phase, but it must remain a declarative data artifact.
- Do not implement action admission, ordering, or ranking logic here.
- Keep preset structure aligned with `ActionPreset` shape only.

---

## Required contracts to define in Phase 3
### FeatureSnapshot contract
`src/fpl26_agent/types.py` and `schemas/feature_snapshot.schema.json` must define a stable `FeatureSnapshot`.

At minimum, the data model must cover:

- `benchmark_id`
- `design_scale`
- `lut_count`
- `ff_count`
- `dsp_count`
- `bram_count`
- `uram_count`
- `contest`
- `net_delay_fraction_top20_mean`
- `logic_delay_fraction_top20_mean`
- `shared_net_count_top20`
- `shared_cell_count_top20`
- `max_detour_ratio`
- `mean_detour_ratio_top10`
- `path_spread_tiles_mean`
- `path_spread_tiles_max`
- `fanout_hot_net_count`
- `fanout_cluster_score`
- `congestion_score`
- `clock_region_span_mean`
- `hard_block_crossing_score`
- `block_endpoint_mix`
- `hold_margin_min_ns`
- `route_fragility_score`
- `pathology_guess`
- `pathology_confidence`

Do not add history, action-ranking, promotion, or LLM-only fields here.

### Pathology contract
`Pathology` must remain the compact coarse taxonomy planned by architecture:

- `shared_fanout`
- `routing_dominated`
- `detour_dominated`
- `spread_dominated`
- `block_endpoint`
- `clock_sensitive`
- `mixed`

`pathology_guess` and `pathology_confidence` must be deterministic for the same snapshot input.

Do not invent a richer ontology here unless a human explicitly approves it.

### Feature extractor module boundaries
Keep module ownership narrow:

- `features/baseline.py`  
  Owns coarse design counts, scale bucketing, and packaging of baseline contest information into snapshot form.

- `features/path_signature.py`  
  Owns path-family statistics such as net-delay fraction, logic-delay fraction, shared critical nets/cells, and related top-path signatures.

- `features/fanout.py`  
  Owns high-fanout hot-net ranking and cluster-separability scoring.

- `features/detour.py`  
  Owns detour-ratio extraction and path-length inflation metrics only.

- `features/geometry.py`  
  Owns spread, clock-region span, hard-block crossing, and geometry-derived nonuniformity metrics only.

- `features/congestion.py`  
  Owns congestion proxies and route-fragility proxies only.

- `features/pathology_classifier.py`  
  Owns deterministic pathology classification from already-built features; it must not talk to tools directly.

Do not duplicate the same physical inference in multiple feature modules.

### Worker/client feature boundary
`RWWorkerClient.get_feature_snapshot(...)` must become a real boundary in this phase.

Required behavior:

- the Java side computes the worker-side physical features,
- the Python side receives a compact structured response,
- the Python side builds or validates the final `FeatureSnapshot`,
- the client does not leak raw internal worker structures upward.

Keep the request/response surface narrow and schema-like even if JSON schema is not yet used for this boundary.

### TimingGraphService contract
`TimingGraphService.java` must be introduced only for **approximate path-family and repeated-object extraction**.

Allowed responsibilities:

- top-path family extraction
- repeated critical object counting
- delay-fraction support data
- detour evidence support data

Forbidden responsibilities:

- edit planning
- legality checks
- promotion decisions
- recipe ranking
- final acceptance logic

### FeatureResponse DTO contract
`FeatureResponse.java` is allowed to expand in this phase, but only to support P3 feature transport.

It should mirror the admitted `FeatureSnapshot` fields or the worker-side subset needed to construct them.

Do not expand `FeatureRequest`/`FeatureResponse` into a general RPC payload framework.

### Threshold/config contract
`configs/default.yaml` and `src/fpl26_agent/config.py` must expose the threshold block required no later than P3.

The following keys must exist with the current initial defaults unless a documented change is approved:

- `policy.shared_net_count_top20_min: 3`
- `policy.fanout_cluster_score_min: 0.65`
- `policy.routing_dominated_net_delay_fraction_min: 0.65`
- `policy.detour_ratio_min: 2.0`
- `policy.moderate_spread_tiles_mean_max: 60`
- `policy.near_zero_wns_abs_ns_max: 0.05`
- `policy.strong_hold_margin_ns_min: 0.15`
- `policy.weak_pathology_confidence_max: 0.70`
- `policy.llm_action_score_margin_max: 0.08`
- `policy.llm_disable_time_remaining_sec: 600`

These defaults are not sacred forever, but the existence, naming, and logging of these keys is mandatory.

### ActionPreset contract
`configs/action_presets.yaml` may be introduced with entries aligned to the planned `ActionPreset` shape:

- `action_id`
- `params`
- `estimated_runtime_sec`
- `estimated_risk`

Keep it declarative and compact. Do not attach rule logic here.

---

## P3-owned decision points that must not be settled implicitly
If work touches any of these, record the decision explicitly instead of letting code decide by accident:

- exact `DesignScale` bucketing policy for benchmarks
- exact `FeatureSnapshot` field semantics where naming could be ambiguous
- exact worker-side source of congestion proxies and route-fragility proxies
- whether `hold_margin_min_ns` is available cheaply enough now or should remain nullable
- how threshold-override support is represented before `configs/public_benchmarks.yaml` exists
- whether `FeatureResponse` mirrors the full snapshot or a worker-side subset

Update `docs/codex/interface_inventory.md` and `docs/codex/open_issues_ledger.md` in the same seam when these are resolved.

---

## Important scope clarification on benchmark overrides
The revised phase plan says benchmark-override support belongs in P3, but the planned repo map places `configs/public_benchmarks.yaml` in P8.

For Phase 3, interpret that narrowly:

- implement **override-ready config plumbing and named threshold semantics now**,
- keep threshold keys stable and loggable now,
- do **not** silently create a full benchmark-override file early unless a human explicitly approves that phase-alignment exception,
- if an early placeholder file is truly required, record the exception in repo memory and keep it minimal.

Do not let “override support” turn into full P8 benchmark-policy work.

---

## Recommended bounded seams
Do not land Phase 3 as one large patch. Split it by interface seam.

### Seam 1 — dataclass/schema/config threshold block
Target files:
- `src/fpl26_agent/types.py`
- `schemas/feature_snapshot.schema.json`
- `configs/default.yaml`
- `src/fpl26_agent/config.py`
- unit tests for schema and threshold parsing

Goal:
- freeze the `FeatureSnapshot` and threshold contract first

### Seam 2 — worker-side feature DTO and service plumbing
Target files:
- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/.../FeatureService.java`
- `java/.../GeometryService.java`
- `java/.../TimingGraphService.java`
- `java/.../dto/FeatureResponse.java`
- integration tests for feature request/response

Goal:
- prove the Java worker can return stable feature data from a loaded checkpoint

### Seam 3 — Python feature modules and classifier
Target files:
- `src/fpl26_agent/features/baseline.py`
- `src/fpl26_agent/features/path_signature.py`
- `src/fpl26_agent/features/fanout.py`
- `src/fpl26_agent/features/detour.py`
- `src/fpl26_agent/features/geometry.py`
- `src/fpl26_agent/features/congestion.py`
- `src/fpl26_agent/features/pathology_classifier.py`
- unit tests for calculators and classifier

Goal:
- keep the Python-side feature logic deterministic and modular

### Seam 4 — presets, repeated-run determinism, and repo-memory sync
Target files:
- `configs/action_presets.yaml`
- integration/golden tests
- repo-memory updates

Goal:
- lock in reproducibility, not action selection

If a seam begins to require `policy/*`, `recipes/*`, `validation/promotion_gate.py`, or `configs/public_benchmarks.yaml`, stop and split.

---

## Required tests
### Unit tests
Must cover at least:

- feature calculator behavior for each module introduced in this phase
- `DesignScale` bucketing helper behavior
- threshold parsing and typed config exposure
- `FeatureSnapshot` serialization and schema validation
- deterministic pathology classification on fixed inputs

### Integration tests
Must cover at least:

- repeated `FeatureSnapshot` extraction on the same checkpoint with stable output
- worker-side feature request/response through the real Python↔Java boundary
- stable feature extraction on at least two representative public benchmarks or benchmark-like fixtures

### Golden tests
Must cover at least:

- at least one high-fanout classification case
- at least one detour-heavy classification case
- stable serialized snapshot examples where that adds real regression value

### Negative tests
Must cover at least:

- malformed or incomplete feature response rejected cleanly
- missing threshold keys surfaced as config failures rather than silently defaulted ad hoc
- invalid pathology enum/schema shape rejected cleanly

### Benchmark-facing tests
Keep them small and bounded in this phase.

Do **not** build a qualification matrix yet. The goal here is repeated-run stability, not benchmark score.

---

## Acceptance checks
Phase 3 is complete only when all of the following are true:

- `FeatureSnapshot` serializes cleanly and validates against schema.
- Repeated feature extraction on the same checkpoint is deterministic.
- The threshold block is loaded from config, not hidden in code.
- Active threshold values are logged into the run record.
- `pathology_guess` and `pathology_confidence` are deterministic for the same input.
- Later policy-facing code can consume `FeatureSnapshot` without depending on raw reports.
- No recipe execution, promotion gating, or LLM integration has leaked into the phase.

P3 is not complete merely because some feature values “look plausible” once.

---

## Review focus
When reviewing P3, prioritize these failure modes:

- raw timing-report dependence leaking through instead of a compact snapshot
- feature values built from the wrong oracle
- approximate RapidWright timing being treated like signoff truth
- duplicated or contradictory feature semantics across modules
- hidden thresholds in code
- schema/dataclass/DTO drift
- `DesignScale` bucketing left implicit
- `configs/action_presets.yaml` being used as policy logic instead of data
- premature controller/policy edits appearing without phase justification
- early creation of `configs/public_benchmarks.yaml` without documented approval

---

## Repo-memory updates required during P3
After any bounded seam that changes repo truth, update the relevant repo-memory artifacts in the same seam.

Minimum expected updates during P3:

- `docs/codex/repo_map.md` when P3 files are created
- `docs/codex/module_ownership.md` when feature-module ownership becomes concrete
- `docs/codex/dependency_map.md` because the feature boundary is now real
- `docs/codex/interface_inventory.md` when `FeatureSnapshot`, thresholds, and worker feature DTOs become concrete
- `docs/codex/test_inventory.md` if P3 test obligations are refined materially
- `docs/codex/assumptions_ledger.md` when scale bucketing or nullable feature assumptions are resolved
- `docs/codex/open_issues_ledger.md` when P3-owned ambiguities are resolved or new ones appear
- `docs/codex/handoffs/` after each bounded seam and before any pause in work

If the feature contract changed and repo memory is stale, the seam is not complete.

---

## Stop conditions
Stop immediately and re-plan instead of widening the patch when any of the following happens:

- the patch now requires `policy/*`
- the patch now requires `recipes/*`
- the patch now requires `validation/fast_gate.py` or `validation/promotion_gate.py`
- the patch now requires controller-side next-action logic
- `FeatureSnapshot` starts accumulating history, action, or promotion fields
- `GeometryService` starts planning edits instead of computing features
- `TimingGraphService` starts acting as a legality or signoff engine
- benchmark-override support starts implying early `configs/public_benchmarks.yaml`
- the same cross-language files keep churning with no converging deterministic test evidence

If a later-phase dependency appears, stop, explain it, and either:

- finish only the current clean seam, or
- prepare a smaller retry scope that stays inside P3.

---

## Human checkpoint for phase exit
Before merging Phase 3, a human should verify:

- the extracted snapshot on the same checkpoint is repeatable,
- the threshold keys and defaults are visible and sensible,
- the `FeatureSnapshot` fields match the intended future policy inputs,
- no recipe logic or promotion logic was implemented early,
- RapidWright timing is being used only as feature/ranking support, not as final truth.

---

## Definition of done
Phase 3 is done when the repo has a stable, test-backed, schema-valid `FeatureSnapshot` pipeline plus explicit threshold infrastructure that establishes:

- compact deterministic state extraction,
- deterministic coarse pathology classification,
- explicit config-backed threshold semantics,
- repeatable feature serialization and logging,
- clean Python↔Java feature transport,

and **nothing more** that belongs to later policy, recipe, promotion, or LLM phases.

