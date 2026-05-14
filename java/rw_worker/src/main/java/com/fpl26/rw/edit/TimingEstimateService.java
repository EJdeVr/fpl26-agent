package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.LogicalPin;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.TimingEstimateModels.BoundaryInputDelayEstimate;
import com.fpl26.rw.edit.TimingEstimateModels.BoundaryInputTimingEvidence;
import com.fpl26.rw.edit.TimingEstimateModels.CandidateDriverEndpoint;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitNetTimingEstimate;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitSinkTimingEstimate;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitTimingEstimate;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitTimingRequest;
import com.fpl26.rw.edit.TimingEstimateModels.TimingCalculationFailureSample;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.BELPin;
import com.xilinx.rapidwright.device.Device;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.timing.TimingModel;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

import static com.fpl26.rw.edit.SinkRecovery.safeSitePinFromLogicalPin;
import static com.fpl26.rw.edit.SinkRecovery.sitePinFromPhysicalMapping;

public final class TimingEstimateService {
    private final Map<String, TimingModel> timingModelByDevice = new ConcurrentHashMap<>();

    /**
     * Computes comparative TimingModel evidence for immutable pre-apply planner candidates.
     */
    public DriverSplitTimingEstimate estimateDriverSplit(
        Design design,
        DriverSplitTimingRequest request
    ) {
        BoundaryInputTimingEvidence boundaryEvidence = summarizeBoundaryEvidence(
            request == null ? List.of() : request.boundaryInputNetEvidence
        );
        if (design == null || request == null) {
            return unavailableEstimate(
                design,
                request,
                boundaryEvidence,
                TimingEstimateModels.MODEL_STATUS_INCOMPLETE,
                "missing_design_or_request"
            );
        }

        String cacheKey = timingModelCacheKey(design);
        TimingModel timingModel;
        try {
            timingModel = timingModelForDesign(design);
        } catch (RuntimeException exc) {
            return unavailableEstimate(
                design,
                request,
                boundaryEvidence,
                TimingEstimateModels.MODEL_STATUS_UNAVAILABLE,
                "timing_model_unavailable: " + exc.getMessage()
            );
        }

        EstimateState state = new EstimateState(boundaryEvidence);
        state.boundaryEvidence = estimateBoundaryInputs(
            design,
            request,
            timingModel,
            state,
            boundaryEvidence
        );
        SitePinInst originalDriver = resolveOriginalDriverPin(request);
        if (request.sourceNet == null) {
            state.unresolvedSourceNetCount++;
            state.addOutputReason("source_net_unresolved");
        }
        if (originalDriver == null) {
            state.addOutputReason("source_driver_pin_unresolved");
        }
        if (request.originalSinkPins.isEmpty()) {
            state.addOutputReason("original_sink_pins_empty");
        }

        Map<String, MovedSinkAssignment> movedAssignments =
            movedSinkAssignments(request, state);
        Map<String, NetAccumulator> netAccumulators = new LinkedHashMap<>();
        for (String sinkPinName : request.originalSinkPins) {
            MovedSinkAssignment assignment = movedAssignments.get(sinkPinName);
            String groupId = assignment == null ? "original" : assignment.groupId;
            String replicaId = assignment == null ? "" : assignment.replicaId;
            PlacementTarget target = assignment == null ? null : assignment.target;
            SitePinInst sinkPin = resolveSinkPin(design, request.sourceNet, sinkPinName);
            Double originalDelay = null;
            Double candidateDelay = null;
            List<String> sinkReasons = new ArrayList<>();

            if (originalDriver == null || sinkPin == null) {
                state.unresolvedOriginalPinCount++;
                addMissingPinReason(sinkReasons, originalDriver, sinkPin, "original");
                state.addOutputReason(firstReason(sinkReasons));
            } else {
                originalDelay = calcDelay(
                    timingModel,
                    originalDriver,
                    sinkPin,
                    sourceBelPin(request.sourceDriverCell, request.sourceDriverPin, originalDriver),
                    safeBelPin(sinkPin),
                    request.sourceNet,
                    state,
                    "original"
                );
                if (originalDelay == null) {
                    sinkReasons.add("original_delay_unavailable");
                }
            }

            SitePinInst candidateDriver = assignment == null
                ? originalDriver
                : resolveReplicaDriverPin(design, request, assignment, originalDriver);
            Net candidateNet = assignment == null
                ? request.sourceNet
                : candidateNetForAssignment(request, assignment);
            if (candidateDriver == null || sinkPin == null) {
                state.unresolvedCandidatePinCount++;
                addMissingPinReason(sinkReasons, candidateDriver, sinkPin, "candidate");
                state.addOutputReason(firstReason(sinkReasons));
            } else {
                candidateDelay = calcDelay(
                    timingModel,
                    candidateDriver,
                    sinkPin,
                    assignment == null
                        ? sourceBelPin(request.sourceDriverCell, request.sourceDriverPin, candidateDriver)
                        : assignment.sourceBELPin,
                    safeBelPin(sinkPin),
                    candidateNet,
                    state,
                    "candidate"
                );
                if (candidateDelay == null) {
                    sinkReasons.add("candidate_delay_unavailable");
                }
            }

            String status = originalDelay != null && candidateDelay != null
                ? "estimated"
                : TimingEstimateModels.MODEL_STATUS_INCOMPLETE;
            DriverSplitSinkTimingEstimate sinkEstimate =
                new DriverSplitSinkTimingEstimate(
                    sinkPinName,
                    groupId,
                    replicaId,
                    sitePinIdentity(originalDriver),
                    sitePinIdentity(candidateDriver),
                    originalDelay,
                    candidateDelay,
                    sinkPinName.equals(request.criticalSinkPin),
                    status,
                    firstReason(sinkReasons)
                );
            state.sinkEstimates.add(sinkEstimate);
            netAccumulators.computeIfAbsent(
                groupId + "\n" + replicaId,
                ignored -> new NetAccumulator(groupId, replicaId, target, sitePinIdentity(candidateDriver))
            ).add(sinkEstimate);
        }
        estimateCandidateOnlySinks(design, request, timingModel, state, netAccumulators);

        for (NetAccumulator accumulator : netAccumulators.values()) {
            state.netEstimates.add(accumulator.toEstimate(request.criticalSinkPin));
        }

        String modelStatus = state.modelStatus();
        String modelStatusReason = state.modelStatusReason();
        return new DriverSplitTimingEstimate(
            modelStatus,
            modelStatusReason,
            baselineStatus(request, originalDriver, state),
            state.outputModelStatus(),
            state.boundaryModelStatus(),
            state.equivalentDriverStatus(request),
            state.timingConfidence(),
            safePartName(design),
            safeDeviceName(design),
            cacheKey,
            request.sourceDriverCell == null ? "" : request.sourceDriverCell.getName(),
            request.sourceDriverPin,
            request.sourceNet == null ? "" : request.sourceNet.getName(),
            request.criticalSinkPin,
            request.originalSinkPins.size(),
            movedAssignments.size(),
            state.unresolvedSourceNetCount,
            state.unresolvedOriginalPinCount,
            state.unresolvedCandidatePinCount,
            state.boundaryEvidence.unresolvedNetCount,
            state.timingCalculationFailureCount,
            state.duplicateMovedSinkCount,
            state.boundaryEvidence,
            state.sinkEstimates,
            state.netEstimates,
            state.timingCalculationFailureSamples
        );
    }

