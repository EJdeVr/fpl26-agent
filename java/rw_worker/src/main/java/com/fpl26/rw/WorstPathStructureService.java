package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.device.BEL;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

final class WorstPathStructureService {
    WorstPathStructureResult compute(
        Design design,
        DcpAnalysisCache analysisCache,
        GroupMapping group,
        SeedPathInput worstSeedPath
    ) {
        List<String> orderedCellNames = orderedAdjacentDedupedCellNames(worstSeedPath);
        CellTypeCounts counts = new CellTypeCounts();
        int currentLutChain = 0;
        int currentCarryChain = 0;
        int longestLutChain = 0;
        int longestCarryChain = 0;
        for (String cellName : orderedCellNames) {
            String category = classifyCell(resolveCell(design, analysisCache, group, cellName));
            counts.increment(category);
            if ("lut".equals(category)) {
                currentLutChain++;
            } else {
                currentLutChain = 0;
            }
            if ("carry".equals(category)) {
                currentCarryChain++;
            } else {
                currentCarryChain = 0;
            }
            longestLutChain = Math.max(longestLutChain, currentLutChain);
            longestCarryChain = Math.max(longestCarryChain, currentCarryChain);
        }
        return new WorstPathStructureResult(
            counts,
            longestLutChain,
            longestCarryChain,
            classifyPinCell(design, analysisCache, group, worstSeedPath.timingStartpointPin),
            classifyPinCell(design, analysisCache, group, worstSeedPath.timingEndpointPin),
            orderedCellNames.size()
        );
    }

    private static List<String> orderedAdjacentDedupedCellNames(SeedPathInput seedPath) {
        List<String> result = new ArrayList<>();
        String previous = null;
        for (String pinName : seedPath.orderedPins) {
            String cellName = CandidateGroupMapper.cellNameFromPin(pinName);
            if (cellName == null || cellName.isBlank()) {
                continue;
            }
            if (cellName.equals(previous)) {
                continue;
            }
            result.add(cellName);
            previous = cellName;
        }
        return result;
    }

    private static String classifyPinCell(
        Design design,
        DcpAnalysisCache analysisCache,
        GroupMapping group,
        String pinName
    ) {
        String cellName = CandidateGroupMapper.cellNameFromPin(pinName);
        if (cellName == null || cellName.isBlank()) {
            return "other";
        }
        return classifyCell(resolveCell(design, analysisCache, group, cellName));
    }

    private static Cell resolveCell(
        Design design,
        DcpAnalysisCache analysisCache,
        GroupMapping group,
        String cellName
    ) {
        Cell cell = group.resolvedCellsByName.get(cellName);
        if (cell != null) {
            return cell;
        }
        return analysisCache.cellByName(design, cellName);
    }

    static String classifyCell(Cell cell) {
        if (cell == null) {
            return "other";
        }
        BEL bel = safeBel(cell);
        String evidence = classificationEvidence(cell, bel);
        if (contains(evidence, "DSP")) {
            return "dsp";
        }
        if (contains(evidence, "RAMB") || contains(evidence, "BRAM") || contains(evidence, "FIFO")) {
            return "bram";
        }
        if (contains(evidence, "URAM")) {
            return "uram";
        }
        if (isCarryBel(bel) || contains(evidence, "CARRY")) {
            return "carry";
        }
        if (contains(evidence, "SRL")) {
            return "srl";
        }
        if (contains(evidence, "MUXF")) {
            return "muxf";
        }
        if (isLutBel(bel) || contains(evidence, "LUT")) {
            return "lut";
        }
        if (isFfBel(bel) || startsWithType(cell, "FD")) {
            return "ff";
        }
        return "other";
    }

    private static BEL safeBel(Cell cell) {
        try {
            return cell.getBEL();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static boolean isLutBel(BEL bel) {
        try {
            return bel != null && bel.isLUT();
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static boolean isFfBel(BEL bel) {
        try {
            return bel != null && bel.isFF();
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static boolean isCarryBel(BEL bel) {
        try {
            return bel != null && bel.isCarry();
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static boolean startsWithType(Cell cell, String prefix) {
        String type = safeString(cell.getType());
        return type.toUpperCase(Locale.ROOT).startsWith(prefix);
    }

    private static String classificationEvidence(Cell cell, BEL bel) {
        StringBuilder builder = new StringBuilder();
        appendEvidence(builder, cell.getType());
        appendEvidence(builder, cell.getBELName());
        if (bel != null) {
            appendEvidence(builder, bel.getName());
            appendEvidence(builder, bel.toString());
        }
        try {
            if (cell.getSite() != null && cell.getSite().getSiteTypeEnum() != null) {
                appendEvidence(builder, cell.getSite().getSiteTypeEnum().name());
            }
        } catch (RuntimeException ignored) {
            // Missing site/type evidence should not prevent classification from other strings.
        }
        return builder.toString().toUpperCase(Locale.ROOT);
    }

    private static void appendEvidence(StringBuilder builder, Object value) {
        String text = safeString(value);
        if (!text.isBlank()) {
            builder.append(' ').append(text);
        }
    }

    private static String safeString(Object value) {
        return value == null ? "" : value.toString();
    }

    private static boolean contains(String evidence, String needle) {
        return evidence.contains(needle);
    }
}
