Prompt 2

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement the Vivado export seam for the new path-group creation flow:

```text
fixed failing seed pool timing paths
+ per-net timing segment source/sink evidence
```

This prompt corresponds to Seam 2 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This prompt should make the failing seed pool available as a structured, parsed
Python object and as a lightweight benchmark artifact. It should not build
critical-path branch clusters yet.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 2 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for failing seed-pool query semantics, seed path evidence,
    per-net source/sink segment requirements, and deferred behavior.
- `tcl/feature_extraction.tcl`
  - Current Vivado timing export procs, record formatting helpers,
    `FPL26_FEATURE_TIMING_PATH` emission, existing branch-record source/sink
    fields, and error-record style.
- `src/fpl26_agent/features/vivado_timing.py`
  - Current Python timing-export public API, parser, dataclasses, validation
    style, Tcl invocation style, `VivadoCriticalPathRecord`, and tests to
    extend.
- `src/fpl26_agent/feature_extraction_limits.py`
  - Current no-clamping limit policy. This prompt likely needs named
    `seed_pool_size` and `seed_pool_nworst` policies because the new default
    `SEED_POOL_NWORST = 100` exceeds the existing generic `nworst` hard max.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Focused benchmark entry point and the right place for a narrow seed-pool
    export smoke/artifact path.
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
  - Current timing export parser fixtures and per-path evidence limit checks.
- `tests/unit/test_feature_extraction_limits.py`
  - Limit validation expectations for Vivado helpers and benchmark CLI.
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

The seed pool is the entire universe for path-group construction. A generated
group may cover one seed path or multiple seed paths, but every covered path must
come from this failing seed pool.

This prompt provides only Vivado-side seed paths and timing segment evidence.
Later prompts will consume this export for RapidWright branch extraction and
group creation.

The algorithm must not:

```text
discover broad timing neighborhoods
add non-seed boundaries
group non-failing paths
use nearby physical resources as path-group membership evidence
use temporary set_false_path during discovery
create active group_path objects during discovery
run report_timing per candidate boundary
```

## Fixed Failing Seed Pool Requirement

Use the absolute worst failing setup paths for the target timing context.

Recommended starting values:

```text
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 100
```

The Tcl query should be:

```tcl
set seed_pool [get_timing_paths \
  -setup \
  -group $target_group \
  -max_paths $SEED_POOL_SIZE \
  -nworst $SEED_POOL_NWORST \
  -unique_pins \
  -sort_by slack \
  -slack_lesser_than 0.0 \
  -no_report_unconstrained]
```

If no target Vivado timing group is known, omit `-group`. In the contest flow,
the target is normally the contest clock/path group such as:

```text
clk_fpl26contest
```

If the exact installed Vivado version or local command wrapper makes
`-slack_lesser_than 0.0` awkward, export the same sorted pool without that
option and filter paths with `slack < 0.0` in Python. If you take this fallback,
record it explicitly in query metadata and in the final response. Do not silently
include positive-slack paths as group seeds.

AMD UG835 semantics to preserve:

```text
-max_paths with -sort_by slack limits the total returned path count.
-nworst limits the number of paths returned to each endpoint.
-unique_pins returns at most one path per unique pin set.
```

With `SEED_POOL_SIZE = 100` and `SEED_POOL_NWORST = 100`, the query asks for up
to 100 failing setup paths sorted by slack, with no intentional endpoint
diversity cap below the total seed-pool size.

## Seed Path Evidence To Export

For every seed path, export or preserve at least:

```text
path_id
path rank
slack
requirement
datapath delay
net delay
logic delay
logic levels
STARTPOINT_PIN
ENDPOINT_PIN
ordered pins
ordered cells
ordered nets
per-net source pin
per-net sink pin
first data source pin
capture data pin
existing timing-path evidence limit metadata
branch extraction placeholder/source metadata if RapidWright branch extraction is not wired yet
```

The current `VivadoCriticalPathRecord` shape already carries much of this
evidence:

- rank/slack/timing properties,
- timing startpoint and endpoint pins,
- ordered pins/cells/nets,
- `net_source_pins`,
- `net_sink_pins`,
- `first_data_source_pin`,
- `capture_data_pin`,
- evidence limits,
- current Vivado-side branch extraction metadata.

Prefer reusing the current timing-path record emission and parser shape where it
is still correct. Do not duplicate large timing-path parsing code if a small
extension or wrapper can reuse it safely.

