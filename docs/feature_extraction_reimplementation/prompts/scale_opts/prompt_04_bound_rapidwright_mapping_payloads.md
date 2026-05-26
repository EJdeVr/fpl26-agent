Prompt 4

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Bound RapidWright Mapping Payloads

Implement scale-opt Prompt 4 from `docs/feature_extraction_reimplementation/scale_opt_context.md`: cap the per-candidate-group Vivado path evidence payload that Python sends to the RapidWright Java worker, with deterministic truncation diagnostics that are visible in benchmark logs and in the final evidence-first feature snapshot.

This prompt is about the scale issue:

```text
High: RapidWright mapping sends uncapped ordered path payloads into Java.
rapidwright_mapping.py aggregates ordered pins/cells/nets and branch observations
from all matching paths per group, while rapidwright_mapping.py validates but does not cap list length.
Fix: enforce per-group caps for representative paths, ordered objects, and branch
observations before calling Java, with deterministic truncation diagnostics.
```

The key rule for all scale-opt work applies here: if anything is truncated, capped, sampled, skipped, source-limited, payload-limited, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot so the LLM can know the evidence was bounded. Do not make a capped RapidWright payload look complete.

This prompt assumes scale-opt Prompts 1 through 3 are complete:

- Prompt 1: user-facing feature extraction limits have production hard maximums or explicit clamp diagnostics.
- Prompt 2: bulky ordered Vivado timing-path object export has per-path cap/source-limit metadata visible in final feature evidence.
- Prompt 3: Vivado branch-pair extraction and segmented-net fallback are budgeted, with source-limit metadata visible in final feature evidence.

If those source-limit plumbing pieces are missing, stop and report the prerequisite gap instead of creating a parallel metadata family. Do not reintroduce old flat feature fields or build a benchmark-only workaround.

## What This Prompt Is For

The current RapidWright mapping bridge builds one JSON request to the Java worker from emitted candidate groups and matching Vivado path records:

- `build_candidate_group_mapping_payload(...)` finds all Vivado path records matching each candidate group.
- It aggregates `ordered_pins`, `ordered_cells`, `ordered_nets`, `net_source_pins`, `net_sink_pins`, capture pins, and route branch observations across all matching paths.
- It sends those lists to `RwWorkerClient.enrich_candidate_path_groups(...)`.
- Java `CandidateGroupFeatureService.parseGroupInput(...)` consumes `ordered_pins`, `ordered_cells`, `ordered_nets`, `capture_data_pins`, and `route_branch_observations`.
- Java then resolves each input pin/cell/net against the routed DCP and computes geometry, route branch evidence, fanout, route pressure, and overlap evidence.

Even after Vivado path export is capped, a candidate group can still aggregate many matching paths and many per-path objects into one large Java request. This can inflate JSON serialization, worker parsing, RapidWright object lookups, Java memory, and route-branch work before later Java-side caps apply.

After this prompt:

- Python enforces deterministic per-group caps before sending the RapidWright request.
- Representative paths per group are capped.
- Ordered pins/cells/nets per group are capped.
- Route branch observations per group are capped.
- Selector-critical pins and endpoint/capture pins are preserved ahead of lower-priority payload evidence.
- Existing Vivado source-limit metadata from Prompts 2 and 3 is carried forward.
- New RapidWright mapping payload limit metadata records requested/source counts, emitted counts, omitted counts, limits, policies, and reasons.
- Java worker reports or echoes payload limit metadata so mapping/enrichment artifacts and validators can prove the worker saw bounded input.
- Final `candidate_path_group_snapshot.json` and `final_feature_extraction.json` expose group-level payload limit/source-limit metadata to the LLM.
- Benchmark summary/logs make payload capping visible.

Do not implement the adjacent scale-opt prompts here:

- Do not change Vivado timing path export caps or branch-pair scanning; those belong to Prompts 2 and 3.
- Do not change Java route-branch candidate ranking before expensive route traversal; that belongs to Prompt 5.
- Do not bound Java route graph construction for high-fanout nets; that belongs to Prompt 6.
- Do not cap Java hot-net sink scans; that belongs to Prompt 7.
- Do not cache whole-design route pressure; that belongs to Prompt 8.
- Do not implement shared caches, parallel workers, physopt changes, planner changes, root-cause labels, action scores, or recommended actions.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, schema/config discipline, benchmark expectations, and code hygiene rules.
- `docs/feature_extraction_reimplementation/scale_opt_context.md`: Prompt 4 boundary and adjacent out-of-scope scale risks.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: original Prompts 7, 8, 9, 10, 11, 12, and 15 only to understand RapidWright mapping/enrichment and runtime use.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, candidate group contracts, Vivado/RapidWright authority split, and do/do-not list.
- `docs/feature_extraction_reimplementation/prompts/scale_opts/prompt_01_bound_feature_extraction_user_limits.md`: prior hard-limit policy and LLM-visible limit metadata expectations.
- `docs/feature_extraction_reimplementation/prompts/scale_opts/prompt_02_bound_vivado_timing_path_object_export.md`: prior per-path ordered-object cap/source-limit metadata.
- `docs/feature_extraction_reimplementation/prompts/scale_opts/prompt_03_bound_branch_pair_extraction.md`: prior branch extraction budget/source-limit metadata.
- `docs/api_refs/rapidwright/design_netlist.md`: local notes for `Design.getCell`, `Design.getNet`, and route/netlist lookups.
- `docs/api_refs/rapidwright/checkpoint_io.md`: local notes for RapidWright checkpoint loading and identity.

Inspect these implementation files:

- `src/fpl26_agent/features/rapidwright_mapping.py`: `build_candidate_group_mapping_payload`, `_path_records_by_candidate_group_id`, `_path_matches_selector`, `_route_branch_observations`, mapping/enrichment validators, and `apply_rapidwright_enrichment_to_snapshot`.
- `src/fpl26_agent/sessions/rw_worker_client.py`: `enrich_candidate_path_groups(...)` request construction and validation call path.
- `src/fpl26_agent/features/extraction.py`: `FeatureEvidenceExtractionConfig`, config coercion, `_enrich_and_apply(...)`, branch-splitting re-enrichment flow, artifact/result assembly, and operation logs.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`: group input parsing, input object counts, mapping report construction, enrichment report construction, and route branch observation parsing.
- `tools/feature_extraction/feature_extraction_benchmark.py`: benchmark CLI, extraction config construction, artifact writing, RapidWright mapping/enrichment producer statuses, and summary output.
- `schemas/candidate_path_group_snapshot.schema.json`: if adding or tightening explicit LLM-visible payload/source-limit fields.
- `tools/feature_extraction/README.md`: current focused benchmark command and artifact family.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/features/contracts.py`: artifact filenames and candidate selector helpers.
- `src/fpl26_agent/config.py`: runtime config only if new payload caps must be project-configurable beyond the production extractor config.
- `src/fpl26_agent/runtime/measurement.py`: only to confirm runtime uses the same production extractor and final snapshot.
- Java JSON helper classes under `java/rw_worker/src/main/java/com/fpl26/rw/` only if Java echo/validation requires parsing new request fields.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

This prompt mainly changes the local Python-to-Java request contract. External RapidWright research is normally not required unless you change Java object lookup behavior.

If you change RapidWright API usage, checkpoint loading, design object identity, or Java route traversal behavior, verify exact APIs first. Use local docs before browsing:

- `docs/api_refs/rapidwright/design_netlist.md`
- `docs/api_refs/rapidwright/checkpoint_io.md`

You may use official documentation, upstream RapidWright Javadocs/source, API docs, tool manuals, issue trackers, examples, or other authoritative external sources whenever useful. Do not rely on memory for external APIs or tool behavior.

## Required Behavior

### 1. Add Per-Group Mapping Payload Caps

Add production caps for the Python-built RapidWright mapping payload. Use concept names, not implementation sequencing names. Reasonable names include:

- `rw_mapping_max_representative_paths_per_group`
- `rw_mapping_max_ordered_pins_per_group`
- `rw_mapping_max_ordered_cells_per_group`
- `rw_mapping_max_ordered_nets_per_group`
- `rw_mapping_max_route_branch_observations_per_group`

Use existing config patterns. The feature extraction benchmark must be able to override these with intentionally tiny values so payload truncation is provable.

Validate caps as positive integers. Enforce Prompt 1 hard maximums if those are already implemented.

### 2. Cap Representative Paths Deterministically

For each candidate group:

- Compute the full set of matching Vivado path records as today.
- Sort matching records deterministically by current criticality/path rank.
- Preserve the record containing the current absolute worst path when it belongs to the group.
- Cap the records used to build the Java payload to `rw_mapping_max_representative_paths_per_group`.
- Keep source counts and emitted counts separate.

Do not change candidate group IDs, rank, selectors, or current criticality ordering. Do not make the Java payload cap affect Vivado timing truth or candidate-group construction.

If a group has 20 matching paths and only 4 are sent to Java, report:

- `matching_path_count: 20`
- `representative_paths_sent_count: 4`
- `representative_paths_omitted_count: 16`
- `source_limited: true`
- deterministic selection policy

