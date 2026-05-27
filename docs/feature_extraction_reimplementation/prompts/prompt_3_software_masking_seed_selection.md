Prompt 3

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work
## Objective

Implement software masking over the fixed Vivado seed pool.

This prompt corresponds to Seam 3 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

Prompt 3 should add deterministic seed-selection helpers that consume:

```text
seed pool timing paths
+ previously finalized path-group predicates
```

and return the next uncovered seed path or a summary that the configured seed
pool horizon is already covered.

This prompt must not build real hourglass path groups yet. It only implements
the masking/selection layer that later prompts will call after each finalized
predicate is created.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 3 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for software masking, covered-path semantics, fixed
    seed-pool horizon, and early-stop behavior.
- `docs/feature_extraction_reimplementation/prompts/prompt_1_path_group_data_model.md`
  - Prompt 1 contract for `PathGroupPredicate`-like data structures and covered
    path checks.
- `docs/feature_extraction_reimplementation/prompts/prompt_2_seed_pool_legal_boundary_export.md`
  - Prompt 2 contract for the fixed seed-pool export object.
- `src/fpl26_agent/features/path_group_creation.py`
  - Expected home for pure path-group predicate helpers from Prompt 1.
- `src/fpl26_agent/features/vivado_timing.py`
  - Expected home for the seed-pool export dataclass/API from Prompt 2.
- `tests/unit/test_path_group_creation.py`
  - Existing Prompt 1 predicate tests to extend.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Benchmark entry point if you add a narrow software-masking smoke artifact.

If Prompt 1 or Prompt 2 have not been implemented yet, stop and report that this
prompt is blocked by the prompt sequence. Do not quietly implement those earlier
seams inside Prompt 3.

Do not inspect broad historical docs, unrelated runtime code, Java enrichment,
or physopt actions unless a focused failure requires it.

## Context From The Final Design

Final path-group creation should create approximately five path groups
representing critical local timing neighborhoods. Those groups will eventually
have this normal shape:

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

There is one rare fallback group kind:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
central_signature_count = 0
```

The extractor must not mutate Vivado timing constraints during discovery. It
must not use temporary `set_false_path`, and it must not create active
`group_path` objects while finding seed paths. Previously discovered groups are
masked in software only.

Core parameters from `context.md`:

```text
N_GROUPS = 5
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 3
```

The fixed seed pool is produced by Prompt 2 using:

```tcl
get_timing_paths -setup \
  -max_paths $SEED_POOL_SIZE \
  -nworst $SEED_POOL_NWORST \
  -unique_pins \
  -sort_by slack \
  -no_report_unconstrained
```

with `-group $target_group` when a target timing group is known.

Prompt 3 consumes that already-exported seed pool. It must not run new Vivado
timing queries to find replacement seeds.

## Required Software Masking Behavior

Discovery uses software masking:

```text
Keep generated PG predicates in memory.
Query one fixed seed pool of worst timing paths.
Walk that seed pool in slack order.
Skip paths already covered by earlier predicates.
Use each first uncovered path as the next seed until N_GROUPS is reached.
```

Do not create active `group_path` objects during discovery. Later prompts write
Tcl only after predicates are finalized.

### Covered-Path Test

A candidate timing path is covered by an earlier normal `PG_AUTO_j` if:

```text
STARTPOINT_PIN is in PG_AUTO_j.launch_frontier
ENDPOINT_PIN is in PG_AUTO_j.capture_frontier
path contains any object in PG_AUTO_j.central_signature_set
```

For a `no_through_fallback` group, the central signature set is empty. In that
case, a candidate timing path is covered if:

```text
STARTPOINT_PIN is in PG_AUTO_j.launch_frontier
ENDPOINT_PIN is in PG_AUTO_j.capture_frontier
```

For the central signature check:

```text
net signature:
  path_nets contains the net

pin signature:
  path_pins contains the pin

cell signature, if ever used:
  path_cells contains the cell
