# Clock tighten and restore

## Purpose
Temporarily tighten the contest clock to drive setup improvement, then restore the original scoring clock before signoff.

## Project use
This is the cleanest way to separate exploratory pressure from final scoring.

## Relevant Vivado Tcl commands / options / properties
- `get_clocks`
- `get_property PERIOD`
- `set_property PERIOD`
- `report_clocks`
- `report_clock_interaction`
- `report_clock_networks`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `contest_clock_name` | `string` | yes | verified | Resolve explicitly with `get_clocks`. |
| `temporary_period_ns` | `double` | yes | verified | Exploratory period to set on the contest clock. |
| `original_period_ns` | `double` | yes | verified | Must be captured before mutation and restored before signoff. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `restored_period_ns` | `double` | verified | property | Re-read `PERIOD` after restoration. |
| `restoration_ok` | `bool` | project-derived | stable | Compare restored and original periods. |
| `clock_reports` | `report_text` or `file` | verified | report | Diagnostics for clock interactions/networks. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `get_clocks` | `<clock_name>` | clock `object_collection` | verified | `read_only` |
| `get_property PERIOD` | clock `object` | `double` | verified | `read_only` |
| `set_property PERIOD` | `<double> <clock>` | property mutation | verified | `mutates_constraints` |
| `report_clocks` | optional args | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `report_clock_interaction` | optional args | `report_text` or `file` | verified | `read_only`/`writes_files` |
| `report_clock_networks` | optional args | `report_text` or `file` | verified | `read_only`/`writes_files` |

## Input state
- Open DCP
- Contest clock identified

## Output
- Temporarily modified clock constraint
- Restored original clock constraint before promotion

## Machine-readable parsing notes
- Always log both original and temporary periods.
- Store whether restoration succeeded before any signoff metrics were collected.

## Failure modes
- Clock object resolution is ambiguous.
- Original period is not restored before scoring or promotion.
- Layered XDC/property state makes the mutation hard to audit.

## Caveats
- Property mutation is practical but version-sensitive when clocks come from layered XDC sources.
- Tightening the clock can produce misleading intermediate metrics if the original period is not restored before promotion.

## Example Tcl pattern
```tcl
set clk [get_clocks clk_fpl26contest]
set orig_period [get_property PERIOD $clk]
set_property PERIOD 1.950 $clk
# run experiment
set_property PERIOD $orig_period $clk
```

## Sources
- AMD UG835: `get_clocks`, `report_clocks`, `report_clock_interaction`, `report_clock_networks`
- AMD UG903: clock constraint handling
- AMD UG912: `PERIOD`
