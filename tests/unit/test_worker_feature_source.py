from __future__ import annotations

import math
import unittest
from functools import lru_cache
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
JAVA_RW_ROOT = (
    REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java" / "com" / "fpl26" / "rw"
)


@lru_cache(maxsize=1)
def java_worker_sources() -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(JAVA_RW_ROOT.rglob("*.java"))
    )


@lru_cache(maxsize=1)
def candidate_group_sources() -> str:
    return "\n".join(
        java_source(filename)
        for filename in (
            "CandidateGroupFeatureService.java",
            "CandidateGroupInputParser.java",
            "CandidateGroupModels.java",
            "CandidateGroupJsonWriter.java",
            "CandidateGroupEnrichmentEngine.java",
            "CandidateGroupMapper.java",
            "PlacementGeometryService.java",
            "FanoutFeatureService.java",
            "RouteBranchFeatureService.java",
            "RoutePressureService.java",
            "CongestionOverlapService.java",
        )
    )


def java_source(*relative_parts: str) -> str:
    return JAVA_RW_ROOT.joinpath(*relative_parts).read_text(encoding="utf-8")


class WorkerFeatureSourceTests(unittest.TestCase):
    def test_candidate_group_feature_service_accepts_new_predicate_group_kinds(self) -> None:
        source = candidate_group_sources()

        self.assertNotIn('"exact_startpoint_to_endpoint"', source)
        self.assertIn('"critical_path_branch_cluster"', source)
        self.assertIn('"exact_seed_boundary"', source)
        self.assertIn("isSupportedGroupKind", source)
        self.assertIn('JsonSupport.optionalObjectField(groupJson, "selector")', source)
        self.assertIn('optionalStringArrayField(groupJson, "from_set")', source)
        self.assertIn('optionalStringArrayField(groupJson, "to_set")', source)
        self.assertIn("candidate group selector is no longer supported", source)
        self.assertIn("Unsupported candidate group_kind", source)
        self.assertNotIn("through_branch_split", source)

    def test_candidate_group_feature_services_own_phase20_boundaries(self) -> None:
        facade_source = java_source("CandidateGroupFeatureService.java")
        engine_source = java_source("CandidateGroupEnrichmentEngine.java")
        mapper_source = java_source("CandidateGroupMapper.java")
        geometry_source = java_source("PlacementGeometryService.java")
        fanout_source = java_source("FanoutFeatureService.java")
        route_branch_source = java_source("RouteBranchFeatureService.java")
        route_pressure_source = java_source("RoutePressureService.java")
        overlap_source = java_source("CongestionOverlapService.java")
        writer_source = java_source("CandidateGroupJsonWriter.java")
        branch_extraction_source = java_source("PathGroupBranchExtractionService.java")
        branch_geometry_source = java_source("BranchGeometryService.java")

        self.assertIn("public String enrichCandidatePathGroups(", facade_source)
        for moved_name in (
            "mapGroup(",
            "computePlacementGeometry",
            "computeFanout",
            "computeRouteBranches",
            "computeRoutePressure",
            "computeCongestionAndPressureOverlap",
            "appendGroup(",
        ):
            self.assertNotIn(moved_name, facade_source)

        self.assertIn("CandidateGroupMapper", engine_source)
        self.assertIn("PlacementGeometryService", engine_source)
        self.assertIn("FanoutFeatureService", engine_source)
        self.assertIn("RouteBranchFeatureService", engine_source)
        self.assertNotIn("RoutePressureService", engine_source)
        self.assertNotIn("forCheckpoint(", engine_source)
        self.assertIn("CongestionOverlapService", engine_source)
        self.assertNotIn("StringBuilder", engine_source)

        self.assertIn("GroupMapping mapGroup", mapper_source)
        self.assertIn("resolvePin(", mapper_source)
        self.assertIn("DcpAnalysisCache analysisCache", mapper_source)
        self.assertIn("includeNetRoute", mapper_source)
        self.assertIn("computeEndpointMix", geometry_source)
        self.assertIn("computeClbHeadroom", geometry_source)
        self.assertIn("clb_site_headroom_in_expanded_bbox", writer_source)
        self.assertIn("computeHotNetEvidence", fanout_source)
        self.assertIn("sinkClusterScore", fanout_source)
        self.assertIn("computeRouteBranchEvidence", route_branch_source)
        self.assertIn("BranchGeometryService", route_branch_source)
        self.assertIn("routedBranchWalk", branch_geometry_source)
        self.assertIn("computeRoutePressure", route_pressure_source)
        self.assertIn("countAvailablePips", route_pressure_source)
        self.assertIn("tile.getPIPs()", route_pressure_source)
        self.assertIn("OverlapResult compute(", overlap_source)
        self.assertNotIn("VivadoOverlapArea", overlap_source)
        self.assertIn("worstPathRoutePipSetSource", overlap_source)
        self.assertIn("appendGroup", writer_source)
        self.assertIn("buildRoutePressureFeatureFields", writer_source)
        self.assertIn("rapidwright_path_group_branch_extraction_v1", branch_extraction_source)
        self.assertNotIn("CandidateGroupEnrichmentEngine", branch_extraction_source)

    def test_candidate_group_enrichment_emits_authoritative_worst_seed_path_blocks(self) -> None:
        parser_source = java_source("CandidateGroupInputParser.java")
        models_source = java_source("CandidateGroupModels.java")
        engine_source = java_source("CandidateGroupEnrichmentEngine.java")
        geometry_source = java_source("PlacementGeometryService.java")
        route_source = java_source("RouteBranchFeatureService.java")
        branch_geometry_source = java_source("BranchGeometryService.java")
        writer_source = java_source("CandidateGroupJsonWriter.java")

        self.assertIn("final class SeedPathInput", models_source)
        self.assertIn("parseSeedPathInputs", parser_source)
        self.assertIn('requiredStringField(seedPathJson, "path_id")', parser_source)
        self.assertIn('requiredStrictIntField(seedPathJson, "path_rank")', parser_source)
        self.assertIn('stringArrayField(seedPathJson, "ordered_pins")', parser_source)
        self.assertIn("selectWorstSeedPath", engine_source)
        self.assertIn("group.input.seedPathId", engine_source)
        self.assertIn("seedPath.pathRank < best.pathRank", engine_source)

        self.assertIn("computeForSeedPath", geometry_source)
        self.assertIn("seedPath.orderedPins", geometry_source)
        self.assertIn("resolveSeedCoordinate", geometry_source)
        self.assertIn("resolveSeedPin", geometry_source)
        self.assertIn("CandidateGroupMapper.coordinateFromTile(tile)", geometry_source)
        self.assertIn("populateDegenerateInteriorGeometry", geometry_source)
        self.assertIn("DcpAnalysisCache analysisCache", geometry_source)
        self.assertIn(
            "geometryService.compute(\n                design,\n                analysisCache,",
            engine_source,
        )
        self.assertIn("computeWorstPathRoute", route_source)
        self.assertIn("observation.pathRank != seedPath.pathRank", route_source)
        self.assertIn("computeRouteBranchEvidence", route_source)
        self.assertIn("BRANCH_GEOMETRY_SERVICE.compute", route_source)
        self.assertIn("routedBranchWalk", branch_geometry_source)

        self.assertIn('"worst_path_geometry"', writer_source)
        self.assertIn('"worst_path_routing"', writer_source)
        worst_geometry_method = writer_source[
            writer_source.index("private static void appendWorstPathGeometry")
            : writer_source.index("private static void appendWorstPathRouting")
        ]
        worst_route_method = writer_source[
            writer_source.index("private static void appendWorstPathRouting")
            : writer_source.index("private static void appendWorstPathLogicBalance")
        ]
        self.assertNotIn("cell_bbox_tiles", worst_geometry_method)
        self.assertNotIn("clock_region_span", worst_geometry_method)
        self.assertNotIn("hard_block_endpoint_mix", worst_geometry_method)
        self.assertNotIn("CongestionOverlapService", worst_route_method)
        self.assertNotIn("worstPathRoutePipSetSource", worst_route_method)

    def test_group_local_route_utilization_is_standalone_worker_method(self) -> None:
        server_source = java_source("RwWorkerServer.java")
        service_source = java_source("RoutePressureFeatureService.java")
        route_service_source = java_source("RoutePressureService.java")
        writer_source = java_source("CandidateGroupJsonWriter.java")
        engine_source = java_source("CandidateGroupEnrichmentEngine.java")

        self.assertIn("new RoutePressureFeatureService(dcpStore)", server_source)
        self.assertIn('case "compute_route_pressure_features"', server_source)
        self.assertIn("RoutePressureService", service_source)
        self.assertNotIn("routePressureService.forCheckpoint", service_source)
        self.assertIn("requires path_group_region scope", service_source)
        self.assertIn("routePressureService.forRegion", service_source)
        self.assertIn("buildRoutePressureFeatureFields", service_source)
        self.assertNotIn("RoutePressureService", engine_source)
        self.assertNotIn("routePressureService.forCheckpoint", engine_source)
        self.assertNotIn("forCheckpoint(", route_service_source)
        self.assertIn("countAvailablePips", route_service_source)
        self.assertIn("Tile[][] tiles = design.getDevice().getTiles()", route_service_source)
        self.assertIn("tile.getPIPs()", route_service_source)
        self.assertEqual(route_service_source.count("for (Net net : design.getNets())"), 1)
        self.assertNotIn("top_pressure_regions", writer_source)
        self.assertNotIn("rapidwright_routing_pressure_summary", writer_source)
        self.assertNotIn("route_pressure_diagnostics", writer_source)
        self.assertIn('"route_utilization_bbox_tiles"', writer_source)
        self.assertIn('"routing_pip_utilization"', writer_source)
        self.assertIn('"sliding_window_pip_utilization"', writer_source)
        self.assertIn('"used_pip_fraction"', writer_source)
        route_writer_method = writer_source[
            writer_source.index("String buildRoutePressureFeatureFields")
            : writer_source.index("private static void appendCheckpointIdentity")
        ]
        for old_field in (
            '"source"',
            '"definition"',
            '"computed"',
            '"status"',
            '"scope"',
            '"route_pressure_mode"',
            '"region_bbox_tiles"',
            '"expanded_bbox_tiles"',
            '"expansion_tiles"',
            '"top_pressure_regions"',
            '"used_pips_in_window"',
            '"unique_nets_crossing_window"',
            '"route_pressure_diagnostics"',
            '"rapidwright_routing_pressure_summary"',
        ):
            self.assertNotIn(old_field, route_writer_method)
        self.assertNotIn("* 100.0", route_service_source)

    def test_design_size_features_are_standalone_worker_method(self) -> None:
        server_source = java_source("RwWorkerServer.java")
        service_source = java_source("DesignSizeFeatureService.java")

        self.assertIn("new DesignSizeFeatureService(dcpStore)", server_source)
        self.assertIn('case "compute_design_size_features"', server_source)
        self.assertIn("store.requireCurrentForIdentity", service_source)
        self.assertIn("design.getCells()", service_source)
        self.assertIn("design.getNets()", service_source)
        self.assertIn("design.getDevice().getAllSites()", service_source)
        self.assertIn("site.getBELs()", service_source)
        self.assertIn("bel.isLUT()", service_source)
        self.assertIn("bel.isFF()", service_source)
        self.assertIn('"utilization_fraction"', service_source)
        self.assertIn("(double) used / (double) available", service_source)
        self.assertIn('"%.6f"', service_source)
        self.assertNotIn("* 100.0", service_source)
        self.assertNotIn('"available"', service_source)

    def test_path_group_branch_extraction_rpc_derives_seed_segments_from_ordered_pins(self) -> None:
        server_source = java_source("RwWorkerServer.java")
        service_source = java_source("PathGroupBranchExtractionService.java")
        routed_graph_source = java_source("RoutedNetGraph.java")
        branch_geometry_source = java_source("BranchGeometryService.java")

        self.assertIn("new PathGroupBranchExtractionService(dcpStore)", server_source)
        self.assertIn('case "extract_path_group_seed_branches"', server_source)
        self.assertIn("store.requireCurrentContextForIdentity", service_source)
        self.assertIn("SeedPathBranchResolver.resolve(design, paramsJson)", service_source)
        self.assertNotIn("JsonSupport.requiredArrayField(seedJson, \"segments\")", service_source)
        self.assertIn("net.getPIPs()", branch_geometry_source)
        self.assertIn("BRANCH_GEOMETRY_SERVICE.compute", service_source)
        self.assertIn("cache.routedNetGraph(net)", branch_geometry_source)
        self.assertIn("branchCache", service_source)
        self.assertIn("route_map_cache_hits", service_source)
        self.assertIn("branch_cache_hits", service_source)
        self.assertIn("pips_inspected", service_source)
        self.assertIn("final class RoutedNetGraph", routed_graph_source)
        self.assertNotIn("private static final class RoutedNetGraph", service_source)
        branch_reporting_source = service_source + "\n" + branch_geometry_source
        for reason in (
            "net_unresolved",
            "sink_pin_unresolved",
            "source_pin_unresolved",
            "budget_limited",
            "disconnected",
            "site_internal_only",
            "unsupported_route_shape",
        ):
            with self.subTest(reason=reason):
                self.assertIn(reason, branch_reporting_source)
        self.assertNotIn("no_pips", service_source)
        self.assertNotIn("getAllNodes()", service_source)
        self.assertNotIn("getAllPIPs()", service_source)

    def test_feature_services_use_checkpoint_scoped_analysis_cache(self) -> None:
        store_source = java_source("DcpStore.java")
        context_source = java_source("DcpContext.java")
        cache_source = java_source("DcpAnalysisCache.java")
        feature_service_source = java_source("CandidateGroupFeatureService.java")
        engine_source = java_source("CandidateGroupEnrichmentEngine.java")
        route_branch_source = java_source("RouteBranchFeatureService.java")
        mapper_source = java_source("CandidateGroupMapper.java")
        models_source = java_source("CandidateGroupModels.java")
        branch_extraction_source = java_source("PathGroupBranchExtractionService.java")
        routed_graph_source = java_source("RoutedNetGraph.java")
        branch_geometry_source = java_source("BranchGeometryService.java")
        cache_source_for_count = "\n".join(
            (
                routed_graph_source,
                java_source("DcpAnalysisCache.java"),
                branch_geometry_source,
                branch_extraction_source,
                route_branch_source,
                engine_source,
                models_source,
            )
        )

        self.assertIn("private DcpAnalysisCache currentAnalysisCache", store_source)
        self.assertIn("public synchronized DcpContext requireCurrentContextForIdentity", store_source)
        self.assertIn("currentAnalysisCache = new DcpAnalysisCache();", store_source)
        self.assertIn("new DcpContext(currentDesign, currentAnalysisCache", store_source)
        for lifecycle_method in (
            "loadCurrent",
            "writeCurrent",
            "cloneToScratch",
        ):
            method_index = store_source.index(f" {lifecycle_method}(")
            reset_index = store_source.index(
                "currentAnalysisCache = new DcpAnalysisCache();",
                method_index,
            )
            self.assertGreater(reset_index, method_index)
        self.assertIn("CheckpointState loaded = loadCurrent(dcpPath);", store_source)

        self.assertIn("Design design", context_source)
        self.assertIn("DcpAnalysisCache analysisCache", context_source)
        self.assertIn("RoutedNetGraph routedNetGraph(Net net)", cache_source)
        self.assertIn("Optional<Net>", cache_source)
        self.assertIn("Optional<Cell>", cache_source)
        self.assertIn("cachedBranchGeometry", cache_source)

        self.assertIn("store.requireCurrentContextForIdentity", feature_service_source)
        self.assertIn("engine.enrich(\n            context.design(),", feature_service_source)
        self.assertIn("mapper.mapGroups(design, analysisCache", engine_source)
        self.assertNotIn("new HashMap<Net, RoutedNetGraph>()", engine_source)
        self.assertIn("BRANCH_GEOMETRY_SERVICE.compute", route_branch_source)
        self.assertIn("cache.routedNetGraph(net)", branch_geometry_source)
        self.assertIn("analysisCache.cellByName(design", mapper_source)
        self.assertIn("analysisCache.netByName(design", mapper_source)
        self.assertIn("BRANCH_GEOMETRY_SERVICE.compute", branch_extraction_source)
        self.assertNotIn("final class RoutedNetGraph", models_source)
        self.assertEqual(cache_source_for_count.count("final class RoutedNetGraph"), 1)

    def test_worker_feature_sources_do_not_reintroduce_old_proxy_formulas(self) -> None:
        java_sources = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (
                REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java" / "com" / "fpl26" / "rw"
            ).glob("*.java")
        )

        forbidden = (
            "fanout >= 64",
            "/ 12.0",
            "* 256",
            "1.0 + fanoutSummary.netDelayFractionTop20Mean",
            "fanoutSummary.netDelayFractionTop20Mean / 2.0",
            "spreadMean * 2.0",
        )
        for needle in forbidden:
            with self.subTest(needle=needle):
                self.assertNotIn(needle, java_sources)

    def test_worker_feature_sources_use_timing_path_and_route_evidence(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("ContestPath", timing_source)
        self.assertIn("contestPath.netDelayNs", timing_source)
        self.assertIn("contestPath.logicDelayNs", timing_source)
        self.assertIn("net.getPIPs()", timing_source)
        self.assertIn("getManhattanDistance", timing_source)
        self.assertNotIn("getMaxDelayPath", timing_source)

    def test_sandbox_edit_plan_declares_affected_branch_seed_contract(self) -> None:
        edit_plan_source = java_source("sandbox", "SandboxEditPlan.java")
        seed_source = java_source("sandbox", "SandboxAffectedBranchSeed.java")
        kind_source = java_source("sandbox", "SandboxAffectedBranchKind.java")
        clustered_factory_source = java_source("edit", "ClusteredSandboxEditPlanFactory.java")
        ff_driver_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")

        self.assertIn("List<SandboxAffectedBranchSeed> affectedBranchSeeds", edit_plan_source)
        self.assertIn("affectedBranchSeeds == null ? List.of() : List.copyOf", edit_plan_source)
        self.assertIn("withAffectedBranchSeeds", edit_plan_source)
        self.assertIn("affectedBranchSeeds,", edit_plan_source)
        self.assertIn("stableKey()", seed_source)
        self.assertIn("stableDigest()", seed_source)
        self.assertIn("toMap()", seed_source)
        self.assertIn("fromJsonValue", kind_source)
        for kind in (
            "vivado_critical_path",
            "ff_clone_q_moved_sink",
            "ff_original_q_retained_sink",
            "ff_original_q_moved_sink_noop_counterpart",
            "ff_boundary_input_to_clone",
            "lut_clone_o_moved_sink",
            "lut_original_o_retained_sink",
            "lut_original_o_moved_sink_noop_counterpart",
            "lut_boundary_input_to_clone",
            "shortcone_old_output_retained_sink",
            "shortcone_old_output_moved_sink_noop_counterpart",
            "shortcone_new_output_moved_sink",
            "shortcone_boundary_input",
            "ed_source_retained_sink",
            "ed_destination_existing_sink",
            "ed_destination_moved_sink",
            "ed_source_moved_sink_noop_counterpart",
            "repair_scope_branch",
        ):
            with self.subTest(kind=kind):
                self.assertIn(kind, kind_source)
        self.assertIn("addCloneMovedSinkSeeds", clustered_factory_source)
        self.assertIn("addCloneRetainedSinkSeeds", clustered_factory_source)
        self.assertIn("addBoundarySeed", clustered_factory_source)
        self.assertIn("addEdAffectedBranchSeeds", clustered_factory_source)
        self.assertIn("ED_DESTINATION_EXISTING_SINK", clustered_factory_source)
        self.assertIn("ED_DESTINATION_MOVED_SINK", clustered_factory_source)
        self.assertIn("LUT_BOUNDARY_INPUT_TO_CLONE", clustered_factory_source)
        self.assertIn("SHORTCONE_BOUNDARY_INPUT", clustered_factory_source)
        self.assertIn("controlledFfAffectedBranchSeeds", ff_driver_source)
        self.assertIn("FF_CLONE_Q_MOVED_SINK", ff_driver_source)
        self.assertIn("FF_ORIGINAL_Q_RETAINED_SINK", ff_driver_source)
        self.assertIn("FF_ORIGINAL_Q_MOVED_SINK_NOOP_COUNTERPART", ff_driver_source)
        self.assertIn("FF_BOUNDARY_INPUT_TO_CLONE", ff_driver_source)

    def test_worker_does_not_silently_convert_extractor_failure_to_empty_paths(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        self.assertNotIn("return Collections.emptyList();", timing_source)
        self.assertIn("Vivado contest critical-path evidence is required", timing_source)
        self.assertIn("vivado_contest_paths", timing_source)

    def test_selective_reroute_rejects_zero_disturbance_before_candidate_write(self) -> None:
        edit_source = java_worker_sources()

        reroute_source = function_body(
            edit_source,
            "public String selectiveRerouteLocalizeUnroute",
        )
        zero_disturbance_check = reroute_source.index("if (disturbedPips == 0)")
        candidate_write = reroute_source.index(
            "DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp)"
        )
        self.assertLess(zero_disturbance_check, candidate_write)

    def test_clustered_replication_worker_endpoints_guard_plan_and_seam5_apply(self) -> None:
        server_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "RwWorkerServer.java"
        ).read_text(encoding="utf-8")
        edit_source = java_worker_sources()

        worker_client_source = (
            REPO_ROOT
            / "src"
            / "fpl26_agent"
            / "sessions"
            / "rw_worker_client.py"
        ).read_text(encoding="utf-8")

        self.assertIn('case "clustered_replication_plan"', server_source)
        self.assertIn('case "clustered_replication_apply"', server_source)
        plan_source = function_body(edit_source, "public String clusteredReplicationPlan")
        apply_source = function_body(edit_source, "public String clusteredReplicationApply")

        self.assertIn("requireCurrentForIdentity", plan_source)
        self.assertIn("requireCurrentForIdentity", apply_source)
        self.assertIn("planClusteredReplicationCandidate", plan_source)
        self.assertIn("replication_planning_no_supported_replication_candidate", plan_source)
        self.assertIn("planner_contract", plan_source)
        self.assertIn("replication_plan_digest_mismatch", apply_source)
        self.assertIn("replicationPlanDigest(planJson)", apply_source)
        self.assertIn("replication_plan_contract_mismatch", apply_source)
        self.assertIn("plan.contractError", apply_source)
        self.assertIn("unsupported_replication_driver", apply_source)
        self.assertIn("validateReplicationSourceDriver", apply_source)
        self.assertIn("replication_source_driver_mismatch", apply_source)
        self.assertIn("recoverSourceNetSinks", apply_source)
        self.assertIn("sourceSafetyEvidence", apply_source)
        self.assertIn("controlledFfClonePreconditionError", apply_source)
        self.assertIn("applyControlledFfCloneReplication", apply_source)
        self.assertIn("FanOutOptimization.cutFanOutOfRoutedNet", apply_source)
        self.assertIn("applyLutCellReplication", apply_source)
        self.assertIn("applyEquivalentDriverRewire", apply_source)
        self.assertIn("applyShortConeReplication", apply_source)
        self.assertIn("suppressed_scope_digests", plan_source)
        self.assertIn("FfReplicationPlanCandidate.structuralRanked", edit_source)
        self.assertIn("planner_score", edit_source)
        self.assertIn("candidate_rank", edit_source)
        self.assertIn("placement_intent_evidence", apply_source)
        self.assertIn("MAX_SUMMARIES = 96", edit_source)
        self.assertIn("self.start()", worker_client_source)
        self.assertIn("self._process.poll() is not None", worker_client_source)
        self.assertIn("ECOTools.connectNet", edit_source)
        self.assertIn("ECOTools.disconnectNetPath", edit_source)
        self.assertIn("recoverSourceAfterReplicationFailure", apply_source)
        self.assertIn("controlled_ff_clone_v1", edit_source)
        self.assertIn("ff_clone_method_evidence", apply_source)
        self.assertIn("ReplicationChangeSet.fromFanoutDesignDiff", apply_source)
        self.assertIn("replication_certificate_evidence_incomplete", edit_source)
        self.assertIn("source recovery loaded different checkpoint identity", edit_source)
        self.assertLess(
            plan_source.index("requireCurrentForIdentity"),
            plan_source.index("planClusteredReplicationCandidate"),
        )
        self.assertLess(
            apply_source.index("requireCurrentForIdentity"),
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
        )
        self.assertLess(
            apply_source.index("replicationPlanDigest(planJson)"),
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
        )
        self.assertLess(
            apply_source.index("plan.contractError"),
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
        )
        self.assertLess(
            apply_source.index("unsupported_replication_driver"),
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
        )
        self.assertLess(
            apply_source.index("validateReplicationSourceDriver"),
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
        )
        self.assertLess(
            apply_source.index("recoverSourceNetSinks"),
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
        )
        self.assertLess(
            apply_source.index("sourceSafetyEvidence"),
            apply_source.index("controlledFfClonePreconditionError"),
        )
        self.assertLess(
            apply_source.index("controlledFfClonePreconditionError"),
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
        )
        self.assertLess(
            apply_source.index("controlledFfClonePreconditionError"),
            apply_source.index("applyControlledFfCloneReplication"),
        )
        self.assertLess(
            apply_source.index("sourceSafetyEvidence"),
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
        )
        self.assertLess(
            apply_source.index("sourceSafetyEvidence"),
            apply_source.index("applyLutCellReplication"),
        )
        self.assertLess(
            apply_source.index("sourceSafetyEvidence"),
            apply_source.index("applyEquivalentDriverRewire"),
        )
        self.assertLess(
            apply_source.index("sourceSafetyEvidence"),
            apply_source.index("applyShortConeReplication"),
        )
        self.assertLess(
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
            apply_source.index(
                "DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp)"
            ),
        )
        self.assertLess(
            apply_source.index("applyLutCellReplication"),
            apply_source.index(
                "DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp)"
            ),
        )
        self.assertLess(
            apply_source.index("applyEquivalentDriverRewire"),
            apply_source.index(
                "DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp)"
            ),
        )
        self.assertLess(
            apply_source.index("applyShortConeReplication"),
            apply_source.index(
                "DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp)"
            ),
        )
        self.assertNotIn("writeCurrent", plan_source)

    def test_detour_move_plan_endpoint_is_read_only_minimal_planner(self) -> None:
        server_source = java_source("RwWorkerServer.java")
        edit_source = java_worker_sources()

        self.assertIn('case "detour_move_plan"', server_source)
        self.assertIn("new DetourMoveService(store)", edit_source)

        plan_source = function_body(edit_source, "public String detourMovePlan")
        detour_source = java_source("edit", "DetourMoveService.java")
        service_plan_source = function_body(detour_source, "public String plan")

        self.assertIn("detourMove.plan(paramsJson, timingContext)", plan_source)
        self.assertIn("source_checkpoint_identity", service_plan_source)
        self.assertIn("WorkerTimingContext", service_plan_source)
        self.assertIn("contestPathsFromContext", detour_source)
        self.assertNotIn('requiredArrayField(paramsJson, "contest_critical_paths")', service_plan_source)
        self.assertIn("feature_snapshot", service_plan_source)
        self.assertIn("EvidenceSnapshotContext.fromJson", service_plan_source)
        self.assertIn("evidence_snapshot_summary", detour_source)
        self.assertIn("evidence_snapshot_detour_support_value", detour_source)
        self.assertIn("requireCurrentForIdentity", service_plan_source)
        self.assertIn("planDetourMoveCandidate", service_plan_source)
        self.assertIn("detour_move_planning_no_supported_candidate", service_plan_source)
        self.assertIn("planner_contract", detour_source)
        self.assertIn("detour_move_minimal_conservative_planner", detour_source)
        self.assertIn("movement_plan", detour_source)
        self.assertIn("detour-move-plan-sha256", detour_source)
        self.assertIn("detour-move-scope-sha256", detour_source)
        self.assertNotIn("DETOUR_MOVE_HARD_CAPS", detour_source)
        self.assertNotIn("detour_move_hard_cap_exceeded", detour_source)
        self.assertIn("read_only", detour_source)
        self.assertIn("no_candidate_dcp_written", detour_source)
        self.assertNotIn("writeCurrent", service_plan_source)
        self.assertNotIn("writeCheckpoint", service_plan_source)
        self.assertNotIn(".unplace", service_plan_source)
        self.assertNotIn("placeCell", service_plan_source)
        self.assertLess(
            service_plan_source.index("DetourMoveActionParams.fromJson"),
            service_plan_source.index("requireCurrentForIdentity"),
        )
        params_source = detour_source[
            detour_source.index("private static DetourMoveActionParams fromJson"):
        ]
        self.assertIn("requiredPositiveInt(json, \"search_radius_tiles\")", params_source)
        self.assertNotIn("requireAtMost", params_source)
        self.assertLess(
            service_plan_source.index("EvidenceSnapshotContext.fromJson"),
            service_plan_source.index("requireCurrentForIdentity"),
        )
        self.assertLess(
            service_plan_source.index("requireCurrentForIdentity"),
            service_plan_source.index("planDetourMoveCandidate"),
        )

    def test_detour_move_apply_endpoint_validates_plan_and_bounds_damage(self) -> None:
        server_source = java_source("RwWorkerServer.java")
        edit_source = java_worker_sources()
        detour_source = java_source("edit", "DetourMoveService.java")

        self.assertIn('case "detour_move_apply"', server_source)
        apply_service_source = function_body(edit_source, "public String detourMoveApply")
        apply_source = function_body(detour_source, "public String apply")

        self.assertIn("detourMove.apply(paramsJson)", apply_service_source)
        self.assertIn("movement_plan", apply_source)
        self.assertIn("movement_proof", apply_source)
        self.assertIn("movementProofDigest", detour_source)
        self.assertIn("candidateIdentityMap", detour_source)
        self.assertIn("requireCurrentForIdentity", apply_source)
        self.assertIn("movementPlanDigest(planPayload)", apply_source)
        self.assertIn("detour_move_plan_digest_mismatch", apply_source)
        self.assertIn("plan.contractError", apply_source)
        self.assertIn("DetourMoveActionParams.fromJson", apply_source)
        self.assertIn("movementScopeDigest(planPayload)", apply_source)
        self.assertIn("detour_move_scope_digest_mismatch", apply_source)
        self.assertIn("detour_move_original_placement_mismatch", apply_source)
        self.assertIn("applyTargetLegalityRejectionReason", apply_source)
        self.assertIn("PlacementSearch.belLocalPlacementQualityEvidence", detour_source)
        self.assertIn("detour_move_target_placement_illegal", apply_source)
        self.assertIn("impactedNetsForCell", apply_source)
        self.assertIn("detour_move_branch_net_not_incident_to_cell", detour_source)
        self.assertIn("declaredImpacted.equals(currentIncident)", apply_source)
        self.assertIn("repair_scope.pin_names must be empty", detour_source)
        self.assertIn("impactedNetSafetyRejectionReason", apply_source)
        self.assertIn("NetSafety.safeVivadoRepairNet", detour_source)
        self.assertIn("detourMoveCandidatePathSafetyReason", apply_source)
        self.assertIn("detour_move_candidate_path_unsafe", apply_source)
        self.assertIn("routeFixed(net)", java_source("edit", "NetSafety.java"))
        self.assertIn("net.unroute()", apply_source)
        self.assertIn("placeExistingCellUsingRapidWrightPlacementApis", apply_source)
        self.assertIn("placeCell", detour_source)
        self.assertIn("DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp)", apply_source)
        self.assertIn("recoverSourceAfterDetourMoveFailure", apply_source)
        self.assertIn("store.reloadFrom(sourceIdentity.path)", detour_source)
        self.assertIn("source recovery loaded different checkpoint identity", detour_source)
        self.assertIn("same_logical_cells", detour_source)
        self.assertIn("same_logical_nets", detour_source)
        self.assertIn("same_logical_connectivity", detour_source)
        self.assertIn("vivado_promotion_gate_contest_fmax_route_hold_pulse_equivalence", detour_source)
        self.assertIn("EXACT_LOGICAL_HASH", detour_source)
        self.assertLess(
            apply_source.index("movementPlanDigest(planPayload)"),
            apply_source.index("requireCurrentForIdentity"),
        )
        self.assertLess(
            apply_source.index("plan.contractError"),
            apply_source.index("requireCurrentForIdentity"),
        )
        self.assertLess(
            apply_source.index("DetourMoveActionParams.fromJson"),
            apply_source.index("requireCurrentForIdentity"),
        )
        self.assertLess(
            apply_source.index("requireCurrentForIdentity"),
            apply_source.index("applyTargetLegalityRejectionReason"),
        )
        self.assertLess(
            apply_source.index("declaredImpacted.equals(currentIncident)"),
            apply_source.index("net.unroute()"),
        )
        self.assertLess(
            apply_source.index("MovementApplyPlan.fromPayload"),
            apply_source.index("net.unroute()"),
        )
        self.assertLess(
            apply_source.index("detourMoveCandidatePathSafetyReason"),
            apply_source.index("store.writeCurrent(candidateDcp)"),
        )
        self.assertLess(
            apply_source.index("net.unroute()"),
            apply_source.index("placeExistingCellUsingRapidWrightPlacementApis"),
        )
        self.assertLess(
            apply_source.index("placeExistingCellUsingRapidWrightPlacementApis"),
            apply_source.index("DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp)"),
        )

    def test_detour_move_apply_rejects_unsafe_candidate_paths_before_write(self) -> None:
        detour_source = java_source("edit", "DetourMoveService.java")
        apply_source = function_body(detour_source, "public String apply")
        safety_source = function_body(
            detour_source,
            "private static String detourMoveCandidatePathSafetyReason",
        )

        self.assertIn("detour_move_candidate_path_unsafe", apply_source)
        self.assertIn("candidateDcp.equals(sourceIdentity.path)", safety_source)
        self.assertIn("official_output.dcp", safety_source)
        self.assertLess(
            apply_source.index("detourMoveCandidatePathSafetyReason"),
            apply_source.index("MovementApplyPlan.fromPayload"),
        )
        self.assertLess(
            apply_source.index("detourMoveCandidatePathSafetyReason"),
            apply_source.index("store.writeCurrent(candidateDcp)"),
        )

    def test_detour_move_apply_revalidates_strong_target_legality(self) -> None:
        detour_source = java_source("edit", "DetourMoveService.java")
        apply_source = function_body(detour_source, "public String apply")
        legality_source = function_body(
            detour_source,
            "private static String applyTargetLegalityRejectionReason",
        )

        self.assertIn("applyTargetLegalityRejectionReason", apply_source)
        self.assertNotIn("target.isUsableFor", apply_source)
        self.assertIn("PlacementSearch.belLocalPlacementQualityEvidence", legality_source)
        for required_flag in (
            "placement_legality_status",
            "target_bel_free",
            "placement_bel_type_compatible",
            "required_site_wires_available",
            "ff_control_set_compatible",
            "no_existing_placed_cell_conflict",
        ):
            with self.subTest(required_flag=required_flag):
                self.assertIn(required_flag, legality_source)
        self.assertLess(
            apply_source.index("applyTargetLegalityRejectionReason"),
            apply_source.index("net.unroute()"),
        )

    def test_detour_move_minimal_planner_filters_scores_and_fences(self) -> None:
        detour_source = java_source("edit", "DetourMoveService.java")
        planner_source = function_body(
            detour_source,
            "private static PlanningResult planDetourMoveCandidate",
        )
        filter_source = function_body(
            detour_source,
            "private static String movableCellFilterReason",
        )
        score_source = function_body(
            detour_source,
            "private static Map<String, Object> scoreComponents",
        )
        fence_source = function_body(
            detour_source,
            "private static Map<String, Object> fenceEvidence",
        )

        self.assertIn("extractCriticalPathSummary", planner_source)
        self.assertIn("netEvidence.detourRatio < actionParams.minDetourRatio", planner_source)
        self.assertIn("movableCellFilterReason", planner_source)
        self.assertIn("cellIncidentToNet", planner_source)
        self.assertIn("detour_move_branch_net_not_incident_to_cell", planner_source)
        self.assertIn("impactedNetSafetyRejectionReason", planner_source)
        self.assertIn("PlacementSearch.beginPlacementBucketCollection", planner_source)
        self.assertIn("PlacementSearch.findEmptyLutPlacementTarget", detour_source)
        self.assertIn("PlacementSearch.findEmptyFlipFlopPlacementTarget", detour_source)
        self.assertIn("target_clock_region_mismatch", detour_source)
        self.assertIn("detour_move_predicted_span_reduction_below_minimum", planner_source)
        self.assertIn("isSupportedLutCell", filter_source)
        self.assertIn("isSupportedFlipFlop", filter_source)
        self.assertIn("locked_or_fixed_cell", filter_source)
        self.assertIn("unsupported_hard_or_dedicated_cell", filter_source)
        self.assertIn("detour_ratio", score_source)
        self.assertIn("predicted_route_span_reduction", score_source)
        self.assertIn("target_placement_quality_score", score_source)
        self.assertIn("evidence_snapshot_detour_support_value", score_source)
        self.assertIn("critical_path_window", fence_source)
        self.assertIn("target_must_be_inside_window", fence_source)

    def test_detour_move_planner_rejects_unsafe_impacted_nets_before_candidates(self) -> None:
        detour_source = java_source("edit", "DetourMoveService.java")
        planner_source = function_body(
            detour_source,
            "private static PlanningResult planDetourMoveCandidate",
        )
        safety_source = detour_source[
            detour_source.index("private static String impactedNetSafetyRejectionReason"):
            detour_source.index("private static boolean cellIncidentToNet")
        ]
        apply_source = function_body(detour_source, "public String apply")

        self.assertIn("impactedNetSafetyRejectionReason", planner_source)
        self.assertIn("detour_move_impacted_net_control_like", safety_source)
        self.assertIn("detour_move_impacted_net_unsafe", safety_source)
        self.assertIn("detour_move_impacted_net_missing", safety_source)
        self.assertIn("NetSafety.controlLike(netName)", safety_source)
        self.assertIn("NetSafety.safeVivadoRepairNet(net)", safety_source)
        self.assertLess(
            planner_source.index("impactedNetSafetyRejectionReason"),
            planner_source.index("placementTargetForCell"),
        )
        self.assertLess(
            planner_source.index("impactedNetSafetyRejectionReason"),
            planner_source.index("MoveCandidate.from"),
        )
        self.assertIn("impactedNetSafetyRejectionReason", apply_source)
        self.assertLess(
            apply_source.index("impactedNetSafetyRejectionReason"),
            apply_source.index("net.unroute()"),
        )

    def test_detour_move_feature_snapshot_is_required_and_scoring_evidence(self) -> None:
        detour_source = java_source("edit", "DetourMoveService.java")
        plan_source = function_body(detour_source, "public String plan")
        snapshot_source = detour_source[
            detour_source.index("private static final class EvidenceSnapshotContext"):
            detour_source.index("private static final class DetourMoveActionParams")
        ]
        candidate_source = detour_source[
            detour_source.index("private static final class MoveCandidate"):
            detour_source.index("private static final class PlannerDiagnostics")
        ]

        self.assertIn("EvidenceSnapshotContext.fromJson", plan_source)
        self.assertIn("detour_move_evidence_snapshot_required", snapshot_source)
        self.assertIn("llm_physopt_feature_snapshot_v2", snapshot_source)
        self.assertIn("llm_physopt_global_context_v2", snapshot_source)
        self.assertIn("llm_physopt_candidate_path_group_snapshot_v3", snapshot_source)
        self.assertIn("candidate_path_group_snapshot", snapshot_source)
        self.assertIn("candidate_path_groups", snapshot_source)
        self.assertIn("derived_evidence_flags", snapshot_source)
        self.assertIn("route_branches", snapshot_source)
        self.assertIn("current_most_critical_group_id", snapshot_source)
        self.assertIn("cross_group_context", snapshot_source)
        self.assertIn("detour_move_evidence_snapshot_stale", snapshot_source)
        self.assertIn("detour_move_evidence_snapshot_invalid", snapshot_source)
        self.assertIn("checkpoint_sha256", snapshot_source)
        self.assertIn("source_checkpoint_identity", snapshot_source)
        self.assertIn("max_detour_ratio", snapshot_source)
        self.assertIn("detour_supported_by_branch_geometry", snapshot_source)
        self.assertIn("congestion_overlap_present", snapshot_source)
        self.assertIn("detourSupportValue", snapshot_source)
        self.assertIn("evidence_snapshot_summary", candidate_source)
        self.assertIn("evidence_snapshot_detour_support_value", detour_source)
        self.assertNotIn("net_delay_fraction_top20_mean", snapshot_source)
        self.assertNotIn("route_fragility_score", snapshot_source)
        self.assertNotIn("pathology_guess", snapshot_source)
        self.assertLess(
            plan_source.index("EvidenceSnapshotContext.fromJson"),
            plan_source.index("requireCurrentForIdentity"),
        )

    def test_detour_move_apply_requires_evidence_snapshot_summary(self) -> None:
        detour_source = java_source("edit", "DetourMoveService.java")
        apply_plan_source = detour_source[
            detour_source.index("private static final class MovementApplyPlan"):
            detour_source.index("private static void validateEvidenceSnapshotSummary")
        ]
        evidence_source = function_body(
            detour_source,
            "private static void validateEvidenceSnapshotSummary",
        )

        self.assertIn("objectField(", apply_plan_source)
        self.assertIn('"evidence_snapshot_summary"', apply_plan_source)
        self.assertIn("validateEvidenceSnapshotSummary(evidenceSnapshotSummary)", apply_plan_source)
        self.assertIn("EVIDENCE_SNAPSHOT_CONTRACT", evidence_source)
        self.assertIn("detour_move_evidence_snapshot_v2", detour_source)
        self.assertIn("detour_support_value", evidence_source)
        self.assertIn("Double.isFinite", evidence_source)

    def test_detour_move_incident_scope_rejects_unrelated_branch_nets(self) -> None:
        detour_source = java_source("edit", "DetourMoveService.java")
        impacted_source = function_body(
            detour_source,
            "private static List<String> impactedNetsForCell",
        )
        planner_source = function_body(
            detour_source,
            "private static PlanningResult planDetourMoveCandidate",
        )
        apply_source = function_body(detour_source, "public String apply")

        self.assertIn("incidentNetsForCell", impacted_source)
        self.assertIn("!incidentNets.contains(selectedNet)", impacted_source)
        self.assertIn("cellIncidentToNet(design, cell, netEvidence.netName", planner_source)
        self.assertLess(
            planner_source.index("cellIncidentToNet(design, cell, netEvidence.netName"),
            planner_source.index("MoveCandidate.from"),
        )
        self.assertIn("detour_move_branch_net_not_incident_to_cell", apply_source)
        self.assertIn("declaredImpacted.equals(currentIncident)", apply_source)
        self.assertLess(
            apply_source.index("declaredImpacted.equals(currentIncident)"),
            apply_source.index("net.unroute()"),
        )

    def test_detour_move_apply_rejects_control_like_impacted_nets(self) -> None:
        detour_source = java_source("edit", "DetourMoveService.java")
        apply_source = function_body(detour_source, "public String apply")
        safety_source = detour_source[
            detour_source.index("private static String impactedNetSafetyRejectionReason"):
            detour_source.index("private static boolean cellIncidentToNet")
        ]
        net_safety_source = java_source("edit", "NetSafety.java")

        self.assertIn("impactedNetSafetyRejectionReason", apply_source)
        self.assertIn("detour_move_impacted_net_control_like", safety_source)
        self.assertIn("NetSafety.controlLike(netName)", safety_source)
        self.assertLess(
            apply_source.index("impactedNetSafetyRejectionReason"),
            apply_source.index("netsToUnroute.add(design.getNet(netName))"),
        )
        self.assertIn("public static boolean clockLike", net_safety_source)
        self.assertIn('part.equals("CLK")', net_safety_source)
        self.assertIn("clockLike(net.getName())", net_safety_source)
        for token in ("VALID", "READY", "RESET", "RST", "CE", "EN", "ENABLE"):
            with self.subTest(token=token):
                self.assertIn(token, net_safety_source)

    def test_legacy_timing_ranker_files_are_removed_from_clustered_planner(self) -> None:
        java_sources = java_worker_sources()
        clustered_source = java_source("edit", "ClusteredReplicationService.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        ff_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        lut_source = java_source("edit", "lut", "LutCellReplicationPlanner.java")
        short_source = java_source("edit", "shortcone", "ShortConeReplicationPlanner.java")

        removed_files = (
            ("Timing", "EstimateService.java"),
            ("Timing", "EstimateModels.java"),
            ("Timing", "EstimatePruning.java"),
            ("EquivalentDriverPostRewireSandbox", "Timing.java"),
        )
        for parts in removed_files:
            file_name = "".join(parts)
            base = Path("edit") / "equivalent" if file_name.startswith("Equivalent") else Path("edit")
            with self.subTest(file_name=file_name):
                self.assertFalse((JAVA_RW_ROOT / base / file_name).exists())

        forbidden = (
            "Timing" + "Estimate",
            "rw_" + "timing",
            "cross_tactic_effective_rank" + "_score",
            "equivalent_driver_post_rewire" + "_sandbox",
            "EquivalentDriverPostRewireSandbox" + "Timing",
            "timing" + "RankedIfEnabled",
        )
        for needle in forbidden:
            with self.subTest(needle=needle):
                self.assertNotIn(needle, java_sources)

        self.assertNotIn("new Timing" + "Model", clustered_source)
        self.assertNotIn("estimateDriverSplit", clustered_source)
        self.assertIn("StructuralRanker.rankGlobally", envelope_source)
        self.assertIn("FinalConsiderationSetBuilder.fromCandidates", envelope_source)
        self.assertIn("SandboxSelectionContext", envelope_source)
        self.assertIn("SandboxRunner", envelope_source)
        self.assertIn("FfReplicationPlanCandidate.structuralRanked", ff_source)
        self.assertIn("LutReplicationPlanCandidate.structuralRanked", lut_source)
        self.assertIn("ShortConeReplicationPlanCandidate.structuralRanked", short_source)

    def test_structural_candidate_ranker_is_wired_and_timing_free(self) -> None:
        expected_files = (
            "ClusteredCandidate.java",
            "FunctionalProof.java",
            "StructuralImpact.java",
            "StructuralImpactClass.java",
            "EditSize.java",
            "ReplicationTactic.java",
            "StructuralRanker.java",
            "FinalConsiderationSetBuilder.java",
            "StructuralRankEvidence.java",
            "CandidatePlanFactory.java",
        )
        for file_name in expected_files:
            with self.subTest(file_name=file_name):
                self.assertTrue((JAVA_RW_ROOT / "edit" / file_name).exists())

        ranker_source = java_source("edit", "StructuralRanker.java")
        impact_class_source = java_source("edit", "StructuralImpactClass.java")
        candidate_source = java_source("edit", "ClusteredCandidate.java")
        proof_source = java_source("edit", "FunctionalProof.java")
        consideration_source = java_source("edit", "FinalConsiderationSetBuilder.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        cluster_source = java_source("edit", "ClusteredReplicationService.java")

        self.assertIn("public final class StructuralRanker", ranker_source)
        self.assertIn("rankForTactic", ranker_source)
        self.assertIn("rankGlobally", ranker_source)
        self.assertIn("compareEquivalentDriver", ranker_source)
        self.assertIn("compareCloneReplication", ranker_source)
        self.assertIn("DIRECT_CRITICAL_SINK_MOVE", impact_class_source)
        self.assertIn("CRITICAL_BRANCH_LOAD_RELIEF", impact_class_source)
        self.assertIn("SOURCE_RELIEF_ONLY", impact_class_source)
        self.assertIn("FunctionalProof", candidate_source)
        self.assertIn("safeForRanking", proof_source)
        self.assertIn("leader_then_priority_frontier_family_fill_v2", consideration_source)
        self.assertIn("fillByFamilyDiversity", consideration_source)
        self.assertIn("sandboxFamilyKey", consideration_source)
        self.assertIn("final_consideration_selection_policy", consideration_source)
        self.assertNotIn("per_tactic_consideration_cap", consideration_source)
        self.assertNotIn("destinationAwareCandidatePartitions", cluster_source)
        self.assertNotIn("equivalentDriverPartitionsPerDestination", cluster_source)

        forbidden_ranker_needles = (
            "Timing" + "EstimateService",
            "Timing" + "EstimateModels",
            "Timing" + "Model",
            "rw_" + "timing_",
            "cross_tactic_effective_rank" + "_score",
        )
        for needle in forbidden_ranker_needles:
            with self.subTest(needle=needle):
                self.assertNotIn(needle, ranker_source)

        self.assertIn("public static String selectPlanJson", envelope_source)
        self.assertIn("ReplicationCandidateEnvelope.selectPlanJson", cluster_source)
        self.assertIn("StructuralRanker.rankGlobally", envelope_source)
        self.assertIn("FinalConsiderationSetBuilder", envelope_source)
        self.assertIn("SandboxSelectionContext", envelope_source)

    def test_worker_json_string_field_parser_avoids_regex_plan_payload_scan(self) -> None:
        json_support_source = java_source("JsonSupport.java")
        optional_string_body = function_body(
            json_support_source,
            "public static String optionalStringField",
        )

        self.assertIn("json.indexOf", optional_string_body)
        self.assertIn("StringBuilder value", optional_string_body)
        self.assertNotIn("Pattern.compile", optional_string_body)
        self.assertNotIn("Matcher matcher", optional_string_body)

    def test_ff_structural_local_rank_replaces_timing_ranker(self) -> None:
        ff_scoring_source = java_source("edit", "ff", "FfReplicationScoring.java")
        ff_driver_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        score_source = function_body(ff_scoring_source, "public static FfCandidateScore scoreFfDriverCandidate")
        ranked_source = function_body(ff_driver_source, "public static List<FfReplicationPlanCandidate> ranked")
        select_source = function_body(ff_driver_source, "public static String selectPlanJson")
        envelope_source = function_body(ff_driver_source, "public static List<ReplicationCandidateEnvelope> candidateEnvelopes")
        structural_rank_source = function_body(ff_driver_source, "public static List<FfReplicationPlanCandidate> structuralRanked")

        self.assertIn("ReplicationCandidateEnvelope.selectPlanJson", select_source)
        self.assertIn("candidateEnvelopes(ffCandidates", select_source)
        envelope_ranker_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        self.assertIn("structural_ranker_final_consideration_v1", envelope_ranker_source)
        self.assertIn("StructuralRanker.rankGlobally", envelope_ranker_source)
        self.assertIn("FfReplicationPlanCandidate.structuralRanked(ffCandidates)", envelope_source)
        self.assertIn("StructuralRanker.rankForTactic", structural_rank_source)
        self.assertIn("ReplicationTactic.FF_DRIVER_FANOUT_REPLICATION", structural_rank_source)
        self.assertIn("StructuralRanker.putStructuralRankEvidence", ff_driver_source)
        for field in ('"structural_rank_policy"','"structural_impact_class"','"source_fanout_drop"','"source_span_drop"','"placement_quality_class"','"boundary_repair_class"','"edit_size"','"tactic_local_structural_rank"'):
            self.assertIn(field, ff_driver_source)
        self.assertLess(envelope_source.index("FfReplicationPlanCandidate.structuralRanked(ffCandidates)"), envelope_source.index("setStructuralRank"))
        for forbidden in ("Timing" + "Estimate", "DriverSplitTimingRequest", "estimateDriverSplit", "timing" + "RankedIfEnabled", "timingEstimateUseForRanking", "timingOrderingScoreOrFloor", "ffLocalEffectiveTimingRankScore", "recordFfLocalEffectiveTimingRankEvidence", "ff_local_effective_rank_score", "rw_" + "timing"):
            self.assertNotIn(forbidden, ff_driver_source + ff_scoring_source)
        self.assertIn("criticalSinkDistanceReduction < -geometrySlackRatio", ff_scoring_source)
        self.assertIn('"within_geometry_slack"', ff_scoring_source)
        self.assertNotIn("timingEstimate", score_source)
        self.assertNotIn("timingEstimate", ranked_source)

    def test_lut_structural_local_rank_replaces_timing_ranker(self) -> None:
        edit_source = java_worker_sources()
        lut_scoring_source = java_source("edit", "lut", "LutReplicationScoring.java")
        lut_planner_source = java_source("edit", "lut", "LutCellReplicationPlanner.java")
        score_source = function_body(lut_scoring_source, "public static LutCandidateScore scoreLutReplicationCandidate")
        ranked_source = function_body(lut_planner_source, "public static List<LutReplicationPlanCandidate> ranked")
        select_source = function_body(lut_planner_source, "public static String selectPlanJson")
        envelope_source = function_body(lut_planner_source, "public static List<ReplicationCandidateEnvelope> candidateEnvelopes")
        structural_rank_source = function_body(lut_planner_source, "public static List<LutReplicationPlanCandidate> structuralRanked")
        planner_source = function_body(edit_source, "private static String planClusteredReplicationCandidate")

        self.assertIn("ReplicationCandidateEnvelope.selectPlanJson", select_source)
        self.assertIn("candidateEnvelopes(", select_source)
        self.assertIn("LutReplicationPlanCandidate.structuralRanked(candidates)", envelope_source)
        self.assertIn("StructuralRanker.rankForTactic", structural_rank_source)
        self.assertIn("ReplicationTactic.LUT_CELL_REPLICATION", structural_rank_source)
        self.assertIn("StructuralRanker.putStructuralRankEvidence", lut_planner_source)
        for field in ('"structural_rank_policy"','"structural_impact_class"','"source_fanout_drop"','"source_span_drop"','"placement_quality_class"','"boundary_repair_class"','"edit_size"','"tactic_local_structural_rank"'):
            self.assertIn(field, lut_planner_source)
        self.assertLess(envelope_source.index("LutReplicationPlanCandidate.structuralRanked(candidates)"), envelope_source.index("setStructuralRank"))
        for forbidden in ("Timing" + "Estimate", "DriverSplitTimingRequest", "estimateDriverSplit", "timing" + "RankedIfEnabled", "timingEstimateUseForRanking", "timingOrderingScoreOrFloor", "rw_" + "timing"):
            self.assertNotIn(forbidden, lut_planner_source + lut_scoring_source)
        self.assertIn("criticalSinkDistanceReduction < 0.0", lut_scoring_source)
        self.assertIn('"borderline_geometry"', lut_scoring_source)
        self.assertIn('"within_geometry_slack"', lut_scoring_source)
        self.assertLess(planner_source.index('"broad_control_replication_scope"'), planner_source.index("LutCellReplicationPlanner.candidateEnvelopes"))
        self.assertLess(planner_source.index("if (!score.accepted())"), planner_source.index("lutCandidates.add"))
        self.assertNotIn("timingEstimate", score_source)
        self.assertNotIn("timingEstimate", ranked_source)

    def test_short_cone_structural_local_rank_replaces_timing_ranker(self) -> None:
        edit_source = java_worker_sources()
        short_scoring_source = java_source("edit", "shortcone", "ShortConeReplicationScoring.java")
        short_planner_source = java_source("edit", "shortcone", "ShortConeReplicationPlanner.java")
        score_source = function_body(short_scoring_source, "public static ShortConeCandidateScore scoreShortConeReplicationCandidate")
        select_source = function_body(short_planner_source, "public static String selectPlanJson")
        envelope_source = function_body(short_planner_source, "public static List<ReplicationCandidateEnvelope> candidateEnvelopes")
        structural_rank_source = function_body(short_planner_source, "public static List<ShortConeReplicationPlanCandidate> structuralRanked")
        planner_source = function_body(edit_source, "private static String planClusteredReplicationCandidate")

        self.assertIn("rootPlacementTargets", short_scoring_source)
        self.assertIn("ReplicationCandidateEnvelope.selectPlanJson", select_source)
        self.assertIn("candidateEnvelopes(", select_source)
        self.assertIn("ShortConeReplicationPlanCandidate.structuralRanked(candidates)", envelope_source)
        self.assertIn("StructuralRanker.rankForTactic", structural_rank_source)
        self.assertIn("ReplicationTactic.SHORT_CONE_REPLICATION", structural_rank_source)
        self.assertIn("StructuralRanker.putStructuralRankEvidence", short_planner_source)
        for field in ('"structural_rank_policy"','"structural_impact_class"','"source_fanout_drop"','"source_span_drop"','"placement_quality_class"','"boundary_repair_class"','"edit_size"','"tactic_local_structural_rank"','"short_cone_search_summary"','"short_cone_boundary_evidence"','"short_cone_rejected_candidate_samples"'):
            self.assertIn(field, short_scoring_source + short_planner_source + edit_source)
        self.assertLess(envelope_source.index("ShortConeReplicationPlanCandidate.structuralRanked(candidates)"), envelope_source.index("setStructuralRank"))
        for forbidden in ("Timing" + "Estimate", "DriverSplitTimingRequest", "estimateDriverSplit", "timing" + "RankedIfEnabled", "timingEstimateUseForRanking", "timingOrderingScoreOrFloor", "rw_" + "timing", "addRw" + "Timing" + "EstimateEvidence"):
            self.assertNotIn(forbidden, short_planner_source + short_scoring_source)
        self.assertIn("criticalSinkDistanceReduction < -geometrySlackRatio", short_scoring_source)
        self.assertIn('"within_geometry_slack"', short_scoring_source)
        self.assertIn("ShortConeReplicationPlanner.candidateEnvelopes", planner_source)
        self.assertNotIn("remainingShortConeCandidateTopologyBudget", planner_source)
        self.assertNotIn("short_cone_candidate_topology_budget_exhausted", planner_source)
        self.assertNotIn("maxShortConeAlternativesPerPartition", planner_source)
        self.assertNotIn("maxShortConeAlternativesForPartition", planner_source)
        rejection_block = planner_source[planner_source.index("if (!score.accepted())") : planner_source.index("shortConeCandidates.add")]
        self.assertIn("shortConeRejectedCandidateSummaries.add", rejection_block)
        self.assertIn("continue;", rejection_block)
        self.assertNotIn("return", rejection_block)
        self.assertNotIn("timingEstimate", score_source)

    def test_replication_candidate_envelope_ranks_tactics_together(self) -> None:
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        ff_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        lut_source = java_source("edit", "lut", "LutCellReplicationPlanner.java")
        short_source = java_source("edit", "shortcone", "ShortConeReplicationPlanner.java")
        planner_source = function_body(cluster_source, "private static String planClusteredReplicationCandidate")
        comparator_source = function_body(envelope_source, "public static List<ReplicationCandidateEnvelope> ranked")
        selector_source = envelope_source

        self.assertIn("public final class ReplicationCandidateEnvelope", envelope_source)
        for field in ("replicationType", "sourceCellName", "sourceNetName", "driverPin", "plannerScore", "admissionTier", "criticalSinkMoved", "movedSinkCount", "replicaCount", "changedCellCount", "changedNetCount", "tacticScoreComponents", "PlanJsonFactory"):
            self.assertIn(field, envelope_source)
        for forbidden in ("Timing" + "Estimate", "rw" + "Timing", "rw_" + "timing", "crossTacticEffectiveRankScore", "cross_tactic_effective_rank" + "_score", "rankConfidenceBucket", "allocateGlobalTiming" + "Estimates", "RankerPolicy", "TimingAllocationSummary", "applyEquivalentDriverSandboxPrune", "applyEquivalentDriverCurrentWiringTimingBaseline"):
            self.assertNotIn(forbidden, envelope_source)

        self.assertIn("StructuralRanker.rankGlobally", comparator_source)
        self.assertIn("StructuralRanker.rankGlobally", selector_source)
        self.assertIn("FinalConsiderationSetBuilder.fromCandidates", selector_source)
        self.assertIn("attachStructuralSelectionDiagnostics", selector_source)
        self.assertIn("candidate.buildPlanJson(rank, rankedCandidates.size())", selector_source)
        self.assertIn("withStructuralRootDiagnostics(planJson)", selector_source)
        self.assertIn("SandboxSelectionContext", selector_source)
        self.assertIn("SandboxRunner", selector_source)
        self.assertIn("clustered_sandbox_infrastructure_failure", selector_source)
        self.assertIn("clustered_sandbox_original_noop_wins", selector_source)
        self.assertIn("suppressedScopes", selector_source)
        for source in (ff_source, lut_source, short_source):
            self.assertIn("public static List<ReplicationCandidateEnvelope> candidateEnvelopes", source)
            wrapper = function_body(source, "public static String selectPlanJson")
            self.assertIn("ReplicationCandidateEnvelope.selectPlanJson", wrapper)
            self.assertIn("candidateEnvelopes(", wrapper)
        for structural_field in ("structural_ranked_candidates", "structural_summary_counters", "structural_leader_candidate_id", "final_consideration_set", "final_consideration_global_cap", "final_consideration_pruned_count", "ROOT_DIAGNOSTIC_KEYS", "structural_candidate_counters_v1", "timing_model_used_for_rank", "proof_completeness_used_for_rank", "sandbox_confidence_used_for_rank", "toStructuralClusteredCandidate", "structuralCandidatesForSelection", "envelopesByCandidateId"):
            self.assertIn(structural_field, envelope_source)
        self.assertIn("List<ReplicationCandidateEnvelope> candidateEnvelopes", planner_source)
        self.assertIn("FfDriverFanoutReplication.candidateEnvelopes", planner_source)
        self.assertIn("equivalentDriverCandidates", planner_source)
        self.assertIn("equivalentDriverEnvelope", cluster_source)
        self.assertIn("buildEquivalentDriverIndex", cluster_source)
        self.assertIn("collectEquivalentDriverCandidateEnvelopes", cluster_source)
        self.assertIn("structural_two_net_repartition_no_timing_model_v1", cluster_source)
        self.assertIn("two_net_repartition_no_timing_model_v1", cluster_source)
        self.assertIn("equivalent_driver_current_wiring_structural_baseline_wins", cluster_source)
        self.assertIn("ed_only_sandbox_confidence_gate_removed_structural_rank_v1", cluster_source)

    def test_equivalent_driver_index_is_lazy_and_diagnostic_only(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        edit_source = java_source("edit", "equivalent", "EquivalentDriverRewire.java")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )
        collect_source = function_body(
            cluster_source,
            "private static int collectEquivalentDriverCandidateEnvelopes",
        )
        lazy_cache_source = class_body(
            cluster_source,
            "private static final class EquivalentDriverIndexLazyCache",
        )
        diagnostics_source = class_body(
            cluster_source,
            "private static final class PlannerDiagnostics",
        )
        ff_summary_source = function_body(cluster_source, "public Map<String, Object> ffSearchSummary")
        lut_summary_source = function_body(cluster_source, "private Map<String, Object> lutSearchSummary")
        short_summary_source = function_body(
            cluster_source,
            "private static Map<String, Object> shortConeSearchSummary",
        )
        runtime_source = function_body(cluster_source, "private Map<String, Object> runtimeCounters")

        loop_prefix = planner_source[
            : planner_source.index("for (PlanningRoot planningRoot : planningRootSelection.selectedRoots())")
        ]
        self.assertIn("new EquivalentDriverIndexLazyCache", loop_prefix)
        self.assertNotIn("EquivalentDriverRewire.buildEquivalentDriverIndex(design)", loop_prefix)
        self.assertIn("EquivalentDriverIndexLazyCache equivalentDriverIndex", collect_source)
        self.assertIn("EquivalentDriverIndex resolvedEquivalentDriverIndex = equivalentDriverIndex.get()", collect_source)
        self.assertLess(
            collect_source.index("recovered.logicalPins.size() > fullSinkProofCap"),
            collect_source.index("equivalentDriverIndex.get()"),
        )
        self.assertIn("recordSkipIfNotBuilt(\"candidate_budget_exhausted\")", collect_source)
        self.assertIn(
            "recordSkipIfNotBuilt(\n                \"equivalent_driver_sink_proof_exceeds_runtime_cap\"",
            collect_source,
        )
        self.assertIn("EquivalentDriverRewire.buildEquivalentDriverIndex(design, logicalNetIndex)", lazy_cache_source)
        self.assertIn("lazy_on_first_structurally_eligible_lut_source_v1", lazy_cache_source)
        self.assertIn("recordEquivalentDriverIndexPolicy", lazy_cache_source)
        self.assertIn("recordEquivalentDriverIndexBuild", lazy_cache_source)
        self.assertIn("recordEquivalentDriverLogicalConnectivity", lazy_cache_source)
        self.assertIn("recordConnectivitySummary", lazy_cache_source)
        self.assertIn("recordEquivalentDriverIndexSkip", lazy_cache_source)
        self.assertIn("candidateKeyCount()", edit_source)

        for field in (
            "equivalent_driver_index_summary",
            "equivalent_driver_index_policy",
            "equivalent_driver_index_build_deferred",
            "equivalent_driver_index_build_called",
            "equivalent_driver_index_build_ms",
            "equivalent_driver_index_candidate_key_count",
            "equivalent_driver_index_skip_reason",
            "logical_connectivity_cache_policy",
            "logical_connectivity_cache_hits",
            "logical_connectivity_cache_misses",
            "equivalent_driver_structural_key_cache_policy",
            "equivalent_driver_structural_key_cache_hits",
            "equivalent_driver_structural_key_cache_misses",
        ):
            self.assertIn(field, cluster_source)
            if field not in (
                "equivalent_driver_index_summary",
                "logical_connectivity_cache_policy",
                "logical_connectivity_cache_hits",
                "logical_connectivity_cache_misses",
                "equivalent_driver_structural_key_cache_policy",
                "equivalent_driver_structural_key_cache_hits",
                "equivalent_driver_structural_key_cache_misses",
            ):
                self.assertIn(field, diagnostics_source)
        self.assertIn("equivalentDriverIndexSummary()", diagnostics_source)
        self.assertIn("equivalentDriverLogicalConnectivitySummary()", diagnostics_source)
        self.assertIn("putEquivalentDriverIndexSummaryFields(summary", ff_summary_source)
        self.assertIn("putEquivalentDriverIndexSummaryFields(summary", lut_summary_source)
        self.assertIn("putEquivalentDriverIndexSummaryFields(summary", short_summary_source)
        self.assertIn("putEquivalentDriverIndexSummaryFields(counters", runtime_source)
        self.assertIn("attachEquivalentDriverIndexSummary", planner_source)

    def test_equivalent_driver_reuses_logical_connectivity_index_for_structural_keys(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        logical_source = java_source("edit", "LogicalNetIndex.java")
        edit_source = java_source("edit", "equivalent", "EquivalentDriverRewire.java")
        index_source = class_body(edit_source, "public static final class EquivalentDriverIndex")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )

        self.assertIn("LogicalNetIndex logicalNetIndex = LogicalNetIndex.build(design)", planner_source)
        self.assertIn("new EquivalentDriverIndexLazyCache(\n                design,\n                logicalNetIndex", planner_source)
        self.assertIn("connectedNetByCellPin", logical_source)
        self.assertIn("cachedPins.containsKey(logicalPinName)", logical_source)
        self.assertIn("public String connectedNetName", logical_source)
        self.assertIn("public Map<String, String> supportedLutInputNetByPin", logical_source)
        self.assertIn("public String supportedLutOutputNetName", logical_source)
        self.assertIn("public String supportedLutOutputPinName", logical_source)
        self.assertIn("public String equivalentDriverStructuralKey", logical_source)
        self.assertIn("logicalConnectivityCacheSummary", logical_source)
        self.assertIn("STRUCTURAL_KEY_CACHE_POLICY", logical_source)
        self.assertIn("lutInputPinNames()", logical_source)
        self.assertIn("connectedNetName(cell.getName(), outputPin)", logical_source)
        self.assertIn("connectedNetName(cell.getName(), sinkPin)", logical_source)

        self.assertIn(
            "public static EquivalentDriverIndex buildEquivalentDriverIndex(\n        Design design,\n        LogicalNetIndex logicalNetIndex",
            edit_source,
        )
        self.assertIn("EquivalentDriverIndex.build(design, logicalNetIndex)", edit_source)
        self.assertIn("LogicalNetIndex effectiveLogicalNetIndex", index_source)
        self.assertIn("logicalNetIndex.equivalentDriverStructuralKey", edit_source)
        self.assertIn("effectiveLogicalNetIndex.supportedLutOutputNetName", index_source)
        self.assertIn("logicalNetIndex.logicalConnectivityCacheSummary()", index_source)
        self.assertIn("logicalConnectivityCacheSummary()", index_source)
        self.assertIn("structuralKey(design, sourceCell, logicalNetIndex)", index_source)
        self.assertIn("connectedLutInputNetByPin(design, cell)", edit_source)
        self.assertIn("sourceInit.equals(alternativeInit)", edit_source)
        self.assertIn("!inputNetByPin.equals(alternativeInputNetByPin)", edit_source)

    def test_equivalent_driver_uses_structural_two_net_ranking_without_timing_model(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        promotion_gate_source = (
            REPO_ROOT
            / "src"
            / "fpl26_agent"
            / "validation"
            / "promotion_gate.py"
        ).read_text(encoding="utf-8")

        collect_source = function_body(
            cluster_source,
            "private static int collectEquivalentDriverCandidateEnvelopes",
        )
        compare_source = function_body(
            cluster_source,
            "private static int compareRanked",
        )
        equivalent_envelope_source = function_body(
            cluster_source,
            "private static ReplicationCandidateEnvelope equivalentDriverEnvelope",
        )

        self.assertIn("structural_two_net_repartition_no_timing_model_v1", cluster_source)
        self.assertIn("StructuralRanker.comparatorFor", compare_source)
        self.assertIn("ReplicationTactic.EQUIVALENT_DRIVER_REWIRE", compare_source)
        self.assertIn("structurallyBeatsCurrentWiringBaseline", compare_source)
        self.assertIn("equivalent_driver_current_wiring_structural_baseline_wins", cluster_source)
        self.assertIn("EquivalentDriverPlanCandidate.currentWiringBaseline", collect_source)
        self.assertIn("putStructuralRankEvidence", collect_source)
        self.assertIn("source_route_footprint_drop", cluster_source)
        self.assertIn("destination_fanout_after", cluster_source)
        self.assertIn("destination_span_growth", cluster_source)
        self.assertIn("moved_outside_destination_footprint_count", cluster_source)
        self.assertIn("proof_completeness_used_for_rank", cluster_source)
        self.assertIn("timing_model_used_for_rank", cluster_source)
        self.assertIn("sandbox_confidence_used_for_rank", cluster_source)
        self.assertIn("ed_only_sandbox_confidence_gate_removed_structural_rank_v1", cluster_source)
        self.assertNotIn("preSandboxConfidenceRank", cluster_source)
        self.assertNotIn("confidence_then_two_net_destination_victim_risk_then_planner_score_v2", cluster_source)
        self.assertNotIn('"equivalent_driver_pre_sandbox_rank_score"', cluster_source)
        self.assertNotIn("new CandidateDriverEndpoint", equivalent_envelope_source)
        self.assertNotIn("new DriverSplitTimingRequest", equivalent_envelope_source)
        self.assertNotIn("timingEstimateService.estimateDriverSplit", equivalent_envelope_source)
        self.assertIn("0,\n            null,\n            null,\n            null", equivalent_envelope_source)

        selector_source = function_body(
            envelope_source,
            "public static String selectPlanJson",
        )
        self.assertNotIn("applyEquivalentDriverSandboxPrune(", selector_source)
        self.assertNotIn(
            "applyEquivalentDriverCurrentWiringTimingBaseline(",
            selector_source,
        )
        self.assertNotIn("forceEquivalentDriverSandboxTimingForLeader", selector_source)
        self.assertNotIn("equivalentDriverCurrentWiringTimingBaselineComparison", selector_source)

        self.assertIn("_diagnose_equivalent_driver_no_gain_rejection_reason", promotion_gate_source)
        self.assertIn("equivalent_driver_alternative_fanout_growth_dominates_source_relief", promotion_gate_source)
        final_rejection_source = function_body(
            cluster_source,
            "private String finalPlanningRejectionReason",
        )
        self.assertIn(
            "EQUIVALENT_DRIVER_CURRENT_WIRING_STRUCTURAL_BASELINE_WINS",
            final_rejection_source,
        )
        self.assertNotIn("sourceNet.getDesign()", cluster_source)
        self.assertNotIn("rw_" + "timing", promotion_gate_source)

    def test_equivalent_driver_old_ed_only_sandbox_is_removed_for_structural_two_net_rank(self) -> None:
        ed_sandbox_file = JAVA_RW_ROOT / "edit" / "equivalent" / ("EquivalentDriverPostRewireSandbox" + "Timing.java")
        self.assertFalse(ed_sandbox_file.exists())
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        ed_source = java_source("edit", "equivalent", "EquivalentDriverRewire.java")

        for evidence in ("structural_two_net_repartition_no_timing_model_v1", "structural_two_net_source_relief_vs_destination_burden_v1", "equivalent_driver_current_wiring_structural_baseline_wins", "equivalent_driver_current_wiring_candidate_present", "destination_fanout_before", "destination_fanout_after", "destination_fanout_growth", "destination_span_before", "destination_span_after", "destination_span_growth", "moved_outside_destination_footprint_count", "destination_victim_evidence", "timing_model_used_for_rank", "sandbox_confidence_used_for_rank", "ed_only_sandbox_confidence_gate_removed_structural_rank_v1"):
            self.assertIn(evidence, cluster_source + envelope_source + ed_source)
        for forbidden in ("equivalent_driver_post_rewire" + "_sandbox", "EquivalentDriverPostRewireSandbox" + "Timing", "rw_" + "timing", "forceEquivalentDriverSandboxTimingForLeader", "equivalentDriverCurrentWiringTimingBaselineComparison"):
            self.assertNotIn(forbidden, cluster_source + envelope_source + ed_source)

    def test_generic_sandbox_replaces_ed_only_sandbox_without_lifecycle_scratch(self) -> None:
        sandbox_root = JAVA_RW_ROOT / "sandbox"
        sandbox_source = "\n".join(path.read_text(encoding="utf-8") for path in sorted(sandbox_root.glob("*.java")))
        worker_source = java_source("sandbox", "SandboxWorker.java")
        route_repair_source = java_source("edit", "RouteRepair.java")
        selected_repair_source = function_body(route_repair_source, "public static RwRouteRepairEvidence repairUnroutedPinsOnSelectedNetsWithRwRoute")

        self.assertIn("Design.readCheckpoint(originalDcp)", worker_source)
        self.assertNotIn("writeCurrent", sandbox_source)
        self.assertNotIn("reloadFrom", sandbox_source)
        self.assertNotIn("cloneToScratch", sandbox_source)
        self.assertNotIn("scratch_", sandbox_source)
        self.assertIn("FfControlledCloneApplier.applyControlledFfCloneReplication", sandbox_source)
        for forbidden_import in ("com.fpl26.rw.edit.lut", "com.fpl26.rw.edit.shortcone", "com.fpl26.rw.edit.equivalent"):
            self.assertNotIn(forbidden_import, sandbox_source)
        self.assertNotIn("routeDesignFullTimingDriven", route_repair_source)
        self.assertNotIn("com.xilinx.rapidwright.rwroute.RWRoute", route_repair_source)
        self.assertNotIn(".unroute(", selected_repair_source)
        self.assertIn("selectedUnroutedPins", selected_repair_source)
        self.assertIn("partial_router_timing_driven_selected_unrouted_pins_clean_v1", selected_repair_source)
        self.assertIn("all_global_unrouted_null_timing_driven", route_repair_source)
        self.assertIn("per_net_timing_driven", route_repair_source)
        self.assertIn("per_pin_timing_driven", route_repair_source)
        self.assertIn("partial_route_attempts", route_repair_source)
        self.assertIn("affected_net_diagnostics", route_repair_source)
        self.assertIn("selected_net_repair_route_status", route_repair_source)
        self.assertIn("exception_class", route_repair_source)
        self.assertIn("exception_message", route_repair_source)

    def test_short_cone_diagnostics_surface_rejection_proof_and_thresholds(self) -> None:
        edit_source = java_source("edit", "ClusteredReplicationService.java")
        scoring_source = java_source("edit", "shortcone", "ShortConeReplicationScoring.java")
        planner_source = java_source("edit", "shortcone", "ShortConeReplicationPlanner.java")
        apply_source = java_source("edit", "shortcone", "ShortConeReplication.java")
        certificate_source = java_source("edit", "ReplicationCertificateBuilder.java")
        promotion_gate_source = (REPO_ROOT / "src" / "fpl26_agent" / "validation" / "promotion_gate.py").read_text(encoding="utf-8")
        summary_source = function_body(edit_source, "private static Map<String, Object> shortConeSearchSummary")
        plan_entry_source = function_body(edit_source, "public String plan")

        for counter in ('"sources_searched"','"cones_discovered"','"cones_rejected_by_source_class"','"cones_rejected_by_discovery"','"cones_rejected_by_boundary"','"short_cone_discovery_calls"','"short_cone_unique_discovery_keys"','"short_cone_discovery_cache_hits"','"short_cone_discovery_cache_misses"','"short_cone_pre_cone_rejects"','"partitions_evaluated"','"placements_evaluated"','"candidates_applied"','"promoted"','"rejected"'):
            self.assertIn(counter, summary_source)
        for reason in ("short_cone_source_control_like", "short_cone_boundary_unresolved", "short_cone_boundary_fixed_route", "short_cone_boundary_cost_unfavorable", "short_cone_internal_cost_dominates_output_savings", "short_cone_clone_count_no_marginal_benefit", "short_cone_no_legal_cone_placement"):
            self.assertIn(reason, scoring_source + edit_source + promotion_gate_source)
        for field in ('"short_cone_search_summary"','"short_cone_candidate_score_components"','"short_cone_boundary_evidence"','"short_cone_pre_apply_admission"','"short_cone_actual_topology"','"short_cone_topology_thresholds"','"short_cone_active_caps"'):
            self.assertIn(field, scoring_source + planner_source + edit_source + apply_source + certificate_source)
        for forbidden in ("shortConeTimingPruningReason", "short_cone_timing_pruning", "recordTimingSearchCounters", "rw_" + "timing", "Timing" + "Estimate"):
            self.assertNotIn(forbidden, scoring_source + planner_source)
        self.assertIn('\\"short_cone_search_summary\\"', plan_entry_source)
        self.assertIn("shortConeRejectedCandidateSummaries", plan_entry_source)
        self.assertIn("shortConePreConeRejectionEvidence", edit_source)
        self.assertIn("_diagnose_short_cone_no_gain_rejection_reason", promotion_gate_source)
        self.assertIn("clean_short_cone_topology_no_fmax_gain", promotion_gate_source)
        self.assertNotIn("rw_" + "timing", promotion_gate_source)

    def test_short_cone_benefit_concerns_are_model_eligible_soft_flags(self) -> None:
        scoring_source = java_source("edit", "shortcone", "ShortConeReplicationScoring.java")
        planner_source = java_source("edit", "shortcone", "ShortConeReplicationPlanner.java")
        clustered_source = java_source("edit", "ClusteredReplicationService.java")
        hard_source = function_body(
            scoring_source,
            "private static String hardRejectionReason",
        )

        for hard_reason in (
            "short_cone_source_control_like",
            "short_cone_discovery_incomplete",
            "short_cone_no_legal_cone_placement",
            "short_cone_boundary_unresolved",
            "short_cone_boundary_fixed_route",
            "short_cone_candidate_no_moved_sinks",
            "short_cone_no_path_impact_proof",
        ):
            self.assertIn(hard_reason, hard_source)
        for softened_reason in (
            "short_cone_boundary_cost_unfavorable",
            "short_cone_internal_cost_dominates_output_savings",
            "short_cone_clone_count_no_marginal_benefit",
        ):
            self.assertIn(softened_reason, scoring_source)
            self.assertNotIn(f'return "{softened_reason}"', hard_source)
        for soft_field in (
            '"short_cone_soft_scoring_flags"',
            '"short_cone_soft_scoring_flag_count"',
            '"legacy_short_cone_soft_rejection_reasons"',
            '"short_cone_borderline_geometry"',
            '"short_cone_load_relief_without_critical_sink_move"',
            '"short_cone_path_impact_proof"',
            '"short_cone_load_relief_evidence"',
        ):
            self.assertIn(soft_field, scoring_source)
        self.assertIn("model_eligible_short_cone_clone_candidate", scoring_source)
        self.assertIn("PlannerAdmissionTier.MODEL_ELIGIBLE", scoring_source)
        self.assertIn("ShortConeReplicationPlanCandidate.structuralRanked(candidates)", planner_source)
        self.assertIn("StructuralRanker.putStructuralRankEvidence", planner_source)
        self.assertIn('"tactic_local_structural_rank"', planner_source)
        self.assertIn("return coneEvidenceOk && coneCellCount >= 1;", clustered_source)

    def test_short_cone_cap_bump_is_disabled_after_timing_ranker_removal(self) -> None:
        scoring_source = java_source("edit", "shortcone", "ShortConeReplicationScoring.java")
        clustered_source = java_source("edit", "ClusteredReplicationService.java")
        model_source = java_source("edit", "ReplicationModels.java")
        planner_source = java_source("edit", "shortcone", "ShortConeReplicationPlanner.java")

        for field in ("short_cone_model_positive_cap_bump_enabled", "short_cone_model_positive_cap_bump_max_extra_replicas", "short_cone_model_positive_cap_bump_min_benefit_ps", "short_cone_model_positive_cap_bump_max_candidates"):
            self.assertIn(field, clustered_source)
            self.assertIn(field, model_source)
        self.assertIn("shortConeModelPositiveCapBumpPartitions", clustered_source)
        self.assertIn("short_cone_model_positive_cap_bump_removed_with_timing_ranker", clustered_source)
        self.assertIn("shortConeCapBumpDiagnostics", clustered_source)
        self.assertIn("absolute_changed_caps_remain_hard", clustered_source)
        self.assertIn("ShortConeReplicationPlanCandidate.structuralRanked(candidates)", planner_source)
        for forbidden in ("annotateModelPositiveCapBumpCandidate", "finalizeModelPositiveCapBumpCandidate", "rw_" + "timing", "Timing" + "Estimate"):
            self.assertNotIn(forbidden, scoring_source + planner_source)
        self.assertIn("PlannerAdmissionTier.MODEL_ELIGIBLE", scoring_source)
        self.assertIn("PlannerAdmissionTier.HARD_REJECT", scoring_source)

    def test_legacy_pre_apply_timing_pruning_is_removed_from_clustered_selection(self) -> None:
        ff_scoring_source = java_source("edit", "ff", "FfReplicationScoring.java")
        ff_driver_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        lut_scoring_source = java_source("edit", "lut", "LutReplicationScoring.java")
        lut_planner_source = java_source("edit", "lut", "LutCellReplicationPlanner.java")
        short_scoring_source = java_source("edit", "shortcone", "ShortConeReplicationScoring.java")
        short_planner_source = java_source("edit", "shortcone", "ShortConeReplicationPlanner.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        contracts_source = java_source("edit", "ReplicationContracts.java")
        promotion_gate_source = (REPO_ROOT / "src" / "fpl26_agent" / "validation" / "promotion_gate.py").read_text(encoding="utf-8")

        self.assertFalse((JAVA_RW_ROOT / "edit" / ("Timing" + "EstimatePruning.java")).exists())
        forbidden = ("Timing" + "EstimatePruning", "Timing" + "EstimateService", "Timing" + "EstimateModels", "rw_" + "timing", "timing" + "RankedIfEnabled", "timingPruned()", "timingPruningReason()", "timingPruningMessage()", "timingPrunedCandidateRecorder", "addRw" + "Timing" + "EstimateEvidence", "cross_tactic_effective_rank" + "_score")
        for needle in forbidden:
            with self.subTest(needle=needle):
                self.assertNotIn(needle, ff_scoring_source + ff_driver_source + lut_scoring_source + lut_planner_source + short_scoring_source + short_planner_source + envelope_source)
                self.assertNotIn(needle, contracts_source)
                self.assertNotIn(needle, promotion_gate_source)
        self.assertIn("StructuralRanker.rankGlobally", envelope_source)
        self.assertIn("FinalConsiderationSetBuilder.fromCandidates", envelope_source)
        self.assertIn("timing_model_used_for_rank", envelope_source)
        self.assertIn("proof_completeness_used_for_rank", envelope_source)
        self.assertIn("sandbox_confidence_used_for_rank", envelope_source)

    def test_load_relief_path_impact_proof_is_strict_and_geometry_admitted(self) -> None:
        helper_source = java_source("edit", "LoadReliefPathImpact.java")
        lut_scoring_source = java_source("edit", "lut", "LutReplicationScoring.java")
        ff_scoring_source = java_source("edit", "ff", "FfReplicationScoring.java")
        short_scoring_source = java_source("edit", "shortcone", "ShortConeReplicationScoring.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        service_source = java_source("edit", "ClusteredReplicationService.java")

        for token in ("loadReliefPathImpactEnabled", "loadReliefMinRouteSpanReduction", "loadReliefMinFanoutDrop", "loadReliefMinMovedBranchOutlierScore", "KIND_STRICT_GEOMETRIC_LOAD_RELIEF", "KIND_LOAD_RELIEF_GEOMETRY_ONLY", 'KIND_MISSING = "none"', "FLAG_STRICT_GEOMETRIC_LOAD_RELIEF"):
            self.assertIn(token, helper_source)
        for removed in ("KIND_LOAD_RELIEF_PENDING_TIMING_MODEL", "KIND_LOAD_RELIEF_TIMING_MODEL", "FLAG_LOAD_RELIEF_PENDING_TIMING_MODEL", "finalizeTimingProof", "rw_" + "timing"):
            self.assertNotIn(removed, helper_source)
        self.assertIn("public static final class LoadReliefProof", helper_source)
        self.assertIn("criticalSinkRemainsOriginal(partition)", helper_source)
        self.assertIn("retainedBranchLoadRelieved", helper_source)
        self.assertIn("fanoutDrop >= minFanout", helper_source)
        self.assertIn("routeSpanReduction >= minRoute", helper_source)
        self.assertIn("outlierScore >= minOutlier", helper_source)
        self.assertIn("boundaryClean", helper_source)
        self.assertIn("return false;", function_body(helper_source, "public static boolean requiresTimingModel"))
        self.assertIn("|| strictPreTimingEligible;", helper_source)
        for field in ('"critical_sink_retained"','"load_relief_original_fanout"','"load_relief_retained_critical_branch_fanout"','"load_relief_moved_branch_fanout"','"load_relief_original_route_span"','"load_relief_retained_branch_span"','"load_relief_thresholds"','"load_relief_boundary_proof_status"','"load_relief_soft_flags"','"load_relief_rejection_reason"'):
            self.assertIn(field, helper_source)
        self.assertNotIn("recordTimingPrunedIfNeeded", envelope_source)
        self.assertIn("recordLoadReliefRejectionSummary", service_source)
        self.assertIn("load_relief_rejected_candidate_samples", service_source)
        self.assertIn('safeReason.endsWith("_no_path_impact_proof")', service_source)
        for source in (lut_scoring_source, ff_scoring_source, short_scoring_source):
            self.assertIn("LoadReliefPathImpact.proof", source)
            self.assertIn("loadReliefProof.strictGeometricEligible", source)
            self.assertIn('"path_impact_proof_kind"', source)
            self.assertIn("loadReliefProof.toMap", source)
            self.assertIn("FLAG_STRICT_GEOMETRIC_LOAD_RELIEF", source)
            self.assertIn("PlannerAdmissionTier.MODEL_ELIGIBLE", source)

    def test_post_apply_route_repair_never_uses_rapidwright_timing_baseline(self) -> None:
        route_repair_source = java_source("edit", "RouteRepair.java")
        clustered_source = java_source("edit", "ClusteredReplicationService.java")
        recipe_source = (
            REPO_ROOT
            / "src"
            / "fpl26_agent"
            / "recipes"
            / "clustered_replication.py"
        ).read_text(encoding="utf-8")
        promotion_gate_source = (
            REPO_ROOT
            / "src"
            / "fpl26_agent"
            / "validation"
            / "promotion_gate.py"
        ).read_text(encoding="utf-8")

        for forbidden in (
            "Timing" + "EstimateService",
            "estimateDriverSplit",
            "TimingModel",
            "original_delay_ps",
            "candidate_delay_ps",
            "rw_" + "timing",
        ):
            self.assertNotIn(forbidden, route_repair_source)
            self.assertNotIn(forbidden, recipe_source)
            self.assertNotIn(forbidden, promotion_gate_source)

        apply_source = function_body(clustered_source, "public String apply")
        self.assertIn("repairFanoutUnroutedPinsWithRwRoute(design)", apply_source)
        self.assertIn("RwRouteRepairEvidence", apply_source)
        self.assertNotIn("timingEstimateService", apply_source)
        self.assertNotIn("estimateDriverSplit", apply_source)

    def test_ff_driver_planner_searches_candidate_topologies_before_apply(self) -> None:
        edit_source = java_worker_sources()

        planner_source = function_body(
            edit_source,
            "private static String planClusteredReplicationCandidate",
        )
        ff_plan_source = function_body(
            edit_source,
            "public static boolean collectPlanCandidatesForRecoveredSource",
        )
        score_source = function_body(
            edit_source,
            "private static FfCandidateScore scoreFfDriverCandidate",
        )
        apply_source = function_body(edit_source, "public String clusteredReplicationApply")
        fallback_plan_source = function_body(
            edit_source,
            "private static boolean controlledFfPlanFallbackBaselineAllowed",
        )
        fallback_apply_source = function_body(
            edit_source,
            "private static boolean controlledFfCloneFallbackAllowed",
        )

        self.assertIn("SinkPartitionPlan.candidatePartitions", ff_plan_source)
        self.assertIn("sourcePrimitiveCanFeedAllowedReplication", planner_source)
        self.assertLess(
            planner_source.index("sourcePrimitiveCanFeedAllowedReplication"),
            planner_source.index("sinkRecoveryCache.recoveredSinks"),
        )
        self.assertIn("cache.placementIndex", ff_plan_source)
        self.assertIn("FfPlacementTargetIndex.forSource", edit_source)
        self.assertIn("findFlipFlopPlacementTargetAlternatives", edit_source)
        self.assertIn("placementAlternativesPerPartition", ff_plan_source)
        self.assertIn("placementFrontierSearchAlternativesPerPartition", ff_plan_source)
        self.assertIn("cache.placementAlternatives", ff_plan_source)
        self.assertIn("ffPlacementFrontierTargetAlternatives", edit_source)
        self.assertIn("emptySitePlacementIndex", ff_plan_source)
        self.assertIn("selectControlledFfPlacementFrontier", ff_plan_source)
        self.assertIn("cache.assessment", ff_plan_source)
        self.assertIn("controlledFfPlanAssessment", edit_source)
        self.assertIn("rejectControlledFfCandidate", ff_plan_source)
        self.assertIn("controlledFfPlanFallbackBaselineAllowed", ff_plan_source)
        self.assertIn("fanout_optimization_fallback_baseline_candidate", edit_source)
        self.assertIn("unproven_d_boundary_physical_evidence", edit_source)
        self.assertIn("site_local_or_unrouted_d_boundary", edit_source)
        self.assertIn("boundaryNetEvidence", edit_source)
        self.assertIn("BoundaryNetEvidence", edit_source)
        self.assertIn("FfPlacementTargetIndex", edit_source)
        self.assertIn("defaultPlacementAlternatives", edit_source)
        self.assertIn("Math.ceil(actionParams.maxCandidateObjects", edit_source)
        self.assertIn("actionParams.ffPlacementFrontierCapPerPartition", edit_source)
        self.assertIn("uniquePlacementTargetAlternatives", edit_source)
        self.assertIn("uniquePlacementCandidatesBySite", edit_source)
        self.assertIn("same_site_lower_ranked_bel", edit_source)
        self.assertIn("dominatesPlacement", edit_source)
        self.assertIn('"ff_placement_frontier_policy"', edit_source)
        self.assertIn('"boundary_pin_evidence"', edit_source)
        self.assertIn('"data_boundary_classification"', edit_source)
        self.assertIn('"data_boundary_failure_reason"', edit_source)
        self.assertIn('"data_source_classification"', edit_source)
        self.assertIn('"data_source_planner_decision"', edit_source)
        self.assertIn('"data_source_topology_evidence"', edit_source)
        self.assertIn("classifyDataSource", edit_source)
        self.assertIn("possibleOutputDriverLogicalPins", edit_source)
        self.assertIn("pinLooksLikeOutputDriver", edit_source)
        self.assertIn("compound_ff_clone_required", edit_source)
        self.assertIn("lone_ff_clone_physically_invalid", edit_source)
        self.assertIn("physical_route_without_source_sink_structure", edit_source)
        self.assertIn("site_local_or_unrouted_boundary", edit_source)
        self.assertIn("data_boundary_route_cost", score_source)
        self.assertIn("control_boundary_route_cost", score_source)
        self.assertIn("full_topology_score", score_source)
        self.assertIn("ff_search_summary", edit_source)
        self.assertLess(
            ff_plan_source.index("cache.assessment"),
            ff_plan_source.index("scoreFfDriverCandidate"),
        )
        self.assertLess(
            ff_plan_source.index("rejectControlledFfCandidate"),
            ff_plan_source.index("ffCandidates.add"),
        )
        self.assertIn("controlledFfCloneFallbackAllowed", apply_source)
        self.assertIn("FanOutOptimization.cutFanOutOfRoutedNet", apply_source)
        self.assertIn(
            "controlled FF clone D boundary net lacks physical source/sink evidence",
            edit_source,
        )
        self.assertIn(
            "controlled FF clone D boundary net has route resources but lacks source/sink structure",
            edit_source,
        )
        self.assertIn(
            "controlled FF clone D boundary net appears site-local or unrouted",
            edit_source,
        )
        self.assertNotIn("site_local_or_unrouted_d_boundary", fallback_plan_source)
        self.assertNotIn("appears site-local or unrouted", fallback_apply_source)

    def test_ff_driver_sink_recovery_reports_ambiguity_evidence(self) -> None:
        edit_source = java_worker_sources()

        recover_source = function_body(
            edit_source,
            "private static SinkRecoveryResult recoverLogicalSinkPinsAtSiteDetailed",
        )
        summary_source = function_body(
            edit_source,
            "private static void enrichRecoveredSummary",
        )

        self.assertIn("SinkRecoveryResult", edit_source)
        self.assertIn("SinkLogicalPinEvidence", edit_source)
        self.assertIn('"checked_evidence_sources"', recover_source)
        self.assertIn('"candidate_logical_pins"', recover_source)
        self.assertIn('"candidate_pin_evidence"', recover_source)
        self.assertIn('"exact_site_pin_candidates"', recover_source)
        self.assertIn("multiple_logical_pins_remain_possible", recover_source)
        self.assertIn("site_bel_occupancy", recover_source)
        self.assertIn("bel_pin_site_wire_crosscheck", recover_source)
        self.assertIn('"site_wire_edif_candidates"', recover_source)
        self.assertIn("strictSiteWireMatches", recover_source)
        self.assertIn("ambiguous_sink_ownership_after_site_wire_bel_edif_crosscheck", recover_source)
        self.assertIn('"sink_recovery_ambiguity"', summary_source)

    def test_ff_driver_search_summary_reports_decision_counters(self) -> None:
        edit_source = java_worker_sources()

        summary_source = function_body(
            edit_source,
            "private Map<String, Object> ffSearchSummary",
        )

        self.assertIn('"ff_sources_searched"', summary_source)
        self.assertIn('"sink_partitions_evaluated"', summary_source)
        self.assertIn('"legal_site_bel_choices_evaluated"', summary_source)
        self.assertIn('"planner_decision_counts"', summary_source)
        self.assertIn('"rejected_for_sink_ambiguity"', summary_source)
        self.assertIn('"rejected_for_d_boundary_topology"', summary_source)
        self.assertIn('"compound_ff_clone_required_count"', summary_source)
        self.assertIn('"accepted_controlled_lone_ff_clone_count"', summary_source)
        self.assertIn('"accepted_controlled_multi_ff_clone_count"', summary_source)
        self.assertIn('"accepted_site_local_d_try_then_prove_count"', summary_source)
        self.assertIn('"accepted_speculative_controlled_ff_clone_count"', summary_source)
        self.assertIn('"applied_controlled_multi_ff_clone_count"', summary_source)
        self.assertIn('"bounded_search_cap_exceeded_count"', summary_source)
        self.assertIn('"fanout_optimization_fallback_not_tried_reason"', summary_source)
        self.assertIn('"raw_ff_partition_count"', summary_source)
        self.assertIn('"oriented_ff_partition_count"', summary_source)
        self.assertIn('"deduped_ff_partition_count"', summary_source)
        self.assertIn('"ff_placement_frontier_policy"', summary_source)
        self.assertIn('"ff_placement_frontier_cap_per_partition"', summary_source)
        self.assertIn('"ff_placement_frontier_evidence"', summary_source)

    def test_replication_certificate_uses_post_mutation_evidence_not_requested_partition(self) -> None:
        edit_source = java_worker_sources()

        certificate_source = function_body(
            edit_source,
            "private static Map<String, Object> replicationCertificate",
        )
        apply_source = function_body(edit_source, "public String clusteredReplicationApply")
        change_source = class_body(edit_source, "private static final class ReplicationChangeSet")
        evidence_source = function_body(edit_source, "private static PostMutationEvidence postMutationEvidence(")
        recover_sinks_source = function_body(edit_source, "private static RecoveredSinkSet recoverSourceNetSinks")
        partition_source = function_body(edit_source, "private String partitionCoverageError")
        contract_partition_source = function_body(
            edit_source,
            "public static String partitionCoverageError",
        )

        self.assertIn('certificate.put("original_sinks", originalSinks)', certificate_source)
        self.assertIn('certificate.put("sink_partition", sinkPartition)', certificate_source)
        self.assertIn("changes.originalSinks()", apply_source)
        self.assertIn("changes.sinkPartition()", apply_source)
        self.assertNotIn("plan.originalSinks()", certificate_source)
        self.assertNotIn("plan.sinkPartition", certificate_source)
        self.assertIn("sourceNet.getSinkPins()", recover_sinks_source)
        self.assertIn("recoverLogicalSinkPinsAtSite", recover_sinks_source)
        self.assertIn("ReplicationContracts.partitionCoverageError", partition_source)
        self.assertIn("plan original sink evidence must match", contract_partition_source)
        self.assertIn("pre-mutation source-net sink set", contract_partition_source)
        self.assertIn("connectedNetNameStrict", evidence_source)
        self.assertIn("recoveredOriginalSinks.logicalPins", evidence_source)
        self.assertIn("post-mutation sink evidence", evidence_source)
        self.assertIn("preservedBoundaryPins", change_source)
        self.assertIn("replication_certificate_evidence_incomplete", edit_source)
        self.assertIn("replica boundary pin is not proven", evidence_source)

    def test_equivalent_driver_proof_requires_exact_lut_type_and_full_input_set(self) -> None:
        edit_source = java_worker_sources()

        proof_source = function_body(
            edit_source,
            "private static Map<String, Object> equivalentStructuralProof",
        )
        helper_source = function_body(
            edit_source,
            "private static Map<String, String> connectedLutInputNetByPin",
        )
        apply_source = function_body(
            edit_source,
            "private static ReplicationChangeSet applyEquivalentDriverRewire",
        )
        rewire_helper_source = function_body(
            edit_source,
            "public static EquivalentDriverMutationResult applyEquivalentDriverRewireToDesign",
        )

        self.assertIn("isSupportedLutCell(sourceCell)", proof_source)
        self.assertIn("isSupportedLutCell(alternativeCell)", proof_source)
        self.assertIn("!sourceCell.getType().equals(alternativeCell.getType())", proof_source)
        self.assertIn("sourceInit.equals(alternativeInit)", proof_source)
        self.assertIn("connectedLutInputNetByPin(design, sourceCell)", proof_source)
        self.assertIn("connectedLutInputNetByPin(", helper_source)
        self.assertIn("connectedLutInputPins(design, cell)", helper_source)
        self.assertIn("alternativeInputNetByPin", proof_source)
        self.assertIn("!inputNetByPin.equals(alternativeInputNetByPin)", proof_source)
        self.assertIn('semantic.put("primitive_type", sourceCell.getType())', proof_source)
        self.assertIn('semantic.put("init", sourceInit)', proof_source)
        self.assertIn('semantic.put("input_net_by_pin", inputNetByPin)', proof_source)
        self.assertIn("applyEquivalentDriverRewireToDesign", apply_source)
        self.assertIn("design.getCell(planData.sourceCellName)", rewire_helper_source)
        self.assertIn("design.getNet(planData.sourceNetName)", rewire_helper_source)
        self.assertLess(
            rewire_helper_source.index("equivalentStructuralProof"),
            rewire_helper_source.index("sinkGroupMover.move"),
        )
        self.assertIn("EquivalentDriverPlanData", edit_source)
        self.assertIn("EquivalentDriverMutationResult", edit_source)
        self.assertIn("sourceFanoutBefore", edit_source)
        self.assertIn("alternativeFanoutAfter", edit_source)
        self.assertIn("duplicateOrLostOriginalSink", edit_source)
        self.assertIn("public static EquivalentDriverIndex buildEquivalentDriverIndex", edit_source)
        self.assertIn("candidatesByStructuralKey", edit_source)
        self.assertIn("structuralKey(design, cell, effectiveLogicalNetIndex)", edit_source)
        self.assertIn("EquivalentDriverScore scoreCandidate", edit_source)
        self.assertIn("source_fanout_reduction", edit_source)
        self.assertIn("source_route_span_reduction", edit_source)
        self.assertIn("alternative_driver_distance_benefit", edit_source)
        self.assertIn("alternative_net_fanout_growth_penalty", edit_source)

    def test_ecotools_precondition_guard_runs_before_seam5_mutation(self) -> None:
        edit_source = java_worker_sources()
        cluster_source = java_source("edit", "ClusteredReplicationService.java")

        apply_source = function_body(edit_source, "public String clusteredReplicationApply")
        lut_source = function_body(
            edit_source,
            "private static ReplicationChangeSet applyLutCellReplication",
        )
        equivalent_source = function_body(
            edit_source,
            "private static ReplicationChangeSet applyEquivalentDriverRewire",
        )
        equivalent_helper_source = function_body(
            edit_source,
            "public static EquivalentDriverMutationResult applyEquivalentDriverRewireToDesign",
        )
        short_cone_source = function_body(
            edit_source,
            "private static ReplicationChangeSet applyShortConeReplication",
        )
        move_source = function_body(edit_source, "private static void moveSinkGroupToNet")
        unchecked_move_source = function_body(
            edit_source,
            "private static void moveSinkGroupToNetUnchecked",
        )
        cache_source = class_body(edit_source, "private static final class EcotoolsPreconditionCache")
        precondition_source = function_body(
            edit_source,
            "private static String ecotoolsTopologyEditPrecondition",
        )

        self.assertIn("ecotools_topology_precondition_failed", edit_source)
        self.assertIn("usesEcotoolsTopologyEdit", apply_source)
        self.assertIn("EcotoolsPreconditionCache ecotoolsPreconditionCache", apply_source)
        self.assertIn("ecotoolsPreconditionCache.precondition(design)", apply_source)
        self.assertLess(
            apply_source.index("ecotoolsPreconditionCache.precondition(design)"),
            apply_source.index("Set<String> beforeCells"),
        )
        self.assertIn("private static final class EcotoolsPreconditionCache", edit_source)
        self.assertIn("apply_scoped_loaded_design_identity_v1", cache_source)
        self.assertIn("if (computed && !invalidatedAfterMutation)", cache_source)
        self.assertIn("hits++", cache_source)
        self.assertIn("misses++", cache_source)
        self.assertIn("scanNanos", cache_source)
        self.assertIn("invalidateAfterMutation", cache_source)
        self.assertIn("ecotools_precondition_cache_policy", cache_source)
        self.assertIn("ecotools_precondition_cache_hits", cache_source)
        self.assertIn("ecotools_precondition_cache_misses", cache_source)
        self.assertIn("ecotools_precondition_scan_ms", cache_source)
        self.assertIn("ecotools_precondition_cached_result", cache_source)
        self.assertIn("ecotools_precondition_invalidated_after_mutation", cache_source)
        self.assertIn("ecotools_precondition_cache", apply_source)
        self.assertIn("ecotoolsPreconditionCache.invalidateAfterMutation()", apply_source)
        self.assertLess(
            lut_source.index("if (ecotoolsPrecondition != null)"),
            lut_source.index("design.createAndPlaceCell"),
        )
        self.assertIn("ecotoolsPreconditionCache.precondition(design),", cluster_source)
        self.assertIn("EcotoolsPreconditionCache ecotoolsPreconditionCache", cluster_source)
        self.assertIn("ecotoolsPreconditionCache.precondition(design)", edit_source)
        self.assertIn("moveSinkGroupToNet(\n                moveDesign", edit_source)
        self.assertLess(
            lut_source.index("if (ecotoolsPrecondition != null)"),
            lut_source.index("connectLutBoundaryPin"),
        )
        self.assertLess(
            equivalent_helper_source.index("if (planData.ecotoolsPrecondition != null)"),
            equivalent_helper_source.index("sinkGroupMover.move"),
        )
        self.assertIn("applyEquivalentDriverRewireToDesign", equivalent_source)
        self.assertLess(
            short_cone_source.index("if (ecotoolsPrecondition != null)"),
            short_cone_source.index("design.createAndPlaceCell"),
        )
        self.assertLess(
            short_cone_source.index("if (ecotoolsPrecondition != null)"),
            short_cone_source.index("ECOTools.connectNet"),
        )
        self.assertLess(
            move_source.index("ecotoolsTopologyEditPrecondition(design)"),
            move_source.index("moveSinkGroupToNetUnchecked"),
        )
        self.assertIn("ECOTools.disconnectNetPath", unchecked_move_source)
        self.assertIn("getCellInsts()", precondition_source)
        self.assertIn("getCellType()", precondition_source)
        self.assertIn("getNonHierInstantiationCount()", precondition_source)
        self.assertIn("isLeafCellOrBlackBox()", edit_source)
        self.assertIn("isHDIPrimitivesLibrary()", edit_source)

    def test_lut_clone_certificate_records_actual_copied_pin_mapping(self) -> None:
        edit_source = java_worker_sources()

        lut_source = function_body(
            edit_source,
            "private static ReplicationChangeSet applyLutCellReplication",
        )
        mapping_source = function_body(
            edit_source,
            "private static Map<String, String> logicalPinMapping",
        )
        proof_source = function_body(edit_source, "private static Map<String, Object> lutCellCloneProof")

        self.assertIn("sourceCell.getPinMappingsP2L()", lut_source)
        self.assertIn("logicalPinMapping(sourceCell)", lut_source)
        self.assertNotIn("pin.pinName, pin.pinName", mapping_source)
        self.assertIn("sourceCell.getPinMappingsP2L()", mapping_source)
        self.assertIn("replicaCell.addPinMapping(entry.getKey(), entry.getValue())", lut_source)
        self.assertIn("logicalPinMapping(replicaCell)", lut_source)
        self.assertIn(
            "logicalPinMappingPreservesSource(logicalPinMapping, copiedReplicaMapping)",
            lut_source,
        )
        self.assertIn("sourceLogicalPin.equals(replicaMapping.get(sourcePhysicalPin))", edit_source)
        self.assertIn("replica_logical_pin_mapping", proof_source)

    def test_lut_clone_apply_emits_rich_post_apply_topology_proof(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        lut_source = java_source("edit", "lut", "LutCellReplication.java")
        contracts_source = java_source("edit", "ReplicationContracts.java")

        self.assertIn("for (int index = 0; index < selectedReplicaCount; index++)", lut_source)
        self.assertIn("uniqueCellName(design", lut_source)
        self.assertIn("uniqueNetName(design", lut_source)
        self.assertIn("sourceOutputPinName(driverPin", lut_source)
        self.assertIn("sourceOutputNet = connectedNetNameStrict", lut_source)
        self.assertIn("postMutationEvidenceForDrivers", lut_source)
        self.assertIn("plannedSinkPartitionMismatch", lut_source)
        self.assertIn("post_apply_boundary_net_mismatch", lut_source)
        self.assertIn("connectLutBoundaryPin", lut_source)
        self.assertIn("connectLutOutputPin", lut_source)
        self.assertIn("post_apply_sink_partition_mismatch", lut_source)
        self.assertIn("post_apply_lut_sink_site_route_failed", lut_source)
        self.assertIn("post_apply_lut_sink_site_route_failed", contracts_source)
        for proof_key in (
            '"source_lut"',
            '"connected_input_pins"',
            '"boundary_input_net_evidence"',
            '"planned_replicas"',
            '"actual_replicas"',
            '"output_sink_reassignment"',
            '"grouped_sink_proofs"',
            '"changed_objects"',
            '"topology_score_components"',
            '"replica_placements"',
        ):
            self.assertIn(proof_key, lut_source)
        self.assertIn("boundaryInputNetEvidence(", lut_source)
        self.assertIn("actualReplicaProof(", lut_source)
        self.assertIn("scalarScoreComponents(plannerScoreComponents)", lut_source)
        self.assertIn("plan.plannerScoreComponents", cluster_source)

    def test_lut_replication_emits_pre_apply_source_and_boundary_evidence(self) -> None:
        planner_source = java_source("edit", "ClusteredReplicationService.java")
        classifier_source = java_source("edit", "lut", "LutSourceClassifier.java")
        boundary_source = java_source("edit", "lut", "LutBoundaryPlanner.java")
        certificate_validator = (
            REPO_ROOT / "src" / "fpl26_agent" / "validation" / "recipe_certificates.py"
        ).read_text(encoding="utf-8")

        for classification in (
            "data_lut_driver",
            "control_lut_driver",
            "valid_ready_protocol_lut_driver",
            "state_or_fsm_lut_driver",
            "reset_or_clock_like_lut_driver",
            "unknown_control_risk",
            "unsupported_lut_source",
        ):
            self.assertIn(classification, classifier_source)
        for reason in (
            "pre_apply_lut_state_or_fsm_source",
            "pre_apply_lut_valid_protocol_source",
            "pre_apply_lut_control_source",
            "pre_apply_lut_reset_or_clock_like_source",
            "pre_apply_lut_unknown_control_risk",
        ):
            self.assertIn(reason, classifier_source)
        self.assertIn("ff_data_sink_count", classifier_source)
        self.assertIn("ff_control_sink_count", classifier_source)
        self.assertIn("source_net_control_like", classifier_source)
        self.assertIn("source_net_fixed_route", classifier_source)
        self.assertIn("lutSourceClassEvidence(sourceNet, sourceCell, null)", planner_source)
        self.assertIn("lutSourceClassEvidence(sourceNet, sourceCell, recovered)", planner_source)
        self.assertIn("lutBoundaryEvidence(", planner_source)
        self.assertIn("SinkPartitionPlan.candidatePartitions", planner_source)
        self.assertIn("findLutPlacementTargetAlternatives", planner_source)
        self.assertIn('"shared_sink_partitioning_v1"', planner_source)
        self.assertIn('"sink_cluster_lut_placement_v1"', planner_source)
        self.assertIn('"lut_sink_partition_strategy"', planner_source)
        self.assertIn('"lut_placement_strategy"', planner_source)
        self.assertIn("boundaryEvidenceByReplica.add(lutBoundaryEvidence(", planner_source)
        self.assertIn("target,\n                                        connectedLutInputPinNames", planner_source)
        self.assertIn('"lut_pre_apply_admission"', planner_source)
        self.assertIn('"rich_lut_certificate_required"', planner_source)
        self.assertIn("connectedLutInputPinNames", boundary_source)
        self.assertIn("boundaryNetEvidence", boundary_source)
        self.assertIn('"boundary_input_net_evidence"', boundary_source)
        self.assertIn('"site_local_or_unrouted"', boundary_source)
        self.assertIn('"safe_vivado_repair"', boundary_source)
        self.assertIn('"classification"', boundary_source)
        self.assertIn("_validate_lut_cell_clone_proof", certificate_validator)
        self.assertIn("boundary_input_net_evidence", certificate_validator)

    def test_lut_boundary_precheck_rejects_target_independent_inputs_before_placement(self) -> None:
        planner_source = function_body(
            java_source("edit", "ClusteredReplicationService.java"),
            "private static String planClusteredReplicationCandidate",
        )
        boundary_source = java_source("edit", "lut", "LutBoundaryPlanner.java")
        precheck_source = function_body(
            boundary_source,
            "public static LutBoundaryPrecheck lutBoundaryPrecheck",
        )
        precheck_input_source = function_body(
            boundary_source,
            "private static Map<String, Object> boundaryInputPrecheckEvidence",
        )
        rejection_source = function_body(
            boundary_source,
            "private static String precheckRejectionReason",
        )
        decision_source = function_body(
            boundary_source,
            "private static String precheckDecision",
        )
        rich_boundary_source = function_body(
            boundary_source,
            "private static Map<String, Object> boundaryInputEvidence",
        )

        self.assertIn("lutBoundaryPrecheck(design, sourceCell)", planner_source)
        precheck_index = planner_source.index("lutBoundaryPrecheck(design, sourceCell)")
        self.assertLess(
            precheck_index,
            planner_source.index("SinkPartitionPlan.candidatePartitions", precheck_index),
        )
        precheck_reject_block = planner_source[
            planner_source.index("if (!lutBoundaryPrecheck.accepted())") :
            planner_source.index("int lutReplicaLimit = Math.min")
        ]
        self.assertIn("diagnostics.reject(", precheck_reject_block)
        self.assertIn("lutBoundaryPrecheck.rejectionReason()", precheck_reject_block)
        self.assertIn("connectedLutInputPinNames(design, sourceCell)", precheck_source)
        self.assertIn('"target_independent_lut_boundary_precheck"', boundary_source)
        self.assertNotIn("SinkPartitionPlan.candidatePartitions", precheck_reject_block)
        self.assertNotIn("LutPlacementTargetIndex.forSource", precheck_reject_block)
        self.assertNotIn("findLutPlacementTargetAlternatives", precheck_reject_block)
        self.assertNotIn("scoreLutReplicationCandidate", precheck_reject_block)

        for reason in (
            '"lut_input_boundary_control_like"',
            '"lut_input_boundary_unresolved"',
            '"lut_input_boundary_unsafe_for_repair"',
        ):
            self.assertIn(reason, rejection_source)
        self.assertLess(
            rejection_source.index("controlLikeCount > 0"),
            rejection_source.index("unresolvedCount > 0"),
        )
        self.assertIn("fixedInputCount > 0 || unsafeRepairCount > 0", rejection_source)
        self.assertIn('"lut_boundary_precheck_reject_fixed_route_input"', decision_source)
        self.assertIn('"fixed_input_count"', boundary_source)
        self.assertIn('"safe_vivado_repair"', precheck_input_source)
        self.assertIn('"unresolved"', precheck_input_source)
        self.assertIn('"is_control_like"', precheck_input_source)
        self.assertIn('"is_fixed"', precheck_input_source)

        for target_dependent_field in (
            '"distance_to_target"',
            '"route_cost"',
            '"target_site"',
            '"target_bel"',
        ):
            self.assertNotIn(target_dependent_field, precheck_input_source)
            self.assertIn(target_dependent_field, rich_boundary_source)
        self.assertNotIn("boundaryNetEvidence(", precheck_input_source)
        self.assertIn("boundaryNetEvidence(", rich_boundary_source)

    def test_lut_source_fact_cache_reuses_source_facts_per_planning_pass(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )
        cache_source = class_body(cluster_source, "private static final class LutSourceFactCache")
        facts_source = class_body(cluster_source, "private static final class LutSourceFacts")
        sink_cache_source = class_body(cluster_source, "private static final class SinkRecoveryCache")
        lut_summary_source = function_body(
            cluster_source,
            "private Map<String, Object> lutSearchSummary",
        )
        boundary_source = java_source("edit", "lut", "LutBoundaryPlanner.java")

        self.assertIn("LutSourceFactCache lutSourceFactCache = new LutSourceFactCache()", planner_source)
        self.assertIn("SinkRecoveryCache sinkRecoveryCache = new SinkRecoveryCache()", planner_source)
        self.assertLess(
            planner_source.index("LutSourceFactCache lutSourceFactCache = new LutSourceFactCache()"),
            planner_source.index("for (PlanningRoot planningRoot : planningRootSelection.selectedRoots())"),
        )
        self.assertIn("lutSourceFactCache.factsFor(", planner_source)
        self.assertIn("factsByKey.get(key)", cache_source)
        self.assertIn("recordLutSourceFactCacheHit", cache_source)
        self.assertIn("recordLutSourceFactCacheMiss", cache_source)
        self.assertIn("sourceCellName + \"|\" + sourceNetName + \"|\" + safeString(sourceDriverPin)", facts_source)
        self.assertIn("sourceNet == null ? \"\" : safeString(sourceNet.getName())", facts_source)

        self.assertIn("private List<String> connectedInputPinNames", facts_source)
        self.assertIn("private LutSourceClassEvidence nameOnlySourceClass", facts_source)
        self.assertIn("private RecoveredSinkSet recoveredSinks", facts_source)
        self.assertIn("private LutSourceClassEvidence recoveredSourceClass", facts_source)
        self.assertIn("private LutBoundaryPrecheck boundaryPrecheck", facts_source)
        self.assertIn("sinkRecoveryCache.recoveredSinks(", facts_source)
        self.assertIn("recoverSourceNetSinks(", sink_cache_source)
        self.assertIn("diagnostics.recordSinkRecovery(sinkRecoveryStarted)", sink_cache_source)
        self.assertIn("lutSourceFacts.recoveredSinks(", planner_source)
        self.assertIn("sinkRecoveryCache.recoveredSinks(", planner_source)
        self.assertIn("lutSourceFacts.nameOnlySourceClass(sourceNet, sourceCell)", planner_source)
        self.assertIn("lutSourceFacts.recoveredSourceClass(sourceNet, sourceCell, recovered)", planner_source)
        self.assertIn("lutSourceFacts.boundaryPrecheck(design, sourceCell)", planner_source)
        self.assertIn("lutSourceFacts.connectedInputPinNames(design, sourceCell)", planner_source)

        self.assertIn("lutBoundaryPrecheck(\n                    design,\n                    sourceCell,\n                    connectedInputPinNames", facts_source)
        self.assertIn("lutBoundaryEvidence(\n                                        design,\n                                        sourceCell,\n                                        target,\n                                        connectedLutInputPinNames", planner_source)
        self.assertIn("public static LutBoundaryPrecheck lutBoundaryPrecheck(", boundary_source)
        self.assertIn("public static Map<String, Object> lutBoundaryEvidence(", boundary_source)

        self.assertIn("if (recovered.evidenceError != null || recovered.logicalPins.size() < 2)", planner_source)
        self.assertIn('"unrecoverable_source_net_sinks"', planner_source)
        self.assertIn('"sink_recovery_error"', facts_source)

        for field in (
            '"lut_source_fact_cache_hits"',
            '"lut_source_fact_cache_misses"',
            '"lut_source_fact_cache_size"',
            '"lut_source_fact_cache_evidence"',
        ):
            self.assertIn(field, lut_summary_source)
        self.assertNotIn("private final LutSourceFactCache", cluster_source)

    def test_short_cone_planning_pass_caches_sink_recovery_and_discovery(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )
        sink_cache_source = class_body(cluster_source, "private static final class SinkRecoveryCache")
        cone_cache_source = class_body(
            cluster_source,
            "private static final class ShortConeDiscoveryCache",
        )
        diagnostics_source = class_body(cluster_source, "private static final class PlannerDiagnostics")
        short_summary_source = function_body(
            cluster_source,
            "private static Map<String, Object> shortConeSearchSummary",
        )
        runtime_source = function_body(cluster_source, "private Map<String, Object> runtimeCounters")

        for declaration in (
            "SinkRecoveryCache sinkRecoveryCache = new SinkRecoveryCache()",
            "ShortConeDiscoveryCache shortConeDiscoveryCache = new ShortConeDiscoveryCache()",
        ):
            self.assertIn(declaration, planner_source)
            self.assertLess(
                planner_source.index(declaration),
                planner_source.index("for (PlanningRoot planningRoot : planningRootSelection.selectedRoots())"),
            )

        self.assertIn("private final Map<String, RecoveredSinkSet> recoveredSinksByKey", sink_cache_source)
        self.assertIn("sourceCellName + \"|\" + sourceNetName", sink_cache_source)
        self.assertIn("recordSinkRecoveryCacheHit", sink_cache_source)
        self.assertIn("recordSinkRecoveryCacheMiss", sink_cache_source)
        self.assertIn("copyRecoveredSinkSet(cached)", sink_cache_source)
        self.assertIn("RecoveredSinkSet.ok(", sink_cache_source)
        self.assertIn("RecoveredSinkSet.error(", sink_cache_source)
        self.assertIn("sinkRecoveryCache.recoveredSinks(", planner_source)

        self.assertIn("private final Map<String, ShortConeModel> conesByKey", cone_cache_source)
        self.assertIn("sourceCellName\n                + \"|\"\n                + sourceNetName", cone_cache_source)
        self.assertIn("Math.max(0, maxConeCells)", cone_cache_source)
        self.assertIn("Math.max(0, maxConeDepth)", cone_cache_source)
        self.assertIn("recordShortConeDiscoveryCacheHit", cone_cache_source)
        self.assertIn("recordShortConeDiscoveryCacheMiss", cone_cache_source)
        self.assertIn("copyShortConeModel(cached)", cone_cache_source)
        self.assertIn("new ShortConeModel(", cone_cache_source)
        self.assertIn("ShortConeModel.error(", cone_cache_source)
        self.assertIn("shortConeDiscoveryCache.discoverShortCone(", planner_source)
        self.assertNotIn("ShortConeReplication.discoverShortCone(", planner_source)

        for field in (
            "sinkRecoveryCacheHits",
            "sinkRecoveryCacheMisses",
            "shortConeDiscoveryCacheHits",
            "shortConeDiscoveryCacheMisses",
            "shortConeDiscoveryCacheKeyCount",
            "shortConeDiscoveryCalls",
            "shortConeUniqueDiscoveryKeys",
            "shortConeDiscoveryRejectsByDepth",
            "shortConeDiscoveryRejectsByCellCap",
            "shortConePreConeRejects",
            "shortConePreConeRejectionReason",
            "shortConePreConeClassification",
            "shortConePreConeEvidence",
            "shortConePlacementSearchCalls",
            "shortConeBoundaryEvidenceCalls",
            "recordSinkRecoveryCacheHit",
            "recordSinkRecoveryCacheMiss",
            "recordShortConeDiscoveryCacheHit",
            "recordShortConeDiscoveryCacheMiss",
            "recordShortConeDiscovery",
            "recordShortConePreConeRejected",
            "recordShortConePlacementSearch",
            "recordShortConeBoundaryEvidence",
        ):
            self.assertIn(field, diagnostics_source)

        for counter in (
            '"sink_recovery_calls"',
            '"sink_recovery_ms"',
            '"short_cone_discovery_calls"',
            '"short_cone_unique_discovery_keys"',
            '"sink_recovery_cache_hits"',
            '"sink_recovery_cache_misses"',
            '"short_cone_discovery_cache_hits"',
            '"short_cone_discovery_cache_misses"',
            '"short_cone_discovery_cache_key_count"',
            '"short_cone_discovery_ms"',
            '"short_cone_source_classification_ms"',
            '"short_cone_discovery_rejects_by_depth"',
            '"short_cone_discovery_rejects_by_cell_cap"',
            '"short_cone_pre_cone_rejects"',
            '"short_cone_placement_search_calls"',
            '"short_cone_placement_search_ms"',
            '"short_cone_boundary_evidence_calls"',
            '"short_cone_boundary_evidence_ms"',
        ):
            self.assertIn(counter, short_summary_source)
            self.assertIn(counter, runtime_source)

        for summary_field in (
            '"short_cone_pre_cone_rejection_reason"',
            '"short_cone_pre_cone_classification"',
            '"short_cone_pre_cone_evidence"',
        ):
            self.assertIn(summary_field, short_summary_source)
            self.assertNotIn(summary_field, runtime_source)

        discovery_reject_block = planner_source[
            planner_source.index("if (cone.evidenceError == null)") :
            planner_source.index("shortConeSourceClass.isStructuralHardReject()")
        ]
        self.assertIn('"short_cone_discovery_failed"', discovery_reject_block)
        self.assertIn("cone.evidenceError", discovery_reject_block)
        self.assertIn('"short_cone_discovery_error"', discovery_reject_block)
        self.assertIn('"short_cone_source_control_like"', planner_source)
        self.assertIn("ShortConeBoundaryPlanner.shortConeBoundaryEvidence", planner_source)
        self.assertIn("scoreShortConeReplicationCandidate", planner_source)
        self.assertNotIn("cache", function_body(cluster_source, "private String finalPlanningRejectionReason"))
        self.assertNotIn("private final SinkRecoveryCache", cluster_source)
        self.assertNotIn("private final ShortConeDiscoveryCache", cluster_source)

    def test_short_cone_runtime_instrumentation_wraps_existing_hot_paths(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )
        cone_cache_source = class_body(
            cluster_source,
            "private static final class ShortConeDiscoveryCache",
        )
        diagnostics_source = class_body(
            cluster_source,
            "private static final class PlannerDiagnostics",
        )
        short_summary_source = function_body(
            cluster_source,
            "private static Map<String, Object> shortConeSearchSummary",
        )

        self.assertLess(
            cone_cache_source.index("long discoveryStarted = System.nanoTime()"),
            cone_cache_source.index("ShortConeReplication.discoverShortCone("),
        )
        self.assertLess(
            cone_cache_source.index("ShortConeReplication.discoverShortCone("),
            cone_cache_source.index("diagnostics.recordShortConeDiscovery(discoveryStarted)"),
        )
        self.assertLess(
            planner_source.index("long shortConeSourceClassificationStarted = System.nanoTime()"),
            planner_source.index("ShortConeSourceClassifier.shortConeSourceClassEvidence("),
        )
        full_classifier_block = planner_source[
            planner_source.index("long shortConeSourceClassificationStarted = System.nanoTime()") :
            planner_source.index("if (cone.evidenceError == null)")
        ]
        self.assertLess(
            full_classifier_block.index("ShortConeSourceClassifier.shortConeSourceClassEvidence("),
            full_classifier_block.index("diagnostics.recordShortConeSourceClassification("),
        )
        self.assertLess(
            planner_source.index("long shortConePlacementSearchStarted = System.nanoTime()"),
            planner_source.index("findConePlacementTargetAlternativesNearSinkCluster("),
        )
        self.assertLess(
            planner_source.index("findConePlacementTargetAlternativesNearSinkCluster("),
            planner_source.index("diagnostics.recordShortConePlacementSearch("),
        )
        self.assertLess(
            planner_source.index("long shortConeBoundaryEvidenceStarted = System.nanoTime()"),
            planner_source.index("ShortConeBoundaryPlanner.shortConeBoundaryEvidence("),
        )
        self.assertLess(
            planner_source.index("ShortConeBoundaryPlanner.shortConeBoundaryEvidence("),
            planner_source.index("diagnostics.recordShortConeBoundaryEvidence("),
        )

        self.assertIn("recordShortConeDiscoveryRejected(cone)", planner_source)
        self.assertIn('"max_cone_depth_exceeded"', diagnostics_source)
        self.assertIn('"max_cone_cells_exceeded"', diagnostics_source)
        self.assertIn("shortConeDiscoveryRejectionReason(cone)", diagnostics_source)
        for field in (
            '"short_cone_discovery_calls"',
            '"short_cone_unique_discovery_keys"',
            '"short_cone_discovery_rejects_by_depth"',
            '"short_cone_discovery_rejects_by_cell_cap"',
            '"short_cone_pre_cone_rejects"',
            '"short_cone_pre_cone_rejection_reason"',
            '"short_cone_pre_cone_classification"',
            '"short_cone_placement_search_calls"',
            '"short_cone_boundary_evidence_calls"',
        ):
            self.assertIn(field, short_summary_source)
        self.assertIn("putShortConeIndexedPlacementSummaryFields(summary)", short_summary_source)

    def test_short_cone_cone_cell_placement_uses_lut_index(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        planner_source = java_source("edit", "ClusteredReplicationService.java")
        cone_lookup_source = function_body(
            placement_source,
            "private static List<PlacementTarget> conePlacementTargetsNearCentroid",
        )
        alternatives_source = function_body(
            placement_source,
            "public static List<List<PlacementTarget>> findConePlacementTargetAlternativesNearSinkCluster",
        )
        stats_source = class_body(
            placement_source,
            "public static final class ShortConeIndexedPlacementStats",
        )

        self.assertIn("beginShortConeIndexedPlacementStats", placement_source)
        self.assertIn("endShortConeIndexedPlacementStats", placement_source)
        self.assertIn("currentShortConeIndexedPlacementSummary", placement_source)
        self.assertIn("beginShortConeIndexedPlacementStats", planner_source)
        self.assertIn("endShortConeIndexedPlacementStats", planner_source)
        self.assertIn("currentShortConeIndexedPlacementSummary", planner_source)
        self.assertIn("LutPlacementTargetIndex.forSourceRegion(", cone_lookup_source)
        self.assertIn('"short_cone_replication_v1"', cone_lookup_source)
        self.assertIn("placementIndex.nearestTargets", cone_lookup_source)
        self.assertIn(
            "withBelLocalPlacementQuality(design, coneCell, target, onlyUseEmptySites)",
            cone_lookup_source,
        )
        self.assertIn("recordFallbackSearchUsed", cone_lookup_source)
        self.assertLess(
            cone_lookup_source.index("LutPlacementTargetIndex.forSourceRegion("),
            cone_lookup_source.index("placementIndex.nearestTargets"),
        )
        self.assertLess(
            cone_lookup_source.index("placementIndex.nearestTargets"),
            cone_lookup_source.index("findEmptyLutCompatiblePlacementTarget"),
        )
        self.assertLess(
            cone_lookup_source.index("else if (centroid != null && centroid.hasValue())"),
            cone_lookup_source.index("findCompatibleLutPlacementTargetsNearCentroid("),
        )
        self.assertIn("recordSearch(", alternatives_source)
        self.assertIn("currentPlacementTargetsRejectedCount()", alternatives_source)
        for needle in (
            '"short_cone_indexed_placement_enabled"',
            '"short_cone_cone_cell_placement_index_hits"',
            '"short_cone_cone_cell_placement_index_misses"',
            '"short_cone_cone_cell_placement_search_ms"',
            '"short_cone_cone_cell_placement_targets_rejected"',
            '"short_cone_cone_cell_fallback_search_used"',
        ):
            self.assertIn(needle, placement_source)
        self.assertIn("placementIndex.placementIndexCacheHit()", stats_source)

    def test_lut_replication_uses_shared_partitioning_and_cluster_placement(self) -> None:
        planner_source = java_source("edit", "ClusteredReplicationService.java")
        partition_source = java_source("edit", "SinkPartitioning.java")
        ff_wrapper_source = java_source("edit", "ff", "FfSinkPartitioner.java")
        placement_source = java_source("edit", "PlacementSearch.java")

        self.assertIn("public final class SinkPartitioning", partition_source)
        self.assertIn("public static final class SinkPartitionPlan", partition_source)
        self.assertIn("candidatePartitions(", partition_source)
        self.assertIn("SinkPartitionPlan.candidatePartitions", ff_wrapper_source)
        self.assertIn("SinkPartitionPlan.candidatePartitions", planner_source)
        self.assertIn("findLutPlacementTargetAlternatives", placement_source)
        self.assertIn("findLutPlacementTargetsNearSinkCluster", placement_source)
        self.assertIn("dominantClockRegion(sinkPins", placement_source)
        self.assertIn("centroidPoint(sinkPins", placement_source)
        self.assertIn("findCompatiblePlacementTargetsByRegion", placement_source)
        self.assertIn("chooseUnusedPlacementTarget", placement_source)
        self.assertIn("usedPlacements.add(chosen.placementKey())", placement_source)
        self.assertIn("actionParams.onlyUseEmptySites", planner_source)
        self.assertIn("targets.stream().map(PlacementTarget::toMap)", planner_source)

    def test_lut_placement_planning_uses_per_source_index(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        planner_source = function_body(
            java_worker_sources(),
            "private static String planClusteredReplicationCandidate",
        )
        index_source = class_body(placement_source, "public static final class LutPlacementTargetIndex")
        indexed_lookup_source = placement_source[
            placement_source.index("LutPlacementTargetIndex placementIndex") :
            placement_source.index(
                "public static List<List<PlacementTarget>> findLutPlacementTargetAlternatives",
                placement_source.index("LutPlacementTargetIndex placementIndex"),
            )
        ]
        indexed_alternatives_source = placement_source[
            placement_source.index("LutPlacementTargetIndex placementIndex,\n        int maxAlternatives") :
            placement_source.index(
                "public static List<List<PlacementTarget>> findConePlacementTargetAlternativesNearSinkCluster"
            )
        ]

        self.assertIn("public static final class LutPlacementTargetIndex", placement_source)
        self.assertIn("LutPlacementTargetIndex.forSource", planner_source)
        self.assertLess(
            planner_source.index("LutPlacementTargetIndex.forSource"),
            planner_source.index("for (SinkPartitionPlan lutPartition"),
        )
        self.assertIn("findLutPlacementTargetAlternatives", planner_source)
        self.assertIn("lutPlacementIndex", planner_source)
        self.assertIn("recordLutPlacementIndexBuild", planner_source)
        self.assertIn("recordLutPlacementAlternativeSearch", planner_source)
        self.assertIn("placementIndex.nearestTargets", indexed_lookup_source)
        self.assertNotIn("design.getDevice().getAllSites()", indexed_lookup_source)
        self.assertNotIn("design.getDevice().getAllSites()", indexed_alternatives_source)
        self.assertIn("for (Site candidateSite : design.getDevice().getAllSites())", index_source)
        self.assertIn("findCompatiblePlacementTargetsByRegion", placement_source)

    def test_lut_candidate_topology_budget_bounds_partition_alternatives(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )
        budget_source = function_body(
            cluster_source,
            "private static int lutPlacementAlternativesPerPartition",
        )
        lut_alternatives_source = placement_source[
            placement_source.index("LutPlacementTargetIndex placementIndex,\n        int maxAlternatives") :
            placement_source.index(
                "public static List<List<PlacementTarget>> findConePlacementTargetAlternativesNearSinkCluster"
            )
        ]
        ff_alternatives_source = placement_source[
            placement_source.index("public static List<List<PlacementTarget>> findFlipFlopPlacementTargetAlternatives") :
            placement_source.index("public static PlacementTarget findCompatiblePlacementTargetByRegion")
        ]

        self.assertIn(
            "int remainingLutCandidateTopologyBudget = Math.max(1, actionParams.maxCandidateObjects)",
            planner_source,
        )
        self.assertIn(
            "lutPlacementAlternativesPerPartition(\n"
            "                            actionParams,\n"
            "                            lutPartitions.size(),\n"
            "                            lutReplicaLimit",
            planner_source,
        )
        self.assertIn("Math.ceil(actionParams.maxCandidateObjects / (double) partitions)", budget_source)
        self.assertIn("Math.min(defaultAlternatives, budgetedAlternatives)", budget_source)
        self.assertIn("Math.min(\n                            maxLutAlternativesPerPartition,\n                            remainingLutCandidateTopologyBudget", planner_source)
        self.assertIn("maxLutAlternativesForPartition", planner_source)
        self.assertIn("remainingLutCandidateTopologyBudget--", planner_source)
        self.assertLess(
            planner_source.index("diagnostics.recordLutCandidateEvaluated()"),
            planner_source.index("remainingLutCandidateTopologyBudget--"),
        )
        self.assertLess(
            planner_source.index("remainingLutCandidateTopologyBudget--"),
            planner_source.index("LutCandidateScore score = scoreLutReplicationCandidate"),
        )
        self.assertIn(
            "for (int option = 0; option < maxAlternatives && alternatives.size() < maxAlternatives; option++)",
            lut_alternatives_source,
        )
        self.assertNotIn("alternatives.size() < maxAlternatives", ff_alternatives_source)

    def test_lut_budget_exhaustion_is_planner_evidence_not_rejection(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )
        budget_record_source = function_body(
            cluster_source,
            "private void recordLutCandidateTopologyBudgetCapped",
        )

        self.assertIn("recordLutCandidateTopologyBudgetCapped", planner_source)
        self.assertIn('"lut_candidate_topology_budget_exhausted"', planner_source)
        self.assertIn('"lut_candidate_topology_remaining_budget_capped"', planner_source)
        self.assertIn('"lut_placement_alternatives_per_partition_capped"', planner_source)
        self.assertIn('evidence.put("planner_evidence_kind", "budget_pruning")', budget_record_source)
        self.assertIn('evidence.put("planner_budget_reason", reason)', budget_record_source)
        self.assertIn("recordPlannerDecision(reason)", budget_record_source)
        self.assertNotIn("rejectedCounts.put", budget_record_source)
        self.assertNotIn("recordLutRejection", budget_record_source)
        self.assertNotIn("rejectedCandidateSummaries", budget_record_source)

    def test_planning_root_selector_groups_by_source_scope(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        key_source = class_body(cluster_source, "private static final class PlanningRootKey {")
        root_source = class_body(cluster_source, "private static final class PlanningRoot {")
        selection_source = class_body(cluster_source, "private static final class PlanningRootSelection {")
        selector_source = class_body(cluster_source, "private static final class PlanningRootSelector {")

        self.assertIn("private static final class PlanningRootKey", cluster_source)
        self.assertIn("private static final class PlanningRoot", cluster_source)
        self.assertIn("private static final class PlanningRootSelection", cluster_source)
        self.assertIn("private static final class PlanningRootSelector", cluster_source)
        self.assertIn("this.sourceCellName + \"|\" + this.netName + \"|\" + this.sourcePinName", key_source)
        self.assertNotIn("sinkPinName", key_source)
        self.assertIn("private final List<CriticalNetEvidence> evidenceList", root_source)
        self.assertIn("private final Set<String> criticalSinkPins", root_source)
        self.assertIn("private final Set<Integer> pathIndicesTouched", root_source)
        self.assertIn("orderedEvidenceForPlanning", root_source)
        self.assertIn("PLANNING_ROOT_MAX_EVIDENCE_PER_ROOT", root_source)
        self.assertIn("raw_branch_evidence_count", selection_source)
        self.assertIn("unique_planning_root_count", selection_source)
        self.assertIn("selected_planning_root_count", selection_source)
        self.assertIn("Map<String, List<CriticalNetEvidence>> evidenceByRoot", selector_source)
        self.assertIn("PlanningRootKey.of(evidence)", selector_source)
        self.assertIn("evidenceByRoot.values()", selector_source)

    def test_planning_root_selector_ranks_by_fmax_signals_deterministically(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        root_source = class_body(cluster_source, "private static final class PlanningRoot {")
        selector_source = class_body(cluster_source, "private static final class PlanningRootSelector {")
        compare_source = function_body(cluster_source, "private static int comparePlanningRoots")
        evidence_compare_source = function_body(cluster_source, "private static int compareRootEvidence")

        for field in (
            "touchesPathIndexOne",
            "touchesTrueWorstPath",
            "nearCriticalPathCount",
            "bestSlackNs",
            "bestSlackDeficitPs",
            "cheapScore",
            "selectionReason",
            "pruneReason",
            "rank",
        ):
            self.assertIn(field, root_source + selector_source)
        self.assertIn("root.markSelected(\"path_index_1\")", selector_source)
        self.assertIn("root.markSelected(\"true_worst_path\")", selector_source)
        self.assertIn("planningRootGenerationPolicy(actionParams)", selector_source)
        self.assertIn("PLANNING_ROOT_GENERATION_POLICY_VIVADO_PATH_1_ONLY", selector_source)
        self.assertIn("root.markPruned(\"planning_root_generation_policy_non_primary\")", selector_source)
        self.assertIn("root.markSelected(\"cheap_fmax_impact_rank\")", selector_source)
        self.assertIn("root.markPruned(\"planning_root_budget_pruned\")", selector_source)
        self.assertIn("100.0 / (1.0 + Math.max(0.0, bestSlackDeficitPs))", root_source)
        self.assertLess(
            compare_source.index("touchesPathIndexOne"),
            compare_source.index("touchesTrueWorstPath"),
        )
        self.assertLess(
            compare_source.index("touchesTrueWorstPath"),
            compare_source.index("cheapScore"),
        )
        self.assertLess(
            compare_source.index("cheapScore"),
            compare_source.index("bestSlackDeficitPs"),
        )
        self.assertIn("return left.key.stableKey().compareTo(right.key.stableKey())", compare_source)
        self.assertLess(
            evidence_compare_source.index("criticalPathIndex() == 1"),
            evidence_compare_source.index("criticalPathSlackDeficitPs() <= PLANNING_ROOT_TRUE_WORST_EPSILON_PS"),
        )
        self.assertLess(
            evidence_compare_source.index("criticalPathIndex()"),
            evidence_compare_source.index("sinkPinName"),
        )

    def test_planning_root_budget_is_planner_only_not_sandbox_cap(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        budget_source = function_body(cluster_source, "private static int planningRootBudget")
        selector_source = class_body(cluster_source, "private static final class PlanningRootSelector {")

        self.assertIn("Math.max(1, actionParams.maxCandidateObjects)", budget_source)
        self.assertIn("PLANNING_ROOT_CANDIDATE_OBJECT_MULTIPLIER", budget_source)
        self.assertIn("PLANNING_ROOT_MIN_BUDGET", budget_source)
        self.assertIn("Math.min(uniqueRootCount", budget_source)
        self.assertNotIn("clusteredSandboxGlobalCandidateCap", selector_source)

    def test_planning_root_selector_integrates_before_expensive_candidate_generation(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )

        self.assertIn("PlanningRootSelector.select", planner_source)
        self.assertIn("diagnostics.recordPlanningRootSelection(planningRootSelection)", planner_source)
        self.assertIn(
            "for (PlanningRoot planningRoot : planningRootSelection.selectedRoots())",
            planner_source,
        )
        self.assertIn(
            "for (CriticalNetEvidence rootEvidence : planningRoot.orderedEvidenceForPlanning())",
            planner_source,
        )
        self.assertIn("CriticalNetEvidence evidence = rootEvidence.withPlanningRoot(planningRoot)", planner_source)
        self.assertNotIn("for (CriticalNetEvidence evidence : criticalNetEvidence)", planner_source)
        self.assertIn("deduplicatedCriticalNetEvidence(", planner_source)
        self.assertLess(
            planner_source.index("PlanningRootSelector.select"),
            planner_source.index("for (PlanningRoot planningRoot"),
        )
        self.assertLess(
            planner_source.index("for (PlanningRoot planningRoot"),
            planner_source.index("Net sourceNet = design.getNet"),
        )

    def test_planning_root_selection_evidence_reaches_summaries_and_candidates(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        ff_interface_source = class_body(
            java_source("edit", "ff", "FfDriverFanoutReplication.java"),
            "public interface CriticalNetEvidenceView",
        )
        ff_driver_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        critical_evidence_source = class_body(cluster_source, "private static final class CriticalNetEvidence")
        diagnostics_source = class_body(cluster_source, "private static final class PlannerDiagnostics")
        fallback_source = function_body(cluster_source, "private static void putCriticalPathFallbackEvidence")
        planning_evidence_source = function_body(cluster_source, "private static void putPlanningRootEvidence")
        summary_source = function_body(cluster_source, "private Map<String, Object> ffSearchSummary")
        lut_summary_source = function_body(cluster_source, "private Map<String, Object> lutSearchSummary")
        short_summary_source = function_body(
            cluster_source,
            "private static Map<String, Object> shortConeSearchSummary",
        )
        runtime_source = function_body(cluster_source, "private Map<String, Object> runtimeCounters")
        candidate_summary_source = function_body(
            cluster_source,
            "private static Map<String, Object> candidateSummary",
        )
        attach_source = function_body(
            cluster_source,
            "private static void attachPlanningRootSelectionSummary",
        )

        self.assertIn("default Map<String, Object> planningRootEvidence()", ff_interface_source)
        self.assertIn("putPlanningRootEvidence(assessment.components, evidence)", ff_driver_source)
        self.assertIn("private final Map<String, Object> planningRootEvidence", critical_evidence_source)
        self.assertIn("withPlanningRoot(PlanningRoot root)", critical_evidence_source)
        self.assertIn("root.candidateEvidenceMap()", critical_evidence_source)
        self.assertIn("recordPlanningRootSelection", diagnostics_source)
        self.assertIn("planningRootSelectionSummary", diagnostics_source)
        self.assertIn("putPlanningRootSummaryFields", diagnostics_source)
        self.assertIn('"planning_root_generation_policy"', cluster_source)
        self.assertIn('"generation_policy_skipped_root_count"', cluster_source)
        for field in (
            '"planning_root_selection"',
            '"planning_root_key"',
            '"planning_root_rank"',
            '"planning_root_cheap_score"',
            '"planning_root_selection_reason"',
        ):
            self.assertIn(field, envelope_source + cluster_source)
        self.assertIn("putPlanningRootEvidence(components, evidence)", fallback_source)
        self.assertIn("components.putAll(planningRootEvidence)", planning_evidence_source)
        self.assertIn("putPlanningRootEvidence(summary, evidence)", candidate_summary_source)
        self.assertIn("putPlanningRootSummaryFields(summary)", summary_source)
        self.assertIn("putPlanningRootSummaryFields(summary)", lut_summary_source)
        self.assertIn("diagnostics.putPlanningRootSummaryFields(summary)", short_summary_source)
        self.assertIn("putPlanningRootSummaryFields(counters)", runtime_source)
        self.assertIn("envelope.tacticScoreComponents.put", attach_source)

    def test_lut_placement_index_ordering_and_legality_are_deterministic(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        index_source = class_body(placement_source, "public static final class LutPlacementTargetIndex")
        indexed_distance_source = class_body(
            placement_source,
            "private static final class IndexedPlacementTargetDistance",
        )
        lut_apply_source = function_body(
            java_source("edit", "lut", "LutCellReplication.java"),
            "public static TacticMutationResult applyLutCellReplication",
        )

        for needle in (
            "compatiblePlacementsForPhysicalFamily(design, sourceCell)",
            "placements.get(candidateSite.getSiteTypeEnum())",
            "siteClockRegion(candidateSite)",
            "legalPlacementTargetWithEvidenceOrRecordFailure",
            "seenPlacementKeys.add(target.placementKey())",
            "targetCount()",
            "regionCount()",
        ):
            self.assertIn(needle, index_source)
        self.assertIn("Double.compare(distance, other.distance)", indexed_distance_source)
        self.assertIn("belLocalPlacementQualityScore()", indexed_distance_source)
        self.assertIn("target.placementKey().compareTo(other.target.placementKey())", indexed_distance_source)
        self.assertLess(
            indexed_distance_source.index("Double.compare(distance, other.distance)"),
            indexed_distance_source.index("belLocalPlacementQualityScore()"),
        )
        self.assertLess(
            indexed_distance_source.index("belLocalPlacementQualityScore()"),
            indexed_distance_source.index("target.placementKey().compareTo"),
        )
        self.assertIn("placementTargetLegalityRejectionReason", lut_apply_source)
        self.assertLess(
            lut_apply_source.index("placementTargetLegalityRejectionReason"),
            lut_apply_source.index("design.createAndPlaceCell"),
        )
        self.assertIn("PlacementSearch.lutOutputSitePinAvailable(design, sourceCell, target)", lut_apply_source)
        self.assertLess(
            lut_apply_source.index("PlacementSearch.lutOutputSitePinAvailable"),
            lut_apply_source.index("design.createAndPlaceCell"),
        )

    def test_bel_local_placement_quality_breaks_same_site_ff_bel_ties(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        model_source = java_source("edit", "ReplicationModels.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        ff_scoring_source = java_source("edit", "ff", "FfReplicationScoring.java")
        lut_scoring_source = java_source("edit", "lut", "LutReplicationScoring.java")
        short_scoring_source = java_source("edit", "shortcone", "ShortConeReplicationScoring.java")
        indexed_distance_source = class_body(placement_source, "private static final class IndexedPlacementTargetDistance")

        for needle in ("belLocalPlacementQualityEvidence", "bel_local_placement_quality_score", "occupied_site_status", "free_bel_proof", "target_bel_free", "placement_legality_model", "placement_legality_status", "placement_legality_rejection_reason", "occupied_site_legality_status", "required_site_wires_available", "required_site_wire_proof_status", "ff_control_set_compatible", "ff_control_set_proof_status", "boundary_route_proof_status", "output_site_wire_pin_mapping_cost", "boundary_input_route_cost", "ff_control_set_control_pin_cost", "deterministic_before_placement_key", "withBelLocalPlacementQuality", "ffSecondaryVariantCost", "target_placement_quality_score", "combined_placement_quality_score", "placement_quality_score_scope", "placement_quality_score_units"):
            self.assertIn(needle, placement_source + model_source)
        self.assertIn("putPlacementQualityEvidence", ff_scoring_source + lut_scoring_source + short_scoring_source)
        self.assertIn('"placement_quality_score"', ff_scoring_source + lut_scoring_source + short_scoring_source)
        self.assertNotIn("rw_" + "timing", placement_source + envelope_source)

        self.assertEqual(ff_bel_variant_cost("AFF"), 0.0)
        self.assertEqual(ff_bel_variant_cost("AFF2"), 0.08)
        self.assertGreater(ff_bel_local_output_score("AFF"), ff_bel_local_output_score("AFF2"))
        same_site_candidates = [
            {"bel": "AFF2", "placement_key": "SLICE_X57Y81/AFF2", "distance": 0.0, "quality": ff_bel_local_output_score("AFF2")},
            {"bel": "BFF", "placement_key": "SLICE_X57Y81/BFF", "distance": 0.0, "quality": ff_bel_local_output_score("BFF")},
        ]
        self.assertEqual(min(same_site_candidates, key=lambda item: item["placement_key"])["bel"], "AFF2")
        self.assertEqual(sorted(same_site_candidates, key=lambda item: (item["distance"], -item["quality"], item["placement_key"]))[0]["bel"], "BFF")
        self.assertLess(placement_source.index("belLocalPlacementQualityScore(right.target)"), placement_source.index("left.target.placementKey().compareTo(right.target.placementKey())"))
        self.assertLess(indexed_distance_source.index("other.target.belLocalPlacementQualityScore()"), indexed_distance_source.index("target.placementKey().compareTo(other.target.placementKey())"))
        fallback_source = function_body(placement_source, "private static PlacementTarget findEmptyCompatiblePlacementTarget")
        self.assertIn("siteTargets.sort", fallback_source)
        self.assertLess(fallback_source.index("belLocalPlacementQualityScore(right)"), fallback_source.index("left.placementKey().compareTo(right.placementKey())"))

        for scoring_source in (ff_scoring_source, lut_scoring_source, short_scoring_source):
            self.assertIn("belLocalPlacementQualityScore", scoring_source)
            self.assertIn("(0.88 * geometryScore) + (0.12 * belLocalScore)", scoring_source)
            self.assertIn("putPlacementQualityEvidence", scoring_source)
            self.assertIn('"placement_quality_score"', scoring_source)
            self.assertIn("placement_boundary_route_proof_clean", scoring_source)

    def test_occupied_site_bel_legality_uses_site_wire_and_control_set_proof(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        ff_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        lut_apply_source = function_body(
            java_source("edit", "lut", "LutCellReplication.java"),
            "public static TacticMutationResult applyLutCellReplication",
        )
        short_cone_source = java_source("edit", "shortcone", "ShortConeReplication.java")
        short_precondition_source = function_body(
            short_cone_source,
            "private static String shortConePlacementPreconditionError",
        )

        for needle in (
            "placementTargetHasLegalBelSiteWireProof",
            "placementTargetLegalityRejectionReason",
            "placementLegalityProof",
            "occupied_site_rejected_by_empty_site_policy",
            "occupied_site_free_bel_site_wires_legal",
            "target_bel_occupied",
            "required_site_wire_conflict",
            "ff_control_set_conflict",
            "netFreeOrSame",
            "sameNetName",
            "empty_site_preferred",
            "occupied_site_allowed_by_policy",
        ):
            self.assertIn(needle, placement_source)
        self.assertIn("placementTargetLegalityRejectionReason", ff_source)
        self.assertIn("placementTargetLegalityRejectionReason", lut_apply_source)
        self.assertIn("placementTargetLegalityRejectionReason", short_precondition_source)
        self.assertLess(
            short_precondition_source.index("placementTargetLegalityRejectionReason"),
            short_precondition_source.index("usedPlacements.add(target.placementKey())"),
        )

    def test_placement_proof_buckets_explain_target_legality_without_relaxing_it(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        model_source = java_source("edit", "ReplicationModels.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        planner_source = java_source("edit", "ClusteredReplicationService.java")

        for bucket in (
            '"occupied_bel"',
            '"incompatible_bel_type"',
            '"site_wire_unavailable"',
            '"ff_control_set_mismatch"',
            '"clock_region_mismatch"',
            '"boundary_route_cost_too_high"',
            '"target_outside_search_radius"',
            '"rapidwright_legality_failure"',
            '"occupied_site_legal_bel_available"',
            '"empty_site_legal"',
            '"unknown_or_unclassified_failure"',
        ):
            self.assertIn(bucket, model_source)

        for field in (
            '"placement_target_site"',
            '"placement_target_bel"',
            '"placement_site_type"',
            '"placement_site_occupied"',
            '"placement_bel_occupied"',
            '"placement_bel_free"',
            '"placement_bel_type_compatible"',
            '"placement_bucket"',
            '"placement_rejection_detail"',
            '"placement_required_site_wires"',
            '"placement_conflicting_site_wires"',
            '"placement_ff_control_set_compatible"',
            '"placement_clock_region_compatible"',
            '"placement_boundary_route_cost"',
            '"placement_quality_score"',
            '"placement_rapidwright_legality_status"',
        ):
            self.assertIn(field, placement_source + model_source + envelope_source)

        for needle in (
            "PlacementTargetEvidence.aggregate",
            "PlacementTargetEvidence.copyFlatFields",
            "beginPlacementBucketCollection",
            "endPlacementBucketCollection",
            "recordPlacementTargetEvidence",
            "recordPlacementTargetFailure",
            "recordClockRegionMismatch",
            "recordTargetOutsideSearchRadius",
            "placementTargetLegalityRejectionBucket",
            "compatibleBelTypeForSource",
            "conflictingSiteWiresFromEvidence",
        ):
            self.assertIn(needle, placement_source + model_source)

        for field in (
            '"placement_failure_bucket_counts"',
            '"placement_targets_considered"',
            '"placement_targets_legal"',
            '"placement_targets_rejected"',
            '"placement_empty_site_legal_count"',
            '"placement_occupied_site_legal_count"',
            '"placement_bucket_summary"',
        ):
            self.assertIn(field, planner_source + envelope_source + placement_source)

        self.assertIn("targetHasLegalPlacementBucket(enriched)", placement_source)
        self.assertIn("PlacementTargetEvidence.OCCUPIED_BEL", placement_source + model_source)
        self.assertIn("PlacementTargetEvidence.SITE_WIRE_UNAVAILABLE", placement_source)
        self.assertIn("PlacementTargetEvidence.FF_CONTROL_SET_MISMATCH", placement_source + model_source)
        self.assertIn("PlacementTargetEvidence.CLOCK_REGION_MISMATCH", placement_source)
        self.assertIn("PlacementTargetEvidence.TARGET_OUTSIDE_SEARCH_RADIUS", placement_source)
        self.assertLess(
            placement_source.index("belLocalPlacementQualityScore(right.target)"),
            placement_source.index("left.target.placementKey().compareTo(right.target.placementKey())"),
        )
        self.assertLess(
            placement_source.index("belLocalPlacementQualityScore(right)"),
            placement_source.index("left.placementKey().compareTo(right.placementKey())"),
        )

        synthetic_targets = [
            {"bucket": "occupied_site_legal_bel_available", "quality": 0.80, "key": "SLICE_X1Y1/AFF"},
            {"bucket": "empty_site_legal", "quality": 0.80, "key": "SLICE_X1Y2/AFF"},
        ]
        ranked = sorted(
            synthetic_targets,
            key=lambda item: (
                -item["quality"],
                item["bucket"] != "empty_site_legal",
                item["key"],
            ),
        )
        self.assertEqual(ranked[0]["bucket"], "empty_site_legal")

    def test_ff_placement_legality_maps_reset_set_controls_to_slice_sr_pin(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        control_cost_source = function_body(
            placement_source,
            "private static PinCost ffControlPinMappingCost",
        )
        control_compat_source = function_body(
            placement_source,
            "private static PinAvailability ffControlSetCompatibility",
        )
        placement_requirements_source = function_body(
            placement_source,
            "private static List<PinRequirement> placementPinRequirements",
        )
        helper_source = function_body(
            placement_source,
            "private static List<String> ffTargetPhysicalPinsForLogicalPin",
        )
        canonical_source = function_body(
            placement_source,
            "private static String canonicalFfTargetPhysicalPin",
        )

        self.assertIn('case "R", "S", "CLR", "PRE", "SR" -> "SR"', canonical_source)
        self.assertIn('case "C", "CLK" -> "CLK"', canonical_source)
        for source in (
            control_cost_source,
            control_compat_source,
            placement_requirements_source,
        ):
            self.assertIn(
                "ffTargetPhysicalPinsForLogicalPin(sourceCell, logicalPin, bel)",
                source,
            )
        self.assertLess(
            helper_source.index("canonicalFfTargetPhysicalPin(logicalPin)"),
            helper_source.index("targetBel.getPin(sourcePin)"),
        )

    def test_placement_indexes_keep_compact_evidence_and_refresh_returned_targets(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        ff_index_source = class_body(
            placement_source,
            "public static final class FfPlacementTargetIndex",
        )
        lut_index_source = class_body(
            placement_source,
            "public static final class LutPlacementTargetIndex",
        )

        self.assertIn("compactPlacementIndexEvidence", placement_source)
        self.assertIn(
            '"compact_rank_only_full_evidence_refreshed_on_selection"',
            placement_source,
        )
        self.assertIn("compactPlacementIndexEvidence(target)", ff_index_source)
        self.assertIn("compactPlacementIndexEvidence(target)", lut_index_source)
        self.assertGreaterEqual(
            placement_source.count(
                "withBelLocalPlacementQuality(design, sourceCell, target, onlyUseEmptySites)"
            ),
            2,
        )

    def test_rejected_placement_buckets_use_lightweight_accounting(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        planner_source = java_source("edit", "ClusteredReplicationService.java")
        helper_source = placement_source
        probe_source = function_body(
            placement_source,
            "private static PlacementBucketProbe lightweightPlacementBucketProbe",
        )
        collector_source = class_body(
            placement_source,
            "public static final class PlacementBucketCollector",
        )
        lut_index_source = class_body(
            placement_source,
            "public static final class LutPlacementTargetIndex",
        )

        self.assertIn("lightweightPlacementBucketProbe", placement_source)
        self.assertIn("recordPlacementTargetBucket(probe)", helper_source)
        self.assertIn("recordLightweight", collector_source)
        self.assertIn('"lightweight_bucket_sample"', collector_source)
        self.assertIn("PinAvailabilitySummary", placement_source)
        self.assertIn("pinCompatibility", placement_source)
        self.assertIn("requiredSiteWireAvailabilitySummary", probe_source)
        self.assertIn("ffControlSetCompatibilitySummary", probe_source)
        helper_region = placement_source[
            placement_source.index("if (!probe.legalBucket())"):
            placement_source.index("public static double belLocalPlacementQualityScore")
        ]
        self.assertLess(
            helper_region.index("if (!probe.legalBucket())"),
            helper_region.index("withBelLocalPlacementQuality(design, sourceCell, target, onlyUseEmptySites)"),
        )
        self.assertIn(
            '"lightweight_rejected_bucket_counts_full_legal_evidence_capped_samples"',
            planner_source,
        )
        self.assertIn(
            "legalPlacementTargetWithEvidenceOrRecordFailure(",
            lut_index_source,
        )
        self.assertIn("recordPlacementTargetEvidence(target)", lut_index_source)

    def test_placement_target_index_cache_is_planning_pass_scoped_and_conservative(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        planner_source = java_source("edit", "ClusteredReplicationService.java")
        ff_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        cache_source = class_body(
            placement_source,
            "public static final class PlacementTargetIndexCache",
        )
        ff_index_source = class_body(
            placement_source,
            "public static final class FfPlacementTargetIndex",
        )
        lut_index_source = class_body(
            placement_source,
            "public static final class LutPlacementTargetIndex",
        )

        for needle in (
            "PLACEMENT_INDEX_CACHE",
            "beginPlacementTargetIndexCache",
            "endPlacementTargetIndexCache",
            "currentPlacementTargetIndexCacheSummary",
            '"planning_pass_lazy_per_design_signature_v1"',
            '"placement_index_cache_hits"',
            '"placement_index_cache_misses"',
            '"placement_index_cache_key_count"',
            '"placement_index_cache_saved_build_count"',
            '"placement_index_reused_by_tactic"',
        ):
            self.assertIn(needle, placement_source)
        for key_part in (
            "design_identity=",
            "only_use_empty_sites=",
            "source_type=",
            "source_bel=",
            "pin_mapping_digest=",
            "boundary_net_digest=",
            "compatible_placements=",
        ):
            self.assertIn(key_part, placement_source)
        self.assertIn("sourceBoundaryNetDigest", placement_source)
        self.assertIn("logicalPinNetName(design, sourceCell, logicalPin)", placement_source)
        self.assertIn("sourcePinMappingDigest", placement_source)
        self.assertIn("compatiblePlacementDigest", placement_source)
        self.assertIn("beginPlacementTargetIndexCache", planner_source)
        self.assertIn("endPlacementTargetIndexCache", planner_source)
        self.assertIn("placement_index_cache_summary", planner_source)
        self.assertIn("putPlacementIndexCacheSummaryFields(summary)", planner_source)
        self.assertIn("recordPlacementIndexAccess(ffPlacementIndex, sourceCell)", ff_source)
        self.assertIn("ffForSource", cache_source)
        self.assertIn("lutForSource", cache_source)
        self.assertIn("recordHit(\"ff_driver_fanout_replication_v1\")", cache_source)
        self.assertIn("String normalizedTactic", cache_source)
        self.assertIn("recordHit(normalizedTactic)", cache_source)
        self.assertIn("recordMiss(normalizedTactic)", cache_source)
        self.assertIn("lutForSourceRegion", cache_source)
        self.assertIn('"|target_region="', cache_source)
        self.assertIn("sameSiteName(indexedTarget.site, excludedSiteName)", ff_index_source)
        self.assertIn("sameSiteName(indexedTarget.site, excludedSiteName)", lut_index_source)
        self.assertIn("placementIndexCacheHit()", ff_index_source)
        self.assertIn("placementIndexBuildNanos()", lut_index_source)

    def test_lut_output_site_pin_availability_filters_lut_paths_only(self) -> None:
        placement_source = java_source("edit", "PlacementSearch.java")
        lut_apply_source = function_body(
            java_source("edit", "lut", "LutCellReplication.java"),
            "public static TacticMutationResult applyLutCellReplication",
        )
        short_cone_source = java_source("edit", "shortcone", "ShortConeReplication.java")
        short_apply_source = function_body(
            short_cone_source,
            "public static TacticMutationResult applyShortConeReplication",
        )
        short_precondition_source = function_body(
            short_cone_source,
            "private static String shortConePlacementPreconditionError",
        )
        index_source = class_body(placement_source, "public static final class LutPlacementTargetIndex")
        ff_lookup_source = placement_source[
            placement_source.index("FfPlacementTargetIndex placementIndex") :
            placement_source.index("public static List<List<PlacementTarget>> findFlipFlopPlacementTargetAlternatives")
        ]

        for needle in (
            "public static boolean lutBelSupportsSourcePinMappings",
            "sourcePhysicalPinMappingNames",
            "targetBelPin",
            "public static boolean lutOutputSitePinAvailable",
            "lutPhysicalOutputPinCandidates",
            "getPinMappingsP2L()",
            "getPinMappingsL2P()",
            "getNetFromSiteWire",
            "getConnectedSitePinName",
            "getSitePinInst",
            "findCompatibleLutPlacementTargetsByRegion",
            "findCompatibleLutPlacementTargetsNearCentroid",
            "findEmptyLutCompatiblePlacementTarget",
        ):
            self.assertIn(needle, placement_source)
        self.assertIn("targetBelPin(site, bel, physicalPin) == null", placement_source)
        self.assertIn(
            "safeString(belPin.getConnectedSitePinName()).isEmpty()",
            placement_source,
        )
        self.assertIn("if (siteInst == null) {\n            return true;", placement_source)
        self.assertLess(
            placement_source.index("safeString(belPin.getConnectedSitePinName()).isEmpty()"),
            placement_source.index("siteWireAvailable(siteInst, belPin.getSiteWireName())"),
        )
        self.assertIn("!lutBelSupportsSourcePinMappings(design, sourceCell, target)", index_source)
        self.assertIn("!lutOutputSitePinAvailable(design, sourceCell, target)", index_source)
        self.assertIn("!requireLutOutputSitePinAvailable", placement_source)
        self.assertNotIn("findCompatibleLutPlacementTargets", ff_lookup_source)
        self.assertNotIn("findEmptyLutCompatiblePlacementTarget", ff_lookup_source)
        self.assertIn("LUT replica placement target does not support source pin mapping", lut_apply_source)
        self.assertIn(
            "PlacementSearch.lutBelSupportsSourcePinMappings(design, sourceCell, target)",
            lut_apply_source,
        )
        self.assertIn("LUT replica placement target output site pin is unavailable", lut_apply_source)
        self.assertIn(
            "PlacementSearch.lutOutputSitePinAvailable(design, sourceCell, target)",
            lut_apply_source,
        )
        self.assertLess(
            lut_apply_source.index("PlacementSearch.lutOutputSitePinAvailable"),
            lut_apply_source.index("design.createAndPlaceCell"),
        )
        self.assertIn(
            "PlacementSearch.lutBelSupportsSourcePinMappings(design, coneCell, target)",
            short_apply_source,
        )
        self.assertIn(
            "PlacementSearch.lutOutputSitePinAvailable(design, coneCell, target)",
            short_apply_source,
        )
        self.assertIn(
            "PlacementSearch.lutBelSupportsSourcePinMappings(design, coneCell, target)",
            short_precondition_source,
        )
        self.assertIn(
            "PlacementSearch.lutOutputSitePinAvailable(design, coneCell, target)",
            short_precondition_source,
        )
        self.assertLess(
            short_precondition_source.index("PlacementSearch.lutOutputSitePinAvailable"),
            short_precondition_source.index("usedPlacements.add(target.placementKey())"),
        )

    def test_lut_plan_artifacts_report_placement_index_evidence(self) -> None:
        planner_source = java_source("edit", "ClusteredReplicationService.java")
        lut_summary_source = function_body(
            planner_source,
            "private Map<String, Object> lutSearchSummary",
        )
        lut_planner_source = java_source("edit", "lut", "LutCellReplicationPlanner.java")
        to_plan_source = function_body(lut_planner_source, "private String toPlanJson")

        for field in (
            '"lut_placement_index_target_count"',
            '"lut_placement_index_regions"',
            '"lut_placement_search_mode"',
            '"indexed_by_region"',
            '"lut_placement_index_build_calls"',
            '"lut_placement_alternative_search_calls"',
            '"lut_partition_count"',
            '"lut_max_candidate_objects"',
            '"lut_max_placement_alternatives_per_partition"',
            '"lut_candidate_topology_budget"',
            '"lut_candidate_topologies_evaluated"',
            '"lut_candidate_topologies_budget_capped"',
            '"lut_candidate_budget_evidence"',
            '"lut_boundary_precheck_status"',
            '"lut_boundary_precheck_decision"',
            '"lut_boundary_precheck_input_count"',
            '"lut_boundary_precheck_rejection_reason"',
            '"lut_boundary_precheck_evidence"',
        ):
            self.assertIn(field, lut_summary_source)
        for field in (
            '"lut_boundary_precheck_status"',
            '"lut_boundary_precheck_decision"',
            '"lut_boundary_precheck_input_count"',
            '"lut_boundary_precheck_rejection_reason"',
        ):
            self.assertIn(field, planner_source)
        self.assertIn('"lut_boundary_precheck"', planner_source)
        self.assertIn('rankedPlannerMetadata.put("lut_search_summary", summary)', to_plan_source)
        self.assertIn("lutSearchSummary", planner_source)

    def test_shared_site_wire_sink_groups_are_atomic_and_moved_in_batch(self) -> None:
        recovery_source = java_source("edit", "SinkRecovery.java")
        model_source = java_source("edit", "ReplicationModels.java")
        partition_source = java_source("edit", "SinkPartitioning.java")
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        contracts_source = java_source("edit", "ReplicationContracts.java")
        move_source = function_body(cluster_source, "private static void moveSinkGroupToNetUnchecked")

        self.assertIn("atomicSinkGroupProof", recovery_source)
        self.assertIn('"shared_site_wire_atomic_sink_group"', recovery_source)
        self.assertIn('"all logical pins behind the same recovered physical site pin must move as one atomic unit"', recovery_source)
        self.assertIn("atomicSinkGroups", model_source)
        self.assertIn("atomicSinkGroupByPin", model_source)
        self.assertIn("atomicSinkGroups.add(atomicSinkGroupProof", recovery_source)
        self.assertIn("groupedSinkProofs,\n            atomicSinkGroups", recovery_source)

        self.assertIn("atomicPartitionError", partition_source)
        self.assertIn("pre_apply_shared_site_wire_partition_split", partition_source)
        self.assertIn("candidate.atomicPartitionError() != null", partition_source)
        self.assertIn('"atomic_sink_groups"', cluster_source)

        self.assertIn("List<String> logicalPinsToMove", move_source)
        self.assertIn("ECOTools.disconnectNetPath(design, logicalPinsToMove, deferredRemovals)", move_source)
        self.assertIn("ECOTools.connectNet(", move_source)
        self.assertIn("String.join(\" \", logicalPinsToMove)", move_source)
        self.assertNotIn("ECOTools.disconnectNetPath(design, List.of(logicalPin))", move_source)

        self.assertIn("pre_apply_shared_site_wire_partition_split", contracts_source)
        self.assertIn("pre_apply_sink_site_route_unmovable", contracts_source)
        self.assertIn("pre_apply_shared_site_wire_route_unproven", contracts_source)

    def test_lut_replication_uses_ranked_candidate_search(self) -> None:
        planner_source = java_source("edit", "ClusteredReplicationService.java")
        lut_planner_source = java_source("edit", "lut", "LutCellReplicationPlanner.java")
        lut_scoring_source = java_source("edit", "lut", "LutReplicationScoring.java")

        self.assertIn("List<LutReplicationPlanCandidate> lutCandidates", planner_source)
        self.assertIn("lutCandidates.add(new LutReplicationPlanCandidate", planner_source)
        self.assertIn("LutCellReplicationPlanner.candidateEnvelopes", planner_source)
        self.assertIn("scoreLutReplicationCandidate", planner_source)
        self.assertIn("score.rejectionReason", planner_source)
        self.assertIn("continue;", planner_source)
        self.assertIn("public static final class LutReplicationPlanCandidate", lut_planner_source)
        self.assertIn("public static String selectPlanJson", lut_planner_source)
        self.assertIn("ReplicationCandidateEnvelope.selectPlanJson", lut_planner_source)
        self.assertIn("public static List<ReplicationCandidateEnvelope> candidateEnvelopes", lut_planner_source)
        self.assertIn("lut_candidate_rank", lut_planner_source)
        self.assertIn("lut_candidate_score_components", lut_planner_source)
        self.assertIn("ranked_lut_candidate_search_v1", lut_planner_source)
        for component in (
            "output_fanout_reduction",
            "output_route_span_reduction",
            "critical_sink_moved_to_replica",
            "critical_sink_driver_distance_reduction",
            "moved_sink_fraction",
            "cluster_separability",
            "placement_target_quality",
            "total_lut_input_boundary_cost",
            "control_like_input_sink_risk",
            "replica_count_overhead",
            "small_moved_group_penalty",
        ):
            self.assertIn(component, lut_scoring_source)

    def test_lut_structural_diagnostics_expose_thresholds_and_counters(self) -> None:
        planner_source = java_source("edit", "ClusteredReplicationService.java")
        lut_planner_source = java_source("edit", "lut", "LutCellReplicationPlanner.java")
        lut_scoring_source = java_source("edit", "lut", "LutReplicationScoring.java")
        certificate_source = java_source("edit", "ReplicationCertificateBuilder.java")
        hard_rejection_source = function_body(lut_scoring_source, "private static String hardRejectionReason")

        for reason in ("critical_sink_not_moved", "replica_not_closer_to_critical_sink", "input_boundary_cost_dominates_output_savings", "clone_count_overhead_too_high", "selected_moved_group_too_small_to_matter", "lut_no_path_impact_proof", "control_like_input_risk_too_high"):
            self.assertIn(reason, lut_scoring_source)
        for threshold in ("threshold_lut_min_critical_sink_distance_reduction", "threshold_lut_boundary_cost_dominance_multiplier", "threshold_lut_min_route_reduction_when_boundary_dominates", "threshold_lut_min_moved_sink_fraction", "threshold_lut_min_moved_sinks_per_replica", "threshold_lut_max_control_like_input_risk", "threshold_lut_max_replica_count_overhead_with_low_benefit", "threshold_lut_min_output_benefit_for_high_replica_overhead"):
            self.assertIn(threshold, lut_scoring_source)
            self.assertIn(threshold, certificate_source)
        self.assertIn("lut_boundary_cost_dominates_output_savings", lut_scoring_source)
        for hard_reason in ("lut_candidate_no_moved_sinks", "lut_placement_target_unavailable", "lut_input_boundary_control_like", "lut_input_boundary_unresolved", "lut_input_boundary_unsafe_for_repair", "control_like_input_risk_too_high", "lut_no_path_impact_proof"):
            self.assertIn(hard_reason, hard_rejection_source)
        for softened_reason in ("selected_moved_group_too_small_to_matter", "input_boundary_cost_dominates_output_savings", "clone_count_overhead_too_high", "replica_not_closer_to_critical_sink"):
            self.assertNotIn(f'return "{softened_reason}"', hard_rejection_source)
        for soft_flag in ('"small_moved_group"', '"boundary_cost_dominates_geometry"', '"high_replica_overhead_low_geometry_benefit"', '"borderline_geometry"'):
            self.assertIn(soft_flag, lut_scoring_source)
        self.assertIn("LoadReliefPathImpact", lut_scoring_source)
        self.assertIn('"path_impact_proof_kind"', lut_scoring_source)
        self.assertIn("loadReliefProof.toMap", lut_scoring_source)
        self.assertIn("FLAG_STRICT_GEOMETRIC_LOAD_RELIEF", lut_scoring_source)
        self.assertIn('"lut_path_impact_proof_status"', lut_scoring_source)
        self.assertIn('"lut_load_relief_evidence"', lut_scoring_source)
        self.assertIn("model_eligible_lut_clone_candidate", lut_scoring_source)
        self.assertIn("PlannerAdmissionTier.MODEL_ELIGIBLE", lut_scoring_source)
        self.assertNotIn("Timing" + "EstimatePruning", lut_scoring_source)
        self.assertNotIn("rw_" + "timing", lut_scoring_source + lut_planner_source)
        self.assertIn("LutReplicationPlanCandidate.structuralRanked(candidates)", lut_planner_source)
        self.assertIn("StructuralRanker.putStructuralRankEvidence", lut_planner_source)
        self.assertIn('"tactic_local_structural_rank"', lut_planner_source)
        self.assertIn("lut_search_summary", planner_source)
        self.assertIn("lutSearchSummary", planner_source)
        self.assertIn("dominantLutRejectionReason", planner_source)
        self.assertIn("lut_input_boundary_control_like", planner_source)
        self.assertIn("pre_apply_lut_control_source", planner_source)

    def test_short_cone_clone_records_bounded_cone_proof(self) -> None:
        edit_source = java_worker_sources()

        apply_source = function_body(
            edit_source,
            "private static ReplicationChangeSet applyShortConeReplication",
        )
        proof_source = function_body(
            edit_source,
            "private static Map<String, Object> shortConeCloneProof",
        )
        planner_source = function_body(
            edit_source,
            "private static String planClusteredReplicationCandidate",
        )
        preference_source = function_body(
            edit_source,
            "public static boolean preferShortConeForPlanner",
        )
        selected_object_source = function_body(
            edit_source,
            "private Map<String, Object> selectedObjectExtras",
        )

        self.assertIn("SHORT_CONE_REPLICATION", planner_source)
        self.assertIn("FF_DRIVER_FANOUT_REPLICATION", planner_source)
        self.assertIn("findConePlacementTargetAlternativesNearSinkCluster", planner_source)
        self.assertIn("SinkPartitionPlan.candidatePartitions", planner_source)
        self.assertIn('"cone_root"', selected_object_source)
        self.assertIn('"cone_cell_count"', selected_object_source)
        self.assertIn('"cone_depth"', selected_object_source)
        self.assertIn('"cone_cells"', selected_object_source)
        self.assertIn("preferShortConeForPlanner", planner_source)
        self.assertIn("return coneEvidenceOk && coneCellCount >= 1;", preference_source)
        self.assertNotIn("coneCellCount > 1 || !lutReplicationAllowed", preference_source)
        self.assertIn("bounded_single_lut_cone", planner_source)
        short_cone_branch_index = planner_source.index(
            "allowedReplicationTypes.contains(SHORT_CONE_REPLICATION)"
        )
        lut_clone_branch_index = planner_source.index(
            "allowedReplicationTypes.contains(LUT_CELL_REPLICATION)\n"
            "                        && isSupportedLutCell(sourceCell)\n"
            "                        && actionParams.maxReplicas > 0",
            short_cone_branch_index,
        )
        self.assertLess(short_cone_branch_index, lut_clone_branch_index)
        self.assertIn("actionParams.maxConeCells >= 1", planner_source)
        self.assertIn("actionParams.maxConeDepth >= 1", planner_source)
        self.assertIn("discoverShortCone", apply_source)
        self.assertIn("cloneBySource", apply_source)
        self.assertIn("cone.boundaryInputNetByPin", apply_source)
        self.assertIn("internalNetMapping", apply_source)
        self.assertIn("coneCell.getPinMappingsP2L()", apply_source)
        self.assertIn("sinkGroupMover.move", apply_source)
        self.assertIn('"short_cone_clone"', apply_source)
        self.assertIn('"bounded_cone_root"', proof_source)
        self.assertIn('"cone_cells"', proof_source)
        self.assertIn('"cone_depth"', proof_source)
        self.assertIn('"internal_connectivity"', proof_source)
        self.assertIn('"internal_net_mapping"', proof_source)
        self.assertIn('"acyclic_topological_order"', proof_source)
        self.assertIn('"cell_property_preservation"', proof_source)
        self.assertIn('"cone_boundary_inputs"', proof_source)
        self.assertIn('"boundary_input_nets"', proof_source)
        self.assertIn('"clone_mapping"', proof_source)

    def test_short_cone_apply_supports_controlled_multi_copy_clone(self) -> None:
        short_cone_source = java_source("edit", "shortcone", "ShortConeReplication.java")
        apply_source = function_body(
            short_cone_source,
            "public static TacticMutationResult applyShortConeReplication",
        )

        self.assertNotIn("apply supports one selected cone replica", apply_source)
        self.assertIn("if (selectedReplicaCount <= 0)", apply_source)
        self.assertIn("selectedReplicaCount * cone.cellCount()", apply_source)
        self.assertIn("for (int copyIndex = 0; copyIndex < selectedReplicaCount; copyIndex++)", apply_source)
        self.assertIn('String replicaId = "replica_" + copyIndex', apply_source)
        self.assertIn("placementTargetForCopyCell", apply_source)
        self.assertIn("uniqueCellName", apply_source)
        self.assertIn("siblingLogicalNetName", apply_source)
        self.assertIn("cloneMappingByCopy.put(replicaId, cloneMapping)", apply_source)
        self.assertIn("internalNetMappingByCopy.put(replicaId, internalNetMapping)", apply_source)
        self.assertIn("rootOutputNetByCopy.put(replicaId, replicaNet.getName())", apply_source)
        self.assertIn("rootOutputDriverPinByCopy.put(replicaId", apply_source)
        self.assertIn("sinkGroupMover.move(design, sinkGroups, replicaId", apply_source)
        self.assertIn("replicaRootCells", apply_source)
        self.assertIn("replicaRootNets", apply_source)

    def test_short_cone_lut_output_nets_use_parent_scope_lut_helper(self) -> None:
        short_cone_source = java_source("edit", "shortcone", "ShortConeReplication.java")
        lut_source = java_source("edit", "lut", "LutCellReplication.java")
        apply_source = function_body(
            short_cone_source,
            "public static TacticMutationResult applyShortConeReplication",
        )

        self.assertIn("public static void connectLutOutputPin", lut_source)
        self.assertIn("public static String siblingLogicalNetName", lut_source)
        self.assertIn("getCorrespondingSitePinName(logicalPinName)", lut_source)
        self.assertIn("replicaNet.createPin(sitePinName, siteInst)", lut_source)
        self.assertGreaterEqual(
            apply_source.count("LutCellReplication.connectLutOutputPin("),
            2,
        )
        self.assertIn("replicaLocalNetName(", apply_source)
        self.assertIn("sourceClone", apply_source)
        self.assertIn("replicaLocalNetName(rootClone", apply_source)
        self.assertIn("LutCellReplication.siblingLogicalNetName", apply_source)
        self.assertNotIn('sourceClone.getName() + "/cone_internal_', apply_source)
        self.assertNotIn('rootClone.getName() + "/fanout_net"', apply_source)
        self.assertNotIn("ECOTools.connectNet(\n                        design,\n                        sourceClone", apply_source)
        self.assertNotIn("ECOTools.connectNet(design, rootClone", apply_source)

    def test_short_cone_apply_post_proof_catches_boundary_internal_and_sink_mismatch(self) -> None:
        short_cone_source = java_source("edit", "shortcone", "ShortConeReplication.java")
        evidence_source = java_source("edit", "PostMutationEvidence.java")
        contracts_source = java_source("edit", "ReplicationContracts.java")
        apply_source = function_body(
            short_cone_source,
            "public static TacticMutationResult applyShortConeReplication",
        )

        self.assertIn("pinNetEvidence", apply_source)
        self.assertIn("sourcePinNet.sameNet(replicaPinNet)", apply_source)
        self.assertIn("post_apply_boundary_net_mismatch", apply_source)
        self.assertIn("actualPinOnNetError", apply_source)
        self.assertIn("post_apply_internal_net_mismatch", apply_source)
        self.assertIn("plannedSinkPartitionMismatch", apply_source)
        self.assertIn("post_apply_sink_partition_mismatch", apply_source)
        self.assertIn("postMutationEvidenceForDrivers", apply_source)
        self.assertIn("post_apply_sink_partition_mismatch", evidence_source)
        self.assertIn('"post_apply_internal_net_mismatch"', contracts_source)
        self.assertIn('"post_apply_short_cone_placement_mismatch"', contracts_source)

    def test_short_cone_generated_certificate_uses_rich_post_apply_shape(self) -> None:
        short_cone_source = java_source("edit", "shortcone", "ShortConeReplication.java")
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        certificate_builder_source = java_source("edit", "ReplicationCertificateBuilder.java")
        proof_source = function_body(
            short_cone_source,
            "public static Map<String, Object> shortConeCloneProof",
        )
        apply_source = function_body(
            short_cone_source,
            "public static TacticMutationResult applyShortConeReplication",
        )
        certificate_source = function_body(
            cluster_source,
            "private static Map<String, Object> replicationCertificate",
        )
        repair_scope_source = function_body(
            cluster_source,
            "private Map<String, Object> repairScope",
        )

        for field in (
            '"planned_cone_copy_placements"',
            '"actual_cone_copy_clone_mapping"',
            '"internal_net_mapping_by_copy"',
            '"root_output_net_by_copy"',
            '"root_output_driver_pin_by_copy"',
            '"grouped_sink_proofs"',
            '"changed_objects"',
            '"topology_score_components"',
        ):
            self.assertIn(field, proof_source)
        self.assertIn("changedObjects(changedCells, uniqueStrings(changedNets)", apply_source)
        self.assertIn("replicaRootCells", apply_source)
        self.assertIn("replicaRootNets", apply_source)
        self.assertIn('certificate.put("variant_proof", variantProof)', certificate_source)
        self.assertIn("replicationType.equals(SHORT_CONE_REPLICATION) ? changedCells : replicaCells", repair_scope_source)
        self.assertIn('"rejected".equals(statusText)', certificate_builder_source)
        self.assertIn('proof.put("status", "planned")', certificate_builder_source)
        self.assertIn('"planner_pre_apply_admission_status"', certificate_builder_source)

    def test_short_cone_discovery_uses_logical_net_index_hot_lookup(self) -> None:
        builder_source = java_source("edit", "shortcone", "ShortConeBuilder.java")
        index_source = java_source("edit", "LogicalNetIndex.java")
        planner_source = function_body(
            java_worker_sources(),
            "private static String planClusteredReplicationCandidate",
        )
        lookup_source = function_body(index_source, "public DriverLookup driverForNet")
        index_build_source = function_body(index_source, "private void indexDesign")

        self.assertIn("public final class LogicalNetIndex", index_source)
        self.assertIn("private final LogicalNetIndex logicalNetIndex", builder_source)
        self.assertIn("LogicalNetIndex logicalNetIndex = LogicalNetIndex.build(design)", planner_source)
        self.assertIn("logicalNetIndex.driverForNet(inputNet.getName())", builder_source)
        self.assertNotIn("private static DriverLookup driverForNet", builder_source)
        self.assertNotIn("design.getCells()", lookup_source)
        self.assertIn("for (Cell cell : design.getCells())", index_build_source)

    def test_short_cone_discovery_rejects_ambiguous_drivers_from_index(self) -> None:
        builder_source = java_source("edit", "shortcone", "ShortConeBuilder.java")
        index_source = java_source("edit", "LogicalNetIndex.java")

        self.assertIn("ambiguityEvidenceByNet", index_source)
        self.assertIn("DriverLookup.ambiguous", index_source)
        self.assertIn("driver.ambiguous()", builder_source)
        self.assertIn("ambiguous_logical_drivers", builder_source)
        self.assertIn("short-cone input net has ambiguous drivers", builder_source)
        self.assertIn("logical_output_drivers", builder_source)

    def test_short_cone_unsupported_upstream_primitive_stays_boundary_semantics(self) -> None:
        builder_source = java_source("edit", "shortcone", "ShortConeBuilder.java")
        index_source = java_source("edit", "LogicalNetIndex.java")

        self.assertIn("unsupportedBoundary", index_source)
        self.assertIn("!driver.supportedLutDriver()", builder_source)
        self.assertLess(
            builder_source.index("if (!driver.supportedLutDriver())"),
            builder_source.index("int upstreamDepth = visit(upstreamCell, nextDepth)"),
        )
        self.assertIn("unsafeShortConeBoundaryNetReason", builder_source)
        self.assertLess(
            builder_source.index("String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason"),
            builder_source.index("boundaryInputNetByPin.put"),
        )

    def test_short_cone_discovery_checks_depth_before_upstream_recursion(self) -> None:
        builder_source = java_source("edit", "shortcone", "ShortConeBuilder.java")
        visit_source = function_body(builder_source, "private int visit")

        self.assertIn("int depth = visit(rootCell, 1)", builder_source)
        self.assertIn("private int visit(Cell cell, int currentDepth)", builder_source)
        self.assertIn("int nextDepth = currentDepth + 1", visit_source)
        self.assertIn("if (nextDepth > maxConeDepth)", visit_source)
        self.assertIn('"max_cone_depth_exceeded"', visit_source)
        self.assertIn("int upstreamDepth = visit(upstreamCell, nextDepth)", visit_source)
        self.assertLess(
            visit_source.index("if (nextDepth > maxConeDepth)"),
            visit_source.index("int upstreamDepth = visit(upstreamCell, nextDepth)"),
        )
        self.assertIn('"current_cell"', visit_source)
        self.assertIn('"sink_pin"', visit_source)
        self.assertIn('"input_net"', visit_source)
        self.assertIn('"upstream_cell"', visit_source)
        self.assertIn('"next_depth"', visit_source)
        self.assertIn('"max_cone_depth"', visit_source)

        self.assertLess(
            visit_source.index("if (driver.ambiguous())"),
            visit_source.index("if (nextDepth > maxConeDepth)"),
        )
        self.assertLess(
            visit_source.index("if (!driver.supportedLutDriver())"),
            visit_source.index("if (nextDepth > maxConeDepth)"),
        )
        self.assertLess(
            visit_source.index("if (visiting.contains(upstreamCell.getName()))"),
            visit_source.index("if (nextDepth > maxConeDepth)"),
        )
        self.assertLess(
            visit_source.index("coneCells.size() + 1 > maxConeCells"),
            visit_source.index("if (nextDepth > maxConeDepth)"),
        )
        self.assertIn('"max_cone_cells_exceeded"', visit_source)
        self.assertIn('"ambiguous_logical_drivers"', visit_source)
        self.assertIn('"unsafe_boundary_net"', visit_source)
        self.assertIn('"combinational_cycle"', visit_source)
        self.assertIn("boundaryInputNetByPin.put", visit_source)
        self.assertIn("if (evidenceError == null && depth > maxConeDepth)", visit_source)

    def test_short_cone_selected_object_extras_carry_rich_discovery_evidence(self) -> None:
        model_source = java_source("edit", "shortcone", "ShortConeModel.java")
        index_source = java_source("edit", "LogicalNetIndex.java")
        selected_object_source = function_body(
            model_source,
            "public Map<String, Object> selectedObjectExtras",
        )

        for field in (
            '"cone_root_output_pin"',
            '"cone_root_output_net"',
            '"cone_boundary_input_pin_net_map"',
            '"cone_internal_net_graph"',
            '"cone_topological_order"',
            '"cone_cell_summaries"',
            '"cone_discovery_status"',
            '"cone_discovery_rejection_evidence"',
        ):
            self.assertIn(field, selected_object_source)
        self.assertIn('"supported_lut_output_pin_mapping"', index_source)
        self.assertIn('"logical_pin_mapping"', index_source)
        self.assertIn('"init"', index_source)

    def test_short_cone_source_classifier_rejects_control_like_cones_before_plan(self) -> None:
        classifier_source = java_source("edit", "shortcone", "ShortConeSourceClassifier.java")
        planner_source = function_body(
            java_worker_sources(),
            "private static String planClusteredReplicationCandidate",
        )

        for classification in (
            "data_short_cone_driver",
            "control_short_cone_driver",
            "valid_ready_protocol_short_cone_driver",
            "state_or_fsm_short_cone_driver",
            "reset_or_clock_like_short_cone_driver",
            "unknown_control_risk",
            "unsupported_short_cone_source",
        ):
            self.assertIn(classification, classifier_source)
        for rejection_reason in (
            "pre_apply_short_cone_state_or_fsm_source",
            "pre_apply_short_cone_valid_protocol_source",
            "pre_apply_short_cone_control_source",
            "pre_apply_short_cone_reset_or_clock_like_source",
            "pre_apply_short_cone_unknown_control_risk",
        ):
            self.assertIn(rejection_reason, classifier_source)
        self.assertIn("isControlLogicalSinkPin", classifier_source)
        self.assertIn("dominantControlSinkMix", classifier_source)
        self.assertIn('classification.equals("data_short_cone_driver")', classifier_source)
        self.assertIn("source_classification_structural_hard_reject", classifier_source)
        self.assertIn("shortConeSourceClassEvidence", planner_source)
        self.assertIn("shortConeSourceClass.isStructuralHardReject()", planner_source)
        self.assertLess(
            planner_source.index("shortConeSourceClassEvidence"),
            planner_source.index("findConePlacementTargetAlternativesNearSinkCluster"),
        )

    def test_short_cone_pre_cone_source_classifier_prunes_only_definite_sources(self) -> None:
        classifier_source = java_source("edit", "shortcone", "ShortConeSourceClassifier.java")
        planner_source = function_body(
            java_worker_sources(),
            "private static String planClusteredReplicationCandidate",
        )
        precone_source = function_body(
            classifier_source,
            "public static ShortConeSourceClassEvidence preConeSourceClassEvidence",
        )
        common_source = function_body(
            classifier_source,
            "private static ShortConeSourceClassEvidence sourceClassEvidence",
        )

        self.assertIn("preConeSourceClassEvidence", classifier_source)
        self.assertIn("return sourceClassEvidence(sourceNet, sourceCell, null, recoveredOriginalSinks, false)", precone_source)
        self.assertIn("String coneNameText = requireConeEvidence ? coneNames(cone) : \"\"", common_source)
        self.assertIn("sourceNet.isStaticNet()", common_source)
        self.assertIn("sourceNet.isClockNet()", common_source)
        self.assertIn("controlLike(sourceNetName)", common_source)
        self.assertIn("(!requireConeEvidence && fixedRoute)", common_source)
        self.assertIn("stateOrFsmName(combinedName, tokens)", common_source)
        self.assertIn("validReadyProtocolName(combinedName, tokens)", common_source)
        self.assertIn("enableControlName(combinedName, tokens)", common_source)
        self.assertIn("dominantControlSinkMix(ffControlSinkCount, totalSinks)", common_source)
        self.assertIn("dominantNamedSinkClass(stateSinkNameCount, totalSinks)", common_source)
        self.assertIn("dominantNamedSinkClass(protocolSinkNameCount, totalSinks)", common_source)
        self.assertIn("dominantNamedSinkClass(enableSinkNameCount, totalSinks)", common_source)
        self.assertIn("requireConeEvidence\n                && totalSinks > 0", common_source)
        self.assertIn('"short_cone_pre_cone_evidence_scope"', common_source)
        self.assertIn('"target_and_cone_independent_source_facts"', common_source)

        source_only_precone = planner_source.index("sourceOnlyPreConeSourceClass")
        recovered_precone = planner_source.index("shortConePreConeSourceClass")
        discovery = planner_source.index("shortConeDiscoveryCache.discoverShortCone(")
        full_classifier = planner_source.index("ShortConeSourceClassifier.shortConeSourceClassEvidence(")
        placement = planner_source.index("findConePlacementTargetAlternativesNearSinkCluster(")

        self.assertLess(source_only_precone, planner_source.index("unsafeReplicationSourceNet(sourceNet)"))
        self.assertLess(recovered_precone, discovery)
        self.assertLess(discovery, full_classifier)
        self.assertLess(full_classifier, placement)
        self.assertIn("if (sourceOnlyPreConeSourceClass.isStructuralHardReject())", planner_source)
        self.assertIn("if (shortConePreConeSourceClass.isStructuralHardReject())", planner_source)
        self.assertIn("diagnostics.recordShortConePreConeRejected", planner_source)
        self.assertIn("shortConePreConeRejectionEvidence", planner_source)
        self.assertIn('"short_cone_pre_cone_status"', java_worker_sources())
        self.assertNotIn("return", planner_source[
            planner_source.index("if (shortConePreConeSourceClass.isStructuralHardReject())") :
            planner_source.index("ShortConeModel cone = shortConeDiscoveryCache.discoverShortCone(")
        ])

    def test_short_cone_boundary_planner_records_every_boundary_input_net(self) -> None:
        boundary_source = java_source("edit", "shortcone", "ShortConeBoundaryPlanner.java")

        self.assertIn(
            "for (Map.Entry<String, String> entry : cone.boundaryInputNetByPin.entrySet())",
            boundary_source,
        )
        for field in (
            '"boundary_input_net_evidence"',
            '"physical_driver_cell"',
            '"physical_source_pin"',
            '"sample_physical_sink_pins"',
            '"logical_driver_cells"',
            '"site_wire_bel_pins"',
            '"site_local_pips"',
            '"safe_vivado_repair"',
            '"timing_model_cost_hook"',
            '"not_signoff_truth"',
        ):
            self.assertIn(field, boundary_source)
        for net_safety_hook in (
            "staticLike",
            "clockLike",
            "controlLike",
            "routeFixed",
            "safeVivadoRepairNet",
        ):
            self.assertIn(net_safety_hook, boundary_source)

    def test_short_cone_boundary_admission_exposes_site_local_fixed_and_unresolved_status(self) -> None:
        boundary_source = java_source("edit", "shortcone", "ShortConeBoundaryPlanner.java")
        planner_source = function_body(
            java_worker_sources(),
            "private static String planClusteredReplicationCandidate",
        )

        for boundary_class in (
            '"ordinary_routed"',
            '"site_local"',
            '"hard_unextendable"',
            '"broad_control"',
            '"unresolved"',
        ):
            self.assertIn(boundary_class, boundary_source)
        for decision in (
            "short_cone_boundary_inputs_classified",
            "short_cone_boundary_unresolved_input",
            "short_cone_boundary_fixed_input",
            "short_cone_boundary_control_like_input",
            "short_cone_boundary_site_local_or_unrouted_input",
            "short_cone_boundary_unsafe_for_targeted_repair",
            "short_cone_boundary_hard_unextendable_input",
        ):
            self.assertIn(decision, boundary_source + java_source("edit", "ClusteredReplicationService.java"))
        self.assertIn("!boundaryPlan.isAdmitted()", planner_source)
        self.assertIn("boundaryPlan.rejectionReason()", planner_source)
        self.assertLess(
            planner_source.index("ShortConeBoundaryPlanner.shortConeBoundaryEvidence"),
            planner_source.index("clusteredReplicationPlanJson", planner_source.index("ShortConeBoundaryPlanner.shortConeBoundaryEvidence")),
        )

    def test_short_cone_plan_artifact_carries_pre_apply_admission_evidence(self) -> None:
        planner_source = java_source("edit", "ClusteredReplicationService.java")
        helper_source = function_body(
            planner_source,
            "private static Map<String, Object> shortConePreApplyAdmission",
        )
        plan_source = function_body(
            planner_source,
            "private static String planClusteredReplicationCandidate",
        )

        for field in (
            '"short_cone_pre_apply_admission"',
            '"source_classification"',
            '"boundary_admission"',
            '"short_cone_source_classification"',
            '"short_cone_boundary_planner_decision"',
            '"timing_model_evidence_kind"',
            '"not_signoff_truth"',
        ):
            self.assertIn(field, planner_source)
        self.assertIn("shortConePreApplyAdmission", plan_source)
        self.assertIn("plannerMetadata.put", plan_source)
        self.assertIn('"short_cone_sink_cluster_placement_evidence"', plan_source)
        self.assertIn("sourceClass.toMap()", helper_source)
        self.assertIn("boundaryPlan.toMap()", helper_source)

    def test_short_cone_planner_uses_shared_sink_partition_and_cluster_placement(self) -> None:
        planner_source = function_body(
            java_worker_sources(),
            "private static String planClusteredReplicationCandidate",
        )
        placement_source = java_source("edit", "PlacementSearch.java")
        model_source = java_source("edit", "ReplicationModels.java")
        partition_source = java_source("edit", "SinkPartitioning.java")

        self.assertIn("SinkPartitionPlan.candidatePartitions", planner_source)
        self.assertIn("shortConePartition.replicaGroupPinSets.size()", planner_source)
        self.assertIn("selectedReplicaCount * cone.cellCount()", planner_source)
        self.assertIn(
            "findConePlacementTargetAlternativesNearSinkCluster",
            planner_source,
        )
        self.assertIn("short_cone_selected_partition_key", planner_source)
        self.assertIn("short_cone_sink_cluster_placement_evidence", planner_source)
        self.assertIn("shared_sink_partitioning_v1", planner_source)
        self.assertIn("sink_cluster_cone_placement_v1", planner_source)
        self.assertIn("findConeCopyPlacementTargetCandidatesNearSinkCluster", placement_source)
        self.assertIn("conePlacementTargetsNearCentroid", placement_source)
        self.assertIn("cone_copy_id", model_source)
        self.assertIn("cone_cell_id", model_source)
        self.assertIn("candidate.atomicPartitionError()", partition_source)
        self.assertIn("destinations.size() > 1", partition_source)

    def test_short_cone_weak_certificate_remains_non_promotable(self) -> None:
        certificate_tests = (
            REPO_ROOT / "tests" / "unit" / "test_replication_certificates.py"
        ).read_text(encoding="utf-8")
        certificate_validator = (
            REPO_ROOT / "src" / "fpl26_agent" / "validation" / "recipe_certificates.py"
        ).read_text(encoding="utf-8")

        self.assertIn("test_weak_short_cone_proof_is_rejected", certificate_tests)
        self.assertIn('"short_cone_replication_v1": "short_cone_clone"', certificate_validator)
        self.assertIn("_short_cone_internal_edges", certificate_validator)
        self.assertIn("boundary_input_net_evidence", certificate_validator)
        self.assertIn("internal_net_mapping", certificate_validator)

    def test_short_cone_boundary_nets_fail_closed_before_proof_or_connect(self) -> None:
        edit_source = java_worker_sources()

        apply_source = function_body(
            edit_source,
            "private static ReplicationChangeSet applyShortConeReplication",
        )
        builder_source = class_body(edit_source, "private static final class ShortConeBuilder")
        helper_source = function_body(
            java_source("edit", "shortcone", "ShortConeReplication.java"),
            "public static String unsafeShortConeBoundaryNetReasonFromFacts",
        )

        self.assertIn("String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason", builder_source)
        self.assertLess(
            builder_source.index("String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason"),
            builder_source.index("boundaryInputNetByPin.put"),
        )
        self.assertIn("String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason", apply_source)
        self.assertLess(
            apply_source.index("String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason"),
            apply_source.index("ECOTools.connectNet(design, cloneCell"),
        )
        for predicate in ("staticLike", "clockLike", "controlLike", "fixedRoute"):
            self.assertIn(predicate, helper_source)
        self.assertIn("CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS", helper_source)

    def test_clustered_replication_apply_rejects_broad_control_sources_before_mutation(self) -> None:
        edit_source = java_worker_sources()

        apply_source = function_body(edit_source, "public String clusteredReplicationApply")
        safety_source = function_body(
            edit_source,
            "private static SourceSafetyEvidence sourceSafetyEvidence",
        )
        source_object_source = function_body(
            edit_source,
            "private Map<String, Object> sourceObject",
        )

        self.assertIn("controlLike(sourceNet.getName())", safety_source)
        self.assertIn("recoveredOriginalSinks.logicalPins", safety_source)
        self.assertIn("isControlLogicalSinkPin", safety_source)
        self.assertIn("dominant control-pin sink set", safety_source)
        self.assertLess(
            apply_source.index("sourceSafetyEvidence"),
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
        )
        self.assertNotIn('source.put("is_broad_control", false)', source_object_source)
        self.assertIn('source.put("is_broad_control", changes.sourceIsBroadControl)', source_object_source)

    def test_ff_driver_source_classifier_rejects_control_classes_before_mutation(self) -> None:
        edit_source = java_worker_sources()

        plan_source = function_body(
            edit_source,
            "private static String planClusteredReplicationCandidate",
        )
        apply_source = function_body(edit_source, "public String clusteredReplicationApply")
        classifier_source = function_body(
            edit_source,
            "private static FfSourceClassEvidence ffSourceClassEvidence",
        )
        proof_source = function_body(
            edit_source,
            "private Map<String, Object> preApplyAdmissionProof",
        )

        for classification in (
            "state_or_fsm_driver",
            "valid_ready_protocol_driver",
            "enable_or_control_driver",
            "reset_or_clock_like_driver",
            "unknown_control_risk",
        ):
            self.assertIn(classification, classifier_source)
        for reason in (
            "pre_apply_state_or_fsm_source",
            "pre_apply_valid_protocol_source",
            "pre_apply_control_enable_source",
            "pre_apply_reset_or_clock_like_source",
            "pre_apply_unknown_control_risk",
        ):
            self.assertIn(reason, classifier_source)
        self.assertIn("ffSourceClassEvidence(sourceNet, sourceCell, null)", plan_source)
        self.assertIn("ffSourceClassEvidence(sourceNet, sourceCell, recovered)", plan_source)
        self.assertIn("ffSourceClassEvidence(", apply_source)
        self.assertIn('"ff_source_classification"', proof_source)
        self.assertIn('"source_classification_name_hits"', proof_source)

    def test_name_only_source_suspicion_is_soft_when_structural_proof_is_clean(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        ff_classifier = java_source("edit", "ff", "FfSourceClassifier.java")
        lut_classifier = java_source("edit", "lut", "LutSourceClassifier.java")
        short_classifier = java_source("edit", "shortcone", "ShortConeSourceClassifier.java")
        ff_scoring = java_source("edit", "ff", "FfReplicationScoring.java")
        lut_scoring = java_source("edit", "lut", "LutReplicationScoring.java")
        short_scoring = java_source(
            "edit", "shortcone", "ShortConeReplicationScoring.java"
        )
        suspicion_proof = java_source("edit", "SourceSuspicionProof.java")
        envelope_source = java_source("edit", "ReplicationCandidateEnvelope.java")

        for classifier_source in (ff_classifier, lut_classifier, short_classifier):
            self.assertIn("source_classification_name_only_suspicion", classifier_source)
            self.assertIn("source_classification_structural_hard_reject", classifier_source)
            self.assertIn("isNameOnlySuspicion", classifier_source)
            self.assertIn("isStructuralHardReject", classifier_source)
            self.assertIn("structurallyAdmissibleDataPath", classifier_source)

        self.assertIn("noStructuralControlOrProtocolSinkEvidence", ff_classifier)
        self.assertIn("source_classification_clean_data_sink_name_evidence", ff_classifier)
        self.assertIn("stateSinkNameCount == 0", ff_classifier)
        self.assertIn("protocolSinkNameCount == 0", ff_classifier)
        self.assertIn("enableSinkNameCount == 0", ff_classifier)
        self.assertIn("source_classification_structural_data_sink_proof", suspicion_proof)

        for scoring_source in (ff_scoring, lut_scoring, short_scoring):
            self.assertIn('"source_classification_structural_gate"', scoring_source)
            self.assertIn("PlannerAdmissionTier.MODEL_ELIGIBLE", scoring_source)
            self.assertIn("SourceSuspicionProof", scoring_source)
        self.assertIn('"name_only_control_suspicion"', suspicion_proof)

        for proof_key in (
            "SourceSuspicionProof",
            "source_suspicion_original_reason",
            "source_suspicion_kind",
            "source_suspicion_structural_status",
            "source_suspicion_can_downgrade_to_soft",
            "source_suspicion_soft_flags",
            "source_suspicion_hard_rejection_reason",
            "source_sink_pin_classes",
            "source_control_pin_sink_count",
            "source_boundary_proof_clean",
            "source_broad_control_dominance",
            "source_protocol_bundle_detected",
            "source_protocol_bundle_split",
            "name_only_state_suspicion",
            "name_only_valid_ready_suspicion",
            "name_only_protocol_suspicion",
            "source_suspicion_protocol_bundle_split",
        ):
            self.assertIn(proof_key, suspicion_proof)
        for proof_key in (
            "source_suspicion_original_reason",
            "source_suspicion_kind",
            "source_suspicion_structural_status",
            "source_suspicion_can_downgrade_to_soft",
            "source_suspicion_soft_flags",
            "source_suspicion_hard_rejection_reason",
            "source_sink_pin_classes",
            "source_control_pin_sink_count",
            "source_boundary_proof_clean",
            "source_broad_control_dominance",
            "source_protocol_bundle_detected",
            "source_protocol_bundle_split",
        ):
            self.assertIn(proof_key, suspicion_proof)

        self.assertIn("addNameOnlySourceSuspicionEvidence", cluster_source)
        self.assertIn("sourceClass.isStructuralHardReject()", cluster_source)
        self.assertIn("lutSourceClass.isStructuralHardReject()", cluster_source)
        self.assertIn("shortConeSourceClass.isStructuralHardReject()", cluster_source)
        self.assertIn("structurallyAdmissibleDataPath()", cluster_source)

    def test_sink_recovery_can_group_multiple_logical_sinks_behind_one_site_pin(self) -> None:
        edit_source = java_worker_sources()

        recovery_source = function_body(
            edit_source,
            "private static SinkRecoveryResult recoverLogicalSinkPinsAtSiteDetailed",
        )
        grouped_proof_source = function_body(
            edit_source,
            "private static Map<String, Object> groupedSinkProof",
        )
        recovered_source = class_body(edit_source, "private static final class RecoveredSinkSet")
        certificate_source = function_body(
            edit_source,
            "private Map<String, Object> preApplyAdmissionProof",
        )

        self.assertIn("okGrouped", recovery_source)
        self.assertIn("multi_logical_sink_behind_site_pin_grouped", grouped_proof_source)
        self.assertIn("strict_site_wire_edif_proof", grouped_proof_source)
        self.assertIn("physical_net_matches", grouped_proof_source)
        self.assertIn("logical_net_matches", grouped_proof_source)
        self.assertIn("groupedSinkProofs", recovered_source)
        self.assertIn('"grouped_sink_proofs"', certificate_source)

    def test_large_fanout_records_bounded_cluster_evidence_instead_of_blunt_cap(self) -> None:
        edit_source = java_worker_sources()

        plan_source = function_body(
            edit_source,
            "private static String planClusteredReplicationCandidate",
        )
        ff_plan_source = function_body(
            edit_source,
            "public static boolean collectPlanCandidatesForRecoveredSource",
        )
        large_source = function_body(
            edit_source,
            "private static Map<String, Object> largeFanoutEvidence",
        )
        summary_source = function_body(
            edit_source,
            "private Map<String, Object> ffSearchSummary",
        )

        self.assertIn("collectPlanCandidatesForRecoveredSource", plan_source)
        self.assertIn("largeFanoutEvidence", ff_plan_source)
        self.assertIn("large_fanout_sink_proof_exceeds_runtime_cap", ff_plan_source)
        self.assertIn("large_fanout_cluster_partition_found", large_source)
        self.assertIn("bounded_sample_and_cluster", large_source)
        self.assertIn("large_fanout_cluster_partition_found_count", summary_source)

    def test_ff_driver_fanout_uses_split_count_and_partial_router_repair(self) -> None:
        cluster_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "edit"
            / "ClusteredReplicationService.java"
        ).read_text(encoding="utf-8")
        ff_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "edit"
            / "ff"
            / "FfDriverFanoutReplication.java"
        ).read_text(encoding="utf-8")
        route_repair_file_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "edit"
            / "RouteRepair.java"
        ).read_text(encoding="utf-8")

        apply_source = function_body(cluster_source, "public String apply")
        precondition_source = ff_source
        route_repair_source = function_body(
            route_repair_file_source,
            "public static RwRouteRepairEvidence repairUnroutedPinsWithRwRoute",
        )

        self.assertIn("Math.max(2, plan.selectedReplicaCount + 1)", apply_source)
        self.assertIn("actionParams.onlyUseEmptySites", apply_source)
        self.assertIn("controlledFfClonePreconditionError", apply_source)
        self.assertIn("applyControlledFfCloneReplication", apply_source)
        self.assertIn("fallback_reason", apply_source)
        fallback_source = apply_source[
            apply_source.index("FanOutOptimization.cutFanOutOfRoutedNet") :
        ]
        self.assertLess(
            fallback_source.index("FanOutOptimization.cutFanOutOfRoutedNet"),
            fallback_source.index("repairFanoutUnroutedPinsWithRwRoute"),
        )
        self.assertIn("rapidwright_route_repair", apply_source)
        self.assertIn("PartialRouter.preprocess(design)", route_repair_source)
        self.assertIn("PartialRouter.getUnroutedPins(design)", route_repair_source)
        self.assertIn("PartialRouter.routeDesignPartialTimingDriven", route_repair_source)
        self.assertIn("PartialRouter.routeDesignPartialNonTimingDriven", route_repair_source)
        self.assertIn("RwRouteRepairMode.TIMING_DRIVEN", route_repair_file_source)
        self.assertIn("ffGreenFanoutThreshold", ff_source)
        self.assertIn("DEFAULT_FF_GREEN_FANOUT_THRESHOLD = 4", ff_source)
        self.assertIn("DEFAULT_FF_MODEL_ELIGIBLE_MIN_FANOUT = 2", ff_source)
        self.assertIn("ffModelEligibleMinFanout", precondition_source)
        self.assertIn("green_threshold=", precondition_source)
        self.assertNotIn("observedFanout < minFanout", precondition_source)
        self.assertIn("unsupportedReplicationPrimitiveReason(plan, sourceCell)", apply_source)
        self.assertIn("unsafeReplicationSourceNet(sourceNet)", apply_source)
        self.assertIn("siteEvidenceError", precondition_source)

    def test_ff_driver_try_then_prove_admits_only_local_lut_d_source(self) -> None:
        edit_source = java_worker_sources()

        assessment_source = function_body(
            edit_source,
            "private static ControlledFfPlanAssessment controlledFfPlanAssessment",
        )
        admission_source = function_body(
            edit_source,
            "public static boolean controlledFfSpeculativeLocalDAllowed",
        )
        precondition_source = function_body(
            edit_source,
            "private static String controlledFfClonePreconditionError",
        )

        self.assertIn("site_local_d_try_then_prove", assessment_source)
        self.assertIn("admitted_speculative", assessment_source)
        self.assertIn("plannerDecisionFromComponents", edit_source)
        self.assertIn('"local_lut_source".equals(classification)', admission_source)
        self.assertIn('"compound_ff_clone_required".equals(decision)', admission_source)
        self.assertNotIn('"local_mux_source".equals(classification)', admission_source)
        self.assertIn(
            "controlledFfSpeculativeLocalDAllowed(plannerScoreComponents, boundaryError)",
            precondition_source,
        )

    def test_ff_driver_feasibility_rejects_uncloneable_d_before_placement(self) -> None:
        edit_source = java_worker_sources()

        collect_source = function_body(
            edit_source,
            "public static boolean collectPlanCandidatesForRecoveredSource",
        )
        feasibility_source = function_body(
            edit_source,
            "private static FfFeasibility assessFfFeasibility",
        )
        boundary_source = function_body(
            edit_source,
            "public static BoundaryNetEvidence boundaryNetEvidenceWithoutTarget",
        )
        diagnostics_source = class_body(
            edit_source,
            "private static final class PlannerDiagnostics",
        )
        profile_source = class_body(
            edit_source,
            "private static final class PlanningRootCostProfile",
        )
        pre_placement_source = collect_source[
            : collect_source.index("cache.placementIndex")
        ]

        self.assertIn("cache.feasibility", pre_placement_source)
        self.assertIn("assessFfFeasibility", edit_source)
        self.assertIn("recordControlledFfFeasibility", pre_placement_source)
        self.assertIn("ff_feasibility_site_local_or_unrouted_d_boundary_not_cloneable", feasibility_source)
        self.assertIn('"local_lut_source".equals(dataSourceEvidence.get("classification"))', feasibility_source)
        self.assertIn('"compound_ff_clone_required".equals(', feasibility_source)
        self.assertIn("boundaryNetEvidenceWithoutTarget", feasibility_source)
        self.assertIn("BoundaryNetEvidence.fromNet", boundary_source)
        self.assertIn("controlledFfFeasibilityChecks", diagnostics_source)
        self.assertIn("controlledFfFeasibilityRejectionsByReason", diagnostics_source)
        self.assertIn('"ff_feasibility_check_count"', profile_source)
        self.assertIn('"ff_feasibility_rejection_reason"', profile_source)

    def test_replication_certificate_records_two_stage_proof(self) -> None:
        edit_source = java_worker_sources()

        certificate_source = function_body(
            edit_source,
            "private static Map<String, Object> replicationCertificate",
        )
        pre_apply_source = function_body(
            edit_source,
            "public static Map<String, Object> preApplyAdmissionProof",
        )
        change_set_source = class_body(edit_source, "private static final class ReplicationChangeSet")

        self.assertIn('"proof_stages"', certificate_source)
        self.assertIn("preApplyAdmissionProof", change_set_source)
        self.assertIn("postApplyTopologyProof", change_set_source)
        self.assertIn("physicalRepairProof", change_set_source)
        self.assertIn("post_apply_boundary_net_mismatch", change_set_source)
        self.assertIn("post_apply_sink_partition_mismatch", change_set_source)
        self.assertIn("copyPlannerScoreEvidence", pre_apply_source)
        self.assertIn('"full_topology_score"', pre_apply_source)
        self.assertIn('"large_fanout_moved_sink_count"', pre_apply_source)

    def test_large_fanout_noncritical_ff_split_is_hard_rejected_before_sandbox(self) -> None:
        edit_source = java_worker_sources()

        planner_start = edit_source.index("String physicalBenefitRejection")
        planner_source = edit_source[
            planner_start
            : edit_source.index("ffCandidates.add(new FfReplicationPlanCandidate", planner_start)
        ]
        rejection_source = function_body(
            edit_source,
            "private static String controlledFfPhysicalBenefitRejectionReason",
        )
        message_source = function_body(
            edit_source,
            "private static String controlledFfPhysicalBenefitRejectionMessage",
        )

        self.assertIn("controlledFfPhysicalBenefitRejectionReason(score)", planner_source)
        self.assertIn("diagnostics.rejectControlledFfCandidate", planner_source)
        self.assertIn("continue", planner_source)
        self.assertIn("large_fanout_boundary_cost_dominates_q_savings", rejection_source)
        self.assertIn("critical_sink_not_moved_for_large_fanout", rejection_source)
        self.assertIn("critical_sink_replica_not_closer", rejection_source)
        self.assertIn("clone_count_overhead_too_high", rejection_source)
        self.assertIn("ff_driver_planner_decision", rejection_source)
        self.assertIn("hard_rejection_reason", rejection_source)
        self.assertIn("large_fanout_borderline_geometry", rejection_source)
        self.assertIn("large_fanout_clone_count_overhead", rejection_source)
        self.assertIn("markHardPhysicalReject", rejection_source)
        self.assertIn('return "critical_sink_not_moved_for_large_fanout"', rejection_source)
        self.assertNotIn("large_fanout_load_relief_without_critical_sink_move", rejection_source)
        self.assertNotIn("path_impact_proof_kind", rejection_source)
        self.assertNotIn("KIND_MISSING", rejection_source)
        self.assertIn("markPhysicalBenefitSoftFlag", rejection_source)
        self.assertIn("legacy_ff_soft_rejection_reasons", edit_source)
        self.assertIn('"ff_no_path_impact_proof"', rejection_source)
        self.assertIn('return "ff_no_path_impact_proof"', rejection_source)
        for softened_reason in (
            "critical_sink_replica_not_closer",
            "clone_count_overhead_too_high",
            "large_fanout_boundary_cost_dominates_q_savings",
        ):
            self.assertNotIn(f'return "{softened_reason}"', rejection_source)
        self.assertIn("critical_sink_moved_to_replica", rejection_source)
        self.assertIn("marginal_route_reduction_per_replica", message_source)
        self.assertIn('"bounded_full_partition_proof"', rejection_source)
        self.assertIn("movedFraction <= 0.05", rejection_source)
        self.assertIn("routeReduction < 0.02", rejection_source)
        self.assertIn("fullScore < 0.08", rejection_source)
        self.assertIn("boundaryCost >= 1.25", rejection_source)
        self.assertIn("large_fanout_full_sink_count", message_source)
        self.assertIn("PlannerAdmissionTier.MODEL_ELIGIBLE", edit_source)
        self.assertIn("PlannerAdmissionTier.HARD_REJECT", edit_source)
        self.assertIn("FfReplicationPlanCandidate.structuralRanked(ffCandidates)", edit_source)
        self.assertIn("StructuralRanker.putStructuralRankEvidence", edit_source)
        self.assertIn('"tactic_local_structural_rank"', edit_source)

    def test_ff_partitions_are_oriented_to_move_critical_sink_before_scoring(self) -> None:
        sink_partition_source = java_source("edit", "SinkPartitioning.java")
        ff_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        ff_scoring_source = java_source("edit", "ff", "FfReplicationScoring.java")
        ff_applier_source = java_source("edit", "ff", "FfControlledCloneApplier.java")
        placement_source = java_source("edit", "PlacementSearch.java")

        orientation_source = function_body(
            sink_partition_source,
            "public SinkPartitionPlan orientCriticalSinkToSingleReplica",
        )
        collection_source = function_body(
            ff_source,
            "public static boolean collectPlanCandidatesForRecoveredSource",
        )
        helper_source = function_body(
            ff_source,
            "private static List<SinkPartitionPlan> orientFfPartitionsForCriticalSink",
        )
        method_contract_source = function_body(
            ff_source,
            "private static String ffProductionApplyMethodContract",
        )
        precondition_source = function_body(
            ff_applier_source,
            "public static String controlledFfClonePreconditionError",
        )
        boundary_connect_source = function_body(
            ff_applier_source,
            "private static void connectControlledFfBoundaryPin",
        )
        ff_target_pin_source = function_body(
            placement_source,
            "private static List<String> ffTargetPhysicalPinsForLogicalPin",
        )
        pin_compatibility_source = function_body(
            placement_source,
            "private static PinCompatibility pinCompatibility",
        )

        self.assertIn("orientCriticalSinkToSingleReplica", helper_source)
        self.assertLess(
            collection_source.index("orientFfPartitionsForCriticalSink(ffPartitions)"),
            collection_source.index("boolean largeFanout"),
        )
        self.assertIn("seen.add(oriented.partitionKey())", helper_source)
        self.assertIn("originalGroupPins.contains(criticalSinkPin)", orientation_source)
        self.assertIn("replicaGroupPinSets.size() != 1", orientation_source)
        self.assertIn("List.of(originalGroupPins)", orientation_source)
        self.assertIn("replicaGroupPinSets.get(0)", orientation_source)
        self.assertIn("criticalSinkOrientationSwapped", sink_partition_source)
        self.assertIn("public boolean criticalSinkOrientationSwapped()", sink_partition_source)
        self.assertIn("oriented.atomicPartitionError() == null ? oriented : this", orientation_source)
        self.assertIn('"ff_partition_orientation"', ff_scoring_source)
        self.assertIn('"critical_sink_to_replica"', ff_scoring_source)
        self.assertIn('"ff_partition_swapped_for_path_impact"', ff_scoring_source)
        self.assertIn("ffControlledPreApplyAdmission(candidate)", method_contract_source)
        self.assertLess(
            method_contract_source.index("ffControlledPreApplyAdmission(candidate)"),
            method_contract_source.index('"fanout_optimization_cut_fanout_v1"'),
        )
        self.assertNotIn("!candidate.actionParams.onlyUseEmptySites", method_contract_source)
        self.assertNotIn("requires empty target sites", precondition_source)
        self.assertLess(
            boundary_connect_source.index("connectedNetNameStrict"),
            boundary_connect_source.index("boundaryNet.connect(replicaCell, logicalPinName)"),
        )
        self.assertIn("boundaryNet.getName().equals(physicalNetName)", boundary_connect_source)
        self.assertIn("ffTargetDataSitePin(logicalPin, targetBel)", ff_target_pin_source)
        self.assertIn("ffDataSitePinRequirement(requirement)", pin_compatibility_source)
        self.assertIn("netFromSitePin(siteInst, requirement.physicalPin)", pin_compatibility_source)

    def test_ff_partitions_and_placements_are_ranked_before_assessment(self) -> None:
        edit_source = java_worker_sources()
        ff_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")

        collect_source = function_body(
            ff_source,
            "public static boolean collectPlanCandidatesForRecoveredSource",
        )
        target_alternatives_source = function_body(
            ff_source,
            "private static List<List<PlacementTarget>> ffPlacementFrontierTargetAlternatives",
        )
        partition_rank_source = function_body(
            ff_source,
            "private static List<SinkPartitionPlan> rankFfPartitionsForAssessment",
        )
        placement_rank_source = function_body(
            ff_source,
            "private static List<List<PlacementTarget>> orderFfPlacementAlternativesForAssessment",
        )
        partition_evidence_source = function_body(
            ff_source,
            "private static Map<String, Object> ffPartitionOrderingEvidence",
        )
        placement_evidence_source = function_body(
            ff_source,
            "private static Map<String, Object> ffPlacementOrderingEvidence",
        )
        summary_source = function_body(
            edit_source,
            "private Map<String, Object> ffSearchSummary",
        )

        self.assertIn("rankFfPartitionsForAssessment", collect_source)
        self.assertLess(
            collect_source.index("rankFfPartitionsForAssessment"),
            collect_source.index("cache.placementIndex"),
        )
        self.assertLess(
            collect_source.index("ffPlacementOrderingEvidence"),
            collect_source.index("cache.assessment"),
        )
        self.assertIn("orderFfPlacementAlternativesForAssessment", target_alternatives_source)
        self.assertIn("ffPartitionOrderingScore", partition_rank_source)
        self.assertIn("ffPlacementOrderingScore", placement_rank_source)
        self.assertIn("ff_partition_ordering_policy", partition_evidence_source)
        self.assertIn("cheap_fmax_impact_v1", ff_source)
        self.assertIn("ff_partition_rank", partition_evidence_source)
        self.assertIn("ff_placement_ordering_policy", placement_evidence_source)
        self.assertIn("cheap_quality_before_assessment_v1", ff_source)
        self.assertIn("ff_placement_pre_assessment_rank", placement_evidence_source)
        self.assertIn('"ff_partition_ordering_policy"', summary_source)
        self.assertIn('"ff_placement_ordering_policy"', summary_source)

    def test_ff_streaming_and_exact_plan_dedupe_are_value_based(self) -> None:
        edit_source = java_worker_sources()
        ff_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")

        collect_source = function_body(
            ff_source,
            "public static boolean collectPlanCandidatesForRecoveredSource",
        )
        streaming_decision_source = function_body(
            ff_source,
            "private static FfStreamingDecision ffStreamingStopDecision",
        )
        summary_source = function_body(
            edit_source,
            "private Map<String, Object> ffSearchSummary",
        )

        self.assertIn("best_first_value_threshold_v1", ff_source)
        self.assertIn("retainedExactPlanKeys", collect_source)
        self.assertIn("recordControlledFfExactDuplicatePlanDeduped", collect_source)
        self.assertLess(
            collect_source.index("recordControlledFfExactDuplicatePlanDeduped"),
            collect_source.index("validPlacementCandidates.add"),
        )
        self.assertIn("ff_streaming_stopped", summary_source)
        self.assertIn("ff_streaming_stop_reason", edit_source)
        self.assertIn("ff_exact_duplicate_plan_deduped_count", summary_source)
        self.assertIn("ff_exact_duplicate_plan_deduped_count", edit_source)
        self.assertIn("ffPlacementOrderingScore", streaming_decision_source)
        self.assertIn("frontierMetric(candidate, \"ff_placement_pre_assessment_score\")", streaming_decision_source)
        self.assertIn("nextScore < threshold", streaming_decision_source)
        self.assertNotIn("assessedAlternativeCount >= cap", streaming_decision_source)

        self.assertIn("sourceCellName", ff_source)
        self.assertIn("sourceNetName", ff_source)
        self.assertIn("driverPin", ff_source)
        self.assertIn("partition.partitionKey()", ff_source)
        self.assertIn("replicas=", ff_source)
        self.assertIn("ReplicationCandidateEnvelope.placementTieBreaker", ff_source)
        self.assertIn("productionApplyMethod", ff_source)

    def test_ff_planning_cache_is_request_local_and_reported(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        ff_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        collect_source = function_body(
            ff_source,
            "public static boolean collectPlanCandidatesForRecoveredSource",
        )
        cache_source = class_body(ff_source, "public static final class FfPlanningCache")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )
        diagnostics_source = class_body(cluster_source, "private static final class PlannerDiagnostics")
        summary_source = function_body(
            cluster_source,
            "private Map<String, Object> ffSearchSummary",
        )

        self.assertIn("public static final class FfPlanningCache", ff_source)
        self.assertIn("new FfDriverFanoutReplication.FfPlanningCache()", planner_source)
        self.assertIn("ffPlanningCache", planner_source)
        self.assertIn("cache.feasibility", collect_source)
        self.assertIn("cache.placementIndex", collect_source)
        self.assertIn("cache.placementAlternatives", collect_source)
        self.assertIn("cache.assessment", collect_source)
        self.assertIn("source_feasibility_hits", cache_source)
        self.assertIn("placement_index_hits", cache_source)
        self.assertIn("plan_assessment_hits", cache_source)
        self.assertIn("diagnostics.recordFfCache(ffPlanningCache.toMap())", planner_source)
        self.assertIn("private Map<String, Object> ffCacheSummary", diagnostics_source)
        self.assertIn("private void recordFfCache", diagnostics_source)
        self.assertIn('"ff_cache"', summary_source)

    def test_ff_root_feedback_influences_planning_rank_without_sandbox_coupling(self) -> None:
        cluster_source = java_source("edit", "ClusteredReplicationService.java")
        feedback_source = class_body(cluster_source, "private static final class PlanningRootFfFeedback")
        root_source = class_body(cluster_source, "private static final class PlanningRoot {")
        selector_source = class_body(cluster_source, "private static final class PlanningRootSelector {")
        planner_source = function_body(
            cluster_source,
            "private static String planClusteredReplicationCandidate",
        )
        compare_source = function_body(cluster_source, "private static int comparePlanningRoots")

        self.assertIn("cheap_source_sink_ff_feasibility_hint_v1", cluster_source)
        self.assertIn("PlanningRootFfFeedback.from", selector_source)
        self.assertIn("Design design", selector_source)
        self.assertIn("List<String> allowedReplicationTypes", selector_source)
        self.assertIn("sourceSupportedFf", feedback_source)
        self.assertIn("sourceNetDataLike", feedback_source)
        self.assertIn("criticalDataSinkCandidate", feedback_source)
        self.assertIn("supported_ff_data_root_with_near_critical_sink", feedback_source)
        self.assertIn("source_net_not_data_like", feedback_source)
        self.assertIn("score += ffFeedback.scoreAdjustment", root_source)
        self.assertIn('"planning_root_ff_feedback_status"', root_source)
        self.assertIn('"planning_root_ff_feedback_reason"', root_source)
        self.assertIn("PlanningRootSelector.select(\n            design,", planner_source)
        self.assertLess(
            compare_source.index("touchesPathIndexOne"),
            compare_source.index("cheapScore"),
        )
        self.assertLess(
            compare_source.index("touchesTrueWorstPath"),
            compare_source.index("cheapScore"),
        )
        self.assertNotIn("clusteredSandboxGlobalCandidateCap", feedback_source + selector_source)
        self.assertNotIn("clusteredSandboxEnabled", feedback_source + selector_source)

    def test_clustered_replication_apply_proves_source_driver_pin_before_mutation(self) -> None:
        edit_source = java_worker_sources()

        driver_source = function_body(
            edit_source,
            "private static String validateReplicationSourceDriver",
        )

        self.assertIn("LogicalPin.from(plan.driverPin)", driver_source)
        self.assertIn("!driverPin.cellName.equals(plan.sourceCellName)", driver_source)
        self.assertIn("outputPinNameForCell(sourceCell)", driver_source)
        self.assertIn("!driverPin.pinName.equals(expectedOutputPin)", driver_source)
        self.assertIn("connectedNetNameStrict", driver_source)
        self.assertIn("!plan.sourceNetName.equals(drivenNet)", driver_source)
        self.assertIn("sourceNet.getSource()", driver_source)
        self.assertIn("sourceCell.getSiteInst()", driver_source)

    def test_java_replication_apply_compares_request_and_embedded_plan_contract(self) -> None:
        edit_source = java_worker_sources()

        plan_source = class_body(edit_source, "private static final class ReplicationApplyPlan")
        contract_source = function_body(edit_source, "private String contractError")

        self.assertIn('requiredStringField(planJson, "action_id")', plan_source)
        self.assertIn('requiredObjectField(planJson, "source_checkpoint_identity")', plan_source)
        self.assertIn('requiredObjectField(planJson, "normalized_action_params")', plan_source)
        self.assertIn('requiredObjectField(planJson, "selected_planner_caps")', plan_source)
        self.assertIn("sourceCheckpointIdentity.sameIdentity", contract_source)
        self.assertIn("normalizedActionParams.sameSemantics", contract_source)
        self.assertIn("selectedPlannerCaps.sameSemantics", contract_source)
        self.assertIn("replication_plan.action_id", contract_source)

    def test_java_replication_action_params_include_structural_budget_config(self) -> None:
        model_source = java_source("edit", "ReplicationModels.java")
        edit_source = java_worker_sources()
        validate_source = function_body(
            edit_source,
            "private static void validateReplicationActionParams",
        )

        for field in (
            "timing_estimate_enabled",
            "timing_estimate_use_for_pruning",
            "timing_estimate_strong_unfavorable_margin_ps",
            "timing_estimate_max_boundary_to_output_ratio",
            "timing_estimate_geometry_slack_ratio",
            "timing_estimate_pruning_mode",
            "planning_root_generation_policy",
            "clustered_sandbox_enabled",
            "clustered_sandbox_worker_count",
            "clustered_sandbox_global_candidate_cap",
            "clustered_sandbox_probe_budget",
            "clustered_sandbox_close_relief_ratio",
            "clustered_sandbox_safer_destination_relief_ratio",
            "lut_min_moved_sink_fraction",
            "lut_min_moved_sinks_per_replica",
            "lut_boundary_benefit_gate_mode",
            "ff_green_fanout_threshold",
            "ff_model_eligible_min_fanout",
            "ff_large_fanout_benefit_gate_mode",
            "ff_placement_frontier_cap_per_partition",
            "short_cone_benefit_gate_mode",
            "short_cone_min_marginal_benefit_per_replica",
            "load_relief_path_impact_enabled",
            "load_relief_min_route_span_reduction",
            "load_relief_min_fanout_drop",
            "load_relief_min_moved_branch_outlier_score",
            "load_relief_requires_timing_model",
            "short_cone_model_positive_cap_bump_enabled",
            "short_cone_model_positive_cap_bump_max_extra_replicas",
            "short_cone_model_positive_cap_bump_min_benefit_ps",
            "short_cone_model_positive_cap_bump_max_candidates",
        ):
            self.assertIn(field, model_source)
            self.assertIn(field, validate_source)

        for old_field in (
            "timing_estimate_max_candidates",
            "timing_estimate_use_for_ranking",
            "cross_tactic_incomplete_timing_fallback_penalty",
            "cross_tactic_model_eligible_rank_penalty",
            "cross_tactic_changed_cell_rank_penalty",
            "cross_tactic_changed_net_rank_penalty",
            "equivalent_driver_post_rewire_" + "sandbox_enabled",
        ):
            self.assertNotIn(old_field, model_source)
            self.assertNotIn(old_field, validate_source)

        self.assertIn("timingEstimateEnabled", model_source)
        self.assertIn("lutMinMovedSinkFraction", model_source)
        self.assertIn("ffGreenFanoutThreshold", model_source)
        self.assertIn("shortConeMinMarginalBenefitPerReplica", model_source)
        self.assertIn("loadReliefPathImpactEnabled", model_source)
        self.assertIn("shortConeModelPositiveCapBumpEnabled", model_source)
        self.assertIn("clusteredSandboxGlobalCandidateCap", model_source)
        self.assertIn("JsonSupport.requiredDoubleField", model_source)
        self.assertIn("Double.isFinite", validate_source)
        self.assertIn('List.of("strong_only", "boundary_hard", "score_only")', validate_source)
        self.assertIn("timing_estimate_param_fields", edit_source)
        self.assertIn("planning_root_param_fields", edit_source)
        self.assertIn("clustered_sandbox_param_fields", edit_source)
        self.assertIn("scoring_threshold_param_fields", edit_source)

    def test_generic_sandbox_package_is_tactic_agnostic_and_wired_as_final_chooser(self) -> None:
        sandbox_root = JAVA_RW_ROOT / "sandbox"
        expected_files = {"SandboxEditPlan.java", "SandboxRequest.java", "SandboxResult.java", "SandboxMeasurement.java", "SandboxComparator.java", "SandboxRunner.java", "SandboxWorker.java", "SandboxEditApplier.java", "SandboxTimingMeasurement.java", "SandboxTimingIntent.java", "SandboxPlanProvider.java", "SandboxRepairScopeAudit.java", "SandboxAffectedPathResolver.java", "SandboxResolvedPathProbe.java", "SandboxProbeCoverageSummary.java", "BurdenProbePath.java", "PathPinRemap.java", "NetRemap.java", "SandboxAffectedBranchSeed.java", "SandboxAffectedBranchKind.java", "CellCloneOp.java", "CellPlaceOp.java", "ControlledFfCloneOp.java", "PinDisconnectOp.java", "PinConnectOp.java", "SinkMoveOp.java", "NetCreateOp.java", "NetUnrouteOp.java", "NetFanoutCutOp.java", "RouteRepairScopeSpec.java"}
        actual_files = {path.name for path in sandbox_root.glob("*.java")}
        self.assertTrue(expected_files.issubset(actual_files))
        sandbox_source = "\n".join(path.read_text(encoding="utf-8") for path in sorted(sandbox_root.glob("*.java")))
        context_source = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted((JAVA_RW_ROOT / "context").glob("*.java"))
        )

        self.assertIn("package com.fpl26.rw.sandbox;", sandbox_source)
        self.assertIn("package com.fpl26.rw.context;", context_source)
        self.assertIn("record WorkerCriticalPath", context_source)
        self.assertIn("record WorkerCriticalPathSegment", context_source)
        self.assertIn("record WorkerTimingContext", context_source)
        self.assertIn("critical_paths", context_source)
        self.assertIn("net_source_pins", context_source)
        self.assertIn("net_sink_pins", context_source)
        for record_name in ("CellCloneOp", "CellPlaceOp", "ControlledFfCloneOp", "PinDisconnectOp", "PinConnectOp", "SinkMoveOp", "NetCreateOp", "NetUnrouteOp", "NetFanoutCutOp", "RouteRepairScopeSpec", "BurdenProbePath", "PathPinRemap", "NetRemap", "SandboxAffectedBranchSeed", "SandboxTimingIntent", "SandboxEditPlan", "SandboxRequest", "SandboxMeasurement", "SandboxResult"):
            self.assertIn(f"record {record_name}", sandbox_source)
        self.assertIn("interface SandboxPlanProvider", sandbox_source)
        self.assertIn("FfControlledCloneApplier.applyControlledFfCloneReplication", sandbox_source)
        self.assertIn("controlledFfClones", sandbox_source)
        for forbidden_import in ("com.fpl26.rw.edit.lut", "com.fpl26.rw.edit.shortcone", "com.fpl26.rw.edit.equivalent"):
            self.assertNotIn(forbidden_import, sandbox_source)
        self.assertNotIn("Timing" + "EstimateService", sandbox_source)
        self.assertNotIn("getWorstSlack", sandbox_source)
        for stale_name in (
            "physical_diff_probe_union",
            "SandboxPhysicalSnapshot",
            "SandboxPhysicalDiff",
            "SandboxDesignCache",
            "DesignCache",
            "getMaxDelayPath",
            "getMaxDelay",
            "bounded_relief_burden",
            "bounded_ensemble",
            "selectedPathTouchedEdit",
            '"selected_path_touched_edit"',
            "sandbox_vivado_skeleton_worst_delay_ps",
        ):
            self.assertNotIn(stale_name, sandbox_source)

        runner_source = java_source("sandbox", "SandboxRunner.java")
        worker_source = java_source("sandbox", "SandboxWorker.java")
        timing_source = java_source("sandbox", "SandboxTimingMeasurement.java")
        comparator_source = java_source("sandbox", "SandboxComparator.java")

        self.assertIn("Executors.newFixedThreadPool(workerCount)", runner_source)
        self.assertIn("runParallel", runner_source)
        self.assertIn("candidateOrder", runner_source)
        self.assertIn("SandboxComparator.chooseWinner", runner_source)
        self.assertIn("DESIGN_READ_LOCK", worker_source)
        self.assertIn("synchronized (DESIGN_READ_LOCK)", worker_source)
        self.assertIn("Design.readCheckpoint(originalDcp)", worker_source)
        self.assertIn("RouteRepair.repairUnroutedPinsOnSelectedNetsWithRwRoute", worker_source)
        self.assertIn("SandboxTimingIntent", sandbox_source)
        self.assertIn("List<WorkerCriticalPath> criticalPaths", sandbox_source)
        for intent_field in (
            "affectedNetNames",
            "reroutedNetNames",
            "movedCellNames",
            "movedPinNames",
            "movedSinkPinNames",
            "createdOrDestinationNetNames",
            "burdenedExistingNetNames",
            "boundaryNetNames",
            "burdenProbePaths",
            "burdenProbeSinkPinNames",
            "pathPinRemaps",
            "netRemaps",
        ):
            self.assertIn(intent_field, sandbox_source)
        self.assertIn("bounded_affected_path_full_probe_worst_rw_delay", timing_source)
        self.assertIn("getTimingEdgeOfPath", timing_source)
        self.assertIn("getSiteWireNameFromLogicalPin", timing_source)
        self.assertIn("safeSiteWireName", timing_source)
        self.assertIn("normalizeSitePinName", timing_source)
        self.assertIn("new TimingManager(", timing_source)
        self.assertIn("RWRouteConfig", timing_source)
        self.assertNotIn("getMaxDelayPath", timing_source)
        self.assertIn("delayPs(edges)", timing_source)
        self.assertIn("SandboxAffectedPathResolver.resolve", timing_source)
        self.assertIn("SandboxResolvedPathProbe", timing_source)
        self.assertIn("selectResolvedProbes", timing_source)
        self.assertIn("resolveTimingNetsForResolvedProbes", timing_source)
        self.assertIn("coverageSummaryWithTiming", timing_source)
        self.assertNotIn("selectBurdenProbes(design", timing_source)
        self.assertNotIn("selectDownstreamProbes(design", timing_source)
        self.assertNotIn("pathTouchesAnchors", timing_source)
        self.assertIn("resolution hints", sandbox_source)
        self.assertIn("must not be used as candidate-specific path filters", sandbox_source)
        self.assertNotIn("boundedWorstBranchDelayPs", timing_source)
        self.assertNotIn("model.calcDelay(source, sink, net)", timing_source)
        self.assertNotIn("vivado_baseline_delay", timing_source)
        self.assertNotIn("datapathDelayNs() +", timing_source)
        self.assertNotIn("bounded_affected_net_timing_model_worst_branch", timing_source)
        self.assertNotIn("bounded_critical_corridor_timing_graph_max_path", timing_source)
        self.assertIn("affected_path_timing_unavailable", timing_source)
        self.assertIn('"sandbox_score_ps"', sandbox_source)
        self.assertIn('"sandbox_worst_full_path_probe_delay_ps"', sandbox_source)
        self.assertNotIn('"sandbox_vivado_skeleton_worst_delay_ps"', sandbox_source)
        self.assertNotIn('"sandbox_worst_rw_path_delay_ps"', sandbox_source)
        self.assertNotIn('"sandbox_worst_ensemble_delay_ps"', sandbox_source)
        self.assertIn('"sandbox_relief_worst_delay_ps"', sandbox_source)
        self.assertIn('"sandbox_burden_worst_delay_ps"', sandbox_source)
        self.assertIn('"burden_probe_count"', sandbox_source)
        self.assertIn('"worst_path_kind"', sandbox_source)
        self.assertIn('"noop_worst_rw_delay_ps"', sandbox_source)
        self.assertIn('"edit_worst_rw_delay_ps"', sandbox_source)
        self.assertIn('"noop_score_ps"', sandbox_source)
        self.assertIn('"best_edit_score_ps"', sandbox_source)
        self.assertIn('"sandbox_delta_ps"', sandbox_source)
        self.assertIn('"sandbox_timing_mode"', sandbox_source)
        self.assertIn('"sandbox_timing_status"', sandbox_source)
        self.assertIn('"selected_path_indices"', sandbox_source)
        self.assertIn('"resolved_path_count"', sandbox_source)
        self.assertIn('"unresolved_segment_count"', sandbox_source)
        self.assertNotIn('"selected_path_touched_edit"', sandbox_source)
        self.assertIn('"cap_status"', sandbox_source)
        self.assertNotIn('"sandbox_corridor_status"', sandbox_source)
        self.assertNotIn('"destination_or_new_net_fanout"', sandbox_source)
        self.assertIn('"failure_classification"', sandbox_source)
        self.assertIn('"started_at_epoch_ms"', sandbox_source)
        self.assertIn('"ended_at_epoch_ms"', sandbox_source)
        self.assertIn('"duration_ms"', sandbox_source)
        self.assertIn('"execution_mode"', sandbox_source)
        self.assertIn('"parallel_candidate_count"', sandbox_source)
        self.assertNotIn("TIMING_MANAGER_MAX_NET_FANOUT_GUARD", timing_source)
        self.assertNotIn("sandbox_rw_" + "timing_high_fanout_guard", timing_source)
        self.assertIn("worker.measureOriginal(", runner_source)
        self.assertIn("worker.runEdit(", runner_source)
        self.assertIn('SandboxEditPlan.noop("original_noop", sharedIntent)', runner_source)
        self.assertIn("sharedBatchAffectedBranchSeeds", runner_source)
        self.assertIn("mergeBatchAffectedBranchSeeds", runner_source)
        self.assertIn("sharedBatchTimingIntent", runner_source)
        self.assertIn("mergeBatchTimingIntent", runner_source)
        self.assertNotIn('"original_noop|"', runner_source)
        self.assertIn("completeAndRouted", comparator_source)
        self.assertIn("comparisonGroupId", sandbox_source)
        self.assertIn("sharedNoop", comparator_source)
        self.assertIn("completeEdits", comparator_source)
        self.assertNotIn("pairsByComparisonGroup", comparator_source)
        self.assertIn("Integer.compare(left.candidateOrder(), right.candidateOrder())", comparator_source)
        self.assertNotIn("candidateId().compareTo", comparator_source)
        self.assertIn("deltaPs", comparator_source)
        self.assertIn("affected_path_noop_winner", comparator_source)
        self.assertNotIn("bounded_ensemble", comparator_source)
        self.assertIn("STATUS_INCONCLUSIVE", sandbox_source)

        repair_audit_source = java_source("sandbox", "SandboxRepairScopeAudit.java")
        affected_resolver_source = java_source("sandbox", "SandboxAffectedPathResolver.java")
        affected_kind_source = java_source("sandbox", "SandboxAffectedBranchKind.java")
        coverage_source = java_source("sandbox", "SandboxProbeCoverageSummary.java")
        self.assertIn("VIVADO_SIBLING_CRITICAL_PATH", affected_kind_source)
        self.assertIn("EDIT_FAMILY_SIBLING_PATH", affected_kind_source)
        self.assertIn("addSiblingReserveProbes", affected_resolver_source)
        self.assertIn("indexedFamilyKey", affected_resolver_source)
        self.assertIn("siblingPathReserve", coverage_source)
        self.assertIn("siblingPerFamilyCap", coverage_source)
        self.assertIn("siblingPerEndpointCap", coverage_source)
        self.assertNotIn("Design ", affected_resolver_source)
        self.assertNotIn("getNets()", affected_resolver_source)
        self.assertIn("SandboxRepairScopeAudit.capture", worker_source)
        self.assertIn("SandboxRepairScopeAudit.auditAfterRepair", worker_source)
        self.assertIn("routeRepairEvidenceWithAudit", worker_source)
        self.assertIn('"repair_scope_audit"', worker_source)
        self.assertIn("withAuditSeeds", worker_source)
        self.assertIn("plan.withAffectedBranchSeeds", worker_source)
        self.assertIn("REPAIR_SCOPE_BRANCH", repair_audit_source)
        self.assertIn("pipChanged", repair_audit_source)
        self.assertIn("pipDigest", repair_audit_source)
        self.assertIn("unrouted_pins_before", repair_audit_source)
        self.assertIn("unrouted_pins_after", repair_audit_source)
        self.assertIn("MAX_CHANGED_BRANCH_SEEDS_PER_NET", repair_audit_source)
        self.assertNotIn("design.getNets()", repair_audit_source)
        self.assertIn("for (String netName : scopeNetNames)", repair_audit_source)

        selector_source = java_source("edit", "ReplicationCandidateEnvelope.java")
        consideration_source = java_source("edit", "FinalConsiderationSetBuilder.java")
        clustered_candidate_source = java_source("edit", "ClusteredCandidate.java")
        edit_plan_source = java_source("sandbox", "SandboxEditPlan.java")
        service_source = java_source("edit", "ClusteredReplicationService.java")
        lowering_source = java_source("edit", "SandboxPlanLowering.java")
        clustered_sandbox_factory_source = java_source("edit", "ClusteredSandboxEditPlanFactory.java")
        lut_planner_source = java_source("edit", "lut", "LutCellReplicationPlanner.java")
        short_cone_planner_source = java_source("edit", "shortcone", "ShortConeReplicationPlanner.java")
        ff_driver_source = java_source("edit", "ff", "FfDriverFanoutReplication.java")
        server_source = java_source("RwWorkerServer.java")
        candidate_group_feature_source = java_source("CandidateGroupFeatureService.java")
        candidate_group_split_source = candidate_group_sources()
        sandbox_production_source = "\n".join((sandbox_source, selector_source, service_source))
        for stale_name in (
            "physical_diff_probe_union",
            "SandboxPhysicalSnapshot",
            "SandboxPhysicalDiff",
            "SandboxDesignCache",
            "full_design_physical_diff",
            "bounded_ensemble",
            "selectedPathTouchedEdit",
            "sandbox_vivado_skeleton_worst_delay_ps",
        ):
            self.assertNotIn(stale_name, sandbox_production_source)

        self.assertIn('optionalObjectField(line, "timing_context")', server_source)
        self.assertIn("WorkerTimingContextParser.parse(request.timingContextJson)", server_source)
        self.assertIn("enrichCandidatePathGroups(request.paramsJson)", server_source)
        self.assertIn("CandidateGroupFeatureService", server_source)
        self.assertNotIn("getFeatureSnapshot", server_source)
        self.assertIn("clusteredReplicationPlan(request.paramsJson, timingContext)", server_source)
        self.assertIn("detourMovePlan(request.paramsJson, timingContext)", server_source)
        self.assertIn("public String enrichCandidatePathGroups(", candidate_group_feature_source)
        self.assertIn("candidate_group_count", candidate_group_split_source)
        self.assertNotIn('requiredArrayField(paramsJson, "contest_critical_paths")', candidate_group_split_source)
        self.assertIn("SandboxSelectionContext", selector_source)
        self.assertIn("SandboxRunner", selector_source)
        self.assertIn("new SandboxRequest(", selector_source)
        self.assertIn("context.originalDcp()", selector_source)
        self.assertIn("candidate.buildSandboxEditPlan", selector_source)
        self.assertIn("buildSandboxPoolLazily", selector_source)
        self.assertIn("SandboxCandidateEntry", selector_source)
        sandbox_selector_source = function_body(
            selector_source,
            "private static String selectPlanJsonWithSandbox",
        )
        self.assertIn("buildSandboxPoolLazily", sandbox_selector_source)
        self.assertIn("sandboxEntriesByCandidateId", sandbox_selector_source)
        self.assertNotIn("List<SandboxCandidateEntry> sandboxEntries = new ArrayList<>();", sandbox_selector_source)
        self.assertNotIn("buildSandboxPool(\n                sandboxEntries", sandbox_selector_source)
        self.assertNotIn("editPlanOperationKeys", selector_source)
        self.assertNotIn("sandboxFinalChooserEligible", selector_source)
        self.assertNotIn("PlannerAdmissionTier.VIVADO_ELIGIBLE.name().equals", selector_source)
        self.assertIn(
            "return !ReplicationModels.PlannerAdmissionTier.HARD_REJECT.name().equals(admissionTier);",
            selector_source,
        )
        self.assertIn("sandbox_deduped_candidates", consideration_source)
        self.assertIn("sandbox_omitted_tactic_leaders", consideration_source)
        self.assertIn('"planner_admission_tier"', consideration_source)
        self.assertIn("duplicate_sandbox_operation", consideration_source)
        self.assertIn("sandbox_global_cap_reached", consideration_source)
        self.assertIn("SandboxEntryResolver", consideration_source)
        self.assertIn("LazySandboxEntries", consideration_source)
        self.assertIn("resolveUnique", consideration_source)
        self.assertIn("selected.size() >= globalConsiderationCap", consideration_source)
        self.assertIn("dedupedCandidateRows.add", consideration_source)
        self.assertIn('"priority_family_diverse_candidate"', consideration_source)
        self.assertIn("fillLazyByFamilyDiversity", consideration_source)
        self.assertIn("fillLazyRawStructural", consideration_source)
        self.assertIn("plan.withCandidateId(candidateId)", clustered_candidate_source)
        self.assertIn("public String sandboxFamilyKey()", clustered_candidate_source)
        self.assertIn("public String sandboxOperationKeyHint()", clustered_candidate_source)
        self.assertIn("public SandboxEditPlan withCandidateId", edit_plan_source)
        self.assertNotIn("SandboxPlanLowering.fromPlanJson", selector_source)
        self.assertIn("clustered_sandbox_infrastructure_failure", selector_source)
        self.assertIn("clustered_sandbox_original_noop_wins", selector_source)
        self.assertIn("clustered_sandbox_affected_path_timing_unavailable", selector_source)
        self.assertIn("clustered_sandbox_affected_path_timing_tie", selector_source)
        self.assertIn("CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE", service_source)
        self.assertIn("CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS", service_source)
        self.assertIn("CLUSTERED_SANDBOX_AFFECTED_PATH_TIMING_UNAVAILABLE", service_source)
        self.assertIn("sandbox_rejection_evidence", service_source)
        self.assertIn("recordSandboxRejectionEvidence", service_source)
        self.assertIn('copySandboxEvidenceField(evidence, envelope, "final_consideration_candidate_count")', service_source)
        self.assertIn('copySandboxEvidenceField(evidence, envelope, "sandbox_deduped_candidates")', service_source)
        self.assertIn("sandbox_execution_mode", selector_source)
        self.assertIn("sandbox_executed", selector_source)
        self.assertIn("missing_or_invalid_timing_context", selector_source)
        self.assertIn("SandboxResult.STATUS_INCONCLUSIVE.equals(result.status())", selector_source)
        self.assertIn("WorkerTimingContext", selector_source)
        self.assertIn("sandbox_parallel_candidate_count", selector_source)
        self.assertIn("sandbox_decision_kind", selector_source)
        self.assertIn("sandbox_failure_classification", selector_source)
        self.assertNotIn("fromClusteredPlanFields", lowering_source)
        self.assertIn("static SandboxEditPlan fromPlanJson", lowering_source)
        self.assertIn("ClusteredSandboxEditPlanFactory.fromPlanMap", lowering_source)
        self.assertIn("fromClusteredPlanFields", clustered_sandbox_factory_source)
        self.assertIn("WorkerTimingContext", lowering_source)
        self.assertIn("new SandboxTimingIntent", clustered_sandbox_factory_source)
        self.assertIn("new BurdenProbePath", clustered_sandbox_factory_source)
        self.assertIn("new PathPinRemap", clustered_sandbox_factory_source)
        self.assertIn("new NetRemap", clustered_sandbox_factory_source)
        self.assertNotIn("usesFanoutOptimizationFallback", lowering_source)
        self.assertNotIn("NetFanoutCutOp", lowering_source)
        self.assertNotIn("fromPlanJson(String planJson, String candidateId)", lowering_source)
        self.assertIn("ClusteredSandboxEditPlanFactory.fromClusteredPlanFields", service_source)
        self.assertIn("ClusteredSandboxEditPlanFactory.fromClusteredPlanFields", lut_planner_source)
        self.assertIn("ClusteredSandboxEditPlanFactory.fromClusteredPlanFields", short_cone_planner_source)
        self.assertNotIn("SandboxPlanLowering.fromClusteredPlanFields", service_source)
        self.assertNotIn("SandboxPlanLowering.fromClusteredPlanFields", lut_planner_source)
        self.assertNotIn("SandboxPlanLowering.fromClusteredPlanFields", short_cone_planner_source)
        self.assertIn("ff_production_apply_method_contract", ff_driver_source)
        self.assertIn("ff_fanout_optimization_fallback_expected", ff_driver_source)
        self.assertIn("controlledFfSandboxPlan", ff_driver_source)
        self.assertIn("burdenProbePathsForOriginalGroup", ff_driver_source)
        self.assertIn("controlledFfSandboxBoundaryNetNames", ff_driver_source)
        self.assertIn("source_boundary_net", ff_driver_source)
        self.assertNotIn("SandboxPlanLowering.fromClusteredPlanFields", ff_driver_source)
        self.assertIn("List.of(controlledClone)", ff_driver_source)
        self.assertNotIn("new PinConnectOp", function_body(ff_driver_source, "private static SandboxEditPlan controlledFfSandboxPlan"))
        self.assertNotIn(
            "public SandboxRequest(Path originalDcp, List<SandboxEditPlan> editPlans, int workerCount)",
            sandbox_source,
        )
        self.assertNotIn("criticalPathNetNames", lowering_source)
        self.assertNotIn("sandboxCriticalPathNetNames", service_source)
        self.assertNotIn("retainEquivalentDriverDestinationSkyline", service_source)
        self.assertNotIn("equivalentDriverDominates", service_source)
        self.assertNotIn("nondominated_structural_tradeoff_v1", service_source)
        self.assertNotIn("destinationAwareCandidatePartitions", service_source)
        self.assertIn("source_global_sink_partitions_ranked_across_destinations_v1", service_source)

    def test_java_candidate_score_components_include_admission_tier_fields(self) -> None:
        model_source = java_source("edit", "ReplicationModels.java")
        lut_scoring_source = java_source("edit", "lut", "LutReplicationScoring.java")
        ff_scoring_source = java_source("edit", "ff", "FfReplicationScoring.java")
        short_cone_scoring_source = java_source(
            "edit",
            "shortcone",
            "ShortConeReplicationScoring.java",
        )

        for field in (
            '"planner_admission_tier"',
            '"hard_rejection_reason"',
            '"soft_scoring_flags"',
            '"model_eligible_reason"',
        ):
            self.assertIn(field, model_source)
        self.assertIn("PlannerAdmissionTier.HARD_REJECT", model_source)
        self.assertIn("PlannerAdmissionTier.MODEL_ELIGIBLE", lut_scoring_source)
        self.assertIn("PlannerAdmissionTier.VIVADO_ELIGIBLE", lut_scoring_source)
        self.assertIn("PlannerAdmissionTier.MODEL_ELIGIBLE", ff_scoring_source)
        self.assertIn("PlannerAdmissionTier.VIVADO_ELIGIBLE", ff_scoring_source)
        self.assertIn("PlannerAdmissionTier.MODEL_ELIGIBLE", short_cone_scoring_source)
        self.assertIn("PlannerAdmissionTier.VIVADO_ELIGIBLE", short_cone_scoring_source)

    def test_java_replication_recovery_verifies_reloaded_checkpoint_identity(self) -> None:
        edit_source = java_worker_sources()

        recovery_source = function_body(
            edit_source,
            "private String recoverSourceAfterReplicationFailure",
        )
        identity_source = class_body(
            edit_source,
            "private static final class CheckpointIdentityRequest",
        )

        self.assertIn("DcpStore.CheckpointState recovered = store.reloadFrom", recovery_source)
        self.assertIn("sourceIdentity.matchesState(recovered)", recovery_source)
        self.assertIn("source recovery loaded different checkpoint identity", recovery_source)
        self.assertIn("byteCount == state.byteCount()", identity_source)
        self.assertIn("sha256.equals(state.sha256().toLowerCase", identity_source)
        self.assertIn("Path.of(state.path()).toAbsolutePath().normalize()", identity_source)

    def test_java_replication_plan_digest_recomputes_canonical_payload(self) -> None:
        edit_source = java_worker_sources()
        edit_json_source = java_source("edit", "EditJson.java")

        digest_source = function_body(
            edit_source,
            "private static String replicationPlanDigest",
        )
        parser_source = class_body(edit_source, "private static final class SimpleJsonParser")

        self.assertIn('!key.equals("plan_digest")', digest_source)
        self.assertIn('!key.equals("scope_digest")', digest_source)
        self.assertIn('prefixedSha256("replication-plan-sha256"', digest_source)
        self.assertIn("jsonValue(semantic, true)", edit_source)
        self.assertIn("parseObject", parser_source)
        self.assertIn("parseArray", parser_source)
        self.assertIn("jsonFloatingNumber", edit_json_source)
        self.assertIn("text.indexOf('E')", edit_json_source)
        self.assertIn("BigDecimal.valueOf(value).toPlainString()", edit_json_source)
        self.assertIn("magnitudeValue >= 1e-4", edit_json_source)
        self.assertIn('"e"', edit_json_source)

    def test_detour_source_uses_contest_node_chain_formula(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("Map<Node, BranchStep> upstreamByDownstream", timing_source)
        self.assertIn("RoutedNetGraph", timing_source)
        self.assertIn("steps.put(", timing_source)
        self.assertIn("new BranchStep(upstreamNode, pip)", timing_source)
        self.assertIn("Node currentNode = sinkNode", timing_source)
        self.assertIn(
            "currentNode.getTile().getManhattanDistance(upstreamNode.getTile())",
            timing_source,
        )
        self.assertIn("BranchWalk branchWalk = routedBranchWalk", timing_source)
        self.assertIn("explicitBranchPinName(contestPath.netSourcePinNames, netIndex)", timing_source)
        self.assertIn("explicitBranchPinName(contestPath.netSinkPinNames, netIndex)", timing_source)
        self.assertIn("getConnectedNode()", timing_source)

    def test_detour_source_rejects_pip_count_and_fallback_proxies(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        self.assertNotIn("shortestRoutedBranchPips", timing_source)
        self.assertNotIn("branchPipCount", timing_source)
        self.assertNotIn("corridorPipCount", timing_source)
        self.assertNotIn("RouteSearchState", timing_source)
        self.assertNotIn("routePipCount", timing_source)
        self.assertNotIn("private static String branchPinName", timing_source)
        self.assertNotIn("netIndex * 2", timing_source)
        self.assertNotIn("for (SitePinInst sink : net.getSinkPins())", timing_source)
        self.assertNotIn("totalRoutePipCount", timing_source)

    def test_endpoint_mix_source_counts_endpoint_cells_only(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        candidate_source = candidate_group_sources()

        self.assertIn("endpointCellNames", candidate_source)
        self.assertIn("endpointPinNames", candidate_source)
        self.assertIn("computeEndpointMix", candidate_source)
        self.assertIn('"hard_block_endpoint_mix"', candidate_source)
        self.assertIn("classified_endpoint_count", candidate_source)
        self.assertNotIn('endpointTypeCounts.getOrDefault("ff"', candidate_source)
        self.assertNotIn('endpointTypeCounts.getOrDefault("lut"', candidate_source)

    def test_hard_block_crossing_source_excludes_io_columns(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("isHardBlockColumnTile", timing_source)
        self.assertIn("isHardBlockInterfaceTileType", timing_source)
        self.assertIn("isIoOnlyTileType", timing_source)
        self.assertIn("isGenericIntOnlyTileType", timing_source)
        self.assertIn("hardBlockColumnCrossingSeverity", timing_source)
        self.assertIn("hardBlockCrossingScore", geometry_source)
        self.assertIn("evidence.hardBlockCrossingSeverity", geometry_source)
        self.assertIn("Endpoint hard-block cells are counted by", geometry_source)
        self.assertNotIn("isHardBlockCell", timing_source)
        self.assertIn("HPIO", timing_source)
        self.assertIn("HDIO", timing_source)
        self.assertIn("HRIO", timing_source)
        self.assertIn('tileType.equals("INT")', timing_source)

    def test_path_spread_source_uses_selected_branch_bbox_not_whole_multisink_net(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("bbox.span()", timing_source)
        self.assertIn("routedBranchWalk(net, sourceNode, sinkNode)", timing_source)
        self.assertIn("route.boundingBox", timing_source)
        self.assertIn("path.pathSpreadTiles", geometry_source)
        self.assertNotIn("maxSequentialTileDistance", timing_source + geometry_source)
        route_evidence_source = function_body(timing_source, "private static RouteEvidence routeEvidence")
        self.assertNotIn("for (PIP pip : net.getPIPs())", route_evidence_source)

    def test_selected_branch_walk_tries_same_source_cell_physical_egress_candidates(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        route_evidence_source = function_body(timing_source, "private static RouteEvidence routeEvidence")
        source_candidates_source = function_body(
            timing_source,
            "private static List<SitePinInst> branchSourcePinCandidates",
        )

        self.assertIn("branchSourcePinCandidates(design, net, contestPath, netIndex)", route_evidence_source)
        self.assertIn("for (SitePinInst sourceCandidate", route_evidence_source)
        self.assertIn("routedBranchWalk(routedNetGraph, candidateSourceNode, candidateNode)", route_evidence_source)
        self.assertNotIn("SitePinInst sourcePin = branchSourcePin", route_evidence_source)
        self.assertIn("sitePinFromVivadoPin(design, net, pinName)", source_candidates_source)
        self.assertIn("cell.getSiteInst().equals(candidate.getSiteInst())", source_candidates_source)
        self.assertIn("candidate.isOutPin()", source_candidates_source)
        self.assertIn("addUniqueSitePin(candidates, candidate)", source_candidates_source)
        self.assertIn("alternates.sort(Comparator.comparing(SitePinInst::getName))", source_candidates_source)

    def test_clock_region_span_uses_coordinate_span_not_unique_region_count(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("ClockRegionSpan", timing_source)
        self.assertIn("clockRegion.getInstanceX()", timing_source)
        self.assertIn("clockRegion.getInstanceY()", timing_source)
        self.assertIn("(maxX - minX) + (maxY - minY)", timing_source)
        self.assertIn("path.clockRegionSpan", geometry_source)
        self.assertNotIn("path.clockRegions.size()", geometry_source)

    def test_congestion_source_uses_branch_route_pressure_not_site_density_only(self) -> None:
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("routeTileKeys", timing_source)
        self.assertIn("routePipKeys", timing_source)
        self.assertIn("routePressureSummary", geometry_source)
        self.assertIn("? evidence.routeTileKeys : Collections.emptySet()", geometry_source)
        self.assertIn("? evidence.routePipKeys : Collections.emptySet()", geometry_source)
        self.assertIn("branchLocalPressure(evidence)", geometry_source)
        self.assertIn("meanBranchLocalPressure", geometry_source)
        self.assertIn("maxBranchLocalPressure", geometry_source)
        self.assertIn("hasInterSiteRouteEvidence(evidence)", geometry_source)
        self.assertIn("CONGESTION_OCCUPANCY_DENSITY_WEIGHT * occupancyDensity", geometry_source)
        self.assertNotIn("double congestion = fabricDensity(design, region);", geometry_source)

    def test_site_headroom_uses_expanded_critical_region_slice_availability(self) -> None:
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")
        candidate_source = candidate_group_sources()

        self.assertIn("CLB_HEADROOM_EXPANSION_TILES", candidate_source)
        self.assertIn("cellBbox.expanded(expansionTiles)", candidate_source)
        self.assertIn("clb_site_headroom_in_expanded_bbox", candidate_source)
        self.assertIn("available_clb_like_sites", candidate_source)
        self.assertIn("occupied_clb_like_sites", candidate_source)
        self.assertIn("design.getSiteInstFromSite(site)", candidate_source)
        self.assertIn("BBox expanded(int margin)", candidate_source)

    def test_shared_dominance_and_hot_net_severity_are_worker_features(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")
        candidate_source = candidate_group_sources()

        self.assertIn("maxPathCount(netPathIds)", timing_source)
        self.assertIn("maxPathCount(cellPathIds)", timing_source)
        self.assertIn('"max_fanout"', candidate_source)
        self.assertIn('"sink_cluster_score_max"', candidate_source)
        self.assertIn('"critical_group_coverage"', candidate_source)
        self.assertIn('"top_hot_nets"', candidate_source)

    def test_route_fragility_cutoff_is_config_backed(self) -> None:
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")
        self.assertIn("routeFragilityDetourRatioMin", geometry_source)
        self.assertIn("detourRatioMin", geometry_source)
        self.assertNotIn("evidence.detourRatio > 1.0", geometry_source)

    def test_route_fragility_source_is_not_detour_fraction_only(self) -> None:
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("alternateRoutingRichness", timing_source)
        self.assertIn("routePressure.branchPressure(evidence)", geometry_source)
        self.assertIn("lowAlternateRoutingComponent", geometry_source)
        self.assertIn("hasInterSiteRouteEvidence(evidence)", geometry_source)
        self.assertIn("clockRegionComponent", geometry_source)
        self.assertIn("fanoutSharedPressure", geometry_source)
        self.assertIn("evidence.hardBlockCrossingSeverity", geometry_source)
        self.assertIn("ROUTE_FRAGILITY_DETOUR_WEIGHT", geometry_source)
        self.assertIn("ROUTE_FRAGILITY_PRESSURE_WEIGHT", geometry_source)
        self.assertIn("CLOCK_REGION_SPAN_NORMALIZER", geometry_source)
        self.assertIn("FANOUT_FRAGILITY_NORMALIZER", geometry_source)
        self.assertIn("CONGESTION_TILE_REUSE_WEIGHT", geometry_source)
        self.assertIn("ROUTE_LENGTH_NORMALIZER", geometry_source)
        self.assertIn("ROUTE_TILE_COUNT_NORMALIZER", geometry_source)
        self.assertNotIn("int detoured = 0", geometry_source)
        self.assertNotIn("detoured++", geometry_source)

    def test_zero_pip_branch_does_not_inflate_route_fragility(self) -> None:
        branch = route_branch(
            route_pip_keys=(),
            alternate_routing_richness=0.0,
            detour_ratio=1.0,
            hard_block_crossing_severity=0.0,
            clock_region_span=0,
            routed_path_length=0,
            route_tile_count=2,
        )

        self.assertEqual(low_alternate_routing_component(branch), 0.0)
        self.assertEqual(branch_local_pressure(branch), 0.0)
        self.assertLess(route_fragility_branch_score(branch), 0.05)

    def test_resolve_contest_net_honors_explicit_zero_pip_branch_net(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")
        resolve_source = function_body(timing_source, "private static Net resolveContestNet")

        zero_pip_return = "if (net != null && net.getPIPs().isEmpty()) {\n            return net;\n        }"
        self.assertIn(zero_pip_return, resolve_source)
        self.assertLess(resolve_source.index(zero_pip_return), resolve_source.index("sitePinFromVivadoPinAnyNet"))

    def test_route_fragility_still_detects_risky_low_richness_routes(self) -> None:
        branch = route_branch(
            route_pip_keys=("p0", "p1", "p2"),
            alternate_routing_richness=0.05,
            detour_ratio=2.5,
            hard_block_crossing_severity=0.5,
            clock_region_span=2,
            routed_path_length=96,
            route_tile_count=18,
            fanout=96,
        )

        self.assertGreater(branch_local_pressure(branch), 0.20)
        self.assertGreater(route_fragility_branch_score(branch), 0.30)

    def test_congestion_formula_is_not_site_density_or_overlap_only(self) -> None:
        thin_branch = route_branch(
            route_pip_keys=("p0",),
            alternate_routing_richness=0.05,
            detour_ratio=2.0,
            hard_block_crossing_severity=0.4,
            clock_region_span=1,
            routed_path_length=64,
            route_tile_count=12,
        )
        local_pressure = branch_local_pressure(thin_branch)
        reuse_free_score = congestion_score(
            mean_tile_reuse=0.0,
            mean_pip_reuse=0.0,
            max_tile_sharing=0.0,
            mean_hard_block_crossing=thin_branch["hard_block_crossing_severity"],
            mean_branch_local_pressure=local_pressure,
            max_branch_local_pressure=local_pressure,
            occupancy_density=0.0,
        )
        density_only_score = congestion_score(
            mean_tile_reuse=0.0,
            mean_pip_reuse=0.0,
            max_tile_sharing=0.0,
            mean_hard_block_crossing=0.0,
            mean_branch_local_pressure=0.0,
            max_branch_local_pressure=0.0,
            occupancy_density=0.8,
        )

        self.assertGreater(local_pressure, 0.15)
        self.assertGreater(reuse_free_score, density_only_score)
        self.assertGreater(reuse_free_score, 0.05)

    def test_zero_pip_direct_branch_does_not_raise_congestion(self) -> None:
        direct_branch = route_branch(
            route_pip_keys=(),
            alternate_routing_richness=0.0,
            detour_ratio=1.0,
            hard_block_crossing_severity=0.0,
            clock_region_span=0,
            routed_path_length=0,
            route_tile_count=2,
        )

        self.assertEqual(branch_local_pressure(direct_branch), 0.0)
        self.assertEqual(
            congestion_score(
                mean_tile_reuse=0.0,
                mean_pip_reuse=0.0,
                max_tile_sharing=0.0,
                mean_hard_block_crossing=0.0,
                mean_branch_local_pressure=branch_local_pressure(direct_branch),
                max_branch_local_pressure=branch_local_pressure(direct_branch),
                occupancy_density=0.0,
            ),
            0.0,
        )

    def test_fanout_cluster_score_uses_sink_separability_not_path_fraction(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("sinkClusterScore(Net net)", timing_source)
        self.assertIn("net.getSinkPins()", timing_source)
        self.assertIn("farthestApartSinkPoints", timing_source)
        self.assertIn("centroidSeparation", timing_source)
        self.assertIn("balancePenalty", timing_source)
        self.assertIn("compactnessPenalty", timing_source)
        self.assertNotIn("pairwiseTotal", timing_source)
        self.assertNotIn("hotNets.get(0).pathCount / (double) pathCount", timing_source)

    def test_worker_feature_extractor_uses_bounded_runtime_hot_path_helpers(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")
        farthest_source = function_body(timing_source, "private static SinkPoint[] farthestApartSinkPoints")
        route_walk_source = function_body(timing_source, "private static RouteEvidence routeEvidence")

        self.assertIn("Map<Net, RoutedNetGraph> routedNetGraphs", timing_source)
        self.assertIn("computeIfAbsent(net, RoutedNetGraph::new)", route_walk_source)
        self.assertIn("private static final class RoutedNetGraph", timing_source)
        self.assertIn("fanout >= highFanoutMin && !clockLike ? sinkClusterScore(net) : 0.0", timing_source)
        self.assertIn("ALTERNATE_ROUTING_SAMPLE_LIMIT", timing_source)
        self.assertIn("alternateRoutingRichnessSample", timing_source)
        self.assertIn("point.col + point.row", farthest_source)
        self.assertIn("point.col - point.row", farthest_source)
        self.assertNotIn("for (int right = left + 1", farthest_source)

    def test_fanout_cluster_formula_prefers_two_separable_groups_over_smear(self) -> None:
        separated = sink_cluster_score(
            [(0, 0), (0, 1), (1, 0), (1, 1), (100, 0), (100, 1), (101, 0), (101, 1)]
        )
        smear = sink_cluster_score([(col, 0) for col in range(0, 101, 10)])

        self.assertGreater(separated, 0.65)
        self.assertLess(smear, separated)

    def test_fanout_cluster_formula_degenerate_cases_score_zero(self) -> None:
        self.assertEqual(sink_cluster_score([]), 0.0)
        self.assertEqual(sink_cluster_score([(1, 1)]), 0.0)
        self.assertEqual(sink_cluster_score([(1, 1), (1, 1), (1, 1)]), 0.0)

    def test_clustered_replication_uses_structured_boundary_proof(self) -> None:
        proof_source = java_source("edit", "BoundaryProof.java")
        ff_boundary_source = java_source("edit", "ff", "FfBoundaryPlanner.java")
        lut_boundary_source = java_source("edit", "lut", "LutBoundaryPlanner.java")
        short_boundary_source = java_source("edit", "shortcone", "ShortConeBoundaryPlanner.java")
        planner_sources = ff_boundary_source + lut_boundary_source + short_boundary_source

        for field in ('"boundary_proof_schema"','"clustered_replication_boundary_proof_v1"','"boundary_tactic"','"boundary_input_pin"','"source_net"','"driver_pin"','"route_class"','"repairability_status"','"site_local_reproducibility_status"','"bel_pin_compatibility_status"','"required_site_wires"','"conflicting_site_wires"','"boundary_rejection_reason"','"evidence_completeness"','"functional_reconnect_proven"','"not_signoff_truth"'):
            self.assertIn(field, proof_source)
        for route_class in ('"external"','"site_local"','"unrouted"','"fixed"','"static"','"clock_like"','"reset_like"','"control_like"','"ambiguous"'):
            self.assertIn(route_class, proof_source)
        self.assertIn("BoundaryProof.fromBoundaryNetEvidence", ff_boundary_source)
        self.assertIn("controlledFfBoundaryProofs", ff_boundary_source)
        self.assertIn('"site_local_d_try_then_prove"', ff_boundary_source)
        self.assertIn('"scratch_only_try_then_post_apply_prove"', ff_boundary_source)
        self.assertIn("local_lut_source", ff_boundary_source)
        for source in (lut_boundary_source, short_boundary_source):
            self.assertIn("BoundaryProof.fromBoundaryNetEvidence", source)
            self.assertIn('"boundary_proof"', source)
            self.assertIn('"boundary_proofs"', source)
            self.assertIn('"boundary_proof_summary"', source)
            self.assertIn('"boundary_repairability"', source)
            self.assertIn('"boundary_route_class"', source)
            self.assertIn('"boundary_required_site_wires"', source)
            self.assertIn('"boundary_conflicting_site_wires"', source)
        for summary_field in ('"boundary_proof_status"','"boundary_repairability"','"boundary_route_class"','"boundary_rejection_reason"','"boundary_site_local_reproducible"','"boundary_required_site_wires"','"boundary_conflicting_site_wires"','"boundary_soft_flags"','"boundary_proof_summary"','"boundary_proofs"'):
            self.assertIn(summary_field, planner_sources)

    def test_structured_boundary_proof_preserves_hard_safety_gates(self) -> None:
        proof_source = java_source("edit", "BoundaryProof.java")
        ff_boundary_source = java_source("edit", "ff", "FfBoundaryPlanner.java")
        lut_scoring_source = java_source("edit", "lut", "LutReplicationScoring.java")
        short_scoring_source = java_source("edit", "shortcone", "ShortConeReplicationScoring.java")

        for hard_reason in (
            '"boundary_route_fixed"',
            '"boundary_net_static"',
            '"boundary_net_clock_like"',
            '"boundary_net_reset_like"',
            '"boundary_net_control_like"',
            '"boundary_net_unresolved_or_ambiguous"',
        ):
            self.assertIn(hard_reason, proof_source)

        self.assertIn("safeVivadoRepair", proof_source)
        self.assertIn("interSiteRouteEvidence", proof_source)
        self.assertIn('"externally_repairable"', proof_source)
        self.assertIn('"site_local_reproducible"', proof_source)
        self.assertIn("controlledFfBoundaryPreconditionError", ff_boundary_source)
        self.assertIn("fixedRoute", ff_boundary_source)
        self.assertIn("staticNet || evidence.staticLikeNet", ff_boundary_source)
        self.assertIn("clockNet && !evidence.clockLikeNet", ff_boundary_source)
        self.assertIn("boundarySummary.controlLikeInputCount > 0", lut_scoring_source)
        self.assertIn("boundarySummary.unsafeRepairInputCount > 0", lut_scoring_source)
        self.assertIn("boundarySummary.fixedInputCount > 0", short_scoring_source)
        self.assertIn("boundarySummary.hardUnextendableInputCount > 0", short_scoring_source)
        self.assertIn("boundarySummary.controlLikeInputCount > 0", short_scoring_source)


def function_body(source: str, signature: str) -> str:
    search_signature = signature
    source_pool = source
    facade_aliases = {
        "public String clusteredReplicationPlan": "public String plan",
        "public String clusteredReplicationApply": "public String apply",
        "public String selectiveRerouteLocalizeUnroute": "public String localizeUnroute",
        "private static ReplicationChangeSet applyLutCellReplication":
            "public static TacticMutationResult applyLutCellReplication",
        "private static ReplicationChangeSet applyEquivalentDriverRewire":
            "public static TacticMutationResult applyEquivalentDriverRewire",
        "private static ReplicationChangeSet applyShortConeReplication":
            "public static TacticMutationResult applyShortConeReplication",
        "private static String controlledFfClonePreconditionError":
            "public static String controlledFfClonePreconditionError",
    }
    if signature in facade_aliases:
        search_signature = facade_aliases[signature]
        source_pool = java_worker_sources()
    elif search_signature not in source_pool:
        source_pool = java_worker_sources()
    start = source_pool.find(search_signature)
    if start < 0:
        symbol = java_symbol_name(signature)
        if symbol:
            start = java_declaration_start(source_pool, symbol, " class " in f" {signature} ")
    if start < 0:
        raise ValueError(f"substring not found: {signature}")
    source = source_pool
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise AssertionError(f"Function body not found: {signature}")


def class_body(source: str, signature: str) -> str:
    return function_body(source, signature)


def java_symbol_name(signature: str) -> str:
    import re

    class_match = re.search(r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)", signature)
    if class_match:
        return class_match.group(1)
    method_match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(", signature)
    if method_match:
        return method_match.group(1)
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", signature)
    return tokens[-1] if tokens else ""


def java_declaration_start(source: str, symbol: str, is_class: bool) -> int:
    import re

    offset = 0
    for line in source.splitlines(keepends=True):
        stripped = line.strip()
        line_start = offset + len(line) - len(line.lstrip())
        if not stripped.startswith("//"):
            if is_class and f"class {symbol}" in stripped:
                return line_start
            if (
                not is_class
                and f"{symbol}(" in stripped
                and re.match(
                    r"^(public|private|protected|static)\b.*\b"
                    + re.escape(symbol)
                    + r"\s*\(",
                    stripped,
                )
            ):
                return line_start
        offset += len(line)
    return -1


def sink_cluster_score(points: list[tuple[int, int]]) -> float:
    if len(points) < 2:
        return 0.0
    bbox_span = (max(col for col, _ in points) - min(col for col, _ in points)) + (
        max(row for _, row in points) - min(row for _, row in points)
    )
    if bbox_span <= 0:
        return 0.0
    sorted_points = sorted(points)
    first, second = farthest_apart_points(sorted_points)
    if manhattan(first, second) == 0:
        return 0.0
    first_cluster: list[tuple[int, int]] = []
    second_cluster: list[tuple[int, int]] = []
    for point in sorted_points:
        if manhattan(point, first) <= manhattan(point, second):
            first_cluster.append(point)
        else:
            second_cluster.append(point)
    if not first_cluster or not second_cluster:
        return 0.0
    first_centroid = centroid(first_cluster)
    second_centroid = centroid(second_cluster)
    separation_score = bounded(centroid_distance(first_centroid, second_centroid) / bbox_span)
    balance_penalty = 2.0 * min(len(first_cluster), len(second_cluster)) / len(sorted_points)
    within_spread = sum(centroid_distance(first_centroid, point) for point in first_cluster) + sum(
        centroid_distance(second_centroid, point) for point in second_cluster
    )
    mean_within_spread = within_spread / len(sorted_points)
    compactness_penalty = 1.0 - bounded((2.0 * mean_within_spread) / bbox_span)
    return bounded(separation_score * balance_penalty * compactness_penalty)


def farthest_apart_points(points: list[tuple[int, int]]) -> tuple[tuple[int, int], tuple[int, int]]:
    best = (points[0], points[1])
    best_distance = manhattan(*best)
    for left_index, left in enumerate(points):
        for right in points[left_index + 1 :]:
            distance = manhattan(left, right)
            if distance > best_distance:
                best = (left, right)
                best_distance = distance
    return best


def centroid(points: list[tuple[int, int]]) -> tuple[float, float]:
    return (
        sum(col for col, _ in points) / len(points),
        sum(row for _, row in points) / len(points),
    )


def manhattan(left: tuple[int, int], right: tuple[int, int]) -> int:
    return abs(left[0] - right[0]) + abs(left[1] - right[1])


def centroid_distance(left: tuple[float, float], right: tuple[float, float] | tuple[int, int]) -> float:
    return abs(left[0] - right[0]) + abs(left[1] - right[1])


def route_branch(
    *,
    route_pip_keys: tuple[str, ...],
    alternate_routing_richness: float,
    detour_ratio: float,
    hard_block_crossing_severity: float,
    clock_region_span: int,
    routed_path_length: int,
    route_tile_count: int,
    fanout: int = 0,
) -> dict[str, float | int | tuple[str, ...]]:
    return {
        "route_pip_keys": route_pip_keys,
        "alternate_routing_richness": alternate_routing_richness,
        "detour_ratio": detour_ratio,
        "hard_block_crossing_severity": hard_block_crossing_severity,
        "clock_region_span": clock_region_span,
        "routed_path_length": routed_path_length,
        "route_tile_count": route_tile_count,
        "fanout": fanout,
    }


def has_inter_site_route_evidence(branch: dict[str, float | int | tuple[str, ...]]) -> bool:
    return bool(branch["route_pip_keys"])


def low_alternate_routing_component(branch: dict[str, float | int | tuple[str, ...]]) -> float:
    if not has_inter_site_route_evidence(branch):
        return 0.0
    return 1.0 - float(branch["alternate_routing_richness"])


def branch_local_pressure(branch: dict[str, float | int | tuple[str, ...]]) -> float:
    if not has_inter_site_route_evidence(branch):
        return 0.0
    low_alternate_routing = 1.0 - float(branch["alternate_routing_richness"])
    detour_component = bounded((float(branch["detour_ratio"]) - 1.0) / 2.0)
    clock_region_component = bounded(float(branch["clock_region_span"]) / 4.0)
    route_length_component = bounded(math.log1p(max(0, int(branch["routed_path_length"]))) / math.log1p(128.0))
    route_tile_component = bounded(math.log1p(int(branch["route_tile_count"])) / math.log1p(32.0))
    route_extent_component = max(route_length_component, route_tile_component)
    risk_evidence = bounded(
        (0.35 * detour_component)
        + (0.25 * float(branch["hard_block_crossing_severity"]))
        + (0.20 * clock_region_component)
        + (0.20 * route_extent_component)
    )
    return bounded(low_alternate_routing * risk_evidence)


def route_fragility_branch_score(branch: dict[str, float | int | tuple[str, ...]]) -> float:
    detour_component = bounded((float(branch["detour_ratio"]) - 1.0) / max(0.25, 1.25 - 1.0))
    route_pressure_component = bounded(
        (0.20 * branch_local_pressure(branch))
        + (0.20 * float(branch["hard_block_crossing_severity"]))
    )
    clock_region_component = bounded(float(branch["clock_region_span"]) / 4.0)
    fanout_component = bounded(math.log1p(float(branch["fanout"])) / math.log1p(256.0))
    fanout_shared_pressure = bounded(fanout_component / 2.0)
    return bounded(
        (0.25 * detour_component)
        + (0.25 * route_pressure_component)
        + (0.20 * low_alternate_routing_component(branch))
        + (0.10 * float(branch["hard_block_crossing_severity"]))
        + (0.10 * clock_region_component)
        + (0.10 * fanout_shared_pressure)
    )


def congestion_score(
    *,
    mean_tile_reuse: float,
    mean_pip_reuse: float,
    max_tile_sharing: float,
    mean_hard_block_crossing: float,
    mean_branch_local_pressure: float,
    max_branch_local_pressure: float,
    occupancy_density: float,
) -> float:
    return bounded(
        (0.25 * mean_tile_reuse)
        + (0.20 * mean_pip_reuse)
        + (0.15 * max_tile_sharing)
        + (0.20 * mean_branch_local_pressure)
        + (0.10 * max_branch_local_pressure)
        + (0.05 * mean_hard_block_crossing)
        + (0.05 * occupancy_density)
    )


def bounded(value: float) -> float:
    return max(0.0, min(1.0, value))


def ff_bel_local_output_score(bel_name: str) -> float:
    return bounded(1.0 - (0.48 * ff_bel_variant_cost(bel_name)))


def ff_bel_variant_cost(value: str) -> float:
    suffix = trailing_integer(value)
    if suffix <= 1:
        return 0.0
    upper = value.upper()
    if "FF" not in upper and not upper.endswith(f"Q{suffix}"):
        return 0.0
    return bounded(min(0.30, (suffix - 1) * 0.08))


def trailing_integer(value: str) -> int:
    suffix = []
    for char in reversed(value):
        if not char.isdigit():
            break
        suffix.append(char)
    return int("".join(reversed(suffix))) if suffix else 0


if __name__ == "__main__":
    unittest.main()