```

Short-circuit the coverage check:

```text
check startpoint membership first
check endpoint membership second
extract/check path objects only if both sides match a previous group
```

Overlap is allowed. Same-region groups are allowed. The mask should reject only
paths covered by an existing predicate. It must not force artificial physical,
hierarchical, or endpoint diversity.

### Next-Seed Selection

Walk the fixed seed pool in exported slack order. The first path not covered by
any previous predicate becomes the next seed.

After each later group is created, the caller will add that finalized predicate
to the in-memory mask. Then seed selection repeats over the same fixed seed
pool.

For this seam, implement the selection helper so it can be called repeatedly
with an updated predicate list. Prefer scanning from the beginning of the fixed
pool each time; this is simple, deterministic, and avoids hiding a bug where a
new predicate fails to cover its own seed.

Stop when either:

```text
N_GROUPS groups have been created
or
all paths in the seed pool are covered
```

If all seed-pool paths are covered before `N_GROUPS`, this is not a failure. It
means the configured critical seed-pool horizon is already represented by fewer
groups. Record:

```text
requested_groups
generated_groups or selected_seed_count
seed_pool_size
seed_pool_nworst
seed_pool_covered_by_generated_groups = true
```

This does not prove that no uncovered paths exist beyond the seed pool. It only
means remaining uncovered paths, if any, are outside the configured seed-pool
horizon.

## Implementation Guidance

Implement this in the pure path-group creation layer, likely:

```text
src/fpl26_agent/features/path_group_creation.py
```

Use the Prompt 1 predicate data structures and covered-path helper where
possible. Do not duplicate incompatible coverage semantics in another module.

Useful helper shapes include:

```text
is_path_covered_by_any_predicate(path, predicates)
first_uncovered_seed_path(seed_pool_paths, predicates)
iter_uncovered_seed_paths(seed_pool_paths, predicates)
seed_pool_masking_summary(seed_pool, predicates, requested_groups)
```

Exact names may follow local style, but the behavior must be clear and tested.

The helpers should accept the Prompt 2 seed-pool export object and/or a sequence
of timing path records. Supporting mapping-shaped fixtures is fine if it keeps
tests small, but do not weaken validation in production helpers.

Determinism requirements:

- Preserve the seed-pool order exported by Vivado.
- Do not use unordered dict/set iteration to decide seed order.
- When a summary emits path ranks or group IDs, preserve deterministic order.
- Repeated calls with the same seed pool and predicates must return the same
  result.

Diagnostics should be compact and useful. A summary object or dict may include:

```text
requested_groups
selected_seed_count
seed_pool_size
seed_pool_nworst
seed_pool_covered_by_generated_groups
covered_path_count
uncovered_path_count
selected_seed_path_ranks
covered_path_ranks
uncovered_path_ranks
```

Do not emit giant raw path or predicate dumps in normal diagnostics.

## Benchmark Smoke

Add a narrow benchmark smoke only if it is not already present from Prompt 2.
This smoke should prove that real seed-pool exports can be passed through the
software-masking helper.

Suggested opt-in flag:

```text
--exercise-path-group-software-masking
```

When enabled, the benchmark should:

1. Ensure the Prompt 2 seed-pool export is available.
2. Use the Prompt 3 software-masking helpers on that seed pool.
3. Write a compact artifact such as:

```text
path_group_software_masking_smoke.json
```

4. Add a timeline event with a clear operation name, for example:

```text
path_group_software_masking
```

Because real central signature selection and real group construction are not in
scope yet, this smoke may use diagnostic in-memory predicates only. A practical
diagnostic strategy is:

- select the first uncovered seed path,
- create a temporary no-through fallback-style diagnostic predicate from that
  seed's startpoint and endpoint,
- add it to the in-memory mask,
- repeat until `N_GROUPS` diagnostic seeds are selected or the seed pool is
  covered.

This diagnostic predicate loop is only a smoke for the masking algorithm. It is
not the final group creation algorithm and must not be written as generated
Vivado `group_path` Tcl.

The artifact should make that clear with a field such as:

```text
diagnostic_only = true
```

Do not make this smoke replace the existing production exact-selector feature
extraction flow.

## Out Of Scope

Do not implement these later seams in Prompt 3:

- Vivado seed-pool Tcl export or parser work from Prompt 2, except tiny
  compatibility fixes if Prompt 2 already exists and tests reveal a narrow bug.
- Deterministic central signature selection.
- Three-signature widening retry.
- Launch/capture frontier discovery.
- Candidate validation against legal boundary name sets.
- Candidate admission under `MAX_GROUP_WIDTH`, beyond preserving Prompt 1
  helpers.
- RapidWright frontier discovery or worker RPC.
- Generated `group_path` Tcl.
- Cheap Vivado object resolution for generated groups.
- Predicate-based representative path matching.
- Java enrichment changes.
- Main controller-loop integration.
- Cleanup of old exact selector code and config.
- Changes to DCP loading, checkpoint ownership, runtime promotion, or
  optimization behavior.

The old `candidate_groups.py` exact-selector flow should still be the production
feature extraction path after this prompt. Prompt 3 adds software-masking
building blocks and an optional smoke artifact only.

## Likely Files To Change

Expected code changes:

- `src/fpl26_agent/features/path_group_creation.py`
  - Add or extend software masking and seed-selection helpers.
- `tests/unit/test_path_group_creation.py`
  - Add focused software masking and seed selection tests.

Possible small changes:

- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the optional software-masking smoke flag/artifact.
- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs a short note.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if the new smoke timeline event needs focused coverage.

Any additional file change must be justified in the final response and must stay
strictly tied to Prompt 3.

## Unit Test Requirements

Add focused tests for software masking. Cover at least:

- A normal predicate covers a path when:
  - the path startpoint is in the launch frontier,
  - the path endpoint is in the capture frontier,
  - and the path contains one central net signature.
- A normal predicate covers a path when it contains one central pin signature.
- A normal predicate does not cover a path with the same start/end but a
  different central signature.
- A no-through fallback predicate covers by startpoint plus endpoint only.
- Startpoint mismatch short-circuits to uncovered.
- Endpoint mismatch short-circuits to uncovered.
- Multiple predicates are checked deterministically, and a match records the
  expected predicate/group ID if diagnostics include match reasons.
- Distinct hourglass shapes in the same critical region remain eligible when
  they are not covered by the previous predicate:

```text
same or nearby region
different launch/capture/signature combination
not covered
```

- Paths covered by previous predicates are skipped.
- The first uncovered path in seed-pool slack order is selected.
- Repeated calls with an updated predicate list select the next uncovered path.
- The helper stops early when the seed pool is fully covered before five groups.
- Empty seed pool returns no seed and a clear covered/empty summary.
- A seed pool with all paths covered returns no seed and sets
  `seed_pool_covered_by_generated_groups = true` or an equivalent summary flag.
- The helper does not mutate the input seed pool or predicate list.

Run focused tests:

```powershell
python -m pytest tests\unit\test_path_group_creation.py -q
```

Also run the Prompt 2 parser/export tests if they exist, because Prompt 3 should
consume that data shape:

```powershell
python -m pytest tests\unit\test_vivado_timing_seed_pool.py -q
```

If the seed-pool tests were added to another file, run that focused file instead.

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with the software-masking
exercise enabled. Prefer `vexriscv_re-place_2025.1`; use
`amd_mini-isp_2025.1` if the preferred DCP is unavailable.

Example command, assuming the suggested flags:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_3_software_masking_$stamp" `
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
  --exercise-path-group-software-masking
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
- `path_group_software_masking_smoke.json` or chosen equivalent artifact
- existing `candidate_path_group_snapshot.json`
- existing `final_feature_matrix.json`

