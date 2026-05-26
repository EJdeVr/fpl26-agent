Prompt 1

First, read agents.md. Then rebuild the project context needed for this prompt, assuming prior conversation context has been compacted or lost.

## Bound User-Facing Feature Extraction Limits

Implement scale-opt Prompt 1 from `docs/feature_extraction_reimplementation/scale_opt_context.md`: add production hard maximums for user-facing feature extraction limits so oversized configuration values cannot multiply Vivado timing queries and RapidWright enrichment work without bound.

This prompt is about the scale issue:

```text
High: User-facing caps have no hard maximum.
extraction.py, feature_extraction_benchmark.py, and config.py only require positive values
for path counts, top-K groups, and validation limits. Large config values can multiply
Vivado timing queries and RapidWright enrichment cost.
Fix: add production maximums for max_paths, nworst, top_k_candidate_groups,
validation counts, and runtime critical_path_count, with explicit errors or
clamping diagnostics.
```

The key rule for all scale-opt work applies here: if anything is truncated, capped, clamped, source-limited, or not fully computed, it must stand out in logs and it must also be present in the final evidence-first feature snapshot so the LLM can know the evidence was bounded. Do not silently replace a requested large limit with a smaller value.

This prompt depends on the evidence-first feature extraction implementation from Prompts 0 through 17. If runtime measurement still uses the old flat feature snapshot, if the feature extraction benchmark cannot produce `global_context` plus `candidate_path_group_snapshot`, or if candidate groups/selector validation/RapidWright enrichment are missing, stop and report the prerequisite gap. Do not create a parallel extractor, benchmark-only validation path, or new schema family.

## What This Prompt Is For

The current feature extraction path is bounded by default values, but the user-facing knobs can still be set to arbitrarily large positive integers:

- `FeatureEvidenceExtractionConfig.max_paths`
- `FeatureEvidenceExtractionConfig.nworst`
- `FeatureEvidenceExtractionConfig.top_k_candidate_groups`
- `FeatureEvidenceExtractionConfig.selector_validation_max_paths`
- `FeatureEvidenceExtractionConfig.selector_validation_nworst`
- `FeatureEvidenceExtractionConfig.path_group_validation_max_paths`
- `FeatureEvidenceExtractionConfig.path_group_validation_nworst`
- runtime/config `feature_extraction.critical_path_count`
- benchmark CLI equivalents such as `--max-paths`, `--nworst`, `--top-k-candidate-groups`, selector-validation limits, and path-group-validation limits

These values multiply work:

- `max_paths` and runtime `critical_path_count` bound Vivado contest critical-path collection and production timing export.
- `nworst` changes Vivado `get_timing_paths` request breadth.
- `top_k_candidate_groups` controls how many groups progress into validation and RapidWright enrichment.
- selector-validation limits run per emitted selector.
- path-group-validation limits run per generated Vivado group.
- branch splitting can cause additional selector/path-group validation and a second RapidWright enrichment pass when candidate groups are replaced.

After this prompt:

- Every public/user-facing feature-extraction count has a production maximum.
- Oversized values fail fast with actionable errors, or are clamped only through an explicit, documented clamp path with diagnostics.
- Runtime measurement validates `critical_path_count` before issuing Vivado timing queries.
- The feature extraction benchmark validates CLI limits before launching Vivado or RapidWright.
- Production extractor config validation cannot be bypassed through mapping-based config objects.
- Direct lower-level helper calls remain protected enough that they cannot accidentally issue unbounded Vivado queries.
- The final LLM-facing evidence snapshot includes the effective extraction limits, hard maximums, and any requested-vs-effective cap/clamp diagnostics.
- Benchmark summary/logs make configured limits and any cap/clamp decision visible.

This is a limit-policy seam. It is not the prompt for capping individual ordered path object lists or Java route traversal internals.

## Relevant Architecture Context

Preserve these constraints from the feature extraction reimplementation:

