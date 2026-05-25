from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from fpl26_agent.validation.recipe_certificates import (
    equivalent_structural_proof_digest,
    replication_certificate_digest,
)


def write_checkpoint_pair(root: Path) -> tuple[Path, Path]:
    root.mkdir(parents=True, exist_ok=True)
    before = root / "official_output.dcp"
    after = root / "scratch_1.dcp"
    before.write_text("best checkpoint", encoding="utf-8")
    after.write_text("replicated checkpoint", encoding="utf-8")
    return before, after


def replication_certificate(
    before: Path,
    after: Path,
    *,
    replication_type: str = "ff_driver_fanout_replication_v1",
    action_id: str = "replicate.clustered.small",
    candidate_id: str = "0001_replicate-clustered-small",
    iteration: int = 1,
    short_cone_replica_count: int | None = None,
) -> dict[str, Any]:
    source_kind = {
        "ff_driver_fanout_replication_v1": "ff",
        "lut_cell_replication_v1": "lut",
        "equivalent_driver_rewire_v1": "equivalent_driver",
        "short_cone_replication_v1": "short_cone",
    }[replication_type]
    source_cell = {
        "ff_driver_fanout_replication_v1": "top/src_ff",
        "lut_cell_replication_v1": "top/src_lut",
        "equivalent_driver_rewire_v1": "top/src_equiv",
        "short_cone_replication_v1": "top/cone_root",
    }[replication_type]
    source_net = f"{source_cell}/fanout_net"
    sinks = [
        {"logical_pin": "top/sink_a/D", "physical_site_pin": "SLICE_X10Y10/A"},
        {"logical_pin": "top/sink_b/D", "physical_site_pin": "SLICE_X40Y10/B"},
        {"logical_pin": "top/sink_c/D", "physical_site_pin": "SLICE_X42Y12/C"},
    ]
    if replication_type == "equivalent_driver_rewire_v1":
        replica_count = 0
        replica_map: list[dict[str, Any]] = []
        changed_cells: list[str] = []
        changed_nets = [source_net, "top/alt_equiv/fanout_net"]
        changed_sites: list[str] = []
        boundary_pins = [
            {
                "source_pin": "top/src_equiv/A",
                "equivalent_pin": "top/alt_equiv/A",
                "net": "top/shared_a",
            }
        ]
    elif replication_type == "short_cone_replication_v1":
        replica_count = short_cone_replica_count or 1
        replica_map = []
        changed_cells = []
        changed_nets = [source_net]
        changed_sites = []
        boundary_pins = []
        boundary_specs = (
            ("top/cone_root/I1", "top/cone_root_rep{index}/I1", "top/cone_in_a"),
            ("top/cone_mid/B", "top/cone_mid_rep{index}/B", "top/cone_mid_b"),
        )
        for index in range(replica_count):
            root_replica = f"top/cone_root_rep{index}"
            mid_replica = f"top/cone_mid_rep{index}"
            root_net = f"top/cone_fanout_rep{index}"
            internal_net = f"{mid_replica}/cone_internal_0"
            replica_map.append(
                {
                    "replica_id": f"replica_{index}",
                    "original_driver": source_cell,
                    "replica_driver_cell": root_replica,
                    "replica_driver_pin": f"{root_replica}/O",
                    "replica_net": root_net,
                    "placement_site": f"SLICE_X{41 + index * 2}Y12",
                    "placement_bel": "B6LUT",
                    "source_to_replica": "short_cone_clone",
                }
            )
            changed_cells.extend([root_replica, mid_replica])
            changed_nets.extend([root_net, internal_net])
            changed_sites.extend([f"SLICE_X{40 + index * 2}Y12", f"SLICE_X{41 + index * 2}Y12"])
            for source_pin, replica_template, net in boundary_specs:
                boundary_pins.append(
                    {
                        "source_pin": source_pin,
                        "replica_pin": replica_template.format(index=index),
                        "net": net,
                    }
                )
        changed_nets.extend(["top/cone_in_a", "top/cone_mid_b"])
    else:
        replica_count = 1
        replica_cell = "top/src_ff_rep0" if source_kind == "ff" else "top/src_lut_rep0"
        replica_map = [
            {
                "replica_id": "replica_0",
                "original_driver": source_cell,
                "replica_driver_cell": replica_cell,
                "replica_driver_pin": f"{replica_cell}/O",
                "replica_net": f"{replica_cell}/fanout_net",
                "placement_site": "SLICE_X40Y12",
                "placement_bel": "AFF" if source_kind == "ff" else "A6LUT",
                "source_to_replica": "ff_clone" if source_kind == "ff" else "lut_clone",
            }
        ]
        changed_cells = [replica_cell]
        changed_nets = [source_net, f"{replica_cell}/fanout_net"]
        changed_sites = ["SLICE_X40Y12"]
        if source_kind == "ff":
            boundary_pins = [
                {
                    "source_pin": f"{source_cell}/{pin_name}",
                    "replica_pin": f"{replica_cell}/{pin_name}",
                    "net": f"top/shared_{pin_name.lower()}",
                }
                for pin_name in ("D", "C", "CE", "R")
            ]
        else:
            boundary_pins = [
                {
                    "source_pin": f"{source_cell}/{pin_name}",
                    "replica_pin": f"{replica_cell}/{pin_name}",
                    "net": f"top/shared_{pin_name.lower()}",
                }
                for pin_name in ("I0", "I1")
            ]
    cone_cell_count = 2 if replication_type == "short_cone_replication_v1" else 0
    cone_depth = 2 if replication_type == "short_cone_replication_v1" else 0
    if replication_type == "short_cone_replication_v1" and replica_count == 2:
        sink_partition = [
            {
                "group_id": "original",
                "driver": f"{source_cell}/O",
                "sink_logical_pins": ["top/sink_a/D"],
                "centroid": {"tile_x": 10.0, "tile_y": 10.0},
                "region": {"clock_region": "X0Y0", "slr": "SLR0"},
                "timing_summary": {"min_slack_ns": -0.12, "max_net_delay_ns": 0.8},
            },
            {
                "group_id": "replica_0",
                "driver": replica_map[0]["replica_driver_pin"],
                "sink_logical_pins": ["top/sink_b/D"],
                "centroid": {"tile_x": 41.0, "tile_y": 11.0},
                "region": {"clock_region": "X1Y0", "slr": "SLR0"},
                "timing_summary": {"min_slack_ns": -0.24, "max_net_delay_ns": 1.2},
            },
            {
                "group_id": "replica_1",
                "driver": replica_map[1]["replica_driver_pin"],
                "sink_logical_pins": ["top/sink_c/D"],
                "centroid": {"tile_x": 43.0, "tile_y": 11.0},
                "region": {"clock_region": "X1Y0", "slr": "SLR0"},
                "timing_summary": {"min_slack_ns": -0.21, "max_net_delay_ns": 1.1},
            },
        ]
    else:
        sink_partition = [
            {
                "group_id": "original",
                "driver": f"{source_cell}/O",
                "sink_logical_pins": ["top/sink_a/D"],
                "centroid": {"tile_x": 10.0, "tile_y": 10.0},
                "region": {"clock_region": "X0Y0", "slr": "SLR0"},
                "timing_summary": {"min_slack_ns": -0.12, "max_net_delay_ns": 0.8},
            },
            {
                "group_id": "replica_0" if replica_count else "alternative",
                "driver": (
                    "top/alt_equiv/O"
                    if replication_type == "equivalent_driver_rewire_v1"
                    else replica_map[0]["replica_driver_pin"]
                ),
                "sink_logical_pins": ["top/sink_b/D", "top/sink_c/D"],
                "centroid": {"tile_x": 41.0, "tile_y": 11.0},
                "region": {"clock_region": "X1Y0", "slr": "SLR0"},
                "timing_summary": {"min_slack_ns": -0.24, "max_net_delay_ns": 1.2},
            },
        ]
    certificate = {
        "schema_version": 1,
        "certificate_kind": "clustered_replication_v1",
        "replication_type": replication_type,
        "candidate_id": candidate_id,
        "iteration": iteration,
        "action_id": action_id,
        "preset_ref": action_id,
        "action_params": {
            "allowed_replication_types": [replication_type],
            "planning_root_generation_policy": "vivado_path_1_only_v1",
            "max_sink_groups": 3,
            "max_replicas": max(replica_count, 1),
            "lut_min_moved_sink_fraction": 0.05,
            "lut_min_moved_sinks_per_replica": 2,
            "lut_boundary_benefit_gate_mode": "timing_prune_only",
            "ff_green_fanout_threshold": 4,
            "ff_model_eligible_min_fanout": 2,
            "ff_large_fanout_benefit_gate_mode": "timing_prune_only",
            "ff_placement_frontier_cap_per_partition": 4,
            "short_cone_benefit_gate_mode": "timing_prune_only",
            "short_cone_min_marginal_benefit_per_replica": 0.01,
            "timing_estimate_pruning_mode": "strong_only",
            "load_relief_path_impact_enabled": True,
            "load_relief_min_route_span_reduction": 0.02,
            "load_relief_min_fanout_drop": 1,
            "load_relief_min_moved_branch_outlier_score": 0.20,
            "load_relief_requires_timing_model": False,
            "short_cone_model_positive_cap_bump_enabled": False,
            "short_cone_model_positive_cap_bump_max_extra_replicas": 1,
            "short_cone_model_positive_cap_bump_min_benefit_ps": 50.0,
            "short_cone_model_positive_cap_bump_max_candidates": 1,
            "clustered_sandbox_enabled": False,
            "clustered_sandbox_worker_count": 1,
            "clustered_sandbox_global_candidate_cap": 5,
            "clustered_sandbox_probe_budget": 512,
            "clustered_sandbox_close_relief_ratio": 0.90,
            "clustered_sandbox_safer_destination_relief_ratio": 0.75,
        },
        "selected_planner_caps": {
            "allowed_replication_types": [replication_type],
            "max_candidate_objects": 8,
            "max_paths_scanned": 12,
            "max_candidate_sinks": 4,
            "max_sink_groups": 3,
            "max_replicas": max(replica_count, 1),
            "max_cone_cells": 4,
            "max_cone_depth": 3,
            "max_changed_cells": max(4, len(changed_cells)),
            "max_changed_nets": max(6, len(changed_nets)),
            "placement_search_radius_tiles": 20,
            "cluster_policy": "timing_region_balanced_v1",
            "planning_root_generation_policy": "vivado_path_1_only_v1",
            "only_use_empty_sites": True,
            "repair_mode": "targeted_nets_delay",
            "timeout_sec": 120,
            "timing_estimate_enabled": True,
            "timing_estimate_use_for_pruning": False,
            "timing_estimate_strong_unfavorable_margin_ps": 150.0,
            "timing_estimate_max_boundary_to_output_ratio": 1.5,
            "timing_estimate_geometry_slack_ratio": 0.10,
            "clustered_sandbox_enabled": False,
            "clustered_sandbox_worker_count": 1,
            "clustered_sandbox_global_candidate_cap": 5,
            "clustered_sandbox_probe_budget": 512,
            "clustered_sandbox_close_relief_ratio": 0.90,
            "clustered_sandbox_safer_destination_relief_ratio": 0.75,
            "lut_min_moved_sink_fraction": 0.05,
            "lut_min_moved_sinks_per_replica": 2,
            "lut_boundary_benefit_gate_mode": "timing_prune_only",
            "ff_green_fanout_threshold": 4,
            "ff_model_eligible_min_fanout": 2,
            "ff_large_fanout_benefit_gate_mode": "timing_prune_only",
            "ff_placement_frontier_cap_per_partition": 4,
            "short_cone_benefit_gate_mode": "timing_prune_only",
            "short_cone_min_marginal_benefit_per_replica": 0.01,
            "timing_estimate_pruning_mode": "strong_only",
            "load_relief_path_impact_enabled": True,
            "load_relief_min_route_span_reduction": 0.02,
            "load_relief_min_fanout_drop": 1,
            "load_relief_min_moved_branch_outlier_score": 0.20,
            "load_relief_requires_timing_model": False,
            "short_cone_model_positive_cap_bump_enabled": False,
            "short_cone_model_positive_cap_bump_max_extra_replicas": 1,
            "short_cone_model_positive_cap_bump_min_benefit_ps": 50.0,
            "short_cone_model_positive_cap_bump_max_candidates": 1,
        },
        "selected_actual_values": {
            "selected_replica_count": replica_count,
            "selected_sink_group_count": len(sink_partition),
            "candidate_sink_count": len(sinks),
            "cone_cell_count": cone_cell_count,
            "cone_depth": cone_depth,
            "changed_cell_count": len(changed_cells),
            "changed_net_count": len(changed_nets),
        },
        "cluster_policy": "timing_region_balanced_v1",
        "cluster_reason_tags": ["fanout_cluster", "timing_critical"],
        "source_checkpoint_identity": fingerprint_checkpoint(before).to_dict(),
        "candidate_checkpoint_identity": fingerprint_checkpoint(after).to_dict(),
        "source_object": {
            "source_object_kind": source_kind,
            "source_cell": source_cell,
            "source_net": source_net,
            "logical_driver": f"{source_cell}/O",
            "driver_pin": f"{source_cell}/O",
            "physical_driver_site_pin": "SLICE_X10Y10/AQ",
            "primitive_type": "FDRE" if source_kind == "ff" else "LUT6",
            "is_clock": False,
            "is_static": False,
            "is_constant": False,
            "is_unresolved": False,
            "is_broad_control": False,
        },
        "original_sinks": sinks,
        "sink_partition": sink_partition,
        "replica_map": replica_map,
        "preserved_boundary_pins": boundary_pins,
        "changed_objects": {
            "logical_cells": changed_cells,
            "logical_nets": changed_nets,
            "physical_cells": changed_cells,
            "physical_nets": changed_nets,
            "site_instances": changed_sites,
        },
        "vivado_repair_scope": {
            "mode": "targeted_nets_delay",
            "net_names": changed_nets,
            "cell_names": changed_cells,
            "pin_names": [],
        },
        "worker_evidence": {
            "method": {
                "ff_driver_fanout_replication_v1": "fanout_optimization_cut_fanout_v1",
                "lut_cell_replication_v1": "lut_cell_clone_v1",
                "equivalent_driver_rewire_v1": "equivalent_driver_rewire_v1",
                "short_cone_replication_v1": "short_cone_clone_v1",
            }[replication_type],
            "worker_version": "clustered-replication-fixture-v1",
            "plan_digest": "replication-plan-sha256:" + "0" * 64,
            "proof_stages": _proof_stages(replication_type, replica_count, changed_cells, changed_nets),
        },
        "variant_proof": _variant_proof(replication_type, source_cell, replica_map),
    }
    refresh_digest(certificate)
    return certificate


