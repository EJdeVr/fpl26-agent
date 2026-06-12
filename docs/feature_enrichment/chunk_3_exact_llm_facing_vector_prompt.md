# Chunk 3 Prompt: Exact LLM-Facing Vector

You are implementing **chunk 3** of the feature-enrichment work for `fpl26-agent`.

Chunks 1 and 2 should already have made the Java RapidWright worker compute these evidence blocks and the Python enrichment layer validate and merge them into each internal candidate path group snapshot:

```text
worst_path_structure
critical_net_reuse
```

Your job in this chunk is to project those enriched internal snapshot fields into the **LLM-facing group vector** with the exact shape requested below, preserve prompt modes, and verify the final values in the actual prompt text written by the benchmark harness.

A field merely existing is not enough. You may end only after you have verified that every new field is present and correctly calculated in the LLM-facing prompt. Do not hide missing or malformed data behind `unavailable`, `could_not_calculate`, broad default buckets, placeholder zeros, or best-effort swallowing. If a required field is absent or inconsistent, fix the producer/projection path or fail loudly.

The final projection should **only add the requested new evidence and schema fields to the current usable prompt vector**, with one explicit exception: remove `seed_path_id` from the final `worst_path` LLM vector because the requested target schema excludes it. The internal snapshot may and should keep `seed_path_id`. Do not remove existing top-level blocks such as `worst_path_geometry`, `worst_path_routing`, `group`, `group_timing`, `group_geometry`, or `group_routing`.

## Target LLM-Facing Group Vector

Each projected group object in the LLM-facing prompt must match this layout and field placement:

```json
{
  "candidate_group_id": "PG_AUTO_0",
  "worst_path": {
    "slack_ns": -0.927,
    "requirement_ns": 1.5,
    "datapath_delay_ns": 2.408,
    "logic_delay_ns": 0.561,
    "net_delay_ns": 1.847,
    "logic_delay_percent": 23.297342,
    "net_delay_percent": 76.702658,
    "logic_levels": 5,
    "setup_clock_skew_ns": -0.009,
    "hold_slack_min_ns": 0.962
  },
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
  "worst_path_geometry": {
    "launch_data_pin_xy": [
      165,
      23
    ],
    "capture_data_pin_centroid_xy": [
      287,
      11
    ],
    "capture_data_pin_spread_tiles": 0,
    "endpoint_midpoint_xy": [
      226,
      17
    ],
    "source_to_capture_centroid_distance_tiles": 134,
    "logic_placement_balance": {
      "along_launch_to_capture_fraction": 0.055363,
      "perpendicular_offset_tiles": 0.466601,
      "sink_side_cell_fraction": 0,
      "source_side_cell_fraction": 1
    },
    "interior_logic_centroid_xy": [
      171.8,
      22.8
    ]
  },
  "worst_path_routing": {
    "max_branch_fanout": 64,
    "detour_ratio": 3,
    "routed_length_tiles": 35,
    "route_tile_count": 21,
    "route_pip_count": 40
  },
  "group": {
    "covered_seed_count": 7,
    "from_count": 1,
    "group_width": 7,
    "to_count": 7,
    "top_source_path_fraction": 1.0,
    "top_endpoint_path_fraction": 0.142857
  },
  "group_timing": {
    "worst_slack_ns": -0.927,
    "best_slack_ns": -0.676,
    "median_slack_ns": -0.769,
    "tns_ns": -5.466,
    "path_count": 7,
    "failing_path_count": 7,
    "logic_levels": 5,
    "logic_delay_percent": 24.933333,
    "net_delay_percent": 75.066667,
    "setup_clock_skew_ns": -0.01,
    "hold_slack_min_ns": 0.962
  },
  "group_geometry": {
    "launch_data_pin_xy": [
      165,
      23
    ],
    "capture_data_pin_centroid_xy": [
      275.285714,
      26.285714
    ],
    "capture_data_pin_spread_tiles": 54,
    "capture_endpoint_pin_count": 7,
    "endpoint_midpoint_xy": [
      220.142857,
      24.642857
    ],
    "source_to_capture_centroid_distance_tiles": 113.571429,
    "cell_bbox_tiles": {
      "min_x": 165,
      "max_x": 287,
      "min_y": 11,
      "max_y": 40
    },
    "logic_placement_balance": {
      "along_launch_to_capture_fraction": 0.061549,
      "perpendicular_offset_tiles": 0.402412,
      "sink_side_cell_fraction": 0,
      "source_side_cell_fraction": 1
    },
    "interior_logic_centroid_xy": [
      171.8,
      22.8
    ],
    "hard_block_endpoint_mix": {
      "bram": 0,
      "clb": 1,
      "dsp": 0,
      "uram": 0
    }
  },
  "group_routing": {
    "fanout": {
      "max": 64,
      "median": 8.0
    },
    "critical_net_reuse": {
      "top_net_path_fraction": 0.0,
      "top_net_fanout": 0,
      "top_net_load_bbox_tiles": {
        "min_x": 0,
        "max_x": 0,
        "min_y": 0,
        "max_y": 0
      },
      "top_net_load_spread_tiles": 0
    },
    "branch_count": 10,
    "detour_ratio": {
      "max": 3,
      "median": 1.097222
    },
    "routed_length_tiles": {
      "max": 32,
      "median": 21.5
    },
    "route_tile_count": {
      "max": 12,
      "median": 9.0,
      "total": 81
    },
    "route_pip_count": {
      "max": 18,
      "median": 12.0,
      "total": 115
    }
  }
}
```

