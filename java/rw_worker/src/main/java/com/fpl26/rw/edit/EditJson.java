package com.fpl26.rw.edit;

import com.fpl26.rw.JsonSupport;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;

public final class EditJson {
    private EditJson() {
    }

    public static String intMapJson(Map<String, Integer> values) {
        StringBuilder builder = new StringBuilder("{");
        int index = 0;
        for (Map.Entry<String, Integer> entry : values.entrySet()) {
            if (index > 0) {
                builder.append(',');
            }
            builder.append('"')
                .append(JsonSupport.escape(entry.getKey()))
                .append("\":")
                .append(entry.getValue());
            index++;
        }
        builder.append('}');
        return builder.toString();
    }

    public static String stringArrayJson(List<String> values) {
        StringBuilder builder = new StringBuilder("[");
        for (int index = 0; index < values.size(); index++) {
            if (index > 0) {
                builder.append(',');
            }
            builder.append('"').append(JsonSupport.escape(values.get(index))).append('"');
        }
        builder.append(']');
        return builder.toString();
    }

    public static List<String> optionalStringArrayField(String json, String fieldName) {
        String arrayJson = JsonSupport.optionalArrayField(json, fieldName);
        if (arrayJson.isEmpty()) {
            return List.of();
        }
        return uniqueStrings(JsonSupport.stringArrayField(json, fieldName));
    }

    public static String jsonValue(Object value, boolean sortKeys) {
        if (value == null) {
            return "null";
        }
        if (value instanceof String stringValue) {
            return "\"" + jsonString(stringValue) + "\"";
        }
        if (value instanceof Boolean booleanValue) {
            return booleanValue ? "true" : "false";
        }
        if (value instanceof Integer || value instanceof Long) {
            return value.toString();
        }
        if (value instanceof Float floatValue) {
            if (!Float.isFinite(floatValue)) {
                throw new IllegalArgumentException("Cannot encode non-finite JSON number");
            }
            return jsonFloatingNumber(floatValue);
        }
        if (value instanceof Double doubleValue) {
            if (!Double.isFinite(doubleValue)) {
                throw new IllegalArgumentException("Cannot encode non-finite JSON number");
            }
            return jsonFloatingNumber(doubleValue);
        }
        if (value instanceof Map<?, ?> mapValue) {
            Map<String, Object> normalized = new LinkedHashMap<>();
            for (Map.Entry<?, ?> entry : mapValue.entrySet()) {
                normalized.put(String.valueOf(entry.getKey()), entry.getValue());
            }
            Collection<Map.Entry<String, Object>> entries = normalized.entrySet();
            if (sortKeys) {
                entries = new TreeMap<>(normalized).entrySet();
            }
            StringBuilder builder = new StringBuilder("{");
            int index = 0;
            for (Map.Entry<String, Object> entry : entries) {
                if (index > 0) {
                    builder.append(',');
                }
                builder.append('"')
                    .append(jsonString(entry.getKey()))
                    .append("\":")
                    .append(jsonValue(entry.getValue(), sortKeys));
                index++;
            }
            builder.append('}');
            return builder.toString();
        }
        if (value instanceof Iterable<?> iterableValue) {
            StringBuilder builder = new StringBuilder("[");
            int index = 0;
            for (Object item : iterableValue) {
                if (index > 0) {
                    builder.append(',');
                }
                builder.append(jsonValue(item, sortKeys));
                index++;
            }
            builder.append(']');
            return builder.toString();
        }
        throw new IllegalArgumentException("Unsupported JSON value: " + value.getClass().getName());
    }

    private static String jsonFloatingNumber(double value) {
        String text = Double.toString(value);
        int exponentIndex = text.indexOf('E');
        if (exponentIndex < 0) {
            return text;
        }
        double magnitudeValue = Math.abs(value);
        if (magnitudeValue >= 1e-4 && magnitudeValue < 1e16) {
            String plain = BigDecimal.valueOf(value).toPlainString();
            return plain.indexOf('.') < 0 ? plain + ".0" : plain;
        }
        String mantissa = text.substring(0, exponentIndex);
        if (mantissa.endsWith(".0")) {
            mantissa = mantissa.substring(0, mantissa.length() - 2);
        }
        int exponent = Integer.parseInt(text.substring(exponentIndex + 1));
        int magnitude = Math.abs(exponent);
        return mantissa
            + "e"
            + (exponent < 0 ? "-" : "+")
            + (magnitude < 10 ? "0" : "")
            + magnitude;
    }

