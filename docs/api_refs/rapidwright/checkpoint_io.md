# Checkpoint I/O

## Scope
Persistent DCP access, scratch DCP creation, resident design reuse, reload/update workflows, and candidate rollback patterns.

## Verified APIs
- `Design.readCheckpoint(Path)`
- `Design.readCheckpoint(Path, boolean skipXdef)`
- `Design.readCheckpoint(Path, Path edifFileName)`
- `Design.writeCheckpoint(Path)`
- `Design.writeCheckpoint(Path, CodePerfTracker)`
- `Design.updateDesignWithCheckpointPlaceAndRoute(Path)`
- `Design.getPartNameFromDCP(Path)`

## Practical use for this project
- Keep the current best DCP resident as one `Design` object inside a Java worker.
- Apply speculative ECOs in memory.
- Write scratch candidates with `writeCheckpoint(...)`.
- If the netlist is unchanged but placement/routing must be swapped in from a promoted or rejected candidate, use `updateDesignWithCheckpointPlaceAndRoute(...)`.

## Reload patterns

### Fresh load
Use when candidate editing may have changed logical state in ways that are hard to reverse.

```java
Design d = Design.readCheckpoint(Path.of("best.dcp"));
```

### Lightweight implementation swap
Use when the logical netlist is unchanged and you want to swap only placement/routing.

```java
Design d = Design.readCheckpoint(Path.of("baseline.dcp"));
// ... inspect / rank / emit scratch ...
d.updateDesignWithCheckpointPlaceAndRoute(Path.of("promoted_impl.dcp"));
```

## Rollback guidance
- Easiest rollback is "discard mutated `Design`, reload best DCP".
- Faster rollback is "keep canonical logical netlist resident, then call `updateDesignWithCheckpointPlaceAndRoute(...)`".
- For candidate batching, attach your own metadata file next to each scratch DCP.

## Tracking changed state
- `Design.getModifiedNets()` and `Design.getModifiedSiteInsts()` exist and are useful for candidate metadata.
- `Design.getOriginalNetRouting()` and `Design.getOriginalSiteInsts()` exist for tracked-before-modify flows.
- Setter/enable APIs for all tracking modes were only partially observed in the Javadocs reviewed; verify exact names in `Design` Javadoc before relying on them.

## Caveats
- RapidWright reads/writes unencrypted DCPs; encrypted designs are not supported.
- If the DCP EDIF is encrypted because of source references, an external `.edf` can be supplied.
- DCPs from much newer Vivado versions may fail to load.
- Older Vivado versions may reject DCPs written by newer RapidWright flows.
- `updateDesignWithCheckpointPlaceAndRoute(...)` requires matching netlists between the resident design and the donor DCP.

## Search tags
`dcp` `checkpoint` `readCheckpoint` `writeCheckpoint` `updateDesignWithCheckpointPlaceAndRoute` `rollback`

## Sources
- RapidWright Design Checkpoints docs: https://www.rapidwright.io/docs/Design_Checkpoints.html
- RapidWright FAQ: https://www.rapidwright.io/docs/FAQ.html
- `Design` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html
