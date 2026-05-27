Prompt 7

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work
## Objective

Add a focused RapidWright worker RPC for path-group frontier discovery.

This prompt corresponds to Seam 7 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

The goal is to let Python ask the warm RapidWright worker for bounded structural
launch/capture boundary candidates around a finalized central signature set.
This RPC must be separate from the existing candidate-group enrichment path.

This prompt should establish:

- a Python request/response contract for frontier discovery
- a Java worker method that performs bounded reverse/forward graph traversal
- deterministic raw launch/capture candidate responses with witnesses
- diagnostics for unresolved signatures and skipped structural boundaries
- a lightweight benchmark artifact proving the RPC works on a small DCP

Do not implement final candidate admission under `MAX_GROUP_WIDTH` in this
prompt. Do not change downstream representative-path mapping, cross-group
statistics, or physopt behavior.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, RapidWright worker
    expectations, test maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 7 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for traversal direction, legal boundary sets, search budget,
    candidate evidence, and no-mutation requirements.
- `docs/feature_extraction_reimplementation/prompts/prompt_1_path_group_data_model.md`
  - Predicate data model and group metadata from the earlier pure Python seam.
- `docs/feature_extraction_reimplementation/prompts/prompt_2_seed_pool_legal_boundary_export.md`
  - Legal startpoint/endpoint name-set export contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_4_central_signature_selection.md`
  - Homogeneous central signature set, signature kind, widened signature set,
    and no-through fallback contracts.
- `docs/feature_extraction_reimplementation/prompts/prompt_5_seed_only_hourglass_benchmark.md`
  - Seed-only integration and benchmark artifact shape.
- `docs/feature_extraction_reimplementation/prompts/prompt_6_generated_tcl_cheap_resolution.md`
  - Generated group proof path that should remain independent from discovery.
- `src/fpl26_agent/features/path_group_creation.py`
  - Python predicate objects and helper contracts from earlier prompts.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Existing stdio JSON worker client, request method shape, timeouts, and
    response validation patterns.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
  - Existing worker method dispatch.
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
  - Existing JSON parsing helpers.
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
  - How the worker accesses the loaded RapidWright `Design`.
- Existing Java services under `java/rw_worker/src/main/java/com/fpl26/rw/`
  only as focused references for read-only service structure and JSON emission.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Benchmark entry point and opt-in diagnostic flags.

If Prompts 1 through 6 have not been implemented yet, stop and report that this
prompt is blocked by the prompt sequence. Do not quietly implement those earlier
seams inside Prompt 7.

Do not inspect broad historical docs, unrelated physopt actions, controller-loop
code, or old exact-selector cleanup areas unless a focused failure requires it.

## Context From The Final Design

The final path-group creation algorithm creates up to five Vivado path groups
representing the most critical local timing neighborhoods. Normal groups are:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

RapidWright is used for bounded graph exploration and witness construction.
Vivado remains the timing authority. In this prompt, RapidWright must discover
structural boundary candidates only; it must not decide timing legality by
running timing analysis.

Vivado has already exported legal boundary name sets:

```text
LEGAL_STARTPOINT_NAMES
LEGAL_ENDPOINT_NAMES
```

These sets are cheap inventory from Vivado. They are not per-candidate timing
queries. RapidWright should use them as membership filters and diagnostics:

```text
RapidWright discovers structural boundaries.
Vivado boundary-name sets decide timing-context legality.
```

Core budget for this prompt:

```text
SEARCH_WORK_BUDGET = 2000 graph objects per direction
```

Reverse discovery gets one fresh budget. Forward discovery gets one fresh
budget. Do not add new core knobs such as traversal depth, physical radius,
hierarchy escape, per-branch visited limits, or max candidates per side.

No-through fallback groups have an empty central signature set. Do not call the
frontier-discovery RPC for no-through fallback groups; they remain exact
seed-boundary groups.

## Request Contract

Add a focused Python client method, for example:

```python
RwWorkerClient.discover_path_group_frontiers(...)
```

Use the existing worker request protocol and validation style. The worker method
name should be explicit, for example:

```text
discover_path_group_frontiers
```

The request payload must contain:

```text
seed_startpoint
seed_endpoint
central_signature_type
central_signatures
legal_startpoint_names
legal_endpoint_names
search_work_budget
```

Use these exact meanings:

- `seed_startpoint`: seed path `STARTPOINT_PIN` name from Vivado.
- `seed_endpoint`: seed path `ENDPOINT_PIN` name from Vivado.
- `central_signature_type`: homogeneous signature kind, `net` or `pin`.
- `central_signatures`: one to three Vivado object names selected from the seed
  path.
- `legal_startpoint_names`: pre-exported Vivado legal timing startpoint names.
- `legal_endpoint_names`: pre-exported Vivado legal timing endpoint names.
- `search_work_budget`: positive integer graph-object visit cap per direction.

If the existing worker convention requires a checkpoint identity in read-only
feature requests, include it in the structured request and validate it against
the loaded worker checkpoint. Do not add new DCP loading, reopening, or reload
behavior for this prompt.

Reject invalid requests before traversal:

- empty seed startpoint or endpoint
- `central_signature_type` not in `{net, pin}`
- empty central signature list
- more than three central signatures
- duplicate central signatures
- empty legal startpoint or endpoint set
- non-positive search budget

## Response Contract

The worker response must be structured and deterministic. Return:

```text
status
schema_version
launch_candidates
capture_candidates
reverse_budget_exhausted
forward_budget_exhausted
diagnostics
```

Each launch candidate must include at least:

```text
object_name
graph_hops
witness_signature
structural_boundary_kind
```

Each capture candidate must include at least:

```text
object_name
graph_hops
witness_signature
structural_boundary_kind
```

Recommended boundary kinds:

```text
sequential_output
sequential_input
primary_input
primary_output
```

Use the available RapidWright model to determine boundary kinds. If primary port
mapping is not reliable in the current design API, keep the sequential cases
working first and emit diagnostics for skipped or unresolved port-like objects.

Diagnostics should include bounded counts and short samples for:

- unresolved central signatures
- central signatures with unsupported or unknown direction
- structural boundaries skipped because the object name was not in the legal
  Vivado boundary set
- internal nodes dropped because the budget was exhausted before a legal
  boundary was reached
- traversal edges skipped because the implementation could not classify them

Do not return arbitrary internal cutoff nodes as candidates.

Sort launch and capture candidates deterministically:

```text
graph_hops ascending
witness_signature name ascending
object_name ascending
```

The final admission order belongs to Prompt 8. This prompt only returns raw
proven candidates with deterministic ordering.

## Traversal Semantics

Traversal must follow `context.md` exactly.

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

For a central signature set, run discovery from each signature and union the
discovered candidates before returning the response.

Reverse discovery:

```text
walk backward through combinational connectivity from each central signature
when a structural launch boundary is reached:
    record it as a launch candidate if its name is in LEGAL_STARTPOINT_NAMES
    record a skipped-boundary diagnostic otherwise
    do not traverse past it