The example numbers are illustrative. The **field names, nesting, and top-level placement are not illustrative**: they are the required output shape.

## First Read

Before editing, read these files in this order:

1. `AGENTS.md`
   - Follow the current architecture and testing contract.
   - Keep this as a feature-view/prompt-projection change.
   - Do not edit generated benchmark outputs.
   - For real benchmark runs, request outside-sandbox execution each time so Vivado, Java, and any LLM/Codex runner can start.

2. `docs/feature_enrichment/chunk_1_rapidwright_internal_evidence_prompt.md`
   - Confirm how Java should compute `worst_path_structure` and `critical_net_reuse`.
   - Do not recompute RapidWright path structure in chunk 3.

3. `docs/feature_enrichment/chunk_2_python_propagation_validation_snapshot_caching_prompt.md`
   - Confirm how Python should validate and merge `worst_path_structure` and `critical_net_reuse`.
   - This chunk assumes the internal candidate snapshot already has both blocks.

4. `src/fpl26_agent/features/views/group_view.py`
   - This is the main owner for this chunk.
   - Read:
     - `GROUP_FEATURE_VIEW_SCHEMA_VERSION`
     - `project_group_feature_entry(...)`
     - `_project_worst_path(...)`
     - `_project_group_summary(...)`
     - `_project_group_timing(...)`
     - `_project_geometry(...)`
     - `_project_worst_path_routing(...)`
     - `_project_group_routing(...)`
     - `_cell_bbox_tiles(...)`
     - `_bbox_value(...)`
     - `_finite_number(...)`
     - `_non_negative_number(...)`
     - `_non_negative_int(...)`
   - Reuse these helpers. Add modular helpers for the new projection blocks; do not inline everything into `project_group_feature_entry(...)`.

5. `src/fpl26_agent/features/llm_matrix.py`
   - Read:
     - `LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION`
     - `build_llm_feature_matrix(...)`
     - `build_llm_candidate_path_group_snapshot(...)`
     - `_project_candidate_snapshot(...)`
   - The new group projection must flow through this existing path, not through a prompt-mode-specific branch.

6. `src/fpl26_agent/llm/prompt_payload.py`
   - Read:
     - `json_block(...)`
     - `sanitize_prompt_payload(...)`
     - `_PROMPT_JSON_SIGNATURE_ORDERS`
     - `_PROMPT_JSON_GENERAL_ORDER`
     - `_DROP_PROMPT_PAYLOAD_KEYS`
   - This file controls JSON serialization, key ordering in prompt text, and prompt-side key dropping.
   - Add the new keys to ordering lists if needed so prompt JSON appears in the requested layout.
   - Confirm the sanitizer does not drop `worst_path_structure`, `critical_net_reuse`, `top_source_path_fraction`, or `top_endpoint_path_fraction`.
   - `seed_path_id` is already dropped by sanitizer today, but chunk 3 must remove it from the final LLM feature matrix as well, not rely only on prompt sanitization.

