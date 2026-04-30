package com.fpl26.rw;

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
        CheckpointService checkpointService = new CheckpointService(new DcpStore());

        String line;
        while ((line = reader.readLine()) != null) {
            WorkerRequest request = parseRequest(line);
            boolean shouldExit = handleRequest(request, checkpointService, writer);
            writer.flush();
            if (shouldExit) {
                break;
            }
        }
    }

    private static boolean handleRequest(
        WorkerRequest request,
        CheckpointService checkpointService,
        BufferedWriter writer
    ) throws IOException {
        if (request.id.isEmpty()) {
            writeError(writer, "", "Request id is required");
            return false;
        }
        try {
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
                        JsonSupport.requiredStringField(request.rawJson, "dcp_path")
                    ));
                    return false;
                case "write_current":
                    writeOk(writer, request.id, checkpointService.writeCurrent(
                        JsonSupport.requiredStringField(request.rawJson, "dcp_path")
                    ));
                    return false;
                case "reload_from":
                    writeOk(writer, request.id, checkpointService.reloadFrom(
                        JsonSupport.requiredStringField(request.rawJson, "dcp_path")
                    ));
                    return false;
                case "clone_to_scratch":
                    writeOk(writer, request.id, checkpointService.cloneToScratch(
                        JsonSupport.requiredStringField(request.rawJson, "source_dcp"),
                        JsonSupport.requiredStringField(request.rawJson, "scratch_dcp")
                    ));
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
        String id = JsonSupport.optionalStringField(line, "id");
        String method = JsonSupport.optionalStringField(line, "method");
        return new WorkerRequest(id, method, line);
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
        private final String rawJson;

        private WorkerRequest(String id, String method, String rawJson) {
            this.id = id;
            this.method = method;
            this.rawJson = rawJson;
        }
    }
}
