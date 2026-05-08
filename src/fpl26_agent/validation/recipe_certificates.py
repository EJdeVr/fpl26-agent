from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from fpl26_agent.recipes.base import RecipeScopeKind, stable_scope_digest
from fpl26_agent.types import ActionId, EquivalenceReasonCode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


P5_CERTIFICATE_VALID = "p5_physical_only_valid"
P5_CERTIFICATE_INVALID = "p5_physical_only_invalid"

_REROUTE_ACTIONS = {
    ActionId.REROUTE_HOT_BRANCH.value,
    ActionId.REROUTE_SHARED_SUBPATH.value,
}
_PHYSOPT_ACTIONS = {
    ActionId.PHYSOPT_RUNTIME.value,
    ActionId.PHYSOPT_EXPLORE.value,
}
_P5_ACTIONS = _REROUTE_ACTIONS | _PHYSOPT_ACTIONS

_ALLOWED_REROUTE_VIVADO_REPAIR_MODES = {
    "targeted_nets_delay",
    "targeted_nets_auto_delay",
}
_EXPECTED_PHYSOPT = {
    ActionId.PHYSOPT_RUNTIME.value: (
        "scoped_routing_opt",
        ("-routing_opt", "-path_groups"),
    ),
    ActionId.PHYSOPT_EXPLORE.value: (
        "scoped_placement_routing_opt",
        ("-placement_opt", "-routing_opt", "-path_groups"),
    ),
}


@dataclass(frozen=True)
class RecipeCertificateValidation:
    ok: bool
    reason: EquivalenceReasonCode
    status: str
    detail: str
    certificate_payload: Mapping[str, Any] | None = None


def supports_p5_recipe_certificate(action_id: str) -> bool:
    return action_id in _P5_ACTIONS


def validate_p5_recipe_certificate(
    *,
    certificate_path: str | Path,
    candidate_id: str,
    iteration: int,
    action_id: str,
    before_checkpoint: str | Path | None,
    after_checkpoint: str | Path | None,
) -> RecipeCertificateValidation:
    path = Path(certificate_path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return RecipeCertificateValidation(
            ok=False,
            reason=EquivalenceReasonCode.MALFORMED_CERTIFICATE,
            status="malformed",
            detail="Recipe-certificate JSON could not be parsed",
        )
    errors = _validate_common_p5_certificate(
        payload=payload,
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        before_checkpoint=before_checkpoint,
        after_checkpoint=after_checkpoint,
    )
    if not errors and action_id in _PHYSOPT_ACTIONS:
        errors.extend(_validate_physopt_certificate(payload, action_id=action_id))
    elif not errors and action_id in _REROUTE_ACTIONS:
        errors.extend(_validate_selective_reroute_certificate(payload))
    if errors:
        return RecipeCertificateValidation(
            ok=False,
            reason=EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID,
            status=P5_CERTIFICATE_INVALID,
            detail="; ".join(errors),
            certificate_payload=payload if isinstance(payload, Mapping) else None,
        )
    return RecipeCertificateValidation(
        ok=True,
        reason=EquivalenceReasonCode.RECIPE_CERTIFICATE_MATCH,
        status=P5_CERTIFICATE_VALID,
        detail="P5 physical-only recipe certificate validated",
        certificate_payload=payload,
    )


def _validate_common_p5_certificate(
    *,
    payload: object,
    candidate_id: str,
    iteration: int,
    action_id: str,
    before_checkpoint: str | Path | None,
    after_checkpoint: str | Path | None,
) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, Mapping):
        return ["certificate root must be a JSON object"]
    _expect(payload.get("schema_version") == 1, errors, "schema_version must be 1")
    _expect(payload.get("candidate_id") == candidate_id, errors, "candidate_id mismatch")
    _expect(payload.get("iteration") == iteration, errors, "iteration mismatch")
    _expect(payload.get("action_id") == action_id, errors, "action_id mismatch")
    _expect(action_id in _P5_ACTIONS, errors, "unsupported P5 certificate action")
    _expect(
        payload.get("equivalence_mode") == "RECIPE_CERTIFICATE",
        errors,
        "equivalence_mode must be RECIPE_CERTIFICATE",
    )
    _expect(
        payload.get("mutation_status") == "MUTATED_SCRATCH",
        errors,
        "mutation_status must be MUTATED_SCRATCH",
    )
    scope_data = payload.get("scope_data")
    _expect(isinstance(scope_data, Mapping), errors, "scope_data must be an object")
    scope_kind = payload.get("scope_kind")
    if isinstance(scope_data, Mapping) and isinstance(scope_kind, str):
        try:
            recomputed = stable_scope_digest(
                scope_kind=RecipeScopeKind(scope_kind),
                scope_data=scope_data,
            )
            _expect(
                payload.get("scope_digest") == recomputed,
                errors,
                "scope_digest mismatch",
            )
        except ValueError:
            errors.append("unsupported scope_kind")
    if after_checkpoint is not None:
        scratch_path = payload.get("scratch_checkpoint_path")
        _expect(
            isinstance(scratch_path, str)
            and Path(scratch_path).resolve() == Path(after_checkpoint).resolve(),
            errors,
            "scratch checkpoint path mismatch",
        )
    if before_checkpoint is not None and isinstance(scope_data, Mapping):
        source_identity = scope_data.get("source_checkpoint_identity")
        _expect(
            _identity_matches_checkpoint(source_identity, before_checkpoint),
            errors,
            "source checkpoint identity mismatch",
        )
    return errors


