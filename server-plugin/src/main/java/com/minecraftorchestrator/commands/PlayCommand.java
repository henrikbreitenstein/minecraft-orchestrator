package com.minecraftorchestrator.commands;

import com.minecraftorchestrator.lobby.Lobby;
import com.minecraftorchestrator.matchmaking.MatchmakingManager;
import com.minecraftorchestrator.party.Party;
import com.minecraftorchestrator.party.PartyManager;
import org.bukkit.ChatColor;
import org.bukkit.command.*;
import org.bukkit.entity.Player;

public final class PlayCommand implements CommandExecutor {
    private final PartyManager parties;
    private final MatchmakingManager matchmaking;
    public PlayCommand(PartyManager parties, MatchmakingManager matchmaking) { this.parties = parties; this.matchmaking = matchmaking; }
    @Override public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (!(sender instanceof Player)) { sender.sendMessage("Only players can use this command."); return true; }
        Player player = (Player) sender;
        if (args.length != 1) { player.sendMessage(ChatColor.RED + "Usage: /play <game_mode>"); return true; }
        Party party = parties.getParty(player.getUniqueId());
        if (party != null && !party.isLeader(player.getUniqueId())) { player.sendMessage(ChatColor.RED + "Only your party leader can queue the party."); return true; }
        if (party == null) party = parties.createParty(player.getUniqueId());
        Lobby lobby = matchmaking.queueParty(party, args[0]);
        if (lobby == null) { player.sendMessage(ChatColor.RED + "Unknown game mode or party too large for that mode."); return true; }
        for (java.util.UUID memberId : party.getMembers()) {
            Player member = org.bukkit.Bukkit.getPlayer(memberId);
            if (member != null) member.sendMessage(ChatColor.GREEN + "Your party joined " + lobby.getGameMode().name() + " matchmaking lobby (" + lobby.getPlayerCount() + "/" + lobby.getGameMode().maxPlayers() + ").");
        }
        return true;
    }
}
