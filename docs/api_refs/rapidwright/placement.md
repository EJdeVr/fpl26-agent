# Placement

## Scope
Placement compatibility, occupancy checks, local movement, and candidate-site search scaffolding.

## Verified APIs
- `Design.getCompatiblePlacements(Device, Unisim)`
- `Design.getCompatiblePlacements(Unisim)`
- `Cell.getCompatiblePlacements(Device)`
- `Cell.fixCell(boolean)`
- `Cell.setLocked(boolean)`
- `Cell.setBELFixed(boolean)`
- `Cell.setSiteFixed(boolean)`
- `Cell.unplace()`
- `Design.placeCell(Cell, Site, BEL)`
- `Site.isCompatibleSiteType(SiteTypeEnum)`
- `Site.getNeighborSite(int dx, int dy)`
- `Site.getClockRegion()`
- `Site.getInstanceX()`
- `Site.getInstanceY()`
- `Tile.getManhattanDistance(Tile)`
- Official docs example: `SiteInst.place(device.getSite("..."))`

## Key implementation notes from official docs
- RapidWright exposes BEL-level, site-level, and module-level placement.
- Official docs explicitly warn that reliable automatic BEL placement is still a work in progress.
- After moving a `SiteInst` to another site, the user is responsible for fixing routing to the old site.

## Practical post-route workflow

### Inspect current placement
- Start from `Cell` and its `SiteInst`/`BEL`.
- Use `Cell.getCompatiblePlacements(Device)` to constrain target site-type/BEL options.
- Use site occupancy from `Design.getSiteInstFromSite(...)` plus `SiteInst.getCell(...)`.

### Search for nearby legal targets
- Build your own search over nearby sites.
- Use `Site.getNeighborSite(dx, dy)` for local stepping or scan device sites by region.
- Filter by:
  - site type compatibility
  - occupancy
  - fixed/locked state
  - same clock region if desired
  - distance to sinks / centroid

### Move carefully
- For a primitive move, unplace with `Cell.unplace()`, then re-place with `Design.placeCell(...)` or site-level move flows.
- Expect to unroute impacted nets and re-repair afterward.

## Available-site search status
- Verified building blocks exist.
- No reviewed official doc exposed a generic "find nearest empty compatible site" helper.
- Site ranking by congestion proxy, sink clusters, hard-block avoidance, or donor quality is expected to be user code.

## Caveats
- BEL legality is subtle: pin mapping, site routing, clock/set-reset compatibility, and dedicated chains can all break a naive move.
- RapidWright docs state BEL placement requires care and may need site routing updates.
- For signoff legality after a move, Vivado still owns the final truth.

## Search tags
`placeCell` `compatible placements` `SiteInst.place` `neighbor site` `locked` `fixed`

## Sources
- Implementation Basics: https://www.rapidwright.io/docs/Implementation_Basics.html
- `Design` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html
- `Cell` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Cell.html
- `Site` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Site.html
- `Tile` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/device/Tile.html
