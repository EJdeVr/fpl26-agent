package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

public final class DcpStore {
    private Design currentDesign;
    private Path currentPath;
    private long generation;
    private String lastAction = "none";

    public synchronized CheckpointState loadCurrent(Path dcpPath) throws IOException {
        Path normalized = normalizeExistingFile(dcpPath);
        currentDesign = Design.readCheckpoint(normalized);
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
        lastAction = "write_current";
        return stateForPath(normalized);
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
        currentPath = scratch;
        generation++;
        lastAction = "clone_to_scratch";
        return state();
    }

    public synchronized CheckpointState state() {
        ensureLoaded();
        return stateForPath(currentPath);
    }

    private CheckpointState stateForPath(Path path) {
        return new CheckpointState(
            path.toString(),
            currentPath.toString(),
            fileSize(path),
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
        if (currentDesign == null || currentPath == null) {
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

    public static final class CheckpointState {
        private final String path;
        private final String currentPath;
        private final long byteCount;
        private final long generation;
        private final String action;

        private CheckpointState(
            String path,
            String currentPath,
            long byteCount,
            long generation,
            String action
        ) {
            this.path = path;
            this.currentPath = currentPath;
            this.byteCount = byteCount;
            this.generation = generation;
            this.action = action;
        }

        private CheckpointState withAction(String newAction) {
            return new CheckpointState(path, currentPath, byteCount, generation, newAction);
        }

        public String toJsonFields() {
            return "\"path\":\"" + JsonSupport.escape(path) + "\""
                + ",\"current_path\":\"" + JsonSupport.escape(currentPath) + "\""
                + ",\"byte_count\":" + byteCount
                + ",\"generation\":" + generation
                + ",\"action\":\"" + JsonSupport.escape(action) + "\"";
        }
    }
}
