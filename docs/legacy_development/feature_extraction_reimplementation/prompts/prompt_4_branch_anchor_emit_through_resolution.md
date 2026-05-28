Prompt 4

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement the branch-anchor and legal Vivado `emit_through` resolution seam for
the new path-group creation flow.

This prompt corresponds to Seam 4 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This prompt bridges Prompt 3 physical branch evidence to Vivado objects that can
eventually be used in generated `group_path -through` Tcl. It should create
deterministic branch-anchor candidates, associate each usable anchor with an
ordered set of legal Vivado object candidates, cheap-resolve those objects in
Vivado, and produce a structured artifact.

It must not choose final path groups yet.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 4 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for branch anchors, `match_anchor`, `emit_through`, branch
    relation terminology, and deferred clustering behavior.
- `src/fpl26_agent/features/path_group_creation.py`
  - Prompt 1 data model, group kinds, object kinds, anchor/admission constants,
    and deterministic ID style. Extend this contract if needed; do not replace
    it with a new incompatible model.
- `src/fpl26_agent/features/vivado_timing.py`
  - Prompt 2 seed-pool export and timing path segment evidence.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Prompt 3 branch extraction report, segment statuses, PIP/node resource
    fields, and cache diagnostics. If Prompt 3 used a different local module
    name, read that module instead.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Existing Tcl quoting helpers, exact object resolution style, and old
    generated path-group validation code. Use as context; do not preserve old
    exact-selector assumptions in the new anchor model.
- `tcl/feature_extraction.tcl`
  - Existing exact pin resolver, exact name filters, record emission style, and
    path-group validation Tcl. Add only the cheap object-resolution support
    needed for this seam.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Focused benchmark entry point and the right place for an opt-in anchor
    resolution smoke/artifact.
- `tools/feature_extraction/README.md`
  - Benchmark invocation and artifact expectations if you add a user-facing
    flag.

If Prompt 1, Prompt 2, or Prompt 3 implementation files are absent, report that
the prompt sequence is out of order instead of quietly implementing those seams
inside this prompt.

Useful focused tests to inspect:

- `tests/unit/test_path_group_creation.py`
  - Prompt 1 data-model and constant expectations.
- `tests/unit/test_vivado_timing_seed_pool.py`
  - Prompt 2 seed-pool and per-net segment fixtures.
- `tests/unit/test_path_group_branch_extraction.py`
  - Prompt 3 branch extraction report fixtures.
- `tests/unit/test_tcl_contracts.py`
  - Existing source-level Tcl contract checks.
- `tests/unit/test_feature_extraction_timeline.py`
  - Timeline expectations if you add a benchmark operation name.

Do not inspect broad historical docs, unrelated runtime/physopt code, or the
Java worker unless a focused failure requires it.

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

Prompt 2 exports failing seed paths and per-net timing source/sink segments.
Prompt 3 recovers RapidWright physical branch evidence for those segments.

This prompt consumes only those existing seed and branch artifacts. It must not
run another timing-path discovery query and must not admit any path outside the
failing seed pool.

The key bridge is:

```text
match_anchor = physical PIP/node/branch resource
emit_through = legal Vivado net/pin/cell associated with the anchor
```

`match_anchor` is used by later prompts to compare branch overlap between seed
paths. It may be a PIP, node, ordered PIP sequence, or branch signature.

`emit_through` is the Vivado object that can eventually appear in generated Tcl:

```tcl
group_path -name PG_AUTO_i \
  -from    $from_set_i \
  -through $emit_through_i \
  -to      $to_set_i
```

Branch resources are matching evidence. They are not assumed to be directly
legal `group_path -through` objects.

## Branch Anchor Contract

A branch anchor is a physical resource on a resolved timing segment.

For every resolved branch segment from Prompt 3, create possible match anchors:

- PIP anchor,
- node anchor, if node names are available and useful,
- branch signature anchor,
- net-segment anchor.

Each anchor must keep enough provenance to audit and later compare it:

```text
seed path id
seed path rank
segment index
net name
timing source pin
timing sink pin
anchor kind
anchor resource name or signature
anchor position/order on the seed path
branch resource counts
Prompt 3 branch status/provenance
```

