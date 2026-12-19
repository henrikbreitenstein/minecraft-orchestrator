
package com.minecraftorchestrator;

import com.minecraftorchestrator.commands.PartyCommand;
import com.minecraftorchestrator.commands.PlayCommand;
import com.minecraftorchestrator.commands.GameFinishCommand;
import com.minecraftorchestrator.commands.OrchestrateCommand;
import com.minecraftorchestrator.lobby.LobbyManager;
import com.minecraftorchestrator.lobby.Lobby;
import com.minecraftorchestrator.lobby.CountdownManager;
import com.minecraftorchestrator.matchmaking.GameMode;
import com.minecraftorchestrator.matchmaking.MatchmakingManager;
import com.minecraftorchestrator.detection.AntiSpamDetector;
import com.minecraftorchestrator.detection.AntiAfkDetector;
import com.minecraftorchestrator.privacy.LobbyVisibilityManager;
import com.minecraftorchestrator.game.GameManager;
import com.minecraftorchestrator.world.WorldPlatformManager;
import com.minecraftorchestrator.party.Party;
import com.minecraftorchestrator.party.PartyManager;
import org.bukkit.Bukkit;
import org.bukkit.ChatColor;
import org.bukkit.entity.Player;
import org.bukkit.Location;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerCommandPreprocessEvent;
import org.bukkit.event.player.PlayerMoveEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.plugin.java.JavaPlugin;

import java.util.UUID;
import java.util.Random;

public final class Main extends JavaPlugin {

    private PartyManager partyManager;
    private MatchmakingManager matchmakingManager;
    private CountdownManager countdownManager;
    private LobbyVisibilityManager visibilityManager;
    private GameManager gameManager;
    private WorldPlatformManager platformManager;

