Prompt 2

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Chunk 2, "Minimal Vivado Seed Export", from `docs/feature_extraction/implementation_plan.md`.

Prove, using temporary diagnostic/parity tooling only, that a minimal Vivado seed-path record contains the same timing identity and ordered-pin facts needed for the later production rewrite. This prompt must not switch production feature extraction yet.

The output of this prompt should be a small diagnostic/parity script under `tools/feature_extraction/tmp/` and real-artifact proof on `amd_mini-isp_2025.1` that:

- minimal Vivado records match the old detailed Vivado export for path identity,
- `ordered_cells` can be derived from `ordered_pins` with acceptable parity,
- the minimal Vivado path-record emission is faster than the old full detailed path-record emission,
- and any mismatch is classified before later prompts rely on the derivation.

## Required Reading

Read these first:

- `AGENTS.md`
  - Repository rules, benchmark expectations, artifact policy, and the requirement to request real Vivado/RapidWright benchmark runs outside the sandbox.
- `docs/feature_extraction/implementation_plan.md`
  - Use only Chunk 2 as the implementation boundary. Chunk 1 is the prerequisite baseline; Chunks 3-5 are out of scope.
- `docs/feature_extraction/context.md`
  - Focus on target ownership, what must stay in Vivado, what later moves to RapidWright, the current algorithm constraint, minimal seed export fields, ordered-cell derivation, and Chunk 2 proof requirements.
- `docs/feature_extraction/prompts/prompt_1_baseline_and_parity_fixtures.md`, if present
  - Use it only to understand where the Chunk 1 baseline benchmark records/artifacts may have been produced.

Then inspect only the implementation files needed for this diagnostic:

- `tcl/feature_extraction.tcl`
  - Current detailed seed-pool Tcl helpers, especially `fpl26_export_path_group_seed_pool`, `fpl26_feature_emit_timing_path`, `get_pins -of_objects $path`, `get_cells -of_objects $path`, and the branch-heavy `get_nets` / `get_nets -segments` logic that the minimal diagnostic must omit.
- `src/fpl26_agent/features/vivado_timing.py`
  - Current detailed `VivadoCriticalPathRecord` fields, parser expectations, and `export_path_group_seed_pool(...)` behavior. Do not change production parser behavior in this prompt unless you add a tiny pure helper that is not wired into production.
- `src/fpl26_agent/features/contracts.py`
  - Artifact names, especially `path_group_seed_pool_export.json`.
- `tools/feature_extraction/tmp/diagnose_boom_soc_minimal_vivado_seed_pool.py`, if present
  - Existing boom_soc diagnostic pattern for a minimal Vivado run. Reuse the idea, not the boom_soc-specific defaults.
- `tools/feature_extraction/tmp/diagnose_boom_soc_seed_pool_split.py`, if present
  - Existing detailed-vs-step diagnostic pattern. Use only as reference for invoking the current detailed Tcl export; do not make production depend on it.
- `tools/benchmark/run_recipe_portfolio_benchmark.py` and `tools/benchmark/README.md`
  - Benchmark command flags and where the production baseline artifacts are written, if you need to regenerate a Chunk 1 baseline.

Use `rg` to locate exact local names before editing. Keep the context set small. Do not inspect or edit DCP loading, runtime loop, action, recipe, promotion, or unrelated benchmark internals.

## Context To Preserve

The overall optimization target is:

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
  build anchors and path groups using the same overlap logic
