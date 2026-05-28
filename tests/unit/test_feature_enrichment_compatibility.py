from __future__ import annotations

from fpl26_agent.features import cross_group as old_cross_group
from fpl26_agent.features import evidence_flags as old_evidence_flags
from fpl26_agent.features import rapidwright_mapping as old_rapidwright_mapping
from fpl26_agent.features.enrichment import cross_group as new_cross_group
from fpl26_agent.features.enrichment import (
    rapidwright_mapping as new_rapidwright_mapping,
)
from fpl26_agent.features.views import derived_flags_view


def test_rapidwright_mapping_facade_reexports_new_owner() -> None:
    assert (
        old_rapidwright_mapping.build_path_group_predicate_mapping_payload
        is new_rapidwright_mapping.build_path_group_predicate_mapping_payload
    )
    assert (
        old_rapidwright_mapping.validate_path_group_predicate_enrichment_report
        is new_rapidwright_mapping.validate_path_group_predicate_enrichment_report
    )
    assert (
        old_rapidwright_mapping.RapidWrightMappingPayloadConfig
        is new_rapidwright_mapping.RapidWrightMappingPayloadConfig
    )
    assert (
        old_rapidwright_mapping.PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA
        == "path_group_predicate_mapping_payload_v1"
    )
    assert (
        old_rapidwright_mapping.PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT
        == "path_group_predicate_mapping_payload.json"
    )


def test_cross_group_facade_reexports_new_owner() -> None:
    assert old_cross_group.build_cross_group_context is new_cross_group.build_cross_group_context
    assert old_cross_group.CrossGroupContextConfig is new_cross_group.CrossGroupContextConfig
    assert old_cross_group.CrossGroupContextResult is new_cross_group.CrossGroupContextResult
    assert (
        old_cross_group.CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION
        == "cross_group_context_diagnostics_v1"
    )
    assert old_cross_group.CROSS_GROUP_CONTEXT_PRODUCER == "fpl26_agent.features.cross_group"


def test_derived_flags_facade_reexports_new_owner() -> None:
    assert (
        old_evidence_flags.add_derived_evidence_flags
        is derived_flags_view.add_derived_evidence_flags
    )
    assert old_evidence_flags.EvidenceFlagConfig is derived_flags_view.EvidenceFlagConfig
    assert old_evidence_flags.EvidenceFlagsResult is derived_flags_view.EvidenceFlagsResult
    assert old_evidence_flags.EVIDENCE_FLAG_NAMES == (
        "route_dominated_by_delay_split",
        "detour_supported_by_branch_geometry",
        "congestion_overlap_present",
        "high_fanout_branch_present",
        "logic_depth_extreme_relative_to_sample",
    )
    assert (
        old_evidence_flags.DERIVED_EVIDENCE_FLAGS_PRODUCER
        == "fpl26_agent.features.evidence_flags"
    )


def test_legacy_facade_all_names_resolve() -> None:
    for module in (old_rapidwright_mapping, old_cross_group, old_evidence_flags):
        for name in module.__all__:
            assert getattr(module, name) is not None
