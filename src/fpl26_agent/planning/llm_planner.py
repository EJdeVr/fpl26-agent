from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from fpl26_agent.llm.clients import LlmBackend, LlmRequest, LlmResponse
from fpl26_agent.llm.prompt_builder import (
    LLM_PROMPT_SCHEMA_VERSION,
    PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP,
    PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP_LIGHT,
    PROMPT_MODE_FULL,
    PROMPT_MODE_NO_TEMP_NO_PATH_CHOOSE,
    LlmPromptContext,
    available_group_ids_from_group_index,
    build_prompt_history_entry,
    render_conversation_prompt,
    render_llm_prompt,
)
from fpl26_agent.llm.schemas import (
    ChooseActionIntent,
    ChoosePhysoptDirectiveIntent,
    ChoosePhysoptIntent,
    LlmIntent,
    LlmIntentDecodeError,
    RequestMoreFeaturesIntent,
    RequestRecipeOpportunitiesIntent,
    StopIntent,
    decode_llm_intent,
)
from fpl26_agent.planner_boundary.action_gateway import ActionGateway
from fpl26_agent.planner_boundary.dispatcher import PlannerBoundaryDispatcher
from fpl26_agent.planner_boundary.feature_gateway import FeatureGateway
from fpl26_agent.planner_boundary.requests import (
    BoundaryRegisteredActionRequest,
    BoundaryPhysoptDirectiveRequest,
    BoundaryPhysoptRequest,
    GetGlobalFeatures,
    GetMostCriticalGroupFeatures,
    GetOverlapSummaryWithGroupContext,
    GetPathGroupFeatures,
    GetRoutePressureFeatures,
    ListPathGroups,
    PhysoptTarget,
    PlannerBoundaryRequest,
    decode_planner_boundary_request,
    request_kind,
)
from fpl26_agent.planner_boundary.responses import PlannerBoundaryResponse
from fpl26_agent.planning.attempt_summary import summarize_previous_attempts
from fpl26_agent.planning.base import ActionPlanner, PlannerDecision, PlanningRequest


TraceSink = Callable[[Mapping[str, Any]], None]
ArtifactSink = Callable[[Mapping[str, Any]], Mapping[str, Any] | None]

_TRANSIENT_BACKEND_FAILURE_PREFIXES = ("codex_cli_timeout_after_",)
_TRANSIENT_BACKEND_RETRY_LIMIT = 1