```

This prompt proves only the first Vivado-minimal part in temporary tooling.

Vivado must still own:

- `get_timing_paths`: exact failing setup path selection, slack ordering, and endpoint selection.
- Required timing-path properties:
  - `SLACK`
  - `REQUIREMENT`
  - `DATAPATH_DELAY`
  - `DATAPATH_NET_DELAY`
  - `DATAPATH_LOGIC_DELAY`
  - `LOGIC_LEVELS`
  - `GROUP`
  - `STARTPOINT_PIN`
  - `ENDPOINT_PIN`
- `get_pins -of_objects $path`: ordered logical datapath pins.

Reason: Vivado timing-path objects carry timing truth and exact path order. RapidWright does not replace Vivado timing analysis or exact Vivado timing-path ordering. Do not try to make RapidWright find timing paths.

The minimal Vivado seed record being proven in this prompt should contain:

```text
path_rank
slack_ns
requirement_ns
datapath_delay_ns
net_delay_ns
logic_delay_ns
net_delay_percent
logic_delay_percent
logic_levels
original_vivado_clock_group
timing_startpoint_pin
timing_endpoint_pin
ordered_pins
```

The minimal diagnostic must omit the expensive old Vivado detailed work:

```text
get_cells -of_objects $path
ordered_nets
net_source_pins
net_sink_pins
first_data_source_pin
capture_data_pin
branch_extraction
evidence_limits.branch_records
optional clock context unless needed only for comparison
get_nets -of_objects $pin
get_nets -segments -of_objects $pin
branch-pair scanning
```

Derive `ordered_cells` from `ordered_pins` by taking the prefix before the last slash and preserving first occurrence order. Compare that derived list against the old detailed export's `ordered_cells`, which currently comes from Vivado `get_cells -of_objects $path`.

Current timing evidence from earlier boom_soc diagnostics, for orientation only:

- Old full detailed Vivado path-record emission: about `330.608s`.
- Minimal Vivado path-record emission: about `7.203s`.
- Minimal diagnostic still emitted 500 path records and 28,158 ordered pins.

Chunk 2 must reproduce the same kind of proof on the smaller `amd_mini-isp_2025.1` input before later prompts touch production.

## Scope

This prompt is responsible for:

- Creating or adapting a small tmp diagnostic/parity script under `tools/feature_extraction/tmp/`.
- Running the diagnostic on `amd_mini-isp_2025.1`.
- Producing a compact generated summary that compares:
  - old detailed Vivado seed export,
  - new minimal Vivado seed records,
  - derived `ordered_cells`.
- Proving the minimal record has the same timing identity as the old detailed export.
- Measuring old detailed path-record emission time vs minimal path-record emission time on the same DCP.
- Classifying any ordered-cell mismatch as:
  - same-cell duplicate behavior,
  - hierarchy naming difference,
  - or real semantic difference.

This prompt is intentionally out of scope for:

- Changing production feature extraction flow.
- Changing `export_path_group_seed_pool(...)` or production parser behavior.
- Removing old detailed Vivado branch extraction logic.
- Adding the RapidWright branch resolver.
- Changing `path_group_branch_extraction.py` request payloads.
- Updating benchmark validators for future removed fields.
- Touching DCP loading, checkpoint lifecycle, runtime loop behavior, actions, recipes, promotion, equivalence, or planner behavior.

If you add a pure helper for deriving ordered cells, keep it tiny and covered by the diagnostic. Do not wire it into production yet unless it is already an isolated utility with no behavior change.

## Implementation Guidance

1. Locate or regenerate the old detailed baseline.
   - Prefer the Chunk 1 production benchmark artifacts for `amd_mini-isp_2025.1`, especially `path_group_seed_pool_export.json`.
   - If they are missing, run the Chunk 1 small production benchmark outside the sandbox to regenerate them:

     ```powershell
     python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter amd_mini-isp_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker always --diagnostics-profile debug --records tools\benchmark\outputs\feature_extraction_baseline_amd_mini_records.json --summary tools\benchmark\outputs\feature_extraction_baseline_amd_mini_summary.md
     ```

   - Do not use `tools/feature_extraction/feature_extraction_benchmark.py` as production proof.

2. Create the minimal diagnostic/parity script.
   - Put it under `tools/feature_extraction/tmp/`, for example `compare_amd_mini_minimal_vivado_seed_pool.py` or a generic equivalent.
   - It should default to `amd_mini-isp_2025.1.dcp` under the normal benchmark input tree, but allow `--dcp`, `--target-clock`, `--config`, `--timeout-sec`, and `--output-dir` overrides.
   - It should use the existing `VivadoSession` infrastructure and source `tcl/feature_extraction.tcl` only for shared encoding/list helpers and current Tcl command behavior.
   - It should run two clearly separated Vivado steps against the same opened checkpoint:
     - old detailed seed export, using the current detailed production Tcl path or the already generated `path_group_seed_pool_export.json`,
     - minimal seed export, using `get_timing_paths`, required timing properties, and `get_pins -of_objects $path` only.
   - If you use an existing detailed artifact instead of rerunning old detailed export, record that source path in the summary.

3. Minimal Tcl behavior.
   - Query timing paths with the same intent as production seed-pool export:

     ```text
     get_timing_paths
       -setup
       -group <target clock>
       -max_paths <path_group_seed_pool_size>
       -nworst <path_group_seed_pool_nworst>
       -unique_pins
       -sort_by slack
       -slack_lesser_than 0.0
       -no_report_unconstrained
     ```

   - For each path, emit only the minimal record fields listed above.
   - Use direct `get_property` calls for required properties.
   - Compute `net_delay_percent` and `logic_delay_percent` from `DATAPATH_NET_DELAY`, `DATAPATH_LOGIC_DELAY`, and `DATAPATH_DELAY` in the same units/formatting style as current detailed export.
   - Collect `ordered_pins` with `get_pins -quiet -of_objects $path` and the same pin cap as current feature extraction config.
   - Do not call `get_cells`, `get_nets`, `get_nets -segments`, or any branch extraction Tcl helper in the minimal path-record emission step.
   - Record a small explicit summary field like `omitted_vivado_work` so inspection can confirm the diagnostic omitted the old expensive work.

4. Parity comparison.
   - Match old and minimal paths by `path_rank`.
   - Assert the same `queried_path_count`.
   - Assert exact equality for:
     - `path_rank`,
     - `timing_startpoint_pin`,
     - `timing_endpoint_pin`.
   - Compare numeric fields with a tight tolerance suitable for formatted Vivado floats:
     - `slack_ns`,
     - `requirement_ns`,
     - `datapath_delay_ns`,
     - `net_delay_ns`,
     - `logic_delay_ns`,
     - `net_delay_percent`,
     - `logic_delay_percent`.
   - Assert `logic_levels` and `original_vivado_clock_group` match.
   - Assert `ordered_pins` match old detailed export, after applying the same cap.
   - Derive `ordered_cells` from minimal `ordered_pins` by splitting each pin at the last slash and preserving first occurrence order.
   - Compare derived `ordered_cells` against old `ordered_cells`.
   - If derived cells differ, classify each mismatch:
     - same-cell duplicate behavior,
     - hierarchy naming difference,
     - or real semantic difference.
   - Fail the script if timing identity or ordered pins do not match.
   - Do not fail solely on ordered-cell differences until they are classified, but make poor ordered-cell parity a blocker in the final response.

5. Output format.
   - Write a compact generated `summary.json` under the diagnostic output directory.
   - Include:
     - DCP path,
     - target clock,
     - config limits,
     - old detailed source path or step timing,
     - minimal step timing,
     - queried path counts,
     - total emitted ordered pin count,
     - ordered-cell parity counts,
     - mismatch classifications,
     - status.
   - Write captured Vivado stdout for each step to files in the output directory.
   - Keep output deterministic where possible: sort classification summaries and avoid embedding unstable data in comparison keys.

6. Keep generated data out of the commit.
   - The diagnostic script may be tracked.
   - Generated output directories, records, summaries, DCPs, scratch checkpoints, and stdout dumps must not be committed.

## Verification

Run syntax checks for any script you add:

```powershell
python -m py_compile tools\feature_extraction\tmp\YOUR_SCRIPT.py
```

Run the diagnostic on `amd_mini-isp_2025.1` outside the sandbox because it opens Vivado:

```powershell
python tools\feature_extraction\tmp\YOUR_SCRIPT.py --dcp ..\fpl26-benchmarks\Input\fpl26_contest_benchmarks\amd_mini-isp_2025.1.dcp --target-clock clk_fpl26contest --timeout-sec 1800
```

If the baseline production artifact is missing and your script does not rerun the detailed export itself, also run the small production benchmark outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter amd_mini-isp_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker always --diagnostics-profile debug --records tools\benchmark\outputs\feature_extraction_baseline_amd_mini_records.json --summary tools\benchmark\outputs\feature_extraction_baseline_amd_mini_summary.md
```

