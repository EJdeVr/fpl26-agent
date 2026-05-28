# Feature Matrix Pruning Report

This report defines the final LLM-facing feature matrix for post-route physopt decisions.

The strongest constraint is now:

The deterministic framework has already selected 5-6 valid Vivado path groups. The LLM does not create path groups, generate Tcl, validate selectors, or choose actions outside the controller's allowed presets. It only chooses:

- which existing candidate path group IDs to target
- which phys_opt preset/directive to use

Candidate path groups are generated from the failing setup seed pool. Clustered groups use RapidWright branch/object bottleneck evidence and bounded `-from/-through/-to` predicates over covered failing seed paths; exact seed-boundary fallback groups use `-from/-to`, are marked `no_through_fallback`, and cover one seed path. Discovery does not mutate Vivado timing constraints, and controller promotion remains based on absolute contest-clock Fmax.

Therefore the feature matrix should contain only concrete timing, placement, routing, fanout, congestion/pressure, blocker, and cross-group overlap evidence that helps choose a preset and group set.

No thresholds, heuristic scores, root-cause labels, derived flags, action recommendations, recipe catalogs, selector-construction details, selector anchors, or `-through` path-group details belong in the final matrix.

## Final Top-Level Shape

Use two payloads.

1. `global_context`: sent once per session.
2. `candidate_path_group_snapshot`: sent every decision cycle.

`global_context` may include prompt/session context like the target clock and routed-design assumption because it is sent once. Do not repeat those fields in every snapshot.

`candidate_path_group_snapshot` should be compact and decision-focused.

```json
{
  "global_context": {},
  "candidate_path_group_snapshot": {}
}
```

## Final Global Context

This is sent once per session, not in every per-iteration feature matrix.

```json
{
  "schema_version": "llm_physopt_global_context_v3",
  "benchmark_id": "vexriscv_re-place_2025.1",
  "analysis_scope": {
    "implementation_state": "fully_placed_and_routed",
    "target_clock": "clk_fpl26contest",
    "single_clock_domain_only": true
  },
  "baseline_timing": {
    "clock_period_ns": 1.57,
    "setup": {
      "wns_ns": -1.654,
      "tns_ns": -671.139,
      "num_failing_endpoints": 1937
    },
    "hold": {
      "whs_ns": 0.042,
      "ths_ns": 0.0,
      "num_failing_endpoints": 0
    }
  },
  "critical_sample_distribution": {
    "sample_path_count": 200,
    "setup_slack_ns": {
      "min": -1.654,
      "p10": -0.9607,
      "median": -0.86,
      "p90": -0.847
    },
    "net_delay_percent": {
      "median": 76.346522,
      "p90": 80.462323
    },
    "logic_delay_percent": {
      "median": 23.653478,
      "p90": 40.964319
    },
    "logic_levels": {
      "min": 5,
      "median": 7.0,
      "max": 10
    },
    "clock_skew_ns": {
      "min": -0.037,
      "median": -0.008,
      "max": 0.015
    }
  },
  "physical_pressure": {
    "utilization": {
      "lut_percent": 0.48,
      "ff_percent": 0.15,
      "bram_percent": 0.83,
      "dsp_percent": 0.18,
      "uram_percent": 0.0
    }
  },
  "vivado_congestion_summary": {
    "num_reported_congestion_areas": 0,
    "max_congestion_level": 0
  },
  "rapidwright_routing_pressure_summary": {
    "window_size_tiles": [5, 5],
    "pressure_region_table": {
      "columns": ["id", "xmin", "xmax", "ymin", "ymax", "used_pips", "unique_nets"],
      "rows": [
        ["rw_pressure_0", 478, 482, 295, 299, 4428, 655],
        ["rw_pressure_1", 478, 482, 294, 298, 4367, 665],
        ["rw_pressure_2", 469, 473, 296, 300, 4349, 621]
      ]
    }
  },
  "optimization_blockers": {
    "bel_fixed_cells": 0,
    "dont_touch_cells": 0,
    "loc_fixed_cells": 0,
    "lock_pins_luts": 0,
    "mark_debug_nets": 0
  }
}
```

