# Route legality gate

## Purpose
Reject candidates that are not fully routed, have route errors, or trip obvious DRC failures.

## Project use
This is the first fast pass/fail gate after local routing repair or post-route optimization.

## Relevant Vivado Tcl commands / options / properties
- `report_route_status -boolean_check <check_name>`
- `report_route_status -of_objects [get_nets ...]`
- `report_drc`
- `get_drc_violations`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `open_design` | Vivado design state | yes | verified | Candidate should already be repaired as far as practical. |
| `nets` | `object_collection` | no | verified | Use only for targeted debug; promotion should check whole design. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `route_ok` | `bool` | verified | stable | Derived from explicit `PLACED_FULLY`, `ROUTED_FULLY`, `PARTIALLY_ROUTED`, and `ERRORS_IN_ROUTES` boolean checks. |
| `drc_count` | `int` | verified | object count | `llength [get_drc_violations]`. |
| `drc_violations` | `object_collection` | verified | object | Optional details for rejection logs. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `report_route_status` | `-boolean_check <check_name>` | `bool` | verified | `read_only` |
| `report_route_status` | `-of_objects <nets>` | `report_text` | verified | `read_only` |
| `get_drc_violations` | none | DRC violation `object_collection` | verified | `read_only` |
| `report_drc` | optional report arguments | `report_text` or `file` | verified | `read_only`/`writes_files` |

## Input state
- Open implemented or partially repaired DCP

## Output
- Route-status pass/fail summary
- DRC violation count or objects

## Machine-readable parsing notes
- Prefer explicit `report_route_status -boolean_check <check_name>` calls over free-form text.
- Persist the raw `get_drc_violations` count and optional rule names for rejection logs.

## Failure modes
- Targeted net check passes but whole-design route status fails.
- DRC objects exist even when route status is clean.
- Text report formatting changes across Vivado versions.

## Caveats
- Passing route-status and DRC does not imply hold-clean or pulse-width-clean.
- Targeted net checks are useful for debugging, but promotion should use whole-design checks.

## Example Tcl pattern
```tcl
set placed_fully [report_route_status -boolean_check PLACED_FULLY]
set routed_fully [report_route_status -boolean_check ROUTED_FULLY]
set partially_routed [report_route_status -boolean_check PARTIALLY_ROUTED]
set route_errors [report_route_status -boolean_check ERRORS_IN_ROUTES]
set route_ok [expr {$placed_fully && $routed_fully && !$partially_routed && !$route_errors}]
set drc_count [llength [get_drc_violations]]
```

## Sources
- AMD UG835: `report_route_status`, `report_drc`, `get_drc_violations`
