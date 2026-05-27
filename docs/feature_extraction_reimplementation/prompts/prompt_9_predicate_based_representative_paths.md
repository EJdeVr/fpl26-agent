Prompt 9

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

## Objective

Update downstream feature extraction to understand the new hourglass path-group
predicate when selecting representative Vivado paths and building RapidWright
mapping/enrichment evidence.

This prompt corresponds to Seam 9 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

The old downstream path assumes exact selectors:

```text
one timing startpoint
one or more timing endpoints
no -through anchor
one first_data_source_pin
group_kind = exact_startpoint_to_endpoint
```

The new path-group creation code produces predicates:

```text
launch_frontier
capture_frontier
central_signature_type
central_signature_names
no_through_fallback
group_kind = hourglass_path_group or exact_seed_boundary
```

This prompt should make representative path matching, RapidWright mapping
payload construction, cross-group overlap, and Java enrichment accept the new
predicate shape while preserving existing route, geometry, fanout, blocker, and
route-pressure evidence as much as possible.

Do not implement final feature-matrix compaction, controller-loop integration,
old exact-selector cleanup, or physopt behavior in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, test maintenance
    policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 9 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for path-group meaning, covered-path matching, no-through
    fallback, generated group metadata, and no-hidden-diagnosis constraints.
- `docs/feature_extraction_reimplementation/prompts/prompt_1_path_group_data_model.md`
  - New predicate model, group kind constants, coverage helper, stable identity,
    and serialization contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_2_seed_pool_legal_boundary_export.md`
  - Seed-pool path record fields and legal boundary sets.
- `docs/feature_extraction_reimplementation/prompts/prompt_3_software_masking_seed_selection.md`
  - Covered-path semantics.
- `docs/feature_extraction_reimplementation/prompts/prompt_6_generated_tcl_cheap_resolution.md`
  - Generated Tcl and cheap resolution metadata expected on finalized groups.
- `docs/feature_extraction_reimplementation/prompts/prompt_8_candidate_validation_frontier_admission.md`
  - Final admitted predicate shape, width metadata, and retry metadata.
- `src/fpl26_agent/features/path_group_creation.py`
  - New predicate objects and matching helpers from earlier prompts.
- `src/fpl26_agent/features/rapidwright_mapping.py`
  - Current representative path matching and RapidWright mapping payload
    construction. Look for exact-selector assumptions and required object
    preservation.
- `src/fpl26_agent/features/cross_group.py`
  - Current overlap evidence. Look for single `first_data_source_pin` and exact
    group-kind assumptions.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
  - Java mapping/enrichment input parser and current exact group-kind rejection.
- `src/fpl26_agent/features/contracts.py`
  - Existing exact selector contract. Keep exact selector compatibility unless a
    small compatibility extension is required for the new predicate path.
- `src/fpl26_agent/features/candidate_groups.py`
  - Existing exact candidate-group snapshot builder, mainly as a compatibility
    reference.
- `src/fpl26_agent/features/extraction.py`
  - Integration point where the new snapshot is handed to mapping, enrichment,
    cross-group context, and final artifacts.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Benchmark entry point and opt-in diagnostic flags.
- Focused unit tests for RapidWright mapping, cross-group context, Java worker
  source/contract checks, and feature snapshot pipeline behavior.

If Prompts 1 through 8 have not been implemented yet, stop and report that this
prompt is blocked by the prompt sequence. Do not quietly implement those earlier
seams inside Prompt 9.

Do not inspect broad historical docs, unrelated runtime actions, DCP loading, or
old exact-selector cleanup areas unless a focused failure requires it.

## Context From The Final Design

The final path-group abstraction is:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

Normal groups use `-from/-through/-to`. Multiple central signatures are repeated
same-name `group_path` calls and have OR semantics:

```text
paths through sig0 OR sig1 OR sig2
```

No-through fallback groups are rare exact seed-boundary groups:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
central_signature_count = 0
central_signature_type = none
central_signature_names = ()
```

Do not infer optimization causes in this prompt. The mapping/enrichment path may
record measured features, route observations, fanout, geometry, blockers, and
overlap. It must not add guessed labels such as `routing_dominated`,
`logic_dominated`, `congestion_group`, or similar diagnosis as part of
path-group construction.

