# Feature Extraction Reimplementation Context

This document describes the current feature extraction architecture. Older branch-splitting plans are intentionally obsolete.

## Core Rule

Feature extraction builds candidate path groups in the simplest possible way:

1. Vivado exports the top setup timing paths for the target clock.
2. Python walks those paths in criticality order.
3. Each path proposes one canonical selector:

```json
{
  "selector_schema_version": "candidate_path_selector_v1",
  "target_clock": "clk_fpl26contest",
  "group_kind": "exact_startpoint_to_endpoint",
  "timing_startpoint_pin": "u_top/src_reg/C",
  "first_data_source_pin": "u_top/src_reg/Q",
  "timing_endpoint_pins": ["u_top/dst_reg/D"],
  "through_data_pins": [],
  "selector_policy": "setup_same_clock_exact_pins"
}
```

4. Selectors are deduplicated by canonical selector JSON.
5. The first K distinct selectors are kept in current criticality order.
6. Vivado validates each selector with a capped `get_timing_paths` query.
7. Vivado `group_path` Tcl is generated only from the timing startpoint and timing endpoint.
8. RapidWright enriches the final groups with physical, route, fanout, pressure, and overlap evidence.
9. The final feature matrix is emitted.

There is no branch splitting, no anchor search, and no `-through` selector construction. Broad groups are represented honestly with selector validation evidence such as `truncated_by_cap: true`.

## Authority Split

Vivado owns timing truth:

- critical setup path discovery
- setup and hold timing quantities
- selector validation
- generated `group_path` semantics
- `phys_opt_design -path_groups` execution
- post-action accept/reject timing checks

RapidWright owns physical and routed-design evidence:

- placement geometry
- route branches and detour measurements
- fanout/load geometry
- route-pressure proxy
- cross-group shared nets, PIPs, tiles, and pressure regions
- local placement headroom and hard-block context

RapidWright evidence may explain why a Vivado-selected group looks physically difficult, but it does not decide what is timing-critical and it does not define Vivado path-group membership.

## Selector Semantics

`timing_startpoint_pin` is the only valid `-from` source for Vivado selector validation and generated `group_path` Tcl.

`first_data_source_pin` is retained only as physical evidence. It is useful for RapidWright route geometry and cross-group source sharing, but it must not affect selector identity and must never be used as Vivado `-from`.

`through_data_pins` is kept as an empty schema-stability field. Non-empty values are rejected by the production contract.

Generated path-group Tcl has this shape:

```tcl
group_path -name pg_13af0e919c \
  -from [get_pins {u_top/src_reg/C}] \
  -to   [get_pins {u_top/dst_reg/D}]
```

## Candidate Group IDs

Group IDs are stable and rank-independent:

```text
candidate_group_id = "pg_" + sha256(canonical_selector_json)[0:10]
generated_vivado_path_group_name = candidate_group_id
```

The canonical selector hash excludes `first_data_source_pin`, because that field is physical evidence rather than Vivado timing selector identity.

`current_rank` may change across iterations. `candidate_group_id` must not.

## Validation

Each candidate selector is validated with one capped setup query:

```tcl
get_timing_paths \
  -setup \
  -from [get_pins {u_top/src_reg/C}] \
  -to   [get_pins {u_top/dst_reg/D}] \
  -max_paths $selector_validation_max_paths \
  -nworst $selector_validation_nworst
```

The validation payload records:

- `queried_path_count`
- `max_paths_requested`
- `nworst_requested`
- `truncated_by_cap`
- timing aggregates over the returned sample
- hold slack for the same selector when collected

If `queried_path_count` equals the cap, the selector may represent more timing paths than were sampled. The extractor records that fact; it does not subdivide the group.

## Snapshot Shape

The LLM-facing feature snapshot has two layers:

```json
{
  "global_context": {},
  "candidate_path_group_snapshot": {
    "iteration": 0,
    "target_clock": "clk_fpl26contest",
    "current_most_critical_group_id": "pg_13af0e919c",
    "candidate_path_groups": [],
    "cross_group_context": {}
  }
}
```

Candidate groups are emitted in current criticality order. The group containing the current absolute worst setup path is identified by `current_most_critical_group_id` and by `contains_current_absolute_worst_path: true`.

Cross-group context compares only the current most-critical group against each other emitted group. It is not an all-vs-all matrix.

## Final Behavior

The final feature matrix should show:

- Vivado timing evidence
- capped selector validation evidence
- RapidWright physical/routing evidence
- blocker context
- derived evidence flags when backed by raw fields
- cross-group overlap from the most-critical group to the other emitted groups

It should not contain:

- branch-splitting attempts
- selector anchors
- non-empty `through_data_pins`
- fallback diagnostics from data pins to timing startpoints
- root-cause labels
- heuristic action scores
- recommended actions

The controller chooses and executes registered actions. The LLM receives evidence about already-generated candidate groups, not a mechanism for constructing new path groups.
