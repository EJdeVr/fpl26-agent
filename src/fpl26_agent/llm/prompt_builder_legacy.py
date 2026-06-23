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
    enable_temporary_setup_wns_target: bool = True
    enable_path_group_targeting: bool = True
    enable_choose_physopt: bool = True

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


def render_llm_prompt(context: LlmPromptContext) -> str:
    if not isinstance(context, LlmPromptContext):
        raise ValueError("context must be an LlmPromptContext")
    sections: list[str] = []

    def add_section(title: str, body: str) -> None:
        sections.append(_section(f"{len(sections) + 1}. {title}", body))

    add_section("Goal", _goal_text(context))
    add_section("Time Budget", _time_budget_text(context))
    add_section(
        "Global Features",
        _json_section(
            _sanitize_prompt_payload(
                context.global_features,
                drop_utilization_fraction=True,
            ),
            "This payload includes implementation state, clocking, setup/hold timing, and design size.",
        ),
    )
    add_section("Previous Attempts", _previous_attempts_text(context))
    add_section("Available Path Groups", _available_path_groups_text(context))
    add_section(
        "Most Critical Group Features",
        _json_block(_sanitize_prompt_payload(context.most_critical_group_features)),
    )
    add_section(
        "Local route pressure utilization",
        _json_block(_sanitize_prompt_payload(context.most_critical_route_pressure)),
    )
    add_section("Overlap Summary", _overlap_text(context))
    add_section("Legal Actions", _legal_actions_text(context))
    if context.enable_temporary_setup_wns_target:
        add_section("Temporary WNS Target", _temporary_wns_text(context))
    add_section("Extra Data Requests", _extra_data_request_text())
    if context.extra_feature_responses:
        add_section(
            "Feature-Request Follow-Up Responses",
            _json_block(
                {
                    "extra_feature_responses": [
                        _sanitize_prompt_payload(item)
                        for item in context.extra_feature_responses
                    ],
                }
            ),
        )
    add_section("Response Schema", _response_schema_text(context))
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


def _path_group_action_targeting_enabled(context: LlmPromptContext) -> bool:
    return context.enable_choose_physopt and context.enable_path_group_targeting


