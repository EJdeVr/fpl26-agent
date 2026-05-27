Prompt 2

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work
## Objective

Implement the Vivado export seam for the new path-group creation flow:

```text
fixed seed pool timing paths
+ cheap legal launch/capture boundary name inventory
```

This prompt corresponds to Seam 2 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This prompt should make the seed pool and legal boundary sets available as a
structured, parsed Python object and as a lightweight benchmark artifact. It
should not build hourglass path groups yet.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 2 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for fixed seed-pool query semantics and legal boundary set
    requirements.
- `tcl/feature_extraction.tcl`
  - Current Vivado timing export procs, record formatting helpers, timing-path
    record emission, and old selector/path-group validation Tcl.
- `src/fpl26_agent/features/vivado_timing.py`
  - Current Python timing-export public API, parser, dataclasses, validation
    style, Tcl invocation style, and tests to extend.
- `src/fpl26_agent/features/extraction.py`
  - Current production feature extraction flow. Read it to understand where the
    old `export_vivado_critical_paths` call is used, but do not broadly rewrite
    the flow in this prompt.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Focused benchmark entry point and the right place for a narrow export smoke
    mode or artifact.
- `tools/feature_extraction/README.md`
  - Existing feature extraction benchmark command and artifact expectations.

If Prompt 1 has already added:

```text
src/fpl26_agent/features/path_group_creation.py
tests/unit/test_path_group_creation.py
```

read them and preserve their contracts. Do not reimplement Prompt 1. If those
files are absent, report that the prompt sequence is out of order instead of
quietly doing Seam 1 inside this prompt.

Useful focused tests to inspect:

- `tests/unit/test_vivado_timing_path_caps.py`
  - Current timing export parser fixtures and per-path evidence limits.
- `tests/unit/test_feature_extraction_limits.py`
  - Limit validation expectations for Vivado helper functions and benchmark CLI.
- `tests/unit/test_feature_extraction_timeline.py`
  - Timeline expectations if you add a benchmark operation name.

Do not inspect broad historical docs or unrelated runtime/physopt code unless a
focused failure requires it.

## Context From The Final Design

The final path-group creation algorithm creates approximately five local timing
neighborhoods from actual Vivado setup timing paths. Normal final groups will be
bounded hourglass predicates:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

Normal generated Tcl in later prompts will be:

```tcl
group_path -name PG_AUTO_i \
  -from    $launch_frontier_i \
  -through $central_signature_i \
  -to      $capture_frontier_i
```

The path-group discovery loop must not mutate Vivado timing constraints. It must
not use temporary `set_false_path`, and it must not create active `group_path`
objects during discovery.

Vivado is the authority for:

- setup timing seed paths
- seed path timing properties
- ordered seed path pins, nets, and cells
- final Vivado object names

RapidWright will later discover structural boundaries, but Vivado boundary-name
sets decide whether those structural boundaries are legal in the current timing
context.

This prompt provides only the Vivado-side seed pool and boundary inventory that
later prompts will consume.

## Fixed Seed Pool Requirement

Seed path discovery uses one fixed critical seed pool:

```text
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 3
```

The Tcl query must be:

```tcl
set seed_pool [get_timing_paths \
  -setup \
  -max_paths $SEED_POOL_SIZE \
  -nworst $SEED_POOL_NWORST \
  -unique_pins \
  -sort_by slack \
  -no_report_unconstrained]
```

If a target Vivado timing group is known, include:

```tcl
-group $target_group
```

For the current feature extraction flow, the target is normally the contest
clock/path group name, such as:

```text
clk_fpl26contest
```

The prompt implementation should preserve this current target-clock input shape
unless the exact local code requires a more explicit parameter name.

AMD UG835 semantics that must be preserved:

```text
-max_paths with -sort_by slack limits the total returned path count.
-nworst limits the number of paths returned to each endpoint.
-unique_pins returns at most one path per unique pin set.
```

With the recommended defaults, the query returns up to 100 setup seed
candidates, sorted by slack, with up to 3 paths per endpoint and unique-pin
de-duplication. This is not intended to be an exhaustive top-1000 timing export.

If exact Vivado command semantics affect implementation, verify them against
official AMD Vivado Tcl documentation, especially UG835 `get_timing_paths`.
Do not rely on memory.

## Seed Path Data To Export

For each path in the seed pool, export the same path evidence needed by later
path-group creation:

```tcl
set seed_sp    [get_property STARTPOINT_PIN $p]
set seed_ep    [get_property ENDPOINT_PIN   $p]
set seed_slack [get_property SLACK          $p]

set seed_pins  [get_pins  -quiet -of_objects $p]
set seed_nets  [get_nets  -quiet -of_objects $p]
set seed_cells [get_cells -quiet -of_objects $p]
```

