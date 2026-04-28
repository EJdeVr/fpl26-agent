# Routing

## Scope
Inter-site and intra-site routing inspection, selective damage control, and route-structure feature extraction.

## Verified APIs and concepts

### Site-local routing
- Official docs: `SiteInst.routeIntraSiteNet()` attempts to route one BEL pin to another.
- Official docs: `SiteInst.routeSite()` attempts to route all nets pertaining to the site.
- `SiteInst.addSitePIP(...)`
- `SiteInst.getUsedSitePIPs()`
- `Site.getSitePIPs()`
- `Site.getBELPins(...)`
- `Site.getSiteWireNames()`

### Design-wide unroute helpers
- `Design.unrouteDesign()`
- `Design.unrouteSites()`

### Routing resource traversal
- `Tile.getPIPs()`
- `Tile.getBackwardPIPs(...)`
- `Node.getAllDownhillPIPs()`
- `Node.getAllUphillPIPs()`
- `Node.getAllWiresInNode()`
- `Wire.getForwardPIPs()`
- `Wire.getBackwardPIPs()`
- `Wire.getNode()`
- `PIP`

### Helpful extras
- `NetTools.findClockRootVRoute(Net)`
- `NetTools.getClockTreeSpine(Net)`

## Project-relevant patterns

### Selective damage model
- Prefer damaging only the nets touched by a move or reconnect.
- Preserve unrelated routing by leaving their `Net`s and `SiteInst`s untouched.
- Write a partially damaged scratch DCP and let Vivado or `PartialRouter` repair it.

### Detour features
- Traverse a routed branch as `PIP`/`Wire`/`Node` resources.
- Derive actual route span from the visited tiles or nodes.
- Compare to direct source/sink Manhattan distance from site coordinates.

### Site-local reroute triggers
- If a move changes BEL pin usage inside the site, check `SiteInst.getUsedSitePIPs()` and site wires.
- Use `routeIntraSiteNet()` / `routeSite()` where applicable before external repair.

## Important caveats
- Official docs describe RapidWright's inter-site router as useful but still work in progress.
- The reviewed material did not directly confirm a public high-level API for "unroute only this branch of a multisink net"; treat that as `unverified` and check source/Javadoc before assuming it exists.
- Preserving valid site-local routing where possible is good practice, but not always enough to guarantee legality after larger edits.

## Search tags
`routeIntraSiteNet` `routeSite` `unrouteDesign` `SitePIP` `detour`

## Sources
- Implementation Basics: https://www.rapidwright.io/docs/Implementation_Basics.html
- `Site` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Site.html
- `SiteInst` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SiteInst.html
- `Node` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Node.html
- `Wire` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Wire.html
- `PIP` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/PIP.html
- `NetTools` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/NetTools.html