@dataclass
class LlmPlanner(ActionPlanner):
    backend: LlmBackend
    action_registry: Any
    llm_config: Any
    trace_sink: TraceSink | None = None
    artifact_sink: ArtifactSink | None = None

    def choose(self, request: PlanningRequest) -> PlannerDecision:
        trace = _TraceBuilder(backend=_backend_name(self.backend))
        if request.feature_provider is None:
            return self._invalid("llm planner requires FeatureProvider", trace)

        dispatcher = PlannerBoundaryDispatcher(
            FeatureGateway(request.feature_provider),
            ActionGateway(request.feature_provider, self.action_registry),
        )

        initial = self._initial_features(dispatcher, trace)
        if initial.failure_reason is not None:
            return self._invalid(initial.failure_reason, trace)

        prompt_context = self._prompt_context(
            request=request,
            initial=initial,
            extra_feature_responses=(),
            feature_request_round_index=0,
        )
        prompt_window = _windowed_initial_prompt_context(
            prompt_context,
            self.llm_config,
        )
        prompt_context = prompt_window.context
        trace.prompt_window = prompt_window.to_json_dict()
        conversation = _Conversation(
            initial_prompt=prompt_window.prompt,
            capabilities=_prompt_capabilities(self.llm_config),
        )
        feature_cache: dict[tuple[str, bool, bool], Mapping[str, Any]] = {}
        feature_request_rounds = 0
        feature_request_followups = 0
        action_correction_followups = 0
        max_feature_rounds = _feature_request_round_limit(self.llm_config)

        while True:
            if len(conversation.backend_turns) > _max_conversation_backend_turns(
                max_feature_rounds
            ):
                self._set_trace_prompt_history(trace, prompt_context, conversation)
                return self._invalid("llm planner conversation turn limit exceeded", trace)
            decoded = self._call_and_decode_with_corrections(
                conversation,
                trace,
                planning_request=request,
                feature_request_round_index=feature_request_rounds,
            )
            if decoded.failure_reason is not None:
                self._set_trace_prompt_history(trace, prompt_context, conversation)
                return self._invalid(decoded.failure_reason, trace)
            intent = decoded.intent
            if intent is None:
                self._set_trace_prompt_history(trace, prompt_context, conversation)
                return self._invalid("llm planner produced no intent", trace)

            if isinstance(intent, RequestMoreFeaturesIntent):
                feature_result = self._handle_feature_request(
                    dispatcher=dispatcher,
                    intent=intent,
                    trace=trace,
                    cache=feature_cache,
                    feature_request_rounds=feature_request_rounds,
                    max_rounds=max_feature_rounds,
                )
                if feature_result.failure_reason is not None:
                    self._set_trace_prompt_history(trace, prompt_context, conversation)
                    return self._invalid(feature_result.failure_reason, trace)
                if feature_result.counts_as_round:
                    feature_request_rounds += 1
                    trace.feature_request_rounds = feature_request_rounds
                else:
                    feature_request_followups += 1
                    if feature_request_followups > _max_soft_feature_followups():
                        self._set_trace_prompt_history(
                            trace,
                            prompt_context,
                            conversation,
                        )
                        return self._stop(
                            "feature request budget exhausted; no final action selected",
                            trace,
                        )
                conversation.add_controller_message(
                    feature_result.message,
                    kind=feature_result.message_kind,
                )
                self._record_controller_message(
                    conversation.messages[-1],
                    trace,
                    planning_request=request,
                    feature_request_round_index=feature_request_rounds,
                    call_index=len(trace.llm_calls),
                )
                continue
            if isinstance(intent, RequestRecipeOpportunitiesIntent):
                feature_result = self._handle_recipe_opportunity_request(
                    dispatcher=dispatcher,
                    intent=intent,
                    trace=trace,
                    feature_request_rounds=feature_request_rounds,
                    max_rounds=max_feature_rounds,
                )
                if feature_result.failure_reason is not None:
                    self._set_trace_prompt_history(trace, prompt_context, conversation)
                    return self._invalid(feature_result.failure_reason, trace)
                if feature_result.counts_as_round:
                    feature_request_rounds += 1
                    trace.feature_request_rounds = feature_request_rounds
                else:
                    feature_request_followups += 1
                    if feature_request_followups > _max_soft_feature_followups():
                        self._set_trace_prompt_history(
                            trace,
                            prompt_context,
                            conversation,
                        )
                        return self._stop(
                            "feature request budget exhausted; no final action selected",
                            trace,
                        )
                conversation.add_controller_message(
                    feature_result.message,
                    kind=feature_result.message_kind,
                )
                self._record_controller_message(
                    conversation.messages[-1],
                    trace,
                    planning_request=request,
                    feature_request_round_index=feature_request_rounds,
                    call_index=len(trace.llm_calls),
                )
                continue

            feature_request_followups = 0
            self._set_trace_prompt_history(trace, prompt_context, conversation)
            decision_result = self._decision_from_final_intent(
                dispatcher,
                intent,
                trace,
            )
            if decision_result.decision is not None:
                trace.feature_request_rounds = feature_request_rounds
                return decision_result.decision
            action_correction_followups += 1
            if action_correction_followups > _max_action_correction_followups():
                self._set_trace_prompt_history(trace, prompt_context, conversation)
                return self._invalid(
                    decision_result.failure_reason or "llm action correction limit exceeded",
                    trace,
                )
            conversation.add_controller_message(
                _action_validation_followup_text(
                    error=decision_result.failure_reason or "action validation failed",
                    capabilities=conversation.capabilities,
                    debug=_llm_debug(self.llm_config),
                ),
                kind="action_validation_error",
            )
            self._record_controller_message(
                conversation.messages[-1],
                trace,
                planning_request=request,
                feature_request_round_index=feature_request_rounds,
                call_index=len(trace.llm_calls),
            )

    def _initial_features(
        self,
        dispatcher: PlannerBoundaryDispatcher,
        trace: _TraceBuilder,
    ) -> "_InitialFeatures":
        global_response = _dispatch_required(dispatcher, GetGlobalFeatures(), trace)
        global_features = _response_payload_or_unavailable(
            global_response,
            feature_name="global_features",
        )

        group_response = _dispatch_required(dispatcher, ListPathGroups(), trace)
        group_index = _response_payload_or_unavailable(
            group_response,
            feature_name="path_group_index",
        )

        most_critical_response = _dispatch_required(
            dispatcher,
            GetMostCriticalGroupFeatures(),
            trace,
        )
        most_critical_group = _response_payload_or_unavailable(
            most_critical_response,
            feature_name="most_critical_group_features",
        )

        overlap_response = _dispatch_required(
            dispatcher,
            GetOverlapSummaryWithGroupContext(),
            trace,
        )
        overlap_summary = _response_payload_or_unavailable(
            overlap_response,
            feature_name="overlap_summary_with_group_context",
        )

        most_critical_group_id = _most_critical_group_id(most_critical_group)
        route_pressure_payload: Mapping[str, Any] | None = None
        if most_critical_group_id is not None:
            route_response = _dispatch_required(
                dispatcher,
                GetRoutePressureFeatures(
                    group_id=most_critical_group_id,
                    expansion_tiles=3,
                    window_size_tiles=None,
                    max_regions=None,
                ),
                trace,
            )
            route_pressure_payload = _response_payload_or_unavailable(
                route_response,
                feature_name="most_critical_route_pressure",
            )

        return _InitialFeatures(
            global_features=global_features,
            group_index=group_index,
            most_critical_group_features=most_critical_group,
            most_critical_route_pressure=route_pressure_payload,
            overlap_summary_with_group_context=overlap_summary,
            available_group_ids=available_group_ids_from_group_index(group_index),
        )

    def _prompt_context(
        self,
        *,
        request: PlanningRequest,
        initial: "_InitialFeatures",
        extra_feature_responses: tuple[Mapping[str, Any], ...],
        feature_request_round_index: int,
    ) -> LlmPromptContext:
        planning_context = request.planning_context if isinstance(request.planning_context, Mapping) else {}
        runtime_stop_policy = _runtime_stop_policy(planning_context)
        return LlmPromptContext(
            iteration_index=request.iteration_index,
            remaining_seconds=request.remaining_seconds,
            prompt_mode=_prompt_mode_name(self.llm_config),
            is_last_no_promotion_attempt=bool(
                runtime_stop_policy.get(
                    "is_last_no_promotion_attempt",
                    planning_context.get("is_last_no_promotion_attempt", False),
                )
            ),
            no_promotion_attempt_limit=_optional_int(
                runtime_stop_policy.get(
                    "no_promotion_attempt_limit",
                    planning_context.get("no_promotion_attempt_limit"),
                )
            ),
            attempts_since_last_promotion=_optional_int(
                runtime_stop_policy.get(
                    "attempts_since_last_promotion",
                    planning_context.get("attempts_since_last_promotion"),
                )
            ),
            global_features=initial.global_features,
            available_group_ids=initial.available_group_ids,
            most_critical_group_features=initial.most_critical_group_features,
            most_critical_route_pressure=initial.most_critical_route_pressure,
            overlap_summary_with_group_context=initial.overlap_summary_with_group_context,
            previous_attempts=summarize_previous_attempts(request.previous_attempts),
            extra_feature_responses=extra_feature_responses,
            feature_request_round_index=feature_request_round_index,
            debug=_llm_debug(self.llm_config),
            enable_temporary_setup_wns_target=_effective_prompt_flags(
                self.llm_config
            )[0],
            enable_path_group_targeting=_effective_prompt_flags(self.llm_config)[1],
            enable_choose_physopt=_effective_prompt_flags(self.llm_config)[2],
            prompt_history=_prompt_history_entries(
                planning_context.get("llm_prompt_history")
            ),
        )

    def _call_backend(
        self,
        conversation: "_Conversation",
        trace: "_TraceBuilder",
        *,
        planning_request: PlanningRequest,
        feature_request_round_index: int,
    ) -> "_BackendCall":
        prompt = conversation.backend_prompt()
        llm_request = LlmRequest(
            prompt=prompt,
            timeout_sec=_prompt_timeout_sec(self.llm_config),
            debug=_llm_debug(self.llm_config),
            reasoning_effort=_reasoning_effort(self.llm_config),
        )
        call_index = trace.add_prompt(
            prompt,
            turn_kind=conversation.next_turn_kind,
            conversation_messages=conversation.messages_json(),
        )
        prompt_artifact = self._write_artifact(
            {
                "event": "prompt",
                "backend": trace.backend,
                "iteration_index": planning_request.iteration_index,
                "scenario_id": planning_request.scenario_id,
                "benchmark_id": planning_request.benchmark_id,
                "call_index": call_index,
                "feature_request_round": feature_request_round_index,
                "prompt_hash": trace.prompt_hashes[-1],
                "prompt": prompt,
                "turn_kind": conversation.next_turn_kind,
                "conversation_messages": conversation.messages_json(),
            }
        )
        if prompt_artifact:
            trace.set_prompt_artifact(call_index, prompt_artifact)
        response = self.backend.complete(llm_request)
        trace.add_response(response)
        return _BackendCall(call_index=call_index, response=response)

    def _call_and_decode_with_corrections(
        self,
        conversation: "_Conversation",
        trace: "_TraceBuilder",
        *,
        planning_request: PlanningRequest,
        feature_request_round_index: int,
    ) -> "_DecodedIntentResult":
        correction_attempt = 0
        transient_backend_retries = 0
        while True:
            backend_call = self._call_backend(
                conversation,
                trace,
                planning_request=planning_request,
                feature_request_round_index=feature_request_round_index,
            )
            response = backend_call.response
            if response.failure_reason:
                self._record_response_artifact(
                    backend_call,
                    trace,
                    planning_request=planning_request,
                    feature_request_round_index=feature_request_round_index,
                    error=response.failure_reason,
                )
                if (
                    _is_transient_backend_failure(response.failure_reason)
                    and transient_backend_retries < _TRANSIENT_BACKEND_RETRY_LIMIT
                ):
                    transient_backend_retries += 1
                    continue
                return _DecodedIntentResult(failure_reason=response.failure_reason)
            conversation.add_assistant_message(response.raw_text)
            try:
                intent = decode_llm_intent(
                    response.raw_text,
                    debug=_llm_debug(self.llm_config),
                )
            except LlmIntentDecodeError as exc:
                error = f"llm intent decode failed: {exc}"
                self._record_response_artifact(
                    backend_call,
                    trace,
                    planning_request=planning_request,
                    feature_request_round_index=feature_request_round_index,
                    error=error,
                )
                correction_attempt += 1
                correction_text = _correction_text(
                    raw_response=response.raw_text,
                    error=str(exc),
                    correction_attempt=correction_attempt,
                    debug=_llm_debug(self.llm_config),
                    capabilities=conversation.capabilities,
                )
                trace.add_correction(
                    error=error,
                    correction_attempt=correction_attempt,
                    correction_kind=_correction_kind(response.raw_text, str(exc)),
                )
                conversation.add_controller_message(
                    correction_text,
                    kind="decode_correction",
                )
                self._record_controller_message(
                    conversation.messages[-1],
                    trace,
                    planning_request=planning_request,
                    feature_request_round_index=feature_request_round_index,
                    call_index=len(trace.llm_calls),
                )
                continue
            trace.set_decoded_intent(intent)
            self._record_response_artifact(
                backend_call,
                trace,
                planning_request=planning_request,
                feature_request_round_index=feature_request_round_index,
                decoded_intent=intent.to_json_dict(),
                error=None,
            )
            return _DecodedIntentResult(intent=intent)

    def _record_response_artifact(
        self,
        backend_call: "_BackendCall",
        trace: "_TraceBuilder",
        *,
        planning_request: PlanningRequest,
        feature_request_round_index: int,
        decoded_intent: Mapping[str, Any] | None = None,
        error: str | None,
    ) -> None:
        response = backend_call.response
        response_artifact = self._write_artifact(
            {
                "event": "response",
                "backend": response.backend_name,
                "iteration_index": planning_request.iteration_index,
                "scenario_id": planning_request.scenario_id,
                "benchmark_id": planning_request.benchmark_id,
                "call_index": backend_call.call_index,
                "feature_request_round": feature_request_round_index,
                "raw_response_hash": trace.raw_response_hashes[-1],
                "raw_response": response.raw_text,
                "duration_sec": response.duration_sec,
                "exit_status": response.exit_status,
                "failure_reason": response.failure_reason,
                "backend_metadata": _backend_metadata_without_reasoning(
                    response.metadata
                ),
                "reasoning_text": _response_reasoning_text(response),
                "decoded_intent": decoded_intent,
                "error": error,
            }
        )
        if response_artifact:
            trace.set_response_artifact(backend_call.call_index, response_artifact)

    def _record_controller_message(
        self,
        message: "_ConversationMessage",
        trace: "_TraceBuilder",
        *,
        planning_request: PlanningRequest,
        feature_request_round_index: int,
        call_index: int,
    ) -> None:
        artifact = self._write_artifact(
            {
                "event": "controller_message",
                "backend": trace.backend,
                "iteration_index": planning_request.iteration_index,
                "scenario_id": planning_request.scenario_id,
                "benchmark_id": planning_request.benchmark_id,
                "call_index": call_index,
                "feature_request_round": feature_request_round_index,
                "message": message.content,
                "message_role": message.role,
                "message_kind": message.kind,
                "conversation_messages": [message.to_json_dict()],
            }
        )
        trace.add_controller_message(message, artifact)

    def _write_artifact(self, payload: Mapping[str, Any]) -> Mapping[str, Any] | None:
        if self.artifact_sink is None:
            return None
        return self.artifact_sink(payload)

    def _handle_feature_request(
        self,
        *,
        dispatcher: PlannerBoundaryDispatcher,
        intent: RequestMoreFeaturesIntent,
        trace: "_TraceBuilder",
        cache: dict[tuple[str, bool, bool], Mapping[str, Any]],
        feature_request_rounds: int,
        max_rounds: int,
    ) -> "_FeatureRequestHandlingResult":
        request_payload = intent.to_json_dict()
        cached_records = _cached_feature_records(intent, cache)
        if cached_records is not None:
            return _FeatureRequestHandlingResult(
                message=_feature_result_message(
                    request_payload=request_payload,
                    records=cached_records,
                    status="reused_cached_feature_response",
                    allow_more_features=feature_request_rounds < max_rounds,
                    prompt_mode=_prompt_mode_name(self.llm_config),
                ),
                message_kind="feature_result_cached",
                counts_as_round=False,
            )
        if feature_request_rounds >= max_rounds:
            return _FeatureRequestHandlingResult(
                message=_feature_budget_message(
                    request_payload=request_payload,
                    max_rounds=max_rounds,
                    capabilities=_prompt_capabilities(self.llm_config),
                    debug=_llm_debug(self.llm_config),
                ),
                message_kind="feature_request_budget_exhausted",
                counts_as_round=False,
            )
        records: list[Mapping[str, Any]] = []
        for group_id in intent.group_ids:
            record: dict[str, Any] = {"group_id": group_id}
            if intent.include_group_features:
                group_response = _dispatch_required(
                    dispatcher,
                    GetPathGroupFeatures(group_id=group_id),
                    trace,
                )
                if group_response.failure_reason is not None:
                    return _FeatureRequestHandlingResult(
                        message=_feature_request_error_message(
                            request_payload=request_payload,
                            response=group_response.response,
                            capabilities=_prompt_capabilities(self.llm_config),
                            debug=_llm_debug(self.llm_config),
                            allow_more_features=feature_request_rounds < max_rounds,
                        ),
                        message_kind="feature_request_error",
                        counts_as_round=False,
                    )
                record["group_features"] = group_response.response.payload
            if intent.include_route_pressure:
                route_response = _dispatch_required(
                    dispatcher,
                    GetRoutePressureFeatures(
                        group_id=group_id,
                        expansion_tiles=3,
                        window_size_tiles=None,
                        max_regions=None,
                    ),
                    trace,
                )
                if route_response.failure_reason is not None:
                    return _FeatureRequestHandlingResult(
                        message=_feature_request_error_message(
                            request_payload=request_payload,
                            response=route_response.response,
                            capabilities=_prompt_capabilities(self.llm_config),
                            debug=_llm_debug(self.llm_config),
                            allow_more_features=feature_request_rounds < max_rounds,
                        ),
                        message_kind="feature_request_error",
                        counts_as_round=False,
                    )
                record["route_pressure"] = route_response.response.payload
            records.append(record)
        result_records = tuple(records)
        _store_feature_records(intent, result_records, cache)
        return _FeatureRequestHandlingResult(
            message=_feature_result_message(
                request_payload=request_payload,
                records=result_records,
                status="fresh_feature_response",
                allow_more_features=(feature_request_rounds + 1) < max_rounds,
                prompt_mode=_prompt_mode_name(self.llm_config),
            ),
            message_kind="feature_result",
            counts_as_round=True,
        )

    def _handle_recipe_opportunity_request(
        self,
        *,
        dispatcher: PlannerBoundaryDispatcher,
        intent: RequestRecipeOpportunitiesIntent,
        trace: "_TraceBuilder",
        feature_request_rounds: int,
        max_rounds: int,
    ) -> "_FeatureRequestHandlingResult":
        request_payload = intent.to_json_dict()
        if feature_request_rounds >= max_rounds:
            return _FeatureRequestHandlingResult(
                message=_feature_budget_message(
                    request_payload=request_payload,
                    max_rounds=max_rounds,
                    capabilities=_prompt_capabilities(self.llm_config),
                    debug=_llm_debug(self.llm_config),
                ),
                message_kind="feature_request_budget_exhausted",
                counts_as_round=False,
            )
        boundary_payload = _recipe_opportunity_boundary_payload(intent)
        try:
            boundary_request = decode_planner_boundary_request(boundary_payload)
        except ValueError as exc:
            return _FeatureRequestHandlingResult(failure_reason=str(exc))
        response = _dispatch_required(dispatcher, boundary_request, trace)
        if response.failure_reason is not None:
            return _FeatureRequestHandlingResult(
                message=_feature_request_error_message(
                    request_payload=request_payload,
                    response=response.response,
                    capabilities=_prompt_capabilities(self.llm_config),
                    debug=_llm_debug(self.llm_config),
                    allow_more_features=feature_request_rounds < max_rounds,
                ),
                message_kind="feature_request_error",
                counts_as_round=False,
            )
        return _FeatureRequestHandlingResult(
            message=_feature_result_message(
                request_payload=request_payload,
                records=(
                    {
                        "recipe": intent.recipe,
                        "opportunities": response.response.payload,
                    },
                ),
                status="fresh_recipe_opportunity_response",
                allow_more_features=(feature_request_rounds + 1) < max_rounds,
                prompt_mode=_prompt_mode_name(self.llm_config),
            ),
            message_kind="feature_result",
            counts_as_round=True,
        )

    def _decision_from_final_intent(
        self,
        dispatcher: PlannerBoundaryDispatcher,
        intent: LlmIntent,
        trace: "_TraceBuilder",
    ) -> "_DecisionHandlingResult":
        if isinstance(intent, StopIntent):
            decision = PlannerDecision.stop(intent.reason, raw_response=trace.payload())
            self._emit_trace(decision.raw_response)
            return _DecisionHandlingResult(decision=decision)
        mode_failure = _intent_mode_failure(
            intent,
            _prompt_capabilities(self.llm_config),
        )
        if mode_failure is not None:
            return _DecisionHandlingResult(failure_reason=mode_failure)
        if isinstance(intent, ChoosePhysoptIntent):
            action_request = BoundaryPhysoptRequest(
                target=PhysoptTarget(
                    mode=intent.target_mode,
                    group_ids=intent.group_ids,
                ),
                options=intent.options,
                temporary_setup_wns_target_ns=intent.temporary_setup_wns_target_ns,
                rationale=intent.rationale,
            )
            return self._action_decision(dispatcher, action_request, trace)
        if isinstance(intent, ChoosePhysoptDirectiveIntent):
            action_request = BoundaryPhysoptDirectiveRequest(
                directive=intent.directive,
                temporary_setup_wns_target_ns=intent.temporary_setup_wns_target_ns,
                rationale=intent.rationale,
            )
            return self._action_decision(dispatcher, action_request, trace)
        if isinstance(intent, ChooseActionIntent):
            action_request = BoundaryRegisteredActionRequest(
                action_id=intent.action_id,
                params=intent.params,
                rationale=intent.rationale,
            )
            return self._action_decision(dispatcher, action_request, trace)
        return _DecisionHandlingResult(
            failure_reason=f"unexpected final intent: {type(intent).__name__}"
        )

    def _action_decision(
        self,
        dispatcher: PlannerBoundaryDispatcher,
        action_request: PlannerBoundaryRequest,
        trace: "_TraceBuilder",
    ) -> "_DecisionHandlingResult":
        response = dispatcher.handle(action_request)
        trace.add_boundary_response(action_request, response)
        if not response.ok:
            return _DecisionHandlingResult(failure_reason=_response_error_reason(response))
        if response.planned_action is None:
            return _DecisionHandlingResult(
                failure_reason="boundary action response missing planned_action"
            )
        decision = PlannerDecision.choose_action(
            response.planned_action,
            raw_response=trace.payload(),
        )
        self._emit_trace(decision.raw_response)
        return _DecisionHandlingResult(decision=decision)

    def _stop(self, reason: str, trace: "_TraceBuilder") -> PlannerDecision:
        decision = PlannerDecision.stop(reason, raw_response=trace.payload())
        self._emit_trace(decision.raw_response)
        return decision

    def _invalid(self, reason: str, trace: "_TraceBuilder") -> PlannerDecision:
        trace.validation_error = reason
        decision = PlannerDecision.invalid(reason, raw_response=trace.payload())
        self._emit_trace(decision.raw_response)
        return decision

    def _emit_trace(self, payload: Mapping[str, Any] | None) -> None:
        if payload is None:
            return
        if self.trace_sink is not None:
            self.trace_sink(payload)

    def _set_trace_prompt_history(
        self,
        trace: "_TraceBuilder",
        context: LlmPromptContext,
        conversation: "_Conversation",
    ) -> None:
        trace.prompt_history_entry = build_prompt_history_entry(
            context,
            conversation.messages_json(),
        )