7. `src/fpl26_agent/llm/prompt_builder.py`
   - Read:
     - `build_llm_prompt(...)`
     - `_iteration_history_text(...)`
     - `build_prompt_history_entry(...)`
     - `_json_block(...)`
   - The prompt includes sanitized `most_critical_group_features` in current and history sections.
   - The new vector must appear consistently wherever group features are included.

8. `src/fpl26_agent/planning/llm_planner.py`
   - Read `_initial_features(...)`.
   - It obtains `GetMostCriticalGroupFeatures()` through the planner boundary and passes that into the prompt.
   - Do not bypass this by constructing separate prompt payloads.

9. `src/fpl26_agent/features/core/provider.py`
   - Read `get_group_features(...)`, `get_most_critical_group_features(...)`, and `_artifacts_with_final_feature_snapshot(...)`.
   - `get_group_features(...)` uses `GROUP_FEATURE_VIEW_SCHEMA_VERSION` in the design cache key.
   - `_artifacts_with_final_feature_snapshot(...)` writes `final_feature_matrix.json` via `build_llm_feature_matrix(...)`.

10. `src/fpl26_agent/features/core/design_state.py`
    - Reconfirm `FeatureStageKey` includes schema fingerprinting and dependency fingerprints.
    - Schema bumps are what prevent stale cached group views or LLM matrices.

11. `tools/benchmark/run_recipe_portfolio_benchmark.py`
    - This is the production benchmark wrapper used for validation.

12. `tools/benchmark/run_prompt_mode_experiment.py`
    - Use this for broader confidence with the prompt mode that motivated the current user-visible outputs.
    - It runs modes such as `llm_full`, `llm_no_temp_no_path`, and `llm_directive_only` and writes prompt artifacts under `tools/benchmark/outputs/.../artifacts/llm/`.

13. `src/fpl26_agent/diagnostics/policy.py`
    - Confirm the `benchmark` diagnostics profile writes per-call LLM prompt artifacts.
    - If a run uses `production` diagnostics, prompt text files may be intentionally omitted.

## Online Documentation To Verify First

Use current documentation before coding, and then confirm against local code:

1. Python `statistics.median`:
   https://docs.python.org/3/library/statistics.html#statistics.median
   - Existing `group_view.py` uses `statistics.median`.
   - The docs state median raises on empty input and can behave surprisingly with NaN. The local code already rejects empty `covered_seed_paths` and validates finite values; preserve that behavior for new fractions and route summaries.

2. Python `collections.Counter`:
   https://docs.python.org/3/library/collections.html#collections.Counter
   - Use `Counter` or equivalent clean counting logic for top source/endpoint dominance.
   - Do not invent fragile manual counting when the standard library directly models this.

3. Python `json`:
   https://docs.python.org/3/library/json.html
   - Prompt JSON uses `json.dumps(..., allow_nan=False)` through local helpers.
   - New projected values must be JSON-serializable and finite.

4. RapidWright `Tile`, `Net`, `SitePinInst`, and `Cell` Javadocs if you need to trace a value back to Java:
   - https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html
   - https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html
   - https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SitePinInst.html
   - https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html
   - Chunk 3 should not redo Java extraction, but if verification finds a bad value, these docs help trace whether the issue is Java production, Python propagation, or LLM projection.

## Required Work In `group_view.py`

### 1. Bump `GROUP_FEATURE_VIEW_SCHEMA_VERSION`

Update:

```python
GROUP_FEATURE_VIEW_SCHEMA_VERSION = "group_feature_view_v4"
```

or the next appropriate version in the current tree.

Reason: `project_group_feature_entry(...)` output shape changes. This protects cached `group_features` and `most_critical_group_features` views.

### 2. Remove `seed_path_id` From Final `worst_path`

Current projection builds:

```python
projected: dict[str, Any] = {
    "seed_path_id": _seed_path_id(path),
}
```

Change `_project_worst_path(...)` so the final LLM-facing group vector does **not** include `seed_path_id`.

Keep the internal snapshot unchanged. The selected path logic may still use `_seed_path_id(...)`; only the projected `worst_path` block should omit it.

The final `worst_path` keys must be:

```text
slack_ns
requirement_ns
datapath_delay_ns
logic_delay_ns
net_delay_ns
logic_delay_percent
net_delay_percent
logic_levels
setup_clock_skew_ns
hold_slack_min_ns
```

