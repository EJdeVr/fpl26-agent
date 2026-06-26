from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import threading
import time
import uuid
import hashlib
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.metrics.contest_clock import (
    ContestClockMetrics,
    ContestCriticalPath,
    ContestCriticalPathDiversityEvidence,
    parse_contest_clock_output,
    parse_contest_critical_path_diversity_output,
    parse_contest_critical_paths_output,
)
from fpl26_agent.metrics.route_status import FastGateResult, parse_fast_gate_output


@dataclass(frozen=True)
class TclRunResult:
    stdout: str


@dataclass(frozen=True)
class CandidateGroupPhysOptTiming:
    label: str
    candidate_group_id: str
    worst_slack_ns: float
    path_count: int
    report_file: Path

    def to_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "candidate_group_id": self.candidate_group_id,
            "worst_slack_ns": self.worst_slack_ns,
            "path_count": self.path_count,
            "report_file": str(self.report_file),
        }


@dataclass(frozen=True)
class CandidateGroupPhysOptGlobalTiming:
    label: str
    setup_wns_ns: float
    setup_tns_ns: float
    report_file: Path

    def to_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "setup_wns_ns": self.setup_wns_ns,
            "setup_tns_ns": self.setup_tns_ns,
            "report_file": str(self.report_file),
        }


@dataclass(frozen=True)
class CandidateGroupPhysOptRun:
    stdout: str
    physopt_directive: str
    physopt_options: tuple[str, ...]
    path_group_names: tuple[str, ...]
    target_candidate_group_ids: tuple[str, ...]
    group_path_commands: tuple[str, ...]
    cleanup_group_path_commands: tuple[str, ...]
    physopt_command: str
    local_timing: tuple[CandidateGroupPhysOptTiming, ...]
    global_timing: tuple[CandidateGroupPhysOptGlobalTiming, ...]
    reports: Mapping[str, object]
    cleanup_succeeded: bool
    temporary_timing_constraint: Mapping[str, object] | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "physopt_directive": self.physopt_directive,
            "physopt_options": list(self.physopt_options),
            "path_group_names": list(self.path_group_names),
            "target_candidate_group_ids": list(self.target_candidate_group_ids),
            "group_path_commands": list(self.group_path_commands),
            "cleanup_group_path_commands": list(self.cleanup_group_path_commands),
            "physopt_command": self.physopt_command,
            "local_timing": [item.to_dict() for item in self.local_timing],
            "global_timing": [item.to_dict() for item in self.global_timing],
            "reports": _json_ready(self.reports),
            "cleanup_succeeded": self.cleanup_succeeded,
            "temporary_timing_constraint": _json_ready(
                self.temporary_timing_constraint
            ),
        }


@dataclass(frozen=True)
class VivadoThreadBudget:
    requested: int
    actual: int

    def to_dict(self) -> dict[str, int]:
        return {"requested": self.requested, "actual": self.actual}


class VivadoSessionError(RuntimeError):
    pass


class VivadoTclTimeoutError(TimeoutError):
    def __init__(self, message: str, *, diagnostics: Mapping[str, object]) -> None:
        super().__init__(message)
        self.diagnostics = dict(diagnostics)


