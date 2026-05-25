Prompt 7

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Add RapidWright Mapping Bridge

Implement Prompt 7 from `docs/feature_extraction_reimplementation/implementation_plan.md`: add the RapidWright name/object lookup bridge for candidate path groups.

This seam depends on Prompts 0 through 6. If the production feature extraction contracts, benchmark shell, Vivado critical-path export, candidate group builder, Vivado selector validation, Vivado path-group validation, or minimal global context are missing, stop and report that the prerequisite prompts are incomplete. Do not create a parallel benchmark, schema family, or feature extraction path.

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite. Do not inspect broad test suites. Use focused compile checks and the feature extraction benchmark artifact as proof.

## What This Seam Is For

Vivado has already identified and validated timing-critical candidate path groups. This prompt connects those candidate groups to the loaded RapidWright `Design` so later prompts can safely compute placement geometry, route branches, fanout, route-pressure, and cross-group physical overlaps.

This prompt is the integration gate where most Vivado-to-RapidWright bugs surface. It must produce explicit, source-backed mapping results. Objects that cannot be resolved must be reported, not silently dropped.

After this seam:

- `RwWorkerClient.enrich_candidate_path_groups(...)` or an equivalent production client method exists.
- The Java worker has a new candidate-group enrichment service, named something like `CandidateGroupFeatureService`.
- The worker method can consume the current candidate snapshot or a bounded candidate-group lookup payload and resolve Vivado-exported names into RapidWright objects.
- The first output is mapping only, written by the benchmark as `rapidwright_mapping_report.json`.
- The benchmark runs real Vivado and RapidWright sessions through the repository's existing session methods.
- `rapidwright_mapping_report.json` reports resolved and unresolved pins, cells, nets, sites, tiles, routed nets, PIPs, and route object availability for each emitted candidate group.

Do not implement placement geometry, route branch detour features, fanout enrichment, blockers, congestion, route-pressure windows, branch splitting, cross-group context, derived evidence flags, LLM decision output, or physopt execution in this prompt.

Do not introduce runtime code or artifact names that contain `phase` wording. The benchmark may grow by implementation seam, but production code should be named by concepts such as candidate groups, mapping, and RapidWright enrichment.

## Relevant Context

From `context.md`, preserve these requirements:

- One target device and one target clock domain are assumed.
- Vivado owns timing truth and Vivado path-group semantics.
- RapidWright explains what Vivado-identified timing-critical objects physically look like.
- RapidWright must not decide what is critical.
- Candidate path groups are deterministic, bounded sets of setup paths in the target clock sharing an exact canonical selector.
- Candidate group IDs are stable hashes of canonical selector JSON and must not depend on rank.
- `generated_vivado_path_group_name` must equal `candidate_group_id`.
- The snapshot contains top-K first-class `candidate_path_groups` in current criticality order.
- Do not split the snapshot into `anchor_candidate_group` and `related_candidate_groups`.
- Do not compute all-vs-all cross-group context in this prompt.
- Do not emit root-cause labels, action recommendations, action scores, or legacy flat feature fields.
- Do not use the old RapidWright `congestion_score` semantics as Vivado congestion.

RapidWright's role in the final architecture includes:

- placement geometry: sites, tiles, bounding boxes, distances,
- route geometry: PIP count, routed nodes, route tiles, route bbox,
- detour metrics,
- fanout/load spread,
- post-route route-pressure proxy,
- cross-group physical overlap,
- hard-block endpoint mix and crossings,
- local site headroom.

This prompt implements only the lookup bridge needed before those features are computed. It should resolve objects and report availability, but it should not calculate geometry or scores.

The Vivado path export and candidate snapshot from earlier prompts should provide the raw names needed for lookup:

- ordered pins,
- ordered cells,
- ordered nets,
- branch source/sink pins,
- `timing_startpoint_pin`,
- `first_data_source_pin`,
- `timing_endpoint_pins`,
- optional `capture_data_pin`,
- optional `through_data_pins`.

Keep `timing_startpoint_pin` distinct from `first_data_source_pin`. The timing startpoint may describe timing context, while `first_data_source_pin` is the physical/data branch launch pin used later for RapidWright route geometry. Keep `timing_endpoint_pins` distinct from physical capture data pins if both exist.

The required debug mapping report from `context.md` starts with this per-group shape:

```json
{
  "candidate_group_id": "pg_...",
  "resolved": {
    "pins": 42,
    "cells": 18,
    "nets": 21
  },
  "unresolved": {
    "pins": [],
    "cells": [],
    "nets": []
  }
}
```

For this prompt, extend that basic shape enough to satisfy the implementation plan:

```json
{
  "schema_version": "rapidwright_mapping_report_v1",
  "source": "RapidWright routed DCP",
  "target_clock": "clk_fpl26contest",
  "checkpoint_identity": {
    "path": "...",
    "byte_count": 123,
    "sha256": "..."
  },
  "candidate_group_count": 5,
  "candidate_groups": [
    {
      "candidate_group_id": "pg_13af0e919c",
      "generated_vivado_path_group_name": "pg_13af0e919c",
      "input_object_counts": {
        "pins": 42,
        "cells": 18,
        "nets": 21
      },
      "resolved": {
        "pins": 39,
        "cells": 18,
        "nets": 20,
        "sites": 17,
        "tiles": 17,
        "routed_nets": 19,
        "pips": 184
      },
      "unresolved": {
        "pins": [
          {
            "name": "u_top/u0/example/I0",
            "reason": "cell_not_found"
          }
        ],
        "cells": [],
        "nets": [
          {
            "name": "u_top/u0/example_net",
            "reason": "net_not_found"
          }
        ]
      },
      "route_object_availability": {
        "nets_with_physical_net": 20,
        "nets_missing_physical_net": 1,
        "nets_with_pips": 19,
        "nets_without_pips": 1,
        "unique_route_tile_count": 73,
        "unique_route_pip_count": 184
      }
    }
  ],
  "summary": {
    "groups_with_unresolved_objects": 1,
    "total_unresolved_pins": 1,
    "total_unresolved_cells": 0,
    "total_unresolved_nets": 1
  }
}
```

The exact schema can differ if the existing Prompt 0 contracts already define it, but it must preserve this information level:

- per candidate group,
- resolved and unresolved counts,
- explicit unresolved object names with reasons,
- sites and tiles derived from resolved RapidWright objects,
- route object availability,
- no silent drops.

