Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Chunk 1, "Baseline And Parity Fixtures", from `docs/feature_extraction/implementation_plan.md`.

This prompt is the baseline checkpoint for the feature extraction runtime optimization work. Capture the current production feature-extraction behavior on a small DCP before any algorithm or ownership changes are made. Add only the small diagnostic/parity tooling needed to make later chunks compare new outputs against this baseline.

Do not implement the minimal Vivado seed export, RapidWright branch resolver, production path switch, or old-logic removal in this prompt.

## Required Reading

Read these first:

- `AGENTS.md`
  - Repository rules, benchmark expectations, artifact policy, and the requirement to request real Vivado/RapidWright benchmark runs outside the sandbox.
- `docs/feature_extraction/implementation_plan.md`
  - Use only Chunk 1 as the implementation boundary. Skim later chunks only to understand what baseline evidence they will need.
- `docs/feature_extraction/context.md`
  - Focus on the current bottleneck, target ownership split, algorithm constraints, benchmark policy, and Chunk 1 proof requirements.

Then inspect only the local files needed to understand the current production benchmark/artifact path:

- `tools/benchmark/README.md`
  - Current production benchmark harness, `feature_extraction` scenario, runtime/planner modes, output layout, and diagnostics options.
- `tools/benchmark/run_recipe_portfolio_benchmark.py`
  - CLI flags for `--runtime`, `--planner`, `--filter`, `--scenarios`, `--max-dcps`, `--max-iterations`, `--diagnostics-profile`, `--records`, and `--summary`.
- `tools/benchmark/runtime_bridge.py`
  - Confirm that the `feature_extraction` scenario uses the production runtime/FeatureProvider path, not `tools/feature_extraction/feature_extraction_benchmark.py`.
- `src/fpl26_agent/features/contracts.py`
  - Current artifact names, especially `path_group_seed_pool_export.json`, `path_group_branch_extraction.json`, `final_feature_matrix.json`, and `final_feature_extraction.json`.
- `src/fpl26_agent/features/artifacts/writer.py`
  - How feature extraction artifacts are written and referenced.
- `src/fpl26_agent/features/vivado_timing.py`
  - Current detailed seed-pool record shape. This is baseline behavior only; do not change it in this prompt.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Current RapidWright branch extraction request/report shape.
- `src/fpl26_agent/features/path_groups/anchor_candidates.py` and `src/fpl26_agent/features/path_groups/anchor_resolution.py`, if needed
  - How path-group IDs, candidate groups, covered/uncovered seed path IDs, generated Tcl resolution, and overlap evidence appear in artifacts.

Use `rg` to locate exact local names before editing. Do not inspect broad unrelated runtime, recipe, DCP loading, or action code unless a narrow baseline artifact reference requires it.

## Context To Preserve

The optimization being prepared is:

```text
Vivado:
  get_timing_paths
  get path timing properties
  get ordered_pins only

Python:
  package seed paths

RapidWright Java:
  derive ordered_cells
  derive net/source/sink branch records
  resolve PIPs/nodes
  return branch extraction report

Python:
  build anchors and groups exactly as today
```

That optimization is not implemented in this prompt. This prompt captures the current output so later chunks can prove approximate equivalence.

Current behavior to preserve for the baseline:

- The production benchmark proof path is `tools/benchmark/run_recipe_portfolio_benchmark.py`.
- The `feature_extraction` scenario is the controller-compatible feature-only mode and must run through the production runtime/FeatureProvider path.
- `tools/feature_extraction/feature_extraction_benchmark.py` is developer/stage tooling only and must not be used as production proof.
- Current path-group creation depends on detailed seed-path evidence and RapidWright branch extraction.
- Every selected failing seed path must remain accounted for by the baseline evidence. Later optimizations may not skip seed paths to gain runtime.
- Benchmark output must keep public artifact contracts, especially `path_group_seed_pool_export.json`, `path_group_branch_extraction.json`, `final_feature_matrix.json`, and `final_feature_extraction.json`.
- Do not change DCP loading, Vivado signoff behavior, RapidWright transport, path-group semantics, action/runtime behavior, or benchmark scenario logic in this prompt.

