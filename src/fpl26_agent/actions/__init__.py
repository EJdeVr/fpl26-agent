from fpl26_agent.actions.base import (
    Action,
    ActionExecutionRequest,
    ActionExecutionResult,
    ActionParameterSchema,
    PreparedAction,
    ActionSpec,
    ActionToolContract,
)
from fpl26_agent.actions.presets import ActionPreset, build_action_presets, preset_by_id


def __getattr__(name: str):
    if name in {"ActionRegistry", "build_default_action_registry"}:
        from fpl26_agent.actions.registry import (
            ActionRegistry,
            build_default_action_registry,
        )

        return {
            "ActionRegistry": ActionRegistry,
            "build_default_action_registry": build_default_action_registry,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    "Action",
    "ActionExecutionRequest",
    "ActionExecutionResult",
    "ActionParameterSchema",
    "ActionRegistry",
    "PreparedAction",
    "ActionSpec",
    "ActionToolContract",
    "ActionPreset",
    "build_default_action_registry",
    "build_action_presets",
    "preset_by_id",
]
