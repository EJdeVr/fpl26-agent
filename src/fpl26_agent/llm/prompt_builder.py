from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.llm.prompt_payload import (
    LLM_PROMPT_SCHEMA_VERSION,
    available_group_ids_from_group_index,
    format_json_block,
    json_block,
    sanitize_prompt_payload,
)

PROMPT_MODE_FULL = "full"
PROMPT_MODE_NO_TEMP_NO_PATH_CHOOSE = "no_temp_no_path_choose"
PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP = "directive_only_no_temp"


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
    enable_temporary_setup_wns_target: bool = True
    enable_path_group_targeting: bool = True
    enable_choose_physopt: bool = True
    prompt_history: tuple[Mapping[str, Any], ...] = ()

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
        if not isinstance(self.enable_temporary_setup_wns_target, bool):
            raise ValueError("enable_temporary_setup_wns_target must be a boolean")
        if not isinstance(self.enable_path_group_targeting, bool):
            raise ValueError("enable_path_group_targeting must be a boolean")
        if not isinstance(self.enable_choose_physopt, bool):
            raise ValueError("enable_choose_physopt must be a boolean")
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
        object.__setattr__(
            self,
            "prompt_history",
            _mapping_tuple(self.prompt_history, "prompt_history"),
        )


def render_llm_prompt(context: LlmPromptContext) -> str:
    if not isinstance(context, LlmPromptContext):
        raise ValueError("context must be an LlmPromptContext")
    mode = _prompt_mode(context)
    sections: list[str] = []

    def add_section(title: str, body: str) -> None:
        clean = body.strip()
        if clean:
            sections.append(_section(title, clean))

    add_section("Goal", _template(mode, "goal.txt"))
    add_section(
        "Global Features",
        _json_section(
            _global_features_payload(context.global_features),
            _template(mode, "global_features.txt"),
        ),
    )
    if mode == PROMPT_MODE_FULL:
        add_section(
            "Path Group Explanation",
            _group_template(mode, "path_group_explanation.txt", context),
        )
    else:
        add_section(
            "Current Path Groups",
            _group_template(mode, "current_path_groups.txt", context),
        )
    add_section("Legal Actions", _template(mode, "legal_actions.txt"))
    if mode == PROMPT_MODE_FULL:
        add_section(
            "Temporary WNS Targets",
            _template(mode, "temporary_wns_targets.txt"),
        )
    add_section("Custom Recipe Actions", _template(mode, "custom_actions.txt"))
    add_section("Recipe Opportunity Menus", _template(mode, "recipe_opportunity_menus.txt"))
    add_section("Extra Data Requests", _template(mode, "extra_data_requests.txt"))
    add_section("Response Schema", _template(mode, "response_schema.txt"))
    add_section("Iteration History", _iteration_history_text(context))
    return "\n\n".join(sections).strip() + "\n"


