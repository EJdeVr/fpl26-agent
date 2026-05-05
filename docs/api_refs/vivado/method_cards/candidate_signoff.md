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
| `candidate_dcp` | `path` | yes | verified | Default path-based signoff reopens this DCP in a clean Vivado state. P5.5+ may skip the reopen only when lifecycle state proves the current Vivado design is the saved candidate for this path. |
| `lifecycle_current_candidate_proof` | `state evidence` | no | project-derived | Required for loaded-current signoff. If proof is missing, stale, or incomplete, fall back to reopening `candidate_dcp`. |
| `contest_clock_name` | `string` | yes | verified | Original scoring clock/period must be restored. |
| `promoted_dcp_path` | `path` | yes | verified | Durable best path written only by the project checkpoint owner after all gates pass. |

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
| `promoted_checkpoint` | `file` | verified | file | From `CheckpointLifecycle.promote_saved_candidate(...)` or `CheckpointManager.promote(...)`; candidate archival may have used `write_checkpoint` earlier. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `report_route_status` | `-boolean_check <check_name>` | `bool` | verified | `read_only` |
| `get_drc_violations` | none | DRC violation `object_collection` | verified | `read_only` |
| `report_timing_summary` | setup/hold report args | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `report_timing` | scoped timing args | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `report_pulse_width` | optional report args | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `write_checkpoint` | `<path>` | `file` | verified | `writes_files`; use for candidate archival/save operations, not direct official-output promotion in P5.5 |

## Input state
- Path-based default: candidate DCP reopened in a clean Vivado session state.
- P5.5+ lifecycle exception: current Vivado design may already be the saved candidate and can be signed off without reopening only when the lifecycle coordinator proves the candidate ID, saved candidate path, checkpoint identity, and engine role.
- Original contest clock restored.

## Output
- Pass/fail decision
- Optional promoted DCP written by the checkpoint lifecycle/manager promotion primitive
- Rejection log

## Machine-readable parsing notes
- Persist one structured record containing route status, DRC count, hold status, pulse-width status, contest slack, contest Fmax, and final decision.

## Failure modes
- Candidate was not reopened from disk before path-based signoff.
- Loaded-current signoff was attempted without lifecycle proof that the current design is the saved candidate.
- Temporary constraints or clock tightening remain active.
- Report parse fails or returns inconclusive hold/pulse-width status.
- Checkpoint promotion/copy/reload fails after a passing decision.

## Caveats
- Reopening the candidate before signoff is the safe default.
- Loaded-current signoff is a P5.5+ optimization, not a general shortcut. If there is any doubt about current in-memory state, reopen the candidate DCP and use the path-based flow.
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
    # Return a passing decision to the Python gate. The project checkpoint
    # lifecycle/manager owns durable-best promotion after all gates pass.
    set decision promote
}
```

## Sources
- AMD UG835: `report_route_status`, `report_drc`, `get_drc_violations`, `report_timing_summary`, `report_pulse_width`, `write_checkpoint`
