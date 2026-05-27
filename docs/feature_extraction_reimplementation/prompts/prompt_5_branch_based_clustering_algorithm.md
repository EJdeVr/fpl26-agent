Prompt 5

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement the pure branch-based clustering algorithm for the new path-group
creation flow.

This prompt corresponds to Seam 5 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This prompt consumes:

```text
Prompt 2 failing seed paths
Prompt 3 branch extraction evidence
Prompt 4 usable branch anchors with resolved emit_through objects
```

and produces deterministic path-group predicate objects:

```text
critical_path_branch_cluster
exact_seed_boundary
```

It must not emit Vivado Tcl, run `group_path`, or invoke physopt.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 5 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for group creation loop, branch relation classification,
    anchor selection tie-breaks, admission order, width cap, exact
    seed-boundary fallback, and deferred fallback behavior.
- `src/fpl26_agent/features/path_group_creation.py`
  - Prompt 1 data model, constants, invariants, and group serialization.
- `src/fpl26_agent/features/vivado_timing.py`
  - Prompt 2 seed-pool export shape and seed path timing object fields.
- Prompt 3 branch extraction module, likely:
  - `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Branch status and per-segment resource evidence.
- Prompt 4 anchor resolution module, likely in:
  - `src/fpl26_agent/features/path_group_creation.py`, or
  - `src/fpl26_agent/features/path_group_anchor_resolution.py`
  - Usable anchor records, `anchor_key`, `match_anchor`, `emit_through`, and
    resolution diagnostics.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Focused benchmark entry point and the right place for an opt-in clustering
    smoke/artifact.
- `tools/feature_extraction/README.md`
  - Benchmark invocation and artifact expectations if you add a user-facing
    flag.

If Prompt 1, Prompt 2, Prompt 3, or Prompt 4 implementation files are absent,
report that the prompt sequence is out of order instead of quietly implementing
those seams inside this prompt.

Useful focused tests to inspect:

- `tests/unit/test_path_group_creation.py`
  - Prompt 1 data model and width/admission helper expectations.
- `tests/unit/test_vivado_timing_seed_pool.py`
  - Prompt 2 seed path fixtures.
- `tests/unit/test_path_group_branch_extraction.py`
  - Prompt 3 branch evidence fixtures.
- `tests/unit/test_path_group_anchor_resolution.py`
  - Prompt 4 anchor and emit-through fixtures.
- `tests/unit/test_feature_extraction_timeline.py`
  - Timeline expectations if you add a benchmark operation name.

Do not inspect broad historical docs, unrelated runtime/physopt code, Tcl
path-group validation code, or the Java worker unless a focused failure requires
it.

## Context From The Final Design

The final path-group creation algorithm builds groups only from actual failing
Vivado timing seed paths:

```text
top failing Vivado timing paths
-> recover per-net physical branch evidence with RapidWright
-> choose the worst uncovered seed path
-> find the best shared bottleneck on that seed path
-> emit a Vivado path group covering only failing seed paths through that bottleneck
-> fall back to an exact seed path when no shared bottleneck is proven or plausible
-> repeat
```

This prompt implements the branch-evidence part of that algorithm.

Only failing seed paths from Prompt 2 may be represented as covered group
members. A path is never admitted because it is physically nearby, shares an
area, or appears outside the fixed failing seed universe.

The normal output is a structured path-group creation artifact, not active
Vivado constraints.

## Inputs

The clustering API should accept:

```text
failing seed paths sorted by rank
branch evidence per seed path
candidate branch anchors with resolved emit_through objects
N_GROUPS
MAX_GROUP_WIDTH
```

Recommended default:

```text
N_GROUPS = 5
MAX_GROUP_WIDTH = 512
```

The seed path records must expose:

```text
path_id
rank
slack
STARTPOINT_PIN
ENDPOINT_PIN
ordered pins
ordered cells
ordered nets
```

The anchor records must expose:

```text
anchor_instance_id
anchor_key
anchor_kind
path_id
path_rank
segment_index
net_name
source_pin
sink_pin
match_anchor
emit_through
  object_kind
  object_name
  getter
  resolved_name
