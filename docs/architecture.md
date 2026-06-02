# Architecture

`fpl26-agent` is a local ECO optimizer for routed UltraScale+ checkpoints. The architecture is intentionally bounded: Python decides what to try, Vivado proves legality and timing, and RapidWright supplies fast physical analysis plus local checkpoint edits.

## Runtime Split

- Python runtime: `src/fpl26_agent/runtime/`
  Owns run context, measurement, planner/action dispatch, tool-state tracking, candidate records, and promotion orchestration.
- Planner interfaces: `src/fpl26_agent/planning/`
  Provide pure decision interfaces. A planner can stop or choose a registered action, but it cannot emit arbitrary tool commands.
- Action registry: `src/fpl26_agent/actions/`
  Defines allowed action IDs, parameter schemas, tool contracts, equivalence modes, and executable action objects.
- Recipes: `src/fpl26_agent/recipes/`
  Contain deterministic tool-facing implementations. Current runtime-loop execution is wired for Vivado physopt actions. RapidWright custom recipes remain available as recipe internals and are not all wrapped by executable runtime actions yet.
- Vivado session: `src/fpl26_agent/sessions/vivado_session.py`
  Persistent Tcl process wrapper and the signoff oracle for contest-clock timing, route completeness, hold, pulse width, repair, checkpoint open/save, and physical optimization.
- RapidWright worker: `src/fpl26_agent/sessions/rw_worker_client.py` and `java/rw_worker/`
  Persistent Java worker over line-delimited JSON for checkpoint loading, feature extraction support, physical analysis, and local edit helpers.
- Feature extraction: `src/fpl26_agent/features/`
  Owns the evidence-first extraction flow shared by runtime measurement and feature-only benchmark scenarios. Vivado provides timing truth and validation; RapidWright provides bounded physical, routing, fanout, blocker, pressure, cross-group, and derived evidence hints.
- Feature core/views: `src/fpl26_agent/features/core/` and `src/fpl26_agent/features/views/`
  Provide restructure primitives: `DesignEvidenceBundle`, lifecycle-derived feature design state, deterministic fingerprints, an optional in-memory feature stage cache, `FeatureProvider`, and separately callable compact feature views for global context, generated path-group index, most-critical group, one group, overlap summary, represented pair overlap, and runtime scope.
- Feature artifacts: `src/fpl26_agent/features/artifacts/`
  Owns the feature artifact manifest facade and production extraction-result payload assembly. The extractor still orchestrates stages and delegates artifact payload construction here.
- Planner boundary: `src/fpl26_agent/planner_boundary/`
  Provides Python request/response objects, a dispatcher, a feature gateway over `FeatureProvider`, and an action gateway that translates boundary-safe physopt proposals into validated `PlannedAction` objects. It does not execute actions.
- Validation: `src/fpl26_agent/validation/`
  Owns checkpoint lifecycle, fast gate, promotion gate, logical equivalence, recipe certificates, and rollback behavior.
- History and artifacts: `src/fpl26_agent/history/`
  Persist candidate, equivalence, recipe, and regression evidence. The benchmark adds per-scenario run artifacts.
- Diagnostics policy: `src/fpl26_agent/diagnostics/`
  Defines run-level diagnostics and artifact-retention policy objects. Runtime, feature, tool, and benchmark artifact projections use it to keep production output compact while allowing debug and benchmark profiles to opt into verbose diagnostics.

## Control Flow

The primary runtime loop is `fpl26_agent.runtime.loop.run_optimizer_loop(...)`.

1. Build a `RunContext`.
2. Initialize the official checkpoint.
3. Load Vivado and RapidWright through `ToolStateTracker`.
4. Measure the current best design through `MeasurementProvider`.
5. Build a `PlanningRequest` with compact provider-backed planning context plus legacy snapshot compatibility data.
6. Ask an `ActionPlanner` for a `PlannerDecision`.
7. Validate the selected action and params through `ActionRegistry`.
8. Prepare and execute the registered action object.
9. Send mutated candidates to the promotion gate.
10. Restore or synchronize tool state after rejection, promotion, or accepted-neutral checkpoint transition.
11. Remeasure after any accepted checkpoint.
12. Return a `RuntimeRunResult` and write benchmark artifacts when run through the benchmark harness.

