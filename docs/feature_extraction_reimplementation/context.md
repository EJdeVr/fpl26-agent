Context:
Below is the corrected full final architecture. I’m using your refined constraints:

One target device; your controller handles action compatibility.
One target clock domain.
Vivado owns timing truth and Vivado path-group semantics.
RapidWright is used aggressively for fast physical/routing feature extraction.
The LLM gets evidence, not deterministic root-cause labels or heuristic scores.
The snapshot should contain top K deterministic candidate path groups in current criticality order, not an anchor_candidate_group / related_candidate_groups split.
Cross-group context is computed only between the group containing the current absolute worst path and the other emitted groups.
Group IDs must be stable across iterations and must not depend on criticality rank.

The uploaded context correctly identifies the main change: the old extractor collapses selected critical paths into one flat feature vector, but the new architecture must be evidence-first and candidate-path-group-first. It also notes that the current RapidWright congestion_score is only a route-pressure proxy, not Vivado congestion.

1. Authority split: Vivado vs RapidWright
Vivado should own

Use Vivado for anything that depends on the real timing engine or timing constraints:

Task	Reason
Critical path discovery	Vivado has authoritative timing, constraints, clocking, exceptions, setup/hold analysis.
WNS/TNS/failing endpoints	Signoff-relevant timing values.
Per-path slack, requirement, data delay, logic delay, net delay, logic levels	Timing-report quantities.
Setup vs hold classification	Depends on clocks, skew, exceptions, min/max analysis.
Clock skew, uncertainty, CPR if available	Timing-engine-specific.
group_path definition and validation	Vivado path groups are Vivado timing/cost-function objects.
phys_opt_design -path_groups execution	Vivado consumes the generated path groups.
Post-action accept/reject	Use local timing, global timing, and report_phys_opt.

AMD documents get_timing_paths as returning timing path objects for custom reporting and analysis, and group_path as grouping paths for timing/cost-function calculations using -from, -to, and optional -through selectors. phys_opt_design -path_groups then restricts physical optimization to the specified path groups.

RapidWright should own

Use RapidWright for fast physical/topological features from the routed DCP:

Task	Reason
Placement geometry	Sites, tiles, bounding boxes, distances.
Route geometry	PIP count, routed nodes, route tiles, route bbox.
Detour metrics	Routed length vs direct Manhattan distance.
Fanout/load spread	Net fanout, load bbox, driver-to-load centroid.
Route pressure proxy	Post-route resource-use density from actual DCP.
Cross-group physical overlap	Shared nets/cells/PIPs/tiles/regions.
Hard-block endpoint mix / crossings	Physical context around BRAM/DSP/URAM/CLB endpoints.
Local site headroom	Free CLB-like site capacity near candidate group.

Do not let RapidWright decide what is critical. RapidWright’s own documentation notes that Vivado and RWRoute can report different critical paths because they use different timing models, and RapidWright maintainers state that RapidWright does not have Vivado’s production timing delays.

Rule:

Vivado identifies what is timing-important.
RapidWright explains what it physically looks like.
2. Top-level data model

Use two layers.

A. global_context

Sent once at chat/session start.

Purpose: situational awareness only.

It should not include allowed actions, device compatibility, root-cause labels, or recommended actions, because your controller handles compatibility and the LLM should decide from evidence.

{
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
}
B. candidate_path_group_snapshot

Sent every decision cycle.

Purpose: current local evidence for top K candidate groups.

{
  "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
  "iteration": 7,
  "target_clock": "clk_fpl26contest",
  "current_most_critical_group_id": "pg_13af0e919c",
  "candidate_path_groups": [],
  "cross_group_context": {}
}

Important: do not split the data model into anchor_candidate_group and related_candidate_groups. All emitted groups are first-class candidate groups, ordered from most to least critical. The only special field is current_most_critical_group_id, which identifies the group containing the current absolute worst setup path. The uploaded context specifically corrected this point.

3. Candidate path group definition

A candidate path group is a deterministic, bounded set of setup timing paths in the target clock that share an exact canonical selector.

It is not simply Vivado’s original clock path group.

A candidate selector contains:

{
  "selector_schema_version": "candidate_path_selector_v1",
  "target_clock": "clk_fpl26contest",
  "group_kind": "exact_source_to_endpoint",
  "timing_startpoint_pin": "u_top/u0/src_reg/C",
  "first_data_source_pin": "u_top/u0/src_reg/Q",
  "through_data_pins": [],
  "timing_endpoint_pins": [
    "u_top/u1/dst_reg/D"
  ],
  "selector_policy": "setup_same_clock_exact_pins"
}
Why separate timing_startpoint_pin and first_data_source_pin?

Because the timing startpoint object and the routed data branch source are not always the same kind of pin in exported data. For a register-launched path, the timing object may refer to the startpoint register/clocking context, while the physical data branch starts at the Q pin. The pasted context correctly called out that overloading “source” and “sink” is ambiguous; use separate names for timing endpoints and data-branch pins.

Use:

Field	Meaning
timing_startpoint_pin	Vivado timing startpoint identity from the timing path export.
first_data_source_pin	Physical/data branch launch pin used for RapidWright route geometry, usually register Q or equivalent data output.
timing_endpoint_pins	Vivado timing endpoint pin or explicit endpoint set.
capture_data_pin	Physical/data branch sink pin when useful; often same as timing endpoint but not always semantically identical.
through_data_pins	Optional exact through pins used to split a broad source→endpoint family into branches.
4. Candidate group construction algorithm

Use a bounded hierarchical flow.

Step 1 — Vivado global critical sample

Query the top M setup paths for the target clock.

Example:

set paths [get_timing_paths \
    -group clk_fpl26contest \
    -setup \
    -max_paths 200 \
    -nworst 10]

Export for each path:

rank
slack
requirement
datapath delay
net delay
logic delay
logic levels
original Vivado clock/path group
timing startpoint
timing endpoint
ordered pins
ordered cells
ordered nets
branch source/sink pins

Your pasted context says the current Tcl export already has much of this raw material: ordered pins/cells/nets, branch source/sink pins, delay split, slack, group, startpoint, and endpoint.

Step 2 — Initial grouping

Start with exact source-to-endpoint grouping:

target_clock
+ timing_startpoint identity
+ first_data_source_pin
+ timing_endpoint_pin or endpoint set

This produces candidate source→endpoint timing families.

Do not group by:

module prefix
fuzzy hierarchy
whole clock group
broad wildcard
Step 3 — Detect broad/mixed groups

For each candidate, re-query Vivado with a cap:

set local_paths [get_timing_paths \
    -setup \
    -from [get_pins {first_data_source_pin_or_timing_startpoint}] \
    -to   [get_pins {timing_endpoint_pin}] \
    -max_paths 30 \
    -nworst 30]

Record:

{
  "selector_validation": {
    "source": "Vivado get_timing_paths",
    "max_paths_requested": 30,
    "nworst_requested": 30,
    "queried_path_count": 18,
    "truncated_by_cap": false
  }
}

A group is potentially too broad when:

queried_path_count hits the cap
low shared cells/nets across paths
large route/cell bbox
different first branches
different top delay contributors
one shared source fans out into separable endpoint/branch families
Step 4 — Split only when needed

If source→endpoint is broad or mixed, split using one or two exact through_data_pins or branch anchors.

Example selector:

{
  "group_kind": "through_branch_split",
  "timing_startpoint_pin": "u_top/u0/src_reg/C",
  "first_data_source_pin": "u_top/u0/src_reg/Q",
  "through_data_pins": [
    "u_top/u_mid/mux_i_12/I1"
  ],
  "timing_endpoint_pins": [
    "u_top/u1/dst_reg/D"
  ]
}

Generated Vivado path group:

group_path -name pg_13af0e919c \
    -from    [get_pins {u_top/u0/src_reg/Q}] \
    -through [get_pins {u_top/u_mid/mux_i_12/I1}] \
    -to      [get_pins {u_top/u1/dst_reg/D}]

