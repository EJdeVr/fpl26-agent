Prompt 3

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement Chunk 3, "RapidWright Branch Resolver Prototype", from `docs/feature_extraction/implementation_plan.md`.

Prove, with a prototype RapidWright resolver and temporary diagnostics, that RapidWright can recreate the old Vivado branch triples from minimal seed records containing `ordered_pins`. Keep the production feature extraction path unchanged in this prompt.

The prototype must take minimal seed path records and emit:

- `ordered_nets`,
- `net_source_pins`,
- `net_sink_pins`,
- deterministic unresolved reasons,
- `first_data_source_pin`,
- `capture_data_pin`,
- and enough branch segment evidence to compare against the old Vivado detailed seed export.

This prompt is a proof step. It should not switch production `path_group_branch_extraction.py` to `ordered_pins` yet, and it should not delete old Vivado branch extraction logic yet.

## Required Reading

Read these first:

- `AGENTS.md`
  - Repository rules, Java/RapidWright expectations, benchmark expectations, generated-artifact policy, and the requirement to request real Vivado/RapidWright benchmark runs outside the sandbox.
- `docs/feature_extraction/implementation_plan.md`
  - Use only Chunk 3 as the implementation boundary. Chunks 4 and 5 are out of scope.
- `docs/feature_extraction/context.md`
  - Focus on what moves to RapidWright, current overlap algorithm constraints, Java class placement, reusable code, caveats, and Chunk 3 proof requirements.
- `docs/feature_extraction/prompts/prompt_1_baseline_and_parity_fixtures.md`, if present
  - Use only to understand the expected baseline artifact evidence from `tools/benchmark`.
- `docs/feature_extraction/prompts/prompt_2_minimal_vivado_seed_export.md`, if present
  - Use only to understand the minimal Vivado seed record and ordered-cell parity proof.

Then inspect only the implementation files needed for this prototype:

- `java/rw_worker/src/main/java/com/fpl26/rw/PathGroupBranchExtractionService.java`
  - Current `extract_path_group_seed_branches` implementation, existing segment request/report schema, route walk, unresolved reasons, cache metrics, `sitePinFromVivadoPinOnNet(...)`, pin mapping helpers, `RoutedNetGraph`, and `BranchWalk`.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupMapper.java`
  - Existing logical pin to `SitePinInst` mapping patterns using `Cell.getSitePinFromLogicalPin(...)`, `Cell.getPhysicalPinMapping(...)`, `Cell.getSiteWireNameFromLogicalPin(...)`, and related fallbacks.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
  - Current worker RPC registration. Add only a narrow diagnostic/prototype method if needed.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Current Python client request pattern for worker methods. Add only a narrow diagnostic helper if needed.
- `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Current production payload/report schema and old branch triple shape. Use this as the comparison contract; do not switch production payload ownership yet.
- `src/fpl26_agent/features/vivado_timing.py`
  - Current old detailed seed-pool fields, including `ordered_nets`, `net_source_pins`, `net_sink_pins`, `first_data_source_pin`, `capture_data_pin`, and per-path `branch_extraction`.
- `tools/feature_extraction/tmp/`
  - Existing temporary diagnostics from Chunks 1-2. Reuse generated minimal seed records and detailed baseline artifacts where possible.
- `tools/benchmark/run_recipe_portfolio_benchmark.py` and `tools/benchmark/README.md`
  - Only if you need to regenerate the small `amd_mini-isp_2025.1` production baseline artifacts.

Use `rg` to locate exact local names before editing. Keep the context set small. Do not inspect or edit DCP loading, runtime loop, action, recipe, promotion, equivalence, planner, or unrelated benchmark internals.

## External Documentation

Internet usage is allowed whenever useful. If you rely on RapidWright APIs, verify them from local code, local API references, official RapidWright Javadocs, upstream source, or vendor documentation rather than memory.

Relevant RapidWright API facts to verify before implementation:

- `Design.getCell(String)` retrieves a cell by hierarchical name, or null when absent.
- `Cell.getSitePinFromLogicalPin(String, List<String>)`, `Cell.getPhysicalPinMapping(String)`, `Cell.getSiteWireNameFromLogicalPin(String)`, `Cell.getSiteWireNameFromPhysicalPin(String)`, and `Cell.getAllCorrespondingSitePinNames(String)` can be used to map Vivado logical pins to site pins.
- `SitePinInst.getNet()`, `SitePinInst.isOutPin()`, `SitePinInst.getConnectedNode()`, `SitePinInst.getSiteInst()`, `SitePinInst.getTile()`, and `SitePinInst.getSitePinName()` expose physical pin/net/node facts.
- `Net.getPins()`, `Net.getSource()`, `Net.getSinkPins()`, `Net.getPIPs()`, `Net.getFanOut()`, and `Net.getName()` expose the physical routed net resources.

Do not assume RapidWright net names always match Vivado `get_nets -segments` names. Treat name differences as a comparison result that must be classified.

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

This prompt proves the RapidWright Java part in prototype form.

Vivado still owns:

- `get_timing_paths`,
- timing scalar properties,
- timing start/end pins,
- and `ordered_pins`.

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

The previous idea of lazy hydrating only representative paths is not valid for the current grouping algorithm.

## Scope

This prompt is responsible for:

- Adding a clean Java prototype resolver, likely `SeedPathBranchResolver.java`.
- Reusing existing RapidWright pin mapping and route-walk code as much as practical.
- Adding a temporary diagnostic/RPC path or tmp script that takes minimal seed path records and emits RapidWright-derived branch triples.
- Comparing RapidWright-derived triples against old Vivado `ordered_nets`, `net_source_pins`, and `net_sink_pins` on `amd_mini-isp_2025.1`.
- Proving deterministic unresolved reasons and a low unresolved rate.
- Proving enough branch records are emitted for every seed path that contributes to path-group creation.

This prompt is intentionally out of scope for:

- Switching production `build_path_group_branch_extraction_payload(...)` from old Vivado branch triples to `ordered_pins`.
- Changing the production `extract_path_group_seed_branches` request schema used by runtime feature extraction.
- Changing `tcl/feature_extraction.tcl` production export.
- Removing old Vivado branch extraction Tcl.
- Updating benchmark validators for future removed seed-pool fields.
- Changing path-group grouping semantics, DCP loading, checkpoint lifecycle, runtime loop, actions, recipes, promotion, equivalence, or planner behavior.

If you add a diagnostic worker method, name it clearly as a prototype/diagnostic path and keep it separate from the production `extract_path_group_seed_branches` method. It may be absorbed or removed in later chunks, but it must not become a fallback path.

## Implementation Guidance

1. Rebuild the input data.
   - Use the Chunk 2 minimal seed records for `amd_mini-isp_2025.1` when available.
   - Use the Chunk 1 old detailed seed-pool artifact for comparison, especially old:
     - `ordered_nets`,
     - `net_source_pins`,
     - `net_sink_pins`,
     - `first_data_source_pin`,
     - `capture_data_pin`.
   - If those artifacts are unavailable, regenerate them with the small benchmark/diagnostic commands from Prompts 1 and 2 outside the sandbox.

2. Add `SeedPathBranchResolver.java`.
   - Place it under `java/rw_worker/src/main/java/com/fpl26/rw/`.
   - Keep it focused on deriving branch records from ordered Vivado timing pins.
   - It should own:
     - adjacent pin-pair scanning,
     - same-cell logical arc skips,
     - logical Vivado pin parsing,
     - logical pin to RapidWright `SitePinInst` mapping,
     - source/sink orientation,
     - net/source/sink branch record derivation,
     - deterministic unresolved/ambiguous reason generation.
   - It should not own route walking if existing `PathGroupBranchExtractionService` code can be reused cleanly.