If Java currently interprets `representative_path_count`, preserve or clarify its meaning. Do not lie by using one field sometimes for source count and sometimes for sent count. Add new fields when necessary, such as `matching_path_count` and `representative_paths_in_payload`.

### 3. Preserve Selector-Critical Objects First

Per-group object caps must not drop selector-critical evidence before lower-priority evidence. The payload must always try to include:

- `timing_startpoint_pin`
- `first_data_source_pin`
- `through_data_pins`
- `timing_endpoint_pins`
- `capture_data_pins` from selected representative paths when available
- cells derived from selector-critical pins where the code already derives them

After anchors are included, add remaining pins/cells/nets deterministically from selected representative paths in path-rank/object order until caps are reached.

If a cap is so small that required selector-critical objects cannot fit, fail loudly with an actionable error or increase the effective minimum cap through the same explicit requested/effective/hard-max diagnostics used by Prompt 1. Do not silently drop selector-critical pins.

### 4. Cap Ordered Objects And Branch Observations Before Java

Cap these per-group payload families before calling the Java worker:

- `ordered_pins`
- `ordered_cells`
- `ordered_nets`
- `route_branch_observations`

If `net_source_pins` and `net_sink_pins` remain in the Python request payload, cap or remove them according to actual Java usage. Current Java input parsing consumes route branch observations, not standalone `net_source_pins`/`net_sink_pins`; do not keep sending large unused lists. If removing an unused field from the worker request, verify no current Java or Python validation depends on it.

`route_branch_observations` must stay internally valid:

- each observation keeps `path_rank`, `net_index`, `net`, `source_pin`, and `sink_pin`,
- observations are sorted deterministically,
- omitted observation counts are recorded,
- observations from omitted representative paths are counted as omitted due to representative-path cap,
- observations from selected paths but beyond the branch observation cap are counted separately.

Do not create synthetic branch observations.

### 5. Emit Payload Limit Metadata

Every group sent to Java must carry payload limit metadata, and every mapping/enrichment artifact must expose it. A reasonable shape is:

```json
"mapping_payload_limits": {
  "source": "fpl26_agent.features.rapidwright_mapping",
  "status": "payload_limited",
  "selection_policy": "candidate-group path_rank order; selector anchors first",
  "matching_path_count": 12,
  "representative_paths_sent_count": 4,
  "representative_paths_omitted_count": 8,
  "limits": {
    "representative_paths_per_group": 4,
    "ordered_pins_per_group": 128,
    "ordered_cells_per_group": 128,
    "ordered_nets_per_group": 96,
    "route_branch_observations_per_group": 96
  },
  "counts": {
    "ordered_pins_source_count": 311,
    "ordered_pins_emitted_count": 128,
    "ordered_pins_omitted_count": 183,
    "ordered_cells_source_count": 220,
    "ordered_cells_emitted_count": 128,
    "ordered_cells_omitted_count": 92,
    "ordered_nets_source_count": 176,
    "ordered_nets_emitted_count": 96,
    "ordered_nets_omitted_count": 80,
    "route_branch_observations_source_count": 176,
    "route_branch_observations_emitted_count": 96,
    "route_branch_observations_omitted_count": 80
  },
  "source_limited": true
}
```

The exact shape may differ, but it must answer:

- What was available before payload capping?
- What was sent to Java?
- What was omitted?
- Which caps caused omission?
- Was evidence already source-limited by Vivado export or branch extraction before payload capping?
- What deterministic policy selected the emitted subset?

If Prompt 2 or Prompt 3 already introduced a group-level `evidence_limits` or `source_limitations` object, integrate mapping payload limits into that object rather than creating an unrelated duplicate.

### 6. Make Java Worker Echo Or Report Payload Limits

The RapidWright mapping/enrichment artifacts must prove Java saw bounded input. Implement this with the least invasive local contract:

- Either include `mapping_payload_limits` in each group request and have Java echo it in `mapping_report.candidate_groups[]` and enrichment group diagnostics,
- or have Python attach validated payload diagnostics to mapping/enrichment artifacts after the Java response in a clearly owned production helper.

Prefer Java echo when changing the request schema, because it verifies the cross-process payload contract. Whichever approach you choose, validators must check the metadata shape and consistency.

Mapping report and enrichment report must remain finite, deterministic, and bounded. Do not include omitted object names.

### 7. Apply Metadata To The Final Candidate Snapshot

`candidate_path_group_snapshot.json` and `final_feature_extraction.json` must expose mapping payload limit/source-limit metadata per candidate group.

The LLM must be able to tell:

- whether RapidWright geometry/fanout/route evidence came from a capped payload,
- which object families were capped before Java,
- whether route branch observations are a payload-limited sample,
- whether omitted payload evidence should be treated as unknown rather than absent.

Existing candidate group fields must remain present:

```json
{
  "candidate_group_id": "pg_...",
  "generated_vivado_path_group_name": "pg_...",
  "original_vivado_clock_group": "clk_fpl26contest",
  "current_rank": 1,
  "contains_current_absolute_worst_path": true,
  "selector": {},
  "timing": {},
  "geometry": {},
  "route_branches": [],
  "fanout": {},
  "congestion_and_pressure_overlap": {},
  "blockers": {},
  "derived_evidence_flags": {}
}
```

Do not remove or rename these fields.

### 8. Keep Downstream Consumers Honest

Downstream code must not treat omitted payload objects as negative evidence.

Required behavior:

- Geometry unavailable/partial status should distinguish unresolved objects from payload-limited source evidence when possible.
- Route branch diagnostics should indicate when branch observations were omitted before Java.
- Fanout/hot-net evidence should indicate when net inputs were payload-limited.
- Congestion/route-pressure overlap should indicate when path route resources were payload-limited.
- Branch splitting must not assume a missing branch was absent if it was omitted from the RapidWright payload.
- Derived evidence flags must continue to be traceable to raw fields and not silently infer `false` from omitted source evidence.

Do not expand this prompt into Java-side route traversal limits. It is acceptable that Java still computes route evidence for all branch observations it receives; Prompt 5 will bound expensive route traversal selection before Java computes branch geometry.

### 9. Make Payload Limits Visible In Benchmark Logs

The feature extraction benchmark must summarize mapping payload limits loudly enough that a reviewer cannot miss them. Update producer-status or summary helpers so the run summary records counts such as:

- groups with capped representative paths,
- groups with capped ordered pins/cells/nets,
- groups with capped route branch observations,
- total omitted representative paths,
- total omitted ordered objects by family,
- total omitted route branch observations,
- configured payload caps.

If the benchmark console output is compact, the generated summary JSON must still contain this information. Do not hide source limits only in a deep private artifact.

## Edge Cases To Handle

- A group with one matching path and small object lists should report `source_limited: false`.
- A group with many matching paths should cap representative paths by path rank and record omitted path counts.
- A group whose current worst path is not first in a local collection must still include the current worst path if it belongs to the group.
- Very small caps must not drop selector-critical pins or endpoint/capture pins silently.
- Route branch observations must remain deterministic and valid after path and observation caps.
- If all route branch observations are omitted by caps, route branch evidence should be explicit about being unavailable due to payload limit.
- Existing Vivado source-limit metadata from Prompts 2 and 3 must be preserved and not overwritten by mapping payload metadata.
- Branch-splitting re-enrichment must apply the same caps and diagnostics after group replacement.

## Benchmark And Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite unless you add or update a focused test file and need to run that file. Do not inspect broad test suites.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

If Java worker files changed, compile the Java worker with the repository's existing Gradle setup if available:

```powershell
gradle -p java\rw_worker compileJava
```

If `gradle` is unavailable, the feature extraction benchmark's `--compile-worker auto` path may be used as Java compile proof, but the final response must state what was actually run.

Add or update narrow prompt-specific checks for:

- representative paths are capped deterministically by path rank,
- selector-critical pins survive object caps,
- ordered pins/cells/nets and branch observations are capped before Java request construction,
- cap metadata records source/emitted/omitted counts,
- Java echo or Python post-merge validation preserves mapping payload limit metadata,
- `apply_rapidwright_enrichment_to_snapshot(...)` propagates LLM-visible mapping payload limits,
- final feature snapshot exposes payload-limited evidence,
- validators reject malformed or inconsistent payload limit metadata.

Run a small real feature extraction benchmark with intentionally tiny RapidWright payload caps to force truncation. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` only if the first input is unavailable or if you need a second small confirmation.

Use the existing benchmark CLI style. If the payload cap flags do not exist yet, add them and then run a command shaped like:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt04_rw_payload_caps --compile-worker auto --max-paths 40 --nworst 10 --top-k-candidate-groups 3 --rw-mapping-max-representative-paths-per-group 1 --rw-mapping-max-ordered-pins-per-group 8 --rw-mapping-max-ordered-cells-per-group 8 --rw-mapping-max-ordered-nets-per-group 4 --rw-mapping-max-route-branch-observations-per-group 4
```

