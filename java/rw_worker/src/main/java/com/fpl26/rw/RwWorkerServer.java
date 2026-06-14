package com.fpl26.rw;

import com.fpl26.rw.context.WorkerTimingContext;
import com.fpl26.rw.context.WorkerTimingContextParser;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;

public final class RwWorkerServer {
    private static final int PROTOCOL_VERSION = 1;

    private RwWorkerServer() {
    }

    public static void main(String[] args) throws IOException {
        BufferedReader reader = new BufferedReader(
            new InputStreamReader(System.in, StandardCharsets.UTF_8)
        );
        BufferedWriter writer = new BufferedWriter(
            new OutputStreamWriter(System.out, StandardCharsets.UTF_8)
        );
        // RapidWright can print banners/progress to stdout. Keep stdout reserved
        // for protocol frames after the writer has captured the original stream.
        System.setOut(System.err);
        DcpStore dcpStore = new DcpStore();
        CheckpointService checkpointService = new CheckpointService(dcpStore);
        CandidateGroupFeatureService candidateGroupFeatureService =
            new CandidateGroupFeatureService(dcpStore);
        PathGroupBranchExtractionService pathGroupBranchExtractionService =
            new PathGroupBranchExtractionService(dcpStore);
        RoutePressureFeatureService routePressureFeatureService =
            new RoutePressureFeatureService(dcpStore);
        DesignSizeFeatureService designSizeFeatureService =
            new DesignSizeFeatureService(dcpStore);
        LocalReplaceScopeService localReplaceScopeService =
            new LocalReplaceScopeService(dcpStore);
        HardBlockNeighbourScopeService hardBlockNeighbourScopeService =
            new HardBlockNeighbourScopeService(dcpStore);
        SimpleDetourMoveService simpleDetourMoveService =
            new SimpleDetourMoveService(dcpStore);
        FanoutSplitService fanoutSplitService =
            new FanoutSplitService(dcpStore);
        LutCloneService lutCloneService =
            new LutCloneService(dcpStore);
        HardblockInterfaceCloneService hardblockInterfaceCloneService =
            new HardblockInterfaceCloneService(dcpStore);
        RouteRegionRepairScopeService routeRegionRepairScopeService =
            new RouteRegionRepairScopeService(dcpStore);
        HardblockInterfaceRerouteScopeService hardblockInterfaceRerouteScopeService =
            new HardblockInterfaceRerouteScopeService(dcpStore);
        EditService editService = new EditService(dcpStore);

        String line;
        while ((line = reader.readLine()) != null) {
            boolean shouldExit = false;
            try {
                WorkerRequest request = parseRequest(line);
                shouldExit = handleRequest(
                    request,
                    checkpointService,
                    candidateGroupFeatureService,
                    pathGroupBranchExtractionService,
                    routePressureFeatureService,
                    designSizeFeatureService,
                    localReplaceScopeService,
                    hardBlockNeighbourScopeService,
                    simpleDetourMoveService,
                    fanoutSplitService,
                    lutCloneService,
                    hardblockInterfaceCloneService,
                    routeRegionRepairScopeService,
                    hardblockInterfaceRerouteScopeService,
                    editService,
                    writer
                );
            } catch (RuntimeException exc) {
                writeError(writer, JsonSupport.optionalStringField(line, "id"), exc.getMessage());
            }
            writer.flush();
            if (shouldExit) {
                break;
            }
        }
    }

