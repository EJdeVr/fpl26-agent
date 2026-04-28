# Pulse-width and hold gate

## Purpose
Catch min-delay and clock pulse issues after setup-oriented changes.

## Project use
Promotion should stop immediately if a candidate fails hold or pulse width, even if setup improves.

## Relevant Vivado Tcl commands / options / properties
- `report_timing_summary -hold`
- `report_timing -delay_type min`
- `report_pulse_width`
- `get_property SLACK` on min-delay paths is `partial` in this local reference set

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `open_design` | Vivado design state | yes | verified | Repaired or optimized candidate. |
| `contest_clock_name` | `string` | recommended | partial | Useful when installed syntax for scoped min-delay object queries is confirmed. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `hold_summary` | `report_text` or `file` | verified | report | From `report_timing_summary -hold`. |
| `min_delay_paths` | `report_text` or timing-path objects | partial | report/object | Object path extraction needs installed-version confirmation. |
| `pulse_width_report` | `report_text` or `file` | verified | report | Candidate must be clean before promotion. |
| `worst_hold_slack_ns` | `double` | partial | derived/report | Prefer object property when confirmed; otherwise narrow report parse. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `report_timing_summary` | `-hold` | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `report_timing` | `-delay_type min` | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `report_pulse_width` | optional report arguments | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `get_property SLACK` | min-delay timing-path object | `double` | partial | `read_only` |

## Input state
- Open repaired or optimized DCP

## Output
- Hold summary
- Detailed min-delay path information
- Pulse-width report

## Machine-readable parsing notes
- Prefer object-based min-delay queries when the exact installed syntax is confirmed.
- Until then, parse only narrow summary fields from `report_timing_summary -hold` and `report_pulse_width`.

## Failure modes
- Setup improvement introduces negative hold slack.
- Clock or route changes introduce pulse-width failures outside the edited region.
- Report text parse changes across Vivado versions.

## Caveats
- Clock-related changes can create pulse-width failures far from the edited data path.
- Hold regressions are a common side effect of route or physopt setup improvements.

## Example Tcl pattern
```tcl
report_timing_summary -hold
report_pulse_width
```

## Sources
- AMD UG835: `report_timing_summary`, `report_timing`, `report_pulse_width`
- AMD UG906: hold and pulse-width analysis guidance