Inspect the generated diagnostic `summary.json` and stdout files. Success means:

- Old detailed and minimal exports used the same DCP, target clock, path limits, and timing-path query settings.
- `queried_path_count` matches.
- `path_rank`, `slack_ns`, `timing_startpoint_pin`, and `timing_endpoint_pin` match per path.
- Required timing scalar fields match within the documented tolerance.
- `ordered_pins` match per path.
- Derived `ordered_cells` approximately equals old `get_cells -of_objects $path` output.
- Any ordered-cell mismatch is classified and small enough to trust the later production derivation, or the final response clearly marks it as a blocker.
- Minimal path-record emission is faster than old full detailed path-record emission.
- Minimal stdout/artifacts show no calls to `get_cells`, `get_nets`, `get_nets -segments`, or branch-pair scanning in the minimal step.

Optional focused static proof:

```powershell
rg -n "get_cells|get_nets|get_nets -segments|branch_pair|fpl26_feature_branch" tools\feature_extraction\tmp\YOUR_SCRIPT.py
```

Any hits must be from the old detailed comparison path or explanatory text, not the minimal path-record emission.

Finally verify the diff:

```powershell
git diff --name-only
```

The diff should contain only the tmp diagnostic/parity script and, if absolutely necessary, tiny shared pure helper code. It must not include production flow changes, generated benchmark outputs, DCPs, scratch checkpoints, Java build output, or unrelated files.