### Why Keep These Global Fields

`analysis_scope`
: Keeps the prompt grounded once: post-route design, one target clock, one clock domain. This prevents irrelevant reasoning about CDC, multi-clock tradeoffs, or pre-route actions.

`baseline_timing`
: Gives the severity of the whole design problem. Setup WNS/TNS/failing endpoints tell whether the run is a single-path rescue or broad cleanup. Hold WHS/THS/failing endpoints tell whether hold-sensitive presets are risky or relevant.

`critical_sample_distribution`
: Gives global norms for the top timing sample. The LLM can compare each candidate group's net delay, logic delay, logic depth, and skew against the design's actual critical-path population without relying on fixed thresholds.

`physical_pressure.utilization`
: Gives broad placement and replication freedom. High LUT/BRAM/DSP utilization changes how attractive placement, restructuring, or replication-oriented presets are.

`vivado_congestion_summary`
: Keeps Vivado congestion separate from RapidWright route pressure. If Vivado reports no congestion areas, congestion-specific reasoning should lean more on local route evidence than on a global congestion claim.

`rapidwright_routing_pressure_summary`
: Gives the scale and location of post-route routed-resource pressure. It is not Vivado congestion, but it helps interpret per-group pressure overlap. Keep global pressure windows once as a compact lookup table, with bboxes, so per-group top overlap IDs can be compared against their physical locations without repeating the same region metadata in every group.

`optimization_blockers`
: Gives global optimization freedom. Fixed, debugged, locked, or protected objects reduce what physopt can legally or effectively change.

## Final Per-Iteration Snapshot

The snapshot is sent every decision cycle and contains the already-valid candidate path groups in current criticality order.

The list order and `criticality_rank` are enough to identify urgency. `criticality_rank: 1` is the group containing the current absolute worst setup path.

