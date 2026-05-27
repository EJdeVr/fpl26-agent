Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement the first code seam for the new feature-extraction path-group creation
flow: a pure Python data model and deterministic helper functions for
critical-path branch-cluster path groups.

This prompt corresponds to Seam 1 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This is not an integration prompt. It should establish reusable predicate,
identity, validation, and admission-order contracts that later prompts will wire
to Vivado failing seed-pool export, RapidWright branch extraction, generated Tcl,
and the main controller loop.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 1 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for the final critical-path clustering behavior. For this
    prompt, focus on final abstraction, core parameters, group metadata,
    admission reasons, width cap, sanity checks, and intentionally out-of-scope
    behavior.
- `src/fpl26_agent/features/contracts.py`
  - Existing exact-selector hashing/schema style, canonical JSON behavior,
    `pg_` group ID prefix, and 10-character SHA-256 prefix convention.
- `src/fpl26_agent/features/candidate_groups.py`
  - Current old exact startpoint-to-endpoint group builder. Use only as context;
    do not replace it in this prompt.
- `tests/unit/test_feature_modules.py`
  - Existing exact selector contract tests and local test style.
- `tests/unit/test_vivado_timing_path_caps.py`
  - Existing downstream assumptions around candidate snapshots and
    RapidWright-bound timing-path evidence limits.

Useful reference if you need benchmark flags:

- `tools/feature_extraction/README.md`
  - Focused feature extraction benchmark entry point, current artifact names, and
    current exact-selector behavior.

Do not inspect broad historical docs, unrelated runtime code, or the Java worker
unless a focused test or benchmark failure requires it.

## Context From The Final Design

The larger feature extraction reimplementation replaces the current exact
startpoint-to-endpoint candidate group model with critical-path clustering.

Final intended strategy:

```text
top failing Vivado timing paths
-> recover per-net physical branch evidence with RapidWright
-> choose the worst uncovered seed path
-> find the best shared bottleneck on that seed path
-> emit a Vivado path group covering only failing seed paths through that bottleneck
-> fall back to an exact seed path when no shared bottleneck is proven or plausible
-> repeat
```

Path groups are built only from actual failing Vivado seed paths. A generated
group may cover one seed path or multiple seed paths, but every covered path must
come from the failing seed pool. RapidWright physical evidence may explain why
paths are grouped, but Vivado timing paths define which paths currently matter.

The extractor should normally create up to:

```text
N_GROUPS = 5
```

`PG_AUTO_0` must contain the current absolute worst failing setup path when any
failing paths are available. This prompt does not implement the full group
creation loop, but the data model must be able to represent that future
behavior.

## Group Kinds To Model

There are two group kinds.

### Clustered Bottleneck Group

A clustered group represents two or more failing seed paths that share a
bottleneck anchor.

Internal representation:

```text
PG_AUTO_i =
    seed path P
  + match_anchor physical branch evidence
  + emit_through Vivado object
  + covered failing seed paths
  + startpoints of covered seed paths
  + endpoints of covered seed paths
```

Future Tcl form:

```tcl
group_path -name PG_AUTO_i \
  -from    $from_set_i \
  -through $emit_through_i \
  -to      $to_set_i
```

`match_anchor` is the physical resource used to prove or explain the cluster. It
may be a PIP, node, or branch resource recovered from RapidWright.

`emit_through` is the legal Vivado object used in Tcl. It must be tied to the
chosen physical anchor and is normally a precise pin, a net, or a cell. Branch
resources are matching evidence. They are not assumed to be directly legal
`group_path -through` objects.

### Exact Seed-Boundary Fallback

If no meaningful shared bottleneck is available for a seed path, later prompts
will emit a single-path group:

```tcl
group_path -name PG_AUTO_i \
  -from $seed_startpoint \
  -to   $seed_endpoint
```

The model must represent this as:

```text
group_kind = exact_seed_boundary
no_through_fallback = true
covered_seed_count = 1
emit_through = null
match_anchor = null
```

