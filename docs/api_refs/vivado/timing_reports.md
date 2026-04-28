# Timing Reports

## Purpose
Extract timing paths, prefer object/property queries over fragile text parsing, and document where text reports are still the practical fallback.

## Prefer these first
- `get_timing_paths` to obtain timing-path objects
- `get_property` on timing-path objects
- `report_timing_summary` for broad signoff tables
- `report_timing -path_type full_clock_expanded` when human-readable detail is needed

## Verified timing-path properties
- `SLACK`
- `DATAPATH_DELAY`
- `REQUIREMENT`
- `GROUP`
- `STARTPOINT_PIN`
- `ENDPOINT_PIN`
- `LOGIC_LEVELS`
- `STARTPOINT_CLOCK_DELAY`
- `ENDPOINT_CLOCK_DELAY`
- `CLOCK_PESSIMISM`

## Project use
- Export top contest-clock paths in a Tcl-generated machine-readable format for Python or RapidWright.
- Use path objects for slack, endpoints, group, and clock-delay fields.
- Use `report_timing` text only when you need detailed segment breakdown that is not clearly exposed in the verified property set.

## Recommended export pattern
- Query top `N` contest-clock paths with `get_timing_paths`
- For each path, emit:
  - `SLACK`
  - `DATAPATH_DELAY`
  - `REQUIREMENT`
  - `GROUP`
  - `STARTPOINT_PIN`
  - `ENDPOINT_PIN`
  - `LOGIC_LEVELS`
  - `STARTPOINT_CLOCK_DELAY`
  - `ENDPOINT_CLOCK_DELAY`
  - `CLOCK_PESSIMISM`

## Net delay vs logic delay
- Verified object property for full data-path delay: `DATAPATH_DELAY`
- Reliable per-path logic-vs-net split is commonly available in `report_timing` text output.
- Object-level extraction of detailed segment-by-segment net and cell contributions is `unverified` in this local reference set; check installed UG912 and any available timing-point properties before depending on text parsing.
- If text parsing is used, prefer `report_timing -path_type full_clock_expanded -input_pins` and keep the parser version-gated.

## Clock uncertainty and CPR
- `CLOCK_PESSIMISM` is the verified property most directly aligned with clock pessimism removal reporting.
- Clock uncertainty appears in timing reports, but a stable path-object property name for every installed version was not confirmed here; treat direct property extraction of uncertainty as `unverified`.

## Stable vs fragile outputs
- More stable:
  - `get_timing_paths`
  - `get_property` on returned objects
  - Tcl-emitted CSV or JSON-like lines generated from properties
- More fragile:
  - Raw `report_timing_summary` text tables
  - Raw `report_timing` path text with spacing-based parsing

## Example Tcl pattern
```tcl
set clk [get_clocks clk_fpl26contest]
set paths [get_timing_paths -setup -from $clk -to $clk -nworst 10 -max_paths 10]
foreach p $paths {
    puts [join [list \
        [get_property SLACK $p] \
        [get_property DATAPATH_DELAY $p] \
        [get_property GROUP $p] \
        [get_property STARTPOINT_PIN $p] \
        [get_property ENDPOINT_PIN $p] \
        [get_property LOGIC_LEVELS $p]] ","]
}
```

## Sources
- AMD UG835, `get_timing_paths`, `report_timing`, `report_timing_summary`
- AMD UG912, timing-path properties
- AMD UG894, `get_timing_paths` object-query examples and report-vs-object guidance
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing
- https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/report_timing_summary