```json
{
  "schema_version": "llm_physopt_candidate_path_group_snapshot_v3",
  "iteration": 0,
  "candidate_path_groups": [
    {
      "candidate_group_id": "pg_940d3ca38d",
      "criticality_rank": 1,
      "timing": {
        "path_count": 30,
        "failing_path_count": 30,
        "worst_slack_ns": -1.654,
        "median_slack_ns": -1.654,
        "tns_ns": -39.13,
        "selector_timing_sample_partial": {
          "queried_path_count": 30,
          "max_paths_requested": 30,
          "reason": "selector_query_cap_reached",
          "affected_fields": [
            "path_count",
            "failing_path_count",
            "median_slack_ns",
            "tns_ns",
            "datapath_delay_ns",
            "net_delay_ns",
            "logic_delay_ns",
            "net_delay_percent",
            "logic_delay_percent",
            "logic_levels"
          ]
        },
        "requirement_ns": 1.57,
        "datapath_delay_ns": {
          "max": 3.148,
          "median": 3.148
        },
        "net_delay_ns": {
          "max": 2.694,
          "median": 2.641
        },
        "logic_delay_ns": {
          "max": 0.507,
          "median": 0.507
        },
        "net_delay_percent": {
          "max": 87.240933,
          "median": 83.894536
        },
        "logic_delay_percent": {
          "max": 16.791745,
          "median": 16.105464
        },
        "logic_levels": {
          "max": 5.0,
          "median": 5.0
        },
        "setup_clock_skew_ns": {
          "max_abs": 0.015,
          "median": 0.015
        },
        "hold_slack_ns_for_selector": {
          "min": 1.428
        }
      },
      "route_branches": [
        {
          "branch_index": 0,
          "appears_in_path_count": 10,
          "fanout": 2,
          "detour_ratio": 1.588235,
          "direct_distance_tiles": 17,
          "routed_length_tiles": 27,
          "route_pip_count": 31,
          "net_pip_count": 37,
          "route_tile_count": 16
        },
        {
          "branch_index": 1,
          "appears_in_path_count": 10,
          "fanout": 2,
          "detour_ratio": 1.2,
          "direct_distance_tiles": 10,
          "routed_length_tiles": 12,
          "route_pip_count": 13,
          "net_pip_count": 18,
          "route_tile_count": 7
        },
        {
          "branch_index": 2,
          "appears_in_path_count": 10,
          "fanout": 5,
          "detour_ratio": 1.133333,
          "direct_distance_tiles": 15,
          "routed_length_tiles": 17,
          "route_pip_count": 11,
          "net_pip_count": 29,
          "route_tile_count": 8
        },
        {
          "branch_index": 3,
          "appears_in_path_count": 10,
          "fanout": 1,
          "detour_ratio": 1.0,
          "direct_distance_tiles": 1,
          "routed_length_tiles": 1,
          "route_pip_count": 1,
          "net_pip_count": 1,
          "route_tile_count": 2
        },
        {
          "branch_index": 4,
          "appears_in_path_count": 10,
          "fanout": 1,
          "detour_ratio": 1.0,
          "direct_distance_tiles": 2,
          "routed_length_tiles": 2,
          "route_pip_count": 8,
          "net_pip_count": 8,
          "route_tile_count": 5
        }
      ],
      "route_branches_partial": {
        "candidate_branch_count": 6,
        "emitted_branch_count": 5,
        "route_geometry_unavailable_branch_count": 1,
        "reason": "route_geometry_unavailable_for_one_candidate_branch"
      },
      "geometry": {
        "launch_data_pin_xy": [504, 296],
        "capture_data_pin_centroid_xy": [481, 292],
        "interior_logic_centroid_xy": [434.4, 297.6],
        "endpoint_midpoint_xy": [492.5, 294.0],
        "source_to_capture_centroid_distance_tiles": 27,
        "capture_data_pin_spread_tiles": 0,
        "capture_endpoint_pin_count": 1,
        "cell_bbox_tiles": {
          "xmin": 411,
          "xmax": 504,
          "ymin": 292,
          "ymax": 307,
          "area_tiles2": 1504
        },
        "clock_region_span": 2,
        "clb_site_headroom_in_expanded_bbox": 0.419028,
        "clb_site_headroom_details": {
          "available_clb_like_sites": 494,
          "occupied_clb_like_sites": 287,
          "expanded_bbox_tiles": {
            "xmin": 406,
            "xmax": 509,
            "ymin": 287,
            "ymax": 312,
            "area_tiles2": 2704
          }
        },
        "logic_placement_balance": {
          "along_launch_to_capture_fraction": 1.0,
          "perpendicular_offset_tiles": 13.501685,
          "sink_side_cell_fraction": 1.0,
          "source_side_cell_fraction": 0.0
        },
        "hard_block_endpoint_mix": {
          "bram": 0,
          "dsp": 0,
          "uram": 0,
          "clb": 1
        }
      },
      "fanout": {
        "max_fanout": 5
      },
      "congestion_and_pressure_overlap": {
        "vivado": {
          "overlapped_area_count": 0
        },
        "rapidwright_pressure": {
          "nonzero_overlap_region_count": 15,
          "top_overlap_regions": [
            ["rw_pressure_11", 0.1875, 12],
            ["rw_pressure_14", 0.1875, 12],
            ["rw_pressure_9", 0.1875, 12],
            ["rw_pressure_15", 0.171875, 11],
            ["rw_pressure_6", 0.140625, 9]
          ],
          "overlap_distribution": {
            "ge_0p25": 0,
            "ge_0p10_lt_0p25": 11,
            "gt_0_lt_0p10": 4
          },
          "summarized_tail": {
            "omitted_nonzero_region_count": 10,
            "max_omitted_fraction": 0.125,
            "max_omitted_pips": 8
          }
        }
      },
      "blockers": {
        "bel_fixed_cells": 0,
        "dont_touch_cells": 0,
        "loc_fixed_cells": 0,
        "lock_pins_luts": 0,
        "mark_debug_nets": 0,
        "pblocks_overlapped": {
          "collected": false,
          "reason": "pblock_overlap_query_not_collected"
        },
        "logic_pin_context": {
          "lut_cells": 3,
          "lut_input_size_histogram": {
            "lut1": 0,
            "lut2": 2,
            "lut3": 0,
            "lut4": 0,
            "lut5": 0,
            "lut6": 1
          }
        }
      }
    }
  ],
  "cross_group_context": {
    "relationships_from_criticality_rank_1": [
      {
        "other_candidate_group_id": "pg_c0df6f94d3",
        "other_criticality_rank": 2,
        "route_overlap": {
          "shared_route_pip_count": 56,
          "shared_route_tile_count": 27,
          "reference_fraction_route_pips_shared": 0.875,
          "other_fraction_route_pips_shared": 0.903226
        },
        "shared_data_source_count": 1,
        "shared_net_count": 5
      },
      {
        "other_candidate_group_id": "pg_e8436746f8",
        "other_criticality_rank": 3,
        "route_overlap": {
          "shared_route_pip_count": 0,
          "shared_route_tile_count": 1,
          "reference_fraction_route_pips_shared": 0.0,
          "other_fraction_route_pips_shared": 0.0
        },
        "shared_data_source_count": 0,
        "shared_net_count": 0
      },
      {
        "other_candidate_group_id": "pg_01a77f7d62",
        "other_criticality_rank": 4,
        "route_overlap": {
          "shared_route_pip_count": 0,
          "shared_route_tile_count": 4,
          "reference_fraction_route_pips_shared": 0.0,
          "other_fraction_route_pips_shared": 0.0
        },
        "shared_data_source_count": 0,
        "shared_net_count": 0
      },
      {
        "other_candidate_group_id": "pg_2d7046212b",
        "other_criticality_rank": 5,
        "route_overlap": {
          "shared_route_pip_count": 14,
          "shared_route_tile_count": 12,
          "reference_fraction_route_pips_shared": 0.21875,
          "other_fraction_route_pips_shared": 0.341463
        },
        "shared_data_source_count": 1,
        "shared_net_count": 2
      }
    ]
  }
}
```