Success for this prompt means:

- the software-masking smoke artifact exists and is compact JSON,
- it reports the seed pool size and requested group count,
- it selects seeds in exported seed-pool order,
- covered paths are skipped,
- early seed-pool coverage is reported if it happens,
- the artifact is marked diagnostic-only if it uses diagnostic predicates,
- existing old exact-selector feature extraction artifacts still write,
- no Vivado timing constraints are mutated,
- no `group_path`, `set_false_path`, or physopt behavior is introduced by this
  seam,
- no DCP loading, checkpoint, or runtime behavior changed.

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

Prompt 3 should normally remove no tests. Benchmark failures must be
investigated. Do not ignore failures that affect software masking, seed-pool
shape compatibility, existing exact-selector artifacts, imports, or benchmark
artifact writing.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify implementation details.

For this prompt, most behavior is pure Python and should be verified against
local code and tests. If you rely on external API behavior, generated artifact
format details, Vivado/RapidWright behavior, or command-line semantics, verify
the exact behavior first rather than relying on memory. Use targeted sources and
mention them in the final response.

## Completion Criteria

You may finish only when:

- Software masking helpers over the fixed seed pool are implemented.
- Normal and no-through fallback coverage semantics match `context.md`.
- Seed selection walks the fixed seed pool in deterministic slack/export order.
- Covered paths are skipped and the first uncovered path is selected.
- The helper can report that the seed-pool horizon is fully covered before five
  groups.
- Changes are limited to the files required for Prompt 3.
- Prompt 1 and Prompt 2 contracts are preserved.
- Focused unit tests pass.
- The lightweight feature extraction benchmark software-masking smoke passes,
  or a real environment blocker is investigated and reported.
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