This fallback is valid and expected. If the absolute worst path has no shared
branch/resource overlap with any other failing seed path, optimizing it by itself
is usually the cleanest group.

## Constants And Concepts

Create clear constants for group kinds, object kinds, admission reasons, and
branch relation/rejection concepts. Use these exact values unless the local code
has a stronger established naming pattern:

```text
GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER = "critical_path_branch_cluster"
GROUP_KIND_EXACT_SEED_BOUNDARY = "exact_seed_boundary"

EMIT_THROUGH_KIND_NET = "net"
EMIT_THROUGH_KIND_PIN = "pin"
EMIT_THROUGH_KIND_CELL = "cell"

ADMISSION_REASON_SEED_ANCHOR = "seed_anchor"
ADMISSION_REASON_PROVEN_BRANCH_OVERLAP = "proven_branch_overlap"
ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH =
    "plausible_same_through_unknown_branch"

BRANCH_OVERLAP_STATUS_SEED = "seed"
BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR = "contains_anchor"
BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH =
    "same_through_unknown_branch"

REJECTION_REASON_MISSING_THROUGH_OBJECT = "missing_through_object"
REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH =
    "same_through_definite_different_branch"
REJECTION_REASON_WIDTH_LIMIT = "width_limit"
REJECTION_REASON_UNSUPPORTED_RELATION = "unsupported_relation"
```

The main width budget is:

```text
MAX_GROUP_WIDTH = 512
group_width = |from_set| * |to_set|
group_width <= MAX_GROUP_WIDTH
```

Do not add separate core knobs for launch/capture counts, physical radius,
hierarchy escape, generic traversal depth, or large central windows.

## Required Data Model

Create a new pure Python module, likely:

```text
src/fpl26_agent/features/path_group_creation.py
```

The module must not call Vivado, RapidWright, Tcl sessions, the Java worker, or
the feature extraction benchmark.

Introduce structured, deterministic objects for the new predicate and clustering
contract. Exact class names may follow local style, but the model must represent
at least:

- generated group ID/name
- group kind
- seed path identity, rank, slack, startpoint, endpoint
- covered seed path IDs
- covered seed path count
- `from_set`, derived from covered seed-path startpoints
- `to_set`, derived from covered seed-path endpoints
- `group_width = len(from_set) * len(to_set)`
- configured `MAX_GROUP_WIDTH`
- `match_anchor` physical branch evidence
- `emit_through` Vivado object kind/name/resolver
- `no_through_fallback`
- admission reason per covered path
- branch overlap status per covered path
- rejection reason samples, capped or caller-supplied
- seed-pool metadata, such as seed pool size, seed pool nworst, and failing seed
  count
- generated Tcl metadata placeholder fields, such as generated Tcl text,
  resolver status, or `None` values for later seams

Useful small objects may include:

- `SeedPathIdentity` or `SeedPathRecord`
  - `path_id`, rank, slack, startpoint, endpoint.
- `CoveredSeedPath`
  - path ID, rank, slack, startpoint, endpoint, admission reason,
    branch-overlap status, `emit_through_present`.
- `MatchAnchor`
  - anchor kind, deterministic physical resource names, net/source/sink/segment
    metadata when available, and path-position metadata for future tie-breaks.
- `EmitThroughObject`
  - object kind, object name, resolver kind (`get_nets`, `get_pins`,
    `get_cells`), and optional status placeholder.
- `PathGroupPredicate` or similar
  - the complete clustered or fallback predicate.

Keep comments succinct. Add comments only where the invariant is not obvious.

## Predicate Invariants

The new module must enforce or provide validation for these invariants:

- Every covered path must come from the caller-provided failing seed-pool ID set
  when such a set is supplied.
- The seed path is included in `covered_seed_paths`.
- `from_set` is non-empty.
- `to_set` is non-empty.
- `group_width == len(from_set) * len(to_set)`.
- `group_width <= MAX_GROUP_WIDTH` when a maximum width is supplied.
- Clustered groups have:
  - `group_kind = critical_path_branch_cluster`
  - `no_through_fallback = false`
  - at least two covered seed paths
  - non-empty `match_anchor`
  - non-empty `emit_through`
