package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.List;

public final class DcpStore {
    private Design currentDesign;
    private DcpAnalysisCache currentAnalysisCache;
    private Path currentPath;
    private long generation;
    private String lastAction = "none";

    public synchronized CheckpointState loadCurrent(Path dcpPath) throws IOException {
        Path normalized = normalizeExistingFile(dcpPath);
        currentDesign = Design.readCheckpoint(normalized);
        currentAnalysisCache = new DcpAnalysisCache();
        currentPath = normalized;
        generation++;
        lastAction = "load_current";
        return state();
    }

    public synchronized CheckpointState writeCurrent(Path dcpPath) throws IOException {
        ensureLoaded();
        Path normalized = dcpPath.toAbsolutePath().normalize();
        Path parent = normalized.getParent();
        if (parent != null) {
            Files.createDirectories(parent);
        }
        currentDesign.writeCheckpoint(normalized);
        currentPath = normalized;
        currentAnalysisCache = new DcpAnalysisCache();
        lastAction = "write_current";
        return state();
    }

    public synchronized CheckpointState reloadFrom(Path dcpPath) throws IOException {
        CheckpointState loaded = loadCurrent(dcpPath);
        lastAction = "reload_from";
        return loaded.withAction(lastAction);
    }

    public synchronized CheckpointState cloneToScratch(Path sourceDcp, Path scratchDcp) throws IOException {
        Path source = normalizeExistingFile(sourceDcp);
        Design sourceDesign = Design.readCheckpoint(source);
        Path scratch = scratchDcp.toAbsolutePath().normalize();
        Path parent = scratch.getParent();
        if (parent != null) {
            Files.createDirectories(parent);
        }
        sourceDesign.writeCheckpoint(scratch);
        currentDesign = sourceDesign;
        currentAnalysisCache = new DcpAnalysisCache();
        currentPath = scratch;
        generation++;
        lastAction = "clone_to_scratch";
        return state();
    }

    public synchronized CheckpointState state() {
        ensureLoaded();
        return stateForPath(currentPath);
    }

    public synchronized Design requireCurrentForFeatures(
        Path expectedPath,
        long expectedByteCount,
        String expectedSha256
    ) {
        ensureLoaded();
        Path normalized = expectedPath.toAbsolutePath().normalize();
        if (!currentPath.equals(normalized)) {
            throw new IllegalArgumentException(
                "Feature checkpoint path does not match loaded checkpoint: " + normalized
            );
        }
        long actualByteCount = fileSize(currentPath);
        if (actualByteCount != expectedByteCount) {
            throw new IllegalArgumentException("Feature checkpoint byte_count mismatch");
        }
        String actualSha256 = sha256(currentPath);
        if (!actualSha256.equals(expectedSha256)) {
            throw new IllegalArgumentException("Feature checkpoint sha256 mismatch");
        }
        return currentDesign;
    }

    public synchronized Design requireCurrentForIdentity(
        Path expectedPath,
        long expectedByteCount,
        String expectedSha256
    ) {
        validateCurrentIdentity(expectedPath, expectedByteCount, expectedSha256);
        return currentDesign;
    }

    public synchronized DcpContext requireCurrentContextForIdentity(
        Path expectedPath,
        long expectedByteCount,
        String expectedSha256
    ) {
        validateCurrentIdentity(expectedPath, expectedByteCount, expectedSha256);
        return new DcpContext(currentDesign, currentAnalysisCache, stateForPath(currentPath));
    }

    private void validateCurrentIdentity(
        Path expectedPath,
        long expectedByteCount,
        String expectedSha256
    ) {
        ensureLoaded();
        Path normalized = expectedPath.toAbsolutePath().normalize();
        long actualByteCount = fileSize(currentPath);
        String actualSha256 = sha256(currentPath);
        List<String> mismatches = new ArrayList<>();
        if (!currentPath.equals(normalized)) {
            mismatches.add("path");
        }
        if (actualByteCount != expectedByteCount) {
            mismatches.add("byte_count");
        }
        if (!actualSha256.equals(expectedSha256)) {
            mismatches.add("sha256");
        }
        if (!mismatches.isEmpty()) {
            throw new IllegalArgumentException(
                "RapidWright checkpoint identity mismatch: mismatches="
                    + String.join(",", mismatches)
                    + " expected path=" + normalized
                    + " byte_count=" + expectedByteCount
                    + " sha256=" + expectedSha256
                    + " loaded path=" + currentPath
                    + " byte_count=" + actualByteCount
                    + " sha256=" + actualSha256
            );
        }
    }

    public synchronized Design requireCurrentDesign() {
        ensureLoaded();
        return currentDesign;
    }

    private CheckpointState stateForPath(Path path) {
        return new CheckpointState(
            path.toString(),
            currentPath.toString(),
            fileSize(path),
            sha256(path),
            generation,
            lastAction
        );
    }

    private static Path normalizeExistingFile(Path dcpPath) throws IOException {
        Path normalized = dcpPath.toAbsolutePath().normalize();
        if (!Files.isRegularFile(normalized)) {
            throw new IOException("Checkpoint file does not exist: " + normalized);
        }
        return normalized;
    }

    private void ensureLoaded() {
        if (currentDesign == null || currentAnalysisCache == null || currentPath == null) {
            throw new IllegalStateException("No checkpoint is loaded");
        }
    }

    private static long fileSize(Path path) {
        try {
            return Files.size(path);
        } catch (IOException exc) {
            return -1L;
        }
    }

    private static String sha256(Path path) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] buffer = new byte[1024 * 1024];
            try (InputStream stream = Files.newInputStream(path)) {
                int read;
                while ((read = stream.read(buffer)) != -1) {
                    digest.update(buffer, 0, read);
                }
            }
            byte[] bytes = digest.digest();
            StringBuilder builder = new StringBuilder(bytes.length * 2);
            for (byte value : bytes) {
                builder.append(String.format("%02x", value));
            }
            return builder.toString();
        } catch (IOException | NoSuchAlgorithmException exc) {
            throw new IllegalStateException("Could not fingerprint checkpoint: " + path, exc);
        }
    }

    public static final class CheckpointState {
        private final String path;
        private final String currentPath;
        private final long byteCount;
        private final String sha256;
        private final long generation;
        private final String action;

        private CheckpointState(
            String path,
            String currentPath,
            long byteCount,
            String sha256,
            long generation,
            String action
        ) {
            this.path = path;
            this.currentPath = currentPath;
            this.byteCount = byteCount;
            this.sha256 = sha256;
            this.generation = generation;
            this.action = action;
        }

        private CheckpointState withAction(String newAction) {
            return new CheckpointState(path, currentPath, byteCount, sha256, generation, newAction);
        }

        public String toJsonFields() {
            return "\"path\":\"" + JsonSupport.escape(path) + "\""
                + ",\"current_path\":\"" + JsonSupport.escape(currentPath) + "\""
                + ",\"byte_count\":" + byteCount
                + ",\"sha256\":\"" + JsonSupport.escape(sha256) + "\""
                + ",\"generation\":" + generation
                + ",\"action\":\"" + JsonSupport.escape(action) + "\"";
        }

        public String path() {
            return path;
        }

        public long byteCount() {
            return byteCount;
        }

        public String sha256() {
            return sha256;
        }
    }
}
