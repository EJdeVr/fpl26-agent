Prompt 10

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

## Objective

Integrate the new hourglass path-group builder into the production
`extract_feature_evidence` feature snapshot flow.

This prompt corresponds to Seam 10 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

Replace the old production sequence:

```text
export critical paths
build exact candidate groups
validate exact selectors
validate generated exact path groups
```

with:

```text
export seed pool and legal boundary sets
build hourglass path-group predicates
cheap-resolve generated Tcl objects
write generated group Tcl and metadata
continue RapidWright enrichment, blockers, cross-group context, evidence flags,
and final matrix generation
```

Keep this scoped to feature snapshot and artifact integration. Do not implement
controller-loop path-group selection, action/recipe execution, physopt behavior,
DCP loading/session changes, or cleanup of old unused exact-selector code in
this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, test maintenance
    policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 10 as this prompt's implementation boundary. Seam 11 and Seam 12
    are explicitly out of scope.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for path-group meaning, seed-pool semantics, software
    masking, metadata, generated Tcl, and non-mutating discovery constraints.
- `docs/feature_extraction_reimplementation/prompts/prompt_1_path_group_data_model.md`
  - New predicate data model, stable identity, serialization, and metadata.
- `docs/feature_extraction_reimplementation/prompts/prompt_2_seed_pool_legal_boundary_export.md`
  - Seed-pool export and legal boundary set contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_3_software_masking_seed_selection.md`
  - Fixed-pool software masking and coverage semantics.
- `docs/feature_extraction_reimplementation/prompts/prompt_4_central_signature_selection.md`
  - Central signature fields, widening metadata, and no-through fallback.
- `docs/feature_extraction_reimplementation/prompts/prompt_6_generated_tcl_cheap_resolution.md`
  - Generated Tcl and cheap resolution artifact contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_7_rapidwright_frontier_discovery_rpc.md`
  - RapidWright discovery output and budget flags.
- `docs/feature_extraction_reimplementation/prompts/prompt_8_candidate_validation_frontier_admission.md`
  - Final frontier admission, width cap, and group metadata.
- `docs/feature_extraction_reimplementation/prompts/prompt_9_predicate_based_representative_paths.md`
  - Downstream predicate-aware mapping, enrichment, and cross-group contracts.
- `src/fpl26_agent/features/extraction.py`
  - Main integration owner. Look for imports, `FeatureEvidenceExtractionConfig`,
    `FeatureEvidenceExtractionResult`, `extract_feature_evidence`, artifact
    construction, schema validation, and feature matrix construction.
- `src/fpl26_agent/features/path_group_creation.py`
  - New builder API and path-group predicate metadata from earlier prompts.
- `src/fpl26_agent/features/vivado_timing.py`
  - Seed-pool and legal-boundary export API from Prompt 2.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Generated Tcl renderer and cheap object-resolution API from Prompt 6.
- `src/fpl26_agent/features/contracts.py`
  - Artifact filenames, schema versions, and contract summaries.
- `src/fpl26_agent/features/llm_matrix.py`
  - Final LLM-facing projection. Update only the projection fields needed for
    the new path-group metadata.
- `src/fpl26_agent/features/rapidwright_mapping.py`,
  `src/fpl26_agent/features/vivado_blockers.py`,
  `src/fpl26_agent/features/cross_group.py`, and
  `src/fpl26_agent/features/evidence_flags.py`
  - These should already accept the new predicate shape after Prompt 9. Read
    them only for the integration payloads they expect.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Benchmark entry point, summary/status helpers, artifact collection, and
    smoke verification.
- Focused tests under `tests/unit/` and `tests/golden/` that cover feature
  snapshots, final feature matrix projection, artifact contracts, and benchmark
  feature-extraction summaries.

If Prompts 1 through 9 have not been implemented in the codebase, stop and
report that this prompt is blocked by the prompt sequence. Do not quietly
implement those earlier seams inside Prompt 10.

## Final Design Context

The final path-group abstraction is:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

Normal generated groups use:

```text
-from
-through
-to
```

Multiple central signatures are represented by repeated same-name `group_path`
commands and have OR semantics:

```text
paths through sig0 OR sig1 OR sig2
```

The rare no-through fallback is an exact seed-boundary group:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
central_signature_count = 0
central_signature_names = []
```

The core parameters from `context.md` are:

```text
N_GROUPS = 5
SEARCH_WORK_BUDGET = 2000 graph objects per direction
MAX_GROUP_WIDTH = 256 or 512
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 3
```

Seed-pool discovery uses one fixed Vivado query:

```tcl
set seed_pool [get_timing_paths \
  -setup \
  -max_paths $SEED_POOL_SIZE \
  -nworst $SEED_POOL_NWORST \
  -unique_pins \
  -sort_by slack \
  -no_report_unconstrained]
```

Include `-group $target_group` when a target Vivado timing group is known.
AMD UG835 semantics used by the design are:

```text
-max_paths with -sort_by slack limits the total returned path count.
-nworst limits the number of paths returned to each endpoint.
-unique_pins returns at most one path per unique pin set.
```

Discovery must not mutate Vivado timing constraints:

- do not use temporary `set_false_path`
- do not create active `group_path` objects during discovery
- do not reopen or reload a DCP solely for path-group creation
- write generated group Tcl only after predicates are finalized

Software masking over the fixed seed pool decides which seeds are already
covered. A normal path is covered when:

```text
STARTPOINT_PIN is in launch_frontier
ENDPOINT_PIN is in capture_frontier
path contains any central signature
```

A no-through fallback path is covered when:

```text
STARTPOINT_PIN is in launch_frontier
ENDPOINT_PIN is in capture_frontier
```

If fewer than `N_GROUPS` groups cover the full seed pool, stop early. This is not
a failure; it means the configured critical seed-pool horizon is represented by
fewer groups. Record:

```text
requested_groups
generated_groups
seed_pool_size
seed_pool_nworst
seed_pool_covered_by_generated_groups = true
```

This does not prove that no uncovered paths exist beyond the seed pool. It only
means remaining uncovered paths, if any, are outside the configured seed-pool
horizon.

Do not store inferred cause labels as part of path-group creation. Measured
features may continue to flow through enrichment, cross-group context, blockers,
and evidence flags, but this prompt must not add guessed labels such as
`routing_dominated`, `logic_dominated`, or `congestion_group`.

## Implementation Scope

Update the production feature extraction flow so the new path-group builder is
the source of `candidate_path_group_snapshot` and related artifacts.

Likely changes:

- `src/fpl26_agent/features/extraction.py`
  - Replace the old exact-selector path in `extract_feature_evidence`.
  - Add new config fields or map existing fields to the new settings only where
    needed for this seam.
  - Update `FeatureEvidenceExtractionResult` to expose new path-group creation,
    seed-pool, generated Tcl, and cheap-resolution exports.
  - Keep old result fields nullable or compatibility-only if current callers
    still import them; do not delete old code in this prompt.
  - Keep the rest of the flow intact: global context, RapidWright enrichment,
    Vivado blockers, cross-group context, derived evidence flags, bundle
    validation, and final feature matrix generation.
- `src/fpl26_agent/features/contracts.py`
  - Add artifact names and schema-contract summary entries for new path-group
    creation artifacts.
  - Keep stable artifact names where it reduces churn, especially
    `candidate_path_group_snapshot.json` and `final_feature_matrix.json`.
  - Update schema versions when the contract changes.
- `src/fpl26_agent/features/llm_matrix.py`
  - Project the minimum useful path-group metadata needed by the LLM-facing
    matrix without dumping unnecessary raw implementation detail.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Update feature extraction summary/status helpers and artifact collection for
    the new integration path.
  - Stop treating old selector validation and old generated exact path-group
    validation as required production artifacts for the new path.
- `schemas/candidate_path_group_snapshot.schema.json` and related feature
  snapshot schemas, if present and still authoritative.
- Focused unit/golden tests for changed contracts and projections.

Supporting files may be touched only when required by this seam. Keep changes as
small as possible while preserving a clean modular structure. Do not touch DCP
loading, runtime action dispatch, promotion, controller-loop selection, or
unrelated feature extraction behavior.

## Required Behavior

The production `extract_feature_evidence` flow should become:

1. Export the fixed seed pool and legal boundary sets.
2. Build finalized hourglass path-group predicates using the builder from
   earlier prompts.
3. Cheap-resolve generated Tcl objects and produce generated group Tcl.
4. Build `candidate_path_group_snapshot` from the finalized predicates and
   metadata.
5. Continue the existing downstream enrichment path:
   - global context
   - RapidWright mapping/enrichment
   - Vivado blocker collection/application
   - cross-group context
   - derived evidence flags
   - evidence bundle validation
   - final feature matrix projection
6. Write artifacts for the new path-group creation flow.

Artifacts must include enough structured metadata to diagnose the group creation
result:

```text
generated groups
generated Tcl
seed pool settings
seed-pool coverage status
requested group count
generated group count
search budget settings
reverse/forward search budget exhaustion flags
central signature type, names, count
three-signature retry metadata
no-through fallback metadata
launch frontier count
capture frontier count
group width
MAX_GROUP_WIDTH
SEARCH_WORK_BUDGET
raw seed timing properties preserved by earlier prompts
cheap Vivado object-resolution status
```

The `candidate_path_group_snapshot` contract must preserve the group fields
downstream code needs:

```text
candidate_group_id
generated_vivado_path_group_name
group_kind
launch_frontier
capture_frontier
central_signature_type
central_signature_names
central_signature_count
no_through_fallback
group_width
timing
generated_group_path_tcl or equivalent generated Tcl reference
path_group_creation metadata
cheap_resolution metadata
```

If artifact names change, update all contract summaries, benchmark summaries,
schema tests, and final feature extraction artifact writers consistently.

Do not keep the old production operations in the new path:

```text
validate_candidate_selectors
apply_selector_validation_to_snapshot
validate_vivado_path_groups
apply_path_group_validation_to_snapshot
```

Those old functions may remain in the repository until the cleanup seam, but
they should not be required by the new production path.

## Error Handling And Diagnostics

Treat these as prompt-related errors unless the artifact explicitly records an
upstream/environment blocker:

- seed-pool export succeeds but no candidate snapshot is produced
- generated groups lack required frontier/signature metadata
- normal group has an empty `FROM`, `TO`, or `THROUGH` resolution
- no-through fallback group has an empty `FROM` or `TO` resolution
- `group_width > MAX_GROUP_WIDTH`
- exact duplicate predicates are emitted
- final feature matrix omits all group creation metadata
- benchmark summary reports old selector validation as required for success

If the seed pool is fully covered before five groups are produced, record it as
a normal early stop, not a failure.

Timeline operation names should make the new flow visible, for example:

```text
export_path_group_seed_pool
build_hourglass_path_group_predicates
resolve_generated_path_group_tcl
```

Use whatever naming best fits existing timeline conventions, but do not leave
the old operation log implying exact selector validation is still active.

## Internet And Documentation

Internet usage is allowed. Verify external APIs, Tcl semantics, schema behavior,
or benchmark command behavior using local API references, official AMD/Vivado
documentation, upstream sources, or other authoritative references when useful.

Do not rely on memory for Vivado command semantics if this prompt requires a
change to Tcl usage. If you touch `get_timing_paths`, `group_path`, object
resolution, or artifact generated Tcl behavior, verify the exact behavior first.

## Out Of Scope

Do not implement:

- controller-loop integration of selected path groups
- action or recipe changes
- physopt command generation or execution
- DCP loading/reloading changes
- temporary false-path masking
- large new runtime/session abstractions
- deletion of old exact-selector code, old config fields, or old benchmark flags
  unless a tiny compatibility adjustment is necessary for this seam
- RapidWright frontier traversal or admission algorithm changes beyond what is
  needed to consume earlier prompt outputs
- broad feature extraction refactors unrelated to path-group creation

Old exact-selector compatibility may stay in place until Seam 12. Do not preserve
old behavior by routing the new production flow back through exact selectors.

## Testing And Benchmark Requirements

Use focused tests first. Do not run the full benchmark portfolio.

Required focused checks:

- feature snapshot schema tests covering the new candidate path-group snapshot
  fields
- final feature matrix projection tests covering group creation metadata,
  no-through fallback metadata, and seed-pool coverage metadata
- extraction-flow tests with faked Vivado/RapidWright objects that prove the new
  production sequence calls the new builder/resolver and does not call old
  selector validation or old exact path-group validation
- benchmark summary/status tests proving new artifacts are considered required
  and old selector/path-group validation artifacts are not required for the new
  path

Then run one lightweight feature extraction benchmark on a small DCP. Prefer one
of:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir tools\feature_extraction\outputs\prompt_10_feature_snapshot
```

or:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter amd_mini-isp_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir tools\feature_extraction\outputs\prompt_10_feature_snapshot
```

If the benchmark still has prompt-specific opt-in flags from earlier seams, use
the minimal flag set required to exercise the new path-group creation flow in
production `extract_feature_evidence`. If this prompt makes the new flow the
default, do not keep a benchmark-only bypass as the proof of success.

Inspect the benchmark artifacts, not just the exit code. Success requires:

- `candidate_path_group_snapshot.json` exists and uses the new predicate fields
- generated group Tcl artifact exists and uses `-from/-through/-to` for normal
  groups, with repeated same-name `group_path` calls for multi-signature groups
- no-through fallback groups, if present, are explicitly marked
- seed-pool settings and seed-pool coverage status are recorded
- cheap object-resolution status is recorded and successful for emitted groups
- `rapidwright_mapping_report.json`, `rapidwright_enrichment.json`,
  `cross_group_context_diagnostics.json`,
  `derived_evidence_flags_diagnostics.json`, and `final_feature_matrix.json`
  are still produced
- final matrix includes compact group creation metadata
- timeline/logs show the new path-group creation operations and do not show old
  selector validation or old exact path-group validation as required production
  stages

A regression includes:

- missing final feature matrix
- missing candidate snapshot
- old exact-selector-only group kind in the new production path
- production dependency on selector validation or old exact path-group validation
- generated groups without bounded frontiers
- unexpected DCP reopen/reload introduced solely for path-group creation
- benchmark success achieved only by deleting or bypassing failing checks

For real benchmark runs in this workspace, follow `AGENTS.md`: request
outside-sandbox execution when Vivado or Java/RapidWright must start. If real
tools or DCPs are unavailable, report the environment blocker and still run the
focused unit/schema checks that do not require them.

## Handling Failures

Do not delete failing tests, checks, or benchmark validations merely to make the
run pass.

Rewrite a check only when:

- it asserts old behavior that has intentionally changed
- the new intended behavior is documented in this prompt or `context.md`
- the rewritten check gives equivalent or better coverage
- the final summary explains why the rewrite was correct

Remove a check only when:

- it is obsolete
- it no longer corresponds to a valid requirement
- replacement coverage exists where appropriate
- the final summary explains why removal was correct

Benchmark failures must be investigated. Do not ignore failures that affect the
new path-group artifact, snapshot, matrix, or benchmark-summary behavior.

## Completion Criteria

Finish only when:

- `extract_feature_evidence` uses the new hourglass path-group creation flow
- discovery remains non-mutating: no temporary `set_false_path`, no active
  discovery-time `group_path`, and no DCP reopen introduced for path-group
  creation
- new group creation artifacts are written and included in contract summaries
- `candidate_path_group_snapshot.json` carries the new predicate and metadata
  contract
- final feature matrix projection includes compact, useful group creation
  metadata
- downstream enrichment, blockers, cross-group context, evidence flags, and
  final matrix generation still run
- old selector validation and old exact path-group validation are not required
  production stages in the new path
- focused schema/projection/extraction-flow tests pass
- a one-DCP feature extraction benchmark smoke has passed, or a real-tool
  environment blocker is clearly documented with all non-real-tool checks run
- output artifacts, logs, and timeline were inspected for correctness
- no known prompt-related regression remains unexplained
- no stale TODOs remain in implemented code paths
- the final response summarizes what changed, how it was verified, what
  external docs or sources were used, and what remains intentionally deferred
