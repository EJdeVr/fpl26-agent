from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_word


VIVADO_CONGESTION_SOURCE = "report_design_analysis -congestion"
VIVADO_CONGESTION_DEFINITION = (
    "Vivado-reported congestion area; level is tool-reported square side length, "
    "not low/medium/high."
)
CONGESTION_RECORD_PREFIX = "FPL26_FEATURE_CONGESTION_REPORT"
CONGESTION_ERROR_PREFIX = "FPL26_FEATURE_CONGESTION_REPORT_ERROR"
CONGESTION_REPORT_BEGIN = "FPL26_FEATURE_CONGESTION_REPORT_BEGIN"
CONGESTION_REPORT_END = "FPL26_FEATURE_CONGESTION_REPORT_END"
VIVADO_CONGESTION_MAX_AREAS_DEFAULT = 50

_TILE_XY_RE = re.compile(r"\b[A-Za-z0-9_]*_?X(-?\d+)Y(-?\d+)\b")
_LEVEL_RE = re.compile(r"\b(?:congestion\s+level|level)\s*[:=]?\s*(\d+)\b", re.IGNORECASE)
_PERCENT_RE = re.compile(r"([-+]?(?:\d+(?:\.\d*)?|\.\d+))\s*%")
_DIRECTION_RE = re.compile(r"\b(N|S|E|W|NORTH|SOUTH|EAST|WEST)\b", re.IGNORECASE)


class VivadoCongestionError(RuntimeError):
    """Raised when a Vivado congestion report has malformed machine output."""


def collect_vivado_congestion(
    vivado_session: VivadoSession,
    *,
    raw_report_path: Path | None = None,
    max_areas: int = VIVADO_CONGESTION_MAX_AREAS_DEFAULT,
) -> dict[str, Any]:
    """Collect and narrowly parse Vivado's whole-design congestion report.

    Vivado congestion is advisory text output in some installed versions, so the
    parser only returns collected evidence when it can identify the required
    source fields. Otherwise the snapshot gets an explicit not-collected reason.
    """

    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    script = "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            "fpl26_collect_vivado_congestion_report",
        ]
    )
    try:
        output = vivado_session.run_tcl(
            script,
            operation="collect_vivado_congestion_report",
        ).stdout
    except Exception as exc:  # Vivado report failure is recorded, not hidden as zero areas.
        _write_raw_report(raw_report_path, f"Vivado congestion report failed:\n{exc}\n")
        return _not_collected("report_failed")

    records, error_records, raw_report = _extract_report(output)
    if raw_report_path is not None:
        _write_raw_report(raw_report_path, raw_report)
    if error_records:
        return _not_collected(error_records[0].get("reason", "report_failed"))
    if not records:
        return _not_collected("report_failed")
    if not raw_report.strip():
        return _not_collected("unsupported_report_format")
    try:
        return parse_vivado_congestion_report(raw_report, max_areas=max_areas)
    except VivadoCongestionError:
        return _not_collected("unsupported_report_format")


def parse_vivado_congestion_report(
    report_text: str,
    *,
    max_areas: int = VIVADO_CONGESTION_MAX_AREAS_DEFAULT,
) -> dict[str, Any]:
    if not isinstance(max_areas, int) or isinstance(max_areas, bool) or max_areas < 1:
        raise VivadoCongestionError("max_areas must be a positive integer")
    areas = _parse_pipe_tables(report_text)
    if not areas:
        areas = _parse_labeled_lines(report_text)
    if not areas:
        if _report_confidently_empty(report_text):
            result: dict[str, Any] = {
                "source": VIVADO_CONGESTION_SOURCE,
                "collected": True,
                "definition": VIVADO_CONGESTION_DEFINITION,
                "num_reported_congestion_areas": 0,
                "max_congestion_level": 0,
                "area_emit_limit": max_areas,
                "reported_area_count_total": 0,
                "areas_omitted_by_limit_count": 0,
                "areas": [],
            }
            stage = _stage_from_report(report_text)
            if stage:
                result["stage"] = stage
            return result
        raise VivadoCongestionError("No supported Vivado congestion table was parsed")

    areas.sort(
        key=lambda area: (
            -int(area["level"]),
            int(area["bbox_tiles"]["xmin"]),
            int(area["bbox_tiles"]["ymin"]),
            str(area["direction"]),
        )
    )
    emitted_areas = []
    for index, area in enumerate(areas[:max_areas]):
        emitted = dict(area)
        emitted["area_id"] = f"vivado_cong_{index}"
        emitted_areas.append(emitted)
    result: dict[str, Any] = {
        "source": VIVADO_CONGESTION_SOURCE,
        "collected": True,
        "definition": VIVADO_CONGESTION_DEFINITION,
        "num_reported_congestion_areas": len(emitted_areas),
        "reported_area_count_total": len(areas),
        "area_emit_limit": max_areas,
        "areas_omitted_by_limit_count": max(0, len(areas) - len(emitted_areas)),
        "area_limited": len(areas) > len(emitted_areas),
        "max_congestion_level": max(int(area["level"]) for area in emitted_areas),
        "areas": emitted_areas,
    }
    stage = _stage_from_report(report_text)
    if stage:
        result["stage"] = stage
    _validate_summary(result)
    return result


