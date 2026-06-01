package com.fpl26.rw;
import static com.fpl26.rw.CandidateGroupConstants.*;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
final class CongestionOverlapService {
    OverlapResult compute(
            GroupMapping group,
            RouteBranchResult routeBranches,
            EnrichmentOptions options
        ) {
            OverlapResult result = new OverlapResult();
            result.maxOverlapRegionsPerGroup = options.maxOverlapRegionsPerGroup;
            Map<String, Coordinate> groupPips = new LinkedHashMap<>();
            Map<String, Coordinate> worstPathPips = new LinkedHashMap<>();
            int bestRepresentativeRank = Integer.MAX_VALUE;
            for (RouteBranchEvidence branch : routeBranches.branches) {
                for (Map.Entry<String, Coordinate> entry : branch.routePipCoordinatesByKey.entrySet()) {
                    groupPips.putIfAbsent(entry.getKey(), entry.getValue());
                }
                bestRepresentativeRank = Math.min(bestRepresentativeRank, branch.representativePathRank);
            }
            if (bestRepresentativeRank < Integer.MAX_VALUE) {
                for (RouteBranchEvidence branch : routeBranches.branches) {
                    if (branch.representativePathRank == bestRepresentativeRank) {
                        for (
                            Map.Entry<String, Coordinate> entry :
                            branch.routePipCoordinatesByKey.entrySet()
                        ) {
                            worstPathPips.putIfAbsent(entry.getKey(), entry.getValue());
                        }
                    }
                }
            }
            result.totalGroupRoutePipsConsidered = groupPips.size();
            result.totalWorstPathRoutePipsConsidered = worstPathPips.size();
            result.worstPathRoutePipSetSource =
                worstPathPips.isEmpty()
                    ? "unavailable"
                    : "emitted_route_branches_with_lowest_representative_path_rank";
            if (groupPips.isEmpty()) {
                result.diagnostics.add(
                    new OverlapDiagnostic(
                        group.input.candidateGroupId,
                        "route_pips",
                        "group_route_pips_unavailable"
                    )
                );
            }
            if (worstPathPips.isEmpty()) {
                result.diagnostics.add(
                    new OverlapDiagnostic(
                        group.input.candidateGroupId,
                        "worst_path_route_pips",
                        "representative_worst_path_route_pips_unavailable"
                    )
                );
            }
            List<Coordinate> cellCoordinates = new ArrayList<>();
            for (Cell cell : group.resolvedCellsByName.values()) {
                Tile tile = cell.getTile();
                if (tile != null) {
                    cellCoordinates.add(CandidateGroupMapper.coordinateFromTile(tile));
                }
            }
            result.resolvedCellCoordinateCount = cellCoordinates.size();
            if (cellCoordinates.isEmpty()) {
                result.diagnostics.add(
                    new OverlapDiagnostic(
                        group.input.candidateGroupId,
                        "cell_tiles",
                        "group_cell_coordinates_unavailable"
                    )
                );
            }
            sortAndCapOverlap(result);
            return result;
        }
    private static void sortAndCapOverlap(OverlapResult result) {
            result.diagnostics.sort(
                Comparator.comparing((OverlapDiagnostic diagnostic) -> diagnostic.candidateGroupId)
                    .thenComparing(diagnostic -> diagnostic.field)
                    .thenComparing(diagnostic -> diagnostic.reason)
            );
        }
}
