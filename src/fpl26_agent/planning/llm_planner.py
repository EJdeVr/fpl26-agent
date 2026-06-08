from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from fpl26_agent.llm.clients import LlmBackend, LlmRequest, LlmResponse
from fpl26_agent.llm.prompt_builder import (
    LLM_PROMPT_SCHEMA_VERSION,
    LlmPromptContext,
    available_group_ids_from_group_index,
    render_llm_prompt,
)
from fpl26_agent.llm.schemas import (
    ChoosePhysoptDirectiveIntent,
    ChoosePhysoptIntent,
    LlmIntent,
    LlmIntentDecodeError,
    RequestMoreFeaturesIntent,
    StopIntent,
    decode_llm_intent,
)
from fpl26_agent.planner_boundary.action_gateway import ActionGateway
from fpl26_agent.planner_boundary.dispatcher import PlannerBoundaryDispatcher
from fpl26_agent.planner_boundary.feature_gateway import FeatureGateway
from fpl26_agent.planner_boundary.requests import (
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
    request_kind,
)
from fpl26_agent.planner_boundary.responses import PlannerBoundaryResponse
from fpl26_agent.planning.attempt_summary import summarize_previous_attempts
from fpl26_agent.planning.base import ActionPlanner, PlannerDecision, PlanningRequest