Known timing context from previous diagnostics, for orientation only:

- On `boom_soc_2025.1`, the old full detailed Vivado seed export spent about `330.608s` in detailed per-path record emission after `get_timing_paths`.
- A minimal Vivado diagnostic that kept only timing properties plus `ordered_pins` spent about `7.203s` in the comparable emission phase.
- This supports the later optimization target, but Chunk 1 must capture the current production baseline before changing that logic.

## Scope

This prompt is responsible for:

- Running a baseline production `tools/benchmark` feature-only benchmark on `amd_mini-isp_2025.1`.
- Saving all useful debug evidence from that baseline run.
- Adding small temporary diagnostic/parity tooling under `tools/feature_extraction/tmp/` if needed to summarize and compare baseline artifacts later.
- Recording exact baseline invariants needed by later chunks:
  - seed path count,
  - branch extraction requested/resolved/unresolved counts,
  - path group count,
  - candidate group IDs,
  - generated Vivado path group names,
  - covered seed path IDs,
  - uncovered seed path IDs,
  - generated Tcl resolution status,
  - final feature artifact presence.
- Ensuring generated benchmark outputs are inspected but not committed.

This prompt is intentionally out of scope for:

- Changing production feature extraction behavior.
- Changing Tcl seed-pool extraction logic.
- Adding the RapidWright branch resolver.
- Switching production from Vivado branch records to RapidWright-derived branch records.
- Deleting old Vivado detailed branch extraction logic.
- Updating benchmark expectations for future removed debug fields.
- Changing DCP loading, checkpoint ownership, Vivado/RapidWright session behavior, runtime loop behavior, actions, recipes, promotion, equivalence, or planner behavior.

Changes should stay as small as possible while keeping the diagnostic/parity tooling clean and modular. Do not add broad logs or bulky output to production paths. Editing `tools/benchmark` is allowed only if a narrow change is required to expose existing production artifact references or debug evidence for this baseline; do not alter benchmark control flow or hide failures.

## Implementation Guidance

1. Build the baseline inventory.
   - Use `rg` and targeted file reads to confirm where the benchmark records feature artifacts and where path-group artifacts are written.
   - Identify how to locate the per-scenario output directory from the benchmark records JSON.
   - Confirm the benchmark run will use `runtime=loop`, `planner=null`, `scenario=feature_extraction`, and `max_iterations=0`.

2. Add a small baseline summary/parity script if needed.
   - Place it under `tools/feature_extraction/tmp/`.
   - It should read generated benchmark records/artifacts and emit a compact JSON or Markdown summary for later comparison.
   - It should not run the stale `tools/feature_extraction/feature_extraction_benchmark.py` harness.
   - It should extract stable values from existing artifacts rather than parsing noisy logs when structured JSON exists.
   - It should be deterministic: sort IDs/lists where order is not semantically meaningful, and avoid timestamps in compared values unless they are part of the generated output path.

3. Baseline fields to collect.
   - From `path_group_seed_pool_export.json`: seed path count, queried/failing path counts if present, rank/slack/start/end identity where useful, and evidence-limit/status fields that describe current detailed export.
   - From `path_group_branch_extraction.json`: request count, resolved segment count, unresolved segment count, unresolved reason summary, and any Java/RapidWright status fields.
   - From path-group/candidate artifacts: generated group count, candidate group IDs, generated Vivado path group names, covered/uncovered seed path IDs, generated Tcl resolution status, and current most-critical group if present.
   - From final artifacts: confirm `final_feature_matrix.json` and `final_feature_extraction.json` exist and are non-empty.

4. Keep generated data out of the commit.
   - The script or small benchmark helper may be tracked.
   - Benchmark output directories, generated JSON records, generated Markdown summaries, DCPs, scratch checkpoints, Java build output, and large debug artifacts must not be committed.

