package com.fpl26.rw.sandbox;

import com.xilinx.rapidwright.design.Design;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Bounded cache for edited sandbox Design objects between prepare/diff and
 * timing stages. The policy is budget-only: budget zero disables caching, and
 * designs are cached in first-fit order until the configured MB budget is full.
 */
public final class SandboxDesignCache {
    private final long memoryBudgetMb;
    private final Map<String, CachedDesign> cachedDesigns = new LinkedHashMap<>();
    private long usedMemoryMb;
    private int storeAttempts;
    private int storeHits;
    private int storeMisses;
    private int takeHits;
    private int takeMisses;

    public SandboxDesignCache(long memoryBudgetMb) {
        this.memoryBudgetMb = Math.max(0L, memoryBudgetMb);
    }

    public synchronized boolean putIfRoom(String key, Design design, long estimatedMemoryMb) {
        storeAttempts++;
        String safeKey = safeString(key);
        long safeEstimate = Math.max(1L, estimatedMemoryMb);
        if (
            safeKey.isEmpty()
                || design == null
                || memoryBudgetMb <= 0L
                || safeEstimate > memoryBudgetMb
                || usedMemoryMb + safeEstimate > memoryBudgetMb
                || cachedDesigns.containsKey(safeKey)
        ) {
            storeMisses++;
            return false;
        }
        cachedDesigns.put(safeKey, new CachedDesign(design, safeEstimate));
        usedMemoryMb += safeEstimate;
        storeHits++;
        return true;
    }

    public synchronized Design take(String key) {
        String safeKey = safeString(key);
        CachedDesign cached = cachedDesigns.remove(safeKey);
        if (cached == null) {
            takeMisses++;
            return null;
        }
        usedMemoryMb = Math.max(0L, usedMemoryMb - cached.estimatedMemoryMb());
        takeHits++;
        return cached.design();
    }

    public synchronized boolean contains(String key) {
        return cachedDesigns.containsKey(safeString(key));
    }

    public synchronized Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("memory_budget_mb", memoryBudgetMb);
        values.put("used_memory_mb", usedMemoryMb);
        values.put("cached_design_count", cachedDesigns.size());
        values.put("store_attempt_count", storeAttempts);
        values.put("store_hit_count", storeHits);
        values.put("store_miss_count", storeMisses);
        values.put("take_hit_count", takeHits);
        values.put("take_miss_count", takeMisses);
        return Collections.unmodifiableMap(values);
    }

    public static long estimateDesignMemoryMb(
        Path originalDcp,
        SandboxPhysicalSnapshot snapshot
    ) {
        long dcpBytes = 0L;
        try {
            if (originalDcp != null && Files.exists(originalDcp)) {
                dcpBytes = Files.size(originalDcp);
            }
        } catch (RuntimeException | java.io.IOException ignored) {
        }
        long fileMb = (dcpBytes + 1_048_575L) / 1_048_576L;
        SandboxPhysicalSnapshot safeSnapshot = snapshot == null
            ? new SandboxPhysicalSnapshot(Map.of(), Map.of(), Map.of())
            : snapshot;
        long objectMb = (
            safeSnapshot.cells().size()
                + safeSnapshot.nets().size()
                + safeSnapshot.logicalPinToNet().size()
                + 49_999L
        ) / 50_000L;
        return Math.max(1L, fileMb + objectMb);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private record CachedDesign(Design design, long estimatedMemoryMb) {
        private CachedDesign {
            estimatedMemoryMb = Math.max(1L, estimatedMemoryMb);
        }
    }
}