@dataclass(frozen=True)
class _InitialFeatures:
    failure_reason: str | None = None
    global_features: Mapping[str, Any] | None = None
    group_index: Mapping[str, Any] = field(default_factory=dict)
    available_group_ids: tuple[str, ...] = ()
    most_critical_group_features: Mapping[str, Any] | None = None
    most_critical_route_pressure: Mapping[str, Any] | None = None
    overlap_summary_with_group_context: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class _PromptWindowResult:
    context: LlmPromptContext
    prompt: str
    estimated_tokens: int
    max_tokens: int
    chars_per_token: float
    dropped_count: int = 0
    dropped_iteration_indices: tuple[int, ...] = ()

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "estimated_tokens": self.estimated_tokens,
            "max_tokens": self.max_tokens,
            "chars_per_token": self.chars_per_token,
            "dropped_count": self.dropped_count,
            "dropped_iteration_indices": list(self.dropped_iteration_indices),
        }


@dataclass(frozen=True)
class _BoundaryDispatchResult:
    response: PlannerBoundaryResponse
    failure_reason: str | None = None


@dataclass(frozen=True)
class _FeatureRequestHandlingResult:
    message: str = ""
    message_kind: str = ""
    counts_as_round: bool = False
    failure_reason: str | None = None


@dataclass(frozen=True)
class _DecisionHandlingResult:
    decision: PlannerDecision | None = None
    failure_reason: str | None = None


