# Contest-clock Fmax

## Purpose
Measure contest-clock period and slack, then derive the contest-specific Fmax metric.

## Project use
This is the scoring-facing metric for candidate ranking and promotion. It should replace generic overall WNS in automation.

## Relevant Vivado Tcl commands / options / properties
- `get_clocks`
- `get_property PERIOD`
- `get_timing_paths`
- `get_property SLACK`
- `get_property DATAPATH_DELAY`
- `get_property REQUIREMENT`
- `get_property GROUP`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `contest_clock_name` | `string` | yes | verified | Resolve from project configuration, not from whole-design WNS. |
| `nworst` | `int` | no | partial | Default `1`; exact option spelling should be checked for installed Vivado. |
| `max_paths` | `int` | no | partial | Default `1`; paired with `-nworst` in current examples. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `period_ns` | `double` | verified | property | `PERIOD` from the resolved clock object. |
| `slack_ns` | `double` | verified | property | `SLACK` from the worst same-clock setup path. |
| `fmax_mhz` | `double` | project-derived | derived | Always `1000.0 / (period_ns - slack_ns)`. |
| `path_group` | `string` | verified | property | `GROUP`, useful as a sanity check. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `get_clocks` | `<clock_name>` | `object_collection` of clocks | verified | `read_only` |
| `get_property PERIOD` | clock `object` | `double` | verified | `read_only` |
| `get_timing_paths` | `-setup -from <clock> -to <clock> -nworst <int> -max_paths <int>` | timing-path `object_collection` | partial | `read_only` |
| `get_property SLACK` | timing-path `object` | `double` | verified | `read_only` |

## Input state
- Open implemented DCP
- Contest clock exists in the active constraints

## Output
- Contest clock period
- Worst setup slack on the contest clock domain
- Derived contest Fmax

## Machine-readable parsing notes
- Store the explicit contest clock name used in the query.
- Keep both raw period/slack and derived Fmax so downstream code can recompute if the formula changes.
- Use `period_ns - slack_ns` for positive, zero, and negative slack. Do not special-case nonnegative slack as `1000 / period_ns`.

## Failure modes
- Contest clock name resolves to zero or multiple clocks.
- Same-clock timing-path query returns an empty collection.
- Temporary clock tightening was not restored before measurement.

## Caveats
- If the contest clock is renamed or generated, resolve it from project configuration rather than guessing.
- Global worst setup may belong to another clock and should not drive promotion.
- The contest-source scoring relation uses `PERIOD - WNS` for all WNS signs, including positive slack.

## Example Tcl pattern
```tcl
set clk [get_clocks clk_fpl26contest]
set period_ns [get_property PERIOD $clk]
set p [lindex [get_timing_paths -setup -from $clk -to $clk -nworst 1 -max_paths 1] 0]
set slack_ns [get_property SLACK $p]
set fmax_mhz [expr {1000.0 / ($period_ns - $slack_ns)}]
```

## Sources
- AMD UG835: `get_clocks`, `get_timing_paths`
- AMD UG912: `PERIOD`, `SLACK`, `DATAPATH_DELAY`, `REQUIREMENT`, `GROUP`
- Contest strategy/source material in `docs/sources/1_Contest_description_and_strategy_exploration.pdf`
