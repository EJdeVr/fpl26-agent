Prompt 5

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work
## Objective

Wire the new path-group builder in seed-only mode and prove it with a lightweight
real feature extraction benchmark.

This prompt corresponds to Seam 5 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

Seed-only mode means:

```text
launch_frontier = {seed_sp}
capture_frontier = {seed_ep}
central_signature_set = selected seed signature set
```

The purpose is to make the first end-to-end checkpoint for the new hourglass
path-group creation flow before RapidWright frontier discovery exists.

This prompt should catch:

- Vivado object-name escaping bugs
- generated Tcl shape bugs
- object resolution bugs
- artifact schema drift
- software masking mistakes
- downstream assumptions that still require exact selectors

Do not implement RapidWright frontier expansion in this prompt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 5 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for fixed seed-pool discovery, software masking, central
    signature selection, generated Tcl shape, no-through fallback, and metadata.
- `docs/feature_extraction_reimplementation/prompts/prompt_1_path_group_data_model.md`
  - Predicate data model, group kinds, coverage helper, stable IDs.
- `docs/feature_extraction_reimplementation/prompts/prompt_2_seed_pool_legal_boundary_export.md`
  - Fixed seed-pool export and legal boundary set contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_3_software_masking_seed_selection.md`
  - Software masking and first-uncovered-seed contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_4_central_signature_selection.md`
  - Central signature selection, widened signature metadata, and no-through
    fallback contracts.
- `src/fpl26_agent/features/path_group_creation.py`
  - New pure path-group creation helpers from Prompts 1, 3, and 4.
- `src/fpl26_agent/features/vivado_timing.py`
  - Seed-pool export object and Vivado timing path record fields from Prompt 2.
- `src/fpl26_agent/features/candidate_groups.py`
  - Existing exact candidate-group snapshot builder and likely home or reference
    point for a new seed-only snapshot builder.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Current exact `group_path -from ... -to ...` renderer and validation path.
- `src/fpl26_agent/features/extraction.py`
  - Current production extraction sequence that still uses exact selectors.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Benchmark entry point and likely place for an opt-in seed-only hourglass
    smoke mode.
- `tools/feature_extraction/README.md`
  - Existing benchmark flags and artifact expectations.

If Prompts 1 through 4 have not been implemented yet, stop and report that this
prompt is blocked by the prompt sequence. Do not quietly implement those earlier
seams inside Prompt 5.

Do not inspect broad historical docs, Java enrichment, unrelated runtime code,
or physopt actions unless a focused failure requires it.

## Context From The Final Design

The final path-group creation algorithm creates approximately five Vivado path
groups representing the most critical local timing neighborhoods. Normal final
groups are hourglass predicates:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

Normal generated Tcl:

```tcl
group_path -name PG_AUTO_i \
  -from    $launch_frontier_i \
  -through $central_signature_i \
  -to      $capture_frontier_i
```

If the central signature set contains more than one object, emit repeated
`group_path` commands with the same group name:

```tcl
foreach sig $central_signature_set_i {
  group_path -name PG_AUTO_i \
    -from    $launch_frontier_i \
    -through $sig \
    -to      $capture_frontier_i
}
```

Multiple `-through` objects are OR-like:

```text
paths through sig0 OR sig1 OR sig2
```

They are not an ordered AND-chain.

There is one rare no-through fallback. If no meaningful `-through` object can be
resolved from the seed path, emit an exact seed-boundary group:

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

No side is ever omitted. In seed-only mode, both sides intentionally remain at
the seed boundaries.

The discovery loop must not mutate Vivado timing constraints. It must not use
temporary `set_false_path`. It must not create active `group_path` objects during
seed discovery. It may create/source generated `group_path` commands after
seed-only predicates are finalized for the purpose of benchmark proof.

## Seed-Only Algorithm For This Prompt

Prompt 5 should build up to `N_GROUPS` finalized seed-only predicates from the
fixed seed pool.

Use the configured defaults from `context.md` unless existing config objects
already expose equivalent names:

```text
N_GROUPS = 5
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 3
MAX_GROUP_WIDTH = 256 or 512
```

Algorithm:

1. Export the fixed seed pool and legal boundary sets using Prompt 2.
2. Walk the fixed seed pool in slack order using Prompt 3 software masking.
3. For the first uncovered seed path, select a central signature using Prompt 4.
4. Build a seed-only predicate:

```text
launch_frontier = {seed_sp}
capture_frontier = {seed_ep}
central_signature_set = default selected signature set
group_width = 1
```