def build_prompt_history_entry(
    context: LlmPromptContext,
    conversation_messages: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    if not isinstance(context, LlmPromptContext):
        raise ValueError("context must be an LlmPromptContext")
    return {
        "iteration_index": context.iteration_index,
        "most_critical_group_features": _sanitize_prompt_payload(
            context.most_critical_group_features
        ),
        "most_critical_route_pressure": _sanitize_prompt_payload(
            context.most_critical_route_pressure
        ),
        "overlap_summary_with_group_context": _sanitize_prompt_payload(
            context.overlap_summary_with_group_context
        ),
        "events": _history_events(conversation_messages),
    }


def _iteration_history_text(context: LlmPromptContext) -> str:
    entries = [
        _sanitize_history_entry(entry)
        for entry in context.prompt_history
        if isinstance(entry, Mapping)
    ]
    current_entry = build_prompt_history_entry(context, ())
    reuse_note = _current_feature_snapshot_reuse_note(
        entries,
        current_entry.get("iteration_index"),
    )
    if reuse_note is not None:
        current_entry = dict(current_entry)
        current_entry["feature_snapshot_reuse_note"] = reuse_note
        current_entry["most_critical_group_features"] = None
        current_entry["most_critical_route_pressure"] = None
        current_entry["overlap_summary_with_group_context"] = None
    if not any(
        entry.get("iteration_index") == current_entry["iteration_index"]
        for entry in entries
    ):
        entries.append(current_entry)
    if not entries:
        return "No iteration history is available yet."
    parts: list[str] = []
    for entry in entries:
        iteration = _iteration_label(entry.get("iteration_index"))
        parts.extend((f"### Iteration {iteration}", ""))
        reuse_note = entry.get("feature_snapshot_reuse_note")
        if isinstance(reuse_note, str) and reuse_note.strip():
            parts.extend(
                (
                    f"#### Feature Snapshot Reuse of iter {iteration}",
                    "",
                    reuse_note.strip(),
                )
            )
        else:
            parts.extend(
                (
                    f"#### Most Critical Group Features of iter {iteration}",
                    "",
                    _json_block(entry.get("most_critical_group_features")),
                    "",
                    f"#### Local Route Pressure of iter {iteration}",
                    "",
                    _json_block(entry.get("most_critical_route_pressure")),
                    "",
                    f"#### Overlap Summary of iter {iteration}",
                    "",
                    _json_block(entry.get("overlap_summary_with_group_context")),
                )
            )
        events = _events_from_entry(entry)
        for index, event in enumerate(events):
            next_event = events[index + 1] if index + 1 < len(events) else None
            label = _event_label(event, iteration, next_event=next_event)
            content = str(event.get("content") or "").rstrip()
            if not content:
                continue
            parts.extend(("", f"#### {label}", "", content))
        action_result = _controller_action_result(entry)
        if action_result:
            parts.extend(
                (
                    "",
                    f"#### Controller Action Result of iter {iteration}",
                    "",
                    _controller_action_result_block(action_result),
                )
            )
        parts.append("")
    return "\n".join(parts).strip()


def _history_events(
    conversation_messages: Sequence[Mapping[str, Any]],
) -> list[dict[str, str]]:
    if not isinstance(conversation_messages, Sequence) or isinstance(
        conversation_messages,
        (str, bytes, bytearray),
    ):
        return []
    result: list[dict[str, str]] = []
    for index, message in enumerate(conversation_messages):
        if index == 0:
            continue
        if not isinstance(message, Mapping):
            continue
        role = message.get("role")
        kind = message.get("kind")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        if _is_transient_recipe_opportunity_history_event(role, kind, content):
            continue
        result.append(
            {
                "role": role if isinstance(role, str) else "",
                "kind": kind if isinstance(kind, str) else "",
                "content": content.rstrip(),
            }
        )
    return result


def _is_transient_recipe_opportunity_history_event(
    role: object,
    kind: object,
    content: str,
) -> bool:
    """Recipe menus are useful in-chat evidence, not cross-iteration history."""
    if role == "assistant":
        return _response_kind(content) == "request_recipe_opportunities"
    if role == "controller" and kind == "feature_result":
        return "fresh_recipe_opportunity_response" in content
    return False


def _event_label(
    event: Mapping[str, Any],
    iteration: str,
    *,
    next_event: Mapping[str, Any] | None = None,
) -> str:
    role = str(event.get("role") or "")
    kind = str(event.get("kind") or "")
    content = str(event.get("content") or "")
    if role == "controller":
        if kind.startswith("feature_result"):
            return f"Response of Extra Requested Data of iter {iteration}"
        if kind == "feature_request_budget_exhausted":
            return f"Feature Request Budget Message of iter {iteration}"
        if kind == "feature_request_error":
            return f"Feature Request Error Message of iter {iteration}"
        if kind == "decode_correction":
            return f"Error Message Explaining What Is Wrong for iter {iteration}"
        if kind == "action_validation_error":
            return f"Action Validation Error Message of iter {iteration}"
        return f"Controller Message of iter {iteration}"
    if role == "assistant":
        next_role = "" if next_event is None else str(next_event.get("role") or "")
        next_kind = "" if next_event is None else str(next_event.get("kind") or "")
        if next_role == "controller" and next_kind == "decode_correction":
            return f"Wrong Response Schema of iter {iteration}"
        if next_role == "controller" and next_kind == "action_validation_error":
            return f"Wrong Action Response of iter {iteration}"
        response_kind = _response_kind(content)
        if response_kind == "request_more_features":
            return f"Extra Data Request of iter {iteration}"
        return f"Action Response of iter {iteration}"
    return f"Conversation Message of iter {iteration}"


def render_conversation_prompt(messages: Sequence[Mapping[str, Any]]) -> str:
    if not messages:
        return ""
    parts = [
        "This is a continuing planner conversation for one control-loop iteration.",
        "Use the original prompt and all later assistant/controller messages as one chat context.",
        "Return exactly one JSON object for the next assistant response. No markdown. No prose.",
    ]
    for index, message in enumerate(messages):
        if not isinstance(message, Mapping):
            continue
        role = str(message.get("role") or "")
        kind = str(message.get("kind") or "")
        content = str(message.get("content") or "").rstrip()
        if not content:
            continue
        if index == 0 and role == "user" and kind == "initial_prompt":
            title = "Original Prompt"
        else:
            next_message = None
            if index + 1 < len(messages):
                candidate = messages[index + 1]
                if isinstance(candidate, Mapping):
                    next_message = candidate
            title = _event_label(message, "current", next_event=next_message)
        parts.extend(("", f"## {title}", "", content))
    return "\n".join(parts).strip() + "\n"


def _response_kind(content: str) -> str | None:
    try:
        payload = json.loads(content.strip())
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, Mapping):
        return None
    value = payload.get("kind")
    return value if isinstance(value, str) else None


