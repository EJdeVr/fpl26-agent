Prompt 7

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox; otherwise they will not work.

## Objective

Replace the old generated path-group Tcl resolution pass with sequential single-candidate `emit_through` exact resolution.

The planner must see only finalized generated path groups:

- clustered groups with one exact-resolved `emit_through` handle, or
- exact seed-boundary fallback groups with no `emit_through`.

The old `path_group_tcl_resolution` contract resolved all generated groups as generic Tcl text and rechecked from/to/width metadata in Vivado. That is too expensive and is now legacy clutter. This prompt should remove that old contract and replace it with a compact diagnostic artifact that records only the sequential `emit_through` candidates actually attempted while finalizing emitted groups.

Keep the implementation small and scoped. Do not preserve legacy fallbacks, wrapper APIs, stale schema fields, or old artifact names merely for compatibility.

## Context To Preserve

Feature extraction may use Vivado during this stage only for:

- timing truth from earlier extraction stages,
- exact resolution of one candidate `emit_through` handle at a time.

Feature extraction must not use Vivado for:

- branch extraction,
- intermediate candidate search,
- resolving every possible anchor or through object,
- Vivado congestion/utilization reports,
- blocker/property scans,
- `report_timing -group` checks,
- revalidating `from_set`, `to_set`, or `group_width`.

Why only `emit_through` is resolved:

- `from_set` and `to_set` come from Vivado timing seed path `STARTPOINT_PIN` and `ENDPOINT_PIN` fields.
- `group_width` is the deterministic Python invariant `len(from_set) * len(to_set)` and is already enforced during path admission.
- `emit_through` is the risky handle because it may come from RapidWright branch/segment evidence or derived net/cell names, where RapidWright and Vivado naming can diverge.

The required clustered-group finalization behavior is:

1. Python selects a ranked overlap anchor/resource for the current group.
2. Python keeps a small ordered list of possible `emit_through` handles for that selected anchor/resource.
3. Python asks Vivado to exact-resolve candidate 1 only.
4. If candidate 1 resolves to exactly one Vivado object, use it.
5. If candidate 1 does not resolve to exactly one object, ask Vivado to exact-resolve candidate 2.
6. Continue sequentially until one candidate resolves.
7. If no candidate resolves for that anchor/resource, try the next ranked anchor/resource for that seed path, or emit an exact seed-boundary fallback group with no `-through`.

Important rules:

- Do not batch multiple `emit_through` candidates into one Vivado request.
- Do not batch multiple groups into one Vivado request.
- Stop resolving as soon as the current group has one usable `emit_through`.
- Do not resolve every candidate anchor or every possible through object.
- Do not keep the old `path_group_tcl_resolution` schema name or artifact name.
- Do not add an `emit_through_resolution_status` field as a physopt/action-time contract. Resolution attempts belong in diagnostics; a planner-visible clustered group is finalized by construction.

The final `group_path` Tcl can be rendered deterministically from Python once the `emit_through` handle is exact-resolved. Feature extraction should not leave active path groups behind as persistent Vivado state. Actual `group_path` creation remains action-time mutation inside the physopt action.

## Scope

This prompt is responsible for:

- adding the new `path_group_emit_through_resolution_v1` contract,
- adding a single-candidate Vivado exact-resolution Tcl proc or equivalent script,
- adding a Python API that resolves exactly one candidate per Vivado call,
- integrating sequential candidate attempts into generated group finalization,
- ensuring planner-facing candidate groups are finalized before snapshots/views are exposed,
- rendering final `group_path_command` and `cleanup_group_path_command` for finalized groups,
- replacing `path_group_tcl_resolution.json` with `path_group_emit_through_resolution.json`,
- removing old generated Tcl resolution code, schema constants, artifact names, and tests that only protect the old contract.

This prompt is intentionally out of scope for:

- changing DCP loading,
- changing timing-truth export,
- changing RapidWright branch extraction,
- reworking overlap indexing beyond the minimal hooks needed to try the next ranked resource,
- simplifying physopt generated-group consumption in `physopt_portfolio.py` beyond what is required for compile/schema consistency,
- changing action-time `group_path` creation or cleanup behavior,
- adding final large-design hardening. Large-design proof is a later chunk.

## Files To Inspect

Start with these files only, then inspect direct callers/tests as needed:

- `docs/feature_extraction/implementation_plan.md`
  - Read Chunk 7, "Replace Old Tcl Resolution With Sequential Emit-Through Resolution."
- `docs/feature_extraction/context.md`
  - Read "Vivado Only Resolves Emit-Through Handles," "Emit-Through Resolution Replaces Old Tcl Resolution," "Artifact Contract," and the Chunk 7 section.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Current old contract owner. Replace `cheap_resolve_generated_path_groups(...)`, `parse_generated_path_group_resolution_output(...)`, `GENERATED_PATH_GROUP_RESOLUTION_SCHEMA`, and `GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT`.
  - Keep or move deterministic group spec / command rendering if still useful.
- `tcl/feature_extraction.tcl`
  - Current old Tcl procs include `fpl26_resolve_generated_path_group_tcl`, generated path-group pin cache helpers, and emit-through helper procs.
  - Delete the old all-groups generated Tcl resolver and generated pin-cache helpers.
  - Add or keep only a single-candidate exact `emit_through` resolver.
- `src/fpl26_agent/features/extraction.py`
  - Replace the `resolve_generated_path_group_tcl` feature-time stage with a finalization stage that sequentially resolves emitted clustered groups.
  - Remove `path_group_tcl_resolution` from result types, bundle construction, artifact creation, and validation.
- `src/fpl26_agent/features/path_groups/anchor_resolution.py`
  - After Prompt 6, this should provide selected/ranked resources and small ordered emit-through candidate lists. Integrate sequential finalization without reintroducing eager batching or Vivado calls inside intermediate clustering.
- `src/fpl26_agent/features/path_groups/models.py`
  - Preserve model invariants:
    - clustered groups require `match_anchor` and final `emit_through`,
    - exact seed-boundary fallback groups have no `emit_through`,
    - `group_width = len(from_set) * len(to_set)`,
    - `group_width <= MAX_GROUP_WIDTH`.
- `src/fpl26_agent/features/contracts.py`
  - Replace the old artifact contract name with `path_group_emit_through_resolution.json`.
- `schemas/candidate_path_group_snapshot.schema.json`
  - Remove `generated_tcl_resolution`; add final command fields and exact-resolved `emit_through` requirements for clustered groups if the schema does not already express them.
- `src/fpl26_agent/features/core/bundle.py`, `src/fpl26_agent/features/core/provider.py`, and planner-boundary view files only if they still reference the old result/artifact fields.
- Existing tests that reference `path_group_tcl_resolution`, `cheap_resolve_generated_path_groups`, old Tcl resolver procs, or generated path-group pin caches.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - Editing this tool is allowed if needed to preserve production-like feature-extraction control flow or expose concise diagnostics.

## Required Contract

Add the replacement schema:

```text
path_group_emit_through_resolution_v1
```

The Python-to-Tcl request must describe exactly one candidate:

```json
{
  "group_name": "PG_AUTO_0",
  "candidate_index": 0,
  "emit_through": {
    "object_kind": "pin",
    "object_name": ".../O"
  }
}
```

The Tcl response should be compact and describe only that attempted candidate:

```json
{
  "schema_version": "path_group_emit_through_resolution_v1",
  "status": "ok",
  "group_name": "PG_AUTO_0",
  "candidate_index": 0,
  "through_count": 1,
  "resolved_object_name": ".../O"
}
```

Use status values that distinguish the important outcomes, for example:

- `ok`: exactly one object matched,
- `unresolved`: zero objects matched,
- `ambiguous`: more than one object matched,
- `error`: Tcl or input validation failed.

The diagnostic artifact should record each attempted candidate in order. It should be possible to prove from the artifact that:

- candidate attempts were sequential,
- only candidates actually tried were recorded,
- resolution stopped after the first successful candidate for a group,
- unresolved/ambiguous failed candidates caused Python to try the next ordered candidate,
- no from/to/width Vivado validation occurred.

## Tcl Requirements

Implement a single-candidate exact resolver, either in `tcl/feature_extraction.tcl` or a focused file such as:

```text
tcl/path_group_emit_through_resolution.tcl
```

The resolver should:

- accept one `group_name`, one `candidate_index`, one `object_kind`, and one `object_name`,
- support only `object_kind` values `pin`, `net`, and `cell`,
- query only the corresponding Vivado object command:
  - `get_pins`,
  - `get_nets`,
  - `get_cells`,
- exact-match by Vivado object `NAME`,
- return the exact matched object name when there is exactly one match,
- return `through_count` for every non-error attempt,
- emit compact machine-parseable status lines or JSON using the repo's existing Tcl status-line conventions.

It may reuse a helper equivalent to the existing exact emit-through object lookup if that helper remains clean and single-candidate. It must not use the old generated group pin cache helpers.

The resolver must not:

- call `get_pins` for `from_set`,
- call `get_pins` for `to_set`,
- validate `group_width`,
- call `group_path`,
- call `report_timing`,
- call `report_timing -group`,
- handle a list of candidates,
- handle a list of groups.

## Python Requirements

Create a focused Python API, for example:

```python
resolve_emit_through_candidate(vivado_session, group_name, candidate_index, candidate)
```

or an equivalent function in a module such as:

```text
src/fpl26_agent/features/path_group_emit_through_resolution.py
```

The API should:

- send exactly one candidate to Vivado per call,
- parse the single-candidate response,
- return a typed or structured attempt record,
- preserve deterministic group name and candidate index,
- normalize `resolved_object_name` into the final `emit_through` handle when status is `ok`,
- never throw just because a candidate is unresolved or ambiguous; those are normal fallback outcomes,
- throw only for malformed inputs, malformed Tcl output, unsupported object kinds, or Tcl execution errors.

Integrate this API into group finalization:

- for each emitted clustered group/resource, iterate its ordered `emit_through` candidates one at a time;
- call Vivado only for the current candidate;
- on `ok`, finalize the group immediately:
  - set `emit_through` to the exact-resolved handle,
  - render final deterministic `group_path_command`,
  - render final deterministic `cleanup_group_path_command`;
- on `unresolved` or `ambiguous`, record the attempt in diagnostics and try the next candidate;
- if all candidates for the selected resource fail, ask the ranking/indexing layer for the next ranked resource for that seed path;
- if no ranked resource can produce a resolved `emit_through`, emit the exact seed-boundary fallback group with no `-through`.

Do not expose unresolved clustered groups to the planner. If a clustered group has no exact-resolved `emit_through`, it should not appear as a clustered planner-visible group.

Do not keep per-attempt resolution outcomes in each candidate group as a physopt contract. Put attempts in `path_group_emit_through_resolution.json`. The group itself should carry final planner/action fields such as:

```text
candidate_group_id
generated_vivado_path_group_name
group_kind
from_set
to_set
emit_through
group_width
max_group_width
covered_seed_path_ids
match_anchor / selected resource evidence
group_path_command
cleanup_group_path_command
```

Fallback exact seed-boundary groups should carry no `emit_through` and should render command text without `-through`.

## Remove Old Contract

Remove the old feature-time generated Tcl resolution path:

- `path_group_tcl_resolution.json`,
- `GENERATED_PATH_GROUP_RESOLUTION_SCHEMA`,
- `GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT`,
- `cheap_resolve_generated_path_groups(...)`,
- `parse_generated_path_group_resolution_output(...)`,
- `fpl26_resolve_generated_path_group_tcl`,
- generated path-group pin cache Tcl helpers,
- result/bundle/provider fields named `path_group_tcl_resolution`,
- candidate-group fields named `generated_tcl_resolution`.

Also update schemas, fixtures, artifact maps, and tests that require those names.