3. Resolver input shape.
   - Use a minimal seed-path input shape like:

     ```json
     {
       "seed_paths": [
         {
           "path_id": "seed_path_0001",
           "path_rank": 1,
           "slack_ns": -19.162,
           "timing_startpoint_pin": ".../C",
           "timing_endpoint_pin": ".../D",
           "ordered_pins": [".../Q", ".../I1", ".../O", ".../D"]
         }
       ]
     }
     ```

   - Validate path IDs, positive ranks, finite slack, and non-empty ordered pins.
   - Derive `ordered_cells` by splitting each pin at the last slash and preserving first occurrence order.

4. Resolver behavior.
   - Iterate adjacent ordered pin pairs.
   - Skip same-cell logical arcs.
   - For inter-cell pairs, map both logical pins to `SitePinInst`.
   - Determine source/sink using physical pin direction and net source/sink relation:
     - prefer an out pin on a net as source,
     - prefer an in pin on the same net as sink,
     - require a shared physical `Net` when claiming a resolved branch.
   - Use `SitePinInst.getNet()` and `Net.getPins()` to establish the shared/routed net.
   - Use `Net.getName()` as the derived net name, while recording comparison evidence when it differs from old Vivado segment names.
   - Use existing route-walk logic from `PathGroupBranchExtractionService` to resolve PIPs/nodes when possible.
   - Emit stable unresolved reasons for cases such as:
     - invalid or top-level/pseudo pin name,
     - cell not found,
     - cell unplaced,
     - logical pin mapping not found,
     - no shared net,
     - ambiguous shared net,
     - source pin unresolved,
     - sink pin unresolved,
     - site-internal-only/no routed PIPs,
     - disconnected route,
     - budget limited,
     - unsupported route shape.

5. Reuse existing code cleanly.
   - Prefer extracting small package-private helpers from `PathGroupBranchExtractionService` only if that avoids copy-pasting large blocks.
   - Reuse or share pin mapping patterns from `CandidateGroupMapper`, `PathGroupBranchExtractionService`, and related Java code.
   - Reuse `RoutedNetGraph` / `BranchWalk` style logic instead of creating a second unrelated route walker.
   - Add a small helper such as `RapidWrightPinResolver.java` only if it clearly reduces duplication. Do not add a broad cache or abstraction unless needed for this proof.

6. Diagnostic interface.
   - Add either:
     - a narrow diagnostic worker method, for example `diagnose_seed_path_branch_resolution`, plus a Python tmp script that calls it through `RwWorkerClient`, or
     - a tmp diagnostic path that compiles/runs the Java resolver against the loaded DCP without changing production feature extraction.
   - The diagnostic output should include:
     - requested seed path count,
     - requested adjacent/inter-cell pair count,
     - resolved branch count,
     - unresolved branch count,
     - unresolved reason summary,
     - per-path derived `ordered_nets`,
     - per-path derived `net_source_pins`,
     - per-path derived `net_sink_pins`,
     - per-path `first_data_source_pin`,
     - per-path `capture_data_pin`,
     - route PIP/node evidence when route walking succeeds.
   - Keep output compact; do not dump full worker payloads or huge route reports by default.

7. Parity comparison.
   - Create or extend a tmp script under `tools/feature_extraction/tmp/` to compare:
     - old Vivado branch triples from the detailed seed-pool export,
     - RapidWright-derived branch triples from the prototype.
   - Match by path rank/path ID and segment index where possible.
   - Per path, compare:
     - branch record count,
     - net names,
     - source pin names,
     - sink pin names,
     - first/capture data pins.
   - Classify differences:
     - exact match,
     - RapidWright physical net name differs from Vivado segment name,
     - equivalent source/sink but different net naming,
     - site-internal branch,
     - unresolved logical pin mapping,
     - unresolved shared net,
     - ambiguous mapping,
     - route unavailable/no PIPs,
     - real semantic mismatch.
   - Fail on widespread unclassified mismatches.
   - Treat net-name differences as acceptable only if they are classified and downstream generated Tcl resolution can be proven or the required normalization is documented for Chunk 4.