Do not rely only on `prompt_payload._DROP_PROMPT_PAYLOAD_KEYS` to hide `seed_path_id`; verify `final_feature_matrix.json` does not contain `worst_path.seed_path_id`.

### 3. Add Top-Level `worst_path_structure`

In `project_group_feature_entry(...)`, add:

```python
"worst_path_structure": _project_worst_path_structure(group),
```

Place it as a top-level peer after `worst_path` and before `worst_path_geometry`.

Do not put this inside `worst_path_geometry`.

Add a helper such as:

```python
def _project_worst_path_structure(group: Mapping[str, Any]) -> dict[str, Any]:
    structure = mapping(group.get("worst_path_structure"), "worst_path_structure")
    ...
```

Validate and project:

- `cell_type_counts`
  - exactly or at least the expected categories:
    - `lut`
    - `ff`
    - `carry`
    - `dsp`
    - `bram`
    - `uram`
    - `srl`
    - `muxf`
    - `other`
  - each value is a non-negative integer.
  - booleans are invalid.
- `longest_lut_chain`
  - non-negative integer.
- `longest_carry_chain`
  - non-negative integer.
- `hard_block_counts_on_path`
  - `dsp`, `bram`, `uram`
  - non-negative integers.
- `startpoint_cell_type`
  - string in allowed category set.
- `endpoint_cell_type`
  - string in allowed category set.

If chunk 2 already validated this strictly, this projection should still fail loudly if the snapshot is stale or malformed. Do not simply return `dict(structure)`.

### 4. Extend `group` With Source And Endpoint Dominance Fractions

Update `_project_group_summary(...)` to include:

```text
top_source_path_fraction
top_endpoint_path_fraction
```

Compute from `covered_seed_paths`, not from `from_set`/`to_set` counts:

```python
source = path["timing_startpoint_pin"] or path["startpoint"]
endpoint = path["timing_endpoint_pin"] or path["endpoint"]
```

Use the first non-empty string among those aliases. Treat missing or blank values as malformed evidence and raise `FeatureViewProjectionError`; do not silently drop paths from the denominator.

Calculation:

```python
top_source_path_fraction = max(source_counts.values()) / len(covered_paths)
top_endpoint_path_fraction = max(endpoint_counts.values()) / len(covered_paths)
```

The denominator must be the full `len(covered_paths)`, which has already been validated non-empty by `_covered_seed_paths(...)`.

Use `collections.Counter` or a clean equivalent. If multiple sources/endpoints tie for first, the fraction is still `max_count / len(covered_paths)`.

Validate:

- fractions are finite numbers,
- fractions are in `[0, 1]`,
- with non-empty covered paths, the top fraction is `> 0`,
- `covered_seed_count` still matches `len(covered_paths)`.

Final `group` block:

```json
{
  "covered_seed_count": 7,
  "from_count": 1,
  "group_width": 7,
  "to_count": 7,
  "top_source_path_fraction": 1.0,
  "top_endpoint_path_fraction": 0.142857
}
```

### 5. Keep `worst_path_geometry` Exactly In The Requested Shape

`worst_path_geometry` should contain exactly the existing requested geometric fields:

```text
launch_data_pin_xy
capture_data_pin_centroid_xy
capture_data_pin_spread_tiles
endpoint_midpoint_xy
source_to_capture_centroid_distance_tiles
logic_placement_balance
interior_logic_centroid_xy
```

No source strings. No diagnostics. No availability wrappers.

The current `_project_geometry(..., include_group_only_fields=False)` already appears close. Verify the final output and do not accidentally add group-only fields to worst-path geometry.

### 6. Keep `group_geometry` Exactly In The Requested Shape

`group_geometry` should contain:

```text
launch_data_pin_xy
capture_data_pin_centroid_xy
capture_data_pin_spread_tiles
capture_endpoint_pin_count
endpoint_midpoint_xy
source_to_capture_centroid_distance_tiles
cell_bbox_tiles
logic_placement_balance
interior_logic_centroid_xy
hard_block_endpoint_mix
```

Normalize `cell_bbox_tiles` keys to:

```text
min_x
max_x
min_y
max_y
```

even if the internal RapidWright shape remains:

```text
xmin
xmax
ymin
ymax
```

The current `_cell_bbox_tiles(...)` and `_bbox_value(...)` already normalize legacy/internal and final key styles. Reuse or tighten that helper. Do not duplicate bbox normalization separately for every block.

