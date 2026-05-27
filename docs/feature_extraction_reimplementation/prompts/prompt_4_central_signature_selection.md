Prompt 4

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work
## Objective

Implement deterministic central signature selection for the new path-group
creation flow.

This prompt corresponds to Seam 4 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

Prompt 4 should add pure Python logic that chooses:

```text
default central signature set = one middle internal seed-path data net or pin
retry central signature set   = up to three adjacent seed-path data objects
```

and produces the rare no-through fallback metadata when no usable seed-path data
object exists.

This prompt must not run RapidWright discovery, emit `group_path` Tcl, or
integrate the new path-group builder into production feature extraction.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 4 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for central signature selection, control-object filtering,
    no-through fallback, and the one-to-three widening rule.
- `docs/feature_extraction_reimplementation/prompts/prompt_1_path_group_data_model.md`
  - Prompt 1 contract for path-group predicate fields and no-through fallback
    metadata.
- `docs/feature_extraction_reimplementation/prompts/prompt_2_seed_pool_legal_boundary_export.md`
  - Prompt 2 contract for seed-pool timing path records.
- `docs/feature_extraction_reimplementation/prompts/prompt_3_software_masking_seed_selection.md`
  - Prompt 3 contract for seed-pool masking and diagnostic benchmark smoke.
- `src/fpl26_agent/features/path_group_creation.py`
  - Expected home for pure path-group predicate helpers from Prompts 1 and 3.
- `src/fpl26_agent/features/vivado_timing.py`
  - `VivadoCriticalPathRecord` fields used as selector input: ordered pins,
    ordered nets, seed startpoint, seed endpoint, slack, and timing metadata.
- `tests/unit/test_path_group_creation.py`
  - Existing pure path-group tests to extend.

If Prompts 1, 2, or 3 have not been implemented yet, stop and report that this
prompt is blocked by the prompt sequence. Do not quietly implement earlier
seams inside Prompt 4.

Do not inspect broad historical docs, unrelated runtime code, Java enrichment,
or physopt actions unless a focused failure requires it.

## Context From The Final Design

Each final path group will eventually have this normal shape:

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

If the central signature set contains more than one object, later prompts will
emit repeated `group_path` commands with the same group name:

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

They are not an ordered AND-chain. For that reason, the central signature set is
tightly capped.

Normal groups have a non-empty central signature set. There is one rare
exception. If no meaningful `-through` object can be resolved from the seed path,
emit an exact seed-boundary group in later Tcl:

```text
-from
-to
```

and represent it with:

```text
no_through_fallback = true
group_kind = exact_seed_boundary
central_signature_count = 0
central_signature_set = {}
```

For no-through fallback groups, later discovery/admission steps are skipped and
the group remains `-from seed_sp -to seed_ep`.

## Required Central Signature Behavior

The central signature set is one or three internal data objects from the seed
path. It must be homogeneous:

```text
all nets
or
all pins
```

Do not mix nets and pins in one central signature set. This keeps later Tcl
generation simple and deterministic.

Default:

```text
central_signature_set = { middle internal data net_or_pin }
```

Controlled widening:

```text
if group_width == 1 after discovery/admission:
    retry once with up to 3 adjacent internal seed-path data objects
```

The widened set uses the same object kind as the default signature. If the
default signature is a net, the widened set uses adjacent internal data nets. If
the default signature is a pin, the widened set uses adjacent internal data
pins.

The widened set is:

```text
previous internal data object
middle internal data object
next internal data object
```

The maximum central signature count is 3. Do not widen to large cell windows.

If the widened retry still produces `group_width == 1`, later prompts keep the
group as an isolated seed-path group.

The three-signature retry is a new discovery attempt. It receives a fresh
reverse `SEARCH_WORK_BUDGET` and a fresh forward `SEARCH_WORK_BUDGET`. Prompt 4
does not run discovery or budgets; it should expose enough metadata for later
prompts to know the retry signature set is a fresh attempt.

## Mechanical Data Object Filter

A seed-path data net or pin is an object from `seed_nets` or `seed_pins` after
removing:

```text
seed_sp
seed_ep
clock pins and clock nets
reset pins and reset nets
clock-enable pins and clock-enable nets
global-control-looking objects
known control pin roles such as C, CLK, R, RST, RESET, CE, CLR, PRE, SET
```

Implement this as a deterministic mechanical filter, not as a scoring heuristic
or hidden tuning knob.

Use at least these rules:

- Normalize empty strings away.
- Preserve seed-path order after filtering.
- Remove exact matches to `seed_sp` and `seed_ep`.
- For pins, inspect the final pin role after the last `/`.
- Exclude pin roles exactly matching:

```text
C
CLK
R
RST
RESET
CE
CLR
PRE
SET
```

- For pins and nets, use a small explicit control-token check on the basename or
  tokenized object name to exclude obvious global/control-like objects. Use
  deterministic tokens such as:

```text
clk
clock
rst
reset
ce
clr
clear
pre
preset
set
enable
```

Do not make the token list configurable in this prompt. Do not add physical
radius, hierarchy escape, fanout, or route-shape filters.

The filter should be conservative. It is better to choose a slightly
endpoint-adjacent data object than to invent a broad control-like signature.

## Deterministic Default Selection

Given one seed timing path:

1. Build the ordered list of internal seed-path data nets.
2. Remove:

```text
seed startpoint object
seed endpoint object
clock/reset/CE/global-control-looking objects
```

3. Choose the middle remaining net by seed-path order.
4. If the count is even, choose the earlier of the two middle nets.
5. If no valid internal data net exists, repeat the same rule for internal
   seed-path data pins.

The exact middle index rule should be:

```text
middle_index = (count - 1) // 2
```

This gives the earlier of the two middle objects when the count is even.

Use seed-path order, not object-name order, for the middle choice.

## Endpoint-Adjacent Fallback Before No-Through

If no valid internal central signature exists:

1. Use the first resolvable seed-path data net.
2. If none exists, use the first resolvable seed-path data pin.
3. Endpoint-adjacent is allowed here.
4. Do not use `seed_sp` or `seed_ep` themselves.
5. Do not use obvious clock/reset/CE/control-like objects.

Prompt 4 should not call Vivado to resolve objects. Treat non-empty exported
seed-path object names as selectable unless the Prompt 1/2 code already provides
a pure `resolvable_names` or equivalent set. If such a set exists, support it
without making Vivado calls. Final Tcl object resolution belongs to later seams.

If that also fails, return or build an exact seed-boundary no-through fallback:

```text
central_signature_set = {}
central_signature_type = none
central_signature_count = 0
no_through_fallback = true
group_kind = exact_seed_boundary
```

Do not stop group creation merely because central signature extraction was too
strict. The Vivado seed path is authoritative enough to keep as an exact
seed-boundary fallback.

## Widened Retry Set Construction

For a normal default signature selection, provide a widened retry set.

Rules:

- The retry set uses the same object kind as the default selection.
- It is built from the same filtered ordered data-object list used for the
  default selection.
- It contains up to:

```text
previous object
middle/default object
next object
```

- Preserve seed-path order in the retry set.
- At the beginning or end of a list, emit only available adjacent objects.
- Never emit more than three objects.
- Never mix nets and pins.
- If the default selection came from the endpoint-adjacent fallback list, use
  the same object kind and adjacent objects from that fallback list when
  possible.
- If no-through fallback was selected, the widened retry set remains empty and
  no retry is applicable.

Expose metadata that lets later prompts record:

```text
central_signature_type
central_signature_object_names
central_signature_count
default_signature_object_name
widened_signature_object_names
selection_source
selected_index
widening_available
no_through_fallback
no_through_reason
```

Use clear deterministic string values for `selection_source`, for example:

```text
middle_internal_net
middle_internal_pin
first_resolvable_data_net
first_resolvable_data_pin
no_through_fallback
```

Do not store inferred timing causes such as `routing_dominated` or
`logic_dominated`.

## Traversal Direction Metadata

Prompt 4 does not implement RapidWright traversal. However, the selected
signature type must be precise enough for later traversal:

For a central net:

```text
reverse discovery starts from the net driver/source side
forward discovery starts from the net sink/load side
```

For a central output pin:

```text
reverse discovery starts upstream through the owning cell inputs
forward discovery starts through the driven net/load side
```