For branch clustering, every timing net segment must identify:

```text
net N
timing source pin S
timing sink pin T
```

For a segment such as:

```text
cell_a/Q -> net_x -> cell_b/D
```

the later RapidWright branch extractor needs:

```text
net name: net_x
source pin: cell_a/Q
sink pin: cell_b/D
```

The path-level startpoint and endpoint define where the whole timing path begins
and ends. The per-net source/sink pairs define which physical branch of each
timing net the path uses.

The parsed seed-pool export must reject malformed segment evidence, including
mismatched lengths among:

```text
ordered_nets
net_source_pins
net_sink_pins
```

unless there is an explicitly modeled empty-path/no-segment case with evidence
explaining why it is valid.

## No Legal-Boundary Inventory In This Seam

The previous legal-boundary inventory idea is no longer the core algorithm.
Seed path startpoints/endpoints come directly from Vivado timing paths and are
therefore the only allowed group boundaries.

Do not add new legal launch/capture boundary inventory for path-group membership
in this prompt. Existing legal-boundary diagnostics may remain if already
present, but group membership must not depend on non-seed boundary admission.

## Required Tcl Export Shape

Add a seed-pool-specific export proc in `tcl/feature_extraction.tcl`. A clear
name would be:

```tcl
fpl26_export_path_group_seed_pool
```

It should:

1. Validate non-empty target clock/group name when a target is required by the
   local wrapper. If you support omitted `-group`, model that explicitly rather
   than treating empty strings accidentally.
2. Validate `SEED_POOL_SIZE` and `SEED_POOL_NWORST` as positive integers.
3. Validate existing per-path evidence caps and budgets using the same helper
   style as `fpl26_export_vivado_critical_paths`.
4. Query `get_timing_paths` with:

```text
-setup
-group $target_group when available
-max_paths $SEED_POOL_SIZE
-nworst $SEED_POOL_NWORST
-unique_pins
-sort_by slack
-slack_lesser_than 0.0 when supported
-no_report_unconstrained
```

5. Emit a seed-pool export header record.
6. Emit each seed pool path with the existing timing-path record helper where
   possible.
7. Emit an error record on Tcl failure using the existing feature-extraction
   error style.

Header metadata must be sufficient for Python tests and benchmark inspection:

```text
schema_version
status
target_clock
source = Vivado get_timing_paths
mode = path_group_seed_pool
setup = true
max_paths_requested
nworst_requested
unique_pins = true
sort_by = slack
slack_lesser_than = 0.0 or empty/null when Python filtering fallback is used
slack_filter_applied_in = vivado | python
no_report_unconstrained = true
timing_path_max_ordered_pins
timing_path_max_ordered_cells
timing_path_max_branch_records
timing_path_branch_pair_scan_limit
timing_path_segment_fallback_limit
queried_path_count
failing_path_count
filtered_non_failing_path_count, if Python filtering fallback is used
```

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
clearly separate from old critical-path export, selector validation, and
generated path-group validation.

The parsed object should include at least:

- target clock/group,
- query mode, expected to be `path_group_seed_pool`,
- setup flag,
- seed pool size requested,
- seed pool nworst requested,
- `unique_pins = True`,
- `sort_by = "slack"`,
- `slack_lesser_than = 0.0` when Vivado filtering is used,
- `slack_filter_applied_in = "vivado"` or `"python"`,
- `no_report_unconstrained = True`,
- timing path evidence caps and budgets,
- tuple/list of `VivadoCriticalPathRecord` seed paths,
- queried path count,
- failing path count,
- filtered non-failing path count when applicable.

`to_dict()` should serialize this into a stable JSON-compatible artifact.

The parser must:

- reject duplicate seed-pool header records,
- reject missing header records,
- reject malformed seed-pool header fields,
- reject mismatched queried/failing path counts,
- preserve path rank order from the Tcl output,
- preserve slack order as emitted by Vivado,
- reject non-failing seed paths with `slack >= 0.0` unless the parser is
  explicitly applying the documented Python fallback filter before constructing
  the final object,
- reject path records that violate existing evidence cap metadata checks,
- reject malformed per-net segment evidence,
- allow zero paths if the header says zero failing paths,
- return a valid empty seed-pool export when no failing setup paths are present.

The public export function must validate count/cap inputs before running Tcl,
using the repository's feature extraction limit policy. Because the new default
`seed_pool_nworst = 100` exceeds the current generic `nworst` hard max, add
clearly named seed-pool limit policies if they are not already present. Do not
silently clamp.