    private TimingModel timingModelForDesign(Design design) {
        Device device = design.getDevice();
        if (device == null) {
            throw new IllegalArgumentException("design device is unavailable");
        }
        String cacheKey = timingModelCacheKey(design);
        TimingModel cached = timingModelByDevice.get(cacheKey);
        if (cached != null) {
            return cached;
        }
        synchronized (timingModelByDevice) {
            cached = timingModelByDevice.get(cacheKey);
            if (cached != null) {
                return cached;
            }
            TimingModel model = new TimingModel(device);
            model.build();
            timingModelByDevice.put(cacheKey, model);
            return model;
        }
    }

    public static String timingModelCacheKey(Design design) {
        if (design == null) {
            return "";
        }
        String partName = safePartName(design);
        String deviceName = safeDeviceName(design);
        if (!partName.isEmpty() && !deviceName.isEmpty()) {
            return partName + "|" + deviceName;
        }
        return !partName.isEmpty() ? partName : deviceName;
    }

    private static DriverSplitTimingEstimate unavailableEstimate(
        Design design,
        DriverSplitTimingRequest request,
        BoundaryInputTimingEvidence boundaryEvidence,
        String modelStatus,
        String reason
    ) {
        return new DriverSplitTimingEstimate(
            modelStatus,
            safeString(reason),
            TimingEstimateModels.BASELINE_STATUS_NOT_RUN,
            TimingEstimateModels.MODEL_STATUS_INCOMPLETE,
            boundaryEvidence.unresolvedNetCount > 0
                ? TimingEstimateModels.MODEL_STATUS_INCOMPLETE
                : TimingEstimateModels.MODEL_STATUS_COMPLETE,
            request != null && request.hasEquivalentDriverEvidenceRequest()
                ? TimingEstimateModels.MODEL_STATUS_INCOMPLETE
                : TimingEstimateModels.MODEL_STATUS_UNAVAILABLE,
            "unavailable",
            safePartName(design),
            safeDeviceName(design),
            timingModelCacheKey(design),
            request == null || request.sourceDriverCell == null ? "" : request.sourceDriverCell.getName(),
            request == null ? "" : request.sourceDriverPin,
            request == null || request.sourceNet == null ? "" : request.sourceNet.getName(),
            request == null ? "" : request.criticalSinkPin,
            request == null ? 0 : request.originalSinkPins.size(),
            0,
            request == null || request.sourceNet == null ? 1 : 0,
            0,
            0,
            boundaryEvidence.unresolvedNetCount,
            0,
            0,
            boundaryEvidence,
            List.of(),
            List.of(),
            List.of()
        );
    }

    private static String baselineStatus(
        DriverSplitTimingRequest request,
        SitePinInst originalDriver,
        EstimateState state
    ) {
        if (
            request == null
                || request.sourceNet == null
                || originalDriver == null
                || request.originalSinkPins.isEmpty()
                || state == null
                || state.unresolvedSourceNetCount > 0
                || state.unresolvedOriginalPinCount > 0
                || state.originalTimingCalculationFailureCount > 0
        ) {
            return TimingEstimateModels.BASELINE_STATUS_PRE_APPLY_BASELINE_INCOMPLETE;
        }
        return TimingEstimateModels.BASELINE_STATUS_PRE_APPLY_CURRENT_TOPOLOGY;
    }

    private static Map<String, MovedSinkAssignment> movedSinkAssignments(
        DriverSplitTimingRequest request,
        EstimateState state
    ) {
        Map<String, MovedSinkAssignment> assignments = new LinkedHashMap<>();
        Set<String> duplicates = new LinkedHashSet<>();
        List<SinkGroup> groups = request == null ? List.of() : request.movedSinkGroups;
        List<PlacementTarget> targets = request == null
            ? List.of()
            : request.replicaPlacementTargets;
        for (int index = 0; index < groups.size(); index++) {
            SinkGroup group = groups.get(index);
            PlacementTarget target = index < targets.size() ? targets.get(index) : null;
            String replicaId = target == null || target.replicaId.isEmpty()
                ? "replica_" + index
                : target.replicaId;
            CandidateDriverEndpoint explicitDriver = request == null
                ? null
                : request.candidateDriverForGroup(group.groupId, replicaId);
            for (String sinkPin : group.sinkPins) {
                if (assignments.containsKey(sinkPin)) {
                    duplicates.add(sinkPin);
                    continue;
                }
                assignments.put(
                    sinkPin,
                    new MovedSinkAssignment(
                        group.groupId,
                        replicaId,
                        index,
                        target,
                        explicitDriver
                    )
                );
            }
        }
        if (!duplicates.isEmpty()) {
            state.duplicateMovedSinkCount += duplicates.size();
            state.addOutputReason("duplicate_moved_sink_pin");
        }
        return assignments;
    }