    private static boolean handleRequest(
        WorkerRequest request,
        CheckpointService checkpointService,
        CandidateGroupFeatureService candidateGroupFeatureService,
        PathGroupBranchExtractionService pathGroupBranchExtractionService,
        RoutePressureFeatureService routePressureFeatureService,
        DesignSizeFeatureService designSizeFeatureService,
        LocalReplaceScopeService localReplaceScopeService,
        HardBlockNeighbourScopeService hardBlockNeighbourScopeService,
        SimpleDetourMoveService simpleDetourMoveService,
        FanoutSplitService fanoutSplitService,
        LutCloneService lutCloneService,
        HardblockInterfaceCloneService hardblockInterfaceCloneService,
        RouteRegionRepairScopeService routeRegionRepairScopeService,
        HardblockInterfaceRerouteScopeService hardblockInterfaceRerouteScopeService,
        EditService editService,
        BufferedWriter writer
    ) throws IOException {
        if (request.id.isEmpty()) {
            writeError(writer, "", "Request id is required");
            return false;
        }
        try {
            WorkerTimingContext timingContext =
                WorkerTimingContextParser.parse(request.timingContextJson);
            switch (request.method) {
                case "health":
                    writeOk(
                        writer,
                        request.id,
                        "\"status\":\"ok\",\"worker\":\"rw_worker\",\"protocol\":\"stdio-json-v1\""
                    );
                    return false;
                case "load_current":
                    writeOk(writer, request.id, checkpointService.loadCurrent(
                        JsonSupport.requiredStringField(request.paramsJson, "dcp_path")
                    ));
                    return false;
                case "write_current":
                    writeOk(writer, request.id, checkpointService.writeCurrent(
                        JsonSupport.requiredStringField(request.paramsJson, "dcp_path")
                    ));
                    return false;
                case "reload_from":
                    writeOk(writer, request.id, checkpointService.reloadFrom(
                        JsonSupport.requiredStringField(request.paramsJson, "dcp_path")
                    ));
                    return false;
                case "clone_to_scratch":
                    writeOk(writer, request.id, checkpointService.cloneToScratch(
                        JsonSupport.requiredStringField(request.paramsJson, "source_dcp"),
                        JsonSupport.requiredStringField(request.paramsJson, "scratch_dcp")
                    ));
                    return false;
                case "enrich_candidate_path_groups":
                    writeOk(
                        writer,
                        request.id,
                        candidateGroupFeatureService.enrichCandidatePathGroups(request.paramsJson)
                    );
                    return false;
                case "extract_path_group_seed_branches":
                    writeOk(
                        writer,
                        request.id,
                        pathGroupBranchExtractionService.extractPathGroupSeedBranches(
                            request.paramsJson
                        )
                    );
                    return false;
                case "compute_route_pressure_features":
                    writeOk(
                        writer,
                        request.id,
                        routePressureFeatureService.computeRoutePressureFeatures(
                            request.paramsJson
                        )
                    );
                    return false;
                case "compute_design_size_features":
                    writeOk(
                        writer,
                        request.id,
                        designSizeFeatureService.computeDesignSizeFeatures(
                            request.paramsJson
                        )
                    );
                    return false;
                case "local_replace_scope_plan":
                    writeOk(
                        writer,
                        request.id,
                        localReplaceScopeService.planLocalReplaceScope(request.paramsJson)
                    );
                    return false;
                case "hardblock_neighbour_scope_plan":
                    writeOk(
                        writer,
                        request.id,
                        hardBlockNeighbourScopeService.planHardBlockNeighbourScope(request.paramsJson)
                    );
                    return false;
                case "detour_move_opportunities":
                    writeOk(
                        writer,
                        request.id,
                        simpleDetourMoveService.detourMoveOpportunities(request.paramsJson)
                    );
                    return false;
                case "detour_move_apply_selection":
                    writeOk(
                        writer,
                        request.id,
                        simpleDetourMoveService.applyDetourMoveSelection(request.paramsJson)
                    );
                    return false;
                case "fanout_split_apply":
                    writeOk(
                        writer,
                        request.id,
                        fanoutSplitService.applyFanoutSplit(request.paramsJson)
                    );
                    return false;
                case "ff_fanout_split_apply":
                    writeOk(
                        writer,
                        request.id,
                        fanoutSplitService.applyFfFanoutSplit(request.paramsJson)
                    );
                    return false;
                case "load_split_opportunities":
                    writeOk(
                        writer,
                        request.id,
                        fanoutSplitService.loadSplitOpportunities(request.paramsJson)
                    );
                    return false;
                case "load_split_apply_selection":
                    writeOk(
                        writer,
                        request.id,
                        fanoutSplitService.applyLoadSplitSelection(request.paramsJson)
                    );
                    return false;
                case "lut_clone_apply":
                    writeOk(
                        writer,
                        request.id,
                        lutCloneService.applyLutClone(request.paramsJson)
                    );
                    return false;
                case "hardblock_lut_ff_clone_opportunities":
                    writeOk(
                        writer,
                        request.id,
                        hardblockInterfaceCloneService.hardblockLutFfCloneOpportunities(request.paramsJson)
                    );
                    return false;
                case "hardblock_lut_ff_clone_apply":
                    writeOk(
                        writer,
                        request.id,
                        hardblockInterfaceCloneService.applyHardblockLutFfClone(request.paramsJson)
                    );
                    return false;
                case "route_region_repair_scope_plan":
                    writeOk(
                        writer,
                        request.id,
                        routeRegionRepairScopeService.planRouteRegionRepairScope(request.paramsJson)
                    );
                    return false;
                case "hardblock_interface_reroute_scope_plan":
                    writeOk(
                        writer,
                        request.id,
                        hardblockInterfaceRerouteScopeService.planHardblockInterfaceRerouteScope(request.paramsJson)
                    );
                    return false;
                case "selective_reroute_localize_unroute":
                    writeOk(
                        writer,
                        request.id,
                        editService.selectiveRerouteLocalizeUnroute(request.paramsJson)
                    );
                    return false;
                case "clustered_replication_plan":
                    writeOk(
                        writer,
                        request.id,
                        editService.clusteredReplicationPlan(request.paramsJson, timingContext)
                    );
                    return false;
                case "detour_move_plan":
                    writeOk(
                        writer,
                        request.id,
                        editService.detourMovePlan(request.paramsJson, timingContext)
                    );
                    return false;
                case "detour_move_apply":
                    writeOk(
                        writer,
                        request.id,
                        editService.detourMoveApply(request.paramsJson)
                    );
                    return false;
                case "clustered_replication_apply":
                    writeOk(
                        writer,
                        request.id,
                        editService.clusteredReplicationApply(request.paramsJson)
                    );
                    return false;
                case "shutdown":
                    writeOk(writer, request.id, "\"status\":\"shutting_down\"");
                    return true;
                default:
                    writeError(writer, request.id, "Unknown method: " + request.method);
                    return false;
            }
        } catch (RuntimeException | IOException exc) {
            writeError(writer, request.id, exc.getMessage());
            return false;
        }
    }

