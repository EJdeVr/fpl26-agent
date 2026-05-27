Prompt 3

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.
benchmarks involving vivado should be requested to run outside of the sandbox, otherwise it wont work

## Objective

Implement the RapidWright branch-extraction RPC seam for the new path-group
creation flow.

This prompt corresponds to Seam 3 in:

```text
docs/feature_extraction_reimplementation/path_group_implementation_plan.md
```

This prompt should take the failing seed paths and per-net timing segments
exported by Prompt 2, ask the RapidWright worker to recover the routed branch
for each segment, parse/validate the response in Python, and write a lightweight
benchmark diagnostic artifact.

It must not create path groups yet.

## Required Reading

Read these files before changing code:

- `AGENTS.md`
  - Repository operating rules, benchmark expectations, DCP handling, test
    maintenance policy, and scope discipline.
- `docs/feature_extraction_reimplementation/path_group_implementation_plan.md`
  - Use Seam 3 as this prompt's implementation boundary.
- `docs/feature_extraction_reimplementation/context.md`
  - Source of truth for routed-net branch extraction, cache lifetime, branch
    statuses, unresolved reasons, and deferred clustering behavior.
- `src/fpl26_agent/features/path_group_creation.py`
  - Prompt 1 data model and constants. Preserve its contracts if present.
- `src/fpl26_agent/features/vivado_timing.py`
  - Prompt 2 seed-pool export API and timing segment evidence. The branch RPC
    input must be derived from this parsed object, not from a new Vivado query.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Existing stdio JSON worker protocol, request/response validation style,
    checkpoint identity handling, and worker timeout style.
- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
  - Existing worker dispatch pattern.
- `java/rw_worker/src/main/java/com/fpl26/rw/DcpStore.java`
  - Loaded-checkpoint identity validation. The new RPC must use the currently
    loaded `Design` for the requested checkpoint identity.
- `java/rw_worker/src/main/java/com/fpl26/rw/JsonSupport.java`
  - Existing lightweight Java JSON helpers.
- `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupFeatureService.java`
  - Existing route-branch graph mechanics and deterministic route resource
    naming patterns. Reuse or factor only the small pieces needed for this
    seam; do not couple the new RPC to old exact-selector enrichment.
- `java/rw_worker/src/main/java/com/fpl26/rw/TimingGraphService.java`
  - Existing sink-to-source routed branch walk pattern over `net.getPIPs()`.
- `java/rw_worker/src/main/java/com/fpl26/rw/edit/RouteLocalizationService.java`
  - Existing Vivado pin name to `SitePinInst` resolution patterns. Treat the
    mutation/unroute behavior as out of scope.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Focused benchmark entry point and the right place for a narrow branch
    extraction smoke/artifact path.
- `tools/feature_extraction/README.md`
  - Benchmark invocation and artifact expectations if you add a user-facing
    flag.

If Prompt 1 or Prompt 2 code is absent, report that the prompt sequence is out
of order instead of quietly implementing those seams inside this prompt.

Useful focused tests to inspect:

- `tests/unit/test_rw_worker_client.py`
  - Python worker client request/response tests.
- `tests/unit/test_worker_feature_source.py`
  - Current Java source contract tests for worker dispatch and route evidence.
- Prompt 2 seed-pool tests, likely
  `tests/unit/test_vivado_timing_seed_pool.py`.
- Prompt 1 data-model tests, likely
  `tests/unit/test_path_group_creation.py`.
- `tests/unit/test_feature_extraction_timeline.py`
  - Timeline expectations if you add a benchmark operation name.

Do not inspect broad historical docs or unrelated runtime/physopt code unless a
focused failure requires it.

## Context From The Final Design

The final path-group creation algorithm builds groups only from actual failing
Vivado timing seed paths:

```text
top failing Vivado timing paths
-> recover per-net physical branch evidence with RapidWright
-> choose the worst uncovered seed path
-> find the best shared bottleneck on that seed path
-> emit a Vivado path group covering only failing seed paths through that bottleneck
-> fall back to an exact seed path when no shared bottleneck is proven or plausible
-> repeat
```

Prompt 2 provides the seed universe:

```text
get_timing_paths -setup
  -group $target_group when available
  -max_paths SEED_POOL_SIZE
  -nworst SEED_POOL_NWORST
  -unique_pins
  -sort_by slack
  -slack_lesser_than 0.0
  -no_report_unconstrained
```

Recommended values:

```text
SEED_POOL_SIZE = 100
SEED_POOL_NWORST = 100
```

This prompt consumes that seed pool. It must not perform a second Vivado timing
query to discover more paths. The seed pool is the only universe that later
group creation may cover.

