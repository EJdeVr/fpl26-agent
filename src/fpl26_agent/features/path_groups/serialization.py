from __future__ import annotations

import json
from hashlib import sha256
from typing import Any

from fpl26_agent.features.path_groups.models import (
    PREDICATE_GROUP_ID_PREFIX,
    PREDICATE_HASH_HEX_CHARS,
    PathGroupPredicate,
)
from fpl26_agent.features.path_groups.validation import (
    PathGroupCreationError,
    _validate_finite_json,
)


def duplicate_key_for_predicate(predicate: PathGroupPredicate) -> dict[str, Any]:
    emit_through = predicate.emit_through
    key = {
        "group_kind": predicate.group_kind,
        "seed_startpoint": predicate.seed_path.startpoint,
        "seed_endpoint": predicate.seed_path.endpoint,
        "covered_seed_path_ids": sorted(predicate.covered_seed_path_ids),
        "from_set": list(predicate.from_set),
        "to_set": list(predicate.to_set),
        "emit_through_object_kind": (
            None if emit_through is None else emit_through.object_kind
        ),
        "emit_through_object_name": (
            None if emit_through is None else emit_through.object_name
        ),
        "no_through_fallback": predicate.no_through_fallback,
    }
    _validate_finite_json(key)
    return key


def is_exact_duplicate(
    left: PathGroupPredicate,
    right: PathGroupPredicate,
) -> bool:
    return duplicate_key_for_predicate(left) == duplicate_key_for_predicate(right)


def canonical_predicate_identity_json(predicate: PathGroupPredicate) -> str:
    payload = duplicate_key_for_predicate(predicate)
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def canonical_predicate_sha256_prefix(
    predicate: PathGroupPredicate,
    *,
    length: int = PREDICATE_HASH_HEX_CHARS,
) -> str:
    if not isinstance(length, int) or isinstance(length, bool):
        raise PathGroupCreationError("hash prefix length must be an integer")
    if length <= 0 or length > sha256().digest_size * 2:
        raise PathGroupCreationError("hash prefix length is out of range")
    canonical = canonical_predicate_identity_json(predicate)
    return sha256(canonical.encode("utf-8")).hexdigest()[:length]


def path_group_id_for_predicate(predicate: PathGroupPredicate) -> str:
    return PREDICATE_GROUP_ID_PREFIX + canonical_predicate_sha256_prefix(predicate)


def generated_group_name_for_predicate(predicate: PathGroupPredicate) -> str:
    return path_group_id_for_predicate(predicate)

__all__ = [
    "canonical_predicate_identity_json",
    "canonical_predicate_sha256_prefix",
    "duplicate_key_for_predicate",
    "generated_group_name_for_predicate",
    "is_exact_duplicate",
    "path_group_id_for_predicate",
]
