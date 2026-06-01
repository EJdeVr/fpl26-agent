Prompt 5

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Chunk 5, "Delete Old Logic And Stress Verify", from `docs/feature_extraction/implementation_plan.md`.

Remove the old Vivado branch-resolution path from production after the Chunk 4 production switch to minimal Vivado seed paths plus RapidWright-derived branch evidence. Then prove the new production path with real `tools/benchmark` feature-only runs on both:

- `amd_mini-isp_2025.1`
- `boom_soc_2025.1`

This is the cleanup and stress-verification chunk. The result should have no production fallback to detailed Vivado branch extraction, no benchmark dependency on old seed-pool branch fields, and no stale tests that protect the removed Vivado branch-resolution implementation.

## Required Reading

Read these first:

- `AGENTS.md`
  - Repository rules, test maintenance policy, benchmark expectations, generated-artifact policy, and the requirement to request real Vivado/RapidWright benchmark runs outside the sandbox.
- `docs/feature_extraction/implementation_plan.md`
  - Use only Chunk 5 as the implementation boundary.
- `docs/feature_extraction/context.md`
  - Focus on stale-code removal, benchmark impact, caveats, final verification, and the requirement to keep no legacy fallback.
- `docs/feature_extraction/prompts/prompt_4_production_path_switch.md`, if present
  - Use only to understand the expected post-Chunk-4 production shape and verification evidence.

Then inspect only the implementation files needed to prove and perform cleanup:

- `tcl/feature_extraction.tcl`
  - Remove old Vivado branch-pair scanning, `get_nets` / `get_nets -segments` branch resolution, Vivado branch extraction diagnostics, and branch-record evidence-limit helpers that are no longer used by production seed-pool export.
- `src/fpl26_agent/features/vivado_timing.py`
  - Remove or shrink parser/model compatibility for old Vivado seed-pool branch fields, while preserving unrelated timing/measurement contracts if they still intentionally require branch fields.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Confirm production payloads use ordered-pin seed paths and RapidWright-derived branch evidence.
- `src/fpl26_agent/features/path_groups/anchor_candidates.py` and `src/fpl26_agent/features/path_groups/anchor_resolution.py`
  - Confirm path-group overlap uses RapidWright branch segments and generated emit-through candidates, not old Vivado seed-pool branch fields.
- `src/fpl26_agent/features/extraction.py`
  - Confirm production feature extraction call flow remains:

    ```text
    export minimal seed pool
    -> extract RapidWright path-group branches
    -> build branch anchors
    -> build path groups
    -> render/resolve generated Tcl
    -> write feature artifacts
    ```

- `java/rw_worker/src/main/java/com/fpl26/rw/SeedPathBranchResolver.java`
  - Current production resolver.
- `java/rw_worker/src/main/java/com/fpl26/rw/PathGroupBranchExtractionService.java`
  - Current production worker method and route-walk/report behavior.
- `tools/benchmark/runtime_bridge.py`, `tools/benchmark/tool_tracing.py`, `tools/benchmark/artifacts.py`, and `tools/benchmark/summary.py`
  - Update only where the benchmark still expects old Vivado seed-pool branch fields or stale debug summaries.
- Focused tests for Vivado seed-pool parsing, path-group branch extraction, anchor resolution, worker client/source contracts, benchmark runtime bridge, and feature artifacts.

Use `rg` to locate exact local names before editing. Do not inspect or edit DCP loading, runtime loop authority, actions, recipes, promotion, equivalence, planner behavior, broad Java edit services, or unrelated benchmark internals unless a narrow compile or contract dependency requires it.

## External Documentation

Internet usage is allowed whenever useful. If you rely on Vivado Tcl command behavior, RapidWright APIs, Java worker protocol behavior, JSON/file-format details, or benchmark CLI behavior, verify exact usage from local code, local API references, official documentation, upstream source, vendor docs, or another authoritative source rather than memory.

Do not rely on external docs to change semantics in this chunk. Vivado remains the timing/signoff oracle; RapidWright remains the physical DCP analysis helper for branch resolution.

## Context To Preserve

The target production flow after this cleanup is:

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

RapidWright owns physical branch resolution:

- derive `ordered_cells`,
- derive `ordered_nets`,
- derive `net_source_pins`,
- derive `net_sink_pins`,
- derive `first_data_source_pin`,
- derive `capture_data_pin`,
- emit deterministic unresolved reasons,
- resolve PIPs/nodes for branch anchors.