For each seed path, Prompt 2 should preserve at least:

```text
path_id
rank
slack
STARTPOINT_PIN
ENDPOINT_PIN
ordered pins
ordered cells
ordered nets
per-net source pin
per-net sink pin
```

For physical branch extraction, the important unit is a timing net segment:

```text
net N
timing source pin S
timing sink pin T
segment index on the Vivado timing path
```

For a segment such as:

```text
cell_a/Q -> net_x -> cell_b/D
```

RapidWright should recover the routed branch of `net_x` from the physical source
toward the physical sink corresponding to `cell_b/D`.

The path-level startpoint and endpoint define where the whole timing path begins
and ends. The per-net source/sink pairs define which physical branch of each
timing net the path uses.

## RapidWright Branch Extraction Model

RapidWright stores the implemented design and routed net resources. It does not
store Vivado timing paths as first-class objects.

For each routed net, use this mental model:

```text
one source
  -> routed tree/trie of wires/PIPs/nodes
      -> many sink leaves
```

For a one-source/one-sink net, the route tree is effectively the route path. For
a high-fanout net, the full net route is a shared tree. A timing path uses only
the branch from the net source to the timing sink.

Therefore, for each timing net segment:

```text
Vivado gives: net N, timing source pin S, timing sink pin T
RapidWright gives: routed resources for net N
Branch extraction derives: physical branch from S to T
```

Preferred RapidWright primitive:

```java
DesignTools.getConnectionPIPs(SitePinInst sinkPin)
```

RapidWright documents this helper as finding the essential PIPs connecting a
sink pin to its source. It is close to the branch signature needed for a timing
path segment.

Do not call it naively for repeated sinks on the same net if that becomes a hot
loop. The expected source shape scans the net PIPs to build a reverse end-node
map, then walks from the sink node back toward the source node:

```text
for each PIP in net.getPIPs():
    reverse_map[pip.end_node] = pip

current = sink_connected_node
while current != source_connected_node:
    pip = reverse_map[current]
    branch.add(pip)
    current = pip.start_node
```

Approximate cost without caching:

```text
O(number of PIPs in net) + O(length of sink branch)
```

This is not a whole-device graph search and it avoids source-side expansion
through every high-fanout branch. High fanout still matters because large nets
have many PIPs, so repeated branch extraction for the same net must be cached.

## Cache Contract

Use a per-net cache for one branch-extraction request or one path-group
discovery pass:

```text
net_name -> source connected node
net_name -> reverse endNode -> PIP map
net_name -> optional route-tree diagnostics
```

Then each sink branch query can be:

```text
sink node -> parent PIP -> parent node -> ... -> source node
```

Cache branch results by:

```text
(net_name, source_pin_name, sink_pin_name)
```

or by the most precise resolved RapidWright identities available.

Cache lifetime is one path-group discovery pass, not one emitted path group.
Build the cache once for the fixed failing seed pool and reuse it while the
request processes all seed path segments. Discard it before any optimization
step that can mutate placement or routing, before loading a different DCP, or
before reusing a different RapidWright `Design` instance.

Fallback branch recovery may use:

```text
NetTools.getNodeTrees(net)
or
net.getPIPs() with a manual reverse adjacency map
```

Manual route recovery must remain scoped to one routed net. It must not search
the whole design graph.

## Required RPC Shape

Add a focused worker method with a clear name, for example:

```text
extract_path_group_seed_branches
```

Keep this method separate from existing candidate-group enrichment until the new
contract is stable.

### Request payload

The request payload should include:

```text
checkpoint
  path
  byte_count
  sha256

seed_paths
  seed path id
  path rank
  slack
  ordered timing net segments
    path id
    segment index
    net name
    timing source pin
    timing sink pin

limits
  max_net_pips_for_branch_extraction or equivalent
  max_branch_walk_pips or equivalent
  optional diagnostic/resource emit caps
```

Use existing `CheckpointIdentity` / checkpoint fingerprint style from the
Python worker client. The Java worker must validate that the currently loaded
RapidWright design matches the requested checkpoint identity before inspecting
routes.

Reject malformed request payloads before route extraction. Do not silently drop
segments with missing path IDs, net names, source pins, sink pins, or segment
indices.

### Worker behavior

For each timing net segment:

1. Resolve the Vivado net name to a RapidWright `Net`.
2. Resolve the timing source pin when possible.
3. Resolve the timing sink pin to a RapidWright `SitePinInst`.
4. Recover the branch using `DesignTools.getConnectionPIPs(sinkSitePinInst)` or
   equivalent cached per-net reverse-node logic.
