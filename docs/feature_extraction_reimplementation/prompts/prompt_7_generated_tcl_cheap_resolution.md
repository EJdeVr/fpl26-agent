Prompt 7

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement generated Tcl rendering and cheap Vivado object resolution for the new
critical-path path-group predicates.

This prompt corresponds to Seam 7 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This prompt consumes the groups created by Prompts 1-6 and produces:

- deterministic generated `group_path` Tcl text,
- a cheap resolution result proving the referenced Vivado objects resolve
  non-empty,
- a lightweight benchmark artifact for inspection.

It must not apply active path groups during discovery. The generated Tcl may
contain `group_path` commands as text for later use, but the cheap-resolution
step must not execute those `group_path` commands.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 7 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for generated Tcl shape, cheap resolution requirements,
    duplicate predicates, width caps, group metadata, and out-of-scope behavior.
- `src/fpl26_agent/features/path_group_creation.py`
  - Prompt 1-6 generated group model, group kinds, `from_set`, `to_set`,
    `emit_through`, fallback fields, diagnostics, and serialization.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Current old exact-selector Tcl renderer/validation API. Reuse useful Tcl
    quoting/session patterns, but do not preserve old exact-selector
    assumptions in the new renderer.
- `tcl/feature_extraction.tcl`
  - Existing object-resolution helpers, status-record formatting helpers, and
    old generated path-group validation Tcl. Add the cheap-resolution proc in
    the same style, but keep it separate from the old active `group_path`
    validation proc.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Focused benchmark entry point and the right place for a narrow generated
    Tcl/cheap-resolution smoke mode or artifact.
- `tools/feature_extraction/README.md`
  - Existing feature extraction benchmark commands and artifact expectations.

If the Prompt 1-6 implementation files are absent or their contracts are not
implemented yet, report that the prompt sequence is out of order instead of
quietly implementing prior seams inside this prompt.

Useful focused tests to inspect or extend:

- `tests/unit/test_path_group_creation.py`
  - Group predicate model and serialization behavior.
- `tests/unit/test_path_group_object_fallback.py`
  - Low-ambiguity fallback group shape, if present.
- `tests/unit/test_feature_extraction_limits.py`
  - CLI/limit validation expectations if you add new public knobs.
- `tests/unit/test_feature_extraction_timeline.py`
  - Timeline expectations if you add a benchmark operation name.

Do not inspect broad historical docs or unrelated runtime/physopt code unless a
focused failure requires it.

## Context

The final strategy builds path groups only from actual failing Vivado seed
paths:

```text
top failing Vivado timing paths
-> recover per-net physical branch evidence with RapidWright
-> choose the worst uncovered seed path
-> find the best shared bottleneck on that seed path
-> emit a Vivado path group covering only failing seed paths through that bottleneck
-> fall back to an exact seed path when no shared bottleneck is proven or plausible
-> repeat
```

This prompt does not choose seed paths, recover RapidWright branch evidence, or
cluster paths. It renders and resolves the already-created group predicates.

The important fixed parameters remain:

```text
N_GROUPS = 5
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 100
MAX_GROUP_WIDTH = 512
```

Every group covered path must come from the failing seed pool. Generated Tcl
must use only the seed-path startpoints/endpoints in the group `from_set` and
`to_set`, plus the selected `emit_through` object for clustered groups.

## Group Shapes To Support

Support the two final group shapes from `context.md`.

### Clustered Bottleneck Group

A clustered group has:

```text
group_kind = critical_path_branch_cluster, or the local clustered-through kind
no_through_fallback = false
from_set = covered seed path STARTPOINT_PIN values
to_set = covered seed path ENDPOINT_PIN values
emit_through.object_kind = net | pin | cell
emit_through.object_name = <Vivado object name>
group_width = len(from_set) * len(to_set)
```

Generated Tcl must resolve:

```text
FROM    -> get_pins
TO      -> get_pins
THROUGH -> get_nets, get_pins, or get_cells depending on emit_through kind
```

and render:

```tcl
group_path -name PG_AUTO_i \
  -from    $PG_AUTO_i_FROM \
  -through $PG_AUTO_i_THROUGH \
  -to      $PG_AUTO_i_TO
```

### Exact Seed-Boundary Fallback

An exact fallback group has:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
covered_seed_count = 1
emit_through = null
match_anchor = null
from_set = [seed STARTPOINT_PIN]
to_set = [seed ENDPOINT_PIN]
```

Generated Tcl must resolve:

```text
FROM -> get_pins
TO   -> get_pins
```

and render:

```tcl
group_path -name PG_AUTO_i \
  -from $PG_AUTO_i_FROM \
  -to   $PG_AUTO_i_TO
```

Do not render `-through` for exact fallback groups.

## Generated Tcl Requirements

Create a deterministic renderer for the new group objects. The exact API can
follow local style. Clear names would be:

```python
render_generated_path_group_tcl(...)
render_generated_path_groups_tcl(...)
GeneratedPathGroupTcl
```

The renderer should produce stable JSON-compatible metadata including:

```text
group name
group kind
generated Tcl text
from_set
to_set
emit_through object kind/name for clustered groups
no_through_fallback
group_width
MAX_GROUP_WIDTH
covered seed path ids
```

Sort `from_set` and `to_set` deterministically before rendering unless the local
group model intentionally preserves a canonical order. Use existing Tcl quoting
helpers such as `tcl_word` and `tcl_list_word`; do not build Tcl by unsafe string
concatenation of raw Vivado object names.

Generated variable names must be deterministic and safe. If group names are
already restricted to a safe form such as `PG_AUTO_i`, use them directly. If not,
introduce a tiny sanitization helper and test it.

Reject invalid groups before rendering:

- missing or empty group name,
- empty `from_set`,
- empty `to_set`,
- `group_width != len(from_set) * len(to_set)`,
- `group_width > MAX_GROUP_WIDTH`,
- clustered group without `emit_through`,
- clustered group with unsupported `emit_through.object_kind`,
- exact fallback group with any non-null `emit_through`,
- exact fallback group covering anything other than one seed path,
- exact duplicate predicate.

A group is an exact duplicate if it has the same:

```text
group_kind
covered seed path ids
from_set
to_set
emit_through object kind
emit_through object name
no_through_fallback flag
```

Overlap between different groups is allowed. Only exact duplicates are rejected.

## Cheap Vivado Resolution

Add a cheap Vivado resolution path for generated groups. It should prove that
the objects referenced by the generated Tcl resolve non-empty without executing
the `group_path` commands.

For a clustered group, require:

```text
FROM resolves non-empty
TO resolves non-empty
THROUGH resolves non-empty
group_width <= MAX_GROUP_WIDTH
```

For an exact fallback group, require:

```text
FROM resolves non-empty
TO resolves non-empty
group_width <= MAX_GROUP_WIDTH
```

Use the resolver matching the `emit_through` object kind:

```text
net  -> get_nets
pin  -> get_pins
cell -> get_cells
```

The Tcl proc should follow existing status-record/error style. A clear shape
would be:

```text
FPL26_FEATURE_GENERATED_PATH_GROUP_RESOLUTION schema_version=1 ...
FPL26_FEATURE_GENERATED_PATH_GROUP_RECORD schema_version=1 ...
```

Header fields should include:

```text
schema_version
status
source = Vivado generated path-group Tcl cheap resolution
group_count
max_group_width
```

Per-group fields should include:

```text
schema_version
status
group_name
group_kind
no_through_fallback
from_count
to_count
through_count
through_kind
through_name
group_width
max_group_width
duplicate_predicate
reason/message on failure
```

Use local field names if a nearby parser convention is already established, but
keep the result easy to inspect and stable in JSON.

The cheap-resolution Tcl must not contain or execute:

```tcl
set_false_path
group_path
report_timing -group
```

inside the new cheap-resolution proc.

The old active path-group validation proc may remain in the file if still used
by the old production extractor before later seams. Do not weaken old behavior
accidentally. Tests should inspect the new proc body specifically, not simply
grep the entire Tcl file.

## Python Public API

Add a Python API for the new generated Tcl and cheap-resolution contract. Clear
names would be:

```python
render_generated_path_group_tcl(...)
render_generated_path_groups_tcl(...)
cheap_resolve_generated_path_groups(...)
parse_generated_path_group_resolution_output(...)
GeneratedPathGroupTclExport
GeneratedPathGroupResolutionExport
```

Use local naming if the repository already has a better pattern.

The public cheap-resolution function must:

- validate the generated group objects before running Tcl,
- validate count/cap inputs before running Tcl using the repository's feature
  extraction limit policy if new limits are introduced,
- call the new Tcl cheap-resolution proc,
- parse records into a structured object,
- reject missing header records,
- reject duplicate header records,
- reject duplicate group records,
- reject mismatched group counts,
- reject unsupported `through_kind`,
- reject mismatched width metadata,
- preserve generated Tcl text in the JSON-compatible artifact.

Keep the old `validate_vivado_path_groups(...)` API working if it is still used
by the old exact-selector production flow before Seam 10. This prompt should add
the new path-group renderer/resolver without causing unrelated extraction
artifacts to disappear.

## Benchmark Smoke

Add or extend a narrow benchmark exercise for this seam. Prefer a dedicated
opt-in flag such as:

```text
--exercise-path-group-tcl-resolution
```

When enabled, the benchmark should:

- run after seed-pool export, branch extraction, anchor resolution, branch
  clustering, and low-ambiguity fallback inputs are available,
- render generated Tcl for the new groups,
- run cheap Vivado object resolution without creating active path groups,
- write compact artifacts such as:

```text
path_group_generated_tcl.json
path_group_tcl_resolution.json
```

- add a timeline event with a clear operation name, for example:

```text
resolve_generated_path_group_tcl
```

- record a short status summary in the benchmark summary or case logs.

This benchmark smoke must not run software masking, invoke physopt, save output
DCPs, or change DCP loading/checkpoint behavior.

## Out Of Scope

Do not implement later seams in this prompt:

- full end-to-end benchmark checkpoint beyond this focused smoke,
- predicate-based RapidWright representative path/enrichment integration,
- replacing the full production extractor sequence,
- controller/runtime path-group selection,
- physopt recipe execution,
- promotion/rollback changes,
- cleanup of old exact-selector extraction code.

Do not create active Vivado path groups during discovery. Do not use
`report_timing -group` as a required production validation step for the new
groups. Do not touch DCP loading or checkpoint behavior.

## Likely Files To Change

Expected changes should be limited to:

- `src/fpl26_agent/features/path_group_creation.py`
  - Add generated Tcl metadata helpers if that best fits the local model.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Add the new renderer/cheap-resolution API or a small wrapper around it.
- `tcl/feature_extraction.tcl`
  - Add cheap object-resolution Tcl procs and records in the existing style.
- `tests/unit/test_path_group_tcl_generation.py`
  - New focused tests for rendering and validation are preferred if the
    existing test files would become too large.
- `tests/unit/test_vivado_path_group_resolution.py`
  - New focused tests for parser/Tcl contract behavior, if useful.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the opt-in smoke flag/artifact/timeline event.
- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs one-line
    documentation.
- `tests/unit/test_feature_extraction_limits.py`
  - Only if you add new limit policy names or CLI validation.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if timeline expectations need a narrow update.

Any additional file change must be justified in the final response and must
stay strictly tied to Prompt 7.

## Unit Test Requirements

Add focused tests for the generated Tcl and cheap-resolution contract.

Cover at least:

- Tcl generation for a clustered group with net `emit_through`,
- Tcl generation for a clustered group with pin `emit_through`,
- Tcl generation for a clustered group with cell `emit_through`,
- Tcl generation for an exact seed-boundary fallback group,
- renderer rejects empty `from_set`,
- renderer rejects empty `to_set`,
- renderer rejects clustered groups with missing `emit_through`,
- renderer rejects unsupported `emit_through.object_kind`,
- renderer rejects exact fallback groups with non-null `emit_through`,
- renderer rejects groups whose `group_width` does not equal
  `len(from_set) * len(to_set)`,
- renderer rejects `group_width > MAX_GROUP_WIDTH`,
- renderer rejects exact duplicate predicates,
- generated Tcl uses only covered seed-path startpoints/endpoints,
- generated Tcl uses `get_nets`, `get_pins`, or `get_cells` according to the
  `emit_through` object kind,
- generated Tcl preserves safe Tcl quoting for object names with Tcl-sensitive
  characters,
- parser accepts a valid cheap-resolution output,
- parser rejects missing header,
- parser rejects duplicate header,
- parser rejects duplicate group record,
- parser rejects group-count mismatch,
- parser rejects unsupported `through_kind`,
- parser rejects mismatched width metadata,
- Tcl contract test confirms the new cheap-resolution proc resolves objects but
  does not execute `set_false_path`, `group_path`, or `report_timing -group`.

Run focused tests, adjusting file names to match where you placed coverage:

```powershell
python -m pytest tests\unit\test_path_group_tcl_generation.py tests\unit\test_vivado_path_group_resolution.py -q
```

Also run relevant existing regression tests:

```powershell
python -m pytest tests\unit\test_path_group_creation.py tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with generated Tcl cheap
resolution enabled. Prefer `vexriscv_re-place_2025.1`; use
`amd_mini-isp_2025.1` if the preferred DCP is unavailable.