@dataclass(frozen=True)
class _BackendCall:
    call_index: int
    response: LlmResponse


@dataclass(frozen=True)
class _DecodedIntentResult:
    intent: LlmIntent | None = None
    failure_reason: str | None = None


@dataclass(frozen=True)
class _PromptCapabilities:
    enable_temporary_setup_wns_target: bool
    enable_path_group_targeting: bool
    enable_choose_physopt: bool
    allow_feature_requests: bool = True


@dataclass(frozen=True)
class _ConversationMessage:
    role: str
    content: str
    kind: str

    def to_json_dict(self) -> dict[str, str]:
        return {
            "role": self.role,
            "kind": self.kind,
            "content": self.content,
        }


@dataclass
class _Conversation:
    initial_prompt: str
    capabilities: _PromptCapabilities
    messages: list[_ConversationMessage] = field(default_factory=list)
    next_turn_kind: str = "initial_prompt"

    def __post_init__(self) -> None:
        if not self.messages:
            self.messages.append(
                _ConversationMessage(
                    role="user",
                    kind="initial_prompt",
                    content=self.initial_prompt,
                )
            )

    @property
    def backend_turns(self) -> tuple[_ConversationMessage, ...]:
        return tuple(message for message in self.messages if message.role == "assistant")

    def initial_message(self) -> _ConversationMessage:
        return self.messages[0]

    def add_assistant_message(self, content: str) -> None:
        self.messages.append(
            _ConversationMessage(role="assistant", kind="response", content=content)
        )

    def add_controller_message(self, content: str, *, kind: str) -> None:
        self.messages.append(
            _ConversationMessage(role="controller", kind=kind, content=content)
        )
        self.next_turn_kind = kind

    def backend_prompt(self) -> str:
        if len(self.messages) == 1:
            return self.initial_prompt
        return render_conversation_prompt(self.messages_json())

    def messages_json(self) -> list[dict[str, str]]:
        return [message.to_json_dict() for message in self.messages]


@dataclass
class _TraceBuilder:
    backend: str
    prompt_schema_version: str = LLM_PROMPT_SCHEMA_VERSION
    prompt_hashes: list[str] = field(default_factory=list)
    raw_response_hashes: list[str] = field(default_factory=list)
    llm_calls: list[dict[str, Any]] = field(default_factory=list)
    controller_messages: list[dict[str, Any]] = field(default_factory=list)
    boundary_request_trace: list[dict[str, Any]] = field(default_factory=list)
    correction_retries: list[dict[str, Any]] = field(default_factory=list)
    decoded_intent: Mapping[str, Any] | None = None
    feature_request_rounds: int = 0
    duration_sec: float = 0.0
    validation_error: str | None = None
    prompt_history_entry: Mapping[str, Any] | None = None
    prompt_window: Mapping[str, Any] | None = None
    debug: str = ""

    def add_prompt(
        self,
        prompt: str,
        *,
        turn_kind: str,
        conversation_messages: Sequence[Mapping[str, Any]],
    ) -> int:
        digest = _sha256_text(prompt)
        call_index = len(self.llm_calls)
        self.prompt_hashes.append(digest)
        self.llm_calls.append(
            {
                "prompt_hash": digest,
                "prompt_artifact": None,
                "raw_response_hash": None,
                "raw_response_artifact": None,
                "duration_sec": None,
                "exit_status": None,
                "failure_reason": None,
                "turn_kind": turn_kind,
                "conversation_messages": [
                    dict(message) for message in conversation_messages
                ],
            }
        )
        return call_index

    def add_response(self, response: LlmResponse) -> None:
        digest = _sha256_text(response.raw_text)
        self.raw_response_hashes.append(digest)
        self.duration_sec += float(response.duration_sec)
        if not self.llm_calls:
            self.llm_calls.append({"prompt_hash": None})
        self.llm_calls[-1].update(
            {
                "raw_response_hash": digest,
                "duration_sec": float(response.duration_sec),
                "exit_status": response.exit_status,
                "failure_reason": response.failure_reason,
                "backend": response.backend_name,
                "backend_metadata": _backend_metadata_without_reasoning(
                    response.metadata
                ),
            }
        )

    def set_prompt_artifact(
        self,
        call_index: int,
        artifact: Mapping[str, Any],
    ) -> None:
        if 0 <= call_index < len(self.llm_calls):
            self.llm_calls[call_index]["prompt_artifact"] = dict(artifact)

    def set_response_artifact(
        self,
        call_index: int,
        artifact: Mapping[str, Any],
    ) -> None:
        if 0 <= call_index < len(self.llm_calls):
            self.llm_calls[call_index]["raw_response_artifact"] = dict(artifact)

    def set_decoded_intent(self, intent: LlmIntent) -> None:
        payload = intent.to_json_dict()
        self.decoded_intent = payload
        debug_text = payload.get("debug")
        if isinstance(debug_text, str):
            self.debug = debug_text

    def add_controller_message(
        self,
        message: _ConversationMessage,
        artifact: Mapping[str, Any] | None,
    ) -> None:
        payload: dict[str, Any] = message.to_json_dict()
        if artifact is not None:
            payload["artifact"] = dict(artifact)
        self.controller_messages.append(payload)

    def add_boundary_response(
        self,
        request: PlannerBoundaryRequest,
        response: PlannerBoundaryResponse,
    ) -> None:
        self.boundary_request_trace.append(
            {
                "request_kind": request_kind(request),
                "response_kind": response.kind,
                "ok": response.ok,
                "errors": [error.to_json_dict() for error in response.errors],
                "planned_action": (
                    None
                    if response.planned_action is None
                    else response.planned_action.to_json_dict()
                ),
            }
        )

    def add_correction(
        self,
        *,
        error: str,
        correction_attempt: int,
        correction_kind: str,
    ) -> None:
        self.correction_retries.append(
            {
                "attempt": correction_attempt,
                "kind": correction_kind,
                "error": error,
            }
        )

    def payload(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "backend": self.backend,
            "prompt_schema_version": self.prompt_schema_version,
            "prompt_hashes": list(self.prompt_hashes),
            "raw_response_hashes": list(self.raw_response_hashes),
            "decoded_intent": self.decoded_intent,
            "feature_request_rounds": self.feature_request_rounds,
            "boundary_request_trace": list(self.boundary_request_trace),
            "controller_messages": list(self.controller_messages),
            "correction_retries": list(self.correction_retries),
            "duration_sec": self.duration_sec,
            "llm_calls": list(self.llm_calls),
        }
        if self.debug:
            result["debug"] = self.debug
        if self.validation_error:
            result["validation_error"] = self.validation_error
        if self.prompt_history_entry is not None:
            result["prompt_history_entry"] = dict(self.prompt_history_entry)
        if self.prompt_window is not None:
            result["prompt_window"] = dict(self.prompt_window)
        return result


def _dispatch_required(
    dispatcher: PlannerBoundaryDispatcher,
    request: PlannerBoundaryRequest,
    trace: _TraceBuilder,
) -> _BoundaryDispatchResult:
    try:
        response = dispatcher.handle(request)
    except Exception as exc:
        return _BoundaryDispatchResult(
            response=PlannerBoundaryResponse.failure(
                kind="boundary_exception",
                request_kind=request_kind(request),
                code="boundary_exception",
                message=f"{exc.__class__.__name__}: {exc}",
            ),
            failure_reason=f"{request_kind(request)} failed: {exc}",
        )
    trace.add_boundary_response(request, response)
    if not response.ok:
        return _BoundaryDispatchResult(
            response=response,
            failure_reason=_response_error_reason(response),
        )
    return _BoundaryDispatchResult(response=response)


def _response_error_reason(response: PlannerBoundaryResponse) -> str:
    if response.errors:
        error = response.errors[0]
        if error.field:
            return f"{response.request_kind or response.kind} failed: {error.code} at {error.field}: {error.message}"
        return f"{response.request_kind or response.kind} failed: {error.code}: {error.message}"
    return f"{response.request_kind or response.kind} failed"


def _response_payload_or_unavailable(
    result: _BoundaryDispatchResult,
    *,
    feature_name: str,
) -> Mapping[str, Any]:
    if result.failure_reason is None and isinstance(result.response.payload, Mapping):
        return result.response.payload
    return {
        "available": False,
        "feature": feature_name,
        "reason": "feature_unavailable",
        "detail": result.failure_reason or "payload missing",
    }


def _correction_prompt(
    *,
    original_prompt: str,
    raw_response: str,
    error: str,
    correction_attempt: int,
    debug: bool,
    capabilities: "_PromptCapabilities",
) -> str:
    return "\n\n".join(
        (
            original_prompt.rstrip(),
            _correction_text(
                raw_response=raw_response,
                error=error,
                correction_attempt=correction_attempt,
                debug=debug,
                capabilities=capabilities,
            ),
        )
    ).strip() + "\n"


