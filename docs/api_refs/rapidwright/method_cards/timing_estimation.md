# Timing estimation and critical-path extraction

## Purpose
Estimate net/path delay and extract critical-path information for diagnostics and optional sandbox comparison.

## Project use
Not a clustered-replication planner ranking signal. Use structural ranking for planner selection, and use RapidWright timing only as pruning/diagnostic evidence or as a symmetric post-edit/post-repair sandbox proxy.

## Relevant RapidWright classes / methods / packages
- `com.xilinx.rapidwright.timing.TimingManager`
- `TimingManager.getTimingGraph()`
- `TimingManager.getTimingModel()`
- `TimingManager.calculateArrivalRequiredTimes()`
- `TimingGraph.build(...)`
- `TimingGraph.getMaxDelayPath()`
- `TimingGraph.getTimingPath(String, String)`
- `TimingGraph.getTimingEdgeOfPath(List<String>)`
- `TimingGraph.getDelay(...)`
- `TimingModel.calcDelay(...)`
- Official example: `ReportTimingExample`

## Contract
### Inputs
| Field | Java type | Required | Status | Notes |
| --- | --- | --- | --- | --- |
| `design` | `com.xilinx.rapidwright.design.Design` | yes | verified | Routed or partially routed design. |
| `src_pin` | timing/physical pin object | as needed | partial | Exact type depends on `calcDelay(...)` overload in use. |
| `sink_pin` | timing/physical pin object | as needed | partial | Check installed Javadoc/source before coding exact overload. |
| `net` | `com.xilinx.rapidwright.design.Net` | as needed | partial | Used by delay calculation examples. |

### Outputs
| Field | Java type | Status | Notes |
| --- | --- | --- | --- |
| `timing_manager` | `TimingManager` | verified | Entry point for model/graph access. |
| `timing_graph` | `TimingGraph` | verified | Critical-path proxy and graph data. |
| `timing_model` | `TimingModel` | verified | Approximate delay model. |
| `estimated_delay` | `float`/numeric | verified | Approximate only; not signoff. |

### Primitive contracts
| API | Signature | Returns | Status | Side effects |
| --- | --- | --- | --- | --- |
| `TimingManager` | `new TimingManager(Design)` | `TimingManager` | verified | builds/owns timing analysis state |
| `TimingManager.getTimingGraph` | `getTimingGraph()` | `TimingGraph` | verified | `read_only` after construction |
| `TimingManager.getTimingModel` | `getTimingModel()` | `TimingModel` | verified | `read_only` |
| `TimingManager.calculateArrivalRequiredTimes` | `calculateArrivalRequiredTimes()` | updated timing data | verified | mutates timing-analysis state |
| `TimingGraph.getMaxDelayPath` | `getMaxDelayPath()` | critical graph path | verified | `read_only` after timing graph construction |
| `TimingGraph.getTimingPath` | `getTimingPath(String, String)` | graph path between named timing pins | verified | `read_only` after timing graph construction |
| `TimingGraph.getTimingEdgeOfPath` | `getTimingEdgeOfPath(List<String>)` | timing edges for an ordered named-pin skeleton | verified | `read_only`; prints debug text, so worker wrappers must suppress stdout/stderr |
| `TimingGraph.getDelay` | `getDelay(...)` | numeric delay | verified | `read_only` |
| `TimingModel.calcDelay` | `calcDelay(...)` | numeric delay | verified | `read_only` |

## Input objects
- Routed or partially routed `Design`
- Optional specific nets, pins, or paths to score

## Output objects
- Approximate path/net delays
- Critical-path proxies
- Diagnostic/sandbox comparison features

## Side effects
- Builds and updates RapidWright timing-analysis state.
- Does not mutate implementation placement/routing.

## Failure modes
- Timing model lacks hold-time estimation.
- Timing proxy disagrees with Vivado signoff.
- Partially routed candidates produce misleading estimates.

## Caveats
- Approximate only.
- Official docs explicitly state no hold-time estimation.
- Use Vivado for final timing truth.
- Do not use `getMaxDelayPath()` as the optional generic sandbox selector; the sandbox should compare paired no-op/edit delays on the worker-level Vivado critical-path skeletons.

## Example pattern
```java
TimingManager tm = new TimingManager(design);
tm.calculateArrivalRequiredTimes();
float delay = tm.getTimingGraph().getDelay(tm.getTimingGraph().getMaxDelayPath());
```

Sandbox skeleton pattern:
```java
TimingManager tm = new TimingManager(design, null, config, null, boundedNets, true);
tm.calculateArrivalRequiredTimes();
List<TimingEdge> edges = tm.getTimingGraph().getTimingEdgeOfPath(orderedPinNames);
float delay = 0.0f;
for (TimingEdge edge : edges) {
    delay += edge.getDelay();
}
```

## Sources
- https://www.rapidwright.io/docs/ReportTimingExample.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/timing/TimingManager.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/timing/TimingGraph.html
- https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/timing/TimingModel.html
- https://www.rapidwright.io/docs/_downloads/7993b849dc7f0b56a86bea10a1b11cf5/FPT19-TimingModel.pdf