- Vivado owns timing truth, timing path ordering, setup/hold classification, and Vivado path-group validation.
- RapidWright provides physical/routing evidence for Vivado-selected candidate groups; RapidWright must not decide criticality.
- The LLM receives evidence, not root-cause labels, action scores, heuristic scores, or recommended actions.
- Candidate path groups remain deterministic, top-K, emitted in current criticality order, and use stable `pg_...` IDs derived from canonical selectors rather than rank.
- The top-level runtime feature object remains evidence-first and contains `global_context` plus `candidate_path_group_snapshot`.
- The candidate snapshot continues to use `candidate_path_groups`, not `anchor_candidate_group` or `related_candidate_groups`.
- Cross-group context remains reference-to-other only from `current_most_critical_group_id`.
- Use `net_delay_percent`, not `route_delay_percent` or old flat delay-fraction fields.
- Keep Vivado congestion evidence separate from RapidWright route-pressure evidence.
- Do not expose legacy flat fields such as `congestion_score`, `route_fragility_score`, `pathology_guess`, `pathology_confidence`, `net_delay_fraction_top20_mean`, or `logic_delay_fraction_top20_mean`.
- Do not send full netlists, full PIP dumps, all constraints, all paths, or all high-fanout nets.

The final feature snapshot must remain shaped around:

```json
{
  "schema_version": "llm_physopt_feature_snapshot_v2",
  "benchmark_id": "example",
  "global_context": {
    "schema_version": "llm_physopt_global_context_v2",
    "analysis_scope": {},
    "baseline_timing": {},
    "critical_sample_distribution": {},
    "physical_pressure": {},
    "vivado_congestion_summary": {},
    "rapidwright_routing_pressure_summary": {},
    "global_fanout_context": {},
    "optimization_blockers": {},
    "previous_attempts": []
  },
  "candidate_path_group_snapshot": {
    "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
    "iteration": 0,
    "target_clock": "clk_fpl26contest",
    "current_most_critical_group_id": "pg_...",
    "candidate_path_groups": [],
    "cross_group_context": {}
  }
}
```

This prompt may add a compact `feature_extraction_limits`, `extraction_limits`, or similarly named evidence-limit object to the final LLM-facing snapshot. If you choose a top-level field, update the corresponding contract/schema. If you place it under an existing object such as `global_context.analysis_scope`, make sure it remains visible in `final_feature_extraction.json` and runtime `measurement.feature_snapshot.to_dict()`.

## Required Reading

Read only the relevant parts:

- `AGENTS.md`: project objective, Vivado/RapidWright authority split, schema/config discipline, benchmark expectations, and code hygiene rules.
- `docs/feature_extraction_reimplementation/scale_opt_context.md`: Prompt 1 boundary and adjacent scale issues that must remain out of scope.
- `docs/feature_extraction_reimplementation/implementation_plan.md`: original Prompts 2 through 5, 7, 12, and 15 only to understand which work is multiplied by these limits.
- `docs/feature_extraction_reimplementation/context.md`: evidence-first model, candidate group contracts, authority split, and do/do-not list.
- `src/fpl26_agent/features/extraction.py`: `FeatureEvidenceExtractionConfig`, mapping coercion, `from_runtime_config`, `to_dict`, and the production extraction orchestration.
- `tools/feature_extraction/feature_extraction_benchmark.py`: CLI args, positive-only validation, benchmark summary, runtime smoke mode, and how extraction config is constructed.
- `src/fpl26_agent/config.py`: `FeatureExtractionConfig`, YAML config loading, benchmark override validation, and `feature_extraction.critical_path_count`.
- `src/fpl26_agent/runtime/measurement.py`: runtime `critical_path_count` handling before Vivado contest critical-path collection and production feature extraction.
- `src/fpl26_agent/features/vivado_timing.py`: public timing export and selector-validation helper validation.
- `src/fpl26_agent/features/vivado_path_groups.py`: generated group-path validation helper validation.
- `configs/default.yaml`: current default `feature_extraction` values.
- `tools/feature_extraction/README.md`: current focused benchmark command and artifact family.

Useful supporting files only if direct inspection shows they are needed:

- `src/fpl26_agent/controller.py`: pass-through of `critical_path_count` into runtime measurement.
- `src/fpl26_agent/features/global_context.py`: if you decide the LLM-facing limit metadata belongs in `global_context.analysis_scope`.
- `schemas/global_context.schema.json` or another current schema: only if the chosen LLM-facing metadata location requires a schema update.

Keep changes narrowly scoped to this prompt. If you must edit another file, explain why in the final response.

## Documentation And API Verification

This prompt mostly changes local config/validation behavior. External Vivado/RapidWright research is normally not required.

