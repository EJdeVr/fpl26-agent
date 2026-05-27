from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
import math
from typing import Any

from fpl26_agent.features.contracts import (
    CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
    SELECTOR_GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT,
)


CROSS_GROUP_CONTEXT_DEFINITION = (
    "Relationships are measured only between the current most critical group "
    "and each other emitted candidate group."
)
CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION = (
    "cross_group_context_diagnostics_v1"
)
CROSS_GROUP_CONTEXT_PRODUCER = "fpl26_agent.features.cross_group"

CROSS_GROUP_MAX_SHARED_NETS_DEFAULT = 32
CROSS_GROUP_MAX_DIAGNOSTIC_NET_SAMPLES_DEFAULT = 16

_RELATIONSHIP_REASON_ORDER = (
    "shared_seed_path",
    "shared_seed_startpoint",
    "shared_seed_endpoint",
    "shared_emit_through_object",
    "shared_match_anchor_resource",
    "shared_net",
    "shared_route_pips",
    "shared_route_tiles",
    "shared_vivado_congestion_area",
    "shared_rapidwright_pressure_region",
    "shared_first_data_source_pin",
)


class CrossGroupContextError(ValueError):
    """Raised when cross-group context cannot be built truthfully."""


@dataclass(frozen=True)
class CrossGroupContextConfig:
    max_shared_nets: int = CROSS_GROUP_MAX_SHARED_NETS_DEFAULT
    max_diagnostic_net_samples: int = CROSS_GROUP_MAX_DIAGNOSTIC_NET_SAMPLES_DEFAULT

    def __post_init__(self) -> None:
        _positive_int(self.max_shared_nets, "max_shared_nets")
        _positive_int(
            self.max_diagnostic_net_samples,
            "max_diagnostic_net_samples",
        )

    def to_dict(self) -> dict[str, int]:
        return {
            "max_shared_nets": int(self.max_shared_nets),
            "max_diagnostic_net_samples": int(self.max_diagnostic_net_samples),
        }


@dataclass(frozen=True)
class CrossGroupContextResult:
    candidate_path_group_snapshot: dict[str, Any]
    cross_group_context: dict[str, Any]
    diagnostics: dict[str, Any]


@dataclass(frozen=True)
class _GroupEvidence:
    candidate_group_id: str
    seed_path_ids: frozenset[str]
    seed_startpoints: frozenset[str]
    seed_endpoints: frozenset[str]
    emit_through_objects: frozenset[str]
    match_anchor_resources: frozenset[str]
    data_sources: frozenset[str]
    net_names: frozenset[str]
    route_pip_keys: frozenset[str]
    route_tile_keys: frozenset[str]
    vivado_congestion_area_ids: frozenset[str]
    rapidwright_pressure_region_ids: frozenset[str]
    worst_slack_ns: float
    tns_ns: float
    diagnostics: tuple[str, ...]


