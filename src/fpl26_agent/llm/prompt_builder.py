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
PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP_LIGHT = "directive_only_no_temp_light"


@dataclass(frozen=True)
class LlmPromptContext:
    iteration_index: int
    remaining_seconds: float | None
    prompt_mode: str | None = None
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
    prompt_history_trim_notice: str | None = None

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
        if self.prompt_mode is not None:
            if not isinstance(self.prompt_mode, str):
                raise ValueError("prompt_mode must be a string when provided")
            clean_prompt_mode = self.prompt_mode.strip()
            if clean_prompt_mode not in {
                PROMPT_MODE_FULL,
                PROMPT_MODE_NO_TEMP_NO_PATH_CHOOSE,
                PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP,
                PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP_LIGHT,
            }:
                raise ValueError(f"unsupported prompt_mode: {self.prompt_mode}")
            object.__setattr__(self, "prompt_mode", clean_prompt_mode)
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
        if self.prompt_history_trim_notice is not None and not isinstance(
            self.prompt_history_trim_notice,
            str,
        ):
            raise ValueError("prompt_history_trim_notice must be a string when provided")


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
    if not any(
        entry.get("iteration_index") == current_entry["iteration_index"]
        for entry in entries
    ):
        entries.append(current_entry)
    if not entries:
        return "No iteration history is available yet."
    parts: list[str] = []
    trim_notice = _string_or_none(context.prompt_history_trim_notice)
    if trim_notice is not None:
        parts.extend(("#### Rolling Context Window", "", trim_notice, ""))
    previous_entry: Mapping[str, Any] | None = None
    last_feature_iteration: Any | None = None
    render_recipe_opportunities = _recipe_opportunity_render_flags(entries)
    for entry_index, entry in enumerate(entries):
        iteration = _iteration_label(entry.get("iteration_index"))
        parts.extend((f"### Iteration {iteration}", ""))
        reuse_note = _feature_snapshot_reuse_note(
            entry,
            previous_entry=previous_entry,
            last_feature_iteration=last_feature_iteration,
        )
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
            last_feature_iteration = entry.get("iteration_index")
        events = _events_from_entry(entry)
        for index, event in enumerate(events):
            next_event = events[index + 1] if index + 1 < len(events) else None
            if _should_omit_history_event(event, next_event):
                continue
            if (
                _is_recipe_opportunity_event(event)
                and not render_recipe_opportunities[entry_index]
            ):
                continue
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
        previous_entry = entry
    return "\n".join(parts).strip()


def _recipe_opportunity_render_flags(
    entries: Sequence[Mapping[str, Any]],
) -> list[bool]:
    flags = [True] * len(entries)
    later_or_same_design_change = False
    for index in range(len(entries) - 1, -1, -1):
        if _entry_changes_design_state(entries[index]):
            later_or_same_design_change = True
        flags[index] = not later_or_same_design_change
    return flags


def _entry_changes_design_state(entry: Mapping[str, Any]) -> bool:
    return _controller_result_changed_design_state(_controller_action_result(entry))


def _should_omit_history_event(
    event: Mapping[str, Any],
    next_event: Mapping[str, Any] | None,
) -> bool:
    if str(event.get("role") or "") != "assistant":
        return False
    next_role = "" if next_event is None else str(next_event.get("role") or "")
    next_kind = "" if next_event is None else str(next_event.get("kind") or "")
    return next_role == "controller" and next_kind in {
        "decode_correction",
        "action_validation_error",
    }


def _is_recipe_opportunity_event(event: Mapping[str, Any]) -> bool:
    role = str(event.get("role") or "")
    kind = str(event.get("kind") or "")
    content = str(event.get("content") or "")
    if role == "assistant":
        return _response_kind(content) == "request_recipe_opportunities"
    if role == "controller" and kind == "feature_result":
        return "fresh_recipe_opportunity_response" in content
    return False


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
        result.append(
            {
                "role": role if isinstance(role, str) else "",
                "kind": kind if isinstance(kind, str) else "",
                "content": content.rstrip(),
            }
        )
    return result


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
        if response_kind == "request_recipe_opportunities":
            return f"Recipe Opportunity Request of iter {iteration}"
        return f"Action Response of iter {iteration}"
    return f"Conversation Message of iter {iteration}"


