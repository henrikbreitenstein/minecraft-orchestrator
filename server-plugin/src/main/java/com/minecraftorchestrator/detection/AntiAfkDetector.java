package com.minecraftorchestrator.detection;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/** Tracks last meaningful movement; caller decides which areas are monitored. */
public final class AntiAfkDetector {
    private final long stationaryThresholdMs;
    private final Map<UUID, Long> lastMovement = new HashMap<>();
    public AntiAfkDetector(long stationaryThresholdSeconds) {
        if (stationaryThresholdSeconds < 1) throw new IllegalArgumentException("threshold must be positive");
        this.stationaryThresholdMs = Math.multiplyExact(stationaryThresholdSeconds, 1000L);
    }
    public void startTracking(UUID playerId, long nowMs) { lastMovement.putIfAbsent(playerId, nowMs); }
    public void recordMovement(UUID playerId, long nowMs) { lastMovement.put(playerId, nowMs); }
    public boolean isStationaryTooLong(UUID playerId, long nowMs) {
        Long movedAt = lastMovement.get(playerId);
        return movedAt != null && nowMs - movedAt >= stationaryThresholdMs;
    }
    public void forget(UUID playerId) { lastMovement.remove(playerId); }
}
