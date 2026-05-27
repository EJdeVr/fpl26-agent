Prompt 6

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work
## Objective

Implement generated Tcl rendering and cheap Vivado object-resolution checks for
the new hourglass path-group predicates.

This prompt corresponds to Seam 6 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

The goal is to replace the old exact `group_path -from ... -to ...` renderer for
the new path-group creation path with a renderer that supports:

- normal hourglass groups: `-from` launch frontier, `-through` central
  signature, `-to` capture frontier
- multiple homogeneous central signatures by repeated same-name `group_path`
  calls
- rare no-through fallback groups using exact seed boundaries only
- cheap object resolution and structural sanity checks

Do not implement RapidWright frontier discovery in this prompt. Do not perform
the old expensive per-group `report_timing -group` production validation for the
new path-group creation path.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 6 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for generated Tcl shape, normal and no-through group forms,
    software masking constraints, metadata, and sanity checks.
- `docs/feature_extraction_reimplementation/prompts/prompt_1_path_group_data_model.md`
  - Predicate data model, group kinds, width checks, duplicate helper, and
    stable predicate identity contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_2_seed_pool_legal_boundary_export.md`
  - Fixed seed-pool and legal timing-boundary export contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_3_software_masking_seed_selection.md`
  - Covered-path semantics and first-uncovered seed selection.
- `docs/feature_extraction_reimplementation/prompts/prompt_4_central_signature_selection.md`
  - Central signature type/count contracts, homogeneous signature sets, widened
    signature metadata, and no-through fallback.
- `docs/feature_extraction_reimplementation/prompts/prompt_5_seed_only_hourglass_benchmark.md`
  - Seed-only integration point and first end-to-end benchmark contract.
- `src/fpl26_agent/features/path_group_creation.py`
  - New predicate objects and pure helpers from earlier prompts.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Current exact renderer and validation path. This is the likely Python owner
    for the new renderer and parser for cheap resolution records.
- `tcl/feature_extraction.tcl`
  - Current Tcl validation helpers. Add a cheap object-resolution entry point
    for the new path-group predicates here if the Python validation path calls
    into Tcl.
- `src/fpl26_agent/features/extraction.py`
  - Integration point where seed-only predicates from Prompt 5 are currently
    passed through generated Tcl/resolution artifacts.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Lightweight benchmark entry point and opt-in diagnostic flags.
- Focused unit tests that already cover `vivado_path_groups.py`, feature
  extraction limits, timing path exports, or prompt-specific path group helpers.

If Prompts 1 through 5 have not been implemented yet, stop and report that this
prompt is blocked by the prompt sequence. Do not quietly implement those earlier
seams inside Prompt 6.

Do not inspect broad historical docs, unrelated Java enrichment, runtime physopt
actions, or DCP loading code unless a focused failure proves it is necessary.

## Context From The Final Design

The final path-group creation algorithm creates up to five Vivado path groups
representing the most critical local timing neighborhoods. Normal groups are
hourglass predicates:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

Normal generated Tcl has all three constraints:

```tcl
group_path -name PG_AUTO_i \
  -from    $launch_frontier_i \
  -through $central_signature_i \
  -to      $capture_frontier_i
```

Multiple central signatures use repeated `group_path` calls with the same group
name. These are OR-like:

```text
paths through sig0 OR sig1 OR sig2
```

They are not an ordered AND-chain. Signature sets must be homogeneous: all nets
or all pins. Do not silently mix net and pin signatures in one generated
`THROUGH` collection.

There is one rare fallback. If no meaningful `-through` object can be resolved
from the seed path, emit an exact seed-boundary group:

```tcl
group_path -name PG_AUTO_i \
  -from $seed_sp \
  -to   $seed_ep
```

and mark:

```text
no_through_fallback = true
group_kind = exact_seed_boundary
central_signature_count = 0
```

All normal groups use `-from/-through/-to`. Only `no_through_fallback` groups may
omit `-through`. No group may omit `-from` or `-to`.

The discovery loop must not mutate Vivado timing constraints:

- do not use temporary `set_false_path`
- do not create active `group_path` objects during seed discovery
- do not reopen DCPs for this work

This prompt may create/source finalized generated `group_path` commands after
predicate construction only to prove that emitted objects resolve and the path
group object exists.

## Generated Tcl Contract

Render each finalized predicate into deterministic Tcl using structured Vivado
collections.

For a normal group with net signatures:

```tcl
set PG_AUTO_0_FROM [get_pins -quiet {
  <launch frontier pins>
}]

set PG_AUTO_0_TO [get_pins -quiet {
  <capture frontier pins>
}]

set PG_AUTO_0_THROUGH [get_nets -quiet {
  <central net signature 0>
}]

group_path -name PG_AUTO_0 \
  -from    $PG_AUTO_0_FROM \
  -through $PG_AUTO_0_THROUGH \
  -to      $PG_AUTO_0_TO
```

For multiple central signatures:

```tcl
set PG_AUTO_0_THROUGH [get_nets -quiet {
  <central net signature 0>
  <central net signature 1>
  <central net signature 2>
}]

foreach sig $PG_AUTO_0_THROUGH {
  group_path -name PG_AUTO_0 \
    -from    $PG_AUTO_0_FROM \
    -through $sig \
    -to      $PG_AUTO_0_TO
}
```

