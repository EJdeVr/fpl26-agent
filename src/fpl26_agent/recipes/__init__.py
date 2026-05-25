"""Bounded optimization recipe interfaces."""

from importlib import import_module

from fpl26_agent.recipes.base import (
    RECIPE_PROVENANCE_SCHEMA_VERSION,
    Recipe,
    RecipeExecutionRequest,
    RecipeExecutionResult,
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
    stable_scope_digest,
)
from fpl26_agent.recipes.detour_local_move import (
    DetourMoveApplyResponse,
    DetourMoveMutationStatus,
    DetourMoveNormalizedParams,
    DetourMovePlan,
    DetourMoveProof,
    detour_move_attempt_action_params,
    detour_move_plan_digest,
    detour_move_plan_payload_digest,
    detour_move_scope_digest,
    is_detour_move_action,
    normalize_detour_move_params,
    validate_movement_proof_schema,
)
from fpl26_agent.recipes.physopt_portfolio import PhysoptPortfolioRecipe
from fpl26_agent.recipes.selective_reroute import (
    SelectiveReroutePlan,
    SelectiveRerouteRecipe,
    plan_selective_reroute_scope,
    selective_reroute_scope_digest,
)

__all__ = [
    "RECIPE_PROVENANCE_SCHEMA_VERSION",
    "PhysoptPortfolioRecipe",
    "Recipe",
    "RecipeExecutionRequest",
    "RecipeExecutionResult",
    "RecipeMutationStatus",
    "RecipeProvenance",
    "RecipeScopeKind",
    "ClusteredReplicationExecutionResult",
    "ClusteredReplicationNormalizedParams",
    "ClusteredReplicationPlan",
    "ClusteredReplicationRecipe",
    "DetourMoveApplyResponse",
    "DetourMoveMutationStatus",
    "DetourMoveNormalizedParams",
    "DetourMovePlan",
    "DetourMoveProof",
    "SelectiveReroutePlan",
    "SelectiveRerouteRecipe",
    "build_clustered_replication_plan_request",
    "clustered_replication_plan_digest",
    "clustered_replication_plan_payload_digest",
    "clustered_replication_scope_digest",
    "detour_move_attempt_action_params",
    "detour_move_plan_digest",
    "detour_move_plan_payload_digest",
    "detour_move_scope_digest",
    "is_detour_move_action",
    "normalize_clustered_replication_params",
    "normalize_detour_move_params",
    "plan_selective_reroute_scope",
    "selective_reroute_scope_digest",
    "stable_scope_digest",
    "validate_movement_proof_schema",
]


_CLUSTERED_REPLICATION_EXPORTS = {
    "ClusteredReplicationExecutionResult",
    "ClusteredReplicationNormalizedParams",
    "ClusteredReplicationPlan",
    "ClusteredReplicationRecipe",
    "build_clustered_replication_plan_request",
    "clustered_replication_plan_digest",
    "clustered_replication_plan_payload_digest",
    "clustered_replication_scope_digest",
    "normalize_clustered_replication_params",
}


def __getattr__(name: str):
    if name in _CLUSTERED_REPLICATION_EXPORTS:
        clustered_replication = import_module(
            "fpl26_agent.recipes.clustered_replication"
        )
        return getattr(clustered_replication, name)
    raise AttributeError(name)
