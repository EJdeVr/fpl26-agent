# Chunk 2 Prompt: Python Propagation, Validation, Snapshot, Caching

You are implementing **chunk 2** of the feature-enrichment work for `fpl26-agent`.

Chunk 1 should have made the Java RapidWright worker emit two new per-candidate-group evidence blocks in the RapidWright enrichment artifact:

```text
worst_path_structure
critical_net_reuse
```

Your job in this chunk is to make the Python side accept that Java evidence, validate it strictly, merge it into the internal candidate path group snapshot, and preserve cache correctness. This chunk is not the final LLM prompt projection chunk, but it must leave the enriched snapshot in a shape that chunk 3 can project without inventing new extraction flows.

A field merely existing is not enough. The benchmark must prove that the fields are present, have values that make sense, and survive the production feature-extraction path. Do not hide implementation mistakes behind `unavailable`, `could_not_calculate`, broad empty buckets, or best-effort swallowing. If Java emits malformed evidence, Python should fail loudly at the enrichment boundary or strict extraction validation boundary with a useful error.

## First Read

Before editing, read these files in this order:

1. `AGENTS.md`
   - Follow the current architecture and testing contract.
   - The Python runtime is the control plane.
   - Vivado is signoff truth.
   - RapidWright evidence guides planning but is not signoff truth.
   - Do not edit `docs/legacy*`, `docs/api_refs`, `docs/sources`, `tools/phase6`, or `tools/phase7`.
   - For real benchmark runs, request outside-sandbox execution each time so Vivado and Java can start.

2. `docs/feature_enrichment/chunk_1_rapidwright_internal_evidence_prompt.md`
   - Confirm the exact Java evidence contract this chunk expects.
   - In particular, chunk 1 should compute `worst_path_structure` from the current absolute worst seed path and `critical_net_reuse` from covered seed path net recurrence.

3. `src/fpl26_agent/features/enrichment/rapidwright_mapping.py`
   - This is the main owner for this chunk.
   - Read:
     - `RAPIDWRIGHT_ENRICHMENT_SCHEMA`
     - `validate_rapidwright_enrichment_report(...)`
     - `_validate_geometry_block(...)`
     - `_validate_worst_path_routing_block(...)`
     - `_validate_route_branch(...)`
     - `_validate_route_branch_summary(...)`
     - `_finite_number(...)`
     - `_non_negative_int(...)`
     - `_validate_finite_json(...)`
     - `apply_rapidwright_enrichment_to_snapshot(...)`
   - Reuse existing validation style and helper functions. Add small helpers where they reduce duplication. Do not create a second independent enrichment validator.

4. `src/fpl26_agent/features/extraction.py`
   - Read where RapidWright mapping/enrichment artifacts are produced, stored, applied, and validated.
   - Read `_validate_final_candidate_group_shape(...)`.
   - This strict validation path enumerates required enriched group fields. Extend it so extraction fails if Java or Python omitted the new evidence.

5. `src/fpl26_agent/features/contracts.py`
   - Read `CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION`.
   - Read `schema_contracts_summary()`.
   - The candidate snapshot schema changes in this chunk because the enriched snapshot gains new required fields.

6. `src/fpl26_agent/features/views/group_view.py`
   - Read `GROUP_FEATURE_VIEW_SCHEMA_VERSION`.
   - Read `project_group_feature_entry(...)`.
   - Read `_project_group_summary(...)`, `_project_group_routing(...)`, and `_cell_bbox_tiles(...)`.
   - Chunk 3 will do the final projection, but this chunk may need to coordinate schema-version bumps or leave a precise TODO if the final projection bump is intentionally deferred.

7. `src/fpl26_agent/features/llm_matrix.py`
   - Read `LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION`.
   - Read `build_llm_candidate_path_group_snapshot(...)`.
   - Chunk 3 will update the final LLM-facing matrix. Do not modify final projection unless necessary for cache correctness, but understand which schema version must be bumped before stale LLM views can be reused.