def _goal_text(context: LlmPromptContext) -> str:
    action_path_targeting = _path_group_action_targeting_enabled(context)
    first_sentence = (
        "Optimize contest-clock Fmax of the current already placed and routed design by choosing one bounded physopt recipe. If Fmax does not improve, the candidate is rejected and rolled back. Prefer scopes that include the most critical path group unless there is a clear reason not to. Hints are suggestions; use your judgment."
        if action_path_targeting
        else "Optimize contest-clock Fmax of the current already placed and routed design by choosing one bounded physopt recipe. If Fmax does not improve, the candidate is rejected and rolled back. Hints are suggestions; use your judgment."
    )
    second_sentence = (
        "Improve contest-clock Fmax as much as possible over iterative accepted candidates. The goal is not merely to meet timing constraints, and timing-clean designs may still be worth optimizing with a temporary negative target. The contest clock, not generic overall WNS, is the score target."
        if context.enable_temporary_setup_wns_target
        else "Improve contest-clock Fmax as much as possible over iterative accepted candidates. The goal is not merely to meet timing constraints. The contest clock, not generic overall WNS, is the score target."
    )
    return "\n".join(
        (
            first_sentence,
            "",
            second_sentence,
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


def _previous_attempts_text(context: LlmPromptContext) -> str:
    attempts = context.previous_attempts
    action_path_targeting = _path_group_action_targeting_enabled(context)
    first_line = (
        "Use previous attempts to avoid repeating the same action shape when it did not improve Fmax, unless the current design state or target scope has materially changed."
        if action_path_targeting
        else "Use previous attempts to avoid repeating the same action shape when it did not improve Fmax, unless the current design state or mechanism evidence has materially changed."
    )
    summary_line = (
        "Previous attempts may include compact physical summaries. For scoped actions, target_group_results describes the selected target regions before the action and their post-action timing. For global or directive actions, critical_region_summary may show the worst physical region before the action and the worst physical region after the action."
        if action_path_targeting
        else "Previous attempts may include compact physical summaries. target_group_results, when present, describes previously selected physical regions and their post-action timing. critical_region_summary may show the worst physical region before the action and the worst physical region after the action."
    )
    coordinate_line = (
        "In the rationale, mention the xy coordinates of the current worst path when available, and compare them with the coordinates of critical paths or regions targeted in previous actions."
        if action_path_targeting
        else "In the rationale, mention the xy coordinates of the current worst path when available, and compare them with the coordinates of critical paths or regions from previous actions."
    )
    previous_shape = "a broad or scoped action" if action_path_targeting else "a previous action"
    change_axes = ["mechanism"]
    if action_path_targeting:
        change_axes.insert(0, "scope")
    if context.enable_temporary_setup_wns_target:
        insert_at = 1 if action_path_targeting else 0
        change_axes.insert(insert_at, "temporary WNS pressure")
    change_axis_text = _human_join(change_axes)
    return "\n".join(
        (
            first_line,
            "",
            "If an action is rejected, the design state is rolled back to the previous best accepted checkpoint before the next decision.",
            "",
            summary_line,
            "",
            "Use endpoint_midpoint_xy and cell_bbox_tiles to judge whether a similar physical region is recurring across attempts. PG_AUTO_* IDs are current-iteration action IDs and should not be treated as stable identities across iterations.",
            "",
            coordinate_line,
            "",
            f"Use these summaries as factual change evidence only. They do not prove root cause. If {previous_shape} left the same physical region and WNS essentially unchanged, be cautious about repeating overlapping mechanisms unless the current action changes {change_axis_text} in a way the previous action did not actually cover.",
            "",
            _json_block(
                {
                    "previous_attempts": _previous_attempts(
                        attempts,
                        include_temporary=context.enable_temporary_setup_wns_target,
                        include_choose_physopt=context.enable_choose_physopt,
                    )
                },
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
    if not _path_group_action_targeting_enabled(context):
        return "\n".join(
            (
                f"Critical path groups sorted by criticality: {group_text}",
                "",
                "Path groups summarize clusters of top failing setup paths that share routed resources. They are current-iteration IDs and may change after design changes.",
            )
        )
    return "\n".join(
        (
            f"Available path groups sorted by criticality: {group_text}",
            "",
            "Path groups are generated from the top failing setup paths that share routed resources. They are current-iteration IDs only and may change after the design changes. These IDs are the only path groups you may name.",
        )
    )


def _overlap_text(context: LlmPromptContext) -> str:
    if not _path_group_action_targeting_enabled(context):
        return "\n".join(
            (
                "Overlap below compares the most critical group with other critical groups. High route overlap suggests the current limiter may be part of a broader shared physical problem.",
                "",
                "When several critical groups have similar WNS, treat them as evidence of a broad timing tail rather than a small isolated path problem.",
                "",
                _json_block(_sanitize_prompt_payload(context.overlap_summary_with_group_context)),
            )
        )
    return "\n".join(
        (
            "Overlap below compares the most critical group with other critical groups. High route overlap, shared tiles, similar geometry, similar limiter type, congestion or pressure evidence, and recurring fingerprints suggest groups may benefit from being optimized together.",
            "",
            "It can be runtime-efficient to include multiple close-critical path groups with the most critical group when the evidence shows they share the same physical or timing limiter. If close-critical groups do not overlap in the summary, use prior attempt rationales, coordinates, and available group evidence to decide whether they appear to share the same limiter type; request extra features when that information would materially change the scope choice.",
            "",
            "When many close-critical groups share approximately the same limiter type, global scope or a matching global directive may be more efficient than selecting many groups individually.",
            "",
            _json_block(_sanitize_prompt_payload(context.overlap_summary_with_group_context)),
        )
    )


def _legal_actions_text(context: LlmPromptContext) -> str:
    action_path_targeting = _path_group_action_targeting_enabled(context)
    option_lines = _described_lines(ALLOWED_PHYSOPT_OPTION_NAMES, _OPTION_DESCRIPTIONS)
    directive_lines = _described_lines(PHYSOPT_DIRECTIVE_NAMES, _DIRECTIVE_DESCRIPTIONS)
    lines = [
        "The design is already fully placed and routed. Treat phys_opt_design as post-route, timing-driven incremental optimization, not as a full placement/routing search. It uses routed delays, mainly considers negative-slack paths near WNS/top timing problems, and should be chosen only when the current limiter has a plausible fixable symptom: routed detour, high net delay, fanout/load distribution, poor placement geometry, LUT/fabric logic structure, retiming opportunity, or adverse clock skew.",
        "",
        "Balance exploitation of the current worst evidence with exploration of broader actions when runtime and design size make that reasonable. A good choice is not always the most conservative action, and not always the broadest action.",
        "",
    ]
    if context.enable_choose_physopt:
        runtime_tradeoff = (
            "When previous action runtimes are low and the current limiter has broad or ambiguous physical symptoms, broader scopes, more aggressive option combinations, or directive actions may offer a better QoR/runtime tradeoff. When previous broad runs were expensive, gains are diminishing, or the same physical limiter persists, require stronger evidence before choosing another broad action."
            if action_path_targeting
            else "When previous action runtimes are low and the current limiter has broad or ambiguous physical symptoms, more aggressive option combinations or directive actions may offer a better QoR/runtime tradeoff. When previous broad runs were expensive, gains are diminishing, or the same physical limiter persists, require stronger evidence before choosing another broad action."
        )
        lines.extend(
            (
                runtime_tradeoff,
                "",
            )
        )
        if action_path_targeting:
            lines.extend(
                (
                    "Avoid repeating conservative scoped patterns after broader actions have already failed to move global Fmax.",
                    "",
                )
            )
    else:
        lines.extend(
            (
                "When previous action runtimes are low and the current limiter has broad or ambiguous physical symptoms, exploratory directives may offer a better QoR/runtime tradeoff. When previous broad runs were expensive, gains are diminishing, or the same physical limiter persists, require stronger evidence before choosing another broad directive.",
                "",
            )
        )
    lines.extend(
        (
            "On larger or highly congested designs, aggressive actions can consume significant runtime, so prefer them when the expected QoR upside justifies the cost.",
            "",
        )
    )
    if context.enable_choose_physopt:
        lines.extend(
            (
                _action_coverage_rule_text(context),
                "",
            )
        )
    else:
        lines.extend((_action_coverage_rule_text(context), ""))

    different_items = ["directive name"]
    if context.enable_choose_physopt:
        different_items.append("option list")
    if action_path_targeting:
        different_items.append("scope")
    if context.enable_temporary_setup_wns_target:
        different_items.append("temporary target")
    lines.extend(
        (
            _material_difference_text(context, different_items),
            "",
            _negative_evidence_text(context),
            "",
            _coverage_reasoning_text(context),
            "",
        )
    )
    if context.enable_temporary_setup_wns_target:
        lines.extend(
            (
                _temporary_prior_coverage_text(context),
                "",
            )
        )
    out_of_coverage = _out_of_coverage_text(context)
    if out_of_coverage:
        lines.extend((out_of_coverage, ""))
    lines.extend(
        (
            _retry_mechanism_text(context),
            "",
            "Stopping is valid. If the remaining legal actions are mostly weaker or overlapping variants of prior neutral attempts, choose stop instead of waiting for the runtime no-promotion limit.",
            "",
            _runtime_cost_text(context),
            "",
        )
    )
    if context.enable_choose_physopt:
        lines.extend(
            (
                _choose_physopt_relationship_text(context),
                "",
                _choose_physopt_definition_text(context),
                "",
            )
        )
        if action_path_targeting:
            lines.extend((_path_group_targeting_guidance_text(), ""))
        lines.extend(
            (
                "Options:",
                *option_lines,
                "",
                _option_selection_guidance_text(),
                "",
            )
        )
    lines.extend(
        (
            "choose_physopt_directive chooses one named global phys_opt_design strategy. Choose the directive most likely to improve the current contest-clock limiter based on the physical and timing evidence, prior QoR/runtime, and whether its directive-specific search style has already been tried on the same fingerprint. Vivado mainly works near WNS/top timing problems and does not necessarily optimize every failing path.",
            "",
            "Directives:",
            *directive_lines,
        )
    )
    return "\n".join(lines)


def _action_coverage_rule_text(context: LlmPromptContext) -> str:
    if context.enable_choose_physopt:
        return (
            "Do not treat actions as independent menu items or as a fixed directive checklist. At each iteration, choose the action whose documented mechanism best matches the current worst limiter. Directive flows and selected option-switch runs overlap, but directive internals are not proof that any specific option family was or was not exercised. Use a neutral broad directive as cautionary evidence, not coverage proof: it weighs against weaker overlapping cleanup when the same physical/timing fingerprint is unchanged and the remaining option-switch would only test the same broad symptom hypothesis. It should not rule out a specific untried option-switch whose documented mechanism directly matches the current limiter. A neutral choose_physopt option-switch action is not evidence that Explore/AggressiveExplore-style directive exploration has already been covered."
        )
    return (
        "Do not treat directives as independent menu items or as a fixed checklist. At each iteration, choose the directive whose documented mechanism best matches the current worst limiter. A different directive name is useful only when current evidence identifies a matching, untested directive hypothesis for the recurring physical/timing fingerprint."
    )


def _material_difference_text(
    context: LlmPromptContext,
    different_items: Sequence[str],
) -> str:
    improvement_paths = []
    if context.enable_choose_physopt:
        improvement_paths.append("a directly matching untested mechanism")
    else:
        improvement_paths.append("a matching untested directive hypothesis")
    improvement_paths.append(
        "a directive-specific search style not already tried on this fingerprint"
    )
    if _path_group_action_targeting_enabled(context):
        improvement_paths.append("a meaningful scope change")
    if context.enable_temporary_setup_wns_target:
        improvement_paths.append("a meaningful timing-pressure change")
    return (
        f"Materially different is necessary but not sufficient. Do not choose an action merely because it has a different {_human_join(different_items)}. "
        "Choose another action when current evidence or prior QoR/runtime supports a plausible remaining improvement path for the current fingerprint: "
        + _human_join(improvement_paths)
        + '. If the rationale is mostly "this is different from before," choose stop.'
    )


def _negative_evidence_text(context: LlmPromptContext) -> str:
    coverage_axes = ["mechanisms"]
    if _path_group_action_targeting_enabled(context):
        coverage_axes.append("scopes")
    if context.enable_temporary_setup_wns_target:
        coverage_axes.append("active slack bands")
    continuation_axes = ["a plausible untested mechanism"]
    if context.enable_temporary_setup_wns_target:
        continuation_axes.append("a meaningfully different active slack band")
    if context.enable_choose_physopt:
        continuation_axes.append("a global option/directive that prior attempts did not cover")
    else:
        continuation_axes.append("a directive that prior attempts did not cover")
    subject = (
        "Accepted-neutral broad actions"
        if context.enable_choose_physopt
        else "Accepted-neutral directive actions"
    )
    return (
        f"{subject} are negative evidence only for the {_human_join_and(coverage_axes)} they actually covered on the same recurring fingerprint. They are not proof that all exploration is exhausted. Continue when the next action tests {_human_join(continuation_axes)}. If the remaining choices are weaker or only syntactically different variants of already-neutral attempts, choose stop."
    )


def _coverage_reasoning_text(context: LlmPromptContext) -> str:
    axes = ["endpoint_midpoint_xy", "cell_bbox_tiles", "timing symptom"]
    if _path_group_action_targeting_enabled(context):
        axes.append("scope")
    if context.enable_temporary_setup_wns_target:
        axes.append("active slack band")
    axes.extend(("mechanism", "QoR result"))
    if context.enable_temporary_setup_wns_target:
        return (
            "Reason separately about physical fingerprint, path eligibility, active top-failing path coverage, mechanism coverage, and result. "
            "Vivado mainly optimizes paths near the temporary WNS/top-failing frontier of that action, so eligibility alone is weak coverage evidence for a later limiter if that limiter was not close to the active frontier when the prior action finished and did not appear as the same recurring fingerprint. "
            f"Compare the current {_human_join_and(axes)} against all prior attempts, not only the immediately previous one. If a promoted action changed the worst-path fingerprint, the pre-action fingerprint is evidence for the limiter it moved, and the post-action WNS fingerprint is evidence for the limiter it exposed but did not keep moving. If either fingerprint later reappears, count that prior attempt again as evidence for the recurring limiter."
        )
    return (
        "Reason separately about physical fingerprint, active top-failing path coverage, mechanism coverage, and result. "
        "Vivado mainly optimizes paths near the WNS/top-failing frontier of that action, so a prior action is weak evidence for a later limiter if that limiter was not close to WNS when the prior action finished and did not appear as the same recurring fingerprint. "
        f"Compare the current {_human_join_and(axes)} against all prior attempts, not only the immediately previous one. If a promoted action changed the worst-path fingerprint, the pre-action fingerprint is evidence for the limiter it moved, and the post-action WNS fingerprint is evidence for the limiter it exposed but did not keep moving. If either fingerprint later reappears, count that prior attempt again as evidence for the recurring limiter."
    )


def _temporary_prior_coverage_text(context: LlmPromptContext) -> str:
    mechanism = (
        "a matching documented mechanism"
        if context.enable_choose_physopt
        else "a matching directive mechanism"
    )
    return (
        f"For a previous action with contest WNS W and temporary target T, use C = W - T as only a rough eligibility cutoff. Paths with slack S < C may have been negative under the temporary clock, but phys_opt_design mainly works near the temporary WNS/top-failing tail, not every eligible path. If the current limiter was only eligible but likely far from that prior run's active WNS frontier, treat coverage as weak unless the action used {mechanism} and either moved that same recurring physical/timing fingerprint or left it unchanged."
    )


def _out_of_coverage_text(context: LlmPromptContext) -> str:
    action_path_targeting = _path_group_action_targeting_enabled(context)
    if context.enable_temporary_setup_wns_target and action_path_targeting:
        return "If the current most critical paths were outside the prior action's active slack band, or were not part of a prior scoped group action, then a previously tried mechanism may still be useful because the current limiter was not actually tested by it. Conversely, if the same older fingerprint reappears, prior attempts on that fingerprint remain relevant even after intervening actions exposed different limiters."
    if context.enable_temporary_setup_wns_target:
        return "If the current most critical paths were outside the prior action's active slack band, then a previously tried mechanism may still be useful because the current limiter was not actually tested by it. Conversely, if the same older fingerprint reappears, prior attempts on that fingerprint remain relevant even after intervening actions exposed different limiters."
    if action_path_targeting:
        return "If the current most critical paths were not part of a prior scoped group action, then a previously tried mechanism may still be useful because the current limiter was not actually tested by it. Conversely, if the same older fingerprint reappears, prior attempts on that fingerprint remain relevant even after intervening actions exposed different limiters."
    return ""


def _retry_mechanism_text(context: LlmPromptContext) -> str:
    if not context.enable_choose_physopt:
        reason_parts = []
        if context.enable_temporary_setup_wns_target:
            reason_parts.append("outside the active slack band")
        if context.enable_temporary_setup_wns_target:
            base = (
                "Before retrying or skipping a directive mechanism such as exploration, fanout optimization, replication, retiming, hold fixing, or runtime-optimized cleanup, decide whether that directive hypothesis has been tested on the current recurring fingerprint. If it was tested and produced accepted-neutral or negligible Fmax gain on the same fingerprint, prefer stop unless another directive offers a distinct search style with plausible QoR/runtime upside."
            )
        else:
            base = (
                "Before retrying or skipping a directive mechanism such as exploration, fanout optimization, replication, retiming, hold fixing, or runtime-optimized cleanup, decide whether that directive hypothesis has been tested on the current recurring fingerprint near that action's top-failing frontier. If it was tested and produced accepted-neutral or negligible Fmax gain on the same fingerprint, prefer stop unless another directive offers a distinct search style with plausible QoR/runtime upside. If the action mainly improved or stopped on a different WNS fingerprint, retrying the directive can be reasonable when it now matches the current limiter."
            )
        if not reason_parts:
            return base
        return (
            base
            + f" If it was not tested because the current critical paths were {_human_join(reason_parts)}, retrying that directive hypothesis can be reasonable."
        )
    reason_parts = []
    if _path_group_action_targeting_enabled(context):
        reason_parts.append("out of scope")
    if context.enable_temporary_setup_wns_target:
        reason_parts.append("outside the active slack band")
    prefix = (
        "Before retrying or skipping a mechanism family such as fanout, replication, retiming, routing, placement, restructuring, clock optimization, hold fixing, critical-pin optimization, or critical-cell optimization, decide whether that specific mechanism has been directly tested on the current recurring fingerprint. Do not treat nearby option families as equivalent: critical_pin_opt is not critical_cell_opt, and retiming is not restructuring. "
        if context.enable_temporary_setup_wns_target
        else "Before retrying or skipping a mechanism family such as fanout, replication, retiming, routing, placement, restructuring, clock optimization, hold fixing, critical-pin optimization, or critical-cell optimization, decide whether that specific mechanism has been directly tested on the current recurring fingerprint near that action's top-failing frontier. Do not treat nearby option families as equivalent: critical_pin_opt is not critical_cell_opt, and retiming is not restructuring. "
    )
    if not reason_parts:
        return (
            prefix
            + "If the best symptom-matched mechanism has not been directly tested on this fingerprint, one direct attempt can be reasonable. If direct option-switch mechanisms have already failed or produced negligible gain on the same fingerprint, prefer stop unless an untried directive offers a distinct search style with plausible QoR/runtime upside."
            + (
                ""
                if context.enable_temporary_setup_wns_target
                else " If the prior action mainly improved or stopped on a different WNS fingerprint, retrying the mechanism can be reasonable when it now matches the current limiter."
            )
        )
    return (
        prefix
        + f"If the best symptom-matched mechanism has not been directly tested on this fingerprint because the current critical paths were {_human_join(reason_parts)}, one direct attempt can be reasonable. If direct option-switch mechanisms have already failed or produced negligible gain on the same fingerprint, prefer stop unless an untried directive offers a distinct search style with plausible QoR/runtime upside."
        + (
            ""
            if context.enable_temporary_setup_wns_target
            else " If the prior action mainly improved or stopped on a different WNS fingerprint, retrying the mechanism can be reasonable when it now matches the current limiter."
        )
    )


def _runtime_cost_text(context: LlmPromptContext) -> str:
    action_path_targeting = _path_group_action_targeting_enabled(context)
    cost_axes = ["design size"]
    if action_path_targeting:
        cost_axes.insert(0, "scope")
    if context.enable_temporary_setup_wns_target:
        cost_axes.append("temporary target pressure")
    else:
        cost_axes.append("selected mechanism")
    first = (
        f"Estimate total per-action cost from {_human_join_and(cost_axes)} and previous full-loop and recipe runtimes, then compare it to the remaining seconds. Do not choose an otherwise plausible action if its expected total loop cost risks exceeding the remaining budget."
    )
    savings = []
    if action_path_targeting:
        savings.append("scoping")
    if context.enable_temporary_setup_wns_target:
        savings.append("looser targets")
    if savings:
        continuation_parts = ["the limiter evidence changes"]
        if action_path_targeting:
            continuation_parts.append("the scope changes materially")
        continuation_parts.append("the next action tests a meaningfully different mechanism")
        return (
            first
            + f" {_human_join_and([item.capitalize() if index == 0 else item for index, item in enumerate(savings)])} can save runtime, but repeated overlapping actions with small changes often repay Vivado setup and analysis costs without adding much new search. Prefer one plausible pressure level for the selected mechanism, then continue only if {_human_join(continuation_parts)}."
        )
    return (
        first
        + " Repeated overlapping actions often repay Vivado setup and analysis costs without adding much new search. Continue only if the limiter evidence changes or the next action tests a meaningfully different mechanism."
    )


def _choose_physopt_relationship_text(context: LlmPromptContext) -> str:
    comprehensive_sentence = (
        " ComprehensivePhysOpt is equivalent to a global choose_physopt action with all available option switches selected."
    )
    if _path_group_action_targeting_enabled(context):
        if context.enable_temporary_setup_wns_target:
            return "Global choose_physopt is a valid middle ground between narrow path-group actions and broad directive actions. If evidence calls for a selected mechanism rather than a broad directive, consider global choose_physopt with the option family that best matches the current limiter. Global choose_physopt can make the same negative-slack paths eligible under the chosen temporary target, but selected option switches are restrictive mechanism tests, not equivalent to directive flows. Treat directive results as cautionary evidence, not proof that specific option families were exercised." + comprehensive_sentence
        return "Global choose_physopt is a valid middle ground between narrow path-group actions and broad directive actions. If evidence calls for a selected mechanism rather than a broad directive, consider global choose_physopt with the option family that best matches the current limiter. Selected option switches are restrictive mechanism tests, not equivalent to directive flows. Treat directive results as cautionary evidence, not proof that specific option families were exercised." + comprehensive_sentence
    if context.enable_temporary_setup_wns_target:
        return "choose_physopt is a valid middle ground between plain/default phys_opt_design and broad directive actions. Selected option switches can focus Vivado on the mechanism that best matches the current limiter while often costing less runtime than exploratory directives. choose_physopt can make the same negative-slack paths eligible under the chosen temporary target, but selected option switches are restrictive mechanism tests, not equivalent to directive flows. Treat directive results as cautionary evidence, not proof that specific option families were exercised." + comprehensive_sentence
    return "choose_physopt is a valid middle ground between plain/default phys_opt_design and broad directive actions. Selected option switches can focus Vivado on the mechanism that best matches the current limiter while often costing less runtime than exploratory directives. Selected option switches are restrictive mechanism tests, not equivalent to directive flows. Treat directive results as cautionary evidence, not proof that specific option families were exercised." + comprehensive_sentence


def _choose_physopt_definition_text(context: LlmPromptContext) -> str:
    if _path_group_action_targeting_enabled(context):
        return "choose_physopt runs phys_opt_design with zero or more option switches. Target may be global, most_critical_group, or explicit available groups. If target is global, Vivado may consider timing-critical negative-slack paths globally, but it still mainly works near WNS/top timing problems and does not necessarily optimize every failing path. If options is empty, this is plain/default post-route phys_opt_design. If options are supplied, Vivado runs only those selected optimizations; selected option switches are restrictive, not default-plus-extra."
    return "choose_physopt runs phys_opt_design with zero or more option switches. Vivado may consider timing-critical negative-slack paths globally, but it still mainly works near WNS/top timing problems and does not necessarily optimize every failing path. If options is empty, this is plain/default post-route phys_opt_design. If options are supplied, Vivado runs only those selected optimizations; selected option switches are restrictive, not default-plus-extra."


def _path_group_targeting_guidance_text() -> str:
    return "Use explicit group targeting when selected choose_physopt switches fit the current critical limiter and the selected group or group set has a focused physical/timing hypothesis: route overlap, tile overlap, common geometry, similar limiter type, congestion or pressure evidence, or a recurring fingerprint. Use global scope or a directive when that better matches the current limiter evidence, such as broad fanout/load distribution, broad repeated routing symptoms, retiming evidence, or unclear design-wide symptoms."


def _option_selection_guidance_text() -> str:
    return (
        "Choose option switches by current symptom, not by checklist: routing/placement/critical-pin for routed delay, detour, or LUT pin-delay symptoms; restruct/critical-cell for compact logic-depth or cell/load-clustering symptoms; clock_opt only for meaningful adverse setup skew with enough hold slack; hold-fix options only for hold risk."
    )


def _temporary_wns_text(context: LlmPromptContext) -> str:
    action_path_targeting = _path_group_action_targeting_enabled(context)
    lines = [
        "temporary_setup_wns_target_ns is optional and per-action only. It temporarily changes the contest-clock setup target around phys_opt_design, then restores the original clock constraint before after-timing is recorded.",
        "",
        "Let W be the current contest-clock setup WNS before the action, and let T be temporary_setup_wns_target_ns. The temporary clock shifts setup slack by approximately T - W for paths on that clock. A path with contest-clock slack S appears during phys_opt_design as approximately:",
        "",
        "temporary_slack = S + (T - W)",
        "",
        "The temporary clock estimate only predicts which same-clock setup paths appear negative. Vivado still mainly chooses among negative paths near WNS/top timing problems. Therefore paths are eligible, not guaranteed active, roughly when:",
        "",
        "S < W - T",
        "",
        _temporary_attempt_fields_text(context),
        "",
        "If an action improves WNS enough to meet or nearly meet its temporary target, Vivado may have stopped because the temporary clock looked timing-clean. Treat this as a capped observation: it does not prove the mechanism is exhausted, and it does not prove that a repeat can achieve a larger next improvement. Choose the next target from the current limiter, observed gain per runtime, whether the worst-path fingerprint moved, remaining fixable symptoms, and fixed per-action overhead. Do not prefer a looser, tighter, broader, or narrower follow-up merely because the prior temporary target was met.",
        "",
        "Before choosing a temporary target T, compute the original-slack eligibility cutoff C = W - T, where W is current contest WNS. Paths with original slack worse than C are the paths most likely to remain negative under the temporary clock. A target is selective only if C is still close to the current WNS tail. If C is close to 0 on a design with many failing endpoints, the action is broad even if T looks only slightly more negative than the current WNS. Targets closer to 0 make C more negative and filter toward the WNS tail; more negative targets make C closer to 0 and expose a wider failing tail. Omitting the temporary target keeps the original contest clock for the action.",
        "",
        _temporary_target_choice_text(context),
        "",
        f"For designs that already have positive setup WNS, a negative temporary target tightens the clock to create setup paths for phys_opt_design to optimize. If all current setup WNS is positive and you omit temporary_setup_wns_target_ns, it defaults to an effective temporary target of {DEFAULT_POSITIVE_WNS_TEMPORARY_TARGET_NS:g} ns.",
        "",
    ]
    if action_path_targeting:
        lines.extend(
            (
                "For scoped path-group actions, choose the temporary target by first choosing the desired original-slack cutoff C, then set T = W - C where W is the current contest WNS. Use C to set a useful improvement band for the selected scope: enough pressure to make more than a tiny capped improvement, because very small scoped gains can be lost to fixed per-action overhead and may leave the same selected paths likely to reappear soon as the limiter; but keep the target plausible for the selected mechanism, group slack distribution, prior QoR gains, design size, and remaining runtime so the action does not spend excessive time pushing one scope far beyond the contest-clock benefit. Do not choose a very negative T just because the selected group is far from timing-clean; that makes C closer to 0 and broadens the eligible tail. If the rationale claims a target is focused or bounded, it should compare C = W - T with the selected group slack distribution and expected useful improvement.",
                "",
            )
        )
    else:
        lines.extend(
            (
                "If the top critical path groups have very similar WNS values, treat them as evidence of a broad timing tail rather than a small isolated group problem. Use the temporary target to focus Vivado on the desired slack band across the whole contest clock.",
                "",
            )
        )
    lines.append(_good_temporary_target_text(context))
    return "\n".join(lines)


def _temporary_attempt_fields_text(context: LlmPromptContext) -> str:
    action_path_targeting = _path_group_action_targeting_enabled(context)
    compare_axes = ["similar mechanism"]
    struggle_axes = ["same paths", "mechanism"]
    if action_path_targeting:
        compare_axes.insert(0, "similar scope")
        struggle_axes.insert(1, "scope")
    return (
        "Previous attempts may include temporary_setup_wns_target_effective_ns, delta_worst_slack_ns, and temporary_clock_worst_slack_after_ns. Use these fields only when comparing actions with "
        + _human_join_and(compare_axes)
        + ". temporary_clock_worst_slack_after_ns shows whether that prior action still had setup-violating paths under its own temporary target. Values near or above 0 mean the action may have stopped because the temporary clock looked timing-clean; this does not prove the mechanism is exhausted under a tighter, more negative target. Clearly negative values mean setup pressure remained and Vivado did not close the active paths with that action; for the "
        + _human_join_and(struggle_axes)
        + ", treat this as evidence the mechanism struggled, not as evidence of unused headroom."
    )


def _temporary_target_choice_text(context: LlmPromptContext) -> str:
    if _path_group_action_targeting_enabled(context):
        return "Temporary targets are absolute temporary WNS goals, not relative deltas from current global WNS. Choose them as scope limiters and optimistic stopping points for the selected scope/mechanism: they should keep the intended paths active without assuming the action can close the full gap to the next limiter. The slack distance to the next limiter is an upper bound on useful improvement, not a prediction that the current action can achieve that improvement. Choose a target that is optimistic but plausible for the selected mechanism, design size, runtime budget, and prior observed WNS/Fmax changes."
    return "Temporary targets are absolute temporary WNS goals, not relative deltas from current global WNS. Choose them as optimistic stopping points for the selected mechanism: they should keep the intended paths active without assuming the action can close the full gap to the next limiter. The slack distance to the next limiter is an upper bound on useful improvement, not a prediction that the current action can achieve that improvement. Choose a target that is optimistic but plausible for the selected mechanism, design size, runtime budget, and prior observed WNS/Fmax changes."


def _good_temporary_target_text(context: LlmPromptContext) -> str:
    action_path_targeting = _path_group_action_targeting_enabled(context)
    final_action = (
        "another broad/global action"
        if action_path_targeting
        else "another broad action"
    )
    reevaluate = (
        "re-evaluate scope and mechanism"
        if action_path_targeting
        else "re-evaluate mechanism"
    )
    return (
        "Good temporary target values are design-state dependent. A temporary target controls both pressure on the worst paths and breadth of the eligible tail through C = W - T. Avoid both extremes: targets near 0 can create tiny low-value probes with high fixed per-action overhead, while very negative targets can expose most failing endpoints and spend runtime away from the WNS tail. After a promoted action, choose the next action from the new limiter evidence, observed gain per runtime, and remaining budget. If the limiter changed, "
        + reevaluate
        + ". If the same limiter was likely exposed and gains are diminishing, switch mechanism or stop rather than only changing target. If gains remain material and the same broad symptom remains, "
        + final_action
        + " with a plausible target can be better than a chain of tiny selective actions."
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
            "Sections 6 and 7 already provide group features and route pressure for the current most critical group. You may request extra group features and/or route pressure for other available groups before choosing an action. Only request extra data if it will likely improve the decision. Prefer no extra request. If you request extra data, use the follow-up rationale to summarize what you learned, including relevant xy coordinates and whether the groups appear to share the same limiter type, so later iterations can reuse that conclusion.",
            "",
            "Extra feature request schema:",
            _json_block(schema),
        )
    )


def _response_schema_text(context: LlmPromptContext) -> str:
    action_path_targeting = _path_group_action_targeting_enabled(context)
    parts = [
        "Return exactly one JSON object matching one schema. No markdown. No prose. Anything else is rejected.",
    ]
    if context.enable_choose_physopt:
        physopt_schema: dict[str, Any] = {
            "kind": "choose_physopt",
            "options": ["routing_opt", "placement_opt"],
            "rationale": "Improve the current routed limiter with routing and placement cleanup.",
        }
        if action_path_targeting:
            physopt_schema["target"] = {
                "mode": "groups",
                "group_ids": ["PG_AUTO_0"],
            }
            physopt_schema["rationale"] = (
                "Improve the current worst routed group with routing and placement cleanup."
            )
        if context.enable_temporary_setup_wns_target:
            physopt_schema["temporary_setup_wns_target_ns"] = -0.5
        parts.extend(("", "Physopt:", _json_block(physopt_schema), "Rules:"))
        rule_lines = ["options may be empty."]
        if action_path_targeting:
            rule_lines.insert(
                0,
                "target.mode is one of global, most_critical_group, groups.\nFor groups, group_ids must be a non-empty list from the available group line.\nFor global and most_critical_group, group_ids must be omitted or empty.",
            )
        if context.enable_temporary_setup_wns_target:
            rule_lines.append(
                f"temporary_setup_wns_target_ns is optional and must be in [{TEMPORARY_SETUP_WNS_TARGET_MIN_NS:g}, {TEMPORARY_SETUP_WNS_TARGET_MAX_NS:g}]."
            )
        parts.append("\n".join(rule_lines))
    directive_schema: dict[str, Any] = {
        "kind": "choose_physopt_directive",
        "directive": "Explore",
        "rationale": "Try Explore because the current limiter has broad routing and fanout symptoms.",
    }
    if context.enable_temporary_setup_wns_target:
        directive_schema["temporary_setup_wns_target_ns"] = -0.5
    parts.extend(
        (
            "",
            "Directive physopt:",
            _json_block(directive_schema),
            "Rules:",
            "Directives are case-sensitive.",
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
            _rationale_requirements_text(context),
        )
    )
    if context.debug:
        parts.extend(
            (
                "",
                "Debug mode is active. The optional debug field is not for explaining the selected action; put that in rationale. Use debug only to improve future planner sessions: unclear field meanings, missing data that would change the decision, suspected prompt/schema problems, or custom recipe ideas that would be useful for this design state. If none, set debug to an empty string.",
                "",
                "Every response object may include:",
                _json_block(
                    {
                        "debug": "future-session note about unclear fields, missing decision data, prompt/schema problems, or useful custom recipes/actions"
                    }
                ),
                "The debug field belongs in LLM trace artifacts only and must not become action params.",
            )
        )
    return "\n".join(parts)


def _rationale_requirements_text(context: LlmPromptContext) -> str:
    action_path_targeting = _path_group_action_targeting_enabled(context)
    sentences = [
        "In the rationale, briefly describe what the current worst path or critical region looks like using available evidence: xy coordinates, compact region shape, logic/routing balance, fanout, route pressure, and whether it appears to be the same physical limiter as previous attempts.",
    ]
    if action_path_targeting:
        if context.enable_temporary_setup_wns_target:
            sentences.append(
                "Explain the chosen approach: which prior hypothesis you are keeping or rejecting, what mechanism you are testing now, why the selected scope or group set matches the physical/timing evidence, why the temporary target is appropriate, and what result would make you stop or change direction next."
            )
        else:
            sentences.append(
                "Explain the chosen approach: which prior hypothesis you are keeping or rejecting, what mechanism you are testing now, why the selected scope or group set matches the physical/timing evidence, and what result would make you stop or change direction next."
            )
    else:
        approach_parts = ["what mechanism you are testing now"]
        if context.enable_temporary_setup_wns_target:
            approach_parts.append("why the temporary target is appropriate")
        sentences.append(
            "Explain the chosen approach: which prior hypothesis you are keeping or rejecting, "
            + _human_join_and(approach_parts)
            + ", and what result would make you stop or change direction next."
        )
    coverage_parts = ["the same recurring physical/timing fingerprint"]
    if action_path_targeting:
        coverage_parts.append("the same scope")
    if context.enable_temporary_setup_wns_target:
        coverage_parts.append("the same eligible paths")
        coverage_parts.append("the same active slack band")
    else:
        coverage_parts.append("the same current/top-failing paths")
    coverage_parts.append(
        "the same specific mechanism"
        if context.enable_choose_physopt
        else "the same directive mechanism"
    )
    sentences.append(
        "When choosing after prior attempts, compare the current fingerprint against all prior fingerprints. Explain whether relevant prior actions covered "
        + _human_join_and(coverage_parts)
        + "."
    )
    if context.enable_temporary_setup_wns_target:
        struggle_axes = ["same paths", "mechanism"]
        if action_path_targeting:
            struggle_axes.insert(1, "scope")
        repeat_axes = ["mechanism", "temporary target"]
        if action_path_targeting:
            repeat_axes.insert(0, "scope")
        sentences.extend(
            (
                "When evaluating prior attempts, if an action improved Fmax/WNS and met or nearly met its temporary target, treat that as a capped observation and justify the follow-up from gain per runtime, limiter movement, remaining symptoms, and per-action overhead.",
                "If a prior action left temporary_clock_worst_slack_after_ns clearly negative, say whether the "
                + _human_join_and(struggle_axes)
                + " struggled under that pressure and why any repeat is still justified.",
                "Do not argue for a more negative target merely because the prior target was met.",
                "When selecting temporary_setup_wns_target_ns, justify both temporary pressure and eligible-tail breadth. T is the temporary violation left on the current worst paths; C = W - T is the original-slack cutoff for the eligible tail. A narrow or moderate C is not by itself a good target. If T is close to 0, the action is a tiny-pressure probe and should be chosen only when a tiny improvement is worth the fixed per-action overhead.",
                "Do not claim a prior mechanism was \"not exhausted\" merely because temporary_clock_worst_slack_after_ns remained negative; explain what changes in "
                + _human_join_and(repeat_axes)
                + " make the next action more than a repeat.",
            )
        )
    else:
        sentences.append(
            "Explain what changes in evidence or mechanism make the next action more than a repeat."
        )
    final_evidence_parts = ["prior coordinates", "previous rationale", "previous QoR"]
    if action_path_targeting:
        final_evidence_parts.insert(0, "prior scope")
    if context.enable_temporary_setup_wns_target:
        final_evidence_parts.append("temporary WNS target")
    sentences.append(
        "Use "
        + _human_join_and(final_evidence_parts)
        + ", and not only directive/action names."
    )
    revision_evidence = ["later results", "coordinates", "QoR"]
    if context.enable_temporary_setup_wns_target:
        revision_evidence.insert(2, "slack bands")
    sentences.append(
        "Treat previous rationales as hypotheses, not facts: keep reasoning that is still supported by current features and outcomes, but revise or discard prior assumptions when "
        + _human_join(revision_evidence)
        + " show they were wrong."
    )
    return " ".join(sentences)


def _previous_attempts(
    attempts: Sequence[Mapping[str, Any]],
    *,
    include_temporary: bool = True,
    include_choose_physopt: bool = True,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for attempt in attempts:
        sanitized = _sanitize_previous_attempt(
            attempt,
            include_temporary=include_temporary,
            include_choose_physopt=include_choose_physopt,
        )
        if sanitized:
            result.append(sanitized)
    return result


def _sanitize_previous_attempt(
    attempt: Mapping[str, Any],
    *,
    include_temporary: bool = True,
    include_choose_physopt: bool = True,
) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, value in attempt.items():
        if key in _DROP_PREVIOUS_ATTEMPT_KEYS:
            continue
        if not include_temporary and _is_temporary_target_key(str(key)):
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
        if (
            not include_choose_physopt
            and text_key == "rationale"
            and _previous_attempt_uses_choose_physopt(attempt)
        ):
            continue
        sanitized_value = _sanitize_prompt_payload(
            value,
            preserve_params=True,
            drop_path_count=True,
        )
        if not include_temporary:
            sanitized_value = _drop_temporary_target_payload(sanitized_value)
        if not include_choose_physopt:
            sanitized_value = _drop_choose_physopt_payload(sanitized_value)
        sanitized[text_key] = sanitized_value
    return _ordered_previous_attempt(sanitized, include_temporary=include_temporary)


def _ordered_previous_attempt(
    attempt: Mapping[str, Any],
    *,
    include_temporary: bool = True,
) -> dict[str, Any]:
    priority = (
        "iteration",
        "action_id",
        "outcome",
        "params",
        "full_controller_loop_runtime_sec",
        "recipe_runtime_sec",
        "delta_fmax_mhz",
        "delta_worst_slack_ns",
        "temporary_setup_wns_target_effective_ns",
        "temporary_clock_worst_slack_after_ns",
        "global_before",
        "global_after",
        "rationale",
        "neutral_result_note",
        "rejection_reason",
        "post_action_note",
        "tool_failure_detail",
        "tool_failure_note",
        "custom_followup_result",
        "detour_move_apply_summary",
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
    if include_temporary and "temporary_clock_worst_slack_after_ns" not in remaining:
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


def _human_join(items: Sequence[str]) -> str:
    return _human_join_with(items, "or")


def _human_join_and(items: Sequence[str]) -> str:
    return _human_join_with(items, "and")


def _human_join_with(items: Sequence[str], conjunction: str) -> str:
    clean = [item for item in items if isinstance(item, str) and item]
    if not clean:
        return ""
    if len(clean) == 1:
        return clean[0]
    if len(clean) == 2:
        return f"{clean[0]} {conjunction} {clean[1]}"
    return ", ".join(clean[:-1]) + f", {conjunction} {clean[-1]}"


def _is_temporary_target_key(key: str) -> bool:
    return key.startswith("temporary_") or key == "temporary_setup_wns_target_ns"


def _drop_temporary_target_payload(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _drop_temporary_target_payload(item)
            for key, item in value.items()
            if not _is_temporary_target_key(str(key))
        }
    if isinstance(value, list):
        return [_drop_temporary_target_payload(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_drop_temporary_target_payload(item) for item in value)
    return value


def _drop_choose_physopt_payload(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _drop_choose_physopt_payload(item)
            for key, item in value.items()
            if str(key) != "physopt_options"
        }
    if isinstance(value, list):
        return [_drop_choose_physopt_payload(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_drop_choose_physopt_payload(item) for item in value)
    return value


def _previous_attempt_uses_choose_physopt(attempt: Mapping[str, Any]) -> bool:
    action_id = attempt.get("action_id")
    if isinstance(action_id, str) and action_id == "physopt.design":
        return True
    params = attempt.get("params")
    return isinstance(params, Mapping) and "physopt_options" in params


def _sanitize_prompt_payload(
    value: Any,
    *,
    preserve_params: bool = False,
    drop_path_count: bool = False,
    drop_utilization_fraction: bool = False,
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
            if drop_utilization_fraction and text_key == "utilization_fraction":
                continue
            result[text_key] = _sanitize_prompt_payload(
                item,
                preserve_params=preserve_params,
                drop_path_count=drop_path_count,
                drop_utilization_fraction=drop_utilization_fraction,
            )
        return result
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [
            _sanitize_prompt_payload(
                item,
                preserve_params=preserve_params,
                drop_path_count=drop_path_count,
                drop_utilization_fraction=drop_utilization_fraction,
            )
            for item in value
        ]
    return value


def _section(title: str, body: str) -> str:
    return f"## {title}\n\n{body.strip()}"


_PROMPT_JSON_SIGNATURE_ORDERS: tuple[tuple[frozenset[str], tuple[str, ...]], ...] = (
    (
        frozenset(("reference_group_id", "relationships")),
        ("reference_group_id", "relationships"),
    ),
    (
        frozenset(("candidate_group_id", "candidate_group_wns_ns")),
        (
            "candidate_group_id",
            "candidate_group_wns_ns",
            "candidate_group_best_slack_ns",
            "candidate_group_path_count",
            "candidate_group_endpoint_midpoint_xy",
            "candidate_group_cell_bbox_tiles",
            "shared_pip_count",
            "shared_tile_count",
            "candidate_pip_fraction",
            "reference_pip_fraction",
        ),
    ),
    (
        frozenset(("candidate_group_id", "group_timing")),
        (
            "candidate_group_id",
            "worst_path",
            "worst_path_geometry",
            "worst_path_routing",
            "group",
            "group_timing",
            "group_geometry",
            "group_routing",
        ),
    ),
    (
        frozenset(("worst_slack_ns", "best_slack_ns")),
        (
            "worst_slack_ns",
            "best_slack_ns",
            "median_slack_ns",
            "tns_ns",
            "path_count",
            "failing_path_count",
            "logic_levels",
            "logic_delay_percent",
            "net_delay_percent",
            "setup_clock_skew_ns",
            "hold_slack_min_ns",
        ),
    ),
    (
        frozenset(("slack_ns", "datapath_delay_ns")),
        (
            "slack_ns",
            "requirement_ns",
            "datapath_delay_ns",
            "logic_delay_ns",
            "net_delay_ns",
            "logic_delay_percent",
            "net_delay_percent",
            "logic_levels",
            "setup_clock_skew_ns",
            "hold_slack_min_ns",
        ),
    ),
    (
        frozenset(("launch_data_pin_xy", "endpoint_midpoint_xy")),
        (
            "launch_data_pin_xy",
            "capture_data_pin_centroid_xy",
            "capture_data_pin_spread_tiles",
            "capture_endpoint_pin_count",
            "endpoint_midpoint_xy",
            "source_to_capture_centroid_distance_tiles",
            "cell_bbox_tiles",
            "logic_placement_balance",
            "interior_logic_centroid_xy",
            "hard_block_endpoint_mix",
        ),
    ),
    (
        frozenset(("xmin", "xmax", "ymin", "ymax")),
        ("xmin", "xmax", "ymin", "ymax", "area_tiles2"),
    ),
    (
        frozenset(("min_x", "max_x", "min_y", "max_y")),
        ("min_x", "max_x", "min_y", "max_y", "area_tiles2"),
    ),
    (
        frozenset(("candidate_group_id", "route_utilization_bbox_tiles")),
        (
            "candidate_group_id",
            "route_utilization_bbox_tiles",
            "routing_pip_utilization",
            "sliding_window_pip_utilization",
        ),
    ),
)

_PROMPT_JSON_GENERAL_ORDER: tuple[str, ...] = (
    "candidate_group_id",
    "kind",
    "group_id",
    "reference_group_id",
    "iteration",
    "action_id",
    "outcome",
    "params",
    "full_controller_loop_runtime_sec",
    "recipe_runtime_sec",
    "directive",
    "options",
    "target",
    "mode",
    "group_ids",
    "rationale",
    "debug",
    "remaining_seconds",
    "previous_action_runtimes",
    "previous_attempts",
    "global_before",
    "global_after",
    "temporary_setup_wns_target_ns",
    "temporary_setup_wns_target_effective_ns",
    "temporary_clock_worst_slack_after_ns",
    "delta_fmax_mhz",
    "delta_worst_slack_ns",
    "rejection_reason",
    "post_action_note",
    "critical_region_summary",
    "pre_action_worst_fingerprint",
    "post_action_worst_fingerprint",
    "worst_path",
    "worst_path_geometry",
    "worst_path_routing",
    "group",
    "group_timing",
    "group_geometry",
    "group_routing",
    "clocking",
    "implementation_state",
    "timing",
    "design_size",
    "setup",
    "hold",
    "wns_ns",
    "worst_slack_ns",
    "best_slack_ns",
    "median_slack_ns",
    "tns_ns",
    "fmax_mhz",
    "num_failing_endpoints",
    "path_count",
    "failing_path_count",
    "logic_levels",
    "logic_delay_percent",
    "net_delay_percent",
    "setup_clock_skew_ns",
    "hold_slack_min_ns",
    "endpoint_midpoint_xy",
    "launch_data_pin_xy",
    "capture_data_pin_centroid_xy",
    "capture_endpoint_pin_count",
    "capture_data_pin_spread_tiles",
    "cell_bbox_tiles",
    "xmin",
    "xmax",
    "ymin",
    "ymax",
    "min_x",
    "max_x",
    "min_y",
    "max_y",
    "area_tiles2",
    "interior_logic_centroid_xy",
    "logic_placement_balance",
    "source_to_capture_centroid_distance_tiles",
    "hard_block_endpoint_mix",
    "fanout",
    "max_branch_fanout",
    "branch_count",
    "detour_ratio",
    "routed_length_tiles",
    "route_tile_count",
    "route_pip_count",
    "route_utilization_bbox_tiles",
    "routing_pip_utilization",
    "sliding_window_pip_utilization",
    "relationships",
    "candidate_group_wns_ns",
    "candidate_group_best_slack_ns",
    "candidate_group_path_count",
    "candidate_group_endpoint_midpoint_xy",
    "candidate_group_cell_bbox_tiles",
    "shared_pip_count",
    "shared_tile_count",
    "candidate_pip_fraction",
    "reference_pip_fraction",
    "max",
    "p90",
    "median",
    "min",
    "total",
    "available_pip_count",
    "used_pip_count",
    "used_pip_fraction",
    "unique_routed_net_count",
    "include_group_features",
    "include_route_pressure",
    "extra_feature_responses",
)


def _json_block(payload: Any, *, sort_keys: bool = False) -> str:
    try:
        return json.dumps(
            _order_prompt_json_payload(payload),
            indent=2,
            sort_keys=sort_keys,
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("payload is not JSON serializable") from exc


def _order_prompt_json_payload(value: Any) -> Any:
    if isinstance(value, Mapping):
        ordered: dict[str, Any] = {}
        normalized = {str(key): item for key, item in value.items()}
        text_keys = list(normalized.keys())
        text_key_set = set(text_keys)
        priority: tuple[str, ...] = ()
        for required_keys, candidate_order in _PROMPT_JSON_SIGNATURE_ORDERS:
            if required_keys.issubset(text_key_set):
                priority = candidate_order
                break
        ordered_keys: list[str] = []
        for key in (*priority, *_PROMPT_JSON_GENERAL_ORDER):
            if key in text_key_set and key not in ordered_keys:
                ordered_keys.append(key)
        ordered_keys.extend(sorted(key for key in text_keys if key not in ordered_keys))
        for key in ordered_keys:
            ordered[key] = _order_prompt_json_payload(normalized[key])
        return ordered
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_order_prompt_json_payload(item) for item in value]
    return value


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
    "routing_opt": "post-route rerouting on timing-critical nets; use for net-delay or detour-dominated limiters",
    "critical_pin_opt": "focused LUT input pin remapping/pin-swapping on timing-critical paths; useful as a low-risk cleanup option when critical paths include LUT/logic levels",
    "hold_fix": "hold-violation repair by adding data-path delay; use for hold problems, not generic Fmax improvement",
    "aggressive_hold_fix": "stronger hold-violation repair; use for serious hold risk",
    "clock_opt": "useful-skew clock optimization; consider only when adverse setup skew is a material limiter and hold margin is sufficient",
    "restruct_opt": "LUT/logic restructuring to reduce logic levels or critical logic delay",
    "placement_opt": "placement movement on timing-critical paths to reduce wire delay",
    "critical_cell_opt": "cell replication on timing-critical nets or failing paths; high fanout is helpful evidence but not required",
}

_DIRECTIVE_DESCRIPTIONS = {
    "ComprehensivePhysOpt": "broad non-directive phys_opt_design strategy for general post-route cleanup across routing, placement, logic, clock-skew, pin, and cell-level optimizations; distinct from Explore/AggressiveExplore directive searches",
    "Explore": "broad global multi-pass directive search using an Explore-specific algorithm mix, including replication for very high fanout nets; prefer before AggressiveExplore for early broad exploration",
    "AggressiveExplore": "broad global multi-pass directive search using a different AggressiveExplore-specific algorithm mix with more aggressive QoR goals",
    "ExploreWithHoldFix": "broad exploration plus hold violation fixing; use mainly when hold risk matters",
    "ExploreWithAggressiveHoldFix": "broad exploration plus stronger hold fixing; use mainly for serious hold risk",
    "AddRetime": "default phys_opt_design flow with retiming; consider for register-bound or logic-depth limiters without strong replication/hard-block evidence",
    "AlternateFlowWithRetiming": "alternate broad flow with aggressive replication, DSP/BRAM optimization, and retiming; consider when logic-depth/retiming evidence overlaps hard-block or high-load symptoms",
    "AlternateReplication": "alternate critical-cell replication strategy; consider when load/critical-cell replication remains plausible but the issue is not purely high fanout",
    "AggressiveFanoutOpt": "aggressive fanout-focused optimization; consider for high-fanout or load-distribution limiters where fanout is the clearest symptom",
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
    "seed_path_id",
    "target_label",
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
