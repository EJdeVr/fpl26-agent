package com.fpl26.rw;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class RwWorkerServer {
    private static final int PROTOCOL_VERSION = 1;
    private static final Pattern ID_PATTERN = Pattern.compile("\"id\"\\s*:\\s*\"([^\"]+)\"");
    private static final Pattern METHOD_PATTERN = Pattern.compile("\"method\"\\s*:\\s*\"([^\"]+)\"");

    private RwWorkerServer() {
    }

    public static void main(String[] args) throws IOException {
        BufferedReader reader = new BufferedReader(
            new InputStreamReader(System.in, StandardCharsets.UTF_8)
        );
        BufferedWriter writer = new BufferedWriter(
            new OutputStreamWriter(System.out, StandardCharsets.UTF_8)
        );

        String line;
        while ((line = reader.readLine()) != null) {
            WorkerRequest request = parseRequest(line);
            boolean shouldExit = handleRequest(request, writer);
            writer.flush();
            if (shouldExit) {
                break;
            }
        }
    }

    private static boolean handleRequest(WorkerRequest request, BufferedWriter writer) throws IOException {
        if (request.id.isEmpty()) {
            writeError(writer, "", "Request id is required");
            return false;
        }
        switch (request.method) {
            case "health":
                writeOk(
                    writer,
                    request.id,
                    "\"status\":\"ok\",\"worker\":\"rw_worker\",\"protocol\":\"stdio-json-v1\""
                );
                return false;
            case "shutdown":
                writeOk(writer, request.id, "\"status\":\"shutting_down\"");
                return true;
            default:
                writeError(writer, request.id, "Unknown method: " + request.method);
                return false;
        }
    }

    private static WorkerRequest parseRequest(String line) {
        String id = match(ID_PATTERN, line);
        String method = match(METHOD_PATTERN, line);
        return new WorkerRequest(id, method);
    }

    private static String match(Pattern pattern, String line) {
        Matcher matcher = pattern.matcher(line);
        if (matcher.find()) {
            return matcher.group(1);
        }
        return "";
    }

    private static void writeOk(BufferedWriter writer, String id, String resultJson) throws IOException {
        writer.write(
            "{\"schema_version\":" + PROTOCOL_VERSION
                + ",\"id\":\"" + escape(id) + "\""
                + ",\"ok\":true"
                + ",\"result\":{" + resultJson + "}"
                + "}"
        );
        writer.newLine();
    }

    private static void writeError(BufferedWriter writer, String id, String message) throws IOException {
        writer.write(
            "{\"schema_version\":" + PROTOCOL_VERSION
                + ",\"id\":\"" + escape(id) + "\""
                + ",\"ok\":false"
                + ",\"error\":\"" + escape(message) + "\""
                + "}"
        );
        writer.newLine();
    }

    private static String escape(String value) {
        return value.replace("\\", "\\\\").replace("\"", "\\\"");
    }

    private static final class WorkerRequest {
        private final String id;
        private final String method;

        private WorkerRequest(String id, String method) {
            this.id = id;
            this.method = method;
        }
    }
}