class VivadoSession:
    def __init__(
        self,
        *,
        executable: str | Sequence[str] = "vivado",
        command_timeout_sec: int | float | None = 300,
        startup_timeout_sec: int = 120,
        max_threads: int | None = None,
        project_root: Path | None = None,
    ) -> None:
        if max_threads is not None and max_threads <= 0:
            raise ValueError("max_threads must be positive when provided")
        self.executable = executable
        self.command_timeout_sec = command_timeout_sec
        self.startup_timeout_sec = startup_timeout_sec
        self.max_threads = max_threads
        self.project_root = project_root or repo_root()
        self.thread_budget: VivadoThreadBudget | None = None
        self._process: subprocess.Popen[str] | None = None
        self._stdout_queue: queue.Queue[str] = queue.Queue()
        self._stdout_tail: deque[str] = deque(maxlen=200)
        self._reader_thread: threading.Thread | None = None

    def start(self) -> None:
        if self._process is not None and self._process.poll() is None:
            return
        command = self._command()
        self._reset_output_buffers()
        self._process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        if self._process.stdout is None:
            raise VivadoSessionError("Vivado stdout pipe was not created")
        # Vivado is kept warm, so stdout is drained continuously and individual
        # commands synchronize on explicit markers instead of process exit.
        self._reader_thread = threading.Thread(
            target=self._drain_stdout,
            args=(self._process.stdout,),
            daemon=True,
        )
        self._reader_thread.start()
        try:
            self.run_tcl(
                "puts FPL26_SESSION_READY",
                timeout_sec=self.startup_timeout_sec,
                operation="startup_ready",
            )
            if self.max_threads is not None:
                self.thread_budget = self.configure_thread_budget(self.max_threads)
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        process = self._process
        self._process = None
        if process is None:
            return
        if process.poll() is None and process.stdin is not None:
            try:
                process.stdin.write("exit\n")
                process.stdin.flush()
            except OSError:
                pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        finally:
            if process.stdin is not None:
                process.stdin.close()
            if process.stdout is not None:
                process.stdout.close()
            self._reset_output_buffers()

    def terminate_process_tree(self, *, reason: str = "forced_termination") -> dict[str, object]:
        process = self._process
        self._process = None
        if process is None:
            self._reset_output_buffers()
            return {
                "reason": reason,
                "pid": None,
                "was_running": False,
                "method": "none",
                "returncode": None,
            }
        pid = process.pid
        was_running = process.poll() is None
        method = "already_exited"
        taskkill_returncode: int | None = None
        if was_running:
            if os.name == "nt":
                method = "taskkill_tree"
                try:
                    completed = subprocess.run(
                        ["taskkill", "/PID", str(pid), "/T", "/F"],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        timeout=10,
                        check=False,
                    )
                    taskkill_returncode = completed.returncode
                except (OSError, subprocess.TimeoutExpired):
                    taskkill_returncode = None
                    try:
                        process.kill()
                    except OSError:
                        pass
            else:
                method = "process_kill"
                try:
                    process.kill()
                except OSError:
                    pass
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                try:
                    process.kill()
                except OSError:
                    pass
                process.wait(timeout=10)
        try:
            if process.stdin is not None:
                process.stdin.close()
        except OSError:
            pass
        try:
            if process.stdout is not None:
                process.stdout.close()
        except OSError:
            pass
        self._reset_output_buffers()
        return {
            "reason": reason,
            "pid": pid,
            "was_running": was_running,
            "method": method,
            "taskkill_returncode": taskkill_returncode,
            "returncode": process.returncode,
        }

    def __enter__(self) -> VivadoSession:
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def open_checkpoint(self, dcp_path: str | Path) -> TclRunResult:
        path = Path(dcp_path)
        path_word = tcl_word(path)
        script = "\n".join(
            [
                _TCL_STATUS_HELPERS,
                f"set fpl26_checkpoint_path {path_word}",
                "set fpl26_checkpoint_status ok",
                "set fpl26_checkpoint_step complete",
                "set fpl26_checkpoint_message {}",
                "if {![catch {current_design} fpl26_current_design] "
                "&& [string length $fpl26_current_design] > 0} {",
                "  if {[catch {close_design} fpl26_checkpoint_message]} {",
                "    set fpl26_checkpoint_status error",
                "    set fpl26_checkpoint_step close_design",
                "  }",
                "}",
                'if {$fpl26_checkpoint_status eq "ok"} {',
                f"  if {{[catch {{open_checkpoint {path_word}}} "
                "fpl26_checkpoint_message]} {",
                "    set fpl26_checkpoint_status error",
                "    set fpl26_checkpoint_step open_checkpoint",
                "  }",
                "}",
                'if {$fpl26_checkpoint_status eq "ok"} {',
                "  fpl26_put_record FPL26_CHECKPOINT [list "
                "schema_version 1 status ok operation open_checkpoint "
                "step complete "
                "path $fpl26_checkpoint_path]",
                "} else {",
                "  fpl26_put_record FPL26_CHECKPOINT_ERROR [list "
                "schema_version 1 status error operation open_checkpoint "
                "step $fpl26_checkpoint_step "
                "path $fpl26_checkpoint_path "
                "message $fpl26_checkpoint_message]",
                "}",
            ]
        )
        return self._run_checked_checkpoint_script(
            script,
            operation="open_checkpoint",
        )

    def save_checkpoint(self, dcp_path: str | Path) -> TclRunResult:
        path = Path(dcp_path)
        edif = path.with_suffix(".edf")
        path_word = tcl_word(path)
        edif_word = tcl_word(edif)
        script = "\n".join(
            [
                _TCL_STATUS_HELPERS,
                f"set fpl26_checkpoint_path {path_word}",
                f"set fpl26_checkpoint_edif {edif_word}",
                "set fpl26_checkpoint_status ok",
                "set fpl26_checkpoint_step write_checkpoint",
                "set fpl26_checkpoint_message {}",
                f"if {{[catch {{write_checkpoint -force {path_word}}} "
                "fpl26_checkpoint_message]} {",
                "  set fpl26_checkpoint_status error",
                "}",
                'if {$fpl26_checkpoint_status eq "ok"} {',
                "  set fpl26_checkpoint_step write_edif",
                f"  if {{[catch {{write_edif -force {edif_word}}} "
                "fpl26_checkpoint_message]} {",
                "    set fpl26_checkpoint_status error",
                "  }",
                "}",
                'if {$fpl26_checkpoint_status eq "ok"} {',
                "  fpl26_put_record FPL26_CHECKPOINT [list "
                "schema_version 1 status ok operation write_checkpoint "
                "path $fpl26_checkpoint_path edif $fpl26_checkpoint_edif]",
                "} else {",
                "  fpl26_put_record FPL26_CHECKPOINT_ERROR [list "
                "schema_version 1 status error operation write_checkpoint "
                "step $fpl26_checkpoint_step "
                "path $fpl26_checkpoint_path edif $fpl26_checkpoint_edif "
                "message $fpl26_checkpoint_message]",
                "}",
            ]
        )
        return self._run_checked_checkpoint_script(
            script,
            operation="write_checkpoint",
        )

    def write_logical_edif(
        self,
        checkpoint_path: str | Path,
        edif_path: str | Path,
    ) -> TclRunResult:
        """Export the logical EDIF netlist from an explicit checkpoint path."""

        checkpoint = Path(checkpoint_path)
        edif = Path(edif_path)
        edif.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_word = tcl_word(checkpoint)
        edif_word = tcl_word(edif)
        script = "\n".join(
            [
                _TCL_STATUS_HELPERS,
                f"set fpl26_logical_edif_checkpoint {checkpoint_word}",
                f"set fpl26_logical_edif_edif {edif_word}",
                "set fpl26_logical_edif_status ok",
                "set fpl26_logical_edif_step complete",
                "set fpl26_logical_edif_message {}",
                "if {![catch {current_design} fpl26_current_design] "
                "&& [string length $fpl26_current_design] > 0} {",
                "  if {[catch {close_design} fpl26_logical_edif_message]} {",
                "    set fpl26_logical_edif_status error",
                "    set fpl26_logical_edif_step close_design",
                "  }",
                "}",
                'if {$fpl26_logical_edif_status eq "ok"} {',
                f"  if {{[catch {{open_checkpoint {checkpoint_word}}} "
                "fpl26_logical_edif_message]} {",
                "    set fpl26_logical_edif_status error",
                "    set fpl26_logical_edif_step open_checkpoint",
                "  }",
                "}",
                'if {$fpl26_logical_edif_status eq "ok"} {',
                f"  if {{[catch {{write_edif -force -security_mode all {edif_word}}} "
                "fpl26_logical_edif_message]} {",
                "    set fpl26_logical_edif_status error",
                "    set fpl26_logical_edif_step write_edif",
                "  }",
                "}",
                'if {$fpl26_logical_edif_status eq "ok"} {',
                "  fpl26_put_record FPL26_LOGICAL_EDIF [list "
                "schema_version 1 status ok step complete "
                "checkpoint $fpl26_logical_edif_checkpoint "
                "edif $fpl26_logical_edif_edif]",
                "} else {",
                "  fpl26_put_record FPL26_LOGICAL_EDIF_ERROR [list "
                "schema_version 1 status error "
                "step $fpl26_logical_edif_step "
                "message $fpl26_logical_edif_message]",
                "}",
            ]
        )
        result = self.run_tcl(script, operation="write_logical_edif")
        output_lines = result.stdout.splitlines()
        error_line = next(
            (line for line in output_lines if line.startswith("FPL26_LOGICAL_EDIF_ERROR")),
            None,
        )
        if error_line is not None:
            raise VivadoSessionError(f"Vivado logical EDIF export failed: {error_line}")
        success = any(
            line.startswith("FPL26_LOGICAL_EDIF schema_version=1 status=ok")
            for line in output_lines
        )
        if not success:
            raise VivadoSessionError(
                "Vivado logical EDIF export did not emit a success record"
            )
        return result

    def write_logical_edif_current(self, edif_path: str | Path) -> TclRunResult:
        """Export logical EDIF from the currently loaded Vivado design."""

        edif = Path(edif_path)
        edif.parent.mkdir(parents=True, exist_ok=True)
        edif_word = tcl_word(edif)
        script = "\n".join(
            [
                _TCL_STATUS_HELPERS,
                f"set fpl26_logical_edif_edif {edif_word}",
                "set fpl26_logical_edif_status ok",
                "set fpl26_logical_edif_step complete",
                "set fpl26_logical_edif_message {}",
                "if {[catch {current_design} fpl26_current_design]} {",
                "  set fpl26_logical_edif_status error",
                "  set fpl26_logical_edif_step current_design",
                "  set fpl26_logical_edif_message $fpl26_current_design",
                "} elseif {[string length $fpl26_current_design] == 0} {",
                "  set fpl26_logical_edif_status error",
                "  set fpl26_logical_edif_step current_design",
                "  set fpl26_logical_edif_message {no current design}",
                "}",
                'if {$fpl26_logical_edif_status eq "ok"} {',
                f"  if {{[catch {{write_edif -force -security_mode all {edif_word}}} "
                "fpl26_logical_edif_message]} {",
                "    set fpl26_logical_edif_status error",
                "    set fpl26_logical_edif_step write_edif",
                "  }",
                "}",
                'if {$fpl26_logical_edif_status eq "ok"} {',
                "  fpl26_put_record FPL26_LOGICAL_EDIF_CURRENT [list "
                "schema_version 1 status ok step complete "
                "edif $fpl26_logical_edif_edif]",
                "} else {",
                "  fpl26_put_record FPL26_LOGICAL_EDIF_CURRENT_ERROR [list "
                "schema_version 1 status error "
                "step $fpl26_logical_edif_step "
                "message $fpl26_logical_edif_message]",
                "}",
            ]
        )
        result = self.run_tcl(script, operation="write_logical_edif_current")
        output_lines = result.stdout.splitlines()
        error_line = next(
            (
                line
                for line in output_lines
                if line.startswith("FPL26_LOGICAL_EDIF_CURRENT_ERROR")
            ),
            None,
        )
        if error_line is not None:
            raise VivadoSessionError(
                f"Vivado current logical EDIF export failed: {error_line}"
            )
        success = any(
            line.startswith("FPL26_LOGICAL_EDIF_CURRENT schema_version=1 status=ok")
            for line in output_lines
        )
        if not success:
            raise VivadoSessionError(
                "Vivado current logical EDIF export did not emit a success record"
            )
        return result

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        script = "\n".join(
            [
                f"source {tcl_word(self.project_root / 'tcl' / 'contest_clock.tcl')}",
                f"fpl26_query_contest_clock {tcl_word(clock_name)}",
            ]
        )
        return parse_contest_clock_output(self.run_tcl(script).stdout)

    def query_contest_critical_paths(
        self,
        clock_name: str,
        max_paths: int,
    ) -> tuple[ContestCriticalPath, ...]:
        script = "\n".join(
            [
                f"source {tcl_word(self.project_root / 'tcl' / 'contest_clock.tcl')}",
                f"fpl26_query_contest_critical_paths {tcl_word(clock_name)} {int(max_paths)}",
            ]
        )
        return parse_contest_critical_paths_output(self.run_tcl(script).stdout)

    def query_contest_critical_paths_with_diversity(
        self,
        clock_name: str,
        max_paths: int,
    ) -> tuple[tuple[ContestCriticalPath, ...], ContestCriticalPathDiversityEvidence | None]:
        script = "\n".join(
            [
                f"source {tcl_word(self.project_root / 'tcl' / 'contest_clock.tcl')}",
                f"fpl26_query_contest_critical_paths {tcl_word(clock_name)} {int(max_paths)}",
            ]
        )
        output = self.run_tcl(script).stdout
        return (
            parse_contest_critical_paths_output(output),
            parse_contest_critical_path_diversity_output(output),
        )

    def query_contest_clock_and_critical_paths(
        self,
        clock_name: str,
        max_paths: int,
    ) -> tuple[ContestClockMetrics, tuple[ContestCriticalPath, ...]]:
        script = "\n".join(
            [
                f"source {tcl_word(self.project_root / 'tcl' / 'contest_clock.tcl')}",
                (
                    "fpl26_query_contest_clock_and_critical_paths "
                    f"{tcl_word(clock_name)} {int(max_paths)}"
                ),
            ]
        )
        output = self.run_tcl(script).stdout
        return parse_contest_clock_output(output), parse_contest_critical_paths_output(output)

    def query_contest_clock_critical_paths_and_diversity(
        self,
        clock_name: str,
        max_paths: int,
    ) -> tuple[
        ContestClockMetrics,
        tuple[ContestCriticalPath, ...],
        ContestCriticalPathDiversityEvidence | None,
    ]:
        script = "\n".join(
            [
                f"source {tcl_word(self.project_root / 'tcl' / 'contest_clock.tcl')}",
                (
                    "fpl26_query_contest_clock_and_critical_paths "
                    f"{tcl_word(clock_name)} {int(max_paths)}"
                ),
            ]
        )
        output = self.run_tcl(script).stdout
        return (
            parse_contest_clock_output(output),
            parse_contest_critical_paths_output(output),
            parse_contest_critical_path_diversity_output(output),
        )

    def run_fast_gate(self) -> FastGateResult:
        script = "\n".join(
            [
                f"source {tcl_word(self.project_root / 'tcl' / 'fast_gate.tcl')}",
                "fpl26_fast_gate",
            ]
        )
        return parse_fast_gate_output(self.run_tcl(script).stdout)

    def configure_thread_budget(self, max_threads: int) -> VivadoThreadBudget:
        if max_threads <= 0:
            raise ValueError("max_threads must be positive")
        script = "\n".join(
            [
                _TCL_STATUS_HELPERS,
                f"set fpl26_requested_threads {int(max_threads)}",
                "set fpl26_thread_status ok",
                "set fpl26_thread_message {}",
                "set fpl26_thread_actual {}",
                (
                    "if {[catch {set_param general.maxThreads "
                    "$fpl26_requested_threads} fpl26_thread_message]} {"
                ),
                "  set fpl26_thread_status error",
                "}",
                'if {$fpl26_thread_status eq "ok"} {',
                "  if {[catch {get_param general.maxThreads} fpl26_thread_actual]} {",
                "    set fpl26_thread_status error",
                "    set fpl26_thread_message $fpl26_thread_actual",
                "    set fpl26_thread_actual {}",
                "  }",
                "}",
                'if {$fpl26_thread_status eq "ok"} {',
                "  fpl26_put_record FPL26_VIVADO_THREADS [list "
                "schema_version 1 status ok requested $fpl26_requested_threads "
                "actual $fpl26_thread_actual]",
                "} else {",
                "  fpl26_put_record FPL26_VIVADO_THREADS_ERROR [list "
                "schema_version 1 status error requested $fpl26_requested_threads "
                "actual $fpl26_thread_actual message $fpl26_thread_message]",
                "}",
            ]
        )
        result = self.run_tcl(
            script,
            timeout_sec=self.startup_timeout_sec,
            operation="configure_threads",
        )
        return parse_thread_budget_output(result.stdout)

    def run_physopt_design(
        self,
        *,
        preset_name: str,
        physopt_directive: str,
        physopt_mode: str,
        physopt_options: Sequence[str],
        path_group_names: Sequence[str],
        target_candidate_group_ids: Sequence[str],
        group_path_commands: Sequence[str],
        cleanup_group_path_commands: Sequence[str],
        temporary_timing_constraint: Mapping[str, object] | None,
        report_dir: str | Path,
        timeout_sec: int | float | None = None,
    ) -> CandidateGroupPhysOptRun:
        options = tuple(str(option) for option in physopt_options)
        path_groups = tuple(str(group_id) for group_id in path_group_names)
        group_ids = tuple(str(group_id) for group_id in target_candidate_group_ids)
        create_commands = tuple(str(command) for command in group_path_commands)
        cleanup_commands = tuple(str(command) for command in cleanup_group_path_commands)
        _validate_physopt_options(options)
        _validate_path_group_names(path_groups)
        if group_ids and len(path_groups) != len(group_ids):
            raise ValueError("path_group_names must align with target group ids")
        if not group_ids and create_commands:
            raise ValueError("group_path_commands require target group ids")
        if not group_ids and cleanup_commands:
            raise ValueError("cleanup_group_path_commands require target group ids")
        if group_ids and not path_groups:
            raise ValueError("path_group_names are required for target group ids")
        if len(create_commands) != len(group_ids):
            raise ValueError("group_path_commands must align with target group ids")
        if len(cleanup_commands) != len(group_ids):
            raise ValueError(
                "cleanup_group_path_commands must align with target group ids"
            )
        report_root = Path(report_dir).resolve()
        report_root.mkdir(parents=True, exist_ok=True)
        reports = _candidate_physopt_report_paths(report_root, group_ids)
        physopt_command = _candidate_physopt_command(
            physopt_options=options,
            path_group_names=path_groups,
        )
        script = _candidate_physopt_script(
            project_root=self.project_root,
            preset_name=preset_name,
            physopt_directive=physopt_directive,
            physopt_mode=physopt_mode,
            physopt_options=options,
            path_group_names=path_groups,
            target_candidate_group_ids=group_ids,
            group_path_commands=create_commands,
            cleanup_group_path_commands=cleanup_commands,
            temporary_timing_constraint=temporary_timing_constraint,
            reports=reports,
        )
        result = self.run_tcl(
            script,
            timeout_sec=timeout_sec,
            operation="physopt_design",
        )
        output_lines = result.stdout.splitlines()
        error_line = next(
            (
                line
                for line in output_lines
                if line.startswith("FPL26_CANDIDATE_PHYSOPT_ERROR ")
            ),
            None,
        )
        if error_line is not None:
            raise VivadoSessionError(f"Vivado candidate-group physopt failed: {error_line}")
        success_line = next(
            (
                line
                for line in output_lines
                if line.startswith("FPL26_CANDIDATE_PHYSOPT ")
            ),
            None,
        )
        if success_line is None:
            raise VivadoSessionError(
                "Vivado candidate-group physopt did not emit a success record"
            )
        success = _parse_status_fields(success_line)
        if success.get("schema_version") != "1" or success.get("status") != "ok":
            raise VivadoSessionError(
                f"Malformed Vivado candidate-group physopt record: {success_line}"
            )
        local_timing = tuple(
            _parse_candidate_physopt_local_timing(line)
            for line in output_lines
            if line.startswith("FPL26_CANDIDATE_PHYSOPT_LOCAL_TIMING ")
        )
        global_timing = tuple(
            _parse_candidate_physopt_global_timing(line)
            for line in output_lines
            if line.startswith("FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING ")
        )
        expected_local_count = 2 * len(group_ids)
        if len(local_timing) != expected_local_count:
            raise VivadoSessionError(
                "Vivado candidate-group physopt local timing record count mismatch: "
                f"expected={expected_local_count} actual={len(local_timing)}"
            )
        if {item.label for item in global_timing} != {"before", "after"}:
            raise VivadoSessionError(
                "Vivado candidate-group physopt did not emit before/after "
                "global timing records"
            )
        return CandidateGroupPhysOptRun(
            stdout=result.stdout,
            physopt_directive=physopt_directive,
            physopt_options=options,
            path_group_names=path_groups,
            target_candidate_group_ids=group_ids,
            group_path_commands=create_commands,
            cleanup_group_path_commands=cleanup_commands,
            physopt_command=physopt_command,
            local_timing=local_timing,
            global_timing=global_timing,
            reports=_json_ready(reports),
            cleanup_succeeded=success.get("cleanup_succeeded") == "true",
            temporary_timing_constraint=_candidate_physopt_timing_constraint(success),
        )

    def run_physopt_directive_design(
        self,
        *,
        preset_name: str,
        directive: str,
        temporary_timing_constraint: Mapping[str, object] | None,
        report_dir: str | Path,
        timeout_sec: int | float | None = None,
    ) -> CandidateGroupPhysOptRun:
        _validate_physopt_directive_name(directive)
        report_root = Path(report_dir).resolve()
        report_root.mkdir(parents=True, exist_ok=True)
        reports = _candidate_physopt_report_paths(report_root, ())
        physopt_command = _directive_physopt_command(directive)
        script = _directive_physopt_script(
            project_root=self.project_root,
            preset_name=preset_name,
            directive=directive,
            temporary_timing_constraint=temporary_timing_constraint,
            reports=reports,
        )
        result = self.run_tcl(
            script,
            timeout_sec=timeout_sec,
            operation="physopt_directive",
        )
        output_lines = result.stdout.splitlines()
        error_line = next(
            (
                line
                for line in output_lines
                if line.startswith("FPL26_CANDIDATE_PHYSOPT_ERROR ")
            ),
            None,
        )
        if error_line is not None:
            raise VivadoSessionError(f"Vivado directive physopt failed: {error_line}")
        success_line = next(
            (
                line
                for line in output_lines
                if line.startswith("FPL26_CANDIDATE_PHYSOPT ")
            ),
            None,
        )
        if success_line is None:
            raise VivadoSessionError(
                "Vivado directive physopt did not emit a success record"
            )
        success = _parse_status_fields(success_line)
        if success.get("schema_version") != "1" or success.get("status") != "ok":
            raise VivadoSessionError(
                f"Malformed Vivado directive physopt record: {success_line}"
            )
        local_timing = tuple(
            _parse_candidate_physopt_local_timing(line)
            for line in output_lines
            if line.startswith("FPL26_CANDIDATE_PHYSOPT_LOCAL_TIMING ")
        )
        if local_timing:
            raise VivadoSessionError(
                "Vivado directive physopt unexpectedly emitted local timing records"
            )
        global_timing = tuple(
            _parse_candidate_physopt_global_timing(line)
            for line in output_lines
            if line.startswith("FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING ")
        )
        if {item.label for item in global_timing} != {"before", "after"}:
            raise VivadoSessionError(
                "Vivado directive physopt did not emit before/after global timing records"
            )
        if success.get("physopt_command") != physopt_command:
            raise VivadoSessionError(
                f"Vivado directive physopt command mismatch: {success_line}"
            )
        return CandidateGroupPhysOptRun(
            stdout=result.stdout,
            physopt_directive=directive,
            physopt_options=(),
            path_group_names=(),
            target_candidate_group_ids=(),
            group_path_commands=(),
            cleanup_group_path_commands=(),
            physopt_command=physopt_command,
            local_timing=(),
            global_timing=global_timing,
            reports=_json_ready(reports),
            cleanup_succeeded=success.get("cleanup_succeeded") == "true",
            temporary_timing_constraint=_candidate_physopt_timing_constraint(success),
        )

    def run_route_repair(
        self,
        *,
        repair_mode: str,
        net_names: Sequence[str] = (),
        pin_names: Sequence[str] = (),
        timeout_sec: int | float | None = None,
        recipe_family: str | None = None,
    ) -> TclRunResult:
        script = "\n".join(
            [
                f"source {tcl_word(self.project_root / 'tcl' / 'route_repair.tcl')}",
                (
                    "fpl26_route_repair "
                    f"{tcl_word(repair_mode)} "
                    f"{tcl_list_word(net_names)} "
                    f"{tcl_list_word(pin_names)}"
                ),
            ]
        )
        result = self.run_tcl(
            script,
            timeout_sec=timeout_sec,
            operation="route_repair",
        )
        output_lines = result.stdout.splitlines()
        error_line = next(
            (line for line in output_lines if line.startswith("FPL26_ROUTE_REPAIR_ERROR")),
            None,
        )
        if error_line is not None:
            raise VivadoSessionError(f"Vivado route repair failed: {error_line}")
        success = any(
            line.startswith("FPL26_ROUTE_REPAIR schema_version=1 status=ok ")
            for line in output_lines
        )
        if not success:
            raise VivadoSessionError("Vivado route repair did not emit a success record")
        return result

    def sync_replica_placements(
        self,
        replica_placements: Sequence[Mapping[str, object]],
        *,
        timeout_sec: int | float | None = None,
    ) -> dict[str, object]:
        normalized: list[dict[str, str]] = []
        for placement in replica_placements:
            cell = str(placement.get("replica_cell") or placement.get("cell") or "")
            site = str(placement.get("actual_site") or placement.get("site") or "")
            bel = str(placement.get("actual_bel") or placement.get("bel") or "")
            if cell and site and bel:
                normalized.append({"replica_cell": cell, "site": site, "bel": bel})
        if not normalized:
            return {
                "method": "vivado_set_property_loc_bel_v1",
                "status": "skipped",
                "replicas": [],
            }

        placement_list = "[list " + " ".join(
            tcl_list_word((item["replica_cell"], item["site"], item["bel"]))
            for item in normalized
        ) + "]"
        script = "\n".join(
            [
                _TCL_STATUS_HELPERS,
                f"set fpl26_replica_placements {placement_list}",
                r"""
proc fpl26_exact_cell_matches {cell_name} {
    set escaped [string map {\\ \\\\ \" \\\"} $cell_name]
    set filter [format {NAME == "%s"} $escaped]
    set matches {}
    foreach cell [get_cells -hier -quiet -filter $filter] {
        if {[get_property NAME $cell] eq $cell_name} {
            lappend matches $cell
        }
    }
    return $matches
}

proc fpl26_safe_property {object prop_name} {
    if {[catch {get_property $prop_name $object} value]} {
        return {}
    }
    return $value
}

proc fpl26_bel_matches {actual_bel expected_bel} {
    return [expr {$actual_bel eq $expected_bel || [string match "*.$expected_bel" $actual_bel]}]
}

set fpl26_sync_status ok
set fpl26_sync_message {}
set fpl26_sync_count 0
foreach placement $fpl26_replica_placements {
    lassign $placement cell_name site_name bel_name
    fpl26_put_record FPL26_REPLICA_PLACEMENT_BEGIN [list \
        schema_version 1 status started cell $cell_name site $site_name bel $bel_name]
    set matches [fpl26_exact_cell_matches $cell_name]
    if {[llength $matches] != 1} {
        set fpl26_sync_status error
        set fpl26_sync_message "replica cell exact match count was [llength $matches]"
        fpl26_put_record FPL26_REPLICA_PLACEMENT_ERROR [list \
            schema_version 1 status error reason replica_cell_match_count \
            cell $cell_name site $site_name bel $bel_name message $fpl26_sync_message]
        break
    }
    set cell [lindex $matches 0]
    set before_status [fpl26_safe_property $cell STATUS]
    set before_loc [fpl26_safe_property $cell LOC]
    set before_bel [fpl26_safe_property $cell BEL]
    if {$before_loc ne $site_name || ![fpl26_bel_matches $before_bel $bel_name]} {
        if {[catch {set_property LOC $site_name $cell} fpl26_sync_message]} {
            set fpl26_sync_status error
            fpl26_put_record FPL26_REPLICA_PLACEMENT_ERROR [list \
                schema_version 1 status error reason set_loc_failed \
                cell $cell_name site $site_name bel $bel_name message $fpl26_sync_message]
            break
        }
        if {[catch {set_property BEL $bel_name $cell} fpl26_sync_message]} {
            set fpl26_sync_status error
            fpl26_put_record FPL26_REPLICA_PLACEMENT_ERROR [list \
                schema_version 1 status error reason set_bel_failed \
                cell $cell_name site $site_name bel $bel_name message $fpl26_sync_message]
            break
        }
    }
    set after_status [fpl26_safe_property $cell STATUS]
    set after_loc [fpl26_safe_property $cell LOC]
    set after_bel [fpl26_safe_property $cell BEL]
    if {$after_loc ne $site_name || ![fpl26_bel_matches $after_bel $bel_name]} {
        set fpl26_sync_status error
        set fpl26_sync_message "replica placement did not match requested LOC/BEL"
        fpl26_put_record FPL26_REPLICA_PLACEMENT_ERROR [list \
            schema_version 1 status error reason placement_mismatch \
            cell $cell_name site $site_name bel $bel_name \
            after_loc $after_loc after_bel $after_bel message $fpl26_sync_message]
        break
    }
    incr fpl26_sync_count
    fpl26_put_record FPL26_REPLICA_PLACEMENT [list \
        schema_version 1 status ok cell $cell_name site $site_name bel $bel_name \
        before_status $before_status before_loc $before_loc before_bel $before_bel \
        after_status $after_status after_loc $after_loc after_bel $after_bel]
}
if {$fpl26_sync_status eq "ok"} {
    fpl26_put_record FPL26_REPLICA_PLACEMENTS [list \
        schema_version 1 status ok count $fpl26_sync_count]
}
""".strip(),
            ]
        )
        result = self.run_tcl(
            script,
            timeout_sec=timeout_sec,
            operation="replica_placement_sync",
        )
        output_lines = result.stdout.splitlines()
        error_line = next(
            (
                line
                for line in output_lines
                if line.startswith("FPL26_REPLICA_PLACEMENT_ERROR")
            ),
            None,
        )
        if error_line is not None:
            raise VivadoSessionError(f"Vivado replica placement sync failed: {error_line}")
        success_line = next(
            (
                line
                for line in output_lines
                if line.startswith("FPL26_REPLICA_PLACEMENTS ")
            ),
            None,
        )
        if success_line is None:
            raise VivadoSessionError("Vivado replica placement sync did not emit a success record")
        success = _parse_status_fields(success_line)
        if success.get("schema_version") != "1" or success.get("status") != "ok":
            raise VivadoSessionError(
                f"Malformed Vivado replica placement sync record: {success_line}"
            )
        placement_records = [
            _parse_status_fields(line)
            for line in output_lines
            if line.startswith("FPL26_REPLICA_PLACEMENT ")
        ]
        replicas: list[dict[str, object]] = []
        for index, item in enumerate(normalized):
            record = placement_records[index] if index < len(placement_records) else {}
            replicas.append(
                {
                    **item,
                    "before_status": record.get("before_status", ""),
                    "before_loc": record.get("before_loc", ""),
                    "before_bel": record.get("before_bel", ""),
                    "after_status": record.get("after_status", ""),
                    "after_loc": record.get("after_loc", item["site"]),
                    "after_bel": record.get("after_bel", item["bel"]),
                }
            )
        return {
            "method": "vivado_set_property_loc_bel_v1",
            "status": "ok",
            "replicas": replicas,
        }

    def _run_checked_checkpoint_script(
        self,
        script: str,
        *,
        operation: str,
    ) -> TclRunResult:
        result = self.run_tcl(script, operation=operation)
        output_lines = result.stdout.splitlines()
        error_line = next(
            (
                line
                for line in output_lines
                if line.startswith("FPL26_CHECKPOINT_ERROR")
                and f"operation={operation}" in line
            ),
            None,
        )
        if error_line is not None:
            raise VivadoSessionError(f"Vivado checkpoint command failed: {error_line}")
        success = any(
            line.startswith("FPL26_CHECKPOINT schema_version=1 status=ok ")
            and f"operation={operation}" in line
            for line in output_lines
        )
        if not success:
            raise VivadoSessionError(
                f"Vivado checkpoint command {operation} did not emit a success record"
            )
        return result

    def ensure_checkpoint_edif_sidecar(
        self,
        checkpoint_path: str | Path,
    ) -> TclRunResult | None:
        """Create a RapidWright-readable EDIF sidecar for the current checkpoint.

        The caller must have already opened the checkpoint in this Vivado
        session. This is intentionally narrower than write_logical_edif(); it
        repairs the checkpoint bundle that RapidWright is about to load without
        reopening or otherwise changing the current design.
        """

        checkpoint = Path(checkpoint_path)
        edif = checkpoint.with_suffix(".edf")
        if edif.is_file():
            return None
        edif.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_word = tcl_word(checkpoint)
        edif_word = tcl_word(edif)
        script = "\n".join(
            [
                _TCL_STATUS_HELPERS,
                f"set fpl26_checkpoint_path {checkpoint_word}",
                f"set fpl26_checkpoint_edif {edif_word}",
                "set fpl26_checkpoint_edif_status ok",
                "set fpl26_checkpoint_edif_step complete",
                "set fpl26_checkpoint_edif_message {}",
                "if {[catch {current_design} fpl26_current_design]} {",
                "  set fpl26_checkpoint_edif_status error",
                "  set fpl26_checkpoint_edif_step current_design",
                "  set fpl26_checkpoint_edif_message $fpl26_current_design",
                "} elseif {[string length $fpl26_current_design] == 0} {",
                "  set fpl26_checkpoint_edif_status error",
                "  set fpl26_checkpoint_edif_step current_design",
                "  set fpl26_checkpoint_edif_message {no current design}",
                "}",
                'if {$fpl26_checkpoint_edif_status eq "ok"} {',
                f"  if {{[catch {{write_edif -force {edif_word}}} "
                "fpl26_checkpoint_edif_message]} {",
                "    set fpl26_checkpoint_edif_status error",
                "    set fpl26_checkpoint_edif_step write_edif",
                "  }",
                "}",
                'if {$fpl26_checkpoint_edif_status eq "ok"} {',
                "  fpl26_put_record FPL26_CHECKPOINT_EDIF [list "
                "schema_version 1 status ok step complete "
                "checkpoint $fpl26_checkpoint_path "
                "edif $fpl26_checkpoint_edif]",
                "} else {",
                "  fpl26_put_record FPL26_CHECKPOINT_EDIF_ERROR [list "
                "schema_version 1 status error "
                "step $fpl26_checkpoint_edif_step "
                "checkpoint $fpl26_checkpoint_path "
                "edif $fpl26_checkpoint_edif "
                "message $fpl26_checkpoint_edif_message]",
                "}",
            ]
        )
        result = self.run_tcl(script, operation="ensure_checkpoint_edif_sidecar")
        output_lines = result.stdout.splitlines()
        error_line = next(
            (
                line
                for line in output_lines
                if line.startswith("FPL26_CHECKPOINT_EDIF_ERROR")
            ),
            None,
        )
        if error_line is not None:
            raise VivadoSessionError(
                f"Vivado checkpoint EDIF sidecar export failed: {error_line}"
            )
        success = any(
            line.startswith("FPL26_CHECKPOINT_EDIF schema_version=1 status=ok")
            for line in output_lines
        )
        if not success:
            raise VivadoSessionError(
                "Vivado checkpoint EDIF sidecar export did not emit a success record"
            )
        if not edif.is_file():
            raise VivadoSessionError(
                f"Vivado checkpoint EDIF sidecar export did not create {edif}"
            )
        return result

    def run_tcl(
        self,
        script: str,
        *,
        timeout_sec: int | float | None = None,
        operation: str = "vivado_tcl",
    ) -> TclRunResult:
        self._ensure_started()
        process = self._process
        if process is None or process.stdin is None:
            raise VivadoSessionError("Vivado process is not writable")
        # A unique marker gives each Tcl snippet a bounded response without
        # exposing a broader arbitrary-report parsing surface to callers.
        marker = f"FPL26_DONE_{uuid.uuid4().hex}"
        script_sha256 = hashlib.sha256(script.encode("utf-8")).hexdigest()
        started = time.monotonic()
        process.stdin.write(f"{script}\nputs {marker}\n")
        process.stdin.flush()
        effective_timeout_sec = (
            timeout_sec if timeout_sec is not None else self.command_timeout_sec
        )
        output = self._read_until_marker(
            marker,
            effective_timeout_sec,
            operation=operation,
            script_sha256=script_sha256,
            started=started,
        )
        return TclRunResult(stdout=output)

    def _command(self) -> list[str]:
        if isinstance(self.executable, str):
            return [
                resolve_executable(self.executable),
                "-mode",
                "tcl",
                "-nojournal",
                "-nolog",
            ]
        executable = list(self.executable)
        if executable:
            executable[0] = resolve_executable(executable[0])
        return [*executable, "-mode", "tcl", "-nojournal", "-nolog"]

    def _ensure_started(self) -> None:
        if self._process is None or self._process.poll() is not None:
            raise VivadoSessionError("Vivado session is not running; call start() first")

    def _reset_output_buffers(self) -> None:
        self._stdout_queue = queue.Queue()
        self._stdout_tail.clear()

    def _drain_stdout(self, stdout) -> None:
        for line in stdout:
            stripped = line.rstrip("\r\n")
            self._stdout_tail.append(stripped)
            self._stdout_queue.put(stripped)

    def _read_until_marker(
        self,
        marker: str,
        timeout_sec: int | float | None,
        *,
        operation: str,
        script_sha256: str,
        started: float,
    ) -> str:
        deadline = None if timeout_sec is None else time.monotonic() + float(timeout_sec)
        lines: list[str] = []
        while True:
            if deadline is None:
                queue_timeout = 0.25
            else:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    process = self._process
                    returncode = None if process is None else process.poll()
                    diagnostics = {
                        "operation": operation,
                        "marker": marker,
                        "timeout_sec": float(timeout_sec),
                        "elapsed_sec": round(time.monotonic() - started, 6),
                        "vivado_pid": None if process is None else process.pid,
                        "process_alive": process is not None and returncode is None,
                        "process_returncode": returncode,
                        "script_sha256": script_sha256,
                        "script_sha256_short": script_sha256[:16],
                        "stdout_tail": lines[-50:],
                        "global_stdout_tail": list(self._stdout_tail)[-50:],
                    }
                    raise VivadoTclTimeoutError(
                        f"Timed out waiting for Vivado marker {marker} during {operation}",
                        diagnostics=diagnostics,
                    )
                queue_timeout = min(remaining, 0.25)
            try:
                line = self._stdout_queue.get(timeout=queue_timeout)
            except queue.Empty as exc:
                if self._process is not None and self._process.poll() is not None:
                    output = "\n".join(lines)
                    raise VivadoSessionError(
                        "Vivado exited before command marker "
                        f"{marker}; returncode={self._process.returncode}; "
                        f"output={output}"
                    ) from exc
                continue
            if line.strip() == marker:
                return "\n".join(lines)
            lines.append(line)