### Why Keep These Per-Group Fields

`candidate_group_id`
: The only identifier the LLM needs to select a target. If the controller uses the same string as the Vivado path group name, no separate path group name is needed. If they can differ, add `path_group_name`.

`criticality_rank`
: Replaces `current_rank`, `contains_current_absolute_worst_path`, and `current_most_critical_group_id`. Rank 1 is the current WNS group. This is enough urgency information if the candidate list is sorted by rank.

`timing.path_count`, `failing_path_count`, `worst_slack_ns`, `median_slack_ns`, `tns_ns`
: Tells whether the group is one bad path, many identical failures, or a broad timing pocket. This affects whether to target only rank 1 or include nearby related groups.

`timing.selector_timing_sample_partial`
: Local caveat for capped timing statistics. If the selector query hits its path cap, counts, medians, TNS, and delay aggregates are still concrete measurements, but only over the observed capped sample. Omit this field when the timing sample is complete.

`timing.requirement_ns`
: Gives scale. A 0.4 ns miss means something different under a 1.57 ns period than under a 5 ns period.

`timing.datapath_delay_ns`, `net_delay_ns`, `logic_delay_ns`
: Concrete Vivado timing split. This is the primary evidence for routing-oriented versus logic/restructuring-oriented presets.

`timing.net_delay_percent`, `logic_delay_percent`
: Normalized version of the same timing split. Useful when comparing groups with different absolute delays.

`timing.logic_levels`
: Concrete logic-depth evidence. Useful for distinguishing shallow route-heavy paths from deeper logic paths.

`timing.setup_clock_skew_ns`
: Evidence for whether clock skew is materially present in the failing paths.

`timing.hold_slack_ns_for_selector`
: Guardrail for hold-sensitive decisions. It is not an objective; it is concrete timing margin for the same selector/path group.

`route_branches`
: Branch-level route evidence. Keep every emitted computed branch, not only the largest detour or first branch. The distribution of detour, fanout, PIP count, and recurrence across branches tells whether the issue is concentrated on one branch or spread across the path group.

`route_branches_partial`
: Local caveat only when branch evidence is incomplete. For example, if six candidate branches were evaluated but only five had route geometry, this should be shown here rather than hidden in a global status blob.