Good through anchors:

Anchor	Reason
Branch pin exported by Vivado timing path	Stable relative to the timing path.
High-delay branch net	Useful for route/detour/fanout evidence.
High logic-delay LUT input pin	Useful for pin/restructuring evidence.
Common branch point across multiple failing paths	Captures a real timing family.

Avoid full exact path chains such as:

-through net1 -through lut1 -through net2 -through lut2 -through net3

They overfit one implementation and can become useless after a small physopt change.

Step 5 — Generate deterministic IDs

Generate IDs from the canonical selector, not from rank.

candidate_group_id = "pg_" + first_10_or_12_hex(sha256(canonical_selector_json))
generated_vivado_path_group_name = candidate_group_id

Hash input:

{
  "selector_schema_version": "candidate_path_selector_v1",
  "target_clock": "clk_fpl26contest",
  "group_kind": "exact_source_to_endpoint",
  "timing_startpoint_pin": "u_top/u0/src_reg/C",
  "first_data_source_pin": "u_top/u0/src_reg/Q",
  "through_data_pins": [],
  "timing_endpoint_pins": [
    "u_top/u1/dst_reg/D"
  ],
  "selector_policy": "setup_same_clock_exact_pins"
}

current_rank may change between iterations. candidate_group_id must not.

Step 6 — Rank and emit top K

Rank candidate groups each iteration by:

worst_slack_ns
then local TNS
then number of failing paths

Emit top K in criticality order:

{
  "current_rank": 1,
  "contains_current_absolute_worst_path": true
}

The group containing rank-1 global worst path is referenced by:

"current_most_critical_group_id": "pg_13af0e919c"
5. global_context fields

The global context is sent once. It should be small, source-backed, and non-prescriptive.

A. analysis_scope
"analysis_scope": {
  "implementation_state": "fully_placed_and_routed",
  "target_clock": "clk_fpl26contest",
  "single_clock_domain_only": true,
  "checkpoint_id": "iter_00_start"
}

Meaning:

Field	Meaning
implementation_state	Always routed, so post-route physopt context.
target_clock	The only timing domain under consideration.
single_clock_domain_only	Tells LLM not to reason about CDC unless local fields contradict.
checkpoint_id	Traceability for the DCP/timing state.
B. baseline_timing

Vivado source.

"baseline_timing": {
  "source": "Vivado report_timing_summary",
  "setup": {
    "wns_ns": -1.686,
    "tns_ns": -42.8,
    "num_failing_endpoints": 164
  },
  "hold": {
    "whs_ns": 0.023,
    "ths_ns": 0.0,
    "num_failing_endpoints": 0
  },
  "clock_period_ns": 1.57
}

Meaning:

Field	Meaning
wns_ns	Worst setup slack.
tns_ns	Total negative setup slack.
num_failing_endpoints	How widespread failures are.
whs_ns	Worst hold slack.
ths_ns	Total hold slack violation.
clock_period_ns	Timing scale.
C. critical_sample_distribution

Vivado source, over bounded top paths.

Use net_delay_percent, not route_delay_percent, because Vivado reports net/interconnect delay rather than a separate signoff “route delay” category. The uploaded context explicitly corrected this naming.

"critical_sample_distribution": {
  "source": "Vivado top setup paths",
  "sample_definition": "top 200 setup paths in clk_fpl26contest",
  "setup_slack_ns": {
    "min": -1.686,
    "p10": -1.51,
    "median": -0.84,
    "p90": -0.12
  },
  "logic_levels": {
    "min": 2,
    "median": 5,
    "max": 9
  },
  "net_delay_percent": {
    "median": 84.9,
    "p90": 91.2
  },
  "logic_delay_percent": {
    "median": 15.1,
    "p90": 38.5
  },
  "clock_skew_ns": {
    "min": -0.08,
    "median": -0.02,
    "max": 0.04
  }
}

Purpose: lets the LLM compare a candidate group against global norms.

D. physical_pressure

RapidWright or Vivado utilization, but keep it compact.

"physical_pressure": {
  "source": "RapidWright DCP + optional Vivado utilization",
  "utilization": {
    "lut_percent": 72.1,
    "ff_percent": 48.6,
    "bram_percent": 63.0,
    "dsp_percent": 81.5,
    "uram_percent": 0.0
  },
  "placement": {
    "target_clock_logic_bbox_tiles": {
      "xmin": 12,
      "xmax": 187,
      "ymin": 34,
      "ymax": 292,
      "area_tiles2": 45584
    },
    "num_loc_fixed_cells_in_target_clock": 18,
    "num_bel_fixed_cells_in_target_clock": 6
  }
}

Meaning:

Field	Use
Utilization percentages	High utilization constrains placement/replication freedom.
Clock logic bbox	Shows global spread of target-clock logic.
LOC/BEL fixed cells	Placement optimization may have limited freedom.
E. vivado_congestion_summary

Do not use vague labels like medium. AMD defines a congested area as the smallest square covering adjacent INT/CLB tiles where directional interconnect utilization is close to or over 100%, and the congestion level is the positive integer side length of that square.

"vivado_congestion_summary": {
  "source": "report_design_analysis -congestion",
  "collected": true,
  "stage": "initial_estimated_router_congestion",
  "definition": "Vivado-reported congestion area; level is tool-reported square side length, not low/medium/high.",
  "num_reported_congestion_areas": 2,
  "max_congestion_level": 5,
  "areas": [
    {
      "area_id": "vivado_cong_0",
      "level": 5,
      "direction": "E",
      "bbox_tiles": {
        "xmin": 40,
        "xmax": 44,
        "ymin": 100,
        "ymax": 104
      },
      "routing_utilization_percent": 97.3
    }
  ]
}

If not collected:

"vivado_congestion_summary": {
  "source": "report_design_analysis -congestion",
  "collected": false,
  "reason": "not_run"
}

No congestion_available.

F. rapidwright_routing_pressure_summary

This is not Vivado congestion. It is a post-route resource-use proxy.

"rapidwright_routing_pressure_summary": {
  "source": "routed_dcp",
  "computed": true,
  "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
  "window_size_tiles": [5, 5],
  "top_pressure_regions": [
    {
      "region_id": "rw_pressure_0",
      "bbox_tiles": {
        "xmin": 39,
        "xmax": 43,
        "ymin": 99,
        "ymax": 103
      },
      "used_pips_in_window": 184,
      "unique_nets_crossing_window": 71
    }
  ]
}
G. global_fanout_context

RapidWright or Vivado/RapidWright combined.

"global_fanout_context": {
  "source": "RapidWright netlist/connectivity",
  "num_nets_fanout_gt_100": 17,
  "num_nets_fanout_gt_500": 2,
  "top_high_fanout_nets": [
    {
      "net": "u_top/u_ctrl/enable_all",
      "fanout": 942,
      "load_bbox_area_tiles2": 38422,
      "appears_in_critical_sample": true
    }
  ]
}
H. optimization_blockers
"optimization_blockers": {
  "source": "Vivado properties + RapidWright DCP metadata where available",
  "dont_touch_objects_in_target_clock": 12,
  "mark_debug_objects_in_target_clock": 31,
  "lock_pins_luts_in_target_clock": 88,
  "loc_fixed_cells_in_target_clock": 18,
  "bel_fixed_cells_in_target_clock": 6,
  "num_pblocks_touching_target_clock_logic": 2
}
I. previous_attempts

Use stable candidate group IDs.

"previous_attempts": [
  {
    "iteration": 6,
    "target_candidate_group_ids": [
      "pg_13af0e919c",
      "pg_8ab22c1a93"
    ],
    "action": "phys_opt_design -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}",
    "accepted": true,
    "global_wns_before_ns": -1.82,
    "global_wns_after_ns": -1.69,
    "global_tns_before_ns": -48.2,
    "global_tns_after_ns": -42.8,
    "per_group_result": [
      {
        "candidate_group_id": "pg_13af0e919c",
        "worst_slack_before_ns": -1.82,
        "worst_slack_after_ns": -1.69
      }
    ]
  }
]