_TCL_STATUS_HELPERS = r"""
proc fpl26_status_value {value} {
    set output {}
    foreach char [split $value {}] {
        scan $char %c code
        if {
            ($code >= 48 && $code <= 57)
            || ($code >= 65 && $code <= 90)
            || ($code >= 97 && $code <= 122)
            || $char in {. _ - / :}
        } {
            append output $char
        } else {
            append output %[format %02X $code]
        }
    }
    return $output
}

proc fpl26_put_record {record_name fields} {
    set parts [list $record_name]
    foreach {key value} $fields {
        lappend parts [format {%s=%s} $key [fpl26_status_value $value]]
    }
    puts [join $parts { }]
}
""".strip()


_TCL_TEMPORARY_CLOCK_CONSTRAINT_HELPERS = r"""
proc fpl26_physopt_clock_float_close {left right} {
    return [expr {abs(double($left) - double($right)) <= 0.000001}]
}

proc fpl26_physopt_clock_waveform_close {left right} {
    if {[llength $left] != [llength $right]} {
        return 0
    }
    for {set index 0} {$index < [llength $left]} {incr index} {
        if {![fpl26_physopt_clock_float_close [lindex $left $index] [lindex $right $index]]} {
            return 0
        }
    }
    return 1
}

proc fpl26_physopt_clock_format_float {value} {
    return [format %.6f $value]
}

proc fpl26_physopt_clock_format_float_list {values} {
    set result {}
    foreach value $values {
        lappend result [fpl26_physopt_clock_format_float $value]
    }
    return $result
}

proc fpl26_physopt_clock_constraint_fields {} {
    if {!$::fpl26_physopt_temp_constraint_requested} {
        return [list temporary_constraint_applied false]
    }
    return [list \
        temporary_constraint_applied $::fpl26_physopt_temp_constraint_applied \
        temporary_constraint_restored $::fpl26_physopt_temp_constraint_restored \
        temporary_constraint_clock_name $::fpl26_physopt_temp_constraint_clock_name \
        temporary_constraint_requested_setup_wns_target_ns [fpl26_physopt_clock_format_float $::fpl26_physopt_temp_constraint_requested_setup_wns_target_ns] \
        temporary_constraint_original_period_ns [fpl26_physopt_clock_format_float $::fpl26_physopt_temp_constraint_original_period_ns] \
        temporary_constraint_original_setup_wns_ns [fpl26_physopt_clock_format_float $::fpl26_physopt_temp_constraint_original_setup_wns_ns] \
        temporary_constraint_temporary_period_ns [fpl26_physopt_clock_format_float $::fpl26_physopt_temp_constraint_temporary_period_ns] \
        temporary_constraint_vivado_original_period_ns [fpl26_physopt_clock_format_float $::fpl26_physopt_temp_constraint_vivado_original_period_ns] \
        temporary_constraint_original_waveform_ns [join [fpl26_physopt_clock_format_float_list $::fpl26_physopt_temp_constraint_original_waveform] {|}] \
        temporary_constraint_temporary_waveform_ns [join [fpl26_physopt_clock_format_float_list $::fpl26_physopt_temp_constraint_temporary_waveform] {|}] \
        temporary_constraint_clock_source $::fpl26_physopt_temp_constraint_source_name \
        temporary_constraint_clock_kind $::fpl26_physopt_temp_constraint_clock_kind \
        temporary_constraint_clock_target $::fpl26_physopt_temp_constraint_target_name \
        temporary_constraint_generated_master_clock $::fpl26_physopt_temp_constraint_generated_master_clock \
        temporary_constraint_generated_restore_method $::fpl26_physopt_temp_constraint_generated_restore_method \
        temporary_constraint_generated_restore_value $::fpl26_physopt_temp_constraint_generated_restore_value \
        temporary_constraint_generated_clock_rejected $::fpl26_physopt_temp_constraint_generated_clock_rejected]
}

proc fpl26_physopt_init_clock_constraint_state {} {
    set ::fpl26_physopt_temp_constraint_requested false
    set ::fpl26_physopt_temp_constraint_applied false
    set ::fpl26_physopt_temp_constraint_restored false
    set ::fpl26_physopt_temp_constraint_generated_clock_rejected false
    set ::fpl26_physopt_temp_constraint_clock_name {}
    set ::fpl26_physopt_temp_constraint_requested_setup_wns_target_ns 0.0
    set ::fpl26_physopt_temp_constraint_original_period_ns 0.0
    set ::fpl26_physopt_temp_constraint_original_setup_wns_ns 0.0
    set ::fpl26_physopt_temp_constraint_temporary_period_ns 0.0
    set ::fpl26_physopt_temp_constraint_vivado_original_period_ns 0.0
    set ::fpl26_physopt_temp_constraint_original_waveform {}
    set ::fpl26_physopt_temp_constraint_temporary_waveform {}
    set ::fpl26_physopt_temp_constraint_source {}
    set ::fpl26_physopt_temp_constraint_source_name {}
    set ::fpl26_physopt_temp_constraint_target_name {}
    set ::fpl26_physopt_temp_constraint_clock_kind {}
    set ::fpl26_physopt_temp_constraint_generated_master_clock {}
    set ::fpl26_physopt_temp_constraint_generated_restore_method {}
    set ::fpl26_physopt_temp_constraint_generated_restore_value {}
    set ::fpl26_physopt_temp_constraint_generated_original_edges {}
    set ::fpl26_physopt_temp_constraint_generated_original_edge_shift {}
}

proc fpl26_physopt_resolve_clock_source {clock} {
    set source [get_property SOURCE $clock]
    if {[llength $source] == 1 && $source ne ""} {
        return [lindex $source 0]
    }
    if {[catch {set source_pins [get_property SOURCE_PINS $clock]} message]} {
        error [format "temporary clock constraint could not query SOURCE_PINS: %s" $message]
    }
    if {[llength $source_pins] != 1 || $source_pins eq ""} {
        error [format "temporary clock constraint expected one source object, got %d" [llength $source_pins]]
    }
    set source_name [lindex $source_pins 0]
    set ports [get_ports -quiet $source_name]
    if {[llength $ports] == 1} {
        return [lindex $ports 0]
    }
    set pins [get_pins -hierarchical -quiet $source_name]
    if {[llength $pins] == 1} {
        return [lindex $pins 0]
    }
    error [format "temporary clock constraint could not resolve source pin '%s'" $source_name]
}

proc fpl26_physopt_clock_property_or_empty {clock property_name} {
    if {[catch {set value [get_property $property_name $clock]} message]} {
        return {}
    }
    if {$value eq ""} {
        return {}
    }
    return $value
}

proc fpl26_physopt_clock_required_scalar_property {clock property_name description} {
    set value [fpl26_physopt_clock_property_or_empty $clock $property_name]
    if {[llength $value] != 1 || $value eq ""} {
        error [format "temporary clock constraint generated clock missing %s" $description]
    }
    return [lindex $value 0]
}

proc fpl26_physopt_capture_generated_clock_definition {clock} {
    set source [fpl26_physopt_clock_required_scalar_property $clock SOURCE SOURCE]
    set target [fpl26_physopt_clock_required_scalar_property $clock SOURCE_PINS SOURCE_PINS]
    set master [fpl26_physopt_clock_required_scalar_property $clock MASTER_CLOCK MASTER_CLOCK]
    set master_clocks [get_clocks -quiet $master]
    if {[llength $master_clocks] != 1} {
        error [format "temporary clock constraint expected one generated-clock master '%s', got %d" \
            $master [llength $master_clocks]]
    }
    set ::fpl26_physopt_temp_constraint_source_name $source
    set ::fpl26_physopt_temp_constraint_target_name $target
    set ::fpl26_physopt_temp_constraint_generated_master_clock $master

    set multiply_by [fpl26_physopt_clock_property_or_empty $clock MULTIPLY_BY]
    set divide_by [fpl26_physopt_clock_property_or_empty $clock DIVIDE_BY]
    set edges [fpl26_physopt_clock_property_or_empty $clock EDGES]
    set edge_shift [fpl26_physopt_clock_property_or_empty $clock EDGE_SHIFT]
    if {$multiply_by ne ""} {
        set ::fpl26_physopt_temp_constraint_generated_restore_method multiply_by
        set ::fpl26_physopt_temp_constraint_generated_restore_value $multiply_by
    } elseif {$divide_by ne ""} {
        set ::fpl26_physopt_temp_constraint_generated_restore_method divide_by
        set ::fpl26_physopt_temp_constraint_generated_restore_value $divide_by
    } elseif {$edges ne ""} {
        set ::fpl26_physopt_temp_constraint_generated_restore_method edges
        set ::fpl26_physopt_temp_constraint_generated_restore_value [join $edges {|}]
        set ::fpl26_physopt_temp_constraint_generated_original_edges $edges
        set ::fpl26_physopt_temp_constraint_generated_original_edge_shift $edge_shift
    } else {
        error "temporary clock constraint unsupported generated clock definition"
    }
}

proc fpl26_physopt_apply_generated_clock_constraint {} {
    set master_clock [lindex [get_clocks -quiet $::fpl26_physopt_temp_constraint_generated_master_clock] 0]
    set master_period [get_property PERIOD $master_clock]
    set master_waveform [get_property WAVEFORM $master_clock]
    if {[llength $master_waveform] < 2} {
        error "temporary clock constraint generated master waveform did not contain rise/fall edges"
    }
    set desired_rise [lindex $::fpl26_physopt_temp_constraint_temporary_waveform 0]
    set desired_fall [lindex $::fpl26_physopt_temp_constraint_temporary_waveform 1]
    set desired_next_rise [expr {double($desired_rise) + double($::fpl26_physopt_temp_constraint_temporary_period_ns)}]
    set master_rise [lindex $master_waveform 0]
    set master_fall [lindex $master_waveform 1]
    set master_next_rise [expr {double($master_rise) + double($master_period)}]
    set edge_shift [list \
        [expr {double($desired_rise) - double($master_rise)}] \
        [expr {double($desired_fall) - double($master_fall)}] \
        [expr {double($desired_next_rise) - double($master_next_rise)}]]
    set args [list create_generated_clock \
        -name $::fpl26_physopt_temp_constraint_clock_name \
        -add \
        -master_clock $::fpl26_physopt_temp_constraint_generated_master_clock \
        -source $::fpl26_physopt_temp_constraint_source_name \
        -edges [list 1 2 3] \
        -edge_shift $edge_shift \
        $::fpl26_physopt_temp_constraint_target_name]
    if {[catch {eval $args} message]} {
        error [format "temporary clock constraint create_generated_clock failed: %s" $message]
    }
}

proc fpl26_physopt_restore_generated_clock_constraint {} {
    set args [list create_generated_clock \
        -name $::fpl26_physopt_temp_constraint_clock_name \
        -add \
        -master_clock $::fpl26_physopt_temp_constraint_generated_master_clock \
        -source $::fpl26_physopt_temp_constraint_source_name]
    if {$::fpl26_physopt_temp_constraint_generated_restore_method eq "multiply_by"} {
        lappend args -multiply_by $::fpl26_physopt_temp_constraint_generated_restore_value
    } elseif {$::fpl26_physopt_temp_constraint_generated_restore_method eq "divide_by"} {
        lappend args -divide_by $::fpl26_physopt_temp_constraint_generated_restore_value
    } elseif {$::fpl26_physopt_temp_constraint_generated_restore_method eq "edges"} {
        lappend args -edges $::fpl26_physopt_temp_constraint_generated_original_edges
        if {$::fpl26_physopt_temp_constraint_generated_original_edge_shift ne ""} {
            lappend args -edge_shift $::fpl26_physopt_temp_constraint_generated_original_edge_shift
        }
    } else {
        error "temporary clock constraint unsupported generated clock restore method"
    }
    lappend args $::fpl26_physopt_temp_constraint_target_name
    if {[catch {eval $args} message]} {
        error [format "temporary clock constraint restore generated clock failed: %s" $message]
    }
}

proc fpl26_physopt_apply_temporary_clock_constraint {} {
    if {!$::fpl26_physopt_temp_constraint_requested} {
        return
    }
    set clocks [get_clocks -quiet $::fpl26_physopt_temp_constraint_clock_name]
    if {[llength $clocks] != 1} {
        error [format "temporary clock constraint expected one clock '%s', got %d" \
            $::fpl26_physopt_temp_constraint_clock_name [llength $clocks]]
    }
    set clock [lindex $clocks 0]
    if {[catch {set is_generated [get_property IS_GENERATED $clock]} message]} {
        error [format "temporary clock constraint could not query IS_GENERATED: %s" $message]
    }
    if {[catch {set is_virtual [get_property IS_VIRTUAL $clock]} message]} {
        error [format "temporary clock constraint could not query IS_VIRTUAL: %s" $message]
    }
    if {$is_virtual} {
        error "temporary clock constraint does not support virtual clocks"
    }
    set vivado_period [get_property PERIOD $clock]
    if {![string is double -strict $vivado_period]} {
        error "temporary clock constraint original PERIOD was not numeric"
    }
    set ::fpl26_physopt_temp_constraint_vivado_original_period_ns $vivado_period
    if {![fpl26_physopt_clock_float_close $vivado_period $::fpl26_physopt_temp_constraint_original_period_ns]} {
        error [format "temporary clock constraint period mismatch: python=%.6f vivado=%.6f" \
            $::fpl26_physopt_temp_constraint_original_period_ns $vivado_period]
    }
    set waveform [get_property WAVEFORM $clock]
    if {[llength $waveform] < 2 || ([llength $waveform] % 2) != 0} {
        error "temporary clock constraint WAVEFORM must contain an even number of edges"
    }
    set source [fpl26_physopt_resolve_clock_source $clock]
    set ::fpl26_physopt_temp_constraint_source $source
    set ::fpl26_physopt_temp_constraint_source_name $source
    set ::fpl26_physopt_temp_constraint_original_waveform $waveform
    set scale [expr {$::fpl26_physopt_temp_constraint_temporary_period_ns / double($vivado_period)}]
    set temporary_waveform {}
    foreach edge $waveform {
        if {![string is double -strict $edge]} {
            error "temporary clock constraint WAVEFORM edge was not numeric"
        }
        lappend temporary_waveform [expr {double($edge) * $scale}]
    }
    set ::fpl26_physopt_temp_constraint_temporary_waveform $temporary_waveform
    if {$is_generated} {
        set ::fpl26_physopt_temp_constraint_clock_kind generated
        fpl26_physopt_capture_generated_clock_definition $clock
        fpl26_physopt_apply_generated_clock_constraint
    } else {
        set ::fpl26_physopt_temp_constraint_clock_kind primary
        set source [fpl26_physopt_resolve_clock_source $clock]
        set ::fpl26_physopt_temp_constraint_source $source
        set ::fpl26_physopt_temp_constraint_source_name $source
        set ::fpl26_physopt_temp_constraint_target_name $source
        if {[catch {
            create_clock -name $::fpl26_physopt_temp_constraint_clock_name \
                -period $::fpl26_physopt_temp_constraint_temporary_period_ns \
                -waveform $temporary_waveform \
                $::fpl26_physopt_temp_constraint_source
        } message]} {
            error [format "temporary clock constraint create_clock failed: %s" $message]
        }
    }
    set ::fpl26_physopt_temp_constraint_applied true
}

proc fpl26_physopt_restore_temporary_clock_constraint {} {
    if {!$::fpl26_physopt_temp_constraint_applied || $::fpl26_physopt_temp_constraint_restored} {
        return
    }
    if {$::fpl26_physopt_temp_constraint_clock_kind eq "generated"} {
        fpl26_physopt_restore_generated_clock_constraint
    } else {
        if {[catch {
            create_clock -name $::fpl26_physopt_temp_constraint_clock_name \
                -period $::fpl26_physopt_temp_constraint_vivado_original_period_ns \
                -waveform $::fpl26_physopt_temp_constraint_original_waveform \
                $::fpl26_physopt_temp_constraint_source
        } message]} {
            error [format "temporary clock constraint restore failed: %s" $message]
        }
    }
    set clocks [get_clocks -quiet $::fpl26_physopt_temp_constraint_clock_name]
    if {[llength $clocks] != 1} {
        error "temporary clock constraint restore did not resolve exactly one clock"
    }
    set restored_clock [lindex $clocks 0]
    set restored_period [get_property PERIOD $restored_clock]
    set restored_waveform [get_property WAVEFORM $restored_clock]
    if {![fpl26_physopt_clock_float_close $restored_period $::fpl26_physopt_temp_constraint_vivado_original_period_ns]} {
        error [format "temporary clock constraint restore period mismatch: expected=%.6f actual=%.6f" \
            $::fpl26_physopt_temp_constraint_vivado_original_period_ns $restored_period]
    }
    if {![fpl26_physopt_clock_waveform_close $restored_waveform $::fpl26_physopt_temp_constraint_original_waveform]} {
        error "temporary clock constraint restore waveform mismatch"
    }
    set ::fpl26_physopt_temp_constraint_restored true
}
""".strip()