`geometry.launch_data_pin_xy`, `capture_data_pin_centroid_xy`, `interior_logic_centroid_xy`
: Concrete tile coordinates for the launch point, capture population, and interior logic population. These are useful because Vivado congestion areas and RapidWright route-pressure regions are also expressed as tile bboxes, so the LLM can compare positions directly without needing a heuristic spatial score.

`geometry.endpoint_midpoint_xy`
: Concrete midpoint between launch and capture. It is useful alongside endpoint coordinates, cell bboxes, and route-pressure bboxes.

`geometry.source_to_capture_centroid_distance_tiles`
: Concrete source-to-capture placement distance. Useful for placement-oriented presets.

`geometry.capture_data_pin_spread_tiles`, `capture_endpoint_pin_count`
: Tells whether the group targets one tight endpoint or a spread endpoint set.

`geometry.cell_bbox_tiles`
: Concrete cell spread. Keep the full bbox coordinates plus area, not just span and area, so the LLM can compare placement against congestion and route-pressure bboxes.

`geometry.clock_region_span`
: Concrete physical span across clock regions. Useful for placement and clock/skew reasoning.

`geometry.clb_site_headroom_in_expanded_bbox`
: Concrete local placement freedom. Placement-oriented actions are less promising when there is little headroom.

`geometry.clb_site_headroom_details`
: Concrete support for the headroom ratio. Available/occupied CLB-like site counts and the expanded bbox make the placement freedom measurement easier to trust and compare.

`geometry.logic_placement_balance`
: Concrete placement imbalance. It tells where interior logic sits relative to launch and capture and how far it is from the direct corridor.

`geometry.hard_block_endpoint_mix`
: Concrete endpoint/resource mix. Paths ending in BRAM/DSP/URAM/CLB can respond differently to placement and routing actions.

`fanout.max_fanout`
: Raw fanout evidence. Keep the count, not a threshold-derived label like `hot_net_count`.

`congestion_and_pressure_overlap.vivado`
: Concrete overlap with Vivado-reported congestion areas. If there are no overlaps, emit only `overlapped_area_count: 0`.

`congestion_and_pressure_overlap.rapidwright_pressure`
: Concrete overlap with RapidWright route-pressure windows. Do not repeat every nonzero overlapping pressure window in every group. Keep the nonzero overlap count, the top few exact overlaps as `[region_id, fraction_candidate_route_pips_inside, path_group_pips_inside_region]`, distribution bins, and a summarized tail. Do not sum fractions as coverage because the 5x5 pressure windows overlap.

`blockers`
: Concrete constraints on physopt freedom for this group. DONT_TOUCH, MARK_DEBUG, fixed placement, locked LUT pins, pblocks, and LUT context affect whether logic, placement, pin, or cell-oriented presets are likely to have room to operate. Emit `pblocks_overlapped_count: 0` only if pblock overlap was actually collected; otherwise annotate it locally as unavailable.

`cross_group_context`
: Only tells whether another emitted group is physically the same problem as rank 1. Keep one relationship for every other emitted candidate group, including weak or zero-overlap relationships. Weak relationships are useful negative evidence when deciding not to bundle groups.

## Fields To Drop From The LLM-Facing Matrix

Drop selector-construction fields:

- `selector`
- `group_kind`
- `timing_startpoint_pin`
- `first_data_source_pin`
- `timing_endpoint_pins`
- `through_data_pins`
- `generated_group_path_tcl`
- `absolute_worst_path_rank_in_selector`
- `canonical_selector_json_sha256_prefix`

Justification: these fields are useful for the deterministic framework and debug artifacts, but the LLM cannot create or modify path groups. Valid path group identity is already captured by `candidate_group_id`.

Drop duplicate urgency fields:

- `current_most_critical_group_id`
- `current_rank`
- `contains_current_absolute_worst_path`

Justification: `criticality_rank: 1` means the current WNS group. The candidate list is sorted by this rank.

Drop raw names unless needed for debug sidecars:

- route branch net names
- source pin names
- sink pin names
- shared net name lists
- shared data source name lists

