# Clock Constraints and Clock Optimization

## Purpose
Temporarily tighten the contest clock to encourage setup improvement, inspect skew-sensitive paths, and avoid promoting candidates that create clock-side damage.

## Verified commands and reports
- `get_clocks`
- `report_clocks`
- `report_clock_interaction`
- `report_clock_networks`
- `phys_opt_design`

## Verified properties
- `PERIOD`
- `WAVEFORM`
- timing-path clock properties:
  - `STARTPOINT_CLOCK_DELAY`
  - `ENDPOINT_CLOCK_DELAY`
  - `CLOCK_PESSIMISM`

## Project use
- Record the original contest clock period.
- Temporarily tighten the contest clock only during exploratory optimization.
- Restore the original scoring period before final measurement and promotion.
- Use clock-network reports and timing-path clock-delay properties to detect skew-sensitive or clock-dominated paths.

## Constraint manipulation
- Common Tcl pattern:
  - `set orig_period [get_property PERIOD [get_clocks clk_fpl26contest]]`
  - `set_property PERIOD $tight_period [get_clocks clk_fpl26contest]`
  - run the experiment
  - `set_property PERIOD $orig_period [get_clocks clk_fpl26contest]`
- This property-mutation pattern is practical, but treat it as version-sensitive and verify against your installed UG903 flow if the clock was created through a more complex XDC stack.

## Clock-network optimization guidance
- Use `phys_opt_design` conservatively after any clock tightening.
- Inspect:
  - `report_clock_networks`
  - `report_clock_interaction`
  - contest-clock timing paths with `STARTPOINT_CLOCK_DELAY`, `ENDPOINT_CLOCK_DELAY`, `CLOCK_PESSIMISM`
- Reject candidates when clock-side change scope becomes too broad or when hold/pulse-width cleanliness degrades.

## Caveats
- Clock-side improvements are among the riskiest changes for a post-route local optimizer.
- Better setup from skew movement can come with hidden hold regressions.
- Pulse-width must always be rechecked after clock-network-sensitive optimization.
- Exact clock-optimization-specific `phys_opt_design` directives were not fully pinned here; check installed UG904 if you want something more aggressive than the common post-route options.

## Sources
- AMD UG835, `get_clocks`, `report_clocks`, `report_clock_interaction`, `report_clock_networks`, `phys_opt_design`
- AMD UG903, clock constraints and clock objects
- AMD UG906, clock interaction and timing-closure guidance
- AMD UG912, clock-related timing-path properties