def _prompt_mode(context: LlmPromptContext) -> str:
    if not context.enable_choose_physopt:
        return PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP
    if context.enable_temporary_setup_wns_target and context.enable_path_group_targeting:
        return PROMPT_MODE_FULL
    return PROMPT_MODE_NO_TEMP_NO_PATH_CHOOSE


def _template(mode: str, filename: str) -> str:
    path = _template_root() / mode / filename
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise ValueError(f"missing prompt template: {path}") from exc


def _group_template(mode: str, filename: str, context: LlmPromptContext) -> str:
    group_text = (
        " ".join(context.available_group_ids) if context.available_group_ids else "none"
    )
    return _template(mode, filename).replace("{available_group_ids}", group_text)


def _template_root() -> Path:
    return Path(__file__).with_name("prompt_templates")


def _json_section(payload: Any, intro: str) -> str:
    return intro + "\n\n" + _json_block(payload)


def _section(title: str, body: str) -> str:
    return f"## {title}\n\n{body.strip()}"


def _sanitize_history_entry(entry: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "iteration_index": entry.get("iteration_index"),
        "feature_snapshot_reuse_note": _string_or_none(
            entry.get("feature_snapshot_reuse_note")
        ),
        "most_critical_group_features": _sanitize_prompt_payload(
            entry.get("most_critical_group_features")
        ),
        "most_critical_route_pressure": _sanitize_prompt_payload(
            entry.get("most_critical_route_pressure")
        ),
        "overlap_summary_with_group_context": _sanitize_prompt_payload(
            entry.get("overlap_summary_with_group_context")
        ),
        "events": _events_from_entry(entry),
        "controller_action_result": _controller_action_result(entry),
    }


def _events_from_entry(entry: Mapping[str, Any]) -> list[dict[str, str]]:
    events = entry.get("events")
    if not isinstance(events, Sequence) or isinstance(events, (str, bytes, bytearray)):
        return []
    result: list[dict[str, str]] = []
    for item in events:
        if not isinstance(item, Mapping):
            continue
        content = item.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        result.append(
            {
                "role": str(item.get("role") or ""),
                "kind": str(item.get("kind") or ""),
                "content": content.rstrip(),
            }
        )
    return result