Use `get_pins` instead of `get_nets` when the central signature set contains
pins:

```tcl
set PG_AUTO_1_THROUGH [get_pins -quiet {
  <central pin signature 0>
}]
```

For a `no_through_fallback` group:

```tcl
set PG_AUTO_0_FROM [get_pins -quiet {
  <seed startpoint pin>
}]

set PG_AUTO_0_TO [get_pins -quiet {
  <seed endpoint pin>
}]

group_path -name PG_AUTO_0 \
  -from $PG_AUTO_0_FROM \
  -to   $PG_AUTO_0_TO
```

Use existing Tcl escaping/list helpers where available, such as `tcl_word` and
`tcl_list_word`; do not hand-roll fragile string interpolation for Vivado object
names. Object names containing brackets, slashes, or other Tcl-sensitive
characters must remain safe.

## Cheap Resolution Contract

Production validation for the new path-group creation path must be cheap and
structural. It should verify:

```text
launch frontier is non-empty
capture frontier is non-empty
central signature set is non-empty unless no_through_fallback is true
all emitted FROM objects resolve non-empty
all emitted TO objects resolve non-empty
every emitted THROUGH object resolves for normal groups
|launch_frontier| * |capture_frontier| <= MAX_GROUP_WIDTH
the group is not an exact duplicate of a previous group
group name appears in get_path_groups after finalized group creation
```

For `no_through_fallback` groups, check only `FROM`, `TO`, width, duplicate
identity, and `get_path_groups`.

An exact duplicate has the same:

```text
seed startpoint
seed endpoint
central signature set
launch frontier
capture frontier
```

Overlap is allowed. Same-region groups are allowed. Only exact duplicates are
rejected.

Do not require any of these commands in the new production validation path:

```tcl
report_timing -group PG_AUTO_i
get_timing_paths -group PG_AUTO_i -max_paths ...
set_false_path ...
```

The old exact-selector validation may remain only if still needed by the
existing default flow before the cleanup prompt. For the new hourglass
path-group path, do not use expensive timing validation or timing-exception
cleanup semantics.

## Implementation Guidance

Keep changes narrowly scoped to generated path-group Tcl and cheap resolution.
Likely work:

1. Add or update Python rendering functions in
   `src/fpl26_agent/features/vivado_path_groups.py` to accept the new predicate
   objects from `path_group_creation.py`.
2. Render normal predicates with `FROM`, `TO`, and homogeneous `THROUGH`
   collections.
3. Render one `group_path` command per central signature when the signature set
   has two or three objects, all using the same group name.
4. Render `no_through_fallback` predicates with exact seed-boundary `FROM/TO`
   and no `THROUGH`.
5. Reject invalid predicate shapes before Tcl execution:
   - empty launch/capture frontier
   - empty central signature set for normal groups
   - mixed net/pin central signature set
   - `group_width > MAX_GROUP_WIDTH`
   - exact duplicate predicate
6. Add a cheap Vivado Tcl resolution command in `tcl/feature_extraction.tcl` if
   needed. It should resolve collections, create finalized path groups, check
   exact group-name presence, and emit structured records. It must not call
   `report_timing -group` or per-group `get_timing_paths -group`.
7. Parse the cheap resolution records in Python and attach the result to the
   seed-only path-group snapshot/artifact from Prompt 5.
8. Add concise diagnostics for failure reasons, including which collection was
   empty and which group failed duplicate/width checks.

Keep existing contracts intact. Do not touch DCP loading, Vivado session startup,
RapidWright enrichment, physopt actions, or controller-loop behavior beyond the
minimum needed to route the new seed-only path-group snapshot through cheap
resolution.

If the repository still has an old exact validation artifact name such as
`generated_group_path_tcl`, either preserve it as a compatibility field for
existing consumers or add the new hourglass Tcl field alongside it. Do not break
downstream consumers without updating the focused checks that prove the new
contract.

## External Documentation

Internet usage is allowed. Do not rely on memory for vendor tool semantics.
Before implementing or changing Tcl behavior that depends on Vivado semantics,
verify the exact behavior from official AMD/Xilinx documentation or local API
references as needed, especially:

- `group_path` syntax and same-name repeated group behavior
- `get_pins -quiet` and `get_nets -quiet` collection behavior
- `get_path_groups` lookup behavior
- whether any candidate Tcl command has side effects beyond finalized group
  creation

Record any external documentation used in the final response.

## Tests

Add focused unit tests rather than broad suite runs. Cover at least:

- Tcl generation for one net central signature
- Tcl generation for three net central signatures with repeated same-name
  `group_path` calls
- Tcl generation for pin central signatures using `get_pins`
- no-through fallback Tcl that omits `-through`
- rejection of mixed net/pin signature sets
- rejection of normal groups with an empty central signature set
- rejection of empty launch or capture frontiers
- duplicate predicate rejection
- width-cap rejection
- generated Tcl for the new path does not contain `set_false_path`,
  `report_timing -group`, or per-group `get_timing_paths -group`