stop when traversal is complete or SEARCH_WORK_BUDGET is exhausted
```

Forward discovery:

```text
walk forward through combinational connectivity from each central signature
when a structural capture boundary is reached:
    record it as a capture candidate if its name is in LEGAL_ENDPOINT_NAMES
    record a skipped-boundary diagnostic otherwise
    do not traverse past it
stop when traversal is complete or SEARCH_WORK_BUDGET is exhausted
```

Traversal must stay within combinational connectivity. Do not traverse through a
sequential boundary after recording it. Do not cross clock/reset/CE/control pins
as timing-data connectivity.

One graph hop is one traversed edge in the RapidWright connectivity graph used by
the implementation. Use the same graph representation for reverse and forward
discovery so hop counts are comparable and deterministic.

The seed startpoint and seed endpoint are authoritative from Vivado and are
always retained by the Python predicate builder. The worker may return them if
the traversal naturally discovers them, but this RPC does not need to prove the
seed boundaries.

## Implementation Guidance

Keep this separate from existing feature enrichment.

Likely changes:

1. Add a small Python request/response model or validator near the path-group
   creation code, such as `features/path_group_creation.py` or a focused helper
   module if that is cleaner.
2. Add `RwWorkerClient.discover_path_group_frontiers(...)` in
   `src/fpl26_agent/sessions/rw_worker_client.py`.
3. Add a Java worker service, for example
   `PathGroupFrontierDiscoveryService`, under
   `java/rw_worker/src/main/java/com/fpl26/rw/`.
4. Register a new worker method in `RwWorkerServer.java`.
5. Reuse `JsonSupport` and existing JSON emission helpers/patterns. Keep the
   response compact and schema-versioned.
6. Use the currently loaded RapidWright `Design` from `DcpStore`. This RPC is
   read-only.
7. Add a benchmark opt-in path that calls the RPC for seed-only hourglass
   predicates and writes a raw frontier-discovery artifact.

Do not plug the returned candidates into final frontiers yet. Prompt 8 owns
candidate validation and admission under `MAX_GROUP_WIDTH`.

If direct RapidWright graph traversal is hard to unit-test, factor the traversal
logic behind a tiny graph adapter so the core budget/stop/candidate behavior can
be tested with a synthetic graph, while the adapter uses actual RapidWright APIs
in real benchmark runs.

## External Documentation

Internet usage is allowed. Do not rely on memory for RapidWright APIs or Vivado
object naming semantics. Use local API references, upstream RapidWright source,
official RapidWright documentation, AMD/Xilinx documentation, or relevant source
examples to verify:

- how to resolve Vivado-style net and pin names in the loaded RapidWright design
- how to find net drivers/sources and loads/sinks
- how to identify sequential cells, sequential output pins, and sequential input
  pins
- whether top-level port objects can be reliably mapped
- how RapidWright represents cell pin direction and net connectivity after
  routing

Record any external documentation or source references used in the final
response.

## Tests

Add focused tests for this prompt. Do not run the full test suite unless a local
change clearly requires it.

Python tests should cover:

- request payload validation
- response validation
- invalid central signature type
- empty or over-wide central signature list
- empty legal boundary sets
- non-positive search budget
- deterministic candidate ordering
- worker-client method uses the intended method name and timeout path

Java tests or focused Java checks should cover:

- payload parsing and validation
- response JSON shape
- budget exhaustion flags
- unresolved central signature diagnostics
- skipped-boundary diagnostics

Traversal behavior tests should cover, with a synthetic graph if practical:

- reverse traversal stops at a structural launch boundary
- forward traversal stops at a structural capture boundary
- traversal does not return an internal node when budget expires mid-logic
- traversal does not continue past a sequential boundary
- candidates absent from the legal Vivado name set are skipped and diagnosed
- candidate hop counts are deterministic

If there is no existing Java unit harness suitable for a pure service test,
create the smallest focused check that fits the repository's current Java build
pattern. Do not introduce a large test framework just for this seam.

Do not delete failing tests merely to make the run pass. Rewrite a check only
when it asserts behavior intentionally replaced by this prompt, the new intended
behavior is documented, and the rewritten check provides equivalent or better
coverage.

## Lightweight Benchmark Verification

Run a small real feature extraction benchmark after the RPC is wired. Use
`vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`; do not run the full
benchmark portfolio.

Use the existing benchmark flags from earlier prompts. If exact flag names have
changed, inspect `tools/feature_extraction/feature_extraction_benchmark.py` and
use the current equivalents. The intended mode is:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir tools\feature_extraction\outputs\prompt_7_frontier_discovery `
  --max-paths 50 `
  --nworst 3 `
  --top-k-candidate-groups 3 `
  --selector-validation-max-paths 10 `
  --selector-validation-nworst 10 `
  --path-group-validation-max-paths 10 `
  --path-group-validation-nworst 10 `
  --timing-path-branch-pair-scan-limit 64 `
  --timing-path-segment-fallback-limit 8 `
  --exercise-path-group-seed-pool-export `
  --exercise-path-group-software-masking `
  --exercise-path-group-central-signature-selection `
  --exercise-seed-only-hourglass-path-groups `
  --exercise-generated-path-group-resolution `
  --exercise-rapidwright-frontier-discovery
