Prompt 4

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Chunk 4, "Production Path Switch", from `docs/feature_extraction/implementation_plan.md`.

Make the production feature extraction path use:

```text
Vivado:
  get_timing_paths
  get path timing properties
  get ordered_pins only

Python:
  package minimal seed paths

RapidWright Java:
  derive ordered_cells
  derive net/source/sink branch records
  resolve PIPs/nodes
  return branch extraction report

Python:
  build anchors and path groups using the same overlap logic
```

This prompt must switch production away from Vivado branch-pair scanning for path-group seed creation. It must not delete the old Tcl procedures wholesale yet; full stale-code deletion is Chunk 5.

## Required Reading

Read these first:

- `AGENTS.md`
  - Repository rules, runtime invariants, Java/RapidWright expectations, benchmark expectations, generated-artifact policy, and the requirement to request real Vivado/RapidWright benchmark runs outside the sandbox.
- `docs/feature_extraction/implementation_plan.md`
  - Use only Chunk 4 as the implementation boundary. Chunk 5 deletion/stress verification is out of scope.
- `docs/feature_extraction/context.md`
  - Focus on target ownership, minimal Vivado seed export, RapidWright branch derivation, stale-code policy, benchmark impact, caveats, and Chunk 4 proof requirements.
- `docs/feature_extraction/prompts/prompt_1_baseline_and_parity_fixtures.md`, if present
  - Use only to understand baseline comparison requirements.
- `docs/feature_extraction/prompts/prompt_2_minimal_vivado_seed_export.md`, if present
  - Use only for minimal Vivado seed record details and ordered-cell parity expectations.
- `docs/feature_extraction/prompts/prompt_3_rapidwright_branch_resolver_prototype.md`, if present
  - Use only for the prototype RapidWright branch resolver design and parity findings.

Then inspect only the implementation files needed for this production switch:

- `tcl/feature_extraction.tcl`
  - Update production seed-pool export to emit minimal path records only. The old branch-heavy helpers may remain for Chunk 5 deletion, but production seed-pool export must not call them.
- `src/fpl26_agent/features/vivado_timing.py`
  - Current seed-pool model/parser and current shared timing-path record shape. Be careful: contest-clock measurement or other timing exports may still require full timing path branch fields. Split seed-pool types if needed instead of breaking unrelated timing contracts.
- `src/fpl26_agent/features/extraction.py`
  - Production feature extraction flow: seed-pool export, RapidWright branch extraction, anchor candidate construction, path-group clustering, generated Tcl resolution, artifact writing.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Change production payload construction from old Vivado-provided `ordered_nets` / `net_source_pins` / `net_sink_pins` segments to `ordered_pins` seed paths.
- `src/fpl26_agent/features/path_groups/anchor_candidates.py`
  - Update downstream anchor/emit-through logic to read branch fields from the RapidWright branch report or a derived grouping view, not from Vivado seed records.
- `src/fpl26_agent/features/path_groups/anchor_resolution.py`
  - Verify path grouping still compares branch anchors and emit-through membership with the new data ownership.
- `java/rw_worker/src/main/java/com/fpl26/rw/SeedPathBranchResolver.java`
  - Prototype resolver from Chunk 3. Promote or adapt it for production use.
- `java/rw_worker/src/main/java/com/fpl26/rw/PathGroupBranchExtractionService.java`
  - Make the production `extract_path_group_seed_branches` RPC call the resolver before route walking.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Keep the production RPC method name stable unless there is a strong reason to change it.
- Focused tests for Vivado timing parser, path-group branch extraction, anchor candidates/resolution, worker source, worker client, benchmark runtime bridge, and feature extraction artifacts.
- `tools/benchmark/runtime_bridge.py`, `tools/benchmark/tool_tracing.py`, and `tools/benchmark/README.md` only if their production feature-extraction artifact checks or summaries assume old seed-pool branch fields.

