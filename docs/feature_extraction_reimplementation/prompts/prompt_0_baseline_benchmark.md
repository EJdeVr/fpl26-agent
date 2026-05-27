Prompt 0

First, read `AGENTS.md`. Then rebuild the project context needed for this
prompt, assuming prior conversation context has been compacted or lost.

benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work
## Objective

Establish a real-tool baseline for the current feature extraction path-group
creation behavior before any path-group implementation changes are made.

This prompt corresponds to Seam 0 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This is a benchmark-and-evidence prompt. It should not implement the new
hourglass path-group algorithm yet.

## Required Reading

Read these files before doing any work:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, and
    scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 0 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Understand the final path-group creation strategy that later prompts will
    implement.
- `tools/feature_extraction/README.md`
  - Feature extraction benchmark entry point, artifact names, and suggested
    smoke command.

Inspect only additional files directly needed to understand the benchmark entry
point, current artifact shape, or current path-group creation behavior.

Useful targeted files are likely:

- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Benchmark flags, output directory behavior, artifact writing, and timeline
    behavior.
- `src/fpl26_agent/features/extraction.py`
  - Current production feature extraction flow.
- `src/fpl26_agent/features/candidate_groups.py`
  - Current exact startpoint-to-endpoint group builder.
- `src/fpl26_agent/features/vivado_path_groups.py`
  - Current generated `group_path` validation and Tcl shape.
- `tcl/feature_extraction.tcl`
  - Current Vivado timing path export and current path-group validation Tcl.

Do not inspect broad historical docs or unrelated source trees unless a benchmark
failure requires it.

## Context From The Final Design

The larger feature extraction reimplementation will replace the current exact
startpoint-to-endpoint path-group model with hourglass path groups.

Final intended group shape:

```text
PG_AUTO_i =
    bounded launch frontier
  + small central seed-path signature set
  + bounded capture frontier
```

Normal generated Tcl will be:

```tcl
group_path -name PG_AUTO_i \
  -from    $launch_frontier_i \
  -through $central_signature_i \
  -to      $capture_frontier_i
```

If the central signature set has multiple objects, later prompts will emit
repeated `group_path` calls with the same group name. The repeated `-through`
objects are OR-like, not an ordered AND chain.

The final design has one rare no-through fallback. If no meaningful seed-path
`-through` object can be resolved, the group may be emitted as exact
seed-boundary:

```tcl
group_path -name PG_AUTO_i \
  -from $seed_sp \
  -to   $seed_ep
```

and must be marked:

```text
no_through_fallback = true
group_kind = exact_seed_boundary
central_signature_count = 0
```

The future algorithm must not mutate Vivado timing constraints during discovery.
It must not use temporary `set_false_path` constraints, and it must not create
active `group_path` objects during discovery.

The future algorithm will use:

```text
N_GROUPS = 5
SEARCH_WORK_BUDGET = 2000 graph objects per direction
MAX_GROUP_WIDTH = 256 or 512
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 3
```

Future seed discovery will use one fixed seed pool:

```tcl
get_timing_paths -setup \
  -max_paths $SEED_POOL_SIZE \
  -nworst $SEED_POOL_NWORST \
  -unique_pins \
  -sort_by slack \
  -no_report_unconstrained
```

with `-group $target_group` when a target Vivado timing group is known.

Future software masking will skip a seed-pool timing path if:

```text
STARTPOINT_PIN is in an earlier launch frontier
ENDPOINT_PIN is in an earlier capture frontier
path contains any object in that earlier central signature set
```

For a no-through fallback group, coverage is startpoint plus endpoint only.

Future legal boundary checking will use cheap pre-exported Vivado name sets:

```text
LEGAL_STARTPOINT_NAMES
LEGAL_ENDPOINT_NAMES
```

RapidWright will discover structural boundaries, but Vivado boundary-name sets
decide timing-context legality. Later prompts must not add per-candidate
`get_timing_paths` or `report_timing` validation.

This prompt does not implement any of that. This prompt captures how the current
system behaves before those changes.

## Current Behavior To Baseline

The current path-group creation is still the old exact selector flow:

- Vivado exports critical setup paths.
- Python builds candidate groups from exact timing startpoint and endpoint
  selectors.
- Current group kind is `exact_startpoint_to_endpoint`.
- `through_data_pins` is expected to be empty.
- Generated `group_path` Tcl uses `-from` and `-to`, with no `-through` anchor.
- Vivado selector validation and generated path-group validation are still part
  of the production feature extraction flow.
- RapidWright enrichment, cross-group context, blocker collection, and final LLM
  matrix generation consume that current group shape.

The baseline should make this current behavior visible in artifacts. It should
also make current runtime costs and failure modes visible through the benchmark
timeline.

## Scope

In scope:

- Run one lightweight real feature extraction benchmark on a small DCP.
- Preserve and inspect the benchmark output directory.
- Record the current artifact shape and current path-group behavior.
- Record current benchmark runtime and timeline highlights.
- Record any current failures or environment blockers.
- Create a short baseline report for later prompts.

Out of scope:

- Do not implement the new path-group creation algorithm.
- Do not add `-through` group generation.
- Do not add seed-pool software masking.
- Do not add RapidWright frontier discovery.
- Do not remove old exact selector code.
- Do not change DCP loading, checkpoint ownership, runtime promotion, or
  optimization behavior.
- Do not run `phys_opt_design` or the physopt integration smoke for this prompt.
- Do not run the full benchmark portfolio.

Keep changes as small as possible. Ideally this prompt changes only a small
baseline report under `docs/feature_extraction_reimplementation/`. Editing the
feature extraction benchmark is allowed only if a tiny non-production logging
improvement is required to make the baseline understandable, and it must not
break existing benchmark functionality.

## Benchmark Command

Use one small public DCP. Prefer `vexriscv_re-place_2025.1`. If it is missing or
unusable in the local environment, use `amd_mini-isp_2025.1`.

Run from the repository root:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_0_baseline_$stamp" `
  --max-paths 200 `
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

Do not add `--save-output-dcp` unless you need to debug a failure. DCP bundles
should stay cleaned up by default.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request the needed approval rather than silently replacing
the real benchmark with a dry run.

If the preferred DCP is unavailable, rerun the same shape with:

```powershell
--filter amd_mini-isp_2025.1
```

## Artifacts To Inspect

Inspect the output directory and record at least:

- exact benchmark command
- selected DCP
- output directory
- benchmark exit status
- `feature_extraction_benchmark_summary.json`
- case `logs/timeline.md`
- case `logs/timeline.json`, only as needed for timing details
- `vivado_critical_paths.json`
- `candidate_path_group_snapshot.json`
- `selector_validation.json`
- `vivado_path_group_validation.json`
- `rapidwright_enrichment.json`
- `cross_group_context_diagnostics.json`
- `derived_evidence_flags_diagnostics.json`
- `final_feature_matrix.json`

Do not paste large JSON dumps into the report. Summarize the important fields.

## Required Baseline Checks

Confirm and record:

- number of candidate path groups emitted
- current `current_most_critical_group_id`
- group kinds present in `candidate_path_group_snapshot.json`
- whether selectors have empty `through_data_pins`
- whether generated group Tcl contains `-through`
- how many groups have non-null `generated_group_path_tcl`
- selector validation statuses
- path-group validation statuses
- whether RapidWright enrichment produced geometry, route branches, fanout, and
  pressure evidence
- whether cross-group context was produced
- whether final feature matrix contains candidate path groups
- any `truncated_by_cap`, budget-limited, or source-limited flags relevant to
  later path-group work
- the longest benchmark phases from `timeline.md`

The expected current result is that generated groups are exact
startpoint-to-endpoint path groups and do not use a central `-through` anchor.
That is the old behavior being baselined, not a failure for Prompt 0.

## Baseline Report

Write a concise report to:

```text
docs/feature_extraction_reimplementation/prompt_0_baseline.md
```

The report should include:

- benchmark command
- selected DCP
- output directory
- pass/fail status
- short timeline summary
- artifact presence summary
- current path-group behavior summary
- current old-selector assumptions observed
- current source-limited or cap-limited evidence summary
- any failure investigation notes
- environment blockers, if any
- whether this baseline is good enough for Prompt 1 to start

Keep the report focused. Do not turn it into a large artifact dump.

## Failure Handling

Do not delete, skip, or weaken failing checks just to get a passing run.

If the benchmark fails:

- inspect the failing phase and relevant logs
- determine whether the failure is environment/tool availability, input DCP
  availability, current benchmark infrastructure, or current feature extraction
  behavior
- record the failure clearly in the baseline report
- do not start implementing the new path-group algorithm as part of this prompt

A check may be rewritten only if it asserts behavior that has intentionally
changed, the new intended behavior is documented, and the replacement gives
equal or better coverage. Prompt 0 should normally not need such rewrites.

A check may be removed only if it is obsolete, replacement coverage exists where
appropriate, and the final response explains why removal was correct. Prompt 0
should normally remove no checks.

If real tools or public DCPs are unavailable, report that as an environment
blocker. Do not claim real benchmark proof from a dry run or skipped run.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify benchmark, Vivado, RapidWright, Tcl, or
artifact behavior.

For this prompt, browsing should be targeted. Do not browse broadly unless a
benchmark failure or tool behavior question requires it. Prefer local docs first.

Do not rely on memory for external API or tool behavior if it affects the
baseline interpretation.

## Completion Criteria

You may finish only when:

- `AGENTS.md`, the implementation plan, `context.md`, and the feature extraction
  benchmark README have been read.
- The Prompt 0 benchmark was run on `vexriscv_re-place_2025.1` or
  `amd_mini-isp_2025.1`, or a real environment blocker was investigated and
  documented.
- The output artifacts and timeline were inspected.
- The current old exact-selector path-group behavior was recorded.
- Any benchmark failure was investigated rather than ignored.
- `docs/feature_extraction_reimplementation/prompt_0_baseline.md` was written.
- No production path-group code was changed.
- No DCP loading, checkpoint, runtime promotion, or unrelated feature extraction
  behavior was changed.
- No stale TODOs were left in any touched file.
- The final response summarizes what was recorded, what command was run, where
  the outputs are, what passed or failed, what docs or external sources were
  used, and what remains intentionally deferred to later prompts.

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