The current grouping algorithm is overlap-based. It compares uncovered seed paths by physical branch anchors and emit-through object membership. Therefore:

- Do not skip seed paths.
- Every selected failing seed path remains in the seed pool.
- Every seed path with branch records must participate in RapidWright branch extraction.
- The optimization is not to process fewer seed paths.
- Lazy hydrating only representative paths is not valid for the current grouping algorithm.

Important distinction for this cleanup:

- Remove old Vivado branch-resolution ownership from seed-pool extraction.
- Do not remove branch evidence itself from the system.
- Fields such as `ordered_nets`, `net_source_pins`, `net_sink_pins`, `first_data_source_pin`, and `capture_data_pin` may still be valid when they are produced by RapidWright branch extraction, final candidate-group evidence, route/equivalence evidence, recipes, or contest-clock measurement contracts.
- Do not broad-delete these names globally just because they used to exist in Vivado seed-pool records.

## Scope

This prompt is responsible for:

- Deleting old Tcl procedures for:
  - Vivado branch-pair scanning,
  - `get_nets` / `get_nets -segments` branch resolution,
  - Vivado branch extraction diagnostics,
  - branch-record evidence limits from Vivado seed export.
- Removing Python compatibility fields/tests that expected old Vivado seed-pool branch records.
- Updating `tools/benchmark` only where it expected old debug fields in `path_group_seed_pool_export.json`.
- Keeping production and benchmark branch evidence checks centered on `path_group_branch_extraction.json` and final candidate-group evidence.
- Proving, with `rg`, that no production path calls the old detailed Vivado branch extraction.
- Proving, with real feature-only benchmarks, that the new production path works on `amd_mini-isp_2025.1` and `boom_soc_2025.1`.
- Inspecting benchmark outputs to confirm boom_soc no longer times out at seed-pool creation.

This prompt is intentionally out of scope for:

- Changing path-group clustering semantics.
- Changing seed-pool size or skipping seed paths.
- Replacing Vivado `get_timing_paths` with RapidWright.
- Changing RapidWright branch resolver behavior except to remove fallback/compatibility clutter.
- Changing DCP loading, checkpoint lifecycle, runtime loop authority, actions, recipes, promotion, equivalence, planner behavior, or contest-clock Fmax calculation.
- Removing valid downstream branch evidence fields that are now produced by RapidWright or used by current candidate/recipe/measurement contracts.
- Broad docs refresh beyond a local comment or README line made directly wrong by this cleanup.

Code changes should stay as small as possible while keeping the implementation clean and modular. Do not keep old detailed Vivado branch extraction "for legacy fallback" or "diagnostics reasons". If branch resolution fails, the current RapidWright path should emit deterministic unresolved evidence or fail through current validators; it must not silently call old Tcl.

## Implementation Guidance

1. Build a stale-logic inventory.
   - Search current production code, benchmark code, and tests for exact old names:

     ```powershell
     rg -n "fpl26_feature_branch_extraction_for_path|fpl26_feature_branch_records_for_path|fpl26_feature_branch_net_for_pair|fpl26_feature_net_name_candidates_for_pin|fpl26_feature_common_net_names|fpl26_feature_reset_net_name_cache|get_nets -segments|evidence_limit_branch_records|branch_extraction_source=Vivado%20timing%20path%20adjacent%20pin%20pairs" tcl src tools\benchmark tests -g "*.tcl" -g "*.py" -g "*.java"
     ```

   - Classify each hit as:
     - stale production Vivado branch-resolution logic to remove,
     - stale test asserting old behavior to rewrite/delete,
     - valid non-seed-pool branch evidence from RapidWright or current contracts,
     - valid contest-clock/measurement behavior unrelated to path-group seed-pool creation,
     - temporary diagnostic under `tools/feature_extraction/tmp`.
   - Do not remove a name based on substring alone.