    private static WorkerRequest parseRequest(String line) {
        int schemaVersion = JsonSupport.requiredIntField(line, "schema_version");
        if (schemaVersion != PROTOCOL_VERSION) {
            throw new IllegalArgumentException("Unsupported schema_version: " + schemaVersion);
        }
        String id = JsonSupport.requiredStringField(line, "id");
        String method = JsonSupport.requiredStringField(line, "method");
        String paramsJson = JsonSupport.requiredObjectField(line, "params");
        String timingContextJson = JsonSupport.optionalObjectField(line, "timing_context");
        return new WorkerRequest(id, method, paramsJson, timingContextJson);
    }

    private static void writeOk(BufferedWriter writer, String id, String resultJson) throws IOException {
        writer.write(
            "{\"schema_version\":" + PROTOCOL_VERSION
                + ",\"id\":\"" + JsonSupport.escape(id) + "\""
                + ",\"ok\":true"
                + ",\"result\":{" + resultJson + "}"
                + "}"
        );
        writer.newLine();
    }

    private static void writeError(BufferedWriter writer, String id, String message) throws IOException {
        writer.write(
            "{\"schema_version\":" + PROTOCOL_VERSION
                + ",\"id\":\"" + JsonSupport.escape(id) + "\""
                + ",\"ok\":false"
                + ",\"error\":\"" + JsonSupport.escape(message) + "\""
                + "}"
        );
        writer.newLine();
    }

    private static final class WorkerRequest {
        private final String id;
        private final String method;
        private final String paramsJson;
        private final String timingContextJson;

        private WorkerRequest(
            String id,
            String method,
            String paramsJson,
            String timingContextJson
        ) {
            this.id = id;
            this.method = method;
            this.paramsJson = paramsJson;
            this.timingContextJson = timingContextJson == null ? "" : timingContextJson;
        }
    }
}
