package com.fpl26.rw;

import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;

import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

final class BranchStep {
    final Node upstreamNode;
    final PIP pip;

    BranchStep(Node upstreamNode, PIP pip) {
        this.upstreamNode = upstreamNode;
        this.pip = pip;
    }
}

final class RoutedNetGraph {
    final Map<Node, BranchStep> upstreamByDownstream;
    final boolean ambiguous;
    final int pipsInspected;

    RoutedNetGraph(Net net) {
        Map<Node, BranchStep> steps = new HashMap<>();
        boolean hasAmbiguousStep = false;
        int inspected = 0;
        List<PIP> pips = net == null ? null : net.getPIPs();
        if (pips != null) {
            for (PIP pip : pips) {
                inspected++;
                Node upstreamNode = pip.isReversed() ? pip.getEndNode() : pip.getStartNode();
                Node downstreamNode = pip.isReversed() ? pip.getStartNode() : pip.getEndNode();
                if (upstreamNode == null || downstreamNode == null) {
                    continue;
                }
                BranchStep previous = steps.put(
                    downstreamNode,
                    new BranchStep(upstreamNode, pip)
                );
                if (previous != null && !previous.upstreamNode.equals(upstreamNode)) {
                    hasAmbiguousStep = true;
                }
            }
        }
        this.upstreamByDownstream = Collections.unmodifiableMap(steps);
        this.ambiguous = hasAmbiguousStep;
        this.pipsInspected = inspected;
    }
}