def build_cross_group_context(
    *,
    snapshot: Mapping[str, Any],
    rapidwright_enrichment: Mapping[str, Any] | None,
    global_context: Mapping[str, Any] | None,
    config: CrossGroupContextConfig | Mapping[str, Any] | None = None,
) -> CrossGroupContextResult:
    """Attach reference-to-other relationship evidence to a candidate snapshot."""

    context_config = _coerce_config(config)
    snapshot_payload = _snapshot_payload(snapshot)
    groups = _candidate_groups(snapshot_payload)
    group_ids = _candidate_group_ids(groups)
    current_group_id = snapshot_payload.get("current_most_critical_group_id")

    if not groups:
        if current_group_id is not None:
            current_group_id = _non_empty_string(
                current_group_id,
                "current_most_critical_group_id",
            )
        context = {
            "reference_group_id": current_group_id,
            "definition": CROSS_GROUP_CONTEXT_DEFINITION,
            "relationships": [],
        }
        diagnostics = _diagnostics_payload(
            reference_group_id=current_group_id,
            group_entries=[],
            relationship_entries=[],
        )
        result_snapshot = _copy_json_like(snapshot_payload)
        result_snapshot["cross_group_context"] = context
        _validate_finite_json(result_snapshot)
        return CrossGroupContextResult(
            candidate_path_group_snapshot=result_snapshot,
            cross_group_context=context,
            diagnostics=diagnostics,
        )

    reference_group_id = _non_empty_string(
        current_group_id,
        "current_most_critical_group_id",
    )
    group_by_id = {
        _non_empty_string(group.get("candidate_group_id"), "candidate_group_id"): group
        for group in groups
    }
    if reference_group_id not in group_by_id:
        raise CrossGroupContextError(
            "current_most_critical_group_id does not reference an emitted group"
        )
    reference_group = group_by_id[reference_group_id]
    if reference_group.get("contains_current_absolute_worst_path") is not True:
        raise CrossGroupContextError(
            "reference group does not contain the current absolute worst path"
        )
    if rapidwright_enrichment is None:
        raise CrossGroupContextError(
            "rapidwright_enrichment is required for source-backed route overlap"
        )

    enrichment_by_group_id = _enrichment_groups_by_id(rapidwright_enrichment, group_ids)
    vivado_area_ids = _global_vivado_congestion_area_ids(
        global_context=global_context,
        rapidwright_enrichment=rapidwright_enrichment,
    )
    rapidwright_region_ids = _global_rapidwright_pressure_region_ids(
        global_context=global_context,
        rapidwright_enrichment=rapidwright_enrichment,
    )

    evidence_by_group_id: dict[str, _GroupEvidence] = {}
    diagnostics_groups: list[dict[str, Any]] = []
    for group in groups:
        group_id = _non_empty_string(group.get("candidate_group_id"), "candidate_group_id")
        evidence = _group_evidence(
            group=group,
            enrichment_group=enrichment_by_group_id[group_id],
            vivado_area_ids=vivado_area_ids,
            rapidwright_region_ids=rapidwright_region_ids,
        )
        evidence_by_group_id[group_id] = evidence
        diagnostics_groups.append(_group_diagnostics(evidence))

    reference_evidence = evidence_by_group_id[reference_group_id]
    relationships: list[dict[str, Any]] = []
    diagnostics_relationships: list[dict[str, Any]] = []
    for group in groups:
        other_group_id = _non_empty_string(
            group.get("candidate_group_id"),
            "candidate_group_id",
        )
        if other_group_id == reference_group_id:
            continue
        other_evidence = evidence_by_group_id[other_group_id]
        relationship, relationship_diagnostics = _build_relationship(
            reference=reference_evidence,
            other=other_evidence,
            config=context_config,
        )
        relationships.append(relationship)
        diagnostics_relationships.append(relationship_diagnostics)

    context = {
        "reference_group_id": reference_group_id,
        "definition": CROSS_GROUP_CONTEXT_DEFINITION,
        "relationships": relationships,
    }
    diagnostics = _diagnostics_payload(
        reference_group_id=reference_group_id,
        group_entries=diagnostics_groups,
        relationship_entries=diagnostics_relationships,
    )

    result_snapshot = _copy_json_like(snapshot_payload)
    result_snapshot["cross_group_context"] = context
    _validate_cross_group_context(
        snapshot=result_snapshot,
        context=context,
        evidence_by_group_id=evidence_by_group_id,
    )
    _validate_finite_json(result_snapshot)
    _validate_finite_json(diagnostics)
    return CrossGroupContextResult(
        candidate_path_group_snapshot=result_snapshot,
        cross_group_context=context,
        diagnostics=diagnostics,
    )


def _build_relationship(
    *,
    reference: _GroupEvidence,
    other: _GroupEvidence,
    config: CrossGroupContextConfig,
) -> tuple[dict[str, Any], dict[str, Any]]:
    shared_seed_paths = sorted(reference.seed_path_ids & other.seed_path_ids)
    shared_seed_startpoints = sorted(reference.seed_startpoints & other.seed_startpoints)
    shared_seed_endpoints = sorted(reference.seed_endpoints & other.seed_endpoints)
    shared_emit_through = sorted(
        reference.emit_through_objects & other.emit_through_objects
    )
    shared_match_anchors = sorted(
        reference.match_anchor_resources & other.match_anchor_resources
    )
    shared_sources = sorted(reference.data_sources & other.data_sources)
    shared_nets_all = sorted(reference.net_names & other.net_names)
    shared_nets = shared_nets_all[: config.max_shared_nets]
    shared_pip_count = len(reference.route_pip_keys & other.route_pip_keys)
    shared_tile_count = len(reference.route_tile_keys & other.route_tile_keys)
    shared_vivado_areas = sorted(
        reference.vivado_congestion_area_ids & other.vivado_congestion_area_ids
    )
    shared_pressure_regions = sorted(
        reference.rapidwright_pressure_region_ids
        & other.rapidwright_pressure_region_ids
    )
    route_overlap = {
        "shared_route_pip_count": shared_pip_count,
        "shared_route_tile_count": shared_tile_count,
        "reference_fraction_route_pips_shared": _bounded_fraction(
            shared_pip_count,
            len(reference.route_pip_keys),
        ),
        "other_fraction_route_pips_shared": _bounded_fraction(
            shared_pip_count,
            len(other.route_pip_keys),
        ),
    }
    shared_regions = {
        "vivado_congestion_area_ids": shared_vivado_areas,
        "rapidwright_pressure_region_ids": shared_pressure_regions,
    }
    relationship = {
        "other_candidate_group_id": other.candidate_group_id,
        "relationship_reasons": _relationship_reasons(
            shared_seed_paths=shared_seed_paths,
            shared_seed_startpoints=shared_seed_startpoints,
            shared_seed_endpoints=shared_seed_endpoints,
            shared_emit_through_objects=shared_emit_through,
            shared_match_anchor_resources=shared_match_anchors,
            shared_data_sources=shared_sources,
            shared_nets=shared_nets_all,
            route_overlap=route_overlap,
            shared_physical_regions=shared_regions,
        ),
        "timing_comparison": {
            "reference_worst_slack_ns": reference.worst_slack_ns,
            "other_worst_slack_ns": other.worst_slack_ns,
            "other_tns_ns": other.tns_ns,
        },
        "shared_seed_path_ids": shared_seed_paths,
        "shared_seed_startpoints": shared_seed_startpoints,
        "shared_seed_endpoints": shared_seed_endpoints,
        "shared_emit_through_objects": shared_emit_through,
        "shared_match_anchor_resources": shared_match_anchors,
        "shared_data_sources": shared_sources,
        "shared_nets": shared_nets,
        "route_overlap": route_overlap,
        "shared_physical_regions": shared_regions,
    }
    diagnostics: dict[str, Any] = {
        "other_candidate_group_id": other.candidate_group_id,
        "shared_net_count_total": len(shared_nets_all),
        "shared_net_count_emitted": len(shared_nets),
        "shared_route_pip_count": shared_pip_count,
        "shared_route_tile_count": shared_tile_count,
        "reference_route_pip_key_count": len(reference.route_pip_keys),
        "other_route_pip_key_count": len(other.route_pip_keys),
        "shared_seed_path_count": len(shared_seed_paths),
        "shared_seed_startpoint_count": len(shared_seed_startpoints),
        "shared_seed_endpoint_count": len(shared_seed_endpoints),
        "shared_emit_through_object_count": len(shared_emit_through),
        "shared_match_anchor_resource_count": len(shared_match_anchors),
        "diagnostics": [],
    }
    if len(shared_nets_all) > len(shared_nets):
        diagnostics["diagnostics"].append("shared_nets_capped_in_snapshot")
        diagnostics["shared_net_sample"] = shared_nets_all[
            : config.max_diagnostic_net_samples
        ]
    return relationship, diagnostics


