from __future__ import annotations

from dataclasses import dataclass

from fpl26_agent.metrics.contest_clock import parse_key_value_line, require_field
from fpl26_agent.metrics.hold_pulse import HoldPulseResult


FAST_GATE_PREFIX = "FPL26_FAST_GATE"
FAST_GATE_ERROR_PREFIX = "FPL26_FAST_GATE_ERROR"


@dataclass(frozen=True)
class FastGateResult:
    route_ok: bool
    hold_pulse: HoldPulseResult
    raw_line: str

    @property
    def hold_ok(self) -> bool:
        return self.hold_pulse.hold_ok

    @property
    def pulse_width_ok(self) -> bool:
        return self.hold_pulse.pulse_width_ok

    @property
    def ok(self) -> bool:
        return self.route_ok and self.hold_ok and self.pulse_width_ok


def parse_fast_gate_output(output: str) -> FastGateResult:
    for line in output.splitlines():
        if line.startswith(FAST_GATE_ERROR_PREFIX):
            fields = parse_key_value_line(line, FAST_GATE_ERROR_PREFIX)
            stage = fields.get("stage", "unknown")
            message = fields.get("message", "unknown")
            raise ValueError(
                "Fast gate infrastructure error: "
                f"stage={stage} message={message} raw_line={line!r}"
            )
        if line.startswith(FAST_GATE_PREFIX):
            fields = parse_key_value_line(line, FAST_GATE_PREFIX)
            return FastGateResult(
                route_ok=require_bool(fields, "route_ok"),
                hold_pulse=HoldPulseResult(
                    hold_ok=require_bool(fields, "hold_ok"),
                    pulse_width_ok=require_bool(fields, "pulse_width_ok"),
                    hold_wns_ns=optional_float(fields.get("hold_wns_ns")),
                    pulse_width_violations=optional_int(
                        fields.get("pulse_width_violations")
                    ),
                ),
                raw_line=line,
            )
    raise ValueError(f"Missing {FAST_GATE_PREFIX} line")


def require_bool(fields: dict[str, str], key: str) -> bool:
    value = require_field(fields, key).lower()
    if value in {"1", "true", "yes"}:
        return True
    if value in {"0", "false", "no"}:
        return False
    raise ValueError(f"Invalid boolean field {key!r}: {fields.get(key)!r}")


def optional_float(value: str | None) -> float | None:
    if value in {None, "", "NA", "nan"}:
        return None
    return float(value)


def optional_int(value: str | None) -> int | None:
    if value in {None, "", "NA"}:
        return None
    return int(value)