Justification: names are traceability/debug information. They do not help choose a physopt preset when the LLM can only select group IDs and presets. Names can also invite overinterpretation of hierarchy strings.

Keep named raw coordinates when they identify a concrete population:

- `launch_data_pin_xy`
- `capture_data_pin_centroid_xy`
- `interior_logic_centroid_xy`

Justification: these are concrete measured design facts, not heuristics. They are useful alongside congestion and route-pressure bboxes because the LLM can see whether launch, capture, or interior logic sit near the reported physical pressure. Avoid only naked or ambiguous fields like `centroid_xy` without saying what population was measured.

Drop threshold-derived or heuristic fields:

- `derived_evidence_flags`
- `hot_net_count`
- `top_hot_nets`
- `high_fanout_min`
- `hot_net_candidates_count`
- `sink_cluster_score_max` unless it is a clearly defined raw measurement
- `hard_block_route_crossing_score`
- any route/logic/placement/root-cause score
- any recommended action or recipe label

Justification: the final matrix should provide evidence, not precomputed conclusions.

Drop complete-status and provenance blobs when nothing is partial:

- `source`
- cache keys
- cache hit/miss fields
- `status: "complete"`
- `computed: true`
- `source_limited: false`
- `payload_limited: false`
- limit summaries where no cap or truncation affected the emitted measurement

Justification: these fields are useful for debugging and audit logs, but they are not decision evidence when everything was computed normally. If a cap, missing value, or partial extraction affects a measurement, show that caveat locally beside the affected measurement.

Drop weak cross-group bookkeeping:

- `relationship_reasons`
- bare `shared_physical_regions`
- bare `rapidwright_pressure_region_ids`
- duplicate timing comparison already present in candidate groups

Justification: overlap counts and fractions are the concrete evidence. Region ID lists without counts are easy to overinterpret.

Drop global fields from every per-iteration snapshot:

- target clock
- implementation state
- single-clock-domain marker
- device/action compatibility

Justification: these are session/controller facts. Send them once in `global_context` or keep them entirely in the controller.

## Partial Or Incomplete Measurements

Do not emit global `data_quality`, `feature_quality`, `complete: true`, or `limited: false` fields.

If everything was computed normally, emit only the measurement.

If one measurement is capped, partial, missing, or incomplete, annotate that measurement locally.

Example:

```json
{
  "timing": {
    "path_count": 30,
    "failing_path_count": 30,
    "median_slack_ns": -1.654,
    "tns_ns": -39.13,
    "selector_timing_sample_partial": {
      "queried_path_count": 30,
      "max_paths_requested": 30,
      "reason": "selector_query_cap_reached",
      "affected_fields": [
        "path_count",
        "failing_path_count",
        "median_slack_ns",
        "tns_ns"
      ]
    }
  },
  "route_branches_partial": {
    "candidate_branch_count": 6,
    "emitted_branch_count": 5,
    "route_geometry_unavailable_branch_count": 1,
    "reason": "route_geometry_unavailable_for_one_candidate_branch"
  },
  "blockers": {
    "pblocks_overlapped": {
      "collected": false,
      "reason": "pblock_overlap_query_not_collected"
    }
  }
}
```

Silence means fully computed.

## Differences From The Initial Plan

The final matrix keeps the original plan's main architecture:

- Vivado owns timing truth.
- RapidWright owns physical/routing evidence.
- The snapshot contains top K deterministic candidate path groups in criticality order.
- Cross-group context is only from the most critical group to the other emitted groups.
- Stable group IDs are used.

The final matrix removes parts of the initial plan that supported path-group construction, debugging, or broad planner context rather than preset selection.

1. The selector block is removed.

Initial plan: include canonical selectors, pins, validation fields, generated Tcl, and selector details that are now owned entirely by the deterministic framework.

Final recommendation: keep selector details in deterministic-framework/debug artifacts, not in the LLM matrix.

Justification: the LLM only chooses among already-valid path groups. It cannot generate or modify selectors.

2. Urgency fields are collapsed into `criticality_rank`.

Initial plan: `current_most_critical_group_id`, `current_rank`, and `contains_current_absolute_worst_path`.