## Representative Path Matching Contract

Replace exact-selector representative path matching for the new predicate path.

A Vivado timing path matches a normal hourglass predicate if:

```text
path.STARTPOINT_PIN is in predicate.launch_frontier
path.ENDPOINT_PIN is in predicate.capture_frontier
path contains any object in predicate.central_signature_names
```

For the central signature check:

```text
central_signature_type = net:
  path ordered nets / path_nets contain the central net

central_signature_type = pin:
  path ordered pins / path_pins contain the central pin
```

The current design does not use cell signatures. If a future fallback adds cell
signatures, matching would use path cells, but do not introduce that here unless
it already exists from earlier prompts.

A Vivado timing path matches a `no_through_fallback` predicate if:

```text
path.STARTPOINT_PIN is in predicate.launch_frontier
path.ENDPOINT_PIN is in predicate.capture_frontier
```

Short-circuit matching:

```text
check startpoint membership first
check endpoint membership second
check central path objects only if both sides match
```

Every generated group should have at least its seed path available as a
representative path. If no representative path matches a generated group, treat
that as a prompt-related error unless the artifact explicitly records an
environment or upstream export blocker.

Keep exact-selector matching available for the old path if it is still used
before the cleanup prompt. Do not break `exact_startpoint_to_endpoint` snapshots
unless this prompt also updates all focused callers and tests.

## RapidWright Mapping Payload Contract

The Python mapping payload must preserve the objects that define the new
predicate.

