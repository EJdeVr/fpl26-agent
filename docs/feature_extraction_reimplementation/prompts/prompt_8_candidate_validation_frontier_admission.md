Prompt 8

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work
## Objective

Connect RapidWright frontier discovery to Python candidate validation and final
frontier admission.

This prompt corresponds to Seam 8 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

The goal is to turn raw launch/capture candidates from the RapidWright
frontier-discovery RPC into finalized bounded path-group predicates:

```text
launch_frontier  = { seed_sp } + admitted launch candidates
capture_frontier = { seed_ep } + admitted capture candidates
group_width      = |launch_frontier| * |capture_frontier|
```

This prompt should establish:

- validation of RapidWright-discovered non-seed candidates
- deterministic merged launch/capture candidate ordering
- admission under `MAX_GROUP_WIDTH`
- seed boundaries always retained
- skipped oversized candidates do not reject the whole group
- the one controlled three-signature retry when the first admitted group remains
  width 1
- metadata and benchmark artifacts showing admitted/rejected candidate behavior

Do not implement downstream representative-path remapping, cross-group overlap
changes, Java enrichment changes, old exact-selector cleanup, or physopt
behavior in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, test maintenance
    policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 8 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for candidate validation, merged admission order,
    `MAX_GROUP_WIDTH`, retry behavior, metadata, and sanity checks.
- `docs/feature_extraction_reimplementation/prompts/prompt_1_path_group_data_model.md`
  - Predicate data model, group identity, coverage helper, duplicate checks, and
    width helpers.
- `docs/feature_extraction_reimplementation/prompts/prompt_2_seed_pool_legal_boundary_export.md`
  - Legal startpoint/endpoint set export contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_3_software_masking_seed_selection.md`
  - Software masking and first-uncovered seed selection.
- `docs/feature_extraction_reimplementation/prompts/prompt_4_central_signature_selection.md`
  - Default and widened central signature selection, homogeneous signature
    sets, retry metadata, and no-through fallback.
- `docs/feature_extraction_reimplementation/prompts/prompt_5_seed_only_hourglass_benchmark.md`
  - Seed-only integration point that this prompt expands.
- `docs/feature_extraction_reimplementation/prompts/prompt_6_generated_tcl_cheap_resolution.md`
  - Cheap Vivado object-resolution proof and generated Tcl contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_7_rapidwright_frontier_discovery_rpc.md`
  - Raw RapidWright discovery request/response contract.
- `src/fpl26_agent/features/path_group_creation.py`
  - Expected owner for pure admission logic and predicate construction.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Frontier-discovery client method from Prompt 7.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Cheap object-resolution helper from Prompt 6, if candidate resolution uses
    the existing generated-group proof path.
- `src/fpl26_agent/features/extraction.py`
  - Integration point for replacing seed-only frontiers with admitted frontiers
    in the prompt-specific feature extraction path.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Benchmark entry point and opt-in diagnostic flags.
- Focused unit tests for `path_group_creation.py`, worker-client validation, and
  feature-extraction benchmark artifacts.

If Prompts 1 through 7 have not been implemented yet, stop and report that this
prompt is blocked by the prompt sequence. Do not quietly implement those earlier
seams inside Prompt 8.

Do not inspect broad historical docs, unrelated runtime actions, controller-loop
code, or old exact-selector cleanup areas unless a focused failure requires it.

## Context From The Final Design

The final path-group creation algorithm creates up to five Vivado path groups
representing the most critical local timing neighborhoods. Normal groups are:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

The frontiers are not arbitrary internal cutoff nodes. They are legal timing
boundaries discovered through structural RapidWright connectivity and confirmed
against Vivado-exported legal boundary sets.

Core parameters:

```text
SEARCH_WORK_BUDGET = 2000 graph objects per direction
MAX_GROUP_WIDTH = 256 or 512
```

`SEARCH_WORK_BUDGET` is enforced by RapidWright discovery from Prompt 7.
`MAX_GROUP_WIDTH` is enforced by Python admission in this prompt:

```text
|launch_frontier| * |capture_frontier| <= MAX_GROUP_WIDTH
```

Do not add separate core knobs for launch frontier count, capture frontier
count, physical radius, hierarchy escape, traversal depth, or central-window
size.

No-through fallback groups have no central signatures. They stay exact
seed-boundary groups and skip RapidWright discovery/admission:

```text
launch_frontier = { seed_sp }
capture_frontier = { seed_ep }
central_signature_count = 0
no_through_fallback = true
group_kind = exact_seed_boundary
```

## Candidate Validation Contract

Start every group from the seed boundaries:

```text
L = { seed_sp }
C = { seed_ep }
```

The seed startpoint and seed endpoint are authoritative because they came from
the Vivado seed path. Always retain them.

For every non-seed launch candidate, require:

```text
structural launch boundary
name in LEGAL_STARTPOINT_NAMES
Vivado object resolves
bounded witness to at least one central signature
```

For every non-seed capture candidate, require:

```text
structural capture boundary
name in LEGAL_ENDPOINT_NAMES
Vivado object resolves
bounded witness from at least one central signature
```

Use Prompt 7 fields for structural evidence:

```text
object_name
graph_hops
witness_signature
structural_boundary_kind
```

Launch candidates must have a launch-like structural boundary kind, such as:

```text
sequential_output
primary_input
```

Capture candidates must have a capture-like structural boundary kind, such as:

```text
sequential_input
primary_output
```

Do not admit any candidate with:

- missing or empty object name
- missing witness signature
- witness signature not in the current central signature set
- non-integer or negative graph hops
- side/kind mismatch
- absent legal-boundary membership
- unresolved Vivado object

Vivado object resolution must remain cheap. Prefer proof from the already
exported legal boundary sets plus the final cheap object-resolution path from
Prompt 6. If additional resolution is needed, perform bounded batch object
resolution, not per-candidate timing analysis. Do not run `report_timing` or
`get_timing_paths` for candidate validation.

Seed boundaries are kept even if a non-seed candidate on the same side is
rejected. A rejected candidate must not reject the whole group.

## Admission Contract

After validation, build one merged list of proven non-seed launch and capture
candidates.

Order the merged list by:

1. fewer graph hops to/from the central signature set
2. side, with launch before capture as the fixed tie-break
3. stable object-name order

One graph hop is one traversed edge in the RapidWright connectivity graph used
by Prompt 7. The same graph representation must be used for reverse and forward
discovery so this ordering remains deterministic.

Process the merged list once.

Adding one launch candidate costs:

```text
|C|
```

Adding one capture candidate costs:

```text
|L|
```

Admit a candidate only if the resulting width satisfies:

```text
|L| * |C| <= MAX_GROUP_WIDTH
```

If a candidate does not fit, skip it and continue to the next candidate. This is
not a group failure.

Final frontiers:

```text
launch_frontier = L
capture_frontier = C
group_width = |L| * |C|
```

The final group must pass these sanity checks before generated Tcl is written:

```text
launch frontier is non-empty
capture frontier is non-empty
central signature set is non-empty unless no_through_fallback is true
all non-seed launch objects are in LEGAL_STARTPOINT_NAMES
all non-seed capture objects are in LEGAL_ENDPOINT_NAMES
all emitted Tcl objects resolve
|launch_frontier| * |capture_frontier| <= MAX_GROUP_WIDTH
the group is not an exact duplicate of a previous group
```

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

## Controlled Retry Contract

After default central-signature discovery and admission:

```text
if group_width > 1:
    keep the group
```

If `group_width == 1`, retry discovery and admission once with the three-object
adjacent central signature set from Prompt 4:

```text
previous internal data object
middle internal data object
next internal data object
```

The widened set uses the same object kind as the default signature:

```text
default net -> adjacent internal data nets
default pin -> adjacent internal data pins
```

The maximum central signature count is 3. Do not widen to larger windows or mix
nets and pins.