5. If the selector returns no-through fallback metadata, build:

```text
launch_frontier = {seed_sp}
capture_frontier = {seed_ep}
central_signature_set = {}
group_kind = exact_seed_boundary
no_through_fallback = true
group_width = 1
```

6. Store the finalized predicate in memory for software masking.
7. Repeat until either:

```text
N_GROUPS predicates have been created
or
all paths in the seed pool are covered
```

If all seed-pool paths are covered before `N_GROUPS`, this is not a failure. It
means the configured critical seed-pool horizon is represented by fewer groups.
Record:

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

### Widened Signature Sets In Seed-Only Mode

Prompt 4 provides metadata for a widened retry signature set. Full retry
semantics are tied to RapidWright discovery/admission and belong to later seams.

For Prompt 5, use the default one-object central signature set for normal
seed-only predicates. Preserve widened signature metadata in artifacts if it is
cheap and already available, but do not run a discovery retry and do not pretend
the widened retry improved the group.

If you decide to exercise widened Tcl shape in a diagnostic-only artifact, mark
it clearly as diagnostic. The primary seed-only predicates should remain simple
and deterministic.

## Generated Tcl Shape Required For This Prompt

Prompt 5 must emit generated group Tcl for the seed-only predicates. This can be
a minimal seed-only renderer; the full generalized renderer and cleanup belongs
to Seam 6.

For a normal net signature:

```tcl
set PG_AUTO_0_FROM [get_pins -quiet {
  <seed startpoint pin>
}]

set PG_AUTO_0_TO [get_pins -quiet {
  <seed endpoint pin>
}]

set PG_AUTO_0_THROUGH [get_nets -quiet {
  <central net signature>
}]

group_path -name PG_AUTO_0 \
  -from    $PG_AUTO_0_FROM \
  -through $PG_AUTO_0_THROUGH \
  -to      $PG_AUTO_0_TO
```

For a normal pin signature, use `get_pins` for the `THROUGH` collection:

```tcl
set PG_AUTO_0_THROUGH [get_pins -quiet {
  <central pin signature>
}]
```

For a no-through fallback group:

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

Even if a frontier has only one object, use the structured collection form.

Do not emit:

```tcl
set_false_path
report_timing -group
get_timing_paths -group
```

as required production validation in this prompt.

## Minimal Real-Tool Validation For This Prompt

This seam must prove generated Tcl shape and Vivado object naming on a real DCP
without implementing the full Seam 6 validation system.

Implement the smallest benchmark-only or opt-in validation that checks:

- `FROM` collection resolves non-empty.
- `TO` collection resolves non-empty.
- For normal groups, every `THROUGH` object resolves non-empty.
- `group_path` creation succeeds.
- `get_path_groups PG_AUTO_*` or exact generated group names include the created
  groups.

Do not run per-group `report_timing -group`.

Do not use temporary `set_false_path`.

Do not rely on DCP reopening to undo anything. If the smoke creates path groups
in the active benchmark session, they are normal generated path groups after
discovery, not temporary discovery constraints.

Full production renderer replacement, richer cheap resolution, and path-group
validation cleanup belong to Seam 6.

## Artifact Requirements

Write a compact seed-only path-group artifact. A clear name is:

```text
path_group_seed_only_snapshot.json
```

or, if you intentionally replace the active candidate group snapshot under an
opt-in mode:

```text
candidate_path_group_snapshot.json
```

In either case, the artifact must expose enough to inspect this seam without
large raw dumps:

```text
schema_version
target_clock
creation_mode = seed_only_hourglass
requested_groups
generated_groups
seed_pool_size
seed_pool_nworst
seed_pool_covered_by_generated_groups
groups[]
```

For each group:

```text
name
seed_slack
seed_startpoint
seed_endpoint
central_signature_type
central_signature_object_names
central_signature_count
group_kind
no_through_fallback
launch_frontier_count = 1
capture_frontier_count = 1
group_width = 1
selected_launch_frontier
selected_capture_frontier
generated_group_path_tcl
object_resolution_status, if checked
raw Vivado timing properties from the seed path where already available
```

Do not store inferred cause labels such as `routing_dominated` or
`logic_dominated`.

## Integration Scope

Prefer an opt-in benchmark/config mode for this seam so the old exact production
flow remains available until later cleanup. Suggested flag:

```text
--exercise-seed-only-hourglass-path-groups
```

or:

```text
--path-group-creation-mode seed_only_hourglass
```

The opt-in mode should:

- use the Prompt 2 fixed seed pool instead of the old broad critical-path export
  for group creation,