For a central input pin:

```text
reverse discovery starts through the driving net/source side
forward discovery starts downstream through the owning cell output side
```

Prompt 4 does not need to determine pin direction from Vivado unless that data
already exists in the seed-path record. It should at least preserve
`central_signature_type = net` or `pin` and the object names so Prompt 7 can
apply these traversal rules.

## Implementation Guidance

Implement this in the pure path-group creation layer, likely:

```text
src/fpl26_agent/features/path_group_creation.py
```

Use the Prompt 1 predicate data model and no-through constants rather than
inventing conflicting values.

Useful helper shapes include:

```text
select_central_signature(seed_path)
build_default_central_signature_set(seed_path)
build_widened_central_signature_set(seed_path, default_selection)
should_retry_with_widened_signature(group_width)
```

Exact names may follow local style. The API must remain easy for later prompts
to call from seed-only group creation and RapidWright discovery.

The selector should accept either:

- `VivadoCriticalPathRecord` from `src/fpl26_agent/features/vivado_timing.py`,
  or
- a narrow mapping/test fixture with equivalent fields.

Required input fields:

```text
timing_startpoint_pin
timing_endpoint_pin
ordered_nets
ordered_pins
```

Optional useful fields:

```text
path_rank
slack_ns
ordered_cells
net_source_pins
net_sink_pins
first_data_source_pin
capture_data_pin
```

Do not mutate the input seed path.

Do not call Vivado, RapidWright, Tcl sessions, or the Java worker from this
module.

## Diagnostic Benchmark Smoke

Add or extend a narrow benchmark smoke only if Prompts 2/3 already added the
seed-pool diagnostic flags/artifacts. This smoke should prove central signature
selection works against real exported seed paths.

Suggested opt-in flag:

```text
--exercise-path-group-central-signature-selection
```

When enabled, the benchmark should:

1. Ensure the Prompt 2 seed-pool export is available.
2. Optionally reuse Prompt 3 diagnostic selected seed paths.
3. Run central signature selection on a small bounded number of seed paths from
   the seed pool.
4. Write a compact artifact such as:

```text
path_group_central_signature_selection_smoke.json
```

5. Add a timeline event with a clear operation name, for example:

```text
path_group_central_signature_selection
```

The artifact should include for each sampled seed path:

```text
path_rank
seed_startpoint
seed_endpoint
default_signature_type
default_signature_names
widened_signature_names
selection_source
widening_available
no_through_fallback
no_through_reason, if any
diagnostic_only = true
```

This smoke is diagnostic only. It must not create generated Vivado path groups,
run RapidWright frontier discovery, source Tcl, or replace the old production
exact-selector feature extraction flow.

## Out Of Scope

Do not implement these later seams in Prompt 4:

- Vivado seed-pool Tcl export or parser work from Prompt 2, except tiny
  compatibility fixes if Prompt 2 already exists and tests reveal a narrow bug.
- Software masking from Prompt 3, except preserving and reusing existing helpers.
- RapidWright frontier discovery or worker RPC.
- Launch/capture frontier discovery.
- Candidate validation against legal boundary name sets.
- Candidate admission under `MAX_GROUP_WIDTH`, beyond preserving Prompt 1
  helpers.
- Running discovery/admission to decide whether the widened retry is needed.
- Generated `group_path` Tcl.
- Cheap Vivado object resolution for generated groups.
- Predicate-based representative path matching.
- Java enrichment changes.
- Main controller-loop integration.
- Cleanup of old exact selector code and config.
- Changes to DCP loading, checkpoint ownership, runtime promotion, or
  optimization behavior.

The old `candidate_groups.py` exact-selector flow should still be the production
feature extraction path after this prompt. Prompt 4 adds central-signature
selection building blocks and an optional diagnostic smoke artifact only.

## Likely Files To Change

Expected code changes:

- `src/fpl26_agent/features/path_group_creation.py`
  - Add central signature selection, filtering, no-through fallback, and widened
    retry set helpers.
- `tests/unit/test_path_group_creation.py`
  - Add focused central signature selection tests.

Possible small changes:

- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the optional central-signature diagnostic smoke flag/artifact, only if
    Prompts 2/3 already have the seed-pool smoke plumbing.
- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs a short note.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if the new smoke timeline event needs focused coverage.

Any additional file change must be justified in the final response and must stay
strictly tied to Prompt 4.

## Unit Test Requirements

Add focused tests for central signature selection. Cover at least:

- Odd-length ordered data net list chooses the true middle net.
- Even-length ordered data net list chooses the earlier of the two middle nets.
- Net selection is preferred over pin selection when valid data nets exist.
- Pin fallback is used when all nets are filtered out or absent.
- Seed startpoint and seed endpoint are not selected.
- Control pin roles are filtered:

```text
C
CLK
R
RST
RESET
CE
CLR
PRE
SET
```

- Obvious clock/reset/CE/control-like net names are filtered by the explicit
  token list.
- Data object filtering preserves seed-path order.
- Duplicate object names are handled deterministically.
- Endpoint-adjacent fallback selects the first data net when no valid internal
  signature exists.
- Endpoint-adjacent fallback selects the first data pin when no data net exists.
- No-through fallback metadata is produced when no usable data net or pin
  exists.
- No-through fallback has:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
central_signature_count = 0
central_signature_type = none
central_signature_names = ()
```

- Widened retry set contains previous/default/next objects in seed-path order.
- Widened retry set emits only available adjacent objects at list edges.
- Widened retry set never exceeds three objects.
- Widened retry set stays homogeneous: all nets or all pins.
- `should_retry_with_widened_signature(group_width)` or equivalent returns true
  only for `group_width == 1` and a normal selectable signature.
- The selector does not mutate input seed-path records or mappings.

Run focused tests:

```powershell
python -m pytest tests\unit\test_path_group_creation.py -q
```

Also run Prompt 2/3 focused tests if they exist because Prompt 4 consumes their
data shapes:

```powershell
python -m pytest tests\unit\test_vivado_timing_seed_pool.py -q
```

If those tests live in another file, run that focused file instead.

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with the central-signature
diagnostic enabled if the Prompt 2/3 benchmark smoke plumbing exists. Prefer
`vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if the preferred DCP is
unavailable.

Example command, assuming the suggested flags:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_4_central_signature_$stamp" `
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
  --exercise-path-group-central-signature-selection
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
- Prompt 3 software-masking smoke artifact, if used
- `path_group_central_signature_selection_smoke.json` or chosen equivalent
  artifact
- existing `candidate_path_group_snapshot.json`
- existing `final_feature_matrix.json`

Success for this prompt means:

- the central-signature smoke artifact exists and is compact JSON,
- every normal sampled selection has a non-empty homogeneous signature set,
- default signature count is one for normal selections,
- widened signature count is between one and three for normal selections,
- no-through fallback selections, if any, have empty signatures and explicit
  fallback metadata,
- the artifact is marked diagnostic-only,
- existing old exact-selector feature extraction artifacts still write,
- no Vivado timing constraints are mutated,
- no `group_path`, `set_false_path`, RapidWright discovery, or physopt behavior
  is introduced by this seam,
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

Prompt 4 should normally remove no tests. Benchmark failures must be
investigated. Do not ignore failures that affect central signature selection,
seed-pool shape compatibility, existing exact-selector artifacts, imports, or
benchmark artifact writing.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify implementation details.

For this prompt, most behavior is pure Python and should be verified against
local code and tests. If you rely on external API behavior, generated artifact
format details, Vivado object naming conventions, or command-line semantics,
verify the exact behavior first rather than relying on memory. Use targeted
sources and mention them in the final response.

## Completion Criteria

You may finish only when:

- Deterministic central signature selection is implemented.
- Net-first, pin fallback, endpoint-adjacent fallback, and no-through fallback
  behavior match `context.md`.
- The one-to-three widened retry signature set is implemented and capped.
- Central signature sets remain homogeneous.
- Control-object filtering is mechanical, deterministic, and tested.
- Changes are limited to the files required for Prompt 4.
- Prompt 1, Prompt 2, and Prompt 3 contracts are preserved.
- Focused unit tests pass.
- The lightweight feature extraction benchmark central-signature smoke passes,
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