Do not keep wrapper modules or re-export functions just to preserve the old names. If a wrapper only exists for the old resolution path, delete or rewrite it to the new single-candidate API.

## Determinism And Error Handling

Keep finalization deterministic:

- candidate order must be stable,
- group ids/names must remain stable for a given input,
- attempt records must appear in actual attempt order,
- final command rendering must be stable,
- fallback selection must be stable.

Expected non-error outcomes:

- `unresolved`: try next candidate,
- `ambiguous`: try next candidate,
- no candidates: try next resource or fallback,
- no usable resource: emit exact seed-boundary fallback.

Expected hard errors:

- unsupported `emit_through.object_kind`,
- empty or malformed object name,
- malformed Tcl output,
- Tcl proc execution failure,
- a finalized clustered group missing `emit_through`,
- a finalized fallback group containing `emit_through`,
- command rendering that cannot be validated by local Python invariants.

## Tests

Rewrite tests that only protect the old generated Tcl resolution contract. Do not delete failing checks just to make the suite pass.

Add or update narrow tests that prove:

- the new Tcl proc resolves one `pin`, `net`, or `cell` candidate per request;
- the Python parser accepts `ok`, `unresolved`, and `ambiguous` single-candidate responses;
- malformed output is rejected;
- candidate attempts are sequential and stop after the first `ok`;
- candidate 1 failure falls through to candidate 2;
- all candidates failing causes the code to try the next ranked resource or emit an exact seed-boundary fallback;
- no feature-time Vivado query revalidates `from_set`, `to_set`, or `group_width`;
- old `path_group_tcl_resolution` and `generated_tcl_resolution` fields are gone from feature result, artifact map, candidate snapshot schema, and fixtures;
- planner-visible clustered groups include exact-resolved `emit_through` plus final command text;
- exact seed-boundary fallback groups include final command text and no `emit_through`;
- clustering/finalization does not call the old batch Tcl resolver.

Likely tests to rewrite or replace include:

- `tests/unit/test_vivado_path_group_resolution.py`
- old `tests/unit/test_tcl_contracts.py` sections for `fpl26_resolve_generated_path_group_tcl`
- tests that assert `cheap_resolve_generated_path_groups`
- tests that require `path_group_tcl_resolution`
- tests that require candidate-group `generated_tcl_resolution`