- use Prompt 3 software masking,
- use Prompt 4 central signature selection,
- create seed-only hourglass predicates,
- emit generated Tcl for those predicates,
- run minimal object/group creation checks,
- write the seed-only artifact,
- keep the existing old exact-selector benchmark artifacts working unless the
  flag is explicitly intended to replace them for this run.

If you choose to make `candidate_path_group_snapshot.json` use the new seed-only
shape under the opt-in flag, update only the minimum downstream code needed for
that benchmark mode to complete. Do not convert RapidWright representative path
matching, Java enrichment, cross-group overlap, or controller selection broadly;
those belong to later seams. If downstream enrichment still assumes exact
selectors, record that in diagnostics and keep the seed-only artifact valid.

The safest implementation is often:

```text
run existing exact feature extraction as before
+ additionally run seed-only hourglass path-group creation smoke
+ write seed-only artifact
```

That proves the new creation path without destabilizing unrelated feature
extraction while later seams are still pending.

## Out Of Scope

Do not implement these later seams in Prompt 5:

- RapidWright frontier discovery or worker RPC.
- Non-seed launch/capture frontier expansion.
- Candidate validation against RapidWright connectivity witnesses.
- Full admission of non-seed frontiers under `MAX_GROUP_WIDTH`.
- Full generalized Tcl renderer replacement beyond the seed-only Tcl needed for
  this benchmark.
- Full production cheap-resolution framework from Seam 6.
- Per-group `report_timing -group` validation.
- Predicate-based representative path matching.
- Java enrichment changes.
- Cross-group overlap conversion for the new predicate shape.
- Main controller-loop integration.
- Cleanup/removal of old exact selector code and config.
- DCP loading, checkpoint ownership, runtime promotion, or optimization
  behavior.

Do not touch physopt integration.

## Likely Files To Change

Expected code changes:

- `src/fpl26_agent/features/path_group_creation.py`
  - Add seed-only group builder that combines seed selection and central
    signature selection into finalized seed-only predicates.
- `src/fpl26_agent/features/candidate_groups.py`
  - Possibly add a seed-only snapshot builder or adapter if that fits local
    ownership better than placing all builder logic in `path_group_creation.py`.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Add a minimal seed-only generated Tcl renderer or helper if needed for this
    seam.
- `src/fpl26_agent/features/extraction.py`
  - Add an opt-in seed-only creation path or artifact hook, keeping the old exact
    production path available.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add benchmark flag/config plumbing and artifact writing for this seam.
- Focused tests, likely:
  - `tests/unit/test_path_group_creation.py`
  - `tests/unit/test_vivado_path_groups.py` or a new focused test file for
    seed-only generated Tcl shape.

Possible small changes:

- `tools/feature_extraction/README.md`
  - Add a short note for the new benchmark flag/mode.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if the new benchmark event needs focused timeline coverage.
- `tests/unit/test_feature_modules.py`
  - Only if a seed-only snapshot builder lives near current candidate group
    tests.

Any additional file change must be justified in the final response and must stay
strictly tied to Prompt 5.

## Unit Test Requirements

Add focused tests for seed-only group creation. Cover at least:

- Builds a normal seed-only predicate from a seed path:

```text
launch_frontier = {seed_sp}
capture_frontier = {seed_ep}
group_width = 1
central_signature_count = 1
```

- Builds a no-through fallback predicate when Prompt 4 selection returns no
  signature.
- Uses software masking so a covered seed path is skipped and the next
  uncovered path is selected.
- Stops early when the fixed seed pool is fully covered before `N_GROUPS`.
- Records seed-pool coverage metadata:

```text
requested_groups
generated_groups
seed_pool_size
seed_pool_nworst
seed_pool_covered_by_generated_groups
```

- Rejects exact duplicate seed-only predicates or skips them deterministically.
- Generated Tcl for a net signature uses `get_nets` for `THROUGH`.
- Generated Tcl for a pin signature uses `get_pins` for `THROUGH`.
- Generated Tcl for no-through fallback omits `-through` and includes `-from`
  and `-to`.
- Generated Tcl never contains `set_false_path`.
- Generated Tcl never uses `report_timing -group`.
- Existing exact selector tests still pass when the seed-only mode is not
  enabled.

Run focused tests:

```powershell
python -m pytest tests\unit\test_path_group_creation.py -q
```

Run generated Tcl tests if they live separately:

```powershell
python -m pytest tests\unit\test_vivado_path_groups.py -q
```

Run compatibility tests that protect the old exact path while this seam is
opt-in:

```powershell
python -m pytest tests\unit\test_feature_modules.py tests\unit\test_vivado_timing_path_caps.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small real feature extraction benchmark with seed-only hourglass group
creation enabled. Prefer `vexriscv_re-place_2025.1`; use
`amd_mini-isp_2025.1` if the preferred DCP is unavailable.

Example command, assuming the suggested flags:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_5_seed_only_hourglass_$stamp" `
  --max-paths 50 `
  --nworst 3 `
  --top-k-candidate-groups 3 `
  --selector-validation-max-paths 10 `
  --selector-validation-nworst 10 `
  --path-group-validation-max-paths 10 `
  --path-group-validation-nworst 10 `
  --timing-path-branch-pair-scan-limit 64 `
  --timing-path-segment-fallback-limit 8 `
  --rw-max-net-pips-for-branch-geometry 4096 `
  --rw-max-branch-walk-pips 1024 `
  --rw-hot-net-evaluation-limit 5 `
  --rw-max-hot-net-sink-pins 128 `
  --exercise-path-group-seed-pool-export `
  --exercise-path-group-software-masking `
  --exercise-path-group-central-signature-selection `
  --exercise-seed-only-hourglass-path-groups
```

If your actual flag names differ, update the command in your final response.

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status
- case `logs/timeline.md`
- Prompt 2 seed-pool export artifact
- Prompt 3 software-masking artifact, if written
- Prompt 4 central-signature artifact, if written
- `path_group_seed_only_snapshot.json` or chosen equivalent artifact
- any object-resolution/group-creation status artifact from this seam
- existing `candidate_path_group_snapshot.json`
- existing `final_feature_matrix.json`

Success for this prompt means:

- seed-only artifact exists and is compact JSON,
- it contains up to `N_GROUPS` groups,
- every normal group has `launch_frontier_count = 1`,
  `capture_frontier_count = 1`, `group_width = 1`, and a non-empty homogeneous
  central signature set,
- every no-through fallback group has empty central signatures and explicit
  fallback metadata,
- generated Tcl includes `-from`, `-to`, and `-through` for normal groups,
- generated Tcl omits `-through` only for no-through fallback groups,
- generated Tcl resolves on the real DCP under the minimal checks,
- no temporary false paths are used,
- no per-group `report_timing -group` is required,
- seed-pool masking skips covered paths,
- existing old exact-selector feature extraction artifacts still write unless
  the run was explicitly configured to replace them,
- no DCP loading, checkpoint, runtime, or physopt behavior changed.

If real tools or DCPs are unavailable, document the environment blocker in the
final response. Do not claim benchmark proof from a skipped run or dry run.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to
make the run pass.

A failing check should generally be preserved and the implementation fixed when
it still represents intended behavior.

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

Prompt 5 should normally remove no tests. Benchmark failures must be
investigated. Do not ignore failures that affect seed-only group creation,
generated Tcl, object resolution, old exact-selector compatibility, imports, or
benchmark artifact writing.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify implementation details.

For this prompt, verify external behavior when it affects correctness:

- Vivado Tcl syntax for `group_path`.
- Vivado collection syntax for `get_pins -quiet { ... }` and
  `get_nets -quiet { ... }`.
- Vivado behavior for repeated `group_path -name <same_name> -through <sig>`
  if you exercise multi-signature diagnostic Tcl.
- Vivado `get_path_groups` behavior for created group names.

Prefer official AMD documentation or local checked-in API references when
available. Do not rely on memory for Vivado Tcl behavior. Mention any external
sources used in the final response.

## Completion Criteria

You may finish only when:

- Seed-only hourglass predicate creation is implemented.
- Seed-only groups use `{seed_sp}` and `{seed_ep}` frontiers.
- Normal seed-only groups carry selected central signatures from Prompt 4.
- No-through fallback groups are rare, explicit, and marked in metadata.
- Generated seed-only Tcl uses the correct normal and fallback shapes.
- Minimal real-tool object/group creation checks are implemented for the
  benchmark smoke.
- Changes are limited to the files required for Prompt 5.
- Prompt 1 through Prompt 4 contracts are preserved.
- Focused unit tests pass.
- The lightweight real feature extraction benchmark seed-only smoke passes, or a
  real environment blocker is investigated and reported.
- Benchmark outputs/logs are inspected when the benchmark runs.
- Existing old exact-selector production artifacts still work unless the run is
  explicitly configured to replace them.
- No known prompt-related regressions remain unexplained.
- No stale TODOs remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what sources
  or docs were used, and what remains intentionally deferred to later prompts.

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