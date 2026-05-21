#!/usr/bin/env python3
"""Replay the generic RapidWright sandbox directly from plan JSON.

This is a debugging harness for the P6 generic sandbox. It avoids the full
portfolio benchmark loop and never starts Vivado. It compiles a tiny Java
runner in the same package as the sandbox lowering code, lowers one or more
clustered-replication plan JSON files into SandboxEditPlan operations, runs
SandboxRunner on a supplied DCP, and writes the raw sandbox measurements.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
JAVA_SOURCE_ROOT = REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java"
TMP_ROOT = REPO_ROOT / "tools" / "phase6" / "tmp"
RUNNER_CLASS = "com.fpl26.rw.edit.SandboxReplayMain"
RUNNER_SOURCE = r"""
package com.fpl26.rw.edit;

import com.fpl26.rw.sandbox.SandboxEditPlan;
import com.fpl26.rw.sandbox.SandboxEditApplier;
import com.fpl26.rw.sandbox.SandboxMeasurement;
import com.fpl26.rw.sandbox.SandboxRequest;
import com.fpl26.rw.sandbox.SandboxResult;
import com.fpl26.rw.sandbox.SandboxRunner;
import com.fpl26.rw.sandbox.SandboxAffectedBranchSeed;
import com.fpl26.rw.sandbox.SandboxRepairScopeAudit;
import com.fpl26.rw.sandbox.SandboxTimingIntent;
import com.fpl26.rw.sandbox.SandboxTimingMeasurement;
import com.fpl26.rw.sandbox.SandboxWorker;
import com.fpl26.rw.sandbox.BurdenProbePath;
import com.fpl26.rw.sandbox.CellPlaceOp;
import com.fpl26.rw.sandbox.NetUnrouteOp;
import com.fpl26.rw.sandbox.RouteRepairScopeSpec;
import com.fpl26.rw.context.WorkerTimingContext;
import com.fpl26.rw.context.WorkerTimingContextParser;
import com.fpl26.rw.context.WorkerCriticalPath;
import com.fpl26.rw.context.WorkerCriticalPathSegment;