If you add a Tcl structured-record parser for cheap resolution, include parser
tests for:

- successful resolution
- empty `FROM`
- empty `TO`
- empty `THROUGH` for a normal group
- no-through fallback success
- exact duplicate or preexisting-group failure if represented by the Tcl layer

Do not delete failing tests merely to make the run pass. Rewrite a test only
when it asserts intentionally replaced exact-selector behavior, the new intended
behavior is documented, and the rewritten test gives equivalent or better
coverage. Remove a check only when it is obsolete and replacement coverage
exists.

## Lightweight Benchmark Verification

Run a small real feature extraction benchmark after the implementation. Use
`vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`; do not run the full
benchmark portfolio.

Use the existing benchmark flags from earlier prompts. If the exact flag names
have changed, inspect `tools/feature_extraction/feature_extraction_benchmark.py`
and use the current equivalents. The intended mode is:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir tools\feature_extraction\outputs\prompt_6_generated_tcl `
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
  --exercise-generated-path-group-resolution
```

If `--exercise-generated-path-group-resolution` does not exist yet, add a
prompt-specific opt-in flag for this seam rather than making the default
feature-extraction path change globally.

For real benchmark runs in this workspace, request outside-sandbox execution so
Vivado and Java/RapidWright can start.

Inspect the benchmark artifacts and logs. Success requires:

- seed-only hourglass path groups are still created from the fixed seed pool
- generated Tcl uses `-through` for normal groups
- multi-signature groups use repeated same-name `group_path` calls
- no-through fallback groups, if any, omit only `-through`
- cheap resolution records show non-empty `FROM`, `TO`, and normal `THROUGH`
  collections
- `get_path_groups` confirms finalized group-name presence
- no new-path validation record uses `set_false_path`, required
  `report_timing -group`, or per-group `get_timing_paths -group`
- no prompt-related regression appears in the timeline or feature artifacts

If the benchmark fails, investigate and fix prompt-related failures. Do not
ignore failures in generated Tcl, object resolution, artifact parsing, or
software-mask interaction.

## Out Of Scope

Do not implement these in Prompt 6:

- RapidWright launch/capture frontier discovery
- admission of non-seed frontiers under `MAX_GROUP_WIDTH`
- predicate-based representative path remapping
- cross-group overlap/statistics changes
- controller-loop cleanup
- removal of old exact selector config fields
- physopt recipe selection or execution
- DCP open/reopen/session lifecycle changes

Those belong to later prompts. Keep this prompt focused on rendering finalized
predicates and proving that Vivado resolves the emitted objects cheaply.

## Completion Criteria

You may finish only after:

- the new generated Tcl renderer supports normal, multi-signature, pin-signature,
  and no-through fallback predicates
- cheap resolution validates the required object collections without expensive
  per-group timing validation
- changes are limited to files required for this prompt
- relevant context from `context.md` has been respected
- any Vivado/API behavior used by the implementation has been verified from
  local or official documentation when needed
- focused tests for this seam pass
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
to path-group creation and generated group validation. Do not touch DCP loading
or anything else unrelated to this seam.

Editing the feature extraction benchmark is allowed to test this behavior or add
focused log information as long as it does not break other benchmark
functionality.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction_reimplementation/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction_reimplementation/implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction_reimplementation/path_group_implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction_reimplementation/prompts

Use the current prompt, the implementation plan, the implementation deviations file, and the neighboring prompts together to determine the correct scope. However, do not use ambiguity as a reason to skip required work. Resolve reasonable ambiguities using the existing architecture, tests, benchmarks, implementation intent, and your engineering judgment.

You may edit the feature extraction benchmark in any way you reasonably determine is necessary to support the current implementation. This includes adding extra log data, generating additional artifacts, fixing benchmark bugs, improving diagnostic output, or making the benchmark compatible with the new implementation changes. Benchmark edits should support verification and debugging; they should not hide failures, weaken correctness checks, or make incomplete implementations appear valid.

You may not stop until you are confident that everything that should be implemented up to this point is fully implemented. Do not allow uncertain, partial, placeholder, or “maybe later” implementations to propagate forward unless there is explicit evidence that the work is intentionally assigned to a specific later seam.

Feature extraction benchmark logs, artifacts, and test results must provide strong evidence that the current implementation is correct, complete, and functioning as intended. The implementation must not be considered complete if benchmark outputs contain suspicious or clearly invalid behavior, including but not limited to:

- Values that always appear to be zero without a valid explanation.
- Metrics, fields, or extraction paths that are only partially implemented.
- Edge cases or unresolved cases being collected into buckets and then ignored.
- Placeholder logic that makes benchmarks appear to pass without proving correctness.
- Silent failures, swallowed exceptions, or default values masking missing functionality.
- Artifacts that do not clearly demonstrate that the implementation works end-to-end.

Do not treat “we collected the unresolved cases” as completion. Any unresolved cases must either be properly handled, explicitly justified as out of scope with evidence from the implementation plan, neighboring prompts, or documented deviations, or converted into actionable failures/tests so they cannot be silently ignored.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.