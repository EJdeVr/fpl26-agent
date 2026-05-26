from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

GLOBAL_CONTEXT_SCHEMA_VERSION = "llm_physopt_global_context_v2"
CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION = (
    "llm_physopt_candidate_path_group_snapshot_v2"
)
CANDIDATE_PATH_SELECTOR_SCHEMA_VERSION = "candidate_path_selector_v1"
PREVIOUS_ATTEMPT_RECORD_SCHEMA_VERSION = "previous_attempt_record_v1"

SELECTOR_HASH_HEX_CHARS = 10
CANDIDATE_GROUP_ID_PREFIX = "pg_"
SELECTOR_GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT = "exact_startpoint_to_endpoint"

SCHEMA_CONTRACTS_ARTIFACT = "schema_contracts.json"
VIVADO_CRITICAL_PATHS_ARTIFACT = "vivado_critical_paths.json"
CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT = "candidate_path_group_snapshot.json"
SELECTOR_VALIDATION_ARTIFACT = "selector_validation.json"
VIVADO_PATH_GROUP_VALIDATION_ARTIFACT = "vivado_path_group_validation.json"
GLOBAL_CONTEXT_ARTIFACT = "global_context.json"
RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT = "rapidwright_mapping_report.json"
RAPIDWRIGHT_ENRICHMENT_ARTIFACT = "rapidwright_enrichment.json"
CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT = "cross_group_context_diagnostics.json"
DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT = (
    "derived_evidence_flags_diagnostics.json"
)
FINAL_FEATURE_MATRIX_ARTIFACT = "final_feature_matrix.json"
FINAL_FEATURE_EXTRACTION_ARTIFACT = "final_feature_extraction.json"

FEATURE_EXTRACTION_ARTIFACT_FILENAMES = (
    SCHEMA_CONTRACTS_ARTIFACT,
    VIVADO_CRITICAL_PATHS_ARTIFACT,
    CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
    SELECTOR_VALIDATION_ARTIFACT,
    VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
    GLOBAL_CONTEXT_ARTIFACT,
    RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
    RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
    CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
    DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
    FINAL_FEATURE_MATRIX_ARTIFACT,
    FINAL_FEATURE_EXTRACTION_ARTIFACT,
)

FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT = {
    "schema_contracts": SCHEMA_CONTRACTS_ARTIFACT,
    "vivado_critical_paths": VIVADO_CRITICAL_PATHS_ARTIFACT,
    "candidate_path_group_snapshot": CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
    "selector_validation": SELECTOR_VALIDATION_ARTIFACT,
    "vivado_path_group_validation": VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
    "global_context": GLOBAL_CONTEXT_ARTIFACT,
    "rapidwright_mapping_report": RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
    "rapidwright_enrichment": RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
    "cross_group_context_diagnostics": CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
    "derived_evidence_flags_diagnostics": DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
    "final_feature_matrix": FINAL_FEATURE_MATRIX_ARTIFACT,
    "final_feature_extraction": FINAL_FEATURE_EXTRACTION_ARTIFACT,
}

CANONICAL_SELECTOR_FIELDS = (
    "selector_schema_version",
    "target_clock",
    "group_kind",
    "timing_startpoint_pin",
    "through_data_pins",
    "timing_endpoint_pins",
    "selector_policy",
)


class ContractValidationError(ValueError):
    """Raised when a feature-extraction contract value is malformed."""