def _group_evidence(
    *,
    group: Mapping[str, Any],
    enrichment_group: Mapping[str, Any],
    vivado_area_ids: frozenset[str],
    rapidwright_region_ids: frozenset[str],
) -> _GroupEvidence:
    group_id = _non_empty_string(group.get("candidate_group_id"), "candidate_group_id")
    diagnostics: list[str] = []
    seed_path_ids = _group_seed_path_ids(group)
    seed_startpoints = _group_seed_startpoints(group)
    seed_endpoints = _group_seed_endpoints(group)
    emit_through_objects = _group_emit_through_objects(group)
    match_anchor_resources = _group_match_anchor_resources(group)
    data_sources = _group_data_sources(group, group_id)
    net_names = _group_net_names(group, enrichment_group)
    if not net_names:
        diagnostics.append("no_exact_net_names_available")
    route_pip_keys, route_tile_keys, route_diagnostics = _group_route_resource_keys(
        group_id,
        enrichment_group,
    )
    diagnostics.extend(route_diagnostics)
    vivado_region_ids, pressure_region_ids = _group_region_ids(
        group,
        vivado_area_ids=vivado_area_ids,
        rapidwright_region_ids=rapidwright_region_ids,
    )
    timing = group.get("timing")
    if not isinstance(timing, Mapping):
        raise CrossGroupContextError(f"{group_id}.timing must be an object")
    return _GroupEvidence(
        candidate_group_id=group_id,
        seed_path_ids=frozenset(seed_path_ids),
        seed_startpoints=frozenset(seed_startpoints),
        seed_endpoints=frozenset(seed_endpoints),
        emit_through_objects=frozenset(emit_through_objects),
        match_anchor_resources=frozenset(match_anchor_resources),
        data_sources=frozenset(data_sources),
        net_names=frozenset(net_names),
        route_pip_keys=frozenset(route_pip_keys),
        route_tile_keys=frozenset(route_tile_keys),
        vivado_congestion_area_ids=frozenset(vivado_region_ids),
        rapidwright_pressure_region_ids=frozenset(pressure_region_ids),
        worst_slack_ns=_finite_number(
            timing.get("worst_slack_ns"),
            f"{group_id}.timing.worst_slack_ns",
        ),
        tns_ns=_finite_number(timing.get("tns_ns"), f"{group_id}.timing.tns_ns"),
        diagnostics=tuple(sorted(set(diagnostics))),
    )


def _group_data_sources(group: Mapping[str, Any], group_id: str) -> set[str]:
    selector = group.get("selector")
    if not isinstance(selector, Mapping):
        return set()
    if selector.get("group_kind") != SELECTOR_GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT:
        return set()
    return {
        _non_empty_string(
            selector.get("first_data_source_pin"),
            f"{group_id}.selector.first_data_source_pin",
        )
    }


def _group_seed_path_ids(group: Mapping[str, Any]) -> set[str]:
    ids: set[str] = set(
        _optional_string_list(group.get("covered_seed_path_ids"), "covered_seed_path_ids")
    )
    for path in _optional_object_list(group.get("covered_seed_paths")):
        value = path.get("path_id")
        if isinstance(value, str) and value.strip():
            ids.add(value.strip())
    return ids


def _group_seed_startpoints(group: Mapping[str, Any]) -> set[str]:
    result: set[str] = set(_optional_string_list(group.get("from_set"), "from_set"))
    for path in _optional_object_list(group.get("covered_seed_paths")):
        for field_name in ("startpoint", "timing_startpoint_pin", "seed_startpoint"):
            value = path.get(field_name)
            if isinstance(value, str) and value.strip():
                result.add(value.strip())
    return result


