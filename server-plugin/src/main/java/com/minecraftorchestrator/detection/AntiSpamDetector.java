package com.minecraftorchestrator.detection;

import java.util.*;
import java.util.function.DoubleSupplier;

/** In-memory, per-player command rate detector with reproducible inconsistency. */
public final class AntiSpamDetector {
    public static final class Decision {
        private final boolean rejected;
        private final boolean thresholdExceeded;
        private final int commandsInWindow;
        private final long windowMs;

        public Decision(boolean rejected, boolean thresholdExceeded, int commandsInWindow, long windowMs) {
            this.rejected = rejected;
            this.thresholdExceeded = thresholdExceeded;
            this.commandsInWindow = commandsInWindow;
            this.windowMs = windowMs;
        }

        public boolean rejected() { return rejected; }
        public boolean thresholdExceeded() { return thresholdExceeded; }
        public int commandsInWindow() { return commandsInWindow; }
        public long windowMs() { return windowMs; }
    }
    private final long windowMs;
    private final int maxCommands;
    private final double falsePositiveChance;
    private final double falseNegativeChance;
    private final DoubleSupplier random;
    private final Map<UUID, Deque<Long>> history = new HashMap<>();

    public AntiSpamDetector(long windowMs, int maxCommands, double falsePositiveChance, double falseNegativeChance, DoubleSupplier random) {
        if (windowMs < 1 || maxCommands < 1) throw new IllegalArgumentException("window and threshold must be positive");
        if (falsePositiveChance < 0 || falsePositiveChance > 1 || falseNegativeChance < 0 || falseNegativeChance > 1) throw new IllegalArgumentException("probabilities must be between 0 and 1");
        this.windowMs = windowMs; this.maxCommands = maxCommands;
        this.falsePositiveChance = falsePositiveChance; this.falseNegativeChance = falseNegativeChance;
        this.random = Objects.requireNonNull(random);
    }

    public Decision record(UUID playerId, long nowMs) {
        Deque<Long> times = history.computeIfAbsent(playerId, ignored -> new ArrayDeque<>());
        while (!times.isEmpty() && nowMs - times.peekFirst() >= windowMs) times.removeFirst();
        times.addLast(nowMs);
        boolean exceeded = times.size() > maxCommands;
        boolean rejected = exceeded ? random.getAsDouble() >= falseNegativeChance : random.getAsDouble() < falsePositiveChance;
        return new Decision(rejected, exceeded, times.size(), windowMs);
    }

    public void forget(UUID playerId) { history.remove(playerId); }
}