@dataclass(frozen=True)
class CandidatePathSelector:
    target_clock: str
    group_kind: str
    timing_startpoint_pin: str
    first_data_source_pin: str
    through_data_pins: Sequence[str]
    timing_endpoint_pins: Sequence[str]
    selector_policy: str
    selector_schema_version: str = CANDIDATE_PATH_SELECTOR_SCHEMA_VERSION

    def __post_init__(self) -> None:
        payload = _canonical_selector_payload(
            {
                "selector_schema_version": self.selector_schema_version,
                "target_clock": self.target_clock,
                "group_kind": self.group_kind,
                "timing_startpoint_pin": self.timing_startpoint_pin,
                "through_data_pins": self.through_data_pins,
                "timing_endpoint_pins": self.timing_endpoint_pins,
                "selector_policy": self.selector_policy,
            },
            require_lists=False,
        )
        first_data_source_pin = _non_empty_selector_string(
            self.first_data_source_pin,
            "first_data_source_pin",
        )
        object.__setattr__(self, "selector_schema_version", payload["selector_schema_version"])
        object.__setattr__(self, "target_clock", payload["target_clock"])
        object.__setattr__(self, "group_kind", payload["group_kind"])
        object.__setattr__(self, "timing_startpoint_pin", payload["timing_startpoint_pin"])
        object.__setattr__(self, "first_data_source_pin", first_data_source_pin)
        object.__setattr__(self, "through_data_pins", tuple(payload["through_data_pins"]))
        object.__setattr__(self, "timing_endpoint_pins", tuple(payload["timing_endpoint_pins"]))
        object.__setattr__(self, "selector_policy", payload["selector_policy"])

    def to_canonical_dict(self) -> dict[str, Any]:
        return _canonical_selector_payload(
            {
                "selector_schema_version": self.selector_schema_version,
                "target_clock": self.target_clock,
                "group_kind": self.group_kind,
                "timing_startpoint_pin": self.timing_startpoint_pin,
                "through_data_pins": list(self.through_data_pins),
                "timing_endpoint_pins": list(self.timing_endpoint_pins),
                "selector_policy": self.selector_policy,
            },
            require_lists=False,
        )

    def canonical_json(self) -> str:
        return canonical_selector_json(self)

    def canonical_sha256_prefix(self) -> str:
        return canonical_selector_sha256_prefix(self)

    def candidate_group_id(self) -> str:
        return candidate_group_id_for_selector(self)

    def generated_vivado_path_group_name(self) -> str:
        return generated_vivado_path_group_name_for_selector(self)


def canonical_selector_json(selector: CandidatePathSelector | Mapping[str, Any]) -> str:
    payload = _selector_payload(selector)
    _validate_finite_json(payload)
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def canonical_selector_sha256_prefix(
    selector: CandidatePathSelector | Mapping[str, Any],
    *,
    length: int = SELECTOR_HASH_HEX_CHARS,
) -> str:
    if not isinstance(length, int) or isinstance(length, bool):
        raise ContractValidationError("Selector hash prefix length must be an integer")
    if length <= 0 or length > sha256().digest_size * 2:
        raise ContractValidationError("Selector hash prefix length is out of range")
    canonical = canonical_selector_json(selector)
    return sha256(canonical.encode("utf-8")).hexdigest()[:length]


def candidate_group_id_for_selector(
    selector: CandidatePathSelector | Mapping[str, Any],
) -> str:
    return CANDIDATE_GROUP_ID_PREFIX + canonical_selector_sha256_prefix(selector)


def generated_vivado_path_group_name_for_selector(
    selector: CandidatePathSelector | Mapping[str, Any],
) -> str:
    return candidate_group_id_for_selector(selector)


def schema_contracts_summary() -> dict[str, Any]:
    return {
        "schema_versions": {
            "global_context": GLOBAL_CONTEXT_SCHEMA_VERSION,
            "candidate_path_group_snapshot": (
                CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
            ),
            "candidate_path_selector": CANDIDATE_PATH_SELECTOR_SCHEMA_VERSION,
            "previous_attempt_record": PREVIOUS_ATTEMPT_RECORD_SCHEMA_VERSION,
        },
        "artifact_filenames": dict(FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT),
        "candidate_group_id": {
            "prefix": CANDIDATE_GROUP_ID_PREFIX,
            "hash": "sha256",
            "hash_input": "canonical_selector_json",
            "hex_chars": SELECTOR_HASH_HEX_CHARS,
            "generated_vivado_path_group_name": "candidate_group_id",
        },
        "canonical_selector_fields": list(CANONICAL_SELECTOR_FIELDS),
    }


