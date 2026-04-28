# API Contract Conventions

This file defines the compact contract format used by method cards in this reference set.

## Purpose
Method cards describe a workflow. Contract blocks describe the exact callable surface that an agent may rely on before checking installed-tool documentation.

Use contracts to answer:
- What inputs are required?
- What type is each input?
- What object type or file is returned?
- Does the operation mutate the open design?
- Is the output machine-readable?
- What must be revalidated in Vivado?

## Status Values
- `verified`: confirmed from official docs reviewed for this database.
- `partial`: command, class, or workflow family is confirmed, but some exact option, overload, or parse detail needs installed-version confirmation.
- `unverified`: useful clue only; do not automate without checking installed docs/source.

## Vivado Tcl Types
- `path`: filesystem path string.
- `string`: Tcl string.
- `int`: Tcl integer.
- `double`: Tcl floating-point numeric value, usually in Vivado report units.
- `bool`: Tcl boolean-like result, commonly `0` or `1`.
- `object`: Vivado object handle.
- `object_collection`: Vivado object collection returned by `get_*` commands.
- `report_text`: human-readable report output; fragile for parsing unless a card states otherwise.
- `file`: file written by Vivado.

## RapidWright Java Types
Use Java package/class names when known, for example:
- `java.nio.file.Path`
- `com.xilinx.rapidwright.design.Design`
- `com.xilinx.rapidwright.design.Net`
- `java.util.Collection<SitePinInst>`

If an overload is not fully confirmed, mark the row `partial` and keep the caveat close to the contract.

## Recommended Card Sections
Every method card should prefer this order:
1. `Purpose`
2. `Project use`
3. `Relevant ...`
4. `Contract`
5. `Input state` or `Input objects`
6. `Output` or `Output objects`
7. `Side effects`
8. `Machine-readable parsing notes` where applicable
9. `Failure modes`
10. `Caveats`
11. `Example ...`
12. `Sources`

## Contract Block Shape
Use short tables for human-readable cards:

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `contest_clock_name` | `string` | yes | Resolve with `get_clocks`; do not infer from whole-design WNS. |

For machine-oriented additions, mirror the same content in JSON or YAML only when a consumer exists. Until then, keep the tables small and searchable.

## Side-Effect Labels
- `read_only`: no intended design mutation.
- `mutates_constraints`: changes clock, XDC, pblock, or property state.
- `mutates_placement`: changes placement or fixed/locked state.
- `mutates_routing`: changes route state or route preservation.
- `mutates_netlist`: creates/removes/reconnects logical or physical objects.
- `writes_files`: emits DCP, XDC, report, log, CSV, or JSON-like output.
- `invalidates_handles`: object handles must be reacquired after reload or context reset.

## Vivado Validation Rule
Any candidate produced by RapidWright or by mutating Vivado commands must be repaired and validated in Vivado before promotion. Vivado remains the final legality, repair, timing, hold, pulse-width, and checkpoint signoff oracle.
