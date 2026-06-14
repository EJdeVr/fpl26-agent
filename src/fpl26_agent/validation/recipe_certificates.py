from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.recipes.base import RecipeScopeKind, stable_scope_digest
from fpl26_agent.recipes.physopt_directive import (
    PHYSOPT_ACCEPTED_DIRECTIVE_NAMES,
    PHYSOPT_COMPREHENSIVE_OPTION_ARGS,
    comprehensive_physopt_command,
    is_comprehensive_physopt_directive,
)
from fpl26_agent.recipes.physopt_portfolio import PHYSOPT_OPTION_TO_ARG
from fpl26_agent.types import ActionId, EquivalenceReasonCode
from fpl26_agent.utils.json_io import read_json
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


PHYSICAL_ONLY_CERTIFICATE_VALID = "physical_only_recipe_valid"
PHYSICAL_ONLY_CERTIFICATE_INVALID = "physical_only_recipe_invalid"
PHYSICAL_ONLY_CERTIFICATE_METHOD = "recipe_certificate_physical_only_v1"

REPLICATION_CERTIFICATE_VALID = "clustered_replication_valid"
REPLICATION_CERTIFICATE_INVALID = "clustered_replication_invalid"
REPLICATION_CERTIFICATE_UNSUPPORTED = "unsupported_replication_certificate"
REPLICATION_CERTIFICATE_METHOD = "replication_certificate_clustered_v1"
REPLICATION_CERTIFICATE_DIGEST_PREFIX = "replication-certificate-sha256:"
EQUIVALENT_STRUCTURAL_DIGEST_PREFIX = "structural-sha256:"

_REROUTE_ACTIONS = {
    ActionId.REROUTE_HOT_BRANCH.value,
    ActionId.REROUTE_SHARED_SUBPATH.value,
}
_PHYSOPT_ACTIONS = {
    ActionId.PHYSOPT_DESIGN.value,
    ActionId.PHYSOPT_DIRECTIVE.value,
}
_LOCAL_PHYSICAL_ACTIONS = {
    ActionId.LOCAL_REPLACE.value,
    ActionId.HARDBLOCK_NEIGHBOUR_REPAIR.value,
}
_PHYSICAL_ONLY_ACTIONS = _REROUTE_ACTIONS | _PHYSOPT_ACTIONS | _LOCAL_PHYSICAL_ACTIONS
_REPLICATION_ACTIONS = {
    ActionId.REPLICATE_CLUSTERED_SMALL.value,
    ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
}
_SUPPORTED_LUT_PRIMITIVES = {"LUT1", "LUT2", "LUT3", "LUT4", "LUT5", "LUT6"}
_EQUIVALENT_STRUCTURAL_DIGEST_FIELDS = (
    "method",
    "primitive_type",
    "init",
    "input_net_by_pin",
)
_REPLICATION_TYPES = {
    "ff_driver_fanout_replication_v1",
    "lut_cell_replication_v1",
    "equivalent_driver_rewire_v1",
    "short_cone_replication_v1",
}
_REPLICATION_SUPPORTED_SOURCE_KINDS = {
    "ff",
    "lut",
    "equivalent_driver",
    "short_cone",
}
_METHOD_BY_REPLICATION_TYPE = {
    "ff_driver_fanout_replication_v1": {
        "controlled_ff_clone_v1",
        "fanout_optimization_cut_fanout_v1",
    },
    "lut_cell_replication_v1": "lut_cell_clone_v1",
    "equivalent_driver_rewire_v1": "equivalent_driver_rewire_v1",
    "short_cone_replication_v1": "short_cone_clone_v1",
}
_SOURCE_KIND_BY_REPLICATION_TYPE = {
    "ff_driver_fanout_replication_v1": "ff",
    "lut_cell_replication_v1": "lut",
    "equivalent_driver_rewire_v1": "equivalent_driver",
    "short_cone_replication_v1": "short_cone",
}
_PROOF_KEY_BY_REPLICATION_TYPE = {
    "ff_driver_fanout_replication_v1": "ff_driver_fanout",
    "lut_cell_replication_v1": "lut_cell_clone",
    "equivalent_driver_rewire_v1": "equivalent_driver_rewire",
    "short_cone_replication_v1": "short_cone_clone",
}
_FF_REQUIRED_BOUNDARY_PINS_BY_PRIMITIVE = {
    "FDRE": ("D", "C", "CE", "R"),
    "FDSE": ("D", "C", "CE", "S"),
    "FDCE": ("D", "C", "CE", "CLR"),
    "FDPE": ("D", "C", "CE", "PRE"),
}

_ALLOWED_REROUTE_VIVADO_REPAIR_MODES = {
    "targeted_nets_delay",
    "targeted_nets_auto_delay",
}
@dataclass(frozen=True)
class RecipeCertificateValidation:
    ok: bool
    reason: EquivalenceReasonCode
    status: str
    detail: str
    certificate_payload: Mapping[str, Any] | None = None


def supports_physical_only_recipe_certificate(action_id: str) -> bool:
    return action_id in _PHYSICAL_ONLY_ACTIONS


def supports_replication_certificate(action_id: str) -> bool:
    return action_id in _REPLICATION_ACTIONS


def validate_replication_certificate_schema(payload: Mapping[str, Any]) -> None:
    _replication_certificate_validator().validate(_json_ready(payload))


def replication_certificate_to_dict(payload: Mapping[str, Any]) -> dict[str, Any]:
    return dict(_json_ready(payload))