def _selector_payload(selector: CandidatePathSelector | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(selector, CandidatePathSelector):
        return selector.to_canonical_dict()
    if isinstance(selector, Mapping):
        return _canonical_selector_payload(selector, require_lists=True)
    raise ContractValidationError(
        "Selector must be a CandidatePathSelector or mapping"
    )


def _canonical_selector_payload(
    selector: Mapping[str, Any],
    *,
    require_lists: bool,
) -> dict[str, Any]:
    missing = [field for field in CANONICAL_SELECTOR_FIELDS if field not in selector]
    if missing:
        raise ContractValidationError(
            "Selector is missing canonical field(s): " + ", ".join(missing)
        )
    schema_version = _selector_string(selector, "selector_schema_version")
    if schema_version != CANDIDATE_PATH_SELECTOR_SCHEMA_VERSION:
        raise ContractValidationError(
            "selector_schema_version must be "
            f"{CANDIDATE_PATH_SELECTOR_SCHEMA_VERSION!r}"
        )
    group_kind = _selector_string(selector, "group_kind")
    if group_kind != SELECTOR_GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT:
        raise ContractValidationError(
            "group_kind must be "
            f"{SELECTOR_GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT!r}"
        )
    through_data_pins = _selector_pin_list(
        selector,
        "through_data_pins",
        require_lists=require_lists,
        allow_empty=True,
    )
    if through_data_pins:
        raise ContractValidationError(
            "through_data_pins must be empty for exact_startpoint_to_endpoint"
        )
    timing_endpoint_pins = _selector_pin_list(
        selector,
        "timing_endpoint_pins",
        require_lists=require_lists,
        allow_empty=False,
    )
    if len(set(timing_endpoint_pins)) != len(timing_endpoint_pins):
        raise ContractValidationError("timing_endpoint_pins must not contain duplicates")
    return {
        "selector_schema_version": schema_version,
        "target_clock": _selector_string(selector, "target_clock"),
        "group_kind": group_kind,
        "timing_startpoint_pin": _selector_string(selector, "timing_startpoint_pin"),
        "through_data_pins": through_data_pins,
        "timing_endpoint_pins": timing_endpoint_pins,
        "selector_policy": _selector_string(selector, "selector_policy"),
    }


def _selector_string(selector: Mapping[str, Any], field: str) -> str:
    return _non_empty_selector_string(selector[field], field)


def _non_empty_selector_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{field} must be a non-empty string")
    return value.strip()


def _selector_pin_list(
    selector: Mapping[str, Any],
    field: str,
    *,
    require_lists: bool,
    allow_empty: bool,
) -> list[str]:
    value = selector[field]
    if require_lists:
        is_valid_container = isinstance(value, list)
    else:
        is_valid_container = isinstance(value, Sequence) and not isinstance(
            value,
            (str, bytes, bytearray),
        )
    if not is_valid_container:
        raise ContractValidationError(f"{field} must be a list of pin strings")
    pins: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise ContractValidationError(
                f"{field}[{index}] must be a non-empty string"
            )
        pins.append(item.strip())
    if not pins and not allow_empty:
        raise ContractValidationError(f"{field} must contain at least one pin")
    return pins


def _validate_finite_json(value: Any, *, path: str = "$") -> None:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ContractValidationError(f"{path} must be finite")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ContractValidationError(f"{path} contains a non-string key")
            _validate_finite_json(item, path=f"{path}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, item in enumerate(value):
            _validate_finite_json(item, path=f"{path}[{index}]")
        return
    raise ContractValidationError(
        f"{path} contains unsupported JSON value type {type(value).__name__}"
    )
