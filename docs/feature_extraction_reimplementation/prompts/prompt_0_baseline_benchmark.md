Prompt 0

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Establish a real-tool baseline for the current feature extraction path-group
creation behavior before changing path-group creation code.

This prompt corresponds to Seam 0 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This is a benchmark-and-evidence prompt. It should not implement the new
critical-path clustering algorithm yet.

## Required Reading

Read these files before doing any work:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, and scope
    discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 0 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Understand the final path-group creation strategy that later prompts will
    implement, so the baseline captures the current behavior that will be
    replaced.
- `tools/feature_extraction/README.md`
  - Feature extraction benchmark entry point, artifact names, current exact
    selector behavior, and suggested smoke command.

Inspect only additional files directly needed to understand the benchmark entry
point, artifact locations, current artifact shape, or a benchmark failure.

Useful targeted files are likely:

- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Benchmark flags, output directory behavior, artifact writing, and timeline
    behavior.
- `src/fpl26_agent/features/extraction.py`
  - Current production feature extraction flow, only if needed to interpret
    artifacts or diagnose a benchmark failure.
- `src/fpl26_agent/features/candidate_groups.py`
  - Current exact startpoint-to-endpoint group builder, only if needed to
    interpret `candidate_path_group_snapshot.json`.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Current generated `group_path` Tcl shape, only if needed to interpret
    generated path-group validation artifacts.

Do not inspect broad historical docs or unrelated source trees unless a
benchmark failure requires it.

## Context From The Final Design

The larger feature extraction reimplementation will replace the current exact
startpoint-to-endpoint path-group model with critical-path clustering.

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

The new algorithm must build groups only from actual failing Vivado seed paths.
It must not discover broad timing neighborhoods, add nearby paths because they
share physical area or route pressure, mutate timing constraints during
discovery, or run per-candidate timing validation.

Later prompts will implement:

- failing seed-pool export using up to 100 absolute worst failing setup paths,
- RapidWright per-net branch extraction,
- branch-anchor and legal Vivado `emit_through` resolution,
- deterministic clustering from the worst uncovered seed path,
- generated clustered Tcl of the form:

```tcl
group_path -name PG_AUTO_i \
  -from    $from_set_i \
  -through $emit_through_i \
  -to      $to_set_i
```

- exact seed-boundary fallback Tcl:

```tcl
group_path -name PG_AUTO_i \
  -from $seed_startpoint \
  -to   $seed_endpoint
```

Prompt 0 must not implement any of that new behavior. Its job is to capture the
current behavior before those changes begin.

## Current Behavior To Baseline

The current feature extraction benchmark still uses the old production path:

- Vivado exports setup critical paths.
- Python builds the first K distinct `exact_startpoint_to_endpoint` candidate
  selectors.
- Vivado validates those selectors with capped setup/hold timing queries.
- Generated `group_path` Tcl uses exact timing startpoint/endpoints and no
  shared bottleneck `-through` object.
- RapidWright enriches the final groups with physical/routing evidence.
- The compact LLM-facing payload is written to `final_feature_matrix.json`.

The baseline should capture this behavior clearly enough that later prompts can
tell whether the reimplementation changed artifacts intentionally or broke
unrelated feature extraction behavior.

## Scope

This prompt should normally make no production code changes.

Allowed work:

- Run the focused feature extraction benchmark on one small DCP.
- Preserve the output directory as the baseline evidence.
- Inspect the relevant artifacts and logs.
- If the benchmark itself has a narrow bug that prevents collecting the
  baseline, make the smallest benchmark-only or diagnostics-only fix needed to
  expose the real failure or produce the baseline. Do not hide failures or weaken
  correctness checks.

Out of scope:

- New seed-pool query implementation.
- Failing-path-only filtering changes.
- RapidWright branch extraction.
- Branch-anchor clustering.
- `emit_through` resolution.
- New `-from/-through/-to` generated path-group Tcl.
- Predicate-based representative path matching.
- Main controller-loop integration changes.
- Cleanup of old exact selector production code.
- Changes to DCP loading, checkpoint ownership, promotion, rollback, physopt
  recipes, or runtime behavior.

Any file change beyond a narrow benchmark diagnostics fix must be justified in
the final response and must stay strictly tied to collecting the baseline.

## Lightweight Benchmark