This lets the LLM recognize a stable group even if its criticality rank changes later. The uploaded context also recommends history keyed by stable group IDs.

6. Per-iteration snapshot structure
{
  "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
  "iteration": 7,
  "target_clock": "clk_fpl26contest",
  "current_most_critical_group_id": "pg_13af0e919c",
  "candidate_path_groups": [],
  "cross_group_context": {}
}
candidate_path_groups

All top K groups, ordered by current criticality.

Each group has:

{
  "candidate_group_id": "pg_13af0e919c",
  "generated_vivado_path_group_name": "pg_13af0e919c",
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
7. Candidate group field definitions
A. selector
"selector": {
  "selector_schema_version": "candidate_path_selector_v1",
  "group_kind": "through_branch_split",
  "selector_policy": "setup_same_clock_exact_pins",
  "timing_startpoint_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/C",
  "first_data_source_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
  "through_data_pins": [
    "isp_int/ccm_inst/pipe_3_tlast_i_1/I1"
  ],
  "timing_endpoint_pins": [
    "isp_int/demosaic_inst/ram_reg_bram_1/ENBWREN"
  ],
  "generated_group_path_tcl": "group_path -name pg_13af0e919c -from [get_pins {isp_int/skidbuffer2_inst/skid_tvalid_reg/Q}] -through [get_pins {isp_int/ccm_inst/pipe_3_tlast_i_1/I1}] -to [get_pins {isp_int/demosaic_inst/ram_reg_bram_1/ENBWREN}]",
  "validation": {
    "source": "Vivado get_timing_paths",
    "max_paths_requested": 30,
    "nworst_requested": 30,
    "queried_path_count": 4,
    "truncated_by_cap": false,
    "absolute_worst_path_rank_in_selector": 1
  }
}
B. timing

Vivado source.

"timing": {
  "source": "Vivado get_timing_paths",
  "path_count": 4,
  "worst_slack_ns": -1.686,
  "median_slack_ns": -1.677,
  "tns_ns": -6.706,
  "requirement_ns": 1.57,
  "datapath_delay_ns": {
    "median": 2.88,
    "max": 2.889
  },
  "net_delay_ns": {
    "median": 2.517,
    "max": 2.529
  },
  "logic_delay_ns": {
    "median": 0.363,
    "max": 0.367
  },
  "net_delay_percent": {
    "median": 87.4,
    "max": 87.6
  },
  "logic_delay_percent": {
    "median": 12.6,
    "max": 12.7
  },
  "logic_levels": {
    "median": 5,
    "max": 5
  },
  "setup_clock_skew_ns": {
    "median": -0.02,
    "max_abs": 0.04
  },
  "hold_slack_ns_for_selector": {
    "source": "Vivado hold query with same selector",
    "collected": true,
    "min": 0.023
  }
}

Definitions:

Field	Meaning
worst_slack_ns	Minimum setup slack among paths captured by selector.
median_slack_ns	Median setup slack among captured paths.
tns_ns	Sum of negative slacks in selector.
datapath_delay_ns	Vivado data path delay.
net_delay_ns	Vivado interconnect/net component.
logic_delay_ns	Vivado logic/cell component.
net_delay_percent	net_delay_ns / datapath_delay_ns * 100.
logic_delay_percent	logic_delay_ns / datapath_delay_ns * 100.
logic_levels	Vivado logic-level count.
hold_slack_ns_for_selector	Separate hold query for the same selector, if collected.
C. geometry

RapidWright source.

Avoid naked centroid_xy. Every centroid must name its population. The uploaded context explicitly flags naked centroids as ambiguous and recommends explicit logic/route/endpoint populations plus balance metrics.

"geometry": {
  "source": "RapidWright routed DCP",
  "launch_data_pin_xy": [72, 108],
  "capture_data_pin_centroid_xy": [128.4, 121.7],
  "capture_data_pin_spread_tiles": 42,
  "source_to_capture_centroid_distance_tiles": 77,
  "endpoint_midpoint_xy": [100.2, 114.9],
  "cell_bbox_tiles": {
    "xmin": 72,
    "xmax": 131,
    "ymin": 84,
    "ymax": 126,
    "area_tiles2": 2580
  },
  "route_bbox_tiles": {
    "xmin": 70,
    "xmax": 144,
    "ymin": 80,
    "ymax": 140,
    "area_tiles2": 4575
  },
  "interior_logic_centroid_xy": [94.0, 112.0],
  "route_centroid_xy": [109.8, 113.6],
  "logic_placement_balance": {
    "definition": "Interior logic cells only; excludes launch/capture endpoints.",
    "along_launch_to_capture_fraction": 0.39,
    "perpendicular_offset_tiles": 3.1,
    "source_side_cell_fraction": 0.62,
    "sink_side_cell_fraction": 0.38
  },
  "route_detour_shape": {
    "route_centroid_perpendicular_offset_tiles": 18.0,
    "route_bbox_area_tiles2": 4575
  },
  "clock_region_span": 2,
  "clb_site_headroom_in_expanded_bbox": 0.59,
  "hard_block_endpoint_mix": {
    "clb": 0.5,
    "bram": 0.5,
    "dsp": 0.0,
    "uram": 0.0
  },
  "hard_block_route_crossing_score": 0.012
}

Definitions:

Field	Meaning
launch_data_pin_xy	Tile coordinate of data launch pin.
capture_data_pin_centroid_xy	Average coordinate of capture endpoint pins if endpoint set has multiple pins.
capture_data_pin_spread_tiles	Spatial spread of capture pins.
endpoint_midpoint_xy	Midpoint between launch data pin and capture centroid.
interior_logic_centroid_xy	Average location of interior timing-path logic cells, excluding endpoints.
route_centroid_xy	Average or weighted average of route tiles/PIPs.
along_launch_to_capture_fraction	Projection of interior logic centroid onto launch→capture line: 0 near launch, 0.5 centered, 1 near capture.
perpendicular_offset_tiles	Distance of logic centroid from direct launch→capture corridor.
route_centroid_perpendicular_offset_tiles	Whether route bows away from direct endpoint corridor.
clb_site_headroom_in_expanded_bbox	Approximate local CLB placement freedom.
hard_block_endpoint_mix	Endpoint/cell mix involving CLB/BRAM/DSP/URAM.
D. route_branches

RapidWright route features for specific data branches corresponding to Vivado timing pins.

"route_branches": [
  {
    "source": "RapidWright routed net/PIP traversal",
    "net": "isp_int/skidbuffer2_inst/skid_tvalid",
    "source_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
    "sink_pin": "isp_int/ccm_inst/pipe_3_tlast_i_1/I1",
    "fanout": 206,
    "appears_in_path_count": 4,
    "routed_length_tiles": 96,
    "direct_distance_tiles": 32,
    "detour_ratio": 3.0,
    "route_tile_count": 41,
    "route_pip_count": 55,
    "alternate_routing_richness": 0.22,
    "clock_like": false
  }
]

Definitions:

Field	Meaning
routed_length_tiles	Approximate path length from traversed route tiles/nodes.
direct_distance_tiles	Manhattan distance from branch source to sink.
detour_ratio	routed_length_tiles / max(1, direct_distance_tiles), clamped to at least 1.0.
route_tile_count	Number of unique route tiles used by branch.
route_pip_count	Number of PIPs used.
alternate_routing_richness	Local alternative routing availability proxy; define your exact calculation in implementation docs.
appears_in_path_count	How many captured timing paths use this branch.

Do not call this a timing root cause. It is geometric evidence.

E. fanout

RapidWright connectivity/load geometry.

"fanout": {
  "source": "RapidWright netlist/connectivity",
  "hot_net_count": 1,
  "max_fanout": 206,
  "sink_cluster_score_max": 0.37,
  "top_hot_nets": [
    {
      "net": "isp_int/skidbuffer2_inst/skid_tvalid",
      "fanout": 206,
      "load_bbox_area_tiles2": 9800,
      "critical_group_coverage": 4,
      "driver_to_load_centroid_distance_tiles": 44
    }
  ]
}
F. congestion_and_pressure_overlap

Separate Vivado congestion from RapidWright route pressure.

"congestion_and_pressure_overlap": {
  "vivado": {
    "source": "overlap with vivado_congestion_summary areas",
    "collected": true,
    "areas": [
      {
        "area_id": "vivado_cong_0",
        "level": 5,
        "direction": "E",
        "fraction_route_pips_inside": 0.31,
        "num_path_cells_inside": 3,
        "num_path_route_pips_inside": 17
      }
    ]
  },
  "rapidwright_pressure": {
    "source": "overlap with RapidWright pressure windows",
    "computed": true,
    "regions": [
      {
        "region_id": "rw_pressure_0",
        "path_group_pips_inside_region": 17,
        "fraction_worst_path_pips_inside": 0.31
      }
    ]
  }
}
G. blockers
"blockers": {
  "source": "Vivado properties + RapidWright object metadata",
  "dont_touch_cells": 0,
  "mark_debug_nets": 0,
  "lock_pins_luts": 2,
  "loc_fixed_cells": 1,
  "bel_fixed_cells": 0,
  "pblocks_overlapped": [
    "pblock_compute"
  ]
}
H. derived_evidence_flags

Optional, non-authoritative. These should be traceable to raw fields.

"derived_evidence_flags": {
  "route_dominated_by_delay_split": true,
  "detour_supported_by_branch_geometry": true,
  "congestion_overlap_present": true,
  "high_fanout_branch_present": true,
  "logic_depth_extreme_relative_to_sample": false,
  "hold_margin_available_for_selector": true
}

Do not use names like:

"root_cause": "routing"

or:

"recommended_action": "routing_opt"

The context explicitly recommends derived evidence flags rather than root-cause verdicts.

8. Cross-group context

Only compute cross-group context between:

current_most_critical_group_id
and each other emitted candidate group

No all-vs-all matrix.

"cross_group_context": {
  "reference_group_id": "pg_13af0e919c",
  "definition": "Relationships are measured only between the current most critical group and each other emitted candidate group.",
  "relationships": [
    {
      "other_candidate_group_id": "pg_8ab22c1a93",
      "relationship_reasons": [
        "shared_first_data_source_pin",
        "shared_net",
        "shared_route_pips",
        "shared_vivado_congestion_area"
      ],
      "timing_comparison": {
        "reference_worst_slack_ns": -1.686,
        "other_worst_slack_ns": -1.421,
        "other_tns_ns": -4.1
      },
      "shared_data_sources": [
        "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q"
      ],
      "shared_nets": [
        "isp_int/skidbuffer2_inst/skid_tvalid"
      ],
      "route_overlap": {
        "shared_route_pip_count": 19,
        "shared_route_tile_count": 14,
        "reference_fraction_route_pips_shared": 0.35,
        "other_fraction_route_pips_shared": 0.28
      },
      "shared_physical_regions": {
        "vivado_congestion_area_ids": [
          "vivado_cong_0"
        ],
        "rapidwright_pressure_region_ids": [
          "rw_pressure_0"
        ]
      }
    }
  ]
}

Use reference_group_id, not anchor, if you want neutral terminology. The uploaded context specifically converged on current most critical group + top K groups, not a separate anchor/related object model.

9. Recipe-relevant evidence fields

Do not classify for the LLM, but include enough evidence for it to reason.

Recipe	Evidence fields
routing_opt	High net_delay_percent, high branch detour_ratio, meaningful route_pip_count, high net delay in one/few branches, low/moderate logic levels, congestion/pressure overlap.
placement_opt	Large cell_bbox, large source→capture distance, large logic_placement_balance.perpendicular_offset_tiles, source/sink-skewed logic placement, enough CLB headroom, few fixed cells.
critical_pin_opt	LUTs on path, late-arriving LUT input pins, lock_pins_luts, top logic-delay LUT cells.
hold_fix	Negative or low hold slack for selector, short data paths, setup slack margin.
aggressive_hold_fix	Many hold violations or severe hold slack problems; include setup margin risk.
clock_opt	Clock skew large relative to slack failure, same clock domain, hold slack margin.
restruct_opt	High logic_delay_percent, high logic_levels, LUT-heavy path, few DONT_TOUCH/MARK_DEBUG.
critical_cell_opt	High fanout branch, wide load bbox, high route delay on high-fanout net, shared source/net across multiple candidate groups.
10. Path group lifecycle during optimization

Create only the generated Vivado groups needed for the current action.

Example:

group_path -name pg_13af0e919c \
    -from    [get_pins {isp_int/skidbuffer2_inst/skid_tvalid_reg/Q}] \
    -through [get_pins {isp_int/ccm_inst/pipe_3_tlast_i_1/I1}] \
    -to      [get_pins {isp_int/demosaic_inst/ram_reg_bram_1/ENBWREN}]

group_path -name pg_8ab22c1a93 \
    -from [get_pins {...}] \
    -to   [get_pins {...}]

phys_opt_design -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}