## Benchmark Smoke

Add a narrow benchmark exercise for this export seam. Prefer an opt-in flag:

```text
--exercise-path-group-seed-pool-export
```

When enabled, the benchmark should:

- call the new seed-pool export function once after the Vivado session is ready
  and timing is available,
- write a compact artifact:

```text
path_group_seed_pool_export.json
```

- add a timeline event with a clear operation name, for example:

```text
export_path_group_seed_pool
```

- record a short status summary in the benchmark summary or case logs.

This smoke should only prove that the failing seed-pool export works on a real
DCP. It must not create path groups, run software masking, run RapidWright branch
extraction, emit generated group Tcl, or invoke physopt.

If you add user-facing CLI flags such as:

```text
--path-group-seed-pool-size
--path-group-seed-pool-nworst
```

document or test them narrowly. Defaults should remain:

```text
seed_pool_size = 100
seed_pool_nworst = 100
```

## Out Of Scope

Do not implement these later seams in Prompt 2:

- Critical-path branch-cluster group construction.
- Software masking over the fixed seed pool.
- Picking the first uncovered seed path.
- Building `critical_path_branch_cluster` or `exact_seed_boundary` predicates
  from the seed pool.
- RapidWright branch extraction or worker RPC.
- `DesignTools.getConnectionPIPs` usage or route-tree caching.
- Branch anchor selection.
- Legal Vivado `emit_through` resolution.
- Low-ambiguity Vivado-object fallback selection.
- Generated `group_path` Tcl.
- Cheap final object resolution for generated path groups.
- Predicate-based representative path matching.
- Java enrichment changes.
- Main controller-loop integration.
- Cleanup of old exact selector code and config.
- Changes to DCP loading, checkpoint ownership, runtime promotion, rollback, or
  physopt behavior.

Do not remove the old `export_vivado_critical_paths` production behavior unless
the smallest correct implementation requires a strictly backward-compatible
wrapper. The old `candidate_groups.py` flow should still be the production path
after this prompt.

## Likely Files To Change

Expected code changes:

- `tcl/feature_extraction.tcl`
  - Add the seed-pool export Tcl proc and header record.
- `src/fpl26_agent/features/vivado_timing.py`
  - Add the Python public export function, dataclass, parser, and `to_dict()`.
- `src/fpl26_agent/feature_extraction_limits.py`
  - Add named seed-pool limit policies if needed for `seed_pool_size = 100` and
    `seed_pool_nworst = 100`.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the narrow seed-pool export smoke/artifact path.
- Focused unit tests, likely:
  - `tests/unit/test_vivado_timing_seed_pool.py`.

Possible small changes:

- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs one-line
    documentation.
- `tests/unit/test_feature_extraction_limits.py`
  - If adding new limit policy names or benchmark CLI validation.
- `tests/unit/test_feature_extraction_timeline.py`
  - If timeline expectations need a narrow update for the new smoke event.

Any additional file change must be justified in the final response and must stay
strictly tied to Prompt 2.

## Unit Test Requirements

Add focused tests for the new export contract.

Cover at least:

- Parser accepts a valid seed-pool output containing:
  - one seed-pool header,
  - two timing path records,
  - per-net segment evidence through aligned `ordered_nets`,
    `net_source_pins`, and `net_sink_pins`.
- Parsed query metadata includes:

```text
mode = path_group_seed_pool
setup = true
max_paths_requested = 100 or fixture value
nworst_requested = 100 or fixture value
unique_pins = true
sort_by = slack
slack_lesser_than = 0.0 when Vivado filtering is modeled
slack_filter_applied_in = vivado or python
no_report_unconstrained = true
```

- Parsed paths preserve rank/slack order.
- Parsed seed paths are all failing (`slack < 0.0`).
- Parser allows an empty seed pool when the header reports zero failing paths.
- Parser rejects:
  - missing header,
  - duplicate header,
  - queried/failing path count mismatch,
  - non-failing seed path not removed by the documented Python fallback,
  - malformed per-net segment evidence,
  - missing required query metadata,
  - invalid `unique_pins`, `sort_by`, or `no_report_unconstrained` metadata.
- Public export function rejects oversized or invalid `seed_pool_size` and
  `seed_pool_nworst` before running Tcl.
- Tcl contract test confirms the seed-pool proc includes:

```text
-unique_pins
-sort_by slack
-no_report_unconstrained
```

and either:

```text
-slack_lesser_than 0.0
```

or an explicitly documented Python-filter fallback path.

- Tcl contract test confirms the seed-pool export proc does not include:

```text
set_false_path
group_path
report_timing -group
```

Run focused tests:

```powershell
python -m pytest tests\unit\test_vivado_timing_seed_pool.py -q
```

Also run relevant existing regression tests:

```powershell
python -m pytest tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py tests\unit\test_vivado_timing_path_caps.py -q
```

If Prompt 1 tests exist, also run:

```powershell
python -m pytest tests\unit\test_path_group_creation.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with the new seed-pool export
exercise enabled. Prefer `vexriscv_re-place_2025.1`; use
`amd_mini-isp_2025.1` if the preferred DCP is unavailable.

Example command, assuming the suggested flag names:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_2_seed_pool_$stamp" `
  --max-paths 50 `
  --nworst 10 `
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
  --path-group-seed-pool-size 100 `
  --path-group-seed-pool-nworst 100
```

If you choose different flag names or always-on artifact behavior, update the
command accordingly in your final response.

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status,
- case `logs/timeline.md`,
- new `path_group_seed_pool_export.json`,
- existing `candidate_path_group_snapshot.json`,
- existing `vivado_critical_paths.json`,
- existing `final_feature_matrix.json`.

Success for this prompt means:

- the new artifact exists and parses as JSON,
- seed-pool query metadata shows `max_paths`, `nworst`, `unique_pins`,
  `sort_by slack`, failing-path filtering, and `no_report_unconstrained`,
- seed-pool path count is less than or equal to the requested seed pool size,
- every exported seed path has `slack < 0.0`,
- paths are sorted by slack as emitted by Vivado,
- no endpoint has more than `SEED_POOL_NWORST` paths in the seed pool unless
  Vivado semantics or `-unique_pins` behavior gives a documented reason,
- per-net segment arrays align for each path:
  `len(ordered_nets) == len(net_source_pins) == len(net_sink_pins)`,
- the existing old production exact-selector benchmark artifacts still write,
- no DCP loading, checkpoint, runtime, promotion, rollback, or physopt behavior
  changed.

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
investigated. Do not ignore failures that affect the seed-pool export, parser,
existing exact-selector artifacts, imports, benchmark artifact writing, or
timeline logging.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify implementation details.

For this prompt, verify external behavior when it affects correctness:

- AMD Vivado UG835 `get_timing_paths` semantics and exact option spelling for
  `-max_paths`, `-nworst`, `-unique_pins`, `-sort_by slack`, `-group`,
  `-slack_lesser_than`, and `-no_report_unconstrained`.
- Vivado timing-path object property behavior for `STARTPOINT_PIN`,
  `ENDPOINT_PIN`, `SLACK`, `get_pins -of_objects`, `get_cells -of_objects`, and
  `get_nets -of_objects` if you rely on those calls directly.

Local `docs/api_refs/vivado/*` notes say exact `get_timing_paths` option
spellings are version-sensitive beyond common `-max_paths` / `-nworst` usage, so
do not rely on memory for the new flags. Prefer official AMD documentation,
installed Vivado help, or authoritative local references. Mention any external
sources used in the final response.

## Completion Criteria

You may finish only when:

- the seed-pool Tcl export exists and uses the required fixed failing-path query
  shape, or a documented Python-filter fallback for `slack < 0.0`;
- the Python public export function, parser, dataclass, and `to_dict()` are
  implemented;
- query metadata records `unique_pins`, `sort_by slack`, failing-path filtering,
  and `no_report_unconstrained`;
- seed path timing records preserve ordered pins, nets, cells, startpoint,
  endpoint, slack, existing timing metadata, and per-net source/sink segment
  evidence;
- parser behavior allows zero failing paths but rejects malformed non-empty
  exports;
- changes are limited to the files required for Prompt 2;
- relevant requirements from `context.md` are preserved;
- any external Vivado API behavior used by the implementation has been verified;
- focused unit tests pass;
- the lightweight feature extraction benchmark seed-pool smoke passes, or a real
  environment blocker is investigated and reported;
- benchmark outputs/logs are inspected when the benchmark runs;
- existing old exact-selector production artifacts still work;
- no known prompt-related regressions remain unexplained;
- no stale TODOs remain in implemented code paths;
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
