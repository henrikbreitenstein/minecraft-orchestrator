
package com.minecraftorchestrator.party;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.time.Clock;
import java.time.Duration;
import java.util.Collection;
import java.util.ArrayList;

public class PartyManager {

    private final Clock clock;
    private final long invitationDurationMs;

    public PartyManager() {
        this(Clock.systemUTC(), Duration.ofSeconds(60));
    }

    PartyManager(Clock clock, Duration invitationDuration) {
        this.clock = clock;
        this.invitationDurationMs = invitationDuration.toMillis();
    }

    private final Map<UUID, Party> parties = new HashMap<>();
    private final Map<UUID, Party> playerParties = new HashMap<>();
    private final Map<UUID, Invitation> invitations = new HashMap<>();

    public Party getParty(UUID playerId) {
        return playerParties.get(playerId);
    }

    public Party getPartyById(UUID partyId) {
        return parties.get(partyId);
    }

    public Party createParty(UUID leader) {
        return createPartyWithMembers(java.util.Collections.singleton(leader));
    }

    public Party createPartyWithMembers(Collection<UUID> members) {
        if (members == null || members.isEmpty()) return null;
        ArrayList<UUID> ordered = new ArrayList<>(members);
        if (ordered.contains(null) || new HashSet<>(ordered).size() != ordered.size()) return null;
        for (UUID member : ordered) if (playerParties.containsKey(member)) return null;

        Party party = new Party(ordered.get(0));
        for (int index = 1; index < ordered.size(); index++) party.addMember(ordered.get(index));
        parties.put(party.getId(), party);
        for (UUID member : ordered) playerParties.put(member, party);
        return party;
    }

    public boolean invitePlayer(UUID inviter, UUID target) {
        if (inviter.equals(target)) {
            return false;
        }

        if (playerParties.containsKey(target)) {
            return false;
        }

        Party party = getParty(inviter);

        if (party == null) {
            party = createParty(inviter);
        }

        if (party == null || !party.isLeader(inviter)) {
            return false;
        }

        invitations.put(target, new Invitation(
            party.getId(),
            inviter,
            clock.millis() + invitationDurationMs
        ));

        return true;
    }

    public boolean acceptInvitation(UUID target, UUID inviter) {
        Invitation invitation = invitations.get(target);

        if (invitation == null) {
            return false;
        }

        if (clock.millis() > invitation.expiresAt()) {
            invitations.remove(target);
            return false;
        }

        if (!invitation.inviter().equals(inviter)) {
            return false;
        }

        if (playerParties.containsKey(target)) {
            invitations.remove(target);
            return false;
        }

        Party party = parties.get(invitation.partyId());

        if (party == null || !party.isLeader(inviter)) {
            invitations.remove(target);
            return false;
        }

        party.addMember(target);
        playerParties.put(target, party);
        invitations.remove(target);

        return true;
    }

    public Party leaveParty(UUID playerId) {
        Party party = getParty(playerId);

        if (party == null) {
            return null;
        }

        boolean wasLeader = party.isLeader(playerId);

        if (wasLeader) {
            party.removeLeader();
        } else {
            party.removeMember(playerId);
        }

        playerParties.remove(playerId);

        removeInvitationsFrom(playerId);
        invitations.remove(playerId);

        if (party.isEmpty()) {
            parties.remove(party.getId());
            removeInvitationsForParty(party.getId());
        } else if (wasLeader) {
            // Existing invitations were issued by the previous leader.
            removeInvitationsForParty(party.getId());

            // The next member becomes leader.
            playerParties.put(party.getLeader(), party);
        }

        return party;
    }

    public boolean kickMember(UUID leader, UUID target) {
        Party party = getParty(leader);

        if (party == null || !party.isLeader(leader)) {
            return false;
        }

        if (leader.equals(target) || !party.contains(target)) {
            return false;
        }

        party.removeMember(target);
        playerParties.remove(target);
        invitations.remove(target);
        removeInvitationsFrom(target);

        return true;
    }

    public Set<UUID> disbandParty(UUID leader) {
        Party party = getParty(leader);

        if (party == null || !party.isLeader(leader)) {
            return java.util.Collections.emptySet();
        }

        Set<UUID> members = new HashSet<>(party.getMembers());

        for (UUID member : members) {
            playerParties.remove(member);
        }

        parties.remove(party.getId());
        removeInvitationsForParty(party.getId());

        return members;
    }

    public Party removePlayer(UUID playerId) {
        // Disconnect cleanup uses the same membership rules as leaving.
        return leaveParty(playerId);
    }

    public boolean isInParty(UUID playerId) {
        return playerParties.containsKey(playerId);
    }

    public boolean isLeader(UUID playerId) {
        Party party = getParty(playerId);
        return party != null && party.isLeader(playerId);
    }

    public void clearAll() {
        parties.clear();
        playerParties.clear();
        invitations.clear();
    }

    private void removeInvitationsFrom(UUID inviter) {
        invitations.entrySet().removeIf(
            entry -> entry.getValue().inviter().equals(inviter)
        );
    }

    private void removeInvitationsForParty(UUID partyId) {
        invitations.entrySet().removeIf(
            entry -> entry.getValue().partyId().equals(partyId)
        );
    }

    private static final class Invitation {
        private final UUID partyId;
        private final UUID inviter;
        private final long expiresAt;

        private Invitation(UUID partyId, UUID inviter, long expiresAt) {
            this.partyId = partyId;
            this.inviter = inviter;
            this.expiresAt = expiresAt;
        }

        private UUID partyId() { return partyId; }
        private UUID inviter() { return inviter; }
        private long expiresAt() { return expiresAt; }
    }
}
