### Phase 0: Baseline And Inventory

- Record current general benchmark behavior for `feature_extraction` and one
  physopt scenario.
- Add or preserve tests around feature snapshots, runtime loop behavior,
  physopt provenance, benchmark scenario parsing, and promotion/rejection.
- Produce a short module inventory mapping current callers of
  `extract_feature_evidence(...)`, `measure_current_best(...)`, and the final
  feature matrix.
- No code movement beyond tests or tiny compatibility fixes.

Acceptance criteria:

- The inventory identifies all direct production callers of the current feature
  extraction and measurement entry points.
- Existing focused tests for feature snapshots, runtime loop behavior,
  physopt provenance, benchmark manifest/scenario parsing, and promotion
  behavior pass.
- The general benchmark `feature_extraction` scenario and one physopt scenario
  run on the small DCP when Vivado/RapidWright are available.
- No behavior-changing restructure is included in this phase.

### Phase 1: Core Feature Types

- Add `features/core/bundle.py` with typed containers for current stage outputs.
- Add `features/core/design_state.py` with lifecycle-derived
  `FeatureDesignState`.
- Add config/schema fingerprint helpers needed later by cache keys.
- Keep all existing extraction behavior and artifact writing in place.

Acceptance criteria:

- New core types are importable and covered by focused unit tests.
- `FeatureDesignState` is constructed from lifecycle/checkpoint identity rather
  than a parallel design-state source.
- Fingerprints are deterministic for equivalent config/schema inputs.
- Existing feature extraction tests and runtime loop fake tests still pass.

### Phase 2: Feature View Modules

- Move global feature projection out of `llm_matrix.py` into
  `features/views/global_view.py`.
- Add path-group index and most-critical group view builders.
- Keep `llm_matrix.py` as a compatibility wrapper over the new views.
- Preserve final feature matrix output byte-for-byte where practical.

Acceptance criteria:

- Global, path-group index, and most-critical group views can be built without
  callers importing `llm_matrix.py`.
- `llm_matrix.py` delegates to the new view builders.
- Existing final matrix/schema/determinism tests pass or intentional output
  differences are documented and covered.
- No feature extraction stage behavior changes.

### Phase 3: Group And Overlap Views

- Add per-group feature view and overlap summary/pair view builders.
- Move only projection logic from `llm_matrix.py`, `cross_group.py`, and
  derived-evidence consumers.
- Do not change RapidWright enrichment, cross-group evidence, or derived flag
  semantics.

Acceptance criteria:

- Per-group, overlap summary, and pair-overlap views are separately callable.
- View builders reuse existing evidence and do not trigger new extraction
  behavior.
- Cross-group and derived-evidence tests pass with unchanged values.
- The final feature matrix remains compatible through the wrapper path.

### Phase 4: Artifact Writer Boundary

- Add `features/artifacts/writer.py` and `features/artifacts/manifests.py`.
- Move feature artifact assembly out of `features/extraction.py`.
- Keep artifact names, schemas, and required production artifacts unchanged.
- Do not debug-gate artifacts yet except for clearly optional new outputs.

Acceptance criteria:

- `features/extraction.py` delegates artifact writing to the new writer.
- Required artifact filenames and schema versions remain unchanged.
- Golden/schema/artifact tests pass.
- A small feature-only benchmark writes the same required production artifacts.

### Phase 5: Path-Group Stage Wrappers

- Add `features/path_groups/service.py`, `seed_pool.py`,
  `branch_extraction.py`, and `generated_tcl.py` as wrappers over existing
  modules.
- Route `features/extraction.py` through these wrappers.
- Do not move clustering or anchor logic yet.
- Verify generated group artifacts and runtime Tcl contracts are unchanged.

Acceptance criteria:

- Extraction reaches seed-pool export, branch extraction, and generated Tcl via
  the new wrappers.
- Generated group snapshots, generated Tcl artifacts, and Tcl resolution
  artifacts remain compatible.
- Runtime physopt tests still resolve generated candidate groups correctly.
- No clustering, anchor ranking, or fallback behavior changes.

### Phase 6: Path-Group Creation Split

- Split `path_group_creation.py` into models, clustering, serialization, and
  validation modules.
- Keep the public imports or compatibility wrappers used by tests and runtime.
- Preserve group IDs, group kinds, generated metadata, width caps, and fallback
  behavior.

Acceptance criteria:

- Old public imports continue to work or are updated in one controlled pass.
- Unit tests for path-group creation, generated Tcl, and feature snapshots pass.
- Generated groups are byte-for-byte or semantically equivalent to pre-split
  outputs.
- No runtime/controller behavior changes.

### Phase 7: Anchor Resolution Split

- Split `path_group_anchor_resolution.py` into candidate construction,
  resolver interaction, selected-anchor summaries, and diagnostics projection.
- Preserve lazy resolution ranking and unresolved/non-routed classification.
- Keep diagnostics compact by default.

Acceptance criteria:

- Anchor resolution tests pass with unchanged selected anchors and fallback
  reasons where deterministic.
