Prompt 1

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work
## Objective

Implement the first code seam for the new feature-extraction path-group creation
flow: a pure Python data model and deterministic helper functions for hourglass
path-group predicates.

This prompt corresponds to Seam 1 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This is not an integration prompt. It should establish the reusable predicate
contract and unit-tested algorithm primitives that later prompts will wire to
Vivado seed-pool export, RapidWright frontier discovery, generated Tcl, and the
main controller loop.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 1 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for the final path-group creation behavior.
- `src/fpl26_agent/features/contracts.py`
  - Existing exact-selector hashing/schema style and current group ID prefix.
- `src/fpl26_agent/features/candidate_groups.py`
  - Current old exact startpoint-to-endpoint group builder. Use only as context;
    do not replace it in this prompt.
- `tests/unit/test_feature_modules.py`
  - Existing exact selector contract tests.
- `tests/unit/test_vivado_timing_path_caps.py`
  - Existing downstream assumptions around candidate snapshots and RapidWright
    payloads.

Useful reference if you need benchmark flags:

- `tools/feature_extraction/README.md`
  - Focused feature extraction benchmark entry point and artifact names.

Do not inspect broad historical docs, unrelated runtime code, or the full Java
worker unless a focused test failure requires it.

## Context From The Final Design

The larger feature extraction reimplementation replaces the current exact
startpoint-to-endpoint path-group model with hourglass path groups.

Final intended group shape:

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

If the central signature set has multiple objects, later prompts will emit
repeated `group_path` calls with the same group name. The repeated `-through`
objects are OR-like:

```text
paths through sig0 OR sig1 OR sig2
```

They are not an ordered AND-chain. For that reason, the signature set is tightly
capped.

Normal groups have:

```text
-from
-through
-to
```

There is one rare exception. If no meaningful `-through` object can be resolved
from the seed path, the group may be emitted as an exact seed-boundary group:

```tcl
group_path -name PG_AUTO_i \
  -from $seed_sp \
  -to   $seed_ep
```

and must be represented with:

```text
no_through_fallback = true
group_kind = exact_seed_boundary
central_signature_count = 0
central_signature_set = {}
```

No launch or capture side is ever omitted. If no non-seed boundaries are
admitted, the normal group remains:

```text
{seed_sp} + central signature set + {seed_ep}
```

## Core Parameters To Preserve

The final algorithm has two real graph/group budgets:

```text
SEARCH_WORK_BUDGET
  Maximum RapidWright graph objects visited per discovery direction.

MAX_GROUP_WIDTH
  Maximum final predicate width:
  |launch_frontier| * |capture_frontier| <= MAX_GROUP_WIDTH
```

Recommended starting values from `context.md`:

```text
N_GROUPS = 5
SEARCH_WORK_BUDGET = 2000 graph objects per direction
MAX_GROUP_WIDTH = 256 or 512
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 3
```

This prompt should not add extra core knobs such as launch frontier count,
capture frontier count, physical radius, hierarchy escape, traversal depth, or
large central window size.

## Required Data Model

Create a new pure Python module, likely:

```text
src/fpl26_agent/features/path_group_creation.py
```

The module should not call Vivado, RapidWright, Tcl sessions, the Java worker,
or the feature extraction benchmark.

Introduce structured, deterministic objects for the new predicate. The exact
class names may follow local style, but the model must represent at least:

- path group name or stable generated group ID
- seed path identity and timing metadata
- seed startpoint
- seed endpoint
- launch frontier
- capture frontier
- central signature type
- central signature names
- central signature count
- `no_through_fallback`
- `group_kind`
- `group_width`
- seed-pool metadata
- search budget metadata
- generated Tcl metadata placeholder fields, if useful for later seams

Use clear constants for group/signature concepts. Suggested values:

```text
GROUP_KIND_HOURGLASS = "hourglass_path_group"
GROUP_KIND_EXACT_SEED_BOUNDARY = "exact_seed_boundary"
SIGNATURE_TYPE_NET = "net"
SIGNATURE_TYPE_PIN = "pin"
SIGNATURE_TYPE_NONE = "none"
```

Do not change the existing exact selector contract in `contracts.py` unless it
is strictly necessary for this seam. The current
`CandidatePathSelector`/`exact_startpoint_to_endpoint` behavior must continue to
work unchanged after Prompt 1.

## Predicate Invariants

The new module must enforce or provide validation for these invariants:

- Launch frontier is non-empty.
- Capture frontier is non-empty.
- `group_width == len(launch_frontier) * len(capture_frontier)`.
- `group_width <= MAX_GROUP_WIDTH` when a maximum width is supplied.
- Normal hourglass groups have a non-empty central signature set.
- Normal hourglass groups have `no_through_fallback == false`.
- No-through fallback groups have:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
central_signature_count = 0
central_signature_type = none
central_signature_names = ()
```

- Central signature sets are homogeneous: all nets or all pins. Do not allow
  mixed net/pin sets in one predicate.
- Duplicate launch/capture/signature names should be either rejected or
  canonicalized deterministically. Choose one behavior and test it.
- Stable serialization must not depend on input list ordering unless order is
  explicitly part of the semantic contract. If you sort during canonicalization,
  document that in the code/test names.

Keep comments succinct. Add comments only where the invariant is not obvious.

## Software Covered-Path Check

Implement a pure helper for deciding whether a timing path is covered by a
previously created path-group predicate.

Normal coverage:

```text
STARTPOINT_PIN is in predicate.launch_frontier
ENDPOINT_PIN is in predicate.capture_frontier
path contains any object in predicate.central_signature_set
```

No-through fallback coverage:

```text
STARTPOINT_PIN is in predicate.launch_frontier
ENDPOINT_PIN is in predicate.capture_frontier
```

For central signature containment:

```text
net signature:
  path_nets contains the net

pin signature:
  path_pins contains the pin

cell signature, if ever represented:
  path_cells contains the cell