```

Only anchors with resolved, legal `emit_through` objects from Prompt 4 may be
used for clustered groups.

## Group Creation Loop

Initialize:

```python
uncovered = failing_seed_paths_sorted_by_rank
groups = []
```

Repeat:

```python
while len(groups) < N_GROUPS and uncovered:
    P = worst ranked path in uncovered
    group = build_group_for_seed(P, uncovered)
    groups.append(group)
    uncovered -= group.covered_seed_paths
```

Stop when:

```text
N_GROUPS groups have been created
or
no failing uncovered seed paths remain
```

If fewer than `N_GROUPS` groups are generated, this is not a failure. It means
the configured failing seed-pool horizon was represented by fewer groups.

Record:

```text
requested_groups
generated_groups
seed_pool_size
seed_pool_nworst
failing_seed_count
seed_pool_covered_by_generated_groups
```

This does not prove no failing paths exist outside the seed pool. It only
describes the configured seed horizon.

`PG_AUTO_0` must contain the absolute worst failing seed path when any failing
paths are available.

## Branch Relation Classification

Given:

```text
seed path P
branch anchor A on P
emit_through(A)
other failing seed path Q
```

Classify `Q` relative to `A`:

```text
contains_anchor
  Q has resolved branch/anchor evidence and its branch resources contain A.

same_through_unknown_branch
  Q contains emit_through(A) in its Vivado timing objects, but branch evidence
  for the relevant segment is missing, incomplete, unresolved, or not
  comparable.

same_through_definite_different_branch
  Q contains emit_through(A), has resolved comparable branch evidence, and that
  branch does not contain A.

missing_through_object
  Q does not contain emit_through(A) in its ordered nets, pins, or cells.

unsupported_relation
  The relation cannot be classified because required local data is malformed or
  unsupported.
```

This is the concrete meaning of:

```text
admit exact Vivado-through matches unless evidence proves they do not share it
```

Practical classification rules:

1. If `emit_through(A)` is not present in `Q`'s ordered nets, pins, or cells,
   return `missing_through_object`.
2. If `Q` has a usable anchor with the same `anchor_key` or equivalent
   `match_anchor` resource identity, return `contains_anchor`.
3. If `Q` has comparable resolved branch evidence for the same emitted object
   and none of that evidence contains `A`, return
   `same_through_definite_different_branch`.
4. If `Q` contains the emitted object but branch evidence for that object is
   missing, unresolved, incomplete, or not comparable, return
   `same_through_unknown_branch`.
5. Return `unsupported_relation` only for truly malformed or unsupported data,
   and include a diagnostic.

Pseudo-code:

```python
def admit_path(Q, emit_through, branch_anchor):
    if emit_through not in Q.ordered_nets_pins_or_cells:
        return False, "missing_through_object"

    relation = branch_relation(Q, branch_anchor)

    if relation == "contains_anchor":
        return True, "proven_branch_overlap"

    if relation == "same_through_unknown_branch":
        return True, "plausible_same_through_unknown_branch"

    if relation == "same_through_definite_different_branch":
        return False, "same_through_definite_different_branch"

    return False, "unsupported_relation"
```

Only failing seed paths are considered.

## Build One Group For Seed Path P

Use only usable branch anchors on `P`.

This prompt must not implement the low-ambiguity Vivado-object fallback from
Seam 6. If branch anchors cannot produce a clustered group for `P`, emit an
exact seed-boundary fallback for `P`.

For every usable branch anchor `A` on `P`:

```python
proven = []
plausible = []
definite_different = []
rejected = []

for Q in uncovered:
    if Q is P:
        continue
    relation = classify(Q, A)
    if relation == "contains_anchor":
        proven.append(Q)
    elif relation == "same_through_unknown_branch":
        plausible.append(Q)
    elif relation == "same_through_definite_different_branch":
        definite_different.append(Q)
        rejected.append((Q, "same_through_definite_different_branch"))
    elif relation == "missing_through_object":
        rejected.append((Q, "missing_through_object"))
    else:
        rejected.append((Q, "unsupported_relation"))