def _group_seed_endpoints(group: Mapping[str, Any]) -> set[str]:
    result: set[str] = set(_optional_string_list(group.get("to_set"), "to_set"))
    for path in _optional_object_list(group.get("covered_seed_paths")):
        for field_name in ("endpoint", "timing_endpoint_pin", "seed_endpoint"):
            value = path.get(field_name)
            if isinstance(value, str) and value.strip():
                result.add(value.strip())
    return result


def _group_emit_through_objects(group: Mapping[str, Any]) -> set[str]:
    emit_through = group.get("emit_through")
    if not isinstance(emit_through, Mapping):
        return set()
    kind = emit_through.get("object_kind")
    name = emit_through.get("object_name")
    if not isinstance(kind, str) or not kind.strip():
        return set()
    if not isinstance(name, str) or not name.strip():
        return set()
    return {f"{kind.strip()}:{name.strip()}"}


def _group_match_anchor_resources(group: Mapping[str, Any]) -> set[str]:
    match_anchor = group.get("match_anchor")
    if not isinstance(match_anchor, Mapping):
        return set()
    resource = match_anchor.get("resource")
    if isinstance(resource, str) and resource.strip():
        return {resource.strip()}
    kind = match_anchor.get("kind")
    if isinstance(kind, str) and kind.strip():
        return {kind.strip()}
    return set()


def _group_net_names(
    group: Mapping[str, Any],
    enrichment_group: Mapping[str, Any],
) -> set[str]:
    nets: set[str] = set()
    for source in (
        group.get("route_branches"),
        enrichment_group.get("route_branch_details"),
        _fanout_hot_nets(group),
        _fanout_hot_nets(enrichment_group),
    ):
        if not isinstance(source, Sequence) or isinstance(
            source,
            (str, bytes, bytearray),
        ):
            continue
        for item in source:
            if not isinstance(item, Mapping):
                continue
            net = item.get("net")
            if isinstance(net, str) and net.strip():
                nets.add(net.strip())
    return nets


def _fanout_hot_nets(container: Mapping[str, Any]) -> Sequence[Any]:
    fanout = container.get("fanout")
    if not isinstance(fanout, Mapping):
        return ()
    hot_nets = fanout.get("top_hot_nets")
    if not isinstance(hot_nets, Sequence) or isinstance(
        hot_nets,
        (str, bytes, bytearray),
    ):
        return ()
    return hot_nets


def _group_route_resource_keys(
    group_id: str,
    enrichment_group: Mapping[str, Any],
) -> tuple[set[str], set[str], list[str]]:
    details = enrichment_group.get("route_branch_details")
    if not isinstance(details, Sequence) or isinstance(
        details,
        (str, bytes, bytearray),
    ):
        raise CrossGroupContextError(
            f"{group_id} is missing private route_branch_details"
        )
    pip_keys: set[str] = set()
    tile_keys: set[str] = set()
    for index, detail in enumerate(details):
        if not isinstance(detail, Mapping):
            raise CrossGroupContextError(
                f"{group_id}.route_branch_details[{index}] must be an object"
            )
        detail_pips = _string_list(
            detail.get("route_pip_keys"),
            f"{group_id}.route_branch_details[{index}].route_pip_keys",
        )
        detail_tiles = _string_list(
            detail.get("route_tile_keys"),
            f"{group_id}.route_branch_details[{index}].route_tile_keys",
        )
        route_pip_count = _non_negative_int(
            detail.get("route_pip_count"),
            f"{group_id}.route_branch_details[{index}].route_pip_count",
        )
        route_tile_count = _non_negative_int(
            detail.get("route_tile_count"),
            f"{group_id}.route_branch_details[{index}].route_tile_count",
        )
        if len(detail_pips) != route_pip_count:
            raise CrossGroupContextError(
                f"{group_id}.route_branch_details[{index}].route_pip_count "
                "does not match route_pip_keys"
            )
        if len(detail_tiles) != route_tile_count:
            raise CrossGroupContextError(
                f"{group_id}.route_branch_details[{index}].route_tile_count "
                "does not match route_tile_keys"
            )
        pip_keys.update(detail_pips)
        tile_keys.update(detail_tiles)

    diagnostics: list[str] = []
    summary = enrichment_group.get("route_branch_summary")
    if isinstance(summary, Mapping):
        candidate_count = summary.get("candidate_branch_count")
        if (
            isinstance(candidate_count, int)
            and not isinstance(candidate_count, bool)
            and candidate_count > 0
            and not details
        ):
            if summary.get("source_limited") is True or summary.get("evaluation_limited") is True:
                diagnostics.append("route_branch_evidence_limited_no_resolved_private_route_keys")
            else:
                raise CrossGroupContextError(
                    f"{group_id} has route branch candidates but no private route keys"
                )
    if not details:
        diagnostics.append("no_resolved_route_branch_details")
    if not pip_keys:
        diagnostics.append("computed_zero_route_pip_keys")
    if not tile_keys:
        diagnostics.append("computed_zero_route_tile_keys")
    return pip_keys, tile_keys, diagnostics