Use `rg` to locate exact local names before editing. Do not inspect or edit DCP loading, runtime loop authority, actions, recipes, promotion, equivalence, planner behavior, broad benchmark internals, or unrelated Java edit services unless a narrow compile or contract dependency requires it.

## External Documentation

Internet usage is allowed whenever useful. If you rely on RapidWright APIs, Vivado Tcl object behavior, JSON schema behavior, Java worker protocol behavior, or benchmark CLI behavior, verify exact usage from local code, local API references, official documentation, upstream source, vendor docs, or another authoritative source rather than memory.

Relevant facts to verify if you touch this logic:

- Vivado `get_timing_paths` returns timing path objects and remains the timing/signoff oracle.
- Vivado timing path properties needed by the minimal seed export are `SLACK`, `REQUIREMENT`, `DATAPATH_DELAY`, `DATAPATH_NET_DELAY`, `DATAPATH_LOGIC_DELAY`, `LOGIC_LEVELS`, `GROUP`, `STARTPOINT_PIN`, and `ENDPOINT_PIN`.
- `get_pins -of_objects $path` is still the source of ordered logical datapath pins.
- RapidWright `Design.getCell(...)`, `Cell.getSitePinFromLogicalPin(...)`, `Cell.getPhysicalPinMapping(...)`, `Cell.getSiteWireNameFromLogicalPin(...)`, `Cell.getAllCorrespondingSitePinNames(...)`, `SitePinInst.getNet()`, `Net.getPins()`, `Net.getSource()`, `Net.getSinkPins()`, and `Net.getPIPs()` are the physical DCP APIs used for branch derivation.

Do not replace Vivado timing-path selection with RapidWright.

## Context To Preserve

The current expensive path is the old Vivado detailed timing-path extraction. On `boom_soc_2025.1`, previous diagnostics showed:

```text
open_checkpoint:                  97.079 s
get_timing_paths_only:             68.066 s
full detailed path record emit:   330.608 s
total split diagnostic:           500.025 s
```

A minimal Vivado diagnostic that kept only timing-path selection, required timing properties, and ordered pins showed:

```text
open_checkpoint:                 100.021 s
get_timing_paths_only:            63.097 s
minimal path record emit:          7.203 s
total minimal diagnostic:        178.812 s
```

The minimal diagnostic still emitted 500 path records and 28,158 ordered pins. The measured detail-phase speedup was about 45.9x. This prompt applies that ownership change to production path-group seed creation.

Vivado seed-pool records should now represent only timing-path identity and ordered pins:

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

These should no longer come from Vivado seed-pool records:

```text
ordered_cells from get_cells
ordered_nets
net_source_pins
net_sink_pins
first_data_source_pin
capture_data_pin
branch_extraction
evidence_limits.branch_records
optional clock context unless still proven necessary
```

RapidWright should derive:

```text
ordered_cells
ordered_nets
net_source_pins
net_sink_pins
first_data_source_pin
capture_data_pin
branch_extraction_* diagnostics
RapidWright PIP/node branch details
```

The current grouping algorithm is overlap-based. It compares uncovered seed paths by physical branch anchors and emit-through object membership. Therefore:

- Do not skip seed paths.
- Every selected failing seed path remains in the seed pool.
- Every seed path with branch records must participate in RapidWright branch extraction.
- The optimization is not to process fewer seed paths.
- The optimization is to process the same seed paths without asking Vivado to resolve branch nets/source/sink pins.
- Lazy hydrating only representative paths is not valid for the current grouping algorithm.

## Scope

This prompt is responsible for:

- Updating production path-group seed-pool Tcl export to emit minimal records.
- Updating Python seed-pool model/parser/artifact output to match minimal Vivado seed records.
- Updating production branch extraction payloads to send `ordered_pins` to RapidWright.
- Updating `PathGroupBranchExtractionService` to call `SeedPathBranchResolver` and then reuse route-walk/report logic.
- Updating downstream anchor/path-group code so branch fields come from RapidWright branch extraction output or a derived grouping evidence view, not from Vivado seed records.
- Updating focused tests so they protect current provider/path-group behavior rather than old Vivado branch-field ownership.
- Updating `tools/benchmark` only where it expects old seed-pool debug fields, while keeping benchmark control flow through production runtime/FeatureProvider.
- Proving feature-only `tools/benchmark` succeeds on `amd_mini-isp_2025.1` through the real production path.