8. `src/fpl26_agent/features/core/design_state.py`
   - Read `FeatureStageKey`.
   - Read `stable_fingerprint(...)`, `feature_config_fingerprint(...)`, and `schema_fingerprint(...)`.
   - The cache key already includes design state, stage, config fingerprint, schema fingerprint, and dependency fingerprints.

9. `src/fpl26_agent/features/core/provider.py`
   - Read `_cached_view(...)` and `_stage_key(...)`.
   - Read the cached stages for:
     - `full_production`
     - `group_features`
     - `most_critical_group_features`
     - LLM/global/candidate matrix stages if present in your current tree.
   - Verify which schema constants are used in cache keys.

10. `src/fpl26_agent/features/core/cache.py`
    - Confirm that no new cache system is needed.
    - Confirm cached records are keyed by `FeatureStageKey`.

11. `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupJsonWriter.java`
    - Confirm the Java-side `ENRICHMENT_SCHEMA_VERSION`.
    - Confirm chunk 1 preserved `analysis_cache_metrics`.
    - Confirm Java uses `xmin/xmax/ymin/ymax` or `min_x/max_x/min_y/max_y` consistently for the new bbox.

12. `tools/benchmark/run_recipe_portfolio_benchmark.py`
    - This chunk must be validated through the production benchmark wrapper, not only unit-level checks.

## Online Documentation To Verify First

Use online docs to verify the boundary assumptions before coding:

1. Python JSON documentation:
   https://docs.python.org/3/library/json.html
   - Confirm JSON encoding/decoding behavior and why Python-side validation must reject non-finite numbers before artifacts or cache fingerprints rely on them.
   - The local code already uses finite-value validation and JSON fingerprints with `allow_nan=False`; preserve that discipline.

2. RapidWright `Cell` Javadocs:
   https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html
   - Chunk 2 mostly validates Java output, but the Python validation messages should reflect the Java source of truth.
   - Relevant Java methods for chunk 1 include `Cell.getType()`, `Cell.getBEL()`, `Cell.getBELName()`, and `Cell.getTile()`.

3. RapidWright `BEL` Javadocs:
   https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/BEL.html
   - Chunk 1 may classify cells from BEL names/classes/types. Chunk 2 should validate only the resulting normalized category set, not duplicate Java classification logic in Python.

4. RapidWright `Net` Javadocs:
   https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html
   - `Net.getPins()` returns site pins.
   - `Net.getFanOut()` returns sink count.
   - Chunk 2 should validate `top_net_fanout` as non-negative and internally consistent with zero/nonzero recurrence cases.

5. RapidWright `SitePinInst` Javadocs:
   https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SitePinInst.html
   - `SitePinInst.getTile()` gives the tile for load geometry.

6. RapidWright `Tile` Javadocs:
   https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html
   - `Tile.getColumn()` and `Tile.getRow()` are the absolute tile coordinates used by existing geometry code.
   - The final LLM-facing vector wants `min_x/max_x/min_y/max_y`; current internal RapidWright JSON commonly uses `xmin/xmax/ymin/ymax`.

Do not replace local code reading with documentation assumptions. If the dependency version in the workspace disagrees with online Javadocs, follow the local dependency and record the discrepancy in your final response.

## Expected Input Contract From Chunk 1

Each RapidWright enrichment group should now contain:

```json
{
  "worst_path_structure": {
    "cell_type_counts": {
      "lut": 0,
      "ff": 0,
      "carry": 0,
      "dsp": 0,
      "bram": 0,
      "uram": 0,
      "srl": 0,
      "muxf": 0,
      "other": 0
    },
    "longest_lut_chain": 0,
    "longest_carry_chain": 0,
    "hard_block_counts_on_path": {
      "dsp": 0,
      "bram": 0,
      "uram": 0
    },
    "startpoint_cell_type": "ff",
    "endpoint_cell_type": "ff"
  },
  "critical_net_reuse": {
    "top_net_path_fraction": 0.0,
    "top_net_fanout": 0,
    "top_net_load_bbox_tiles": {
      "xmin": 0,
      "xmax": 0,
      "ymin": 0,
      "ymax": 0
    },
    "top_net_load_spread_tiles": 0
  }
}
```