import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.fpl26.rw.edit.RouteRepair;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.device.Site;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class SandboxReplayMain {
    private SandboxReplayMain() {
    }

    public static void main(String[] args) throws Exception {
        try {
            if (args.length < 13 || ((args.length - 11) % 2) != 0) {
                throw new IllegalArgumentException(
                    "usage: SandboxReplayMain <dcp> <worker_count> <lower_only> "
                        + "<skip_route_repair> <skip_timing> <write_dcp_dir_or_empty> "
                        + "<timing_context_json_or_empty> "
                        + "<probe_budget> "
                        + "<plan_json> <candidate_id>..."
                );
            }
            Path dcp = Path.of(args[0]);
            int workerCount = Integer.parseInt(args[1]);
            boolean lowerOnly = Boolean.parseBoolean(args[2]);
            boolean skipRouteRepair = Boolean.parseBoolean(args[3]);
            boolean skipTiming = Boolean.parseBoolean(args[4]);
            boolean originalOnly = Boolean.parseBoolean(args[5]);
            boolean skipOriginal = Boolean.parseBoolean(args[6]);
            boolean inspectNetsOnly = Boolean.parseBoolean(args[7]);
            String writeDcpDirRaw = args[8];
            Path writeDcpDir = writeDcpDirRaw.isEmpty() ? null : Path.of(writeDcpDirRaw);
            String timingContextRaw = args[9];
            int probeBudget = Integer.parseInt(args[10]);
            WorkerTimingContext timingContext = timingContextRaw.isEmpty()
                ? WorkerTimingContext.empty()
                : WorkerTimingContextParser.parse(Files.readString(Path.of(timingContextRaw)));
            List<SandboxEditPlan> editPlans = new ArrayList<>();
            List<Map<String, Object>> lowered = new ArrayList<>();
            for (int index = 11; index < args.length; index += 2) {
                String planSpec = args[index];
                String candidateId = args[index + 1];
                SandboxEditPlan editPlan = planSpec.startsWith("synthetic:")
                    ? syntheticPlan(dcp, planSpec.substring("synthetic:".length()), candidateId, timingContext)
                    : SandboxPlanLowering.fromPlanJson(Files.readString(Path.of(planSpec)), candidateId, timingContext);
                editPlans.add(editPlan);
                Map<String, Object> row = new LinkedHashMap<>();
                row.put("candidate_id", candidateId);
                row.put("plan_path", planSpec);
                row.put("cell_clone_count", editPlan.cellClones().size());
                row.put("cell_placement_count", editPlan.cellPlacements().size());
                row.put("controlled_ff_clone_count", editPlan.controlledFfClones().size());
                row.put("pin_disconnect_count", editPlan.pinDisconnects().size());
                row.put("pin_connect_count", editPlan.pinConnects().size());
                row.put("sink_move_count", editPlan.sinkMoves().size());
                row.put("net_create_count", editPlan.netCreates().size());
                row.put("net_unroute_count", editPlan.netUnroutes().size());
                row.put("net_fanout_cut_count", editPlan.netFanoutCuts().size());
                row.put("repair_scope", editPlan.repairScope().affectedNetNames());
                row.put("expected_changed_cells", editPlan.expectedChangedCells());
                row.put("expected_changed_nets", editPlan.expectedChangedNets());
                row.put("expected_changed_sinks", editPlan.expectedChangedSinks());
                row.put("affected_branch_seed_count", editPlan.affectedBranchSeeds().size());
                row.put("affected_branch_seed_kind_counts", countAffectedBranchSeedKinds(editPlan.affectedBranchSeeds()));
                row.put("affected_branch_seed_sample", sampleAffectedBranchSeeds(editPlan.affectedBranchSeeds(), 16));
                row.put("timing_intent", timingIntentSummary(editPlan.timingIntent()));
                lowered.add(row);
            }
            Map<String, Object> output = new LinkedHashMap<>();
            output.put("status", "ok");
            output.put("original_dcp", dcp.toString());
            output.put("worker_count", workerCount);
            output.put("lower_only", lowerOnly);
            output.put("skip_route_repair", skipRouteRepair);
            output.put("skip_timing", skipTiming);
            output.put("original_only", originalOnly);
            output.put("skip_original", skipOriginal);
            output.put("inspect_nets_only", inspectNetsOnly);
            output.put("write_dcp_dir", writeDcpDir == null ? "" : writeDcpDir.toString());
            output.put("timing_context_path", timingContextRaw);
            output.put("probe_budget", probeBudget);
            output.put("timing_context_critical_path_count", timingContext.criticalPathCount());
            output.put("timing_context_critical_path_indices", timingContext.criticalPathIndices());
            output.put("lowered_edit_plans", lowered);
            if (lowerOnly) {
                output.put("sandbox_result", Map.of());
            } else if (inspectNetsOnly) {
                output.put("net_diagnostics", inspectNets(dcp));
                output.put("plan_net_diagnostics", inspectPlanNets(dcp, editPlans));
                output.put("burden_probe_endpoint_diagnostics", inspectBurdenProbeEndpoints(dcp, editPlans));
                output.put("sandbox_result", Map.of());
            } else if (!originalOnly && !skipOriginal && !skipRouteRepair && !skipTiming && writeDcpDir == null) {
                SandboxResult result = new SandboxRunner().run(
                    new SandboxRequest(dcp, editPlans, workerCount, timingContext, probeBudget)
                );
                output.put("sandbox_result", result.toMap());
            } else {
                output.put(
                    "sandbox_result",
                    runStageReplay(
                        dcp,
                        editPlans,
                        skipRouteRepair,
                        skipTiming,
                        writeDcpDir,
                        originalOnly,
                        skipOriginal,
                        probeBudget
                    )
                );
            }
            System.out.println(EditJson.jsonValue(output, false));
        } catch (Throwable exc) {
            Map<String, Object> output = new LinkedHashMap<>();
            output.put("status", "failed");
            output.put("exception_class", exc.getClass().getName());
            output.put("exception_message", exc.getMessage() == null ? "" : exc.getMessage());
            System.out.println(EditJson.jsonValue(output, false));
            System.exit(2);
        }
    }

    private static Map<String, Object> runStageReplay(
        Path dcp,
        List<SandboxEditPlan> editPlans,
        boolean skipRouteRepair,
        boolean skipTiming,
        Path writeDcpDir,
        boolean originalOnly,
        boolean skipOriginal,
        int probeBudget
    ) throws Exception {
        List<Map<String, Object>> measurements = new ArrayList<>();
        SandboxTimingIntent sharedIntent = sharedBatchTimingIntent(editPlans);
        if (!skipOriginal) {
            measurements.add(
                measureStage(
                    dcp,
                    SandboxEditPlan.noop("original_noop", sharedIntent),
                    true,
                    true,
                    skipTiming,
                    writeDcpDir,
                    probeBudget
                )
            );
        }
        if (!originalOnly) {
            for (SandboxEditPlan plan : editPlans) {
                SandboxEditPlan mergedPlan = plan.withTimingIntent(
                    mergeBatchTimingIntent(sharedIntent, plan.timingIntent())
                );
                measurements.add(
                    measureStage(
                        dcp,
                        mergedPlan,
                        false,
                        skipRouteRepair,
                        skipTiming,
                        writeDcpDir,
                        probeBudget
                    )
                );
            }
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("status", "stage_replay");
        result.put("shared_timing_intent", timingIntentSummary(sharedIntent));
        result.put("measurements", measurements);
        return result;
    }

    private static SandboxTimingIntent sharedBatchTimingIntent(List<SandboxEditPlan> editPlans) {
        if (editPlans == null || editPlans.isEmpty()) {
            return SandboxTimingIntent.empty();
        }
        List<WorkerCriticalPath> criticalPaths = List.of();
        LinkedHashSet<String> affectedNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> reroutedNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> movedCellNames = new LinkedHashSet<>();
        LinkedHashSet<String> movedPinNames = new LinkedHashSet<>();
        LinkedHashSet<String> movedSinkPinNames = new LinkedHashSet<>();
        LinkedHashSet<String> burdenedExistingNetNames = new LinkedHashSet<>();
        LinkedHashSet<String> boundaryNetNames = new LinkedHashSet<>();
        LinkedHashSet<BurdenProbePath> burdenProbePaths = new LinkedHashSet<>();
        LinkedHashSet<String> burdenProbeSinkPinNames = new LinkedHashSet<>();
        for (SandboxEditPlan plan : editPlans) {
            SandboxTimingIntent intent = plan == null ? null : plan.timingIntent();
            if (intent == null) {
                continue;
            }
            if (criticalPaths.isEmpty() && !intent.criticalPaths().isEmpty()) {
                criticalPaths = intent.criticalPaths();
            }
            addAll(affectedNetNames, intent.affectedNetNames());
            addAll(reroutedNetNames, intent.reroutedNetNames());
            addAll(movedCellNames, intent.movedCellNames());
            addAll(movedPinNames, intent.movedPinNames());
            addAll(movedSinkPinNames, intent.movedSinkPinNames());
            addAll(burdenedExistingNetNames, intent.burdenedExistingNetNames());
            addAll(boundaryNetNames, intent.boundaryNetNames());
            addAllBurdenProbePaths(burdenProbePaths, intent.burdenProbePaths());
            addAll(burdenProbeSinkPinNames, intent.burdenProbeSinkPinNames());
        }
        return new SandboxTimingIntent(
            criticalPaths,
            List.copyOf(affectedNetNames),
            List.copyOf(reroutedNetNames),
            List.copyOf(movedCellNames),
            List.copyOf(movedPinNames),
            List.copyOf(movedSinkPinNames),
            List.of(),
            List.copyOf(burdenedExistingNetNames),
            List.copyOf(boundaryNetNames),
            List.copyOf(burdenProbePaths),
            List.copyOf(burdenProbeSinkPinNames),
            List.of(),
            List.of()
        );
    }

    private static SandboxTimingIntent mergeBatchTimingIntent(
        SandboxTimingIntent sharedIntent,
        SandboxTimingIntent editIntent
    ) {
        SandboxTimingIntent shared = sharedIntent == null
            ? SandboxTimingIntent.empty()
            : sharedIntent;
        SandboxTimingIntent edit = editIntent == null
            ? SandboxTimingIntent.empty()
            : editIntent;
        return new SandboxTimingIntent(
            shared.criticalPaths(),
            union(shared.affectedNetNames(), edit.affectedNetNames()),
            union(shared.reroutedNetNames(), edit.reroutedNetNames()),
            union(shared.movedCellNames(), edit.movedCellNames()),
            union(shared.movedPinNames(), edit.movedPinNames()),
            union(shared.movedSinkPinNames(), edit.movedSinkPinNames()),
            edit.createdOrDestinationNetNames(),
            union(shared.burdenedExistingNetNames(), edit.burdenedExistingNetNames()),
            union(shared.boundaryNetNames(), edit.boundaryNetNames()),
            unionBurdenProbePaths(shared.burdenProbePaths(), edit.burdenProbePaths()),
            union(shared.burdenProbeSinkPinNames(), edit.burdenProbeSinkPinNames()),
            edit.pathPinRemaps(),
            edit.netRemaps()
        );
    }

    private static List<String> union(Collection<String> left, Collection<String> right) {
        LinkedHashSet<String> values = new LinkedHashSet<>();
        addAll(values, left);
        addAll(values, right);
        return List.copyOf(values);
    }

    private static List<BurdenProbePath> unionBurdenProbePaths(
        Collection<BurdenProbePath> left,
        Collection<BurdenProbePath> right
    ) {
        LinkedHashSet<BurdenProbePath> values = new LinkedHashSet<>();
        addAllBurdenProbePaths(values, left);
        addAllBurdenProbePaths(values, right);
        return List.copyOf(values);
    }

    private static void addAll(Set<String> target, Collection<String> values) {
        if (target == null || values == null) {
            return;
        }
        for (String value : values) {
            if (value != null && !value.isEmpty()) {
                target.add(value);
            }
        }
    }

    private static void addAllBurdenProbePaths(
        Set<BurdenProbePath> target,
        Collection<BurdenProbePath> values
    ) {
        if (target == null || values == null) {
            return;
        }
        for (BurdenProbePath value : values) {
            if (
                value != null
                    && !value.sourcePinName().isEmpty()
                    && !value.sinkPinName().isEmpty()
            ) {
                target.add(value);
            }
        }
    }

    private static Map<String, Object> timingIntentSummary(SandboxTimingIntent intent) {
        Map<String, Object> row = new LinkedHashMap<>();
        SandboxTimingIntent safe = intent == null ? SandboxTimingIntent.empty() : intent;
        row.put("critical_path_count", safe.criticalPaths().size());
        row.put("affected_net_count", safe.affectedNetNames().size());
        row.put("rerouted_net_count", safe.reroutedNetNames().size());
        row.put("moved_cell_count", safe.movedCellNames().size());
        row.put("moved_pin_count", safe.movedPinNames().size());
        row.put("moved_sink_pin_count", safe.movedSinkPinNames().size());
        row.put("created_or_destination_net_count", safe.createdOrDestinationNetNames().size());
        row.put("burdened_existing_net_count", safe.burdenedExistingNetNames().size());
        row.put("boundary_net_count", safe.boundaryNetNames().size());
        row.put("burden_probe_path_count", safe.burdenProbePaths().size());
        row.put("burden_probe_sink_pin_count", safe.burdenProbeSinkPinNames().size());
        row.put("path_pin_remap_count", safe.pathPinRemaps().size());
        row.put("net_remap_count", safe.netRemaps().size());
        row.put("affected_net_sample", sampleStrings(safe.affectedNetNames(), 12));
        row.put("burdened_existing_net_sample", sampleStrings(safe.burdenedExistingNetNames(), 12));
        row.put("boundary_net_sample", sampleStrings(safe.boundaryNetNames(), 12));
        row.put("burden_probe_path_sample", sampleBurdenProbePaths(safe.burdenProbePaths(), 16));
        row.put("burden_probe_sink_pin_sample", sampleStrings(safe.burdenProbeSinkPinNames(), 16));
        return row;
    }

    private static List<String> sampleStrings(List<String> values, int limit) {
        if (values == null || values.isEmpty() || limit <= 0) {
            return List.of();
        }
        return values.subList(0, Math.min(values.size(), limit));
    }

    private static List<Map<String, Object>> sampleBurdenProbePaths(
        List<BurdenProbePath> paths,
        int limit
    ) {
        List<Map<String, Object>> rows = new ArrayList<>();
        if (paths == null || limit <= 0) {
            return rows;
        }
        for (BurdenProbePath path : paths) {
            if (path == null || rows.size() >= limit) {
                continue;
            }
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("net", path.netName());
            row.put("source_pin", path.sourcePinName());
            row.put("sink_pin", path.sinkPinName());
            row.put("kind", path.probeKind());
            rows.add(row);
        }
        return rows;
    }

    private static Map<String, Integer> countAffectedBranchSeedKinds(List<SandboxAffectedBranchSeed> seeds) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        if (seeds == null) {
            return counts;
        }
        for (SandboxAffectedBranchSeed seed : seeds) {
            if (seed == null) {
                continue;
            }
            String kind = seed.kind().jsonValue();
            counts.put(kind, counts.getOrDefault(kind, 0) + 1);
        }
        return counts;
    }

    private static List<Map<String, Object>> sampleAffectedBranchSeeds(
        List<SandboxAffectedBranchSeed> seeds,
        int limit
    ) {
        List<Map<String, Object>> rows = new ArrayList<>();
        if (seeds == null || limit <= 0) {
            return rows;
        }
        for (SandboxAffectedBranchSeed seed : seeds) {
            if (seed == null || rows.size() >= limit) {
                continue;
            }
            rows.add(seed.toMap());
        }
        return rows;
    }

    private static SandboxEditPlan syntheticPlan(
        Path dcp,
        String kind,
        String candidateId,
        WorkerTimingContext timingContext
    ) {
        Design design = Design.readCheckpoint(dcp);
        WorkerCriticalPathSegment segment = firstResolvedCriticalSegment(design, timingContext);
        if (segment == null) {
            throw new IllegalArgumentException("synthetic sandbox plan requires a resolvable critical-path net");
        }
        String netName = segment.netName();
        if ("reroute_first_critical_net".equals(kind)) {
            return new SandboxEditPlan(
                candidateId,
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(new NetUnrouteOp(netName)),
                List.of(),
                new RouteRepairScopeSpec(List.of(netName), true),
                new SandboxTimingIntent(
                    timingContext.criticalPaths(),
                    List.of(netName),
                    List.of(netName),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of()
                ),
                List.of(),
                0,
                1,
                0,
                "synthetic_reroute_first_critical_net"
            );
        }
        if ("same_site_move_first_critical_cell".equals(kind)) {
            String pinName = firstExistingPin(design, segment.sourcePinName(), segment.sinkPinName());
            if (pinName.isEmpty()) {
                throw new IllegalArgumentException("synthetic site move requires a resolvable critical-path pin");
            }
            Cell cell = design.getCell(cellName(pinName));
            if (cell == null || cell.getSiteName() == null || cell.getBELName() == null) {
                throw new IllegalArgumentException("synthetic site move requires a placed critical-path cell");
            }
            return new SandboxEditPlan(
                candidateId,
                List.of(),
                List.of(new CellPlaceOp(cell.getName(), cell.getSiteName(), cell.getBELName(), Map.of())),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                RouteRepairScopeSpec.none(),
                new SandboxTimingIntent(
                    timingContext.criticalPaths(),
                    List.of(netName),
                    List.of(),
                    List.of(cell.getName()),
                    List.of(pinName),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of()
                ),
                List.of(),
                1,
                0,
                0,
                "synthetic_same_site_move_first_critical_cell"
            );
        }
        if ("move_first_critical_cell_to_empty_site".equals(kind)) {
            String pinName = firstExistingPin(design, segment.sourcePinName(), segment.sinkPinName());
            if (pinName.isEmpty()) {
                throw new IllegalArgumentException("synthetic site move requires a resolvable critical-path pin");
            }
            Cell cell = design.getCell(cellName(pinName));
            Site target = firstEmptyCompatibleSite(design, cell);
            if (cell == null || target == null || cell.getBELName() == null) {
                throw new IllegalArgumentException("synthetic site move could not find an empty compatible target site");
            }
            List<String> affectedNets = criticalPathNetsTouchingCell(timingContext, cell.getName());
            if (affectedNets.isEmpty()) {
                affectedNets = List.of(netName);
            }
            List<String> movedPins = criticalPathPinsTouchingCell(timingContext, cell.getName());
            if (movedPins.isEmpty()) {
                movedPins = List.of(pinName);
            }
            return new SandboxEditPlan(
                candidateId,
                List.of(),
                List.of(new CellPlaceOp(cell.getName(), target.getName(), cell.getBELName(), Map.of())),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                affectedNets.stream().map(NetUnrouteOp::new).toList(),
                List.of(),
                new RouteRepairScopeSpec(affectedNets, true),
                new SandboxTimingIntent(
                    timingContext.criticalPaths(),
                    affectedNets,
                    affectedNets,
                    List.of(cell.getName()),
                    movedPins,
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of(),
                    List.of()
                ),
                List.of(),
                1,
                affectedNets.size(),
                0,
                "synthetic_move_first_critical_cell_to_empty_site"
            );
        }
        throw new IllegalArgumentException("unknown synthetic sandbox plan: " + kind);
    }

    private static Site firstEmptyCompatibleSite(Design design, Cell cell) {
        if (design == null || cell == null || cell.getSite() == null || cell.getBELName() == null) {
            return null;
        }
        Map<com.xilinx.rapidwright.device.SiteTypeEnum, java.util.Set<String>> placements =
            cell.getCompatiblePlacements(design.getDevice());
        Site best = null;
        int bestDistance = Integer.MAX_VALUE;
        for (Site site : design.getDevice().getAllSites()) {
            if (site == null || site.equals(cell.getSite()) || design.getSiteInstFromSite(site) != null) {
                continue;
            }
            java.util.Set<String> belNames = placements.get(site.getSiteTypeEnum());
            if (belNames == null || !belNames.contains(cell.getBELName()) || site.getBEL(cell.getBELName()) == null) {
                continue;
            }
            int distance = Math.abs(site.getInstanceX() - cell.getSite().getInstanceX())
                + Math.abs(site.getInstanceY() - cell.getSite().getInstanceY());
            if (distance < bestDistance) {
                best = site;
                bestDistance = distance;
            }
        }
        return best;
    }

    private static List<String> criticalPathNetsTouchingCell(
        WorkerTimingContext timingContext,
        String cellName
    ) {
        List<String> nets = new ArrayList<>();
        for (WorkerCriticalPath path : timingContext.criticalPaths()) {
            for (WorkerCriticalPathSegment segment : path.segments()) {
                if (
                    cellName.equals(cellName(segment.sourcePinName()))
                        || cellName.equals(cellName(segment.sinkPinName()))
                ) {
                    if (!segment.netName().isEmpty() && !nets.contains(segment.netName())) {
                        nets.add(segment.netName());
                    }
                }
            }
        }
        return nets;
    }

    private static List<String> criticalPathPinsTouchingCell(
        WorkerTimingContext timingContext,
        String cellName
    ) {
        List<String> pins = new ArrayList<>();
        for (WorkerCriticalPath path : timingContext.criticalPaths()) {
            for (WorkerCriticalPathSegment segment : path.segments()) {
                if (cellName.equals(cellName(segment.sourcePinName())) && !pins.contains(segment.sourcePinName())) {
                    pins.add(segment.sourcePinName());
                }
                if (cellName.equals(cellName(segment.sinkPinName())) && !pins.contains(segment.sinkPinName())) {
                    pins.add(segment.sinkPinName());
                }
            }
        }
        return pins;
    }

    private static WorkerCriticalPathSegment firstResolvedCriticalSegment(
        Design design,
        WorkerTimingContext timingContext
    ) {
        for (WorkerCriticalPath path : timingContext.criticalPaths()) {
            for (WorkerCriticalPathSegment segment : path.segments()) {
                Net net = segment.netName().isEmpty() ? null : design.getNet(segment.netName());
                if (net != null && !isClockOrStatic(net)) {
                    return segment;
                }
            }
        }
        return null;
    }

    private static String firstExistingPin(Design design, String first, String second) {
        for (String pin : List.of(first, second)) {
            if (!pin.isEmpty() && design.getCell(cellName(pin)) != null) {
                return pin;
            }
        }
        return "";
    }

    private static boolean isClockOrStatic(Net net) {
        if (net == null) {
            return true;
        }
        try {
            return net.isClockNet() || net.isStaticNet();
        } catch (RuntimeException exc) {
            return false;
        }
    }

    private static String cellName(String logicalPin) {
        int slash = logicalPin == null ? -1 : logicalPin.lastIndexOf('/');
        return slash <= 0 ? "" : logicalPin.substring(0, slash);
    }

    private static List<Map<String, Object>> inspectNets(Path dcp) {
        Design design = Design.readCheckpoint(dcp);
        List<Map<String, Object>> rows = new ArrayList<>();
        for (com.xilinx.rapidwright.design.Net net : design.getNets()) {
            if (net == null) {
                continue;
            }
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("name", net.getName());
            row.put("fanout", Math.max(0, net.getFanOut()));
            row.put("pip_count", net.getPIPs() == null ? 0 : net.getPIPs().size());
            row.put("source", net.getSource() == null ? "" : String.valueOf(net.getSource()));
            row.put("type", net.getType() == null ? "" : String.valueOf(net.getType()));
            rows.add(row);
        }
        rows.sort((left, right) -> Integer.compare(
            ((Number) right.get("fanout")).intValue(),
            ((Number) left.get("fanout")).intValue()
        ));
        return rows.size() > 32 ? rows.subList(0, 32) : rows;
    }

    private static List<Map<String, Object>> inspectPlanNets(
        Path dcp,
        List<SandboxEditPlan> editPlans
    ) {
        Design design = Design.readCheckpoint(dcp);
        LinkedHashSet<String> netNames = new LinkedHashSet<>();
        for (SandboxEditPlan plan : editPlans) {
            SandboxTimingIntent intent = plan == null ? null : plan.timingIntent();
            if (intent == null) {
                continue;
            }
            addAll(netNames, intent.affectedNetNames());
            addAll(netNames, intent.reroutedNetNames());
            addAll(netNames, intent.createdOrDestinationNetNames());
            addAll(netNames, intent.burdenedExistingNetNames());
            addAll(netNames, intent.boundaryNetNames());
            for (BurdenProbePath path : intent.burdenProbePaths()) {
                if (path != null && !path.netName().isEmpty()) {
                    netNames.add(path.netName());
                }
            }
        }
        List<Map<String, Object>> rows = new ArrayList<>();
        for (String netName : netNames) {
            Net net = design.getNet(netName);
            rows.add(netDiagnostic(design, netName, net));
        }
        return rows;
    }

    private static List<Map<String, Object>> inspectBurdenProbeEndpoints(
        Path dcp,
        List<SandboxEditPlan> editPlans
    ) {
        Design design = Design.readCheckpoint(dcp);
        List<Map<String, Object>> rows = new ArrayList<>();
        for (SandboxEditPlan plan : editPlans) {
            SandboxTimingIntent intent = plan == null ? null : plan.timingIntent();
            if (intent == null) {
                continue;
            }
            for (BurdenProbePath path : intent.burdenProbePaths()) {
                if (path == null) {
                    continue;
                }
                Map<String, Object> row = new LinkedHashMap<>();
                row.put("candidate_id", plan.candidateId());
                row.put("net", path.netName());
                row.put("source_pin", path.sourcePinName());
                row.put("sink_pin", path.sinkPinName());
                row.put("kind", path.probeKind());
                row.put("source_cell_exists", design.getCell(cellName(path.sourcePinName())) != null);
                row.put("sink_cell_exists", design.getCell(cellName(path.sinkPinName())) != null);
                Net explicitNet = path.netName().isEmpty() ? null : design.getNet(path.netName());
                row.put("explicit_net_present", explicitNet != null);
                row.put("explicit_net_source", explicitNet == null || explicitNet.getSource() == null ? "" : String.valueOf(explicitNet.getSource()));
                row.put("explicit_net_fanout", explicitNet == null ? 0 : Math.max(0, explicitNet.getFanOut()));
                rows.add(row);
                if (rows.size() >= 128) {
                    return rows;
                }
            }
        }
        return rows;
    }

    private static Map<String, Object> netDiagnostic(
        Design design,
        String netName,
        Net net
    ) {
        Map<String, Object> row = new LinkedHashMap<>();
        row.put("name", netName);
        row.put("present", net != null);
        row.put("clock_or_static", isClockOrStatic(net));
        row.put("fanout", net == null ? 0 : Math.max(0, net.getFanOut()));
        row.put("pip_count", net == null || net.getPIPs() == null ? 0 : net.getPIPs().size());
        row.put("source", net == null || net.getSource() == null ? "" : String.valueOf(net.getSource()));
        row.put("source_site_pin", net == null || net.getSource() == null ? "" : safeSitePinName(net.getSource()));
        row.put("source_site_wire", net == null || net.getSource() == null ? "" : safeSiteWireName(net.getSource()));
        row.put("source_logical_pin_candidates", net == null || net.getSource() == null ? List.of() : logicalPinCandidatesForSitePin(design, net.getSource()));
        row.put("type", net == null || net.getType() == null ? "" : String.valueOf(net.getType()));
        List<String> sinks = new ArrayList<>();
        if (net != null && net.getSinkPins() != null) {
            for (com.xilinx.rapidwright.design.SitePinInst sink : net.getSinkPins()) {
                if (sink != null) {
                    sinks.add(String.valueOf(sink));
                    if (sinks.size() >= 16) {
                        break;
                    }
                }
            }
        }
        row.put("sink_sample", sinks);
        return row;
    }

    private static List<Map<String, Object>> logicalPinCandidatesForSitePin(
        Design design,
        com.xilinx.rapidwright.design.SitePinInst sitePin
    ) {
        List<Map<String, Object>> rows = new ArrayList<>();
        if (design == null || sitePin == null || sitePin.getSiteInst() == null) {
            return rows;
        }
        String sitePinName = safeSitePinName(sitePin);
        String siteWireName = safeSiteWireName(sitePin);
        for (Cell cell : design.getCells()) {
            if (cell == null || cell.getSiteInst() == null || !cell.getSiteInst().equals(sitePin.getSiteInst())) {
                continue;
            }
            for (String logicalPin : cell.getPinMappingsL2P().keySet()) {
                Map<String, Object> row = new LinkedHashMap<>();
                row.put("cell", cell.getName());
                row.put("logical_pin", logicalPin);
                String logicalSiteWire = "";
                String correspondingSitePin = "";
                try {
                    logicalSiteWire = cell.getSiteWireNameFromLogicalPin(logicalPin);
                } catch (RuntimeException ignored) {
                }
                try {
                    correspondingSitePin = cell.getCorrespondingSitePinName(logicalPin);
                } catch (RuntimeException ignored) {
                }
                row.put("logical_site_wire", logicalSiteWire);
                row.put("corresponding_site_pin", correspondingSitePin);
                row.put("site_wire_match", siteWireName != null && !siteWireName.isEmpty() && siteWireName.equals(logicalSiteWire));
                row.put("site_pin_match", sitePinName != null && !sitePinName.isEmpty() && sitePinName.equals(correspondingSitePin));
                rows.add(row);
            }
            if (rows.size() >= 64) {
                return rows;
            }
        }
        return rows;
    }

    private static String safeSiteWireName(com.xilinx.rapidwright.design.SitePinInst sitePin) {
        if (sitePin == null) {
            return "";
        }
        try {
            String name = sitePin.getSiteWireName();
            return name == null ? "" : name;
        } catch (RuntimeException exc) {
            return "";
        }
    }

    private static String safeSitePinName(com.xilinx.rapidwright.design.SitePinInst sitePin) {
        if (sitePin == null) {
            return "";
        }
        try {
            String name = sitePin.getSitePinName();
            return normalizeSitePinName(name);
        } catch (RuntimeException exc) {
            return "";
        }
    }

    private static String normalizeSitePinName(String name) {
        if (name == null || name.isEmpty()) {
            return "";
        }
        int dot = name.lastIndexOf('.');
        if (dot >= 0 && dot + 1 < name.length()) {
            return name.substring(dot + 1);
        }
        return name;
    }

    private static Map<String, Object> measureStage(
        Path dcp,
        SandboxEditPlan plan,
        boolean originalNoop,
        boolean skipRouteRepair,
        boolean skipTiming,
        Path writeDcpDir,
        int probeBudget
    ) {
        Map<String, Object> row = new LinkedHashMap<>();
        String candidateId = plan == null || plan.candidateId().isEmpty()
            ? "unnamed_sandbox_candidate"
            : plan.candidateId();
        row.put("candidate_id", candidateId);
        row.put("original_noop", originalNoop);
        long startNs = System.nanoTime();
        try {
            long readStart = System.nanoTime();
            Design design = Design.readCheckpoint(dcp);
            row.put("read_checkpoint_ms", elapsedMs(readStart));
            long applyStart = System.nanoTime();
            SandboxEditApplier.ApplySummary applySummary =
                originalNoop ? new SandboxEditApplier.ApplySummary(0, 0, 0) : SandboxEditApplier.apply(design, plan);
            row.put("apply_ms", elapsedMs(applyStart));
            row.put("changed_cells", applySummary.changedCells());
            row.put("changed_nets", applySummary.changedNets());
            row.put("changed_sinks", applySummary.changedSinks());
            SandboxRepairScopeAudit.ScopeSnapshot repairScopeBefore =
                originalNoop ? null : SandboxRepairScopeAudit.capture(design, plan);
            Map<String, Object> routeEvidence = new LinkedHashMap<>();
            if (originalNoop || skipRouteRepair || plan.repairScope() == null || !plan.repairScope().repairUnroutedPins()) {
                routeEvidence.put("status", originalNoop ? "not_run" : "skipped");
                routeEvidence.put("unrouted_pin_count_after", 0);
            } else {
                long routeStart = System.nanoTime();
                RwRouteRepairEvidence evidence = plan.netFanoutCuts().isEmpty()
                    ? RouteRepair.repairUnroutedPinsOnSelectedNetsWithRwRoute(
                        design,
                        plan.repairScope().affectedNetNames()
                    )
                    : RouteRepair.repairFanoutUnroutedPinsWithRwRoute(design);
                row.put("route_repair_ms", elapsedMs(routeStart));
                routeEvidence.putAll(evidence.toMap());
                routeEvidence.put("status", evidence.status);
                routeEvidence.put("unrouted_pin_count_after", evidence.afterPins.size());
            }
            SandboxRepairScopeAudit repairScopeAudit =
                originalNoop || skipRouteRepair
                    ? SandboxRepairScopeAudit.notRun()
                    : SandboxRepairScopeAudit.auditAfterRepair(design, plan, repairScopeBefore, routeEvidence);
            routeEvidence.put("repair_scope_audit", repairScopeAudit.toMap());
            row.put("route_repair_evidence", routeEvidence);
            SandboxEditPlan timingPlan = withAuditSeeds(plan, repairScopeAudit);
            if (!skipTiming) {
                long timingStart = System.nanoTime();
                SandboxTimingMeasurement.TimingSnapshot timing =
                    SandboxTimingMeasurement.measure(design, timingPlan, probeBudget);
                row.put("timing_ms", elapsedMs(timingStart));
                row.put("sandbox_score_ps", timing.scorePs());
                row.put("sandbox_worst_full_path_probe_delay_ps", timing.scorePs());
                row.put("sandbox_relief_worst_delay_ps", timing.reliefWorstDelayPs());
                row.put("sandbox_burden_worst_delay_ps", timing.burdenWorstDelayPs());
                row.put("sandbox_timing_mode", timing.timingMode());
                row.put("sandbox_timing_status", timing.timingStatus());
                row.put("selected_path_indices", timing.selectedPathIndices());
                row.put("relief_path_count", timing.reliefPathCount());
                row.put("burden_probe_count", timing.burdenProbeCount());
                row.put("resolved_burden_probe_count", timing.resolvedBurdenProbeCount());
                row.put("unresolved_burden_probe_count", timing.unresolvedBurdenProbeCount());
                row.put("resolved_path_count", timing.resolvedPathCount());
                row.put("unresolved_path_count", timing.unresolvedPathCount());
                row.put("resolved_segment_count", timing.resolvedSegmentCount());
                row.put("unresolved_segment_count", timing.unresolvedSegmentCount());
                row.put("worst_path_kind", timing.worstPathKind());
                row.put("worst_path_id", timing.worstPathId());
                row.put("cap_status", timing.capStatus());
                row.put("cap_reason", timing.capReason());
                row.put("cap_object", timing.capObject());
                row.put("cap_value", timing.capValue());
                row.put("cap_limit", timing.capLimit());
                row.put("probe_coverage_summary", timing.probeCoverageSummary());
                row.put("timing_exception_class", timing.exceptionClass());
                row.put("timing_exception_message", timing.exceptionMessage());
            }
            if (writeDcpDir != null) {
                Files.createDirectories(writeDcpDir);
                Path out = writeDcpDir.resolve(safeFileName(candidateId) + ".dcp");
                long writeStart = System.nanoTime();
                design.writeCheckpoint(out);
                row.put("write_checkpoint_ms", elapsedMs(writeStart));
                row.put("written_dcp", out.toString());
            }
            row.put("complete", true);
        } catch (Throwable exc) {
            row.put("complete", false);
            row.put("exception_class", exc.getClass().getName());
            row.put("exception_message", exc.getMessage() == null ? "" : exc.getMessage());
        }
        row.put("total_ms", elapsedMs(startNs));
        return row;
    }

    private static SandboxEditPlan withAuditSeeds(
        SandboxEditPlan plan,
        SandboxRepairScopeAudit audit
    ) {
        if (plan == null || audit == null || audit.changedBranchSeeds().isEmpty()) {
            return plan;
        }
        List<SandboxAffectedBranchSeed> merged = new ArrayList<>(plan.affectedBranchSeeds());
        merged.addAll(audit.changedBranchSeeds());
        return plan.withAffectedBranchSeeds(merged);
    }

    private static long elapsedMs(long startNs) {
        return Math.max(0L, (System.nanoTime() - startNs) / 1_000_000L);
    }

    private static String safeFileName(String value) {
        String cleaned = value == null ? "candidate" : value.replaceAll("[^A-Za-z0-9._-]+", "_");
        if (cleaned.isEmpty()) {
            return "candidate";
        }
        return cleaned.length() > 96 ? cleaned.substring(0, 96) : cleaned;
    }
}
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=None,
        help=(
            "Benchmark artifact directory, either the scenario directory or its logs/ child. "
            "When provided, the latest rw_clustered_replication_plan_*.json, "
            "critical_paths_0001.json, and official_output.dcp are inferred when omitted."
        ),
    )
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help=(
            "Only parse current sandbox artifacts and path-coverage evidence. "
            "This does not compile or run the Java replay helper."
        ),
    )
    parser.add_argument("--dcp", type=Path, default=None, help="Original/input DCP to load in the sandbox")
    parser.add_argument(
        "--plan-json",
        action="append",
        type=Path,
        help="Clustered replication plan JSON. May be repeated. Wrapper files with replication_plan are accepted.",
    )
    parser.add_argument(
        "--synthetic-plan",
        action="append",
        choices=(
            "reroute_first_critical_net",
            "same_site_move_first_critical_cell",
            "move_first_critical_cell_to_empty_site",
        ),
        default=[],
        help="Fabricate a generic sandbox edit plan from the first critical path in the timing context.",
    )
    parser.add_argument(
        "--candidate-id",
        action="append",
        default=[],
        help="Candidate id for the matching --plan-json. Defaults to a deterministic id from the plan.",
    )
    parser.add_argument("--worker-count", type=int, default=1)
    parser.add_argument(
        "--probe-budget",
        type=int,
        default=512,
        help=(
            "Bounded affected-path probe budget passed to the Java sandbox replay. "
            "Defaults to the production fallback of 512."
        ),
    )
    parser.add_argument(
        "--timing-context-json",
        type=Path,
        default=None,
        help=(
            "Worker timing context JSON with critical_paths, a raw contest_critical_paths "
            "array, or a wrapper containing contest_critical_paths. Required for timing replay."
        ),
    )
    parser.add_argument(
        "--compile",
        choices=("auto", "always", "never"),
        default="auto",
        help="Compile Java worker classes into tools/phase6/tmp/_sandbox_replay_classes.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output JSON path. Defaults to tools/phase6/tmp/sandbox_replay_<timestamp>.json.",
    )
    parser.add_argument("--keep-normalized-plans", action="store_true")
    parser.add_argument(
        "--lower-only",
        action="store_true",
        help="Only lower plan JSON into SandboxEditPlan counts; do not load or edit a DCP.",
    )
    parser.add_argument(
        "--skip-route-repair",
        action="store_true",
        help="Apply sandbox edits but skip RouteRepair; implies staged replay instead of SandboxRunner.",
    )
    parser.add_argument(
        "--skip-timing",
        action="store_true",
        help="Skip RapidWright TimingManager measurement; implies staged replay instead of SandboxRunner.",
    )
    parser.add_argument(
        "--write-dcp-dir",
        type=Path,
        default=None,
        help="Write each replayed sandbox design DCP into this directory; implies staged replay.",
    )
    parser.add_argument(
        "--original-only",
        action="store_true",
        help="In staged replay, measure only the original/no-op design.",
    )
    parser.add_argument(
        "--skip-original",
        action="store_true",
        help="In staged replay, skip original/no-op and measure only edit plans.",
    )
    parser.add_argument(
        "--inspect-nets-only",
        action="store_true",
        help="Load the DCP and report top fanout nets without applying edits or timing.",
    )
    parser.add_argument(
        "--post-reject-critical-paths",
        type=Path,
        default=None,
        help="Vivado post-reject critical-path JSON used to check sandbox evidence coverage.",
    )
    parser.add_argument(
        "--post-reject-path-index",
        type=int,
        default=1,
        help="1-based path_index to inspect from --post-reject-critical-paths. Defaults to 1.",
    )
    parser.add_argument(
        "--check-seed-pin",
        action="append",
        default=[],
        help="Pin that should be searched in sandbox evidence. May be repeated.",
    )
    parser.add_argument(
        "--check-endpoint-pin",
        action="append",
        default=[],
        help="Endpoint pin that should be searched in sandbox evidence. May be repeated.",
    )
    parser.add_argument(
        "--check-path-pin",
        action="append",
        default=[],
        help="Additional path pin to search in sandbox evidence. May be repeated.",
    )
    return parser.parse_args()


