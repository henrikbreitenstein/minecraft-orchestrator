package com.minecraftorchestrator.game;

import com.minecraftorchestrator.lobby.Lobby;
import com.minecraftorchestrator.matchmaking.MatchmakingManager;
import org.bukkit.Bukkit;
import org.bukkit.ChatColor;
import org.bukkit.Location;
import org.bukkit.entity.Player;
import org.bukkit.plugin.java.JavaPlugin;
import com.minecraftorchestrator.world.WorldPlatformManager;
import java.util.*;

/** Tracks started sessions and returns participants to the configured main lobby when finished. */
public final class GameManager {
    private final JavaPlugin plugin;
    private final MatchmakingManager matchmaking;
    private final Location mainLobby;
    private final WorldPlatformManager platforms;
    private final Map<UUID, Set<UUID>> activeGames = new HashMap<>();

    public GameManager(JavaPlugin plugin, MatchmakingManager matchmaking, Location mainLobby) {
        this(plugin, matchmaking, mainLobby, null);
    }
    public GameManager(JavaPlugin plugin, MatchmakingManager matchmaking, Location mainLobby, WorldPlatformManager platforms) {
        this.plugin = plugin; this.matchmaking = matchmaking; this.mainLobby = mainLobby.clone(); this.platforms = platforms;
    }

    public void start(Lobby lobby) {
        if (!lobby.hasStarted()) throw new IllegalStateException("lobby countdown has not completed");
        activeGames.put(lobby.getId(), new LinkedHashSet<>(lobby.getPlayers()));
        if (platforms != null) platforms.placePlayersInGame(lobby);
        for (UUID id : lobby.getPlayers()) {
            Player player = Bukkit.getPlayer(id);
            if (player != null) player.sendMessage(ChatColor.GREEN + "Game started: " + lobby.getGameMode().name());
        }
        plugin.getLogger().info("game_started lobby=" + lobby.getId() + " mode=" + lobby.getGameMode().name() + " players=" + lobby.getPlayerCount());
    }

    public boolean finish(UUID lobbyId) {
        Set<UUID> participants = activeGames.remove(lobbyId);
        if (participants == null) return false;
        matchmaking.removeLobby(lobbyId);
        for (UUID id : participants) {
            Player player = Bukkit.getPlayer(id);
            if (player != null) {
                player.teleport(mainLobby);
                player.sendMessage(ChatColor.YELLOW + "Game finished. Returned to the main lobby.");
            }
        }
        plugin.getLogger().info("game_finished lobby=" + lobbyId + " participants=" + participants.size());
        return true;
    }

    public Set<UUID> getActiveLobbyIds() { return new HashSet<>(activeGames.keySet()); }

    public void abortAll() {
        for (UUID lobbyId : new ArrayList<>(activeGames.keySet())) finish(lobbyId);
        matchmaking.clearAll();
    }
}
