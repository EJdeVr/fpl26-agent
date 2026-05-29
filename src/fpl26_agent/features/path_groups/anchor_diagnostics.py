from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fpl26_agent.features.path_groups.models import (
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    PG_AUTO_NAME_PREFIX,
    PathGroupPredicate,
)
from fpl26_agent.features.path_groups.anchor_candidates import (
    EmitThroughCandidate,
    _json_copy,
    _mapping,
    _sequence,
)



def _lazy_path_group_artifact_entry(
    *,
    predicate: PathGroupPredicate,
    group_index: int,
    branch_attempt_status: str,
    evidence_source: str,
    details: Mapping[str, Any] | None,
) -> dict[str, Any]:
    payload = predicate.to_dict()
    auto_group_name = f"{PG_AUTO_NAME_PREFIX}{group_index}"
    payload["predicate_group_id"] = predicate.group_id
    payload["predicate_group_name"] = predicate.generated_group_name
    payload["group_name"] = auto_group_name
    payload["generated_group_name"] = auto_group_name
    payload["group_index"] = group_index
    payload["evidence_source"] = evidence_source
    payload["branch_attempt_status"] = branch_attempt_status
    payload["object_fallback_diagnostics"] = None
    payload["chosen_object_fallback_tie_break_fields"] = None
    if (
        details is not None
        and predicate.group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
    ):
        payload["chosen_anchor_tie_break_fields"] = details.get(
            "chosen_anchor_tie_break_fields"
        )
        payload["classification_summary"] = details.get("classification_summary")
        payload["lazy_candidate_rank"] = details.get("lazy_candidate_rank")
        payload["lazy_candidate_pairs_attempted"] = details.get(
            "lazy_candidate_pairs_attempted"
        )
    else:
        payload["chosen_anchor_tie_break_fields"] = None
        payload["classification_summary"] = None
        payload["lazy_candidate_rank"] = None
        payload["lazy_candidate_pairs_attempted"] = None
    return payload


def _resolution_record_payload_for_candidate(
    record: Any,
    candidate: EmitThroughCandidate,
) -> dict[str, Any]:
    payload = record.to_dict()
    payload["anchor_instance_id"] = candidate.anchor_instance_id
    return payload


def _seed_pool_metadata(seed_payload: Mapping[str, Any]) -> dict[str, Any]:
    query = _mapping(seed_payload.get("query"), "seed_pool.query")
    return {
        "target_clock": seed_payload.get("target_clock"),
        "seed_pool_size": query.get("max_paths_requested"),
        "seed_pool_nworst": query.get("nworst_requested"),
        "failing_seed_count": query.get("failing_path_count", len(seed_payload.get("paths", ()))),
        "path_count": len(_sequence(seed_payload.get("paths"), "paths")),
    }


def _branch_extraction_metadata(branch_payload: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": branch_payload.get("schema_version"),
        "source": branch_payload.get("source"),
        "requested_seed_path_count": branch_payload.get("requested_seed_path_count"),
        "requested_segment_count": branch_payload.get("requested_segment_count"),
        "resolved_segment_count": branch_payload.get("resolved_segment_count"),
        "unresolved_segment_count": branch_payload.get("unresolved_segment_count"),
        "cache_metrics": _json_copy(branch_payload.get("cache_metrics", {})),
        "limits": _json_copy(branch_payload.get("limits", {})),
    }



def build_lazy_resolution_diagnostics(
    *,
    raw_anchor_count: int,
    raw_candidate_emit_through_count: int,
    selected_anchor_count: int,
    candidate_pairs_scored: int,
    candidate_pairs_before_semantic_dedup: int,
    candidate_pairs_after_semantic_dedup: int,
    candidate_pairs_resolution_failed: int,
    resolver_batch_count: int,
    resolved_object_count: int,
    unresolved_object_count: int,
    ambiguous_object_count: int,
    batch_size: int,
    groups: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "enabled": True,
        "raw_anchor_count": raw_anchor_count,
        "raw_candidate_emit_through_count": raw_candidate_emit_through_count,
        "selected_anchor_count": selected_anchor_count,
        "candidate_pairs_scored": candidate_pairs_scored,
        "candidate_pairs_before_semantic_dedup": (
            candidate_pairs_before_semantic_dedup
        ),
        "candidate_pairs_after_semantic_dedup": (
            candidate_pairs_after_semantic_dedup
        ),
        "candidate_pairs_deduped_count": (
            candidate_pairs_before_semantic_dedup
            - candidate_pairs_after_semantic_dedup
        ),
        "candidate_pairs_resolution_failed": candidate_pairs_resolution_failed,
        "resolver_batch_count": resolver_batch_count,
        "resolved_object_count": resolved_object_count,
        "unresolved_object_count": unresolved_object_count,
        "ambiguous_object_count": ambiguous_object_count,
        "batch_size": batch_size,
        "groups": groups,
    }


__all__ = ["build_lazy_resolution_diagnostics"]