def tcl_word(value: str | Path) -> str:
    text = str(value)
    if isinstance(value, Path):
        text = value.resolve().as_posix()
    if "{" in text or "}" in text or "\n" in text or "\r" in text:
        raise ValueError(f"Cannot safely quote Tcl word: {text!r}")
    return "{" + text + "}"


def tcl_list_word(values: Sequence[str | Path]) -> str:
    return "[list " + " ".join(tcl_word(value) for value in values) + "]"


def _tcl_float(value: float) -> str:
    return f"{float(value):.6f}"


def _required_constraint_string(
    payload: Mapping[str, object],
    key: str,
) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"temporary_timing_constraint.{key} must be a string")
    return value.strip()


def _required_constraint_float(
    payload: Mapping[str, object],
    key: str,
) -> float:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"temporary_timing_constraint.{key} must be numeric")
    result = float(value)
    if not (float("-inf") < result < float("inf")):
        raise ValueError(f"temporary_timing_constraint.{key} must be finite")
    return result


def resolve_executable(executable: str) -> str:
    # Python does not always resolve Windows batch shims the same way an
    # interactive shell does; path lookup makes "vivado" find vivado.bat.
    resolved = shutil.which(executable)
    return resolved if resolved is not None else executable


def parse_thread_budget_output(output: str) -> VivadoThreadBudget:
    lines = output.splitlines()
    error_line = next(
        (line for line in lines if line.startswith("FPL26_VIVADO_THREADS_ERROR ")),
        None,
    )
    if error_line is not None:
        raise VivadoSessionError(f"Vivado thread budget configuration failed: {error_line}")
    success_line = next(
        (line for line in lines if line.startswith("FPL26_VIVADO_THREADS ")),
        None,
    )
    if success_line is None:
        raise VivadoSessionError("Vivado thread budget command did not emit a success record")
    fields = _parse_status_fields(success_line)
    if fields.get("schema_version") != "1" or fields.get("status") != "ok":
        raise VivadoSessionError(f"Malformed Vivado thread budget record: {success_line}")
    try:
        requested = int(fields["requested"])
        actual = int(fields["actual"])
    except (KeyError, ValueError) as exc:
        raise VivadoSessionError(f"Malformed Vivado thread budget record: {success_line}") from exc
    if requested <= 0 or actual <= 0:
        raise VivadoSessionError(f"Invalid Vivado thread budget record: {success_line}")
    return VivadoThreadBudget(requested=requested, actual=actual)


