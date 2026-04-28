# RapidWright Reference

Practical RapidWright notes for post-route optimization work on UltraScale+ `xcvu3p`.

## Recommended entry points
- [`index.md`](./index.md): page map and key classes.
- [`capability_inventory.md`](./capability_inventory.md): how the requested optimizer capabilities map to RapidWright.
- [`checkpoint_io.md`](./checkpoint_io.md): start here for resident DCP workflows.
- [`method_cards/README.md`](./method_cards/README.md): focused operation recipes.
- [`../CONTRACTS.md`](../CONTRACTS.md): shared type, output, side-effect, and verification conventions used by method cards.

## Coverage
- DCP load/write/update flows.
- Device/resource traversal.
- Logical and physical netlist inspection.
- Placement and occupancy checks.
- ECO connect/disconnect/remove flows.
- Approximate timing via RapidWright timing model.
- Partial routing via `PartialRouter`/`RWRoute`.

## Intentional omissions
- Full module flow coverage.
- Bitstream manipulation details.
- Broad FPGA architecture tutorials unless directly helpful for optimizer work.

## Search handles
- Packages: `com.xilinx.rapidwright.design`, `device`, `edif`, `eco`, `timing`, `rwroute`
- Classes: `Design`, `Cell`, `Net`, `SiteInst`, `TimingManager`, `PartialRouter`, `ECOTools`