```

If `--exercise-rapidwright-frontier-discovery` does not exist yet, add a
prompt-specific opt-in flag rather than changing the default feature-extraction
path globally.

For real benchmark runs in this workspace, request outside-sandbox execution so
Vivado and Java/RapidWright can start.

Inspect the benchmark artifacts and logs. Success requires:

- the worker starts and uses the existing loaded DCP; no DCP reload/reopen was
  added for this RPC
- each non-no-through seed-only group with central signatures gets a frontier
  discovery request
- responses are schema-versioned and have `status: ok` or clear per-group
  diagnostics
- `reverse_budget_exhausted` and `forward_budget_exhausted` are present
- every returned launch candidate name is in `LEGAL_STARTPOINT_NAMES`
- every returned capture candidate name is in `LEGAL_ENDPOINT_NAMES`
- no candidate is an arbitrary internal cutoff node
- hop counts and witness signatures are present for every returned candidate
- no `set_false_path`, active discovery-time `group_path`, or per-candidate
  Vivado timing validation was introduced

If no non-seed candidates are discovered on the small DCP, that is not
automatically a failure. The benchmark still proves this prompt if the RPC ran,
respected budgets, returned valid empty candidate lists with useful diagnostics,
and did not mutate Vivado constraints.

## Out Of Scope

Do not implement these in Prompt 7:

- final candidate admission into `launch_frontier` or `capture_frontier`
- `MAX_GROUP_WIDTH` admission logic
- three-signature retry policy changes
- generated Tcl changes beyond any narrow artifact wiring needed for the
  benchmark
- representative-path remapping
- cross-group overlap/statistics changes
- cleanup of old exact-selector code/config
- physopt recipe selection or execution
- DCP loading, reopening, or session lifecycle changes

Those belong to later prompts. Keep this prompt focused on read-only structural
frontier discovery.

## Completion Criteria

You may finish only after:

- the Python client can send a valid frontier-discovery request to the
  RapidWright worker
- the Java worker can parse, validate, execute, and return frontier-discovery
  results
- traversal obeys the net/pin direction rules from `context.md`
- traversal respects `SEARCH_WORK_BUDGET` per direction
- returned candidates have object name, graph hops, witness signature, and
  structural boundary kind
- diagnostics are emitted for unresolved/skipped cases
- changes are limited to files required for this prompt
- relevant context from `context.md` has been respected
- any RapidWright/Vivado API behavior used by the implementation has been
  verified from local or authoritative documentation when needed
- focused tests for this seam pass
- the lightweight feature extraction benchmark mode passes on a small DCP, or an
  environment blocker is clearly documented
- artifacts/logs have been inspected for the invariants above
- no known prompt-related regressions remain unexplained
- no stale TODOs remain in implemented code paths
- the final response summarizes what changed, how it was verified, what
  documentation sources were used, and what remains intentionally deferred

IMPORTANT: Code changes should stay as small as possible while maintaining a
clean and modular structure. Avoid enormous log dumps, noisy diagnostics, and
convoluted paths.

IMPORTANT: Do not bypass established repository contracts. Keep the work limited
to path-group frontier discovery. Do not touch DCP loading or anything else
unrelated to this seam.

Editing the feature extraction benchmark is allowed to test this behavior or add
focused log information as long as it does not break other benchmark
functionality.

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