Run one small feature extraction benchmark. Prefer `vexriscv_re-place_2025.1`;
use `amd_mini-isp_2025.1` if the preferred DCP is unavailable.

From the repository root:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_0_baseline_$stamp" `
  --max-paths 100 `
  --nworst 10 `
  --top-k-candidate-groups 5 `
  --selector-validation-max-paths 30 `
  --selector-validation-nworst 30 `
  --path-group-validation-max-paths 20 `
  --path-group-validation-nworst 20 `
  --timing-path-branch-pair-scan-limit 128 `
  --timing-path-segment-fallback-limit 16 `
  --rw-max-net-pips-for-branch-geometry 8192 `
  --rw-max-branch-walk-pips 2048 `
  --rw-hot-net-evaluation-limit 15 `
  --rw-max-hot-net-sink-pins 512
```

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than replacing the real benchmark
with a dry run.

If Vivado, Java/RapidWright, or the small public DCPs are unavailable, investigate
enough to identify the blocker and report it clearly. Do not claim benchmark
proof from a skipped run or dry run.

## Artifact Inspection

After a successful benchmark, inspect the case output directory. At minimum
inspect:

- benchmark exit status
- `logs/timeline.md`
- `logs/timeline.json` when needed for detailed timing or operation status
- `vivado_critical_paths.json`
- `candidate_path_group_snapshot.json`
- `selector_validation.json`
- `vivado_path_group_validation.json`
- `rapidwright_enrichment.json`
- `final_feature_matrix.json`

Record in the final response:

- exact benchmark command or any intentional substitution, such as switching to
  `amd_mini-isp_2025.1`
- output directory
- selected DCP
- whether Vivado and RapidWright both started and loaded the checkpoint
- timeline summary, especially the slowest or failed operations
- critical-path export status and path count
- candidate group count and current group kind/selector shape
- whether generated path-group Tcl currently uses exact `-from/-to` groups and
  no new shared bottleneck `-through` clustering
- selector validation and path-group validation status, including capped or
  truncated evidence if present
- RapidWright enrichment status and whether it reports bounded/partial evidence
- final feature matrix presence and whether it contains the expected compact
  global context plus candidate path-group snapshot payload

Inspect outputs critically. Passing process exit status is not sufficient if the
artifacts are empty, degenerate, silently failed, or inconsistent with the
current production exact-selector flow.

## Success Criteria

Success for this prompt means:

- the benchmark completes on one small real DCP, or a real environment blocker is
  investigated and reported;
- the baseline output directory is preserved;
- the old production exact-selector flow is still the observed behavior;
- current candidate groups and final matrix artifacts are written;
- current Vivado critical paths and RapidWright enrichment artifacts are written;
- timeline logs show feature extraction ran through the expected phases;
- no path-group implementation code was changed;
- no DCP loading, checkpoint, runtime, promotion, rollback, or physopt behavior
  was changed.

## Failure Handling

Do not delete, skip, or weaken failing tests, benchmark validations, or artifact
checks merely to make the run pass.

A failing check should generally be preserved and the underlying issue
investigated when it still represents intended behavior.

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

Benchmark failures must be investigated. Do not ignore failures that affect
baseline artifact writing, current exact-selector behavior, Vivado critical path
export, RapidWright enrichment, final matrix generation, imports, or benchmark
timeline logging.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify implementation details.

For this prompt, local code and benchmark artifacts should usually be enough. If
you rely on external tool behavior, generated artifact format details, Vivado or
RapidWright behavior, or command-line semantics, verify the exact behavior first
rather than relying on memory. Use targeted authoritative sources and mention
them in the final response.

## Completion Criteria

You may finish only when:

- the Seam 0 baseline benchmark has passed, or a real environment blocker has
  been investigated and reported;
- the required artifacts and logs have been inspected;
- the baseline output directory and selected DCP are recorded;
- changes are limited to files required for this prompt, normally no production
  code changes;
- relevant requirements from `context.md` and Seam 0 of the implementation plan
  have been respected;
- any external API or tool behavior used has been verified;
- no known prompt-related regressions remain unexplained;
- no stale TODOs remain in any code path touched for this prompt;
- the final response summarizes what was run, what was inspected, what sources or
  docs were used, and what remains intentionally deferred to later prompts.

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
