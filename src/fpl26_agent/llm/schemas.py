from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, ClassVar, Literal, TypeAlias

from fpl26_agent.recipes.physopt_directive import PHYSOPT_DIRECTIVE_NAMES
from fpl26_agent.recipes.physopt_portfolio import ALLOWED_PHYSOPT_OPTION_NAMES
from fpl26_agent.recipes.physopt_timing_constraint import (
    normalize_temporary_setup_wns_target,
)


class LlmIntentDecodeError(ValueError):
    pass


_FORBIDDEN_FIELDS = {
    "action_id",
    "checkpoint",
    "checkpoint_path",
    "generated_tcl",
    "params",
    "physopt_directive",
    "physopt_mode",
    "recipe_params",
    "target_path_group_ids",
    "vivado_path_groups",
    "vivado_tcl",
}

_ROUTE_PRESSURE_KNOBS = {
    "expansion_tiles",
    "max_regions",
    "window_size_tiles",
}

_PHYSOPT_TARGET_MODES = {"global", "most_critical_group", "groups"}
_PHYSOPT_OPTIONS = set(ALLOWED_PHYSOPT_OPTION_NAMES)
_PHYSOPT_DIRECTIVES = set(PHYSOPT_DIRECTIVE_NAMES)


@dataclass(frozen=True)
class ChoosePhysoptIntent:
    target_mode: Literal["global", "most_critical_group", "groups"]
    group_ids: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    temporary_setup_wns_target_ns: float | None = None
    rationale: str = ""
    debug: str = ""
    kind: ClassVar[str] = "choose_physopt"

    def to_json_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "target": {
                "mode": self.target_mode,
                "group_ids": list(self.group_ids),
            },
            "options": list(self.options),
            "rationale": self.rationale,
        }
        if self.temporary_setup_wns_target_ns is not None:
            payload["temporary_setup_wns_target_ns"] = (
                self.temporary_setup_wns_target_ns
            )
        if self.debug:
            payload["debug"] = self.debug
        return payload


@dataclass(frozen=True)
class ChoosePhysoptDirectiveIntent:
    directive: str
    temporary_setup_wns_target_ns: float | None = None
    rationale: str = ""
    debug: str = ""
    kind: ClassVar[str] = "choose_physopt_directive"

    def to_json_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "directive": self.directive,
            "rationale": self.rationale,
        }
        if self.temporary_setup_wns_target_ns is not None:
            payload["temporary_setup_wns_target_ns"] = (
                self.temporary_setup_wns_target_ns
            )
        if self.debug:
            payload["debug"] = self.debug
        return payload


@dataclass(frozen=True)
class RequestMoreFeaturesIntent:
    group_ids: tuple[str, ...]
    include_group_features: bool
    include_route_pressure: bool
    debug: str = ""
    kind: ClassVar[str] = "request_more_features"

    def to_json_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "group_ids": list(self.group_ids),
            "include_group_features": self.include_group_features,
            "include_route_pressure": self.include_route_pressure,
        }
        if self.debug:
            payload["debug"] = self.debug
        return payload


@dataclass(frozen=True)
class RequestRecipeOpportunitiesIntent:
    recipe: Literal["load_split", "detour_move", "hardblock_lut_ff_clone"]
    group_ids: tuple[str, ...]
    settings: Mapping[str, Any] = MappingProxyType({})
    debug: str = ""
    kind: ClassVar[str] = "request_recipe_opportunities"

    def to_json_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "recipe": self.recipe,
            "group_ids": list(self.group_ids),
        }
        if self.settings:
            payload["settings"] = dict(self.settings)
        if self.debug:
            payload["debug"] = self.debug
        return payload


@dataclass(frozen=True)
class ChooseActionIntent:
    action_id: str
    params: Mapping[str, Any]
    rationale: str = ""
    debug: str = ""
    kind: ClassVar[str] = "choose_action"

    def to_json_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "action_id": self.action_id,
            "params": dict(self.params),
            "rationale": self.rationale,
        }
        if self.debug:
            payload["debug"] = self.debug
        return payload


