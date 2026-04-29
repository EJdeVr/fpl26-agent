from __future__ import annotations

from dataclasses import dataclass

from fpl26_agent.utils.timing_math import contest_fmax_mhz


CONTEST_CLOCK_PREFIX = "FPL26_CONTEST_CLOCK"


@dataclass(frozen=True)
class ContestClockMetrics:
    clock_name: str
    period_ns: float
    wns_ns: float
    fmax_mhz: float
    path_group: str | None = None


def parse_contest_clock_output(output: str) -> ContestClockMetrics:
    for line in output.splitlines():
        if line.startswith(CONTEST_CLOCK_PREFIX):
            fields = parse_key_value_line(line, CONTEST_CLOCK_PREFIX)
            clock_name = require_field(fields, "clock_name")
            period_ns = require_float(fields, "period_ns")
            wns_ns = require_float(fields, "wns_ns")
            fmax_mhz = require_float(fields, "fmax_mhz")
            expected_fmax = contest_fmax_mhz(period_ns, wns_ns)
            if abs(fmax_mhz - expected_fmax) > 0.001:
                raise ValueError(
                    "Contest-clock Fmax mismatch: "
                    f"reported={fmax_mhz} expected={expected_fmax}"
                )
            return ContestClockMetrics(
                clock_name=clock_name,
                period_ns=period_ns,
                wns_ns=wns_ns,
                fmax_mhz=fmax_mhz,
                path_group=fields.get("path_group") or None,
            )
    raise ValueError(f"Missing {CONTEST_CLOCK_PREFIX} line")


def parse_key_value_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise ValueError(f"Expected prefix {prefix!r}: {line!r}")
    fields: dict[str, str] = {}
    for part in parts[1:]:
        if "=" not in part:
            raise ValueError(f"Malformed key=value token {part!r} in {line!r}")
        key, value = part.split("=", 1)
        if not key:
            raise ValueError(f"Empty key in {line!r}")
        fields[key] = value
    return fields


def require_field(fields: dict[str, str], key: str) -> str:
    value = fields.get(key)
    if value is None or value == "":
        raise ValueError(f"Missing required field: {key}")
    return value


def require_float(fields: dict[str, str], key: str) -> float:
    try:
        return float(require_field(fields, key))
    except ValueError as exc:
        raise ValueError(f"Invalid float field {key!r}: {fields.get(key)!r}") from exc
