from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fpl26_agent.recipes.physopt_directive import PHYSOPT_DIRECTIVE_NAMES
from fpl26_agent.recipes.physopt_portfolio import ALLOWED_PHYSOPT_OPTION_NAMES
from fpl26_agent.recipes.physopt_timing_constraint import (
    DEFAULT_POSITIVE_WNS_TEMPORARY_TARGET_NS,
    TEMPORARY_SETUP_WNS_TARGET_MAX_NS,
    TEMPORARY_SETUP_WNS_TARGET_MIN_NS,
    TEMPORARY_SETUP_WNS_TARGET_SOURCE_AUTO_POSITIVE_WNS_DEFAULT,
    TEMPORARY_SETUP_WNS_TARGET_SOURCE_NONE,
    TEMPORARY_SETUP_WNS_TARGET_SOURCE_REQUESTED,
)


LLM_PROMPT_SCHEMA_VERSION = "llm_physopt_prompt_v1"


@dataclass(frozen=True)
class LlmPromptContext:
    iteration_index: int
    remaining_seconds: float | None
    is_last_no_promotion_attempt: bool = False
    no_promotion_attempt_limit: int | None = None
    attempts_since_last_promotion: int | None = None
    global_features: Mapping[str, Any] | None = None
    available_group_ids: tuple[str, ...] = ()
    most_critical_group_features: Mapping[str, Any] | None = None
    most_critical_route_pressure: Mapping[str, Any] | None = None
    overlap_summary_with_group_context: Mapping[str, Any] | None = None
    previous_attempts: tuple[Mapping[str, Any], ...] = ()
    extra_feature_responses: tuple[Mapping[str, Any], ...] = ()
    feature_request_round_index: int = 0
    debug: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.iteration_index, int) or isinstance(
            self.iteration_index,
            bool,
        ):
            raise ValueError("iteration_index must be an integer")
        if self.remaining_seconds is not None:
            if isinstance(self.remaining_seconds, bool) or not isinstance(
                self.remaining_seconds,
                int | float,
            ):
                raise ValueError("remaining_seconds must be a number when provided")
            if not math.isfinite(float(self.remaining_seconds)):
                raise ValueError("remaining_seconds must be finite when provided")
        if not isinstance(self.is_last_no_promotion_attempt, bool):
            raise ValueError("is_last_no_promotion_attempt must be a boolean")
        if not isinstance(self.debug, bool):
            raise ValueError("debug must be a boolean")
        object.__setattr__(
            self,
            "available_group_ids",
            _string_tuple(self.available_group_ids, "available_group_ids"),
        )
        object.__setattr__(
            self,
            "previous_attempts",
            _mapping_tuple(self.previous_attempts, "previous_attempts"),
        )
        object.__setattr__(
            self,
            "extra_feature_responses",
            _mapping_tuple(self.extra_feature_responses, "extra_feature_responses"),
        )


def render_llm_prompt(context: LlmPromptContext) -> str:
    if not isinstance(context, LlmPromptContext):
        raise ValueError("context must be an LlmPromptContext")
    sections = [
        _section("1. Goal", _goal_text()),
        _section("2. Time Budget", _time_budget_text(context)),
        _section(
            "3. Global Features",
            _json_section(
                _sanitize_prompt_payload(context.global_features),
                "This payload includes implementation state, clocking, setup/hold timing, design size, and utilization. Fractions are unit fractions, not percentages.",
            ),
        ),
        _section(
            "4. Previous Attempts",
            _json_block({"previous_attempts": _previous_attempts(context.previous_attempts)}),
        ),
        _section("5. Available Path Groups", _available_path_groups_text(context)),
        _section(
            "6. Most Critical Group Features",
            _json_block(_sanitize_prompt_payload(context.most_critical_group_features)),
        ),
        _section(
            "7. Local route pressure utilization",
            _json_block(_sanitize_prompt_payload(context.most_critical_route_pressure)),
        ),
        _section("8. Overlap Summary", _overlap_text(context)),
        _section("9. Legal Actions", _legal_actions_text()),
        _section("10. Temporary WNS Target", _temporary_wns_text()),
        _section("11. Extra Data Requests", _extra_data_request_text()),
    ]
    if context.extra_feature_responses:
        sections.append(
            _section(
                "12. Feature-Request Follow-Up Responses",
                _json_block(
                    {
                        "extra_feature_responses": [
                            _sanitize_prompt_payload(item)
                            for item in context.extra_feature_responses
                        ],
                    }
                ),
            )
        )
    sections.append(_section("13. Response Schema", _response_schema_text(context.debug)))
    return "\n\n".join(sections).strip() + "\n"