The internal bbox key names may be `xmin/xmax/ymin/ymax` if that matches the existing RapidWright enrichment style. The final LLM-facing vector in chunk 3 must normalize to:

```json
{
  "min_x": 0,
  "max_x": 0,
  "min_y": 0,
  "max_y": 0
}
```

Do not normalize in multiple places. Prefer one clean Python projection helper in `group_view.py` during chunk 3. In this chunk, keep the internal snapshot consistent with the Java enrichment artifact unless there is already a local helper that standardizes bbox keys.

## Required Work

### 1. Bump The RapidWright Enrichment Schema

Update both sides of the RapidWright enrichment contract:

- Python:
  - `src/fpl26_agent/features/enrichment/rapidwright_mapping.py`
  - Bump `RAPIDWRIGHT_ENRICHMENT_SCHEMA` from the current value, for example `rapidwright_enrichment_v1`, to a new value such as `rapidwright_enrichment_v2`.

- Java:
  - `java/rw_worker/src/main/java/com/fpl26/rw/CandidateGroupConstants.java` or whichever file owns `ENRICHMENT_SCHEMA_VERSION` in the current tree.
  - Bump `ENRICHMENT_SCHEMA_VERSION` to the same new value.

Reason: the internal RapidWright enrichment artifact shape changed. Without this bump, a stale artifact or stale cached result could satisfy the old schema while lacking the new required evidence.

Do not bump unrelated schemas by habit. Bump only the schema versions whose output shapes or cache-visible projections change in this chunk, and document any deferred bump required by chunk 3.

### 2. Validate `worst_path_structure` In `rapidwright_mapping.py`

Extend `validate_rapidwright_enrichment_report(...)` so every `candidate_groups[]` entry requires and validates `worst_path_structure`.

Add a focused helper such as:

```python
def _validate_worst_path_structure_block(
    structure: Mapping[str, Any],
    field: str,
) -> None:
    ...
```

The helper must validate:

- `cell_type_counts` is an object.
- `cell_type_counts` has all and only these keys unless there is a strong compatibility reason to allow extras:
  - `lut`
  - `ff`
  - `carry`
  - `dsp`
  - `bram`
  - `uram`
  - `srl`
  - `muxf`
  - `other`
- Every count is a non-negative integer.
- Boolean values do not pass as integers.
- Float values do not pass as integers, even if they are whole numbers.
- `longest_lut_chain` is a non-negative integer.
- `longest_carry_chain` is a non-negative integer.
- `hard_block_counts_on_path` is an object with all and only:
  - `dsp`
  - `bram`
  - `uram`
- Every hard-block count is a non-negative integer.
- `hard_block_counts_on_path["dsp"] == cell_type_counts["dsp"]`
- `hard_block_counts_on_path["bram"] == cell_type_counts["bram"]`
- `hard_block_counts_on_path["uram"] == cell_type_counts["uram"]`
- `longest_lut_chain <= cell_type_counts["lut"]` unless chunk 1 intentionally defines LUT/fabric chain to include `srl` or `muxf`. If it does, document and validate that exact invariant instead.
- `longest_carry_chain <= cell_type_counts["carry"]`.
- `startpoint_cell_type` is one of:
  - `lut`
  - `ff`
  - `carry`
  - `dsp`
  - `bram`
  - `uram`
  - `srl`
  - `muxf`
  - `other`
- `endpoint_cell_type` is one of the same categories.

Do not duplicate Java primitive classification in Python. Python validates the normalized categories emitted by Java. If a category is outside the allowlist, that is a producer bug and should fail.

### 3. Validate `critical_net_reuse` In `rapidwright_mapping.py`

Extend `validate_rapidwright_enrichment_report(...)` so every `candidate_groups[]` entry requires and validates `critical_net_reuse`.

Add a focused helper such as:

```python
def _validate_critical_net_reuse_block(
    reuse: Mapping[str, Any],
    field: str,
) -> None:
    ...
```