Afterwards:

report_timing -group pg_13af0e919c -max_paths 20 -nworst 20
report_timing -group pg_8ab22c1a93 -max_paths 20 -nworst 20
report_timing_summary
report_phys_opt

Use checkpoints for accept/reject. Avoid accumulating thousands of long-lived groups. If you stay in one open design session, reset group membership using group_path -default with the same selectors.

11. Full example JSON

This is the kind of data you would give the LLM. Values are illustrative.

{
  "global_context": {
    "schema_version": "llm_physopt_global_context_v2",
    "analysis_scope": {
      "implementation_state": "fully_placed_and_routed",
      "target_clock": "clk_fpl26contest",
      "single_clock_domain_only": true,
      "checkpoint_id": "iter_00_start"
    },
    "baseline_timing": {
      "source": "Vivado report_timing_summary",
      "setup": {
        "wns_ns": -1.686,
        "tns_ns": -42.8,
        "num_failing_endpoints": 164
      },
      "hold": {
        "whs_ns": 0.023,
        "ths_ns": 0.0,
        "num_failing_endpoints": 0
      },
      "clock_period_ns": 1.57
    },
    "critical_sample_distribution": {
      "source": "Vivado top setup paths",
      "sample_definition": "top 200 setup paths in clk_fpl26contest",
      "setup_slack_ns": {
        "min": -1.686,
        "p10": -1.51,
        "median": -0.84,
        "p90": -0.12
      },
      "logic_levels": {
        "min": 2,
        "median": 5,
        "max": 9
      },
      "net_delay_percent": {
        "median": 84.9,
        "p90": 91.2
      },
      "logic_delay_percent": {
        "median": 15.1,
        "p90": 38.5
      },
      "clock_skew_ns": {
        "min": -0.08,
        "median": -0.02,
        "max": 0.04
      }
    },
    "physical_pressure": {
      "source": "RapidWright routed DCP",
      "utilization": {
        "lut_percent": 72.1,
        "ff_percent": 48.6,
        "bram_percent": 63.0,
        "dsp_percent": 81.5,
        "uram_percent": 0.0
      },
      "placement": {
        "target_clock_logic_bbox_tiles": {
          "xmin": 12,
          "xmax": 187,
          "ymin": 34,
          "ymax": 292,
          "area_tiles2": 45584
        },
        "num_loc_fixed_cells_in_target_clock": 18,
        "num_bel_fixed_cells_in_target_clock": 6
      }
    },
    "vivado_congestion_summary": {
      "source": "report_design_analysis -congestion",
      "collected": true,
      "stage": "initial_estimated_router_congestion",
      "definition": "Vivado-reported congestion area; level is tool-reported square side length, not low/medium/high.",
      "num_reported_congestion_areas": 2,
      "max_congestion_level": 5,
      "areas": [
        {
          "area_id": "vivado_cong_0",
          "level": 5,
          "direction": "E",
          "bbox_tiles": {
            "xmin": 40,
            "xmax": 44,
            "ymin": 100,
            "ymax": 104
          },
          "routing_utilization_percent": 97.3
        }
      ]
    },
    "rapidwright_routing_pressure_summary": {
      "source": "routed_dcp",
      "computed": true,
      "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
      "window_size_tiles": [5, 5],
      "top_pressure_regions": [
        {
          "region_id": "rw_pressure_0",
          "bbox_tiles": {
            "xmin": 39,
            "xmax": 43,
            "ymin": 99,
            "ymax": 103
          },
          "used_pips_in_window": 184,
          "unique_nets_crossing_window": 71
        }
      ]
    },
    "global_fanout_context": {
      "source": "RapidWright netlist/connectivity",
      "num_nets_fanout_gt_100": 17,
      "num_nets_fanout_gt_500": 2,
      "top_high_fanout_nets": [
        {
          "net": "u_top/u_ctrl/enable_all",
          "fanout": 942,
          "load_bbox_area_tiles2": 38422,
          "appears_in_critical_sample": true
        }
      ]
    },
    "optimization_blockers": {
      "source": "Vivado properties + RapidWright metadata",
      "dont_touch_objects_in_target_clock": 12,
      "mark_debug_objects_in_target_clock": 31,
      "lock_pins_luts_in_target_clock": 88,
      "loc_fixed_cells_in_target_clock": 18,
      "bel_fixed_cells_in_target_clock": 6,
      "num_pblocks_touching_target_clock_logic": 2
    },
    "previous_attempts": []
  },
  "candidate_path_group_snapshot": {
    "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
    "iteration": 7,
    "target_clock": "clk_fpl26contest",
    "current_most_critical_group_id": "pg_13af0e919c",
    "candidate_path_groups": [
      {
        "candidate_group_id": "pg_13af0e919c",
        "generated_vivado_path_group_name": "pg_13af0e919c",
        "original_vivado_clock_group": "clk_fpl26contest",
        "current_rank": 1,
        "contains_current_absolute_worst_path": true,
        "selector": {
          "selector_schema_version": "candidate_path_selector_v1",
          "group_kind": "through_branch_split",
          "selector_policy": "setup_same_clock_exact_pins",
          "timing_startpoint_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/C",
          "first_data_source_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
          "through_data_pins": [
            "isp_int/ccm_inst/pipe_3_tlast_i_1/I1"
          ],
          "timing_endpoint_pins": [
            "isp_int/demosaic_inst/ram_reg_bram_1/ENBWREN"
          ],
          "canonical_selector_json_sha256_prefix": "13af0e919c",
          "generated_group_path_tcl": "group_path -name pg_13af0e919c -from [get_pins {isp_int/skidbuffer2_inst/skid_tvalid_reg/Q}] -through [get_pins {isp_int/ccm_inst/pipe_3_tlast_i_1/I1}] -to [get_pins {isp_int/demosaic_inst/ram_reg_bram_1/ENBWREN}]",
          "validation": {
            "source": "Vivado get_timing_paths",
            "max_paths_requested": 30,
            "nworst_requested": 30,
            "queried_path_count": 4,
            "truncated_by_cap": false,
            "absolute_worst_path_rank_in_selector": 1
          }
        },
        "timing": {
          "source": "Vivado get_timing_paths",
          "path_count": 4,
          "worst_slack_ns": -1.686,
          "median_slack_ns": -1.677,
          "tns_ns": -6.706,
          "requirement_ns": 1.57,
          "datapath_delay_ns": {
            "median": 2.88,
            "max": 2.889
          },
          "net_delay_ns": {
            "median": 2.517,
            "max": 2.529
          },
          "logic_delay_ns": {
            "median": 0.363,
            "max": 0.367
          },
          "net_delay_percent": {
            "median": 87.4,
            "max": 87.6
          },
          "logic_delay_percent": {
            "median": 12.6,
            "max": 12.7
          },
          "logic_levels": {
            "median": 5,
            "max": 5
          },
          "setup_clock_skew_ns": {
            "median": -0.02,
            "max_abs": 0.04
          },
          "hold_slack_ns_for_selector": {
            "source": "Vivado hold query with same selector",
            "collected": true,
            "min": 0.023
          }
        },
        "geometry": {
          "source": "RapidWright routed DCP",
          "launch_data_pin_xy": [72, 108],
          "capture_data_pin_centroid_xy": [128.4, 121.7],
          "capture_data_pin_spread_tiles": 42,
          "source_to_capture_centroid_distance_tiles": 77,
          "endpoint_midpoint_xy": [100.2, 114.9],
          "cell_bbox_tiles": {
            "xmin": 72,
            "xmax": 131,
            "ymin": 84,
            "ymax": 126,
            "area_tiles2": 2580
          },
          "route_bbox_tiles": {
            "xmin": 70,
            "xmax": 144,
            "ymin": 80,
            "ymax": 140,
            "area_tiles2": 4575
          },
          "interior_logic_centroid_xy": [94.0, 112.0],
          "route_centroid_xy": [109.8, 113.6],
          "logic_placement_balance": {
            "definition": "Interior logic cells only; excludes launch/capture endpoints.",
            "along_launch_to_capture_fraction": 0.39,
            "perpendicular_offset_tiles": 3.1,
            "source_side_cell_fraction": 0.62,
            "sink_side_cell_fraction": 0.38
          },
          "route_detour_shape": {
            "route_centroid_perpendicular_offset_tiles": 18.0,
            "route_bbox_area_tiles2": 4575
          },
          "clock_region_span": 2,
          "clb_site_headroom_in_expanded_bbox": 0.59,
          "hard_block_endpoint_mix": {
            "clb": 0.5,
            "bram": 0.5,
            "dsp": 0.0,
            "uram": 0.0
          },
          "hard_block_route_crossing_score": 0.012
        },
        "route_branches": [
          {
            "source": "RapidWright routed net/PIP traversal",
            "net": "isp_int/skidbuffer2_inst/skid_tvalid",
            "source_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
            "sink_pin": "isp_int/ccm_inst/pipe_3_tlast_i_1/I1",
            "fanout": 206,
            "appears_in_path_count": 4,
            "routed_length_tiles": 96,
            "direct_distance_tiles": 32,
            "detour_ratio": 3.0,
            "route_tile_count": 41,
            "route_pip_count": 55,
            "alternate_routing_richness": 0.22,
            "clock_like": false
          }
        ],
        "fanout": {
          "source": "RapidWright netlist/connectivity",
          "hot_net_count": 1,
          "max_fanout": 206,
          "sink_cluster_score_max": 0.37,
          "top_hot_nets": [
            {
              "net": "isp_int/skidbuffer2_inst/skid_tvalid",
              "fanout": 206,
              "load_bbox_area_tiles2": 9800,
              "critical_group_coverage": 4,
              "driver_to_load_centroid_distance_tiles": 44
            }
          ]
        },
        "congestion_and_pressure_overlap": {
          "vivado": {
            "source": "overlap with vivado_congestion_summary areas",
            "collected": true,
            "areas": [
              {
                "area_id": "vivado_cong_0",
                "level": 5,
                "direction": "E",
                "fraction_route_pips_inside": 0.31,
                "num_path_cells_inside": 3,
                "num_path_route_pips_inside": 17
              }
            ]
          },
          "rapidwright_pressure": {
            "source": "overlap with RapidWright pressure windows",
            "computed": true,
            "regions": [
              {
                "region_id": "rw_pressure_0",
                "path_group_pips_inside_region": 17,
                "fraction_worst_path_pips_inside": 0.31
              }
            ]
          }
        },
        "blockers": {
          "source": "Vivado properties + RapidWright object metadata",
          "dont_touch_cells": 0,
          "mark_debug_nets": 0,
          "lock_pins_luts": 2,
          "loc_fixed_cells": 1,
          "bel_fixed_cells": 0,
          "pblocks_overlapped": [
            "pblock_compute"
          ]
        },
        "derived_evidence_flags": {
          "route_dominated_by_delay_split": true,
          "detour_supported_by_branch_geometry": true,
          "congestion_overlap_present": true,
          "high_fanout_branch_present": true,
          "logic_depth_extreme_relative_to_sample": false,
          "hold_margin_available_for_selector": true
        }
      },
      {
        "candidate_group_id": "pg_8ab22c1a93",
        "generated_vivado_path_group_name": "pg_8ab22c1a93",
        "original_vivado_clock_group": "clk_fpl26contest",
        "current_rank": 2,
        "contains_current_absolute_worst_path": false,
        "selector": {
          "selector_schema_version": "candidate_path_selector_v1",
          "group_kind": "exact_source_to_endpoint",
          "selector_policy": "setup_same_clock_exact_pins",
          "timing_startpoint_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/C",
          "first_data_source_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
          "through_data_pins": [],
          "timing_endpoint_pins": [
            "isp_int/other_block/some_reg/D"
          ],
          "canonical_selector_json_sha256_prefix": "8ab22c1a93",
          "generated_group_path_tcl": "group_path -name pg_8ab22c1a93 -from [get_pins {isp_int/skidbuffer2_inst/skid_tvalid_reg/Q}] -to [get_pins {isp_int/other_block/some_reg/D}]",
          "validation": {
            "source": "Vivado get_timing_paths",
            "max_paths_requested": 30,
            "nworst_requested": 30,
            "queried_path_count": 8,
            "truncated_by_cap": false
          }
        },
        "timing": {
          "source": "Vivado get_timing_paths",
          "path_count": 8,
          "worst_slack_ns": -1.421,
          "median_slack_ns": -1.232,
          "tns_ns": -4.1,
          "requirement_ns": 1.57,
          "datapath_delay_ns": {
            "median": 2.61,
            "max": 2.73
          },
          "net_delay_percent": {
            "median": 82.0,
            "max": 86.5
          },
          "logic_delay_percent": {
            "median": 18.0,
            "max": 24.0
          },
          "logic_levels": {
            "median": 4,
            "max": 5
          }
        },
        "geometry": {
          "source": "RapidWright routed DCP",
          "launch_data_pin_xy": [72, 108],
          "capture_data_pin_centroid_xy": [132.0, 119.0],
          "source_to_capture_centroid_distance_tiles": 71,
          "cell_bbox_tiles": {
            "xmin": 74,
            "xmax": 133,
            "ymin": 88,
            "ymax": 130,
            "area_tiles2": 2580
          },
          "route_bbox_tiles": {
            "xmin": 70,
            "xmax": 145,
            "ymin": 82,
            "ymax": 137,
            "area_tiles2": 4256
          },
          "interior_logic_centroid_xy": [96.1, 113.9],
          "route_centroid_xy": [110.4, 114.2],
          "logic_placement_balance": {
            "along_launch_to_capture_fraction": 0.41,
            "perpendicular_offset_tiles": 4.8,
            "source_side_cell_fraction": 0.58,
            "sink_side_cell_fraction": 0.42
          },
          "route_detour_shape": {
            "route_centroid_perpendicular_offset_tiles": 16.1,
            "route_bbox_area_tiles2": 4256
          }
        },
        "route_branches": [
          {
            "source": "RapidWright routed net/PIP traversal",
            "net": "isp_int/skidbuffer2_inst/skid_tvalid",
            "source_pin": "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q",
            "sink_pin": "isp_int/other_block/some_lut/I2",
            "fanout": 206,
            "appears_in_path_count": 8,
            "routed_length_tiles": 88,
            "direct_distance_tiles": 35,
            "detour_ratio": 2.51,
            "route_tile_count": 37,
            "route_pip_count": 49,
            "alternate_routing_richness": 0.25,
            "clock_like": false
          }
        ],
        "fanout": {
          "max_fanout": 206,
          "top_hot_nets": [
            {
              "net": "isp_int/skidbuffer2_inst/skid_tvalid",
              "fanout": 206,
              "load_bbox_area_tiles2": 9800,
              "critical_group_coverage": 8
            }
          ]
        },
        "congestion_and_pressure_overlap": {
          "vivado": {
            "collected": true,
            "areas": [
              {
                "area_id": "vivado_cong_0",
                "level": 5,
                "fraction_route_pips_inside": 0.28,
                "num_path_route_pips_inside": 14
              }
            ]
          },
          "rapidwright_pressure": {
            "computed": true,
            "regions": [
              {
                "region_id": "rw_pressure_0",
                "path_group_pips_inside_region": 13,
                "fraction_worst_path_pips_inside": 0.27
              }
            ]
          }
        },
        "blockers": {
          "dont_touch_cells": 0,
          "mark_debug_nets": 0,
          "lock_pins_luts": 0,
          "loc_fixed_cells": 0,
          "bel_fixed_cells": 0,
          "pblocks_overlapped": [
            "pblock_compute"
          ]
        },
        "derived_evidence_flags": {
          "route_dominated_by_delay_split": true,
          "detour_supported_by_branch_geometry": true,
          "congestion_overlap_present": true,
          "high_fanout_branch_present": true
        }
      }
    ],
    "cross_group_context": {
      "reference_group_id": "pg_13af0e919c",
      "definition": "Relationships are measured only between the current most critical group and each other emitted candidate group.",
      "relationships": [
        {
          "other_candidate_group_id": "pg_8ab22c1a93",
          "relationship_reasons": [
            "shared_first_data_source_pin",
            "shared_net",
            "shared_route_pips",
            "shared_vivado_congestion_area",
            "shared_rapidwright_pressure_region"
          ],
          "timing_comparison": {
            "reference_worst_slack_ns": -1.686,
            "other_worst_slack_ns": -1.421,
            "other_tns_ns": -4.1
          },
          "shared_data_sources": [
            "isp_int/skidbuffer2_inst/skid_tvalid_reg/Q"
          ],
          "shared_nets": [
            "isp_int/skidbuffer2_inst/skid_tvalid"
          ],
          "route_overlap": {
            "shared_route_pip_count": 19,
            "shared_route_tile_count": 14,
            "reference_fraction_route_pips_shared": 0.35,
            "other_fraction_route_pips_shared": 0.28
          },
          "shared_physical_regions": {
            "vivado_congestion_area_ids": [
              "vivado_cong_0"
            ],
            "rapidwright_pressure_region_ids": [
              "rw_pressure_0"
            ]
          }
        }
      ]
    },
    "llm_instruction": {
      "primary_goal": "Improve the candidate group named by current_most_critical_group_id.",
      "secondary_goal": "Optionally include additional candidate groups in the same phys_opt_design command only when cross_group_context shows shared evidence suggesting collateral improvement.",
      "constraints": [
        "Use generated_vivado_path_group_name values in Tcl commands.",
        "Do not use root-cause labels as facts.",
        "Explain choices using field names from the snapshot.",
        "Do not optimize secondary groups at the expense of the current most critical group."
      ]
    }
  }
}
12. Do / do not
Do
Use Vivado for timing truth.
Use RapidWright for geometry/topology/route-pressure support.
Build deterministic candidate groups from exact selectors.
Emit top K groups in current criticality order.
Use stable IDs based on canonical selector JSON.
Mark current_most_critical_group_id separately.
Compute cross-group context only between current_most_critical_group_id and each other emitted group.
Use explicit source/status on optional sections.
Use net_delay_percent, not route_delay_percent.
Use explicit centroid populations and balance metrics.
Use derived_evidence_flags only as transparent evidence hints.
Record previous attempts with stable group IDs.
Checkpoint before every action.
Do not
Do not use rank-based group names.
Do not use anchor_candidate_group / related_candidate_groups as separate structural classes.
Do not send all-vs-all cross-group context.
Do not collapse all paths into one flat vector.
Do not group by broad clock group alone.
Do not group by fuzzy module prefixes.
Do not overfit with full exact through chains.
Do not use vague congestion_available or medium/high labels.
Do not mix Vivado congestion with RapidWright route-pressure proxy.
Do not emit root-cause labels, action scores, or recommended actions as primary fields.
Do not send full netlists, full PIP dumps, all constraints, all paths, or all high-fanout nets.

