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
            _previous_attempts_text(context.previous_attempts),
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
    remaining_seconds = _remaining_seconds_value(context.remaining_seconds)
    remaining_text = "unknown" if remaining_seconds is None else str(remaining_seconds)
    lines = [f"Total seconds left: {remaining_text}"]
    runtime_payload = _previous_action_runtime_payload(
        remaining_seconds=remaining_seconds,
        attempts=context.previous_attempts,
    )
    if runtime_payload["previous_action_runtimes"]:
        lines.extend(
            (
                "",
                "Previous action runtimes:",
                _json_block(runtime_payload, sort_keys=False),
            )
        )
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


def _previous_attempts_text(attempts: Sequence[Mapping[str, Any]]) -> str:
    return "\n".join(
        (
            "Use previous attempts to avoid repeating the same action shape when it did not improve Fmax, unless the current design state or target scope has materially changed.",
            "",
            "If an action is rejected, the design state is rolled back to the previous best accepted checkpoint before the next decision.",
            "",
            "Previous attempts may include compact physical summaries. For scoped actions, target_group_results describes the selected target regions before the action and their post-action timing. For global or directive actions, critical_region_summary may show the worst physical region before the action and the worst physical region after the action.",
            "",
            "Use endpoint_midpoint_xy and cell_bbox_tiles to judge whether a similar physical region is recurring across attempts. PG_AUTO_* IDs are current-iteration action IDs and should not be treated as stable identities across iterations.",
            "",
            "In the rationale, mention the xy coordinates of the current worst path when available, and compare them with the coordinates of critical paths or regions targeted in previous actions.",
            "",
            "Use these summaries as factual change evidence only. They do not prove root cause. If a broad or scoped action left the same physical region and WNS essentially unchanged, be cautious about repeating overlapping mechanisms unless the current action changes scope, temporary WNS pressure, or mechanism in a way the previous action did not actually cover.",
            "",
            _json_block(
                {"previous_attempts": _previous_attempts(attempts)},
                sort_keys=False,
            ),
        )
    )


def _previous_action_runtime_payload(
    *,
    remaining_seconds: int | None,
    attempts: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    runtimes: list[dict[str, Any]] = []
    for attempt in attempts:
        if not isinstance(attempt, Mapping):
            continue
        controller_runtime = attempt.get("full_controller_loop_runtime_sec")
        if controller_runtime is None:
            controller_runtime = attempt.get("controller_loop_runtime_sec")
        runtime_record = {
            "iteration": _json_number_or_none(attempt.get("iteration")),
            "action_id": attempt.get("action_id"),
            "full_controller_loop_runtime_sec": _json_number_or_none(
                controller_runtime
            ),
            "recipe_runtime_sec": _json_number_or_none(
                attempt.get("recipe_runtime_sec")
            ),
        }
        if (
            runtime_record["full_controller_loop_runtime_sec"] is None
            and runtime_record["recipe_runtime_sec"] is None
        ):
            continue
        runtimes.append(
            {
                key: value
                for key, value in runtime_record.items()
                if value is not None
            }
        )
    return {
        "remaining_seconds": remaining_seconds,
        "previous_action_runtimes": runtimes,
    }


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
            "It can be runtime-efficient to include small additional path groups with the most critical group because one physopt pass may optimize them with less overhead than separate narrow actions.",
            "",
            "When several critical groups have similar WNS, optimizing only the current worst group can leave the next group as the immediate global limiter. In that case, prefer including nearby critical groups, using a broader scope, or choosing a temporary target that avoids over-optimizing one group far beyond the others.",
            "",
            _json_block(_sanitize_prompt_payload(context.overlap_summary_with_group_context)),
        )
    )


