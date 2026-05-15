package com.fpl26.rw.edit;

import com.fpl26.rw.JsonSupport;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.edif.EDIFNet;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class ReplicationModels {
    private ReplicationModels() {
    }

    public enum PlannerAdmissionTier {
        HARD_REJECT,
        MODEL_ELIGIBLE,
        VIVADO_ELIGIBLE
    }

    public static final class PlacementTargetEvidence {
        public static final String OCCUPIED_BEL = "occupied_bel";
        public static final String INCOMPATIBLE_BEL_TYPE = "incompatible_bel_type";
        public static final String SITE_WIRE_UNAVAILABLE = "site_wire_unavailable";
        public static final String FF_CONTROL_SET_MISMATCH = "ff_control_set_mismatch";
        public static final String CLOCK_REGION_MISMATCH = "clock_region_mismatch";
        public static final String BOUNDARY_ROUTE_COST_TOO_HIGH =
            "boundary_route_cost_too_high";
        public static final String TARGET_OUTSIDE_SEARCH_RADIUS =
            "target_outside_search_radius";
        public static final String RAPIDWRIGHT_LEGALITY_FAILURE =
            "rapidwright_legality_failure";
        public static final String OCCUPIED_SITE_LEGAL_BEL_AVAILABLE =
            "occupied_site_legal_bel_available";
        public static final String EMPTY_SITE_LEGAL = "empty_site_legal";
        public static final String UNKNOWN_OR_UNCLASSIFIED_FAILURE =
            "unknown_or_unclassified_failure";

        private PlacementTargetEvidence() {
        }

        public static boolean isLegalBucket(String bucket) {
            return EMPTY_SITE_LEGAL.equals(bucket)
                || OCCUPIED_SITE_LEGAL_BEL_AVAILABLE.equals(bucket);
        }

        public static void copyFlatFields(
            Map<String, Object> target,
            Map<String, Object> evidence
        ) {
            if (target == null || evidence == null || evidence.isEmpty()) {
                return;
            }
            for (String key : List.of(
                "placement_target_site",
                "placement_target_bel",
                "placement_site_type",
                "placement_site_occupied",
                "placement_bel_occupied",
                "placement_bel_free",
                "placement_bel_type_compatible",
                "placement_bucket",
                "placement_rejection_detail",
                "placement_required_site_wires",
                "placement_conflicting_site_wires",
                "placement_ff_control_set_compatible",
                "placement_clock_region_compatible",
                "placement_boundary_route_cost",
                "placement_quality_score",
                "placement_rapidwright_legality_checked",
                "placement_rapidwright_legality_status",
                "placement_rapidwright_legality_detail"
            )) {
                if (evidence.containsKey(key)) {
                    target.put(key, evidence.get(key));
                }
            }
        }

        public static Map<String, Object> aggregate(Collection<Map<String, Object>> rows) {
            Map<String, Integer> bucketCounts = new LinkedHashMap<>();
            Map<String, Integer> failureCounts = new LinkedHashMap<>();
            int considered = 0;
            int legal = 0;
            int rejected = 0;
            int emptyLegal = 0;
            int occupiedLegal = 0;
            if (rows != null) {
                for (Map<String, Object> row : rows) {
                    if (row == null || row.isEmpty()) {
                        continue;
                    }
                    considered++;
                    String bucket = stringValue(
                        row.getOrDefault("placement_bucket", UNKNOWN_OR_UNCLASSIFIED_FAILURE)
                    );
                    if (bucket.isEmpty()) {
                        bucket = UNKNOWN_OR_UNCLASSIFIED_FAILURE;
                    }
                    bucketCounts.put(bucket, bucketCounts.getOrDefault(bucket, 0) + 1);
                    if (isLegalBucket(bucket)) {
                        legal++;
                        if (EMPTY_SITE_LEGAL.equals(bucket)) {
                            emptyLegal++;
                        } else {
                            occupiedLegal++;
                        }
                    } else {
                        rejected++;
                        failureCounts.put(bucket, failureCounts.getOrDefault(bucket, 0) + 1);
                    }
                }
            }
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("placement_bucket_counts", bucketCounts);
            summary.put("placement_failure_bucket_counts", failureCounts);
            summary.put("placement_targets_considered", considered);
            summary.put("placement_targets_legal", legal);
            summary.put("placement_targets_rejected", rejected);
            summary.put("placement_empty_site_legal_count", emptyLegal);
            summary.put("placement_occupied_site_legal_count", occupiedLegal);
            return summary;
        }

        private static String stringValue(Object value) {
            return value == null ? "" : String.valueOf(value);
        }
    }

    public static void putPlannerAdmissionEvidence(
        Map<String, Object> components,
        PlannerAdmissionTier tier,
        String hardRejectionReason,
        Collection<String> softScoringFlags,
        String modelEligibleReason
    ) {
        if (components == null) {
            return;
        }
        components.put(
            "planner_admission_tier",
            tier == null ? PlannerAdmissionTier.HARD_REJECT.name() : tier.name()
        );
        components.put("hard_rejection_reason", hardRejectionReason == null ? "" : hardRejectionReason);
        components.put(
            "soft_scoring_flags",
            softScoringFlags == null ? List.of() : List.copyOf(softScoringFlags)
        );
        components.put("model_eligible_reason", modelEligibleReason == null ? "" : modelEligibleReason);
    }

    public static final class ReplicationActionParams {
        public final List<String> allowedReplicationTypes;
        public final int maxCandidateObjects;
        public final int maxPathsScanned;
        public final int maxCandidateSinks;
        public final int maxSinkGroups;
        public final int maxReplicas;
        public final int maxConeCells;
        public final int maxConeDepth;
        public final int maxChangedCells;
        public final int maxChangedNets;
        public final int placementSearchRadiusTiles;
        public final String clusterPolicy;
        public final boolean onlyUseEmptySites;
        public final String repairMode;
        public final int timeoutSec;
        public final boolean timingEstimateEnabled;
        public final int timingEstimateMaxCandidates;
        public final boolean timingEstimateUseForRanking;
        public final boolean timingEstimateUseForPruning;
        public final double timingEstimateStrongUnfavorableMarginPs;
        public final double timingEstimateMaxBoundaryToOutputRatio;
        public final double timingEstimateGeometrySlackRatio;
        public final double lutMinMovedSinkFraction;
        public final int lutMinMovedSinksPerReplica;
        public final String lutBoundaryBenefitGateMode;
        public final int ffGreenFanoutThreshold;
        public final int ffModelEligibleMinFanout;
        public final String ffLargeFanoutBenefitGateMode;
        public final String shortConeBenefitGateMode;
        public final double shortConeMinMarginalBenefitPerReplica;
        public final String timingEstimatePruningMode;
        public final boolean loadReliefPathImpactEnabled;
        public final double loadReliefMinRouteSpanReduction;
        public final int loadReliefMinFanoutDrop;
        public final double loadReliefMinMovedBranchOutlierScore;
        public final boolean loadReliefRequiresTimingModel;
        public final boolean shortConeModelPositiveCapBumpEnabled;
        public final int shortConeModelPositiveCapBumpMaxExtraReplicas;
        public final double shortConeModelPositiveCapBumpMinBenefitPs;
        public final int shortConeModelPositiveCapBumpMaxCandidates;
        public final double crossTacticIncompleteTimingFallbackPenalty;
        public final double crossTacticModelEligibleRankPenalty;
        public final double crossTacticChangedCellRankPenalty;
        public final double crossTacticChangedNetRankPenalty;
        public final boolean equivalentDriverPostRewireSandboxEnabled;

        private ReplicationActionParams(
            List<String> allowedReplicationTypes,
            int maxCandidateObjects,
            int maxPathsScanned,
            int maxCandidateSinks,
            int maxSinkGroups,
            int maxReplicas,
            int maxConeCells,
            int maxConeDepth,
            int maxChangedCells,
            int maxChangedNets,
            int placementSearchRadiusTiles,
            String clusterPolicy,
            boolean onlyUseEmptySites,
            String repairMode,
            int timeoutSec,
            boolean timingEstimateEnabled,
            int timingEstimateMaxCandidates,
            boolean timingEstimateUseForRanking,
            boolean timingEstimateUseForPruning,
            double timingEstimateStrongUnfavorableMarginPs,
            double timingEstimateMaxBoundaryToOutputRatio,
            double timingEstimateGeometrySlackRatio,
            double lutMinMovedSinkFraction,
            int lutMinMovedSinksPerReplica,
            String lutBoundaryBenefitGateMode,
            int ffGreenFanoutThreshold,
            int ffModelEligibleMinFanout,
            String ffLargeFanoutBenefitGateMode,
            String shortConeBenefitGateMode,
            double shortConeMinMarginalBenefitPerReplica,
            String timingEstimatePruningMode,
            boolean loadReliefPathImpactEnabled,
            double loadReliefMinRouteSpanReduction,
            int loadReliefMinFanoutDrop,
            double loadReliefMinMovedBranchOutlierScore,
            boolean loadReliefRequiresTimingModel,
            boolean shortConeModelPositiveCapBumpEnabled,
            int shortConeModelPositiveCapBumpMaxExtraReplicas,
            double shortConeModelPositiveCapBumpMinBenefitPs,
            int shortConeModelPositiveCapBumpMaxCandidates,
            double crossTacticIncompleteTimingFallbackPenalty,
            double crossTacticModelEligibleRankPenalty,
            double crossTacticChangedCellRankPenalty,
            double crossTacticChangedNetRankPenalty,
            boolean equivalentDriverPostRewireSandboxEnabled
        ) {
            this.allowedReplicationTypes = allowedReplicationTypes;
            this.maxCandidateObjects = maxCandidateObjects;
            this.maxPathsScanned = maxPathsScanned;
            this.maxCandidateSinks = maxCandidateSinks;
            this.maxSinkGroups = maxSinkGroups;
            this.maxReplicas = maxReplicas;
            this.maxConeCells = maxConeCells;
            this.maxConeDepth = maxConeDepth;
            this.maxChangedCells = maxChangedCells;
            this.maxChangedNets = maxChangedNets;
            this.placementSearchRadiusTiles = placementSearchRadiusTiles;
            this.clusterPolicy = clusterPolicy;
            this.onlyUseEmptySites = onlyUseEmptySites;
            this.repairMode = repairMode;
            this.timeoutSec = timeoutSec;
            this.timingEstimateEnabled = timingEstimateEnabled;
            this.timingEstimateMaxCandidates = timingEstimateMaxCandidates;
            this.timingEstimateUseForRanking = timingEstimateUseForRanking;
            this.timingEstimateUseForPruning = timingEstimateUseForPruning;
            this.timingEstimateStrongUnfavorableMarginPs = timingEstimateStrongUnfavorableMarginPs;
            this.timingEstimateMaxBoundaryToOutputRatio = timingEstimateMaxBoundaryToOutputRatio;
            this.timingEstimateGeometrySlackRatio = timingEstimateGeometrySlackRatio;
            this.lutMinMovedSinkFraction = lutMinMovedSinkFraction;
            this.lutMinMovedSinksPerReplica = lutMinMovedSinksPerReplica;
            this.lutBoundaryBenefitGateMode = lutBoundaryBenefitGateMode;
            this.ffGreenFanoutThreshold = ffGreenFanoutThreshold;
            this.ffModelEligibleMinFanout = ffModelEligibleMinFanout;
            this.ffLargeFanoutBenefitGateMode = ffLargeFanoutBenefitGateMode;
            this.shortConeBenefitGateMode = shortConeBenefitGateMode;
            this.shortConeMinMarginalBenefitPerReplica = shortConeMinMarginalBenefitPerReplica;
            this.timingEstimatePruningMode = timingEstimatePruningMode;
            this.loadReliefPathImpactEnabled = loadReliefPathImpactEnabled;
            this.loadReliefMinRouteSpanReduction = loadReliefMinRouteSpanReduction;
            this.loadReliefMinFanoutDrop = loadReliefMinFanoutDrop;
            this.loadReliefMinMovedBranchOutlierScore =
                loadReliefMinMovedBranchOutlierScore;
            this.loadReliefRequiresTimingModel = loadReliefRequiresTimingModel;
            this.shortConeModelPositiveCapBumpEnabled =
                shortConeModelPositiveCapBumpEnabled;
            this.shortConeModelPositiveCapBumpMaxExtraReplicas =
                shortConeModelPositiveCapBumpMaxExtraReplicas;
            this.shortConeModelPositiveCapBumpMinBenefitPs =
                shortConeModelPositiveCapBumpMinBenefitPs;
            this.shortConeModelPositiveCapBumpMaxCandidates =
                shortConeModelPositiveCapBumpMaxCandidates;
            this.crossTacticIncompleteTimingFallbackPenalty =
                crossTacticIncompleteTimingFallbackPenalty;
            this.crossTacticModelEligibleRankPenalty = crossTacticModelEligibleRankPenalty;
            this.crossTacticChangedCellRankPenalty = crossTacticChangedCellRankPenalty;
            this.crossTacticChangedNetRankPenalty = crossTacticChangedNetRankPenalty;
            this.equivalentDriverPostRewireSandboxEnabled =
                equivalentDriverPostRewireSandboxEnabled;
        }

        public static ReplicationActionParams fromJson(String json) {
            return new ReplicationActionParams(
                JsonSupport.stringArrayField(json, "allowed_replication_types"),
                JsonSupport.requiredIntField(json, "max_candidate_objects"),
                JsonSupport.requiredIntField(json, "max_paths_scanned"),
                JsonSupport.requiredIntField(json, "max_candidate_sinks"),
                JsonSupport.requiredIntField(json, "max_sink_groups"),
                JsonSupport.requiredIntField(json, "max_replicas"),
                JsonSupport.requiredIntField(json, "max_cone_cells"),
                JsonSupport.requiredIntField(json, "max_cone_depth"),
                JsonSupport.requiredIntField(json, "max_changed_cells"),
                JsonSupport.requiredIntField(json, "max_changed_nets"),
                JsonSupport.requiredIntField(json, "placement_search_radius_tiles"),
                JsonSupport.requiredStringField(json, "cluster_policy"),
                JsonSupport.requiredBooleanField(json, "only_use_empty_sites"),
                JsonSupport.requiredStringField(json, "repair_mode"),
                JsonSupport.requiredIntField(json, "timeout_sec"),
                JsonSupport.requiredBooleanField(json, "timing_estimate_enabled"),
                JsonSupport.requiredIntField(json, "timing_estimate_max_candidates"),
                JsonSupport.requiredBooleanField(json, "timing_estimate_use_for_ranking"),
                JsonSupport.requiredBooleanField(json, "timing_estimate_use_for_pruning"),
                JsonSupport.requiredDoubleField(json, "timing_estimate_strong_unfavorable_margin_ps"),
                JsonSupport.requiredDoubleField(json, "timing_estimate_max_boundary_to_output_ratio"),
                JsonSupport.requiredDoubleField(json, "timing_estimate_geometry_slack_ratio"),
                JsonSupport.requiredDoubleField(json, "lut_min_moved_sink_fraction"),
                JsonSupport.requiredIntField(json, "lut_min_moved_sinks_per_replica"),
                JsonSupport.requiredStringField(json, "lut_boundary_benefit_gate_mode"),
                JsonSupport.requiredIntField(json, "ff_green_fanout_threshold"),
                JsonSupport.requiredIntField(json, "ff_model_eligible_min_fanout"),
                JsonSupport.requiredStringField(json, "ff_large_fanout_benefit_gate_mode"),
                JsonSupport.requiredStringField(json, "short_cone_benefit_gate_mode"),
                JsonSupport.requiredDoubleField(json, "short_cone_min_marginal_benefit_per_replica"),
                JsonSupport.requiredStringField(json, "timing_estimate_pruning_mode"),
                JsonSupport.requiredBooleanField(json, "load_relief_path_impact_enabled"),
                JsonSupport.requiredDoubleField(json, "load_relief_min_route_span_reduction"),
                JsonSupport.requiredIntField(json, "load_relief_min_fanout_drop"),
                JsonSupport.requiredDoubleField(
                    json,
                    "load_relief_min_moved_branch_outlier_score"
                ),
                JsonSupport.requiredBooleanField(json, "load_relief_requires_timing_model"),
                JsonSupport.requiredBooleanField(
                    json,
                    "short_cone_model_positive_cap_bump_enabled"
                ),
                JsonSupport.requiredIntField(
                    json,
                    "short_cone_model_positive_cap_bump_max_extra_replicas"
                ),
                JsonSupport.requiredDoubleField(
                    json,
                    "short_cone_model_positive_cap_bump_min_benefit_ps"
                ),
                JsonSupport.requiredIntField(
                    json,
                    "short_cone_model_positive_cap_bump_max_candidates"
                ),
                JsonSupport.requiredDoubleField(
                    json,
                    "cross_tactic_incomplete_timing_fallback_penalty"
                ),
                JsonSupport.requiredDoubleField(json, "cross_tactic_model_eligible_rank_penalty"),
                JsonSupport.requiredDoubleField(json, "cross_tactic_changed_cell_rank_penalty"),
                JsonSupport.requiredDoubleField(json, "cross_tactic_changed_net_rank_penalty"),
                JsonSupport.requiredBooleanField(
                    json,
                    "equivalent_driver_post_rewire_sandbox_enabled"
                )
            );
        }

        public Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("allowed_replication_types", allowedReplicationTypes);
            values.put("max_candidate_objects", maxCandidateObjects);
            values.put("max_paths_scanned", maxPathsScanned);
            values.put("max_candidate_sinks", maxCandidateSinks);
            values.put("max_sink_groups", maxSinkGroups);
            values.put("max_replicas", maxReplicas);
            values.put("max_cone_cells", maxConeCells);
            values.put("max_cone_depth", maxConeDepth);
            values.put("max_changed_cells", maxChangedCells);
            values.put("max_changed_nets", maxChangedNets);
            values.put("placement_search_radius_tiles", placementSearchRadiusTiles);
            values.put("cluster_policy", clusterPolicy);
            values.put("only_use_empty_sites", onlyUseEmptySites);
            values.put("repair_mode", repairMode);
            values.put("timeout_sec", timeoutSec);
            values.put("timing_estimate_enabled", timingEstimateEnabled);
            values.put("timing_estimate_max_candidates", timingEstimateMaxCandidates);
            values.put("timing_estimate_use_for_ranking", timingEstimateUseForRanking);
            values.put("timing_estimate_use_for_pruning", timingEstimateUseForPruning);
            values.put(
                "timing_estimate_strong_unfavorable_margin_ps",
                timingEstimateStrongUnfavorableMarginPs
            );
            values.put(
                "timing_estimate_max_boundary_to_output_ratio",
                timingEstimateMaxBoundaryToOutputRatio
            );
            values.put(
                "timing_estimate_geometry_slack_ratio",
                timingEstimateGeometrySlackRatio
            );
            values.put("lut_min_moved_sink_fraction", lutMinMovedSinkFraction);
            values.put("lut_min_moved_sinks_per_replica", lutMinMovedSinksPerReplica);
            values.put("lut_boundary_benefit_gate_mode", lutBoundaryBenefitGateMode);
            values.put("ff_green_fanout_threshold", ffGreenFanoutThreshold);
            values.put("ff_model_eligible_min_fanout", ffModelEligibleMinFanout);
            values.put("ff_large_fanout_benefit_gate_mode", ffLargeFanoutBenefitGateMode);
            values.put("short_cone_benefit_gate_mode", shortConeBenefitGateMode);
            values.put(
                "short_cone_min_marginal_benefit_per_replica",
                shortConeMinMarginalBenefitPerReplica
            );
            values.put("timing_estimate_pruning_mode", timingEstimatePruningMode);
            values.put("load_relief_path_impact_enabled", loadReliefPathImpactEnabled);
            values.put(
                "load_relief_min_route_span_reduction",
                loadReliefMinRouteSpanReduction
            );
            values.put("load_relief_min_fanout_drop", loadReliefMinFanoutDrop);
            values.put(
                "load_relief_min_moved_branch_outlier_score",
                loadReliefMinMovedBranchOutlierScore
            );
            values.put("load_relief_requires_timing_model", loadReliefRequiresTimingModel);
            values.put(
                "short_cone_model_positive_cap_bump_enabled",
                shortConeModelPositiveCapBumpEnabled
            );
            values.put(
                "short_cone_model_positive_cap_bump_max_extra_replicas",
                shortConeModelPositiveCapBumpMaxExtraReplicas
            );
            values.put(
                "short_cone_model_positive_cap_bump_min_benefit_ps",
                shortConeModelPositiveCapBumpMinBenefitPs
            );
            values.put(
                "short_cone_model_positive_cap_bump_max_candidates",
                shortConeModelPositiveCapBumpMaxCandidates
            );
            values.put(
                "cross_tactic_incomplete_timing_fallback_penalty",
                crossTacticIncompleteTimingFallbackPenalty
            );
            values.put(
                "cross_tactic_model_eligible_rank_penalty",
                crossTacticModelEligibleRankPenalty
            );
            values.put(
                "cross_tactic_changed_cell_rank_penalty",
                crossTacticChangedCellRankPenalty
            );
            values.put(
                "cross_tactic_changed_net_rank_penalty",
                crossTacticChangedNetRankPenalty
            );
            values.put(
                "equivalent_driver_post_rewire_sandbox_enabled",
                equivalentDriverPostRewireSandboxEnabled
            );
            return values;
        }

        public boolean sameSemantics(ReplicationActionParams other) {
            return other != null && toMap().equals(other.toMap());
        }
    }

    public static final class SinkGroup {
        public final String groupId;
        public final List<String> sinkPins;

        public SinkGroup(String groupId, List<String> sinkPins) {
            this.groupId = groupId;
            this.sinkPins = sinkPins;
        }

        public static SinkGroup fromJson(String json, int index) {
            String groupId = JsonSupport.optionalStringField(json, "cluster_id");
            if (groupId.isEmpty()) {
                groupId = JsonSupport.optionalStringField(json, "group_id");
            }
            if (groupId.isEmpty()) {
                groupId = index == 0 ? "original" : "replica_" + (index - 1);
            }
            List<String> pins;
            if (!JsonSupport.optionalArrayField(json, "sink_pins").isEmpty()) {
                pins = JsonSupport.stringArrayField(json, "sink_pins");
            } else {
                pins = JsonSupport.stringArrayField(json, "sink_logical_pins");
            }
            return new SinkGroup(groupId, uniqueStrings(pins));
        }
    }

    public static final class PlacementTarget {
        public final String replicaId;
        public final String site;
        public final String bel;
        public final String sourceCell;
        public final String coneCopyId;
        public final String coneCellId;
        public final Double belLocalPlacementQualityScore;
        public final Map<String, Object> belLocalPlacementQualityEvidence;

        public PlacementTarget(String replicaId, String site, String bel) {
            this(replicaId, site, bel, "");
        }

        public PlacementTarget(String replicaId, String site, String bel, String sourceCell) {
            this(replicaId, site, bel, sourceCell, "", "");
        }

        public PlacementTarget(
            String replicaId,
            String site,
            String bel,
            String sourceCell,
            String coneCopyId,
            String coneCellId
        ) {
            this(replicaId, site, bel, sourceCell, coneCopyId, coneCellId, null, Map.of());
        }

        public PlacementTarget(
            String replicaId,
            String site,
            String bel,
            String sourceCell,
            String coneCopyId,
            String coneCellId,
            Double belLocalPlacementQualityScore,
            Map<String, Object> belLocalPlacementQualityEvidence
        ) {
            this.replicaId = replicaId;
            this.site = site;
            this.bel = bel;
            this.sourceCell = sourceCell == null ? "" : sourceCell;
            this.coneCopyId = coneCopyId == null ? "" : coneCopyId;
            this.coneCellId = coneCellId == null ? "" : coneCellId;
            this.belLocalPlacementQualityScore =
                belLocalPlacementQualityScore == null
                    ? null
                    : Math.max(0.0, Math.min(1.0, belLocalPlacementQualityScore));
            this.belLocalPlacementQualityEvidence =
                belLocalPlacementQualityEvidence == null
                    ? Map.of()
                    : new LinkedHashMap<>(belLocalPlacementQualityEvidence);
        }

        public static PlacementTarget fromJson(String json, int index) {
            String replicaId = JsonSupport.optionalStringField(json, "replica_id");
            if (replicaId.isEmpty()) {
                replicaId = "replica_" + index;
            }
            return new PlacementTarget(
                replicaId,
                JsonSupport.requiredStringField(json, "site"),
                JsonSupport.requiredStringField(json, "bel"),
                JsonSupport.optionalStringField(json, "source_cell"),
                JsonSupport.optionalStringField(json, "cone_copy_id"),
                JsonSupport.optionalStringField(json, "cone_cell_id")
            );
        }

        public PlacementTarget forSourceCell(String sourceCell) {
            return new PlacementTarget(
                replicaId,
                site,
                bel,
                sourceCell,
                coneCopyId,
                coneCellId,
                belLocalPlacementQualityScore,
                belLocalPlacementQualityEvidence
            );
        }

        public PlacementTarget forConeCell(String coneCopyId, String coneCellId) {
            return new PlacementTarget(
                replicaId,
                site,
                bel,
                sourceCell,
                coneCopyId,
                coneCellId,
                belLocalPlacementQualityScore,
                belLocalPlacementQualityEvidence
            );
        }

        public PlacementTarget withBelLocalPlacementQuality(
            double score,
            Map<String, Object> evidence
        ) {
            return new PlacementTarget(
                replicaId,
                site,
                bel,
                sourceCell,
                coneCopyId,
                coneCellId,
                score,
                evidence
            );
        }

        public Site resolveSite(Design design) {
            return design.getDevice().getSite(site);
        }

        public BEL resolveBel(Design design) {
            Site resolvedSite = resolveSite(design);
            return resolvedSite == null ? null : resolvedSite.getBEL(bel);
        }

        public boolean isUsableFor(Design design, boolean onlyUseEmptySites) {
            Site resolvedSite = resolveSite(design);
            BEL resolvedBel = resolveBel(design);
            if (resolvedSite == null || resolvedBel == null) {
                return false;
            }
            SiteInst siteInst = design.getSiteInstFromSite(resolvedSite);
            if (siteInst == null) {
                return true;
            }
            if (onlyUseEmptySites && !siteInst.getCells().isEmpty()) {
                return false;
            }
            return siteInst.getCell(resolvedBel) == null;
        }

        public String placementKey() {
            return site + "/" + bel;
        }

        public Map<String, Object> toMap() {
            return toMap(replicaId);
        }

        public Map<String, Object> toMap(String actualReplicaId) {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("replica_id", actualReplicaId);
            if (!sourceCell.isEmpty()) {
                values.put("source_cell", sourceCell);
            }
            if (!coneCopyId.isEmpty()) {
                values.put("cone_copy_id", coneCopyId);
            }
            if (!coneCellId.isEmpty()) {
                values.put("cone_cell_id", coneCellId);
            }
            values.put("site", site);
            values.put("bel", bel);
            if (belLocalPlacementQualityScore != null) {
                values.put("target_placement_quality_score", belLocalPlacementQualityScore);
                values.put("placement_quality_score", belLocalPlacementQualityScore);
                values.put("placement_quality_score_scope", "bel_local_target");
                values.put("bel_local_placement_quality_score", belLocalPlacementQualityScore);
            }
            if (!belLocalPlacementQualityEvidence.isEmpty()) {
                values.put(
                    "placement_quality_evidence",
                    new LinkedHashMap<>(belLocalPlacementQualityEvidence)
                );
                values.put(
                    "bel_local_placement_quality_evidence",
                    new LinkedHashMap<>(belLocalPlacementQualityEvidence)
                );
                PlacementTargetEvidence.copyFlatFields(
                    values,
                    belLocalPlacementQualityEvidence
                );
            }
            return values;
        }
    }

    public static final class ReplicationValidationFailure {
        public final String reason;
        public final String message;

        private ReplicationValidationFailure(String reason, String message) {
            this.reason = reason;
            this.message = message;
        }

        public static ReplicationValidationFailure invalidScope(String message) {
            return new ReplicationValidationFailure(
                "replication_change_scope_invalid",
                message
            );
        }

        public static ReplicationValidationFailure incompleteEvidence(String message) {
            return new ReplicationValidationFailure(
                "replication_certificate_evidence_incomplete",
                message
            );
        }

        public static ReplicationValidationFailure proofFailure(String message) {
            return new ReplicationValidationFailure(
                ReplicationContracts.replicationProofFailureReason(message),
                message
            );
        }
    }

    public static final class TacticMutationResult {
        public final Design design;
        public final String replicationType;
        public final String workerMethod;
        public final String sourceNetName;
        public final String sourcePrimitiveType;
        public final String sourcePhysicalDriverPin;
        public final boolean sourceIsBroadControl;
        public final List<String> changedCells;
        public final List<String> replicaCells;
        public final List<String> replicaNets;
        public final List<String> changedNets;
        public final List<Map<String, Object>> originalSinks;
        public final List<Map<String, Object>> sinkPartition;
        public final Map<String, List<String>> sinkRepartition;
        public final List<Map<String, Object>> preservedBoundaryPins;
        public final Map<String, Object> variantProof;
        public final String sourceToReplica;
        public final String evidenceError;

        public TacticMutationResult(
            Design design,
            String replicationType,
            String workerMethod,
            String sourceNetName,
            String sourcePrimitiveType,
            String sourcePhysicalDriverPin,
            boolean sourceIsBroadControl,
            List<String> changedCells,
            List<String> replicaCells,
            List<String> replicaNets,
            List<String> changedNets,
            List<Map<String, Object>> originalSinks,
            List<Map<String, Object>> sinkPartition,
            Map<String, List<String>> sinkRepartition,
            List<Map<String, Object>> preservedBoundaryPins,
            Map<String, Object> variantProof,
            String sourceToReplica,
            String evidenceError
        ) {
            this.design = design;
            this.replicationType = replicationType;
            this.workerMethod = workerMethod;
            this.sourceNetName = sourceNetName;
            this.sourcePrimitiveType = sourcePrimitiveType;
            this.sourcePhysicalDriverPin = sourcePhysicalDriverPin;
            this.sourceIsBroadControl = sourceIsBroadControl;
            this.changedCells = List.copyOf(changedCells);
            this.replicaCells = List.copyOf(replicaCells);
            this.replicaNets = List.copyOf(replicaNets);
            this.changedNets = List.copyOf(changedNets);
            this.originalSinks = copyMapList(originalSinks);
            this.sinkPartition = copyMapList(sinkPartition);
            this.sinkRepartition = copyStringListMap(sinkRepartition);
            this.preservedBoundaryPins = copyMapList(preservedBoundaryPins);
            this.variantProof = new LinkedHashMap<>(variantProof);
            this.sourceToReplica = sourceToReplica;
            this.evidenceError = evidenceError;
        }

        public static TacticMutationResult incompleteEvidence(
            Design design,
            String replicationType,
            String sourceNetName,
            boolean sourceIsBroadControl,
            String evidenceError
        ) {
            return new TacticMutationResult(
                design,
                replicationType,
                ReplicationContracts.workerMethodForReplicationType(replicationType),
                sourceNetName,
                null,
                null,
                sourceIsBroadControl,
                List.of(),
                List.of(),
                List.of(),
                List.of(sourceNetName),
                List.of(),
                List.of(),
                Map.of(),
                List.of(),
                Map.of(),
                ReplicationContracts.sourceToReplicaForReplicationType(replicationType),
                evidenceError
            );
        }
    }

    public static final class RwRouteRepairEvidence {
        public final String status;
        public final String method;
        public final boolean timingDriven;
        public final boolean softPreserve;
        public final List<String> beforePins;
        public final List<String> afterPins;
        public final Map<String, Object> diagnostics;

        private RwRouteRepairEvidence(
            String status,
            String method,
            boolean timingDriven,
            boolean softPreserve,
            List<String> beforePins,
            List<String> afterPins,
            Map<String, Object> diagnostics
        ) {
            this.status = status;
            this.method = method;
            this.timingDriven = timingDriven;
            this.softPreserve = softPreserve;
            this.beforePins = beforePins;
            this.afterPins = afterPins;
            this.diagnostics = diagnostics == null ? Map.of() : new LinkedHashMap<>(diagnostics);
        }

        public static RwRouteRepairEvidence notRun() {
            return new RwRouteRepairEvidence(
                "not_run",
                "none",
                false,
                false,
                List.of(),
                List.of(),
                Map.of()
            );
        }

        public static RwRouteRepairEvidence ok(
            String method,
            List<String> beforePins,
            List<String> afterPins
        ) {
            return ok(method, false, false, beforePins, afterPins);
        }

        public static RwRouteRepairEvidence ok(
            String method,
            boolean timingDriven,
            boolean softPreserve,
            List<String> beforePins,
            List<String> afterPins
        ) {
            return ok(method, timingDriven, softPreserve, beforePins, afterPins, Map.of());
        }

        public static RwRouteRepairEvidence ok(
            String method,
            boolean timingDriven,
            boolean softPreserve,
            List<String> beforePins,
            List<String> afterPins,
            Map<String, Object> diagnostics
        ) {
            return new RwRouteRepairEvidence(
                "ok",
                method,
                timingDriven,
                softPreserve,
                beforePins,
                afterPins,
                diagnostics
            );
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("status", status);
            result.put("method", method);
            result.put("timing_driven", timingDriven);
            result.put("soft_preserve", softPreserve);
            result.put("unrouted_pin_count_before", beforePins.size());
            result.put("unrouted_pin_count_after", afterPins.size());
            result.put("unrouted_pins_before", beforePins);
            result.put("unrouted_pins_after", afterPins);
            if (!diagnostics.isEmpty()) {
                result.put("diagnostics", diagnostics);
            }
            return result;
        }
    }

    public static final class PinNetEvidence {
        public final String physicalNetName;
        public final EDIFNet logicalNet;
        public final String logicalNetName;

        public PinNetEvidence(
            String physicalNetName,
            EDIFNet logicalNet,
            String logicalNetName
        ) {
            this.physicalNetName = physicalNetName;
            this.logicalNet = logicalNet;
            this.logicalNetName = logicalNetName;
        }

        public boolean sameNet(PinNetEvidence other) {
            if (other == null) {
                return false;
            }
            if (
                logicalNet != null
                    && other.logicalNet != null
                    && (logicalNet == other.logicalNet || logicalNet.equals(other.logicalNet))
            ) {
                return true;
            }
            if (
                physicalNetName != null
                    && other.physicalNetName != null
                    && physicalNetName.equals(other.physicalNetName)
            ) {
                return true;
            }
            int leftStatic = staticNetValue(certificateNetName());
            int rightStatic = staticNetValue(other.certificateNetName());
            if (leftStatic >= 0 && leftStatic == rightStatic) {
                return true;
            }
            return logicalNetName != null
                && other.logicalNetName != null
                && logicalNetName.equals(other.logicalNetName)
                && physicalNetName == null
                && other.physicalNetName == null;
        }

        public String certificateNetName() {
            if (physicalNetName != null && !physicalNetName.isEmpty()) {
                return physicalNetName;
            }
            if (logicalNetName != null && !logicalNetName.isEmpty()) {
                return logicalNetName;
            }
            return "";
        }
    }

    public static final class LogicalPin {
        public final String cellName;
        public final String pinName;

        private LogicalPin(String cellName, String pinName) {
            this.cellName = cellName;
            this.pinName = pinName;
        }

        public static LogicalPin from(String logicalPin) {
            int index = logicalPin.lastIndexOf('/');
            if (index <= 0 || index >= logicalPin.length() - 1) {
                return null;
            }
            return new LogicalPin(
                logicalPin.substring(0, index),
                logicalPin.substring(index + 1)
            );
        }
    }

    public static final class SinkRecoveryResult {
        public final List<String> logicalPins;
        public final List<String> checkedEvidenceSources;
        public final Map<String, Object> ambiguityReport;
        public final Map<String, Object> groupedSinkProof;

        public SinkRecoveryResult(
            List<String> logicalPins,
            List<String> checkedEvidenceSources,
            Map<String, Object> ambiguityReport,
            Map<String, Object> groupedSinkProof
        ) {
            this.logicalPins = List.copyOf(logicalPins);
            this.checkedEvidenceSources = List.copyOf(checkedEvidenceSources);
            this.ambiguityReport = new LinkedHashMap<>(ambiguityReport);
            this.groupedSinkProof = new LinkedHashMap<>(groupedSinkProof);
        }

        public static SinkRecoveryResult ok(
            List<String> logicalPins,
            List<String> checkedEvidenceSources
        ) {
            return new SinkRecoveryResult(
                logicalPins,
                checkedEvidenceSources,
                Map.of(),
                Map.of()
            );
        }

        public static SinkRecoveryResult okGrouped(
            List<String> logicalPins,
            List<String> checkedEvidenceSources,
            Map<String, Object> groupedSinkProof
        ) {
            return new SinkRecoveryResult(
                logicalPins,
                checkedEvidenceSources,
                Map.of(),
                groupedSinkProof
            );
        }
    }

    public static final class SinkLogicalPinEvidence {
        public final String cellName;
        public final String logicalPinName;
        public final String cellType;
        public final String siteName;
        public final String belName;
        public final boolean sourceNetMatches;
        public final boolean physicalNetMatches;
        public final boolean logicalNetMatches;
        public final boolean reachesSitePin;
        public final boolean exactSitePinProof;
        public final boolean strictSiteWireEdifProof;
        public final boolean siteWireMatches;
        public final String physicalNetName;
        public final String logicalNetName;
        public final String physicalPinMapping;
        public final String logicalSiteWire;
        public final String physicalSiteWire;
        public final String logicalSitePin;
        public final String physicalSitePin;
        public final List<String> correspondingSitePins;

        public SinkLogicalPinEvidence(
            String cellName,
            String logicalPinName,
            String cellType,
            String siteName,
            String belName,
            boolean sourceNetMatches,
            boolean physicalNetMatches,
            boolean logicalNetMatches,
            boolean reachesSitePin,
            boolean exactSitePinProof,
            boolean strictSiteWireEdifProof,
            boolean siteWireMatches,
            String physicalNetName,
            String logicalNetName,
            String physicalPinMapping,
            String logicalSiteWire,
            String physicalSiteWire,
            String logicalSitePin,
            String physicalSitePin,
            List<String> correspondingSitePins
        ) {
            this.cellName = cellName;
            this.logicalPinName = logicalPinName;
            this.cellType = cellType;
            this.siteName = siteName;
            this.belName = belName;
            this.sourceNetMatches = sourceNetMatches;
            this.physicalNetMatches = physicalNetMatches;
            this.logicalNetMatches = logicalNetMatches;
            this.reachesSitePin = reachesSitePin;
            this.exactSitePinProof = exactSitePinProof;
            this.strictSiteWireEdifProof = strictSiteWireEdifProof;
            this.siteWireMatches = siteWireMatches;
            this.physicalNetName = physicalNetName;
            this.logicalNetName = logicalNetName;
            this.physicalPinMapping = physicalPinMapping;
            this.logicalSiteWire = logicalSiteWire;
            this.physicalSiteWire = physicalSiteWire;
            this.logicalSitePin = logicalSitePin;
            this.physicalSitePin = physicalSitePin;
            this.correspondingSitePins = List.copyOf(correspondingSitePins);
        }

        public Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("logical_pin", cellName + "/" + logicalPinName);
            result.put("cell_type", cellType);
            result.put("site", siteName);
            result.put("bel", belName);
            result.put("physical_net_matches", physicalNetMatches);
            result.put("logical_net_matches", logicalNetMatches);
            result.put("reaches_site_pin", reachesSitePin);
            result.put("exact_site_pin_proof", exactSitePinProof);
            result.put("strict_site_wire_edif_proof", strictSiteWireEdifProof);
            result.put("site_wire_matches", siteWireMatches);
            result.put("physical_net", physicalNetName);
            result.put("logical_net", logicalNetName);
            result.put("physical_pin_mapping", physicalPinMapping);
            result.put("logical_site_wire", logicalSiteWire);
            result.put("physical_site_wire", physicalSiteWire);
            result.put("logical_site_pin", logicalSitePin);
            result.put("physical_site_pin", physicalSitePin);
            result.put("corresponding_site_pins", correspondingSitePins);
            return result;
        }
    }

    public static final class RecoveredSinkSet {
        public final List<String> logicalPins;
        public final Map<String, String> physicalSitePins;
        public final Map<String, SinkSiteEvidence> sinkSiteEvidence;
        public final String evidenceError;
        public final Map<String, Object> sinkRecoveryAmbiguity;
        public final List<Map<String, Object>> groupedSinkProofs;
        public final List<Map<String, Object>> atomicSinkGroups;
        public final Map<String, String> atomicSinkGroupByPin;

        private RecoveredSinkSet(
            List<String> logicalPins,
            Map<String, String> physicalSitePins,
            Map<String, SinkSiteEvidence> sinkSiteEvidence,
            String evidenceError,
            Map<String, Object> sinkRecoveryAmbiguity,
            List<Map<String, Object>> groupedSinkProofs,
            List<Map<String, Object>> atomicSinkGroups
        ) {
            this.logicalPins = logicalPins;
            this.physicalSitePins = physicalSitePins;
            this.sinkSiteEvidence = sinkSiteEvidence;
            this.evidenceError = evidenceError;
            this.sinkRecoveryAmbiguity = new LinkedHashMap<>(sinkRecoveryAmbiguity);
            this.groupedSinkProofs = copyMapList(groupedSinkProofs);
            this.atomicSinkGroups = copyMapList(atomicSinkGroups);
            this.atomicSinkGroupByPin = atomicSinkGroupByPin(this.atomicSinkGroups);
        }

        public static RecoveredSinkSet ok(
            List<String> logicalPins,
            Map<String, String> physicalSitePins,
            Map<String, SinkSiteEvidence> sinkSiteEvidence
        ) {
            return ok(logicalPins, physicalSitePins, sinkSiteEvidence, List.of());
        }

        public static RecoveredSinkSet ok(
            List<String> logicalPins,
            Map<String, String> physicalSitePins,
            Map<String, SinkSiteEvidence> sinkSiteEvidence,
            List<Map<String, Object>> groupedSinkProofs
        ) {
            return ok(logicalPins, physicalSitePins, sinkSiteEvidence, groupedSinkProofs, List.of());
        }

        public static RecoveredSinkSet ok(
            List<String> logicalPins,
            Map<String, String> physicalSitePins,
            Map<String, SinkSiteEvidence> sinkSiteEvidence,
            List<Map<String, Object>> groupedSinkProofs,
            List<Map<String, Object>> atomicSinkGroups
        ) {
            return new RecoveredSinkSet(
                List.copyOf(logicalPins),
                new LinkedHashMap<>(physicalSitePins),
                new LinkedHashMap<>(sinkSiteEvidence),
                null,
                Map.of(),
                groupedSinkProofs,
                atomicSinkGroups
            );
        }

        public static RecoveredSinkSet error(String message) {
            return error(message, Map.of());
        }

        public static RecoveredSinkSet error(
            String message,
            Map<String, Object> sinkRecoveryAmbiguity
        ) {
            return new RecoveredSinkSet(
                List.of(),
                Map.of(),
                Map.of(),
                message,
                sinkRecoveryAmbiguity,
                List.of(),
                List.of()
            );
        }

        public String siteEvidenceError() {
            for (String logicalPin : logicalPins) {
                SinkSiteEvidence evidence = sinkSiteEvidence.get(logicalPin);
                if (evidence == null
                    || evidence.siteName == null
                    || evidence.siteName.isEmpty()
                    || !evidence.hasCoordinates()) {
                    return "FF-driver sink lacks placement-region evidence: " + logicalPin;
                }
            }
            return null;
        }

        private static Map<String, String> atomicSinkGroupByPin(
            List<Map<String, Object>> atomicSinkGroups
        ) {
            Map<String, String> byPin = new LinkedHashMap<>();
            for (Map<String, Object> group : atomicSinkGroups) {
                Object groupId = group.get("atomic_group_id");
                Object pins = group.get("logical_pins");
                if (!(groupId instanceof String id) || !(pins instanceof List<?> pinList)) {
                    continue;
                }
                for (Object pin : pinList) {
                    if (pin instanceof String logicalPin) {
                        byPin.put(logicalPin, id);
                    }
                }
            }
            return byPin;
        }
    }

    public static final class SinkSiteEvidence {
        public final String physicalSitePin;
        public final String siteName;
        public final String clockRegion;
        public final int siteX;
        public final int siteY;

        private SinkSiteEvidence(
            String physicalSitePin,
            String siteName,
            String clockRegion,
            int siteX,
            int siteY
        ) {
            this.physicalSitePin = physicalSitePin;
            this.siteName = siteName;
            this.clockRegion = clockRegion;
            this.siteX = siteX;
            this.siteY = siteY;
        }

        public static SinkSiteEvidence fromSitePin(SitePinInst pin) {
            Site site = pin.getSite();
            String siteName = site == null ? "" : site.getName();
            String clockRegion = "";
            int siteX = Integer.MIN_VALUE;
            int siteY = Integer.MIN_VALUE;
            if (site != null) {
                if (site.getClockRegion() != null) {
                    clockRegion = String.valueOf(site.getClockRegion());
                }
                siteX = site.getInstanceX();
                siteY = site.getInstanceY();
            }
            return new SinkSiteEvidence(pin.getName(), siteName, clockRegion, siteX, siteY);
        }

        public static SinkSiteEvidence synthetic(
            String physicalSitePin,
            String siteName,
            String clockRegion,
            int siteX,
            int siteY
        ) {
            return new SinkSiteEvidence(physicalSitePin, siteName, clockRegion, siteX, siteY);
        }

        public boolean hasCoordinates() {
            return siteX != Integer.MIN_VALUE && siteY != Integer.MIN_VALUE;
        }
    }

    private static int staticNetValue(String netName) {
        if (netName == null) {
            return -1;
        }
        String normalized = netName.toLowerCase(java.util.Locale.ROOT).trim();
        if (normalized.equals("<const0>")
            || normalized.equals("const0")
            || normalized.equals("global_logic0")
            || normalized.equals("gnd")) {
            return 0;
        }
        if (normalized.equals("<const1>")
            || normalized.equals("const1")
            || normalized.equals("global_logic1")
            || normalized.equals("vcc")) {
            return 1;
        }
        return -1;
    }

    private static List<Map<String, Object>> copyMapList(
        Collection<Map<String, Object>> values
    ) {
        List<Map<String, Object>> copy = new ArrayList<>();
        if (values == null) {
            return copy;
        }
        for (Map<String, Object> value : values) {
            if (value != null) {
                copy.add(new LinkedHashMap<>(value));
            }
        }
        return copy;
    }

    private static Map<String, List<String>> copyStringListMap(
        Map<String, List<String>> values
    ) {
        Map<String, List<String>> copy = new LinkedHashMap<>();
        if (values == null) {
            return copy;
        }
        for (Map.Entry<String, List<String>> entry : values.entrySet()) {
            if (entry.getKey() != null && entry.getValue() != null) {
                copy.put(entry.getKey(), List.copyOf(entry.getValue()));
            }
        }
        return copy;
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> unique = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || seen.contains(value)) {
                continue;
            }
            seen.add(value);
            unique.add(value);
        }
        return unique;
    }
}