Use deterministic IDs and ordering. A good shape is:

```text
anchor_key = anchor_kind + physical_resource_identity
anchor_instance_id = stable hash of path_id, segment_index, anchor_kind, resource
```

The exact names may follow local Prompt 1 style, but the same branch resource
must produce the same comparable anchor key wherever it appears.

Do not create branch anchors from unresolved Prompt 3 segments. Preserve
diagnostics for unresolved segments, but do not pretend they contain physical
branch evidence.

## Emit-Through Candidate Contract

Every usable anchor must be tied to a legal Vivado object candidate from the
same timing segment. Do not use unrelated nearby objects or broad structural
neighbors.

Prefer `emit_through` object kinds in this order:

```text
precise timing pin, if available and meaningful
net
cell
```

Practical deterministic candidate order:

1. Timing sink pin from the segment, if non-empty and present in the seed path's
   ordered pins.
2. Timing source pin from the segment, if non-empty, present in the seed path's
   ordered pins, and different from the sink pin.
3. Segment net name, if non-empty and present in the seed path's ordered nets.
4. Cell parsed from the sink pin name.
5. Cell parsed from the source pin name, if different from the sink cell.

If local Prompt 1/2/3 data exposes a more precise position-aware pin choice,
use it, but document the policy in the artifact. Do not choose a pin, net, or
cell that is not tied to the same timing segment.

If no legal `emit_through` can be resolved for an anchor, that anchor cannot
create a clustered group in later seams. It may remain in diagnostics as
unusable, but it must not be returned as a usable clustered anchor.

## Cheap Vivado Resolution

The chosen `emit_through` object must be cheap-resolved in Vivado before later
group emission:

```text
net  -> get_nets
pin  -> get_pins
cell -> get_cells
```

Implement a stream-friendly resolver shape. A clear Tcl proc name would be:

```text
fpl26_resolve_path_group_emit_through_objects
```

The exact interface can follow local style, but it should:

1. Validate object kind is exactly `net`, `pin`, or `cell`.
2. Validate object name is non-empty.
3. Resolve by exact Vivado object name.
4. Deduplicate repeated `(kind, name)` lookups deterministically.
5. Emit one parseable record per requested object or anchor/object pair.
6. Emit a header record with requested/resolved/unresolved/ambiguous counts.
7. Emit an error record using the existing feature-extraction Tcl error style
   on Tcl failure.

Use existing exact-name filter helpers where possible. Object resolution should
be exact, not a wildcard lookup.

Suggested record shape:

```text
FPL26_FEATURE_EMIT_THROUGH_RESOLUTION_EXPORT
  schema_version=1
  status=ok
  source=Vivado get_pins/get_nets/get_cells
  requested_object_count=<N>
  resolved_object_count=<N>
  unresolved_object_count=<N>
  ambiguous_object_count=<N>

FPL26_FEATURE_EMIT_THROUGH_RESOLUTION
  schema_version=1
  anchor_instance_id=<id>
  object_kind=pin|net|cell
  object_name=<Vivado name>
  getter=get_pins|get_nets|get_cells
  status=resolved|unresolved|ambiguous
  resolved_name=<Vivado name when resolved>
  resolved_count=<count>
```

Equivalent deterministic formats are fine if they are easy to parse and test.

Do not use any of the following in this seam:

```text
group_path
report_timing -group
get_timing_paths per candidate object
set_false_path
phys_opt_design
```

This is object resolution only.

## Required Python Shape

Extend the Prompt 1/3 Python path-group modules with a small public API. Clear
names would be:

```python
build_branch_anchor_candidates(...)
resolve_branch_anchor_emit_throughs(...)
parse_emit_through_resolution_output(...)
PathGroupBranchAnchorResolution
```

Use local naming if there is a better established pattern, but keep the API
separate from later clustering and generated Tcl.

The Python layer should:

- validate seed path IDs in the Prompt 3 branch report refer to Prompt 2 seed
  paths,
- validate resolved branch segments contain deterministic PIP or node/resource
  evidence before creating PIP/node anchors,