    @Override
    public void onEnable() {
        saveDefaultConfig();
        getConfig().options().copyDefaults(true);
        saveConfig();

        partyManager = new PartyManager();
        java.util.List<GameMode> modes = new java.util.ArrayList<>();
        for (String name : getConfig().getConfigurationSection("game-modes").getKeys(false)) {
            String path = "game-modes." + name + ".";
            modes.add(new GameMode(name, getConfig().getInt(path + "min-players"), getConfig().getInt(path + "max-players")));
        }
        platformManager = new WorldPlatformManager(this);
        platformManager.buildConfiguredPlatforms();
        visibilityManager = new LobbyVisibilityManager();
        countdownManager = new CountdownManager(this, lobby -> {
            visibilityManager.refresh(lobby);
            if (gameManager != null) gameManager.start(lobby);
        });
        matchmakingManager = new MatchmakingManager(modes, new LobbyManager(countdownManager, visibilityManager::refresh, platformManager::placePartyInPregame));
        String lobbyWorldName = getConfig().getString("main-lobby.world", "world");
        org.bukkit.World lobbyWorld = Bukkit.getWorld(lobbyWorldName);
        if (lobbyWorld == null) lobbyWorld = Bukkit.getWorlds().isEmpty() ? null : Bukkit.getWorlds().get(0);
        if (lobbyWorld != null) {
            Location lobbyLocation = platformManager.getMainLobbySpawn();
            if (lobbyLocation == null) lobbyLocation = new Location(lobbyWorld,
                    getConfig().getDouble("main-lobby.x", 0), getConfig().getDouble("main-lobby.y", 100), getConfig().getDouble("main-lobby.z", 0));
            gameManager = new GameManager(this, matchmakingManager, lobbyLocation, platformManager);
        } else {
            getLogger().warning("No world is loaded; game completion cannot return players to the main lobby.");
        }

        if (getCommand("p") == null) {
            getLogger().severe("Command 'p' is missing from plugin.yml!");
            getServer().getPluginManager().disablePlugin(this);
            return;
        }

        getCommand("p").setExecutor(new PartyCommand(partyManager, matchmakingManager));
        if (getCommand("play") == null) {
            getLogger().severe("Command 'play' is missing from plugin.yml!");
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        getCommand("play").setExecutor(new PlayCommand(partyManager, matchmakingManager));
        if (gameManager != null) {
            if (getCommand("gamefinish") == null) {
                getLogger().severe("Command 'gamefinish' is missing from plugin.yml!");
                getServer().getPluginManager().disablePlugin(this);
                return;
            }
            getCommand("gamefinish").setExecutor(new GameFinishCommand(gameManager));
        }
        if (getCommand("orchestrate") == null) {
            getLogger().severe("Command 'orchestrate' is missing from plugin.yml!");
            getServer().getPluginManager().disablePlugin(this);
            return;
        }
        getCommand("orchestrate").setExecutor(new OrchestrateCommand(
                this, partyManager, matchmakingManager, gameManager, platformManager));
        boolean antiSpamEnabled = getConfig().getBoolean("anti-spam.enabled", true);
        if (antiSpamEnabled) {
            long windowMs = getConfig().getLong("anti-spam.command-window-ms", 2000L);
            int maxCommands = getConfig().getInt("anti-spam.max-commands", 3);
            boolean inconsistent = getConfig().getBoolean("anti-spam.inconsistent-decisions.enabled", false);
            double fp = inconsistent ? getConfig().getDouble("anti-spam.inconsistent-decisions.false-positive-chance", 0.0) : 0.0;
            double fn = inconsistent ? getConfig().getDouble("anti-spam.inconsistent-decisions.false-negative-chance", 0.0) : 0.0;
            long seed = getConfig().getLong("anti-spam.random-seed", 0L);
            Random random = new Random(seed);
            AntiSpamDetector detector = new AntiSpamDetector(windowMs, maxCommands, fp, fn, random::nextDouble);
            getServer().getPluginManager().registerEvents(new Listener() {
                @EventHandler
                public void onCommand(PlayerCommandPreprocessEvent event) {
                    String normalized = event.getMessage().trim().toLowerCase(java.util.Locale.ROOT);
                    String controller = getConfig().getString("orchestration.controller", "");
                    if (event.getPlayer().getName().equalsIgnoreCase(controller)
                            && normalized.equals("/orchestrate abort")) return;
                    AntiSpamDetector.Decision decision = detector.record(event.getPlayer().getUniqueId(), System.currentTimeMillis());
                    String commandName = event.getMessage().split("\\s+", 2)[0];
                    getLogger().info("anti_spam player=" + event.getPlayer().getUniqueId() + " command=" + commandName + " count=" + decision.commandsInWindow() + " window_ms=" + decision.windowMs() + " threshold_exceeded=" + decision.thresholdExceeded() + " rejected=" + decision.rejected());
                    if (decision.rejected()) {
                        event.setCancelled(true);
                        event.getPlayer().sendMessage(ChatColor.RED + "Please slow down your commands.");
                    }
                }
                @EventHandler
                public void onQuit(PlayerQuitEvent event) { detector.forget(event.getPlayer().getUniqueId()); }
            }, this);
        }
        if (getConfig().getBoolean("anti-afk.enabled", true)) {
            long thresholdSeconds = getConfig().getLong("anti-afk.stationary-time-seconds", 120L);
            AntiAfkDetector afkDetector = new AntiAfkDetector(thresholdSeconds);
            getServer().getPluginManager().registerEvents(new Listener() {
                @EventHandler
                public void onMove(PlayerMoveEvent event) {
                    if (matchmakingManager.getLobby(event.getPlayer().getUniqueId()) == null) return;
                    Location from = event.getFrom();
                    Location to = event.getTo();
                    if (to != null && (from.getBlockX() != to.getBlockX() || from.getBlockY() != to.getBlockY() || from.getBlockZ() != to.getBlockZ())) {
                        afkDetector.recordMovement(event.getPlayer().getUniqueId(), System.currentTimeMillis());
                    }
                }
                @EventHandler
                public void onQuit(PlayerQuitEvent event) { afkDetector.forget(event.getPlayer().getUniqueId()); }
            }, this);

            getServer().getScheduler().runTaskTimer(this, () -> {
                long now = System.currentTimeMillis();
                for (Player player : Bukkit.getOnlinePlayers()) {
                    UUID playerId = player.getUniqueId();
                    if (matchmakingManager.getLobby(playerId) == null) {
                        afkDetector.forget(playerId);
                        continue;
                    }
                    afkDetector.startTracking(playerId, now);
                    if (!afkDetector.isStationaryTooLong(playerId, now)) continue;
                    matchmakingManager.removePlayer(playerId);
                    String worldName = getConfig().getString("afk-area.world", "world");
                    org.bukkit.World world = Bukkit.getWorld(worldName);
                    if (world != null) {
                        Location destination = new Location(world,
                                getConfig().getDouble("afk-area.x", 30),
                                getConfig().getDouble("afk-area.y", 101),
                                getConfig().getDouble("afk-area.z", 30));
                        player.teleport(destination);
                    } else {
                        getLogger().warning("AFK area world '" + worldName + "' is not loaded; removed idle player from matchmaking without teleporting.");
                    }
                    player.sendMessage(ChatColor.YELLOW + "You were moved to the AFK waiting area.");
                    afkDetector.forget(playerId);
                }
            }, 20L, 20L);
        }
        getServer().getPluginManager().registerEvents(new Listener() {
            @EventHandler
            public void onJoin(PlayerJoinEvent event) {
                Lobby lobby = matchmakingManager.getLobby(event.getPlayer().getUniqueId());
                if (lobby != null && !lobby.hasStarted()) {
                    visibilityManager.refresh(lobby);
                    platformManager.placePlayerInPregame(lobby, event.getPlayer());
                } else {
                    platformManager.placeInMainLobby(event.getPlayer());
                }
            }

            @EventHandler
            public void onPlayerQuit(PlayerQuitEvent event) {
                Player quittingPlayer = event.getPlayer();
                UUID playerId = quittingPlayer.getUniqueId();
                Party party = partyManager.getParty(playerId);
                Lobby queuedLobby = matchmakingManager.getLobby(playerId);
                boolean incompleteLobbyCountdown = queuedLobby != null
                        && !queuedLobby.hasStarted()
                        && countdownManager.isRunning(queuedLobby)
                        && queuedLobby.getPlayerCount() < getConfig().getInt("bot-behavior.expected-client-count", 16);
                if (party != null) matchmakingManager.removeParty(party.getId());
                else matchmakingManager.removePlayer(playerId);
                if (party == null) {
                    return;
                }

                boolean wasLeader = party.isLeader(playerId);
                Party updatedParty = partyManager.removePlayer(playerId);
                if (updatedParty == null) {
                    return;
                }

                if (incompleteLobbyCountdown) {
                    for (UUID memberId : updatedParty.getMembers()) {
                        Player member = Bukkit.getPlayer(memberId);
                        if (member != null) {
                            platformManager.placeInMainLobby(member);
                            member.sendMessage(ChatColor.YELLOW + "A party member disconnected during a partial lobby countdown. Your party was returned to the main lobby.");
                        }
                    }
                }

                for (UUID memberId : updatedParty.getMembers()) {
                    Player member = Bukkit.getPlayer(memberId);
                    if (member != null) {
                        member.sendMessage(ChatColor.YELLOW + quittingPlayer.getName() + " disconnected and left the party.");
                        if (wasLeader) {
                            Player newLeader = Bukkit.getPlayer(updatedParty.getLeader());
                            member.sendMessage(ChatColor.GOLD + (newLeader != null ? newLeader.getName() : "A new member") + " is now the party leader.");
                        }
                    }
                }
            }
        }, this);

        getLogger().info("MinecraftOrchestrator enabled!");
        getLogger().info("Party management initialized.");
    }

    @Override
    public void onDisable() {
        if (countdownManager != null) countdownManager.cancelAll();
        if (visibilityManager != null) visibilityManager.restoreAll();
        getLogger().info("MinecraftOrchestrator disabled.");
    }

    public PartyManager getPartyManager() {
        return partyManager;
    }

    public MatchmakingManager getMatchmakingManager() { return matchmakingManager; }
    public GameManager getGameManager() { return gameManager; }
}
