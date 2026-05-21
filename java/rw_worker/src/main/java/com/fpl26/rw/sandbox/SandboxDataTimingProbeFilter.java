package com.fpl26.rw.sandbox;

import com.xilinx.rapidwright.design.Net;

import java.util.Locale;

public final class SandboxDataTimingProbeFilter {
    private SandboxDataTimingProbeFilter() {
    }

    public static boolean isDataTimingProbe(
        Net net,
        String netName,
        String sinkPinName
    ) {
        if (net != null) {
            if (safeClockNet(net) || safeStaticNet(net)) {
                return false;
            }
        } else if (isClockLikeNetName(netName) || isStaticLikeNetName(netName)) {
            return false;
        }
        return isDataTimingSinkPin(sinkPinName);
    }

    public static boolean isDataTimingProbe(
        String netName,
        String sinkPinName
    ) {
        return !isClockLikeNetName(netName)
            && !isStaticLikeNetName(netName)
            && isDataTimingSinkPin(sinkPinName);
    }

    public static boolean isDataTimingSinkPin(String sinkPinName) {
        String pin = terminalPinName(sinkPinName);
        if (pin.isEmpty()) {
            return true;
        }
        if (pin.equals("C")
            || pin.equals("CLK")
            || pin.equals("CE")
            || pin.equals("R")
            || pin.equals("S")
            || pin.equals("SR")
            || pin.equals("CLR")
            || pin.equals("PRE")
            || pin.equals("SET")
            || pin.equals("RESET")
            || pin.equals("RST")
        ) {
            return false;
        }
        return !pin.startsWith("CLK")
            && !pin.startsWith("CE")
            && !pin.endsWith("CLK")
            && !pin.endsWith("RESET")
            && !pin.endsWith("RST")
            && !pin.endsWith("CLR")
            && !pin.endsWith("PRE")
            && !pin.endsWith("SET");
    }

    public static String nonDataReason(
        Net net,
        String netName,
        String sinkPinName
    ) {
        if (net != null) {
            if (safeClockNet(net)) {
                return "clock_net";
            }
            if (safeStaticNet(net)) {
                return "static_net";
            }
        } else {
            if (isClockLikeNetName(netName)) {
                return "clock_like_net_name";
            }
            if (isStaticLikeNetName(netName)) {
                return "static_like_net_name";
            }
        }
        return isDataTimingSinkPin(sinkPinName) ? "" : "control_or_clock_sink_pin";
    }

    public static String terminalPinName(String pinName) {
        String value = safeString(pinName).trim();
        if (value.isEmpty()) {
            return "";
        }
        int slash = value.lastIndexOf('/');
        if (slash >= 0 && slash + 1 < value.length()) {
            value = value.substring(slash + 1);
        }
        int dot = value.lastIndexOf('.');
        if (dot >= 0 && dot + 1 < value.length()) {
            value = value.substring(dot + 1);
        }
        return value.toUpperCase(Locale.ROOT);
    }

    private static boolean isClockLikeNetName(String netName) {
        String value = safeString(netName).trim().toLowerCase(Locale.ROOT);
        return value.equals("clk")
            || value.equals("clock")
            || value.endsWith("/clk")
            || value.endsWith("_clk")
            || value.contains("bufg");
    }

    private static boolean isStaticLikeNetName(String netName) {
        String value = safeString(netName).trim().toLowerCase(Locale.ROOT);
        return value.equals("gnd")
            || value.equals("vcc")
            || value.equals("<const0>")
            || value.equals("<const1>")
            || value.contains("global_logic0")
            || value.contains("global_logic1");
    }

    private static boolean safeClockNet(Net net) {
        try {
            return net != null && net.isClockNet();
        } catch (RuntimeException exc) {
            return false;
        }
    }

    private static boolean safeStaticNet(Net net) {
        try {
            return net != null && net.isStaticNet();
        } catch (RuntimeException exc) {
            return false;
        }
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