- derive branch signature and net-segment anchors deterministically,
- derive ordered `emit_through` candidates only from the same timing segment,
- call the cheap Vivado resolver once for the unique candidate objects or
  anchor/object pairs,
- reject or mark unusable anchors whose best candidate is unresolved or
  ambiguous,
- choose the first resolved `emit_through` according to the configured
  preference order,
- preserve diagnostics for unresolved candidates without silently promoting
  broad fallbacks,
- serialize a stable JSON-compatible artifact.

The artifact should include at least:

```text
schema_version
source artifacts / source versions
seed_pool metadata
branch_extraction metadata
anchor_count
usable_anchor_count
unusable_anchor_count
candidate_emit_through_count
resolved_emit_through_count
unresolved_emit_through_count
ambiguous_emit_through_count
anchors
resolution diagnostics
```

Each usable anchor should include:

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
emit_through_candidate_policy
```

Each unusable anchor should include a reason such as:

```text
no_emit_through_candidate
emit_through_unresolved
emit_through_ambiguous
missing_branch_resources
unsupported_anchor_kind
```

## Benchmark Smoke

Add a narrow benchmark exercise for this seam. A clear opt-in flag would be:

```text
--exercise-path-group-anchor-resolution
```

When enabled, the benchmark should:

- require or trigger Prompt 2 seed-pool export,
- require or trigger Prompt 3 branch extraction,
- run this prompt's branch-anchor and emit-through resolution once,
- write a compact artifact such as:

```text
path_group_anchor_resolution.json
```

- add a timeline event with a clear operation name, for example:

```text
resolve_path_group_branch_anchors
```

- record a short status summary in the benchmark summary or case logs.

This smoke should only prove that physical branch evidence can be tied to legal
Vivado `-through` objects on a real DCP. It must not choose final groups, run
software masking, emit `group_path`, invoke physopt, or mutate the DCP.

## Out Of Scope

Do not implement later seams in this prompt:

- branch overlap classification between different seed paths,
- proven/plausible admission,
- choosing the best anchor for a seed path,
- width-capped group creation,
- low-ambiguity Vivado-object fallback,
- generated `group_path` Tcl,
- production replacement of old exact-selector groups,
- controller-loop changes,
- physopt recipe changes,
- DCP loading/checkpoint ownership changes.

Do not remove old exact-selector production behavior. Existing exact-selector
artifacts and old benchmark behavior must keep working.

## Likely Files To Change

Expected code changes:

- `src/fpl26_agent/features/path_group_creation.py`
  - Add or extend branch anchor, `emit_through`, and resolution data models.
- Prompt 3 branch extraction module, likely:
  - `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Only if the anchor builder naturally belongs beside the branch report
    parser; keep it modular.
- `src/fpl26_agent/features/vivado_path_groups.py` or a new focused module
  - Add cheap emit-through resolver Python API/parser if it fits better there.
- `tcl/feature_extraction.tcl`
  - Add the cheap `net`/`pin`/`cell` object resolver and records.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the opt-in anchor-resolution smoke/artifact path.
- Focused unit tests, likely:
  - `tests/unit/test_path_group_anchor_resolution.py`
  - additions to `tests/unit/test_tcl_contracts.py`
  - additions to `tests/unit/test_feature_extraction_timeline.py` only if
    needed for the new benchmark event/flag.

Possible small changes:

- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs one-line
    documentation.
- `src/fpl26_agent/feature_extraction_limits.py`
  - Only if you add new named caps for emitted anchor/object diagnostics.

Any additional file change must be justified in the final response and must
stay tied to Prompt 4.

## Unit Test Requirements

Add focused tests for the new anchor and resolution contract.

Cover at least:

- Branch report fixture with one resolved segment creates:
  - PIP anchors,
  - node anchors when node names exist,
  - branch signature anchor,
  - net-segment anchor.
- Unresolved Prompt 3 segments do not create usable branch anchors.
- Anchor keys and instance IDs are deterministic.
- Anchor ordering is stable by seed path rank, path ID, segment index, anchor
  kind preference, branch resource order, and stable resource name.
- Emit-through candidates are derived only from the same timing segment.
- Emit-through candidate preference is:
  - precise pin,
  - net,
  - cell.