- Non-routed, unresolved, and disconnected classifications remain stable.
- Default production output does not grow new bulky diagnostics.
- A focused feature-only benchmark shows generated groups still pass sanity
  checks.

### Phase 8: Enrichment And Derived Evidence Split

- Split RapidWright mapping payload validation, enrichment projection,
  cross-group projection, and derived flag projection into smaller Python
  modules.
- Keep Java/RW RPC payloads and outputs compatible.
- Keep final feature matrix fields stable.

Acceptance criteria:

- RapidWright mapping payload-limit tests and worker feature-source tests pass.
- Cross-group and derived-evidence outputs remain compatible.
- Final feature matrix schema/determinism tests pass.
- Java/RW RPC payload names and required fields are unchanged.

### Phase 9: FeatureProvider Compatibility Layer

- Add `features/core/provider.py`.
- Initially delegate to the existing pipeline and wrappers.
- Expose methods for global features, path groups, most-critical group,
  per-group features, overlap, and runtime scope.
- Keep `extract_feature_evidence(...)` as the legacy wrapper.

Acceptance criteria:

- `FeatureProvider` can serve all documented feature/view methods.
- `extract_feature_evidence(...)` delegates through the provider or shares the
  same pipeline without output drift.
- Existing feature extraction and runtime tests pass.
- Provider callers do not need to know whether evidence was computed or reused.

### Phase 10: In-Memory Stage Cache

- Add `features/core/cache.py`.
- Cache provider stage outputs by `FeatureDesignState`, stage name,
  config/schema fingerprint, and dependency fingerprints.
- Add tests for cache hit/miss behavior.
- Do not change runtime loop behavior yet.

Acceptance criteria:

- Cache keys include lifecycle-derived design state and relevant config/schema
  fingerprints.
- Equivalent requests hit the cache; changed design/config/schema inputs miss.
- Cache entries never bypass lifecycle clean-best/candidate state checks.
- Runtime behavior is unchanged because the loop has not migrated yet.

### Phase 11: MeasurementProvider

- Add `runtime/measurement_provider.py`.
- Make `measure_current_best(...)` delegate through the provider while keeping
  its public return shape.
- Separate design facts from previous-attempt overlay in measurement assembly.
- Add tests proving previous-attempt-only changes do not require recomputing
  cached design facts.

Acceptance criteria:

- `measure_current_best(...)` returns the same `CurrentMeasurement` shape.
- Previous-attempt overlay changes do not invalidate cached design evidence.
- Promoted/new design state still forces fresh measurement when required.
- Runtime loop fake tests pass without behavior changes.

### Phase 12: Planner Boundary Types And Feature Gateway

- Add `planner_boundary/requests.py`, `responses.py`, `dispatcher.py`, and
  `feature_gateway.py`.
- Support feature requests only: global, group index, most-critical group,
  per-group, overlap summary, pair overlap, runtime scope.
- This is not LLM integration and does not add JSON schemas or an LLM client.

Acceptance criteria:

- Feature requests return compact typed responses through the dispatcher.
- Unknown request kinds and invalid group IDs fail with clear boundary errors.
- Runtime-scope responses expose Tcl only for runtime execution requests, not
  default planning summaries.
- No action execution path is added in this phase.

### Phase 13: Boundary Action Gateway For Physopt

- Add `planner_boundary/action_gateway.py` and `physopt_actions.py`.
- Translate boundary-safe physopt target modes into normal action params.
- Validate all actions through `ActionRegistry`.
- Reject raw Tcl, generated Tcl, unknown group IDs, and non-executable actions.
- Do not add custom RapidWright edit recipes.

Acceptance criteria:

- Boundary physopt requests produce validated planned actions only through
  `ActionRegistry`.
- `global`, `most_critical_group`, and explicit `groups` targets translate to
  the expected internal params.
- Raw Tcl, generated Tcl, arbitrary Vivado path-group names, unknown group IDs,
  and non-executable actions are rejected by tests.
- Existing internal/manual action paths remain available outside the boundary.

### Phase 14: Runtime Loop Provider Migration

- Update `runtime/loop.py` to request planning context through
  `MeasurementProvider`/`FeatureProvider` where possible.
- Keep action execution, candidate recording, promotion/rejection, rollback,
  and remeasurement authority in the runtime loop.
- Preserve scripted planner behavior through compatibility adapters.

Acceptance criteria:

- Runtime loop still supports existing scripted planners and action registry
  validation.
- Promotion/rejection, candidate store writes, rollback, and remeasurement
  behavior are unchanged.
- Runtime loop fake tests and physopt portfolio/equivalence tests pass.
- A small physopt benchmark still executes through the normal loop.

### Phase 15: Rejected-Candidate Cache Reuse

- Teach the runtime loop/provider integration to reuse cached design evidence
  after rejected/no-design-change attempts.
- Keep previous attempts as planner overlay data.
- Add tests proving promoted candidates advance/invalidate design state while
  rejected candidates return to the clean-best cache entry.