The retry is a new discovery attempt. It receives a fresh reverse
`SEARCH_WORK_BUDGET` and a fresh forward `SEARCH_WORK_BUDGET` through the
Prompt 7 RPC.

If the widened retry still gives `group_width == 1`, keep the group as an
isolated seed-path group. This is acceptable evidence, not an algorithm failure.

Record whether the retry was used and whether it expanded the group.

## Metadata Contract

For each group, save or update metadata for:

```text
group name
seed slack
seed startpoint
seed endpoint
central signature type
central signature object names
central signature count
group kind
no_through_fallback flag
whether the three-signature retry was used
whether the retry expanded the group
launch frontier count
capture frontier count
group width
configured MAX_GROUP_WIDTH
configured SEARCH_WORK_BUDGET
seed pool size
seed pool nworst
seed pool covered by generated groups flag
reverse search budget exhausted flag
forward search budget exhausted flag
selected launch/capture object names
candidate validation counts by reason
candidate admission skipped counts by reason
raw Vivado timing properties for the seed path
```

Do not store inferred cause labels such as `routing_dominated` or
`logic_dominated` as part of path-group creation.

## Implementation Guidance

Keep the admission logic pure and testable where possible. Likely work:

1. Add data structures for discovered candidates and validation/admission
   results in `src/fpl26_agent/features/path_group_creation.py` or a focused
   sibling module if earlier prompts established one.
2. Add a pure validation function that accepts:
   - raw Prompt 7 launch/capture candidates
   - central signature set
   - seed startpoint/endpoint
   - legal startpoint/endpoint name sets
   - optional resolved-object set or cheap resolution result
3. Add a pure admission function that starts with `L={seed_sp}`, `C={seed_ep}`
   and applies the merged ordering/cost rules exactly.
4. Integrate this with the prompt-specific path-group builder from Prompt 5.
5. For normal groups, call the Prompt 7 RPC, validate candidates, admit
   candidates, then emit the Prompt 6 generated Tcl shape from the admitted
   predicate.
6. For no-through fallback groups, skip discovery/admission and retain exact
   seed-boundary frontiers.
7. Add controlled retry orchestration for default width-1 groups using the
   widened central signature set from Prompt 4.
8. Preserve software masking from Prompt 3 using the finalized predicate after
   admission.
9. Keep diagnostic artifacts compact: counts, reason summaries, and short
   samples are enough.

Do not thread RapidWright traversal internals into the admission code. Prompt 8
should consume the Prompt 7 response contract, not reach into Java details.

Do not silently fall back to broad `-from/-to` groups without `-through`. The
only through-less case is the explicit `no_through_fallback` exact seed-boundary
group.

## External Documentation

Internet usage is allowed. Do not rely on memory for external API/tool behavior.
Use local API references, official AMD/Xilinx documentation, RapidWright source
references, or other authoritative sources if this prompt needs to verify:

- Vivado object-resolution behavior used to prove candidates resolve
- RapidWright response fields introduced in Prompt 7
- benchmark command-line behavior or artifact conventions

Record any external documentation or source references used in the final
response.

## Tests

Add focused tests for this prompt. Do not run the full test suite unless a local
change clearly requires it.

Pure Python tests should cover:

- seed boundaries are always retained
- launch and capture candidates are validated against the correct legal set
- candidates with missing witness signatures are rejected
- candidates whose witness signature is outside the central signature set are
  rejected
- candidates with side/kind mismatch are rejected
- candidates with invalid hop counts are rejected
- merged admission order is deterministic:
  - fewer hops first
  - launch before capture for ties
  - stable object-name order for final ties
- launch candidate cost is `|C|`
- capture candidate cost is `|L|`
- candidates that exceed `MAX_GROUP_WIDTH` are skipped without rejecting the
  group
- width cap is enforced
- exact duplicate predicates are rejected
- same-region or overlapping but non-identical predicates are allowed
- no-through fallback skips discovery/admission and remains exact seed-boundary
- controlled retry is triggered only when default `group_width == 1`
- controlled retry receives fresh discovery results and fresh budget metadata
- if retry still gives width 1, the isolated group is kept