def _controller_action_result(entry: Mapping[str, Any]) -> dict[str, Any]:
    value = entry.get("controller_action_result")
    if not isinstance(value, Mapping):
        return {}
    allowed_keys = (
        "outcome",
        "delta_worst_slack_ns",
        "delta_fmax_mhz",
        "temporary_setup_wns_target_effective_ns",
        "temporary_clock_worst_slack_after_ns",
        "global_before",
        "global_after",
        "neutral_result_note",
        "rejection_reason",
        "post_action_note",
        "tool_failure_detail",
        "tool_failure_note",
        "physopt_report_summary",
        "target_group_results",
        "critical_region_summary",
    )
    result: dict[str, Any] = {}
    for key in allowed_keys:
        if key in value:
            result[key] = _sanitize_prompt_payload(value[key])
    return result


def _current_feature_snapshot_reuse_note(
    entries: Sequence[Mapping[str, Any]],
    current_iteration: Any,
) -> str | None:
    current = _iteration_number(current_iteration)
    previous_entries: list[Mapping[str, Any]] = []
    for entry in entries:
        iteration = _iteration_number(entry.get("iteration_index"))
        if current is not None and iteration is not None and iteration >= current:
            continue
        previous_entries.append(entry)
    if not previous_entries:
        return None
    previous = max(
        previous_entries,
        key=lambda entry: (
            _iteration_number(entry.get("iteration_index")) is not None,
            _iteration_number(entry.get("iteration_index")) or -1,
        ),
    )
    action_result = _controller_action_result(previous)
    if action_result.get("rejection_reason") != "physopt_no_design_change":
        return None
    previous_iteration = _iteration_label(previous.get("iteration_index"))
    return (
        "Previous Vivado phys_opt_design action reported zero physical edits and "
        "no meaningful Fmax change. "
        f"Use the feature snapshot from iteration {previous_iteration} for "
        "physical analysis; the unchanged snapshot is not repeated here."
    )


def _iteration_number(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _string_or_none(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _controller_action_result_block(payload: Mapping[str, Any]) -> str:
    try:
        return json.dumps(
            payload,
            indent=2,
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("controller action result is not JSON serializable") from exc


def _iteration_label(value: Any) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return str(value) if value is not None else "unknown"


def _json_block(payload: Any) -> str:
    return json_block(payload)


def _sanitize_prompt_payload(
    payload: Any,
    *,
    drop_utilization_fraction: bool = False,
) -> Any:
    return sanitize_prompt_payload(
        payload,
        drop_utilization_fraction=drop_utilization_fraction,
    )


def _global_features_payload(payload: Any) -> Any:
    sanitized = _sanitize_prompt_payload(payload, drop_utilization_fraction=True)
    if isinstance(sanitized, dict):
        sanitized.pop("design_size", None)
    return sanitized


def _string_tuple(values: object, name: str) -> tuple[str, ...]:
    if values is None:
        return ()
    if isinstance(values, (str, bytes, bytearray)) or not isinstance(values, Sequence):
        raise ValueError(f"{name} must be a sequence of strings")
    result: list[str] = []
    for value in values:
        if not isinstance(value, str):
            raise ValueError(f"{name} must contain only strings")
        text = value.strip()
        if text:
            result.append(text)
    return tuple(result)


def _mapping_tuple(values: object, name: str) -> tuple[Mapping[str, Any], ...]:
    if values is None:
        return ()
    if isinstance(values, Mapping):
        return (values,)
    if isinstance(values, (str, bytes, bytearray)) or not isinstance(values, Sequence):
        raise ValueError(f"{name} must be a sequence of mappings")
    result: list[Mapping[str, Any]] = []
    for value in values:
        if not isinstance(value, Mapping):
            raise ValueError(f"{name} must contain only mappings")
        result.append(value)
    return tuple(result)


__all__ = [
    "LLM_PROMPT_SCHEMA_VERSION",
    "PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP",
    "PROMPT_MODE_FULL",
    "PROMPT_MODE_NO_TEMP_NO_PATH_CHOOSE",
    "LlmPromptContext",
    "available_group_ids_from_group_index",
    "build_prompt_history_entry",
    "format_json_block",
    "render_conversation_prompt",
    "render_llm_prompt",
]