    private static void estimateCandidateOnlySinks(
        Design design,
        DriverSplitTimingRequest request,
        TimingModel timingModel,
        EstimateState state,
        Map<String, NetAccumulator> netAccumulators
    ) {
        if (
            design == null
                || request == null
                || timingModel == null
                || request.candidateOnlySinkPinsByGroupId.isEmpty()
        ) {
            return;
        }
        for (Map.Entry<String, List<String>> entry
            : request.candidateOnlySinkPinsByGroupId.entrySet()) {
            String groupId = safeString(entry.getKey());
            CandidateDriverEndpoint endpoint = request.candidateDriverForGroup(groupId, groupId);
            if (endpoint == null) {
                state.addEquivalentDriverReason("equivalent_driver_candidate_driver_unresolved");
                continue;
            }
            SitePinInst candidateDriver = resolveCellLogicalPin(
                endpoint.driverCell,
                endpoint.driverPin
            );
            if (candidateDriver == null && endpoint.candidateNet != null) {
                candidateDriver = endpoint.candidateNet.getSource();
            }
            BELPin candidateBelPin = sourceBelPin(
                endpoint.driverCell,
                endpoint.driverPin,
                candidateDriver
            );
            Net candidateNet = endpoint.candidateNet;
            for (String sinkPinName : entry.getValue()) {
                SitePinInst sinkPin = resolveSinkPin(design, candidateNet, sinkPinName);
                List<String> reasons = new ArrayList<>();
                if (candidateDriver == null) {
                    reasons.add("equivalent_driver_candidate_driver_pin_unresolved");
                }
                if (candidateNet == null) {
                    reasons.add("equivalent_driver_candidate_net_unresolved");
                }
                if (sinkPin == null) {
                    reasons.add("equivalent_driver_candidate_only_sink_pin_unresolved");
                }
                Double candidateDelay = null;
                if (candidateDriver != null && sinkPin != null && candidateNet != null) {
                    candidateDelay = calcDelay(
                        timingModel,
                        candidateDriver,
                        sinkPin,
                        candidateBelPin,
                        safeBelPin(sinkPin),
                        candidateNet,
                        state,
                        "equivalent_driver_candidate_only"
                    );
                    if (candidateDelay == null) {
                        reasons.add("equivalent_driver_candidate_only_delay_unavailable");
                    }
                }
                if (candidateDelay == null) {
                    state.addEquivalentDriverReason(firstReason(reasons));
                }
                DriverSplitSinkTimingEstimate sinkEstimate =
                    new DriverSplitSinkTimingEstimate(
                        sinkPinName,
                        groupId,
                        groupId,
                        "",
                        sitePinIdentity(candidateDriver),
                        null,
                        candidateDelay,
                        false,
                        candidateDelay == null
                            ? TimingEstimateModels.MODEL_STATUS_INCOMPLETE
                            : "candidate_only_estimated",
                        candidateDelay == null ? firstReason(reasons) : ""
                    );
                state.sinkEstimates.add(sinkEstimate);
                String candidateDriverIdentity = sitePinIdentity(candidateDriver);
                netAccumulators.computeIfAbsent(
                    groupId + "\n" + groupId,
                    ignored -> new NetAccumulator(
                        groupId,
                        groupId,
                        null,
                        candidateDriverIdentity
                    )
                ).add(sinkEstimate);
            }
        }
    }

    private static Double calcDelay(
        TimingModel model,
        SitePinInst startPin,
        SitePinInst endPin,
        BELPin sourceBELPin,
        BELPin sinkBELPin,
        Net net,
        EstimateState state,
        String scope
    ) {
        if (model == null || startPin == null || endPin == null || net == null) {
            return null;
        }
        try {
            float delay;
            synchronized (model) {
                if (sourceBELPin != null && sinkBELPin != null) {
                    delay = model.calcDelay(startPin, endPin, sourceBELPin, sinkBELPin, net);
                } else {
                    delay = model.calcDelay(startPin, endPin, net);
                }
            }
            if (!Float.isFinite(delay) || delay < 0.0f) {
                state.recordTimingCalculationFailure(
                    scope,
                    startPin,
                    endPin,
                    "",
                    "",
                    scope + "_delay_non_finite"
                );
                return null;
            }
            return roundedMetric((double) delay);
        } catch (RuntimeException exc) {
            state.recordTimingCalculationFailure(
                scope,
                startPin,
                endPin,
                exc.getClass().getName(),
                safeString(exc.getMessage()),
                scope + "_timing_model_calc_failed"
            );
            return null;
        }
    }

    private static SitePinInst resolveOriginalDriverPin(DriverSplitTimingRequest request) {
        if (request == null) {
            return null;
        }
        if (request.sourceNet != null && request.sourceNet.getSource() != null) {
            return request.sourceNet.getSource();
        }
        return resolveCellLogicalPin(request.sourceDriverCell, request.sourceDriverPin);
    }

