from __future__ import annotations

from collections.abc import Callable

from fpl26_agent.config import AgentConfig
from fpl26_agent.resources import ResourcePlan, resolve_resource_plan
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession


SessionFactory = Callable[[], object]


def build_vivado_session(
    config: AgentConfig,
    resource_plan: ResourcePlan | None = None,
) -> VivadoSession:
    plan = resource_plan or resolve_resource_plan(config)
    return VivadoSession(
        executable=config.vivado.executable,
        command_timeout_sec=config.vivado.command_timeout_sec,
        startup_timeout_sec=config.vivado.startup_timeout_sec,
        max_threads=plan.vivado_max_threads_effective,
        project_root=config.repo_root,
    )


def build_rw_worker_client(config: AgentConfig) -> RwWorkerClient:
    return RwWorkerClient(
        java_executable=config.rw_worker.java_executable,
        classpath=config.rw_worker.classpath,
        jvm_args=config.rw_worker.jvm_args,
        main_class=config.rw_worker.main_class,
        startup_timeout_sec=config.rw_worker.startup_timeout_sec,
        request_timeout_sec=config.rw_worker.request_timeout_sec,
        checkpoint_timeout_sec=config.rw_worker.checkpoint_timeout_sec,
        feature_timeout_sec=config.rw_worker.feature_timeout_sec,
        project_root=config.repo_root,
    )


__all__ = [
    "SessionFactory",
    "build_rw_worker_client",
    "build_vivado_session",
]