5. Serialize deterministic branch resource names.
6. Return `resolved` or a specific unresolved reason.

Route recovery must be per net. Do not walk the full device graph and do not
search the whole design for nearby resources.

For zero-PIP or site-internal segments, do not invent inter-site PIP evidence.
Return `unresolved` with `site_internal_only` or `no_pips`, whichever best
matches the local RapidWright state, and include useful deterministic segment
metadata.

If a net or branch exceeds a configured work limit, return `unresolved` with
`budget_limited`. Do not emit a partial branch as if it were complete.

### Response payload

Return a structured report with a stable schema name, for example:

```text
rapidwright_path_group_branch_extraction_v1
```

The response must include:

```text
schema_version
status
source = RapidWright routed DCP
checkpoint identity/path
requested seed path count
requested segment count
resolved segment count
unresolved segment count
segments
cache metrics
limits used
```

Each segment result must include:

```text
path_id
path_rank
segment_index
net_name
source_pin
sink_pin
branch_status = resolved | unresolved
```

For unresolved segments, include one of these reasons:

```text
sink_pin_unresolved
source_pin_unresolved
net_unresolved
no_pips
source_unresolved
sink_unresolved
disconnected
site_internal_only
budget_limited
unsupported_route_shape
```

For resolved segments, include deterministic resources such as:

```text
pip_names
node_names, if useful
net_name
source_pin
sink_pin
segment_index
branch_pip_count
branch_node_count
net_pip_count
```

Worker cache metrics should include at least:

```text
route_map_cache_hits
route_map_cache_misses
branch_cache_hits
branch_cache_misses
pips_inspected
max_branch_length
```

Use deterministic ordering:

- segment results ordered by seed path rank, then path ID, then segment index,
- PIP/node resource names in sink-to-source branch order or another documented
  stable order,
- summary maps serialized in stable key order when practical.

## Required Python Shape

Add a small Python API for this seam. Clear names would be:

```python
extract_path_group_seed_branches(...)
build_path_group_branch_extraction_payload(...)
validate_path_group_branch_extraction_report(...)
PathGroupBranchExtractionReport  # dataclass or typed mapping
```

Use local naming if there is a better established pattern. Keep the API clearly
separate from old RapidWright candidate-group enrichment and from later
branch-clustering logic.

The Python layer should:

- validate Prompt 2 seed-pool objects contain aligned ordered nets, source pins,
  and sink pins before calling the worker;
- build one timing segment entry per usable net/source/sink triple;
- validate count/cap inputs using the repository's feature extraction limit
  policy, without clamping;
- call the new worker method through `RwWorkerClient`;
- validate the worker response schema, status, segment counts, per-segment
  statuses, unresolved reasons, and cache metrics;
- expose a stable JSON-compatible `to_dict()` artifact shape.

If the seed pool is empty, the API should produce or accept a valid empty branch
extraction report without calling branch recovery for any segment.

If a seed path has malformed per-net segment evidence, reject it instead of
quietly omitting it. Later clustering must not operate on a seed pool whose
segment contract is ambiguous.

## Benchmark Smoke

Add a narrow benchmark exercise for this seam. A clear opt-in flag would be:

```text
--exercise-path-group-branch-extraction
```

When enabled, the benchmark should:

- require or trigger the Prompt 2 seed-pool export once after the Vivado session
  and RapidWright worker are ready,
- call the new branch-extraction Python API once for that seed pool,
- write a compact artifact such as:

```text
path_group_branch_extraction.json
```

- add a timeline event with a clear operation name, for example:

```text
extract_path_group_seed_branches
```

- record a short status summary in the benchmark summary or case logs.

This smoke should only prove that the seed-pool timing segments can be mapped to
RapidWright branch diagnostics on a real DCP. It must not create path groups,
choose anchors, emit generated Tcl, invoke `phys_opt_design`, or mutate the DCP.

## Out Of Scope

Do not implement later seams in this prompt:

- branch anchor selection,
- match-anchor to legal Vivado `emit_through` resolution,
- branch relation classification between paths and anchors,
- proven/plausible admission,
- low-ambiguity Vivado-object fallback,
- width-capped group creation,
- generated `group_path` Tcl,
- cheap final object resolution for generated path groups,
- full production integration replacing old exact-selector groups,
- controller-loop changes,
- physopt recipe changes,
- DCP loading/checkpoint ownership changes outside the existing worker protocol.

Do not remove old `enrich_candidate_path_groups` behavior. Existing exact
selector artifacts and worker features must keep working.

## Likely Files To Change

Expected code changes:

- `java/rw_worker/src/main/java/com/fpl26/rw/RwWorkerServer.java`
  - Add a new method dispatch case.
- A new focused Java service, for example:
  - `java/rw_worker/src/main/java/com/fpl26/rw/PathGroupBranchExtractionService.java`
  - Keep it small and independent of old candidate-group enrichment.
- `src/fpl26_agent/sessions/rw_worker_client.py`
  - Add the worker client method and response validation hook.
- A focused Python feature module if useful, for example:
  - `src/fpl26_agent/features/path_group_branch_extraction.py`
  - Payload construction, dataclasses, validation, and artifact serialization.
- `tools/feature_extraction/feature_extraction_benchmark.py`
  - Add the opt-in branch extraction smoke/artifact path.
- Focused unit tests, likely:
  - `tests/unit/test_path_group_branch_extraction.py`
  - additions to `tests/unit/test_rw_worker_client.py`
  - additions to `tests/unit/test_worker_feature_source.py`

Possible small changes:

- `src/fpl26_agent/feature_extraction_limits.py`
  - Only if named branch-extraction limit policies are cleaner than reusing
    existing RapidWright route branch limits.
- `tools/feature_extraction/README.md`
  - Only if you add a user-facing benchmark flag that needs one-line
    documentation.
- `tests/unit/test_feature_extraction_timeline.py`
  - Only if timeline expectations need a narrow update.

Any additional file change must be justified in the final response and must
stay tied to Prompt 3.

## Unit Test Requirements

Add focused tests for the new RPC contract.

Cover at least:

- Python payload builder accepts a valid Prompt 2 seed-pool export and emits
  one segment per aligned net/source/sink triple.
- Python payload builder rejects malformed or misaligned segment arrays.
- Python public API rejects invalid/oversized branch extraction limits before
  calling the worker.
- Python response validator accepts a valid report with:
  - one resolved segment,
  - one unresolved segment,
  - cache metrics,
  - matching requested/resolved/unresolved counts.
- Python response validator rejects:
  - missing schema/header fields,
  - unknown `branch_status`,
  - unknown unresolved reason,
  - mismatched segment counts,
  - resolved segment with no deterministic branch resources,
  - partial branch evidence reported as resolved after a budget limit.
- `RwWorkerClient` sends the new worker method name and validates the response.
- Java source/worker contract confirms:
  - `RwWorkerServer` exposes the new method,
  - checkpoint identity is checked with `requireCurrentForIdentity` or an
    equivalent strict check before route inspection,
  - route recovery is scoped to `net.getPIPs()` / per-net route maps,
  - no whole-device route graph walk is introduced,
  - cache metrics are emitted.
- Java/unit-level or source-level coverage for:
  - missing net -> `net_unresolved`,
  - missing/unmapped sink pin -> `sink_pin_unresolved` or `sink_unresolved`,
  - no PIPs/site internal case -> `no_pips` or `site_internal_only`,
  - budget limit -> `budget_limited`,
  - repeated segments on the same net exercise cache-hit reporting.

Run focused tests:

```powershell
python -m pytest tests\unit\test_path_group_branch_extraction.py tests\unit\test_rw_worker_client.py tests\unit\test_worker_feature_source.py -q
```

Also run Prompt 1/2 focused regressions if those tests exist:

```powershell
python -m pytest tests\unit\test_path_group_creation.py tests\unit\test_vivado_timing_seed_pool.py -q
```

Run timeline/limit tests if you add or change flags/limit policies:

```powershell
python -m pytest tests\unit\test_feature_extraction_limits.py tests\unit\test_feature_extraction_timeline.py -q
```

Do not run the full unit suite unless a focused failure indicates broader
fallout.

## Lightweight Benchmark Requirement

Run one small feature extraction benchmark smoke with branch extraction enabled.
Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` if the preferred
DCP is unavailable.

Example command, assuming the suggested flag names:

```powershell
$stamp = Get-Date -Format "yyyyMMddTHHmmss"
python tools\feature_extraction\feature_extraction_benchmark.py `
  --filter vexriscv_re-place_2025.1 `
  --max-dcps 1 `
  --compile-worker auto `
  --output-dir "tools\feature_extraction\outputs\prompt_3_branch_extraction_$stamp" `
  --max-paths 50 `
  --nworst 3 `
  --top-k-candidate-groups 3 `
  --selector-validation-max-paths 10 `
  --selector-validation-nworst 10 `
  --path-group-validation-max-paths 10 `
  --path-group-validation-nworst 10 `
  --timing-path-branch-pair-scan-limit 64 `
  --timing-path-segment-fallback-limit 8 `
  --rw-max-net-pips-for-branch-geometry 4096 `
  --rw-max-branch-walk-pips 1024 `
  --rw-hot-net-evaluation-limit 5 `
  --rw-max-hot-net-sink-pins 128 `
  --exercise-path-group-seed-pool-export `
  --exercise-path-group-branch-extraction
```