TraceSink = Callable[[Mapping[str, Any]], None]
ArtifactSink = Callable[[Mapping[str, Any]], Mapping[str, Any] | None]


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

        extra_feature_responses: tuple[Mapping[str, Any], ...] = ()
        feature_request_rounds = 0
        intent: LlmIntent | None = None

        while True:
            prompt_context = self._prompt_context(
                request=request,
                initial=initial,
                extra_feature_responses=extra_feature_responses,
                feature_request_round_index=feature_request_rounds,
            )
            prompt = render_llm_prompt(prompt_context)
            decoded = self._call_and_decode_with_corrections(
                prompt,
                trace,
                planning_request=request,
                feature_request_round_index=feature_request_rounds,
            )
            if decoded.failure_reason is not None:
                return self._invalid(decoded.failure_reason, trace)
            intent = decoded.intent

            if not isinstance(intent, RequestMoreFeaturesIntent):
                break
            max_rounds = _feature_request_round_limit(self.llm_config)
            if feature_request_rounds >= max_rounds:
                trace.feature_request_rounds = feature_request_rounds
                return self._invalid(
                    f"feature request round limit exceeded: {max_rounds}",
                    trace,
                )
            feature_request_rounds += 1
            trace.feature_request_rounds = feature_request_rounds
            extra = self._dispatch_extra_features(dispatcher, intent, trace)
            if extra.failure_reason is not None:
                return self._invalid(extra.failure_reason, trace)
            extra_feature_responses = extra_feature_responses + extra.records

        if intent is None:
            return self._invalid("llm planner produced no intent", trace)
        trace.feature_request_rounds = feature_request_rounds
        return self._decision_from_final_intent(dispatcher, intent, trace)

    def _initial_features(
        self,
        dispatcher: PlannerBoundaryDispatcher,
        trace: _TraceBuilder,
    ) -> "_InitialFeatures":
        global_response = _dispatch_required(dispatcher, GetGlobalFeatures(), trace)
        if global_response.failure_reason is not None:
            return _InitialFeatures(failure_reason=global_response.failure_reason)

        group_response = _dispatch_required(dispatcher, ListPathGroups(), trace)
        if group_response.failure_reason is not None:
            return _InitialFeatures(failure_reason=group_response.failure_reason)

        most_critical_response = _dispatch_required(
            dispatcher,
            GetMostCriticalGroupFeatures(),
            trace,
        )
        if most_critical_response.failure_reason is not None:
            return _InitialFeatures(failure_reason=most_critical_response.failure_reason)

        overlap_response = _dispatch_required(
            dispatcher,
            GetOverlapSummaryWithGroupContext(),
            trace,
        )
        if overlap_response.failure_reason is not None:
            return _InitialFeatures(failure_reason=overlap_response.failure_reason)

        group_index = group_response.response.payload or {}
        most_critical_group = most_critical_response.response.payload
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
            if route_response.failure_reason is not None:
                return _InitialFeatures(failure_reason=route_response.failure_reason)
            route_pressure_payload = route_response.response.payload

        return _InitialFeatures(
            global_features=global_response.response.payload,
            group_index=group_index,
            most_critical_group_features=most_critical_group,
            most_critical_route_pressure=route_pressure_payload,
            overlap_summary_with_group_context=overlap_response.response.payload,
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
            enable_temporary_setup_wns_target=_llm_prompt_enable_temporary_setup_wns_target(
                self.llm_config
            ),
            enable_path_group_targeting=_llm_prompt_enable_path_group_targeting(
                self.llm_config
            ),
            enable_choose_physopt=_llm_prompt_enable_choose_physopt(self.llm_config),
        )

    def _call_backend(
        self,
        prompt: str,
        trace: "_TraceBuilder",
        *,
        planning_request: PlanningRequest,
        feature_request_round_index: int,
    ) -> "_BackendCall":
        llm_request = LlmRequest(
            prompt=prompt,
            timeout_sec=_prompt_timeout_sec(self.llm_config),
            debug=_llm_debug(self.llm_config),
            reasoning_effort=_reasoning_effort(self.llm_config),
        )
        call_index = trace.add_prompt(prompt)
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
            }
        )
        if prompt_artifact:
            trace.set_prompt_artifact(call_index, prompt_artifact)
        response = self.backend.complete(llm_request)
        trace.add_response(response)
        return _BackendCall(call_index=call_index, response=response)

    def _call_and_decode_with_corrections(
        self,
        prompt: str,
        trace: "_TraceBuilder",
        *,
        planning_request: PlanningRequest,
        feature_request_round_index: int,
    ) -> "_DecodedIntentResult":
        current_prompt = prompt
        correction_attempt = 0
        while True:
            backend_call = self._call_backend(
                current_prompt,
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
                return _DecodedIntentResult(failure_reason=response.failure_reason)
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
                correction_prompt = _correction_prompt(
                    original_prompt=prompt,
                    raw_response=response.raw_text,
                    error=str(exc),
                    correction_attempt=correction_attempt,
                    debug=_llm_debug(self.llm_config),
                )
                trace.add_correction(
                    error=error,
                    correction_attempt=correction_attempt,
                    correction_kind=_correction_kind(response.raw_text, str(exc)),
                )
                current_prompt = correction_prompt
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
                "backend_metadata": response.metadata,
                "decoded_intent": decoded_intent,
                "error": error,
            }
        )
        if response_artifact:
            trace.set_response_artifact(backend_call.call_index, response_artifact)

    def _write_artifact(self, payload: Mapping[str, Any]) -> Mapping[str, Any] | None:
        if self.artifact_sink is None:
            return None
        return self.artifact_sink(payload)

    def _dispatch_extra_features(
        self,
        dispatcher: PlannerBoundaryDispatcher,
        intent: RequestMoreFeaturesIntent,
        trace: "_TraceBuilder",
    ) -> "_ExtraFeatureResult":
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
                    return _ExtraFeatureResult(failure_reason=group_response.failure_reason)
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
                    return _ExtraFeatureResult(failure_reason=route_response.failure_reason)
                record["route_pressure"] = route_response.response.payload
            records.append(record)
        return _ExtraFeatureResult(records=tuple(records))

    def _decision_from_final_intent(
        self,
        dispatcher: PlannerBoundaryDispatcher,
        intent: LlmIntent,
        trace: "_TraceBuilder",
    ) -> PlannerDecision:
        if isinstance(intent, StopIntent):
            decision = PlannerDecision.stop(intent.reason, raw_response=trace.payload())
            self._emit_trace(decision.raw_response)
            return decision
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
        return self._invalid(f"unexpected final intent: {type(intent).__name__}", trace)

    def _action_decision(
        self,
        dispatcher: PlannerBoundaryDispatcher,
        action_request: PlannerBoundaryRequest,
        trace: "_TraceBuilder",
    ) -> PlannerDecision:
        response = dispatcher.handle(action_request)
        trace.add_boundary_response(action_request, response)
        if not response.ok:
            return self._invalid(_response_error_reason(response), trace)
        if response.planned_action is None:
            return self._invalid("boundary action response missing planned_action", trace)
        decision = PlannerDecision.choose_action(
            response.planned_action,
            raw_response=trace.payload(),
        )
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
class _BoundaryDispatchResult:
    response: PlannerBoundaryResponse
    failure_reason: str | None = None


@dataclass(frozen=True)
class _ExtraFeatureResult:
    records: tuple[Mapping[str, Any], ...] = ()
    failure_reason: str | None = None


@dataclass(frozen=True)
class _BackendCall:
    call_index: int
    response: LlmResponse


@dataclass(frozen=True)
class _DecodedIntentResult:
    intent: LlmIntent | None = None
    failure_reason: str | None = None


@dataclass
class _TraceBuilder:
    backend: str
    prompt_schema_version: str = LLM_PROMPT_SCHEMA_VERSION
    prompt_hashes: list[str] = field(default_factory=list)
    raw_response_hashes: list[str] = field(default_factory=list)
    llm_calls: list[dict[str, Any]] = field(default_factory=list)
    boundary_request_trace: list[dict[str, Any]] = field(default_factory=list)
    correction_retries: list[dict[str, Any]] = field(default_factory=list)
    decoded_intent: Mapping[str, Any] | None = None
    feature_request_rounds: int = 0
    duration_sec: float = 0.0
    validation_error: str | None = None
    debug: str = ""

    def add_prompt(self, prompt: str) -> int:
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
                "backend_metadata": response.metadata,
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
            "correction_retries": list(self.correction_retries),
            "duration_sec": self.duration_sec,
            "llm_calls": list(self.llm_calls),
        }
        if self.debug:
            result["debug"] = self.debug
        if self.validation_error:
            result["validation_error"] = self.validation_error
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