## Verification

Run focused compile checks after Java/Python edits:

```powershell
python -m py_compile tools\feature_extraction\tmp\YOUR_DIAGNOSTIC_SCRIPT.py
```

Compile the Java worker with the repository's existing build command. If the exact command is not obvious, inspect local build files or existing docs instead of guessing.

Run the RapidWright branch resolver diagnostic on `amd_mini-isp_2025.1` outside the sandbox because it requires Vivado/RapidWright/Java and a real DCP:

```powershell
python tools\feature_extraction\tmp\YOUR_DIAGNOSTIC_SCRIPT.py --dcp ..\fpl26-benchmarks\Input\fpl26_contest_benchmarks\amd_mini-isp_2025.1.dcp --target-clock clk_fpl26contest --timeout-sec 1800
```

If the script consumes existing Chunk 1/2 artifacts rather than opening Vivado itself, still run any worker/DCP load step outside the sandbox.

Inspect the generated diagnostic summary and comparison artifacts. Success means:

- The prototype consumes minimal seed records with `ordered_pins`.
- It does not call old Vivado branch extraction as a fallback.
- It emits derived branch triples for the same seed paths.
- Per path, net/source/sink counts match old Vivado output or differences are explainable.
- Source/sink pin names match where resolvable.
- Unresolved reasons are deterministic and summarized.
- The unresolved rate is low enough that path-group creation would still have meaningful branch overlap evidence.
- Every seed path that contributes to path-group creation has enough branch evidence or explicit unresolved evidence.
- If RapidWright net names differ from old Vivado segment names, the mismatch is classified and the exact normalization or downstream Tcl-resolution proof needed for Chunk 4 is documented.

Run focused static proof that production has not switched yet:

```powershell
rg -n "ordered_pins|segments|ordered_nets|net_source_pins|net_sink_pins" src\fpl26_agent\features\path_group_branch_extraction.py java\rw_worker\src\main\java\com\fpl26\rw\PathGroupBranchExtractionService.java
```

The production `build_path_group_branch_extraction_payload(...)` should still use old Vivado branch triples in this prompt. The new ordered-pin resolver should be reachable only through the diagnostic/prototype path.

Finally verify the diff:

```powershell
git diff --name-only
```

The diff should contain only the Java resolver/prototype plumbing, a tmp diagnostic/parity script, and minimal Python client support if needed. It must not include production feature extraction flow changes, generated benchmark outputs, DCPs, scratch checkpoints, Java build output, or unrelated files.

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

Benchmark or diagnostic failures must be investigated. If Vivado, RapidWright, Java, or the DCP is unavailable, report the environment blocker and do not claim proof. If RapidWright cannot resolve enough branch triples to support overlap grouping, stop and report the prototype as blocked rather than weakening the comparison.

## Completion Criteria

Finish only after:

- `SeedPathBranchResolver.java` or an equivalently focused Java prototype exists,
- the prototype derives branch triples from minimal `ordered_pins`,
- any diagnostic worker/Python plumbing is narrow and not wired into production feature extraction,
- Java compiles,
- any tmp Python diagnostic script is syntactically valid,
- the diagnostic has run on `amd_mini-isp_2025.1` outside the sandbox, or a clear environment blocker is reported,
- generated summaries/artifacts have been inspected,
- old Vivado branch triples have been compared to RapidWright-derived triples,
- same or explainable net counts are proven per path,
- source/sink pin names match where resolvable,
- unresolved reasons are deterministic and low-rate,
- no stale fallback to Vivado branch extraction exists in the prototype,
- any RapidWright/Vivado net-name differences are classified and the required Chunk 4 normalization/proof is documented,
- production feature extraction behavior has not changed,
- changes are limited to files necessary for this prompt,
- external API/tool behavior used by the implementation has been verified from local code or authoritative documentation,
- no generated artifacts are included in the final diff,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what sources/docs were used, what parity results were observed, and what remains intentionally deferred to later chunks.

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