Also run a normal-cap small benchmark to confirm default behavior remains healthy:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt04_default_smoke --compile-worker auto
```

Inspect outputs, not just command exit codes. Passing behavior requires:

- `rapidwright_mapping_report.json` exists and contains per-group mapping payload limit metadata.
- `rapidwright_enrichment.json` exists and preserves or references the same payload limit metadata.
- The tiny-cap run shows at least one capped representative path, object family, or route branch observation unless the selected design genuinely does not exceed the tiny limits. If not, use a smaller cap or a second small DCP.
- Java input object counts do not exceed configured payload caps except for explicitly preserved selector-critical minimums, and any exception is documented in requested/effective diagnostics.
- `candidate_path_group_snapshot.json` contains group-level LLM-visible payload/source-limit metadata.
- `final_feature_extraction.json` contains the same LLM-visible metadata.
- Candidate groups still have stable `pg_...` IDs.
- `current_most_critical_group_id` names an emitted group when candidates exist.
- RapidWright mapping/enrichment remains source-backed and does not crash on capped payloads.
- Benchmark summary or producer statuses include visible payload cap counts and configured caps.
- No old flat fields are emitted as primary LLM-facing fields.

If real Vivado/RapidWright tools or DCPs are unavailable, report that as an environment blocker. Do not claim real-tool benchmark proof from dry runs, skipped runs, or synthetic mocks.

## Regression Examples

These are regressions:

- Python still sends every matching path record and all aggregated objects to Java.
- Ordered pins/cells/nets or route branch observations exceed configured caps without explicit selector-critical minimum diagnostics.
- A capped Java payload has no requested/source/emitted/omitted counts.
- Java or Python reports `representative_path_count` ambiguously so a reviewer cannot tell total matching paths from payload paths.
- The mapping report hides payload caps while the final snapshot claims complete RapidWright evidence.
- Branch splitting or derived evidence flags treat omitted payload evidence as absent rather than unknown.
- Payload-limit evidence is visible only in private logs and not in `final_feature_extraction.json`.
- The implementation changes Java route traversal semantics belonging to Prompt 5 or Prompt 6.
- The implementation introduces root-cause labels, action scores, recommended actions, or legacy flat feature fields.

## Handling Failing Checks Or Benchmark Failures

Do not delete failing tests, checks, or benchmark validations merely to make the run pass.

A failing check should generally be preserved and the implementation fixed when it still represents intended behavior.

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

Benchmark failures must be investigated. Do not ignore failures that affect payload cap enforcement, Java worker request compatibility, mapping/enrichment validation, artifact writing, or LLM-facing source-limit visibility.

## Completion Criteria

You may finish only after:

- RapidWright mapping payloads are capped per group before Java worker requests,
- representative paths, ordered pins, ordered cells, ordered nets, and route branch observations have deterministic caps,
- selector-critical objects are preserved or explicit errors/diagnostics prevent silent loss,
- mapping payload limit metadata is present in mapping/enrichment artifacts,
- group-level payload source-limit metadata is present in the final LLM-facing feature snapshot,
- benchmark logs/summaries make payload caps and any omitted counts visible,
- downstream branch splitting, route/fanout/overlap evidence, and evidence flags do not present payload-limited evidence as complete,
- changes are limited to files required for this prompt,
- all relevant context from `scale_opt_context.md` has been respected,
- any RapidWright or Java protocol behavior used by the implementation has been verified against local docs or authoritative sources,
- focused compile checks pass,
- Java worker compile proof passes if Java files changed,
- focused prompt-specific checks pass,
- the lightweight feature extraction benchmark passes with tiny payload caps that demonstrate truncation,
- the lightweight feature extraction benchmark passes with default caps,
- generated outputs have been inspected for the invariants above,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- and the final response summarizes what changed, how it was verified, what sources/docs were used, and what remains intentionally deferred to later scale-opt prompts.

## Implementation Guidance

This prompt was generated with the assistance of an LLM. Treat it as authoritative guidance for this implementation task, but do not treat every statement as absolute truth without applying engineering judgment. Your own engineering judgment leads when there is a clear conflict, ambiguity, or evidence from the codebase that this prompt is incomplete or slightly incorrect.

Before doing implementation work, check whether previous agents documented deviations here:

```text
docs/feature_extraction_reimplementation/implementation_deviations.md
```

If this file exists, read it and account for any relevant prior deviations. If it does not exist, create it only if you need to document a deviation yourself.

If you deviate from this prompt in any way, even for a justified reason, briefly document the deviation in `implementation_deviations.md` before continuing with implementation work that depends on the deviation. The note should be short but specific: what changed or was not followed, why it was necessary, and what evidence supports the decision.

Implement everything explicitly requested in this prompt. Do not treat required behavior as optional or defer it unless this prompt explicitly marks it out of scope.