2. Delete stale Tcl logic.
   - Remove old procedures when no production caller remains:
     - `fpl26_feature_branch_extraction_for_path`
     - `fpl26_feature_branch_records_for_path`
     - `fpl26_feature_branch_net_for_pair`
     - `fpl26_feature_net_name_candidates_for_pin`
     - `fpl26_feature_common_net_names`
     - `fpl26_feature_reset_net_name_cache`
   - Remove seed-pool header/record fields that only existed for Vivado branch extraction:
     - `timing_path_max_branch_records`
     - `timing_path_branch_pair_scan_limit`
     - `timing_path_segment_fallback_limit`
     - `branch_extraction_*` fields sourced from Vivado adjacent pin pairs
     - `evidence_limit_branch_records_*`
   - Keep generic Tcl helpers that are still used by minimal seed export, generated path-group Tcl resolution, or unrelated current Tcl functionality.

3. Remove Python seed-pool compatibility.
   - In `vivado_timing.py`, remove old branch-field parsing/validation only from the path-group seed-pool path.
   - If full critical-path or contest-clock contracts still intentionally require nets/source/sink fields, preserve those contracts in their own parser/model path.
   - Remove aggregate evidence-limit logic that summarizes old Vivado branch extraction for seed-pool exports.
   - Keep minimal seed-pool validation strict: rank order, slack sorting, failing-path filtering, required timing scalars, and ordered pins.

4. Update tests honestly.
   - Rewrite tests that asserted:
     - old Tcl contained `get_nets -segments`,
     - old seed-pool records contained `ordered_nets` / `net_source_pins` / `net_sink_pins`,
     - old Vivado `branch_extraction_*` metadata existed in seed-pool records,
     - old branch-record evidence limits existed in seed-pool exports.
   - Replacement tests should assert:
     - seed-pool export is minimal,
     - branch evidence exists in `path_group_branch_extraction.json` / `PathGroupBranchExtractionReport`,
     - RapidWright branch resolver is the only production branch derivation path,
     - anchor/group creation still receives branch evidence,
     - generated Tcl resolution remains covered.
   - Delete tests only when they protect obsolete Vivado branch-resolution implementation details and replacement coverage exists.

5. Update benchmark checks/summaries.
   - `tools/benchmark` must keep using production runtime/FeatureProvider paths.
   - Do not make benchmark call tmp scripts or implement its own path-group creation path.
   - Remove expectations that `path_group_seed_pool_export.json` has old branch fields.
   - Keep or add compact checks for:
     - seed pool has minimal Vivado timing/ordered-pin fields,
     - branch extraction has RapidWright-derived branch evidence,
     - unresolved branch counts are explicit,
     - path groups are created,
     - covered/uncovered seed IDs are available where current artifacts expose them,
     - generated Tcl resolves,
     - `final_feature_matrix.json` and `final_feature_extraction.json` are non-empty,
     - no Java exceptions,
     - no stale fallback.
   - Do not add bulky raw Tcl dumps, full Java payload dumps, or massive debug logs by default.

6. Preserve valid downstream branch evidence.
   - `ordered_nets`, `net_source_pins`, `net_sink_pins`, `first_data_source_pin`, and `capture_data_pin` may still appear in:
     - RapidWright branch extraction output,
     - candidate path-group evidence,
     - RapidWright mapping/enrichment payloads,
     - route repair/recipe evidence,
     - contest-clock measurement records.
   - These are not automatically stale. Remove only old Vivado seed-pool branch ownership and compatibility.

## Verification

Run focused static proof after edits:

```powershell
rg -n "fpl26_feature_branch_extraction_for_path|fpl26_feature_branch_records_for_path|fpl26_feature_branch_net_for_pair|fpl26_feature_net_name_candidates_for_pin|fpl26_feature_common_net_names|fpl26_feature_reset_net_name_cache|get_nets -segments|evidence_limit_branch_records|branch_extraction_source=Vivado%20timing%20path%20adjacent%20pin%20pairs" tcl src tools\benchmark tests -g "*.tcl" -g "*.py" -g "*.java"
```

Expected result:

- No production or benchmark path should reference old Vivado branch extraction.
- No tests should assert the old implementation.
- If a hit remains, it must be clearly outside production path-group seed-pool logic and explained in the final response.

