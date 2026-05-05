# Checkpoint loop

## Purpose
Open a routed DCP, run candidate mutations, and recover cleanly by reloading a known-good checkpoint.

## Project use
This is the baseline wrapper pattern for the optimizer's Vivado side. RapidWright may feed scratch DCPs into this loop, but Vivado owns repair, validation, and promotion.

## Relevant Vivado Tcl commands / options / properties
- `open_checkpoint`
- `write_checkpoint`
- `close_design`
- `current_design`
- `read_xdc`
- `write_xdc`
- Tcl `catch`

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `known_good_dcp` | `path` | yes | verified | Implemented checkpoint to reload after rejected candidates. |
| `candidate_dcp` | `path` | no | verified | Scratch DCP from RapidWright or prior Vivado mutation. |
| `extra_xdc` | `path` | no | verified | Temporary constraints loaded with `read_xdc`. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `current_design` | `string` or empty string | verified | stable | Use only to confirm open/closed state. |
| `candidate_checkpoint` | `file` | verified | file | Emitted by `write_checkpoint`. |
| `promoted_checkpoint` | `file` | verified | file | Emitted only after signoff gates pass. |

### Primitive contracts
| Primitive | Arguments | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `open_checkpoint` | `<path>` | open Vivado design state | verified | `invalidates_handles` |
| `write_checkpoint` | `<path>` | `file` | verified | `writes_files` |
| `write_edif` | `-force -security_mode all <path>` | `file` | verified | `writes_files`, `read_only_design` |
| `close_design` | none | closed design state | verified | `invalidates_handles` |
| `current_design` | none | `string`/design object name | verified | `read_only` |
| `read_xdc` | `<path>` | loaded constraints | verified | `mutates_constraints` |
| `write_xdc` | `<path>` | `file` | verified | `writes_files` |

## Input state
- Running Vivado Tcl session
- Path to known-good implemented DCP
- Optional path to scratch candidate DCP

## Output
- Open design state in memory
- Optional candidate DCP on disk
- Optional promoted best DCP on disk

## Machine-readable parsing notes
- Log absolute DCP paths, command success/failure, and the name returned by `current_design`. Project wrappers encode status-record values through Tcl helper code; do not interpolate raw path or message text inside double-quoted `puts` strings. Command-argument Tcl words are deliberately conservative and reject `{`, `}`, LF, and CR instead of emitting malformed Tcl.
- After reload, reacquire all Tcl objects instead of reusing stale handles.
- For current-design EDIF export wrappers, emit a distinct success/error record and do not call `open_checkpoint`; lifecycle provenance must prove the current design identity before the wrapper is used.

## Failure modes
- DCP path does not exist or is unreadable.
- A currently open design cannot be closed; checked wrappers must emit an open-checkpoint error with `step=close_design` and fail closed before opening the requested path.
- `close_design`/`open_checkpoint` invalidates all previously captured object handles.
- Temporary constraints remain active if the wrapper fails to reload a clean checkpoint.
- Current-design EDIF export can fail when no design is open; this is not permission to infer a candidate identity from a file path.

## Caveats
- Object handles from the old design state should be treated as invalid after reload.
- Reload is safer than ad hoc undo after failed routing or placement commands.

## Example Tcl pattern
```tcl
proc reopen_checkpoint {dcp_path} {
    if {[string length [current_design]] > 0} {
        if {[catch {close_design} close_result]} {
            error "close_design failed before open_checkpoint: $close_result"
        }
    }
    open_checkpoint $dcp_path
}
```

## Sources
- AMD UG835: `open_checkpoint`, `write_checkpoint`, `close_design`, `current_design`
- AMD UG894: Tcl scripting and object-lifetime guidance
