Prompt 6

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement the low-ambiguity Vivado-object fallback for branch-based path-group
creation.

This prompt corresponds to Seam 6 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

The current path-group creation strategy is:

```text
top failing Vivado timing paths
-> recover per-net physical branch evidence with RapidWright
-> choose worst uncovered seed path
-> find best shared bottleneck on that seed
-> emit a Vivado path group covering only failing seed paths through that bottleneck
-> fall back to exact seed path when no shared bottleneck is proven/plausible
-> repeat
```

This prompt adds the fallback used only when branch evidence cannot produce a
usable branch anchor for the current seed path. It must not reintroduce broad
frontier discovery, nearby-path expansion, or arbitrary structural
neighborhoods.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 6 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for the revised failing-seed-only path-group algorithm,
    low-ambiguity fallback rules, width caps, diagnostics, and deferred work.
- `src/fpl26_agent/features/path_group_creation.py`
  - Prompt 1/5 data model and branch-based group creation loop.
- `src/fpl26_agent/features/vivado_timing.py`
  - Prompt 2 seed-pool export object and timing path record shape.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Prompt 3 branch extraction evidence and branch resolution statuses.
- `src/fpl26_agent/features/path_group_anchor_resolution.py`
  - Prompt 4 mapping from physical branch anchors to legal Vivado
    `emit_through` objects.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Focused benchmark entry point and the right place for a narrow fallback
    smoke mode or artifact.
- `tools/feature_extraction/README.md`
  - Existing feature extraction benchmark commands and artifact expectations.

If the Prompt 1-5 implementation files are absent or their contracts are not
implemented yet, report that the prompt sequence is out of order instead of
quietly implementing prior seams inside this prompt.

Useful focused tests to inspect or extend:

- `tests/unit/test_path_group_creation.py`
  - Current path-group model and branch clustering behavior, if present.
- `tests/unit/test_path_group_branch_extraction.py`
  - Branch evidence shape and failure statuses, if present.
- `tests/unit/test_path_group_anchor_resolution.py`
  - Legal `emit_through` resolution behavior, if present.
- `tests/unit/test_feature_extraction_timeline.py`
  - Timeline expectations if you add a benchmark operation name.
- `tests/unit/test_feature_extraction_limits.py`
  - CLI validation expectations if you add a new benchmark flag or policy.

Do not inspect broad historical docs or unrelated runtime/physopt code unless a
focused failure requires it.

## Context

Path groups must be built only from actual failing Vivado seed paths:

- no broad frontier discovery,
- no nearby-path expansion,
- no non-seed launch/capture boundaries,
- no arbitrary paths added because they share area or routing pressure,
- no temporary `set_false_path`,
- no active `group_path` mutation during discovery.

The important fixed parameters are:

```text
N_GROUPS = 5
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 100
MAX_GROUP_WIDTH = 512
```

The seed universe is the sorted failing setup seed pool from Vivado. Later group
creation may only cover paths from this seed universe. Prompt 5 should already
build groups by repeatedly selecting the worst uncovered failing path `P`,
trying branch-derived anchors first, and removing covered paths after a group is
created.

This prompt adds one narrow behavior:

```text
when branch evidence cannot produce a usable branch anchor for P,
try exact Vivado timing-object anchors from P before exact seed fallback
```

## When Fallback Is Allowed

Low-ambiguity Vivado-object fallback is allowed only when branch evidence cannot
decide a branch anchor for the current seed path `P`, for example:

- `P` has no resolved usable branch anchors,
- all candidate branch anchors on `P` fail legal `emit_through` resolution,
- branch extraction is unsupported or unavailable for the relevant path objects,
- branch evidence is missing in a way that prevents testing anchors on `P`.

The fallback must not be used merely because complete branch evidence found no
overlap. If branch evidence for `P` is usable and decisive, and no shared
branch/through companion exists, emit the exact seed-boundary fallback for `P`.

In other words:

```text
branch cluster exists
  -> use branch cluster

branch evidence is usable and proves isolation
  -> exact seed-boundary fallback

branch evidence cannot produce a usable anchor
  -> try low-ambiguity Vivado-object fallback

low-ambiguity fallback finds no valid object anchor
  -> exact seed-boundary fallback
```

If the existing Prompt 5 implementation does not expose enough reason metadata
to distinguish these cases, add a small explicit branch-attempt result or status
instead of inferring from incidental fields. Keep it local and simple. Useful
status names can include:

```text
branch_cluster_created
branch_no_companion_decisive
branch_no_usable_anchor
branch_emit_through_unavailable
branch_evidence_unavailable
```

Use local naming if a clearer existing convention exists.

## Fallback Anchors

Fallback anchors are exact Vivado timing objects from the current seed path `P`:

```text
ordered nets
ordered pins
ordered cells
```

For each candidate anchor:

```text
covered(anchor) = [
    Q for Q in uncovered
    if anchor in Q.ordered_nets_pins_or_cells
]
```

Use only anchors covering at least two failing seed paths including `P`.

