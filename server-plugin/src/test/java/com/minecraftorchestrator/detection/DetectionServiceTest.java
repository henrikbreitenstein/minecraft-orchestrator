package com.minecraftorchestrator.detection;

import org.junit.jupiter.api.Test;
import java.util.UUID;
import static org.junit.jupiter.api.Assertions.*;

class DetectionServiceTest {
    @Test void antiSpamRejectsOnlyAfterThresholdAndExpiresOldCommands() {
        AntiSpamDetector detector = new AntiSpamDetector(2000, 2, 0, 0, () -> 0.5);
        UUID player = UUID.randomUUID();

        assertFalse(detector.record(player, 1000).rejected());
        assertFalse(detector.record(player, 1500).rejected());
        assertTrue(detector.record(player, 1600).rejected());
        assertFalse(detector.record(player, 3600).rejected());
    }

    @Test void antiSpamSupportsReproducibleFalsePositiveAndFalseNegativeDecisions() {
        UUID player = UUID.randomUUID();
        AntiSpamDetector falsePositive = new AntiSpamDetector(2000, 1, 1.0, 0.0, () -> 0.25);
        assertTrue(falsePositive.record(player, 100).rejected());

        AntiSpamDetector falseNegative = new AntiSpamDetector(2000, 1, 0.0, 1.0, () -> 0.25);
        assertFalse(falseNegative.record(player, 100).rejected());
        assertFalse(falseNegative.record(player, 101).rejected());
    }

    @Test void antiAfkTracksMovementAndForgetsPlayers() {
        AntiAfkDetector detector = new AntiAfkDetector(120);
        UUID player = UUID.randomUUID();
        detector.startTracking(player, 1000);

        assertFalse(detector.isStationaryTooLong(player, 120999));
        detector.recordMovement(player, 121000);
        assertFalse(detector.isStationaryTooLong(player, 240999));
        assertTrue(detector.isStationaryTooLong(player, 241000));
        detector.forget(player);
        assertFalse(detector.isStationaryTooLong(player, 500000));
    }
}