## Verification

Run the production feature-only benchmark on `amd_mini-isp_2025.1` with debug data enabled. Because this invokes Vivado/RapidWright/Java, request execution outside the sandbox.

Recommended command:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter amd_mini-isp_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker always --diagnostics-profile debug --records tools\benchmark\outputs\feature_extraction_baseline_amd_mini_records.json --summary tools\benchmark\outputs\feature_extraction_baseline_amd_mini_summary.md
```

If `amd_mini-isp_2025.1` is unavailable, use `vexriscv_re-place_2025.1` and document the substitution.

After the run, inspect the records and summary. Do not treat command success alone as proof. Verify:

- The scenario is `feature_extraction`.
- Runtime mode is the production loop path.
- Planner mode is `null`.
- The run stops after measure/feature extraction with `max_iterations=0`.
- Per-scenario artifacts include `path_group_seed_pool_export.json`, `path_group_branch_extraction.json`, `final_feature_matrix.json`, and `final_feature_extraction.json`.
- Seed paths are non-empty.
- Branch extraction evidence is non-empty or has explicit deterministic unresolved reasons.
- Path groups are created.
- Candidate group IDs and generated Vivado path group names are recorded.
- Covered and uncovered seed path IDs are recorded when available.
- Generated Tcl resolution status is present when current artifacts expose it.
- Final feature matrix/extraction artifacts are present and non-empty.

If you added a baseline summary script, run it against the generated records/artifacts and inspect its output. The summary should be compact enough for later chunks to compare without re-reading large debug payloads.

Run focused static checks for any script you add, for example:

```powershell
python -m py_compile tools\feature_extraction\tmp\YOUR_BASELINE_SCRIPT.py
```

Finally verify the diff:

```powershell
git diff --name-only
```

The diff should contain only the prompt-specific helper script or narrowly required benchmark documentation/tooling changes. It must not include production algorithm changes, generated benchmark outputs, DCPs, scratch checkpoints, Java worker build output, or unrelated source files.

## Handling Failing Tests Or Benchmarks

Do not delete failing tests, checks, benchmark validations, or artifact checks merely to make the run pass.

A failing check should generally be preserved and the implementation or baseline extraction fixed when it still represents intended behavior.

A check may be rewritten only when:

- it asserts behavior that has intentionally changed,
- the new intended behavior is documented,
- the rewritten check provides equivalent or better coverage,
- and the final summary explains the rewrite.

A check may be removed only when:

- it is obsolete,
- it no longer corresponds to a valid requirement,
- replacement coverage exists where appropriate,
- and the final summary explains why removal was correct.

Benchmark failures must be investigated. If Vivado, RapidWright, Java, or the DCP is unavailable, report the environment blocker and do not claim real benchmark proof. If the benchmark runs but artifacts are missing, empty, or suspicious, treat that as a blocker for this prompt.

## Completion Criteria

Finish only after:

- the baseline production feature-only benchmark has been run on `amd_mini-isp_2025.1` outside the sandbox, or an environment blocker has been clearly reported,
- generated records, summaries, and feature/path-group artifacts have been inspected,
- exact baseline invariants have been recorded for later comparison,
- any added tmp diagnostic/parity script is small, deterministic, and focused on existing production artifacts,
- no production feature extraction behavior has changed,
- changes are limited to files necessary for this prompt,
- any external API/tool behavior relied on by the script or benchmark command has been verified from local code or authoritative documentation,
- no generated benchmark artifacts or DCP/scratch outputs are included in the final diff,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what benchmark outputs were inspected, what baseline values were captured, and what remains intentionally deferred to later chunks.

Internet usage is allowed whenever useful. If you rely on Vivado, RapidWright, Java, JSON/YAML, benchmark CLI behavior, or file-format details, verify exact behavior from local code, local API references, official documentation, upstream source, vendor docs, or another authoritative source rather than memory.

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