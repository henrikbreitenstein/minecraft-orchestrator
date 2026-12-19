package com.minecraftorchestrator.privacy;

import com.minecraftorchestrator.lobby.Lobby;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.scoreboard.Scoreboard;
import org.bukkit.scoreboard.Team;
import org.bukkit.scoreboard.NameTagVisibility;
import java.util.*;

/** Hides pre-game name tags using per-player scoreboards, preserving each original board. */
public final class LobbyVisibilityManager {
    private final Map<UUID, Scoreboard> originalBoards = new HashMap<>();

    public void refresh(Lobby lobby) {
        Set<UUID> current = lobby.getPlayers();
        for (UUID id : new ArrayList<>(originalBoards.keySet())) {
            if (!current.contains(id) || lobby.hasStarted()) restore(id);
        }
        if (lobby.hasStarted()) return;
        for (UUID viewerId : current) {
            Player viewer = Bukkit.getPlayer(viewerId);
            if (viewer == null) continue;
            originalBoards.putIfAbsent(viewerId, viewer.getScoreboard());
            Scoreboard board = Bukkit.getScoreboardManager().getNewScoreboard();
            Team team = board.registerNewTeam("mo_hidden");
            team.setNameTagVisibility(NameTagVisibility.NEVER);
            for (UUID memberId : current) {
                Player member = Bukkit.getPlayer(memberId);
                if (member != null) team.addEntry(member.getName());
            }
            viewer.setScoreboard(board);
        }
    }

    public void restoreAll() { for (UUID playerId : new ArrayList<>(originalBoards.keySet())) restore(playerId); }
    private void restore(UUID playerId) {
        Scoreboard original = originalBoards.remove(playerId);
        Player player = Bukkit.getPlayer(playerId);
        if (original != null && player != null) player.setScoreboard(original);
    }
}
