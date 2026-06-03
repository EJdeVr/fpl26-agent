from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fpl26_agent.planner_boundary.feature_gateway import FeatureProviderProtocol
from fpl26_agent.planner_boundary.requests import BoundaryPhysoptRequest, PhysoptTarget
from fpl26_agent.recipes.physopt_portfolio import ALLOWED_PHYSOPT_OPTION_NAMES
from fpl26_agent.recipes.physopt_timing_constraint import (
    TEMPORARY_SETUP_WNS_TARGET_PARAM,
)


@dataclass(frozen=True)
class BoundaryActionValidationError(ValueError):
    code: str
    message: str
    field: str | None = None

    def __str__(self) -> str:
        return self.message


def translate_physopt_request(
    *,
    request: BoundaryPhysoptRequest,
    feature_provider: FeatureProviderProtocol,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "physopt_options": list(_validate_option_names(request.options)),
    }
    target_params = translate_physopt_target(
        target=request.target,
        feature_provider=feature_provider,
    )
    params.update(target_params)
    if request.temporary_setup_wns_target_ns is not None:
        params[TEMPORARY_SETUP_WNS_TARGET_PARAM] = (
            request.temporary_setup_wns_target_ns
        )
    return params


def translate_physopt_target(
    *,
    target: PhysoptTarget,
    feature_provider: FeatureProviderProtocol,
) -> dict[str, Any]:
    if target.mode == "global":
        return {}
    if target.mode == "groups":
        _validate_group_ids(
            feature_provider=feature_provider,
            group_ids=target.group_ids,
            field="target.group_ids",
        )
        return {"target_path_group_ids": list(target.group_ids)}
    if target.mode == "most_critical_group":
        group_id = _most_critical_group_id(feature_provider)
        _validate_group_ids(
            feature_provider=feature_provider,
            group_ids=(group_id,),
            field="target.mode",
        )
        return {"target_path_group_ids": [group_id]}
    raise BoundaryActionValidationError(
        code="invalid_target_mode",
        message=f"unsupported physopt target mode {target.mode!r}",
        field="target.mode",
    )


def _validate_option_names(options: Sequence[str]) -> tuple[str, ...]:
    result: list[str] = []
    allowed = set(ALLOWED_PHYSOPT_OPTION_NAMES)
    for option in options:
        if option not in allowed:
            raise BoundaryActionValidationError(
                code="invalid_physopt_option",
                message=f"unsupported physopt option {option!r}",
                field="options",
            )
        if option in result:
            raise BoundaryActionValidationError(
                code="duplicate_physopt_option",
                message=f"duplicate physopt option {option!r}",
                field="options",
            )
        result.append(option)
    return tuple(result)


def _validate_group_ids(
    *,
    feature_provider: FeatureProviderProtocol,
    group_ids: Sequence[str],
    field: str,
) -> None:
    known = _known_group_ids(feature_provider)
    unknown = [group_id for group_id in group_ids if group_id not in known]
    if unknown:
        raise BoundaryActionValidationError(
            code="unknown_group_id",
            message="unknown candidate group id(s): " + ", ".join(unknown),
            field=field,
        )


def _known_group_ids(feature_provider: FeatureProviderProtocol) -> set[str]:
    index = feature_provider.get_group_index()
    groups = index.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        return set()
    result: set[str] = set()
    for group in groups:
        if not isinstance(group, Mapping):
            continue
        group_id = _first_string(
            group,
            ("candidate_group_id", "group_id", "id"),
        )
        if group_id is not None:
            result.add(group_id)
    return result


def _most_critical_group_id(feature_provider: FeatureProviderProtocol) -> str:
    view = feature_provider.get_most_critical_group_features()
    if view is None:
        raise BoundaryActionValidationError(
            code="missing_most_critical_group",
            message="most_critical_group target requested but no current group exists",
            field="target.mode",
        )
    if not isinstance(view, Mapping):
        raise BoundaryActionValidationError(
            code="invalid_most_critical_group",
            message="most-critical group view is not a mapping",
            field="target.mode",
        )
    group_id = _first_string(view, ("candidate_group_id", "group_id", "id"))
    if group_id is None:
        group = view.get("group")
        if isinstance(group, Mapping):
            group_id = _first_string(group, ("candidate_group_id", "group_id", "id"))
    if group_id is None:
        raise BoundaryActionValidationError(
            code="missing_most_critical_group",
            message="most-critical group view does not contain a candidate group id",
            field="target.mode",
        )
    return group_id


def _first_string(payload: Mapping[str, Any], names: Sequence[str]) -> str | None:
    for name in names:
        value = payload.get(name)
        if isinstance(value, str) and value:
            return value
    return None
