package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.rwroute.PartialRouter;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class RouteRepair {
    public enum RwRouteRepairMode {
        TIMING_DRIVEN("partial_router_timing_driven_v1", true),
        NON_TIMING_DRIVEN("partial_router_non_timing_driven_v1", false);

        private final String evidenceMethod;
        private final boolean timingDriven;

        RwRouteRepairMode(String evidenceMethod, boolean timingDriven) {
            this.evidenceMethod = evidenceMethod;
            this.timingDriven = timingDriven;
        }
    }

    private RouteRepair() {
    }

    public static RwRouteRepairEvidence repairFanoutUnroutedPinsWithRwRoute(Design design) {
        return repairUnroutedPinsWithRwRoute(design, RwRouteRepairMode.TIMING_DRIVEN);
    }

    public static RwRouteRepairEvidence repairUnroutedPinsWithRwRoute(
        Design design,
        RwRouteRepairMode mode
    ) {
        RwRouteRepairMode selectedMode = mode == null
            ? RwRouteRepairMode.TIMING_DRIVEN
            : mode;
        boolean softPreserve = false;
        try {
            PartialRouter.preprocess(design);
            List<SitePinInst> beforePins = PartialRouter.getUnroutedPins(design);
            if (beforePins.isEmpty()) {
                return RwRouteRepairEvidence.ok(
                    selectedMode.evidenceMethod,
                    selectedMode.timingDriven,
                    softPreserve,
                    List.of(),
                    List.of()
                );
            }
            Design routedDesign = selectedMode.timingDriven
                ? PartialRouter.routeDesignPartialTimingDriven(design, beforePins, softPreserve)
                : PartialRouter.routeDesignPartialNonTimingDriven(design, beforePins, softPreserve);
            PartialRouter.preprocess(routedDesign);
            List<SitePinInst> afterPins = PartialRouter.getUnroutedPins(routedDesign);
            return RwRouteRepairEvidence.ok(
                selectedMode.evidenceMethod,
                selectedMode.timingDriven,
                softPreserve,
                sitePinEvidenceNames(beforePins),
                sitePinEvidenceNames(afterPins)
            );
        } catch (RuntimeException exc) {
            throw new IllegalStateException(
                "RapidWright partial route repair failed after clustered replication edit: "
                    + exc.getMessage(),
                exc
            );
        }
    }

    public static RwRouteRepairEvidence repairSelectedNetsWithRwRoute(
        Design design,
        Collection<String> affectedNetNames
    ) {
        return repairUnroutedPinsOnSelectedNetsWithRwRoute(design, affectedNetNames);
    }

    public static RwRouteRepairEvidence repairUnroutedPinsOnSelectedNetsWithRwRoute(
        Design design,
        Collection<String> affectedNetNames
    ) {
        if (design == null || affectedNetNames == null || affectedNetNames.isEmpty()) {
            return RwRouteRepairEvidence.ok(
                "partial_router_timing_driven_selected_unrouted_pins_v1",
                RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                false,
                List.of(),
                List.of()
            );
        }
        Set<String> affectedNets = new LinkedHashSet<>();
        for (String netName : affectedNetNames) {
            if (netName != null && !netName.isEmpty()) {
                affectedNets.add(netName);
            }
        }
        if (affectedNets.isEmpty()) {
            return RwRouteRepairEvidence.ok(
                "partial_router_timing_driven_selected_unrouted_pins_v1",
                RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                false,
                List.of(),
                List.of()
            );
        }
        boolean softPreserve = true;
        List<SitePinInst> beforePins = List.of();
        PostRepairState currentState = null;
        Map<String, Object> diagnostics = new LinkedHashMap<>();
        List<Map<String, Object>> routeAttempts = new ArrayList<>();
        try {
            PartialRouter.preprocess(design);
            List<SitePinInst> globalBeforePins = PartialRouter.getUnroutedPins(design);
            beforePins = selectedUnroutedPins(globalBeforePins, affectedNets);
            currentState = new PostRepairState(globalBeforePins, beforePins);
            diagnostics = selectedRepairDiagnostics(
                design,
                affectedNets,
                globalBeforePins,
                beforePins,
                List.of()
            );
            if (beforePins.isEmpty()) {
                diagnostics.put("selected_net_repair_route_status", "clean_no_unrouted_pins");
                putAffectedNetDiagnostics(
                    diagnostics,
                    design,
                    affectedNets,
                    beforePins,
                    List.of(),
                    "clean_no_unrouted_pins",
                    null
                );
                return RwRouteRepairEvidence.ok(
                    "partial_router_timing_driven_selected_unrouted_pins_clean_v1",
                    RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                    softPreserve,
                    List.of(),
                    List.of(),
                    diagnostics
                );
            }
            currentState = routeTimingDrivenAttempt(
                design,
                affectedNets,
                beforePins,
                softPreserve,
                "batch_selected_timing_driven",
                routeAttempts,
                true
            );
            List<SitePinInst> globalAfterPins = currentState.globalUnroutedPins;
            List<SitePinInst> afterPins = currentState.selectedUnroutedPins;
            diagnostics = selectedRepairDiagnostics(
                design,
                affectedNets,
                globalBeforePins,
                beforePins,
                afterPins
            );
            diagnostics.put("global_unrouted_pin_count_after_preprocess", globalBeforePins.size());
            diagnostics.put("global_unrouted_pin_count_after_repair", globalAfterPins.size());
            diagnostics.put("partial_route_attempts", routeAttempts);
            diagnostics.put("selected_unrouted_pin_examples_before", boundedPinIdentities(beforePins, 16));
            diagnostics.put("selected_unrouted_pin_examples_after_repair", boundedPinIdentities(afterPins, 16));
            diagnostics.put("selected_unrouted_pin_net_counts_before", pinCountsByNet(beforePins));
            diagnostics.put("selected_unrouted_pin_net_counts_after", pinCountsByNet(afterPins));
            String selectedNetRepairStatus = afterPins.isEmpty()
                ? "partial_repair_run"
                : "partial_repair_incomplete";
            diagnostics.put("selected_net_repair_route_status", selectedNetRepairStatus);
            putAffectedNetDiagnostics(
                diagnostics,
                design,
                affectedNets,
                beforePins,
                afterPins,
                selectedNetRepairStatus,
                null
            );
            return RwRouteRepairEvidence.ok(
                "partial_router_timing_driven_selected_unrouted_pins_v1",
                RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                softPreserve,
                sitePinEvidenceNames(beforePins),
                sitePinEvidenceNames(afterPins),
                diagnostics
            );
        } catch (RuntimeException exc) {
            diagnostics.put("route_exception_class", exc.getClass().getName());
            diagnostics.put("route_exception_message", exc.getMessage() == null ? "" : exc.getMessage());
            diagnostics.put(
                "route_exception_cause",
                exc.getCause() == null
                    ? ""
                    : exc.getCause().getClass().getName()
                        + ": "
                        + (exc.getCause().getMessage() == null ? "" : exc.getCause().getMessage())
            );
            currentState = inspectPostRepairState(design, affectedNets);
            diagnostics.put("partial_route_attempts", routeAttempts);
            diagnostics.put(
                "selected_unrouted_pin_count_after_partial_exception",
                currentState.selectedUnroutedPins.size()
            );
            diagnostics.put(
                "global_unrouted_pin_count_after_partial_exception",
                currentState.globalUnroutedPins.size()
            );
            if (!currentState.inspectionFailed && currentState.selectedUnroutedPins.isEmpty()) {
                diagnostics.put("partial_route_exception_after_selected_clean", true);
                diagnostics.put("global_unrouted_pin_count_after_repair", currentState.globalUnroutedPins.size());
                diagnostics.put("selected_unrouted_pin_count_after_repair", 0);
                diagnostics.put("selected_unrouted_pin_examples_before", boundedPinIdentities(beforePins, 16));
                diagnostics.put("selected_unrouted_pin_examples_after_repair", List.of());
                diagnostics.put("selected_unrouted_pin_net_counts_before", pinCountsByNet(beforePins));
                diagnostics.put("selected_unrouted_pin_net_counts_after", Map.of());
                diagnostics.put("selected_net_repair_route_status", "partial_repair_run");
                putAffectedNetDiagnostics(
                    diagnostics,
                    design,
                    affectedNets,
                    beforePins,
                    List.of(),
                    "partial_repair_run",
                    exc
                );
                return RwRouteRepairEvidence.ok(
                    "partial_router_timing_driven_selected_unrouted_pins_exception_clean_v1",
                    RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                    softPreserve,
                    sitePinEvidenceNames(beforePins),
                    List.of(),
                    diagnostics
                );
            }

            currentState = tryPartialRepairFallbacks(
                design,
                affectedNets,
                beforePins,
                softPreserve,
                currentState,
                routeAttempts
            );
            diagnostics.put("partial_route_attempts", routeAttempts);
            diagnostics.put(
                "partial_route_post_repair_inspection_failed",
                currentState.inspectionFailed
            );
            diagnostics.put(
                "partial_route_post_repair_inspection_error",
                currentState.inspectionError
            );
            diagnostics.put("global_unrouted_pin_count_after_repair", currentState.globalUnroutedPins.size());
            diagnostics.put("selected_unrouted_pin_count_after_repair", currentState.selectedUnroutedPins.size());
            diagnostics.put(
                "selected_unrouted_pin_count_after_repair_known",
                !currentState.inspectionFailed
            );
            diagnostics.put(
                "selected_unrouted_pin_examples_before",
                boundedPinIdentities(beforePins, 16)
            );
            diagnostics.put(
                "selected_unrouted_pin_examples_after_repair",
                boundedPinIdentities(currentState.selectedUnroutedPins, 16)
            );
            diagnostics.put("selected_unrouted_pin_net_counts_before", pinCountsByNet(beforePins));
            diagnostics.put(
                "selected_unrouted_pin_net_counts_after",
                pinCountsByNet(currentState.selectedUnroutedPins)
            );
            String selectedNetRepairStatus =
                !currentState.inspectionFailed && currentState.selectedUnroutedPins.isEmpty()
                    ? "partial_repair_run"
                    : "partial_repair_failed";
            diagnostics.put("selected_net_repair_route_status", selectedNetRepairStatus);
            putAffectedNetDiagnostics(
                diagnostics,
                design,
                affectedNets,
                beforePins,
                currentState.selectedUnroutedPins,
                selectedNetRepairStatus,
                exc
            );
            if (!currentState.inspectionFailed && currentState.selectedUnroutedPins.isEmpty()) {
                return RwRouteRepairEvidence.ok(
                    "partial_router_timing_driven_selected_unrouted_pins_fallback_clean_v1",
                    RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                    softPreserve,
                    sitePinEvidenceNames(beforePins),
                    List.of(),
                    diagnostics
                );
            }
            return RwRouteRepairEvidence.ok(
                "partial_router_timing_driven_selected_unrouted_pins_failed_v1",
                RwRouteRepairMode.TIMING_DRIVEN.timingDriven,
                softPreserve,
                sitePinEvidenceNames(beforePins),
                currentState.inspectionFailed
                    ? sitePinEvidenceNames(beforePins)
                    : sitePinEvidenceNames(currentState.selectedUnroutedPins),
                diagnostics
            );
        }
    }

    private static PostRepairState tryPartialRepairFallbacks(
        Design design,
        Set<String> affectedNets,
        List<SitePinInst> originalBeforePins,
        boolean softPreserve,
        PostRepairState currentState,
        List<Map<String, Object>> routeAttempts
    ) {
        PostRepairState state = currentState == null
            ? inspectPostRepairState(design, affectedNets)
            : currentState;
        if (state.inspectionFailed || state.selectedUnroutedPins.isEmpty()) {
            return state;
        }
        if (samePinIdentitySet(state.globalUnroutedPins, state.selectedUnroutedPins)) {
            state = routeTimingDrivenAttempt(
                design,
                affectedNets,
                null,
                softPreserve,
                "all_global_unrouted_null_timing_driven",
                routeAttempts,
                false
            );
            if (state.selectedUnroutedPins.isEmpty()) {
                return state;
            }
        }
        Map<String, List<SitePinInst>> byNet = pinsByNet(state.selectedUnroutedPins);
        for (List<SitePinInst> pins : byNet.values()) {
            if (pins.isEmpty()) {
                continue;
            }
            state = routeTimingDrivenAttempt(
                design,
                affectedNets,
                pins,
                softPreserve,
                "per_net_timing_driven",
                routeAttempts,
                false
            );
            if (state.selectedUnroutedPins.isEmpty()) {
                return state;
            }
        }
        List<SitePinInst> pinsRemaining = new ArrayList<>(state.selectedUnroutedPins);
        for (SitePinInst pin : pinsRemaining) {
            if (pin == null) {
                continue;
            }
            state = inspectPostRepairState(design, affectedNets);
            if (state.selectedUnroutedPins.isEmpty()) {
                return state;
            }
            SitePinInst currentPin = matchingPinByIdentity(state.selectedUnroutedPins, sitePinIdentity(pin));
            if (currentPin == null) {
                continue;
            }
            state = routeTimingDrivenAttempt(
                design,
                affectedNets,
                List.of(currentPin),
                softPreserve,
                "per_pin_timing_driven",
                routeAttempts,
                false
            );
            if (state.selectedUnroutedPins.isEmpty()) {
                return state;
            }
        }
        return inspectPostRepairState(design, affectedNets);
    }

    private static PostRepairState routeTimingDrivenAttempt(
        Design design,
        Set<String> affectedNets,
        Collection<SitePinInst> pinsToRoute,
        boolean softPreserve,
        String method,
        List<Map<String, Object>> routeAttempts,
        boolean propagateFailure
    ) {
        Map<String, Object> attempt = routeAttemptStart(method, pinsToRoute);
        try {
            Design routedDesign =
                PartialRouter.routeDesignPartialTimingDriven(design, pinsToRoute, softPreserve);
            PostRepairState state = inspectPostRepairState(routedDesign, affectedNets);
            completeRouteAttempt(attempt, state.inspectionFailed ? "inspection_failed" : "ok", state, null);
            addRouteAttempt(routeAttempts, attempt);
            return state;
        } catch (RuntimeException exc) {
            PostRepairState state = inspectPostRepairState(design, affectedNets);
            completeRouteAttempt(attempt, "failed", state, exc);
            addRouteAttempt(routeAttempts, attempt);
            if (!state.inspectionFailed && state.selectedUnroutedPins.isEmpty()) {
                return state;
            }
            if (propagateFailure) {
                throw exc;
            }
            return state;
        }
    }

    private static PostRepairState inspectPostRepairState(
        Design design,
        Set<String> affectedNets
    ) {
        try {
            PartialRouter.preprocess(design);
            List<SitePinInst> globalPins = PartialRouter.getUnroutedPins(design);
            return new PostRepairState(globalPins, selectedUnroutedPins(globalPins, affectedNets));
        } catch (RuntimeException exc) {
            return PostRepairState.inspectionFailed(exc);
        }
    }

    private static Map<String, Object> routeAttemptStart(
        String method,
        Collection<SitePinInst> pinsToRoute
    ) {
        Map<String, Object> attempt = new LinkedHashMap<>();
        attempt.put("method", method == null ? "" : method);
        attempt.put("input_pin_count", pinsToRoute == null ? null : pinsToRoute.size());
        attempt.put("input_pin_examples", boundedPinIdentities(pinsToRoute, 12));
        attempt.put("input_pin_net_counts", pinCountsByNet(pinsToRoute));
        return attempt;
    }

    private static void completeRouteAttempt(
        Map<String, Object> attempt,
        String status,
        PostRepairState state,
        RuntimeException exc
    ) {
        if (attempt == null) {
            return;
        }
        PostRepairState safeState = state == null ? new PostRepairState(List.of(), List.of()) : state;
        attempt.put("status", status == null ? "" : status);
        attempt.put("inspection_failed", safeState.inspectionFailed);
        attempt.put("inspection_error", safeState.inspectionError);
        attempt.put("global_unrouted_pin_count_after", safeState.globalUnroutedPins.size());
        attempt.put("selected_unrouted_pin_count_after", safeState.selectedUnroutedPins.size());
        attempt.put(
            "selected_unrouted_pin_examples_after",
            boundedPinIdentities(safeState.selectedUnroutedPins, 12)
        );
        attempt.put(
            "selected_unrouted_pin_net_counts_after",
            pinCountsByNet(safeState.selectedUnroutedPins)
        );
        if (exc != null) {
            attempt.put("exception_class", exc.getClass().getName());
            attempt.put("exception_message", exc.getMessage() == null ? "" : exc.getMessage());
            attempt.put(
                "exception_cause",
                exc.getCause() == null
                    ? ""
                    : exc.getCause().getClass().getName()
                        + ": "
                        + (exc.getCause().getMessage() == null ? "" : exc.getCause().getMessage())
            );
        }
    }

    private static void addRouteAttempt(
        List<Map<String, Object>> attempts,
        Map<String, Object> attempt
    ) {
        if (attempts == null || attempt == null || attempts.size() >= 12) {
            return;
        }
        attempts.add(attempt);
    }

    private static boolean samePinIdentitySet(
        Collection<SitePinInst> left,
        Collection<SitePinInst> right
    ) {
        Set<String> leftSet = new LinkedHashSet<>(sitePinEvidenceNames(left));
        Set<String> rightSet = new LinkedHashSet<>(sitePinEvidenceNames(right));
        return leftSet.equals(rightSet);
    }

    private static Map<String, List<SitePinInst>> pinsByNet(Collection<SitePinInst> pins) {
        Map<String, List<SitePinInst>> byNet = new LinkedHashMap<>();
        if (pins == null) {
            return byNet;
        }
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            String netName = pinNetName(pin);
            byNet.computeIfAbsent(netName, ignored -> new ArrayList<>()).add(pin);
        }
        return byNet;
    }

    private static Map<String, Integer> pinCountsByNet(Collection<SitePinInst> pins) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        if (pins == null) {
            return counts;
        }
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            String netName = pinNetName(pin);
            counts.put(netName, counts.getOrDefault(netName, 0) + 1);
        }
        return counts;
    }

    private static String pinNetName(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        try {
            Net net = pin.getNet();
            return net == null || net.getName() == null ? "" : net.getName();
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    private static SitePinInst matchingPinByIdentity(
        Collection<SitePinInst> pins,
        String identity
    ) {
        if (pins == null || identity == null || identity.isEmpty()) {
            return null;
        }
        for (SitePinInst pin : pins) {
            if (identity.equals(sitePinIdentity(pin))) {
                return pin;
            }
        }
        return null;
    }

    private static List<String> boundedPinIdentities(
        Collection<SitePinInst> pins,
        int limit
    ) {
        List<String> identities = sitePinEvidenceNames(pins);
        int safeLimit = Math.max(0, limit);
        if (identities.size() <= safeLimit) {
            return identities;
        }
        return new ArrayList<>(identities.subList(0, safeLimit));
    }

    private static final class PostRepairState {
        private final List<SitePinInst> globalUnroutedPins;
        private final List<SitePinInst> selectedUnroutedPins;
        private final boolean inspectionFailed;
        private final String inspectionError;

        private PostRepairState(
            List<SitePinInst> globalUnroutedPins,
            List<SitePinInst> selectedUnroutedPins
        ) {
            this(globalUnroutedPins, selectedUnroutedPins, false, "");
        }

        private PostRepairState(
            List<SitePinInst> globalUnroutedPins,
            List<SitePinInst> selectedUnroutedPins,
            boolean inspectionFailed,
            String inspectionError
        ) {
            this.globalUnroutedPins = globalUnroutedPins == null ? List.of() : globalUnroutedPins;
            this.selectedUnroutedPins = selectedUnroutedPins == null
                ? List.of()
                : selectedUnroutedPins;
            this.inspectionFailed = inspectionFailed;
            this.inspectionError = inspectionError == null ? "" : inspectionError;
        }

        private static PostRepairState inspectionFailed(RuntimeException exc) {
            String message = exc == null
                ? ""
                : exc.getClass().getName() + ": " + (exc.getMessage() == null ? "" : exc.getMessage());
            return new PostRepairState(List.of(), List.of(), true, message);
        }
    }

    private static List<SitePinInst> selectedUnroutedPins(
        List<SitePinInst> unroutedPins,
        Set<String> affectedNetNames
    ) {
        List<SitePinInst> selected = new ArrayList<>();
        if (unroutedPins == null || affectedNetNames == null || affectedNetNames.isEmpty()) {
            return selected;
        }
        for (SitePinInst pin : unroutedPins) {
            if (pin == null) {
                continue;
            }
            try {
                Net net = pin.getNet();
                if (net != null && affectedNetNames.contains(net.getName())) {
                    selected.add(pin);
                }
            } catch (RuntimeException ignored) {
                continue;
            }
        }
        return selected;
    }

    private static Map<String, Object> selectedRepairDiagnostics(
        Design design,
        Set<String> affectedNetNames,
        List<SitePinInst> globalBeforePins,
        List<SitePinInst> selectedBeforePins,
        List<SitePinInst> selectedAfterPins
    ) {
        Map<String, Object> diagnostics = new LinkedHashMap<>();
        diagnostics.put("selected_unrouted_pins_source", "partial_router_get_unrouted_pins_after_preprocess");
        diagnostics.put(
            "global_unrouted_pin_count_after_preprocess",
            globalBeforePins == null ? 0 : globalBeforePins.size()
        );
        diagnostics.put(
            "selected_unrouted_pin_count_after_preprocess",
            selectedBeforePins == null ? 0 : selectedBeforePins.size()
        );
        diagnostics.put(
            "selected_unrouted_pin_count_after_repair",
            selectedAfterPins == null ? 0 : selectedAfterPins.size()
        );
        putAffectedNetDiagnostics(
            diagnostics,
            design,
            affectedNetNames,
            selectedBeforePins,
            selectedAfterPins,
            "not_run",
            null
        );
        return diagnostics;
    }

    private static void putAffectedNetDiagnostics(
        Map<String, Object> diagnostics,
        Design design,
        Set<String> affectedNetNames,
        Collection<SitePinInst> selectedBeforePins,
        Collection<SitePinInst> selectedAfterPins,
        String routeStatus,
        RuntimeException routeException
    ) {
        if (diagnostics == null) {
            return;
        }
        diagnostics.put(
            "affected_net_diagnostics",
            affectedNetDiagnostics(
                design,
                affectedNetNames,
                selectedBeforePins,
                selectedAfterPins,
                routeStatus,
                routeException
            )
        );
    }

    private static List<Map<String, Object>> affectedNetDiagnostics(
        Design design,
        Set<String> affectedNetNames,
        Collection<SitePinInst> selectedBeforePins,
        Collection<SitePinInst> selectedAfterPins,
        String routeStatus,
        RuntimeException routeException
    ) {
        List<Map<String, Object>> diagnostics = new ArrayList<>();
        if (design == null || affectedNetNames == null) {
            return diagnostics;
        }
        Map<String, Integer> beforeCounts = pinCountsByNet(selectedBeforePins);
        Map<String, Integer> afterCounts = pinCountsByNet(selectedAfterPins);
        Map<String, List<SitePinInst>> beforePinsByNet = pinsByNet(selectedBeforePins);
        Map<String, List<SitePinInst>> afterPinsByNet = pinsByNet(selectedAfterPins);
        for (String netName : affectedNetNames) {
            Net net = design.getNet(netName);
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("net", netName);
            item.put("present", net != null);
            item.put("source_present", net != null && net.getSource() != null);
            item.put(
                "sink_count",
                net == null || net.getSinkPins() == null ? 0 : net.getSinkPins().size()
            );
            item.put("pip_count", net == null || net.getPIPs() == null ? 0 : net.getPIPs().size());
            item.put(
                "selected_unrouted_pin_count_before",
                beforeCounts.getOrDefault(netName, 0)
            );
            item.put(
                "selected_unrouted_pin_count_after",
                afterCounts.getOrDefault(netName, 0)
            );
            item.put(
                "selected_unrouted_pin_examples_before",
                boundedPinIdentities(beforePinsByNet.get(netName), 8)
            );
            item.put(
                "selected_unrouted_pin_examples_after",
                boundedPinIdentities(afterPinsByNet.get(netName), 8)
            );
            item.put("route_status", routeStatus == null ? "" : routeStatus);
            if (routeException != null) {
                item.put("exception_class", routeException.getClass().getName());
                item.put(
                    "exception_message",
                    routeException.getMessage() == null ? "" : routeException.getMessage()
                );
            }
            diagnostics.add(item);
        }
        return diagnostics;
    }

    public static List<String> sitePinEvidenceNames(Collection<SitePinInst> pins) {
        List<String> names = new ArrayList<>();
        if (pins == null) {
            return names;
        }
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            String identity = sitePinIdentity(pin);
            if (!identity.isEmpty()) {
                names.add(identity);
            }
        }
        return uniqueStrings(names);
    }

    public static List<String> siteNamesFromPins(Collection<SitePinInst> pins) {
        List<String> names = new ArrayList<>();
        if (pins == null) {
            return names;
        }
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            String site = pin.getSiteInstName();
            if (site != null && !site.isEmpty()) {
                names.add(site);
            }
        }
        return uniqueStrings(names);
    }

    public static String sitePinIdentity(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        String site = pin.getSiteInstName();
        String sitePin = pin.getSitePinName();
        if (site != null && !site.isEmpty() && sitePin != null && !sitePin.isEmpty()) {
            return site + "/" + sitePin;
        }
        String name = pin.getName();
        return name == null ? "" : name;
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> result = new ArrayList<>();
        if (values == null) {
            return result;
        }
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || !seen.add(value)) {
                continue;
            }
            result.add(value);
        }
        return result;
    }
}