def _correction_text(
    *,
    raw_response: str,
    error: str,
    correction_attempt: int,
    debug: bool,
    capabilities: "_PromptCapabilities",
) -> str:
    payload = _raw_response_mapping(raw_response)
    kind = _intentish_kind(payload)
    prefix = "\n".join(
        (
            "## Correction Required",
            "",
            f"Your previous response was rejected. Correction attempt: {correction_attempt}.",
            f"Validation error: {error}",
            "",
            "Return exactly one corrected JSON object. No markdown. No prose.",
        )
    )
    invalid_excerpt = _invalid_response_excerpt(raw_response)

    if _looks_like_directive_with_scoped_arguments(payload, kind):
        return _correction_block(
            prefix,
            "You chose a directive physopt action with arguments that do not match the directive response shape.",
            _directive_shape(capabilities),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _looks_like_scoped_physopt_with_directive_arguments(payload, kind):
        if not capabilities.enable_choose_physopt:
            return _valid_shapes_correction(
                prefix=prefix,
                message="The response mixed fields from different action shapes.",
                capabilities=capabilities,
                include_feature_request=capabilities.allow_feature_requests,
                debug=debug,
                invalid_excerpt=invalid_excerpt,
            )
        return _correction_block(
            prefix,
            "You chose physopt with fields that do not match the physopt response shape.",
            _physopt_shape(capabilities),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _looks_like_route_pressure_knob_error(payload, error):
        return _correction_block(
            prefix,
            "You requested extra route-pressure data with tuning knobs. Route-pressure tuning values are not valid LLM output fields; the controller owns those defaults.",
            _request_more_features_shape(),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _kind_matches(kind, "choose_physopt_directive"):
        return _known_action_correction(
            prefix=prefix,
            action_name="directive physopt",
            shape=_directive_shape(capabilities),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _kind_matches(kind, "choose_physopt"):
        if not capabilities.enable_choose_physopt:
            return _valid_shapes_correction(
                prefix=prefix,
                message="The response used a shape that does not match this planner turn.",
                capabilities=capabilities,
                include_feature_request=capabilities.allow_feature_requests,
                debug=debug,
                invalid_excerpt=invalid_excerpt,
            )
        return _known_action_correction(
            prefix=prefix,
            action_name="physopt",
            shape=_physopt_shape(capabilities),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _kind_matches(kind, "request_more_features"):
        return _known_action_correction(
            prefix=prefix,
            action_name="extra feature request",
            shape=_request_more_features_shape(),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _kind_matches(kind, "request_recipe_opportunities"):
        return _known_action_correction(
            prefix=prefix,
            action_name="recipe opportunity request",
            shape=_recipe_opportunity_shape(),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _kind_matches(kind, "choose_action"):
        return _known_action_correction(
            prefix=prefix,
            action_name="registered action",
            shape=_registered_action_shape(),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _kind_matches(kind, "stop"):
        return _known_action_correction(
            prefix=prefix,
            action_name="stop",
            shape=_stop_shape(),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    return _valid_shapes_correction(
        prefix=prefix,
        message="The requested action could not be recognized.",
        capabilities=capabilities,
        include_feature_request=capabilities.allow_feature_requests,
        debug=debug,
        invalid_excerpt=invalid_excerpt,
    )


def _correction_block(
    prefix: str,
    message: str,
    shape: Mapping[str, Any],
    *,
    debug: bool,
    invalid_excerpt: str,
) -> str:
    return "\n\n".join(
        (
            prefix,
            message,
            "The only valid output shape for this action is:",
            _json_example(shape),
            _debug_shape_note(debug),
            invalid_excerpt,
        )
    )


def _known_action_correction(
    *,
    prefix: str,
    action_name: str,
    shape: Mapping[str, Any],
    debug: bool,
    invalid_excerpt: str,
) -> str:
    return "\n\n".join(
        (
            prefix,
            f"The requested action is recognized as {action_name}, but the arguments are invalid. The only valid output shape for this action is:",
            _json_example(shape),
            _debug_shape_note(debug),
            invalid_excerpt,
        )
    )


def _valid_shapes_correction(
    *,
    prefix: str,
    message: str,
    capabilities: "_PromptCapabilities",
    include_feature_request: bool,
    debug: bool,
    invalid_excerpt: str,
) -> str:
    parts = [prefix, message, "Valid output shapes:"]
    parts.extend(_valid_shape_examples(capabilities, include_feature_request=include_feature_request))
    parts.extend((_debug_shape_note(debug), invalid_excerpt))
    return "\n\n".join(parts)


def _correction_kind(raw_response: str, error: str) -> str:
    payload = _raw_response_mapping(raw_response)
    kind = _intentish_kind(payload)
    if _looks_like_directive_with_scoped_arguments(payload, kind):
        return "directive_with_scoped_arguments"
    if _looks_like_scoped_physopt_with_directive_arguments(payload, kind):
        return "scoped_physopt_with_directive_arguments"
    if _looks_like_route_pressure_knob_error(payload, error):
        return "route_pressure_knobs_in_response"
    if _kind_matches(kind, "choose_physopt_directive"):
        return "known_directive_invalid_arguments"
    if _kind_matches(kind, "choose_physopt"):
        return "known_physopt_invalid_arguments"
    if _kind_matches(kind, "request_more_features"):
        return "known_feature_request_invalid_arguments"
    if _kind_matches(kind, "request_recipe_opportunities"):
        return "known_recipe_opportunity_request_invalid_arguments"
    if _kind_matches(kind, "choose_action"):
        return "known_registered_action_invalid_arguments"
    if _kind_matches(kind, "stop"):
        return "known_stop_invalid_arguments"
    return "unrecognized_response"


def _raw_response_mapping(raw_response: str) -> Mapping[str, Any] | None:
    if not isinstance(raw_response, str):
        return None
    try:
        payload = json.loads(raw_response.strip())
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, Mapping) else None


def _intentish_kind(payload: Mapping[str, Any] | None) -> str | None:
    if payload is None:
        return None
    for key in ("kind", "action_id", "action"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    params = payload.get("params")
    if isinstance(params, Mapping):
        for key in ("kind", "action_id", "action"):
            value = params.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def _kind_matches(kind: str | None, expected: str) -> bool:
    if kind is None:
        return False
    normalized = kind.strip()
    aliases = {
        "choose_action": {
            "choose_action",
            "action",
            "registered_action",
        },
        "choose_physopt": {
            "choose_physopt",
            "physopt.design",
            "physopt_design",
            "phys_opt_design",
        },
        "choose_physopt_directive": {
            "choose_physopt_directive",
            "physopt.directive",
            "physopt_directive",
            "directive_phys_opt",
            "directive_physopt",
            "phys_opt_design_directive",
        },
        "request_more_features": {"request_more_features", "more_features"},
        "request_recipe_opportunities": {
            "request_recipe_opportunities",
            "recipe_opportunities",
            "get_recipe_opportunities",
        },
        "stop": {"stop"},
    }
    return normalized in aliases.get(expected, {expected})


def _recipe_opportunity_boundary_payload(
    intent: RequestRecipeOpportunitiesIntent,
) -> dict[str, Any]:
    base = {
        "group_ids": list(intent.group_ids),
    }
    if intent.recipe == "load_split":
        return {"kind": "get_load_split_opportunities", **base}
    if intent.recipe == "detour_move":
        return {"kind": "get_detour_move_opportunities", **base}
    if intent.recipe == "hardblock_lut_ff_clone":
        return {"kind": "get_hardblock_lut_ff_clone_opportunities", **base}
    raise ValueError(f"unsupported recipe opportunity request: {intent.recipe}")


def _looks_like_directive_with_scoped_arguments(
    payload: Mapping[str, Any] | None,
    kind: str | None,
) -> bool:
    if payload is None or not _kind_matches(kind, "choose_physopt_directive"):
        return False
    return _has_any_field(
        payload,
        {
            "target",
            "group_ids",
            "target_path_group_ids",
            "path_group_ids",
            "vivado_path_groups",
            "options",
            "physopt_options",
        },
    )


def _looks_like_scoped_physopt_with_directive_arguments(
    payload: Mapping[str, Any] | None,
    kind: str | None,
) -> bool:
    if payload is None or not _kind_matches(kind, "choose_physopt"):
        return False
    return _has_any_field(payload, {"directive", "physopt_directive"})


def _looks_like_route_pressure_knob_error(
    payload: Mapping[str, Any] | None,
    error: str,
) -> bool:
    kind = _intentish_kind(payload)
    if kind is not None and not _kind_matches(kind, "request_more_features"):
        return False
    if "route-pressure knob" in error:
        return True
    return _has_any_field(
        payload,
        {"expansion_tiles", "window_size_tiles", "max_regions"},
    )


def _has_any_field(
    payload: Mapping[str, Any] | None,
    field_names: set[str],
) -> bool:
    if payload is None:
        return False
    for key, value in payload.items():
        if str(key) in field_names:
            return True
        if isinstance(value, Mapping) and _has_any_field(value, field_names):
            return True
    return False


def _valid_shape_examples(
    capabilities: _PromptCapabilities,
    *,
    include_feature_request: bool,
) -> list[str]:
    examples: list[str] = []
    if capabilities.enable_choose_physopt:
        examples.extend(("Physopt:", _json_example(_physopt_shape(capabilities))))
    examples.extend(("Directive physopt:", _json_example(_directive_shape(capabilities))))
    if include_feature_request:
        examples.extend(("Extra features:", _json_example(_request_more_features_shape())))
        examples.extend(("Recipe opportunities:", _json_example(_recipe_opportunity_shape())))
    examples.extend(("Registered action:", _json_example(_registered_action_shape())))
    examples.extend(("Stop:", _json_example(_stop_shape())))
    return examples


def _intent_mode_failure(
    intent: LlmIntent,
    capabilities: _PromptCapabilities,
) -> str | None:
    if isinstance(intent, ChoosePhysoptIntent):
        if not capabilities.enable_choose_physopt:
            return "response shape does not match this planner turn"
        if (
            not capabilities.enable_temporary_setup_wns_target
            and intent.temporary_setup_wns_target_ns is not None
        ):
            return "response fields do not match this planner turn"
        if not capabilities.enable_path_group_targeting and (
            intent.target_mode != "global" or bool(intent.group_ids)
        ):
            return "response fields do not match this planner turn"
    if isinstance(intent, ChoosePhysoptDirectiveIntent):
        if (
            not capabilities.enable_temporary_setup_wns_target
            and intent.temporary_setup_wns_target_ns is not None
        ):
            return "response fields do not match this planner turn"
    return None


def _physopt_shape(capabilities: _PromptCapabilities) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "kind": "choose_physopt",
        "options": ["routing_opt", "placement_opt"],
        "rationale": "Brief evidence-based rationale.",
    }
    if capabilities.enable_path_group_targeting:
        payload["target"] = {
            "mode": "groups",
            "group_ids": ["PG_AUTO_0"],
        }
    if capabilities.enable_temporary_setup_wns_target:
        payload["temporary_setup_wns_target_ns"] = -0.5
    return payload


def _directive_shape(capabilities: _PromptCapabilities) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "kind": "choose_physopt_directive",
        "directive": "Explore",
        "rationale": "Brief evidence-based rationale.",
    }
    if capabilities.enable_temporary_setup_wns_target:
        payload["temporary_setup_wns_target_ns"] = -0.5
    return payload


def _request_more_features_shape() -> dict[str, Any]:
    return {
        "kind": "request_more_features",
        "group_ids": ["PG_AUTO_1"],
        "include_group_features": True,
        "include_route_pressure": True,
    }


def _recipe_opportunity_shape() -> dict[str, Any]:
    return {
        "kind": "request_recipe_opportunities",
        "recipe": "detour_move",
        "group_ids": ["PG_AUTO_0"],
        "rationale": "Brief evidence-based rationale.",
    }


def _registered_action_shape() -> dict[str, Any]:
    return {
        "kind": "choose_action",
        "action_id": "route.region_repair",
        "params": {
            "target": {
                "mode": "groups",
                "group_ids": ["PG_AUTO_0"],
            },
            "ripup_mode": "path_nets",
            "route_mode": "full_no_timing_relaxation",
        },
        "rationale": "Brief evidence-based rationale.",
    }


def _stop_shape() -> dict[str, Any]:
    return {
        "kind": "stop",
        "reason": "No promising action remains.",
    }


def _debug_shape_note(debug: bool) -> str:
    if not debug:
        return "Do not include any other fields."
    return "Only the optional debug string may be added beyond this shape."


def _json_example(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=False)


def _invalid_response_excerpt(raw_response: str) -> str:
    return ""


def _most_critical_group_id(payload: Mapping[str, Any] | None) -> str | None:
    if not isinstance(payload, Mapping):
        return None
    for key in ("candidate_group_id", "group_id", "id"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    group = payload.get("group")
    if isinstance(group, Mapping):
        for key in ("candidate_group_id", "group_id", "id"):
            value = group.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def _prompt_capabilities(config: Any, *, allow_feature_requests: bool = True) -> _PromptCapabilities:
    enable_temporary, enable_path_group, enable_choose = _effective_prompt_flags(config)
    return _PromptCapabilities(
        enable_temporary_setup_wns_target=enable_temporary,
        enable_path_group_targeting=enable_path_group,
        enable_choose_physopt=enable_choose,
        allow_feature_requests=allow_feature_requests,
    )


def _feature_request_cache_keys(
    intent: RequestMoreFeaturesIntent,
) -> tuple[tuple[str, bool, bool], ...]:
    return tuple(
        (group_id, intent.include_group_features, intent.include_route_pressure)
        for group_id in intent.group_ids
    )


def _cached_feature_records(
    intent: RequestMoreFeaturesIntent,
    cache: Mapping[tuple[str, bool, bool], Mapping[str, Any]],
) -> tuple[Mapping[str, Any], ...] | None:
    records: list[Mapping[str, Any]] = []
    for key in _feature_request_cache_keys(intent):
        record = cache.get(key)
        if record is None:
            return None
        records.append(record)
    return tuple(records)


def _store_feature_records(
    intent: RequestMoreFeaturesIntent,
    records: Sequence[Mapping[str, Any]],
    cache: dict[tuple[str, bool, bool], Mapping[str, Any]],
) -> None:
    for key, record in zip(_feature_request_cache_keys(intent), records, strict=False):
        cache[key] = dict(record)


def _feature_result_message(
    *,
    request_payload: Mapping[str, Any],
    records: Sequence[Mapping[str, Any]],
    status: str,
    allow_more_features: bool,
    prompt_mode: str,
) -> str:
    display_records = _display_feature_records(
        records,
        is_recipe_opportunity=status == "fresh_recipe_opportunity_response",
    )
    payload = {
        "kind": "feature_result",
        "status": status,
        "request": dict(request_payload),
        "records": display_records,
    }
    next_step = (
        "You may return exactly one action, stop, another request_more_features JSON object, or another request_recipe_opportunities JSON object if more current-state evidence is still necessary."
        if allow_more_features
        else "Return exactly one action or stop JSON object using the evidence already in this conversation."
    )
    parts = [
        "Controller feature result:",
        json.dumps(payload, indent=2, sort_keys=False),
    ]
    if status == "fresh_recipe_opportunity_response":
        followup_text = _recipe_opportunity_followup_text(
            request_payload,
            records,
            prompt_mode=prompt_mode,
        )
        if followup_text:
            parts.append(followup_text)
    parts.extend((next_step, "No markdown. No prose outside the JSON response."))
    return "\n\n".join(parts)


def _display_feature_records(
    records: Sequence[Mapping[str, Any]],
    *,
    is_recipe_opportunity: bool,
) -> list[Mapping[str, Any]]:
    if not is_recipe_opportunity:
        return [dict(record) for record in records]
    return [
        _order_recipe_opportunity_record(_strip_recipe_planner_knobs(record))
        for record in records
    ]


def _strip_recipe_planner_knobs(value: Any) -> Any:
    hidden_keys = {
        "max_paths_per_group",
        "max_candidates_per_group",
        "max_candidates",
        "slack_window_ns",
        "high_fanout_min",
        "lut_spread_min_fanout",
        "lut_spread_max_fanout",
        "lut_spread_min_tiles",
        "critical_ff_min_fanout",
        "max_split_factor",
        "lut_max_split_factor",
        "critical_ff_max_split_factor",
        "min_fanout",
        "max_fanout",
        "min_detour_ratio",
    }
    if isinstance(value, Mapping):
        return {
            str(key): _strip_recipe_planner_knobs(item)
            for key, item in value.items()
            if str(key) not in hidden_keys
        }
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_strip_recipe_planner_knobs(item) for item in value]
    return value


def _order_recipe_opportunity_record(value: Any) -> Any:
    if not isinstance(value, Mapping):
        return value
    recipe = str(value.get("recipe") or "")
    return _order_mapping(
        {
            str(key): _order_recipe_opportunity_value(recipe, str(key), item)
            for key, item in value.items()
        },
        ("recipe", "opportunities"),
    )


def _order_recipe_opportunity_value(recipe: str, key: str, value: Any) -> Any:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [
            _order_recipe_opportunity_value(recipe, _singular_key(key), item)
            for item in value
        ]
    if not isinstance(value, Mapping):
        return value
    if key == "opportunities":
        return _order_opportunities(recipe, value)
    if key == "candidate":
        return _order_candidate(recipe, value)
    if key == "move_option":
        return _order_detour_move_option(value)
    if key == "profile":
        return _order_detour_profile(value)
    return _order_common_nested_mapping(key, value)


def _order_opportunities(recipe: str, value: Mapping[str, Any]) -> dict[str, Any]:
    if recipe == "load_split":
        keys = ("group_ids", "families", "candidates")
    elif recipe == "detour_move":
        keys = ("group_ids", "profiles", "candidates")
    elif recipe == "hardblock_lut_ff_clone":
        keys = ("group_ids", "families", "candidates")
    else:
        keys = ("group_ids", "candidates")
    converted = {
        str(key): _order_recipe_opportunity_value(recipe, str(key), item)
        for key, item in value.items()
    }
    return _order_mapping(converted, keys)


def _order_candidate(recipe: str, value: Mapping[str, Any]) -> dict[str, Any]:
    converted = {
        str(key): _order_recipe_opportunity_value(recipe, str(key), item)
        for key, item in value.items()
    }
    if recipe == "load_split":
        keys = (
            "candidate_id",
            "group_id",
            "family",
            "net",
            "driver",
            "path_context",
            "fanout",
            "sink_geometry",
            "routing",
            "split_factor_range",
        )
    elif recipe == "detour_move":
        keys = (
            "candidate_id",
            "group_id",
            "path",
            "branch",
            "positions",
            "move_options",
        )
    elif recipe == "hardblock_lut_ff_clone":
        keys = (
            "candidate_id",
            "group_id",
            "family",
            "path",
            "hardblock",
            "soft_cell",
            "interface_net",
            "geometry",
            "clone_scope_options",
        )
    else:
        keys = ("candidate_id", "group_id")
    return _order_mapping(converted, keys)


def _order_detour_move_option(value: Mapping[str, Any]) -> dict[str, Any]:
    converted = {
        str(key): _order_recipe_opportunity_value("detour_move", str(key), item)
        for key, item in value.items()
    }
    return _order_mapping(
        converted,
        (
            "move_id",
            "side",
            "cell",
            "cell_type",
            "from_site",
            "from_bel",
            "from_xy",
            "counterpart_xy",
            "impacted_nets",
            "profiles",
        ),
    )


def _order_detour_profile(value: Mapping[str, Any]) -> dict[str, Any]:
    converted = {
        str(key): _order_recipe_opportunity_value("detour_move", str(key), item)
        for key, item in value.items()
    }
    return _order_mapping(
        converted,
        (
            "profile",
            "candidate_target_count",
            "chosen_move_distance_tiles",
            "chosen_critical_gain_tiles",
            "chosen_incident_growth_tiles",
            "chosen_max_single_net_growth_tiles",
        ),
    )


def _order_common_nested_mapping(key: str, value: Mapping[str, Any]) -> dict[str, Any]:
    converted = {
        str(item_key): _order_recipe_opportunity_value("", str(item_key), item)
        for item_key, item in value.items()
    }
    keys_by_name = {
        "driver": ("kind", "type", "cell", "site", "xy"),
        "soft_cell": ("kind", "type", "xy"),
        "hardblock": ("kind", "pin_role", "xy"),
        "path": ("rank", "slack_ns", "worst_rank", "worst_path_rank", "worst_slack_ns", "appears_in_path_count"),
        "path_context": ("worst_path_rank", "worst_slack_ns", "appears_in_path_count"),
        "fanout": ("total", "critical_sink_count"),
        "interface_net": (
            "fanout",
            "critical_sink_count",
            "load_bbox_tiles",
            "routed_length_tiles",
            "route_tile_count",
        ),
        "routing": (
            "routed_length_tiles",
            "route_spread_tiles",
            "route_tile_count",
            "pip_count",
        ),
        "sink_geometry": (
            "centroid_xy",
            "median_xy",
            "bbox_tiles",
            "driver_to_centroid",
            "driver_distance_tiles",
            "critical_sink_geometry",
            "quadrant_counts_from_driver",
            "coarse_occupancy",
        ),
        "critical_sink_geometry": ("bbox_tiles", "driver_distance_tiles"),
        "coarse_occupancy": ("grid", "occupied_cells"),
        "occupied_cell": ("cell", "sink_count", "critical_sink_count"),
        "bbox_tiles": ("width", "height", "min_x", "max_x", "min_y", "max_y"),
        "load_bbox_tiles": ("width", "height", "min_x", "max_x", "min_y", "max_y"),
        "driver_to_centroid": ("dx", "dy", "manhattan_tiles"),
        "driver_distance_tiles": ("median", "p90", "max"),
        "quadrant_counts_from_driver": ("near", "ne", "nw", "se", "sw"),
        "branch": (
            "detour_ratio",
            "routed_length_tiles",
            "direct_distance_tiles",
            "fanout",
            "appears_in_path_count",
        ),
        "positions": ("source_xy", "sink_xy", "span_tiles"),
        "impacted_nets": ("count", "fanout_median", "fanout_max"),
        "geometry": ("soft_to_hardblock_tiles", "route_detour_ratio"),
        "profiles": ("tight_local", "balanced_local", "detour_aggressive", "incident_safe"),
    }
    return _order_mapping(converted, keys_by_name.get(key, ()))


def _singular_key(key: str) -> str:
    if key == "candidates":
        return "candidate"
    if key == "move_options":
        return "move_option"
    if key == "profiles":
        return "profile"
    if key == "occupied_cells":
        return "occupied_cell"
    return key


def _order_mapping(
    value: Mapping[str, Any],
    preferred_keys: Sequence[str],
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in preferred_keys:
        if key in value:
            result[key] = value[key]
    for key, item in value.items():
        if key not in result:
            result[key] = item
    return result


def _recipe_opportunity_followup_text(
    request_payload: Mapping[str, Any],
    records: Sequence[Mapping[str, Any]],
    *,
    prompt_mode: str,
) -> str:
    recipe = request_payload.get("recipe")
    candidate_count = _recipe_opportunity_candidate_count(records)
    group_ids = _request_group_ids(request_payload)
    if candidate_count <= 0:
        return (
            "No applicable candidates were returned for this recipe request. "
            "You may request another recipe menu, request more features, choose "
            "any available action, or stop."
        )
    template = _recipe_opportunity_template(prompt_mode, str(recipe))
    if recipe == "load_split":
        return template.format(
            group_ids_json=json.dumps(group_ids, indent=2),
            example_json=_json_example(
                {
                    "kind": "choose_action",
                    "action_id": "load.split",
                    "params": {
                        "target": {
                            "mode": "groups",
                            "group_ids": group_ids,
                        },
                        "candidate_id": "use_one_candidate_id_from_the_menu",
                        "split_factor": 2,
                        "route_mode": "full_no_timing_relaxation",
                        "followup": {
                            "directive": "ComprehensivePhysOpt",
                            "max_local_fmax_loss_mhz": 3.0,
                        },
                    },
                    "rationale": (
                        "Explain why this menu candidate and split factor "
                        "match the current limiter."
                    ),
                }
            )
        )
    if recipe == "detour_move":
        return template.format(
            group_ids_json=json.dumps(group_ids, indent=2),
            example_json=_json_example(
                {
                    "kind": "choose_action",
                    "action_id": "detour.move_menu",
                    "params": {
                        "target": {
                            "mode": "groups",
                            "group_ids": group_ids,
                        },
                        "selected_moves": [
                            {
                                "move_id": "use_one_move_id_from_the_menu",
                                "profile": "balanced_local",
                            }
                        ],
                        "route_mode": "full_no_timing_relaxation",
                        "followup": {
                            "directive": "ComprehensivePhysOpt",
                            "max_local_fmax_loss_mhz": 3.0,
                        },
                    },
                    "rationale": (
                        "Explain why the selected local move profile "
                        "matches the detour evidence."
                    ),
                }
            )
        )
    if recipe == "hardblock_lut_ff_clone":
        return template.format(
            group_ids_json=json.dumps(group_ids, indent=2),
            example_json=_json_example(
                {
                    "kind": "choose_action",
                    "action_id": "hardblock.lut_ff_clone",
                    "params": {
                        "target": {
                            "mode": "groups",
                            "group_ids": group_ids,
                        },
                        "candidate_id": "use_one_candidate_id_from_the_menu",
                        "clone_scope": "rw_auto_split_hardblock_interface_net",
                        "route_mode": "full_no_timing_relaxation",
                        "followup": {
                            "directive": "ComprehensivePhysOpt",
                            "max_local_fmax_loss_mhz": 3.0,
                        },
                    },
                    "rationale": (
                        "Explain why this fixed-hardblock interface clone "
                        "matches the current limiter."
                    ),
                }
            )
        )
    return "Use only candidate IDs shown in this recipe menu if you choose a follow-up action."


def _recipe_opportunity_template(prompt_mode: str, recipe: str) -> str:
    filename_by_recipe = {
        "load_split": "load_split_menu_response.txt",
        "detour_move": "detour_move_menu_response.txt",
        "hardblock_lut_ff_clone": "hardblock_lut_ff_clone_menu_response.txt",
    }
    filename = filename_by_recipe.get(recipe)
    if filename is None:
        return "{example_json}"
    path = _prompt_template_root() / prompt_mode / filename
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return "{example_json}"


def _prompt_template_root() -> Path:
    return Path(__file__).resolve().parents[1] / "llm" / "prompt_templates"


def _request_group_ids(request_payload: Mapping[str, Any]) -> list[str]:
    group_ids = request_payload.get("group_ids")
    if isinstance(group_ids, Sequence) and not isinstance(
        group_ids, (str, bytes, bytearray)
    ):
        result = [str(group_id) for group_id in group_ids if isinstance(group_id, str)]
        if result:
            return result
    return ["PG_AUTO_0"]


def _recipe_opportunity_candidate_count(records: Sequence[Mapping[str, Any]]) -> int:
    total = 0
    for record in records:
        opportunities = record.get("opportunities") if isinstance(record, Mapping) else None
        total += _candidate_count_in(opportunities)
    return total


def _candidate_count_in(value: Any) -> int:
    if isinstance(value, Mapping):
        if isinstance(value.get("candidate_id"), str) or isinstance(
            value.get("move_id"), str
        ):
            return 1
        total = 0
        for key, item in value.items():
            if key == "candidates" and isinstance(item, Sequence) and not isinstance(
                item, (str, bytes, bytearray)
            ):
                total += len(item)
            else:
                total += _candidate_count_in(item)
        return total
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return sum(_candidate_count_in(item) for item in value)
    return 0


def _feature_budget_message(
    *,
    request_payload: Mapping[str, Any],
    max_rounds: int,
    capabilities: _PromptCapabilities,
    debug: bool,
) -> str:
    budget_capabilities = _PromptCapabilities(
        enable_temporary_setup_wns_target=capabilities.enable_temporary_setup_wns_target,
        enable_path_group_targeting=capabilities.enable_path_group_targeting,
        enable_choose_physopt=capabilities.enable_choose_physopt,
        allow_feature_requests=False,
    )
    parts = [
        "Controller feature request budget notice:",
        json.dumps(
            {
                "kind": "feature_request_budget_exhausted",
                "max_feature_request_rounds": max_rounds,
                "request_not_dispatched": dict(request_payload),
            },
            indent=2,
            sort_keys=False,
        ),
        "Use the evidence already in this conversation. Return exactly one action or stop JSON object.",
        "Valid output shapes:",
    ]
    parts.extend(
        _valid_shape_examples(budget_capabilities, include_feature_request=False)
    )
    parts.append(_debug_shape_note(debug))
    return "\n\n".join(parts)


def _feature_request_error_message(
    *,
    request_payload: Mapping[str, Any],
    response: PlannerBoundaryResponse,
    capabilities: _PromptCapabilities,
    debug: bool,
    allow_more_features: bool,
) -> str:
    include_feature_request = allow_more_features and capabilities.allow_feature_requests
    parts = [
        "Controller feature request result:",
        json.dumps(
            {
                "kind": "feature_request_error",
                "request": dict(request_payload),
                "boundary_response": response.to_json_dict(),
            },
            indent=2,
            sort_keys=False,
        ),
    ]
    if include_feature_request:
        parts.append(
            "Return exactly one action, stop, corrected request_more_features JSON object, or corrected request_recipe_opportunities JSON object."
        )
    else:
        parts.append(
            "Return exactly one action or stop JSON object using the evidence already in this conversation."
        )
    parts.append("Valid output shapes:")
    parts.extend(
        _valid_shape_examples(
            capabilities,
            include_feature_request=include_feature_request,
        )
    )
    parts.append(_debug_shape_note(debug))
    return "\n\n".join(parts)


def _action_validation_followup_text(
    *,
    error: str,
    capabilities: _PromptCapabilities,
    debug: bool,
) -> str:
    parts = [
        "Controller action validation result:",
        json.dumps(
            {
                "kind": "action_validation_error",
                "error": error,
            },
            indent=2,
            sort_keys=False,
        ),
        "Return exactly one corrected action or stop JSON object.",
        "Valid output shapes:",
    ]
    parts.extend(
        _valid_shape_examples(capabilities, include_feature_request=False)
    )
    parts.append(_debug_shape_note(debug))
    return "\n\n".join(parts)


def _max_conversation_backend_turns(max_feature_rounds: int) -> int:
    return max(8, max_feature_rounds * 3 + 6)


def _max_soft_feature_followups() -> int:
    return 2


def _max_action_correction_followups() -> int:
    return 3


def _llm_debug(config: Any) -> bool:
    return bool(getattr(config, "debug", False))


def _prompt_timeout_sec(config: Any) -> float:
    value = getattr(config, "prompt_timeout_sec", 120)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return 120.0
    return float(value)


def _windowed_initial_prompt_context(
    context: LlmPromptContext,
    config: Any,
) -> _PromptWindowResult:
    max_tokens = _prompt_rolling_window_max_tokens(config)
    chars_per_token = _prompt_rolling_window_chars_per_token(config)
    prompt = render_llm_prompt(context)
    estimated = _estimate_prompt_tokens(
        prompt,
        chars_per_token=chars_per_token,
    )
    if estimated <= max_tokens or not context.prompt_history:
        return _PromptWindowResult(
            context=context,
            prompt=prompt,
            estimated_tokens=estimated,
            max_tokens=max_tokens,
            chars_per_token=chars_per_token,
        )

    history = list(context.prompt_history)
    dropped: list[int] = []
    while history and estimated > max_tokens:
        removed = history.pop(0)
        iteration = _history_iteration_index(removed)
        if iteration is not None:
            dropped.append(iteration)
        trial_context = replace(
            context,
            prompt_history=tuple(history),
            prompt_history_trim_notice=_prompt_history_trim_notice(
                dropped_count=len(dropped),
                dropped_iteration_indices=tuple(dropped),
                max_tokens=max_tokens,
            ),
        )
        prompt = render_llm_prompt(trial_context)
        estimated = _estimate_prompt_tokens(
            prompt,
            chars_per_token=chars_per_token,
        )
        context = trial_context

    return _PromptWindowResult(
        context=context,
        prompt=prompt,
        estimated_tokens=estimated,
        max_tokens=max_tokens,
        chars_per_token=chars_per_token,
        dropped_count=len(dropped),
        dropped_iteration_indices=tuple(dropped),
    )


def _estimate_prompt_tokens(text: str, *, chars_per_token: float) -> int:
    if chars_per_token <= 0.0:
        chars_per_token = 4.2
    return max(1, int(len(text) / chars_per_token + 0.999999))


def _prompt_rolling_window_max_tokens(config: Any) -> int:
    value = getattr(config, "prompt_rolling_window_max_tokens", 300000)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return 300000
    return value


def _prompt_rolling_window_chars_per_token(config: Any) -> float:
    value = getattr(config, "prompt_rolling_window_chars_per_token", 4.2)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 4.2
    value = float(value)
    if value <= 0.0:
        return 4.2
    return value


def _history_iteration_index(entry: Mapping[str, Any]) -> int | None:
    value = entry.get("iteration_index")
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _prompt_history_trim_notice(
    *,
    dropped_count: int,
    dropped_iteration_indices: Sequence[int],
    max_tokens: int,
) -> str:
    if dropped_iteration_indices:
        first = dropped_iteration_indices[0]
        last = dropped_iteration_indices[-1]
        if first == last:
            span = f"iteration {first}"
        else:
            span = f"iterations {first} through {last}"
        return (
            f"Older complete iteration history was omitted from this prompt "
            f"to stay under the rolling context window of about {max_tokens} "
            f"tokens. Omitted {span}. Controller state and feature memory were "
            "not discarded."
        )
    return (
        f"Older complete iteration history was omitted from this prompt to stay "
        f"under the rolling context window of about {max_tokens} tokens. "
        f"Omitted {dropped_count} complete iteration entries. Controller state "
        "and feature memory were not discarded."
    )


def _is_transient_backend_failure(reason: str | None) -> bool:
    if not reason:
        return False
    return any(
        reason.startswith(prefix)
        for prefix in _TRANSIENT_BACKEND_FAILURE_PREFIXES
    )


def _reasoning_effort(config: Any) -> str | None:
    if getattr(config, "backend", None) == "openrouter":
        value = getattr(config, "openrouter_reasoning_effort", None)
        return value.strip() if isinstance(value, str) and value.strip() else None
    value = getattr(config, "codex_reasoning_effort", None)
    return value.strip() if isinstance(value, str) and value.strip() else None


def _response_reasoning_text(response: LlmResponse) -> str | None:
    metadata = response.metadata
    if not isinstance(metadata, Mapping):
        return None
    value = metadata.get("reasoning_text")
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _backend_metadata_without_reasoning(
    metadata: Mapping[str, object] | None,
) -> dict[str, object] | None:
    if not isinstance(metadata, Mapping):
        return None
    result = dict(metadata)
    reasoning_text = result.pop("reasoning_text", None)
    if isinstance(reasoning_text, str) and reasoning_text.strip():
        result["reasoning_text_chars"] = len(reasoning_text)
        result["reasoning_text_sha256"] = _sha256_text(reasoning_text)
    return result


def _feature_request_round_limit(config: Any) -> int:
    value = getattr(config, "max_feature_request_rounds_per_iteration", 1)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 1
    return value


def _effective_prompt_flags(config: Any) -> tuple[bool, bool, bool]:
    mode = _prompt_mode_name(config)
    if mode == PROMPT_MODE_FULL:
        return (True, True, True)
    if mode == PROMPT_MODE_NO_TEMP_NO_PATH_CHOOSE:
        return (False, False, True)
    if mode == PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP:
        return (False, False, False)
    if mode == PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP_LIGHT:
        return (False, False, False)
    raise ValueError(f"unsupported llm prompt_mode: {mode}")


def _prompt_mode_name(config: Any) -> str:
    mode = getattr(config, "prompt_mode", PROMPT_MODE_FULL)
    if not isinstance(mode, str):
        raise ValueError("llm prompt_mode must be a string")
    mode = mode.strip()
    if mode in {
        PROMPT_MODE_FULL,
        PROMPT_MODE_NO_TEMP_NO_PATH_CHOOSE,
        PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP,
        PROMPT_MODE_DIRECTIVE_ONLY_NO_TEMP_LIGHT,
    }:
        return mode
    raise ValueError(f"unsupported llm prompt_mode: {mode}")


def _optional_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _prompt_history_entries(value: Any) -> tuple[Mapping[str, Any], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return ()
    result: list[Mapping[str, Any]] = []
    for item in value:
        if isinstance(item, Mapping):
            result.append(dict(item))
    return tuple(result)


def _runtime_stop_policy(planning_context: Mapping[str, Any]) -> Mapping[str, Any]:
    value = planning_context.get("runtime_stop_policy")
    return value if isinstance(value, Mapping) else {}


def _backend_name(backend: LlmBackend) -> str:
    value = getattr(backend, "backend_name", None)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return type(backend).__name__


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


__all__ = ["LlmPlanner"]