```

Pick the anchor deterministically:

```text
largest proven count
tie: largest sum(-slack) over proven paths
tie: largest plausible count
tie: largest sum(-slack) over plausible paths
tie: closest anchor position to the middle of P by timing-path segment order
tie: stable anchor name
```

Use proven overlap to choose the bottleneck. Plausible same-through paths may be
admitted after the anchor is chosen, but they should not make a weak anchor beat
a stronger proven branch overlap. Plausible count is considered only after
proven-count and proven-slack ties.

If no branch anchor has any proven or plausible companion path, emit an exact
seed-boundary group for `P`.

## Admission Order

For a chosen branch anchor:

```text
1. Always include P.
2. Add proven same-branch paths by seed rank.
3. Add plausible same-through unknown-branch paths by seed rank.
```

Do not admit paths with:

```text
missing_through_object
same_through_definite_different_branch
unsupported_relation
```

Each admitted path must record an admission reason:

```text
seed_anchor
proven_branch_overlap
plausible_same_through_unknown_branch
```

Each admitted path must also record branch-overlap status:

```text
seed
contains_anchor
same_through_unknown_branch
```

Each rejected candidate path may record a rejection reason for diagnostics:

```text
missing_through_object
same_through_definite_different_branch
width_limit
unsupported_relation
```

## Width Cap

For any clustered group:

```text
from_set = unique STARTPOINT_PIN values of admitted paths
to_set = unique ENDPOINT_PIN values of admitted paths
group_width = len(from_set) * len(to_set)
```

If adding a path would make:

```text
group_width > MAX_GROUP_WIDTH
```

skip that path and continue to the next path in the same admission tier.

The group must always retain `P`.

Deterministic shrinking order:

```text
keep P
add proven same-branch paths by rank while width fits
then add plausible same-through unknown-branch paths by rank while width fits
```

If no companion path fits, emit exact seed-boundary fallback for `P`.

Exact seed-boundary fallback representation:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
covered_seed_count = 1
covered_seed_paths = [P]
from_set = [P.startpoint]
to_set = [P.endpoint]
match_anchor = null
emit_through = null
```

## Required Output Shape

Add a public pure-Python builder, for example:

```python
build_branch_based_path_groups(...)
build_group_for_seed(...)
classify_path_against_anchor(...)
```

Use local naming if there is a better established pattern.

The output should be a stable JSON-compatible artifact, for example:

```text
path_group_branch_clusters.json
```

It should include:

```text
schema_version
source artifacts / source versions
target_clock
requested_groups
generated_groups
seed_pool_size
seed_pool_nworst
failing_seed_count
seed_pool_covered_by_generated_groups
max_group_width
groups
diagnostics
```

Each group should include:

```text
generated group ID/name
group kind
seed path id/rank/slack/startpoint/endpoint
covered seed path IDs
covered seed path count
from_set
to_set
group_width
match_anchor
emit_through
no_through_fallback
admission reason per covered path
branch overlap status per covered path
rejection reason samples
chosen anchor tie-break fields, for clustered groups
```

Do not include generated `group_path` Tcl in this prompt except as `None` or an
explicit later-seam placeholder if Prompt 1 already modeled that field.

## Determinism And Validation

The implementation must be deterministic:

- Seed paths sorted by rank, then stable path ID.
- Groups emitted in loop order.
- `PG_AUTO_0` contains the absolute worst failing seed path.
- Anchor candidates considered in stable Prompt 4 order.
- Ties resolved exactly as specified above.
- Covered paths admitted in rank order within each tier.
- Width-cap skips are deterministic and diagnostic.

Validate inputs and fail loudly for malformed data:

- duplicate seed path IDs,
- missing seed path rank/slack/startpoint/endpoint,
- non-negative or NaN slack in a failing seed pool unless Prompt 2 explicitly
  models a Vivado-side fallback and Python-side filtering already removed it,
- anchor path IDs not present in the seed pool,
- usable anchor without resolved `emit_through`,
- unknown object kind,
- unknown branch relation/admission/rejection value,
- duplicate generated group names.

Allow an empty failing seed pool. It should produce a valid empty clustering
artifact with zero groups.

## Benchmark Smoke

