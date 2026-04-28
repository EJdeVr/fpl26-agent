# Design Netlist

## Scope
Physical design state: cells, nets, site instances, routed/unrouted state, and tracked mutations.

## Core packages
- `com.xilinx.rapidwright.design`

## Verified classes and methods

### Design
- `Design.getDevice()`
- `Design.getCell(String)`
- `Design.getCells()`
- `Design.getNet(String)`
- `Design.getNets()`
- `Design.getNetlist()`
- `Design.getSiteInst(String)`
- `Design.getSiteInstFromSite(Site)`
- `Design.getSiteInstFromSiteName(String)`
- `Design.getSiteInsts()`
- `Design.getModifiedNets()`
- `Design.getModifiedSiteInsts()`
- `Design.getOriginalNetRouting()`
- `Design.getOriginalSiteInsts()`
- `Design.unrouteDesign()`
- `Design.unrouteSites()`
- `Design.removeCell(String)`
- `Design.removeNet(String)`
- `Design.removeSiteInst(SiteInst)`
- `Design.createSiteInst(Site)`
- `Design.createAndPlaceCell(...)`
- `Design.placeCell(Cell, Site, BEL)`

### Cell
- `Cell.getEDIFCellInst()`
- `Cell.getEDIFHierCellInst()`
- `Cell.getCompatiblePlacements(Device)`
- `Cell.fixCell(boolean)`
- `Cell.setLocked(boolean)`
- `Cell.setBELFixed(boolean)`
- `Cell.setSiteFixed(boolean)`
- `Cell.unplace()`
- `Cell.unrouteLogicalPinInSite(String)`

### Net
- `Net.getSinkPins()`
- `Net` is the physical routing object and stores `SitePinInst`s plus routing `PIP`s

### SiteInst
- `SiteInst.addCell(Cell)`
- `SiteInst.addPin(SitePinInst)`
- `SiteInst.addSitePIP(...)`
- `SiteInst.createCell(EDIFHierCellInst, BEL)`
- Index pages confirm `SiteInst.getCell(BEL)` and `SiteInst.getCell(String)`
- `SiteInst.getUsedSitePIPs()`

### SitePinInst
- `SitePinInst.isOutPin()`
- `SitePinInst.getName()`
- `SitePinInst.getSiteInst()`

## Project-relevant patterns

### Physical-to-logical mapping
- `Cell` is the main bridge from physical placement to logical instance identity via `getEDIFCellInst()` / `getEDIFHierCellInst()`.
- `Design.getNetlist()` gives the EDIF side for deeper logical traversal.

### Placement and route state
- Occupancy can be inferred from `Design.getSiteInstFromSite(...)` plus `SiteInst.getCell(...)`.
- Routed/unrouted inspection is partly physical-net based.
- `Net.getSinkPins()` is directly useful for fanout and repair scope.

### Changed-object metadata
- `Design.getModifiedNets()` and `getModifiedSiteInsts()` are strong hooks for candidate bookkeeping.
- `Design.getOriginalNetRouting()` and `getOriginalSiteInsts()` are useful if original-state copying is enabled before mutations.

## Gaps and unverified points
- The reviewed Javadocs did not directly confirm the best per-net API for "is fully routed" or "get all PIPs" on `Net`; check `Net` Javadoc/source before implementing exact route-state predicates.
- The reviewed Javadocs did not directly confirm a narrow "unroute one selected branch of a multisink net" API.

## Search tags
`Design` `Cell` `Net` `SiteInst` `SitePinInst` `modified nets` `original routing`

## Sources
- `Design` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html
- `Cell` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html
- `Net` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Net.html
- `SiteInst` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SiteInst.html
- `SitePinInst` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/SitePinInst.html
- Design package summary: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/package-summary.html