For every new predicate group, include at least:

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
representative_path_count
matching_path_count
ordered_pins
ordered_cells
ordered_nets
route_branch_observations
vivado_path_evidence_limits
mapping_payload_limits
```

Object preservation rules:

- `ordered_pins` must preserve all launch frontier pins.
- `ordered_pins` must preserve all capture frontier pins.
- `ordered_pins` must preserve central signatures when
  `central_signature_type = pin`.
- `ordered_nets` must preserve central signatures when
  `central_signature_type = net`.
- `ordered_nets` should still include routed nets from representative paths and
  selected route branch observations.
- `ordered_cells` should include cells implied by preserved pins where the local
  helper can derive them, plus representative-path cells.
- Payload caps must fail clearly if they are too small to preserve
  predicate-critical objects.

For no-through fallback groups, preserve launch/capture frontiers and omit
central signatures cleanly.

Existing evidence outputs should remain stable where possible:

```text
geometry
route branch details
fanout hot nets
route pressure
blocker evidence
mapping payload limits
unresolved object diagnostics
```

If a legacy field such as `first_data_source_pin` must remain in a payload for
compatibility before cleanup, document it as a compatibility representative and
do not use it as the semantic definition of the group. The semantic definition
must be the predicate fields above.

## Cross-Group Context Contract

Update cross-group context so it no longer assumes one
`first_data_source_pin`.

Overlap evidence should be based on:

```text
launch frontier objects
capture frontier objects
central signature objects
route nets
route PIPs
route tiles
Vivado congestion area overlap, if available
RapidWright pressure region overlap, if available
```

Keep existing output fields stable where reasonable, but add or rename
diagnostics only when needed to make the new meaning truthful. If a previous
relationship reason such as `shared_first_data_source_pin` is no longer
truthful for hourglass groups, replace it with a predicate-aware reason such as
shared launch/capture/signature object, or keep it only for legacy exact groups.

Cross-group overlap must allow:

- same physical region
- same hierarchy
- shared cones
- partial overlap
- multiple generated groups from the same bad timing area

Only exact duplicate groups are rejected by earlier path-group creation logic.
Prompt 9 should not force artificial diversity.

## Java Enrichment Contract

Update `CandidateGroupFeatureService.java` so the worker accepts the new group
predicate shape.

The Java worker should accept:

```text
group_kind = hourglass_path_group
group_kind = exact_seed_boundary
```

while retaining support for the old:

```text
group_kind = exact_startpoint_to_endpoint
```

until the cleanup prompt removes unused exact-selector code.

For new groups, consume predicate fields needed for mapping/enrichment:

```text
launch_frontier
capture_frontier
central_signature_type
central_signature_names
no_through_fallback
ordered_pins
ordered_cells
ordered_nets
route_branch_observations
representative_path_count
```

Do not reject non-empty central signatures. Do not require
`through_data_pins` to be empty for new hourglass groups. Prefer a new predicate
parser or compatibility adapter over forcing hourglass groups through the old
`CandidatePathSelector` exact-startpoint schema.

Keep output shape stable where possible. When adding fields, keep them compact
and schema-versioned through the existing report schema if needed. Do not remove
existing route, geometry, fanout, pressure, or blocker fields unless a focused
test proves the old field is obsolete and replacement coverage exists.

## Implementation Guidance

Keep changes scoped to predicate-aware matching and enrichment input
compatibility.

Likely work:

1. Add or reuse a predicate normalization helper in
   `src/fpl26_agent/features/path_group_creation.py`.
2. Update `rapidwright_mapping.py` to:
   - accept new predicate groups
   - match representative paths by launch/capture/signature
   - preserve predicate-critical pins/nets in capped payloads
   - keep old exact selector matching if still used
3. Update Python validation of RapidWright mapping reports so new predicate
   groups are accepted and still checked against the snapshot.
4. Update `cross_group.py` to build group evidence from predicate fields plus
   existing enrichment/route evidence rather than one `first_data_source_pin`.
5. Update `CandidateGroupFeatureService.java` parsing and validation to accept
   new group kinds and predicate fields.
6. Add compact diagnostics for representative matching:
   - matching path count
   - representative path count
   - central signature match counts
   - no-through fallback match mode
   - payload cap preservation failures
7. Add a benchmark opt-in path or extend the existing prompt-specific path so
   admitted hourglass groups flow through mapping, Java enrichment, and
   cross-group context.

Do not rewrite the whole feature extraction pipeline in this prompt. Prompt 10
owns final feature snapshot/artifact integration. Prompt 12 owns deleting old
unused exact-selector code and config.

## External Documentation

Internet usage is allowed. Do not rely on memory for external API/tool behavior.
Use local API references, official AMD/Xilinx documentation, RapidWright source
references, or other authoritative sources if this prompt needs to verify:

- Vivado timing path object fields available in the seed pool export
- RapidWright object resolution or expected Java worker payload behavior
- benchmark command-line behavior or artifact conventions

Record any external documentation or source references used in the final
response.

## Tests

Add focused tests for this prompt. Do not run the full test suite unless a local
change clearly requires it.

Python representative matching tests should cover:

- normal hourglass path matches launch frontier, capture frontier, and net
  signature
- normal hourglass path matches launch frontier, capture frontier, and pin
  signature
- path with matching launch/capture but missing central signature does not match
  a normal hourglass group
- no-through fallback matches by launch/capture only
- startpoint mismatch short-circuits false
- endpoint mismatch short-circuits false
- multiple central signatures use OR matching
- representative paths are sorted by existing rank semantics after matching
- no representative paths for a generated group is an error

Payload tests should cover:

- launch frontier pins are preserved under caps
- capture frontier pins are preserved under caps
- net central signatures are preserved in `ordered_nets`
- pin central signatures are preserved in `ordered_pins`
- payload caps fail clearly if too small for predicate-critical objects
- route branch observations still come from selected representative paths
- old exact selector payloads still work if the old path remains active

Cross-group tests should cover:

- overlap through shared launch frontier object
- overlap through shared capture frontier object
- overlap through shared central signature
- overlap through shared route nets still works
- overlapping same-region groups are allowed
- no-through fallback groups do not require central signatures
- legacy exact groups still work if still active

Java worker tests or source-contract tests should cover:

- `CandidateGroupFeatureService` accepts `hourglass_path_group`
- `CandidateGroupFeatureService` accepts `exact_seed_boundary`
- old `exact_startpoint_to_endpoint` still works if retained
- hourglass groups with non-empty central signatures are not rejected as
  `through_data_pins` violations
- required predicate fields are validated
- output still includes representative path count and core mapping diagnostics

Do not delete failing tests merely to make the run pass. Rewrite a check only
when it asserts behavior intentionally replaced by this prompt, the new intended
behavior is documented, and the rewritten check provides equivalent or better
coverage.

## Lightweight Benchmark Verification

Run a small real feature extraction benchmark after predicate-aware mapping is
wired. Use `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`; do not run the
full benchmark portfolio.

Use the existing benchmark flags from earlier prompts. If exact flag names have
changed, inspect `tools/feature_extraction/feature_extraction_benchmark.py` and
use the current equivalents. The intended mode is:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir tools\feature_extraction\outputs\prompt_9_predicate_mapping `
  --max-paths 50 `
  --nworst 3 `
  --top-k-candidate-groups 3 `
  --selector-validation-max-paths 10 `
  --selector-validation-nworst 10 `
  --path-group-validation-max-paths 10 `
  --path-group-validation-nworst 10 `
  --timing-path-branch-pair-scan-limit 64 `
  --timing-path-segment-fallback-limit 8 `
  --exercise-path-group-seed-pool-export `
  --exercise-path-group-software-masking `
  --exercise-path-group-central-signature-selection `
  --exercise-seed-only-hourglass-path-groups `
  --exercise-generated-path-group-resolution `
  --exercise-rapidwright-frontier-discovery `
  --exercise-path-group-frontier-admission `
  --exercise-predicate-based-representative-paths