Final architecture in one sentence:

Vivado finds and validates timing-critical candidate path groups; RapidWright enriches those groups with physical/routing evidence; the LLM receives top K stable candidate groups in criticality order plus cross-context only from the current most-critical group to the others, then chooses one explicit post-route phys_opt_design action using evidence fields rather than precomputed diagnoses.
In what order/in what seams of reasonably sized chunks would you implement everything you just talked about?

Implement it in thin vertical slices. Each slice should produce something testable and should not depend on the LLM being correct yet. The mistake to avoid is trying to build the whole snapshot schema, grouping system, RapidWright geometry, cross-group context, and physopt loop at once.

I would implement in this order.

Phase 0 — Freeze schema and interfaces

Before coding extraction logic, define the stable JSON contracts.

Deliverables
global_context_v1.json
candidate_path_group_snapshot_v1.json
candidate_path_selector_v1.json
previous_attempt_record_v1.json

Do this first because everything else depends on naming consistency.

Key decisions to lock
candidate_group_id = "pg_" + sha256(canonical_selector_json)[0:10 or 12]
generated_vivado_path_group_name = candidate_group_id
top-level path list name = candidate_path_groups
cross-group context only from current_most_critical_group_id to others
net_delay_percent, not route_delay_percent
no naked centroid_xy fields
no congestion_available
Test