def _candidate_physopt_report_paths(
    report_dir: Path,
    group_ids: Sequence[str],
) -> dict[str, object]:
    return {
        "report_dir": str(report_dir),
        "global_timing_before": str(report_dir / "global_timing_before.rpt"),
        "global_timing_after": str(report_dir / "global_timing_after.rpt"),
        "report_phys_opt": str(report_dir / "report_phys_opt.rpt"),
        "local_timing": {
            group_id: {
                "before": str(report_dir / f"{group_id}_timing_before.rpt"),
                "after": str(report_dir / f"{group_id}_timing_after.rpt"),
            }
            for group_id in group_ids
        },
    }


def _candidate_physopt_command(
    *,
    physopt_options: Sequence[str],
    path_group_names: Sequence[str],
) -> str:
    parts = ["phys_opt_design", *physopt_options]
    if path_group_names:
        parts.extend(["-path_groups", "{" + " ".join(path_group_names) + "}"])
    return " ".join(parts)


def _directive_physopt_command(directive: str) -> str:
    return f"phys_opt_design -directive {directive}"


def _validate_physopt_directive_name(directive: str) -> None:
    if not isinstance(directive, str) or not directive:
        raise ValueError("directive must be a non-empty string")
    if not directive.replace("_", "").isalnum():
        raise ValueError(f"Invalid physopt directive: {directive!r}")