def replication_certificate_digest(payload: Mapping[str, Any]) -> str:
    semantic_payload = {
        str(key): _json_ready(value)
        for key, value in payload.items()
        if key != "certificate_digest"
    }
    encoded = json.dumps(
        semantic_payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return REPLICATION_CERTIFICATE_DIGEST_PREFIX + hashlib.sha256(encoded).hexdigest()


def equivalent_structural_proof_digest(payload: Mapping[str, Any]) -> str:
    semantic_payload = {
        field: _json_ready(payload.get(field))
        for field in _EQUIVALENT_STRUCTURAL_DIGEST_FIELDS
    }
    encoded = json.dumps(
        semantic_payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return EQUIVALENT_STRUCTURAL_DIGEST_PREFIX + hashlib.sha256(encoded).hexdigest()


def validate_physical_only_recipe_certificate(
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
    errors = _validate_common_physical_only_certificate(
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
            status=PHYSICAL_ONLY_CERTIFICATE_INVALID,
            detail="; ".join(errors),
            certificate_payload=payload if isinstance(payload, Mapping) else None,
        )
    return RecipeCertificateValidation(
        ok=True,
        reason=EquivalenceReasonCode.RECIPE_CERTIFICATE_MATCH,
        status=PHYSICAL_ONLY_CERTIFICATE_VALID,
        detail="Physical-only recipe certificate validated",
        certificate_payload=payload,
    )


def validate_replication_certificate(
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
            detail="Replication-certificate JSON could not be parsed",
        )
    if not isinstance(payload, Mapping):
        return RecipeCertificateValidation(
            ok=False,
            reason=EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID,
            status=REPLICATION_CERTIFICATE_INVALID,
            detail="certificate root must be a JSON object",
        )

    unsupported = _unsupported_replication_certificate_reason(payload, action_id=action_id)
    if unsupported is not None:
        return RecipeCertificateValidation(
            ok=False,
            reason=EquivalenceReasonCode.UNSUPPORTED_CERTIFICATE_MODE,
            status=REPLICATION_CERTIFICATE_UNSUPPORTED,
            detail=unsupported,
            certificate_payload=payload,
        )

    errors = _validate_replication_schema(payload)
    if not errors:
        errors.extend(
            _validate_common_replication_certificate(
                payload=payload,
                candidate_id=candidate_id,
                iteration=iteration,
                action_id=action_id,
                before_checkpoint=before_checkpoint,
                after_checkpoint=after_checkpoint,
            )
        )
    if not errors:
        errors.extend(_validate_replication_variant_proof(payload))
    if errors:
        return RecipeCertificateValidation(
            ok=False,
            reason=EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID,
            status=REPLICATION_CERTIFICATE_INVALID,
            detail="; ".join(errors),
            certificate_payload=payload,
        )
    return RecipeCertificateValidation(
        ok=True,
        reason=EquivalenceReasonCode.RECIPE_CERTIFICATE_MATCH,
        status=REPLICATION_CERTIFICATE_VALID,
        detail="Clustered-replication certificate validated",
        certificate_payload=payload,
    )


def _unsupported_replication_certificate_reason(
    payload: Mapping[str, Any],
    *,
    action_id: str,
) -> str | None:
    if action_id not in _REPLICATION_ACTIONS:
        return "unsupported replication action"
    if payload.get("certificate_kind") != "clustered_replication_v1":
        return "unsupported replication certificate kind"
    replication_type = payload.get("replication_type")
    if replication_type not in _REPLICATION_TYPES:
        return "unsupported replication_type"
    return None


def _validate_replication_schema(payload: Mapping[str, Any]) -> list[str]:
    errors = sorted(
        _replication_certificate_validator().iter_errors(_json_ready(payload)),
        key=lambda error: tuple(str(item) for item in error.path),
    )
    return [
        "schema violation"
        + (f" at {_format_error_path(error.path)}" if error.path else "")
        + f": {error.message}"
        for error in errors
    ]


def _validate_common_replication_certificate(
    *,
    payload: Mapping[str, Any],
    candidate_id: str,
    iteration: int,
    action_id: str,
    before_checkpoint: str | Path | None,
    after_checkpoint: str | Path | None,
) -> list[str]:
    errors: list[str] = []
    replication_type = payload.get("replication_type")
    caps = payload.get("selected_planner_caps")
    actual = payload.get("selected_actual_values")
    source = payload.get("source_object")
    original_sinks = payload.get("original_sinks")
    sink_partition = payload.get("sink_partition")
    replica_map = payload.get("replica_map")
    boundary_pins = payload.get("preserved_boundary_pins")
    changed_objects = payload.get("changed_objects")
    repair_scope = payload.get("vivado_repair_scope")
    worker_evidence = payload.get("worker_evidence")

    _expect(payload.get("candidate_id") == candidate_id, errors, "candidate_id mismatch")
    _expect(payload.get("iteration") == iteration, errors, "iteration mismatch")
    _expect(payload.get("action_id") == action_id, errors, "action_id mismatch")
    if before_checkpoint is not None:
        _expect(
            _identity_matches_checkpoint_path(
                payload.get("source_checkpoint_identity"),
                before_checkpoint,
            ),
            errors,
            "source checkpoint identity mismatch",
        )
    if after_checkpoint is not None:
        _expect(
            _identity_matches_checkpoint_path(
                payload.get("candidate_checkpoint_identity"),
                after_checkpoint,
            ),
            errors,
            "candidate checkpoint identity mismatch",
        )

    if isinstance(caps, Mapping):
        allowed_types = caps.get("allowed_replication_types")
        _expect(
            isinstance(allowed_types, list) and replication_type in allowed_types,
            errors,
            "replication_type not allowed by selected planner caps",
        )
    if isinstance(source, Mapping):
        source_kind = source.get("source_object_kind")
        _expect(
            source_kind in _REPLICATION_SUPPORTED_SOURCE_KINDS,
            errors,
            "unsupported source object kind",
        )
        _expect(
            source_kind == _SOURCE_KIND_BY_REPLICATION_TYPE.get(str(replication_type)),
            errors,
            "source object kind does not match replication_type",
        )
        for flag in ("is_clock", "is_static", "is_constant", "is_unresolved", "is_broad_control"):
            _expect(source.get(flag) is False, errors, f"source object {flag} must be false")

    original_pins = _logical_sink_pin_set(original_sinks)
    _expect(bool(original_pins), errors, "original sink set is empty")
    if isinstance(original_sinks, list):
        _expect(
            len(original_sinks) == len(original_pins),
            errors,
            "original sink set contains duplicate logical pins",
        )
    partition_pins = _partition_sink_pins(sink_partition)
    _expect(
        partition_pins.seen == original_pins and not partition_pins.duplicates,
        errors,
        "sink partition must cover every original sink exactly once",
    )
    if partition_pins.duplicates:
        errors.append("sink partition contains duplicate sinks")
    if isinstance(caps, Mapping) and isinstance(actual, Mapping):
        max_candidate_sinks = _int(caps.get("max_candidate_sinks"))
        max_sink_groups = _int(caps.get("max_sink_groups"))
        full_sink_proof_cap = max_candidate_sinks * max(1, max_sink_groups)
        _expect(
            _int(actual.get("candidate_sink_count")) == len(original_pins),
            errors,
            "candidate_sink_count does not match original sink count",
        )
        _expect(
            len(original_pins) <= full_sink_proof_cap,
            errors,
            "candidate sink count exceeds max_candidate_sinks times max_sink_groups",
        )
        for sink_group in (sink_partition if isinstance(sink_partition, list) else ()):
            if not isinstance(sink_group, Mapping):
                continue
            group_id = str(sink_group.get("group_id") or "")
            if group_id == "original":
                continue
            _expect(
                len(_string_list(sink_group.get("sink_logical_pins"))) <= max_candidate_sinks,
                errors,
                "moved sink group exceeds max_candidate_sinks",
            )
        _expect(
            _int(actual.get("selected_sink_group_count"))
            == _list_len(sink_partition),
            errors,
            "selected_sink_group_count does not match sink_partition",
        )
        _expect(
            _int(actual.get("selected_sink_group_count"))
            <= _int(caps.get("max_sink_groups")),
            errors,
            "selected_sink_group_count exceeds max_sink_groups",
        )
        _expect(
            _int(actual.get("selected_replica_count"))
            <= _int(caps.get("max_replicas")),
            errors,
            "selected_replica_count exceeds max_replicas",
        )
        _expect(
            _int(actual.get("cone_cell_count")) <= _int(caps.get("max_cone_cells")),
            errors,
            "cone_cell_count exceeds max_cone_cells",
        )
        _expect(
            _int(actual.get("cone_depth")) <= _int(caps.get("max_cone_depth")),
            errors,
            "cone_depth exceeds max_cone_depth",
        )
        _expect(
            _int(actual.get("changed_cell_count")) <= _int(caps.get("max_changed_cells")),
            errors,
            "changed_cell_count exceeds max_changed_cells",
        )
        _expect(
            _int(actual.get("changed_net_count")) <= _int(caps.get("max_changed_nets")),
            errors,
            "changed_net_count exceeds max_changed_nets",
        )
    if isinstance(actual, Mapping) and isinstance(changed_objects, Mapping):
        logical_cells = _string_list(changed_objects.get("logical_cells"))
        physical_cells = _string_list(changed_objects.get("physical_cells"))
        logical_nets = _string_list(changed_objects.get("logical_nets"))
        physical_nets = _string_list(changed_objects.get("physical_nets"))
        logical_cell_set = set(logical_cells)
        physical_cell_set = set(physical_cells)
        logical_net_set = set(logical_nets)
        physical_net_set = set(physical_nets)
        _expect(
            len(logical_cells) == len(logical_cell_set),
            errors,
            "changed logical_cells contains duplicate entries",
        )
        _expect(
            len(physical_cells) == len(physical_cell_set),
            errors,
            "changed physical_cells contains duplicate entries",
        )
        _expect(
            len(logical_nets) == len(logical_net_set),
            errors,
            "changed logical_nets contains duplicate entries",
        )
        _expect(
            len(physical_nets) == len(physical_net_set),
            errors,
            "changed physical_nets contains duplicate entries",
        )
        _expect(
            logical_cell_set == physical_cell_set,
            errors,
            "changed logical_cells and physical_cells must match",
        )
        _expect(
            logical_net_set == physical_net_set,
            errors,
            "changed logical_nets and physical_nets must match",
        )
        _expect(
            _int(actual.get("changed_cell_count"))
            == len(logical_cell_set),
            errors,
            "changed_cell_count does not match changed cells",
        )
        _expect(
            _int(actual.get("changed_net_count"))
            == len(logical_net_set),
            errors,
            "changed_net_count does not match changed nets",
        )

    selected_replica_count = _int(actual.get("selected_replica_count")) if isinstance(actual, Mapping) else -1
    if replication_type == "equivalent_driver_rewire_v1":
        _expect(selected_replica_count == 0, errors, "equivalent-driver rewire must not create replicas")
        _expect(_list_len(replica_map) == 0, errors, "equivalent-driver rewire replica_map must be empty")
    else:
        _expect(selected_replica_count >= 1, errors, "replication must create at least one replica")
        _expect(
            selected_replica_count == _list_len(replica_map),
            errors,
            "selected_replica_count does not match replica_map",
        )
    if isinstance(replica_map, list) and isinstance(source, Mapping):
        original_driver = source.get("source_cell")
        for replica in replica_map:
            if isinstance(replica, Mapping):
                _expect(
                    replica.get("original_driver") == original_driver,
                    errors,
                    "replica original_driver does not reference source object",
                )
    _expect(
        isinstance(boundary_pins, list) and len(boundary_pins) > 0,
        errors,
        "preserved_boundary_pins is empty",
    )
    if isinstance(boundary_pins, list):
        for boundary_pin in boundary_pins:
            if isinstance(boundary_pin, Mapping):
                replica_pin = boundary_pin.get("replica_pin")
                equivalent_pin = boundary_pin.get("equivalent_pin")
                _expect(
                    isinstance(replica_pin, str) and bool(replica_pin)
                    or isinstance(equivalent_pin, str) and bool(equivalent_pin),
                    errors,
                    "preserved boundary pin missing replica or equivalent pin",
                )

    if isinstance(worker_evidence, Mapping):
        expected_method = _METHOD_BY_REPLICATION_TYPE.get(str(replication_type))
        actual_method = worker_evidence.get("method")
        if isinstance(expected_method, set):
            method_ok = actual_method in expected_method
        else:
            method_ok = actual_method == expected_method
        _expect(method_ok, errors, "worker method does not match replication_type")
        errors.extend(_validate_replication_proof_stages(worker_evidence))
    if isinstance(changed_objects, Mapping) and isinstance(repair_scope, Mapping):
        changed_nets = set(_string_list(changed_objects.get("logical_nets"))) | set(
            _string_list(changed_objects.get("physical_nets"))
        )
        changed_cells = set(_string_list(changed_objects.get("logical_cells"))) | set(
            _string_list(changed_objects.get("physical_cells"))
        )
        _expect(
            set(_string_list(repair_scope.get("net_names"))).issubset(changed_nets),
            errors,
            "Vivado repair net scope exceeds changed nets",
        )
        _expect(
            set(_string_list(repair_scope.get("cell_names"))).issubset(changed_cells),
            errors,
            "Vivado repair cell scope exceeds changed cells",
        )
        _expect(
            not _string_list(repair_scope.get("pin_names")),
            errors,
            "Vivado repair pin scope must be empty",
        )

    _expect(
        payload.get("certificate_digest") == replication_certificate_digest(payload),
        errors,
        "certificate_digest mismatch",
    )
    return errors


def _validate_replication_proof_stages(worker_evidence: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    stages = worker_evidence.get("proof_stages")
    _expect(isinstance(stages, Mapping), errors, "worker proof_stages missing")
    if not isinstance(stages, Mapping):
        return errors
    pre_apply = stages.get("pre_apply_admission")
    post_apply = stages.get("post_apply_topology")
    physical_repair = stages.get("physical_repair")
    _expect(isinstance(pre_apply, Mapping), errors, "pre_apply_admission proof missing")
    _expect(isinstance(post_apply, Mapping), errors, "post_apply_topology proof missing")
    _expect(isinstance(physical_repair, Mapping), errors, "physical_repair proof missing")
    if isinstance(pre_apply, Mapping):
        _expect(
            pre_apply.get("stage") == "pre_apply_admission",
            errors,
            "pre_apply_admission stage mismatch",
        )
        _expect(
            pre_apply.get("status") in {"proven", "admitted_speculative", "planned"},
            errors,
            "pre_apply_admission status is not allowed",
        )
    if isinstance(post_apply, Mapping):
        _expect(
            post_apply.get("stage") == "post_apply_topology",
            errors,
            "post_apply_topology stage mismatch",
        )
        _expect(
            post_apply.get("status") == "proven",
            errors,
            "post_apply_topology proof must be proven",
        )
    if isinstance(physical_repair, Mapping):
        _expect(
            physical_repair.get("stage") == "physical_repair",
            errors,
            "physical_repair stage mismatch",
        )
        _expect(
            bool(physical_repair.get("status")),
            errors,
            "physical_repair proof missing status",
        )
    return errors


def _validate_replication_variant_proof(payload: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    replication_type = str(payload.get("replication_type"))
    proof_key = _PROOF_KEY_BY_REPLICATION_TYPE.get(replication_type)
    proof_container = payload.get("variant_proof")
    proof = (
        proof_container.get(proof_key)
        if isinstance(proof_container, Mapping) and proof_key is not None
        else None
    )
    if isinstance(proof_container, Mapping) and proof_key is not None:
        extra_proofs = set(proof_container) - {proof_key}
        _expect(
            not extra_proofs,
            errors,
            "variant_proof contains proofs unrelated to replication_type",
        )
    _expect(isinstance(proof, Mapping), errors, f"missing {proof_key} proof")
    if not isinstance(proof, Mapping):
        return errors
    original_pins = _logical_sink_pin_set(payload.get("original_sinks"))
    source = payload.get("source_object")
    source_object = source
    source_cell = source.get("source_cell") if isinstance(source, Mapping) else None
    actual = payload.get("selected_actual_values")
    replica_count = _int(actual.get("selected_replica_count")) if isinstance(actual, Mapping) else -1

    if replication_type == "ff_driver_fanout_replication_v1":
        _expect(proof.get("original_ff") == source_cell, errors, "FF proof original_ff mismatch")
        _expect(bool(proof.get("clock_pin")), errors, "FF proof missing clock_pin")
        _expect(bool(proof.get("data_pin")), errors, "FF proof missing data_pin")
        _expect(
            len(_string_list(proof.get("replica_ffs"))) == replica_count,
            errors,
            "FF proof replica_ffs does not match selected_replica_count",
        )
        _expect(
            _pins_from_reassignment(proof.get("sink_repartition")) == original_pins,
            errors,
            "FF proof sink_repartition does not cover original sinks",
        )
        _expect(
            _ff_property_rows_match(
                proof.get("cell_property_preservation"),
                source_cell,
                _string_list(proof.get("replica_ffs")),
            ),
            errors,
            "FF proof cell_property_preservation does not prove cloned FF properties",
        )
        errors.extend(
            _validate_ff_boundary_pin_proof(
                payload=payload,
                proof=proof,
                source=source,
                replica_count=replica_count,
            )
        )
    elif replication_type == "lut_cell_replication_v1":
        errors.extend(
            _validate_lut_cell_clone_proof(
                payload=payload,
                proof=proof,
                source=source,
                original_pins=original_pins,
                replica_count=replica_count,
            )
        )
    elif replication_type == "equivalent_driver_rewire_v1":
        original_driver = proof.get("original_driver")
        alternative_driver = proof.get("alternative_driver")
        _expect(
            isinstance(original_driver, Mapping)
            and original_driver.get("cell") == source_cell,
            errors,
            "equivalent-driver proof original_driver mismatch",
        )
        _expect(
            isinstance(alternative_driver, Mapping)
            and bool(alternative_driver.get("cell")),
            errors,
            "equivalent-driver proof missing alternative_driver",
        )
        _expect(
            isinstance(proof.get("structural_equivalence_proof"), Mapping)
            and bool(proof["structural_equivalence_proof"]),
            errors,
            "equivalent-driver proof missing structural_equivalence_proof",
        )
        structural = proof.get("structural_equivalence_proof")
        if isinstance(structural, Mapping):
            _expect(
                structural.get("method") == "same_lut_init_and_inputs_v1",
                errors,
                "equivalent-driver proof must use structural same_lut_init_and_inputs_v1",
            )
            primitive_type = structural.get("primitive_type")
            _expect(
                primitive_type in _SUPPORTED_LUT_PRIMITIVES,
                errors,
                "equivalent-driver structural proof primitive_type must be a supported LUT",
            )
            if isinstance(source, Mapping):
                _expect(
                    primitive_type == source.get("primitive_type"),
                    errors,
                    "equivalent-driver structural proof primitive_type does not match source_object",
                )
                if isinstance(original_driver, Mapping):
                    _expect(
                        original_driver.get("primitive_type") == source.get("primitive_type"),
                        errors,
                        "equivalent-driver original_driver primitive_type mismatch",
                    )
                    _expect(
                        original_driver.get("driver_pin")
                        in {source.get("driver_pin"), source.get("logical_driver")},
                        errors,
                        "equivalent-driver original_driver pin mismatch",
                    )
                    _expect(
                        original_driver.get("net") == source.get("source_net"),
                        errors,
                        "equivalent-driver original_driver net mismatch",
                    )
            _expect(
                isinstance(structural.get("init"), str) and bool(structural.get("init")),
                errors,
                "equivalent-driver structural proof missing init",
            )
            input_net_by_pin = structural.get("input_net_by_pin")
            _expect(
                _non_empty_string_mapping(input_net_by_pin),
                errors,
                "equivalent-driver structural proof missing input_net_by_pin",
            )
            _expect(
                structural.get("digest") == equivalent_structural_proof_digest(structural),
                errors,
                "equivalent-driver structural proof digest mismatch",
            )
            if isinstance(original_driver, Mapping):
                _expect(
                    original_driver.get("init") == structural.get("init"),
                    errors,
                    "equivalent-driver original_driver init mismatch",
                )
                _expect(
                    original_driver.get("input_net_by_pin") == structural.get("input_net_by_pin"),
                    errors,
                    "equivalent-driver original_driver input map mismatch",
                )
            if isinstance(alternative_driver, Mapping):
                _expect(
                    alternative_driver.get("primitive_type") == structural.get("primitive_type"),
                    errors,
                    "equivalent-driver alternative_driver primitive_type mismatch",
                )
                _expect(
                    alternative_driver.get("init") == structural.get("init"),
                    errors,
                    "equivalent-driver alternative_driver init mismatch",
                )
                _expect(
                    alternative_driver.get("input_net_by_pin") == structural.get("input_net_by_pin"),
                    errors,
                    "equivalent-driver alternative_driver input map mismatch",
                )
        boundary_equivalence = proof.get("boundary_input_equivalence")
        _expect(
            isinstance(boundary_equivalence, list) and len(boundary_equivalence) > 0,
            errors,
            "equivalent-driver proof missing boundary_input_equivalence",
        )
        _expect(
            _equivalent_boundary_pins_match(
                proof.get("boundary_input_equivalence"),
                payload.get("preserved_boundary_pins"),
            ),
            errors,
            "equivalent-driver boundary equivalence is not preserved",
        )
        source_driver_pin = (
            original_driver.get("driver_pin")
            if isinstance(original_driver, Mapping)
            else None
        )
        alternative_driver_pin = (
            alternative_driver.get("driver_pin")
            if isinstance(alternative_driver, Mapping)
            else None
        )
        required_drivers = {
            item
            for item in (source_driver_pin, alternative_driver_pin)
            if isinstance(item, str) and item
        }
        for field_name in (
            "planned_sink_reassignment",
            "actual_sink_reassignment",
            "selected_sink_reassignment",
        ):
            _expect(
                _reassignment_covers_exact_drivers(
                    proof.get(field_name),
                    original_pins,
                    required_drivers,
                ),
                errors,
                f"equivalent-driver {field_name} does not cover original sinks",
            )
        _expect(
            _alternative_net_preservation_proven(
                proof.get("alternative_net_before_after"),
                alternative_driver.get("net") if isinstance(alternative_driver, Mapping) else None,
            ),
            errors,
            "equivalent-driver alternative net existing sinks were not preserved",
        )
        _expect(
            _changed_objects_match(proof.get("changed_objects"), payload.get("changed_objects")),
            errors,
            "equivalent-driver proof changed_objects do not match certificate changed_objects",
        )
        if isinstance(proof.get("changed_objects"), Mapping):
            changed = proof.get("changed_objects")
            source_net = source.get("source_net") if isinstance(source, Mapping) else None
            alternative_net = alternative_driver.get("net") if isinstance(alternative_driver, Mapping) else None
            changed_cells = set(_string_list(changed.get("logical_cells"))) | set(
                _string_list(changed.get("physical_cells"))
            )
            changed_nets = set(_string_list(changed.get("logical_nets"))) | set(
                _string_list(changed.get("physical_nets"))
            )
            expected_nets = {
                item
                for item in (source_net, alternative_net)
                if isinstance(item, str) and item
            }
            _expect(
                not changed_cells,
                errors,
                "equivalent-driver rewire changed cell scope must be empty",
            )
            _expect(
                changed_nets == expected_nets,
                errors,
                "equivalent-driver changed net scope must match source and alternative nets",
            )
        _expect(
            _repair_scope_match(
                proof.get("vivado_repair_scope"),
                payload.get("vivado_repair_scope"),
            ),
            errors,
            "equivalent-driver proof vivado_repair_scope does not match certificate",
        )
        _expect(
            isinstance(proof.get("topology_score_components"), Mapping)
            and bool(proof.get("topology_score_components")),
            errors,
            "equivalent-driver proof missing topology_score_components",
        )
        no_state = proof.get("no_state_divergence_proof")
        _expect(
            isinstance(no_state, Mapping),
            errors,
            "equivalent-driver proof missing no_state_divergence_proof",
        )
        if isinstance(no_state, Mapping):
            _expect(
                no_state.get("method") == "combinational_lut_same_inputs_and_init_v1",
                errors,
                "equivalent-driver no_state_divergence_proof must be structural",
            )
            _expect(
                no_state.get("stateful_elements_proven_absent") is True,
                errors,
                "equivalent-driver no_state_divergence_proof must prove no state",
            )
            if isinstance(structural, Mapping):
                _expect(
                    no_state.get("structural_proof_digest") == structural.get("digest"),
                    errors,
                    "equivalent-driver no_state_divergence_proof digest mismatch",
                )
    elif replication_type == "short_cone_replication_v1":
        cone_cells = _string_list(proof.get("cone_cells"))
        topo_order = _string_list(proof.get("acyclic_topological_order"))
        changed_net_names: set[str] = set()
        if isinstance(payload.get("changed_objects"), Mapping):
            changed_objects = payload.get("changed_objects")
            changed_net_names = set(_string_list(changed_objects.get("logical_nets"))) | set(
                _string_list(changed_objects.get("physical_nets"))
            )
        repair_net_names: set[str] = set()
        if isinstance(payload.get("vivado_repair_scope"), Mapping):
            repair_scope = payload.get("vivado_repair_scope")
            repair_net_names = set(_string_list(repair_scope.get("net_names")))
        root_replica_driver_pins: set[str] = set()
        replica_output_nets = _replica_output_nets(payload.get("replica_map"))
        replica_ids = _replica_ids(payload.get("replica_map"))
        replica_ids_ordered = _replica_ids_in_order(payload.get("replica_map"))
        property_rows = proof.get("cell_property_preservation")
        mapped_output_pins_by_cell = _short_cone_mapped_output_pin_names_by_cell(
            property_rows,
            cone_cells,
        )
        _expect(proof.get("bounded_cone_root") == source_cell, errors, "short-cone root mismatch")
        _expect(bool(cone_cells), errors, "short-cone proof missing cone_cells")
        _expect(source_cell in cone_cells, errors, "short-cone root missing from cone_cells")
        _expect(
            len(cone_cells) == len(set(cone_cells)),
            errors,
            "short-cone cone_cells contains duplicates",
        )
        _expect(
            len(topo_order) == len(set(topo_order)) and set(topo_order) == set(cone_cells),
            errors,
            "short-cone topological order mismatch",
        )
        clone_mapping = proof.get("clone_mapping")
        _expect(
            _non_empty_string_mapping(clone_mapping),
            errors,
            "short-cone proof missing clone_mapping",
        )
        clone_map: dict[str, str] = {}
        actual_clone_maps = _short_cone_copy_clone_maps(
            proof.get("actual_cone_copy_clone_mapping"),
            replica_ids,
        )
        expected_clone_pairs = _short_cone_expected_clone_pairs(actual_clone_maps)
        if _non_empty_string_mapping(clone_mapping):
            clone_map = dict(clone_mapping)  # type: ignore[arg-type]
            _expect(
                set(cone_cells) == set(clone_map),
                errors,
                "short-cone clone_mapping must cover exactly cone_cells",
            )
            _expect(
                len(set(clone_map.values())) == len(clone_map),
                errors,
                "short-cone clone_mapping contains duplicate replica cells",
            )
            _expect(
                isinstance(proof.get("bounded_cone_root"), str)
                and proof.get("bounded_cone_root") in clone_map,
                errors,
                "short-cone bounded_cone_root missing from clone_mapping",
            )
            if actual_clone_maps and replica_ids_ordered:
                _expect(
                    clone_map == actual_clone_maps.get(replica_ids_ordered[0]),
                    errors,
                    "short-cone clone_mapping must mirror first cone-copy mapping",
                )
            if isinstance(payload.get("changed_objects"), Mapping):
                changed_objects = payload.get("changed_objects")
                clone_cells = {
                    replica_cell
                    for _, _, replica_cell in expected_clone_pairs
                } or set(clone_map.values())
                _expect(
                    clone_cells.issubset(set(_string_list(changed_objects.get("logical_cells")))),
                    errors,
                    "short-cone clone_mapping replica cells are missing from changed logical_cells",
                )
                _expect(
                    clone_cells.issubset(set(_string_list(changed_objects.get("physical_cells")))),
                    errors,
                    "short-cone clone_mapping replica cells are missing from changed physical_cells",
                )
        _expect(
            _int(proof.get("planned_replica_count")) == replica_count,
            errors,
            "short-cone planned_replica_count must match selected_replica_count",
        )
        _expect(
            set(actual_clone_maps) == replica_ids,
            errors,
            "short-cone actual_cone_copy_clone_mapping must cover every replica_id",
        )
        for replica_id, copy_clone_map in actual_clone_maps.items():
            _expect(
                set(copy_clone_map) == set(cone_cells),
                errors,
                "short-cone actual_cone_copy_clone_mapping must cover exactly cone_cells",
            )
            _expect(
                len(set(copy_clone_map.values())) == len(copy_clone_map),
                errors,
                "short-cone cone-copy clone mapping contains duplicate replica cells",
            )
        all_clone_cells = [
            replica_cell
            for clone_map_for_copy in actual_clone_maps.values()
            for replica_cell in clone_map_for_copy.values()
        ]
        _expect(
            len(set(all_clone_cells)) == len(all_clone_cells),
            errors,
            "short-cone cone-copy clone mapping reuses a replica cell",
        )
        expected_placement_pairs = {
            (replica_id, source)
            for replica_id, source, _ in expected_clone_pairs
        }
        _expect(
            _short_cone_planned_copy_placements_match(
                proof.get("planned_cone_copy_placements"),
                expected_placement_pairs,
            ),
            errors,
            "short-cone planned_cone_copy_placements must cover every cone-copy source cell",
        )
        _expect(
            _short_cone_actual_replica_placements_match(
                proof.get("actual_replica_placements"),
                expected_clone_pairs,
            ),
            errors,
            "short-cone actual_replica_placements must prove every cone-copy clone",
        )
        _expect(
            _short_cone_actual_replica_placements_match(
                proof.get("replica_placements"),
                expected_clone_pairs,
            ),
            errors,
            "short-cone replica_placements must prove every cone-copy clone",
        )
        root_output_net_by_copy = proof.get("root_output_net_by_copy")
        root_output_driver_pin_by_copy = proof.get("root_output_driver_pin_by_copy")
        _expect(
            _non_empty_string_mapping(root_output_net_by_copy)
            and set(root_output_net_by_copy) == replica_ids,  # type: ignore[arg-type]
            errors,
            "short-cone root_output_net_by_copy must cover every replica_id",
        )
        _expect(
            _non_empty_string_mapping(root_output_driver_pin_by_copy)
            and set(root_output_driver_pin_by_copy) == replica_ids,  # type: ignore[arg-type]
            errors,
            "short-cone root_output_driver_pin_by_copy must cover every replica_id",
        )
        replica_map_by_id = _replica_map_by_id(payload.get("replica_map"))
        bounded_root = proof.get("bounded_cone_root")
        for replica_id in replica_ids_ordered:
            replica = replica_map_by_id.get(replica_id)
            clone_for_copy = actual_clone_maps.get(replica_id, {})
            root_clone_cell = clone_for_copy.get(str(bounded_root))
            _expect(
                isinstance(root_clone_cell, str) and bool(root_clone_cell),
                errors,
                "short-cone cone-copy mapping must include cloned cone root",
            )
            if not isinstance(replica, Mapping):
                continue
            driver_pin = replica.get("replica_driver_pin")
            replica_net = replica.get("replica_net")
            _expect(
                replica.get("replica_driver_cell") == root_clone_cell,
                errors,
                "short-cone replica_map driver cell must be cloned cone root",
            )
            _expect(
                _logical_cell_from_pin(driver_pin) == root_clone_cell,
                errors,
                "short-cone replica_driver_pin must belong to cloned cone root",
            )
            _expect(
                isinstance(root_output_driver_pin_by_copy, Mapping)
                and root_output_driver_pin_by_copy.get(replica_id) == driver_pin,
                errors,
                "short-cone root_output_driver_pin_by_copy must match replica_map",
            )
            _expect(
                isinstance(root_output_net_by_copy, Mapping)
                and root_output_net_by_copy.get(replica_id) == replica_net,
                errors,
                "short-cone root_output_net_by_copy must match replica_map",
            )
            if isinstance(driver_pin, str):
                root_replica_driver_pins.add(driver_pin)
            _expect(
                isinstance(replica_net, str) and replica_net in changed_net_names,
                errors,
                "short-cone root replica net is missing from changed nets",
            )
            _expect(
                isinstance(replica_net, str) and replica_net in repair_net_names,
                errors,
                "short-cone root replica net is missing from Vivado repair scope",
            )
        cone_nets = set(_string_list(proof.get("cone_nets")))
        internal_edges = _short_cone_internal_edges(proof.get("internal_connectivity"))
        if len(cone_cells) > 1:
            _expect(
                bool(internal_edges),
                errors,
                "short-cone proof missing internal_connectivity",
            )
        topo_positions = {cell: index for index, cell in enumerate(topo_order)}
        edge_source_cells: set[str] = set()
        edge_nets: set[str] = set()
        edge_sink_pins: set[str] = set()
        for edge in internal_edges:
            source = edge.get("source_cell")
            sink = edge.get("sink_cell")
            net = edge.get("net")
            source_pin = edge.get("source_pin")
            sink_pin = edge.get("sink_pin")
            _expect(source in cone_cells and sink in cone_cells, errors, "short-cone internal edge references non-cone cell")
            _expect(isinstance(net, str) and net in cone_nets, errors, "short-cone internal edge net missing from cone_nets")
            if isinstance(source, str):
                edge_source_cells.add(source)
            if isinstance(net, str):
                edge_nets.add(net)
            if isinstance(sink_pin, str):
                edge_sink_pins.add(sink_pin)
            if isinstance(source, str) and isinstance(sink, str):
                _expect(
                    topo_positions.get(source, -1) < topo_positions.get(sink, -1),
                    errors,
                    "short-cone internal edge violates topological order",
                )
            if isinstance(source_pin, str) and isinstance(source, str):
                _expect(_logical_cell_from_pin(source_pin) == source, errors, "short-cone source_pin does not match source_cell")
                _expect(
                    _short_cone_internal_source_pin_is_output(source_pin),
                    errors,
                    "short-cone internal source_pin must be an output logical pin",
                )
                source_leaf = _logical_leaf_from_pin(source_pin)
                _expect(
                    isinstance(source_leaf, str)
                    and source_leaf in mapped_output_pins_by_cell.get(source, set()),
                    errors,
                    "short-cone internal source_pin output mapping is not proven",
                )
            if isinstance(sink_pin, str) and isinstance(sink, str):
                _expect(_logical_cell_from_pin(sink_pin) == sink, errors, "short-cone sink_pin does not match sink_cell")
        if cone_cells:
            _expect(
                set(cone_cells) - {source_cell} <= edge_source_cells,
                errors,
                "short-cone internal connectivity does not cover every non-root cone cell",
            )
        internal_net_mapping = proof.get("internal_net_mapping")
        _expect(
            isinstance(internal_net_mapping, Mapping),
            errors,
            "short-cone proof missing internal_net_mapping",
        )
        internal_replica_nets: set[str] = set()
        internal_net_mapping_by_copy = proof.get("internal_net_mapping_by_copy")
        _expect(
            isinstance(internal_net_mapping_by_copy, Mapping),
            errors,
            "short-cone proof missing internal_net_mapping_by_copy",
        )
        if isinstance(internal_net_mapping, Mapping) and replica_ids_ordered:
            first_copy_map = (
                internal_net_mapping_by_copy.get(replica_ids_ordered[0])
                if isinstance(internal_net_mapping_by_copy, Mapping)
                else None
            )
            if isinstance(first_copy_map, Mapping):
                _expect(
                    dict(internal_net_mapping) == dict(first_copy_map),
                    errors,
                    "short-cone internal_net_mapping must mirror first cone-copy mapping",
                )
        if isinstance(internal_net_mapping_by_copy, Mapping):
            _expect(
                set(internal_net_mapping_by_copy) == replica_ids,
                errors,
                "short-cone internal_net_mapping_by_copy must cover every replica_id",
            )
            for replica_id in replica_ids_ordered:
                mapping = internal_net_mapping_by_copy.get(replica_id)
                _expect(
                    isinstance(mapping, Mapping),
                    errors,
                    "short-cone internal_net_mapping_by_copy entry must be a mapping",
                )
                if not isinstance(mapping, Mapping):
                    continue
                internal_map = {
                    str(key): str(value)
                    for key, value in mapping.items()
                    if isinstance(key, str) and isinstance(value, str) and value
                }
                _expect(
                    set(internal_map) == edge_nets,
                    errors,
                    "short-cone internal_net_mapping_by_copy must exactly cover internal edges",
                )
                _expect(
                    len(set(internal_map.values())) == len(internal_map.values()),
                    errors,
                    "short-cone internal_net_mapping_by_copy contains duplicate replica nets",
                )
                internal_replica_nets.update(internal_map.values())
            _expect(
                not (internal_replica_nets & replica_output_nets),
                errors,
                "short-cone internal replica nets must be distinct from replica output nets",
            )
        _expect(
            _short_cone_property_rows_match(property_rows, expected_clone_pairs),
            errors,
            "short-cone cell_property_preservation does not prove cloned LUT properties",
        )
        _expect(
            _short_cone_property_rows_use_physical_to_logical_mappings(
                property_rows,
                cone_cells,
            ),
            errors,
            "short-cone logical_pin_mapping must be physical-to-logical, not identity-only",
        )
        if isinstance(source_cell, str) and root_replica_driver_pins:
            root_output_pin_names = _short_cone_output_pin_names(property_rows, source_cell)
            for root_replica_driver_pin in root_replica_driver_pins:
                _expect(
                    _logical_leaf_from_pin(root_replica_driver_pin) in root_output_pin_names,
                    errors,
                    "short-cone replica_driver_pin must use cloned cone root output",
                )
        required_input_pins = _short_cone_required_input_pins(property_rows, cone_cells)
        _expect(
            bool(_string_list(proof.get("cone_boundary_inputs"))),
            errors,
            "short-cone proof missing cone_boundary_inputs",
        )
        boundary_inputs = set(_string_list(proof.get("cone_boundary_inputs")))
        boundary_input_nets = proof.get("boundary_input_nets")
        _expect(
            _non_empty_string_mapping(boundary_input_nets),
            errors,
            "short-cone proof missing boundary_input_nets",
        )
        boundary_net_map: dict[str, str] = {}
        if _non_empty_string_mapping(boundary_input_nets):
            boundary_net_map = dict(boundary_input_nets)  # type: ignore[arg-type]
            _expect(
                set(boundary_net_map) == boundary_inputs,
                errors,
                "short-cone boundary_input_nets must cover cone_boundary_inputs",
            )
            for source_pin in boundary_inputs:
                _expect(
                    _logical_cell_from_pin(source_pin) in set(cone_cells),
                    errors,
                    "short-cone boundary input references non-cone cell",
                )
                _expect(
                    source_pin in required_input_pins,
                    errors,
                    "short-cone boundary input is absent from logical_pin_mapping",
                )
        proven_input_pins = edge_sink_pins | boundary_inputs
        if required_input_pins:
            _expect(
                proven_input_pins == required_input_pins,
                errors,
                "short-cone proven input coverage must exactly cover logical_pin_mapping inputs",
            )
        boundary_source_pins = _source_pins_from_boundary(payload.get("preserved_boundary_pins"))
        _expect(
            boundary_inputs.issubset(boundary_source_pins),
            errors,
            "short-cone boundary inputs are not preserved",
        )
        _expect(
            _short_cone_boundary_replica_pins_match(
                payload.get("preserved_boundary_pins"),
                boundary_net_map,
                actual_clone_maps,
            ),
            errors,
            "short-cone boundary inputs are not connected to the replica cone",
        )
        boundary_net_names = _nets_for_boundary_inputs(
            payload.get("preserved_boundary_pins"),
            boundary_inputs,
        )
        source_net_name = (
            source_object.get("source_net") if isinstance(source_object, Mapping) else None
        )
        forbidden_internal_alias_nets = set(cone_nets) | set(boundary_net_map.values())
        forbidden_internal_alias_nets |= boundary_net_names
        if isinstance(source_net_name, str) and source_net_name:
            forbidden_internal_alias_nets.add(source_net_name)
        _expect(
            not (internal_replica_nets & forbidden_internal_alias_nets),
            errors,
            "short-cone internal replica nets must be distinct from original cone/source/boundary nets",
        )
        _expect(
            boundary_net_names.issubset(changed_net_names),
            errors,
            "short-cone boundary input nets are missing from changed nets",
        )
        _expect(
            boundary_net_names.issubset(repair_net_names),
            errors,
            "short-cone boundary input nets are missing from Vivado repair scope",
        )
        _expect(
            internal_replica_nets.issubset(changed_net_names),
            errors,
            "short-cone internal replica nets are missing from changed nets",
        )
        _expect(
            internal_replica_nets.issubset(repair_net_names),
            errors,
            "short-cone internal replica nets are missing from Vivado repair scope",
        )
        source_driver_pin = (
            source_object.get("driver_pin") if isinstance(source_object, Mapping) else None
        )
        _expect(
            _short_cone_sink_reassignment_matches_root_drivers(
                proof.get("selected_sink_reassignment"),
                source_driver_pin,
                root_replica_driver_pins,
                original_pins,
            ),
            errors,
            "short-cone selected_sink_reassignment must use original driver and every cloned root driver",
        )
        _expect(
            _pins_from_reassignment(proof.get("selected_sink_reassignment"))
            == original_pins,
            errors,
            "short-cone sink reassignment does not cover original sinks",
        )
        expected_group_ids = {"original"} | replica_ids
        _expect(
            _grouped_sink_proofs_cover_original_sinks(
                proof.get("grouped_sink_proofs"),
                original_pins,
                replica_ids,
            ),
            errors,
            "short-cone grouped_sink_proofs do not prove the original sink partition",
        )
        _expect(
            _grouped_sink_proof_ids(proof.get("grouped_sink_proofs")) == expected_group_ids,
            errors,
            "short-cone grouped_sink_proofs must include original plus every cone-copy root output",
        )
        _expect(
            _changed_objects_match(proof.get("changed_objects"), payload.get("changed_objects")),
            errors,
            "short-cone proof changed_objects do not match certificate changed_objects",
        )
        actual_topology = proof.get("short_cone_actual_topology")
        _expect(
            isinstance(actual_topology, Mapping),
            errors,
            "short-cone proof missing short_cone_actual_topology",
        )
        if isinstance(actual_topology, Mapping):
            _expect(
                actual_topology.get("status") in {"proven", "passed"},
                errors,
                "short-cone actual topology status must be proven",
            )
            _expect(
                actual_topology.get("bounded_cone_root") == proof.get("bounded_cone_root"),
                errors,
                "short-cone actual topology root must mirror proof",
            )
            _expect(
                _int(actual_topology.get("planned_replica_count")) == replica_count,
                errors,
                "short-cone actual topology planned_replica_count must match selected_replica_count",
            )
            _expect(
                _string_list(actual_topology.get("cone_cells")) == cone_cells,
                errors,
                "short-cone actual topology cone_cells must mirror proof",
            )
            _expect(
                _string_list(actual_topology.get("acyclic_topological_order")) == topo_order,
                errors,
                "short-cone actual topology order must mirror proof",
            )
            for field in (
                "internal_connectivity",
                "actual_cone_copy_clone_mapping",
                "internal_net_mapping_by_copy",
                "root_output_net_by_copy",
                "root_output_driver_pin_by_copy",
                "actual_replica_placements",
                "selected_sink_reassignment",
                "grouped_sink_proofs",
            ):
                _expect(
                    actual_topology.get(field) == proof.get(field),
                    errors,
                    f"short-cone actual topology {field} must mirror proof",
                )
            _expect(
                _changed_objects_match(
                    actual_topology.get("changed_objects"),
                    proof.get("changed_objects"),
                ),
                errors,
                "short-cone actual topology changed_objects must mirror proof",
            )
        score_components = proof.get("topology_score_components")
        _expect(
            isinstance(score_components, Mapping) and bool(score_components),
            errors,
            "short-cone proof missing topology_score_components",
        )
        if isinstance(score_components, Mapping):
            _expect(
                _short_cone_timing_model_evidence_marked_not_signoff(score_components),
                errors,
                "short-cone TimingModel planner evidence must be marked not_signoff_truth",
            )
        computed_depth = _short_cone_depth_from_edges(cone_cells, topo_order, internal_edges)
        if computed_depth >= 0:
            _expect(
                _int(proof.get("cone_depth")) == computed_depth,
                errors,
                "short-cone proof cone_depth does not match topology",
            )
        if isinstance(actual, Mapping):
            _expect(
                _int(actual.get("cone_cell_count")) == len(cone_cells),
                errors,
                "cone_cell_count does not match cone_cells",
            )
            _expect(
                _int(actual.get("cone_depth")) == computed_depth,
                errors,
                "short-cone depth does not match proven topology",
            )
    return errors


def _validate_common_physical_only_certificate(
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
    _expect(action_id in _PHYSICAL_ONLY_ACTIONS, errors, "unsupported physical-only certificate action")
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
    if action_id == ActionId.PHYSOPT_DIRECTIVE.value:
        return _validate_physopt_directive_certificate(payload)
    scope_data = payload.get("scope_data")
    if not isinstance(scope_data, Mapping):
        return ["physopt scope_data must be an object"]
    option_names = _string_list(scope_data.get("physopt_option_names"))
    option_prefix = _physopt_args_from_names(option_names)
    target_ids = _string_list(scope_data.get("target_candidate_group_ids"))
    path_group_source = scope_data.get("path_group_source")
    if path_group_source is None:
        path_group_source = "generated_candidate" if target_ids else "none"
    path_group_names = _string_list(scope_data.get("path_group_names"))
    if not path_group_names and path_group_source == "generated_candidate":
        path_group_names = target_ids
    expected_options = _expected_physopt_options(option_prefix, path_group_names)
    _expect(payload.get("recipe_name") == "physopt_portfolio", errors, "invalid physopt recipe_name")
    _expect(payload.get("scope_kind") == "physopt_design", errors, "invalid physopt scope_kind")
    _expect(
        _valid_physopt_option_names(scope_data.get("physopt_option_names")),
        errors,
        "physopt option names are invalid",
    )
    _expect(
        path_group_source in {"none", "generated_candidate"},
        errors,
        "physopt path_group_source is invalid",
    )
    if path_group_source == "generated_candidate":
        _expect(
            _valid_candidate_group_ids(target_ids),
            errors,
            "physopt target_candidate_group_ids are missing or invalid",
        )
        _expect(
            _valid_vivado_path_group_names(path_group_names)
            and len(path_group_names) == len(target_ids),
            errors,
            "physopt generated path_group_names do not align with target ids",
        )
    else:
        _expect(
            not target_ids and not path_group_names,
            errors,
            "physopt global scope must not list path groups",
        )
    _expect(
        _valid_vivado_path_group_names(path_group_names, allow_empty=True),
        errors,
        "physopt path_group_names are invalid",
    )
    _expect(
        tuple(scope_data.get("options") or ()) == expected_options,
        errors,
        "physopt options are not the whitelisted physical-only command line",
    )
    _expect(
        scope_data.get("physopt_command") == _expected_physopt_command(
            option_prefix,
            path_group_names,
        ),
        errors,
        "physopt command is not the deterministic command",
    )
    group_path_commands = _string_list(scope_data.get("group_path_commands"))
    cleanup_group_path_commands = _string_list(scope_data.get("cleanup_group_path_commands"))
    if path_group_source == "generated_candidate":
        _expect(
            _valid_non_empty_string_list(scope_data.get("group_path_commands")),
            errors,
            "physopt group_path_commands are missing",
        )
        _expect(
            _valid_non_empty_string_list(scope_data.get("cleanup_group_path_commands")),
            errors,
            "physopt cleanup_group_path_commands are missing",
        )
        _expect(
            _optional_aligned_string_list(scope_data.get("generated_group_kinds"), target_ids),
            errors,
            "physopt generated_group_kinds do not match selected group count",
        )
        _expect(
            _optional_aligned_bool_list(scope_data.get("no_through_fallback_flags"), target_ids),
            errors,
            "physopt no_through_fallback_flags do not match selected group count",
        )
        _expect(
            _optional_aligned_nonnegative_int_list(scope_data.get("covered_seed_counts"), target_ids),
            errors,
            "physopt covered_seed_counts do not match selected group count",
        )
        _expect(
            _optional_aligned_nonnegative_int_list(scope_data.get("group_widths"), target_ids),
            errors,
            "physopt group_widths do not match selected group count",
        )
    else:
        _expect(not group_path_commands, errors, "physopt group_path_commands must be empty")
        _expect(
            not cleanup_group_path_commands,
            errors,
            "physopt cleanup_group_path_commands must be empty",
        )
    _expect(
        len(group_path_commands) == len(target_ids),
        errors,
        "physopt group_path_commands do not match selected group count",
    )
    _expect(
        len(cleanup_group_path_commands) == len(target_ids),
        errors,
        "physopt cleanup_group_path_commands do not match selected group count",
    )
    _expect(
        scope_data.get("cleanup_succeeded") is True,
        errors,
        "physopt selected path group cleanup did not succeed",
    )
    _expect(
        _valid_physopt_reports(scope_data.get("reports")),
        errors,
        "physopt reports are missing",
    )
    if target_ids:
        _expect(
            _valid_physopt_local_timing(scope_data.get("local_timing"), target_ids),
            errors,
            "physopt local timing before/after is incomplete",
        )
    else:
        _expect(
            scope_data.get("local_timing") == [],
            errors,
            "physopt local timing must be empty without generated target groups",
        )
    _expect(
        _valid_physopt_global_timing(scope_data.get("global_timing")),
        errors,
        "physopt global timing before/after is incomplete",
    )
    _expect(
        _valid_temporary_timing_constraint(
            scope_data.get("temporary_timing_constraint")
        ),
        errors,
        "physopt temporary timing constraint was not safely restored",
    )
    _expect(
        _valid_temporary_setup_wns_target_metadata(scope_data),
        errors,
        "physopt temporary WNS target metadata is invalid",
    )
    _expect(
        isinstance(scope_data.get("timeout_sec"), int) and scope_data["timeout_sec"] > 0,
        errors,
        "physopt timeout_sec must be a positive integer",
    )
    return errors


def _validate_physopt_directive_certificate(payload: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    scope_data = payload.get("scope_data")
    if not isinstance(scope_data, Mapping):
        return ["physopt directive scope_data must be an object"]
    directive = scope_data.get("physopt_directive_name")
    _expect(payload.get("recipe_name") == "physopt_directive", errors, "invalid physopt directive recipe_name")
    _expect(payload.get("scope_kind") == "physopt_design", errors, "invalid physopt directive scope_kind")
    _expect(
        directive in PHYSOPT_ACCEPTED_DIRECTIVE_NAMES,
        errors,
        "physopt directive name is invalid",
    )
    _expect(
        scope_data.get("path_group_source") == "none",
        errors,
        "physopt directive path_group_source must be none",
    )
    _expect(
        scope_data.get("path_group_names") == [],
        errors,
        "physopt directive must not list path groups",
    )
    _expect(
        scope_data.get("target_candidate_group_ids") == [],
        errors,
        "physopt directive must not list target candidate groups",
    )
    _expect(
        scope_data.get("selected_group_validation") == [],
        errors,
        "physopt directive must not list selected group validation",
    )
    _expect(
        scope_data.get("group_path_commands") == [],
        errors,
        "physopt directive must not list group_path_commands",
    )
    _expect(
        scope_data.get("cleanup_group_path_commands") == [],
        errors,
        "physopt directive must not list cleanup_group_path_commands",
    )
    if is_comprehensive_physopt_directive(directive):
        expected_options = PHYSOPT_COMPREHENSIVE_OPTION_ARGS
        expected_command = comprehensive_physopt_command()
    else:
        expected_options = ("-directive", str(directive))
        expected_command = f"phys_opt_design -directive {directive}"
    _expect(
        tuple(scope_data.get("options") or ()) == expected_options,
        errors,
        "physopt directive options are not the deterministic command line",
    )
    _expect(
        scope_data.get("physopt_command") == expected_command,
        errors,
        "physopt directive command is not deterministic",
    )
    _expect(
        _valid_physopt_reports(scope_data.get("reports")),
        errors,
        "physopt directive reports are missing",
    )
    _expect(
        scope_data.get("local_timing") == [],
        errors,
        "physopt directive local timing must be empty",
    )
    _expect(
        _valid_physopt_global_timing(scope_data.get("global_timing")),
        errors,
        "physopt directive global timing before/after is incomplete",
    )
    _expect(
        _valid_temporary_timing_constraint(
            scope_data.get("temporary_timing_constraint")
        ),
        errors,
        "physopt directive temporary timing constraint was not safely restored",
    )
    _expect(
        _valid_temporary_setup_wns_target_metadata(scope_data),
        errors,
        "physopt directive temporary WNS target metadata is invalid",
    )
    _expect(
        isinstance(scope_data.get("timeout_sec"), int) and scope_data["timeout_sec"] > 0,
        errors,
        "physopt directive timeout_sec must be a positive integer",
    )
    return errors


def _valid_candidate_group_ids(value: list[str]) -> bool:
    if not value:
        return False
    if len(value) != len(set(value)):
        return False
    for item in value:
        if item.startswith("pg_"):
            suffix = item[3:]
            if len(suffix) not in {10, 12}:
                return False
            if any(char not in "0123456789abcdef" for char in suffix):
                return False
            continue
        if item.startswith("PG_AUTO_"):
            suffix = item[len("PG_AUTO_"):]
            if not suffix.isdecimal():
                return False
            continue
        return False
    return True


def _valid_physopt_option_names(value: object) -> bool:
    if value is None:
        return True
    if not isinstance(value, list):
        return False
    names = _string_list(value)
    return (
        len(names) == len(value)
        and len(names) == len(set(names))
        and all(name in PHYSOPT_OPTION_TO_ARG for name in names)
    )


def _physopt_args_from_names(option_names: list[str]) -> tuple[str, ...]:
    return tuple(
        PHYSOPT_OPTION_TO_ARG.get(name, "__invalid_physopt_option__")
        for name in option_names
    )


def _valid_vivado_path_group_names(
    value: list[str],
    *,
    allow_empty: bool = False,
) -> bool:
    if not value:
        return allow_empty
    if len(value) != len(set(value)):
        return False
    for item in value:
        if not item or any(char.isspace() for char in item):
            return False
        if any(char in "{}[];$\\" for char in item):
            return False
    return True


def _expected_physopt_options(
    option_prefix: tuple[str, ...],
    path_group_names: list[str],
) -> tuple[str, ...]:
    if not path_group_names:
        return option_prefix
    return (*option_prefix, "-path_groups", " ".join(path_group_names))


def _expected_physopt_command(
    option_prefix: tuple[str, ...],
    path_group_names: list[str],
) -> str:
    parts = ["phys_opt_design", *option_prefix]
    if path_group_names:
        parts.extend(["-path_groups", "{" + " ".join(path_group_names) + "}"])
    return " ".join(parts)


def _valid_non_empty_string_list(value: object) -> bool:
    items = _string_list(value)
    return bool(items) and len(items) == _list_len(value)


def _optional_aligned_string_list(value: object, target_ids: list[str]) -> bool:
    if value is None:
        return True
    items = _string_list(value)
    return len(items) == len(target_ids) and len(items) == _list_len(value)


def _optional_aligned_bool_list(value: object, target_ids: list[str]) -> bool:
    if value is None:
        return True
    if not isinstance(value, list) or len(value) != len(target_ids):
        return False
    return all(isinstance(item, bool) for item in value)


def _optional_aligned_nonnegative_int_list(value: object, target_ids: list[str]) -> bool:
    if value is None:
        return True
    if not isinstance(value, list) or len(value) != len(target_ids):
        return False
    return all(_int(item) >= 0 for item in value)


def _valid_physopt_reports(value: object) -> bool:
    if not isinstance(value, Mapping):
        return False
    return (
        isinstance(value.get("report_dir"), str)
        and isinstance(value.get("global_timing_before"), str)
        and isinstance(value.get("global_timing_after"), str)
        and isinstance(value.get("report_phys_opt"), str)
        and isinstance(value.get("local_timing"), Mapping)
    )


def _valid_physopt_local_timing(value: object, target_ids: list[str]) -> bool:
    if not isinstance(value, list) or len(value) != len(target_ids):
        return False
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            return False
        group_id = item.get("candidate_group_id")
        if group_id not in target_ids or group_id in seen:
            return False
        seen.add(str(group_id))
        if not _is_number(item.get("worst_slack_before_ns")):
            return False
        if not _is_number(item.get("worst_slack_after_ns")):
            return False
        if _int(item.get("path_count_before")) < 1:
            return False
        if _int(item.get("path_count_after")) < 1:
            return False
        if not isinstance(item.get("report_file_before"), str):
            return False
        if not isinstance(item.get("report_file_after"), str):
            return False
    return seen == set(target_ids)


def _valid_physopt_global_timing(value: object) -> bool:
    if not isinstance(value, Mapping):
        return False
    for label in ("before", "after"):
        item = value.get(label)
        if not isinstance(item, Mapping):
            return False
        if not _is_number(item.get("setup_wns_ns")):
            return False
        if not _is_number(item.get("setup_tns_ns")):
            return False
        if not isinstance(item.get("report_file"), str):
            return False
    return True


def _valid_temporary_timing_constraint(value: object) -> bool:
    if value is None:
        return True
    if not isinstance(value, Mapping):
        return False
    if value.get("applied") is not True:
        return False
    if value.get("restored") is not True:
        return False
    if value.get("generated_clock_rejected") is not False:
        return False
    if not isinstance(value.get("clock_name"), str) or not value["clock_name"]:
        return False
    if not isinstance(value.get("clock_source"), str) or not value["clock_source"]:
        return False
    clock_kind = value.get("clock_kind")
    if clock_kind is not None and clock_kind not in {"primary", "generated"}:
        return False
    if clock_kind == "generated":
        if not isinstance(value.get("clock_target"), str) or not value["clock_target"]:
            return False
        if not isinstance(value.get("generated_master_clock"), str) or not value["generated_master_clock"]:
            return False
        if value.get("generated_restore_method") not in {"multiply_by", "divide_by", "edges"}:
            return False
        if not isinstance(value.get("generated_restore_value"), str) or not value["generated_restore_value"]:
            return False
    for key in (
        "requested_setup_wns_target_ns",
        "original_period_ns",
        "original_setup_wns_ns",
        "temporary_period_ns",
        "vivado_original_period_ns",
    ):
        if not _is_number(value.get(key)):
            return False
    if float(value["temporary_period_ns"]) <= 0.0:
        return False
    if abs(float(value["original_period_ns"]) - float(value["vivado_original_period_ns"])) > 0.000001:
        return False
    original_waveform = value.get("original_waveform_ns")
    temporary_waveform = value.get("temporary_waveform_ns")
    if not _valid_waveform_values(original_waveform):
        return False
    if not _valid_waveform_values(temporary_waveform):
        return False
    return len(original_waveform) == len(temporary_waveform)


def _valid_waveform_values(value: object) -> bool:
    if not isinstance(value, list) or len(value) < 2 or len(value) % 2 != 0:
        return False
    return all(_is_number(item) for item in value)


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


def _identity_matches_checkpoint_path(value: object, checkpoint: str | Path) -> bool:
    if not isinstance(value, Mapping):
        return False
    identity = fingerprint_checkpoint(checkpoint)
    path_value = value.get("path")
    if not isinstance(path_value, str) or not path_value:
        return False
    return (
        Path(path_value).resolve() == identity.path
        and value.get("byte_count") == identity.byte_count
        and value.get("sha256") == identity.sha256
    )


def _replication_certificate_validator() -> Draft202012Validator:
    schema = read_json(repo_root() / "schemas" / "replication_certificate.schema.json")
    return Draft202012Validator(schema)


def _format_error_path(path: object) -> str:
    return ".".join(str(item) for item in path)


def _json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    return value


def _logical_sink_pin_set(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    pins: set[str] = set()
    for sink in value:
        if isinstance(sink, Mapping) and isinstance(sink.get("logical_pin"), str):
            pins.add(sink["logical_pin"])
    return pins


@dataclass(frozen=True)
class _PartitionPins:
    seen: set[str]
    duplicates: set[str]


def _partition_sink_pins(value: object) -> _PartitionPins:
    seen: set[str] = set()
    duplicates: set[str] = set()
    if not isinstance(value, list):
        return _PartitionPins(seen=seen, duplicates=duplicates)
    for group in value:
        if not isinstance(group, Mapping):
            continue
        for pin in _string_list(group.get("sink_logical_pins")):
            if pin in seen:
                duplicates.add(pin)
            seen.add(pin)
    return _PartitionPins(seen=seen, duplicates=duplicates)


def _ff_property_rows_match(
    rows: object,
    source_cell: object,
    replica_ffs: list[str],
) -> bool:
    if not isinstance(source_cell, str) or not source_cell:
        return False
    if not replica_ffs or not isinstance(rows, list) or len(rows) != len(replica_ffs):
        return False
    expected_replicas = set(replica_ffs)
    seen_replicas: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            return False
        if row.get("source_cell") != source_cell:
            return False
        replica_cell = row.get("replica_cell")
        if not isinstance(replica_cell, str) or replica_cell not in expected_replicas:
            return False
        if replica_cell in seen_replicas:
            return False
        seen_replicas.add(replica_cell)
        properties = row.get("properties")
        replica_properties = row.get("replica_properties")
        if not isinstance(properties, Mapping) or not isinstance(replica_properties, Mapping):
            return False
        if not properties or properties != replica_properties:
            return False
        if not isinstance(properties.get("INIT"), str) or not properties["INIT"]:
            return False
        if row.get("preservation_status") != "proven":
            return False
    return seen_replicas == expected_replicas


def _validate_ff_boundary_pin_proof(
    *,
    payload: Mapping[str, Any],
    proof: Mapping[str, Any],
    source: object,
    replica_count: int,
) -> list[str]:
    errors: list[str] = []
    if not isinstance(source, Mapping):
        return ["FF boundary proof missing source_object"]
    source_cell = source.get("source_cell")
    primitive_type = source.get("primitive_type")
    if not isinstance(source_cell, str) or not source_cell:
        return ["FF boundary proof missing source_cell"]
    if primitive_type not in _FF_REQUIRED_BOUNDARY_PINS_BY_PRIMITIVE:
        return ["FF boundary proof requires supported source FF primitive_type"]
    required_pin_names = _FF_REQUIRED_BOUNDARY_PINS_BY_PRIMITIVE[str(primitive_type)]
    replica_ffs = _string_list(proof.get("replica_ffs"))
    replica_map_cells = _replica_driver_cells(payload.get("replica_map"))
    _expect(
        len(replica_ffs) == replica_count,
        errors,
        "FF boundary proof replica_ffs does not match selected_replica_count",
    )
    _expect(
        set(replica_ffs) == set(replica_map_cells),
        errors,
        "FF boundary proof replica_ffs must match replica_map",
    )

    boundary_by_pair: dict[tuple[str, str], str] = {}
    boundary_pins = payload.get("preserved_boundary_pins")
    if isinstance(boundary_pins, list):
        for item in boundary_pins:
            if not isinstance(item, Mapping):
                continue
            source_pin = item.get("source_pin")
            replica_pin = item.get("replica_pin")
            net = item.get("net")
            if isinstance(source_pin, str) and isinstance(replica_pin, str) and isinstance(net, str):
                boundary_by_pair[(source_pin, replica_pin)] = net

    for replica_cell in replica_ffs:
        for pin_name in required_pin_names:
            source_pin = f"{source_cell}/{pin_name}"
            replica_pin = f"{replica_cell}/{pin_name}"
            net = boundary_by_pair.get((source_pin, replica_pin))
            _expect(
                isinstance(net, str) and bool(net),
                errors,
                f"FF boundary proof missing preserved {pin_name} pin for {replica_cell}",
            )
    return errors


def _validate_lut_cell_clone_proof(
    *,
    payload: Mapping[str, Any],
    proof: Mapping[str, Any],
    source: object,
    original_pins: set[str],
    replica_count: int,
) -> list[str]:
    errors: list[str] = []
    if not isinstance(source, Mapping):
        return ["LUT proof missing source_object"]
    source_cell = source.get("source_cell")
    source_net = source.get("source_net")
    source_driver_pin = source.get("driver_pin")
    source_primitive = source.get("primitive_type")
    if not isinstance(source_cell, str) or not source_cell:
        return ["LUT proof missing source_cell"]
    _expect(
        isinstance(source_primitive, str) and source_primitive in _SUPPORTED_LUT_PRIMITIVES,
        errors,
        "LUT proof source primitive_type must be a LUT",
    )

    source_lut = proof.get("source_lut")
    _expect(isinstance(source_lut, Mapping), errors, "LUT proof missing source_lut")
    if isinstance(source_lut, Mapping):
        _expect(source_lut.get("cell") == source_cell, errors, "LUT proof source_lut cell mismatch")
        _expect(
            source_lut.get("primitive_type") == source_primitive,
            errors,
            "LUT proof source_lut primitive_type does not match source_object",
        )
        _expect(
            source_lut.get("output_net") == source_net,
            errors,
            "LUT proof source_lut output_net does not match source_object",
        )
        _expect(
            source_lut.get("output_pin") == source_driver_pin,
            errors,
            "LUT proof source_lut output_pin does not match source_object",
        )
        _expect(bool(source_lut.get("site")), errors, "LUT proof source_lut missing site")
        _expect(bool(source_lut.get("bel")), errors, "LUT proof source_lut missing BEL")

    _expect(bool(proof.get("primitive_type")), errors, "LUT proof missing primitive_type")
    _expect(
        proof.get("primitive_type") == source_primitive,
        errors,
        "LUT proof primitive_type does not match source_object",
    )
    _expect(bool(proof.get("init")), errors, "LUT proof missing INIT")
    if isinstance(source_lut, Mapping):
        _expect(
            proof.get("init") == source_lut.get("init"),
            errors,
            "LUT proof INIT does not match source_lut",
        )

    logical_pin_mapping = proof.get("logical_pin_mapping")
    _expect(
        _non_empty_string_mapping(logical_pin_mapping),
        errors,
        "LUT proof missing logical_pin_mapping",
    )
    mapping: dict[str, str] = {}
    if _non_empty_string_mapping(logical_pin_mapping):
        mapping = dict(logical_pin_mapping)  # type: ignore[arg-type]
        _expect(
            _pin_mapping_is_physical_to_logical(mapping),
            errors,
            "LUT proof logical_pin_mapping must be physical-to-logical, not identity-only",
        )
        if isinstance(source_lut, Mapping):
            _expect(
                _mapping_equals(source_lut.get("logical_pin_mapping"), mapping),
                errors,
                "LUT proof source_lut logical_pin_mapping does not match top-level mapping",
            )
        boundary_logical_pins = _pin_names_from_logical_pins(
            proof.get("boundary_input_pins")
        )
        _expect(
            boundary_logical_pins.issubset(set(mapping.values())),
            errors,
            "LUT proof logical_pin_mapping does not cover boundary inputs",
        )
        replica_pin_mapping = proof.get("replica_logical_pin_mapping")
        _expect(
            _replica_pin_mappings_match(
                replica_pin_mapping,
                payload.get("replica_map"),
                mapping,
            ),
            errors,
            "LUT proof replica_logical_pin_mapping does not match copied source mapping",
        )

    boundary_inputs = set(_string_list(proof.get("boundary_input_pins")))
    connected_inputs = set(_string_list(proof.get("connected_input_pins")))
    _expect(bool(boundary_inputs), errors, "LUT proof missing boundary_input_pins")
    _expect(bool(connected_inputs), errors, "LUT proof missing connected_input_pins")
    _expect(
        connected_inputs == boundary_inputs,
        errors,
        "LUT proof connected_input_pins must match boundary_input_pins",
    )
    boundary_by_source = _boundary_net_by_source_pin(payload.get("preserved_boundary_pins"))
    _expect(
        boundary_inputs.issubset(set(boundary_by_source)),
        errors,
        "LUT proof boundary_input_pins are not preserved",
    )
    errors.extend(
        _validate_lut_boundary_input_evidence(
            proof.get("boundary_input_net_evidence"),
            connected_inputs,
            boundary_by_source,
        )
    )

    replica_ids = _replica_ids(payload.get("replica_map"))
    _expect(len(replica_ids) == replica_count, errors, "LUT proof replica_map count mismatch")
    _expect(
        _replica_placement_ids(proof.get("replica_placements")) == replica_ids,
        errors,
        "LUT proof replica_placements do not match replica_map",
    )
    _expect(
        _replica_placement_ids(proof.get("planned_replicas")) == replica_ids,
        errors,
        "LUT proof planned_replicas do not match replica_map",
    )
    errors.extend(
        _validate_lut_actual_replicas(
            proof.get("actual_replicas"),
            payload.get("replica_map"),
            source_primitive,
            str(proof.get("init") or ""),
            mapping,
        )
    )
    _expect(
        _pins_from_reassignment(proof.get("output_sink_reassignment")) == original_pins,
        errors,
        "LUT proof output_sink_reassignment does not cover original sinks",
    )
    _expect(
        _grouped_sink_proofs_cover_original_sinks(
            proof.get("grouped_sink_proofs"),
            original_pins,
            replica_ids,
        ),
        errors,
        "LUT proof grouped_sink_proofs do not prove the original sink partition",
    )
    _expect(
        _changed_objects_match(proof.get("changed_objects"), payload.get("changed_objects")),
        errors,
        "LUT proof changed_objects do not match certificate changed_objects",
    )
    _expect(
        isinstance(proof.get("topology_score_components"), Mapping)
        and bool(proof.get("topology_score_components")),
        errors,
        "LUT proof missing topology_score_components",
    )
    return errors


def _validate_lut_boundary_input_evidence(
    value: object,
    connected_inputs: set[str],
    boundary_by_source: Mapping[str, str],
) -> list[str]:
    errors: list[str] = []
    _expect(isinstance(value, list) and bool(value), errors, "LUT proof missing boundary_input_net_evidence")
    if not isinstance(value, list):
        return errors
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            errors.append("LUT proof boundary_input_net_evidence contains non-object item")
            continue
        source_pin = item.get("source_pin")
        net = item.get("net")
        _expect(isinstance(source_pin, str) and bool(source_pin), errors, "LUT boundary evidence missing source_pin")
        _expect(isinstance(net, str) and bool(net), errors, "LUT boundary evidence missing net")
        if isinstance(source_pin, str):
            seen.add(source_pin)
            _expect(
                source_pin in connected_inputs,
                errors,
                "LUT boundary evidence source_pin is not a connected input",
            )
            _expect(
                boundary_by_source.get(source_pin) == net,
                errors,
                "LUT boundary evidence net does not match preserved boundary pin",
            )
        _expect(bool(item.get("pin_name")), errors, "LUT boundary evidence missing pin_name")
        for count_key in ("source_site_pin_count", "sink_site_pin_count", "pip_count"):
            _expect(
                isinstance(item.get(count_key), int) and item.get(count_key) >= 0,
                errors,
                f"LUT boundary evidence missing {count_key}",
            )
        for flag in (
            "is_static",
            "is_clock",
            "is_control_like",
            "is_fixed",
            "site_local_or_unrouted",
            "safe_vivado_repair",
        ):
            _expect(isinstance(item.get(flag), bool), errors, f"LUT boundary evidence missing {flag}")
    _expect(
        seen == connected_inputs,
        errors,
        "LUT proof boundary_input_net_evidence does not cover connected inputs",
    )
    return errors


def _validate_lut_actual_replicas(
    value: object,
    replica_map: object,
    source_primitive: object,
    source_init: str,
    source_mapping: Mapping[str, str],
) -> list[str]:
    errors: list[str] = []
    _expect(isinstance(value, list) and bool(value), errors, "LUT proof missing actual_replicas")
    if not isinstance(value, list):
        return errors
    replica_by_id = _replica_map_by_id(replica_map)
    seen_ids: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            errors.append("LUT proof actual_replicas contains non-object item")
            continue
        replica_id = item.get("replica_id")
        _expect(isinstance(replica_id, str) and bool(replica_id), errors, "LUT actual replica missing replica_id")
        if not isinstance(replica_id, str):
            continue
        seen_ids.add(replica_id)
        replica = replica_by_id.get(replica_id)
        _expect(replica is not None, errors, "LUT actual replica missing from replica_map")
        if replica is not None:
            _expect(
                item.get("replica_cell") == replica.get("replica_driver_cell"),
                errors,
                "LUT actual replica cell does not match replica_map",
            )
            _expect(
                item.get("output_pin") == replica.get("replica_driver_pin"),
                errors,
                "LUT actual replica output_pin does not match replica_map",
            )
            _expect(
                item.get("output_net") == replica.get("replica_net"),
                errors,
                "LUT actual replica output_net does not match replica_map",
            )
            _expect(
                item.get("site") == replica.get("placement_site"),
                errors,
                "LUT actual replica site does not match replica_map",
            )
            _expect(
                item.get("bel") == replica.get("placement_bel"),
                errors,
                "LUT actual replica BEL does not match replica_map",
            )
        _expect(
            item.get("primitive_type") == source_primitive,
            errors,
            "LUT actual replica primitive_type does not match source",
        )
        _expect(item.get("init") == source_init, errors, "LUT actual replica INIT does not match source")
        _expect(
            _mapping_equals(item.get("logical_pin_mapping"), source_mapping),
            errors,
            "LUT actual replica logical_pin_mapping does not match source",
        )
    _expect(seen_ids == set(replica_by_id), errors, "LUT actual_replicas do not match replica_map")
    return errors


def _boundary_net_by_source_pin(value: object) -> dict[str, str]:
    boundary: dict[str, str] = {}
    if not isinstance(value, list):
        return boundary
    for item in value:
        if not isinstance(item, Mapping):
            continue
        source_pin = item.get("source_pin")
        net = item.get("net")
        if isinstance(source_pin, str) and isinstance(net, str):
            boundary[source_pin] = net
    return boundary


def _replica_map_by_id(value: object) -> dict[str, Mapping[str, object]]:
    by_id: dict[str, Mapping[str, object]] = {}
    if not isinstance(value, list):
        return by_id
    for item in value:
        if isinstance(item, Mapping) and isinstance(item.get("replica_id"), str):
            by_id[item["replica_id"]] = item
    return by_id


def _grouped_sink_proofs_cover_original_sinks(
    value: object,
    original_pins: set[str],
    replica_ids: set[str],
) -> bool:
    if not isinstance(value, list) or not value:
        return False
    seen: set[str] = set()
    allowed_groups = set(replica_ids) | {"original"}
    for item in value:
        if not isinstance(item, Mapping):
            return False
        if item.get("status") != "proven":
            return False
        group_id = item.get("group_id")
        if not isinstance(group_id, str) or group_id not in allowed_groups:
            return False
        pins = _string_list(item.get("sink_logical_pins"))
        if not pins:
            return False
        for pin in pins:
            if pin in seen:
                return False
            seen.add(pin)
    return seen == original_pins


def _grouped_sink_proof_ids(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    ids: set[str] = set()
    for item in value:
        if isinstance(item, Mapping) and isinstance(item.get("group_id"), str):
            ids.add(item["group_id"])
    return ids


def _changed_objects_match(left: object, right: object) -> bool:
    if not isinstance(left, Mapping) or not isinstance(right, Mapping):
        return False
    for key in ("logical_cells", "logical_nets", "physical_cells", "physical_nets", "site_instances"):
        if set(_string_list(left.get(key))) != set(_string_list(right.get(key))):
            return False
    return True


def _valid_temporary_setup_wns_target_metadata(
    scope_data: Mapping[str, Any],
) -> bool:
    source = scope_data.get("temporary_setup_wns_target_source")
    effective_target = scope_data.get("temporary_setup_wns_target_effective_ns")
    if source == "none":
        return effective_target is None
    if source not in {"planner_requested", "auto_positive_wns_default"}:
        return False
    if isinstance(effective_target, bool) or not isinstance(
        effective_target,
        (int, float),
    ):
        return False
    return math.isfinite(float(effective_target))


def _repair_scope_match(left: object, right: object) -> bool:
    if not isinstance(left, Mapping) or not isinstance(right, Mapping):
        return False
    if left.get("mode") != right.get("mode"):
        return False
    for key in ("net_names", "cell_names", "pin_names"):
        if set(_string_list(left.get(key))) != set(_string_list(right.get(key))):
            return False
    return True


def _alternative_net_preservation_proven(value: object, alternative_net: object) -> bool:
    if not isinstance(value, Mapping):
        return False
    if isinstance(alternative_net, str) and alternative_net:
        if value.get("net") != alternative_net:
            return False
    before = set(_string_list(value.get("existing_sink_site_pins_before")))
    after = set(_string_list(value.get("sink_site_pins_after")))
    preserved = set(_string_list(value.get("preserved_existing_sink_site_pins")))
    if value.get("preserved_existing_sinks") is not True:
        return False
    if not before.issubset(after):
        return False
    if preserved != before:
        return False
    before_fanout = value.get("before_fanout")
    after_fanout = value.get("after_fanout")
    if isinstance(before_fanout, int) and before_fanout != len(before):
        return False
    if isinstance(after_fanout, int) and after_fanout != len(after):
        return False
    return True


def _mapping_equals(value: object, expected: Mapping[str, str]) -> bool:
    return _non_empty_string_mapping(value) and dict(value) == dict(expected)  # type: ignore[arg-type]


def _replica_driver_cells(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    cells: list[str] = []
    for item in value:
        if isinstance(item, Mapping) and isinstance(item.get("replica_driver_cell"), str):
            cells.append(item["replica_driver_cell"])
    return cells


def _replica_output_nets(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    nets: set[str] = set()
    for item in value:
        if isinstance(item, Mapping) and isinstance(item.get("replica_net"), str):
            nets.add(item["replica_net"])
    return nets


def _short_cone_property_rows_match(
    value: object,
    expected_clone_pairs: set[tuple[str, str]],
) -> bool:
    if not isinstance(value, list) or not value or not expected_clone_pairs:
        return False
    rows: set[tuple[str, str]] = set()
    for item in value:
        if not isinstance(item, Mapping):
            return False
        source_cell = item.get("source_cell")
        replica_cell = item.get("replica_cell")
        primitive_type = item.get("primitive_type")
        properties = item.get("properties")
        if (
            not isinstance(source_cell, str)
            or not isinstance(replica_cell, str)
            or not any(
                source_cell == expected_source and replica_cell == expected_replica
                for _, expected_source, expected_replica in expected_clone_pairs
            )
            or primitive_type not in _SUPPORTED_LUT_PRIMITIVES
            or not isinstance(properties, Mapping)
            or not isinstance(properties.get("INIT"), str)
            or not properties.get("INIT")
            or not _pin_mapping_is_physical_to_logical(properties.get("logical_pin_mapping"))
            or not _non_empty_string_mapping(properties.get("replica_logical_pin_mapping"))
        ):
            return False
        if not _pin_mapping_preserves_source(
            properties.get("logical_pin_mapping"),
            properties.get("replica_logical_pin_mapping"),
        ):
            return False
        pair = (source_cell, replica_cell)
        if pair in rows:
            return False
        rows.add(pair)
    expected_pairs = {
        (source_cell, replica_cell)
        for _, source_cell, replica_cell in expected_clone_pairs
    }
    return rows == expected_pairs


def _short_cone_property_rows_use_physical_to_logical_mappings(
    value: object,
    cone_cells: list[str],
) -> bool:
    if not isinstance(value, list) or not cone_cells:
        return False
    required = set(cone_cells)
    proven: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        source_cell = item.get("source_cell")
        properties = item.get("properties")
        if not isinstance(source_cell, str) or source_cell not in required:
            continue
        if not isinstance(properties, Mapping):
            return False
        if not _pin_mapping_is_physical_to_logical(properties.get("logical_pin_mapping")):
            return False
        proven.add(source_cell)
    return proven == required


def _short_cone_mapped_output_pin_names_by_cell(
    value: object,
    cone_cells: list[str],
) -> dict[str, set[str]]:
    if not isinstance(value, list):
        return {}
    cone_cell_set = set(cone_cells)
    output_pins_by_cell: dict[str, set[str]] = {}
    for item in value:
        if not isinstance(item, Mapping):
            continue
        source_cell = item.get("source_cell")
        properties = item.get("properties")
        if not isinstance(source_cell, str) or source_cell not in cone_cell_set:
            continue
        if not isinstance(properties, Mapping):
            continue
        logical_pin_mapping = properties.get("logical_pin_mapping")
        replica_logical_pin_mapping = properties.get("replica_logical_pin_mapping")
        if not (
            _non_empty_string_mapping(logical_pin_mapping)
            and _non_empty_string_mapping(replica_logical_pin_mapping)
        ):
            continue
        logical_mapping = dict(logical_pin_mapping)  # type: ignore[arg-type]
        replica_mapping = dict(replica_logical_pin_mapping)  # type: ignore[arg-type]
        if not _pin_mapping_preserves_source(logical_mapping, replica_mapping):
            continue
        output_pins_by_cell[source_cell] = {
            pin
            for pin in logical_mapping.values()
            if isinstance(pin, str) and _is_output_logical_pin(pin)
        }
    return output_pins_by_cell


def _short_cone_output_pin_names(value: object, source_cell: str) -> set[str]:
    if not isinstance(value, list):
        return set()
    for item in value:
        if not isinstance(item, Mapping) or item.get("source_cell") != source_cell:
            continue
        properties = item.get("properties")
        if not isinstance(properties, Mapping):
            continue
        logical_pin_mapping = properties.get("logical_pin_mapping")
        if not isinstance(logical_pin_mapping, Mapping):
            continue
        return {
            pin
            for pin in logical_pin_mapping.values()
            if isinstance(pin, str) and _is_output_logical_pin(pin)
        }
    return set()


def _short_cone_required_input_pins(
    value: object,
    cone_cells: list[str],
) -> set[str]:
    if not isinstance(value, list):
        return set()
    cone_cell_set = set(cone_cells)
    required: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        source_cell = item.get("source_cell")
        properties = item.get("properties")
        if not isinstance(source_cell, str) or source_cell not in cone_cell_set:
            continue
        if not isinstance(properties, Mapping):
            continue
        logical_pin_mapping = properties.get("logical_pin_mapping")
        if not isinstance(logical_pin_mapping, Mapping):
            continue
        for logical_pin in logical_pin_mapping.values():
            if not isinstance(logical_pin, str) or not logical_pin:
                continue
            if _is_output_logical_pin(logical_pin):
                continue
            required.add(f"{source_cell}/{logical_pin}")
    return required


def _is_output_logical_pin(pin_name: str) -> bool:
    normalized = pin_name.upper()
    return normalized in {"O", "O5", "O6", "Q"}


def _short_cone_clone_placements_match(
    value: object,
    clone_map: Mapping[str, str],
) -> bool:
    if not isinstance(value, list) or not clone_map:
        return False
    proven: set[tuple[str, str]] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        source_cell = item.get("source_cell")
        replica_cell = item.get("replica_cell")
        site = item.get("site")
        if (
            isinstance(source_cell, str)
            and isinstance(replica_cell, str)
            and isinstance(site, str)
            and site
        ):
            proven.add((source_cell, replica_cell))
    return set(clone_map.items()).issubset(proven)


def _replica_ids(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    ids: set[str] = set()
    for item in value:
        if isinstance(item, Mapping) and isinstance(item.get("replica_id"), str):
            ids.add(item["replica_id"])
    return ids


def _replica_ids_in_order(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    ids: list[str] = []
    for item in value:
        if not isinstance(item, Mapping):
            continue
        replica_id = item.get("replica_id")
        if isinstance(replica_id, str) and replica_id and replica_id not in ids:
            ids.append(replica_id)
    return ids


def _replica_placement_ids(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    ids: set[str] = set()
    for item in value:
        if isinstance(item, Mapping) and isinstance(item.get("replica_id"), str):
            ids.add(item["replica_id"])
    return ids


def _short_cone_copy_clone_maps(
    value: object,
    replica_ids: set[str],
) -> dict[str, dict[str, str]]:
    if not isinstance(value, Mapping):
        return {}
    clone_maps: dict[str, dict[str, str]] = {}
    for replica_id, mapping in value.items():
        if not isinstance(replica_id, str) or replica_id not in replica_ids:
            continue
        if not _non_empty_string_mapping(mapping):
            continue
        clone_maps[replica_id] = dict(mapping)  # type: ignore[arg-type]
    return clone_maps


def _short_cone_expected_clone_pairs(
    clone_maps: Mapping[str, Mapping[str, str]],
) -> set[tuple[str, str, str]]:
    pairs: set[tuple[str, str, str]] = set()
    for replica_id, clone_map in clone_maps.items():
        for source_cell, replica_cell in clone_map.items():
            pairs.add((replica_id, source_cell, replica_cell))
    return pairs


def _short_cone_planned_copy_placements_match(
    value: object,
    expected: set[tuple[str, str]],
) -> bool:
    if not isinstance(value, list) or not expected:
        return False
    seen: set[tuple[str, str]] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        replica_id = item.get("replica_id")
        source_cell = item.get("source_cell")
        site = item.get("site")
        if (
            isinstance(replica_id, str)
            and isinstance(source_cell, str)
            and isinstance(site, str)
            and site
        ):
            seen.add((replica_id, source_cell))
    return seen == expected


def _short_cone_actual_replica_placements_match(
    value: object,
    expected: set[tuple[str, str, str]],
) -> bool:
    if not isinstance(value, list) or not expected:
        return False
    seen: set[tuple[str, str, str]] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        replica_id = item.get("replica_id")
        source_cell = item.get("source_cell")
        replica_cell = item.get("replica_cell")
        site = item.get("site")
        if (
            isinstance(replica_id, str)
            and isinstance(source_cell, str)
            and isinstance(replica_cell, str)
            and isinstance(site, str)
            and site
        ):
            seen.add((replica_id, source_cell, replica_cell))
    return seen == expected


def _pin_names_from_logical_pins(value: object) -> set[str]:
    names: set[str] = set()
    for pin in _string_list(value):
        if "/" in pin:
            names.add(pin.rsplit("/", 1)[-1])
    return names


def _replica_pin_mappings_match(
    value: object,
    replica_map: object,
    source_mapping: Mapping[str, str],
) -> bool:
    if not isinstance(value, Mapping):
        return False
    replica_ids = _replica_ids(replica_map)
    if set(value.keys()) != replica_ids:
        return False
    for mapping in value.values():
        if not _non_empty_string_mapping(mapping):
            return False
        if dict(mapping) != dict(source_mapping):  # type: ignore[arg-type]
            return False
    return True


def _source_pins_from_boundary(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    pins: set[str] = set()
    for item in value:
        if isinstance(item, Mapping) and isinstance(item.get("source_pin"), str):
            pins.add(item["source_pin"])
    return pins


def _nets_for_boundary_inputs(value: object, boundary_inputs: set[str]) -> set[str]:
    if not isinstance(value, list):
        return set()
    nets: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        source_pin = item.get("source_pin")
        net_name = item.get("net")
        if (
            isinstance(source_pin, str)
            and source_pin in boundary_inputs
            and isinstance(net_name, str)
            and net_name
        ):
            nets.add(net_name)
    return nets


def _short_cone_internal_edges(value: object) -> list[Mapping[str, object]]:
    if not isinstance(value, list):
        return []
    edges: list[Mapping[str, object]] = []
    for item in value:
        if not isinstance(item, Mapping):
            continue
        if all(
            isinstance(item.get(key), str) and bool(item.get(key))
            for key in ("source_cell", "source_pin", "net", "sink_cell", "sink_pin")
        ):
            edges.append(item)
    return edges


def _logical_cell_from_pin(pin: object) -> str | None:
    if not isinstance(pin, str) or "/" not in pin:
        return None
    cell, leaf = pin.rsplit("/", 1)
    if not cell or not leaf:
        return None
    return cell


def _logical_leaf_from_pin(pin: object) -> str | None:
    if not isinstance(pin, str) or "/" not in pin:
        return None
    cell, leaf = pin.rsplit("/", 1)
    if not cell or not leaf:
        return None
    return leaf


def _short_cone_internal_source_pin_is_output(pin: object) -> bool:
    leaf = _logical_leaf_from_pin(pin)
    return isinstance(leaf, str) and _is_output_logical_pin(leaf)


def _short_cone_boundary_replica_pins_match(
    boundary_pins: object,
    boundary_net_map: Mapping[str, str],
    clone_maps: Mapping[str, Mapping[str, str]],
) -> bool:
    if not isinstance(boundary_pins, list) or not boundary_net_map or not clone_maps:
        return False
    remaining = {
        (replica_id, source_pin)
        for replica_id in clone_maps
        for source_pin in boundary_net_map
    }
    for item in boundary_pins:
        if not isinstance(item, Mapping):
            continue
        source_pin = item.get("source_pin")
        if not isinstance(source_pin, str) or source_pin not in boundary_net_map:
            continue
        source_cell = _logical_cell_from_pin(source_pin)
        source_leaf = _logical_leaf_from_pin(source_pin)
        if item.get("net") != boundary_net_map.get(source_pin):
            continue
        for replica_id, clone_map in clone_maps.items():
            replica_cell = clone_map.get(source_cell or "")
            expected_replica_pin = (
                f"{replica_cell}/{source_leaf}" if replica_cell and source_leaf else None
            )
            if item.get("replica_pin") == expected_replica_pin:
                remaining.discard((replica_id, source_pin))
    return not remaining


def _short_cone_depth_from_edges(
    cone_cells: list[str],
    topo_order: list[str],
    internal_edges: list[Mapping[str, object]],
) -> int:
    if not cone_cells or len(topo_order) != len(set(topo_order)) or set(topo_order) != set(cone_cells):
        return -1
    depths = {cell: 1 for cell in topo_order}
    positions = {cell: index for index, cell in enumerate(topo_order)}
    for edge in internal_edges:
        source = edge.get("source_cell")
        sink = edge.get("sink_cell")
        if not isinstance(source, str) or not isinstance(sink, str):
            return -1
        if source not in depths or sink not in depths:
            return -1
        if positions[source] >= positions[sink]:
            return -1
        depths[sink] = max(depths[sink], depths[source] + 1)
    return max(depths.values())


def _non_empty_string_mapping(value: object) -> bool:
    if not isinstance(value, Mapping) or not value:
        return False
    return all(
        isinstance(key, str)
        and bool(key)
        and isinstance(item, str)
        and bool(item)
        for key, item in value.items()
    )


def _pin_mapping_is_physical_to_logical(value: object) -> bool:
    if not _non_empty_string_mapping(value):
        return False
    mapping = dict(value)  # type: ignore[arg-type]
    return any(str(key) != str(item) for key, item in mapping.items())


def _pin_mapping_preserves_source(source: object, replica: object) -> bool:
    if not _pin_mapping_is_physical_to_logical(source):
        return False
    if not _pin_mapping_is_physical_to_logical(replica):
        return False
    source_mapping = dict(source)  # type: ignore[arg-type]
    replica_mapping = dict(replica)  # type: ignore[arg-type]
    return all(replica_mapping.get(key) == value for key, value in source_mapping.items())


def _equivalent_boundary_pins_match(
    equivalence: object,
    boundary_pins: object,
) -> bool:
    if not isinstance(equivalence, list) or not isinstance(boundary_pins, list):
        return False
    preserved: set[tuple[str, str]] = set()
    for item in boundary_pins:
        if not isinstance(item, Mapping):
            continue
        source_pin = item.get("source_pin")
        equivalent_pin = item.get("equivalent_pin")
        if isinstance(source_pin, str) and isinstance(equivalent_pin, str):
            preserved.add((source_pin, equivalent_pin))
    if not preserved:
        return False
    for item in equivalence:
        if not isinstance(item, Mapping):
            return False
        source_pin = item.get("source_pin")
        alternative_pin = item.get("alternative_pin")
        if not isinstance(source_pin, str) or not isinstance(alternative_pin, str):
            return False
        if item.get("equivalence") != "same_net":
            return False
        if (source_pin, alternative_pin) not in preserved:
            return False
    return True


def _pins_from_reassignment(value: object) -> set[str]:
    pins: set[str] = set()
    if not isinstance(value, Mapping):
        return pins
    for sink_group in value.values():
        pins.update(_string_list(sink_group))
    return pins


def _reassignment_covers_exact_drivers(
    value: object,
    original_pins: set[str],
    expected_drivers: set[str],
) -> bool:
    if not isinstance(value, Mapping) or not original_pins or not expected_drivers:
        return False
    if set(value.keys()) != expected_drivers:
        return False
    seen: set[str] = set()
    for driver in expected_drivers:
        group = _string_list(value.get(driver))
        if not group:
            return False
        for pin in group:
            if pin in seen:
                return False
            seen.add(pin)
    return seen == original_pins


def _short_cone_sink_reassignment_matches_root_drivers(
    value: object,
    source_driver_pin: object,
    root_replica_driver_pins: set[str],
    original_pins: set[str],
) -> bool:
    if (
        not isinstance(value, Mapping)
        or not isinstance(source_driver_pin, str)
        or not source_driver_pin
        or not root_replica_driver_pins
        or not original_pins
    ):
        return False
    expected_drivers = {source_driver_pin} | set(root_replica_driver_pins)
    if set(value.keys()) != expected_drivers:
        return False
    seen: set[str] = set()
    for driver in expected_drivers:
        group = set(_string_list(value.get(driver)))
        if not group:
            return False
        if seen & group:
            return False
        seen.update(group)
    return seen == original_pins


def _short_cone_timing_model_evidence_marked_not_signoff(value: object) -> bool:
    if not isinstance(value, Mapping):
        return False
    timing_keys = [key for key in value if str(key).startswith("rw_timing")]
    if not timing_keys:
        return True
    if value.get("rw_timing_not_post_route_signoff") is False:
        return False
    design_state = value.get("rw_timing_design_state")
    if design_state is not None and design_state != "pre_apply_planning":
        return False
    estimate = value.get("rw_timing_estimate")
    if isinstance(estimate, Mapping):
        if estimate.get("not_signoff_truth") is not True:
            return False
        if estimate.get("not_post_route_signoff") is False:
            return False
        estimate_state = estimate.get("design_state")
        return estimate_state is None or estimate_state == "pre_apply_planning"
    return value.get("not_signoff_truth") is True


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _list_len(value: object) -> int:
    return len(value) if isinstance(value, list) else -1


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _int(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return -1


def _expect(condition: bool, errors: list[str], message: str) -> None:
    if not condition:
        errors.append(message)