```

The helper should short-circuit:

```text
check startpoint membership first
check endpoint membership second
check path objects only if both sides match
```

This prompt only implements the pure predicate check. It does not yet walk the
Vivado seed pool or export path objects from Tcl.

## Frontier Candidate Admission

Implement pure candidate admission under `MAX_GROUP_WIDTH`.

Start final frontiers with seed boundaries:

```text
L = { seed_sp }
C = { seed_ep }
```

The function should accept already-proven launch/capture candidates. Do not make
this seam decide whether a candidate is structurally legal, in a Vivado legal
boundary set, or backed by a RapidWright witness; those checks belong to later
seams. This seam may model the fields needed for ordering, such as:

```text
side = launch or capture
object_name
graph_hops
witness_signature
```

Build one merged candidate list and order it by:

1. fewer graph hops to/from the central signature set
2. side, with launch before capture as the fixed tie-break
3. stable object-name order

One graph hop means one traversed edge in the future RapidWright connectivity
graph. Prompt 1 only stores/orders the integer hop count; it does not build that
graph.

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

If a candidate does not fit, skip it and continue to the next candidate. A
rejected candidate must not reject the whole group.

Final frontiers:

```text
launch_frontier = L
capture_frontier = C
group_width = |L| * |C|
```

Seed startpoint and seed endpoint must always be retained.

## Duplicate Identity

Implement a deterministic duplicate identity/key for predicates.

A group is an exact duplicate if it has the same:

```text
seed startpoint
seed endpoint
central signature set
launch frontier
capture frontier
```

Overlap is allowed. Same-region groups are allowed. Only exact duplicates are
duplicates.

Provide either:

- a duplicate-key helper, or
- an `is_exact_duplicate` helper,

and test that changing any one of seed endpoint, central signature set, launch
frontier, or capture frontier changes the identity.

## Stable IDs And Names

Provide deterministic generated group IDs/names for the new predicate model.

Use the existing repository style as a guide:

- `contracts.py` uses canonical JSON and a SHA-256 prefix.
- existing candidate IDs use the `pg_` prefix.
- selector hash length is currently 10 hex characters.

Do not make the new stable ID depend on transient fields such as current rank,
debug notes, generated Tcl text, budget-exhaustion flags, or raw timing
diagnostics. It should depend on predicate identity fields.

The generated ID should be stable across equivalent input orderings if your
model canonicalizes sets. Unit tests must lock this behavior.

## Out Of Scope

Do not implement these later seams in Prompt 1:

- Vivado seed-pool export.
- The `get_timing_paths -setup -max_paths 100 -nworst 3 -unique_pins -sort_by slack -no_report_unconstrained`
  query.
- Exporting `LEGAL_STARTPOINT_NAMES` or `LEGAL_ENDPOINT_NAMES`.
- Software masking over the fixed seed pool.
- Deterministic middle-net/middle-pin central signature selection from seed
  path objects.
- Three-signature widening retry.
- Tcl generation for `group_path`.
- Cheap Vivado object resolution.
- RapidWright frontier discovery or worker RPC.
- Python/Java enrichment changes.
- Main controller-loop integration.
- Cleanup of old exact selector production code.
- Changes to DCP loading, checkpoint ownership, runtime promotion, or any
  optimization/physopt flow.

The old `candidate_groups.py` flow should still be the production path after
this prompt. Later prompts will integrate the new model.

## Likely Files To Change

Expected code changes:

- Add `src/fpl26_agent/features/path_group_creation.py`
  - Pure data model and helpers described above.
- Add focused unit tests, likely `tests/unit/test_path_group_creation.py`
  - Tests for the new pure model.

Possible small changes:

- `src/fpl26_agent/features/__init__.py`, only if the package currently exports
  feature modules there and local style expects it.
- Existing unit tests only if importing the new module requires a small
  adjustment. Do not rewrite old exact-selector tests for this prompt.

Any additional file change must be justified in the final response and must stay
strictly tied to Prompt 1.

## Test Requirements

Add narrow unit tests for the new module. Cover at least:

- Normal covered-path check for net signatures.
- Normal covered-path check for pin signatures.
- Covered-path check returns false on startpoint mismatch without requiring path
  object inspection.
- Covered-path check returns false on endpoint mismatch.
- No-through fallback coverage uses only launch and capture frontiers.
- Normal groups reject or canonicalize empty/mixed central signatures according
  to the chosen invariant behavior.
- No-through fallback predicates require zero central signatures and
  `group_kind = exact_seed_boundary`.
- Candidate admission starts from `{seed_sp}` and `{seed_ep}`.
- Candidate admission orders by graph hops, then launch before capture, then
  object name.
- Candidate admission enforces `MAX_GROUP_WIDTH`.
- A candidate that does not fit is skipped while later fitting candidates may
  still be admitted.
- Seed boundaries are always retained.
- Duplicate identity is stable and changes when any defining predicate field
  changes.
- Generated group IDs/names are stable for equivalent predicates.

Run the focused tests:

```powershell
python -m pytest tests\unit\test_path_group_creation.py -q
```

Also run the small existing unit coverage most likely to catch accidental exact
selector regressions:

```powershell
python -m pytest tests\unit\test_feature_modules.py tests\unit\test_vivado_timing_path_caps.py -q
```

Do not run the full unit suite unless a focused failure suggests broader fallout.

## Lightweight Benchmark Requirement

Because Prompt 1 should not integrate the new model into production extraction,
the feature extraction benchmark is a regression smoke rather than proof that
the new model is active.

Run one small benchmark after the unit tests if Vivado, RapidWright, Java, and a
small public DCP are available. Prefer `vexriscv_re-place_2025.1`; use
`amd_mini-isp_2025.1` if the preferred DCP is unavailable.

From the repository root:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_1_data_model_$stamp" `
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
  --rw-max-hot-net-sink-pins 128
```

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status
- case `logs/timeline.md`
- `candidate_path_group_snapshot.json`
- `vivado_critical_paths.json`
- `final_feature_matrix.json`

Success for this prompt means:

- the benchmark still completes with the old production exact-selector flow
  unchanged,
- old candidate groups and final matrix are still written,
- no Prompt-1 code path breaks import/package behavior,
- no DCP loading, checkpoint, or runtime behavior changed.

If real tools or DCPs are unavailable, document the environment blocker in the
final response. Do not claim benchmark proof from a skipped run or dry run.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark checks merely to make
the run pass.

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

Prompt 1 should normally remove no tests and rewrite no old production tests.
Benchmark failures must be investigated. Do not ignore failures that affect the
new model, old exact-selector compatibility, imports, artifact writing, or the
small benchmark smoke.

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

- The new pure path-group creation model and helpers are implemented.
- Changes are limited to the files required for Prompt 1.
- Relevant requirements from `context.md` are reflected in the model invariants,
  coverage helper, admission helper, duplicate identity, and stable IDs.
- The old exact selector production path still works unchanged.
- Focused unit tests for the new module pass.
- Existing exact-selector regression tests listed above pass.
- The lightweight feature extraction benchmark passes, or a real environment
  blocker is investigated and reported.
- Benchmark outputs/logs are inspected when the benchmark runs.
- Any external API or tool behavior used by the implementation is verified.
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