def _group_region_ids(
    group: Mapping[str, Any],
    *,
    vivado_area_ids: frozenset[str],
    rapidwright_region_ids: frozenset[str],
) -> tuple[set[str], set[str]]:
    group_id = _non_empty_string(group.get("candidate_group_id"), "candidate_group_id")
    overlap = group.get("congestion_and_pressure_overlap")
    if not isinstance(overlap, Mapping):
        raise CrossGroupContextError(
            f"{group_id}.congestion_and_pressure_overlap must be an object"
        )

    vivado_ids: set[str] = set()
    vivado = overlap.get("vivado")
    if not isinstance(vivado, Mapping):
        raise CrossGroupContextError(
            f"{group_id}.congestion_and_pressure_overlap.vivado must be an object"
        )
    vivado_collected = vivado.get("collected")
    if not isinstance(vivado_collected, bool):
        raise CrossGroupContextError(
            f"{group_id}.congestion_and_pressure_overlap.vivado.collected "
            "must be boolean"
        )
    vivado_areas = _object_list(
        vivado.get("areas"),
        f"{group_id}.congestion_and_pressure_overlap.vivado.areas",
    )
    for index, area in enumerate(vivado_areas):
        area_id = _non_empty_string(
            area.get("area_id"),
            f"{group_id}.congestion_and_pressure_overlap.vivado.areas[{index}].area_id",
        )
        if not vivado_collected or area_id not in vivado_area_ids:
            raise CrossGroupContextError(
                f"{group_id} has dangling Vivado congestion area id {area_id!r}"
            )
        vivado_ids.add(area_id)

    pressure_ids: set[str] = set()
    pressure = overlap.get("rapidwright_pressure")
    if not isinstance(pressure, Mapping):
        raise CrossGroupContextError(
            f"{group_id}.congestion_and_pressure_overlap.rapidwright_pressure "
            "must be an object"
        )
    pressure_computed = pressure.get("computed")
    if not isinstance(pressure_computed, bool):
        raise CrossGroupContextError(
            f"{group_id}.congestion_and_pressure_overlap.rapidwright_pressure."
            "computed must be boolean"
        )
    pressure_regions = _object_list(
        pressure.get("regions"),
        f"{group_id}.congestion_and_pressure_overlap.rapidwright_pressure.regions",
    )
    for index, region in enumerate(pressure_regions):
        region_id = _non_empty_string(
            region.get("region_id"),
            f"{group_id}.congestion_and_pressure_overlap.rapidwright_pressure."
            f"regions[{index}].region_id",
        )
        if not pressure_computed or region_id not in rapidwright_region_ids:
            raise CrossGroupContextError(
                f"{group_id} has dangling RapidWright pressure region id "
                f"{region_id!r}"
            )
        pressure_ids.add(region_id)
    return vivado_ids, pressure_ids


def _relationship_reasons(
    *,
    shared_seed_paths: Sequence[str],
    shared_seed_startpoints: Sequence[str],
    shared_seed_endpoints: Sequence[str],
    shared_emit_through_objects: Sequence[str],
    shared_match_anchor_resources: Sequence[str],
    shared_data_sources: Sequence[str],
    shared_nets: Sequence[str],
    route_overlap: Mapping[str, Any],
    shared_physical_regions: Mapping[str, Any],
) -> list[str]:
    present = {
        "shared_seed_path": bool(shared_seed_paths),
        "shared_seed_startpoint": bool(shared_seed_startpoints),
        "shared_seed_endpoint": bool(shared_seed_endpoints),
        "shared_emit_through_object": bool(shared_emit_through_objects),
        "shared_match_anchor_resource": bool(shared_match_anchor_resources),
        "shared_first_data_source_pin": bool(shared_data_sources),
        "shared_net": bool(shared_nets),
        "shared_route_pips": route_overlap.get("shared_route_pip_count", 0) > 0,
        "shared_route_tiles": route_overlap.get("shared_route_tile_count", 0) > 0,
        "shared_vivado_congestion_area": bool(
            shared_physical_regions.get("vivado_congestion_area_ids")
        ),
        "shared_rapidwright_pressure_region": bool(
            shared_physical_regions.get("rapidwright_pressure_region_ids")
        ),
    }
    return [reason for reason in _RELATIONSHIP_REASON_ORDER if present[reason]]