def _validate_physopt_certificate(
    payload: Mapping[str, Any],
    *,
    action_id: str,
) -> list[str]:
    errors: list[str] = []
    scope_data = payload.get("scope_data")
    if not isinstance(scope_data, Mapping):
        return ["physopt scope_data must be an object"]
    expected_mode, option_prefix = _EXPECTED_PHYSOPT[action_id]
    path_group = scope_data.get("path_group")
    expected_options = (*option_prefix, path_group)
    _expect(payload.get("recipe_name") == "physopt_portfolio", errors, "invalid physopt recipe_name")
    _expect(payload.get("scope_kind") == "physopt_design", errors, "invalid physopt scope_kind")
    _expect(
        scope_data.get("physopt_mode") == expected_mode,
        errors,
        "physopt_mode mismatch",
    )
    _expect(
        isinstance(path_group, str) and bool(path_group.strip()),
        errors,
        "physopt path_group is missing",
    )
    _expect(
        tuple(scope_data.get("options") or ()) == expected_options,
        errors,
        "physopt options are not the whitelisted physical-only command line",
    )
    _expect(
        isinstance(scope_data.get("timeout_sec"), int) and scope_data["timeout_sec"] > 0,
        errors,
        "physopt timeout_sec must be a positive integer",
    )
    return errors


def _validate_selective_reroute_certificate(payload: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    scope_data = payload.get("scope_data")
    if not isinstance(scope_data, Mapping):
        return ["reroute scope_data must be an object"]
    rw_localization = scope_data.get("rw_localization")
    repair_scope = (
        rw_localization.get("repair_scope")
        if isinstance(rw_localization, Mapping)
        else None
    )
    vivado_repair = scope_data.get("vivado_repair")
    repair_nets = (
        tuple(repair_scope.get("net_names") or ())
        if isinstance(repair_scope, Mapping)
        else ()
    )
    _expect(payload.get("recipe_name") == "selective_reroute", errors, "invalid reroute recipe_name")
    _expect(payload.get("scope_kind") == "selective_reroute", errors, "invalid reroute scope_kind")
    _expect(scope_data.get("damage_mode") == "branch_subtree", errors, "invalid reroute damage_mode")
    _expect(
        scope_data.get("repair_mode") in {
            "auto",
            "targeted_nets_delay",
            "targeted_nets_auto_delay",
        },
        errors,
        "invalid reroute requested repair_mode",
    )
    _expect(
        isinstance(scope_data.get("selected_branch_evidence"), list)
        and len(scope_data["selected_branch_evidence"]) > 0,
        errors,
        "selected_branch_evidence is empty",
    )
    _expect(isinstance(rw_localization, Mapping), errors, "rw_localization is missing")
    if isinstance(rw_localization, Mapping):
        _expect(rw_localization.get("status") == "ok", errors, "RapidWright status is not ok")
        _expect(isinstance(repair_scope, Mapping), errors, "repair_scope is missing")
    if isinstance(repair_scope, Mapping):
        _expect(
            repair_scope.get("mode") == "targeted_nets_delay",
            errors,
            "RapidWright repair scope must be net-based",
        )
        _expect(len(repair_nets) > 0, errors, "repair_scope net_names is empty")
        _expect(not repair_scope.get("pin_names"), errors, "repair_scope pin_names must be empty")
    _expect(isinstance(vivado_repair, Mapping), errors, "vivado_repair evidence is missing")
    if isinstance(vivado_repair, Mapping):
        _expect(
            vivado_repair.get("command_family") == "route_design",
            errors,
            "vivado_repair command family must be route_design",
        )
        _expect(
            vivado_repair.get("repair_mode") in _ALLOWED_REROUTE_VIVADO_REPAIR_MODES,
            errors,
            "vivado_repair mode is not whitelisted",
        )
        _expect(
            tuple(vivado_repair.get("net_names") or ()) == repair_nets,
            errors,
            "vivado_repair net scope does not match RapidWright repair scope",
        )
        _expect(
            not vivado_repair.get("pin_names"),
            errors,
            "vivado_repair pin_names must be empty",
        )
        _expect(
            vivado_repair.get("route_clean_validation")
            == "immediate_report_route_status",
            errors,
            "route-clean validation evidence is missing",
        )
    return errors


def _identity_matches_checkpoint(value: object, checkpoint: str | Path) -> bool:
    if not isinstance(value, Mapping):
        return False
    identity = fingerprint_checkpoint(checkpoint)
    return (
        value.get("byte_count") == identity.byte_count
        and value.get("sha256") == identity.sha256
    )


def _expect(condition: bool, errors: list[str], message: str) -> None:
    if not condition:
        errors.append(message)