def _correction_prompt(
    *,
    original_prompt: str,
    raw_response: str,
    error: str,
    correction_attempt: int,
    debug: bool,
) -> str:
    return "\n\n".join(
        (
            original_prompt.rstrip(),
            _correction_text(
                raw_response=raw_response,
                error=error,
                correction_attempt=correction_attempt,
                debug=debug,
            ),
        )
    ).strip() + "\n"


def _correction_text(
    *,
    raw_response: str,
    error: str,
    correction_attempt: int,
    debug: bool,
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
            "You chose a physopt directive action but included scoped physopt arguments such as target, group_ids, path groups, or options. Directive physopt is always global and cannot name path groups or option switches.",
            _directive_shape(),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _looks_like_scoped_physopt_with_directive_arguments(payload, kind):
        return _correction_block(
            prefix,
            "You chose scoped physopt but included directive-style arguments. Scoped physopt uses target plus options; it does not accept directive.",
            _physopt_shape(),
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
            shape=_directive_shape(),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    if _kind_matches(kind, "choose_physopt"):
        return _known_action_correction(
            prefix=prefix,
            action_name="scoped physopt",
            shape=_physopt_shape(),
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

    if _kind_matches(kind, "stop"):
        return _known_action_correction(
            prefix=prefix,
            action_name="stop",
            shape=_stop_shape(),
            debug=debug,
            invalid_excerpt=invalid_excerpt,
        )

    return "\n\n".join(
        (
            prefix,
            "The requested action could not be recognized. Valid actions are choose_physopt, choose_physopt_directive, request_more_features, and stop.",
            "Valid output shapes:",
            "Scoped physopt:",
            _json_example(_physopt_shape()),
            "Directive physopt:",
            _json_example(_directive_shape()),
            "Extra features:",
            _json_example(_request_more_features_shape()),
            "Stop:",
            _json_example(_stop_shape()),
            _debug_shape_note(debug),
            invalid_excerpt,
        )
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
        "stop": {"stop"},
    }
    return normalized in aliases.get(expected, {expected})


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


def _physopt_shape() -> dict[str, Any]:
    return {
        "kind": "choose_physopt",
        "target": {
            "mode": "groups",
            "group_ids": ["PG_AUTO_0"],
        },
        "options": ["routing_opt", "placement_opt"],
        "temporary_setup_wns_target_ns": -0.5,
        "rationale": "Brief evidence-based rationale.",
    }


def _directive_shape() -> dict[str, Any]:
    return {
        "kind": "choose_physopt_directive",
        "directive": "Explore",
        "temporary_setup_wns_target_ns": -0.5,
        "rationale": "Brief evidence-based rationale.",
    }


def _request_more_features_shape() -> dict[str, Any]:
    return {
        "kind": "request_more_features",
        "group_ids": ["PG_AUTO_1"],
        "include_group_features": True,
        "include_route_pressure": True,
    }


def _stop_shape() -> dict[str, Any]:
    return {
        "kind": "stop",
        "reason": "No promising action remains within the time budget.",
    }


def _debug_shape_note(debug: bool) -> str:
    if not debug:
        return "Do not include any other fields."
    return "Only the optional debug string may be added beyond this shape."


def _json_example(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True)


def _invalid_response_excerpt(raw_response: str) -> str:
    text = raw_response.strip()
    if len(text) > 1200:
        text = text[:1200] + "... [truncated]"
    return "Rejected response:\n" + text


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


def _llm_debug(config: Any) -> bool:
    return bool(getattr(config, "debug", False))


def _prompt_timeout_sec(config: Any) -> float:
    value = getattr(config, "prompt_timeout_sec", 120)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return 120.0
    return float(value)


def _reasoning_effort(config: Any) -> str | None:
    value = getattr(config, "codex_reasoning_effort", None)
    return value.strip() if isinstance(value, str) and value.strip() else None


def _feature_request_round_limit(config: Any) -> int:
    value = getattr(config, "max_feature_request_rounds_per_iteration", 1)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 1
    return value


def _llm_prompt_enable_temporary_setup_wns_target(config: Any) -> bool:
    value = getattr(config, "prompt_enable_temporary_setup_wns_target", True)
    return value if isinstance(value, bool) else True


def _llm_prompt_enable_path_group_targeting(config: Any) -> bool:
    value = getattr(config, "prompt_enable_path_group_targeting", True)
    return value if isinstance(value, bool) else True


def _llm_prompt_enable_choose_physopt(config: Any) -> bool:
    value = getattr(config, "prompt_enable_choose_physopt", True)
    return value if isinstance(value, bool) else True


def _optional_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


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