Do not create paths outside the failing seed universe. Do not query Vivado for
nearby paths. Do not use RapidWright structural expansion in this prompt.

## Broad Object Rejection

Reject obviously broad or control-like fallback anchors:

- clock nets or pins,
- reset nets or pins,
- clock-enable nets or pins,
- global-control-looking objects,
- global or very-high-fanout objects if fanout evidence is available.

Implement this as a deterministic classifier. It can use existing repo helpers
if present, or a small local helper if needed. Tests must cover at least
clock-like, reset-like, enable-like, high-fanout-when-evidence-exists, and
ordinary data-object cases.

Do not make this classifier a fuzzy scoring system. It is a hard rejection gate
for fallback anchors that are too broad to represent a meaningful bottleneck.

## Deterministic Anchor Selection

Among valid fallback anchors, pick deterministically:

1. largest covered path count,
2. tie: largest `sum(-slack)` over covered paths,
3. tie: closest anchor position to the middle of `P` by timing-path object
   order,
4. tie: stable object key, such as `kind:name`.

For anchor position, use the index of the object in its ordered path-object list
from `P`. If different object kinds tie, normalize the middle-distance within
that kind's ordered list and then apply the stable object key tie-break.

## Group Construction

For a valid low-ambiguity fallback cluster:

```text
cluster_paths = covered(best_object_anchor)
from_set = unique startpoints of cluster_paths
to_set = unique endpoints of cluster_paths
emit_through = best_object_anchor as a legal Vivado object
```

The emitted internal group shape should remain compatible with branch-derived
groups. The fallback anchor is a Vivado object, not a physical branch resource.
Record this explicitly with fields such as:

```text
group_kind = clustered_through
match_anchor.kind = low_ambiguity_vivado_object
match_anchor.resource = <object kind/name>
emit_through.object_kind = net | pin | cell
emit_through.object_name = <Vivado object name>
evidence_source = low_ambiguity_vivado_object_fallback
```

Use local names if the existing model already has better equivalents.

Admission reasons should distinguish fallback admission from branch admission.
For example:

```text
seed_anchor
low_ambiguity_vivado_object_overlap
```

Do not reuse `proven_branch_overlap` for fallback paths because no physical
branch overlap has been proven by this seam.

## Width Cap

Apply the same width cap used by branch clusters:

```text
group_width = len(from_set) * len(to_set)
MAX_GROUP_WIDTH = 512
```

If the full fallback coverage exceeds the cap, shrink deterministically:

1. keep `P`,
2. add covered companion paths by rank while `group_width <= MAX_GROUP_WIDTH`,
3. skip paths that would exceed the cap.

If no companion path fits after applying the width cap, emit the exact
seed-boundary fallback instead of a one-path `-through` group.

Exact seed-boundary fallback remains:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
covered_seed_count = 1
covered_seed_paths = [P]
```

## Diagnostics And Serialization

Update the path-group serialization to make fallback behavior auditable. Each
group should still record the Prompt 5 diagnostics, and fallback groups should
add enough data to answer:

- why branch clustering was not used,
- which fallback anchors were rejected and why,
- which fallback anchor was selected,
- which paths were covered,
- whether width cap shrinking occurred.

Include or preserve these fields where the local model supports them:

```text
group name
group kind
seed path id/rank/slack/startpoint/endpoint
covered seed path ids/count
from_set
to_set
group_width
max_group_width
no_through_fallback
match_anchor kind/resource
emit_through object kind/name
evidence_source
branch attempt status
admission_reason per covered path
rejection samples for control-like/high-fanout/width/missing-object cases
```

The JSON artifact must remain stable and deterministic. Sort sets before
serialization.

Sanity checks should still ensure:

- every covered path belongs to the failing seed pool,
- the seed path `P` is always covered by its group,
- `from_set` and `to_set` are non-empty,
- `group_width` is correct and never exceeds `MAX_GROUP_WIDTH`,
- clustered groups have a non-empty `emit_through`,
- exact fallback groups have `no_through_fallback = true` and cover exactly
  one seed path,
- no exact duplicate group is emitted.

## Benchmark Smoke

Add or extend a narrow benchmark exercise for this seam. Prefer a dedicated
opt-in flag such as:

```text
--exercise-path-group-object-fallback
```

When enabled, the benchmark should:

- run after seed-pool export, branch extraction, anchor resolution, and
  branch-based clustering inputs are available,
- call the path-group builder with low-ambiguity fallback enabled,
- write a compact artifact such as:

```text
path_group_object_fallback_clusters.json
```

- add a timeline event with a clear operation name, for example:

```text
create_path_group_object_fallback_clusters
```

- record a short status summary in the benchmark summary or case logs.

This benchmark smoke must not create active Vivado path groups, run software
masking, invoke physopt, save output DCPs, or change DCP loading/checkpoint
behavior.

## Out Of Scope

Do not implement later seams in this prompt:

- generated Tcl emission,
- cheap resolution of generated Tcl selectors in Vivado,
- applying `group_path`,
- replacing the old production exact-selector flow,
- physopt recipe execution,
- controller promotion/rollback changes,
- new DCP loading behavior,
- new broad RapidWright structural discovery.

Do not change the seed-pool query shape unless a focused test proves the local
implementation is inconsistent with the already implemented prompt contracts.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/path_group_creation.py`
  - Add fallback object-anchor selection, admission, width-cap handling, and
    serialization fields.
