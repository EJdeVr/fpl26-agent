from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping


PHYSOPT_REPORT_SUMMARY_KEY = "physopt_report_summary"

_SUMMARY_ACTION_RE = re.compile(r"([A-Za-z][A-Za-z /_-]*?)\s*:\s*(\d+)")
_TABLE_COUNT_RE = re.compile(
    r"\|\s*(Number of [A-Za-z /_-]+?)\s*:\s*\|\s*(\d+)\s*\|"
)
_HOLD_FIX_TOTAL_RE = re.compile(
    r"\|\s*Total\s*\|\s*[-+]?\d+(?:\.\d+)?\s*\|\s*[-+]?\d+(?:\.\d+)?\s*\|"
    r"\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|"
)
_WNS_CHANGE_RE = re.compile(r"\|\s*\d+\s*\|.*?\|\s*[-+]?\d+(?:\.\d+)?ns\s*\|\s*([-+]?\d+(?:\.\d+)?)ns\s*\|")

_COUNT_KEY_ALIASES = {
    "nets optimized": "nets_optimized",
    "number of nets optimized": "nets_optimized",
    "new cells": "new_cells",
    "number of new cells created": "new_cells",
    "number of cells created": "new_cells",
    "cells created": "new_cells",
    "number of cells replaced": "cells_replaced",
    "cells replaced": "cells_replaced",
    "number of pins swapped": "pins_swapped",
    "pins swapped": "pins_swapped",
    "number of cells removed": "cells_removed",
    "cells removed": "cells_removed",
    "added luts": "added_luts",
    "added ffs": "added_ffs",
    "optimized nets": "nets_optimized",
}

_MUTATING_COUNT_KEYS = {
    "nets_optimized",
    "new_cells",
    "cells_replaced",
    "pins_swapped",
    "cells_removed",
    "added_luts",
    "added_ffs",
}


def summarize_physopt_report(report_path: str | Path | None) -> dict[str, Any]:
    """Return a compact mutation summary for a Vivado report_phys_opt file.

    Vivado's report is the closest available source of truth for whether
    phys_opt_design actually performed physical optimizations. If the parser
    cannot find action counters, ``did_mutate`` is left as ``None`` so callers
    can stay conservative and treat the action as possibly mutated.
    """

    if report_path is None:
        return _summary(
            report_file=None,
            available=False,
            parse_status="missing_report_path",
            counts={},
            summary_action_lines=[],
            reported_wns_change_ns=None,
        )
    path = Path(report_path)
    if not path.is_file():
        return _summary(
            report_file=str(path),
            available=False,
            parse_status="report_file_missing",
            counts={},
            summary_action_lines=[],
            reported_wns_change_ns=None,
        )
    text = path.read_text(encoding="utf-8", errors="replace")
    summary_counts: dict[str, int] = {}
    detailed_counts: dict[str, int] = {}
    summary_action_lines: list[str] = []
    reported_wns_change_ns: float | None = None
    for raw_line in text.splitlines():
        line = " ".join(raw_line.strip().split())
        if not line.startswith("|"):
            continue
        wns_match = _WNS_CHANGE_RE.search(line)
        if wns_match is not None and reported_wns_change_ns is None:
            reported_wns_change_ns = _float_or_none(wns_match.group(1))
        if "Summary of Actions" in line:
            continue
        action_text = _summary_action_text(line)
        if action_text:
            action_counts = _SUMMARY_ACTION_RE.findall(action_text)
            if action_counts:
                summary_action_lines.append(action_text)
            for label, value in action_counts:
                _add_count(summary_counts, label, int(value))
        table_match = _TABLE_COUNT_RE.search(line)
        if table_match is not None:
            _add_count(detailed_counts, table_match.group(1), int(table_match.group(2)))
        hold_total_match = _HOLD_FIX_TOTAL_RE.search(line)
        if hold_total_match is not None:
            _add_count(detailed_counts, "Added LUTs", int(hold_total_match.group(1)))
            _add_count(detailed_counts, "Added FFs", int(hold_total_match.group(2)))
            _add_count(detailed_counts, "Optimized Nets", int(hold_total_match.group(3)))
    counts = summary_counts if summary_counts else detailed_counts
    return _summary(
        report_file=str(path),
        available=True,
        parse_status="ok" if counts else "no_action_counts_found",
        counts=counts,
        summary_action_lines=summary_action_lines,
        reported_wns_change_ns=reported_wns_change_ns,
    )


def physopt_report_did_mutate(summary: Mapping[str, Any] | None) -> bool | None:
    if not isinstance(summary, Mapping):
        return None
    value = summary.get("did_mutate")
    return value if isinstance(value, bool) else None


def _summary(
    *,
    report_file: str | None,
    available: bool,
    parse_status: str,
    counts: Mapping[str, int],
    summary_action_lines: list[str],
    reported_wns_change_ns: float | None,
) -> dict[str, Any]:
    action_counts = {key: int(value) for key, value in sorted(counts.items())}
    mutating_counts = {
        key: value
        for key, value in action_counts.items()
        if key in _MUTATING_COUNT_KEYS or key.startswith("other_")
    }
    total = sum(mutating_counts.values())
    did_mutate = None if not action_counts else total > 0
    result: dict[str, Any] = {
        "available": available,
        "parse_status": parse_status,
        "did_mutate": did_mutate,
        "total_reported_actions": total if action_counts else None,
        "action_counts": action_counts,
        "report_file": report_file,
    }
    if summary_action_lines:
        result["summary_action_lines"] = summary_action_lines[:8]
    if reported_wns_change_ns is not None:
        result["reported_wns_change_ns"] = reported_wns_change_ns
    return result


def _summary_action_text(line: str) -> str | None:
    parts = [part.strip() for part in line.strip("|").split("|")]
    if len(parts) < 6:
        return None
    text = parts[-1].strip()
    if ":" not in text:
        return None
    return text or None


def _add_count(counts: dict[str, int], label: str, value: int) -> None:
    key = _count_key(label)
    if key is None:
        return
    counts[key] = counts.get(key, 0) + int(value)


def _count_key(label: str) -> str | None:
    normalized = " ".join(label.lower().replace("_", " ").split())
    if normalized in _COUNT_KEY_ALIASES:
        return _COUNT_KEY_ALIASES[normalized]
    sanitized = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")
    return f"other_{sanitized}" if sanitized else None


def _float_or_none(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None
