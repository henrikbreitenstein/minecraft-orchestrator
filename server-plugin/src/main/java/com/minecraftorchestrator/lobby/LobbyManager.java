package com.minecraftorchestrator.lobby;

import com.minecraftorchestrator.matchmaking.GameMode;
import java.util.*;
import java.util.function.Consumer;
import java.util.function.BiConsumer;

public final class LobbyManager {
    private final Map<String, List<Lobby>> lobbies = new HashMap<>();
    private final CountdownManager countdowns;
    private final Consumer<Lobby> changeListener;
    private final BiConsumer<Lobby, Collection<UUID>> assignedListener;
    public LobbyManager() { this(null, ignored -> {}, (lobby, members) -> {}); }
    public LobbyManager(CountdownManager countdowns) { this(countdowns, ignored -> {}, (lobby, members) -> {}); }
    public LobbyManager(CountdownManager countdowns, Consumer<Lobby> changeListener) { this(countdowns, changeListener, (lobby, members) -> {}); }
    public LobbyManager(CountdownManager countdowns, Consumer<Lobby> changeListener, BiConsumer<Lobby, Collection<UUID>> assignedListener) { this.countdowns = countdowns; this.changeListener = changeListener; this.assignedListener = assignedListener; }
    public Lobby allocate(GameMode mode, UUID partyId, Collection<UUID> members) {
        if (members.size() > mode.maxPlayers()) return null;
        List<Lobby> modeLobbies = lobbies.computeIfAbsent(mode.name().toLowerCase(Locale.ROOT), ignored -> new ArrayList<>());
        for (Lobby lobby : modeLobbies) if (lobby.canFit(members.size()) && lobby.addParty(partyId, members)) { updateCountdown(lobby); assignedListener.accept(lobby, new ArrayList<>(members)); return lobby; }
        Lobby lobby = new Lobby(mode);
        if (!lobby.addParty(partyId, members)) return null;
        modeLobbies.add(lobby);
        updateCountdown(lobby);
        assignedListener.accept(lobby, new ArrayList<>(members));
        return lobby;
    }
    public Lobby getLobby(UUID playerId) {
        for (List<Lobby> modeLobbies : lobbies.values()) for (Lobby lobby : modeLobbies) if (lobby.contains(playerId)) return lobby;
        return null;
    }
    public boolean removePlayer(UUID playerId) {
        Lobby lobby = getLobby(playerId);
        if (lobby == null || !lobby.removePlayer(playerId)) return false;
        updateCountdown(lobby);
        return true;
    }
    public boolean removeParty(UUID partyId) {
        boolean removed = false;
        for (List<Lobby> modeLobbies : lobbies.values()) {
            for (Lobby lobby : modeLobbies) {
                if (lobby.removeParty(partyId)) { removed = true; updateCountdown(lobby); }
            }
        }
        return removed;
    }
    public boolean removeLobby(UUID lobbyId) {
        boolean removed = false;
        for (List<Lobby> modeLobbies : lobbies.values()) {
            Iterator<Lobby> iterator = modeLobbies.iterator();
            while (iterator.hasNext()) {
                Lobby lobby = iterator.next();
                if (lobby.getId().equals(lobbyId)) {
                    if (countdowns != null) countdowns.cancel(lobby);
                    changeListener.accept(lobby);
                    iterator.remove();
                    removed = true;
                    break;
                }
            }
        }
        return removed;
    }
    public List<Lobby> getLobbies(GameMode mode) { return new ArrayList<>(lobbies.getOrDefault(mode.name().toLowerCase(Locale.ROOT), Collections.<Lobby>emptyList())); }
    public void clearAll() {
        for (List<Lobby> modeLobbies : lobbies.values()) {
            for (Lobby lobby : modeLobbies) {
                if (countdowns != null) countdowns.cancel(lobby);
                changeListener.accept(lobby);
            }
        }
        lobbies.clear();
    }
    private void updateCountdown(Lobby lobby) { changeListener.accept(lobby); if (countdowns != null) countdowns.update(lobby); }
}