Do not dump a full netlist, all PIPs, all paths, or all high-fanout nets. Counts and small bounded diagnostic samples are enough for this seam. Full route-branch features come later.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: scoped edits, current architecture, and RapidWright/Vivado split.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: item 7 only.
- `docs/feature_extraction_reimplementation/context.md`: authority split, candidate selector fields, candidate snapshot shape, RapidWright lookup bridge section, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/prompt_03_add_candidate_selector_group_builder.md`: selector and candidate group ID contract.
- `docs/feature_extraction_reimplementation/prompts/prompt_04_add_vivado_selector_validation.md`: selector validation and candidate snapshot timing shape.
- `docs/feature_extraction_reimplementation/prompts/prompt_05_add_vivado_group_path_validation.md`: generated Vivado path group naming and selector Tcl fields.
- `src/fpl26_agent/sessions/rw_worker_client.py`: existing worker protocol, request validation style, checkpoint identity checks, and how to add a client method.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`: worker method dispatch.
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`: current loaded checkpoint identity validation and `Design` ownership.
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`: existing JSON parsing helpers.
- `java/rw_worker/src/main/java/com/fpl26/rw/FeatureService.java`: useful only to understand the old flat feature service and existing RapidWright lookup patterns. Do not reuse its flat output contract.
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`: useful for existing `Design.getCell`, `Design.getNet`, `Net.getPIPs`, tile, and route key patterns. Do not emit its old aggregate scores.
- `tools/feature_extraction/feature_extraction_benchmark.py`: integrate the mapping report into the benchmark artifact flow.

Useful only if blocked:

- `docs/api_refs/rapidwright/checkpoint_io.md`
- `docs/api_refs/rapidwright/design_netlist.md`
- `docs/api_refs/rapidwright/routing.md`
- `docs/api_refs/rapidwright/method_cards/physical_cells_and_nets.md`

Limit edits to the files needed for this prompt. If you must touch an additional file, keep the change small and explain why in the final summary.

## Documentation And API Checks

Do not rely on memory for RapidWright APIs or DCP behavior. Verify exact methods against local docs and, where useful, official RapidWright docs or Javadocs before implementation.

Verify at least:

- `Design.readCheckpoint(...)` and the repository's existing reload path keep the expected DCP resident in the worker.
- `Design.getCell(String)` exact-name behavior.
- `Design.getNet(String)` exact-name behavior.
- `Cell.getName()`, `Cell.getSite()`, `Cell.getTile()`, pin mapping APIs such as `getPinMappingsL2P()`, `getPhysicalPinMapping(...)`, and `getCorrespondingSitePinName(...)`.
- `Net.getSource()`, `Net.getSinkPins()`, `Net.getPIPs()`, `Net.hasPIPs()`, `Net.getFanOut()`, and `Net.isClockNet()` before using any of them.
- `SitePinInst.getName()`, `SitePinInst.getSiteInst()`, and `SitePinInst.getNet()` before using them.
- tile coordinate/name APIs before recording route tile counts.

Relevant documentation targets include:

- local `docs/api_refs/rapidwright/*.md`,
- RapidWright Design Checkpoints docs: `https://www.rapidwright.io/docs/Design_Checkpoints.html`,
- RapidWright `Design` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html`,
- RapidWright `Cell` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html`,
- RapidWright `Net` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html`,
- RapidWright `SitePinInst` Javadoc: `https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SitePinInst.html`.

You may use additional official docs, upstream source, or API references if a method or behavior is unclear. Do not browse a large list of unrelated pages.

## Implementation

Create or edit:

- `src/fpl26_agent/sessions/rw_worker_client.py`
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java` only if a small helper is needed to parse the new request payload safely
- `tools/feature_extraction/feature_extraction_benchmark.py`
- `src/fpl26_agent/features/rapidwright_mapping.py` if you want Python-side payload normalization or report validation
- schema files from Prompt 0 only if the existing contracts are too narrow for `rapidwright_mapping_report.json`

### Worker Client API

Add a production Python method on `RwWorkerClient`, preferably:

```python
enrich_candidate_path_groups(
    self,
    *,
    checkpoint: CheckpointIdentity,
    candidate_path_group_snapshot: Mapping[str, Any],
    mapping_only: bool = True,
) -> RwWorkerResponse
```

The exact signature may differ, but it must:

- use the existing `_request(...)` protocol,
- send a method name such as `enrich_candidate_path_groups`,
- pass checkpoint identity so Java can verify the resident RapidWright design matches the DCP being analyzed,
- pass only the bounded top-K candidate groups, not every path in the design,
- validate the response enough to catch missing schema version, missing candidate group IDs, non-finite values, malformed unresolved lists, and checkpoint identity mismatches.

Do not route this through the legacy `get_feature_snapshot` method. That method returns flat legacy fields such as route fragility and congestion proxy scores, which are not the new candidate-group evidence model.

### Worker Request Payload

The Java worker needs enough data to resolve names. If the public LLM snapshot intentionally omits raw representative paths, create a bounded worker-only lookup payload from the Python side. That payload should include, per candidate group:

- `candidate_group_id`,
- `generated_vivado_path_group_name`,
- `selector`,
- representative ordered pins from the Vivado-exported paths captured by the selector,
- representative ordered cells,
- representative ordered nets,
- branch source/sink pins where available,
- path count or representative path count used for lookup diagnostics.

Do not add all paths, all constraints, or full netlists to the final LLM snapshot. A private worker payload can carry bounded top-K representative path objects for lookup, but the benchmark artifact should still remain concise.

### Java Worker Service

Add a new production service such as `CandidateGroupFeatureService`.

Responsibilities:

1. Verify the requested checkpoint identity against the loaded `DcpStore` design.
2. Parse the bounded candidate group payload.
3. Resolve each candidate group's cells by exact RapidWright cell name.
4. Resolve each candidate group's nets by exact RapidWright net name.
5. Resolve each candidate group's pins by parsing hierarchical Vivado pin names into candidate cell name plus logical pin name, then using verified RapidWright cell/site-pin APIs.
6. Derive site and tile availability from resolved cells, site pins, and nets.
7. Derive route object availability from resolved nets and their PIPs.
8. Emit deterministic JSON fields for resolved counts and unresolved object lists.

Resolution rules:

- Prefer exact name lookup first. Do not resolve by fuzzy module prefixes or broad suffix matching.
- For a pin name, split at the last `/` to obtain cell path and pin name. If no matching cell exists, report `cell_not_found_for_pin`.
- If a resolved cell cannot map the logical pin to a physical/site pin, report `pin_mapping_not_found`.
- If a pin represents a top-level port, pseudo pin, or object that is not a placed RapidWright cell pin, report an explicit reason instead of forcing a match.
- Preserve hierarchy and bus-name characters exactly unless a verified escaping conversion is necessary.
- If you add any fallback resolution, record the fallback mode in diagnostics so downstream seams can distinguish exact and fallback matches.

Do not silently drop unresolved cells, nets, or pins. Do not treat unresolved objects as zero-cost or as proof that the candidate has no physical evidence.

Route object availability should be counts and status only in this prompt. It can include:

- number of resolved physical nets,
- number of missing physical nets,
- number of resolved nets with PIPs,
- number of resolved nets without PIPs,
- total unique route PIP count,
- total unique route tile count,
- optional bounded samples of route PIP keys for debugging.

Do not compute branch detour ratios, routed length, direct distance, route bboxes, congestion, route-pressure windows, fanout hot nets, or cross-group route overlap in this prompt.

### Benchmark Integration

Update `tools/feature_extraction/feature_extraction_benchmark.py` so that after candidate groups and global context are available, it calls the new RapidWright mapping method and writes:

- `rapidwright_mapping_report.json`

Also include the mapping report or a reference to it in `final_feature_extraction.json`, consistent with the artifact conventions from Prompt 0 and benchmark conventions from Prompt 1.

The benchmark should continue to launch and reload Vivado/RapidWright through repository session methods. It must not start a one-off Java process outside `RwWorkerClient`.

## Error Handling And Determinism

Mapping failures should be explicit and local to the affected object or group where possible. The whole benchmark should fail only for structural problems such as:

- RapidWright worker not running,
- checkpoint identity mismatch,
- malformed candidate snapshot,
- missing top-level `candidate_path_groups`,
- duplicate candidate group IDs,
- invalid JSON output,
- Java exception that prevents any report from being emitted.

Per-object lookup failures should stay in `unresolved` with reasons.

Keep output deterministic:

- preserve candidate group order from the snapshot,
- sort unique object names before counting or emitting diagnostics where order is not semantically meaningful,
- keep unresolved lists stable,
- emit finite JSON only,
- avoid random IDs in report content.

## Testing And Benchmark Requirements

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite.

Use lightweight verification centered on the feature extraction benchmark.

First run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If you changed Java, rely on the feature extraction benchmark with `--compile-worker auto` to compile the worker. If there is a narrow existing worker compile command documented by the repo and it is faster, you may run that too, but it is not a substitute for the benchmark artifact check.

Run the feature extraction benchmark on one small DCP first:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

If that passes and runtime is reasonable, also run:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter amd_mini-isp_2025.1 --max-dcps 1 --compile-worker auto --max-paths 200 --nworst 10 --top-k-candidate-groups 5 --selector-validation-max-paths 30 --selector-validation-nworst 30 --path-group-validation-max-paths 20 --path-group-validation-nworst 20
```

Inspect the generated output directory. Passing behavior requires:

- `rapidwright_mapping_report.json` exists.
- The report has schema/version/source fields and references the current checkpoint identity.
- The report contains one entry per emitted candidate group.
- Candidate group IDs match those in `candidate_path_group_snapshot.json`.
- Candidate group order is preserved.
- `generated_vivado_path_group_name` remains equal to `candidate_group_id`.
- Resolved counts are present for pins, cells, nets, sites, tiles, routed nets, and PIPs.
- Unresolved pins/cells/nets are explicit lists with object names and reasons.
- Route object availability is present and source-backed by resolved RapidWright nets.
- Most Vivado cells and nets resolve on the small DCPs. If they do not, the benchmark logs and mapping report explain why.
- Hierarchy and bus-name escaping issues are visible as unresolved diagnostics, not silent losses.
- `final_feature_extraction.json` includes the mapping report or a clear reference to it.
- No geometry fields such as `launch_data_pin_xy`, `cell_bbox_tiles`, centroids, route distances, detour ratios, fanout hot nets, congestion summaries, route-pressure windows, cross-group context, root-cause labels, action recommendations, or legacy flat fields are introduced by this seam.

A regression is any missing mapping report, checkpoint identity mismatch, Java worker protocol break, unresolved objects silently omitted, candidate group ID instability, use of legacy `FeatureService` flat output as the new report, fake geometry, or benchmark failure that affects this prompt's required behavior.

## Handling Failing Checks

Do not delete failing checks or benchmark validations merely to make the run pass.

Fix the implementation when a failing check still represents intended behavior. Rewrite a check only when it asserts behavior that has intentionally changed, the new intended behavior is documented, and the rewritten check provides equivalent or better coverage. Remove a check only when it is obsolete, no longer corresponds to a valid requirement, replacement coverage exists where appropriate, and the final summary explains why removal was correct.

Benchmark failures must be investigated. Do not ignore failures that affect this prompt's required behavior.

## Completion Criteria

You may finish only after:

- the RapidWright candidate group mapping bridge is implemented end to end,
- changes are limited to the necessary files,
- all relevant RapidWright mapping requirements from `context.md` are respected,
- RapidWright APIs and DCP behavior used by the implementation have been verified,
- compile checks pass,
- the lightweight feature extraction benchmark passes on at least one small DCP,
- `rapidwright_mapping_report.json` and `final_feature_extraction.json` are inspected for the invariants above,
- no prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, which docs or sources were used, and what remains intentionally deferred.

## Implementation guidance
Important implementation guidance:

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

docs/feature_extraction_reimplementation/implementation_plan.md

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
