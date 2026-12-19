package com.minecraftorchestrator.lobby;

import com.minecraftorchestrator.matchmaking.GameMode;
import java.util.*;

public final class Lobby {
    private final UUID id = UUID.randomUUID();
    private final GameMode gameMode;
    private final LinkedHashMap<UUID, UUID> playersByParty = new LinkedHashMap<>();
    private boolean started;

    public Lobby(GameMode gameMode) { this.gameMode = Objects.requireNonNull(gameMode); }
    public UUID getId() { return id; }
    public GameMode getGameMode() { return gameMode; }
    public int getPlayerCount() { return playersByParty.size(); }
    public boolean hasStarted() { return started; }
    public boolean isEligibleToStart() { return !started && getPlayerCount() >= gameMode.minPlayers(); }
    public boolean canFit(int partySize) { return !started && partySize > 0 && getPlayerCount() + partySize <= gameMode.maxPlayers(); }
    public boolean addParty(UUID partyId, Collection<UUID> members) {
        if (partyId == null || members == null || members.isEmpty() || playersByParty.containsValue(partyId) || !canFit(members.size())) return false;
        for (UUID member : members) if (playersByParty.containsKey(member)) return false;
        for (UUID member : members) playersByParty.put(member, partyId);
        return true;
    }
    public boolean removePlayer(UUID playerId) { return playersByParty.remove(playerId) != null; }
    public boolean removeParty(UUID partyId) {
        boolean removed = playersByParty.values().removeIf(partyId::equals);
        return removed;
    }
    public boolean contains(UUID playerId) { return playersByParty.containsKey(playerId); }
    public Set<UUID> getPlayers() { return Collections.unmodifiableSet(playersByParty.keySet()); }
    public void markStarted() { if (getPlayerCount() < gameMode.minPlayers()) throw new IllegalStateException("not enough players"); started = true; }
}
