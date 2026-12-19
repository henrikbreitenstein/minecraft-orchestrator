
package com.minecraftorchestrator.party;

import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.UUID;

public class Party {

    private final UUID id;
    private UUID leader;
    private final Set<UUID> members;

    public Party(UUID leader) {
        this.id = UUID.randomUUID();
        this.leader = leader;
        this.members = new LinkedHashSet<>();
        this.members.add(leader);
    }

    public UUID getId() {
        return id;
    }

    public UUID getLeader() {
        return leader;
    }

    public Set<UUID> getMembers() {
        return Collections.unmodifiableSet(members);
    }

    public boolean addMember(UUID playerId) {
        return members.add(playerId);
    }

    public boolean removeMember(UUID playerId) {
        if (playerId.equals(leader)) {
            return false;
        }

        return members.remove(playerId);
    }

    public boolean contains(UUID playerId) {
        return members.contains(playerId);
    }

    public int getSize() {
        return members.size();
    }

    public boolean isLeader(UUID playerId) {
        return leader.equals(playerId);
    }

    public boolean transferLeadership(UUID newLeader) {
        if (!members.contains(newLeader)) {
            return false;
        }

        leader = newLeader;
        return true;
    }

    public void removeLeader() {
        members.remove(leader);

        if (members.isEmpty()) {
            return;
        }

        leader = members.iterator().next();
    }

    public boolean isEmpty() {
        return members.isEmpty();
    }
}