## Handling Failing Tests Or Benchmarks

Do not delete failing tests, checks, benchmark validations, or diagnostic assertions merely to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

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

Benchmark or diagnostic failures must be investigated. If Vivado, RapidWright, Java, or the DCP is unavailable, report the environment blocker and do not claim proof. If ordered-pin parity fails, stop and report it as a correctness blocker. If ordered-cell parity is poor or unclassified, stop and do not allow later prompts to move cell derivation into production.

## Completion Criteria

Finish only after:

- the minimal Vivado diagnostic/parity script is implemented under `tools/feature_extraction/tmp/`,
- the script is syntactically valid,
- the diagnostic has run on `amd_mini-isp_2025.1` outside the sandbox, or a clear environment blocker is reported,
- generated summaries/stdout have been inspected,
- same `queried_path_count` is proven,
- same `path_rank`, `slack_ns`, `timing_startpoint_pin`, and `timing_endpoint_pin` are proven per path,
- `ordered_pins` parity is proven,
- derived `ordered_cells` parity is measured and all mismatches are classified,
- minimal path-record emission is shown to be faster than old full detailed path-record emission,
- no production feature extraction behavior has changed,
- changes are limited to the files necessary for this prompt,
- any external API/tool behavior relied on by the diagnostic has been verified from local code or authoritative documentation,
- no generated artifacts are included in the final diff,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what sources/docs were used, what parity results were observed, and what remains intentionally deferred to later chunks.

Internet usage is allowed whenever useful. If you rely on Vivado Tcl command behavior, timing-path object properties, JSON/file-format behavior, benchmark CLI behavior, or RapidWright/Vivado assumptions, verify exact behavior from local code, local API references, official documentation, upstream source, vendor docs, or another authoritative source rather than memory.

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