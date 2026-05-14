package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class TimingEstimateModels {
    public static final String MODEL_STATUS_COMPLETE = "complete";
    public static final String MODEL_STATUS_INCOMPLETE = "incomplete";
    public static final String MODEL_STATUS_UNAVAILABLE = "unavailable";
    public static final String ESTIMATE_METHOD = "rapidwright_timing_model_driver_split_v1";
    public static final String MODEL_SCOPE = "comparative_pre_vivado_ranking_only";
    public static final String DESIGN_STATE_PRE_APPLY_PLANNING = "pre_apply_planning";
    public static final String BASELINE_STATUS_PRE_APPLY_CURRENT_TOPOLOGY =
        "pre_apply_current_topology";
    public static final String BASELINE_STATUS_PRE_APPLY_BASELINE_INCOMPLETE =
        "pre_apply_baseline_incomplete";
    public static final String BASELINE_STATUS_NOT_RUN = "not_run";

    private TimingEstimateModels() {
    }

    public static final class DriverSplitTimingRequest {
        public final Cell sourceDriverCell;
        public final String sourceDriverPin;
        public final Net sourceNet;
        public final List<String> originalSinkPins;
        public final List<SinkGroup> movedSinkGroups;
        public final List<PlacementTarget> replicaPlacementTargets;
        public final Map<String, CandidateDriverEndpoint> candidateDriversByGroupId;
        public final Map<String, List<String>> candidateOnlySinkPinsByGroupId;
        public final List<Map<String, Object>> boundaryInputNetEvidence;
        public final String criticalSinkPin;

        public DriverSplitTimingRequest(
            Cell sourceDriverCell,
            String sourceDriverPin,
            Net sourceNet,
            List<String> originalSinkPins,
            List<SinkGroup> movedSinkGroups,
            List<PlacementTarget> replicaPlacementTargets,
            List<Map<String, Object>> boundaryInputNetEvidence,
            String criticalSinkPin
        ) {
            this(
                sourceDriverCell,
                sourceDriverPin,
                sourceNet,
                originalSinkPins,
                movedSinkGroups,
                replicaPlacementTargets,
                Map.of(),
                Map.of(),
                boundaryInputNetEvidence,
                criticalSinkPin
            );
        }

        public DriverSplitTimingRequest(
            Cell sourceDriverCell,
            String sourceDriverPin,
            Net sourceNet,
            List<String> originalSinkPins,
            List<SinkGroup> movedSinkGroups,
            List<PlacementTarget> replicaPlacementTargets,
            Map<String, CandidateDriverEndpoint> candidateDriversByGroupId,
            Map<String, List<String>> candidateOnlySinkPinsByGroupId,
            List<Map<String, Object>> boundaryInputNetEvidence,
            String criticalSinkPin
        ) {
            this.sourceDriverCell = sourceDriverCell;
            this.sourceDriverPin = safeString(sourceDriverPin);
            this.sourceNet = sourceNet;
            this.originalSinkPins = uniqueStrings(originalSinkPins);
            this.movedSinkGroups = movedSinkGroups == null
                ? List.of()
                : List.copyOf(movedSinkGroups);
            this.replicaPlacementTargets = replicaPlacementTargets == null
                ? List.of()
                : List.copyOf(replicaPlacementTargets);
            this.candidateDriversByGroupId = copyCandidateDrivers(candidateDriversByGroupId);
            this.candidateOnlySinkPinsByGroupId = copyStringListMap(
                candidateOnlySinkPinsByGroupId
            );
            this.boundaryInputNetEvidence = copyMapList(boundaryInputNetEvidence);
            this.criticalSinkPin = safeString(criticalSinkPin);
        }

        public CandidateDriverEndpoint candidateDriverForGroup(
            String groupId,
            String replicaId
        ) {
            CandidateDriverEndpoint byGroup = candidateDriversByGroupId.get(safeString(groupId));
            if (byGroup != null) {
                return byGroup;
            }
            return candidateDriversByGroupId.get(safeString(replicaId));
        }

        public boolean hasEquivalentDriverEvidenceRequest() {
            return !candidateDriversByGroupId.isEmpty()
                || !candidateOnlySinkPinsByGroupId.isEmpty();
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("source_driver_cell", sourceDriverCell == null ? "" : sourceDriverCell.getName());
            result.put("source_driver_pin", sourceDriverPin);
            result.put("source_net", sourceNet == null ? "" : sourceNet.getName());
            result.put("design_state", DESIGN_STATE_PRE_APPLY_PLANNING);
            result.put("original_sink_pins", originalSinkPins);
            result.put("moved_sink_groups", sinkGroupMaps(movedSinkGroups));
            result.put("replica_placement_targets", placementTargetMaps(replicaPlacementTargets));
            result.put(
                "candidate_driver_endpoints",
                candidateDriverEndpointMaps(candidateDriversByGroupId)
            );
            result.put(
                "candidate_only_sink_pins_by_group",
                candidateOnlySinkPinsByGroupId
            );
            result.put("boundary_input_net_evidence_count", boundaryInputNetEvidence.size());
            result.put("critical_sink_pin", criticalSinkPin);
            return result;
        }
    }

    public static final class CandidateDriverEndpoint {
        public final String groupId;
        public final Cell driverCell;
        public final String driverPin;
        public final Net candidateNet;

        public CandidateDriverEndpoint(
            String groupId,
            Cell driverCell,
            String driverPin,
            Net candidateNet
        ) {
            this.groupId = safeString(groupId);
            this.driverCell = driverCell;
            this.driverPin = safeString(driverPin);
            this.candidateNet = candidateNet;
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("group_id", groupId);
            result.put("driver_cell", driverCell == null ? "" : driverCell.getName());
            result.put("driver_pin", driverPin);
            result.put("candidate_net", candidateNet == null ? "" : candidateNet.getName());
            result.put("driver_site", driverCell == null ? "" : safeString(driverCell.getSiteName()));
            result.put("driver_bel", driverCell == null ? "" : safeString(driverCell.getBELName()));
            return result;
        }
    }

    public static final class DriverSplitTimingEstimate {
        public final String estimateMethod;
        public final String modelScope;
        public final boolean notSignoffTruth;
        public final String designState;
        public final boolean notPostRouteSignoff;
        public final String baselineStatus;
        public final String modelStatus;
        public final String modelStatusReason;
        public final String outputModelStatus;
        public final String boundaryModelStatus;
        public final String equivalentDriverStatus;
        public final String timingConfidence;
        public final String designPart;
        public final String deviceName;
        public final String timingModelCacheKey;
        public final String sourceDriverCell;
        public final String sourceDriverPin;
        public final String sourceNet;
        public final String criticalSinkPin;
        public final int originalSinkCount;
        public final int movedSinkCount;
        public final int unresolvedSourceNetCount;
        public final int unresolvedOriginalPinCount;
        public final int unresolvedCandidatePinCount;
        public final int unresolvedBoundaryNetCount;
        public final int timingCalculationFailureCount;
        public final int duplicateMovedSinkCount;
        public final BoundaryInputTimingEvidence boundaryInputEvidence;
        public final List<DriverSplitSinkTimingEstimate> sinkEstimates;
        public final List<DriverSplitNetTimingEstimate> netEstimates;
        public final List<TimingCalculationFailureSample> timingCalculationFailureSamples;

        public DriverSplitTimingEstimate(
            String modelStatus,
            String modelStatusReason,
            String baselineStatus,
            String outputModelStatus,
            String boundaryModelStatus,
            String equivalentDriverStatus,
            String timingConfidence,
            String designPart,
            String deviceName,
            String timingModelCacheKey,
            String sourceDriverCell,
            String sourceDriverPin,
            String sourceNet,
            String criticalSinkPin,
            int originalSinkCount,
            int movedSinkCount,
            int unresolvedSourceNetCount,
            int unresolvedOriginalPinCount,
            int unresolvedCandidatePinCount,
            int unresolvedBoundaryNetCount,
            int timingCalculationFailureCount,
            int duplicateMovedSinkCount,
            BoundaryInputTimingEvidence boundaryInputEvidence,
            List<DriverSplitSinkTimingEstimate> sinkEstimates,
            List<DriverSplitNetTimingEstimate> netEstimates,
            List<TimingCalculationFailureSample> timingCalculationFailureSamples
        ) {
            this.estimateMethod = ESTIMATE_METHOD;
            this.modelScope = MODEL_SCOPE;
            this.notSignoffTruth = true;
            this.designState = DESIGN_STATE_PRE_APPLY_PLANNING;
            this.notPostRouteSignoff = true;
            this.baselineStatus = safeString(baselineStatus);
            this.modelStatus = safeString(modelStatus);
            this.modelStatusReason = safeString(modelStatusReason);
            this.outputModelStatus = safeString(outputModelStatus);
            this.boundaryModelStatus = safeString(boundaryModelStatus);
            this.equivalentDriverStatus = safeString(equivalentDriverStatus);
            this.timingConfidence = safeString(timingConfidence);
            this.designPart = safeString(designPart);
            this.deviceName = safeString(deviceName);
            this.timingModelCacheKey = safeString(timingModelCacheKey);
            this.sourceDriverCell = safeString(sourceDriverCell);
            this.sourceDriverPin = safeString(sourceDriverPin);
            this.sourceNet = safeString(sourceNet);
            this.criticalSinkPin = safeString(criticalSinkPin);
            this.originalSinkCount = originalSinkCount;
            this.movedSinkCount = movedSinkCount;
            this.unresolvedSourceNetCount = unresolvedSourceNetCount;
            this.unresolvedOriginalPinCount = unresolvedOriginalPinCount;
            this.unresolvedCandidatePinCount = unresolvedCandidatePinCount;
            this.unresolvedBoundaryNetCount = unresolvedBoundaryNetCount;
            this.timingCalculationFailureCount = timingCalculationFailureCount;
            this.duplicateMovedSinkCount = duplicateMovedSinkCount;
            this.boundaryInputEvidence = boundaryInputEvidence == null
                ? BoundaryInputTimingEvidence.empty()
                : boundaryInputEvidence;
            this.sinkEstimates = sinkEstimates == null ? List.of() : List.copyOf(sinkEstimates);
            this.netEstimates = netEstimates == null ? List.of() : List.copyOf(netEstimates);
            this.timingCalculationFailureSamples = timingCalculationFailureSamples == null
                ? List.of()
                : List.copyOf(timingCalculationFailureSamples);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("estimate_method", estimateMethod);
            result.put("model_scope", modelScope);
            result.put("not_signoff_truth", notSignoffTruth);
            result.put("design_state", designState);
            result.put("not_post_route_signoff", notPostRouteSignoff);
            result.put("baseline_status", baselineStatus);
            result.put("model_status", modelStatus);
            result.put("model_status_reason", modelStatusReason);
            result.put("output_model_status", outputModelStatus);
            result.put("boundary_model_status", boundaryModelStatus);
            result.put("equivalent_driver_status", equivalentDriverStatus);
            result.put("timing_confidence", timingConfidence);
            result.put("design_part", designPart);
            result.put("device_name", deviceName);
            result.put("timing_model_cache_key", timingModelCacheKey);
            result.put("source_driver_cell", sourceDriverCell);
            result.put("source_driver_pin", sourceDriverPin);
            result.put("source_net", sourceNet);
            result.put("critical_sink_pin", criticalSinkPin);
            result.put("original_sink_count", originalSinkCount);
            result.put("moved_sink_count", movedSinkCount);
            result.put("unresolved_source_net_count", unresolvedSourceNetCount);
            result.put("unresolved_original_pin_count", unresolvedOriginalPinCount);
            result.put("unresolved_candidate_pin_count", unresolvedCandidatePinCount);
            result.put("unresolved_boundary_net_count", unresolvedBoundaryNetCount);
            result.put(
                "unresolved_pin_count",
                unresolvedOriginalPinCount + unresolvedCandidatePinCount
            );
            result.put(
                "unresolved_net_count",
                unresolvedSourceNetCount + unresolvedBoundaryNetCount
            );
            result.put("timing_calculation_failure_count", timingCalculationFailureCount);
            result.put("duplicate_moved_sink_count", duplicateMovedSinkCount);
            result.put("boundary_input_evidence", boundaryInputEvidence.toMap());
            result.put("sink_estimates", sinkEstimateMaps(sinkEstimates));
            result.put("net_estimates", netEstimateMaps(netEstimates));
            result.put(
                "timing_model_calc_failure_samples",
                timingCalculationFailureSampleMaps(timingCalculationFailureSamples)
            );
            return result;
        }
    }

    public static final class TimingCalculationFailureSample {
        public final String scope;
        public final String sourceSitePin;
        public final String sinkSitePin;
        public final String exceptionClass;
        public final String exceptionMessage;
        public final String statusReason;

        public TimingCalculationFailureSample(
            String scope,
            String sourceSitePin,
            String sinkSitePin,
            String exceptionClass,
            String exceptionMessage,
            String statusReason
        ) {
            this.scope = safeString(scope);
            this.sourceSitePin = safeString(sourceSitePin);
            this.sinkSitePin = safeString(sinkSitePin);
            this.exceptionClass = safeString(exceptionClass);
            this.exceptionMessage = safeString(exceptionMessage);
            this.statusReason = safeString(statusReason);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("scope", scope);
            result.put("source_site_pin", sourceSitePin);
            result.put("sink_site_pin", sinkSitePin);
            result.put("exception_class", exceptionClass);
            result.put("exception_message", exceptionMessage);
            result.put("status_reason", statusReason);
            return result;
        }
    }

    public static final class DriverSplitSinkTimingEstimate {
        public final String sinkPin;
        public final String groupId;
        public final String replicaId;
        public final String originalDriverPin;
        public final String candidateDriverPin;
        public final Double originalDelayPs;
        public final Double candidateDelayPs;
        public final Double delayDeltaPs;
        public final boolean criticalSink;
        public final String estimateStatus;
        public final String statusReason;

        public DriverSplitSinkTimingEstimate(
            String sinkPin,
            String groupId,
            String replicaId,
            String originalDriverPin,
            String candidateDriverPin,
            Double originalDelayPs,
            Double candidateDelayPs,
            boolean criticalSink,
            String estimateStatus,
            String statusReason
        ) {
            this.sinkPin = safeString(sinkPin);
            this.groupId = safeString(groupId);
            this.replicaId = safeString(replicaId);
            this.originalDriverPin = safeString(originalDriverPin);
            this.candidateDriverPin = safeString(candidateDriverPin);
            this.originalDelayPs = finiteOrNull(originalDelayPs);
            this.candidateDelayPs = finiteOrNull(candidateDelayPs);
            this.delayDeltaPs = this.originalDelayPs == null || this.candidateDelayPs == null
                ? null
                : roundedMetric(this.candidateDelayPs - this.originalDelayPs);
            this.criticalSink = criticalSink;
            this.estimateStatus = safeString(estimateStatus);
            this.statusReason = safeString(statusReason);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("sink_pin", sinkPin);
            result.put("group_id", groupId);
            result.put("replica_id", replicaId);
            result.put("original_driver_pin", originalDriverPin);
            result.put("candidate_driver_pin", candidateDriverPin);
            result.put("original_delay_ps", originalDelayPs);
            result.put("candidate_delay_ps", candidateDelayPs);
            result.put("delay_delta_ps", delayDeltaPs);
            result.put("critical_sink", criticalSink);
            result.put("estimate_status", estimateStatus);
            result.put("status_reason", statusReason);
            return result;
        }
    }

    public static final class DriverSplitNetTimingEstimate {
        public final String groupId;
        public final String replicaId;
        public final String driverPin;
        public final String targetSite;
        public final String targetBel;
        public final int sinkCount;
        public final int resolvedSinkCount;
        public final int unresolvedSinkCount;
        public final Double meanCandidateDelayPs;
        public final Double maxCandidateDelayPs;
        public final Double criticalSinkCandidateDelayPs;

        public DriverSplitNetTimingEstimate(
            String groupId,
            String replicaId,
            String driverPin,
            String targetSite,
            String targetBel,
            int sinkCount,
            int resolvedSinkCount,
            int unresolvedSinkCount,
            Double meanCandidateDelayPs,
            Double maxCandidateDelayPs,
            Double criticalSinkCandidateDelayPs
        ) {
            this.groupId = safeString(groupId);
            this.replicaId = safeString(replicaId);
            this.driverPin = safeString(driverPin);
            this.targetSite = safeString(targetSite);
            this.targetBel = safeString(targetBel);
            this.sinkCount = Math.max(0, sinkCount);
            this.resolvedSinkCount = Math.max(0, resolvedSinkCount);
            this.unresolvedSinkCount = Math.max(0, unresolvedSinkCount);
            this.meanCandidateDelayPs = finiteOrNull(meanCandidateDelayPs);
            this.maxCandidateDelayPs = finiteOrNull(maxCandidateDelayPs);
            this.criticalSinkCandidateDelayPs = finiteOrNull(criticalSinkCandidateDelayPs);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("group_id", groupId);
            result.put("replica_id", replicaId);
            result.put("driver_pin", driverPin);
            result.put("target_site", targetSite);
            result.put("target_bel", targetBel);
            result.put("sink_count", sinkCount);
            result.put("resolved_sink_count", resolvedSinkCount);
            result.put("unresolved_sink_count", unresolvedSinkCount);
            result.put("mean_candidate_delay_ps", meanCandidateDelayPs);
            result.put("max_candidate_delay_ps", maxCandidateDelayPs);
            result.put("critical_sink_candidate_delay_ps", criticalSinkCandidateDelayPs);
            return result;
        }
    }

    public static final class BoundaryInputDelayEstimate {
        public final String pinName;
        public final String netName;
        public final String replicaId;
        public final String targetSite;
        public final String targetBel;
        public final String sourcePin;
        public final String candidateSinkPin;
        public final Double estimatedDelayPs;
        public final String estimateStatus;
        public final String statusReason;

        public BoundaryInputDelayEstimate(
            String pinName,
            String netName,
            String replicaId,
            String targetSite,
            String targetBel,
            String sourcePin,
            String candidateSinkPin,
            Double estimatedDelayPs,
            String estimateStatus,
            String statusReason
        ) {
            this.pinName = safeString(pinName);
            this.netName = safeString(netName);
            this.replicaId = safeString(replicaId);
            this.targetSite = safeString(targetSite);
            this.targetBel = safeString(targetBel);
            this.sourcePin = safeString(sourcePin);
            this.candidateSinkPin = safeString(candidateSinkPin);
            this.estimatedDelayPs = finiteOrNull(estimatedDelayPs);
            this.estimateStatus = safeString(estimateStatus);
            this.statusReason = safeString(statusReason);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("pin", pinName);
            result.put("net", netName);
            result.put("replica_id", replicaId);
            result.put("target_site", targetSite);
            result.put("target_bel", targetBel);
            result.put("source_pin", sourcePin);
            result.put("candidate_sink_pin", candidateSinkPin);
            result.put("estimated_delay_ps", estimatedDelayPs);
            result.put("estimate_status", estimateStatus);
            result.put("status_reason", statusReason);
            return result;
        }
    }

    public static final class BoundaryInputTimingEvidence {
        public final int evidenceCount;
        public final int unresolvedNetCount;
        public final Double totalRouteCost;
        public final Double meanRouteCost;
        public final Double totalEstimatedDelayPs;
        public final Double meanEstimatedDelayPs;
        public final Double maxEstimatedDelayPs;
        public final List<BoundaryInputDelayEstimate> delayEstimates;

        public BoundaryInputTimingEvidence(
            int evidenceCount,
            int unresolvedNetCount,
            Double totalRouteCost,
            Double meanRouteCost
        ) {
            this(
                evidenceCount,
                unresolvedNetCount,
                totalRouteCost,
                meanRouteCost,
                null,
                null,
                null,
                List.of()
            );
        }

        public BoundaryInputTimingEvidence(
            int evidenceCount,
            int unresolvedNetCount,
            Double totalRouteCost,
            Double meanRouteCost,
            Double totalEstimatedDelayPs,
            Double meanEstimatedDelayPs,
            Double maxEstimatedDelayPs,
            List<BoundaryInputDelayEstimate> delayEstimates
        ) {
            this.evidenceCount = Math.max(0, evidenceCount);
            this.unresolvedNetCount = Math.max(0, unresolvedNetCount);
            this.totalRouteCost = finiteOrNull(totalRouteCost);
            this.meanRouteCost = finiteOrNull(meanRouteCost);
            this.totalEstimatedDelayPs = finiteOrNull(totalEstimatedDelayPs);
            this.meanEstimatedDelayPs = finiteOrNull(meanEstimatedDelayPs);
            this.maxEstimatedDelayPs = finiteOrNull(maxEstimatedDelayPs);
            this.delayEstimates = delayEstimates == null
                ? List.of()
                : List.copyOf(delayEstimates);
        }

        public static BoundaryInputTimingEvidence empty() {
            return new BoundaryInputTimingEvidence(0, 0, null, null);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("evidence_count", evidenceCount);
            result.put("unresolved_net_count", unresolvedNetCount);
            result.put("total_route_cost", totalRouteCost);
            result.put("mean_route_cost", meanRouteCost);
            result.put("total_estimated_delay_ps", totalEstimatedDelayPs);
            result.put("mean_estimated_delay_ps", meanEstimatedDelayPs);
            result.put("max_estimated_delay_ps", maxEstimatedDelayPs);
            result.put("delay_estimates", boundaryDelayEstimateMaps(delayEstimates));
            return result;
        }
    }

    private static List<Map<String, Object>> sinkGroupMaps(List<SinkGroup> groups) {
        List<Map<String, Object>> values = new ArrayList<>();
        for (SinkGroup group : groups) {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("group_id", group.groupId);
            item.put("sink_pins", group.sinkPins);
            values.add(item);
        }
        return values;
    }

    private static List<Map<String, Object>> placementTargetMaps(List<PlacementTarget> targets) {
        List<Map<String, Object>> values = new ArrayList<>();
        for (PlacementTarget target : targets) {
            values.add(target.toMap());
        }
        return values;
    }

    private static List<Map<String, Object>> candidateDriverEndpointMaps(
        Map<String, CandidateDriverEndpoint> endpoints
    ) {
        List<Map<String, Object>> values = new ArrayList<>();
        if (endpoints == null) {
            return values;
        }
        for (CandidateDriverEndpoint endpoint : endpoints.values()) {
            if (endpoint != null) {
                values.add(endpoint.toMap());
            }
        }
        return values;
    }

    private static List<Map<String, Object>> sinkEstimateMaps(
        List<DriverSplitSinkTimingEstimate> estimates
    ) {
        List<Map<String, Object>> values = new ArrayList<>();
        for (DriverSplitSinkTimingEstimate estimate : estimates) {
            values.add(estimate.toMap());
        }
        return values;
    }

    private static List<Map<String, Object>> netEstimateMaps(
        List<DriverSplitNetTimingEstimate> estimates
    ) {
        List<Map<String, Object>> values = new ArrayList<>();
        for (DriverSplitNetTimingEstimate estimate : estimates) {
            values.add(estimate.toMap());
        }
        return values;
    }

    private static List<Map<String, Object>> boundaryDelayEstimateMaps(
        List<BoundaryInputDelayEstimate> estimates
    ) {
        List<Map<String, Object>> values = new ArrayList<>();
        for (BoundaryInputDelayEstimate estimate : estimates) {
            values.add(estimate.toMap());
        }
        return values;
    }

    private static List<Map<String, Object>> timingCalculationFailureSampleMaps(
        List<TimingCalculationFailureSample> samples
    ) {
        List<Map<String, Object>> values = new ArrayList<>();
        for (TimingCalculationFailureSample sample : samples) {
            values.add(sample.toMap());
        }
        return values;
    }

    private static List<Map<String, Object>> copyMapList(
        Collection<Map<String, Object>> values
    ) {
        if (values == null) {
            return List.of();
        }
        List<Map<String, Object>> copy = new ArrayList<>();
        for (Map<String, Object> value : values) {
            if (value != null) {
                copy.add(new LinkedHashMap<>(value));
            }
        }
        return copy;
    }

    private static Map<String, CandidateDriverEndpoint> copyCandidateDrivers(
        Map<String, CandidateDriverEndpoint> values
    ) {
        if (values == null || values.isEmpty()) {
            return Map.of();
        }
        Map<String, CandidateDriverEndpoint> copy = new LinkedHashMap<>();
        for (Map.Entry<String, CandidateDriverEndpoint> entry : values.entrySet()) {
            String key = safeString(entry.getKey());
            CandidateDriverEndpoint endpoint = entry.getValue();
            if (!key.isEmpty() && endpoint != null) {
                copy.put(key, endpoint);
            }
        }
        return copy;
    }

    private static Map<String, List<String>> copyStringListMap(
        Map<String, List<String>> values
    ) {
        if (values == null || values.isEmpty()) {
            return Map.of();
        }
        Map<String, List<String>> copy = new LinkedHashMap<>();
        for (Map.Entry<String, List<String>> entry : values.entrySet()) {
            String key = safeString(entry.getKey());
            if (!key.isEmpty()) {
                copy.put(key, uniqueStrings(entry.getValue()));
            }
        }
        return copy;
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        if (values == null) {
            return List.of();
        }
        List<String> unique = new ArrayList<>();
        java.util.Set<String> seen = new java.util.LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || !seen.add(value)) {
                continue;
            }
            unique.add(value);
        }
        return unique;
    }

    private static Double finiteOrNull(Double value) {
        if (value == null || !Double.isFinite(value)) {
            return null;
        }
        return roundedMetric(value);
    }

    private static Double roundedMetric(Double value) {
        if (value == null || !Double.isFinite(value)) {
            return null;
        }
        return Math.round(value * 1000.0) / 1000.0;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