The existing `FPL26_FEATURE_TIMING_PATH` record and parser already carry most of
this:

- path rank
- slack
- requirement
- datapath delay
- net delay
- logic delay
- net/logic delay percentages
- logic levels
- original Vivado clock group
- timing startpoint pin
- timing endpoint pin
- startpoint/endpoint clock
- setup clock skew, uncertainty, pessimism when present
- ordered pins
- ordered cells
- ordered nets
- net source pins
- net sink pins
- first data source pin
- capture data pin
- evidence limit metadata
- branch extraction metadata

Prefer reusing the current timing-path record emission and parser shape where it
is still correct. Do not duplicate large timing-path parsing code if a small
extension or wrapper can reuse it safely.

## Legal Boundary Sets

Vivado should export legal timing boundary names once for the target timing
context:

```text
LEGAL_STARTPOINT_NAMES
LEGAL_ENDPOINT_NAMES
```

This is a cheap object inventory, not per-candidate timing validation. Do not
run `get_timing_paths` or `report_timing` for each candidate boundary.

The final rule is:

```text
RapidWright discovers structural boundaries.
Vivado boundary-name sets decide timing-context legality.
```

For a single target clock, `context.md` allows an initial inventory shaped like:

```tcl
set legal_startpoint_pins [get_pins -quiet \
  -of_objects [all_registers -clock $target_clock] \
  -filter {DIRECTION == OUT}]

set legal_endpoint_pins [get_pins -quiet \
  -of_objects [all_registers -clock $target_clock] \
  -filter {DIRECTION == IN}]
```

Before implementation, verify exact Tcl behavior locally or against official
Vivado docs if needed. The final implementation should be robust enough for the
current benchmark target clock.

Practical requirements for this seam:

- Export startpoint names and endpoint names as strings matching Vivado object
  names used in timing-path records.
- Deduplicate names deterministically.
- Preserve deterministic ordering in the parsed Python object. Stable
  lexicographic order is acceptable for boundary sets.
- Include the seed pool path startpoints in `LEGAL_STARTPOINT_NAMES`.
- Include the seed pool path endpoints in `LEGAL_ENDPOINT_NAMES`.
- Do not fail merely because the register inventory misses a legal seed path
  boundary such as a port or special timing boundary. Vivado already proved seed
  startpoints/endpoints through the timing path query.
- Do not add per-candidate validation queries.

If the register inventory is empty but the seed pool has paths, the parsed legal
sets must still contain the seed path startpoints/endpoints.

If the seed pool is empty, emit a valid empty seed-pool export with legal sets
when possible. Later prompts will interpret that as no groups to create.

## Required Tcl Export Shape

Add a seed-pool-specific export proc in `tcl/feature_extraction.tcl`. The exact
name can follow local style; a clear name would be:

```tcl
fpl26_export_path_group_seed_pool
```

It should:

1. Validate non-empty target clock/group name.
2. Validate `SEED_POOL_SIZE` and `SEED_POOL_NWORST` as positive integers.
3. Validate existing per-path evidence caps and budgets using the same helper
   style as `fpl26_export_vivado_critical_paths`.
4. Query `get_timing_paths` with:

```tcl
-setup
-group $target_clock_or_group when available
-max_paths $SEED_POOL_SIZE
-nworst $SEED_POOL_NWORST
-unique_pins
-sort_by slack
-no_report_unconstrained
```

5. Emit a seed-pool export header record.
6. Emit each seed pool path with the existing timing-path record helper.
7. Export legal startpoint and endpoint boundary names.
8. Emit an error record on Tcl failure using the existing feature-extraction
   error style.

The header should record enough query metadata for Python tests and benchmark
inspection, including:

```text
schema_version
status
target_clock
source = Vivado get_timing_paths
mode = seed_pool
setup = true
max_paths_requested
nworst_requested
unique_pins = true
sort_by = slack
no_report_unconstrained = true
timing_path_max_ordered_pins
timing_path_max_ordered_cells
timing_path_max_branch_records
timing_path_branch_pair_scan_limit
timing_path_segment_fallback_limit
queried_path_count
legal_startpoint_count
legal_endpoint_count
```

Avoid one enormous record containing all legal names. Prefer a simple
stream-friendly shape such as one record per boundary name, for example:

```text
FPL26_FEATURE_LEGAL_BOUNDARY schema_version=1 side=startpoint name=<pin>
FPL26_FEATURE_LEGAL_BOUNDARY schema_version=1 side=endpoint   name=<pin>
```

or an equivalent deterministic format. Whatever format you choose, test it and
keep it easy to parse.

Do not emit or apply:

```tcl
set_false_path
group_path
report_timing -group
get_timing_paths per candidate boundary
```

inside this seed-pool export.