def discover_rapidwright_jar() -> Path:
    sys.path.insert(0, str(REPO_ROOT / "src"))
    from fpl26_agent.config import discover_rapidwright_jar as discover

    return Path(discover())


def normalize_plan(plan_path: Path, out_path: Path) -> tuple[Path, str]:
    raw = json.loads(plan_path.read_text(encoding="utf-8"))
    plan = raw.get("replication_plan") if isinstance(raw, dict) else None
    if plan is None:
        plan = raw
    if not isinstance(plan, dict):
        raise ValueError(f"{plan_path} does not contain a plan object")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(plan, indent=2, sort_keys=False), encoding="utf-8")
    candidate_id = default_candidate_id(plan, plan_path)
    return out_path, candidate_id


def normalize_timing_context(context_path: Path, out_path: Path) -> Path:
    raw = json.loads(context_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("critical_paths"), list):
        context = raw
    elif isinstance(raw, dict) and isinstance(raw.get("contest_critical_paths"), list):
        context = {
            "critical_path_source": "vivado_contest_paths",
            "critical_paths": raw["contest_critical_paths"],
        }
    elif isinstance(raw, list):
        context = {
            "critical_path_source": "vivado_contest_paths",
            "critical_paths": raw,
        }
    else:
        raise ValueError(
            f"{context_path} must contain timing_context.critical_paths or contest_critical_paths"
        )
    if not context.get("critical_paths"):
        raise ValueError(f"{context_path} does not contain any critical paths")
    diversity = diversity_evidence_from_value(raw)
    if diversity.get("present") and "critical_path_diversity" not in context:
        context["critical_path_diversity"] = diversity["evidence"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(context, indent=2, sort_keys=False), encoding="utf-8")
    return out_path


