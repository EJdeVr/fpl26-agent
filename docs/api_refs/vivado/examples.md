# Examples

## Official sources worth mining
- AMD UG894 examples for Tcl scripting, object queries, and batch-flow structure.
- AMD UG904 examples for incremental implementation, physical optimization, and checkpoint-based reuse.
- AMD UG906 examples for timing analysis, clock interaction, and congestion diagnosis.

## Especially relevant examples or features
- `write_iphys_opt_tcl`
  - useful for capturing physically motivated optimization commands worth replaying or studying
- `report_incremental_reuse`
  - useful for checkpoint-reuse and incremental-flow diagnostics
- `report_clock_networks`
  - useful when clock-side changes become part of an experiment

## Non-authoritative material
- Community Tcl snippets can help with wrapper ergonomics, but treat them as untrusted until the underlying Vivado command and option spelling is checked against UG835 or the installed tool.

## Good future additions
- Any official AMD example that shows:
  - ECO net reconnect plus legal repair
  - local reroute with preserved routing
  - checkpoint save/restore loop
  - clock tightening followed by restoration

## Sources
- AMD UG894
- AMD UG904
- AMD UG906