Add a narrow benchmark exercise for this seam. A clear opt-in flag would be:

```text
--exercise-path-group-branch-clustering
```

When enabled, the benchmark should:

- require or trigger Prompt 2 seed-pool export,
- require or trigger Prompt 3 branch extraction,
- require or trigger Prompt 4 anchor resolution,
- run this prompt's pure branch-based clustering once,
- write a compact artifact such as:

```text
path_group_branch_clusters.json
```

- add a timeline event with a clear operation name, for example:

```text
build_path_group_branch_clusters
```

- record a short status summary in the benchmark summary or case logs.

This smoke should only prove that deterministic path-group predicates can be
created from failing seed paths and resolved branch anchors. It must not emit
`group_path`, run Vivado path-group validation, invoke physopt, or mutate the
DCP.

## Out Of Scope

Do not implement later seams in this prompt:

- low-ambiguity Vivado-object fallback from Seam 6,
- generated `group_path` Tcl,
- cheap final object resolution for generated groups,
- production replacement of old exact-selector groups,
- RapidWright enrichment changes for the new group kind,
- cross-group context changes,
- controller-loop changes,
- physopt recipe changes,
- DCP loading/checkpoint ownership changes.

Do not remove old exact-selector production behavior. Existing exact-selector
artifacts and old benchmark behavior must keep working.

## Likely Files To Change

Expected code changes:

- `src/fpl26_agent/features/path_group_creation.py`
  - Add branch relation classification, anchor selection, group creation loop,
    width-cap application, exact seed fallback, validation, and serialization.
- Prompt 4 anchor-resolution module if separate, likely:
  - `src/fpl26_agent/features/path_group_anchor_resolution.py`
  - Only if small adapter helpers are needed to feed clustering.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the opt-in branch-clustering smoke/artifact path.
- Focused unit tests, likely:
  - `tests/unit/test_path_group_branch_clustering.py`, or additions to
    `tests/unit/test_path_group_creation.py` if that is cleaner.
  - additions to `tests/unit/test_feature_extraction_timeline.py` only if
    needed for the new benchmark event/flag.

Possible small changes:

- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs one-line
    documentation.
- `src/fpl26_agent/feature_extraction_limits.py`
  - Only if you add named policies for `N_GROUPS` or `MAX_GROUP_WIDTH`.

Any additional file change must be justified in the final response and must
stay tied to Prompt 5.

## Unit Test Requirements

Add focused tests for the branch clustering contract.

Cover at least:

- Empty failing seed pool produces a valid empty artifact.
- `PG_AUTO_0` contains the absolute worst failing seed path.
- Branch relation classification returns:
  - `contains_anchor`,
  - `same_through_unknown_branch`,
  - `same_through_definite_different_branch`,
  - `missing_through_object`,
  - `unsupported_relation` for malformed data.
- Proven overlaps beat plausible-only anchors.
- Plausible same-through paths are admitted only when branch evidence is
  unknown or not comparable.
- Same-through definite different branch paths are rejected.
- Missing-through paths are rejected.
- Anchor tie-breaks are deterministic:
  - proven count,
  - proven negative-slack sum,
  - plausible count,
  - plausible negative-slack sum,
  - closest-to-middle segment position,
  - stable anchor name.
- Admission order is:
  - seed path,
  - proven overlaps by rank,
  - plausible same-through paths by rank.
- Width cap is enforced deterministically.
- A path skipped by width cap is recorded with `width_limit`.
- Covered paths are removed before the next group.
- Exact seed-boundary fallback is produced for isolated paths.
- Exact seed-boundary fallback is produced when no companion path fits the
  width cap.
- No non-seed path can be represented as covered.
- Generated group names are unique and deterministic.
- Serialization is JSON-compatible and stable.

Run focused tests:

```powershell
python -m pytest tests\unit\test_path_group_branch_clustering.py tests\unit\test_path_group_creation.py -q
```

If clustering tests live only in `test_path_group_creation.py`, run that focused
file:

```powershell
python -m pytest tests\unit\test_path_group_creation.py -q
```

Also run Prompt 2/3/4 focused regressions if those tests exist:

```powershell
python -m pytest tests\unit\test_vivado_timing_seed_pool.py tests\unit\test_path_group_branch_extraction.py tests\unit\test_path_group_anchor_resolution.py -q
```

Run timeline/limit tests if you add or change flags/limit policies:

```powershell
python -m pytest tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with branch clustering enabled.
Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if the preferred
DCP is unavailable.

Example command, assuming the suggested flag names:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_5_branch_clustering_$stamp" `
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
  --exercise-path-group-branch-extraction `
  --exercise-path-group-anchor-resolution `
  --exercise-path-group-branch-clustering
```

If earlier prompts used different flag names, use the local names and record the
exact command in the final response.

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status,
- case `logs/timeline.md`,
- `path_group_seed_pool_export.json`,
- `path_group_branch_extraction.json`,
- `path_group_anchor_resolution.json`,
- new `path_group_branch_clusters.json`,
- existing `candidate_path_group_snapshot.json`,
- existing `vivado_critical_paths.json`,
- existing `final_feature_matrix.json`.

Success for this prompt means:

- the new clustering artifact exists and parses as JSON,
- `generated_groups <= N_GROUPS`,
- `PG_AUTO_0` contains the absolute worst failing seed path when the seed pool
  is non-empty,
- every covered seed path ID comes from the failing seed pool,
- no group exceeds `MAX_GROUP_WIDTH`,
- clustered groups have resolved `emit_through` and `match_anchor`,
- exact seed-boundary fallbacks have no `emit_through` or `match_anchor`,
- admitted paths carry admission reasons and branch overlap statuses,
- rejected paths/skip diagnostics are explicit enough to audit,
- covered paths are removed before later groups,
- existing old production exact-selector artifacts still write,
- no DCP loading, checkpoint, runtime, Tcl, or physopt behavior changed.

If the selected DCP yields no usable branch anchors, the benchmark may still
produce exact seed-boundary fallback groups. Inspect Prompt 3/4 artifacts to
confirm the fallback is justified before treating that as sufficient.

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

Benchmark failures must be investigated. Do not ignore failures that affect
seed-pool export, branch extraction, anchor resolution, branch clustering,
existing exact-selector artifacts, imports, or benchmark artifact writing.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify implementation details.

This prompt is mostly pure Python and should not require external API behavior.
If you do rely on external tool, library, or vendor behavior while implementing
or verifying this seam, verify it against authoritative documentation and
mention the source in the final response.

## Completion Criteria

You may finish only when:

- branch relation classification is implemented and tested,
- deterministic anchor selection is implemented and tested,
- admission order and width-cap behavior are implemented and tested,
- exact seed-boundary fallback is implemented for isolated branch-clustering
  cases,
- no non-seed paths can be covered,
- groups are unique, deterministic, and stable-serializable,
- the benchmark opt-in writes `path_group_branch_clusters.json` or the chosen
  equivalent artifact,
- low-ambiguity Vivado-object fallback remains deferred to Seam 6,
- generated `group_path` Tcl remains deferred to Seam 7,
- changes are limited to the files required for Prompt 5,
- relevant requirements from `context.md` are preserved,
- any external API behavior used by the implementation has been verified,
- focused unit tests pass,
- the lightweight benchmark branch-clustering smoke passes, or a real
  environment blocker is investigated and reported,
- benchmark outputs/logs are inspected when the benchmark runs,
- existing old exact-selector production artifacts still work,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what sources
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
Example: If you have buckets containing things like; sink_pin_unresolved, source_pin_unresolved and net_unresolved then non zero counts should be a RED flag, especially when these counts are high. Treat this as a potential issue, find the root cause and argue if any improvements can be made.

Before ending the task, verify the implementation against the relevant tests, benchmarks, logs, and artifacts. Inspect outputs critically rather than assuming success from passing commands alone. Passing tests are not sufficient if the produced feature extraction outputs are obviously incomplete, degenerate, or inconsistent with the intended behavior.

Only finish once you are fully confident that the implementation for this seam is complete, correct, consistent with AGENTS.md, and supported by concrete evidence from the codebase, tests, benchmarks, logs, and generated artifacts.
