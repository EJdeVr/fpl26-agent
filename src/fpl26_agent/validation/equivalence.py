from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fpl26_agent.types import EquivalenceMode, EquivalenceOutcome


@dataclass(frozen=True)
class EquivalencePlaceholderResult:
    required: bool
    mode: EquivalenceMode
    ok: bool | None
    outcome: EquivalenceOutcome
    artifact_path: Path | None = None
    failure_reason: str | None = None


def not_run() -> EquivalencePlaceholderResult:
    return EquivalencePlaceholderResult(
        required=False,
        mode=EquivalenceMode.NOT_RUN,
        ok=None,
        outcome=EquivalenceOutcome.NOT_RUN,
    )


def physical_only_required() -> EquivalencePlaceholderResult:
    return EquivalencePlaceholderResult(
        required=True,
        mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        ok=None,
        outcome=EquivalenceOutcome.PHYSICAL_ONLY_REQUIRED,
    )


def certificate_required() -> EquivalencePlaceholderResult:
    return EquivalencePlaceholderResult(
        required=True,
        mode=EquivalenceMode.RECIPE_CERTIFICATE,
        ok=None,
        outcome=EquivalenceOutcome.CERTIFICATE_REQUIRED,
    )