@dataclass(frozen=True)
class StopIntent:
    reason: str = ""
    debug: str = ""
    kind: ClassVar[str] = "stop"

    def to_json_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "reason": self.reason,
        }
        if self.debug:
            payload["debug"] = self.debug
        return payload


LlmIntent: TypeAlias = (
    ChoosePhysoptIntent
    | ChoosePhysoptDirectiveIntent
    | RequestMoreFeaturesIntent
    | RequestRecipeOpportunitiesIntent
    | ChooseActionIntent
    | StopIntent
)


def decode_llm_intent(raw_text: str, *, debug: bool = False) -> LlmIntent:
    if not isinstance(raw_text, str):
        raise LlmIntentDecodeError("raw_text must be a string")
    if not isinstance(debug, bool):
        raise LlmIntentDecodeError("debug must be a boolean")
    text = raw_text.strip()
    if not text:
        raise LlmIntentDecodeError("empty LLM response")
    payload = _parse_json_object(text)
    kind = _required_string(payload, "kind")
    if kind == ChoosePhysoptIntent.kind:
        return _decode_choose_physopt(payload, debug=debug)
    if kind == ChoosePhysoptDirectiveIntent.kind:
        return _decode_choose_physopt_directive(payload, debug=debug)
    if kind == RequestMoreFeaturesIntent.kind:
        return _decode_request_more_features(payload, debug=debug)
    if kind == RequestRecipeOpportunitiesIntent.kind:
        return _decode_request_recipe_opportunities(payload, debug=debug)
    if kind == ChooseActionIntent.kind:
        return _decode_choose_action(payload, debug=debug)
    if kind == StopIntent.kind:
        return _decode_stop(payload, debug=debug)
    raise LlmIntentDecodeError(f"unknown kind: {kind}")