def _validate_physopt_options(options: Sequence[str]) -> None:
    for option in options:
        if not isinstance(option, str) or not option.startswith("-"):
            raise ValueError(f"Invalid physopt option: {option!r}")
        if any(char.isspace() for char in option):
            raise ValueError(f"Invalid physopt option: {option!r}")
        if option in {"-path_groups"}:
            raise ValueError("physopt_options must not include -path_groups")
        if not option[1:].replace("_", "").isalnum():
            raise ValueError(f"Invalid physopt option: {option!r}")


def _validate_path_group_names(path_group_names: Sequence[str]) -> None:
    seen: set[str] = set()
    for name in path_group_names:
        if not isinstance(name, str) or not name:
            raise ValueError("path_group_names must contain non-empty strings")
        if any(char.isspace() for char in name):
            raise ValueError(f"Invalid path group name: {name!r}")
        if any(char in "{}[];$\\" for char in name):
            raise ValueError(f"Invalid path group name: {name!r}")
        if name in seen:
            raise ValueError(f"Duplicate path group name: {name!r}")
        seen.add(name)


def _generic_physopt_command_display_script(
    *,
    command_prefix: str,
    has_path_groups: bool,
) -> str:
    if "{" in command_prefix or "}" in command_prefix:
        raise ValueError(f"Cannot safely display physopt command: {command_prefix!r}")
    if has_path_groups:
        return (
            "set fpl26_candidate_physopt_command "
            f"[format {{{command_prefix} -path_groups {{%s}}}} "
            "[join $fpl26_candidate_physopt_path_groups { }]]"
        )
    return f"set fpl26_candidate_physopt_command {tcl_word(command_prefix)}"


def _candidate_physopt_options_script(
    *,
    physopt_options: Sequence[str],
    path_group_names_var: str,
) -> list[str]:
    option_words = " ".join(tcl_word(option) for option in physopt_options)
    if path_group_names_var:
        return [
            "set fpl26_physopt_options "
            f"[list {option_words} -path_groups ${path_group_names_var}]"
        ]
    return [f"set fpl26_physopt_options [list {option_words}]"]


def _temporary_clock_constraint_setup_lines(
    temporary_timing_constraint: Mapping[str, object] | None,
) -> list[str]:
    lines = ["fpl26_physopt_init_clock_constraint_state"]
    if temporary_timing_constraint is None:
        return lines
    clock_name = _required_constraint_string(
        temporary_timing_constraint,
        "clock_name",
    )
    requested_target = _required_constraint_float(
        temporary_timing_constraint,
        "requested_setup_wns_target_ns",
    )
    original_period = _required_constraint_float(
        temporary_timing_constraint,
        "original_period_ns",
    )
    original_wns = _required_constraint_float(
        temporary_timing_constraint,
        "original_setup_wns_ns",
    )
    temporary_period = _required_constraint_float(
        temporary_timing_constraint,
        "temporary_period_ns",
    )
    lines.extend(
        [
            "set ::fpl26_physopt_temp_constraint_requested true",
            f"set ::fpl26_physopt_temp_constraint_clock_name {tcl_word(clock_name)}",
            (
                "set ::fpl26_physopt_temp_constraint_requested_setup_wns_target_ns "
                f"{_tcl_float(requested_target)}"
            ),
            (
                "set ::fpl26_physopt_temp_constraint_original_period_ns "
                f"{_tcl_float(original_period)}"
            ),
            (
                "set ::fpl26_physopt_temp_constraint_original_setup_wns_ns "
                f"{_tcl_float(original_wns)}"
            ),
            (
                "set ::fpl26_physopt_temp_constraint_temporary_period_ns "
                f"{_tcl_float(temporary_period)}"
            ),
        ]
    )
    return lines