def available_group_ids_from_group_index(payload: Mapping[str, Any]) -> tuple[str, ...]:
    if not isinstance(payload, Mapping):
        raise ValueError("payload must be a mapping")
    groups = payload.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        return ()

    sortable: list[tuple[float, int, str]] = []
    ordered: list[tuple[int, str]] = []
    saw_rank = False
    for index, item in enumerate(groups):
        if not isinstance(item, Mapping):
            continue
        group_id = _first_group_id(item)
        if group_id is None:
            continue
        rank = item.get("criticality_rank")
        if _is_number(rank):
            sortable.append((float(rank), index, group_id))
            saw_rank = True
        else:
            ordered.append((index, group_id))
    if saw_rank:
        ranked_ids = [group_id for _, _, group_id in sorted(sortable)]
        unranked_ids = [group_id for _, group_id in ordered]
        return tuple(ranked_ids + unranked_ids)
    return tuple(group_id for _, group_id in ordered)


def format_json_block(payload: Mapping[str, Any] | Sequence[Any] | None) -> str:
    return _json_block(payload)


def _goal_text() -> str:
    return "\n".join(
        (
            "Optimize contest-clock Fmax of the current already placed and routed design by choosing one bounded physopt recipe. If Fmax does not improve, the candidate is rejected and rolled back. Prefer scopes that include the most critical path group unless there is a clear reason not to. Hints are suggestions; use your judgment.",
            "",
            "Improve contest-clock Fmax as much as possible over iterative accepted candidates. The goal is not merely to meet timing constraints, and timing-clean designs may still be worth optimizing with a temporary negative target. The contest clock, not generic overall WNS, is the score target.",
        )
    )


def _time_budget_text(context: LlmPromptContext) -> str:
    lines = [f"Total time left: {_format_remaining_seconds(context.remaining_seconds)}"]
    if context.is_last_no_promotion_attempt:
        attempts = context.attempts_since_last_promotion
        if attempts is None and context.no_promotion_attempt_limit is not None:
            attempts = max(0, context.no_promotion_attempt_limit - 1)
        attempts_text = "the previous allowed" if attempts is None else str(attempts)
        lines.extend(
            (
                "",
                f"No promoted Fmax improvement in the last {attempts_text} executed attempts. If the next candidate does not improve Fmax, this run stops. Consider broader or polishing actions if they fit the evidence.",
                "Feature requests do not count as executed attempts.",
            )
        )
    return "\n".join(lines)


def _json_section(payload: Any, intro: str) -> str:
    return intro + "\n\n" + _json_block(payload)


def _available_path_groups_text(context: LlmPromptContext) -> str:
    group_text = " ".join(context.available_group_ids) if context.available_group_ids else "none"
    return "\n".join(
        (
            f"Available path groups sorted by criticality: {group_text}",
            "",
            "Path groups are generated from the top failing setup paths that share routed resources. They are current-iteration IDs only and may change after the design changes. These IDs are the only path groups you may name.",
        )
    )


def _overlap_text(context: LlmPromptContext) -> str:
    return "\n".join(
        (
            "Overlap below compares the most critical group with other critical groups. High route overlap suggests groups may benefit from being optimized together.",
            "",
            "For candidate groups only, the payload may include candidate_group_wns_ns and candidate_group_path_count.",
            "",
            _json_block(_sanitize_prompt_payload(context.overlap_summary_with_group_context)),
        )
    )


def _legal_actions_text() -> str:
    option_lines = _described_lines(ALLOWED_PHYSOPT_OPTION_NAMES, _OPTION_DESCRIPTIONS)
    directive_lines = _described_lines(PHYSOPT_DIRECTIVE_NAMES, _DIRECTIVE_DESCRIPTIONS)
    return "\n".join(
        (
            "choose_physopt runs phys_opt_design with zero or more option switches. Target may be global, most_critical_group, or explicit available groups. If target is global, Vivado operates on current negative-slack paths globally. If options is empty, this is plain phys_opt_design.",
            "",
            "Options:",
            *option_lines,
            "",
            "choose_physopt_directive runs global phys_opt_design -directive <Directive>. No path groups or option switches are allowed with directives.",
            "",
            "Directives:",
            *directive_lines,
        )
    )


