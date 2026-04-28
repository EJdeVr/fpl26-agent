# One card per important class or operation

This file exists only to mirror the requested folder sketch literally.

## Actual cards
- [`design_checkpoint_io.md`](./design_checkpoint_io.md)
- [`device_navigation.md`](./device_navigation.md)
- [`physical_cells_and_nets.md`](./physical_cells_and_nets.md)
- [`edif_hierarchy_and_pins.md`](./edif_hierarchy_and_pins.md)
- [`placement_and_move_checks.md`](./placement_and_move_checks.md)
- [`site_local_routing.md`](./site_local_routing.md)
- [`ecotools_connect_disconnect.md`](./ecotools_connect_disconnect.md)
- [`partial_router.md`](./partial_router.md)
- [`timing_estimation.md`](./timing_estimation.md)
- [`fanout_replication.md`](./fanout_replication.md)

## Format
Each real card follows the required sections:
- `Purpose`
- `Project use`
- `Relevant RapidWright classes / methods / packages`
- `Contract`
- `Input objects`
- `Output objects`
- `Side effects`
- `Failure modes`
- `Caveats`
- `Example pattern`
- `Sources`

## Contract format
Use the shared conventions in [`../../CONTRACTS.md`](../../CONTRACTS.md).

### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `design` | `com.xilinx.rapidwright.design.Design` | as needed | verified/partial | State whether placed, routed, or timing-initialized state is required. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `result` | exact Java return type | verified/partial | Include null/empty behavior if known. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `Class.method` | `method(ArgType arg)` | `ReturnType` | verified/partial/unverified | `read_only` or mutation labels. |