def _validate_cross_group_context(
    *,
    snapshot: Mapping[str, Any],
    context: Mapping[str, Any],
    evidence_by_group_id: Mapping[str, _GroupEvidence],
) -> None:
    reference_group_id = context.get("reference_group_id")
    if reference_group_id != snapshot.get("current_most_critical_group_id"):
        raise CrossGroupContextError(
            "cross_group_context.reference_group_id must equal "
            "current_most_critical_group_id"
        )
    groups = _candidate_groups(snapshot)
    group_ids = _candidate_group_ids(groups)
    if reference_group_id not in group_ids:
        raise CrossGroupContextError(
            "cross_group_context.reference_group_id is not emitted"
        )
    relationships = context.get("relationships")
    if not isinstance(relationships, Sequence) or isinstance(
        relationships,
        (str, bytes, bytearray),
    ):
        raise CrossGroupContextError("cross_group_context.relationships must be a list")
    expected_other_ids = [group_id for group_id in group_ids if group_id != reference_group_id]
    observed_other_ids: list[str] = []
    for index, relationship in enumerate(relationships):
        if not isinstance(relationship, Mapping):
            raise CrossGroupContextError(
                f"cross_group_context.relationships[{index}] must be an object"
            )
        other_id = _non_empty_string(
            relationship.get("other_candidate_group_id"),
            f"cross_group_context.relationships[{index}].other_candidate_group_id",
        )
        if other_id == reference_group_id or other_id not in group_ids:
            raise CrossGroupContextError(
                "cross-group relationships must compare the reference group to "
                "another emitted group"
            )
        observed_other_ids.append(other_id)
        _validate_relationship_reasons(relationship, index)
        _validate_timing_comparison(
            relationship,
            reference=evidence_by_group_id[str(reference_group_id)],
            other=evidence_by_group_id[other_id],
            index=index,
        )
    if observed_other_ids != expected_other_ids:
        raise CrossGroupContextError(
            "cross-group relationships must follow candidate group order and skip "
            "only the reference group"
        )


def _validate_relationship_reasons(
    relationship: Mapping[str, Any],
    index: int,
) -> None:
    reasons = relationship.get("relationship_reasons")
    if not isinstance(reasons, Sequence) or isinstance(
        reasons,
        (str, bytes, bytearray),
    ):
        raise CrossGroupContextError(
            f"cross_group_context.relationships[{index}].relationship_reasons "
            "must be a list"
        )
    if list(reasons) != [reason for reason in _RELATIONSHIP_REASON_ORDER if reason in reasons]:
        raise CrossGroupContextError(
            f"cross_group_context.relationships[{index}].relationship_reasons "
            "are not in deterministic order or include duplicates"
        )
    shared_data_sources = relationship.get("shared_data_sources")
    shared_seed_paths = relationship.get("shared_seed_path_ids")
    shared_seed_startpoints = relationship.get("shared_seed_startpoints")
    shared_seed_endpoints = relationship.get("shared_seed_endpoints")
    shared_emit_through = relationship.get("shared_emit_through_objects")
    shared_match_anchors = relationship.get("shared_match_anchor_resources")
    shared_nets = relationship.get("shared_nets")
    route_overlap = relationship.get("route_overlap")
    shared_regions = relationship.get("shared_physical_regions")
    for field_name, value in (
        ("shared_seed_path_ids", shared_seed_paths),
        ("shared_seed_startpoints", shared_seed_startpoints),
        ("shared_seed_endpoints", shared_seed_endpoints),
        ("shared_emit_through_objects", shared_emit_through),
        ("shared_match_anchor_resources", shared_match_anchors),
    ):
        if not isinstance(value, Sequence) or isinstance(
            value,
            (str, bytes, bytearray),
        ):
            raise CrossGroupContextError(f"{field_name} must be a list")
    if not isinstance(shared_data_sources, Sequence) or isinstance(
        shared_data_sources,
        (str, bytes, bytearray),
    ):
        raise CrossGroupContextError("shared_data_sources must be a list")
    if not isinstance(shared_nets, Sequence) or isinstance(
        shared_nets,
        (str, bytes, bytearray),
    ):
        raise CrossGroupContextError("shared_nets must be a list")
    if not isinstance(route_overlap, Mapping):
        raise CrossGroupContextError("route_overlap must be an object")
    if not isinstance(shared_regions, Mapping):
        raise CrossGroupContextError("shared_physical_regions must be an object")
    expected = _relationship_reasons(
        shared_seed_paths=[str(item) for item in shared_seed_paths],
        shared_seed_startpoints=[str(item) for item in shared_seed_startpoints],
        shared_seed_endpoints=[str(item) for item in shared_seed_endpoints],
        shared_emit_through_objects=[str(item) for item in shared_emit_through],
        shared_match_anchor_resources=[str(item) for item in shared_match_anchors],
        shared_data_sources=[str(item) for item in shared_data_sources],
        shared_nets=[str(item) for item in shared_nets],
        route_overlap=route_overlap,
        shared_physical_regions=shared_regions,
    )
    if list(reasons) != expected:
        raise CrossGroupContextError(
            f"cross_group_context.relationships[{index}].relationship_reasons "
            "are not supported by relationship evidence"
        )
    shared_pips = _non_negative_int(
        route_overlap.get("shared_route_pip_count"),
        f"relationships[{index}].route_overlap.shared_route_pip_count",
    )
    _non_negative_int(
        route_overlap.get("shared_route_tile_count"),
        f"relationships[{index}].route_overlap.shared_route_tile_count",
    )
    for key in (
        "reference_fraction_route_pips_shared",
        "other_fraction_route_pips_shared",
    ):
        fraction = _finite_number(
            route_overlap.get(key),
            f"relationships[{index}].route_overlap.{key}",
        )
        if fraction < 0.0 or fraction > 1.0:
            raise CrossGroupContextError(
                f"relationships[{index}].route_overlap.{key} must be in [0, 1]"
            )
    if shared_pips > 0 and "shared_route_pips" not in reasons:
        raise CrossGroupContextError("positive shared PIP count lacks reason label")