def render_conversation_prompt(messages: Sequence[Mapping[str, Any]]) -> str:
    if not messages:
        return ""
    parts: list[str] = []
    for index, message in enumerate(messages):
        if not isinstance(message, Mapping):
            continue
        next_message = None
        if index + 1 < len(messages):
            candidate = messages[index + 1]
            if isinstance(candidate, Mapping):
                next_message = candidate
        if _should_omit_history_event(message, next_message):
            continue
        role = str(message.get("role") or "")
        kind = str(message.get("kind") or "")
        content = str(message.get("content") or "").rstrip()
        if not content:
            continue
        if index == 0 and role == "user" and kind == "initial_prompt":
            parts.append(content)
            continue
        else:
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
    if context.prompt_mode:
        return context.prompt_mode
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
        "custom_followup_result",
        "detour_move_apply_summary",
        "physopt_report_summary",
        "target_group_results",
        "critical_region_summary",
    )
    result: dict[str, Any] = {}
    for key in allowed_keys:
        if key in value:
            result[key] = _sanitize_prompt_payload(value[key])
    return result


def _feature_snapshot_reuse_note(
    entry: Mapping[str, Any],
    *,
    previous_entry: Mapping[str, Any] | None,
    last_feature_iteration: Any | None,
) -> str | None:
    explicit = entry.get("feature_snapshot_reuse_note")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    if previous_entry is None:
        return None
    previous_result = _controller_action_result(previous_entry)
    if not _controller_result_kept_design_state(previous_result):
        return None
    previous_iteration = _iteration_label(previous_entry.get("iteration_index"))
    source_iteration = _iteration_label(
        last_feature_iteration
        if last_feature_iteration is not None
        else previous_entry.get("iteration_index")
    )
    if previous_result.get("rejection_reason") == "physopt_no_design_change":
        return (
            "Previous Vivado phys_opt_design action reported zero physical edits and "
            "no meaningful Fmax change. "
            f"Use the feature snapshot from iteration {source_iteration} for "
            "physical analysis; the unchanged snapshot is not repeated here."
        )
    rejection_reason = _string_or_none(previous_result.get("rejection_reason"))
    if rejection_reason:
        return (
            f"Previous action in iteration {previous_iteration} was rejected and "
            "the design state was rolled back. "
            f"Use the feature snapshot from iteration {source_iteration} for "
            "physical analysis; the unchanged snapshot is not repeated here."
        )
    return (
        f"Previous action in iteration {previous_iteration} did not meaningfully "
        "change the accepted design state. "
        f"Use the feature snapshot from iteration {source_iteration} for "
        "physical analysis; the unchanged snapshot is not repeated here."
    )


def _controller_result_kept_design_state(action_result: Mapping[str, Any]) -> bool:
    if not action_result:
        return False
    rejection_reason = _string_or_none(action_result.get("rejection_reason"))
    if rejection_reason:
        return True
    physopt_summary = action_result.get("physopt_report_summary")
    if (
        isinstance(physopt_summary, Mapping)
        and physopt_summary.get("did_mutate") is False
        and _near_zero(action_result.get("delta_fmax_mhz"), tolerance=0.001)
    ):
        return True
    return False


def _controller_result_changed_design_state(action_result: Mapping[str, Any]) -> bool:
    if not action_result:
        return False
    outcome = _string_or_none(action_result.get("outcome"))
    if outcome == "PROMOTED":
        return True
    if outcome != "ACCEPTED_NEUTRAL":
        return False
    physopt_summary = action_result.get("physopt_report_summary")
    if (
        isinstance(physopt_summary, Mapping)
        and physopt_summary.get("did_mutate") is False
        and _near_zero(action_result.get("delta_fmax_mhz"), tolerance=0.001)
    ):
        return False
    return True


def _near_zero(value: Any, *, tolerance: float) -> bool:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    return math.isfinite(float(value)) and abs(float(value)) <= tolerance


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
    "PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP_LIGHT",
    "PROMPT_MODE_FULL",
    "PROMPT_MODE_NO_TEMP_NO_PATH_CHOOSE",
    "LlmPromptContext",
    "available_group_ids_from_group_index",
    "build_prompt_history_entry",
    "format_json_block",
    "render_conversation_prompt",
    "render_llm_prompt",
]
