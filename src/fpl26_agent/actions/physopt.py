from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fpl26_agent.actions.base import ActionSpec, ActionToolContract
from fpl26_agent.types import ActionId, EquivalenceMode


PHYSOPT_RUNTIME_MODE = "scoped_routing_opt"
PHYSOPT_EXPLORE_MODE = "scoped_placement_routing_opt"

_PHYSOPT_CONTRACT = ActionToolContract(
    requires_vivado=True,
    requires_rapidwright=False,
    mutates_vivado=True,
    mutates_rapidwright=False,
    candidate_source="vivado",
)


def build_physopt_action_specs(
    legacy_entries: Mapping[str, Any] | None = None,
) -> tuple[ActionSpec, ...]:
    legacy_entries = legacy_entries or {}
    return (
        _physopt_spec(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            name="Runtime Physopt",
            description=(
                "Run the fast Vivado physical-optimization preset used for a "
                "small timing repair attempt."
            ),
            expected_mode=PHYSOPT_RUNTIME_MODE,
            legacy_entries=legacy_entries,
        ),
        _physopt_spec(
            action_id=ActionId.PHYSOPT_EXPLORE.value,
            name="Explore Physopt",
            description=(
                "Run the broader Vivado physical-optimization preset used for "
                "a more expensive placement and routing cleanup attempt."
            ),
            expected_mode=PHYSOPT_EXPLORE_MODE,
            legacy_entries=legacy_entries,
        ),
    )


def _physopt_spec(
    *,
    action_id: str,
    name: str,
    description: str,
    expected_mode: str,
    legacy_entries: Mapping[str, Any],
) -> ActionSpec:
    legacy = legacy_entries.get(action_id)
    return ActionSpec(
        action_id=action_id,
        name=name,
        description=description,
        params_schema=_physopt_params_schema(expected_mode),
        tool_contract=_PHYSOPT_CONTRACT,
        equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
        estimated_runtime_sec=_legacy_runtime_sec(legacy),
        tags=("vivado", "physopt"),
        legacy_catalog_id=action_id,
    )


def _physopt_params_schema(expected_mode: str) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "physopt_mode": {
                "type": "string",
                "enum": [expected_mode],
            }
        },
    }


def _legacy_runtime_sec(legacy: Any) -> int | None:
    value = getattr(legacy, "estimated_runtime_sec", None)
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None