Take one fake path and manually produce a valid snapshot. Validate that field names are clear without extra explanation.

Phase 1 — Vivado critical-path export only

Goal: get authoritative timing paths out of Vivado, without RapidWright and without custom path groups yet.

Implement

A Tcl export that produces bounded path records:

get_timing_paths \
    -group $target_clock \
    -setup \
    -max_paths 200 \
    -nworst 10

Export per path:

path_rank
slack_ns
requirement_ns
datapath_delay_ns
net_delay_ns
logic_delay_ns
net_delay_percent
logic_delay_percent
logic_levels
startpoint / endpoint
startpoint clock / endpoint clock
ordered pins
ordered cells
ordered nets
first data source pin if available
capture data pin if available
Vivado original group
Output
{
  "vivado_path_export_schema": "v1",
  "target_clock": "clk_fpl26contest",
  "paths": [...]
}
Test

Check that the exported worst path matches report_timing.

Acceptance criteria:

Worst slack matches Vivado report.
Path order is stable.
Pins/cells/nets are sufficiently resolved for RapidWright lookup.
No RapidWright needed yet.
Phase 2 — Candidate group builder from Vivado export

Goal: convert path records into deterministic candidate groups.

Implement

Python grouping logic:

Canonicalize each path.
Group by exact source→endpoint selector.
Generate candidate_group_id.
Rank groups by current worst slack, then local TNS estimate, then failing path count.
Emit top K candidate groups.

