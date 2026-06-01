Prompt 5

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

Benchmarks involving Vivado must be requested to run outside of the sandbox; otherwise they will not work.

## Objective

Remove Vivado from intermediate path-group clustering.

After this prompt, path-group creation must rank/select emitted groups using only:

- Vivado timing truth already exported before clustering,
- RapidWright branch/route evidence,
- Python overlap/admission logic.

Clustering must not call Vivado to resolve emit-through candidates. Delete the current search-wide/per-anchor emit-through resolution path:

- `resolve_emit_through_candidate_requests`,
- `fpl26_resolve_path_group_emit_through_objects`,
- any clustering API requirement for `vivado_session`,
- any batch resolver hook whose only purpose is to call Vivado during clustering.

This prompt does not implement the final sequential exact emit-through resolution flow. That belongs to Prompt 7. Until Prompt 7 lands, any older generated-group Tcl resolution post-pass may still exist as a separate deferred cleanup, but it must not be used inside clustering or anchor ranking.

## Context To Preserve

This work is part of the feature-extraction runtime optimization. The target ownership is:

- Vivado owns timing truth.
- RapidWright owns physical/routing/static evidence.
- Python owns path-group construction.

The intended path-group definition is:

```text
a candidate path group is a bundle of failing critical seed paths that share a
routing resource or routed branch somewhere on the timing path
```

The physical overlap proof comes from RapidWright:

- routed branch segments,
- PIPs,
- nodes,
- branch signatures,
- net/source/sink relationships.

Vivado `group_path` cannot directly use PIPs or nodes. The final Vivado predicate uses logical pins, nets, or cells:

```tcl
group_path -name PG_AUTO_0 \
  -from    $from_pins \
  -through $through_pin_or_net_or_cell \
  -to      $to_pins
```

Therefore, preserve the two-layer model:

1. Physical overlap layer: RapidWright proves shared routed resources.
2. Vivado predicate layer: Python emits structured group specs using timing-derived `from_set` / `to_set` pins plus a candidate `emit_through` handle. Prompt 7 will exact-resolve the risky `emit_through` handle one candidate at a time.

Do not throw away PIP-level or branch-level evidence. The purpose here is only to stop Vivado queries during intermediate candidate discovery and clustering.

## Current Behavior To Replace

Use the implementation plan and current source to verify exact names before editing, because Prompts 1-4 may already have changed timing/blocker/congestion names. The expected current shape before this prompt is:

- `src/fpl26_agent/features/extraction.py` calls `build_lazy_path_groups_with_anchor_resolution(...)` and currently passes `vivado_session`.
- `src/fpl26_agent/features/path_groups/anchor_resolution.py` has `build_lazy_path_groups_with_anchor_resolution(vivado_session, ...)`.
- Inside that function, `resolve_batch(...)` calls `resolve_emit_through_candidate_requests(vivado_session, requests)` when an injected resolver is not supplied.
- `resolve_emit_through_candidate_requests(...)` builds Tcl that calls `fpl26_resolve_path_group_emit_through_objects`.
- `tcl/feature_extraction.tcl` contains `fpl26_resolve_path_group_emit_through_objects`, which uses `get_pins`, `get_nets`, and `get_cells` to resolve many candidate emit-through objects in batches.
- The current lazy clustering diagnostics may mention:
  - `Vivado emit-through resolution`,
  - `vivado_emit_through_resolution_v1`,
  - `overlap-first lazy Vivado emit-through resolution`,
  - `resolver_batch_count`,
  - resolved/unresolved/ambiguous object counts from Vivado.

That entire intermediate Vivado resolution path should be removed from clustering.

## Required End State

Implement the smallest clean change set that establishes all of the following:

- `build_lazy_path_groups_with_anchor_resolution(...)` no longer accepts or requires `vivado_session`.
- Clustering has no default path that calls `vivado_session.run_tcl(...)`.
- `resolve_emit_through_candidate_requests(...)` is deleted.
- `fpl26_resolve_path_group_emit_through_objects` is deleted.
- Batch emit-through resolution constants/models/parsers are deleted if they only support the old clustering-time Vivado path.
- Anchor/clustering diagnostics no longer claim that emit-through candidates were resolved by Vivado during clustering.
- Emitted clustered groups still carry a candidate `emit_through` handle chosen from the selected RapidWright-backed anchor/resource evidence.
- Exact seed-boundary fallback groups still have no `emit_through`.
- Unresolved RapidWright branch reasons remain in the branch extraction report and path-group diagnostics.
- `PG_AUTO_0` still covers the absolute worst failing seed path when failing seed paths exist.

Do not add a new Vivado fallback. Do not keep old resolver hooks "just in case." Do not keep schema clutter for the old batch resolver once it is unused.

## Emit-Through Candidate Rule For This Prompt

Clustering may only use candidate `emit_through` handles with clear provenance from the already available data:

- seed timing pins from the timing-truth/seed-pool ordered pins,
- RapidWright-resolved branch segment source/sink pins,
- RapidWright-resolved branch segment nets,
- cells only if derived deterministically from a seed timing pin or resolved branch endpoint and already consistent with existing model contracts.

Do not ask Vivado whether those objects resolve during clustering. Do not synthesize broad object names unrelated to the selected branch segment. If a segment is unresolved or lacks the required RapidWright evidence, do not create a clustered anchor from it; use the existing unresolved branch reason and allow exact seed-boundary fallback when no usable anchor/resource exists.

Current candidate ordering can remain close to:

```text
same-segment sink pin,
same-segment source pin,
same-segment net,
sink cell,
source cell
```

but the ordering must be based on local evidence only. Prompt 7 will later try exact Vivado resolution sequentially against a small ordered candidate list for each selected emitted group.

If useful for Prompt 7, retain a compact ordered candidate list for each selected group or selected anchor in a diagnostic artifact. Keep this list small and scoped to selected groups/anchors, not every possible raw anchor. Do not expose per-attempt resolution statuses as a physopt contract in this prompt.

## Clustering Behavior

Preserve the existing high-level clustering semantics:

- Work from failing seed paths ordered by criticality.
- Prioritize the worst uncovered seed path.
- Rank branch/route overlap evidence for that seed.
- Admit companion paths under `MAX_GROUP_WIDTH`.
- Emit at most the configured/generated-group policy count.
- Use exact seed-boundary fallback when no useful clustered group can be built for a seed.

The important correctness requirement is that path groups remain based on shared routed resources, not on a Vivado object-resolution side effect.

Coverage may change when Vivado no longer filters candidates during clustering. If group count, covered seed count, or selected `emit_through` kind/name changes compared with the latest small-design baseline, explain why in diagnostics or the final summary. Do not hide the change behind a silent fallback.

## Likely Files To Edit

Inspect these files only as needed for this prompt. Keep changes narrowly scoped and justify any additional files touched.

- `src/fpl26_agent/features/extraction.py`: remove `vivado_session` from the clustering call. Keep other Vivado uses outside this prompt unchanged unless prior prompts already removed them.
- `src/fpl26_agent/features/path_groups/anchor_resolution.py`: make lazy clustering pure Python/RapidWright evidence; delete the old batch resolver path and update diagnostics/source strings.
- `src/fpl26_agent/features/path_groups/anchor_candidates.py`: ensure emit-through candidates are emitted only from RapidWright-backed segments or seed timing pins. Do not add Vivado checks.
- `src/fpl26_agent/features/path_group_anchor_resolution.py`: update compatibility exports or remove obsolete resolver exports so callers cannot import the deleted Vivado resolver.
- `tcl/feature_extraction.tcl`: delete `fpl26_resolve_path_group_emit_through_objects`. Keep helpers needed by still-existing timing or generated-group code, but do not leave an unused clustering-time batch resolver.
- `src/fpl26_agent/features/path_groups/models.py` and diagnostics helpers if source strings or schema fields still claim Vivado clustering-time resolution.
- Focused tests for anchor resolution, Tcl contracts, feature snapshot pipeline, and seed-clustering checkpoint behavior.
- `tools/benchmark/*`: editing is allowed if needed to keep benchmark control flow aligned with production or to add targeted timeline diagnostics. Do not break other benchmark functionality.

Avoid editing `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, `tools/phase7`, generated benchmark outputs, or legacy-development output archives.

## Out Of Scope

Do not implement:

- Final sequential exact emit-through resolution.
- `path_group_emit_through_resolution_v1`.
- Removing old generated `path_group_tcl_resolution` artifacts, unless a direct import conflict from this prompt makes a small cleanup unavoidable.
- Physopt generated-group consumption changes.
- Anchor materialization / overlap-index rewrite from Prompt 6.
- Timing-truth consolidation from Prompt 4.
- Blocker/congestion/utilization deletion from Prompts 2-3, unless those prompts have not landed and direct import failures block this prompt.
- Fast-gate measurement cleanup.
- DCP/session/lifecycle changes.
- Large-design stress verification.

It is acceptable for the feature-extraction timeline after this prompt to still contain the old generated-group Tcl resolution post-pass if Prompt 7 has not landed. It is not acceptable for `create_path_group_clusters` or anchor ranking to call Vivado.

## Internet And Documentation

Internet usage is allowed. Use official documentation, upstream source, local API references, vendor documentation, or tool manuals whenever useful to verify exact behavior.

This prompt should not need broad external research. If you need to verify RapidWright branch-report fields, JSON schema behavior, benchmark CLI behavior, or Vivado Tcl helper semantics before deleting a proc, verify those details rather than relying on memory. Keep notes for any sources consulted so the final response can summarize them.

## Tests And Checks

Start with a production/test-path search similar to:

```powershell
rg -n "resolve_emit_through_candidate_requests|fpl26_resolve_path_group_emit_through_objects|resolve_path_group_emit_through_objects|vivado_emit_through_resolution_v1|Vivado emit-through resolution|overlap-first lazy Vivado emit-through resolution" src tcl schemas tests tools\benchmark
```

Expected result after implementation:

- No production clustering code imports or calls the deleted resolver.
- No Tcl proc remains for `fpl26_resolve_path_group_emit_through_objects`.
- No diagnostics/source strings claim clustering-time Vivado emit-through resolution.
- Remaining matches, if any, are in docs/prompts or in intentionally rewritten tests describing removed behavior.

Run focused local tests. Choose the exact set based on touched files, but start with:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_path_group_anchor_resolution.py tests\unit\test_tcl_contracts.py tests\unit\test_feature_snapshot_pipeline.py tests\unit\test_path_group_seed_clustering_checkpoint.py tests\unit\test_path_group_tcl_generation.py -q
```

