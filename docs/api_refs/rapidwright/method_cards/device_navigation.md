# Device, tile, site, BEL, wire, node, and PIP navigation

## Purpose
Traverse the UltraScale+ resource hierarchy and map routing/placement state to coordinates and physical resources.

## Project use
Needed for nearby-site search, geometry features, detour analysis, hard-block awareness, and route extraction.

## Relevant RapidWright classes / methods / packages
- `com.xilinx.rapidwright.device`
- `Device.getTiles()`
- `Tile.getPIPs()`, `Tile.getBackwardPIPs(...)`, `Tile.getManhattanDistance(Tile)`
- `Site.getBELs()`, `Site.getBEL(...)`, `Site.getConnectedNode(...)`, `Site.getClockRegion()`, `Site.getInstanceX()`, `Site.getInstanceY()`
- `Node.getAllDownhillNodes()`, `Node.getAllUphillNodes()`, `Node.getAllWiresInNode()`, `Node.getIntentCode()`
- `Wire.getNode()`, `Wire.getForwardPIPs()`, `Wire.getBackwardPIPs()`
- `PIP`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `design` | `com.xilinx.rapidwright.design.Design` | yes | verified | Source for `design.getDevice()`. |
| `site_name` | `String` | no | verified | Device-specific resource name. |
| `tile`/`site`/`node` | RapidWright device object | no | verified | Existing traversal seed. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `device` | `com.xilinx.rapidwright.device.Device` | verified | Device model for the DCP part. |
| `resources` | `Tile`, `Site`, `BEL`, `Wire`, `Node`, `PIP` | verified | Traversable physical objects. |
| `geometry` | `int` coordinates/distances | verified | Coordinates from site/tile helpers; optimizer metrics are derived. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `Device.getTiles` | `getTiles()` | tile collection/array | verified | `read_only` |
| `Tile.getPIPs` | `getPIPs()` | PIP collection/array | verified | `read_only` |
| `Tile.getManhattanDistance` | `getManhattanDistance(Tile)` | `int` | verified | `read_only` |
| `Site.getBELs` | `getBELs()` | BEL collection/array | verified | `read_only` |
| `Site.getClockRegion` | `getClockRegion()` | `ClockRegion` | verified | `read_only` |
| `Site.getInstanceX/Y` | `getInstanceX()`, `getInstanceY()` | `int` | verified | `read_only` |
| `Node.getAllWiresInNode` | `getAllWiresInNode()` | wire collection | verified | `read_only` |
| `Wire.getForwardPIPs` | `getForwardPIPs()` | PIP collection | verified | `read_only` |

## Input objects
- `Design.getDevice()`
- Physical resource names, or existing `Tile`/`Site`/`Wire`/`Node` objects.

## Output objects
- Traversable physical-resource objects.
- Coordinate and adjacency data for custom metrics.

## Side effects
- None intended; this card is `read_only`.

## Failure modes
- Resource name is invalid for `xcvu3p` or the loaded device.
- Derived geometry metric assumes a resource type that is absent in the local region.
- Traversal over broad device graphs is expensive if not bounded.

## Caveats
- No reviewed official page exposed a ready-made path-bounding-box API.
- Hard-block-column detection is mostly user-built over tile/site types.
- Resource traversal is authoritative, but optimizer-specific metrics are derived, not packaged.

## Example pattern
```java
Site s = design.getDevice().getSite("SLICE_X10Y20"); // shown in official tutorials
int x = s.getInstanceX();
int y = s.getInstanceY();
for (BEL bel : s.getBELs()) {
    // inspect candidate BELs
}
Node n = s.getConnectedNode("A");
for (PIP p : n.getAllDownhillPIPs()) {
    // inspect outgoing routing choices
}
```

## Sources
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/package-summary.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Site.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Node.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Wire.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/PIP.html
- https://www.rapidwright.io/docs/ECO_Insert_Route_Debug.html