This prompt is intentionally out of scope for:

- Full deletion of old Tcl helper procedures such as `fpl26_feature_branch_extraction_for_path`, `fpl26_feature_branch_records_for_path`, `fpl26_feature_branch_net_for_pair`, `fpl26_feature_net_name_candidates_for_pin`, `fpl26_feature_common_net_names`, and `fpl26_feature_reset_net_name_cache`. That is Chunk 5.
- Stress verification on `boom_soc_2025.1`. That is Chunk 5, though you may run it if needed for confidence.
- Changing path-group clustering semantics.
- Reducing seed-pool size or skipping non-representative seed paths.
- Replacing Vivado `get_timing_paths` with RapidWright.
- Changing DCP loading, checkpoint lifecycle, runtime loop authority, actions, recipes, promotion, equivalence, planner behavior, or contest-clock measurement semantics.
- Keeping a legacy detailed Vivado extraction fallback in production.

Important caveat: `VivadoCriticalPathRecord` may currently be used outside path-group seed-pool extraction, including measurement or contest-clock-related paths that still require nets/source/sink fields. Do not break those contracts casually. If needed, introduce a separate minimal seed-pool path record type while preserving unrelated timing record behavior.

## Implementation Guidance

1. Update the Tcl seed-pool export.
   - In `tcl/feature_extraction.tcl`, make `fpl26_export_path_group_seed_pool` emit minimal timing path records.
   - Keep the same timing query:

     ```text
     get_timing_paths
       -setup
       -group <target clock>
       -max_paths <seed_pool_size>
       -nworst <seed_pool_nworst>
       -unique_pins
       -sort_by slack
       -slack_lesser_than 0.0
       -no_report_unconstrained
     ```

   - For each path, emit only timing scalar fields and `ordered_pins`.
   - Use direct `get_property` calls for required properties.
   - Compute `net_delay_percent` and `logic_delay_percent` from `DATAPATH_NET_DELAY`, `DATAPATH_LOGIC_DELAY`, and `DATAPATH_DELAY`.
   - Do not call `get_cells`, `get_nets`, `get_nets -segments`, branch-pair scanning, or old branch extraction helpers from the production seed-pool export path.
   - Keep old helpers in the file only if needed for non-seed-pool code until Chunk 5.

2. Update Python seed-pool parsing and artifacts.
   - Update `src/fpl26_agent/features/vivado_timing.py` so path-group seed-pool parsing accepts minimal records.
   - Remove production seed-pool dependence on:
     - `ordered_nets`,
     - `net_source_pins`,
     - `net_sink_pins`,
     - `first_data_source_pin`,
     - `capture_data_pin`,
     - per-path Vivado `branch_extraction`,
     - `evidence_limits.branch_records`.
   - Preserve query metadata and required artifact names such as `path_group_seed_pool_export.json`.
   - Preserve slack sorting, failing-path checks, limits, path rank validation, and deterministic output.
   - If the shared `VivadoCriticalPathRecord` cannot be safely minimized because other code still needs full records, split the type or parser path instead of weakening unrelated measurement contracts.

