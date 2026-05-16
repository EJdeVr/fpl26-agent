package com.fpl26.rw.edit;

import com.xilinx.rapidwright.design.Net;

import java.lang.reflect.Method;
import java.util.List;
import java.util.Locale;

public final class NetSafety {
    private NetSafety() {
    }

    public static boolean routeFixed(Net net) {
        for (String methodName : List.of("isRouteFixed", "isRoutingFixed", "hasFixedRouting")) {
            try {
                Method method = net.getClass().getMethod(methodName);
                Object value = method.invoke(net);
                if (Boolean.TRUE.equals(value)) {
                    return true;
                }
            } catch (ReflectiveOperationException ignored) {
                // RapidWright versions differ; absence means this predicate is unavailable.
            }
        }
        return false;
    }

    public static boolean staticLike(String netName) {
        if (netName == null) {
            return false;
        }
        String normalized = netName.toLowerCase(Locale.ROOT).trim();
        return normalized.equals("<const0>")
            || normalized.equals("<const1>")
            || normalized.equals("const0")
            || normalized.equals("const1")
            || normalized.equals("global_logic0")
            || normalized.equals("global_logic1")
            || normalized.equals("gnd")
            || normalized.equals("vcc");
    }

    public static boolean clockLike(String netName) {
        if (netName == null) {
            return false;
        }
        String upper = netName.toUpperCase(Locale.ROOT);
        String tokenized = upper
            .replace('/', '_')
            .replace('.', '_')
            .replace('[', '_')
            .replace(']', '_');
        if (upper.contains("CLOCK")
            || upper.contains("BUFG")
            || upper.endsWith("_CLK")
            || upper.contains("_CLK_")
            || upper.contains("CLK[")) {
            return true;
        }
        for (String part : tokenized.split("_")) {
            if (part.equals("CLK")) {
                return true;
            }
        }
        return false;
    }

    public static boolean controlLike(String netName) {
        if (netName == null) {
            return false;
        }
        String upper = netName.toUpperCase(Locale.ROOT);
        String tokenized = upper
            .replace('/', '_')
            .replace('.', '_')
            .replace('[', '_')
            .replace(']', '_');
        if (
            upper.contains("TVALID")
                || upper.contains("TREADY")
                || upper.contains("TLAST")
                || upper.contains("TUSER")
                || upper.contains("TKEEP")
                || upper.contains("TSTRB")
        ) {
            return true;
        }
        for (String part : tokenized.split("_")) {
            if (
                part.equals("VALID")
                    || part.equals("READY")
                    || part.equals("RESET")
                    || part.equals("RST")
                    || part.equals("CE")
                    || part.equals("EN")
                    || part.equals("ENABLE")
            ) {
                return true;
            }
        }
        return false;
    }

    public static boolean unsafeReplicationSourceNet(Net net) {
        if (net == null || net.getName() == null) {
            return true;
        }
        return net.isStaticNet()
            || net.isClockNet()
            || staticLike(net.getName())
            || clockLike(net.getName())
            || controlLike(net.getName())
            || routeFixed(net);
    }

    public static boolean safeVivadoRepairNet(Net net) {
        if (net == null || net.getName() == null) {
            return false;
        }
        return !net.isStaticNet()
            && !net.isClockNet()
            && !staticLike(net.getName())
            && !clockLike(net.getName())
            && !controlLike(net.getName())
            && !routeFixed(net);
    }
}