- Python resolver selects the first resolved non-ambiguous candidate.
- Python resolver marks anchors unusable when every candidate is unresolved or
  ambiguous.
- Parser accepts a valid Tcl resolution output containing:
  - one header,
  - resolved pin, net, and cell records,
  - unresolved and ambiguous records.
- Parser rejects:
  - missing header,
  - duplicate header,
  - duplicate record for the same anchor/object when duplicates are not allowed,
  - unknown object kind,
  - unknown getter,
  - unknown resolution status,
  - mismatched header counts.
- Tcl contract test confirms the new resolver uses:

```text
get_pins
get_nets
get_cells
```

and does not include:

```text
group_path
report_timing -group
get_timing_paths
set_false_path
```

inside the emit-through resolver proc.

Run focused tests:

```powershell
python -m pytest tests\unit\test_path_group_anchor_resolution.py tests\unit\test_tcl_contracts.py -q
```

Also run Prompt 1/2/3 focused regressions if those tests exist:

```powershell
python -m pytest tests\unit\test_path_group_creation.py tests\unit\test_vivado_timing_seed_pool.py tests\unit\test_path_group_branch_extraction.py -q
```

Run timeline/limit tests if you add or change flags/limit policies:

```powershell
python -m pytest tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with anchor resolution enabled.
Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if the preferred
DCP is unavailable.

Example command, assuming the suggested flag names:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_4_anchor_resolution_$stamp" `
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
  --exercise-path-group-anchor-resolution
```

If Prompt 2 or Prompt 3 used different flag names, use the local names and
record the exact command in the final response.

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
- new `path_group_anchor_resolution.json`,
- existing `candidate_path_group_snapshot.json`,
- existing `vivado_critical_paths.json`,
- existing `final_feature_matrix.json`.

Success for this prompt means:

- the new anchor artifact exists and parses as JSON,
- anchor counts are consistent with resolved branch segments,
- unresolved branch segments do not silently create usable anchors,
- every usable anchor has `match_anchor` physical evidence,
- every usable anchor has a resolved non-ambiguous `emit_through` of kind
  `pin`, `net`, or `cell`,
- resolver metadata shows the correct Vivado getter for each object kind,
- unresolved/ambiguous emit-through candidates are explicitly reported,
- no anchor is tied to an unrelated or broad fallback object,
- existing old production exact-selector artifacts still write,
- no DCP loading, checkpoint, runtime, or physopt behavior changed.

If the selected DCP yields no resolved branch segments, investigate whether this
is expected from Prompt 3 diagnostics. Prefer another small DCP with resolved
segments before treating an empty anchor smoke as sufficient.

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
seed-pool export, RapidWright branch extraction, anchor generation,
emit-through resolution, parser validation, existing exact-selector artifacts,
imports, or benchmark artifact writing.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify implementation details.

For this prompt, verify external behavior when it affects correctness:

- AMD Vivado Tcl `group_path -through` accepted object types and semantics.
- Vivado `get_pins`, `get_nets`, and `get_cells` exact-name resolution behavior.
- Vivado object `NAME` property behavior for pins, nets, and cells.

Prefer official AMD Vivado Tcl documentation when available. Do not rely on
memory for Vivado API behavior. Mention any external sources used in the final
response.

## Completion Criteria

You may finish only when:

- branch anchors are generated deterministically from Prompt 3 resolved branch
  segments,
- unresolved branch segments do not become usable anchors,
- each usable anchor has a `match_anchor` and a resolved legal `emit_through`
  object,
- `emit_through` candidates are derived only from the same timing segment,
- cheap Vivado object resolution exists for `pin`, `net`, and `cell`,
- object resolution records include requested/resolved/unresolved/ambiguous
  counts,
- parsers reject malformed or inconsistent resolution output,
- the benchmark opt-in writes `path_group_anchor_resolution.json` or the chosen
  equivalent artifact,
- changes are limited to the files required for Prompt 4,
- relevant requirements from `context.md` are preserved,
- any external Vivado API behavior used by the implementation has been verified,
- focused unit tests pass,
- the lightweight benchmark anchor-resolution smoke passes, or a real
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