Useful targeted commands:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_vivado_path_group_resolution.py tests\unit\test_tcl_contracts.py tests\unit\test_feature_core_types.py tests\unit\test_feature_provider.py tests\unit\test_feature_snapshot_pipeline.py tests\unit\test_path_group_anchor_resolution.py -q
```

Adjust the exact list to the tests that exist after earlier prompts. Prefer prompt-specific checks over broad unrelated suites.

A test may be rewritten only when it asserts intentionally removed behavior and the replacement test covers the new intended behavior. A test may be removed only when it is obsolete and replacement coverage exists where appropriate. Explain rewrites/removals in the final response.

## Benchmark Verification

Run a lightweight feature-extraction benchmark on a small DCP. Use one of:

- `amd_mini-isp_2025.1`
- `vexriscv_re-place_2025.1`

Example command:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

Request this benchmark outside the sandbox because it involves Vivado.

Inspect the resulting benchmark output, especially:

- `feature_extraction/logs/timeline.md`,
- `feature_extraction/logs/timeline.json`,
- `path_group_emit_through_resolution.json`,
- `candidate_path_group_snapshot.json`,
- `final_feature_extraction.json`.

The benchmark proves success when:

- the old `resolve_generated_path_group_tcl` stage is gone,
- `path_group_tcl_resolution.json` is not emitted,
- `path_group_emit_through_resolution.json` is emitted when clustered groups require resolution,
- the diagnostic artifact records only actually attempted sequential candidates,
- the number of Vivado resolution calls is bounded by attempted candidates for emitted groups,
- no single Vivado resolution call contains multiple candidates or multiple groups,
- no feature-time Vivado query revalidates `from_set`, `to_set`, or `group_width`,
- planner-visible clustered groups have exact-resolved `emit_through` handles and final command text,
- fallback groups have no `emit_through` and command text without `-through`,
- sequential resolution runtime is small relative to the old 103 s `resolve_generated_path_group_tcl` reference.

A regression includes:

- old batch resolver names or artifacts still being produced,
- unresolved clustered groups appearing in the candidate snapshot,
- per-attempt diagnostics being used as a physopt/action-time contract,
- `from_set`, `to_set`, or `group_width` revalidation in Vivado,
- broad Vivado resolution over every possible anchor/candidate,
- feature extraction leaving active `group_path` state behind.

Benchmark failures must be investigated. Do not hand-wave failures that affect this prompt's required behavior.

## External References

Internet usage is allowed. Use online documentation, upstream source references, API docs, vendor docs, examples, or issue trackers whenever useful.

If you depend on exact Vivado Tcl command behavior, RapidWright/Vivado object naming behavior, benchmark command behavior, JSON schema behavior, or serialization details, verify the exact behavior from local API references, official documentation, upstream source, or authoritative external sources before implementation. Do not rely on memory for external APIs.

## Completion Criteria

You may finish only after:

- `path_group_emit_through_resolution_v1` exists and replaces the old `path_group_tcl_resolution` contract,
- Vivado exact-resolves one candidate per request,
- Python tries candidates sequentially and stops at the first exact match,
- no feature-time Vivado query revalidates `from_set`, `to_set`, or `group_width`,
- planner-visible clustered groups are finalized with exact-resolved `emit_through` and final command text,
- fallback groups are exact seed-boundary groups with no `emit_through`,
- old generated Tcl resolution functions, Tcl procs, artifacts, schema fields, and compatibility wrappers are removed or rewritten,
- targeted tests pass,
- the lightweight feature-extraction benchmark has run outside the sandbox,
- benchmark outputs/logs/artifacts have been inspected,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- changes are limited to files needed for this prompt,
- the final response summarizes what changed, how it was verified, what docs/sources were used, and what remains intentionally deferred.

## Implementation guidance
Important implementation guidance:
MOST IMPORTANT: First of all keep code SIMPLE and MODULAR. Avoid enormous log dumps or convoluted code when easier/shorter code suffices

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for the current implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment is leading over the literal wording of this prompt when there is a clear conflict, ambiguity, or evidence from the codebase that the prompt is incomplete or slightly incorrect.

However, this does not give permission to invent broad reimplementations, expand the scope beyond the current seam without justification, or ignore established repository rules. Do not deviate from the rules, constraints, or workflows defined in AGENTS.md. Use judgment to implement the intended seam correctly, not to redesign unrelated systems.

Before doing any implementation work, check whether previous agents documented any deviations here:

docs/feature_extraction/implementation_deviations.md

If this file exists, read it and account for any relevant prior deviations before continuing. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in:

docs/feature_extraction//implementation_deviations.md

The deviation note should be short but specific. It should explain what was changed or not followed, why the deviation was necessary, and what evidence supports the decision. Do this before continuing with implementation work that depends on the deviation, so future agents can understand the altered path.

Implement everything explicitly requested in this prompt. Do not treat any requested item as optional or defer it unless the prompt itself explicitly says otherwise.

In addition, if you identify missing behavior that is necessary for the feature extraction reimplementation to be correct, complete, or compatible with future seams, use your engineering judgment to decide whether to implement it now. If that behavior is not already implemented and is not specifically assigned to a later implementation stage, implement it as part of the current work rather than leaving a gap for future agents.

Do not leave required or necessary behavior unimplemented based on assumptions. If something appears necessary for the current seam, or necessary to prevent the current seam from becoming incomplete or inconsistent with later seams, and there is no explicit evidence that it belongs to a specific later stage, implement it now.

For additional context, consult the implementation overview for each seam here:

docs/feature_extraction/implementation_plan.md

If more context is needed, review the surrounding prompts here:

docs/feature_extraction/prompts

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