def _temporary_wns_text() -> str:
    return "\n".join(
        (
            "temporary_setup_wns_target_ns is optional and per-action only. It temporarily changes the contest-clock setup target around phys_opt_design, then restores the original clock constraint before after-timing is recorded. Global and local before/after metrics remain in the original absolute WNS/Fmax sense.",
            "",
            f"Physopt usually works on negative-slack paths. If all current setup WNS is positive and you omit temporary_setup_wns_target_ns, this project currently defaults the effective temporary target to {DEFAULT_POSITIVE_WNS_TEMPORARY_TARGET_NS:g} ns. Provenance records whether the target was {TEMPORARY_SETUP_WNS_TARGET_SOURCE_REQUESTED}, {TEMPORARY_SETUP_WNS_TARGET_SOURCE_AUTO_POSITIVE_WNS_DEFAULT}, or {TEMPORARY_SETUP_WNS_TARGET_SOURCE_NONE}.",
            "",
            "Good temporary target values are design-state dependent. Wide/global actions often use looser targets to limit runtime. Small scoped groups may afford a tighter target. Global or aggressive actions can be cheap and high-QoR on small designs, but expensive on large designs. Use previous runtime and QoR results.",
        )
    )


def _extra_data_request_text() -> str:
    schema = {
        "kind": "request_more_features",
        "group_ids": ["PG_AUTO_1", "PG_AUTO_2"],
        "include_group_features": True,
        "include_route_pressure": True,
    }
    return "\n".join(
        (
            "You may request extra group features and/or route pressure for one or more available groups before choosing an action. Only request extra data if it will likely improve the decision. Prefer no extra request.",
            "",
            "Extra feature request schema:",
            _json_block(schema),
        )
    )


def _response_schema_text(debug: bool) -> str:
    parts = [
        "Return exactly one JSON object matching one schema. No markdown. No prose. Anything else is rejected.",
        "",
        "Scoped physopt:",
        _json_block(
            {
                "kind": "choose_physopt",
                "target": {
                    "mode": "groups",
                    "group_ids": ["PG_AUTO_0"],
                },
                "options": ["routing_opt", "placement_opt"],
                "temporary_setup_wns_target_ns": -0.5,
                "rationale": "Improve the current worst routed group with routing and placement cleanup.",
            }
        ),
        "Rules:",
        f"target.mode is one of global, most_critical_group, groups.\nFor groups, group_ids must be a non-empty list from the available group line.\nFor global and most_critical_group, group_ids must be omitted or empty.\noptions may be empty.\ntemporary_setup_wns_target_ns is optional and must be in [{TEMPORARY_SETUP_WNS_TARGET_MIN_NS:g}, {TEMPORARY_SETUP_WNS_TARGET_MAX_NS:g}].",
        "",
        "Directive physopt:",
        _json_block(
            {
                "kind": "choose_physopt_directive",
                "directive": "Explore",
                "temporary_setup_wns_target_ns": -0.5,
                "rationale": "Try a global Explore directive because previous scoped attempts did not improve Fmax.",
            }
        ),
        "Rules:",
        "Directives are case-sensitive.\nDirective requests have no target, no group_ids, and no options.",
        "",
        "Extra features:",
        _json_block(
            {
                "kind": "request_more_features",
                "group_ids": ["PG_AUTO_1", "PG_AUTO_2"],
                "include_group_features": True,
                "include_route_pressure": True,
            }
        ),
        "Rules:",
        "Only available group IDs may be requested.\nAt least one include flag should be true.",
        "",
        "Stop:",
        _json_block(
            {
                "kind": "stop",
                "reason": "No promising action remains within the time budget.",
            }
        ),
    ]
    if debug:
        parts.extend(
            (
                "",
                "Debug mode is active. Use the optional debug field for short thoughts about unclear field meanings, missing information that would materially help, suspected bad assumptions in the prompt, rejected alternative actions, or planner-boundary actions/data that would be useful but are unavailable. If everything is clear, set debug to an empty string.",
                "",
                "Every response object may include:",
                _json_block(
                    {
                        "debug": "free-form comments about unclear fields, missing information, or useful future actions"
                    }
                ),
                "The debug field belongs in LLM trace artifacts only and must not become action params.",
            )
        )
    return "\n".join(parts)