    private static SitePinInst resolveSinkPin(
        Design design,
        Net sourceNet,
        String sinkPinName
    ) {
        if (sinkPinName == null || sinkPinName.isEmpty()) {
            return null;
        }
        LogicalPin logicalPin = LogicalPin.from(sinkPinName);
        if (logicalPin != null && design != null) {
            Cell sinkCell = design.getCell(logicalPin.cellName);
            SitePinInst resolved = resolveCellLogicalPin(sinkCell, logicalPin.pinName);
            if (resolved != null) {
                return resolved;
            }
        }
        if (sourceNet == null || sourceNet.getSinkPins() == null) {
            return null;
        }
        String leaf = leafName(sinkPinName);
        for (SitePinInst candidate : sourceNet.getSinkPins()) {
            if (sitePinMatches(candidate, sinkPinName, leaf)) {
                return candidate;
            }
        }
        return null;
    }

    private static SitePinInst resolveCellLogicalPin(Cell cell, String pinName) {
        String leafPin = leafName(pinName);
        if (cell == null || leafPin.isEmpty()) {
            return null;
        }
        SitePinInst pin = safeSitePinFromLogicalPin(cell, leafPin);
        if (pin != null) {
            return pin;
        }
        return sitePinFromPhysicalMapping(cell, leafPin);
    }

    private static SitePinInst resolveReplicaDriverPin(
        Design design,
        DriverSplitTimingRequest request,
        MovedSinkAssignment assignment,
        SitePinInst originalDriver
    ) {
        if (assignment != null && assignment.explicitDriver != null) {
            SitePinInst explicitPin = resolveCellLogicalPin(
                assignment.explicitDriver.driverCell,
                assignment.explicitDriver.driverPin
            );
            if (explicitPin == null && assignment.explicitDriver.candidateNet != null) {
                explicitPin = assignment.explicitDriver.candidateNet.getSource();
            }
            assignment.sourceBELPin = sourceBelPin(
                assignment.explicitDriver.driverCell,
                assignment.explicitDriver.driverPin,
                explicitPin
            );
            return explicitPin;
        }
        if (design == null || request == null || assignment == null || assignment.target == null) {
            return null;
        }
        Site site = assignment.target.resolveSite(design);
        BEL bel = assignment.target.resolveBel(design);
        if (site == null || bel == null) {
            return null;
        }
        String logicalPin = leafName(request.sourceDriverPin);
        String physicalPin = physicalPinMapping(request.sourceDriverCell, logicalPin);
        if (physicalPin.isEmpty()) {
            physicalPin = logicalPin;
        }
        BELPin belPin = bel.getPin(physicalPin);
        if (belPin == null && originalDriver != null && safeBelPin(originalDriver) != null) {
            belPin = bel.getPin(safeBelPin(originalDriver).getName());
        }
        assignment.sourceBELPin = belPin;
        String sitePinName = belPin == null ? "" : safeString(belPin.getConnectedSitePinName());
        if (sitePinName.isEmpty() && originalDriver != null) {
            sitePinName = firstNonEmpty(originalDriver.getName(), originalDriver.getSitePinName());
        }
        if (sitePinName.isEmpty()) {
            return null;
        }
        SiteInst siteInst = detachedTimingSiteInst(site);
        return timingSitePin(true, sitePinName, siteInst, request.sourceNet);
    }

    private static Net candidateNetForAssignment(
        DriverSplitTimingRequest request,
        MovedSinkAssignment assignment
    ) {
        if (
            assignment != null
                && assignment.explicitDriver != null
                && assignment.explicitDriver.candidateNet != null
        ) {
            return assignment.explicitDriver.candidateNet;
        }
        return request == null ? null : request.sourceNet;
    }