def _parse_pipe_tables(report_text: str) -> list[dict[str, Any]]:
    areas: list[dict[str, Any]] = []
    headers: list[str] | None = None
    for line in report_text.splitlines():
        if "|" not in line:
            continue
        cells = [cell.strip() for cell in line.split("|") if cell.strip()]
        if not cells:
            continue
        normalized = [_normalize_header(cell) for cell in cells]
        if any("direction" in cell for cell in normalized) and any(
            "level" in cell for cell in normalized
        ):
            headers = normalized
            continue
        if headers is None or len(cells) < min(3, len(headers)):
            continue
        row = {headers[index]: cells[index] for index in range(min(len(headers), len(cells)))}
        area = _area_from_row(row, line)
        if area is not None:
            areas.append(area)
    return _dedupe_areas(areas)


def _parse_labeled_lines(report_text: str) -> list[dict[str, Any]]:
    areas: list[dict[str, Any]] = []
    for line in report_text.splitlines():
        if "congestion" not in line.lower() and "level" not in line.lower():
            continue
        level_match = _LEVEL_RE.search(line)
        if level_match is None:
            continue
        direction_match = _DIRECTION_RE.search(line)
        if direction_match is None:
            continue
        bbox = _bbox_from_text(line)
        if bbox is None:
            continue
        area = {
            "level": int(level_match.group(1)),
            "direction": _normalize_direction(direction_match.group(1)),
            "bbox_tiles": bbox,
        }
        utilization = _percent_from_text(line)
        if utilization is not None:
            area["routing_utilization_percent"] = utilization
        areas.append(area)
    return _dedupe_areas(areas)


def _area_from_row(row: Mapping[str, str], line: str) -> dict[str, Any] | None:
    level = _int_from_header(row, ("congestionlevel", "level"))
    direction = _string_from_header(row, ("direction", "dir"))
    bbox = _bbox_from_text(" ".join(row.values())) or _bbox_from_text(line)
    if level is None or level <= 0 or direction is None or bbox is None:
        return None
    area: dict[str, Any] = {
        "level": level,
        "direction": _normalize_direction(direction),
        "bbox_tiles": bbox,
    }
    utilization = _float_from_header(row, ("routingutilization", "utilization", "usage"))
    if utilization is None:
        utilization = _percent_from_text(line)
    if utilization is not None:
        area["routing_utilization_percent"] = utilization
    return area


def _bbox_from_text(text: str) -> dict[str, int] | None:
    matches = [(int(x), int(y)) for x, y in _TILE_XY_RE.findall(text)]
    if not matches:
        return None
    xs = [item[0] for item in matches]
    ys = [item[1] for item in matches]
    return {
        "xmin": min(xs),
        "xmax": max(xs),
        "ymin": min(ys),
        "ymax": max(ys),
    }


def _percent_from_text(text: str) -> float | None:
    match = _PERCENT_RE.search(text)
    if match is None:
        return None
    value = float(match.group(1))
    return value if math.isfinite(value) else None


def _int_from_header(row: Mapping[str, str], keys: Sequence[str]) -> int | None:
    for key in keys:
        value = row.get(key)
        if value is None:
            continue
        match = re.search(r"\d+", value)
        if match is not None:
            return int(match.group(0))
    return None


