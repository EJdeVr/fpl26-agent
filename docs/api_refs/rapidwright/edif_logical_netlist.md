# EDIF Logical Netlist

## Scope
Logical hierarchy traversal, logical net/pin resolution, and EDIF-side prep for ECO work.

## Core packages
- `com.xilinx.rapidwright.edif`

## Verified classes and methods

### EDIFNetlist
- `EDIFNetlist.getDevice()`
- `EDIFNetlist.getTopCell()`
- `EDIFNetlist.getTopCellInst()`
- `EDIFNetlist.getTopHierCellInst()`
- `EDIFNetlist.getHierCellInstFromName(String)`
- `EDIFNetlist.getHierNetFromName(String)`
- `EDIFNetlist.getHierPortInstFromName(String)`
- `EDIFNetlist.getNetAliases(EDIFHierNet)`
- `EDIFNetlist.getPhysicalPins(EDIFHierNet)`
- `EDIFNetlist.getPhysicalPins(Net)`
- `EDIFNetlist.getSinksFromNet(EDIFHierNet)`
- `EDIFNetlist.getAllLeafHierCellInstances()`
- `EDIFNetlist.findCellInsts(String wildcardPattern)`
- `EDIFNetlist.getAllLeafDescendants(...)`
- `EDIFNetlist.hasEncryptedCells()`

### EDIFTools
- `EDIFTools.createFlatNetlist(EDIFNetlist, String partName)`
- `EDIFTools.uniqueifyNetlist(Design)`
- `EDIFTools.connectPortInstsThruHier(EDIFHierPortInst src, EDIFHierPortInst snk, String newName)`
- `EDIFTools.connectPortInstsThruHier(EDIFHierNet net, EDIFHierPortInst pin, String newName)`
- `EDIFTools.createCellInstanceMap(EDIFNetlist)`
- `EDIFTools.createUniqueNet(...)`
- `EDIFTools.createUniquePort(...)`
- `EDIFTools.lockNetlist(EDIFNetlist)`
- `EDIFTools.unlockNetlist(EDIFNetlist)`
- `EDIFTools.writeEDIFFile(...)`

## Why this matters for post-route ECOs
- Many ECO helpers operate on both logical and physical state.
- `ECOTools` explicitly warns that the EDIF netlist should be unfolded/uniqueified before structural edits.
- Logical hierarchy traversal is required for reconnecting only selected sinks or building equivalence metadata for topology-changing edits.

## Practical guidance
- Use `Design.getNetlist()` first.
- Resolve hierarchical objects with `getHierCellInstFromName()`, `getHierNetFromName()`, and `getHierPortInstFromName()`.
- Before structural ECOs, consider `EDIFTools.uniqueifyNetlist(Design)`.
- For hierarchy-crossing reconnects, `EDIFTools.connectPortInstsThruHier(...)` is a key utility.

## Caveats
- Logical hierarchy mutation is riskier than pure placement/routing edits.
- Netlist uniqueification can expand design memory footprint.
- RapidWright does not replace formal equivalence checking; topology-changing ECO metadata should be maintained externally.

## Search tags
`EDIFNetlist` `EDIFTools` `hierarchical net` `hierarchical pin` `uniqueify`

## Sources
- `EDIFNetlist` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/edif/EDIFNetlist.html
- `EDIFTools` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/edif/EDIFTools.html
- EDIF package summary: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/edif/package-summary.html
- RapidWright overview: https://www.rapidwright.io/docs/RapidWright_Overview.html