    private static BELPin sourceBelPin(Cell sourceCell, String sourcePinName, SitePinInst sitePin) {
        BELPin fromSitePin = safeBelPin(sitePin);
        if (fromSitePin != null) {
            return fromSitePin;
        }
        if (sourceCell == null || sourceCell.getBEL() == null) {
            return null;
        }
        String logicalPin = leafName(sourcePinName);
        String physicalPin = physicalPinMapping(sourceCell, logicalPin);
        if (physicalPin.isEmpty()) {
            physicalPin = logicalPin;
        }
        try {
            return physicalPin.isEmpty() ? null : sourceCell.getBEL().getPin(physicalPin);
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static BELPin safeBelPin(SitePinInst pin) {
        if (pin == null) {
            return null;
        }
        try {
            return pin.getBELPin();
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static String physicalPinMapping(Cell cell, String logicalPinName) {
        if (cell == null || logicalPinName == null || logicalPinName.isEmpty()) {
            return "";
        }
        try {
            String value = cell.getPhysicalPinMapping(logicalPinName);
            return value == null ? "" : value;
        } catch (RuntimeException exc) {
            return "";
        }
    }

    private static boolean sitePinMatches(SitePinInst candidate, String fullName, String leaf) {
        if (candidate == null) {
            return false;
        }
        if (fullName.equals(candidate.getName())
            || fullName.equals(candidate.getSitePinName())
            || fullName.equals(candidate.toString())) {
            return true;
        }
        String siteName = safeString(candidate.getSiteInstName());
        return !siteName.isEmpty()
            && (
                fullName.equals(siteName + "/" + candidate.getName())
                    || fullName.equals(siteName + "/" + candidate.getSitePinName())
                    || leaf.equals(candidate.getName())
                    || leaf.equals(candidate.getSitePinName())
            );
    }

    private static BoundaryInputTimingEvidence summarizeBoundaryEvidence(
        List<Map<String, Object>> boundaryInputNetEvidence
    ) {
        BoundaryAccumulator accumulator = new BoundaryAccumulator();
        for (Map<String, Object> item : boundaryInputNetEvidence) {
            summarizeBoundaryMap(item, accumulator);
        }
        return accumulator.toEvidence();
    }

    private static BoundaryInputTimingEvidence estimateBoundaryInputs(
        Design design,
        DriverSplitTimingRequest request,
        TimingModel timingModel,
        EstimateState state,
        BoundaryInputTimingEvidence summary
    ) {
        if (
            design == null
                || request == null
                || timingModel == null
                || request.boundaryInputNetEvidence.isEmpty()
        ) {
            return summary;
        }
        List<Map<String, Object>> boundaryMaps =
            flattenedBoundaryEvidence(request.boundaryInputNetEvidence);
        if (boundaryMaps.isEmpty()) {
            return summary;
        }
        BoundaryDelayAccumulator accumulator = new BoundaryDelayAccumulator(summary);
        for (Map<String, Object> item : boundaryMaps) {
            String pinName = stringField(item, "pin", "pin_name", "source_pin");
            String netName = stringField(item, "net", "net_name", "physical_net", "logical_net");
            boolean unresolvedByEvidence =
                Boolean.TRUE.equals(item.get("unresolved"))
                    || Boolean.FALSE.equals(item.get("resolved_net"));
            List<PlacementTarget> targets = boundaryTargets(request, item);
            if (targets.isEmpty()) {
                accumulator.addUnresolvedNetIfNeeded(!unresolvedByEvidence);
                state.addBoundaryReason("boundary_target_unresolved");
                accumulator.addEstimate(new BoundaryInputDelayEstimate(
                    pinName,
                    netName,
                    "",
                    stringField(item, "target_site"),
                    stringField(item, "target_bel"),
                    "",
                    "",
                    null,
                    TimingEstimateModels.MODEL_STATUS_INCOMPLETE,
                    "boundary_target_unresolved"
                ));
                continue;
            }
            for (PlacementTarget target : targets) {
                Net net = unresolvedByEvidence || netName.isEmpty()
                    ? null
                    : design.getNet(netName);
                SitePinInst sourcePin = net == null ? null : net.getSource();
                BoundarySinkPin sinkPin = resolveReplicaBoundarySinkPin(
                    design,
                    request.sourceDriverCell,
                    pinName,
                    target,
                    net
                );
                List<String> reasons = new ArrayList<>();
                if (unresolvedByEvidence || net == null) {
                    reasons.add("boundary_net_unresolved");
                    accumulator.addUnresolvedNetIfNeeded(!unresolvedByEvidence);
                }
                if (sourcePin == null) {
                    reasons.add("boundary_source_pin_unresolved");
                }
                if (sinkPin.sitePin == null) {
                    reasons.add("boundary_replica_sink_pin_unresolved");
                }
                Double delay = null;
                if (net != null && sourcePin != null && sinkPin.sitePin != null) {
                    delay = calcDelay(
                        timingModel,
                        sourcePin,
                        sinkPin.sitePin,
                        safeBelPin(sourcePin),
                        sinkPin.belPin,
                        net,
                        state,
                        "boundary_input"
                    );
                    if (delay == null) {
                        reasons.add("boundary_input_delay_unavailable");
                    }
                } else {
                    state.addBoundaryReason(firstReason(reasons));
                }
                boolean estimated = delay != null;
                accumulator.addEstimate(new BoundaryInputDelayEstimate(
                    pinName,
                    netName,
                    target.replicaId,
                    target.site,
                    target.bel,
                    sitePinIdentity(sourcePin),
                    sitePinIdentity(sinkPin.sitePin),
                    delay,
                    estimated ? "estimated" : TimingEstimateModels.MODEL_STATUS_INCOMPLETE,
                    estimated ? "" : firstReason(reasons)
                ));
                if (estimated) {
                    accumulator.addDelay(delay);
                }
            }
        }
        return accumulator.toEvidence();
    }

    private static void summarizeBoundaryMap(
        Map<String, Object> item,
        BoundaryAccumulator accumulator
    ) {
        if (item == null || item.isEmpty()) {
            return;
        }
        Object nested = item.get("boundary_input_net_evidence");
        if (nested instanceof List<?> nestedList) {
            for (Object nestedItem : nestedList) {
                if (nestedItem instanceof Map<?, ?> nestedMap) {
                    summarizeBoundaryMap(normalizeMap(nestedMap), accumulator);
                }
            }
            return;
        }
        accumulator.evidenceCount++;
        if (Boolean.TRUE.equals(item.get("unresolved"))
            || Boolean.FALSE.equals(item.get("resolved_net"))) {
            accumulator.unresolvedNetCount++;
        }
        Object routeCost = item.get("route_cost");
        if (routeCost instanceof Number number) {
            accumulator.totalRouteCost += number.doubleValue();
            accumulator.routeCostCount++;
        }
        Object raw = item.get("raw_boundary_evidence");
        if (raw instanceof Map<?, ?> rawMap) {
            Map<String, Object> normalized = normalizeMap(rawMap);
            if (Boolean.FALSE.equals(normalized.get("resolved_net"))) {
                accumulator.unresolvedNetCount++;
            }
        }
    }

    private static List<Map<String, Object>> flattenedBoundaryEvidence(
        List<Map<String, Object>> boundaryInputNetEvidence
    ) {
        List<Map<String, Object>> result = new ArrayList<>();
        for (Map<String, Object> item : boundaryInputNetEvidence) {
            collectBoundaryEvidence(item, result);
        }
        return result;
    }

    private static void collectBoundaryEvidence(
        Map<String, Object> item,
        List<Map<String, Object>> result
    ) {
        if (item == null || item.isEmpty()) {
            return;
        }
        Object nested = item.get("boundary_input_net_evidence");
        if (nested instanceof List<?> nestedList) {
            for (Object nestedItem : nestedList) {
                if (nestedItem instanceof Map<?, ?> nestedMap) {
                    collectBoundaryEvidence(normalizeMap(nestedMap), result);
                }
            }
            return;
        }
        Object boundaryPins = item.get("boundary_pin_evidence");
        if (boundaryPins instanceof List<?> boundaryPinList) {
            for (Object nestedItem : boundaryPinList) {
                if (nestedItem instanceof Map<?, ?> nestedMap) {
                    collectBoundaryEvidence(normalizeMap(nestedMap), result);
                }
            }
            return;
        }
        result.add(new LinkedHashMap<>(item));
    }

    private static List<PlacementTarget> boundaryTargets(
        DriverSplitTimingRequest request,
        Map<String, Object> item
    ) {
        String targetSite = stringField(item, "target_site");
        String targetBel = stringField(item, "target_bel");
        String replicaId = stringField(item, "replica_id");
        List<PlacementTarget> targets = new ArrayList<>();
        for (PlacementTarget target : request.replicaPlacementTargets) {
            boolean siteMatches = targetSite.isEmpty() || targetSite.equals(target.site);
            boolean belMatches = targetBel.isEmpty() || targetBel.equals(target.bel);
            if (siteMatches && belMatches) {
                targets.add(target);
            }
        }
        if (!targets.isEmpty()) {
            return targets;
        }
        if (!targetSite.isEmpty() && !targetBel.isEmpty()) {
            targets.add(new PlacementTarget(replicaId, targetSite, targetBel));
        }
        return targets;
    }

    private static BoundarySinkPin resolveReplicaBoundarySinkPin(
        Design design,
        Cell sourceCell,
        String pinName,
        PlacementTarget target,
        Net net
    ) {
        if (design == null || target == null || pinName == null || pinName.isEmpty()) {
            return BoundarySinkPin.empty();
        }
        Site site = target.resolveSite(design);
        BEL bel = target.resolveBel(design);
        if (site == null || bel == null) {
            return BoundarySinkPin.empty();
        }
        String logicalPin = leafName(pinName);
        String physicalPin = physicalPinMapping(sourceCell, logicalPin);
        if (physicalPin.isEmpty()) {
            physicalPin = logicalPin;
        }
        BELPin belPin = physicalPin.isEmpty() ? null : bel.getPin(physicalPin);
        if (belPin == null && !logicalPin.isEmpty()) {
            belPin = bel.getPin(logicalPin);
        }
        String sitePinName = belPin == null ? "" : safeString(belPin.getConnectedSitePinName());
        if (sitePinName.isEmpty()) {
            sitePinName = firstNonEmpty(physicalPin, logicalPin);
        }
        if (sitePinName.isEmpty()) {
            return BoundarySinkPin.empty();
        }
        SiteInst siteInst = detachedTimingSiteInst(site);
        return new BoundarySinkPin(timingSitePin(false, sitePinName, siteInst, net), belPin);
    }

    private static SiteInst detachedTimingSiteInst(Site site) {
        if (site == null) {
            return null;
        }
        try {
            SiteInst siteInst = new SiteInst(site.getName(), site.getSiteTypeEnum());
            siteInst.place(site);
            return siteInst;
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static SitePinInst timingSitePin(
        boolean isOutPin,
        String sitePinName,
        SiteInst siteInst,
        Net net
    ) {
        if (siteInst == null || sitePinName == null || sitePinName.isEmpty()) {
            return null;
        }
        if (safeDesign(siteInst) != null) {
            return null;
        }
        try {
            SitePinInst existing = siteInst.getSitePinInst(sitePinName);
            if (existing != null) {
                return existing.isOutPin() == isOutPin ? existing : null;
            }
        } catch (RuntimeException ignored) {
            // Fall through to a synthetic timing-only pin when RapidWright allows it.
        }
        try {
            SitePinInst synthetic = new SitePinInst(isOutPin, sitePinName, siteInst);
            synthetic.setNet(net);
            return synthetic;
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static Design safeDesign(SiteInst siteInst) {
        if (siteInst == null) {
            return null;
        }
        try {
            return siteInst.getDesign();
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static String stringField(Map<String, Object> item, String... keys) {
        if (item == null || keys == null) {
            return "";
        }
        for (String key : keys) {
            Object value = item.get(key);
            if (value instanceof String text && !text.isEmpty()) {
                return text;
            }
        }
        return "";
    }

    private static Map<String, Object> normalizeMap(Map<?, ?> value) {
        Map<String, Object> normalized = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : value.entrySet()) {
            normalized.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return normalized;
    }

    private static void addMissingPinReason(
        List<String> reasons,
        SitePinInst driver,
        SitePinInst sink,
        String prefix
    ) {
        if (driver == null) {
            reasons.add(prefix + "_driver_pin_unresolved");
        }
        if (sink == null) {
            reasons.add(prefix + "_sink_pin_unresolved");
        }
    }

    private static String firstReason(List<String> reasons) {
        for (String reason : reasons) {
            if (reason != null && !reason.isEmpty()) {
                return reason;
            }
        }
        return "";
    }

    private static String sitePinIdentity(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        String site = safeString(pin.getSiteInstName());
        String name = firstNonEmpty(pin.getName(), pin.getSitePinName());
        return site.isEmpty() ? name : site + "/" + name;
    }

    private static String leafName(String pinName) {
        if (pinName == null) {
            return "";
        }
        int index = pinName.lastIndexOf('/');
        return index < 0 ? pinName : pinName.substring(index + 1);
    }

    private static String safePartName(Design design) {
        if (design == null) {
            return "";
        }
        try {
            String partName = design.getPartName();
            return partName == null ? "" : partName;
        } catch (RuntimeException exc) {
            return "";
        }
    }

    private static String safeDeviceName(Design design) {
        if (design == null || design.getDevice() == null) {
            return "";
        }
        try {
            String deviceName = design.getDevice().getName();
            return deviceName == null ? "" : deviceName;
        } catch (RuntimeException exc) {
            return "";
        }
    }

    private static Double roundedMetric(Double value) {
        if (value == null || !Double.isFinite(value)) {
            return null;
        }
        return Math.round(value * 1000.0) / 1000.0;
    }

    private static String firstNonEmpty(String left, String right) {
        if (left != null && !left.isEmpty()) {
            return left;
        }
        return right == null ? "" : right;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static final class MovedSinkAssignment {
        private final String groupId;
        private final String replicaId;
        private final int replicaIndex;
        private final PlacementTarget target;
        private final CandidateDriverEndpoint explicitDriver;
        private BELPin sourceBELPin;

        private MovedSinkAssignment(
            String groupId,
            String replicaId,
            int replicaIndex,
            PlacementTarget target,
            CandidateDriverEndpoint explicitDriver
        ) {
            this.groupId = safeString(groupId);
            this.replicaId = safeString(replicaId);
            this.replicaIndex = replicaIndex;
            this.target = target;
            this.explicitDriver = explicitDriver;
        }
    }

    private static final class BoundarySinkPin {
        private final SitePinInst sitePin;
        private final BELPin belPin;

        private BoundarySinkPin(SitePinInst sitePin, BELPin belPin) {
            this.sitePin = sitePin;
            this.belPin = belPin;
        }

        private static BoundarySinkPin empty() {
            return new BoundarySinkPin(null, null);
        }
    }

    private static final class EstimateState {
        private static final int MAX_FAILURE_SAMPLES = 8;
        private BoundaryInputTimingEvidence boundaryEvidence;
        private final List<DriverSplitSinkTimingEstimate> sinkEstimates = new ArrayList<>();
        private final List<DriverSplitNetTimingEstimate> netEstimates = new ArrayList<>();
        private final Set<String> reasons = new LinkedHashSet<>();
        private final Set<String> outputReasons = new LinkedHashSet<>();
        private final Set<String> boundaryReasons = new LinkedHashSet<>();
        private final Set<String> equivalentDriverReasons = new LinkedHashSet<>();
        private final List<TimingCalculationFailureSample> timingCalculationFailureSamples =
            new ArrayList<>();
        private int unresolvedSourceNetCount = 0;
        private int unresolvedOriginalPinCount = 0;
        private int unresolvedCandidatePinCount = 0;
        private int timingCalculationFailureCount = 0;
        private int originalTimingCalculationFailureCount = 0;
        private int outputTimingCalculationFailureCount = 0;
        private int boundaryTimingCalculationFailureCount = 0;
        private int duplicateMovedSinkCount = 0;

        private EstimateState(BoundaryInputTimingEvidence boundaryEvidence) {
            this.boundaryEvidence = boundaryEvidence;
            if (boundaryEvidence.unresolvedNetCount > 0) {
                addBoundaryReason("boundary_net_unresolved");
            }
        }

        private void addReason(String reason) {
            if (reason != null && !reason.isEmpty()) {
                reasons.add(reason);
            }
        }

        private void addOutputReason(String reason) {
            if (reason != null && !reason.isEmpty()) {
                outputReasons.add(reason);
                addReason(reason);
            }
        }

        private void addBoundaryReason(String reason) {
            if (reason != null && !reason.isEmpty()) {
                boundaryReasons.add(reason);
                addReason(reason);
            }
        }

        private void addEquivalentDriverReason(String reason) {
            if (reason != null && !reason.isEmpty()) {
                equivalentDriverReasons.add(reason);
            }
        }

        private void recordTimingCalculationFailure(
            String scope,
            SitePinInst startPin,
            SitePinInst endPin,
            String exceptionClass,
            String exceptionMessage,
            String reason
        ) {
            String safeScope = safeString(scope);
            timingCalculationFailureCount++;
            if ("boundary_input".equals(safeScope) || safeScope.startsWith("boundary")) {
                boundaryTimingCalculationFailureCount++;
                addBoundaryReason(reason);
            } else {
                outputTimingCalculationFailureCount++;
                if ("original".equals(safeScope)) {
                    originalTimingCalculationFailureCount++;
                }
                if (safeScope.startsWith("equivalent_driver")) {
                    addEquivalentDriverReason(reason);
                }
                addOutputReason(reason);
            }
            if (timingCalculationFailureSamples.size() < MAX_FAILURE_SAMPLES) {
                timingCalculationFailureSamples.add(new TimingCalculationFailureSample(
                    safeScope,
                    sitePinIdentity(startPin),
                    sitePinIdentity(endPin),
                    exceptionClass,
                    exceptionMessage,
                    reason
                ));
            }
        }

        private String outputModelStatus() {
            if (
                unresolvedSourceNetCount > 0
                    || unresolvedOriginalPinCount > 0
                    || unresolvedCandidatePinCount > 0
                    || outputTimingCalculationFailureCount > 0
                    || duplicateMovedSinkCount > 0
                    || !outputReasons.isEmpty()
                    || sinkEstimates.isEmpty()
            ) {
                return TimingEstimateModels.MODEL_STATUS_INCOMPLETE;
            }
            return TimingEstimateModels.MODEL_STATUS_COMPLETE;
        }

        private String boundaryModelStatus() {
            if (
                boundaryEvidence.unresolvedNetCount > 0
                    || boundaryTimingCalculationFailureCount > 0
                    || !boundaryReasons.isEmpty()
            ) {
                return TimingEstimateModels.MODEL_STATUS_INCOMPLETE;
            }
            return TimingEstimateModels.MODEL_STATUS_COMPLETE;
        }

        private String equivalentDriverStatus(DriverSplitTimingRequest request) {
            if (request == null || !request.hasEquivalentDriverEvidenceRequest()) {
                return TimingEstimateModels.MODEL_STATUS_UNAVAILABLE;
            }
            if (!equivalentDriverReasons.isEmpty()) {
                return TimingEstimateModels.MODEL_STATUS_INCOMPLETE;
            }
            return TimingEstimateModels.MODEL_STATUS_COMPLETE;
        }

        private String timingConfidence() {
            if (
                TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(outputModelStatus())
                    && TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(boundaryModelStatus())
            ) {
                return "complete_output_and_boundary";
            }
            if (TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(outputModelStatus())) {
                return "output_complete_boundary_incomplete";
            }
            if (TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(boundaryModelStatus())) {
                return "output_incomplete_boundary_complete";
            }
            return "output_and_boundary_incomplete";
        }

        private String modelStatus() {
            if (
                unresolvedSourceNetCount > 0
                    || unresolvedOriginalPinCount > 0
                    || unresolvedCandidatePinCount > 0
                    || boundaryEvidence.unresolvedNetCount > 0
                    || timingCalculationFailureCount > 0
                    || duplicateMovedSinkCount > 0
                    || !reasons.isEmpty()
                    || sinkEstimates.isEmpty()
            ) {
                return TimingEstimateModels.MODEL_STATUS_INCOMPLETE;
            }
            return TimingEstimateModels.MODEL_STATUS_COMPLETE;
        }

        private String modelStatusReason() {
            if (modelStatus().equals(TimingEstimateModels.MODEL_STATUS_COMPLETE)) {
                return "all_requested_driver_split_delays_estimated";
            }
            if (reasons.isEmpty()) {
                return "timing_estimate_evidence_incomplete";
            }
            return String.join(",", reasons);
        }
    }

    private static final class NetAccumulator {
        private final String groupId;
        private final String replicaId;
        private final PlacementTarget target;
        private final String driverPin;
        private final List<DriverSplitSinkTimingEstimate> estimates = new ArrayList<>();

        private NetAccumulator(
            String groupId,
            String replicaId,
            PlacementTarget target,
            String driverPin
        ) {
            this.groupId = groupId;
            this.replicaId = replicaId;
            this.target = target;
            this.driverPin = driverPin;
        }

        private void add(DriverSplitSinkTimingEstimate estimate) {
            estimates.add(estimate);
        }

        private DriverSplitNetTimingEstimate toEstimate(String criticalSinkPin) {
            int resolved = 0;
            int unresolved = 0;
            double sum = 0.0;
            double max = Double.NEGATIVE_INFINITY;
            Double critical = null;
            for (DriverSplitSinkTimingEstimate estimate : estimates) {
                if (estimate.candidateDelayPs == null) {
                    unresolved++;
                    continue;
                }
                resolved++;
                sum += estimate.candidateDelayPs;
                max = Math.max(max, estimate.candidateDelayPs);
                if (estimate.sinkPin.equals(criticalSinkPin)) {
                    critical = estimate.candidateDelayPs;
                }
            }
            Double mean = resolved == 0 ? null : roundedMetric(sum / (double) resolved);
            Double maxDelay = resolved == 0 ? null : roundedMetric(max);
            return new DriverSplitNetTimingEstimate(
                groupId,
                replicaId,
                driverPin,
                target == null ? "" : target.site,
                target == null ? "" : target.bel,
                estimates.size(),
                resolved,
                unresolved,
                mean,
                maxDelay,
                critical
            );
        }
    }

    private static final class BoundaryAccumulator {
        private int evidenceCount = 0;
        private int unresolvedNetCount = 0;
        private int routeCostCount = 0;
        private double totalRouteCost = 0.0;

        private BoundaryInputTimingEvidence toEvidence() {
            Double total = routeCostCount == 0 ? null : roundedMetric(totalRouteCost);
            Double mean = routeCostCount == 0
                ? null
                : roundedMetric(totalRouteCost / (double) routeCostCount);
            return new BoundaryInputTimingEvidence(
                evidenceCount,
                unresolvedNetCount,
                total,
                mean
            );
        }
    }

    private static final class BoundaryDelayAccumulator {
        private final int evidenceCount;
        private int unresolvedNetCount;
        private final Double totalRouteCost;
        private final Double meanRouteCost;
        private final List<BoundaryInputDelayEstimate> delayEstimates = new ArrayList<>();
        private int delayCount = 0;
        private double totalDelay = 0.0;
        private double maxDelay = Double.NEGATIVE_INFINITY;

        private BoundaryDelayAccumulator(BoundaryInputTimingEvidence summary) {
            BoundaryInputTimingEvidence safeSummary = summary == null
                ? BoundaryInputTimingEvidence.empty()
                : summary;
            this.evidenceCount = safeSummary.evidenceCount;
            this.unresolvedNetCount = safeSummary.unresolvedNetCount;
            this.totalRouteCost = safeSummary.totalRouteCost;
            this.meanRouteCost = safeSummary.meanRouteCost;
        }

        private void addUnresolvedNetIfNeeded(boolean shouldAdd) {
            if (shouldAdd) {
                unresolvedNetCount++;
            }
        }

        private void addEstimate(BoundaryInputDelayEstimate estimate) {
            delayEstimates.add(estimate);
        }

        private void addDelay(Double delay) {
            if (delay == null || !Double.isFinite(delay)) {
                return;
            }
            delayCount++;
            totalDelay += delay;
            maxDelay = Math.max(maxDelay, delay);
        }

        private BoundaryInputTimingEvidence toEvidence() {
            Double total = delayCount == 0 ? null : roundedMetric(totalDelay);
            Double mean = delayCount == 0
                ? null
                : roundedMetric(totalDelay / (double) delayCount);
            Double max = delayCount == 0 ? null : roundedMetric(maxDelay);
            return new BoundaryInputTimingEvidence(
                evidenceCount,
                unresolvedNetCount,
                totalRouteCost,
                meanRouteCost,
                total,
                mean,
                max,
                delayEstimates
            );
        }
    }
}