def _previous_attempts(attempts: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for attempt in attempts:
        sanitized = _sanitize_previous_attempt(attempt)
        if sanitized:
            result.append(sanitized)
    return result


def _sanitize_previous_attempt(attempt: Mapping[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, value in attempt.items():
        if key in _DROP_PREVIOUS_ATTEMPT_KEYS:
            continue
        if key == "temporary_setup_wns_target_effective_ns" and value is None:
            continue
        if key == "rejection_reason" and not value:
            continue
        sanitized[str(key)] = _sanitize_prompt_payload(
            value,
            preserve_params=True,
            drop_path_count=True,
        )
    return sanitized


def _sanitize_prompt_payload(
    value: Any,
    *,
    preserve_params: bool = False,
    drop_path_count: bool = False,
) -> Any:
    if value is None:
        return None
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            text_key = str(key)
            if text_key in _DROP_PROMPT_PAYLOAD_KEYS:
                continue
            if text_key == "params" and not preserve_params:
                continue
            if drop_path_count and text_key == "path_count":
                continue
            result[text_key] = _sanitize_prompt_payload(
                item,
                preserve_params=preserve_params,
                drop_path_count=drop_path_count,
            )
        return result
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [
            _sanitize_prompt_payload(
                item,
                preserve_params=preserve_params,
                drop_path_count=drop_path_count,
            )
            for item in value
        ]
    return value


def _section(title: str, body: str) -> str:
    return f"## {title}\n\n{body.strip()}"


def _json_block(payload: Any) -> str:
    try:
        return json.dumps(
            payload,
            indent=2,
            sort_keys=True,
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("payload is not JSON serializable") from exc


def _format_remaining_seconds(value: float | None) -> str:
    if value is None:
        return "unknown"
    seconds = max(0, int(round(float(value))))
    minutes, remainder = divmod(seconds, 60)
    if minutes:
        return f"{minutes}:{remainder:02d}"
    return f"{seconds}s"


def _first_group_id(payload: Mapping[str, Any]) -> str | None:
    for key in ("candidate_group_id", "group_id", "id"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _is_number(value: object) -> bool:
    return not isinstance(value, bool) and isinstance(value, int | float) and math.isfinite(float(value))


def _string_tuple(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be a sequence of strings")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{field}[{index}] must be a non-empty string")
        result.append(item.strip())
    return tuple(result)


def _mapping_tuple(value: object, field: str) -> tuple[Mapping[str, Any], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be a sequence of mappings")
    result: list[Mapping[str, Any]] = []
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            raise ValueError(f"{field}[{index}] must be a mapping")
        result.append(item)
    return tuple(result)


def _described_lines(names: Sequence[str], descriptions: Mapping[str, str]) -> list[str]:
    missing = [name for name in names if name not in descriptions]
    if missing:
        raise ValueError("missing prompt descriptions for: " + ", ".join(missing))
    return [f"{name}: {descriptions[name]}" for name in names]


_OPTION_DESCRIPTIONS = {
    "routing_opt": "routing-focused physical cleanup",
    "critical_pin_opt": "critical pin placement/rewire",
    "hold_fix": "setup run with hold repair",
    "aggressive_hold_fix": "stronger hold repair",
    "clock_opt": "clocking-aware physical cleanup",
    "restruct_opt": "physical restructuring",
    "placement_opt": "placement-focused physical cleanup",
    "critical_cell_opt": "critical cell optimization",
}

_DIRECTIVE_DESCRIPTIONS = {
    "Default": "default directive behavior",
    "Explore": "broader optimization exploration",
    "AggressiveExplore": "stronger broader exploration",
    "ExploreWithHoldFix": "exploration plus hold repair",
    "ExploreWithAggressiveHoldFix": "exploration plus stronger hold repair",
    "AddRetime": "includes retiming-oriented optimization",
    "AlternateFlowWithRetiming": "alternate retiming flow",
    "AlternateReplication": "alternate replication strategy",
    "AggressiveFanoutOpt": "stronger fanout optimization",
    "RuntimeOptimized": "faster lower-effort directive",
}

_DROP_PROMPT_PAYLOAD_KEYS = {
    "cache_status",
    "checkpoint",
    "checkpoint_path",
    "debug",
    "errors",
    "evidence_refs",
    "generated_tcl",
    "generated_tcl_text",
    "ok",
    "planned_action",
    "raw_tcl",
    "recipe_params",
    "request_kind",
    "schema_version",
    "target_path_group_ids",
    "vivado_path_groups",
    "vivado_tcl",
}

_DROP_PREVIOUS_ATTEMPT_KEYS = {
    "candidate_id",
    "outcome",
    "path_count",
    "target_source",
    "temporary_setup_wns_target_source",
}