Acceptance criteria:

- Rejected attempts reuse cached clean-best feature evidence when lifecycle
  state returns to the same design.
- Previous-attempt records appear in planner context without recomputing design
  facts.
- Promoted attempts advance design state and miss the old cache entry.
- Runtime tests cover accepted, rejected, and no-design-change paths.

### Phase 16: Diagnostics Policy Skeleton

- Add run-level diagnostics and retention policy types.
- Thread the policy through `RunContext`, measurement/provider construction,
  and benchmark entry points without changing default outputs.
- Keep correctness evidence always enabled.

Acceptance criteria:

- Diagnostics policy types are available from one module and have
  production-safe defaults.
- `RunContext`, provider construction, and benchmark setup can carry the policy.
- Default artifact output is unchanged.
- Correctness evidence cannot be disabled by the policy.

### Phase 17: Gate Bulky Diagnostics

- Move optional feature, runtime, tool, Java, and benchmark dumps behind
  `RunDiagnosticsPolicy`.
- Keep production summaries and required provenance.
- Add tests that production mode does not write bulky debug-only artifacts.

Acceptance criteria:

- Production mode avoids raw stage dumps, raw Tcl dumps, raw Java reports, full
  branch/PIP/node lists, and uncapped traces.
- Debug/benchmark profiles can opt into the needed diagnostics.
- Required recipe provenance, certificates, promotion evidence, equivalence
  evidence, and compact summaries are still written.
- Tests cover production versus debug artifact behavior.

### Phase 18: General Benchmark Boundary Compatibility

- Update the general benchmark to drive planner-boundary requests for
  controller-style scenarios once the boundary is available.
- Keep the `feature_extraction` scenario as the feature-only controller smoke.
- Mark `tools/feature_extraction/feature_extraction_benchmark.py` as legacy
  developer tooling and stop adding new production checks to it.

Acceptance criteria:

- General benchmark can run feature-only and physopt scenarios through the
  controller-compatible path.
- Boundary-driven scenarios prove group IDs come from `FeatureProvider` and
  actions pass through `ActionRegistry`.
- The legacy feature extraction benchmark is no longer required for production
  controller proof.
- Existing useful developer-stage benchmark behavior is not broken
  accidentally.

### Phase 19: Java Split, Facade First

- Split `CandidateGroupFeatureService.java` into parser, models, JSON writer,
  and thin facade classes.
- Keep service behavior and output JSON compatible.
- Run focused Java/RW worker source tests.

Acceptance criteria:

- Java source compiles.
- Existing worker feature-source tests pass.
- RPC request/response JSON is compatible with pre-split output.
- The facade remains thin and contains no large feature algorithms.

### Phase 20: Java Feature Services Split

- Split geometry, fanout, route pressure, congestion overlap, and candidate
  mapping into cohesive Java services.
- Keep `PathGroupBranchExtractionService.java` focused on branch extraction.
- Add shared design-analysis cache only if it preserves outputs and has clear
  benefit.

Acceptance criteria:

- Java source compiles and focused worker tests pass.
- Candidate-group enrichment output is compatible with pre-split output.
- `PathGroupBranchExtractionService.java` remains branch-extraction focused.
- Any shared Java cache is keyed by loaded design identity and covered by tests
  or omitted.

### Phase 21: Remove Compatibility Wrappers

- Remove old direct snapshot/matrix/provider compatibility paths only after
  runtime, tests, and benchmarks no longer depend on them.
- Keep public artifacts and validation evidence required by current workflows.

Acceptance criteria:

- `rg` confirms removed wrappers have no production/test callers.
- Public artifact contracts and required validation evidence remain available.
- Full focused unit/golden tests pass.
- General benchmark feature-only and one physopt scenario still pass when
  tools are available.

### Phase 22: Production Documentation Refresh

- Audit current production-facing docs for stale descriptions of feature
  extraction, runtime measurement, planner/action boundaries, diagnostics,
  artifact contracts, benchmark usage, and Java/RapidWright worker structure.
- Update docs that describe current behavior, including relevant files under
  `docs/`, `README.md`, `tools/benchmark/README.md` or equivalent benchmark
  docs, artifact docs, architecture docs, and developer setup docs.
- Do not rewrite historical prompt files, legacy-development notes, old design
  records, or archived benchmark output.
- Make docs describe the final implemented structure, not planned future work.

Acceptance criteria:

- `rg` audits for removed module names, stale artifact names, obsolete feature
  extraction flow descriptions, old benchmark guidance, and old planner/action
  boundary language have been reviewed.
- Current production docs describe `FeatureProvider`, measurement/provider
  behavior, planner boundary, diagnostics policy, artifact retention, and
  benchmark modes accurately.
- Historical/legacy docs are left untouched except for links that must point to
  current production docs.
- Documentation examples match the implemented CLI/API names.
- Documentation-only changes do not alter code or generated artifacts.

Actual LLM JSON schemas, LLM client integration, and prompt policy are outside
this restructure plan. The plan creates the Python boundary they can use later.
