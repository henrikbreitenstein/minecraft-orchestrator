

package com.minecraftorchestrator.party;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class PartyManagerTest {

    private PartyManager partyManager;
    private MutableClock clock;

    private UUID leader;
    private UUID member1;
    private UUID member2;

    @BeforeEach
    void setUp() {
        clock = new MutableClock(
            Instant.parse("2026-12-18T12:00:00Z")
        );

        partyManager = new PartyManager(
            clock,
            Duration.ofSeconds(60)
        );

        leader = UUID.randomUUID();
        member1 = UUID.randomUUID();
        member2 = UUID.randomUUID();
    }

    @Test
    void leaderLeavingTransfersLeadership() {
        Party party = partyManager.createParty(leader);

        assertNotNull(party);
        assertTrue(party.addMember(member1));
        assertTrue(party.addMember(member2));

        // Register the members in PartyManager's player index.
        // Use invitations and acceptance to establish valid membership.
        assertTrue(partyManager.invitePlayer(leader, member1));
        assertTrue(partyManager.acceptInvitation(member1, leader));

        assertTrue(partyManager.invitePlayer(leader, member2));
        assertTrue(partyManager.acceptInvitation(member2, leader));

        partyManager.leaveParty(leader);

        Party updatedParty = partyManager.getParty(member1);

        assertNotNull(updatedParty);
        assertEquals(member1, updatedParty.getLeader());
        assertFalse(updatedParty.contains(leader));
        assertTrue(updatedParty.contains(member2));
    }

    @Test
    void regularMemberLeavingPreservesParty() {
        partyManager.createParty(leader);

        assertTrue(partyManager.invitePlayer(leader, member1));
        assertTrue(partyManager.acceptInvitation(member1, leader));

        Party party = partyManager.getParty(leader);

        partyManager.leaveParty(member1);

        assertNotNull(partyManager.getParty(leader));
        assertNull(partyManager.getParty(member1));

        assertEquals(1, party.getSize());
        assertEquals(leader, party.getLeader());
    }

    @Test
    void leaderDisconnectingTransfersLeadership() {
        partyManager.createParty(leader);

        assertTrue(partyManager.invitePlayer(leader, member1));
        assertTrue(partyManager.acceptInvitation(member1, leader));

        assertTrue(partyManager.invitePlayer(leader, member2));
        assertTrue(partyManager.acceptInvitation(member2, leader));

        // Simulate a player disconnect.
        partyManager.removePlayer(leader);

        Party updatedParty = partyManager.getParty(member1);

        assertNotNull(updatedParty);
        assertEquals(member1, updatedParty.getLeader());
        assertFalse(partyManager.isInParty(leader));
        assertTrue(partyManager.isInParty(member1));
        assertTrue(partyManager.isInParty(member2));
    }

    @Test
    void disconnectingLeaderRemovesOutstandingPartyInvitations() {
        partyManager.createParty(leader);
        assertTrue(partyManager.invitePlayer(leader, member1));
        assertTrue(partyManager.acceptInvitation(member1, leader));
        UUID inviteTarget = UUID.randomUUID();
        assertTrue(partyManager.invitePlayer(leader, inviteTarget));

        partyManager.removePlayer(leader);

        assertFalse(partyManager.acceptInvitation(inviteTarget, member1));
        assertNull(partyManager.getParty(leader));
        assertTrue(partyManager.isInParty(member1));
    }

    @Test
    void disbandingRemovesAllMembers() {
        partyManager.createParty(leader);

        assertTrue(partyManager.invitePlayer(leader, member1));
        assertTrue(partyManager.acceptInvitation(member1, leader));

        assertTrue(partyManager.invitePlayer(leader, member2));
        assertTrue(partyManager.acceptInvitation(member2, leader));

        var removedMembers = partyManager.disbandParty(leader);

        assertEquals(3, removedMembers.size());

        assertFalse(partyManager.isInParty(leader));
        assertFalse(partyManager.isInParty(member1));
        assertFalse(partyManager.isInParty(member2));
    }

    @Test
    void expiredInvitationCannotBeAccepted() {
        partyManager.createParty(leader);

        assertTrue(partyManager.invitePlayer(leader, member1));

        // Advance time beyond the 60-second invitation duration.
        clock.advance(Duration.ofSeconds(61));

        assertFalse(
            partyManager.acceptInvitation(member1, leader)
        );

        assertFalse(partyManager.isInParty(member1));
        assertTrue(partyManager.isInParty(leader));
    }

    private static class MutableClock extends Clock {

        private Instant currentInstant;

        MutableClock(Instant initialInstant) {
            this.currentInstant = initialInstant;
        }

        void advance(Duration duration) {
            currentInstant = currentInstant.plus(duration);
        }

        @Override
        public ZoneId getZone() {
            return ZoneId.of("UTC");
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return currentInstant;
        }
    }
}
