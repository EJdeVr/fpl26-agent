"""Manifest facade for production feature extraction artifacts."""

from __future__ import annotations

from typing import Any

from fpl26_agent.features import contracts


PRODUCTION_FEATURE_ARTIFACT_FILENAMES = contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES
PRODUCTION_FEATURE_ARTIFACTS_BY_CONTRACT = (
    contracts.FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT
)

FEATURE_EXTRACTION_RESULT_ARTIFACT_FILENAMES = tuple(
    name
    for name in PRODUCTION_FEATURE_ARTIFACT_FILENAMES
    if name != contracts.SCHEMA_CONTRACTS_ARTIFACT
)


def schema_contracts_payload() -> dict[str, Any]:
    """Return the current feature extraction schema contract summary."""

    return contracts.schema_contracts_summary()