### 7. Extend `group_routing` With `critical_net_reuse`

Current `_project_group_routing(...)` already computes:

```text
branch_count
fanout median/max
detour_ratio median/max
routed_length_tiles median/max
route_tile_count total/median/max
route_pip_count total/median/max
```

Add:

```json
"critical_net_reuse": {
  "top_net_path_fraction": 0.0,
  "top_net_fanout": 0,
  "top_net_load_bbox_tiles": {
    "min_x": 0,
    "max_x": 0,
    "min_y": 0,
    "max_y": 0
  },
  "top_net_load_spread_tiles": 0
}
```

Project it from the merged internal group field:

```python
reuse = mapping(group.get("critical_net_reuse"), "critical_net_reuse")
```

Add a helper such as:

```python
def _project_critical_net_reuse(group: Mapping[str, Any]) -> dict[str, Any]:
    ...
```

Validate:

- `top_net_path_fraction` is finite and in `[0, 1]`.
- `top_net_fanout` is a non-negative integer.
- `top_net_load_bbox_tiles` is a mapping.
- bbox may be internal style (`xmin/xmax/ymin/ymax`) or final style (`min_x/max_x/min_y/max_y`).
- output bbox must always be normalized to `min_x/max_x/min_y/max_y`.
- bbox coordinate values are finite non-negative numbers; prefer integers if chunk 2 enforced integers.
- `min_x <= max_x` and `min_y <= max_y`.
- `top_net_load_spread_tiles` is non-negative and finite.
- if chunk 1/2 define spread as Manhattan bbox span, check it against `(max_x - min_x) + (max_y - min_y)`.
- if `top_net_path_fraction == 0.0`, verify the zero/default case is coherent: fanout `0`, bbox all zeros, spread `0`.

Do not recompute critical net reuse from `route_branches` or `covered_seed_paths` here. This is a projection from the validated merged evidence.

### 8. Preserve Prompt Modes

The new vector must flow through:

```python
build_llm_feature_matrix(...)
build_llm_candidate_path_group_snapshot(...)
project_group_feature_entry(...)
```

and through the planner boundary path used by:

```text
GetMostCriticalGroupFeatures
```

Do not add prompt-mode-specific projection branches unless one existing mode intentionally omits groups. The current prompt modes should see the same group vector when they include current/most-critical path group features.

Check both:

- `final_feature_matrix.json`
- `artifacts/llm/*prompt.txt`

The prompt text may use `sanitize_prompt_payload(...)`, so inspect the prompt itself, not only the internal matrix artifact.

### 9. Update Prompt JSON Ordering If Needed

In `src/fpl26_agent/llm/prompt_payload.py`, update `_PROMPT_JSON_SIGNATURE_ORDERS` and/or `_PROMPT_JSON_GENERAL_ORDER` if needed so prompt JSON follows the requested layout:

```text
candidate_group_id
worst_path
worst_path_structure
worst_path_geometry
worst_path_routing
group
group_timing
group_geometry
group_routing
```

Also add natural ordering for nested blocks if needed:

- `cell_type_counts`
- `hard_block_counts_on_path`
- `critical_net_reuse`
- `top_net_path_fraction`
- `top_net_fanout`
- `top_net_load_bbox_tiles`
- `top_net_load_spread_tiles`
- `top_source_path_fraction`
- `top_endpoint_path_fraction`

Do not depend on alphabetical fallback if the requested prompt shape matters.

### 10. Bump `LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION`

Update:

```python
LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION = (
    "llm_physopt_candidate_path_group_snapshot_v5"
)
```

or the next appropriate version in the current tree.

Reason: the LLM candidate snapshot/final matrix shape changes. This protects cached prompt matrices and downstream consumers.

If chunk 2 did not bump `CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION`, do not silently paper over that. Verify whether chunk 2 is already done. If the internal candidate snapshot schema still needs a bump because it gained `worst_path_structure` and `critical_net_reuse`, do that or report it as a prerequisite mismatch.

## Verification Requirements

You are not allowed to stop after adding fields. You must verify the final LLM-facing values.

### 1. Production Feature Matrix Verification

