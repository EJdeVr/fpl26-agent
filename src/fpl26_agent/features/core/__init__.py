"""Core feature boundary types for the staged feature restructure."""

from fpl26_agent.features.core.bundle import DesignEvidenceBundle
from fpl26_agent.features.core.cache import (
    FeatureCacheAccess,
    FeatureCacheRecord,
    FeatureStageCache,
)
from fpl26_agent.features.core.design_state import (
    FeatureDesignState,
    FeatureStageKey,
    feature_config_fingerprint,
    schema_fingerprint,
    stable_fingerprint,
)
from fpl26_agent.features.core.provider import FeatureProvider

__all__ = [
    "DesignEvidenceBundle",
    "FeatureCacheAccess",
    "FeatureCacheRecord",
    "FeatureDesignState",
    "FeatureProvider",
    "FeatureStageCache",
    "FeatureStageKey",
    "feature_config_fingerprint",
    "schema_fingerprint",
    "stable_fingerprint",
]