3. Update branch extraction payload ownership.
   - In `src/fpl26_agent/features/path_group_branch_extraction.py`, build request payloads from minimal seed paths:

     ```json
     {
       "path_id": "seed_path_0001",
       "path_rank": 1,
       "slack_ns": -19.162,
       "timing_startpoint_pin": ".../C",
       "timing_endpoint_pin": ".../D",
       "ordered_pins": [".../Q", ".../I1", ".../O", ".../D"]
     }
     ```

   - Keep the public worker method name `extract_path_group_seed_branches` unless there is a compelling reason to change it.
   - Update validators so the request no longer requires old Vivado `segments` as input.
   - Preserve response schema `rapidwright_path_group_branch_extraction_v1` unless the implementation proves a version bump is necessary.
   - If `requested_segment_count` cannot be known until Java derives branches, either:
     - move that count to the Java response while keeping `requested_seed_path_count` in the request, or
     - define a deterministic requested-adjacent/inter-cell count that Java validates.
   - Keep error handling strict: malformed seed paths should fail clearly; unresolved physical branches should become deterministic unresolved evidence, not a fallback to old Tcl.

4. Update Java production service.
   - In `PathGroupBranchExtractionService`, parse ordered-pin seed paths.
   - Call `SeedPathBranchResolver` before route walking.
   - Reuse existing route-walk/cache/report logic for resolved derived segments.
   - Preserve deterministic segment ordering by path rank/path ID/segment index.
   - Keep unresolved reasons explicit and stable.
   - Do not keep a diagnostic-only or legacy branch resolver path in production.

5. Update downstream path-group logic.
   - `build_branch_anchor_candidates(...)` currently looks up seed paths and uses branch segment fields plus seed-path ordered objects for emit-through candidates.
   - After this switch, Vivado seed paths will not contain `ordered_nets` or `ordered_cells`.
   - Update the logic so:
     - ordered cells are derived from `ordered_pins`,
     - segment net/source/sink data comes from `path_group_branch_extraction.json`,
     - emit-through candidates still include legal pins, nets, and cells when available,
     - generated Tcl resolution remains the proof that emitted objects are usable in Vivado.
   - If a derived grouping evidence view is simpler, build it explicitly and keep it compact. Do not write old Vivado branch fields back into the seed-pool artifact just to satisfy old callers.

6. Update tests honestly.
   - Rewrite tests that assert old seed-pool branch fields so they assert current ownership:
     - Vivado seed pool has minimal timing/ordered-pin facts.
     - RapidWright branch report has branch net/source/sink/PIP/node evidence.
     - Anchor creation and generated Tcl resolution still work.
   - Keep tests that protect unrelated timing/measurement contracts.
   - Delete tests only if they protect the old Vivado branch-field ownership and replacement coverage exists.

7. Update benchmark only where needed.
   - `tools/benchmark` should continue to run through production runtime/FeatureProvider and must not call tmp scripts.
   - If benchmark summaries or validators expect old fields in `path_group_seed_pool_export.json`, update them to read branch evidence from `path_group_branch_extraction.json` or final candidate-group evidence.
   - Keep checks for:
     - path group count,
     - covered/uncovered seed IDs,
     - generated Tcl resolution status,
     - unresolved RapidWright branch counts,
     - `final_feature_matrix.json`,
     - `final_feature_extraction.json`,
     - no Java exceptions,
     - no stale fallback.

## Verification

Run focused static checks while editing:

```powershell
rg -n "fpl26_feature_branch_extraction_for_path|fpl26_feature_branch_records_for_path|fpl26_feature_branch_net_for_pair|get_nets -segments|get_cells -quiet -of_objects" tcl\feature_extraction.tcl src\fpl26_agent\features tools\benchmark -g "*.tcl" -g "*.py"
```

For Chunk 4, old Tcl helper definitions may still exist, but production seed-pool export and production Python feature extraction must not call them.

Run focused Python checks for touched areas, such as:

```powershell
python -m compileall -q src\fpl26_agent tools\benchmark
python -m pytest tests\unit\test_vivado_timing_seed_pool.py tests\unit\test_path_group_branch_extraction.py tests\unit\test_path_group_anchor_resolution.py tests\unit\test_rw_worker_client.py tests\unit\test_worker_feature_source.py -q
```

Adjust the exact focused test list to match files touched. Do not run unrelated broad suites just to discover the prompt boundary.