Run focused Python checks for touched areas, for example:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_vivado_timing_seed_pool.py tests\unit\test_path_group_branch_extraction.py tests\unit\test_path_group_anchor_resolution.py tests\unit\test_rw_worker_client.py tests\unit\test_worker_feature_source.py -q
```

Adjust the focused test list to match files touched. If the cleanup touches shared behavior, broaden the test run appropriately rather than leaving risk untested.

Compile the Java worker with the repository's existing build command. If the exact command is not obvious, inspect local build files or docs instead of guessing.

Run the production feature-only benchmark on `amd_mini-isp_2025.1` outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter amd_mini-isp_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker always --diagnostics-profile debug --records tools\benchmark\outputs\feature_extraction_chunk5_amd_mini_records.json --summary tools\benchmark\outputs\feature_extraction_chunk5_amd_mini_summary.md
```

Then run the production feature-only benchmark on `boom_soc_2025.1` outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter boom_soc_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker always --diagnostics-profile debug --records tools\benchmark\outputs\feature_extraction_chunk5_boom_soc_records.json --summary tools\benchmark\outputs\feature_extraction_chunk5_boom_soc_summary.md
```

If `boom_soc_2025.1` is unavailable, report that as an environment blocker. Do not substitute another DCP and claim final stress proof.

Inspect, do not merely run:

- Aggregate records JSON.
- Markdown summary.
- Per-scenario artifacts.
- `path_group_seed_pool_export.json`.
- `path_group_branch_extraction.json`.
- generated path-group Tcl/resolution evidence.
- `final_feature_matrix.json`.
- `final_feature_extraction.json`.

Success means:

- `amd_mini-isp_2025.1` and `boom_soc_2025.1` feature-only benchmarks succeed through `tools/benchmark` with `runtime=loop` and `planner=null`.
- `boom_soc_2025.1` no longer times out at seed-pool creation.
- Seed pool artifact has minimal Vivado fields and no old Vivado branch extraction metadata.
- Branch extraction artifact has RapidWright-derived branch evidence.
- Unresolved branch counts and reasons are explicit.
- Path groups are created.
- Covered/uncovered seed path IDs are present where current artifacts expose them.
- Generated Tcl resolves.
- Final feature artifacts are non-empty.
- Benchmark logs/artifacts do not show raw Tcl dumps, raw Java payload dumps, or new bulky debug output in production mode.
- No benchmark proof relies on `tools/feature_extraction/feature_extraction_benchmark.py`.

Finally verify the diff:

```powershell
git diff --name-only
```

The diff should contain only path-group seed/branch extraction cleanup files, focused Java worker files if needed, focused tests, and narrow benchmark updates required by this prompt. It must not include generated benchmark outputs, DCPs, scratch checkpoints, Java build output, tmp diagnostic outputs, unrelated runtime code, or unrelated docs.

## Handling Failing Tests Or Benchmarks

Do not delete failing tests, checks, benchmark validations, or artifact assertions merely to make the run pass.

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

Benchmark failures must be investigated. If Vivado, RapidWright, Java, or a DCP is unavailable, report the environment blocker and do not claim proof. If a benchmark runs but path groups are missing, generated Tcl does not resolve, final feature artifacts are empty, branch evidence is degenerate, or boom_soc still times out in seed-pool creation, treat that as a blocker.

## Completion Criteria

Finish only after:

- old Vivado branch-resolution Tcl procedures and seed-pool branch diagnostics are removed or proven absent from production path-group seed-pool logic,
- Python seed-pool compatibility for old Vivado branch fields is removed or narrowed to non-seed-pool contracts with a clear explanation,
- tests no longer protect old Vivado branch-resolution implementation details,
- benchmark checks no longer expect old branch fields in `path_group_seed_pool_export.json`,
- `rg` static proof shows no production/benchmark caller of old detailed Vivado branch extraction,
- focused Python tests pass or any environment blocker is clearly reported,
- Java worker compiles,
- `tools/benchmark` feature-only succeeds on `amd_mini-isp_2025.1` outside the sandbox, or an environment blocker is clearly reported,
- `tools/benchmark` feature-only succeeds on `boom_soc_2025.1` outside the sandbox, or an environment blocker is clearly reported,
- benchmark outputs have been inspected and show real path groups, explicit RapidWright branch evidence, generated Tcl resolution, and non-empty final feature artifacts,
- boom_soc no longer times out at seed-pool creation,
- no generated artifacts are included in the final diff,
- changes are limited to files necessary for this prompt,
- external API/tool behavior used by the implementation has been verified from local code or authoritative documentation,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what benchmark artifacts were inspected, what sources/docs were used, what output differences from baseline remain, and whether anything is intentionally deferred.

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