If you change a Vivado command, RapidWright worker request, checkpoint behavior, or serialization contract in a way that depends on external tool behavior, verify the exact API first. Use local docs before browsing:

- `docs/api_refs/vivado/timing_reports.md`
- `docs/api_refs/vivado/method_cards/timing_path_export.md`
- `docs/api_refs/vivado/session_and_checkpointing.md`

You may use official documentation, installed tool help, upstream source references, API docs, tool manuals, issue trackers, examples, or other authoritative external sources whenever useful. Do not rely on memory for external APIs or tool behavior.

## Implementation Guidance

### 1. Define A Single Production Limit Policy

Add one central production limit policy for feature extraction counts. Prefer a small dataclass, constants object, or helper module used by all entry points rather than scattered literals.

The policy must cover at least:

- `max_paths`
- `nworst`
- `top_k_candidate_groups`
- `selector_validation_max_paths`
- `selector_validation_nworst`
- `path_group_validation_max_paths`
- `path_group_validation_nworst`
- runtime/config `critical_path_count`

Choose conservative maximums that preserve current defaults and ordinary small benchmark use while preventing accidental runaway runs. Document the rationale in code or prompt-facing diagnostics, not in a loose historical note.

Do not add hard maximums for unrelated action recipe parameters in this prompt. Other recipes already have their own cap semantics and are outside this seam unless they directly bypass feature extraction limits.

### 2. Reject Or Explicitly Clamp, Never Silently Clamp

Use explicit errors as the default behavior for oversized values. This is the clearest hard-maximum behavior and avoids surprising the runtime by doing less than requested.

If you decide a specific path must clamp for compatibility, it must:

- preserve the original requested value,
- record the effective value,
- record the hard maximum,
- record the reason for clamping,
- make the clamp visible in logs/benchmark summary,
- and include the clamp diagnostics in the final LLM-facing feature snapshot.

Do not silently do `min(requested, max_allowed)` without traceability.

### 3. Validate Every Public Entry Point

Update validation at all public/user-facing entry points:

- YAML config loading in `config.py` for `feature_extraction.critical_path_count`.
- benchmark CLI validation in `feature_extraction_benchmark.py`.
- `FeatureEvidenceExtractionConfig.__post_init__`.
- `_coerce_config(...)` in `features/extraction.py`.
- `FeatureEvidenceExtractionConfig.from_runtime_config(...)`.
- runtime `measure_current_best(...)` before it calls Vivado contest critical-path queries.
- direct helper functions that accept query counts, including `export_vivado_critical_paths(...)`, `validate_candidate_selectors(...)`, and `validate_vivado_path_groups(...)`, enough to prevent bypassing the central policy.

Validation must reject:

- zero or negative values,
- booleans,
- non-integers,
- non-finite values,
- oversized values above the hard maximum,
- contradictory relationships if you introduce any, such as `top_k_candidate_groups > max_paths` or validation `nworst` greater than its corresponding `max_paths`.

Only add relationship constraints when they reflect actual intended behavior. Do not create arbitrary incompatibilities that break valid Vivado usage.

### 4. Surface Effective Limits In The Final Feature Snapshot

Every successful extraction should include a compact LLM-facing limits object. It should answer:

- Which feature extraction limits were requested?
- Which values were used effectively?
- What hard maximum applies to each value?
- Was any value clamped?
- Was any requested value rejected before extraction?
- Which values bound Vivado timing export, selector validation, path-group validation, candidate group count, and runtime critical-path collection?

Example shape:

```json
"feature_extraction_limits": {
  "source": "fpl26_agent.features.extraction",
  "status": "within_hard_limits",
  "policy": "oversized values fail fast unless an explicit clamp path records requested/effective values",
  "limits": {
    "max_paths": { "requested": 200, "effective": 200, "hard_max": 512, "clamped": false },
    "nworst": { "requested": 10, "effective": 10, "hard_max": 64, "clamped": false },
    "top_k_candidate_groups": { "requested": 5, "effective": 5, "hard_max": 8, "clamped": false },
    "selector_validation_max_paths": { "requested": 30, "effective": 30, "hard_max": 64, "clamped": false },
    "selector_validation_nworst": { "requested": 30, "effective": 30, "hard_max": 64, "clamped": false },
    "path_group_validation_max_paths": { "requested": 20, "effective": 20, "hard_max": 64, "clamped": false },
    "path_group_validation_nworst": { "requested": 20, "effective": 20, "hard_max": 64, "clamped": false },
    "runtime_critical_path_count": { "requested": 64, "effective": 64, "hard_max": 512, "clamped": false }
  }
}
```

