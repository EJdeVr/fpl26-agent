# One card per important command or operation

## Purpose
Keep future Vivado notes searchable and focused instead of turning the method-card directory into a prose dump.

## Project use
When a future session discovers a new high-value Vivado command or workflow, add a dedicated card for it rather than burying it in a larger topical page.

## Relevant Vivado Tcl commands / options / properties
- No command content here; this file is a card-format reminder.

## Contract
### Inputs
| Field | Type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `open_design` | Vivado design state | as needed | verified/partial | State whether placed, routed, or implemented state is required. |
| named objects | `object` or `object_collection` | as needed | verified/partial | Reacquire after reloads or context resets. |

### Outputs
| Field | Type | Status | Parse stability | Notes |
| --- | --- | --- | --- | --- |
| `result` | `object_collection`, `bool`, `double`, `report_text`, or `file` | verified/partial | object/report/file | Name the exact output an agent should consume. |

### Side effects
- Use labels from [`../../CONTRACTS.md`](../../CONTRACTS.md): `read_only`, `mutates_constraints`, `mutates_placement`, `mutates_routing`, `mutates_netlist`, `writes_files`, `invalidates_handles`.

### Primitive contracts
| Primitive | Arguments | Returns | Status | Notes |
| --- | --- | --- | --- | --- |
| `command_name` | `-option <type>` | `type` | verified/partial/unverified | Cite exact source below. |

## Input state
- New knowledge to record

## Output
- A new focused method card in this directory

## Machine-readable parsing notes
- Keep command names in their own bullet list.
- Keep one stable heading set per card so `rg "^## Sources|^## Caveats"` remains useful.

## Failure modes
- No matching input object.
- Empty object collection.
- Mutating command fails after partial state changes.
- Installed Vivado version differs from the reviewed docs.

## Caveats
- Do not duplicate the full UG835 entry.
- Mark uncertain material as `unverified`.

## Example Tcl pattern
```tcl
# This file is about documentation structure, not a Tcl flow.
```

## Sources
- Local repository convention for `docs/api_refs/vivado/method_cards`