## Required Python Export Shape

Extend `src/fpl26_agent/features/vivado_timing.py` with a seed-pool-specific
public API. A clear shape would be:

```python
export_path_group_seed_pool(...)
parse_path_group_seed_pool_output(...)
VivadoPathGroupSeedPoolExport
```

Use local naming if there is a better established convention, but keep the API
clearly separate from selector validation and generated path-group validation.

The parsed object should include at least:

- target clock/group
- query mode, expected to be `seed_pool`
- setup flag
- seed pool size requested
- seed pool nworst requested
- `unique_pins = True`
- `sort_by = "slack"`
- `no_report_unconstrained = True`
- timing path evidence caps and budgets
- tuple/list of `VivadoCriticalPathRecord` seed paths
- tuple/list of legal startpoint names
- tuple/list of legal endpoint names

`to_dict()` should serialize this into a stable JSON-compatible artifact.

The parser must:

- reject duplicate seed-pool header records
- reject missing header records
- reject malformed legal-boundary records
- reject unknown legal-boundary sides
- reject mismatched queried path count
- reject mismatched legal boundary counts
- preserve path rank order from the Tcl output
- preserve slack order as emitted by Vivado
- reject path records that violate existing evidence cap metadata checks
- allow zero paths if the header says zero paths
- allow empty legal sets only when there are no seed paths, or when Tcl clearly
  reports an inventory failure field that the parser models explicitly

If you allow empty legal sets with non-empty paths, explain and test the reason.
The expected normal behavior is that every seed path startpoint and endpoint is
present in the corresponding legal set.

The public export function must validate count/cap inputs before running Tcl,
using the repository's feature extraction limit policy. It may reuse existing
`max_paths`/`nworst` policies for `SEED_POOL_SIZE`/`SEED_POOL_NWORST` in this
seam, or add clearly named seed-pool policies if that is the smaller cleaner
change. Do not silently clamp.

## Benchmark Smoke

Add a narrow benchmark exercise for this export seam. The implementation can be
a dedicated CLI flag or an always-written extra artifact if that is cleaner, but
it must not disrupt the existing production benchmark behavior.

Suggested opt-in flag:

```text
--exercise-path-group-seed-pool-export
```

When enabled, the benchmark should:

- call the new seed-pool export function once after the Vivado session is ready
  and timing is available,
- write a compact artifact such as:

```text
path_group_seed_pool_export.json
```

- add a timeline event with a clear operation name, for example:

```text
export_path_group_seed_pool
```

- record a short status summary in the benchmark summary or case logs.

This smoke should only prove that the seed-pool export and legal boundary sets
work on a real DCP. It should not create path groups, run software masking, run
RapidWright frontier discovery, emit generated group Tcl, or invoke physopt.

## Out Of Scope

Do not implement these later seams in Prompt 2:

- Software masking over the fixed seed pool.
- Picking the first uncovered seed path.
- Building hourglass `PathGroupPredicate` objects from the seed pool.
- Deterministic central signature selection.
- Three-signature widening retry.
- Launch/capture frontier discovery.
- RapidWright frontier discovery or worker RPC.
- Candidate admission under `MAX_GROUP_WIDTH`, unless Prompt 1 already has pure
  tests/helpers that you must preserve.
- Generated `group_path` Tcl.
- Cheap final object resolution for generated path groups.
- Predicate-based representative path matching.
- Java enrichment changes.
- Main controller-loop integration.
- Cleanup of old exact selector code and config.
- Changes to DCP loading, checkpoint ownership, runtime promotion, or
  optimization behavior.

Do not remove the old `export_vivado_critical_paths` production behavior unless
the smallest correct implementation requires a strictly backward-compatible
wrapper. If you do extend current exports, keep existing old tests and artifacts
passing.

## Likely Files To Change

Expected code changes:

- `tcl/feature_extraction.tcl`
  - Add the seed-pool export Tcl proc and legal-boundary records.
- `src/fpl26_agent/features/vivado_timing.py`
  - Add the Python public export function, dataclass, parser, and `to_dict()`.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the narrow seed-pool export smoke/artifact path.
- Focused unit tests, likely:
  - `tests/unit/test_vivado_timing_seed_pool.py`, or
  - additions to `tests/unit/test_vivado_timing_path_caps.py` if that is cleaner.

Possible small changes:

- `src/fpl26_agent/feature_extraction_limits.py`
  - Only if adding named seed-pool limit policies is cleaner than reusing
    existing `max_paths`/`nworst` policies.
- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs one-line
    documentation.
- `tests/unit/test_feature_extraction_limits.py`
  - Only if you add new limit policy names or benchmark CLI validation.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if timeline expectations need a narrow update for the new smoke event.

Any additional file change must be justified in the final response and must stay
strictly tied to Prompt 2.