- `tests/unit/test_path_group_object_fallback.py`
  - New focused tests are preferred if the existing test file would become too
    large.
- `tests/unit/test_path_group_creation.py`
  - Acceptable alternative place for focused tests if that is the local pattern.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the opt-in smoke flag/artifact/timeline event.
- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs one-line
    documentation.
- `tests/unit/test_feature_extraction_limits.py`
  - Only if you add new CLI validation or limit policy names.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if timeline expectations need a narrow update.

Any additional file change must be justified in the final response and must
stay strictly tied to Prompt 6.

## Unit Test Requirements

Add focused tests for the new fallback contract.

Cover at least:

- fallback is used when seed `P` has no resolved usable branch anchors and an
  exact Vivado timing object from `P` covers at least two uncovered failing seed
  paths,
- fallback is not used when branch clustering succeeds,
- fallback is not used when usable branch evidence decisively proves the seed
  path is isolated,
- exact seed-boundary fallback is emitted when no object anchor covers at least
  two paths,
- clock-like, reset-like, and enable-like anchors are rejected,
- very-high-fanout anchors are rejected when fanout evidence is available,
- ordinary data nets/pins/cells are accepted when they meet coverage rules,
- deterministic anchor selection follows:

```text
largest covered path count
tie: largest sum(-slack)
tie: closest to middle of P
tie: stable object key
```

- width cap shrinking keeps `P`, admits companions by rank, and never exceeds
  `MAX_GROUP_WIDTH`,
- fallback groups only cover paths from the failing seed universe,
- covered fallback paths are removed before creating the next group,
- serialized fallback diagnostics are stable and JSON-compatible.

Run focused tests, adjusting file names to match where you placed coverage:

```powershell
python -m pytest tests\unit\test_path_group_object_fallback.py -q
```

Also run relevant existing regression tests:

```powershell
python -m pytest tests\unit\test_path_group_creation.py tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with object fallback enabled.
Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if the preferred
DCP is unavailable.

Example command, assuming the suggested flag name:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_6_object_fallback_$stamp" `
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
  --exercise-path-group-branch-clustering `
  --exercise-path-group-object-fallback
```

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status,
- case `logs/timeline.md`,
- `path_group_object_fallback_clusters.json`,
- earlier seam artifacts used as inputs, such as seed-pool, branch-extraction,
  anchor-resolution, and branch-clustering artifacts,
- existing old production artifacts such as `candidate_path_group_snapshot.json`,
  `vivado_critical_paths.json`, and `final_feature_matrix.json`.

Success for this prompt means:

- the new artifact exists and parses as JSON,
- groups cover only failing seed paths,
- no group exceeds `MAX_GROUP_WIDTH`,
- fallback groups clearly record branch-attempt status and fallback evidence,
- object fallback is used only when branch evidence cannot produce a usable
  branch anchor,
- exact seed fallback remains for branch-decisive isolated paths,
- control-like and high-fanout rejection diagnostics appear when those objects
  are encountered,
- existing old production exact-selector benchmark artifacts still write,
- no DCP loading, checkpoint, runtime, or physopt behavior changed.

If the real benchmark DCP does not naturally exercise a fallback group, try the
other small DCP once. If neither benchmark case naturally exercises fallback,
document that the benchmark proved integration/artifact behavior and that the
actual fallback branch was covered by focused unit tests. Do not claim real-DCP
fallback proof from a case that did not trigger fallback.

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
fallback admission, branch-attempt status, seed-only coverage, width caps,
artifact writing, imports, or existing exact-selector artifacts.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples,
or other authoritative sources to verify implementation details.

If you depend on exact Vivado object behavior, RapidWright fanout evidence, or
existing benchmark artifact semantics, verify those APIs locally or against
official documentation. Do not rely on memory for external API behavior.

Mention any external sources used in the final response.

## Completion Criteria

You may finish only when:

- low-ambiguity Vivado-object fallback is implemented behind the correct
  branch-attempt conditions,
- fallback anchors are exact Vivado timing objects from the current seed path,
- broad/control-like/high-fanout fallback anchors are rejected deterministically,
- fallback anchor selection uses the required deterministic tie-breaks,
- width cap behavior is applied to fallback clusters,
- exact seed-boundary fallback remains the result for branch-decisive isolated
  paths and for object fallback failures,
- serialization and diagnostics make fallback behavior auditable,
- changes are limited to the files required for Prompt 6,
- relevant requirements from `context.md` are preserved,
- any external API or tool behavior used by the implementation has been
  verified,
- focused unit tests pass,
- the lightweight feature extraction benchmark fallback smoke passes, or a real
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