Compile the Java worker with the repository's existing build command. If the exact command is not obvious, inspect local build files or docs instead of guessing.

Run the production feature-only benchmark on `amd_mini-isp_2025.1` outside the sandbox:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner null --filter amd_mini-isp_2025.1 --scenarios feature_extraction --max-dcps 1 --max-iterations 0 --compile-worker always --diagnostics-profile debug --records tools\benchmark\outputs\feature_extraction_chunk4_amd_mini_records.json --summary tools\benchmark\outputs\feature_extraction_chunk4_amd_mini_summary.md
```

Inspect the generated records, summary, and artifacts. Success means:

- The benchmark uses `tools/benchmark`, `runtime=loop`, `planner=null`, and `feature_extraction`.
- No benchmark code calls tmp scripts.
- `path_group_seed_pool_export.json` has minimal Vivado fields and does not contain old Vivado branch fields.
- `path_group_branch_extraction.json` contains RapidWright-derived branch evidence with explicit resolved/unresolved counts.
- Path groups are created.
- Candidate group count matches the Chunk 1 baseline, or differences are explained by documented RapidWright/Vivado name-source differences.
- Generated Vivado path group names match the baseline, or differences are explained and generated Tcl resolves.
- Covered seed path IDs match the baseline, or differences are explained with artifact evidence.
- `final_feature_matrix.json` and `final_feature_extraction.json` exist and validate.
- There are no Java exceptions.
- There is no silent fallback to old detailed Vivado branch extraction.

Static proof after edits:

```powershell
rg -n "ordered_nets|net_source_pins|net_sink_pins|branch_extraction" src\fpl26_agent\features\vivado_timing.py tools\benchmark -g "*.py"
rg -n "get_cells -quiet -of_objects|get_nets -segments|fpl26_feature_branch_extraction_for_path" tcl\feature_extraction.tcl
```

Review hits carefully. Some hits may remain valid for non-seed-pool code or old helper definitions pending Chunk 5. Production seed-pool export must not emit old branch fields.

Finally verify the diff:

```powershell
git diff --name-only
```

The diff should contain only production path-group seed/branch extraction files, focused Java worker files, focused tests, and narrow benchmark updates required by the new production artifact ownership. It must not include generated benchmark outputs, DCPs, scratch checkpoints, Java build output, tmp diagnostic outputs, or unrelated files.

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

Benchmark failures must be investigated. If Vivado, RapidWright, Java, or the DCP is unavailable, report the environment blocker and do not claim proof. If the benchmark runs but path groups are missing, generated Tcl does not resolve, final feature artifacts are empty, or branch evidence is degenerate, treat that as a blocker.

## Completion Criteria

Finish only after:

- production path-group seed-pool export emits minimal Vivado records,
- production branch extraction payloads send ordered-pin seed paths to RapidWright,
- `PathGroupBranchExtractionService` uses `SeedPathBranchResolver` for production branch derivation,
- downstream Python reads branch fields from RapidWright branch evidence rather than Vivado seed records,
- path-group creation still produces generated groups through the production path,
- focused Python tests pass or any environment blocker is clearly reported,
- Java worker compiles,
- the `tools/benchmark` feature-only run on `amd_mini-isp_2025.1` passes outside the sandbox, or an environment blocker is clearly reported,
- benchmark records/artifacts have been inspected and compared to the Chunk 1 baseline,
- final feature matrix/extraction artifacts are present and non-empty,
- generated Tcl resolves,
- no production fallback to old detailed Vivado branch extraction remains,
- old helper deletion is explicitly deferred to Chunk 5 rather than partly performed without proof,
- changes are limited to files necessary for this prompt,
- external API/tool behavior used by the implementation has been verified from local code or authoritative documentation,
- no generated artifacts are included in the final diff,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what benchmark artifacts were inspected, what sources/docs were used, what output differences from baseline were observed, and what remains intentionally deferred to Chunk 5.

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