Initial group kind:

exact_source_to_endpoint

Do not split with through yet.

Output
{
  "candidate_path_groups": [
    {
      "candidate_group_id": "pg_...",
      "current_rank": 1,
      "contains_current_absolute_worst_path": true,
      "selector": {...},
      "timing": {...}
    }
  ]
}
Test

Run on the same Vivado export twice. IDs must be identical.

Acceptance criteria:

Same path export gives same group IDs.
Group containing absolute worst path is marked correctly.
No rank-based group names.
Selector JSON hash is deterministic.
Phase 3 — Vivado local validation queries

Goal: validate how wide each candidate group is.

Implement

For each top K group, generate a capped Vivado query:

get_timing_paths \
    -setup \
    -from [get_pins {...}] \
    -to   [get_pins {...}] \
    -max_paths 30 \
    -nworst 30

Export:

queried_path_count
truncated_by_cap
worst slack
median slack
TNS
path count
logic/net delay aggregates
logic levels aggregates
Why this phase matters

This tells you whether exact source→endpoint is usable directly or too broad.

Test

For each candidate:

group validation query returns at least the original worst path
queried_path_count <= cap
truncated_by_cap is true iff count == cap
timing aggregates are reproducible
Phase 4 — Generate actual Vivado group_path commands

Goal: create temporary custom path groups in Vivado using generated names.

Implement

For each validated group:

group_path -name pg_xxxxx \
    -from [get_pins {...}] \
    -to   [get_pins {...}]

Then verify:

get_path_groups pg_xxxxx
report_timing -group pg_xxxxx -max_paths 20 -nworst 20
Important

Do not run physopt yet. Just prove that generated groups are valid Vivado path groups.

Test

Acceptance criteria:

Vivado accepts generated group names.
report_timing -group pg_x returns expected paths.
No accidental accumulation from reused names.
group_path -default can reset membership, or checkpoint rollback clears state.
Phase 5 — Minimal global context

Goal: produce the once-per-chat design header.

Implement only the fields that are cheap and meaningful:
{
  "analysis_scope": {},
  "baseline_timing": {},
  "critical_sample_distribution": {},
  "physical_pressure": {
    "utilization": {},
    "placement": {}
  },
  "optimization_blockers": {},
  "previous_attempts": []
}

Skip congestion initially unless you already have reliable parsing.

Sources
Field	Source
Baseline timing	Vivado report_timing_summary
Critical sample distribution	Vivado path export from Phase 1
Utilization	Vivado or RapidWright
Target-clock bbox	RapidWright
Fixed/locked/DONT_TOUCH/MARK_DEBUG counts	Vivado properties, RapidWright if available
Previous attempts	Your controller history
Test

Acceptance criteria:

Header is small.
No per-path data appears in global context.
No allowed-action/device compatibility tables.
No root-cause labels.
Phase 6 — RapidWright lookup bridge

Goal: map Vivado-exported names to RapidWright objects.

This is the phase where most integration bugs appear.

Implement

Given a candidate group with representative path objects, resolve:

pins
cells
nets
sites
tiles
routed nets
PIPs

Output a debug mapping report:

{
  "candidate_group_id": "pg_...",
  "resolved": {
    "pins": 42,
    "cells": 18,
    "nets": 21
  },
  "unresolved": {
    "pins": [...],
    "cells": [...],
    "nets": [...]
  }
}
Test

Acceptance criteria:

Most Vivado cells/nets resolve in RapidWright.
Unresolved objects are explicit, not silently dropped.
Hierarchy/bus-name escaping is handled.

Do not build geometry until this bridge is reliable.

Phase 7 — RapidWright geometry features

Goal: add placement features without route/fanout complexity yet.

Implement per candidate group:
"geometry": {
  "launch_data_pin_xy": [x, y],
  "capture_data_pin_centroid_xy": [x, y],
  "capture_data_pin_spread_tiles": n,
  "source_to_capture_centroid_distance_tiles": n,
  "endpoint_midpoint_xy": [x, y],
  "cell_bbox_tiles": {...},
  "interior_logic_centroid_xy": [x, y],
  "logic_placement_balance": {
    "along_launch_to_capture_fraction": f,
    "perpendicular_offset_tiles": d,
    "source_side_cell_fraction": f,
    "sink_side_cell_fraction": f
  },
  "clock_region_span": n,
  "clb_site_headroom_in_expanded_bbox": f,
  "hard_block_endpoint_mix": {...}
}
Important geometry definitions

Use interior logic cells only for interior_logic_centroid_xy. Exclude launch and capture endpoints.

along_launch_to_capture_fraction:

0.0 = centroid projected at launch side
0.5 = centered between launch and capture
1.0 = centroid projected at capture side

perpendicular_offset_tiles:

distance from interior logic centroid to the direct launch→capture line
Test

Acceptance criteria:

No naked centroid_xy.
All coordinates have named populations.
Simple paths produce sensible midpoint/balance values.
Endpoint-only paths do not produce misleading interior centroids.
Phase 8 — RapidWright route-branch features

Goal: add route detour and branch-level route features.

