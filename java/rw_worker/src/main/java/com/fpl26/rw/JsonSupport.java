package com.fpl26.rw;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class JsonSupport {
    private JsonSupport() {
    }

    public static String requiredStringField(String json, String fieldName) {
        String value = optionalStringField(json, fieldName);
        if (value.isEmpty()) {
            throw new IllegalArgumentException("Request field is required: " + fieldName);
        }
        return value;
    }

    public static int requiredIntField(String json, String fieldName) {
        Pattern pattern = Pattern.compile("\"" + Pattern.quote(fieldName) + "\"\\s*:\\s*([-+]?[0-9]+)");
        Matcher matcher = pattern.matcher(json);
        if (!matcher.find()) {
            throw new IllegalArgumentException("Request integer field is required: " + fieldName);
        }
        return Integer.parseInt(matcher.group(1));
    }

    public static int optionalIntField(String json, String fieldName, int defaultValue) {
        Pattern pattern = Pattern.compile("\"" + Pattern.quote(fieldName) + "\"\\s*:\\s*([-+]?[0-9]+)");
        Matcher matcher = pattern.matcher(json);
        if (!matcher.find()) {
            return defaultValue;
        }
        return Integer.parseInt(matcher.group(1));
    }

    public static int requiredStrictIntField(String json, String fieldName) {
        Pattern pattern = Pattern.compile(
            "\"" + Pattern.quote(fieldName) + "\"\\s*:\\s*(-?(?:0|[1-9][0-9]*))(?=\\s*(?:[,}\\]]))"
        );
        Matcher matcher = pattern.matcher(json);
        if (!matcher.find()) {
            throw new IllegalArgumentException("Request integer field is required: " + fieldName);
        }
        return Integer.parseInt(matcher.group(1));
    }

    public static boolean requiredBooleanField(String json, String fieldName) {
        Pattern pattern = Pattern.compile("\"" + Pattern.quote(fieldName) + "\"\\s*:\\s*(true|false)");
        Matcher matcher = pattern.matcher(json);
        if (!matcher.find()) {
            throw new IllegalArgumentException("Request boolean field is required: " + fieldName);
        }
        return Boolean.parseBoolean(matcher.group(1));
    }

    public static long requiredLongField(String json, String fieldName) {
        Pattern pattern = Pattern.compile("\"" + Pattern.quote(fieldName) + "\"\\s*:\\s*([-+]?[0-9]+)");
        Matcher matcher = pattern.matcher(json);
        if (!matcher.find()) {
            throw new IllegalArgumentException("Request integer field is required: " + fieldName);
        }
        return Long.parseLong(matcher.group(1));
    }

    public static long requiredStrictLongField(String json, String fieldName) {
        Pattern pattern = Pattern.compile(
            "\"" + Pattern.quote(fieldName) + "\"\\s*:\\s*(-?(?:0|[1-9][0-9]*))(?=\\s*(?:[,}\\]]))"
        );
        Matcher matcher = pattern.matcher(json);
        if (!matcher.find()) {
            throw new IllegalArgumentException("Request integer field is required: " + fieldName);
        }
        return Long.parseLong(matcher.group(1));
    }

    public static String requiredObjectField(String json, String fieldName) {
        int nameIndex = json.indexOf("\"" + fieldName + "\"");
        if (nameIndex < 0) {
            throw new IllegalArgumentException("Request object field is required: " + fieldName);
        }
        int colonIndex = json.indexOf(':', nameIndex);
        if (colonIndex < 0) {
            throw new IllegalArgumentException("Request object field is malformed: " + fieldName);
        }
        int startIndex = colonIndex + 1;
        while (startIndex < json.length() && Character.isWhitespace(json.charAt(startIndex))) {
            startIndex++;
        }
        if (startIndex >= json.length() || json.charAt(startIndex) != '{') {
            throw new IllegalArgumentException("Request object field must be an object: " + fieldName);
        }
        int depth = 0;
        boolean inString = false;
        boolean escaping = false;
        for (int index = startIndex; index < json.length(); index++) {
            char ch = json.charAt(index);
            if (escaping) {
                escaping = false;
                continue;
            }
            if (ch == '\\') {
                escaping = inString;
                continue;
            }
            if (ch == '"') {
                inString = !inString;
                continue;
            }
            if (inString) {
                continue;
            }
            if (ch == '{') {
                depth++;
            } else if (ch == '}') {
                depth--;
                if (depth == 0) {
                    return json.substring(startIndex, index + 1);
                }
            }
        }
        throw new IllegalArgumentException("Request object field is unterminated: " + fieldName);
    }

    public static String optionalObjectField(String json, String fieldName) {
        try {
            return requiredObjectField(json, fieldName);
        } catch (IllegalArgumentException exc) {
            return "";
        }
    }

    public static String requiredArrayField(String json, String fieldName) {
        int nameIndex = json.indexOf("\"" + fieldName + "\"");
        if (nameIndex < 0) {
            throw new IllegalArgumentException("Request array field is required: " + fieldName);
        }
        int colonIndex = json.indexOf(':', nameIndex);
        if (colonIndex < 0) {
            throw new IllegalArgumentException("Request array field is malformed: " + fieldName);
        }
        int startIndex = colonIndex + 1;
        while (startIndex < json.length() && Character.isWhitespace(json.charAt(startIndex))) {
            startIndex++;
        }
        if (startIndex >= json.length() || json.charAt(startIndex) != '[') {
            throw new IllegalArgumentException("Request array field must be an array: " + fieldName);
        }
        int depth = 0;
        boolean inString = false;
        boolean escaping = false;
        for (int index = startIndex; index < json.length(); index++) {
            char ch = json.charAt(index);
            if (escaping) {
                escaping = false;
                continue;
            }
            if (ch == '\\') {
                escaping = inString;
                continue;
            }
            if (ch == '"') {
                inString = !inString;
                continue;
            }
            if (inString) {
                continue;
            }
            if (ch == '[') {
                depth++;
            } else if (ch == ']') {
                depth--;
                if (depth == 0) {
                    return json.substring(startIndex, index + 1);
                }
            }
        }
        throw new IllegalArgumentException("Request array field is unterminated: " + fieldName);
    }

    public static String optionalArrayField(String json, String fieldName) {
        try {
            return requiredArrayField(json, fieldName);
        } catch (IllegalArgumentException exc) {
            return "";
        }
    }

    public static double requiredDoubleField(String json, String fieldName) {
        Pattern pattern = Pattern.compile(
            "\"" + Pattern.quote(fieldName) + "\"\\s*:\\s*([-+]?(?:[0-9]+(?:\\.[0-9]*)?|\\.[0-9]+)(?:[eE][-+]?[0-9]+)?)"
        );
        Matcher matcher = pattern.matcher(json);
        if (!matcher.find()) {
            throw new IllegalArgumentException("Request number field is required: " + fieldName);
        }
        return Double.parseDouble(matcher.group(1));
    }

    public static java.util.List<String> stringArrayField(String json, String fieldName) {
        String array = requiredArrayField(json, fieldName);
        java.util.List<String> values = new java.util.ArrayList<>();
        Pattern pattern = Pattern.compile("\"((?:\\\\.|[^\"])*)\"");
        Matcher matcher = pattern.matcher(array);
        while (matcher.find()) {
            values.add(unescape(matcher.group(1)));
        }
        return values;
    }

    public static java.util.List<String> objectArrayItems(String arrayJson) {
        java.util.List<String> objects = new java.util.ArrayList<>();
        int depth = 0;
        int startIndex = -1;
        boolean inString = false;
        boolean escaping = false;
        for (int index = 0; index < arrayJson.length(); index++) {
            char ch = arrayJson.charAt(index);
            if (escaping) {
                escaping = false;
                continue;
            }
            if (ch == '\\') {
                escaping = inString;
                continue;
            }
            if (ch == '"') {
                inString = !inString;
                continue;
            }
            if (inString) {
                continue;
            }
            if (ch == '{') {
                if (depth == 0) {
                    startIndex = index;
                }
                depth++;
            } else if (ch == '}') {
                depth--;
                if (depth == 0 && startIndex >= 0) {
                    objects.add(arrayJson.substring(startIndex, index + 1));
                    startIndex = -1;
                }
            }
        }
        return objects;
    }

    public static String optionalStringField(String json, String fieldName) {
        int nameIndex = json.indexOf("\"" + fieldName + "\"");
        if (nameIndex < 0) {
            return "";
        }
        int colonIndex = json.indexOf(':', nameIndex);
        if (colonIndex < 0) {
            return "";
        }
        int startIndex = colonIndex + 1;
        while (startIndex < json.length() && Character.isWhitespace(json.charAt(startIndex))) {
            startIndex++;
        }
        if (startIndex >= json.length() || json.charAt(startIndex) != '"') {
            return "";
        }
        StringBuilder value = new StringBuilder();
        boolean escaping = false;
        for (int index = startIndex + 1; index < json.length(); index++) {
            char ch = json.charAt(index);
            if (escaping) {
                value.append('\\').append(ch);
                escaping = false;
                continue;
            }
            if (ch == '\\') {
                escaping = true;
                continue;
            }
            if (ch == '"') {
                return unescape(value.toString());
            }
            value.append(ch);
        }
        return "";
    }

    public static String escape(String value) {
        return value
            .replace("\\", "\\\\")
            .replace("\"", "\\\"")
            .replace("\n", "\\n")
            .replace("\r", "\\r");
    }

    private static String unescape(String value) {
        StringBuilder builder = new StringBuilder();
        boolean escaping = false;
        for (int index = 0; index < value.length(); index++) {
            char ch = value.charAt(index);
            if (!escaping) {
                if (ch == '\\') {
                    escaping = true;
                } else {
                    builder.append(ch);
                }
                continue;
            }
            switch (ch) {
                case '\\':
                case '"':
                case '/':
                    builder.append(ch);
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
                default:
                    builder.append(ch);
                    break;
            }
            escaping = false;
        }
        if (escaping) {
            builder.append('\\');
        }
        return builder.toString();
    }
}