Final recommendation: `criticality_rank`, with rank 1 meaning current WNS group.

Justification: this is equivalent information with less duplication.

3. Tcl is removed.

Initial plan: include `generated_group_path_tcl` and sometimes LLM-produced Tcl.

Final recommendation: no Tcl in the feature matrix.

Justification: the controller owns command generation and validation.

4. Net and pin names are removed from the final decision payload.

Initial plan: include shared net lists, source pins, sink pins, and branch net names.

Final recommendation: keep counts and overlap magnitudes in the feature matrix; put names in debug sidecars.

Justification: names are not needed for preset selection and can distract the model.

5. Cross-group context is compacted but not narrowed to only strong matches.

Initial plan: include relationship reasons, shared names, duplicate timing comparison, and shared region ID lists.

Final recommendation: keep one relationship from rank 1 to every other emitted group, but reduce each relationship to route overlap counts/fractions plus shared source/net counts.

Justification: strong overlap is evidence for bundling groups in one action. Weak or zero overlap is useful negative evidence for not bundling them.

6. Concrete breadth is kept even when debug metadata is dropped.

Initial plan: the full emitted matrix included many status and provenance fields, but also contained useful concrete breadth such as all route branches, full bboxes, all overlapping route-pressure regions, and all rank-1 cross relationships.

Final recommendation: drop the status/provenance noise, keep all route branches and full bboxes, and summarize per-group route-pressure overlap with top-K exact rows plus count/bin/tail fields. Keep the full exact pressure-overlap list in debug sidecars, not in the LLM matrix.

Justification: these fields help choose presets. The pressure summary shows whether routing evidence is localized or distributed without spending a large share of the prompt on repeated pressure-window IDs and tiny overlap fractions. Placement can still be compared against global pressure bboxes through the compact pressure-region table.

7. Partial evidence is local, not global.

Initial plan: include full evidence-limit, status, and validation blobs.

Final recommendation: omit complete status, but keep local partial annotations for capped selector timing, unavailable route branch geometry, and uncollected pblock overlap.

Justification: silence should mean complete. Local caveats prevent over-trusting a measurement without making every complete measurement carry audit noise.

8. Derived flags are removed.

Initial plan: optional `derived_evidence_flags`.

Final recommendation: no derived flags in the final feature matrix.

Justification: the user requirement is no threshold-derived values, heuristic classifications, or pre-digested diagnoses.

9. Global context remains, but is sent once.

Initial plan: two-layer model with global context and per-iteration snapshot.

Final recommendation: keep that shape, but do not repeat session facts in every snapshot.

Justification: session facts are useful grounding, but not per-cycle evidence.

10. Previous attempts stay outside the design feature matrix.

Initial plan: include `previous_attempts` in global context.

Final recommendation: keep history as planner/controller context, not as design features.

Justification: previous attempts may guide exploration, but they are not physical/timing measurements of the current path groups.

## Is The Difference Justified?

Yes. The initial plan was broader because it covered candidate-group construction, selector validation, path group lifecycle, and LLM action formatting. The final task is narrower: choose a preset and target IDs from already-valid groups.

That change justifies removing everything the LLM cannot act on:

- selector internals
- generated Tcl
- raw object names
- group construction metadata
- debug provenance when complete
- heuristic labels
- duplicate urgency fields

The retained fields all map directly to concrete recipe-relevant evidence:

- severity: slack, TNS, failing path count
- routing evidence: net delay, all emitted branch PIPs, detour, recurrence, and summarized per-group route-pressure overlap
- logic evidence: logic delay, logic levels, LUT context
- placement evidence: coordinates, endpoint midpoint, full bboxes, balance, headroom ratio and counts, clock region span
- fanout evidence: raw fanout and branch recurrence
- safety/freedom evidence: hold slack and blockers
- trust caveats: local annotations for capped timing samples, unavailable route branch geometry, and uncollected pblock overlap
- multi-group evidence: concrete rank-1 relationships to every other emitted group, including weak or zero-overlap negative evidence

That is the tightest useful feature matrix for the stated LLM job.