def _candidate_physopt_script(
    *,
    project_root: Path,
    preset_name: str,
    physopt_directive: str,
    physopt_mode: str,
    physopt_options: Sequence[str],
    path_group_names: Sequence[str],
    target_candidate_group_ids: Sequence[str],
    group_path_commands: Sequence[str],
    cleanup_group_path_commands: Sequence[str],
    temporary_timing_constraint: Mapping[str, object] | None,
    reports: Mapping[str, object],
) -> str:
    report_dir = Path(str(reports["report_dir"]))
    local_reports = reports.get("local_timing")
    if not isinstance(local_reports, Mapping):
        raise ValueError("local_timing report map is required")
    command_prefix = " ".join(("phys_opt_design", *physopt_options))
    create_lines: list[str] = []
    for group_id, command in zip(target_candidate_group_ids, group_path_commands, strict=True):
        _validate_tcl_snippet(command, field_name=f"{group_id}.group_path_command")
        create_lines.extend(
            [
                'if {$fpl26_candidate_physopt_status eq "ok"} {',
                f"  set fpl26_candidate_physopt_group_id {tcl_word(group_id)}",
                f"  if {{[catch {{{command}}} fpl26_candidate_physopt_message]}} {{",
                "    set fpl26_candidate_physopt_status error",
                "    set fpl26_candidate_physopt_step create_group_path",
                "    set fpl26_candidate_physopt_reason group_path_create_failed",
                "  } else {",
                "    lappend fpl26_candidate_physopt_created_groups "
                "$fpl26_candidate_physopt_group_id",
                "  }",
                "}",
            ]
        )
    cleanup_lines: list[str] = []
    for group_id, command in zip(target_candidate_group_ids, cleanup_group_path_commands, strict=True):
        _validate_tcl_snippet(command, field_name=f"{group_id}.cleanup_group_path_command")
        cleanup_lines.extend(
            [
                'if {$fpl26_candidate_physopt_status eq "ok"} {',
                f"  set fpl26_candidate_physopt_group_id {tcl_word(group_id)}",
                f"  if {{[catch {{{command}}} fpl26_candidate_physopt_message]}} {{",
                "    set fpl26_candidate_physopt_status error",
                "    set fpl26_candidate_physopt_step cleanup_group_path",
                "    set fpl26_candidate_physopt_reason group_path_cleanup_failed",
                "  }",
                "}",
            ]
        )
    before_local_lines: list[str] = []
    after_local_lines: list[str] = []
    for group_id, path_group_name in zip(
        target_candidate_group_ids,
        path_group_names if target_candidate_group_ids else (),
        strict=True,
    ):
        report_payload = local_reports.get(group_id)
        if not isinstance(report_payload, Mapping):
            raise ValueError(f"Missing local timing report paths for {group_id}")
        before_local_lines.append(
            "fpl26_candidate_physopt_emit_local_timing "
            f"{{before}} {tcl_word(group_id)} {tcl_word(path_group_name)} "
            f"{tcl_word(Path(str(report_payload['before'])))}"
        )
        after_local_lines.append(
            "fpl26_candidate_physopt_emit_local_timing "
            f"{{after}} {tcl_word(group_id)} {tcl_word(path_group_name)} "
            f"{tcl_word(Path(str(report_payload['after'])))}"
        )

    return "\n".join(
        [
            _TCL_STATUS_HELPERS,
            _TCL_TEMPORARY_CLOCK_CONSTRAINT_HELPERS,
            f"source {tcl_word(project_root / 'tcl' / 'feature_extraction.tcl')}",
            "",
            r"""
proc fpl26_candidate_physopt_resolve_path_group {group_id} {
    set matches [get_path_groups -quiet $group_id]
    set exact {}
    foreach path_group $matches {
        set path_group_name $path_group
        if {![catch {get_property NAME $path_group} object_name] && $object_name ne ""} {
            set path_group_name $object_name
        }
        if {$path_group_name eq $group_id} {
            lappend exact $path_group
        }
    }
    if {[llength $exact] != 1} {
        error [format "path group '%s' exact resolution count was %d" $group_id [llength $exact]]
    }
    return [lindex $exact 0]
}

proc fpl26_candidate_physopt_emit_global_timing {label report_file} {
    set summary_text [report_timing_summary -return_string -no_detailed_paths]
    set summary_values [fpl26_feature_parse_timing_summary_values $summary_text]
    set setup_wns_ns [fpl26_feature_summary_value $summary_values {wnsns} setup_wns_ns]
    set setup_tns_ns [fpl26_feature_summary_value $summary_values {tnsns} setup_tns_ns]
    if {[catch {report_timing_summary -no_detailed_paths -file $report_file} report_message]} {
        error [format "report_timing_summary file write failed: %s" $report_message]
    }
    fpl26_put_record FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING [list \
        schema_version 1 status ok label $label \
        setup_wns_ns [format %.6f $setup_wns_ns] \
        setup_tns_ns [format %.6f $setup_tns_ns] \
        report_file $report_file]
}

proc fpl26_candidate_physopt_emit_local_timing {label group_id path_group_name report_file} {
    set path_group [fpl26_candidate_physopt_resolve_path_group $path_group_name]
    set paths [get_timing_paths -setup -group $path_group -max_paths 1 -nworst 1]
    set path_count [llength $paths]
    if {$path_count < 1} {
        error [format "path group '%s' returned no setup paths" $path_group_name]
    }
    set worst_slack_ns {}
    foreach path $paths {
        set slack [get_property SLACK $path]
        if {![string is double -strict $slack]} {
            error [format "path group '%s' returned non-numeric slack" $group_id]
        }
        if {$worst_slack_ns eq "" || double($slack) < double($worst_slack_ns)} {
            set worst_slack_ns $slack
        }
    }
    if {[catch {report_timing -setup -group $path_group -max_paths 1 -nworst 1 -file $report_file} report_message]} {
        error [format "report_timing file write failed for %s: %s" $path_group_name $report_message]
    }
    fpl26_put_record FPL26_CANDIDATE_PHYSOPT_LOCAL_TIMING [list \
        schema_version 1 status ok label $label candidate_group_id $group_id \
        worst_slack_ns [format %.6f $worst_slack_ns] \
        path_count $path_count report_file $report_file]
}
""".strip(),
            f"file mkdir {tcl_word(report_dir)}",
            f"set fpl26_candidate_physopt_preset {tcl_word(preset_name)}",
            f"set fpl26_candidate_physopt_directive {tcl_word(physopt_directive)}",
            f"set fpl26_candidate_physopt_mode {tcl_word(physopt_mode)}",
            "set fpl26_candidate_physopt_status ok",
            "set fpl26_candidate_physopt_step complete",
            "set fpl26_candidate_physopt_reason {}",
            "set fpl26_candidate_physopt_message {}",
            "set fpl26_candidate_physopt_cleanup_succeeded false",
            "set fpl26_candidate_physopt_created_groups [list]",
            *_temporary_clock_constraint_setup_lines(temporary_timing_constraint),
            "if {[catch {",
            "  set fpl26_candidate_physopt_step global_timing_before",
            "  fpl26_candidate_physopt_emit_global_timing "
            f"{{before}} {tcl_word(Path(str(reports['global_timing_before'])))}",
            *create_lines,
            '  if {$fpl26_candidate_physopt_status ne "ok"} {',
            "    error $fpl26_candidate_physopt_message",
            "  }",
            "  set fpl26_candidate_physopt_step local_timing_before",
            *[f"  {line}" for line in before_local_lines],
            "  set fpl26_candidate_physopt_step apply_temporary_clock_constraint",
            "  fpl26_physopt_apply_temporary_clock_constraint",
            f"  set fpl26_candidate_physopt_group_ids {tcl_list_word(target_candidate_group_ids)}",
            f"  set fpl26_candidate_physopt_path_groups {tcl_list_word(path_group_names)}",
            "  " + _generic_physopt_command_display_script(
                command_prefix=command_prefix,
                has_path_groups=bool(path_group_names),
            ),
            *[
                f"  {line}"
                for line in _candidate_physopt_options_script(
                    physopt_options=physopt_options,
                    path_group_names_var=(
                        "fpl26_candidate_physopt_path_groups"
                        if path_group_names
                        else ""
                    ),
                )
            ],
            "  set fpl26_candidate_physopt_step phys_opt_design",
            "  if {[catch {phys_opt_design {*}$fpl26_physopt_options} "
            "fpl26_candidate_physopt_message]} {",
            "    set fpl26_candidate_physopt_reason physopt_command_failed",
            "    error $fpl26_candidate_physopt_message",
            "  }",
            "  set fpl26_candidate_physopt_step restore_temporary_clock_constraint",
            "  fpl26_physopt_restore_temporary_clock_constraint",
            "  set fpl26_candidate_physopt_step local_timing_after",
            *[f"  {line}" for line in after_local_lines],
            "  set fpl26_candidate_physopt_step global_timing_after",
            "  fpl26_candidate_physopt_emit_global_timing "
            f"{{after}} {tcl_word(Path(str(reports['global_timing_after'])))}",
            "  set fpl26_candidate_physopt_step report_phys_opt",
            "  if {[catch {report_phys_opt "
            f"-file {tcl_word(Path(str(reports['report_phys_opt'])))}"
            "} fpl26_candidate_physopt_message]} {",
            "    set fpl26_candidate_physopt_reason report_phys_opt_failed",
            "    error $fpl26_candidate_physopt_message",
            "  }",
            "  set fpl26_candidate_physopt_step cleanup_group_path",
            *[f"  {line}" for line in cleanup_lines],
            '  if {$fpl26_candidate_physopt_status ne "ok"} {',
            "    error $fpl26_candidate_physopt_message",
            "  }",
            "  set fpl26_candidate_physopt_cleanup_succeeded true",
            "} fpl26_candidate_physopt_caught]} {",
            "  if {[catch {fpl26_physopt_restore_temporary_clock_constraint} "
            "fpl26_candidate_physopt_restore_message]} {",
            "    set fpl26_candidate_physopt_reason temporary_clock_restore_failed",
            "    set fpl26_candidate_physopt_message "
            "$fpl26_candidate_physopt_restore_message",
            "  }",
            '  if {$fpl26_candidate_physopt_reason eq ""} {',
            "    set fpl26_candidate_physopt_reason $fpl26_candidate_physopt_step",
            "  }",
            '  if {$fpl26_candidate_physopt_message eq ""} {',
            "    set fpl26_candidate_physopt_message $fpl26_candidate_physopt_caught",
            "  }",
            "  fpl26_put_record FPL26_CANDIDATE_PHYSOPT_ERROR [list "
            "schema_version 1 status error preset $fpl26_candidate_physopt_preset "
            "physopt_directive $fpl26_candidate_physopt_directive "
            "physopt_mode $fpl26_candidate_physopt_mode "
            "step $fpl26_candidate_physopt_step "
            "reason $fpl26_candidate_physopt_reason "
            "message $fpl26_candidate_physopt_message "
            "{*}[fpl26_physopt_clock_constraint_fields]]",
            "  error $fpl26_candidate_physopt_message",
            "} else {",
            "  fpl26_put_record FPL26_CANDIDATE_PHYSOPT [list "
            "schema_version 1 status ok preset $fpl26_candidate_physopt_preset "
            "physopt_directive $fpl26_candidate_physopt_directive "
            "physopt_mode $fpl26_candidate_physopt_mode "
            "target_candidate_group_ids [join $fpl26_candidate_physopt_group_ids {|}] "
            "path_group_names [join $fpl26_candidate_physopt_path_groups {|}] "
            "physopt_command $fpl26_candidate_physopt_command "
            "cleanup_succeeded $fpl26_candidate_physopt_cleanup_succeeded "
            "{*}[fpl26_physopt_clock_constraint_fields]]",
            "}",
        ]
    )


