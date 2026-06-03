from __future__ import annotations

import math
import os
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LlmRequest:
    prompt: str
    timeout_sec: int | float
    debug: bool = False
    reasoning_effort: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.prompt, str) or not self.prompt.strip():
            raise ValueError("LlmRequest.prompt must be a non-empty string")
        if (
            not isinstance(self.timeout_sec, (int, float))
            or isinstance(self.timeout_sec, bool)
            or not math.isfinite(float(self.timeout_sec))
            or float(self.timeout_sec) <= 0.0
        ):
            raise ValueError("LlmRequest.timeout_sec must be positive and finite")
        if not isinstance(self.debug, bool):
            raise ValueError("LlmRequest.debug must be a boolean")
        if self.reasoning_effort is not None and (
            not isinstance(self.reasoning_effort, str)
            or not self.reasoning_effort.strip()
        ):
            raise ValueError(
                "LlmRequest.reasoning_effort must be a non-empty string when set"
            )


@dataclass(frozen=True)
class LlmResponse:
    raw_text: str
    duration_sec: float
    backend_name: str
    exit_status: int | None = None
    failure_reason: str | None = None
    metadata: Mapping[str, object] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.raw_text, str):
            raise ValueError("LlmResponse.raw_text must be a string")
        if (
            not isinstance(self.duration_sec, (int, float))
            or isinstance(self.duration_sec, bool)
            or not math.isfinite(float(self.duration_sec))
            or float(self.duration_sec) < 0.0
        ):
            raise ValueError("LlmResponse.duration_sec must be non-negative and finite")
        if not isinstance(self.backend_name, str) or not self.backend_name.strip():
            raise ValueError("LlmResponse.backend_name must be a non-empty string")
        if self.exit_status is not None and (
            not isinstance(self.exit_status, int)
            or isinstance(self.exit_status, bool)
        ):
            raise ValueError("LlmResponse.exit_status must be an integer when set")
        if self.failure_reason is not None and not isinstance(
            self.failure_reason,
            str,
        ):
            raise ValueError("LlmResponse.failure_reason must be a string when set")
        if self.metadata is not None and not isinstance(self.metadata, Mapping):
            raise ValueError("LlmResponse.metadata must be a mapping when set")


class LlmBackend(Protocol):
    def complete(self, request: LlmRequest) -> LlmResponse:
        ...


class ManualTerminalBackend:
    backend_name = "manual"

    def __init__(
        self,
        *,
        input_fn: Callable[[str], str] | None = None,
        output_fn: Callable[[str], None] | None = None,
    ) -> None:
        self._input_fn = input_fn or input
        self._output_fn = output_fn or print

    def complete(self, request: LlmRequest) -> LlmResponse:
        started = time.perf_counter()
        self._output_fn(request.prompt)
        raw_text = self._input_fn("")
        return LlmResponse(
            raw_text=raw_text,
            duration_sec=time.perf_counter() - started,
            backend_name=self.backend_name,
            exit_status=0,
            metadata={"mode": "manual_terminal"},
        )


class CodexCliBackend:
    backend_name = "codex"

    def __init__(
        self,
        *,
        executable: str = "codex",
        preserve_temp_dir: bool = False,
    ) -> None:
        if not isinstance(executable, str) or not executable.strip():
            raise ValueError("CodexCliBackend.executable must be a non-empty string")
        self.executable = executable
        self.preserve_temp_dir = preserve_temp_dir

    def complete(self, request: LlmRequest) -> LlmResponse:
        started = time.perf_counter()
        temp_root = tempfile.mkdtemp(prefix="fpl26_codex_llm_")
        proc: subprocess.Popen[str] | None = None
        try:
            command = self._command(request, temp_root)
            metadata = self._metadata(temp_root=temp_root, command=command)
            proc = _start_process(command, cwd=temp_root)
            try:
                stdout, stderr = proc.communicate(
                    input=request.prompt,
                    timeout=float(request.timeout_sec),
                )
            except subprocess.TimeoutExpired:
                _kill_process_tree(proc.pid)
                stdout, stderr = proc.communicate()
                return LlmResponse(
                    raw_text=stdout,
                    duration_sec=time.perf_counter() - started,
                    backend_name=self.backend_name,
                    exit_status=None,
                    failure_reason=f"codex_cli_timeout_after_{request.timeout_sec:g}s",
                    metadata=metadata,
                )
            failure_reason = None
            if proc.returncode != 0:
                failure_reason = (
                    f"codex_cli_exit_status_{proc.returncode}: "
                    f"{_compact_error(stderr)}"
                )
            return LlmResponse(
                raw_text=stdout.strip(),
                duration_sec=time.perf_counter() - started,
                backend_name=self.backend_name,
                exit_status=proc.returncode,
                failure_reason=failure_reason,
                metadata=metadata,
            )
        except FileNotFoundError:
            return LlmResponse(
                raw_text="",
                duration_sec=time.perf_counter() - started,
                backend_name=self.backend_name,
                exit_status=None,
                failure_reason=f"codex_cli_not_found: {self.executable}",
                metadata={
                    "executable": self.executable,
                    "cwd_kind": "new_empty_temp_dir",
                    "cwd": temp_root,
                },
            )
        except OSError as exc:
            return LlmResponse(
                raw_text="",
                duration_sec=time.perf_counter() - started,
                backend_name=self.backend_name,
                exit_status=None,
                failure_reason=f"codex_cli_process_error: {_compact_error(str(exc))}",
                metadata={
                    "executable": self.executable,
                    "cwd_kind": "new_empty_temp_dir",
                    "cwd": temp_root,
                },
            )
        finally:
            if proc is not None and proc.poll() is None:
                _kill_process_tree(proc.pid)
            if not self.preserve_temp_dir:
                shutil.rmtree(temp_root, ignore_errors=True)

    def _command(self, request: LlmRequest, temp_root: str) -> list[str]:
        command = [
            self.executable,
            "--ask-for-approval",
            "never",
            "exec",
            "--cd",
            temp_root,
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--ephemeral",
            "--ignore-rules",
            "--color",
            "never",
        ]
        if request.reasoning_effort:
            command.extend(
                [
                    "-c",
                    f'model_reasoning_effort="{request.reasoning_effort}"',
                ]
            )
        command.append("-")
        return command

    def _metadata(self, *, temp_root: str, command: list[str]) -> dict[str, object]:
        return {
            "executable": self.executable,
            "cwd": temp_root,
            "cwd_kind": "new_empty_temp_dir",
            "repo_cwd": False,
            "sandbox": "read-only",
            "ask_for_approval": "never",
            "ephemeral": True,
            "skip_git_repo_check": True,
            "ignore_rules": True,
            "prompt_source": "stdin",
            "command": list(command),
        }


def _start_process(command: list[str], *, cwd: str) -> subprocess.Popen[str]:
    kwargs: dict[str, object] = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(
        command,
        cwd=cwd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kwargs,
    )


def _kill_process_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        return


def _compact_error(text: str, *, limit: int = 500) -> str:
    compact = " ".join(text.split())
    if not compact:
        return "no stderr"
    if len(compact) <= limit:
        return compact
    head_limit = max(1, (limit - 7) // 2)
    tail_limit = max(1, limit - 7 - head_limit)
    return f"{compact[:head_limit]} ... {compact[-tail_limit:]}"
