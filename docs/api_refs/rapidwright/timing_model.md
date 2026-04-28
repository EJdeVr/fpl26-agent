# Timing Model

## Scope
Approximate timing, critical-path extraction, and candidate ranking before Vivado signoff.

## Verified classes and methods

### TimingManager
- `TimingManager(Design)`
- `TimingManager.getTimingGraph()`
- `TimingManager.getTimingModel()`
- `TimingManager.calculateArrivalRequiredTimes()`
- `TimingManager.calculateCriticality(...)`
- `TimingManager.getCriticalPathInfo(...)`
- `TimingManager.getSamplePathDelayInfo(...)`
- `TimingManager.getTimingRequirementPs()`
- `TimingManager.setTimingRequirementPs(float)`

### TimingGraph
- `TimingGraph(Design)`
- `TimingGraph.build(boolean isPartialRouting, Collection<Net> targetNets)`
- `TimingGraph.addNetDelayEdges(Net)`
- `TimingGraph.getDelay(GraphPath<TimingVertex, TimingEdge>)`
- `TimingGraph.setTimingRequirement(float)`

### TimingModel
- `TimingModel(Device)`
- `TimingModel.build()`
- `TimingModel.calcDelay(SitePinInst startPinInst, SitePinInst endPinInst, Net net)`
- `TimingModel.calcDelay(SitePinInst startPinInst, SitePinInst endPinInst, BELPin sourceBELPin, BELPin sinkBELPin, Net net)`
- `TimingModel.calcDelay(TimingGroup)`
- `TimingModel.calcDelay(List<TimingGroup>)`

## Official example
- `ReportTimingExample` shows:
  - `Design design = Design.readCheckpoint(...)`
  - `TimingManager tim = new TimingManager(design)`
  - `tim.getTimingGraph().getMaxDelayPath()`

## How to use it in this project
- Rank ECO candidates before sending them to Vivado.
- Estimate net delay deltas for moved sinks or replicated-driver clusters.
- Extract worst-path proxies and critical connections.
- Use geometry and fanout features alongside timing estimates, not instead of them.

## What it is good at
- Fast approximate delay on UltraScale+.
- Candidate screening and directional ranking.
- Timing-driven routing support in `RWRoute`.

## What it is not
- Not hold analysis.
- Not pulse-width analysis.
- Not final signoff.
- Not a substitute for Vivado timing on clocking or hard-block corner cases.

## Important official caveats
- RapidWright docs explicitly say RWRoute does not estimate hold time.
- FAQ notes the lightweight timing model is for UltraScale+ devices.
- Official timing paper describes the model as slightly pessimistic and lightweight, not exact.

## Search tags
`TimingManager` `TimingGraph` `TimingModel` `calcDelay` `critical path`

## Sources
- Report Timing example: https://www.rapidwright.io/docs/ReportTimingExample.html
- `TimingManager` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/timing/TimingManager.html
- `TimingGraph` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/timing/TimingGraph.html
- `TimingModel` Javadoc: https://www.rapidwright.io/javadoc/com/xilinx/rapidwright/timing/TimingModel.html
- FAQ: https://www.rapidwright.io/docs/FAQ.html
- RapidWright publications: https://www.rapidwright.io/docs/Papers.html
- FPT 2019 timing model paper: https://www.rapidwright.io/docs/_downloads/7993b849dc7f0b56a86bea10a1b11cf5/FPT19-TimingModel.pdf
