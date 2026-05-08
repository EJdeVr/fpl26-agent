from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from fpl26_agent.config import AgentConfig, ThreadBudgetSetting


LogicalCoreSource = Literal["auto", "config"]


@dataclass(frozen=True)
class ResourcePlan:
    logical_cores_source: LogicalCoreSource
    visible_logical_cores: int
    reserve_cores: int
    usable_logical_cores: int
    vivado_max_threads_requested: ThreadBudgetSetting
    vivado_max_threads_effective: int

    def to_dict(self) -> dict[str, int | str]:
        return {
            "logical_cores_source": self.logical_cores_source,
            "visible_logical_cores": self.visible_logical_cores,
            "reserve_cores": self.reserve_cores,
            "usable_logical_cores": self.usable_logical_cores,
            "vivado_max_threads_requested": self.vivado_max_threads_requested,
            "vivado_max_threads_effective": self.vivado_max_threads_effective,
        }


def resolve_resource_plan(
    config: AgentConfig,
    *,
    cpu_count_fn: Callable[[], int | None] = os.cpu_count,
) -> ResourcePlan:
    logical_setting = config.resources.logical_cores
    if logical_setting == "auto":
        visible_logical_cores = cpu_count_fn() or 1
        logical_cores_source: LogicalCoreSource = "auto"
    else:
        visible_logical_cores = logical_setting
        logical_cores_source = "config"
    if visible_logical_cores <= 0:
        raise ValueError("Resolved logical core count must be positive")

    reserve_cores = config.resources.reserve_cores
    if reserve_cores >= visible_logical_cores:
        raise ValueError(
            "resources.reserve_cores must be less than the resolved logical core count"
        )
    usable_logical_cores = visible_logical_cores - reserve_cores

    requested = config.vivado.max_threads
    if requested == "auto":
        effective = usable_logical_cores
    else:
        effective = requested
        if effective > usable_logical_cores:
            raise ValueError(
                "vivado.max_threads must be <= usable logical cores "
                f"({usable_logical_cores})"
            )

    return ResourcePlan(
        logical_cores_source=logical_cores_source,
        visible_logical_cores=visible_logical_cores,
        reserve_cores=reserve_cores,
        usable_logical_cores=usable_logical_cores,
        vivado_max_threads_requested=requested,
        vivado_max_threads_effective=effective,
    )
