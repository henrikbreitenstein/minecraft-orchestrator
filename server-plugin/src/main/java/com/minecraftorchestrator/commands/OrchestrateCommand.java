package com.minecraftorchestrator.commands;

import com.minecraftorchestrator.game.GameManager;
import com.minecraftorchestrator.lobby.Lobby;
import com.minecraftorchestrator.matchmaking.GameMode;
import com.minecraftorchestrator.matchmaking.MatchmakingManager;
import com.minecraftorchestrator.party.Party;
import com.minecraftorchestrator.party.PartyManager;
import com.minecraftorchestrator.world.WorldPlatformManager;
import org.bukkit.Bukkit;
import org.bukkit.ChatColor;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.plugin.java.JavaPlugin;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/** UI-only control endpoint used by the configured controller bot. */
public final class OrchestrateCommand implements CommandExecutor {
    private final JavaPlugin plugin;
    private final PartyManager parties;
    private final MatchmakingManager matchmaking;
    private final GameManager games;
    private final WorldPlatformManager platforms;

    public OrchestrateCommand(JavaPlugin plugin, PartyManager parties,
                              MatchmakingManager matchmaking, GameManager games,
                              WorldPlatformManager platforms) {
        this.plugin = plugin;
        this.parties = parties;
        this.matchmaking = matchmaking;
        this.games = games;
        this.platforms = platforms;
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        String controller = plugin.getConfig().getString("orchestration.controller", "");
        if (!(sender instanceof Player)) {
            sender.sendMessage("Only the configured controller player can use this command.");
            return true;
        }
        Player player = (Player) sender;
        if (!player.getName().equalsIgnoreCase(controller)) {
            player.sendMessage(ChatColor.RED + "This command is reserved for the orchestrator controller.");
            return true;
        }
        if (args.length != 1) {
            player.sendMessage(ChatColor.RED + "Usage: /orchestrate <start|abort>");
            return true;
        }
        if (args[0].equalsIgnoreCase("abort")) {
            abort();
            player.sendMessage(ChatColor.YELLOW + "[MO] Abort complete. Disconnecting the configured roster.");
            Bukkit.getScheduler().runTaskLater(plugin, new Runnable() {
                @Override public void run() {
                    for (String name : plugin.getConfig().getStringList("orchestration.players")) {
                        Player participant = Bukkit.getPlayerExact(name);
                        if (participant != null) participant.kickPlayer("Orchestration aborted by the local UI.");
                    }
                }
            }, 20L);
            return true;
        }
        if (!args[0].equalsIgnoreCase("start")) {
            player.sendMessage(ChatColor.RED + "Usage: /orchestrate <start|abort>");
            return true;
        }

        List<String> names = plugin.getConfig().getStringList("orchestration.players");
        int partySize = plugin.getConfig().getInt("orchestration.party-size", 4);
        String modeName = plugin.getConfig().getString("orchestration.game-mode", "mode_b");
        if (names.isEmpty() || partySize < 1 || names.size() % partySize != 0) {
            player.sendMessage(ChatColor.RED + "[MO] Orchestration roster or party size is invalid in the plugin config.");
            return true;
        }
        GameMode mode = matchmaking.getMode(modeName);
        if (mode == null || mode.maxPlayers() < names.size() || mode.minPlayers() > names.size()) {
            player.sendMessage(ChatColor.RED + "[MO] The configured game mode cannot hold the full roster.");
            return true;
        }

        List<UUID> onlineIds = new ArrayList<UUID>();
        List<String> missing = new ArrayList<String>();
        List<String> queued = new ArrayList<String>();
        for (String name : names) {
            Player member = Bukkit.getPlayerExact(name);
            if (member == null) {
                missing.add(name);
                continue;
            }
            UUID id = member.getUniqueId();
            onlineIds.add(id);
            if (matchmaking.getLobby(id) != null) queued.add(name);
        }
        if (!missing.isEmpty()) {
            player.sendMessage(ChatColor.RED + "[MO] Waiting for every configured player to join. Missing " + missing.size() + ".");
            return true;
        }
        if (!queued.isEmpty()) {
            player.sendMessage(ChatColor.RED + "[MO] Return everyone to the main lobby before starting another match.");
            return true;
        }

        parties.clearAll();
        for (int offset = 0; offset < onlineIds.size(); offset += partySize) {
            List<UUID> members = new ArrayList<UUID>(onlineIds.subList(offset, offset + partySize));
            Party party = parties.createPartyWithMembers(members);
            Lobby lobby = party == null ? null : matchmaking.queueParty(party, modeName);
            if (lobby == null) {
                abort();
                player.sendMessage(ChatColor.RED + "[MO] Party setup failed; matchmaking was cleared.");
                return true;
            }
        }
        player.sendMessage(ChatColor.GREEN + "[MO] Created " + (onlineIds.size() / partySize)
                + " parties and queued all " + onlineIds.size() + " players for " + modeName + ".");
        return true;
    }

    private void abort() {
        if (games != null) games.abortAll();
        else matchmaking.clearAll();
        parties.clearAll();
        for (String name : plugin.getConfig().getStringList("orchestration.players")) {
            Player player = Bukkit.getPlayerExact(name);
            if (player != null) platforms.placeInMainLobby(player);
        }
    }
}