def _legal_actions_text() -> str:
    option_lines = _described_lines(ALLOWED_PHYSOPT_OPTION_NAMES, _OPTION_DESCRIPTIONS)
    directive_lines = _described_lines(PHYSOPT_DIRECTIVE_NAMES, _DIRECTIVE_DESCRIPTIONS)
    return "\n".join(
        (
            "Balance exploitation of the current worst evidence with exploration of broader actions when runtime and design size make that reasonable. A good choice is not always the most conservative scoped action, and not always the broadest action.",
            "",
            "When previous action runtimes in this run are low, broader scopes, more aggressive option combinations, or global directive actions may offer a better QoR/runtime tradeoff.",
            "",
            "Avoid repeating conservative scoped patterns after broader actions have already failed to move global Fmax.",
            "",
            "On larger or highly congested designs, aggressive global actions can consume significant runtime, so prefer them when the expected QoR upside justifies the cost.",
            "",
            "Do not treat actions as independent menu items, but keep coverage direction correct. A broad directive that returns accepted-neutral or negligible Fmax gain is evidence that simpler or narrower overlapping choose_physopt actions may also be weak unless something material changes. A neutral choose_physopt option-switch action is not evidence that Explore/AggressiveExplore-style directive exploration has already been covered.",
            "",
            "Materially different is necessary but not sufficient. Do not choose an action merely because it has a different directive name, option list, or scope. Choose another action only when current evidence identifies a specific remaining mechanism, scope, or timing-pressure change that prior neutral attempts did not already test. If the rationale is mostly \"this is different from before,\" choose stop.",
            "",
            "Accepted-neutral broad/global actions are strong negative evidence only for the mechanisms, scopes, and active slack bands they actually covered. They are not proof that all broader exploration is exhausted. Continue when the next action tests a plausible untested mechanism, a meaningfully different active slack band, or a global option/directive that prior attempts did not cover. If the remaining choices are weaker, narrower, or only syntactically different variants of already-neutral attempts, choose stop.",
            "",
            "Reason separately about path coverage and mechanism coverage. A prior action may have exposed the same critical paths under its scope and temporary target without exercising the same Vivado algorithm. For each relevant previous action, compare scope, active slack band, mechanism, and result.",
            "",
            "For a previous global or directive action with contest WNS W and temporary target T, paths with contest-clock slack S were likely active only when S < W - T with enough margin. If the current most critical paths satisfy that condition, then those paths were likely exposed to that prior action. A neutral result is strong evidence only against repeating the same or weaker mechanism, not against different directive algorithms.",
            "",
            "If the current most critical paths were outside the prior action's active slack band, or were not part of a prior scoped group action, then a previously tried mechanism may still be useful because the current limiter was not actually tested by it.",
            "",
            "Before retrying a mechanism family such as fanout, replication, retiming, routing, placement, restructuring, or critical-cell optimization, decide whether that mechanism has already been tested on the current critical paths. If it was tested and produced accepted-neutral or negligible Fmax gain, prefer stop or a genuinely different mechanism. If it was not tested because the current critical paths were out of scope or outside the active slack band, retrying that mechanism can be reasonable.",
            "",
            "Stopping is valid. If the remaining legal actions are mostly weaker or overlapping variants of prior neutral attempts, choose stop instead of waiting for the runtime no-promotion limit.",
            "",
            "Estimate runtime from the current scope, design size, temporary target pressure, and previous action runtimes on similar scopes. Compare that estimate to the remaining seconds before deciding that runtime risk should prevent an otherwise plausible action.",
            "",
            "Global choose_physopt is a valid middle ground between narrow path-group actions and broad directive actions. If evidence calls for global scope but Explore or AggressiveExplore is too broad or runtime-risky, consider global choose_physopt with selected options. Global choose_physopt can expose the same negative-slack path population under the chosen temporary target, but selected option switches are not equivalent to Explore/AggressiveExplore directive flows. Treat Explore/AggressiveExplore as likely to cover the simpler overlapping global choose_physopt cleanup mechanisms; do not treat a prior global choose_physopt run as having covered Explore/AggressiveExplore.",
            "",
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
            "temporary_setup_wns_target_ns is optional and per-action only. It temporarily changes the contest-clock setup target around phys_opt_design, then restores the original clock constraint before after-timing is recorded.",
            "",
            "Let W be the current contest-clock setup WNS before the action, and let T be temporary_setup_wns_target_ns. The temporary clock shifts setup slack by approximately T - W for paths on that clock. A path with contest-clock slack S appears during phys_opt_design as approximately:",
            "",
            "temporary_slack = S + (T - W)",
            "",
            "phys_opt_design mainly acts on paths that remain negative under the temporary clock. Therefore paths remain active roughly when:",
            "",
            "S < W - T",
            "",
            "Previous attempts may include temporary_setup_wns_target_effective_ns, delta_worst_slack_ns, and temporary_clock_worst_slack_after_ns. Use these fields only when comparing actions with similar scope and mechanism. temporary_clock_worst_slack_after_ns shows whether that prior action still had setup-violating paths under its own temporary target. Values near or above 0 mean the action may have stopped because the temporary clock looked timing-clean; this does not prove the mechanism is exhausted under a tighter, more negative target. Clearly negative values mean setup pressure remained and Vivado did not close the active paths with that action; for the same paths, scope, and mechanism, treat this as evidence the mechanism struggled, not as evidence of unused headroom.",
            "",
            "If an action improves WNS enough to meet or nearly meet its temporary target, Vivado may have stopped because the temporary clock looked timing-clean; do not treat that result as exhausting the same action mechanism under a tighter, more negative temporary target.",
            "",
            "Targets closer to 0 relax more timing pressure and make fewer original negative-slack paths remain active. More negative targets preserve more timing pressure and keep a broader timing tail active. Omitting the temporary target keeps the original contest clock for the action.",
            "",
            "Temporary targets are absolute temporary WNS goals, not relative deltas from current global WNS. Choose them as scope limiters and optimistic stopping points for the selected scope/mechanism: they should keep the intended paths active without assuming the action can close the full gap to the next limiter. The slack distance to the next limiter is an upper bound on useful improvement, not a prediction that the current action can achieve that improvement. Choose a target that is optimistic but plausible for the selected mechanism, design size, runtime budget, and prior observed WNS/Fmax changes.",
            "",
            f"For designs that already have positive setup WNS, a negative temporary target tightens the clock to create setup paths for phys_opt_design to optimize. If all current setup WNS is positive and you omit temporary_setup_wns_target_ns, it defaults to an effective temporary target of {DEFAULT_POSITIVE_WNS_TEMPORARY_TARGET_NS:g} ns.",
            "",
            "For scoped path-group actions, choose the temporary target with the next likely global limiter in mind. If the selected worst group has WNS W and the nearest important excluded group has WNS E, then W - E estimates how far the selected group can improve before that excluded group becomes the new bottleneck. A target near that value focuses work around catching the successor limiter. If the excluded group is only slightly less critical, it can be useful to push slightly past that point so the bottleneck changes and the next iteration sees the new limiter clearly. Do not spend a long scoped run pushing selected groups far beyond nearby excluded critical groups unless there is a reason local improvement still helps global Fmax.",
            "",
            "If the top critical path groups have very similar WNS values, treat them as evidence of a broad timing tail rather than a small isolated group problem. In that case, prefer global or broader actions with temporary_setup_wns_target_ns controlling how much of the tail remains active, instead of selecting a few specific path groups. Narrow group selection can leave similarly critical unselected paths behind and produce little global Fmax gain even when selected groups improve.",
            "",
            "Use explicit group targeting when the selected group is clearly more critical, structurally distinct, or has overlap/congestion evidence that makes local optimization likely to move global Fmax. When many groups are close together, use the temporary target to focus Vivado on the desired slack band across the whole contest clock.",
            "",
            "Good temporary target values are design-state dependent. Wide/global actions often use looser targets to limit runtime. Small scoped groups may afford a tighter target. Global or aggressive actions can be cheap and high-QoR on small designs, but expensive on large designs. Use previous runtime and quality-of-results evidence to choose the best temporary_setup_wns_target_ns for the selected action.",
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
        "",
        "In the rationale, briefly describe what the current worst path or critical region looks like using available evidence: xy coordinates, compact region shape, logic/routing balance, fanout, route pressure, and whether it appears to be the same physical limiter as previous attempts. Explain the chosen approach: which prior hypothesis you are keeping or rejecting, what mechanism or scope you are testing now, why the temporary target is appropriate, and what result would make you stop or change direction next. When choosing an action after neutral attempts, explain why the current critical paths were or were not covered by relevant previous actions. Say whether the prior action covered the same paths, the same mechanism, or both. When evaluating prior attempts, if an action improved Fmax/WNS and met or nearly met its temporary target, say whether the same mechanism may still have room under a tighter, more negative temporary target. Do not claim a prior mechanism was \"not exhausted\" merely because temporary_clock_worst_slack_after_ns remained negative; explain what changes in scope, mechanism, or temporary target make the next action more than a repeat. Use prior scope, coordinates, previous rationale, previous QoR, and temporary WNS target, not only directive/action names. Treat previous rationales as hypotheses, not facts: keep reasoning that is still supported by current features and outcomes, but revise or discard prior assumptions when later results, coordinates, slack bands, or QoR show they were wrong.",
    ]
    if debug:
        parts.extend(
            (
                "",
                "Debug mode is active. The optional debug field is not for explaining the selected action; put that in rationale. Use debug only to improve future planner sessions: unclear field meanings, missing data that would change the decision, suspected prompt/schema problems, or unavailable/custom recipe ideas that would be useful for this design state. If none, set debug to an empty string.",
                "",
                "Every response object may include:",
                _json_block(
                    {
                        "debug": "future-session note about unclear fields, missing decision data, prompt/schema problems, or useful unavailable recipes/actions"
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
        text_key = str(key)
        if text_key == "controller_loop_runtime_sec":
            if "full_controller_loop_runtime_sec" in attempt:
                continue
            text_key = "full_controller_loop_runtime_sec"
        if key == "temporary_setup_wns_target_effective_ns" and value is None:
            continue
        if key == "rejection_reason" and not value:
            continue
        if text_key == "delta_fmax_mhz":
            sanitized_delta = _rounded_delta_fmax_mhz(value)
            if sanitized_delta is None:
                continue
            sanitized[text_key] = sanitized_delta
            continue
        if text_key == "delta_worst_slack_ns":
            sanitized_delta = _rounded_delta_worst_slack_ns(value)
            if sanitized_delta is None:
                continue
            sanitized[text_key] = sanitized_delta
            continue
        if text_key == "temporary_clock_worst_slack_after_ns":
            sanitized_delta = _rounded_delta_worst_slack_ns(value)
            if sanitized_delta is None:
                continue
            sanitized[text_key] = sanitized_delta
            continue
        sanitized[text_key] = _sanitize_prompt_payload(
            value,
            preserve_params=True,
            drop_path_count=True,
        )
    return _ordered_previous_attempt(sanitized)


def _ordered_previous_attempt(attempt: Mapping[str, Any]) -> dict[str, Any]:
    priority = (
        "iteration",
        "action_id",
        "outcome",
        "recipe_runtime_sec",
        "full_controller_loop_runtime_sec",
        "delta_fmax_mhz",
        "delta_worst_slack_ns",
        "temporary_setup_wns_target_effective_ns",
        "temporary_clock_worst_slack_after_ns",
        "params",
        "global_before",
        "global_after",
        "rationale",
        "neutral_result_note",
        "rejection_reason",
        "post_action_note",
        "tool_failure_detail",
        "tool_failure_note",
        "target_group_results",
        "critical_region_summary",
    )
    remaining = dict(attempt)
    if "delta_worst_slack_ns" not in remaining:
        delta_worst_slack = _delta_worst_slack_ns(
            remaining.get("global_before"),
            remaining.get("global_after"),
        )
        if delta_worst_slack is not None:
            remaining["delta_worst_slack_ns"] = delta_worst_slack
    if "temporary_clock_worst_slack_after_ns" not in remaining:
        temporary_clock_worst_slack = _temporary_clock_worst_slack_after_ns(
            remaining.get("temporary_setup_wns_target_effective_ns"),
            remaining.get("delta_worst_slack_ns"),
        )
        if temporary_clock_worst_slack is not None:
            remaining["temporary_clock_worst_slack_after_ns"] = (
                temporary_clock_worst_slack
            )
    ordered: dict[str, Any] = {}
    for key in priority:
        if key in remaining:
            ordered[key] = remaining.pop(key)
    ordered.update(remaining)
    return ordered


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


def _json_block(payload: Any, *, sort_keys: bool = True) -> str:
    try:
        return json.dumps(
            payload,
            indent=2,
            sort_keys=sort_keys,
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("payload is not JSON serializable") from exc


def _remaining_seconds_value(value: float | None) -> int | None:
    if value is None:
        return None
    return max(0, int(round(float(value))))


def _json_number_or_none(value: Any) -> float | int | None:
    if not _is_number(value):
        return None
    number = float(value)
    if number.is_integer():
        return int(number)
    return number


def _rounded_delta_fmax_mhz(value: Any) -> float | None:
    if not _is_number(value):
        return None
    number = float(value)
    if abs(number) <= _DELTA_FMAX_ZERO_EPSILON_MHZ:
        return 0.0
    return round(number, 6)


def _delta_worst_slack_ns(
    global_before: Any,
    global_after: Any,
) -> float | None:
    if not isinstance(global_before, Mapping) or not isinstance(global_after, Mapping):
        return None
    before_wns = global_before.get("wns_ns")
    after_wns = global_after.get("wns_ns")
    if not _is_number(before_wns) or not _is_number(after_wns):
        return None
    return _rounded_delta_worst_slack_ns(float(after_wns) - float(before_wns))


def _rounded_delta_worst_slack_ns(value: Any) -> float | None:
    if not _is_number(value):
        return None
    number = float(value)
    if abs(number) <= _DELTA_WORST_SLACK_ZERO_EPSILON_NS:
        return 0.0
    return round(number, 6)


def _temporary_clock_worst_slack_after_ns(
    temporary_target_ns: Any,
    delta_worst_slack_ns: Any,
) -> float | None:
    if not _is_number(temporary_target_ns) or not _is_number(delta_worst_slack_ns):
        return None
    return _rounded_delta_worst_slack_ns(
        float(temporary_target_ns) + float(delta_worst_slack_ns)
    )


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
    "Default": "default phys_opt_design strategy",
    "Explore": "broad multi-pass optimization, including replication for very high fanout nets",
    "AggressiveExplore": "Explore-like broad optimization with different algorithms and more aggressive goals",
    "ExploreWithHoldFix": "broad exploration plus hold violation fixing",
    "ExploreWithAggressiveHoldFix": "broad exploration plus stronger hold violation fixing",
    "AddRetime": "default phys_opt_design flow plus retiming",
    "AlternateFlowWithRetiming": "more aggressive replication plus DSP/BRAM optimization and retiming",
    "AlternateReplication": "different critical-cell replication strategy",
    "AggressiveFanoutOpt": "fanout-focused optimization with more aggressive goals",
    "RuntimeOptimized": "reduced fastest optimization set; use for runtime control, not as a stronger QoR retry",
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
    "path_count",
    "target_source",
    "temporary_setup_wns_target_source",
    "timeout_sec",
}

_DELTA_FMAX_ZERO_EPSILON_MHZ = 1e-6
_DELTA_WORST_SLACK_ZERO_EPSILON_NS = 1e-6