- Exact seed-boundary fallback groups have:
  - `group_kind = exact_seed_boundary`
  - `no_through_fallback = true`
  - exactly one covered seed path
  - covered path is the seed path
  - `from_set = {seed_startpoint}`
  - `to_set = {seed_endpoint}`
  - `match_anchor = null`
  - `emit_through = null`
- Covered seed path IDs must be unique.
- Duplicate startpoints/endpoints should be canonicalized deterministically.
  Prefer stripping, de-duplicating, and sorting set-like fields
  lexicographically. Covered path order itself is semantic and should follow
  admission order.
- Stable serialization must not depend on input list ordering for set-like
  fields.
- All JSON-serialized numeric values must be finite.

Do not change the existing exact selector contract in `contracts.py` unless it
is strictly necessary for this seam. The current
`CandidatePathSelector` / `exact_startpoint_to_endpoint` behavior must continue
to work unchanged after Prompt 1.

## Duplicate Identity And Stable IDs

Implement a deterministic duplicate identity/key for predicates.

A group is an exact duplicate if it has the same:

```text
group_kind
seed startpoint
seed endpoint
covered seed path ids
from_set
to_set
emit_through object kind
emit_through object name
no_through_fallback flag
```

Overlap is allowed. Same-region groups are allowed. Only exact duplicates are
duplicates.

Provide either:

- a duplicate-key helper, or
- an `is_exact_duplicate` helper.

Provide deterministic generated group IDs/names for the new predicate model.
Use the existing repository style:

- `contracts.py` uses canonical JSON and SHA-256.
- existing candidate IDs use the `pg_` prefix.
- selector hash length is currently 10 hex characters.

The generated ID should depend only on predicate identity fields. It must not
depend on transient fields such as current rank, debug notes, generated Tcl text,
budget-exhaustion flags, branch-resolution diagnostics, benchmark paths, or raw
timing diagnostics.

Generated IDs/names must be stable across equivalent input orderings when
set-like fields are canonicalized.

## Admission Helper Under Width Cap

Implement a pure helper for deterministic admission under `MAX_GROUP_WIDTH`.
This helper should not classify branch evidence; later prompts will do that.
It should accept already-classified candidates in these tiers:

```text
1. seed path P
2. proven same-branch paths, sorted by seed rank
3. plausible same-through unknown-branch paths, sorted by seed rank
```

Admission order:

```text
Always include P.
Add proven same-branch paths by seed rank while width fits.
Then add plausible same-through unknown-branch paths by seed rank while width fits.
```

For any candidate path, compute resulting width as:

```text
from_set = unique STARTPOINT_PIN values of admitted paths
to_set = unique ENDPOINT_PIN values of admitted paths
group_width = len(from_set) * len(to_set)
```

If adding a companion path would make:

```text
group_width > MAX_GROUP_WIDTH
```

skip that path and continue to the next path in the same or later admission tier.
A rejected candidate must not reject the whole group.

The group must always retain `P`. If no companion path fits or no companion path
exists, the helper should make it easy for callers to emit exact seed-boundary
fallback for `P` rather than pretending a one-path clustered group exists.

Each admitted path must record an admission reason:

```text
seed_anchor
proven_branch_overlap
plausible_same_through_unknown_branch
```

Each skipped path should be able to record a rejection reason, especially:

```text
width_limit
```

## Out Of Scope

Do not implement these later seams in Prompt 1:

- Vivado failing seed-pool export.
- The final `get_timing_paths -setup -max_paths 100 -nworst 100 -unique_pins
  -sort_by slack -slack_lesser_than 0.0 -no_report_unconstrained` query.