def _validate_timing_comparison(
    relationship: Mapping[str, Any],
    *,
    reference: _GroupEvidence,
    other: _GroupEvidence,
    index: int,
) -> None:
    timing = relationship.get("timing_comparison")
    if not isinstance(timing, Mapping):
        raise CrossGroupContextError(
            f"cross_group_context.relationships[{index}].timing_comparison "
            "must be an object"
        )
    if (
        _finite_number(
            timing.get("reference_worst_slack_ns"),
            "timing_comparison.reference_worst_slack_ns",
        )
        != reference.worst_slack_ns
    ):
        raise CrossGroupContextError("reference worst slack drift in cross-group context")
    if (
        _finite_number(
            timing.get("other_worst_slack_ns"),
            "timing_comparison.other_worst_slack_ns",
        )
        != other.worst_slack_ns
    ):
        raise CrossGroupContextError("other worst slack drift in cross-group context")
    if (
        _finite_number(timing.get("other_tns_ns"), "timing_comparison.other_tns_ns")
        != other.tns_ns
    ):
        raise CrossGroupContextError("other TNS drift in cross-group context")


def _diagnostics_payload(
    *,
    reference_group_id: str | None,
    group_entries: Sequence[Mapping[str, Any]],
    relationship_entries: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    return {
        "schema_version": CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
        "producer": CROSS_GROUP_CONTEXT_PRODUCER,
        "reference_group_id": reference_group_id,
        "definition": CROSS_GROUP_CONTEXT_DEFINITION,
        "groups": [_copy_json_like(group) for group in group_entries],
        "relationships": [
            _copy_json_like(relationship) for relationship in relationship_entries
        ],
    }


def _group_diagnostics(evidence: _GroupEvidence) -> dict[str, Any]:
    return {
        "candidate_group_id": evidence.candidate_group_id,
        "seed_path_count": len(evidence.seed_path_ids),
        "seed_startpoint_count": len(evidence.seed_startpoints),
        "seed_endpoint_count": len(evidence.seed_endpoints),
        "emit_through_object_count": len(evidence.emit_through_objects),
        "match_anchor_resource_count": len(evidence.match_anchor_resources),
        "data_source_count": len(evidence.data_sources),
        "net_count": len(evidence.net_names),
        "route_pip_key_count": len(evidence.route_pip_keys),
        "route_tile_key_count": len(evidence.route_tile_keys),
        "vivado_congestion_area_count": len(evidence.vivado_congestion_area_ids),
        "rapidwright_pressure_region_count": len(evidence.rapidwright_pressure_region_ids),
        "diagnostics": list(evidence.diagnostics),
    }


def _global_vivado_congestion_area_ids(
    *,
    global_context: Mapping[str, Any] | None,
    rapidwright_enrichment: Mapping[str, Any],
) -> frozenset[str]:
    summary = _summary_mapping(
        global_context,
        rapidwright_enrichment,
        "vivado_congestion_summary",
    )
    if not summary:
        return frozenset()
    collected = summary.get("collected")
    if collected is False:
        return frozenset()
    if collected is not True:
        raise CrossGroupContextError("vivado_congestion_summary.collected must be boolean")
    return frozenset(
        _non_empty_string(area.get("area_id"), "vivado_congestion_summary.areas[].area_id")
        for area in _object_list(summary.get("areas"), "vivado_congestion_summary.areas")
    )


def _global_rapidwright_pressure_region_ids(
    *,
    global_context: Mapping[str, Any] | None,
    rapidwright_enrichment: Mapping[str, Any],
) -> frozenset[str]:
    summary = _summary_mapping(
        global_context,
        rapidwright_enrichment,
        "rapidwright_routing_pressure_summary",
    )
    if not summary:
        return frozenset()
    computed = summary.get("computed")
    if computed is False:
        return frozenset()
    if computed is not True:
        raise CrossGroupContextError(
            "rapidwright_routing_pressure_summary.computed must be boolean"
        )
    return frozenset(
        _non_empty_string(
            region.get("region_id"),
            "rapidwright_routing_pressure_summary.top_pressure_regions[].region_id",
        )
        for region in _object_list(
            summary.get("top_pressure_regions"),
            "rapidwright_routing_pressure_summary.top_pressure_regions",
        )
    )


def _summary_mapping(
    global_context: Mapping[str, Any] | None,
    rapidwright_enrichment: Mapping[str, Any],
    field: str,
) -> Mapping[str, Any]:
    if isinstance(global_context, Mapping):
        summary = global_context.get(field)
        if isinstance(summary, Mapping):
            return summary
    summary = rapidwright_enrichment.get(field)
    if isinstance(summary, Mapping):
        return summary
    return {}


def _enrichment_groups_by_id(
    rapidwright_enrichment: Mapping[str, Any],
    expected_group_ids: Sequence[str],
) -> dict[str, Mapping[str, Any]]:
    if not isinstance(rapidwright_enrichment, Mapping):
        raise CrossGroupContextError("rapidwright_enrichment must be an object")
    raw_groups = rapidwright_enrichment.get("candidate_groups")
    if not isinstance(raw_groups, Sequence) or isinstance(
        raw_groups,
        (str, bytes, bytearray),
    ):
        raise CrossGroupContextError("rapidwright_enrichment.candidate_groups must be a list")
    result: dict[str, Mapping[str, Any]] = {}
    for index, group in enumerate(raw_groups):
        if not isinstance(group, Mapping):
            raise CrossGroupContextError(
                f"rapidwright_enrichment.candidate_groups[{index}] must be an object"
            )
        group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"rapidwright_enrichment.candidate_groups[{index}].candidate_group_id",
        )
        if group_id in result:
            raise CrossGroupContextError(
                f"duplicate RapidWright enrichment group id {group_id!r}"
            )
        result[group_id] = group
    missing = [group_id for group_id in expected_group_ids if group_id not in result]
    if missing:
        raise CrossGroupContextError(
            "rapidwright_enrichment is missing emitted candidate group(s): "
            + ", ".join(missing)
        )
    return result


