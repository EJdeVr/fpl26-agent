# Device Model

## Scope
Physical resource traversal for device, clock-region, tile, site, BEL, wire, node, and PIP level analysis.

## Core packages
- `com.xilinx.rapidwright.device`

## Verified classes and methods

### Device
- `Device.getTiles()`
- `Device.getName()`
- Official tutorials also show `device.getSite("RAMB36_X7Y34")`

### Tile
- `Tile.getClockRegion()`
- `Tile.getColumn()`
- `Tile.getDevice()`
- `Tile.getManhattanDistance(Tile)`
- `Tile.getName()`
- `Tile.getPIP(int, int)`
- `Tile.getPIPs()`
- `Tile.getPIPs(int)`
- `Tile.getPIPs(String)`
- `Tile.getBackwardPIPs(int)`
- `Tile.getBackwardPIPs(String)`

### Site
- `Site.getBEL(String)`
- `Site.getBELPin(String)`
- `Site.getBELPin(String belName, String pinName)`
- `Site.getBELPins(int)`
- `Site.getBELPins(String)`
- `Site.getBELs()`
- `Site.getClockRegion()`
- `Site.getConnectedNode(String)`
- `Site.getConnectedNode(int)`
- `Site.getDevice()`
- `Site.getInstanceX()`
- `Site.getInstanceY()`
- `Site.getIntTile()`
- `Site.getName()`
- `Site.getNeighborSite(int dx, int dy)`
- `Site.getSitePIP(int)`
- `Site.getSitePIPs()`
- `Site.getSiteWireIndex(String)`
- `Site.getSiteWireName(int)`
- `Site.getSiteWireNames()`
- `Site.getTile()`
- `Site.isCompatibleSiteType(SiteTypeEnum)`

### BEL
- `BEL.getBEL(Device, SiteTypeEnum, String)`
- `BEL.canInvert()`
- `BEL.getInvertingPin()`
- `BEL.getNonInvertingPin()`
- `BEL.getPin(String)`

### BELPin
- `BELPin.getConnectedSitePinName()`
- `BELPin.getSiteWireName()`

### Node
- `Node.getNode(Tile, int)`
- `Node.getNode(Tile, String)`
- `Node.getNode(Wire)`
- `Node.getNode(String, Device)`
- `Node.getAllDownhillNodes()`
- `Node.getAllDownhillPIPs()`
- `Node.getAllUphillNodes()`
- `Node.getAllUphillPIPs()`
- `Node.getAllWiresInNode()`
- `Node.getIntentCode()`
- `Node.getSitePin()`
- `Node.getTile()`
- `Node.getWireIndex()`
- `Node.isTied()`
- `Node.isTiedToGnd()`
- `Node.isTiedToVcc()`

### Wire
- `Wire.getBackwardPIPs()`
- `Wire.getForwardPIPs()`
- `Wire.getIntentCode()`
- `Wire.getNode()`
- `Wire.getSitePin()`
- `Wire.getStartWire()`
- `Wire.getTile()`
- `Wire.getWireIndex()`
- `Wire.isConnected()`
- `Wire.isRouteThru()`
- `Wire.isTied()`

### PIP / SitePIP
- `PIP` constructors from tile/wire names or indices
- `PIP.getAllPossibleEndWires()`
- `SitePIP.getBEL()`
- `SitePIP.getInputPin()`
- `SitePIP.getOutputPin()`

## Project-relevant patterns

### Coordinate extraction
- Use `Site.getInstanceX()` / `getInstanceY()` for primitive-site coordinates.
- Use `Tile.getColumn()` and tile identity for routing-space features.
- Use `Site.getClockRegion()` and `Tile.getClockRegion()` for regional span features.

### Hard-block awareness
- DSP/BRAM/URAM avoidance is not a single API in reviewed docs.
- Practical approach: inspect site/tile types while scanning regions.
- `unverified`: exact best helper for UltraScale+ hard-block-column detection; check device package source and site/tile enums.

### Route-structure extraction
- For each routed net branch, traverse `PIP`, `Wire`, and `Node` objects to estimate actual path shape.
- `Node.getIntentCode()` is useful as a route-class feature.

## Caveats
- Device/resource traversal is strong; optimizer-level geometry metrics are mostly user-composed.
- The reviewed docs do not expose a ready-made "path bounding box" API.
- For hard-block crossing metrics, expect custom logic over tile/site types.

## Search tags
`Device` `Tile` `Site` `BEL` `Node` `Wire` `PIP` `ClockRegion` `geometry`

## Sources
- Device package summary: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/package-summary.html
- `Device` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Device.html
- `Tile` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html
- `Site` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Site.html
- `BEL` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/BEL.html
- `BELPin` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/BELPin.html
- `Node` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Node.html
- `Wire` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Wire.html
- `PIP` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/PIP.html
- `SitePIP` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/SitePIP.html