Integration-style tests with fake Prompt 7 responses should cover:

- admitted candidates appear in the generated predicate frontiers
- rejected candidates are represented in diagnostics
- finalized predicate remains compatible with Prompt 6 generated Tcl rendering
- software masking uses the finalized admitted predicate, not the seed-only
  predicate

Do not delete failing tests merely to make the run pass. Rewrite a check only
when it asserts behavior intentionally replaced by this prompt, the new intended
behavior is documented, and the rewritten check provides equivalent or better
coverage.

## Lightweight Benchmark Verification

Run a small real feature extraction benchmark after admission is wired. Use
`vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`; do not run the full
benchmark portfolio.

Use the existing benchmark flags from earlier prompts. If exact flag names have
changed, inspect `tools/feature_extraction/feature_extraction_benchmark.py` and
use the current equivalents. The intended mode is:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir tools\feature_extraction\outputs\prompt_8_frontier_admission `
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
  --exercise-path-group-frontier-admission
```

If `--exercise-path-group-frontier-admission` does not exist yet, add a
prompt-specific opt-in flag rather than changing the default feature-extraction
path globally.

For real benchmark runs in this workspace, request outside-sandbox execution so
Vivado and Java/RapidWright can start.

Inspect the benchmark artifacts and logs. Success requires:

- Prompt 7 raw discovery is called for normal groups
- no-through fallback groups skip discovery/admission
- final path-group predicates use admitted launch/capture frontiers, not only
  seed-only frontiers when candidates are available and fit
- `group_width` equals `launch_frontier_count * capture_frontier_count`
- no group exceeds `MAX_GROUP_WIDTH`
- seed startpoint and seed endpoint are present in every group's frontiers
- every non-seed launch frontier object is in `LEGAL_STARTPOINT_NAMES`
- every non-seed capture frontier object is in `LEGAL_ENDPOINT_NAMES`
- rejected/oversized candidates are logged as local skips, not group failures
- controlled retry metadata is present when width-1 retry is attempted
- generated Tcl and cheap resolution from Prompt 6 still pass
- no temporary `set_false_path`, discovery-time `group_path`, or per-candidate
  Vivado timing validation was introduced

If the small DCP produces no admitted non-seed candidates, that is not
automatically a failure. The prompt is still proven if the benchmark shows the
RPC response was consumed, validation/admission ran, width and metadata are
correct, and seed-only fallback behavior remained bounded. Prefer also trying
the other small DCP if the first one has only width-1 groups.

## Out Of Scope

Do not implement these in Prompt 8:

- new RapidWright traversal behavior beyond consuming the Prompt 7 RPC
- generated Tcl renderer redesign beyond using the Prompt 6 contract
- representative-path remapping
- cross-group overlap/statistics changes
- Java enrichment changes
- feature snapshot compaction for the final LLM payload
- cleanup of old exact-selector code/config
- physopt recipe selection or execution
- DCP loading, reopening, or session lifecycle changes

Those belong to later prompts. Keep this prompt focused on validating and
admitting discovered candidates into bounded frontiers.

## Completion Criteria

You may finish only after:

- raw Prompt 7 candidates are validated against legal sets, witness signatures,
  side/kind, hop counts, and cheap Vivado resolution evidence
- final frontiers start from seed boundaries and admit only proven candidates
- merged admission order and cost rules exactly match `context.md`
- skipped oversized candidates do not reject whole groups
- `MAX_GROUP_WIDTH` is enforced
- controlled width-1 retry is implemented with fresh discovery/admission
- metadata records counts, widths, retry flags, budget flags, and validation
  skip reasons
- software masking uses finalized admitted predicates
- changes are limited to files required for this prompt
- relevant context from `context.md` has been respected
- any external API/tool behavior used by the implementation has been verified
  from local or authoritative documentation when needed
- focused tests for this prompt pass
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
to path-group candidate validation and frontier admission. Do not touch DCP
loading or anything else unrelated to this prompt.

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