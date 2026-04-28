# Design checkpoint I/O

## Purpose
Load a DCP, keep it resident, write scratch DCPs, and swap placement/routing implementations in and out.

## Project use
Core primitive for candidate generation, rollback, promotion, and best-state reload in a long-lived Java worker.

## Relevant RapidWright classes / methods / packages
- `com.xilinx.rapidwright.design.Design`
- `Design.readCheckpoint(Path)`
- `Design.readCheckpoint(Path, boolean skipXdef)`
- `Design.readCheckpoint(Path, Path edifFileName)`
- `Design.writeCheckpoint(Path)`
- `Design.updateDesignWithCheckpointPlaceAndRoute(Path)`
- `Design.getPartNameFromDCP(Path)`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `dcp_path` | `java.nio.file.Path` | yes | verified | Existing DCP readable by the RapidWright version in use. |
| `edif_path` | `java.nio.file.Path` | no | verified | External EDIF path for overloads that separate EDIF from DCP. |
| `skip_xdef` | `boolean` | no | verified | Used by the documented overload. |
| `resident_design` | `Design` | no | verified | Required for implementation swap/update flow. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `design` | `com.xilinx.rapidwright.design.Design` | verified | New resident design for analysis/ECO. |
| `part_name` | `java.lang.String` | verified | From `Design.getPartNameFromDCP(Path)`. |
| `checkpoint_file` | filesystem file | verified | Written by `writeCheckpoint(Path)`. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `Design.readCheckpoint` | `readCheckpoint(Path)` | `Design` | verified | `read_only` input, creates resident object |
| `Design.readCheckpoint` | `readCheckpoint(Path, boolean)` | `Design` | verified | `read_only` input, creates resident object |
| `Design.readCheckpoint` | `readCheckpoint(Path, Path)` | `Design` | verified | `read_only` input, creates resident object |
| `Design.writeCheckpoint` | `writeCheckpoint(Path)` | `void` | verified | `writes_files` |
| `Design.updateDesignWithCheckpointPlaceAndRoute` | `updateDesignWithCheckpointPlaceAndRoute(Path)` | design updated in place | verified | mutates resident placement/routing |
| `Design.getPartNameFromDCP` | `getPartNameFromDCP(Path)` | `String` | verified | `read_only` |

## Input objects
- DCP path.
- Optionally external EDIF path.
- Optionally resident `Design` object for implementation swaps.

## Output objects
- New or updated `Design`.
- Scratch DCP on disk.

## Side effects
- `readCheckpoint(...)` creates a new resident design object.
- `writeCheckpoint(...)` writes a DCP file.
- `updateDesignWithCheckpointPlaceAndRoute(...)` mutates the resident design's placement and routing.

## Failure modes
- Encrypted or version-incompatible DCP cannot be read.
- Implementation update is attempted against a nonmatching netlist.
- Scratch DCP is written but later fails Vivado repair/signoff.

## Caveats
- Encrypted DCPs are unsupported.
- A newer Vivado-written DCP may be unreadable by an older RapidWright release.
- `updateDesignWithCheckpointPlaceAndRoute(...)` assumes matching netlists.
- Vivado still owns final legality, hold, pulse-width, and signoff timing.

## Example pattern
```java
Design d = Design.readCheckpoint(Path.of("best.dcp"));
// mutate d in memory
d.writeCheckpoint(Path.of("candidate_001.dcp"));

// later, swap in a promoted implementation with the same netlist
d.updateDesignWithCheckpointPlaceAndRoute(Path.of("promoted_impl.dcp"));
```

## Sources
- https://www.rapidwright.io/docs/Design_Checkpoints.html
- https://www.rapidwright.io/docs/FAQ.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/design/Design.html