The helper must validate:

- `top_net_path_fraction` is a finite number in `[0, 1]`.
- `top_net_fanout` is a non-negative integer.
- `top_net_load_bbox_tiles` is an object.
- `top_net_load_bbox_tiles` is either:
  - internal RapidWright style: `xmin`, `xmax`, `ymin`, `ymax`, or
  - final prompt style: `min_x`, `max_x`, `min_y`, `max_y`.
- Prefer one style internally. If Java uses `xmin/xmax/ymin/ymax`, keep that in the enriched snapshot and normalize later in chunk 3.
- Every bbox coordinate is a non-negative integer.
- `xmin <= xmax` and `ymin <= ymax`, or `min_x <= max_x` and `min_y <= max_y`.
- `top_net_load_spread_tiles` is a non-negative finite number. Prefer integer if chunk 1 defines it as Manhattan bbox span.
- If chunk 1 defines spread as bbox Manhattan span, validate:
  - `top_net_load_spread_tiles == (xmax - xmin) + (ymax - ymin)`, or the equivalent normalized-key formula.
- Zero/default case consistency:
  - If `top_net_path_fraction == 0.0`, then `top_net_fanout` should be `0`, bbox should be the zero bbox, and spread should be `0`.
  - If `top_net_fanout == 0`, ensure this is either the no-repeated-net/default case or a clearly valid zero-fanout net case described by chunk 1. Do not silently allow contradictory values.
- Nonzero case sanity:
  - If `top_net_path_fraction > 0.0`, it should be finite and positive.
  - If loads were scanned successfully, bbox/spread should not contradict the reported fanout.

Use existing helpers such as `_finite_number(...)`, `_non_negative_int(...)`, and `_validate_finite_json(...)` where possible. Add a small `_fraction(...)` or `_bbox_tiles(...)` helper if that makes the validation clearer.

### 4. Merge The New Evidence Into The Candidate Snapshot

Update `apply_rapidwright_enrichment_to_snapshot(...)` in `rapidwright_mapping.py`.

It already builds lookup maps and merges existing enrichment fields:

- `geometry`
- `worst_path_geometry`
- `worst_path_routing`
- `route_branches`
- `route_branch_geometry_fallbacks`
- `fanout`
- `congestion_and_pressure_overlap`
- `route_branch_summary`
- `mapping_payload_limits`

Add lookup maps for:

```python
worst_path_structure_by_group_id = {
    group["candidate_group_id"]: group["worst_path_structure"]
    for group in enrichment_groups
    if isinstance(group, Mapping)
}

critical_net_reuse_by_group_id = {
    group["candidate_group_id"]: group["critical_net_reuse"]
    for group in enrichment_groups
    if isinstance(group, Mapping)
}
```

Then require both maps for every candidate group, mirroring existing missing-field errors:

```python
if candidate_group_id not in worst_path_structure_by_group_id:
    raise RapidWrightMappingError(
        f"Missing RapidWright worst_path_structure for {candidate_group_id}"
    )
if candidate_group_id not in critical_net_reuse_by_group_id:
    raise RapidWrightMappingError(
        f"Missing RapidWright critical_net_reuse for {candidate_group_id}"
    )
```

Then merge with `_copy_json_like(...)`:

```python
group_payload["worst_path_structure"] = _copy_json_like(
    worst_path_structure_by_group_id[candidate_group_id]
)
group_payload["critical_net_reuse"] = _copy_json_like(
    critical_net_reuse_by_group_id[candidate_group_id]
)
```

This is the critical propagation step. It makes the evidence available to:

- candidate path group snapshot artifacts,
- downstream group views,
- final LLM feature matrix projection in chunk 3,
- cache dependency fingerprints.

Do not remove any existing merged fields.

### 5. Extend Strict Extraction Validation

Update `src/fpl26_agent/features/extraction.py`.

In `_validate_final_candidate_group_shape(...)`, extend the required enriched group fields to include:

- `worst_path_structure`
- `critical_net_reuse`

Validate enough structure here that a production extraction run fails before producing a misleading final artifact. You can either:

- add local extraction validation helpers that mirror the important invariants, or
- import/reuse validation helpers from `rapidwright_mapping.py` if that does not create an awkward ownership cycle.

Prefer keeping validation helpers close to the boundary that owns them. If you duplicate a tiny structural check in `extraction.py`, keep it explicit and consistent with `rapidwright_mapping.py`.

At minimum, strict extraction validation should check:

- `worst_path_structure` is a mapping.
- `critical_net_reuse` is a mapping.
- required nested count objects exist.
- category keys exist.
- fractions are finite and in `[0, 1]`.
- bbox shape is valid.
- values are JSON-finite.

Do not make strict validation weaker than enrichment validation. The purpose of this path is to catch missing or stale fields in the full production extraction path.

### 6. Preserve Existing Functionality And Internal Artifacts

Do not remove or slim internal artifacts in this chunk. Preserve all existing fields and behavior, including:

- `geometry`
- `worst_path_geometry`
- `worst_path_routing`
- `route_branches`
- `route_branch_geometry_fallbacks`
- `fanout`
- `congestion_and_pressure_overlap`
- `route_branch_summary`
- `mapping_payload_limits`
- `analysis_cache_metrics`

The final LLM prompt can be slimmer in chunk 3, but internal artifacts and current tooling may still consume the richer snapshot. Do not break those consumers while adding the new evidence.

### 7. Feature Caching

No new caching system is needed.

The existing cache key shape is already correct in principle:

- `FeatureStageKey.design_state`
- `FeatureStageKey.stage`
- `FeatureStageKey.config_fingerprint`
- `FeatureStageKey.schema_version`
- `FeatureStageKey.dependency_fingerprints`

`FeatureProvider._stage_key(...)` fingerprints schema versions with `schema_fingerprint(schema_version)`, and `_cached_view(...)` fingerprints dependency values. That means this change is safe if schema versions are bumped correctly.

You must reason through these schema constants:

1. `RAPIDWRIGHT_ENRICHMENT_SCHEMA`
   - Must be bumped in this chunk.
   - The RapidWright enrichment artifact shape changed.

2. Java `ENRICHMENT_SCHEMA_VERSION`
   - Must match Python `RAPIDWRIGHT_ENRICHMENT_SCHEMA`.
   - The Python validator rejects mismatches.

3. `CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION`
   - Should be bumped in this chunk because the enriched candidate snapshot artifact gains new required group fields.
   - Update `schema_contracts_summary()` automatically if it reads the constant, but verify the artifact reports the new value.

4. `GROUP_FEATURE_VIEW_SCHEMA_VERSION`
   - If this chunk does not modify `group_view.py` projection output, a bump can be deferred to chunk 3.
   - If you do modify `group_view.py` output shape now, bump it now.
   - Either way, leave a precise note in the final response about whether the bump happened now or is intentionally deferred to chunk 3.

5. `LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION`
   - If this chunk does not modify `llm_matrix.py` output shape, a bump can be deferred to chunk 3.
   - If you modify the final LLM matrix now, bump it now.
   - The full implementation plan expects this to change by the time the final LLM-facing vector changes. Do not forget it in chunk 3.

No config fingerprint change is needed unless you add a new user-configurable limit. Prefer reusing existing RapidWright limits, especially `rw_max_hot_net_sink_pins`, unless there is a clear implementation reason to add a dedicated critical-net sink scan cap.

If the benchmark config has design-cache enabled, rerunning the same benchmark command after the schema bump must not reuse stale views that lack the new fields.

### 8. Optional Artifact Inspection Helper

If it materially helps verification, add a tiny local inspection command in your notes or use Python one-liners to load produced JSON artifacts and print:

- candidate snapshot schema version,
- first candidate group id,
- `worst_path_structure`,
- `critical_net_reuse`,
- RapidWright enrichment `analysis_cache_metrics`.

Do not commit generated benchmark output. Do not add a permanent tool unless it is clearly useful and requested by the repo style.

## Caveats