Example command, assuming the suggested flag name:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_7_tcl_resolution_$stamp" `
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
  --exercise-path-group-object-fallback `
  --exercise-path-group-tcl-resolution
```

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status,
- case `logs/timeline.md`,
- `path_group_generated_tcl.json`,
- `path_group_tcl_resolution.json`,
- earlier seam artifacts used as inputs, such as seed-pool, branch-extraction,
  anchor-resolution, branch-clustering, and object-fallback artifacts,
- existing old production artifacts such as `candidate_path_group_snapshot.json`,
  `vivado_critical_paths.json`, and `final_feature_matrix.json`.

Success for this prompt means:

- generated Tcl artifact exists and parses as JSON,
- cheap-resolution artifact exists and parses as JSON,
- every generated group has non-empty resolved FROM and TO sets,
- clustered groups have non-empty resolved THROUGH sets,
- no group exceeds `MAX_GROUP_WIDTH`,
- exact fallback groups have no `-through`,
- duplicate predicates are rejected before artifact success,
- cheap resolution did not execute active `group_path` objects,
- existing old production exact-selector benchmark artifacts still write,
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

Benchmark failures must be investigated. Do not ignore failures that affect Tcl
rendering, object resolution, duplicate detection, width caps, artifact writing,
imports, or existing exact-selector artifacts.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples,
or other authoritative sources to verify implementation details.

If you depend on exact Vivado `group_path`, `get_pins`, `get_nets`, or
`get_cells` behavior, verify the exact APIs locally or against official AMD
Vivado Tcl documentation. Do not rely on memory for external API behavior.

Mention any external sources used in the final response.

## Completion Criteria

You may finish only when:

- generated Tcl rendering exists for clustered net/pin/cell `emit_through`
  groups,
- generated Tcl rendering exists for exact seed-boundary fallback groups,
- renderer validates from/to/through/width/group-kind invariants before
  producing success artifacts,
- exact duplicate predicates are rejected deterministically,
- cheap Vivado resolution verifies FROM, TO, and THROUGH objects without
  executing active `group_path` commands,
- cheap-resolution parser/dataclass/artifact shape is implemented,
- changes are limited to the files required for Prompt 7,
- relevant requirements from `context.md` are preserved,
- any external API or tool behavior used by the implementation has been
  verified,
- focused unit tests pass,
- the lightweight feature extraction benchmark Tcl-resolution smoke passes, or
  a real environment blocker is investigated and reported,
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