Rewrite tests that assert the old clustering-time Vivado resolver contract. Good replacement coverage includes:

- `build_lazy_path_groups_with_anchor_resolution(...)` can emit groups without a Vivado session.
- Passing an object with a failing `run_tcl` method into unrelated test scaffolding cannot be called by clustering.
- Clustered groups choose emit-through candidates from seed/RapidWright evidence only.
- Unresolved branch segments do not create anchors and keep their RapidWright unresolved reasons.
- Exact seed-boundary fallback still works when no usable branch-backed candidate exists.
- `PG_AUTO_0` or the first emitted group covers the absolute worst failing seed path in the fixture.
- The Tcl helper file no longer defines `fpl26_resolve_path_group_emit_through_objects`.

Do not delete failing tests merely to make the suite pass. A test may be rewritten only when it asserted the intentionally removed Vivado resolver behavior and the replacement test proves the new pure-Python/RapidWright clustering behavior.

## Benchmark Verification

Run a small feature-extraction benchmark outside the sandbox. Use one small DCP such as `vexriscv_re-place_2025.1` or `amd_mini-isp_2025.1`. Prefer the current benchmark harness:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --manifest tools\benchmark\benchmark_manifest.example.yaml --filter vexriscv_re-place_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker auto
```

If that exact CLI is outdated, inspect `tools/benchmark` and use the smallest current feature-extraction mode for one of those designs. Request outside-sandbox execution for Vivado.

Inspect benchmark artifacts, not just the exit code:

- `logs/timeline.md` / `logs/timeline.json` must contain no `resolve_path_group_emit_through_objects` operation.
- The `create_path_group_clusters` stage must not contain or trigger a Vivado Tcl call.
- It is acceptable, until Prompt 7 lands, if the timeline still contains old `resolve_generated_path_group_tcl` after group rendering. Note this as deferred cleanup, not as success for this prompt.
- `path_group_anchor_resolution.json` or the current equivalent artifact must not claim source `Vivado get_pins/get_nets/get_cells` for clustering-time resolution.
- The clustering artifact must show emitted groups or a valid no-failing-seed status.
- If failing seeds exist, `PG_AUTO_0` / the first generated group must cover the absolute worst seed path.
- Candidate groups must still be based on RapidWright branch/resource evidence or exact seed-boundary fallback.
- Any coverage/group-count differences from the latest small-design baseline must be explained by the ownership change, not by an uninvestigated failure.

A regression includes:

- Any Vivado Tcl call from clustering or anchor ranking.
- Any remaining import/call path to `resolve_emit_through_candidate_requests`.
- Keeping `fpl26_resolve_path_group_emit_through_objects` as dead Tcl.
- Emitting clustered groups from unresolved branch segments without preserving the unresolved reason.
- Losing the absolute worst seed path from emitted group coverage.
- Replacing routed-resource grouping with object-name-only grouping.
- Adding new legacy fallback flags or fake resolution statuses.

## Completion Criteria

Finish only when:

- Intermediate path-group clustering is pure Python over timing truth and RapidWright branch evidence.
- The old clustering-time Vivado emit-through resolver and Tcl proc are deleted.
- Emitted groups still preserve routed-resource path-group semantics.
- Exact seed-boundary fallback still works.
- Focused tests pass or any remaining failure is unrelated and clearly explained.
- A small real feature-extraction benchmark has passed outside the sandbox and its timeline/artifacts prove no clustering-time Vivado emit-through resolution.
- Changes are limited to files required for this prompt.
- No stale TODOs, legacy fallbacks, unused resolver hooks, or obsolete schema/source strings remain in implemented code paths.
- The final response summarizes what changed, how it was verified, what external/local docs were consulted if any, and what remains intentionally deferred to Prompt 6 or Prompt 7.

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