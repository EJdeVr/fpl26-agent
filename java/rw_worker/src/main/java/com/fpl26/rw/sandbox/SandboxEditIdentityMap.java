package com.fpl26.rw.sandbox;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TreeMap;

/**
 * Minimal identity/remap metadata needed to resolve canonical probes in either
 * the original/no-op design or an edited design. This is not timing intent: it
 * does not select probes or score candidates.
 */
public record SandboxEditIdentityMap(
    Map<String, String> originalToCloneCellNames,
    Map<String, String> originalToReplacementNetNames,
    Map<String, String> movedSinkOriginalNetNames,
    Map<String, String> movedSinkEditedNetNames,
    Map<String, String> equivalentDriverSourceToDestinationNetNames
) {
    public SandboxEditIdentityMap {
        originalToCloneCellNames = immutableSortedStringMap(originalToCloneCellNames);
        originalToReplacementNetNames = immutableSortedStringMap(originalToReplacementNetNames);
        movedSinkOriginalNetNames = immutableSortedStringMap(movedSinkOriginalNetNames);
        movedSinkEditedNetNames = immutableSortedStringMap(movedSinkEditedNetNames);
        equivalentDriverSourceToDestinationNetNames =
            immutableSortedStringMap(equivalentDriverSourceToDestinationNetNames);
    }

    public static SandboxEditIdentityMap empty() {
        return new SandboxEditIdentityMap(Map.of(), Map.of(), Map.of(), Map.of(), Map.of());
    }

    public String resolveCellName(String cellName, boolean originalNoop) {
        String safe = safeString(cellName);
        if (safe.isEmpty()) {
            return "";
        }
        if (!originalNoop) {
            return originalToCloneCellNames.getOrDefault(safe, safe);
        }
        String original = reverseLookup(originalToCloneCellNames, safe);
        return original.isEmpty() ? safe : original;
    }

    public String resolveNetName(String netName, boolean originalNoop) {
        String safe = safeString(netName);
        if (safe.isEmpty()) {
            return "";
        }
        if (!originalNoop) {
            String replacement = originalToReplacementNetNames.get(safe);
            if (replacement == null || replacement.isEmpty()) {
                replacement = equivalentDriverSourceToDestinationNetNames.get(safe);
            }
            return replacement == null || replacement.isEmpty() ? safe : replacement;
        }
        String original = reverseLookup(originalToReplacementNetNames, safe);
        if (original.isEmpty()) {
            original = reverseLookup(equivalentDriverSourceToDestinationNetNames, safe);
        }
        return original.isEmpty() ? safe : original;
    }

    public String resolveMovedSinkNet(String sinkPin, boolean originalNoop) {
        String safe = safeString(sinkPin);
        if (safe.isEmpty()) {
            return "";
        }
        return originalNoop
            ? movedSinkOriginalNetNames.getOrDefault(safe, "")
            : movedSinkEditedNetNames.getOrDefault(safe, "");
    }

    public String resolveLogicalPin(String logicalPin, boolean originalNoop) {
        String safe = safeString(logicalPin);
        int slash = safe.lastIndexOf('/');
        if (slash <= 0 || slash >= safe.length() - 1) {
            return safe;
        }
        String cellName = safe.substring(0, slash);
        String pinName = safe.substring(slash + 1);
        String resolvedCell = resolveCellName(cellName, originalNoop);
        return resolvedCell.isEmpty() ? safe : resolvedCell + "/" + pinName;
    }

    private static String reverseLookup(Map<String, String> map, String value) {
        if (map == null || value == null || value.isEmpty()) {
            return "";
        }
        for (Map.Entry<String, String> entry : map.entrySet()) {
            if (value.equals(entry.getValue())) {
                return entry.getKey();
            }
        }
        return "";
    }

    private static Map<String, String> immutableSortedStringMap(Map<String, String> values) {
        Map<String, String> sorted = new TreeMap<>();
        if (values != null) {
            for (Map.Entry<String, String> entry : values.entrySet()) {
                String key = safeString(entry.getKey());
                if (!key.isEmpty()) {
                    sorted.put(key, safeString(entry.getValue()));
                }
            }
        }
        return Collections.unmodifiableMap(new LinkedHashMap<>(sorted));
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

}
