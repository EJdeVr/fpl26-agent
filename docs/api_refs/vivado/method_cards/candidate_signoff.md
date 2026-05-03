# Candidate signoff

## Purpose
Apply the final Vivado promotion gate to a candidate DCP.

## Project use
This is the last step before replacing the current best checkpoint.

## Relevant Vivado Tcl commands / options / properties
- `report_route_status -boolean_check <check_name>`
- `report_drc`
- `get_drc_violations`
- `report_timing_summary`
- `report_timing`
- `report_pulse_width`
- `write_checkpoint`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `candidate_dcp` | `path` | yes | verified | Reopen in clean Vivado state before signoff. |
| `contest_clock_name` | `string` | yes | verified | Original scoring clock/period must be restored. |
| `promoted_dcp_path` | `path` | yes | verified | Written only when all gates pass. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `decision` | `string` enum | project-derived | stable | `promote` or rejection reason. |
| `route_ok` | `bool` | verified | stable | From route legality gate. |
| `drc_count` | `int` | verified | object count | From `get_drc_violations`. |
| `hold_ok` | `bool` | partial | derived/report | Prefer object/query flow when installed syntax is confirmed. |
| `pulse_width_ok` | `bool` | verified | report-derived | Report parsing should remain narrow. |
| `contest_slack_ns` | `double` | verified | property | From contest-clock timing path. |
| `contest_fmax_mhz` | `double` | project-derived | derived | Use contest metric formula. |
| `promoted_checkpoint` | `file` | verified | file | From `write_checkpoint`. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `report_route_status` | `-boolean_check <check_name>` | `bool` | verified | `read_only` |
| `get_drc_violations` | none | DRC violation `object_collection` | verified | `read_only` |
| `report_timing_summary` | setup/hold report args | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `report_timing` | scoped timing args | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `report_pulse_width` | optional report args | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `write_checkpoint` | `<path>` | `file` | verified | `writes_files` |

## Input state
- Candidate DCP reopened in a clean Vivado session state
- Original contest clock restored

## Output
- Pass/fail decision
- Optional promoted DCP
- Rejection log

## Machine-readable parsing notes
- Persist one structured record containing route status, DRC count, hold status, pulse-width status, contest slack, contest Fmax, and final decision.

## Failure modes
- Candidate was not reopened from disk before signoff.
- Temporary constraints or clock tightening remain active.
- Report parse fails or returns inconclusive hold/pulse-width status.
- Checkpoint write fails after a passing decision.

## Caveats
- Reopening the candidate before signoff is safer than signing off a heavily mutated in-memory state.
- Generic design-wide QoR numbers are secondary to the contest-clock objective.

## Example Tcl pattern
```tcl
set placed_fully [report_route_status -boolean_check PLACED_FULLY]
set routed_fully [report_route_status -boolean_check ROUTED_FULLY]
set partially_routed [report_route_status -boolean_check PARTIALLY_ROUTED]
set route_errors [report_route_status -boolean_check ERRORS_IN_ROUTES]
set route_ok [expr {$placed_fully && $routed_fully && !$partially_routed && !$route_errors}]
set drc_count [llength [get_drc_violations]]
if {$drc_count == 0} {
    write_checkpoint promoted_best.dcp
}
```

## Sources
- AMD UG835: `report_route_status`, `report_drc`, `get_drc_violations`, `report_timing_summary`, `report_pulse_width`, `write_checkpoint`