def _float_from_header(row: Mapping[str, str], keys: Sequence[str]) -> float | None:
    for key in keys:
        value = row.get(key)
        if value is None:
            continue
        match = re.search(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", value)
        if match is not None:
            parsed = float(match.group(0))
            return parsed if math.isfinite(parsed) else None
    return None


def _string_from_header(row: Mapping[str, str], keys: Sequence[str]) -> str | None:
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _dedupe_areas(areas: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for area in areas:
        bbox = area.get("bbox_tiles")
        if not isinstance(bbox, Mapping):
            continue
        key = (
            area.get("level"),
            area.get("direction"),
            bbox.get("xmin"),
            bbox.get("xmax"),
            bbox.get("ymin"),
            bbox.get("ymax"),
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(dict(area))
    return result


def _extract_report(output: str) -> tuple[list[dict[str, str]], list[dict[str, str]], str]:
    records: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    raw_lines: list[str] = []
    in_report = False
    for line in output.splitlines():
        if line.startswith(CONGESTION_ERROR_PREFIX + " "):
            errors.append(_parse_status_line(line, CONGESTION_ERROR_PREFIX))
            continue
        if line.startswith(CONGESTION_RECORD_PREFIX + " "):
            records.append(_parse_status_line(line, CONGESTION_RECORD_PREFIX))
            continue
        if line.strip() == CONGESTION_REPORT_BEGIN:
            in_report = True
            continue
        if line.strip() == CONGESTION_REPORT_END:
            in_report = False
            continue
        if in_report:
            raw_lines.append(line)
    return records, errors, "\n".join(raw_lines).strip() + ("\n" if raw_lines else "")


def _parse_status_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise VivadoCongestionError(f"Expected {prefix!r} line: {line!r}")
    fields: dict[str, str] = {}
    for part in parts[1:]:
        key, separator, value = part.partition("=")
        if not separator or not key:
            raise VivadoCongestionError(f"Malformed status field: {part!r}")
        fields[key] = _decode_status_value(value)
    return fields


def _decode_status_value(value: str) -> str:
    result: list[str] = []
    index = 0
    while index < len(value):
        if (
            value[index] == "%"
            and index + 2 < len(value)
            and all(ch in "0123456789ABCDEFabcdef" for ch in value[index + 1 : index + 3])
        ):
            result.append(chr(int(value[index + 1 : index + 3], 16)))
            index += 3
            continue
        result.append(value[index])
        index += 1
    return "".join(result)


def _normalize_header(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _normalize_direction(value: str) -> str:
    normalized = value.strip().upper()
    aliases = {
        "NORTH": "N",
        "SOUTH": "S",
        "EAST": "E",
        "WEST": "W",
    }
    return aliases.get(normalized, normalized)


def _stage_from_report(report_text: str) -> str | None:
    text = report_text.lower()
    if "placer final level congestion reporting" in text:
        return "placer_final_level_congestion_reporting"
    if "initial estimated router congestion" in text:
        return "initial_estimated_router_congestion"
    if "estimated router congestion" in text:
        return "estimated_router_congestion"
    if "routing congestion" in text:
        return "routing_congestion"
    return None


def _report_confidently_empty(report_text: str) -> bool:
    lowered = report_text.lower()
    return (
        "no congestion" in lowered
        or "no congested" in lowered
        or "0 congested" in lowered
    )


def _not_collected(reason: str) -> dict[str, Any]:
    return {
        "source": VIVADO_CONGESTION_SOURCE,
        "collected": False,
        "reason": reason,
    }


def _write_raw_report(path: Path | None, text: str) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _validate_summary(summary: Mapping[str, Any]) -> None:
    if summary.get("source") != VIVADO_CONGESTION_SOURCE:
        raise VivadoCongestionError("Vivado congestion source mismatch")
    if summary.get("collected") is not True:
        raise VivadoCongestionError("Vivado congestion summary was not collected")
    areas = summary.get("areas")
    if not isinstance(areas, Sequence) or isinstance(areas, (str, bytes, bytearray)):
        raise VivadoCongestionError("Vivado congestion areas must be a list")
    for index, area in enumerate(areas):
        if not isinstance(area, Mapping):
            raise VivadoCongestionError(f"Vivado congestion area {index} must be an object")
        if not isinstance(area.get("area_id"), str) or not area["area_id"]:
            raise VivadoCongestionError(f"Vivado congestion area {index} has no id")
        level = area.get("level")
        if not isinstance(level, int) or isinstance(level, bool) or level <= 0:
            raise VivadoCongestionError(f"Vivado congestion area {index} has invalid level")
        bbox = area.get("bbox_tiles")
        if not isinstance(bbox, Mapping):
            raise VivadoCongestionError(f"Vivado congestion area {index} has no bbox")
        for key in ("xmin", "xmax", "ymin", "ymax"):
            value = bbox.get(key)
            if not isinstance(value, int) or isinstance(value, bool):
                raise VivadoCongestionError(
                    f"Vivado congestion area {index} bbox {key} must be integer"
                )
        if int(bbox["xmax"]) < int(bbox["xmin"]) or int(bbox["ymax"]) < int(bbox["ymin"]):
            raise VivadoCongestionError(f"Vivado congestion area {index} bbox inverted")