```

If `--exercise-predicate-based-representative-paths` does not exist yet, add a
prompt-specific opt-in flag rather than changing the default feature-extraction
path globally.

For real benchmark runs in this workspace, request outside-sandbox execution so
Vivado and Java/RapidWright can start.

Inspect the benchmark artifacts and logs. Success requires:

- admitted hourglass groups flow into RapidWright mapping payload construction
- representative paths match by launch/capture/signature for normal groups
- no-through fallback groups match by launch/capture only
- mapping payloads preserve launch frontier, capture frontier, and central
  signature objects
- Java enrichment accepts new group kinds and returns mapping/enrichment reports
- cross-group context is produced without assuming exactly one
  `first_data_source_pin`
- route, geometry, fanout, blocker, and pressure evidence remain present where
  they were available before
- no temporary `set_false_path`, discovery-time `group_path`, DCP reload, or
  per-candidate Vivado timing validation was introduced

If the small DCP has only width-1/no-through groups, the prompt can still be
proven if the predicate-aware path executes, matching semantics are visible in
artifacts, and Java/cross-group consumers accept the new fields. Prefer also
trying the other small DCP if the first one does not exercise normal central
signature matching.

## Out Of Scope

Do not implement these in Prompt 9:

- new seed-pool export behavior
- RapidWright frontier traversal changes
- candidate admission policy changes
- generated Tcl renderer redesign
- final feature matrix projection cleanup
- controller-loop integration
- deletion of old exact-selector code/config
- physopt recipe selection or execution
- DCP loading, reopening, or session lifecycle changes

Those belong to other prompts. Keep this prompt focused on making downstream
representative path selection, mapping payloads, cross-group context, and Java
enrichment understand the new predicate.

## Completion Criteria

You may finish only after:

- representative path matching supports normal hourglass and no-through
  fallback groups
- mapping payload construction preserves predicate-critical objects
- mapping report validation accepts new predicate groups
- cross-group context no longer depends on one `first_data_source_pin` for new
  groups
- Java enrichment accepts `hourglass_path_group` and `exact_seed_boundary`
  inputs
- old exact selector behavior remains working if still active
- focused tests for this prompt pass
- changes are limited to files required for this prompt
- relevant context from `context.md` has been respected
- any external API/tool behavior used by the implementation has been verified
  from local or authoritative documentation when needed
- the lightweight feature extraction benchmark mode passes on a small DCP, or an
  environment blocker is clearly documented
- artifacts/logs have been inspected for the invariants above
- no known prompt-related regressions remain unexplained
- no stale TODOs remain in implemented code paths
- the final response summarizes what changed, how it was verified, what
  documentation sources were used, and what remains intentionally deferred

IMPORTANT: Code changes should stay as small as possible while maintaining a
clean and modular structure. Avoid enormous log dumps, noisy diagnostics, and
convoluted paths.

IMPORTANT: Do not bypass established repository contracts. Keep the work limited
to predicate-aware representative paths, mapping payloads, cross-group context,
and Java enrichment input compatibility. Do not touch DCP loading or anything
else unrelated to this prompt.

Editing the feature extraction benchmark is allowed to test this behavior or add
focused log information as long as it does not break other benchmark
functionality.