Run a benchmark path that produces `final_feature_matrix.json`. A minimal production-loop command is:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner scripted --filter vexriscv_re-place_2025.1 --scenarios physopt.design --max-dcps 1 --max-iterations 1 --compile-worker auto
```

Then inspect the produced `final_feature_matrix.json` and `candidate_path_group_snapshot.json`.

Verify:

- `final_feature_matrix.json` contains `candidate_path_group_snapshot.candidate_path_groups[]`.
- every projected group contains top-level `worst_path_structure`.
- every projected group contains `group.top_source_path_fraction`.
- every projected group contains `group.top_endpoint_path_fraction`.
- every projected group contains `group_routing.critical_net_reuse`.
- no projected `worst_path` contains `seed_path_id`.
- `group_geometry.cell_bbox_tiles` uses `min_x/max_x/min_y/max_y`.
- `group_routing.critical_net_reuse.top_net_load_bbox_tiles` uses `min_x/max_x/min_y/max_y`.
- existing blocks are still present:
  - `worst_path_geometry`
  - `worst_path_routing`
  - `group`
  - `group_timing`
  - `group_geometry`
  - `group_routing`

Value correctness checks:

- `top_source_path_fraction` equals `max(source_counts.values()) / len(covered_seed_paths)` using `timing_startpoint_pin` fallback to `startpoint`.
- `top_endpoint_path_fraction` equals `max(endpoint_counts.values()) / len(covered_seed_paths)` using `timing_endpoint_pin` fallback to `endpoint`.
- `worst_path_structure` in the final matrix equals the merged snapshot block, with no dropped or renamed category counts.
- `group_routing.critical_net_reuse.top_net_path_fraction` equals the merged snapshot value.
- `group_routing.critical_net_reuse.top_net_fanout` equals the merged snapshot value.
- `group_routing.critical_net_reuse.top_net_load_spread_tiles` equals the merged snapshot value.
- bbox normalization preserves numeric values:
  - internal `xmin` becomes final `min_x`
  - internal `xmax` becomes final `max_x`
  - internal `ymin` becomes final `min_y`
  - internal `ymax` becomes final `max_y`
- route medians/totals/max values still match the underlying `route_branches`.
- `worst_path` timing values still match the selected worst seed path plus `hold_slack_min_ns`.

Do not only grep for field names. Load JSON and compare values.

### 2. Actual LLM Prompt Artifact Verification

Run the benchmark variant that exercises the LLM prompt path and writes prompt artifacts. Start with the user-requested command:

```powershell
python tools\benchmark\run_recipe_portfolio_benchmark.py --runtime loop --planner current-policy --filter vexriscv_re-place_2025.1 --scenarios physopt.design --max-dcps 1 --max-iterations 1 --compile-worker auto
```

Then inspect:

```text
tools/benchmark/outputs/.../artifacts/llm/*prompt.txt
```

Important caveat: in the current benchmark code, `current-policy` can delegate to production policy without necessarily invoking an LLM backend for every scenario. If this command completes but does not produce `artifacts/llm/*prompt.txt`, do not claim prompt verification. Run an LLM planner or prompt-mode benchmark path that actually writes prompt artifacts under the benchmark diagnostics profile.

A direct LLM prompt-mode smoke for the mode that motivated the current outputs is:

```powershell
python tools\benchmark\run_prompt_mode_experiment.py --benchmarks vexriscv_re-place_2025.1 --modes llm_directive_only --llm-max-iterations 1 --compile-worker auto
```

If the local environment needs a specific LLM backend configuration, Codex CLI executable, timeout, or API key, use the repo's existing benchmark flags and report any missing environment variable as a blocker. Do not fake prompt verification from a dry run.

Prompt artifact success criteria:

- at least one `artifacts/llm/*prompt.txt` exists for the run used as proof,
- prompt contains `worst_path_structure`,
- prompt contains `top_source_path_fraction`,
- prompt contains `top_endpoint_path_fraction`,
- prompt contains `critical_net_reuse`,
- prompt contains `top_net_path_fraction`,
- prompt contains normalized `min_x/max_x/min_y/max_y` for both group geometry bbox and critical net reuse bbox,
- prompt does not contain `worst_path.seed_path_id`,
- the group vector layout in the prompt follows the requested order,
- no `unavailable`, `could_not_calculate`, placeholder diagnostic wrapper, or broad empty fallback appears for these required fields.

Again, do not only grep field names. Parse or manually inspect the JSON block and compare against `final_feature_matrix.json` and `candidate_path_group_snapshot.json`.

### 3. Broader Prompt-Mode Confidence

For broader confidence, run one additional prompt-mode benchmark using the prompt modes that motivated the current outputs. The existing user-visible run paths show modes such as `llm_full` and `llm_directive_only`.

Example:

```powershell
python tools\benchmark\run_prompt_mode_experiment.py --benchmarks logicnets_jscl_2025.1 --modes llm_full,llm_directive_only --llm-max-iterations 1 --compile-worker auto
```

If that benchmark is too expensive in the available environment, run the smallest available benchmark/DCP that still exercises the same prompt renderer and explain the tradeoff.

## Optional Local Inspection Snippet

Use a small Python inspection script or one-liner to load artifacts and verify values. Keep it local to your shell unless the repo already has a suitable test helper.

Suggested checks:

```python
from collections import Counter
import json
from pathlib import Path

root = Path("tools/benchmark/outputs/<RUN>/<BENCH>/<SCENARIO>/artifacts")
matrix = json.loads((root / "final_feature_matrix.json").read_text())
snapshot = json.loads((root / "candidate_path_group_snapshot.json").read_text())

projected = matrix["candidate_path_group_snapshot"]["candidate_path_groups"][0]
internal = snapshot["candidate_path_groups"][0]
paths = internal["covered_seed_paths"]

sources = Counter(
    (p.get("timing_startpoint_pin") or p.get("startpoint"))
    for p in paths
)
endpoints = Counter(
    (p.get("timing_endpoint_pin") or p.get("endpoint"))
    for p in paths
)

assert "seed_path_id" not in projected["worst_path"]
assert projected["worst_path_structure"] == internal["worst_path_structure"]
assert projected["group"]["top_source_path_fraction"] == max(sources.values()) / len(paths)
assert projected["group"]["top_endpoint_path_fraction"] == max(endpoints.values()) / len(paths)
assert projected["group_routing"]["critical_net_reuse"]["top_net_path_fraction"] == internal["critical_net_reuse"]["top_net_path_fraction"]
```

Tighten this to handle all groups, bbox normalization, spread, fanout, and route summary checks. Do not stop at the abbreviated example above.

## Caveats

- Do not recompute Java evidence in `group_view.py`.
- Do not create prompt-mode-specific copies of the same projection.
- Do not remove existing useful blocks from the LLM vector except `worst_path.seed_path_id`, which is explicitly excluded by the target schema.
- Do not rely on prompt sanitization as the only way to remove `seed_path_id`; remove it from `final_feature_matrix.json`.
- Do not accept missing `worst_path_structure` or `critical_net_reuse` as optional.
- Do not silently omit `critical_net_reuse` if its bbox is internal style; normalize it.
- Do not allow NaN or Infinity into the prompt.
- Do not broad-skip benchmark failures.
- Do not edit generated files under `tools/benchmark/outputs` or `tools/benchmark/experiments`.

## Exit Criteria

This chunk is complete only when:

1. `GROUP_FEATURE_VIEW_SCHEMA_VERSION` is bumped.
2. `LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION` is bumped.
3. `project_group_feature_entry(...)` emits top-level `worst_path_structure`.
4. `project_group_feature_entry(...)` emits `group.top_source_path_fraction`.
5. `project_group_feature_entry(...)` emits `group.top_endpoint_path_fraction`.
6. `project_group_feature_entry(...)` emits `group_routing.critical_net_reuse`.
7. Final `worst_path` does not include `seed_path_id`.
8. Final `group_geometry.cell_bbox_tiles` uses `min_x/max_x/min_y/max_y`.
9. Final `group_routing.critical_net_reuse.top_net_load_bbox_tiles` uses `min_x/max_x/min_y/max_y`.
10. Existing blocks remain present.
11. `final_feature_matrix.json` is inspected and values are compared against the internal candidate snapshot and covered seed paths.
12. At least one actual `artifacts/llm/*prompt.txt` is inspected and shown to contain the new fields with the correct layout and no `worst_path.seed_path_id`.
13. The production benchmark path still completes.
14. A prompt-mode or LLM-planner benchmark path proves the prompt text path, or an explicit environment blocker is reported without claiming prompt proof.
15. The final response names:
    - files changed,
    - schema versions changed,
    - benchmark commands run,
    - output artifact paths inspected,
    - value comparisons performed,
    - any blockers.