Implement per selected branch:
"route_branches": [
  {
    "net": "...",
    "source_pin": ".../Q",
    "sink_pin": ".../I1",
    "fanout": 206,
    "appears_in_path_count": 4,
    "routed_length_tiles": 96,
    "direct_distance_tiles": 32,
    "detour_ratio": 3.0,
    "route_tile_count": 41,
    "route_pip_count": 55,
    "alternate_routing_richness": 0.22,
    "clock_like": false
  }
]
Definitions
detour_ratio = routed_length_tiles / max(1, direct_distance_tiles)

Clamp to at least 1.0 if your routed-length approximation can undercount.

Test

Acceptance criteria:

High-detour examples visually correspond to indirect routes.
Short direct nets have ratios near 1.
Route PIP counts match routed net expectations.
No full PIP dump included in LLM snapshot.
Phase 9 — Fanout and blocker enrichment

Goal: add fields for critical_cell_opt, restruct_opt, critical_pin_opt, and safety.

Implement
"fanout": {
  "hot_net_count": 1,
  "max_fanout": 206,
  "sink_cluster_score_max": 0.37,
  "top_hot_nets": [...]
}
"blockers": {
  "dont_touch_cells": 0,
  "mark_debug_nets": 0,
  "lock_pins_luts": 2,
  "loc_fixed_cells": 1,
  "bel_fixed_cells": 0,
  "pblocks_overlapped": [...]
}

Also add logic/pin context if not already present:

LUT count
LUT input-size histogram
late-arriving LUT input examples if Vivado export supports it
LOCK_PINS count
DONT_TOUCH / MARK_DEBUG counts
Test

Acceptance criteria:

Known high-fanout nets are detected.
Load bbox area is physically plausible.
LOCK_PINS / DONT_TOUCH counts match Vivado queries on sample designs.
Phase 10 — Congestion and route-pressure split

Goal: fix congestion semantics correctly.

Implement separately
A. Vivado congestion

From:

report_design_analysis -congestion

Represent as:

"vivado_congestion_summary": {
  "source": "report_design_analysis -congestion",
  "collected": true,
  "stage": "initial_estimated_router_congestion",
  "definition": "Vivado-reported congestion area; level is tool-reported square side length, not low/medium/high.",
  "areas": [...]
}

If not collected:

{
  "collected": false,
  "reason": "not_run"
}
B. RapidWright route pressure

Represent as:

"rapidwright_routing_pressure_summary": {
  "source": "routed_dcp",
  "computed": true,
  "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
  "window_size_tiles": [5, 5],
  "top_pressure_regions": [...]
}
C. Per-group overlap
"congestion_and_pressure_overlap": {
  "vivado": {...},
  "rapidwright_pressure": {...}
}
Test

Acceptance criteria:

No congestion_available field.
No medium/high labels unless they are source-native and defined.
Vivado congestion and RapidWright pressure are never mixed into one score.
Per-group overlap refers to actual region IDs.
Phase 11 — Branch splitting logic

Goal: add through_branch_split candidate groups only when exact source→endpoint is too broad or mixed.

Implement

For a broad group, choose up to 1–2 through anchors from:

exported branch source/sink pins
high route-delay nets
high fanout nets
common branch cells/pins in failing paths

Generate candidate selectors:

{
  "group_kind": "through_branch_split",
  "through_data_pins": [...]
}

Then validate each with Vivado capped query.

Test

Acceptance criteria:

Split group captures original worst path when intended.
Split group has fewer/more coherent paths than parent.
Selectors are stable and hash deterministically.
No full exact path chains.

This phase should come after route/fanout features, because those features help pick meaningful anchors.

Phase 12 — Cross-group context

Goal: let the LLM decide whether to include another group in the same physopt pass.

Implement only reference-to-other relationships:
reference = current_most_critical_group_id
compare reference to each other emitted candidate group

No all-vs-all matrix.

Fields:

"cross_group_context": {
  "reference_group_id": "pg_...",
  "relationships": [
    {
      "other_candidate_group_id": "pg_...",
      "relationship_reasons": [...],
      "shared_data_sources": [...],
      "shared_nets": [...],
      "route_overlap": {
        "shared_route_pip_count": 19,
        "shared_route_tile_count": 14,
        "reference_fraction_route_pips_shared": 0.35,
        "other_fraction_route_pips_shared": 0.28
      },
      "shared_physical_regions": {
        "vivado_congestion_area_ids": [...],
        "rapidwright_pressure_region_ids": [...]
      }
    }
  ]
}
Test

Acceptance criteria:

Relationships only involve current_most_critical_group_id.
Shared nets/PIPs/regions are real object overlaps.
No full duplicated sibling summaries.
No cross-group action recommendation.
Phase 13 — Derived evidence flags, optional

Goal: provide lightweight, transparent hints without turning them into decisions.

Add:

"derived_evidence_flags": {
  "route_dominated_by_delay_split": true,
  "detour_supported_by_branch_geometry": true,
  "congestion_overlap_present": true,
  "high_fanout_branch_present": true,
  "logic_depth_extreme_relative_to_sample": false,
  "hold_margin_available_for_selector": true
}

Only add these if every flag can be traced to explicit raw fields.

Do not add:

"root_cause": "routing"
"recommended_action": "routing_opt"
"routing_score": 0.87
Test

Acceptance criteria:

Removing derived_evidence_flags still leaves the snapshot usable.
Every flag is explainable from raw fields.
No flag directly names a phys_opt action as recommendation.
Phase 14 — LLM decision interface

Goal: constrain output format, not reasoning.

Ask the LLM to output:

{
  "selected_action": "routing_opt",
  "target_path_group_ids": ["pg_13af0e919c", "pg_8ab22c1a93"],
  "vivado_tcl": "phys_opt_design -routing_opt -path_groups {pg_13af0e919c pg_8ab22c1a93}",
  "evidence_used": [
    "candidate_path_groups[0].timing.net_delay_percent.max",
    "candidate_path_groups[0].route_branches[0].detour_ratio",
    "cross_group_context.relationships[0].shared_nets"
  ],
  "expected_risks": [
    "..."
  ],
  "post_run_checks": [
    "report_timing -group pg_13af0e919c -max_paths 20 -nworst 20",
    "report_timing_summary",
    "report_phys_opt"
  ]
}

Your controller then validates the action and group IDs.

Phase 15 — Closed-loop physopt runner

Goal: actually apply actions and measure.

Implement

For every LLM action:

Open current best checkpoint.
Create only selected group_path objects.
Run one explicit phys_opt_design command.
Report local group timing.
Report global timing.
Report physopt actions.
Accept or reject.
Record attempt history.
Test

Acceptance criteria:

Rejected action reopens previous checkpoint cleanly.
Accepted action writes new checkpoint.
previous_attempts updates with stable group IDs.
No path group accumulation across iterations.
Recommended implementation order summary
0. Freeze schemas and naming.
1. Vivado critical-path export.
2. Candidate group builder, no RapidWright.
3. Vivado local validation queries.
4. Generate/validate group_path Tcl, no physopt.
5. Minimal global context.
6. RapidWright name/object lookup bridge.
7. RapidWright placement geometry.
8. RapidWright route-branch geometry.
9. Fanout/blocker enrichment.
10. Vivado congestion + RapidWright pressure split.
11. Branch-splitting candidate groups.
12. Cross-group context from current most-critical group only.
13. Optional derived evidence flags.
14. LLM decision JSON interface.
15. Closed-loop physopt runner.
What I would not implement early

Delay these until the core loop works:

alternate_routing_richness
hard_block_route_crossing_score
advanced sink clustering
full pblock overlap logic
complex derived evidence flags
Vivado congestion parsing if report format is annoying
branch splitting beyond one through anchor
multi-action planning

The first useful prototype only needs:

Vivado top paths
source→endpoint candidate groups
local validation
basic timing aggregates
RapidWright bbox/detour/fanout
stable group IDs
single-action physopt runner

That is the smallest system that tests whether the approach works at all.