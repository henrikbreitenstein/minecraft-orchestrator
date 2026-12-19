package com.minecraftorchestrator.lobby;

import org.bukkit.Bukkit;
import org.bukkit.ChatColor;
import org.bukkit.entity.Player;
import org.bukkit.plugin.java.JavaPlugin;
import org.bukkit.scheduler.BukkitTask;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.function.Consumer;

/** Schedules pre-game countdowns; all Bukkit operations run on the server thread. */
public final class CountdownManager {
    private final JavaPlugin plugin;
    private final Consumer<Lobby> onStart;
    private final Map<UUID, BukkitTask> tasks = new HashMap<>();
    public CountdownManager(JavaPlugin plugin) { this(plugin, ignored -> {}); }
    public CountdownManager(JavaPlugin plugin, Consumer<Lobby> onStart) { this.plugin = plugin; this.onStart = onStart; }

    public void update(Lobby lobby) {
        if (!lobby.isEligibleToStart()) { cancel(lobby); return; }
        if (tasks.containsKey(lobby.getId())) return;
        BukkitTask task = Bukkit.getScheduler().runTaskTimer(plugin, new Runnable() {
            private int secondsLeft = 10;
            @Override public void run() {
                if (!lobby.isEligibleToStart()) { cancel(lobby); return; }
                if (secondsLeft == 0) {
                    lobby.markStarted();
                    onStart.accept(lobby);
                    for (UUID id : lobby.getPlayers()) {
                        Player player = Bukkit.getPlayer(id);
                        if (player != null) player.sendMessage(ChatColor.GREEN + "Game starting!");
                    }
                    cancel(lobby);
                    return;
                }
                if (secondsLeft <= 5 || secondsLeft == 10) {
                    for (UUID id : lobby.getPlayers()) {
                        Player player = Bukkit.getPlayer(id);
                        if (player != null) player.sendMessage(ChatColor.YELLOW + "Game starts in " + secondsLeft + "... (" + lobby.getPlayerCount() + "/" + lobby.getGameMode().maxPlayers() + ")");
                    }
                }
                secondsLeft--;
            }
        }, 0L, 20L);
        tasks.put(lobby.getId(), task);
    }

    public void cancel(Lobby lobby) {
        BukkitTask task = tasks.remove(lobby.getId());
        if (task != null) task.cancel();
    }

    public boolean isRunning(Lobby lobby) { return tasks.containsKey(lobby.getId()); }

    public void cancelAll() { for (BukkitTask task : tasks.values()) task.cancel(); tasks.clear(); }
}
