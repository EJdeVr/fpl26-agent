package com.fpl26.rw;

import java.io.IOException;
import java.nio.file.Path;

public final class CheckpointService {
    private final DcpStore store;

    public CheckpointService(DcpStore store) {
        this.store = store;
    }

    public String loadCurrent(String dcpPath) throws IOException {
        return store.loadCurrent(Path.of(dcpPath)).toJsonFields();
    }

    public String writeCurrent(String dcpPath) throws IOException {
        return store.writeCurrent(Path.of(dcpPath)).toJsonFields();
    }

    public String reloadFrom(String dcpPath) throws IOException {
        return store.reloadFrom(Path.of(dcpPath)).toJsonFields();
    }

    public String cloneToScratch(String sourceDcp, String scratchDcp) throws IOException {
        return store.cloneToScratch(Path.of(sourceDcp), Path.of(scratchDcp)).toJsonFields();
    }
}