    public static Map<String, Object> optionalObjectMapField(String json, String key) {
        String objectJson = JsonSupport.optionalObjectField(json, key);
        if (objectJson.isEmpty()) {
            return Map.of();
        }
        Object parsed = SimpleJsonParser.parse(objectJson);
        if (!(parsed instanceof Map<?, ?> parsedMap)) {
            return Map.of();
        }
        Map<String, Object> values = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
            if (entry.getKey() instanceof String name) {
                values.put(name, entry.getValue());
            }
        }
        return values;
    }

    public static String jsonString(String value) {
        StringBuilder builder = new StringBuilder();
        for (int index = 0; index < value.length(); index++) {
            char ch = value.charAt(index);
            switch (ch) {
                case '\\':
                    builder.append("\\\\");
                    break;
                case '"':
                    builder.append("\\\"");
                    break;
                case '\n':
                    builder.append("\\n");
                    break;
                case '\r':
                    builder.append("\\r");
                    break;
                case '\t':
                    builder.append("\\t");
                    break;
                default:
                    if (ch < 0x20) {
                        builder.append(String.format("\\u%04x", (int) ch));
                    } else {
                        builder.append(ch);
                    }
                    break;
            }
        }
        return builder.toString();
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

    public static final class SimpleJsonParser {
        private final String json;
        private int index;

        private SimpleJsonParser(String json) {
            this.json = json;
        }

        public static Object parse(String json) {
            SimpleJsonParser parser = new SimpleJsonParser(json);
            Object value = parser.parseValue();
            parser.skipWhitespace();
            if (parser.index != parser.json.length()) {
                throw new IllegalArgumentException("replication_plan has trailing JSON content");
            }
            return value;
        }

        private Object parseValue() {
            skipWhitespace();
            if (index >= json.length()) {
                throw new IllegalArgumentException("replication_plan JSON is incomplete");
            }
            char ch = json.charAt(index);
            if (ch == '{') {
                return parseObject();
            }
            if (ch == '[') {
                return parseArray();
            }
            if (ch == '"') {
                return parseString();
            }
            if (json.startsWith("true", index)) {
                index += 4;
                return Boolean.TRUE;
            }
            if (json.startsWith("false", index)) {
                index += 5;
                return Boolean.FALSE;
            }
            if (json.startsWith("null", index)) {
                index += 4;
                return null;
            }
            return parseNumber();
        }

        private Map<String, Object> parseObject() {
            expect('{');
            Map<String, Object> values = new LinkedHashMap<>();
            skipWhitespace();
            if (consume('}')) {
                return values;
            }
            while (true) {
                skipWhitespace();
                if (index >= json.length() || json.charAt(index) != '"') {
                    throw new IllegalArgumentException("replication_plan object key must be a string");
                }
                String key = parseString();
                skipWhitespace();
                expect(':');
                values.put(key, parseValue());
                skipWhitespace();
                if (consume('}')) {
                    return values;
                }
                expect(',');
            }
        }

        private List<Object> parseArray() {
            expect('[');
            List<Object> values = new ArrayList<>();
            skipWhitespace();
            if (consume(']')) {
                return values;
            }
            while (true) {
                values.add(parseValue());
                skipWhitespace();
                if (consume(']')) {
                    return values;
                }
                expect(',');
            }
        }

        private String parseString() {
            expect('"');
            StringBuilder builder = new StringBuilder();
            while (index < json.length()) {
                char ch = json.charAt(index++);
                if (ch == '"') {
                    return builder.toString();
                }
                if (ch != '\\') {
                    builder.append(ch);
                    continue;
                }
                if (index >= json.length()) {
                    throw new IllegalArgumentException("replication_plan string escape is incomplete");
                }
                char escaped = json.charAt(index++);
                switch (escaped) {
                    case '"':
                    case '\\':
                    case '/':
                        builder.append(escaped);
                        break;
                    case 'b':
                        builder.append('\b');
                        break;
                    case 'f':
                        builder.append('\f');
                        break;
                    case 'n':
                        builder.append('\n');
                        break;
                    case 'r':
                        builder.append('\r');
                        break;
                    case 't':
                        builder.append('\t');
                        break;
                    case 'u':
                        builder.append(parseUnicodeEscape());
                        break;
                    default:
                        throw new IllegalArgumentException("replication_plan string escape is invalid");
                }
            }
            throw new IllegalArgumentException("replication_plan string is unterminated");
        }

        private char parseUnicodeEscape() {
            if (index + 4 > json.length()) {
                throw new IllegalArgumentException("replication_plan unicode escape is incomplete");
            }
            String hex = json.substring(index, index + 4);
            index += 4;
            try {
                return (char) Integer.parseInt(hex, 16);
            } catch (NumberFormatException exc) {
                throw new IllegalArgumentException("replication_plan unicode escape is invalid");
            }
        }

        private Number parseNumber() {
            int start = index;
            if (index < json.length() && json.charAt(index) == '-') {
                index++;
            }
            while (index < json.length() && Character.isDigit(json.charAt(index))) {
                index++;
            }
            boolean floating = false;
            if (index < json.length() && json.charAt(index) == '.') {
                floating = true;
                index++;
                while (index < json.length() && Character.isDigit(json.charAt(index))) {
                    index++;
                }
            }
            if (
                index < json.length()
                    && (json.charAt(index) == 'e' || json.charAt(index) == 'E')
            ) {
                floating = true;
                index++;
                if (
                    index < json.length()
                        && (json.charAt(index) == '+' || json.charAt(index) == '-')
                ) {
                    index++;
                }
                while (index < json.length() && Character.isDigit(json.charAt(index))) {
                    index++;
                }
            }
            if (start == index) {
                throw new IllegalArgumentException("replication_plan number is invalid");
            }
            String token = json.substring(start, index);
            try {
                if (floating) {
                    return Double.valueOf(token);
                }
                return Long.valueOf(token);
            } catch (NumberFormatException exc) {
                throw new IllegalArgumentException("replication_plan number is invalid");
            }
        }

        private void skipWhitespace() {
            while (index < json.length() && Character.isWhitespace(json.charAt(index))) {
                index++;
            }
        }

        private boolean consume(char expected) {
            if (index < json.length() && json.charAt(index) == expected) {
                index++;
                return true;
            }
            return false;
        }

        private void expect(char expected) {
            if (index >= json.length() || json.charAt(index) != expected) {
                throw new IllegalArgumentException(
                    "replication_plan JSON expected '" + expected + "'"
                );
            }
            index++;
        }
    }
}