If Prompt 2 used a different seed-pool flag name, use that local name and record
the exact command in the final response.

Do not add `--exercise-physopt-integration`.

Do not add `--save-output-dcp` unless needed to debug a failure.

Real Vivado/RapidWright benchmark runs may require outside-sandbox execution.
Follow `AGENTS.md`: request approval rather than silently replacing the real
benchmark with a dry run.

Inspect:

- benchmark exit status,
- case `logs/timeline.md`,
- `path_group_seed_pool_export.json`,
- new `path_group_branch_extraction.json`,
- existing `candidate_path_group_snapshot.json`,
- existing `vivado_critical_paths.json`,
- existing `rapidwright_enrichment.json` when the old production flow writes it,
- existing `final_feature_matrix.json`.

Success for this prompt means:

- the new branch artifact exists and parses as JSON,
- requested segment count matches the Prompt 2 seed-pool timing segments,
- resolved plus unresolved segment counts match requested segment count,
- unresolved segments carry explicit allowed reasons,
- resolved segments carry deterministic PIP/resource evidence,
- cache metrics are present and non-suspicious,
- repeated nets, when present in the seed pool, show route-map or branch cache
  reuse,
- `pips_inspected` and `max_branch_length` are plausible for the DCP rather than
  hard-coded zeros,
- existing old production exact-selector artifacts still write,
- no DCP loading, checkpoint, runtime, or physopt behavior changed.

If the benchmark seed pool is empty because the selected DCP has no failing
setup paths, the branch artifact may be empty only if the seed-pool artifact
also proves zero failing seed paths. Prefer another small DCP with failing paths
before treating an empty smoke as sufficient.

If real tools or DCPs are unavailable, document the environment blocker in the
final response. Do not claim benchmark proof from a skipped run or dry run.

## Failure Handling

Do not delete, skip, or weaken failing tests or benchmark validations merely to
make the run pass.

A failing check should generally be preserved and the implementation fixed when
it still represents intended behavior.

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

Benchmark failures must be investigated. Do not ignore failures that affect the
seed-pool export, RapidWright branch extraction, parser validation, worker
dispatch, cache metrics, existing exact-selector artifacts, imports, or
benchmark artifact writing.

## Internet And Documentation

Internet use is allowed whenever useful. You may consult online documentation,
upstream source references, API docs, tool manuals, issue trackers, examples, or
other authoritative sources to verify implementation details.

For this prompt, verify external behavior when it affects correctness:

- RapidWright `DesignTools.getConnectionPIPs(SitePinInst)` behavior and limits.
- RapidWright `Net.getPIPs()`, `Net.getSource()`, `Net.getSinkPins()`, and
  `SitePinInst.getConnectedNode()` behavior.
- RapidWright `NetTools.getNodeTrees(net)` if you use it as a fallback.
- The most reliable local way to map Vivado logical pin names to RapidWright
  `SitePinInst` objects.

Prefer official RapidWright Javadocs or upstream RapidWright source when
available. Do not rely on memory for RapidWright API behavior. Mention any
external sources used in the final response.

## Completion Criteria

You may finish only when:

- the RapidWright worker exposes the focused branch-extraction RPC,
- the RPC validates checkpoint identity before route inspection,
- request payloads are derived from Prompt 2 seed path timing segments,
- per-net route-map and branch-result caching exists with emitted metrics,
- route recovery is scoped to routed nets and never walks the full device graph,
- resolved/unresolved segment statuses and allowed unresolved reasons are
  implemented,
- deterministic branch resource names are emitted for resolved segments,
- the Python public API, payload builder, response validator, and artifact
  serialization are implemented,
- the benchmark opt-in writes `path_group_branch_extraction.json` or the chosen
  equivalent artifact,
- changes are limited to the files required for Prompt 3,
- relevant requirements from `context.md` are preserved,
- any external RapidWright API behavior used by the implementation has been
  verified,
- focused unit tests pass,
- the lightweight benchmark branch-extraction smoke passes, or a real
  environment blocker is investigated and reported,
- benchmark outputs/logs are inspected when the benchmark runs,
- existing old exact-selector production artifacts still work,
- no known prompt-related regressions remain unexplained,
- no stale TODOs remain in implemented code paths,
- the final response summarizes what changed, how it was verified, what sources
  or docs were used, and what remains intentionally deferred to later prompts.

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