def _snapshot_payload(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, Mapping):
        raise CrossGroupContextError("candidate_path_group_snapshot must be an object")
    if snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        raise CrossGroupContextError("candidate_path_group_snapshot schema_version mismatch")
    return _copy_json_like(snapshot)


def _candidate_groups(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    groups = snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise CrossGroupContextError("candidate_path_groups must be a list")
    result: list[Mapping[str, Any]] = []
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise CrossGroupContextError(
                f"candidate_path_groups[{index}] must be an object"
            )
        result.append(group)
    return result


def _candidate_group_ids(groups: Sequence[Mapping[str, Any]]) -> list[str]:
    group_ids: list[str] = []
    seen: set[str] = set()
    for index, group in enumerate(groups):
        group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        generated_name = _non_empty_string(
            group.get("generated_vivado_path_group_name"),
            f"candidate_path_groups[{index}].generated_vivado_path_group_name",
        )
        if generated_name != group_id:
            raise CrossGroupContextError(
                f"{group_id}.generated_vivado_path_group_name does not match id"
            )
        if group_id in seen:
            raise CrossGroupContextError(f"duplicate candidate group id {group_id!r}")
        seen.add(group_id)
        group_ids.append(group_id)
    return group_ids


def _object_list(value: Any, field: str) -> list[Mapping[str, Any]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise CrossGroupContextError(f"{field} must be a list")
    result: list[Mapping[str, Any]] = []
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            raise CrossGroupContextError(f"{field}[{index}] must be an object")
        result.append(item)
    return result


def _optional_object_list(value: Any) -> list[Mapping[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def _string_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise CrossGroupContextError(f"{field} must be a list")
    result: list[str] = []
    for index, item in enumerate(value):
        result.append(_non_empty_string(item, f"{field}[{index}]"))
    return result


def _optional_string_list(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    return _string_list(value, field)


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CrossGroupContextError(f"{field} must be a non-empty string")
    return value.strip()


def _coerce_config(
    config: CrossGroupContextConfig | Mapping[str, Any] | None,
) -> CrossGroupContextConfig:
    if config is None:
        return CrossGroupContextConfig()
    if isinstance(config, CrossGroupContextConfig):
        return config
    if not isinstance(config, Mapping):
        raise CrossGroupContextError("cross-group context config must be a mapping")
    return CrossGroupContextConfig(
        max_shared_nets=_positive_int(
            config.get("max_shared_nets", CROSS_GROUP_MAX_SHARED_NETS_DEFAULT),
            "max_shared_nets",
        ),
        max_diagnostic_net_samples=_positive_int(
            config.get(
                "max_diagnostic_net_samples",
                CROSS_GROUP_MAX_DIAGNOSTIC_NET_SAMPLES_DEFAULT,
            ),
            "max_diagnostic_net_samples",
        ),
    )


def _positive_int(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise CrossGroupContextError(f"{field} must be a positive integer")
    if value < 1:
        raise CrossGroupContextError(f"{field} must be positive")
    return value


def _non_negative_int(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise CrossGroupContextError(f"{field} must be a non-negative integer")
    if value < 0:
        raise CrossGroupContextError(f"{field} must be non-negative")
    return value


def _finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or value is None:
        raise CrossGroupContextError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise CrossGroupContextError(f"{field} must be a finite number") from exc
    if not math.isfinite(result):
        raise CrossGroupContextError(f"{field} must be finite")
    return result


def _bounded_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    fraction = numerator / denominator
    if fraction < 0.0 or fraction > 1.0 or not math.isfinite(fraction):
        raise CrossGroupContextError("route overlap fraction is outside [0, 1]")
    return round(fraction, 6)


def _validate_finite_json(value: Any, *, path: str = "$") -> None:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise CrossGroupContextError(f"{path} must be finite")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise CrossGroupContextError(f"{path} contains a non-string key")
            _validate_finite_json(item, path=f"{path}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, item in enumerate(value):
            _validate_finite_json(item, path=f"{path}[{index}]")
        return
    raise CrossGroupContextError(
        f"{path} contains unsupported JSON value type {type(value).__name__}"
    )


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)