- Do not implement the final LLM-facing projection in this chunk unless the existing code structure forces a small schema-version coordination change.
- Do not create parallel Java-derived calculations in Python. Python should validate and propagate the Java evidence, not recompute path structure or net reuse from scratch.
- Do not muffle Java errors by accepting missing blocks and filling zeros in Python.
- Do not accept non-finite JSON numbers.
- Do not accept `bool` as an integer.
- Do not loosen strict extraction checks to get the benchmark green.
- Do not broad-skip benchmark failures.
- Do not edit generated output under `tools/benchmark/outputs` or `tools/benchmark/experiments`.

## Benchmark Validation

Run the production benchmark harness through full feature extraction:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.design --max-dcps 1 --max-iterations 1 --compile-worker auto
```

Because this starts Vivado and Java/RapidWright, request outside-sandbox execution as required by `AGENTS.md`.

After the benchmark completes, inspect the produced artifacts under the new benchmark output directory. The exact timestamped path will vary. Check at least:

- `rapidwright_enrichment.json`
- `candidate_path_group_snapshot.json`
- `final_feature_extraction.json` if present
- any benchmark summary or trace artifact that reports feature extraction status

Success criteria:

- The benchmark completes feature extraction and planning.
- The RapidWright enrichment artifact has the bumped enrichment schema version.
- The RapidWright enrichment artifact still contains `analysis_cache_metrics`.
- Every enrichment `candidate_groups[]` item contains `worst_path_structure`.
- Every enrichment `candidate_groups[]` item contains `critical_net_reuse`.
- Every candidate snapshot `candidate_path_groups[]` item contains merged `worst_path_structure`.
- Every candidate snapshot `candidate_path_groups[]` item contains merged `critical_net_reuse`.
- `worst_path_structure.cell_type_counts` has the expected category keys and non-negative integer values.
- `worst_path_structure.hard_block_counts_on_path` is consistent with `cell_type_counts`.
- `worst_path_structure.startpoint_cell_type` and `endpoint_cell_type` are in the allowed category set.
- `critical_net_reuse.top_net_path_fraction` is finite and in `[0, 1]`.
- `critical_net_reuse.top_net_fanout` is non-negative and consistent with the zero/nonzero recurrence case.
- `critical_net_reuse.top_net_load_bbox_tiles` has the expected internal key shape.
- `critical_net_reuse.top_net_load_spread_tiles` is consistent with the bbox formula if chunk 1 defines it as Manhattan bbox span.
- Existing fields remain present, including `geometry`, `worst_path_geometry`, `worst_path_routing`, `route_branches`, `fanout`, `congestion_and_pressure_overlap`, and `route_branch_summary`.

If design cache is enabled in the benchmark config, run the same command twice. On the second run:

- There must be no missing-field projection errors.
- There must be no stale-field issue where the cache returns a snapshot or view that lacks the new fields.
- Cache metrics or benchmark traces should still show normal cache behavior.

If real tools or benchmark DCPs are unavailable, report that as an environment blocker. Do not claim real-tool proof from dry runs or skipped tests.

## Exit Criteria

This chunk is complete only when:

1. Python rejects RapidWright enrichment reports that omit `worst_path_structure`.
2. Python rejects RapidWright enrichment reports that omit `critical_net_reuse`.
3. Python rejects malformed count objects, malformed bbox objects, invalid category strings, invalid fractions, negative counts, boolean-as-int values, and non-finite numbers.
4. `apply_rapidwright_enrichment_to_snapshot(...)` merges both new evidence blocks into every candidate group snapshot.
5. Strict final extraction validation requires both new evidence blocks.
6. Existing internal evidence fields are preserved.
7. Relevant schema versions are bumped or explicitly deferred with a clear reason tied to whether the output shape changed in this chunk.
8. The production benchmark command above proves the new fields exist and the values are coherent, not merely present.
9. A rerun with design cache enabled, if available, does not expose stale missing-field behavior.
10. The final response names the files changed, schema versions changed, benchmark command run, benchmark artifact path inspected, and any environment blockers.