- Exporting per-net source/sink timing segments.
- RapidWright branch extraction or worker RPC.
- `DesignTools.getConnectionPIPs` usage or caching.
- Branch-relation classification from real branch evidence.
- Branch-anchor selection.
- Legal Vivado `emit_through` resolution.
- Low-ambiguity Vivado-object fallback selection.
- Generated `group_path` Tcl.
- Cheap Vivado object resolution.
- Predicate-based representative path matching.
- Java enrichment changes.
- Main controller-loop integration.
- Cleanup of old exact selector production code.
- Changes to DCP loading, checkpoint ownership, runtime promotion, rollback, or
  physopt recipes.

The old `candidate_groups.py` flow should still be the production path after
this prompt. Later prompts will integrate the new model.

## Likely Files To Change

Expected code changes:

- Add `src/fpl26_agent/features/path_group_creation.py`
  - Pure data model and helpers described above.
- Add focused unit tests, likely `tests/unit/test_path_group_creation.py`
  - Tests for the new pure model.

Possible small changes:

- `src/fpl26_agent/features/__init__.py`
  - Only if local package-export style requires exposing the new module. Avoid
    broad imports that add side effects.

Any additional file change must be justified in the final response and must stay
strictly tied to Prompt 1.

## Unit Test Requirements

Add narrow unit tests for the new module. Cover at least:

- Exact seed-boundary fallback invariants.
- Clustered group invariants.
- Clustered groups require at least two covered seed paths.
- Fallback groups require exactly one covered path and no `emit_through` or
  `match_anchor`.
- Covered path IDs must come from the supplied failing seed-pool ID set.
- Non-seed paths cannot be represented as covered group members.
- `from_set`, `to_set`, and `group_width` are derived from covered seed paths.
- `group_width` enforces `MAX_GROUP_WIDTH`.
- Admission starts with the seed path and always retains it.
- Admission order is seed, proven overlaps by rank, then plausible
  same-through unknowns by rank.
- A candidate that does not fit is skipped while later fitting candidates may
  still be admitted.
- Rejected paths do not reject the whole group.
- Duplicate identity is stable.
- Duplicate identity changes when any defining predicate field changes:
  seed endpoint, covered seed path IDs, `from_set`, `to_set`,
  `emit_through`, or fallback flag.
- Generated group IDs/names use the `pg_` prefix, 10 hex SHA-256 prefix style,
  and are stable for equivalent predicates.
- Generated group IDs/names do not change when transient fields such as generated
  Tcl placeholder text, debug notes, or branch diagnostics change.
- Set-like fields are canonicalized deterministically across equivalent input
  orderings.
- Existing exact-selector behavior in `contracts.py` remains unchanged.

Run focused tests:

```powershell
python -m pytest tests\unit\test_path_group_creation.py -q
```

Also run the small existing unit coverage most likely to catch accidental exact
selector regressions:

```powershell
python -m pytest tests\unit\test_feature_modules.py tests\unit\test_vivado_timing_path_caps.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Because Prompt 1 should not integrate the new model into production extraction,
the feature extraction benchmark is a regression smoke rather than proof that the
new model is active.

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
- `rapidwright_enrichment.json`
- `final_feature_matrix.json`

Success for this prompt means:

- the benchmark still completes with the old production exact-selector flow;
- old candidate groups and final matrix are still written;
- the new Prompt-1 module does not break package imports;
- no DCP loading, checkpoint, runtime, promotion, rollback, or physopt behavior
  changed.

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
format details, Vivado/RapidWright behavior, command-line semantics, or
serialization behavior, verify the exact behavior first rather than relying on
memory. Use targeted authoritative sources and mention them in the final
response.

## Completion Criteria

You may finish only when:

- the new pure critical-path path-group data model and helpers are implemented;
- changes are limited to the files required for Prompt 1;
- relevant requirements from `context.md` are reflected in model invariants,
  admission helper behavior, duplicate identity, and stable IDs;
- the old exact selector production path still works unchanged;
- focused unit tests for the new module pass;
- existing exact-selector regression tests listed above pass;
- the lightweight feature extraction benchmark passes, or a real environment
  blocker is investigated and reported;
- benchmark outputs/logs are inspected when the benchmark runs;
- any external API or tool behavior used by the implementation is verified;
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