def refresh_digest(certificate: dict[str, Any]) -> dict[str, Any]:
    certificate["certificate_digest"] = replication_certificate_digest(certificate)
    return certificate


def clone_certificate(certificate: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(certificate)


def _variant_proof(
    replication_type: str,
    source_cell: str,
    replica_map: list[dict[str, Any]],
) -> dict[str, Any]:
    reassignment = {
        f"{source_cell}/O": ["top/sink_a/D"],
        (
            "top/alt_equiv/O"
            if replication_type == "equivalent_driver_rewire_v1"
            else replica_map[0]["replica_driver_pin"]
        ): ["top/sink_b/D", "top/sink_c/D"],
    }
    if replication_type == "ff_driver_fanout_replication_v1":
        return {
            "ff_driver_fanout": {
                "original_ff": source_cell,
                "clock_pin": f"{source_cell}/C",
                "control_pins": [f"{source_cell}/CE", f"{source_cell}/R"],
                "data_pin": f"{source_cell}/D",
                "sink_repartition": reassignment,
                "replica_ffs": [replica_map[0]["replica_driver_cell"]],
                "cell_property_preservation": [
                    {
                        "source_cell": source_cell,
                        "replica_cell": replica_map[0]["replica_driver_cell"],
                        "primitive_type": "FDRE",
                        "properties": {"INIT": "1'b0"},
                        "replica_properties": {"INIT": "1'b0"},
                        "preservation_status": "proven",
                    }
                ],
            }
        }
    if replication_type == "lut_cell_replication_v1":
        source_net = f"{source_cell}/fanout_net"
        replica_cell = replica_map[0]["replica_driver_cell"]
        replica_net = replica_map[0]["replica_net"]
        source_mapping = {"A1": "I0", "A2": "I1", "O6": "O"}
        output_reassignment = reassignment
        return {
            "lut_cell_clone": {
                "primitive_type": "LUT6",
                "init": "64'h0123456789abcdef",
                "source_lut": {
                    "cell": source_cell,
                    "primitive_type": "LUT6",
                    "site": "SLICE_X10Y10",
                    "bel": "A6LUT",
                    "output_pin": f"{source_cell}/O",
                    "output_net": source_net,
                    "init": "64'h0123456789abcdef",
                    "logical_pin_mapping": dict(source_mapping),
                },
                "logical_pin_mapping": dict(source_mapping),
                "replica_logical_pin_mapping": {
                    "replica_0": dict(source_mapping)
                },
                "boundary_input_pins": [f"{source_cell}/I0", f"{source_cell}/I1"],
                "connected_input_pins": [f"{source_cell}/I0", f"{source_cell}/I1"],
                "boundary_input_net_evidence": [
                    {
                        "source_pin": f"{source_cell}/I0",
                        "pin_name": "I0",
                        "net": "top/shared_i0",
                        "physical_driver_cell": "top/input_driver0",
                        "physical_driver_site": "SLICE_X9Y10",
                        "physical_driver_bel": "B6LUT",
                        "source_site_pin_count": 1,
                        "sink_site_pin_count": 1,
                        "pip_count": 8,
                        "is_static": False,
                        "is_clock": False,
                        "is_control_like": False,
                        "is_fixed": False,
                        "site_local_or_unrouted": False,
                        "safe_vivado_repair": True,
                    },
                    {
                        "source_pin": f"{source_cell}/I1",
                        "pin_name": "I1",
                        "net": "top/shared_i1",
                        "physical_driver_cell": "top/input_driver1",
                        "physical_driver_site": "SLICE_X9Y11",
                        "physical_driver_bel": "C6LUT",
                        "source_site_pin_count": 1,
                        "sink_site_pin_count": 1,
                        "pip_count": 9,
                        "is_static": False,
                        "is_clock": False,
                        "is_control_like": False,
                        "is_fixed": False,
                        "site_local_or_unrouted": False,
                        "safe_vivado_repair": True,
                    },
                ],
                "planned_replicas": [
                    {
                        "replica_id": "replica_0",
                        "site": "SLICE_X40Y12",
                        "bel": "A6LUT",
                    }
                ],
                "actual_replicas": [
                    {
                        "replica_id": "replica_0",
                        "replica_cell": replica_cell,
                        "primitive_type": "LUT6",
                        "site": "SLICE_X40Y12",
                        "bel": "A6LUT",
                        "output_pin": f"{replica_cell}/O",
                        "output_net": replica_net,
                        "init": "64'h0123456789abcdef",
                        "logical_pin_mapping": dict(source_mapping),
                    }
                ],
                "output_sink_reassignment": output_reassignment,
                "grouped_sink_proofs": [
                    {
                        "group_id": "original",
                        "status": "proven",
                        "driver": f"{source_cell}/O",
                        "sink_logical_pins": ["top/sink_a/D"],
                    },
                    {
                        "group_id": "replica_0",
                        "status": "proven",
                        "driver": f"{replica_cell}/O",
                        "sink_logical_pins": ["top/sink_b/D", "top/sink_c/D"],
                    },
                ],
                "changed_objects": {
                    "logical_cells": [replica_cell],
                    "logical_nets": [source_net, replica_net],
                    "physical_cells": [replica_cell],
                    "physical_nets": [source_net, replica_net],
                    "site_instances": ["SLICE_X40Y12"],
                },
                "topology_score_components": {
                    "output_sink_count": 3,
                    "moved_sink_count": 2,
                    "input_boundary_count": 2,
                    "planned_replica_count": 1,
                },
                "replica_placements": [
                    {
                        "replica_id": "replica_0",
                        "site": "SLICE_X40Y12",
                        "bel": "A6LUT",
                    }
                ],
            }
        }
    if replication_type == "equivalent_driver_rewire_v1":
        structural_proof = {
            "method": "same_lut_init_and_inputs_v1",
            "primitive_type": "LUT6",
            "init": "64'h0123456789abcdef",
            "input_net_by_pin": {"A": "top/shared_a"},
        }
        structural_proof["digest"] = equivalent_structural_proof_digest(structural_proof)
        source_net = f"{source_cell}/fanout_net"
        alternative_net = "top/alt_equiv/fanout_net"
        changed_objects = {
            "logical_cells": [],
            "logical_nets": [source_net, alternative_net],
            "physical_cells": [],
            "physical_nets": [source_net, alternative_net],
            "site_instances": [],
        }
        repair_scope = {
            "mode": "targeted_nets_delay",
            "net_names": [source_net, alternative_net],
            "cell_names": [],
            "pin_names": [],
        }
        driver_common = {
            "primitive_type": "LUT6",
            "init": "64'h0123456789abcdef",
            "input_net_by_pin": {"A": "top/shared_a"},
        }
        return {
            "equivalent_driver_rewire": {
                "original_driver": {
                    **driver_common,
                    "cell": source_cell,
                    "driver_pin": f"{source_cell}/O",
                    "net": source_net,
                    "site": "SLICE_X10Y10",
                    "bel": "A6LUT",
                },
                "alternative_driver": {
                    **driver_common,
                    "cell": "top/alt_equiv",
                    "driver_pin": "top/alt_equiv/O",
                    "net": alternative_net,
                    "site": "SLICE_X41Y12",
                    "bel": "B6LUT",
                },
                "structural_equivalence_proof": structural_proof,
                "boundary_input_equivalence": [
                    {
                        "source_pin": f"{source_cell}/A",
                        "alternative_pin": "top/alt_equiv/A",
                        "equivalence": "same_net",
                    }
                ],
                "planned_sink_reassignment": reassignment,
                "actual_sink_reassignment": reassignment,
                "selected_sink_reassignment": reassignment,
                "alternative_net_before_after": {
                    "net": alternative_net,
                    "before_fanout": 1,
                    "after_fanout": 3,
                    "existing_sink_site_pins_before": ["SLICE_X99Y99/Z"],
                    "sink_site_pins_after": [
                        "SLICE_X99Y99/Z",
                        "SLICE_X40Y10/B",
                        "SLICE_X42Y12/C",
                    ],
                    "preserved_existing_sink_site_pins": ["SLICE_X99Y99/Z"],
                    "preserved_existing_sinks": True,
                },
                "changed_objects": changed_objects,
                "vivado_repair_scope": repair_scope,
                "topology_score_components": {
                    "moved_sink_count": 2,
                    "changed_cell_count": 0,
                    "changed_net_count": 2,
                    "equivalent_driver_proof_shape": "planned_actual_reassignment_v1",
                },
                "no_state_divergence_proof": {
                    "method": "combinational_lut_same_inputs_and_init_v1",
                    "structural_proof_digest": structural_proof["digest"],
                    "stateful_elements_proven_absent": True,
                    "reason": "same LUT primitive, INIT, and connected input nets",
                },
            }
        }
    if replication_type == "short_cone_replication_v1":
        replica_ids = [item["replica_id"] for item in replica_map]
        root_by_replica = {
            item["replica_id"]: item["replica_driver_cell"] for item in replica_map
        }
        mid_by_replica = {
            replica_id: f"top/cone_mid_rep{index}"
            for index, replica_id in enumerate(replica_ids)
        }
        clone_mapping_by_copy = {
            replica_id: {
                source_cell: root_by_replica[replica_id],
                "top/cone_mid": mid_by_replica[replica_id],
            }
            for replica_id in replica_ids
        }
        internal_mapping_by_copy = {
            replica_id: {
                "top/cone_mid_net": f"{mid_by_replica[replica_id]}/cone_internal_0"
            }
            for replica_id in replica_ids
        }
        root_output_net_by_copy = {
            item["replica_id"]: item["replica_net"] for item in replica_map
        }
        root_output_driver_pin_by_copy = {
            item["replica_id"]: item["replica_driver_pin"] for item in replica_map
        }
        planned_placements: list[dict[str, Any]] = []
        actual_placements: list[dict[str, Any]] = []
        property_rows: list[dict[str, Any]] = []
        grouped_sink_proofs = [
            {
                "group_id": "original",
                "status": "proven",
                "driver": f"{source_cell}/O",
                "sink_logical_pins": ["top/sink_a/D"],
            }
        ]
        reassignment = {f"{source_cell}/O": ["top/sink_a/D"]}
        replica_sink_groups = [
            ["top/sink_b/D"],
            ["top/sink_c/D"],
        ]
        if len(replica_ids) == 1:
            replica_sink_groups = [["top/sink_b/D", "top/sink_c/D"]]
        for index, replica_id in enumerate(replica_ids):
            mid_cell = mid_by_replica[replica_id]
            root_cell = root_by_replica[replica_id]
            mid_site = f"SLICE_X{40 + index * 2}Y12"
            root_site = f"SLICE_X{41 + index * 2}Y12"
            planned_placements.extend(
                [
                    {
                        "replica_id": replica_id,
                        "source_cell": "top/cone_mid",
                        "site": mid_site,
                        "bel": "A6LUT",
                    },
                    {
                        "replica_id": replica_id,
                        "source_cell": source_cell,
                        "site": root_site,
                        "bel": "B6LUT",
                    },
                ]
            )
            actual_placements.extend(
                [
                    {
                        "replica_id": replica_id,
                        "source_cell": "top/cone_mid",
                        "replica_cell": mid_cell,
                        "site": mid_site,
                        "bel": "A6LUT",
                    },
                    {
                        "replica_id": replica_id,
                        "source_cell": source_cell,
                        "replica_cell": root_cell,
                        "site": root_site,
                        "bel": "B6LUT",
                    },
                ]
            )
            property_rows.extend(
                [
                    {
                        "source_cell": source_cell,
                        "replica_cell": root_cell,
                        "primitive_type": "LUT6",
                        "properties": {
                            "INIT": "64'h0123456789abcdef",
                            "logical_pin_mapping": {"A1": "I0", "A2": "I1", "O6": "O"},
                            "replica_logical_pin_mapping": {
                                "A1": "I0",
                                "A2": "I1",
                                "O6": "O",
                            },
                        },
                    },
                    {
                        "source_cell": "top/cone_mid",
                        "replica_cell": mid_cell,
                        "primitive_type": "LUT5",
                        "properties": {
                            "INIT": "32'h89abcdef",
                            "logical_pin_mapping": {"B1": "B", "O5": "O"},
                            "replica_logical_pin_mapping": {"B1": "B", "O5": "O"},
                        },
                    },
                ]
            )
            sink_group = replica_sink_groups[index] if index < len(replica_sink_groups) else []
            reassignment[root_output_driver_pin_by_copy[replica_id]] = sink_group
            grouped_sink_proofs.append(
                {
                    "group_id": replica_id,
                    "status": "proven",
                    "driver": root_output_driver_pin_by_copy[replica_id],
                    "sink_logical_pins": sink_group,
                }
            )
        changed_cells = [cell for mapping in clone_mapping_by_copy.values() for cell in mapping.values()]
        changed_nets = [
            f"{source_cell}/fanout_net",
            *root_output_net_by_copy.values(),
            "top/cone_in_a",
            "top/cone_mid_b",
            *[
                net
                for mapping in internal_mapping_by_copy.values()
                for net in mapping.values()
            ],
        ]
        changed_sites = [item["site"] for item in actual_placements]
        internal_connectivity = [
            {
                "source_cell": "top/cone_mid",
                "source_pin": "top/cone_mid/O",
                "net": "top/cone_mid_net",
                "sink_cell": source_cell,
                "sink_pin": f"{source_cell}/I0",
            }
        ]
        changed_objects = {
            "logical_cells": changed_cells,
            "logical_nets": changed_nets,
            "physical_cells": changed_cells,
            "physical_nets": changed_nets,
            "site_instances": changed_sites,
        }
        actual_topology = {
            "status": "proven",
            "bounded_cone_root": source_cell,
            "planned_replica_count": len(replica_ids),
            "cone_cells": [source_cell, "top/cone_mid"],
            "acyclic_topological_order": ["top/cone_mid", source_cell],
            "internal_connectivity": internal_connectivity,
            "actual_cone_copy_clone_mapping": clone_mapping_by_copy,
            "internal_net_mapping_by_copy": internal_mapping_by_copy,
            "root_output_net_by_copy": root_output_net_by_copy,
            "root_output_driver_pin_by_copy": root_output_driver_pin_by_copy,
            "actual_replica_placements": actual_placements,
            "selected_sink_reassignment": reassignment,
            "grouped_sink_proofs": grouped_sink_proofs,
            "changed_objects": changed_objects,
        }
        return {
            "short_cone_clone": {
                "bounded_cone_root": source_cell,
                "cone_cells": [source_cell, "top/cone_mid"],
                "cone_nets": [
                    f"{source_cell}/fanout_net",
                    "top/cone_in_a",
                    "top/cone_mid_b",
                    "top/cone_mid_net",
                ],
                "acyclic_topological_order": ["top/cone_mid", source_cell],
                "cone_depth": 2,
                "internal_connectivity": internal_connectivity,
                "internal_net_mapping": internal_mapping_by_copy[replica_ids[0]],
                "cell_property_preservation": property_rows,
                "cone_boundary_inputs": [f"{source_cell}/I1", "top/cone_mid/B"],
                "boundary_input_nets": {
                    f"{source_cell}/I1": "top/cone_in_a",
                    "top/cone_mid/B": "top/cone_mid_b",
                },
                "planned_replica_count": len(replica_ids),
                "planned_cone_copy_placements": planned_placements,
                "clone_mapping": clone_mapping_by_copy[replica_ids[0]],
                "actual_cone_copy_clone_mapping": clone_mapping_by_copy,
                "replica_placements": actual_placements,
                "actual_replica_placements": actual_placements,
                "internal_net_mapping_by_copy": internal_mapping_by_copy,
                "root_output_net_by_copy": root_output_net_by_copy,
                "root_output_driver_pin_by_copy": root_output_driver_pin_by_copy,
                "grouped_sink_proofs": grouped_sink_proofs,
                "changed_objects": changed_objects,
                "topology_score_components": {
                    "output_sink_count": 3,
                    "moved_sink_count": 2,
                    "planned_replica_count": len(replica_ids),
                    "cone_cell_count": 2,
                    "cone_depth": 2,
                    "rw_timing_estimate": {
                        "model_status": "not_requested_fixture",
                        "not_signoff_truth": True,
                        "design_state": "pre_apply_planning",
                        "not_post_route_signoff": True,
                        "baseline_status": "not_run",
                    },
                    "rw_timing_design_state": "pre_apply_planning",
                    "rw_timing_not_post_route_signoff": True,
                    "rw_timing_baseline_status": "not_run",
                },
                "short_cone_actual_topology": actual_topology,
                "selected_sink_reassignment": reassignment,
            }
        }
    raise ValueError(f"Unsupported fixture replication type: {replication_type}")


def _proof_stages(
    replication_type: str,
    replica_count: int,
    changed_cells: list[str],
    changed_nets: list[str],
) -> dict[str, Any]:
    return {
        "pre_apply_admission": {
            "stage": "pre_apply_admission",
            "status": "proven",
            "replication_type": replication_type,
            "selected_replica_count": replica_count,
            "planned_replica_count": replica_count,
            "original_sink_count": 3,
            "planned_moved_sink_count": 2,
        },
        "post_apply_topology": {
            "stage": "post_apply_topology",
            "status": "proven",
            "replica_count_expected": replica_count,
            "replica_count_actual": replica_count,
            "changed_cells": changed_cells,
            "changed_nets": changed_nets,
            "unexpected_changed_cells": [],
            "unexpected_changed_nets": [],
        },
        "physical_repair": {
            "stage": "physical_repair",
            "status": "ok",
            "final_signoff_authority": "fixture",
        },
    }