def _parse_json_object(text: str) -> Mapping[str, Any]:
    if text.startswith("```"):
        raise LlmIntentDecodeError("markdown-wrapped JSON is not allowed")
    try:
        payload = json.loads(text, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as exc:
        raise LlmIntentDecodeError(f"invalid JSON: {exc.msg}") from exc
    if not isinstance(payload, Mapping):
        raise LlmIntentDecodeError("LLM response must be one JSON object")
    return payload


def _reject_json_constant(value: str) -> None:
    raise LlmIntentDecodeError(f"non-finite JSON number is not allowed: {value}")


def _decode_choose_physopt(
    payload: Mapping[str, Any],
    *,
    debug: bool,
) -> ChoosePhysoptIntent:
    _reject_forbidden_fields(payload)
    _reject_route_pressure_knobs(payload)
    _reject_unknown_fields(
        payload,
        {
            "kind",
            "target",
            "options",
            "temporary_setup_wns_target_ns",
            "rationale",
        },
        debug=debug,
    )
    raw_target = payload.get("target")
    if raw_target is None:
        target_mode = "global"
        group_ids = ()
    else:
        target = _required_mapping(payload, "target")
        _reject_forbidden_fields(target)
        _reject_route_pressure_knobs(target)
        _reject_unknown_fields(target, {"mode", "group_ids"}, debug=False, prefix="target.")
        target_mode = _required_string(target, "mode")
        if target_mode not in _PHYSOPT_TARGET_MODES:
            raise LlmIntentDecodeError(
                "target.mode must be one of: global, most_critical_group, groups"
            )
        group_ids = _group_ids(target.get("group_ids", ()), field="target.group_ids")
        if target_mode == "groups" and not group_ids:
            raise LlmIntentDecodeError("target.group_ids must not be empty for groups mode")
        if target_mode in {"global", "most_critical_group"} and group_ids:
            raise LlmIntentDecodeError(
                "target.group_ids must be empty for global and most_critical_group modes"
            )
    return ChoosePhysoptIntent(
        target_mode=target_mode,  # type: ignore[arg-type]
        group_ids=group_ids,
        options=_physopt_options(payload.get("options", ())),
        temporary_setup_wns_target_ns=_temporary_setup_wns_target(
            payload.get("temporary_setup_wns_target_ns")
        ),
        rationale=_optional_string(payload, "rationale"),
        debug=_debug_text(payload, debug=debug),
    )


def _decode_choose_physopt_directive(
    payload: Mapping[str, Any],
    *,
    debug: bool,
) -> ChoosePhysoptDirectiveIntent:
    _reject_forbidden_fields(payload)
    _reject_route_pressure_knobs(payload)
    _reject_unknown_fields(
        payload,
        {
            "kind",
            "directive",
            "temporary_setup_wns_target_ns",
            "rationale",
        },
        debug=debug,
    )
    directive = _required_string(payload, "directive")
    if directive not in _PHYSOPT_DIRECTIVES:
        raise LlmIntentDecodeError(f"invalid directive: {directive}")
    return ChoosePhysoptDirectiveIntent(
        directive=directive,
        temporary_setup_wns_target_ns=_temporary_setup_wns_target(
            payload.get("temporary_setup_wns_target_ns")
        ),
        rationale=_optional_string(payload, "rationale"),
        debug=_debug_text(payload, debug=debug),
    )


def _decode_request_more_features(
    payload: Mapping[str, Any],
    *,
    debug: bool,
) -> RequestMoreFeaturesIntent:
    _reject_forbidden_fields(payload)
    _reject_route_pressure_knobs(payload)
    _reject_unknown_fields(
        payload,
        {
            "kind",
            "group_ids",
            "include_group_features",
            "include_route_pressure",
        },
        debug=debug,
    )
    include_group_features = _required_bool(payload, "include_group_features")
    include_route_pressure = _required_bool(payload, "include_route_pressure")
    if not include_group_features and not include_route_pressure:
        raise LlmIntentDecodeError(
            "at least one include flag must be true for request_more_features"
        )
    group_ids = _group_ids(payload.get("group_ids"), field="group_ids")
    if not group_ids:
        raise LlmIntentDecodeError("group_ids must not be empty")
    return RequestMoreFeaturesIntent(
        group_ids=group_ids,
        include_group_features=include_group_features,
        include_route_pressure=include_route_pressure,
        debug=_debug_text(payload, debug=debug),
    )


def _decode_request_recipe_opportunities(
    payload: Mapping[str, Any],
    *,
    debug: bool,
) -> RequestRecipeOpportunitiesIntent:
    _reject_unknown_fields(
        payload,
        {"kind", "recipe", "group_ids", "settings"},
        debug=debug,
    )
    recipe = _required_string(payload, "recipe")
    if recipe not in {"load_split", "detour_move", "hardblock_lut_ff_clone"}:
        raise LlmIntentDecodeError(
            "recipe must be one of: load_split, detour_move, hardblock_lut_ff_clone"
        )
    settings = payload.get("settings", {})
    if not isinstance(settings, Mapping):
        raise LlmIntentDecodeError("settings must be an object when provided")
    return RequestRecipeOpportunitiesIntent(
        recipe=recipe,  # type: ignore[arg-type]
        group_ids=_group_ids(payload.get("group_ids", ()), field="group_ids"),
        settings=dict(settings),
        debug=_debug_text(payload, debug=debug),
    )


def _decode_choose_action(
    payload: Mapping[str, Any],
    *,
    debug: bool,
) -> ChooseActionIntent:
    _reject_unknown_fields(
        payload,
        {"kind", "action_id", "params", "rationale"},
        debug=debug,
    )
    params = payload.get("params")
    if not isinstance(params, Mapping):
        raise LlmIntentDecodeError("params must be an object")
    return ChooseActionIntent(
        action_id=_required_string(payload, "action_id"),
        params=dict(params),
        rationale=_optional_string(payload, "rationale"),
        debug=_debug_text(payload, debug=debug),
    )


def _decode_stop(payload: Mapping[str, Any], *, debug: bool) -> StopIntent:
    _reject_forbidden_fields(payload)
    _reject_route_pressure_knobs(payload)
    _reject_unknown_fields(payload, {"kind", "reason"}, debug=debug)
    return StopIntent(
        reason=_optional_string(payload, "reason"),
        debug=_debug_text(payload, debug=debug),
    )


def _reject_unknown_fields(
    payload: Mapping[str, Any],
    allowed: set[str],
    *,
    debug: bool,
    prefix: str = "",
) -> None:
    allowed_fields = set(allowed)
    if debug:
        allowed_fields.add("debug")
    unknown = sorted(str(key) for key in payload if key not in allowed_fields)
    if unknown:
        raise LlmIntentDecodeError(
            "unknown field(s): " + ", ".join(prefix + key for key in unknown)
        )


def _reject_forbidden_fields(payload: Mapping[str, Any]) -> None:
    forbidden = sorted(str(key) for key in payload if key in _FORBIDDEN_FIELDS)
    if forbidden:
        raise LlmIntentDecodeError("forbidden field(s): " + ", ".join(forbidden))


def _reject_route_pressure_knobs(payload: Mapping[str, Any]) -> None:
    forbidden = sorted(str(key) for key in payload if key in _ROUTE_PRESSURE_KNOBS)
    if forbidden:
        raise LlmIntentDecodeError(
            "route-pressure knob field(s) are not allowed: " + ", ".join(forbidden)
        )


def _required_mapping(payload: Mapping[str, Any], field: str) -> Mapping[str, Any]:
    value = payload.get(field)
    if not isinstance(value, Mapping):
        raise LlmIntentDecodeError(f"{field} must be an object")
    return value


def _required_string(payload: Mapping[str, Any], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise LlmIntentDecodeError(f"{field} must be a non-empty string")
    return value.strip()


def _optional_string(payload: Mapping[str, Any], field: str) -> str:
    value = payload.get(field, "")
    if value is None:
        return ""
    if not isinstance(value, str):
        raise LlmIntentDecodeError(f"{field} must be a string")
    return value.strip()


def _debug_text(payload: Mapping[str, Any], *, debug: bool) -> str:
    if "debug" not in payload:
        return ""
    if not debug:
        raise LlmIntentDecodeError("unknown field(s): debug")
    value = payload["debug"]
    if not isinstance(value, str):
        raise LlmIntentDecodeError("debug must be a string")
    return value.strip()


def _required_bool(payload: Mapping[str, Any], field: str) -> bool:
    value = payload.get(field)
    if not isinstance(value, bool):
        raise LlmIntentDecodeError(f"{field} must be a boolean")
    return value


def _group_ids(value: object, *, field: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise LlmIntentDecodeError(f"{field} must be a list of group IDs")
    result: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise LlmIntentDecodeError(f"{field}[{index}] must be a non-empty string")
        group_id = item.strip()
        if group_id in seen:
            raise LlmIntentDecodeError(f"{field} contains duplicate group ID {group_id}")
        result.append(group_id)
        seen.add(group_id)
    return tuple(result)


def _physopt_options(value: object) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise LlmIntentDecodeError("options must be a list")
    result: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise LlmIntentDecodeError(f"options[{index}] must be a non-empty string")
        option = item.strip()
        if option in seen:
            raise LlmIntentDecodeError(f"options contains duplicate option {option}")
        if option not in _PHYSOPT_OPTIONS:
            raise LlmIntentDecodeError(f"invalid physopt option: {option}")
        result.append(option)
        seen.add(option)
    return tuple(result)


def _temporary_setup_wns_target(value: object) -> float | None:
    try:
        return normalize_temporary_setup_wns_target(value)
    except ValueError as exc:
        raise LlmIntentDecodeError("invalid temporary_setup_wns_target_ns") from exc