def _validate_tcl_snippet(command: str, *, field_name: str) -> None:
    if "\r" in command or ";" in command:
        raise ValueError(f"{field_name} contains unsafe Tcl separators")
    if command.count("{") != command.count("}"):
        raise ValueError(f"{field_name} contains malformed Tcl braces")
    lowered = command.lower()
    forbidden = (
        "open_checkpoint",
        "close_design",
        "read_checkpoint",
        "write_checkpoint",
        "phys_opt_design",
        "route_design",
        "place_design",
        "launch_runs",
        "exec",
        "source",
        "file delete",
        "set_false_path",
        "set_multicycle_path",
        "set_clock_groups",
        "report_timing",
    )
    for token in forbidden:
        if re.search(rf"(^|[^A-Za-z0-9_]){re.escape(token)}([^A-Za-z0-9_]|$)", lowered):
            raise ValueError(f"{field_name} contains forbidden Tcl command {token!r}")
    if "group_path" in lowered and not (
        "group_path -name" in lowered or "group_path -default" in lowered
    ):
        raise ValueError(f"{field_name} contains unsupported group_path Tcl")


def _directive_physopt_script(
    *,
    project_root: Path,
    preset_name: str,
    directive: str,
    temporary_timing_constraint: Mapping[str, object] | None,
    reports: Mapping[str, object],
) -> str:
    report_dir = Path(str(reports["report_dir"]))
    command = _directive_physopt_command(directive)
    return "\n".join(
        [
            _TCL_STATUS_HELPERS,
            _TCL_TEMPORARY_CLOCK_CONSTRAINT_HELPERS,
            f"source {tcl_word(project_root / 'tcl' / 'feature_extraction.tcl')}",
            "",
            r"""
proc fpl26_candidate_physopt_emit_global_timing {label report_file} {
    set summary_text [report_timing_summary -return_string -no_detailed_paths]
    set summary_values [fpl26_feature_parse_timing_summary_values $summary_text]
    set setup_wns_ns [fpl26_feature_summary_value $summary_values {wnsns} setup_wns_ns]
    set setup_tns_ns [fpl26_feature_summary_value $summary_values {tnsns} setup_tns_ns]
    if {[catch {report_timing_summary -no_detailed_paths -file $report_file} report_message]} {
        error [format "report_timing_summary file write failed: %s" $report_message]
    }
    fpl26_put_record FPL26_CANDIDATE_PHYSOPT_GLOBAL_TIMING [list \
        schema_version 1 status ok label $label \
        setup_wns_ns [format %.6f $setup_wns_ns] \
        setup_tns_ns [format %.6f $setup_tns_ns] \
        report_file $report_file]
}
""".strip(),
            f"file mkdir {tcl_word(report_dir)}",
            f"set fpl26_candidate_physopt_preset {tcl_word(preset_name)}",
            f"set fpl26_candidate_physopt_directive {tcl_word(directive)}",
            "set fpl26_candidate_physopt_mode directive",
            "set fpl26_candidate_physopt_status ok",
            "set fpl26_candidate_physopt_step complete",
            "set fpl26_candidate_physopt_reason {}",
            "set fpl26_candidate_physopt_message {}",
            "set fpl26_candidate_physopt_cleanup_succeeded true",
            f"set fpl26_candidate_physopt_command {tcl_word(command)}",
            *_temporary_clock_constraint_setup_lines(temporary_timing_constraint),
            "if {[catch {",
            "  set fpl26_candidate_physopt_step global_timing_before",
            "  fpl26_candidate_physopt_emit_global_timing "
            f"{{before}} {tcl_word(Path(str(reports['global_timing_before'])))}",
            "  set fpl26_candidate_physopt_step apply_temporary_clock_constraint",
            "  fpl26_physopt_apply_temporary_clock_constraint",
            "  set fpl26_physopt_directive_options "
            f"[list -directive {tcl_word(directive)}]",
            "  set fpl26_candidate_physopt_step phys_opt_design",
            "  if {[catch {phys_opt_design {*}$fpl26_physopt_directive_options} "
            "fpl26_candidate_physopt_message]} {",
            "    set fpl26_candidate_physopt_reason physopt_command_failed",
            "    error $fpl26_candidate_physopt_message",
            "  }",
            "  set fpl26_candidate_physopt_step restore_temporary_clock_constraint",
            "  fpl26_physopt_restore_temporary_clock_constraint",
            "  set fpl26_candidate_physopt_step global_timing_after",
            "  fpl26_candidate_physopt_emit_global_timing "
            f"{{after}} {tcl_word(Path(str(reports['global_timing_after'])))}",
            "  set fpl26_candidate_physopt_step report_phys_opt",
            "  if {[catch {report_phys_opt "
            f"-file {tcl_word(Path(str(reports['report_phys_opt'])))}"
            "} fpl26_candidate_physopt_message]} {",
            "    set fpl26_candidate_physopt_reason report_phys_opt_failed",
            "    error $fpl26_candidate_physopt_message",
            "  }",
            "} fpl26_candidate_physopt_caught]} {",
            "  if {[catch {fpl26_physopt_restore_temporary_clock_constraint} "
            "fpl26_candidate_physopt_restore_message]} {",
            "    set fpl26_candidate_physopt_reason temporary_clock_restore_failed",
            "    set fpl26_candidate_physopt_message "
            "$fpl26_candidate_physopt_restore_message",
            "  }",
            '  if {$fpl26_candidate_physopt_reason eq ""} {',
            "    set fpl26_candidate_physopt_reason $fpl26_candidate_physopt_step",
            "  }",
            '  if {$fpl26_candidate_physopt_message eq ""} {',
            "    set fpl26_candidate_physopt_message $fpl26_candidate_physopt_caught",
            "  }",
            "  fpl26_put_record FPL26_CANDIDATE_PHYSOPT_ERROR [list "
            "schema_version 1 status error preset $fpl26_candidate_physopt_preset "
            "physopt_directive $fpl26_candidate_physopt_directive "
            "physopt_mode $fpl26_candidate_physopt_mode "
            "step $fpl26_candidate_physopt_step "
            "reason $fpl26_candidate_physopt_reason "
            "message $fpl26_candidate_physopt_message "
            "{*}[fpl26_physopt_clock_constraint_fields]]",
            "  error $fpl26_candidate_physopt_message",
            "} else {",
            "  fpl26_put_record FPL26_CANDIDATE_PHYSOPT [list "
            "schema_version 1 status ok preset $fpl26_candidate_physopt_preset "
            "physopt_directive $fpl26_candidate_physopt_directive "
            "physopt_mode $fpl26_candidate_physopt_mode "
            "target_candidate_group_ids {} "
            "path_group_names {} "
            "physopt_command $fpl26_candidate_physopt_command "
            "cleanup_succeeded $fpl26_candidate_physopt_cleanup_succeeded "
            "{*}[fpl26_physopt_clock_constraint_fields]]",
            "}",
        ]
    )


def _parse_candidate_physopt_local_timing(
    line: str,
) -> CandidateGroupPhysOptTiming:
    fields = _parse_status_fields(line)
    try:
        return CandidateGroupPhysOptTiming(
            label=_required_status_field(fields, "label"),
            candidate_group_id=_required_status_field(fields, "candidate_group_id"),
            worst_slack_ns=float(_required_status_field(fields, "worst_slack_ns")),
            path_count=int(_required_status_field(fields, "path_count")),
            report_file=Path(_required_status_field(fields, "report_file")).resolve(),
        )
    except ValueError as exc:
        raise VivadoSessionError(
            f"Malformed Vivado candidate-group local timing record: {line}"
        ) from exc


def _parse_candidate_physopt_global_timing(
    line: str,
) -> CandidateGroupPhysOptGlobalTiming:
    fields = _parse_status_fields(line)
    try:
        return CandidateGroupPhysOptGlobalTiming(
            label=_required_status_field(fields, "label"),
            setup_wns_ns=float(_required_status_field(fields, "setup_wns_ns")),
            setup_tns_ns=float(_required_status_field(fields, "setup_tns_ns")),
            report_file=Path(_required_status_field(fields, "report_file")).resolve(),
        )
    except ValueError as exc:
        raise VivadoSessionError(
            f"Malformed Vivado candidate-group global timing record: {line}"
        ) from exc


def _required_status_field(fields: Mapping[str, str], key: str) -> str:
    value = fields.get(key)
    if value is None or value == "":
        raise ValueError(f"missing status field: {key}")
    return value


def _json_ready(value: object) -> object:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_ready(item) for item in value]
    return value


def _candidate_physopt_timing_constraint(
    fields: Mapping[str, str],
) -> dict[str, object] | None:
    if fields.get("temporary_constraint_applied") != "true":
        return None
    result = {
        "applied": True,
        "restored": fields.get("temporary_constraint_restored") == "true",
        "clock_name": fields.get("temporary_constraint_clock_name"),
        "requested_setup_wns_target_ns": _optional_status_float(
            fields.get("temporary_constraint_requested_setup_wns_target_ns")
        ),
        "original_period_ns": _optional_status_float(
            fields.get("temporary_constraint_original_period_ns")
        ),
        "original_setup_wns_ns": _optional_status_float(
            fields.get("temporary_constraint_original_setup_wns_ns")
        ),
        "temporary_period_ns": _optional_status_float(
            fields.get("temporary_constraint_temporary_period_ns")
        ),
        "vivado_original_period_ns": _optional_status_float(
            fields.get("temporary_constraint_vivado_original_period_ns")
        ),
        "original_waveform_ns": _status_float_list(
            fields.get("temporary_constraint_original_waveform_ns")
        ),
        "temporary_waveform_ns": _status_float_list(
            fields.get("temporary_constraint_temporary_waveform_ns")
        ),
        "clock_source": fields.get("temporary_constraint_clock_source"),
        "generated_clock_rejected": (
            fields.get("temporary_constraint_generated_clock_rejected") == "true"
        ),
    }
    for source_key, output_key in (
        ("temporary_constraint_clock_kind", "clock_kind"),
        ("temporary_constraint_clock_target", "clock_target"),
        ("temporary_constraint_generated_master_clock", "generated_master_clock"),
        ("temporary_constraint_generated_restore_method", "generated_restore_method"),
        ("temporary_constraint_generated_restore_value", "generated_restore_value"),
    ):
        value = fields.get(source_key)
        if value:
            result[output_key] = value
    return result


def _optional_status_float(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _status_float_list(value: str | None) -> list[float]:
    if value is None or value == "":
        return []
    result: list[float] = []
    for item in value.split("|"):
        try:
            result.append(float(item))
        except ValueError:
            return []
    return result


def _parse_status_fields(line: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for token in line.split()[1:]:
        if "=" not in token:
            continue
        key, value = token.split("=", 1)
        fields[key] = _decode_status_value(value)
    return fields


def _decode_status_value(value: str) -> str:
    output: list[str] = []
    index = 0
    while index < len(value):
        if (
            value[index] == "%"
            and index + 2 < len(value)
            and all(char in "0123456789ABCDEFabcdef" for char in value[index + 1 : index + 3])
        ):
            output.append(chr(int(value[index + 1 : index + 3], 16)))
            index += 3
            continue
        output.append(value[index])
        index += 1
    return "".join(output)