`MeasurementProvider` is the runtime-facing measurement facade. It owns current-best feature extraction access, derives contest-clock metrics and critical paths from the evidence-first Vivado critical-path export, runs the fast gate, and exposes the underlying `FeatureProvider` to the runtime loop. `runtime.measurement.measure_current_best(...)` remains as a public compatibility API and injection seam, but the default loop path constructs `MeasurementProvider` directly.

`FeatureProvider` is the lazy provider over the production extraction path. It exposes full production results, compact global/group/overlap/runtime-scope/planning views, feature artifacts, and cache access records. Provider cache identity is derived from `CheckpointLifecycle` through `FeatureDesignState`; previous attempts are overlaid on planner-facing views and do not participate in expensive design-feature cache keys. Promotion changes lifecycle generation/checkpoint identity and naturally causes a cache miss for the new design.

`RunDiagnosticsPolicy` is run-level rather than feature-only. It separates verbose observability switches from artifact retention controls while keeping correctness evidence non-optional. Production profile artifacts use compact planner/action/tool/feature summaries; debug and benchmark profiles can enable bulkier traces and per-call diagnostics without changing runtime execution authority.

## Authority Boundaries

Vivado is the only authority for signoff timing and legality. RapidWright evidence can guide action choice or generate a candidate, but it is never final proof that a candidate is legal or faster.

The promotion gate is the only path that may make a candidate durable as the official output. Improvement without equivalence is failure. A legal, equivalent candidate with unchanged contest-clock Fmax may be accepted as a neutral checkpoint transition, but it is accounted separately from score-improving promotions.

## Planner Boundary Status

The implemented runtime planner seam is `planning.ActionPlanner`. Planners receive a `PlanningRequest` containing the feature snapshot or compact summaries, metrics, previous attempts, remaining budget, and executable action specs. They return a schema-checked `PlannerDecision`.

The `planner_boundary` package supports compact feature requests through `FeatureGateway` and boundary-safe physopt proposals through `ActionGateway`. Physopt boundary callers may choose a registered executable physopt action and a target mode of `global`, `most_critical_group`, or explicit generated group IDs. They may not supply raw Tcl, generated Tcl, arbitrary Vivado path-group names, direct recipe params, checkpoint paths, or schema-bypass action params.

The boundary stops at a validated `PlannedAction`. Runtime action validation, preparation, tool-state checks, execution, candidate handling, promotion/rejection, rollback, and remeasurement remain owned by `runtime.loop`.

## Java/RapidWright Worker

The current Java worker entry point is `RwWorkerServer`. Top-level worker services include `CheckpointService`, `GeometryService`, `TimingGraphService`, `CandidateGroupFeatureService`, `PathGroupBranchExtractionService`, and `EditService`. Candidate-group enrichment is split behind the thin `CandidateGroupFeatureService` facade into `CandidateGroupInputParser`, `CandidateGroupModels`, `CandidateGroupJsonWriter`, `CandidateGroupEnrichmentEngine`, `CandidateGroupMapper`, `PlacementGeometryService`, `FanoutFeatureService`, `RouteBranchFeatureService`, `RoutePressureService`, and `CongestionOverlapService`. Edit implementation is further split under `edit/` and sandbox support under `sandbox/`. RapidWright remains an analysis/edit helper; Vivado remains signoff truth for timing, legality, repair, hold, pulse-width, and promotion.

## Historical Material

Historical development docs live under `docs/legacy_development/`. The `tools/phase6` and `tools/phase7` directories are historical benchmark/tooling areas and should not be edited for current runtime cleanup.