def default_candidate_id(plan: dict[str, Any], plan_path: Path) -> str:
    replication_type = str(plan.get("replication_type") or "clustered_candidate")
    selected = plan.get("selected_object") if isinstance(plan.get("selected_object"), dict) else {}
    source_cell = str(selected.get("source_cell") or selected.get("logical_name") or "")
    source_net = str(selected.get("source_net") or "")
    placement_targets = plan.get("placement_targets") if isinstance(plan.get("placement_targets"), list) else []
    placement = ""
    if placement_targets and isinstance(placement_targets[0], dict):
        first = placement_targets[0]
        placement = f"{first.get('site') or first.get('placement_target_site') or ''}/{first.get('bel') or first.get('placement_target_bel') or ''}"
    basis = "|".join(item for item in (replication_type, source_cell, source_net, placement) if item)
    return basis or f"{replication_type}|{plan_path.stem}"


def compile_java(classes_dir: Path, rapidwright_jar: Path, helper_source: Path) -> dict[str, Any]:
    classes_dir.mkdir(parents=True, exist_ok=True)
    source_list = classes_dir.parent / "sandbox_replay_sources.txt"
    java_sources = sorted(str(path) for path in JAVA_SOURCE_ROOT.rglob("*.java"))
    java_sources.append(str(helper_source))
    source_list.write_text(
        "\n".join([
            "-cp",
            str(rapidwright_jar),
            "-d",
            str(classes_dir),
            *java_sources,
        ]),
        encoding="utf-8",
    )
    completed = subprocess.run(
        ["javac", f"@{source_list}"],
        cwd=REPO_ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    result = {
        "javac_returncode": completed.returncode,
        "javac_stdout": completed.stdout,
        "javac_stderr": completed.stderr,
        "javac_source_list": str(source_list),
    }
    if completed.returncode != 0:
        raise RuntimeError(json.dumps(result, sort_keys=True))
    return result


def parse_runner_stdout(stdout: str, stderr: str, returncode: int) -> dict[str, Any]:
    stripped = stdout.strip()
    if stripped:
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass
        for line in reversed(stripped.splitlines()):
            candidate = line.strip()
            if not candidate.startswith("{"):
                continue
            try:
                parsed = json.loads(candidate)
                parsed["java_stdout_prefix"] = stripped[: stripped.rfind(candidate)].rstrip()
                return parsed
            except json.JSONDecodeError:
                continue
    return {
        "status": "failed",
        "exception_class": "non_json_java_stdout",
        "exception_message": "Java runner did not emit parseable JSON",
        "java_returncode": returncode,
        "java_stdout": stdout,
        "java_stderr": stderr,
    }


def infer_artifact_paths(args: argparse.Namespace) -> tuple[Path | None, list[Path], Path | None, Path | None]:
    dcp = args.dcp.resolve() if args.dcp is not None else None
    plan_jsons = [path.resolve() for path in (args.plan_json or [])]
    timing_context = args.timing_context_json.resolve() if args.timing_context_json is not None else None
    post_reject_paths = (
        args.post_reject_critical_paths.resolve()
        if args.post_reject_critical_paths is not None
        else None
    )
    if args.artifact_dir is None:
        return dcp, plan_jsons, timing_context, post_reject_paths

    artifact = args.artifact_dir.resolve()
    logs_dir = artifact if artifact.name == "logs" else artifact / "logs"
    scenario_dir = artifact.parent if artifact.name == "logs" else artifact
    if not logs_dir.exists():
        raise FileNotFoundError(f"artifact logs directory not found: {logs_dir}")
    if not plan_jsons:
        plans = sorted(logs_dir.glob("rw_clustered_replication_plan_*.json"))
        if not plans:
            raise FileNotFoundError(f"no rw_clustered_replication_plan_*.json under {logs_dir}")
        plan_jsons = [plans[-1].resolve()]
    if dcp is None:
        inferred_dcp = scenario_dir / "official_output.dcp"
        if inferred_dcp.exists():
            dcp = inferred_dcp.resolve()
    if timing_context is None:
        inferred_context = logs_dir / "critical_paths_0001.json"
        if inferred_context.exists():
            timing_context = inferred_context.resolve()
    if post_reject_paths is None:
        post_reject = sorted(logs_dir.glob("post_reject_critical_paths_*.json"))
        if post_reject:
            post_reject_paths = post_reject[0].resolve()
    return dcp, plan_jsons, timing_context, post_reject_paths


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def critical_paths_from_value(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    if not isinstance(value, dict):
        return []
    for key in ("critical_paths", "contest_critical_paths"):
        rows = value.get(key)
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    timing_context = value.get("timing_context")
    if isinstance(timing_context, dict):
        rows = timing_context.get("critical_paths")
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    return []


def diversity_evidence_from_value(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {"present": False, "reason": "timing_context_not_object"}
    candidate_keys = (
        "critical_path_diversity",
        "contest_critical_path_diversity",
        "diversity_evidence",
        "production_diversity_evidence",
    )
    for key in candidate_keys:
        row = value.get(key)
        if isinstance(row, dict):
            return {
                "present": True,
                "source_key": key,
                "evidence": row,
            }
    timing_context = value.get("timing_context")
    if isinstance(timing_context, dict):
        nested = diversity_evidence_from_value(timing_context)
        if nested.get("present"):
            nested["source_key"] = "timing_context." + str(nested.get("source_key"))
            return nested
    return {
        "present": False,
        "reason": "structured_diversity_evidence_absent_in_artifact",
    }


def replication_plan_from_file(path: Path) -> dict[str, Any]:
    raw = load_json(path)
    plan = raw.get("replication_plan") if isinstance(raw, dict) else None
    if plan is None:
        plan = raw
    if not isinstance(plan, dict):
        raise ValueError(f"{path} does not contain a replication plan object")
    return plan


def sandbox_summary_view(plan: dict[str, Any]) -> dict[str, Any]:
    """Return the plan object that carries sandbox decision fields.

    Successful plan artifacts store sandbox evidence directly on the replication
    plan. Some rejected/no-plan artifacts instead preserve the same fields under
    sandbox_rejection_evidence. Summary replay should explain both shapes.
    """
    if not isinstance(plan, dict):
        return {}
    evidence = plan.get("sandbox_rejection_evidence")
    if isinstance(evidence, dict):
        merged = dict(plan)
        merged.update(evidence)
        return merged
    return plan


def short_value(value: Any, limit: int = 240) -> str:
    text = str(value)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)] + "..."


def classify_candidate_id(candidate_id: Any) -> str:
    text = str(candidate_id or "")
    lowered = text.lower()
    if lowered.startswith("ff_driver_fanout_replication_v1") or "ff_driver_fanout" in lowered:
        return "FF"
    if lowered.startswith("lut_cell_replication_v1") or "lut_cell" in lowered:
        return "LUT"
    if lowered.startswith("short_cone_replication_v1") or "short_cone" in lowered:
        return "SHORT_CONE"
    if lowered.startswith("equivalent_driver_rewire_v1") or "equivalent_driver" in lowered:
        return "ED"
    if "ff" in lowered and "clone" in lowered:
        return "FF"
    return "UNKNOWN"


def extract_site_bel(candidate_id: Any) -> dict[str, str]:
    text = str(candidate_id or "")
    patterns = (
        r"replica_\d+@(?P<site>[A-Z]+_X\d+Y\d+)/(?P<bel>[A-Za-z0-9_]+)",
        r"target=(?P<site>[A-Z]+_X\d+Y\d+)/(?P<bel>[A-Za-z0-9_]+)",
        r"@(?P<site>[A-Z]+_X\d+Y\d+)/(?P<bel>[A-Za-z0-9_]+)@",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return {
                "site": match.group("site"),
                "bel": match.group("bel"),
            }
    return {"site": "", "bel": ""}


def replication_type_from_candidate_id(candidate_id: Any) -> str:
    text = str(candidate_id or "")
    if "|" in text:
        return text.split("|", 1)[0]
    return ""


def sandbox_measurement_summary(row: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "candidate_id",
        "candidate_order",
        "original_noop",
        "complete_and_routed",
        "apply_succeeded",
        "route_repair_succeeded",
        "route_repair_status",
        "unrouted_pin_count",
        "sandbox_score_ps",
        "sandbox_worst_full_path_probe_delay_ps",
        "sandbox_worst_rw_path_delay_ps",
        "sandbox_worst_ensemble_delay_ps",
        "sandbox_vivado_skeleton_worst_delay_ps",
        "sandbox_relief_worst_delay_ps",
        "sandbox_burden_worst_delay_ps",
        "downstream_worst_delay_ps",
        "worst_path_kind",
        "worst_path_id",
        "downstream_worst_path_id",
        "selected_path_indices",
        "relief_path_count",
        "burden_probe_count",
        "resolved_burden_probe_count",
        "unresolved_burden_probe_count",
        "downstream_probe_count",
        "resolved_downstream_probe_count",
        "unresolved_downstream_probe_count",
        "resolved_path_count",
        "unresolved_path_count",
        "resolved_segment_count",
        "unresolved_segment_count",
        "exception_class",
        "exception_message",
    )
    summary: dict[str, Any] = {}
    for field in fields:
        if field in row:
            summary[field] = row[field]
    if "candidate_id" in summary:
        summary["candidate_id_short"] = short_value(summary["candidate_id"], 180)
    if "worst_path_kind" in summary:
        summary["worst_full_path_probe_kind"] = summary["worst_path_kind"]
    if "worst_path_id" in summary:
        summary["worst_full_path_probe_key"] = summary["worst_path_id"]
    coverage = row.get("probe_coverage_summary")
    route_repair_evidence = row.get("route_repair_evidence")
    if isinstance(route_repair_evidence, dict):
        repair_audit = route_repair_evidence.get("repair_scope_audit")
        if isinstance(repair_audit, dict):
            summary["repair_scope_audit"] = repair_audit
            summary["repair_scope_audit_status"] = repair_audit.get("status")
            summary["repair_scope_audit_changed_branch_seed_count"] = repair_audit.get(
                "changed_branch_seed_count"
            )
    if not isinstance(coverage, dict) and isinstance(route_repair_evidence, dict):
        coverage = route_repair_evidence.get("probe_coverage_summary")
    if isinstance(coverage, dict):
        summary["probe_coverage_summary"] = coverage
        summary["probe_coverage_by_kind"] = coverage.get("probe_coverage_by_kind", {})
        derived_caps = coverage.get("derived_caps")
        if isinstance(derived_caps, dict):
            summary["probe_budget"] = derived_caps.get("probe_budget")
            summary["derived_probe_caps"] = derived_caps
        summary["selected_full_path_probe_count"] = coverage.get(
            "selected_full_path_probe_count"
        )
        summary["timing_graph_resolved_full_path_probe_count"] = coverage.get(
            "timing_graph_resolved_full_path_probe_count"
        )
        summary["timing_graph_unresolved_full_path_probe_count"] = coverage.get(
            "timing_graph_unresolved_full_path_probe_count"
        )
        sibling_summary = sibling_probe_summary(coverage)
        summary["sibling_probe_summary"] = sibling_summary
        summary["sibling_eligible_count"] = sibling_summary["eligible_count"]
        summary["sibling_selected_count"] = sibling_summary["selected_count"]
        summary["sibling_cap"] = sibling_summary["cap"]
        summary["vivado_only_warning"] = vivado_only_warning(coverage)
    else:
        summary["sibling_probe_summary"] = {
            "present": False,
            "reason": "probe_coverage_summary_absent_in_artifact",
            "eligible_count": 0,
            "selected_count": 0,
            "capped_count": 0,
            "cap": None,
        }
        summary["vivado_only_warning"] = {
            "present": False,
            "reason": "probe_coverage_summary_absent_in_artifact",
        }
    return summary


def sibling_probe_summary(coverage: dict[str, Any]) -> dict[str, Any]:
    by_kind = coverage.get("probe_coverage_by_kind")
    if not isinstance(by_kind, dict):
        by_kind = {}
    derived_caps = coverage.get("derived_caps")
    if not isinstance(derived_caps, dict):
        derived_caps = {}
    sibling_kinds = ("vivado_sibling_critical_path", "edit_family_sibling_path")
    eligible = 0
    selected = 0
    capped = 0
    rows: dict[str, Any] = {}
    for kind in sibling_kinds:
        row = by_kind.get(kind)
        if not isinstance(row, dict):
            continue
        rows[kind] = row
        eligible += int(row.get("generated") or 0)
        selected += int(row.get("resolved_full_path") or 0)
        capped += int(row.get("capped") or 0)
    return {
        "present": True,
        "eligible_count": eligible,
        "selected_count": selected,
        "capped_count": capped,
        "cap": derived_caps.get("sibling_path_reserve"),
        "per_family_cap": derived_caps.get("sibling_per_family_cap"),
        "per_endpoint_cap": derived_caps.get("sibling_per_endpoint_cap"),
        "coverage_by_kind": rows,
    }


def vivado_only_warning(coverage: dict[str, Any]) -> dict[str, Any]:
    by_kind = coverage.get("probe_coverage_by_kind")
    if not isinstance(by_kind, dict):
        return {"present": False, "reason": "probe_coverage_by_kind_absent"}
    vivado_resolved = 0
    non_vivado_resolved = 0
    non_vivado_generated = 0
    for kind, row in by_kind.items():
        if not isinstance(row, dict):
            continue
        resolved = int(row.get("resolved_full_path") or 0)
        generated = int(row.get("generated") or 0)
        if kind == "vivado_critical_path":
            vivado_resolved += resolved
        else:
            non_vivado_resolved += resolved
            non_vivado_generated += generated
    warning = vivado_resolved > 0 and non_vivado_generated > 0 and non_vivado_resolved == 0
    return {
        "present": warning,
        "vivado_resolved_full_path_count": vivado_resolved,
        "non_vivado_generated_probe_seed_count": non_vivado_generated,
        "non_vivado_resolved_full_path_count": non_vivado_resolved,
        "reason": (
            "score_effectively_vivado_critical_paths_only"
            if warning
            else "non_vivado_full_path_coverage_present_or_no_non_vivado_seeds"
        ),
    }


def sandbox_summary_from_plan(plan: dict[str, Any]) -> dict[str, Any]:
    noop = plan.get("sandbox_original_noop_result")
    results = plan.get("sandbox_results")
    if not isinstance(noop, dict):
        noop = {}
    if not isinstance(results, list):
        results = []
    sandbox_fields = (
        "sandbox_enabled",
        "sandbox_executed",
        "sandbox_status",
        "sandbox_score_mode",
        "sandbox_timing_mode",
        "sandbox_execution_mode",
        "sandbox_worker_count",
        "sandbox_candidate_count",
        "sandbox_parallel_candidate_count",
        "sandbox_path_ensemble_size",
        "sandbox_critical_path_count",
        "noop_score_ps",
        "best_edit_score_ps",
        "sandbox_delta_ps",
        "sandbox_noop_won",
        "sandbox_decision_kind",
        "sandbox_decision_message",
        "sandbox_selected_candidate_id",
        "sandbox_failure_kind",
        "sandbox_failure_reason",
        "final_consideration_candidate_count",
        "candidate_object_pool_count",
        "structural_ranked_candidate_count",
    )
    summary: dict[str, Any] = {field: plan.get(field) for field in sandbox_fields if field in plan}
    if "sandbox_selected_candidate_id" in summary:
        summary["sandbox_selected_candidate_id_short"] = short_value(
            summary["sandbox_selected_candidate_id"],
            220,
        )
    summary["sandbox_original_noop_result"] = sandbox_measurement_summary(noop)
    summary["sandbox_results"] = [
        sandbox_measurement_summary(row)
        for row in results
        if isinstance(row, dict)
    ]
    summary["sandbox_result_count"] = len(summary["sandbox_results"])
    failed_jobs = [
        row
        for row in summary["sandbox_results"]
        if row.get("complete_and_routed") is False
        or row.get("failure_classification") not in (None, "", "none")
        or row.get("exception_class")
    ]
    summary["sandbox_failed_job_count"] = len(failed_jobs)
    summary["sandbox_failed_jobs"] = failed_jobs
    all_measurements = [summary["sandbox_original_noop_result"], *summary["sandbox_results"]]
    summary["sandbox_vivado_only_warning_count"] = sum(
        1
        for row in all_measurements
        if isinstance(row.get("vivado_only_warning"), dict)
        and row["vivado_only_warning"].get("present")
    )
    summary["sandbox_deduped_candidate_count"] = len(plan.get("sandbox_deduped_candidates") or [])
    summary["sandbox_omitted_tactic_leader_count"] = len(
        plan.get("sandbox_omitted_tactic_leaders") or []
    )
    return summary


def sandbox_candidate_rows_from_plan(plan: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    selected_id = str(plan.get("sandbox_selected_candidate_id") or "")
    for index, item in enumerate(plan.get("final_consideration_set") or [], start=1):
        if not isinstance(item, dict):
            continue
        row = {
            "source": "final_consideration_set",
            "order": index,
            "candidate_id": item.get("candidate_id", ""),
            "candidate_id_short": short_value(item.get("candidate_id", ""), 180),
            "tactic": item.get("tactic", ""),
            "replication_type": item.get("replication_type", ""),
            "planner_admission_tier": item.get("planner_admission_tier", ""),
            "sandbox_family_key": item.get("sandbox_family_key", ""),
            "structural_impact_class": (
                item.get("structural_impact", {}).get("structural_impact_class", "")
                if isinstance(item.get("structural_impact"), dict)
                else ""
            ),
            "moved_critical_sink_count": (
                item.get("structural_impact", {}).get("moved_critical_sink_count", None)
                if isinstance(item.get("structural_impact"), dict)
                else None
            ),
            "source_fanout_drop": (
                item.get("structural_impact", {}).get("source_fanout_drop", None)
                if isinstance(item.get("structural_impact"), dict)
                else None
            ),
        }
        rows.append(row)
    for index, item in enumerate(plan.get("sandbox_results") or [], start=1):
        if not isinstance(item, dict):
            continue
        candidate_id = str(item.get("candidate_id") or "")
        site_bel = extract_site_bel(candidate_id)
        row = {
            "source": "sandbox_results",
            "order": item.get("candidate_order", index),
            "candidate_id": candidate_id,
            "candidate_id_short": short_value(candidate_id, 220),
            "tactic": classify_candidate_id(candidate_id),
            "replication_type": replication_type_from_candidate_id(candidate_id),
            "site": site_bel["site"],
            "bel": site_bel["bel"],
            "selected": candidate_id == selected_id,
            "complete_and_routed": item.get("complete_and_routed"),
            "apply_succeeded": item.get("apply_succeeded"),
            "route_repair_succeeded": item.get("route_repair_succeeded"),
            "score_ps": first_present(
                item,
                "sandbox_score_ps",
                "sandbox_worst_full_path_probe_delay_ps",
                "sandbox_worst_ensemble_delay_ps",
                "sandbox_worst_rw_path_delay_ps",
                "worst_probe_delay_ps",
                "sandbox_vivado_skeleton_worst_delay_ps",
            ),
            "relief_ps": item.get("sandbox_relief_worst_delay_ps"),
            "burden_ps": item.get("sandbox_burden_worst_delay_ps"),
            "worst_path_kind": item.get("worst_path_kind", item.get("worst_probe_kind", "")),
            "worst_path_id": item.get("worst_path_id", item.get("worst_probe_key", "")),
            "resolved_path_count": item.get("resolved_path_count", item.get("resolved_probe_count")),
            "resolved_burden_probe_count": item.get("resolved_burden_probe_count"),
            "resolved_downstream_probe_count": item.get("resolved_downstream_probe_count"),
            "failure_classification": item.get("failure_classification", ""),
            "exception_class": item.get("exception_class", ""),
            "exception_message": item.get("exception_message", ""),
        }
        rows.append(row)
    tactic_counts = Counter(
        row.get("tactic", "")
        for row in rows
        if row.get("source") == "sandbox_results" and row.get("tactic")
    )
    if tactic_counts:
        rows.append(
            {
                "source": "sandbox_candidate_tactic_counts",
                "counts": dict(sorted(tactic_counts.items())),
            }
        )
    return rows


def first_present(row: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row[key] is not None:
            return row[key]
    return None


def sandbox_evidence_from_plan(plan: dict[str, Any]) -> dict[str, Any]:
    evidence: dict[str, Any] = {}
    for key, value in plan.items():
        if key.startswith("sandbox_"):
            evidence[key] = value
    for key in (
        "noop_score_ps",
        "best_edit_score_ps",
        "edit_worst_rw_delay_ps",
        "noop_worst_rw_delay_ps",
        "final_consideration_set",
        "final_consideration_included",
        "final_consideration_reasons",
    ):
        if key in plan:
            evidence[key] = plan[key]
    return evidence


def find_term_paths(value: Any, term: str, limit: int = 20, path: str = "$") -> list[dict[str, Any]]:
    if not term:
        return []
    matches: list[dict[str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if len(matches) >= limit:
                break
            matches.extend(find_term_paths(child, term, limit - len(matches), f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            if len(matches) >= limit:
                break
            matches.extend(find_term_paths(child, term, limit - len(matches), f"{path}[{index}]"))
    elif isinstance(value, str):
        if term in value:
            matches.append({"path": path, "value": short_value(value, 500)})
    else:
        text = str(value)
        if term in text:
            matches.append({"path": path, "value": short_value(text, 500)})
    return matches[:limit]


def load_post_reject_path(path: Path | None, requested_index: int) -> dict[str, Any]:
    if path is None:
        return {}
    raw = load_json(path)
    critical_paths = raw.get("critical_paths") if isinstance(raw, dict) else None
    if not isinstance(critical_paths, list):
        raise ValueError(f"{path} does not contain critical_paths")
    selected: dict[str, Any] | None = None
    for row in critical_paths:
        if isinstance(row, dict) and int(row.get("path_index") or 0) == requested_index:
            selected = row
            break
    if selected is None and critical_paths and isinstance(critical_paths[0], dict):
        selected = critical_paths[0]
    if selected is None:
        return {}
    pins = selected.get("pins") if isinstance(selected.get("pins"), list) else []
    return {
        "source_file": str(path),
        "requested_path_index": requested_index,
        "path_index": selected.get("path_index"),
        "startpoint_pin": selected.get("startpoint_pin"),
        "endpoint_pin": selected.get("endpoint_pin"),
        "pins": pins,
        "pin_count": len(pins),
        "datapath_delay_ns": selected.get("datapath_delay_ns"),
        "slack_ns": selected.get("slack_ns"),
    }


def first_branch_key(path: dict[str, Any]) -> str:
    nets = path.get("nets")
    source_pins = path.get("net_source_pins")
    sink_pins = path.get("net_sink_pins")
    if isinstance(nets, list) and isinstance(source_pins, list) and isinstance(sink_pins, list):
        for net, source, sink in zip(nets, source_pins, sink_pins, strict=False):
            if net and source and sink:
                return f"{net}|{source}|{sink}"
    return ""


def timing_context_diversity_summary(
    timing_context_path: Path | None,
    post_reject_path: dict[str, Any],
    seed_pins: list[str],
    endpoint_pins: list[str],
    extra_pins: list[str],
) -> dict[str, Any]:
    if timing_context_path is None:
        return {"present": False, "reason": "missing_timing_context_json"}
    raw = load_json(timing_context_path)
    structured_evidence = diversity_evidence_from_value(raw)
    paths = critical_paths_from_value(raw)
    if not paths:
        return {
            "present": True,
            "path_count": 0,
            "reason": "no_critical_paths",
            "structured_diversity_evidence": structured_evidence,
        }
    startpoints = [str(path.get("startpoint_pin") or "") for path in paths]
    endpoints = [str(path.get("endpoint_pin") or "") for path in paths]
    first_branches = [first_branch_key(path) for path in paths]
    diverse_keys = [
        "|".join((start, end, branch))
        for start, end, branch in zip(startpoints, endpoints, first_branches, strict=False)
    ]
    terms: list[tuple[str, str]] = []
    for term in seed_pins:
        terms.append(("seed_pin", term))
    for term in endpoint_pins:
        terms.append(("endpoint_pin", term))
    for term in extra_pins:
        terms.append(("path_pin", term))
    if post_reject_path.get("startpoint_pin"):
        terms.append(("post_reject_startpoint", str(post_reject_path["startpoint_pin"])))
    if post_reject_path.get("endpoint_pin"):
        terms.append(("post_reject_endpoint", str(post_reject_path["endpoint_pin"])))
    for pin in post_reject_path.get("pins") or []:
        if isinstance(pin, str) and pin:
            terms.append(("post_reject_path_pin", pin))

    term_checks = []
    for kind, term in terms:
        matches = find_term_paths(raw, term, limit=12)
        term_checks.append(
            {
                "kind": kind,
                "term": term,
                "present_in_timing_context": bool(matches),
                "match_count_limited": len(matches),
                "matches": matches,
            }
        )

    start_counter = Counter(startpoints)
    endpoint_counter = Counter(endpoints)
    diverse_counter = Counter(diverse_keys)
    return {
        "present": True,
        "source_file": str(timing_context_path),
        "structured_diversity_evidence": structured_evidence,
        "path_count": len(paths),
        "unique_startpoint_count": len(set(startpoints)),
        "unique_endpoint_count": len(set(endpoints)),
        "unique_first_branch_count": len(set(branch for branch in first_branches if branch)),
        "unique_startpoint_endpoint_first_branch_count": len(set(diverse_keys)),
        "all_paths_same_startpoint": len(set(startpoints)) == 1,
        "all_paths_same_endpoint": len(set(endpoints)) == 1,
        "startpoint_sample": list(dict.fromkeys(startpoints[:16])),
        "endpoint_sample": list(dict.fromkeys(endpoints[:16])),
        "most_common_startpoints": [
            {"startpoint_pin": key, "count": count}
            for key, count in start_counter.most_common(8)
        ],
        "most_common_endpoints": [
            {"endpoint_pin": key, "count": count}
            for key, count in endpoint_counter.most_common(8)
        ],
        "duplicate_diverse_key_count": sum(count - 1 for count in diverse_counter.values() if count > 1),
        "term_checks": term_checks,
    }


def path_coverage_checks(
    plan: dict[str, Any],
    post_reject_path: dict[str, Any],
    seed_pins: list[str],
    endpoint_pins: list[str],
    extra_pins: list[str],
) -> dict[str, Any]:
    evidence = sandbox_evidence_from_plan(plan)
    full_plan = plan
    post_pins = [
        str(pin)
        for pin in (post_reject_path.get("pins") or [])
        if isinstance(pin, str) and pin
    ]
    terms: list[tuple[str, str]] = []
    for pin in seed_pins:
        terms.append(("seed_pin", pin))
    for pin in endpoint_pins:
        terms.append(("endpoint_pin", pin))
    for pin in extra_pins:
        terms.append(("path_pin", pin))
    if post_reject_path.get("startpoint_pin"):
        terms.append(("post_reject_startpoint", str(post_reject_path["startpoint_pin"])))
    if post_reject_path.get("endpoint_pin"):
        terms.append(("post_reject_endpoint", str(post_reject_path["endpoint_pin"])))
    for pin in post_pins:
        terms.append(("post_reject_path_pin", pin))
    deduped_terms: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for kind, term in terms:
        key = (kind, term)
        if key not in seen:
            seen.add(key)
            deduped_terms.append(key)

    checks = []
    for kind, term in deduped_terms:
        evidence_matches = find_term_paths(evidence, term, limit=12)
        full_plan_matches = find_term_paths(full_plan, term, limit=12)
        checks.append(
            {
                "kind": kind,
                "term": term,
                "present_in_sandbox_evidence": bool(evidence_matches),
                "present_in_full_plan_json": bool(full_plan_matches),
                "sandbox_evidence_match_count_limited": len(evidence_matches),
                "full_plan_match_count_limited": len(full_plan_matches),
                "sandbox_evidence_matches": evidence_matches,
                "full_plan_matches": full_plan_matches,
            }
        )

    measurement_rows: list[dict[str, Any]] = []
    noop = evidence.get("sandbox_original_noop_result")
    if isinstance(noop, dict):
        measurement_rows.append(noop)
    for row in evidence.get("sandbox_results") or []:
        if isinstance(row, dict):
            measurement_rows.append(row)
    seed_endpoint_pairs = []
    for seed in seed_pins:
        for endpoint in endpoint_pins:
            pair_rows = []
            for row in measurement_rows:
                serialized = json.dumps(row, ensure_ascii=False, sort_keys=True)
                if seed in serialized and endpoint in serialized:
                    pair_rows.append(short_value(row.get("candidate_id", "unknown"), 220))
            seed_endpoint_pairs.append(
                {
                    "seed_pin": seed,
                    "endpoint_pin": endpoint,
                    "present_together_in_any_measurement": bool(pair_rows),
                    "matching_measurement_candidate_ids": pair_rows[:10],
                }
            )

    post_reject_sequence_present = False
    if post_pins:
        serialized_evidence = json.dumps(evidence, ensure_ascii=False, sort_keys=True)
        post_reject_sequence_present = json.dumps(post_pins, ensure_ascii=False)[1:-1] in serialized_evidence

    return {
        "post_reject_path": post_reject_path,
        "checked_term_count": len(checks),
        "checks": checks,
        "seed_endpoint_pairs": seed_endpoint_pairs,
        "post_reject_exact_pin_sequence_present_in_sandbox_evidence": post_reject_sequence_present,
        "can_prove_exact_path_present": post_reject_sequence_present,
        "note": (
            "Current sandbox evidence contains aggregate counts and worst path ids, not a full "
            "materialized probe list. A seed or endpoint string match proves only that the term "
            "appears in logged sandbox evidence; exact path presence requires the exact pin "
            "sequence or a probe id containing both seed and endpoint."
        ),
    }


def artifact_summary(plan_paths: list[Path], post_reject_path: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    summaries = []
    coverage = []
    for plan_path in plan_paths:
        plan = replication_plan_from_file(plan_path)
        summary_plan = sandbox_summary_view(plan)
        summaries.append(
            {
                "plan_path": str(plan_path),
                "sandbox_summary": sandbox_summary_from_plan(summary_plan),
                "candidate_summary": sandbox_candidate_rows_from_plan(summary_plan),
            }
        )
        coverage.append(
            {
                "plan_path": str(plan_path),
                "path_coverage": path_coverage_checks(
                    summary_plan,
                    post_reject_path,
                    args.check_seed_pin,
                    args.check_endpoint_pin,
                    args.check_path_pin,
                ),
            }
        )
    return {
        "timing_context_diversity": timing_context_diversity_summary(
            args.timing_context_json,
            post_reject_path,
            args.check_seed_pin,
            args.check_endpoint_pin,
            args.check_path_pin,
        ),
        "plan_summaries": summaries,
        "path_coverage_checks": coverage,
    }


def main() -> int:
    args = parse_args()
    dcp, inferred_plan_jsons, timing_context_arg, post_reject_paths = infer_artifact_paths(args)
    args.plan_json = inferred_plan_jsons
    args.timing_context_json = timing_context_arg
    args.post_reject_critical_paths = post_reject_paths
    post_reject_path = load_post_reject_path(post_reject_paths, args.post_reject_path_index)
    if dcp is None and not args.summary_only:
        raise ValueError("provide --dcp or --artifact-dir with official_output.dcp")
    if dcp is not None and not dcp.exists():
        raise FileNotFoundError(dcp)
    plan_count = len(args.plan_json or []) + len(args.synthetic_plan or [])
    if plan_count == 0:
        raise ValueError("provide at least one --plan-json or --synthetic-plan")
    if args.candidate_id and len(args.candidate_id) != plan_count:
        raise ValueError("--candidate-id must be supplied once per --plan-json/--synthetic-plan")
    timing_required = not (args.lower_only or args.inspect_nets_only or args.skip_timing)
    if timing_required and args.timing_context_json is None and not args.summary_only:
        raise ValueError("--timing-context-json is required when replay timing is enabled")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if args.summary_only:
        output_path = args.output
        if output_path is None:
            output_path = TMP_ROOT / f"sandbox_replay_summary_{timestamp}.json"
        output_path = output_path.resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        parsed = {
            "status": "summary_only",
            "original_dcp": "" if dcp is None else str(dcp),
            "normalized_plan_paths": [str(path) for path in (args.plan_json or [])],
            "timing_context_path": "" if args.timing_context_json is None else str(args.timing_context_json),
            "post_reject_critical_paths": "" if post_reject_paths is None else str(post_reject_paths),
            "artifact_summary": artifact_summary(args.plan_json or [], post_reject_path, args),
        }
        output_path.write_text(json.dumps(parsed, indent=2, sort_keys=False), encoding="utf-8")
        print(output_path)
        return 0

    work_dir = TMP_ROOT / f"_sandbox_replay_{timestamp}"
    normalized_dir = work_dir / "plans"
    source_dir = work_dir / "src" / "com" / "fpl26" / "rw" / "edit"
    source_dir.mkdir(parents=True, exist_ok=True)
    helper_source = source_dir / "SandboxReplayMain.java"
    helper_source.write_text(textwrap.dedent(RUNNER_SOURCE).strip() + "\n", encoding="utf-8")

    plan_specs: list[str] = []
    candidate_ids: list[str] = []
    plan_jsons = args.plan_json or []
    for index, plan_path in enumerate(plan_jsons):
        normalized, generated_id = normalize_plan(
            plan_path.resolve(),
            normalized_dir / f"plan_{index + 1:02d}.json",
        )
        plan_specs.append(str(normalized))
        candidate_ids.append(args.candidate_id[index] if args.candidate_id else generated_id)
    for index, synthetic in enumerate(args.synthetic_plan or []):
        offset = len(plan_jsons) + index
        plan_specs.append("synthetic:" + synthetic)
        candidate_ids.append(
            args.candidate_id[offset]
            if args.candidate_id
            else "synthetic_" + synthetic
        )
    timing_context_path: Path | None = None
    if args.timing_context_json is not None:
        timing_context_path = normalize_timing_context(
            args.timing_context_json.resolve(),
            work_dir / "timing_context.json",
        )

    rapidwright_jar = discover_rapidwright_jar()
    classes_dir = TMP_ROOT / "_sandbox_replay_classes"
    compile_result: dict[str, Any] | None = None
    if args.compile == "always" or (args.compile == "auto" and not classes_dir.exists()):
        try:
            compile_result = compile_java(classes_dir, rapidwright_jar, helper_source)
        except RuntimeError as exc:
            parsed = {
                "status": "failed",
                "exception_class": "javac_failed",
                "exception_message": str(exc),
                "original_dcp": str(dcp),
                "worker_count": args.worker_count,
                "normalized_plan_paths": plan_specs,
                "timing_context_path": "" if timing_context_path is None else str(timing_context_path),
                "class_dir": str(classes_dir),
            }
            output_path = args.output
            if output_path is None:
                output_path = TMP_ROOT / f"sandbox_replay_{timestamp}.json"
            output_path = output_path.resolve()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(parsed, indent=2, sort_keys=False), encoding="utf-8")
            if not args.keep_normalized_plans:
                shutil.rmtree(work_dir, ignore_errors=True)
            print(output_path)
            return 2
    elif args.compile == "never" and not classes_dir.exists():
        raise FileNotFoundError(f"classes dir missing; rerun with --compile auto: {classes_dir}")

    java_args = [
        "java",
        "-cp",
        os.pathsep.join([str(classes_dir), str(rapidwright_jar)]),
        RUNNER_CLASS,
        str(dcp),
        str(args.worker_count),
        str(bool(args.lower_only)).lower(),
        str(bool(args.skip_route_repair)).lower(),
        str(bool(args.skip_timing)).lower(),
        str(bool(args.original_only)).lower(),
        str(bool(args.skip_original)).lower(),
        str(bool(args.inspect_nets_only)).lower(),
        "" if args.write_dcp_dir is None else str(args.write_dcp_dir.resolve()),
        "" if timing_context_path is None else str(timing_context_path),
        str(max(1, args.probe_budget)),
    ]
    for plan_spec, candidate_id in zip(plan_specs, candidate_ids, strict=True):
        java_args.extend([plan_spec, candidate_id])

    completed = subprocess.run(
        java_args,
        cwd=REPO_ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    parsed = parse_runner_stdout(completed.stdout, completed.stderr, completed.returncode)
    parsed["java_returncode"] = completed.returncode
    parsed["java_stderr"] = completed.stderr
    parsed["normalized_plan_paths"] = plan_specs
    parsed["timing_context_path"] = "" if timing_context_path is None else str(timing_context_path)
    parsed["class_dir"] = str(classes_dir)
    parsed["post_reject_critical_paths"] = "" if post_reject_paths is None else str(post_reject_paths)
    parsed["artifact_summary"] = artifact_summary(args.plan_json or [], post_reject_path, args)
    if compile_result is not None:
        parsed["compile_result"] = compile_result

    output_path = args.output
    if output_path is None:
        output_path = TMP_ROOT / f"sandbox_replay_{timestamp}.json"
    output_path = output_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(parsed, indent=2, sort_keys=False), encoding="utf-8")
    if not args.keep_normalized_plans:
        shutil.rmtree(work_dir, ignore_errors=True)
    print(output_path)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