## Unit Test Requirements

Add focused tests for the new export contract.

Cover at least:

- Parser accepts a valid seed-pool output containing:
  - one seed-pool header,
  - two timing path records,
  - legal startpoint boundary records,
  - legal endpoint boundary records.
- Parsed query metadata includes:

```text
mode = seed_pool
setup = true
max_paths_requested = 100 or fixture value
nworst_requested = 3 or fixture value
unique_pins = true
sort_by = slack
no_report_unconstrained = true
```

- Parsed paths preserve rank/slack order.
- Parsed legal startpoint and endpoint names are deduplicated
  deterministically.
- Seed path startpoint/endpoint names are present in legal sets for a valid
  non-empty export.
- Parser rejects:
  - missing header,
  - duplicate header,
  - queried path count mismatch,
  - legal boundary count mismatch,
  - invalid legal boundary side,
  - malformed legal boundary record.
- Public export function rejects oversized or invalid `seed_pool_size` and
  `seed_pool_nworst` before running Tcl.
- Tcl contract test confirms the seed-pool proc includes:

```text
-unique_pins
-sort_by slack
-no_report_unconstrained
```

and does not include:

```text
set_false_path
report_timing -group
```

inside the seed-pool export proc.

Run focused tests:

```powershell
python -m pytest tests\unit\test_vivado_timing_seed_pool.py -q
```

If you put tests in an existing file, run the corresponding focused file:

```powershell
python -m pytest tests\unit\test_vivado_timing_path_caps.py -q
```

Also run relevant existing regression tests:

```powershell
python -m pytest tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with the new seed-pool export
exercise enabled. Prefer `vexriscv_re-place_2025.1`; use
`amd_mini-isp_2025.1` if the preferred DCP is unavailable.

Example command, assuming the suggested flag name:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_2_seed_pool_$stamp" `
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
  --exercise-path-group-seed-pool-export
```

If you choose a different flag or always-on artifact behavior, update the
command accordingly in your final response.

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status
- case `logs/timeline.md`
- new `path_group_seed_pool_export.json` or chosen equivalent artifact
- existing `candidate_path_group_snapshot.json`
- existing `vivado_critical_paths.json`
- existing `final_feature_matrix.json`

Success for this prompt means:

- the new artifact exists and parses as JSON,
- seed-pool query metadata shows `max_paths`, `nworst`, `unique_pins`,
  `sort_by slack`, and `no_report_unconstrained`,
- path count is less than or equal to the requested seed pool size,
- paths are sorted by slack as emitted by Vivado,
- no endpoint has more than `SEED_POOL_NWORST` paths in the seed pool unless
  Vivado semantics or `-unique_pins` behavior gives a documented reason,
- legal startpoint and endpoint sets are non-empty for a non-empty seed pool,
- every seed path startpoint is in the legal startpoint set,
- every seed path endpoint is in the legal endpoint set,
- the existing old production exact-selector benchmark artifacts still write,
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

Prompt 2 should normally remove no tests. Benchmark failures must be
investigated. Do not ignore failures that affect the seed-pool export, legal
boundary inventory, parser, existing exact-selector artifacts, imports, or
benchmark artifact writing.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify implementation details.

For this prompt, verify external behavior when it affects correctness:

- AMD Vivado UG835 `get_timing_paths` semantics for `-max_paths`, `-nworst`,
  `-unique_pins`, `-sort_by slack`, `-group`, and
  `-no_report_unconstrained`.
- Vivado Tcl behavior for `all_registers -clock`, `get_pins -of_objects`, and
  pin filters used for legal boundary inventory.

Prefer official AMD documentation or local checked-in API references when
available. Do not rely on memory for Vivado Tcl behavior. Mention any external
sources used in the final response.

## Completion Criteria

You may finish only when:

- The seed-pool Tcl export exists and uses the required fixed query shape.
- The legal boundary name export exists and is cheap inventory, not
  per-candidate timing validation.
- The Python public export function, parser, dataclass, and `to_dict()` are
  implemented.
- Query metadata records `unique_pins`, `sort_by slack`, and
  `no_report_unconstrained`.
- Seed path timing records preserve ordered pins, nets, cells, startpoint,
  endpoint, slack, and existing timing metadata.
- Legal startpoint/endpoints include seed path boundaries for non-empty exports.
- Changes are limited to the files required for Prompt 2.
- Relevant requirements from `context.md` are preserved.
- Any external Vivado API behavior used by the implementation has been verified.
- Focused unit tests pass.
- The lightweight feature extraction benchmark seed-pool smoke passes, or a real
  environment blocker is investigated and reported.
- Benchmark outputs/logs are inspected when the benchmark runs.
- Existing old exact-selector production artifacts still work.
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