package com.minecraftorchestrator.world;

import com.minecraftorchestrator.lobby.Lobby;
import org.bukkit.*;
import org.bukkit.entity.Player;
import org.bukkit.plugin.java.JavaPlugin;

import java.util.*;

/** Builds the five configured stone pads and routes lobby and game participants. */
public final class WorldPlatformManager {
    private static final List<String> PAD_NAMES = Arrays.asList("main-lobby", "pregame-1", "pregame-2", "game-map-1", "game-map-2");
    private final JavaPlugin plugin;
    private final Map<String, Location> centers = new HashMap<>();
    private final Map<UUID, String> lobbyPads = new HashMap<>();
    private int nextPregamePad;
    private int nextGameMap;

    public WorldPlatformManager(JavaPlugin plugin) { this.plugin = plugin; }

    public void buildConfiguredPlatforms() {
        for (String name : PAD_NAMES) {
            String path = "platforms." + name + ".";
            String worldName = plugin.getConfig().getString(path + "world", "world");
            World world = Bukkit.getWorld(worldName);
            if (world == null) {
                plugin.getLogger().warning("Platform '" + name + "' skipped: world '" + worldName + "' is not loaded.");
                continue;
            }
            Location center = new Location(world,
                    plugin.getConfig().getDouble(path + "x"),
                    plugin.getConfig().getDouble(path + "y"),
                    plugin.getConfig().getDouble(path + "z"));
            int size = plugin.getConfig().getInt(path + "size", name.startsWith("game-map") ? 49 : 21);
            if (size < 5 || size > 101) throw new IllegalArgumentException("Platform size must be between 5 and 101: " + name);
            centers.put(name, center);
            buildStonePad(center, size);
        }
    }

    private void buildStonePad(Location center, int size) {
        int radius = size / 2;
        for (int x = -radius; x <= radius; x++) {
            for (int z = -radius; z <= radius; z++) {
                center.getWorld().getBlockAt(center.getBlockX() + x, center.getBlockY(), center.getBlockZ() + z)
                        .setType(Material.STONE, false);
            }
        }
    }

    public Location getSpawn(String padName) {
        Location center = centers.get(padName);
        return center == null ? null : center.clone().add(0.5, 1, 0.5);
    }

    /** Called after a party is assigned to a pre-game lobby. */
    public void placePartyInPregame(Lobby lobby, Collection<UUID> newlyAssignedMembers) {
        String pad = lobbyPads.computeIfAbsent(lobby.getId(), ignored -> {
            String selected = "pregame-" + (nextPregamePad % 2 + 1);
            nextPregamePad++;
            return selected;
        });
        Location spawn = getSpawn(pad);
        if (spawn == null) return;
        for (UUID id : newlyAssignedMembers) {
            Player player = Bukkit.getPlayer(id);
            if (player != null) {
                player.teleport(spawn);
                player.sendMessage(ChatColor.GREEN + "Joined pre-game lobby " + pad.substring("pregame-".length()) + ".");
            }
        }
    }

    public void placePlayerInPregame(Lobby lobby, Player player) {
        String pad = lobbyPads.computeIfAbsent(lobby.getId(), ignored -> {
            String selected = "pregame-" + (nextPregamePad % 2 + 1);
            nextPregamePad++;
            return selected;
        });
        Location spawn = getSpawn(pad);
        if (spawn != null) player.teleport(spawn);
    }

    public void placeInMainLobby(Player player) {
        Location spawn = getMainLobbySpawn();
        if (spawn != null) player.teleport(spawn);
    }

    /** Sends four-player groups to separate corners of the selected game map. */
    public void placePlayersInGame(Lobby lobby) {
        String mapName = "game-map-" + (nextGameMap % 2 + 1);
        nextGameMap++;
        Location center = centers.get(mapName);
        if (center == null) {
            plugin.getLogger().warning("Cannot place game participants: platform '" + mapName + "' is unavailable.");
            return;
        }
        List<UUID> players = new ArrayList<>(lobby.getPlayers());
        int[][] teamOffsets = {{-14, -14}, {14, -14}, {-14, 14}, {14, 14}};
        for (int index = 0; index < players.size(); index++) {
            int team = index / 4;
            if (team >= teamOffsets.length) {
                plugin.getLogger().warning("Game lobby " + lobby.getId() + " has more than 16 players; later players use the last team zone.");
                team = teamOffsets.length - 1;
            }
            int slot = index % 4;
            int[][] playerOffsets = {{-1, -1}, {1, -1}, {-1, 1}, {1, 1}};
            Location spawn = center.clone().add(teamOffsets[team][0] + playerOffsets[slot][0], 1,
                    teamOffsets[team][1] + playerOffsets[slot][1]);
            Player player = Bukkit.getPlayer(players.get(index));
            if (player != null) {
                player.teleport(spawn);
                player.sendMessage(ChatColor.GREEN + "Match started on " + mapName + ", team " + (team + 1) + ".");
            }
        }
        lobbyPads.remove(lobby.getId());
    }

    public Location getMainLobbySpawn() { return getSpawn("main-lobby"); }
}
