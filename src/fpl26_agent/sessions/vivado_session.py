from __future__ import annotations

import queue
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
        command_timeout_sec: int = 300,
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

    def run_physopt_preset(
        self,
        *,
        preset_name: str,
        physopt_mode: str,
        path_group: str,
        timeout_sec: int | float,
    ) -> TclRunResult:
        script = "\n".join(
            [
                f"source {tcl_word(self.project_root / 'tcl' / 'physopt_presets.tcl')}",
                (
                    "fpl26_physopt_preset "
                    f"{tcl_word(preset_name)} "
                    f"{tcl_word(physopt_mode)} "
                    f"{tcl_word(path_group)}"
                ),
            ]
        )
        result = self.run_tcl(
            script,
            timeout_sec=timeout_sec,
            operation="physopt_preset",
        )
        output_lines = result.stdout.splitlines()
        error_line = next(
            (line for line in output_lines if line.startswith("FPL26_PHYSOPT_PRESET_ERROR")),
            None,
        )
        if error_line is not None:
            raise VivadoSessionError(f"Vivado physopt preset failed: {error_line}")
        success = any(
            line.startswith("FPL26_PHYSOPT_PRESET schema_version=1 status=ok ")
            for line in output_lines
        )
        if not success:
            raise VivadoSessionError("Vivado physopt preset did not emit a success record")
        return result

    def run_route_repair(
        self,
        *,
        repair_mode: str,
        net_names: Sequence[str] = (),
        pin_names: Sequence[str] = (),
        timeout_sec: int | float,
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
        timeout_sec: int | float,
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
        output = self._read_until_marker(
            marker,
            timeout_sec or self.command_timeout_sec,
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

    def _drain_stdout(self, stdout) -> None:
        for line in stdout:
            stripped = line.rstrip("\r\n")
            self._stdout_tail.append(stripped)
            self._stdout_queue.put(stripped)

    def _read_until_marker(
        self,
        marker: str,
        timeout_sec: int | float,
        *,
        operation: str,
        script_sha256: str,
        started: float,
    ) -> str:
        deadline = time.monotonic() + float(timeout_sec)
        lines: list[str] = []
        while True:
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
            try:
                line = self._stdout_queue.get(timeout=min(remaining, 0.25))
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


def tcl_word(value: str | Path) -> str:
    text = str(value)
    if isinstance(value, Path):
        text = value.resolve().as_posix()
    if "{" in text or "}" in text or "\n" in text or "\r" in text:
        raise ValueError(f"Cannot safely quote Tcl word: {text!r}")
    return "{" + text + "}"


def tcl_list_word(values: Sequence[str | Path]) -> str:
    return "[list " + " ".join(tcl_word(value) for value in values) + "]"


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


def _parse_status_fields(line: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for token in line.split()[1:]:
        if "=" not in token:
            continue
        key, value = token.split("=", 1)
        fields[key] = value
    return fields
