# Placement compatibility and move checks

## Purpose
Decide whether a target site/BEL is a plausible local move destination.

## Project use
Used for nearby-site search, safe move filtering, replication donor selection, and candidate ranking.

## Relevant RapidWright classes / methods / packages
- `Design.getCompatiblePlacements(Device, Unisim)`
- `Cell.getCompatiblePlacements(Device)`
- `Cell.fixCell(boolean)`, `Cell.setLocked(boolean)`, `Cell.setBELFixed(boolean)`, `Cell.setSiteFixed(boolean)`
- `Cell.unplace()`
- `Design.placeCell(Cell, Site, BEL)`
- `Site.isCompatibleSiteType(SiteTypeEnum)`
- `Site.getNeighborSite(int, int)`
- `Site.getClockRegion()`
- `Site.getInstanceX()`, `Site.getInstanceY()`
- `Tile.getManhattanDistance(Tile)`
- Official docs example: `SiteInst.place(device.getSite("..."))`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `cell` | `com.xilinx.rapidwright.design.Cell` | yes | verified | Existing placed or unplaced physical cell. |
| `candidate_site` | `com.xilinx.rapidwright.device.Site` | as needed | verified | Target site for compatibility/move checks. |
| `candidate_bel` | `com.xilinx.rapidwright.device.BEL` | no | verified | BEL-level checks are nuanced. |
| `device` | `com.xilinx.rapidwright.device.Device` | yes | verified | Needed for compatibility maps. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `compatible_placements` | map/set of site types/BEL names | verified | Candidate generator input, not final legality. |
| `distance` | `int` | verified | Geometry heuristic. |
| `mutated_placement` | `Design`/`Cell` state | verified | Only if move APIs are applied. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `Cell.getCompatiblePlacements` | `getCompatiblePlacements(Device)` | compatibility map | verified | `read_only` |
| `Design.getCompatiblePlacements` | `getCompatiblePlacements(Device, Unisim)` | compatibility map | verified | `read_only` |
| `Cell.fixCell` | `fixCell(boolean)` | mutated fixed state | verified | `mutates_placement` |
| `Cell.setLocked` | `setLocked(boolean)` | mutated locked state | verified | `mutates_placement` |
| `Cell.unplace` | `unplace()` | mutated placement | verified | `mutates_placement` |
| `Design.placeCell` | `placeCell(Cell, Site, BEL)` | mutated placement | verified | `mutates_placement` |
| `Site.isCompatibleSiteType` | `isCompatibleSiteType(SiteTypeEnum)` | `boolean` | verified | `read_only` |
| `Site.getNeighborSite` | `getNeighborSite(int, int)` | `Site` | verified | `read_only` |

## Input objects
- `Cell`
- Candidate `Site` and possibly candidate `BEL`
- `Device`

## Output objects
- Boolean/legality heuristic.
- Updated placement if applied.

## Side effects
- Compatibility and geometry checks are `read_only`.
- `unplace`, `placeCell`, fixed-state, and lock-state APIs mutate placement and can invalidate routing assumptions.

## Failure modes
- Compatibility map is necessary but not sufficient for legal post-route placement.
- BEL/site route details make a plausible move illegal.
- Dedicated chains or control-set constraints are violated.

## Caveats
- RapidWright docs explicitly warn BEL placement is tricky and automatic BEL placement remains work in progress.
- Dedicated chains, pin mappings, site routing, and control-set compatibility can break a seemingly compatible move.
- Vivado remains the final legality oracle.

## Example pattern
```java
Map<SiteTypeEnum, Set<String>> placements = cell.getCompatiblePlacements(design.getDevice());
// user code filters nearby sites and BELs from this compatibility set
```

## Sources
- https://www.rapidwright.io/docs/Implementation_Basics.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Site.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html
