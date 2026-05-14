package com.fpl26.rw.edit.equivalent;

import com.fpl26.rw.DcpStore;
import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.RouteRepair;
import com.fpl26.rw.edit.TimingEstimateModels;
import com.fpl26.rw.edit.TimingEstimateModels.CandidateDriverEndpoint;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitSinkTimingEstimate;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitTimingEstimate;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitTimingRequest;
import com.fpl26.rw.edit.TimingEstimateService;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class EquivalentDriverPostRewireSandboxTiming {
    private static final String DESIGN_STATE = "pre_vivado_planner_sandbox";
    private static final String RWROUTE_MODE = "timing_driven";

    private EquivalentDriverPostRewireSandboxTiming() {
    }

    public static Map<String, Object> disabledEvidence() {
        Map<String, Object> evidence = baseEvidence(false);
        evidence.put("equivalent_driver_sandbox_status", "disabled");
        evidence.put("equivalent_driver_sandbox_regression_detected", false);
        return evidence;
    }

    public static Map<String, Object> estimate(
        DcpStore store,
        Path checkpointPath,
        long checkpointByteCount,
        String checkpointSha256,
        EquivalentDriverRewire.EquivalentDriverPlanData planData,
        EquivalentDriverRewire.SinkGroupMover sinkGroupMover,
        TimingEstimateService timingEstimateService,
        DriverSplitTimingRequest preliminaryRequest,
        DriverSplitTimingEstimate preliminaryEstimate
    ) {
        Map<String, Object> evidence = baseEvidence(true);
        if (
            store == null
                || checkpointPath == null
                || checkpointSha256 == null
                || checkpointSha256.isEmpty()
                || planData == null
                || sinkGroupMover == null
                || timingEstimateService == null
                || preliminaryRequest == null
                || preliminaryEstimate == null
        ) {
            evidence.put("equivalent_driver_sandbox_status", TimingEstimateModels.MODEL_STATUS_INCOMPLETE);
            evidence.put("equivalent_driver_sandbox_status_reason", "sandbox_request_incomplete");
            evidence.put("equivalent_driver_sandbox_regression_detected", false);
            return evidence;
        }

        long readStartedNs = System.nanoTime();
        Design sandbox;
        try {
            store.requireCurrentForIdentity(
                checkpointPath,
                checkpointByteCount,
                checkpointSha256
            );
            sandbox = Design.readCheckpoint(checkpointPath);
        } catch (RuntimeException exc) {
            evidence.put("equivalent_driver_sandbox_status", TimingEstimateModels.MODEL_STATUS_UNAVAILABLE);
            evidence.put("equivalent_driver_sandbox_status_reason", "sandbox_checkpoint_read_failed: "
                + safeString(exc.getMessage()));
            evidence.put("equivalent_driver_sandbox_regression_detected", false);
            evidence.put("equivalent_driver_sandbox_checkpoint_read_ms", elapsedMs(readStartedNs));
            return evidence;
        }
        evidence.put("equivalent_driver_sandbox_checkpoint_read_ms", elapsedMs(readStartedNs));

        EquivalentDriverRewire.EquivalentDriverMutationResult mutation;
        try {
            mutation = EquivalentDriverRewire.applyEquivalentDriverRewireToDesign(
                sandbox,
                planData,
                sinkGroupMover
            );
        } catch (RuntimeException exc) {
            evidence.put("equivalent_driver_sandbox_status", TimingEstimateModels.MODEL_STATUS_UNAVAILABLE);
            evidence.put("equivalent_driver_sandbox_status_reason", "sandbox_rewire_failed: "
                + safeString(exc.getMessage()));
            evidence.put("equivalent_driver_sandbox_regression_detected", false);
            return evidence;
        }
        evidence.put("equivalent_driver_sandbox_changed_cells", mutation.changedCells);
        evidence.put("equivalent_driver_sandbox_changed_nets", mutation.changedNets);
        evidence.put("equivalent_driver_sandbox_source_fanout_before", mutation.sourceFanoutBefore);
        evidence.put("equivalent_driver_sandbox_source_fanout_after", mutation.sourceFanoutAfter);
        evidence.put(
            "equivalent_driver_sandbox_alternative_fanout_before",
            mutation.alternativeFanoutBefore
        );
        evidence.put(
            "equivalent_driver_sandbox_alternative_fanout_after",
            mutation.alternativeFanoutAfter
        );
        evidence.put(
            "equivalent_driver_sandbox_preserved_existing_alt_sink_count",
            mutation.preservedExistingAlternativeSinks.size()
        );
        if (mutation.tacticResult == null || mutation.tacticResult.evidenceError != null) {
            evidence.put("equivalent_driver_sandbox_status", TimingEstimateModels.MODEL_STATUS_INCOMPLETE);
            evidence.put(
                "equivalent_driver_sandbox_status_reason",
                mutation.tacticResult == null
                    ? "sandbox_mutation_evidence_unavailable"
                    : safeString(mutation.tacticResult.evidenceError)
            );
            evidence.put("equivalent_driver_sandbox_regression_detected", false);
            return evidence;
        }

        List<String> affectedNets = uniqueStrings(List.of(
            planData.sourceNetName,
            planData.alternativeNetName
        ));
        evidence.put("equivalent_driver_sandbox_affected_nets", affectedNets);
        evidence.put(
            "equivalent_driver_sandbox_affected_net_diagnostics",
            affectedNetDiagnostics(sandbox, affectedNets)
        );
        try {
            RwRouteRepairEvidence routeEvidence =
                RouteRepair.repairUnroutedPinsOnSelectedNetsWithRwRoute(sandbox, affectedNets);
            Map<String, Object> routeEvidenceMap = routeEvidence.toMap();
            evidence.put("equivalent_driver_sandbox_route_repair", routeEvidenceMap);
            Object rawDiagnostics = routeEvidenceMap.get("diagnostics");
            Map<String, Object> routeDiagnostics = rawDiagnostics instanceof Map<?, ?>
                ? copyStringKeyMap((Map<?, ?>) rawDiagnostics)
                : Map.of();
            evidence.put(
                "equivalent_driver_sandbox_route_diagnostics",
                routeDiagnostics
            );
            evidence.put(
                "equivalent_driver_sandbox_global_unrouted_pin_count_after_preprocess",
                routeDiagnostics.getOrDefault("global_unrouted_pin_count_after_preprocess", 0)
            );
            evidence.put(
                "equivalent_driver_sandbox_global_unrouted_pin_count_after_repair",
                routeDiagnostics.getOrDefault("global_unrouted_pin_count_after_repair", 0)
            );
            evidence.put(
                "equivalent_driver_sandbox_selected_unrouted_pin_count_before",
                routeEvidence.beforePins.size()
            );
            evidence.put(
                "equivalent_driver_sandbox_selected_unrouted_pin_count_after",
                routeEvidence.afterPins.size()
            );
            String routeStatus = sandboxRouteStatus(routeEvidence);
            routeDiagnostics.put("route_status", routeStatus);
            evidence.put(
                "equivalent_driver_sandbox_route_status",
                routeStatus
            );
            if (
                "partial_repair_failed".equals(routeStatus)
                    || "partial_repair_incomplete".equals(routeStatus)
            ) {
                evidence.put("equivalent_driver_sandbox_status", TimingEstimateModels.MODEL_STATUS_UNAVAILABLE);
                evidence.put(
                    "equivalent_driver_sandbox_status_reason",
                    "sandbox_selected_net_repair_incomplete"
                );
                evidence.put("equivalent_driver_sandbox_regression_detected", false);
                return evidence;
            }
        } catch (RuntimeException exc) {
            Map<String, Object> routeDiagnostics = new LinkedHashMap<>();
            routeDiagnostics.put("route_status", "partial_repair_failed");
            routeDiagnostics.put("route_exception_class", exc.getClass().getName());
            routeDiagnostics.put("route_exception_message", safeString(exc.getMessage()));
            routeDiagnostics.put(
                "affected_net_diagnostics",
                affectedNetDiagnostics(sandbox, affectedNets)
            );
            evidence.put("equivalent_driver_sandbox_route_diagnostics", routeDiagnostics);
            evidence.put("equivalent_driver_sandbox_status", TimingEstimateModels.MODEL_STATUS_UNAVAILABLE);
            evidence.put("equivalent_driver_sandbox_status_reason", "sandbox_partial_repair_failed");
            evidence.put("equivalent_driver_sandbox_route_status", "partial_repair_failed");
            evidence.put(
                "equivalent_driver_sandbox_route_exception_class",
                exc.getClass().getName()
            );
            evidence.put(
                "equivalent_driver_sandbox_route_exception_message",
                safeString(exc.getMessage())
            );
            evidence.put(
                "equivalent_driver_sandbox_route_exception_cause",
                exc.getCause() == null
                    ? ""
                    : exc.getCause().getClass().getName() + ": " + safeString(exc.getCause().getMessage())
            );
            evidence.put("equivalent_driver_sandbox_regression_detected", false);
            return evidence;
        }

        DriverSplitTimingEstimate sandboxEstimate;
        try {
            sandboxEstimate = timingEstimateService.estimateDriverSplit(
                sandbox,
                sandboxRequest(sandbox, planData, preliminaryRequest)
            );
        } catch (RuntimeException exc) {
            evidence.put("equivalent_driver_sandbox_status", TimingEstimateModels.MODEL_STATUS_UNAVAILABLE);
            evidence.put("equivalent_driver_sandbox_status_reason", "sandbox_timing_failed: "
                + safeString(exc.getMessage()));
            evidence.put("equivalent_driver_sandbox_regression_detected", false);
            return evidence;
        }

        SandboxTimingDeltas deltas = SandboxTimingDeltas.from(
            preliminaryRequest,
            preliminaryEstimate,
            sandboxEstimate
        );
        evidence.put("equivalent_driver_sandbox_timing_estimate", sandboxEstimate.toMap());
        evidence.put(
            "equivalent_driver_sandbox_primary_benefit_ps",
            roundedMetric(deltas.primaryBenefitPs)
        );
        evidence.put(
            "equivalent_driver_sandbox_worst_moved_sink_benefit_ps",
            roundedMetric(deltas.worstMovedSinkBenefitPs)
        );
        evidence.put(
            "equivalent_driver_sandbox_worst_moved_sink",
            deltas.worstMovedSink
        );
        evidence.put(
            "equivalent_driver_sandbox_moved_sink_regression_ps",
            roundedMetric(deltas.movedSinkRegressionPs)
        );
        evidence.put(
            "equivalent_driver_sandbox_victim_regression_ps",
            roundedMetric(deltas.victimRegressionPs)
        );
        evidence.put(
            "equivalent_driver_sandbox_effective_benefit_ps",
            roundedMetric(deltas.effectiveBenefitPs)
        );
        evidence.put(
            "equivalent_driver_sandbox_effective_benefit_formula",
            "min_primary_and_worst_moved_minus_victim_v2"
        );
        evidence.put("equivalent_driver_sandbox_moved_sink_count", deltas.movedSinkCount);
        evidence.put(
            "equivalent_driver_sandbox_existing_alt_sink_count",
            deltas.existingAlternativeSinkCount
        );
        evidence.put(
            "equivalent_driver_sandbox_remaining_source_sink_count",
            deltas.remainingSourceSinkCount
        );
        evidence.put("equivalent_driver_sandbox_missing_delay_count", deltas.missingDelayCount);
        evidence.put(
            "equivalent_driver_sandbox_status",
            deltas.complete
                ? TimingEstimateModels.MODEL_STATUS_COMPLETE
                : TimingEstimateModels.MODEL_STATUS_INCOMPLETE
        );
        evidence.put(
            "equivalent_driver_sandbox_status_reason",
            deltas.complete ? "" : "sandbox_affected_delay_incomplete"
        );
        evidence.put(
            "equivalent_driver_sandbox_regression_detected",
            deltas.complete
                && deltas.effectiveBenefitPs != null
                && deltas.effectiveBenefitPs <= 0.0
        );
        return evidence;
    }

    private static Map<String, Object> baseEvidence(boolean enabled) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("equivalent_driver_post_rewire_sandbox_enabled", enabled);
        evidence.put("equivalent_driver_sandbox_design_state", DESIGN_STATE);
        evidence.put("equivalent_driver_sandbox_mutated_store_design", false);
        evidence.put("equivalent_driver_sandbox_written_checkpoint", false);
        evidence.put("equivalent_driver_sandbox_checkpoint_read_ms", null);
        evidence.put("equivalent_driver_sandbox_affected_nets", List.of());
        evidence.put("equivalent_driver_sandbox_affected_net_diagnostics", List.of());
        evidence.put("equivalent_driver_sandbox_rwroute_mode", RWROUTE_MODE);
        evidence.put("equivalent_driver_sandbox_route_repair", Map.of());
        evidence.put("equivalent_driver_sandbox_route_status", "");
        evidence.put("equivalent_driver_sandbox_selected_unrouted_pin_count_before", 0);
        evidence.put("equivalent_driver_sandbox_selected_unrouted_pin_count_after", 0);
        evidence.put("equivalent_driver_sandbox_global_unrouted_pin_count_after_preprocess", 0);
        evidence.put("equivalent_driver_sandbox_global_unrouted_pin_count_after_repair", 0);
        evidence.put("equivalent_driver_sandbox_route_diagnostics", Map.of());
        evidence.put("equivalent_driver_sandbox_status", TimingEstimateModels.MODEL_STATUS_UNAVAILABLE);
        evidence.put("equivalent_driver_sandbox_status_reason", "");
        evidence.put("equivalent_driver_sandbox_regression_detected", false);
        evidence.put("equivalent_driver_sandbox_primary_benefit_ps", null);
        evidence.put("equivalent_driver_sandbox_worst_moved_sink_benefit_ps", null);
        evidence.put("equivalent_driver_sandbox_worst_moved_sink", "");
        evidence.put("equivalent_driver_sandbox_moved_sink_regression_ps", null);
        evidence.put("equivalent_driver_sandbox_victim_regression_ps", null);
        evidence.put("equivalent_driver_sandbox_effective_benefit_ps", null);
        evidence.put("equivalent_driver_sandbox_effective_benefit_formula", "");
        return evidence;
    }

    private static String sandboxRouteStatus(RwRouteRepairEvidence routeEvidence) {
        if (routeEvidence == null) {
            return "not_run";
        }
        if (routeEvidence.method != null && routeEvidence.method.contains("_failed")) {
            return "partial_repair_failed";
        }
        if (routeEvidence.beforePins.isEmpty()) {
            return "clean_no_unrouted_pins";
        }
        if (routeEvidence.afterPins.isEmpty()) {
            return "partial_repair_run";
        }
        return "partial_repair_incomplete";
    }

    private static List<Map<String, Object>> affectedNetDiagnostics(
        Design design,
        Collection<String> affectedNetNames
    ) {
        List<Map<String, Object>> diagnostics = new ArrayList<>();
        if (design == null || affectedNetNames == null) {
            return diagnostics;
        }
        for (String netName : uniqueStrings(affectedNetNames)) {
            Net net = design.getNet(netName);
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("net", netName);
            item.put("present", net != null);
            item.put("source_present", net != null && net.getSource() != null);
            item.put("sink_count", net == null || net.getSinkPins() == null
                ? 0
                : net.getSinkPins().size());
            item.put("pip_count", net == null || net.getPIPs() == null
                ? 0
                : net.getPIPs().size());
            diagnostics.add(item);
        }
        return diagnostics;
    }

    private static Map<String, Object> copyStringKeyMap(Map<?, ?> source) {
        Map<String, Object> copy = new LinkedHashMap<>();
        if (source == null) {
            return copy;
        }
        for (Map.Entry<?, ?> entry : source.entrySet()) {
            if (entry.getKey() != null) {
                copy.put(String.valueOf(entry.getKey()), entry.getValue());
            }
        }
        return copy;
    }

    private static DriverSplitTimingRequest sandboxRequest(
        Design sandbox,
        EquivalentDriverRewire.EquivalentDriverPlanData planData,
        DriverSplitTimingRequest preliminaryRequest
    ) {
        Cell sourceCell = sandbox.getCell(planData.sourceCellName);
        Net sourceNet = sandbox.getNet(planData.sourceNetName);
        Cell alternativeCell = sandbox.getCell(planData.alternativeDriverCellName);
        Net alternativeNet = sandbox.getNet(planData.alternativeNetName);
        Map<String, CandidateDriverEndpoint> candidateDrivers = Map.of(
            "replica_0",
            new CandidateDriverEndpoint(
                "replica_0",
                alternativeCell,
                planData.alternativeDriverPin,
                alternativeNet
            )
        );
        return new DriverSplitTimingRequest(
            sourceCell,
            planData.driverPin,
            sourceNet,
            preliminaryRequest.originalSinkPins,
            preliminaryRequest.movedSinkGroups,
            List.of(),
            candidateDrivers,
            preliminaryRequest.candidateOnlySinkPinsByGroupId,
            List.of(),
            preliminaryRequest.criticalSinkPin
        );
    }

    private static final class SandboxTimingDeltas {
        private final Double primaryBenefitPs;
        private final Double worstMovedSinkBenefitPs;
        private final String worstMovedSink;
        private final Double movedSinkRegressionPs;
        private final Double victimRegressionPs;
        private final Double effectiveBenefitPs;
        private final boolean complete;
        private final int movedSinkCount;
        private final int existingAlternativeSinkCount;
        private final int remainingSourceSinkCount;
        private final int missingDelayCount;

        private SandboxTimingDeltas(
            Double primaryBenefitPs,
            Double worstMovedSinkBenefitPs,
            String worstMovedSink,
            Double movedSinkRegressionPs,
            Double victimRegressionPs,
            Double effectiveBenefitPs,
            boolean complete,
            int movedSinkCount,
            int existingAlternativeSinkCount,
            int remainingSourceSinkCount,
            int missingDelayCount
        ) {
            this.primaryBenefitPs = primaryBenefitPs;
            this.worstMovedSinkBenefitPs = worstMovedSinkBenefitPs;
            this.worstMovedSink = worstMovedSink == null ? "" : worstMovedSink;
            this.movedSinkRegressionPs = movedSinkRegressionPs;
            this.victimRegressionPs = victimRegressionPs;
            this.effectiveBenefitPs = effectiveBenefitPs;
            this.complete = complete;
            this.movedSinkCount = movedSinkCount;
            this.existingAlternativeSinkCount = existingAlternativeSinkCount;
            this.remainingSourceSinkCount = remainingSourceSinkCount;
            this.missingDelayCount = missingDelayCount;
        }

        private static SandboxTimingDeltas from(
            DriverSplitTimingRequest request,
            DriverSplitTimingEstimate preliminary,
            DriverSplitTimingEstimate sandbox
        ) {
            Set<String> movedSinks = movedSinkPins(request.movedSinkGroups);
            Set<String> originalSinks = new LinkedHashSet<>(request.originalSinkPins);
            originalSinks.removeAll(movedSinks);
            Set<String> existingAlternativeSinks = candidateOnlySinkPins(request);
            Map<String, Double> beforeOriginal = originalDelayBySink(preliminary.sinkEstimates);
            Map<String, Double> beforeAlternative = candidateOnlyDelayBySink(preliminary.sinkEstimates);
            Map<String, Double> afterCandidate = candidateDelayBySink(sandbox.sinkEstimates);
            Map<String, Double> afterOriginal = originalDelayBySink(sandbox.sinkEstimates);
            Map<String, Double> afterAlternative = candidateOnlyDelayBySink(sandbox.sinkEstimates);

            List<Double> movedBenefits = new ArrayList<>();
            Double worstMovedBenefit = null;
            String worstMovedSink = "";
            int missing = 0;
            for (String sink : movedSinks) {
                Double before = beforeOriginal.get(sink);
                Double after = afterCandidate.get(sink);
                if (before == null || after == null) {
                    missing++;
                    continue;
                }
                Double benefit = before - after;
                movedBenefits.add(benefit);
                if (worstMovedBenefit == null || benefit < worstMovedBenefit) {
                    worstMovedBenefit = benefit;
                    worstMovedSink = sink;
                }
            }
            Double primary = primaryBenefit(
                request.criticalSinkPin,
                movedSinks,
                beforeOriginal,
                afterCandidate,
                movedBenefits
            );
            if (primary == null && !movedSinks.isEmpty()) {
                missing++;
            }

            Double maxRegression = 0.0;
            for (String sink : existingAlternativeSinks) {
                Double before = beforeAlternative.get(sink);
                Double after = afterAlternative.get(sink);
                if (before == null || after == null) {
                    missing++;
                    continue;
                }
                maxRegression = Math.max(maxRegression, after - before);
            }
            for (String sink : originalSinks) {
                Double before = beforeOriginal.get(sink);
                Double after = afterOriginal.get(sink);
                if (before == null || after == null) {
                    missing++;
                    continue;
                }
                maxRegression = Math.max(maxRegression, after - before);
            }
            Double movedSinkRegression = worstMovedBenefit == null
                ? null
                : Math.max(0.0, -worstMovedBenefit);
            Double affectedMovedBenefit = primary == null
                ? null
                : worstMovedBenefit == null
                    ? primary
                    : Math.min(primary, worstMovedBenefit);
            Double effective = affectedMovedBenefit == null
                ? null
                : affectedMovedBenefit - Math.max(0.0, maxRegression);
            boolean complete = primary != null && worstMovedBenefit != null && missing == 0;
            return new SandboxTimingDeltas(
                primary,
                worstMovedBenefit,
                worstMovedSink,
                movedSinkRegression,
                maxRegression,
                effective,
                complete,
                movedSinks.size(),
                existingAlternativeSinks.size(),
                originalSinks.size(),
                missing
            );
        }

        private static Double primaryBenefit(
            String criticalSinkPin,
            Set<String> movedSinks,
            Map<String, Double> beforeOriginal,
            Map<String, Double> afterCandidate,
            List<Double> movedBenefits
        ) {
            if (movedSinks.contains(criticalSinkPin)) {
                Double before = beforeOriginal.get(criticalSinkPin);
                Double after = afterCandidate.get(criticalSinkPin);
                if (before != null && after != null) {
                    return before - after;
                }
                return null;
            }
            Double worst = null;
            for (Double benefit : movedBenefits) {
                if (benefit == null) {
                    continue;
                }
                worst = worst == null ? benefit : Math.min(worst, benefit);
            }
            return worst;
        }

        private static Set<String> movedSinkPins(List<SinkGroup> groups) {
            Set<String> pins = new LinkedHashSet<>();
            if (groups == null) {
                return pins;
            }
            for (SinkGroup group : groups) {
                if (group != null) {
                    pins.addAll(group.sinkPins);
                }
            }
            return pins;
        }

        private static Set<String> candidateOnlySinkPins(DriverSplitTimingRequest request) {
            Set<String> pins = new LinkedHashSet<>();
            if (request == null || request.candidateOnlySinkPinsByGroupId == null) {
                return pins;
            }
            for (List<String> values : request.candidateOnlySinkPinsByGroupId.values()) {
                if (values != null) {
                    pins.addAll(values);
                }
            }
            return pins;
        }

        private static Map<String, Double> originalDelayBySink(
            List<DriverSplitSinkTimingEstimate> estimates
        ) {
            Map<String, Double> values = new LinkedHashMap<>();
            for (DriverSplitSinkTimingEstimate estimate : estimates) {
                if (estimate != null && estimate.originalDelayPs != null) {
                    values.put(estimate.sinkPin, estimate.originalDelayPs);
                }
            }
            return values;
        }

        private static Map<String, Double> candidateDelayBySink(
            List<DriverSplitSinkTimingEstimate> estimates
        ) {
            Map<String, Double> values = new LinkedHashMap<>();
            for (DriverSplitSinkTimingEstimate estimate : estimates) {
                if (
                    estimate != null
                        && estimate.candidateDelayPs != null
                        && estimate.originalDelayPs != null
                ) {
                    values.put(estimate.sinkPin, estimate.candidateDelayPs);
                }
            }
            return values;
        }

        private static Map<String, Double> candidateOnlyDelayBySink(
            List<DriverSplitSinkTimingEstimate> estimates
        ) {
            Map<String, Double> values = new LinkedHashMap<>();
            for (DriverSplitSinkTimingEstimate estimate : estimates) {
                if (
                    estimate != null
                        && estimate.candidateDelayPs != null
                        && estimate.originalDelayPs == null
                ) {
                    values.put(estimate.sinkPin, estimate.candidateDelayPs);
                }
            }
            return values;
        }
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> unique = new ArrayList<>();
        if (values == null) {
            return unique;
        }
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || !seen.add(value)) {
                continue;
            }
            unique.add(value);
        }
        return unique;
    }

    private static Long elapsedMs(long startedNs) {
        return Math.max(0L, (System.nanoTime() - startedNs) / 1_000_000L);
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
