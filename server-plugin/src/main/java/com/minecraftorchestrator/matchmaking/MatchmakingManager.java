package com.minecraftorchestrator.matchmaking;

import com.minecraftorchestrator.lobby.Lobby;
import com.minecraftorchestrator.lobby.LobbyManager;
import com.minecraftorchestrator.party.Party;
import java.util.*;

public final class MatchmakingManager {
    private final Map<String, GameMode> modes = new HashMap<>();
    private final LobbyManager lobbyManager;
    public MatchmakingManager(Collection<GameMode> modes, LobbyManager lobbyManager) {
        for (GameMode mode : modes) this.modes.put(mode.name().toLowerCase(Locale.ROOT), mode);
        this.lobbyManager = Objects.requireNonNull(lobbyManager);
    }
    public GameMode getMode(String name) { return name == null ? null : modes.get(name.toLowerCase(Locale.ROOT)); }
    public Lobby queueParty(Party party, String modeName) {
        GameMode mode = getMode(modeName);
        if (mode == null || party == null || party.getSize() > mode.maxPlayers()) return null;
        // Requeue atomically at party granularity: remove every old lobby
        // assignment before allocating the complete current membership.
        lobbyManager.removeParty(party.getId());
        return lobbyManager.allocate(mode, party.getId(), party.getMembers());
    }
    public Lobby getLobby(UUID playerId) { return lobbyManager.getLobby(playerId); }
    public boolean removePlayer(UUID playerId) { return lobbyManager.removePlayer(playerId); }
    public boolean removeParty(UUID partyId) { return lobbyManager.removeParty(partyId); }
    public boolean removeLobby(UUID lobbyId) { return lobbyManager.removeLobby(lobbyId); }
    public void clearAll() { lobbyManager.clearAll(); }
}