Use the existing schema style and field names that fit the codebase. The exact shape may differ, but the final feature object in `final_feature_extraction.json` and runtime `feature_snapshot.to_dict()` must clearly expose requested/effective/hard-max values.

If extraction fails because a value is oversized, no final feature snapshot may exist. In that case, the error, benchmark failure artifact, or benchmark summary must clearly name the offending field, requested value, and hard maximum.

### 5. Make Limits Visible In Benchmark Logs And Artifacts

Update the feature extraction benchmark so configured limits are visible in the aggregate summary and case status. The summary should include:

- requested CLI/config values,
- effective values,
- hard maximums,
- clamp/reject policy,
- any clamp diagnostics if a clamp path exists,
- failure details for oversized values before tool launch.

The benchmark must validate these values before starting Vivado or RapidWright. An oversized `--max-paths` or `--top-k-candidate-groups` should fail fast without a long real-tool run.

### 6. Preserve Runtime And Evidence Semantics

The runtime should still:

- collect contest metrics and bounded critical paths,
- run the production evidence extractor,
- expose `measurement.feature_snapshot.to_dict()` as evidence-first,
- keep Vivado and RapidWright sessions synchronized to the official checkpoint,
- and avoid old flat feature fallback behavior.

The new limit policy must not change:

- Vivado timing authority,
- candidate group stable IDs,
- current criticality ordering,
- selector validation semantics,
- group-path validation semantics,
- RapidWright enrichment authority boundaries,
- physopt candidate-group integration,
- previous-attempt semantics.

## Error Handling

Fail loudly for prompt-related contract errors:

- an oversized value reaches a Vivado query helper,
- benchmark CLI accepts a value above the production maximum,
- runtime `critical_path_count` exceeds the production maximum before metrics collection,
- mapping-based config coercion bypasses maximum validation,
- `FeatureEvidenceExtractionConfig.to_dict()` omits effective limit metadata,
- final feature snapshot omits LLM-facing limit metadata for a completed extraction,
- benchmark summary omits hard maximums/effective values,
- JSON output contains non-finite values,
- old flat feature fields are reintroduced.

If you implement any clamp path, the absence of clamp diagnostics is a contract error.

## Determinism And Compatibility

- Keep defaults compatible with current normal runs unless there is clear evidence a default itself is unsafe.
- Keep benchmark CLI names stable where possible.
- Keep runtime config keys stable where possible.
- Do not require users to provide new config fields just to keep existing default behavior.
- JSON output must remain deterministic, finite, and bounded.
- Do not change generated candidate group IDs or ordering.
- Do not add root-cause labels, action scores, or recommendations.

## Out Of Scope

Do not implement the other scale-opt issues here:

- Prompt 2: capping ordered pins/cells/nets and branch records per timing path.
- Prompt 3: adding branch-pair budgets and segmented-net fallback budgets in Tcl branch extraction.
- Prompt 4: capping per-group ordered path payloads and branch observations before calling Java.
- Prompt 5: ranking Java route-branch candidates before expensive route traversal.
- Prompt 6: bounding full route graph construction for high-fanout nets.
- Prompt 7: capping hot-net sink scans.
- Prompt 8: route-pressure caching or candidate-window pressure proxies.
- broader shared caches, parallel workers, or controller runtime optimization.

Do not use this prompt to redesign feature extraction schemas, physopt actions, planner behavior, or RapidWright enrichment internals except as necessary to surface the limit policy.

## Benchmark And Verification

Do not run the full recipe portfolio benchmark. Do not run the full unit-test suite unless you add or update a focused test file and need to run that file. Do not inspect broad test suites.

Run focused compile checks:

```powershell
python -m compileall -q src\fpl26_agent tools\feature_extraction
```

Add or update narrow prompt-specific checks for:

- `FeatureEvidenceExtractionConfig` accepts defaults and rejects values above hard maxima.
- mapping-based config coercion cannot bypass maxima.
- benchmark CLI validation rejects oversized limits before tool startup.
- runtime `critical_path_count` validation occurs before Vivado critical-path collection.
- final snapshot serialization includes LLM-facing limit metadata for normal values.
- any clamp path records requested/effective/hard-max values and appears in final feature output.

Run a small real feature extraction benchmark with normal defaults. Prefer `vexriscv_re-place_2025.1`; use `amd_mini-isp_2025.1` only if the first input is unavailable or if you need a second small confirmation.

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt01_limits_default --compile-worker auto
```

Also run a fast oversized-limit rejection check. Adapt the exact value to be greater than the implemented hard maximum:

```powershell
python tools\feature_extraction\feature_extraction_benchmark.py --filter vexriscv_re-place_2025.1 --max-dcps 1 --output-dir tools\feature_extraction\outputs\scale_opt_prompt01_limits_reject --compile-worker never --max-paths <HARD_MAX_PLUS_ONE>
```

The rejection check should fail before Vivado/RapidWright startup and should report the offending field, requested value, and hard maximum. If you implement an explicit clamp mode instead of rejection for any path, run a targeted check proving the clamp diagnostics appear in the final feature snapshot and benchmark summary.

Inspect outputs, not just exit codes. Passing behavior requires:

- `final_feature_extraction.json` exists for the normal benchmark.
- It contains `global_context` and `candidate_path_group_snapshot`.
- It includes LLM-facing feature extraction limit metadata with requested/effective/hard-max values.
- `global_context.schema_version == "llm_physopt_global_context_v2"`.
- `candidate_path_group_snapshot.schema_version == "llm_physopt_candidate_path_group_snapshot_v2"`.
- Candidate groups keep stable `pg_...` IDs.
- `current_most_critical_group_id` names an emitted group when candidates exist.
- Benchmark summary includes configured limits and hard maximums.
- The oversized-limit check fails fast or emits explicit clamp diagnostics, according to the implemented policy.
- Logs do not show Vivado or RapidWright startup for a reject-before-tools oversized value.
- No old flat primary fields appear in LLM-facing output.

If real Vivado/RapidWright tools or DCPs are unavailable, report that as an environment blocker. Do not claim real-tool benchmark proof from dry runs, skipped runs, or synthetic mocks.

## Regression Examples

These are regressions:

- A user can set `--max-paths 1000000` and the benchmark starts Vivado.
- YAML `feature_extraction.critical_path_count` can exceed the production maximum and reach `measure_current_best`.
- `_coerce_config(...)` accepts mapping values that bypass `FeatureEvidenceExtractionConfig` hard maxima.
- `export_vivado_critical_paths(...)`, `validate_candidate_selectors(...)`, or `validate_vivado_path_groups(...)` can be called directly with huge counts and issue a Vivado command.
- A value is silently clamped with no requested/effective/hard-max diagnostics.
- The final feature snapshot does not tell the LLM what extraction limits bounded the evidence.
- Benchmark summaries omit configured hard limits.
- Candidate group IDs or ordering change because of limit metadata plumbing.
- Old flat fields or root-cause/action-score semantics are reintroduced.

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

Benchmark failures must be investigated. Do not ignore failures that affect limit validation, fail-fast behavior, runtime measurement, evidence-object serialization, benchmark artifacts, or LLM-facing limit visibility.

## Completion Criteria

You may finish only after:

- production hard maximums exist for all feature-extraction user-facing count limits listed in this prompt,
- oversized values fail fast or are explicitly clamped with diagnostics,
- runtime `critical_path_count` is validated before Vivado timing queries,
- benchmark CLI values are validated before Vivado/RapidWright startup,
- mapping-based and object-based extraction configs share the same limit policy,
- completed final feature snapshots expose requested/effective/hard-max extraction limits to the LLM,
- benchmark summaries/logs make configured hard maxima and any clamp/reject condition visible,
- changes are limited to files required for this prompt,
- all relevant context from `scale_opt_context.md` has been respected,
- any external API/tool behavior touched by the implementation has been verified,
- focused compile checks pass,
- focused prompt-specific checks pass,
- a lightweight feature extraction benchmark with normal limits passes,
- an oversized-limit rejection or clamp-diagnostics check passes,
- outputs/logs/artifacts have been inspected for the invariants above,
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
