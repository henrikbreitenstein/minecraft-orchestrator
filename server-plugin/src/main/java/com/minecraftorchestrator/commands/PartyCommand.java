
package com.minecraftorchestrator.commands;

import com.minecraftorchestrator.party.Party;
import com.minecraftorchestrator.party.PartyManager;
import com.minecraftorchestrator.matchmaking.MatchmakingManager;
import org.bukkit.Bukkit;
import org.bukkit.ChatColor;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;

import java.util.UUID;

public class PartyCommand implements CommandExecutor {

    private final PartyManager partyManager;
    private final MatchmakingManager matchmakingManager;

    public PartyCommand(PartyManager partyManager) {
        this(partyManager, null);
    }

    public PartyCommand(PartyManager partyManager, MatchmakingManager matchmakingManager) {
        this.partyManager = partyManager;
        this.matchmakingManager = matchmakingManager;
    }

    @Override
    public boolean onCommand(
            CommandSender sender,
            Command command,
            String label,
            String[] args
    ) {
        if (!(sender instanceof Player)) {
            sender.sendMessage("Only players can use this command.");
            return true;
        }
        Player player = (Player) sender;

        if (args.length == 0) {
            showHelp(player);
            return true;
        }

        switch (args[0].toLowerCase()) {
            case "accept": {
                if (args.length != 2) {
                    player.sendMessage(ChatColor.RED + "Usage: /p accept <player>");
                    break;
                }
                acceptInvitation(player, args[1]);
                break;
            }
            case "info": showPartyInfo(player); break;
            case "leave": leaveParty(player); break;
            case "disband": disbandParty(player); break;
            case "kick": {
                if (args.length != 2) {
                    player.sendMessage(ChatColor.RED + "Usage: /p kick <player>");
                    break;
                }
                kickMember(player, args[1]);
                break;
            }
            default: {
                if (args.length != 1) {
                    showHelp(player);
                    break;
                }
                invitePlayer(player, args[0]);
                break;
            }
        }

        return true;
    }

    private void showHelp(Player player) {
        player.sendMessage(ChatColor.GOLD + "=== Party Commands ===");
        player.sendMessage(ChatColor.GRAY + "/p <player> - Invite a player");
        player.sendMessage(ChatColor.GRAY + "/p accept <player> - Accept invitation");
        player.sendMessage(ChatColor.GRAY + "/p info - Show party information");
        player.sendMessage(ChatColor.GRAY + "/p leave - Leave your party");
        player.sendMessage(ChatColor.GRAY + "/p kick <player> - Remove a member");
        player.sendMessage(ChatColor.GRAY + "/p disband - Disband your party");
    }

    private void invitePlayer(Player inviter, String targetName) {
        Player target = Bukkit.getPlayerExact(targetName);

        if (target == null) {
            inviter.sendMessage(ChatColor.RED + "That player is not online.");
            return;
        }

        if (partyManager.invitePlayer(
                inviter.getUniqueId(), target.getUniqueId()
        )) {
            inviter.sendMessage(
                    ChatColor.GREEN + "Invitation sent to " + target.getName() + "."
            );

            target.sendMessage(
                    ChatColor.YELLOW + inviter.getName()
                            + " invited you to their party."
            );

            target.sendMessage(
                    ChatColor.YELLOW + "Type /p accept "
                            + inviter.getName() + " to join."
            );
        } else {
            inviter.sendMessage(
                    ChatColor.RED + "Could not send party invitation."
            );
        }
    }

    private void acceptInvitation(Player player, String inviterName) {
        Player inviter = Bukkit.getPlayerExact(inviterName);

        if (inviter == null) {
            player.sendMessage(ChatColor.RED + "That player is not online.");
            return;
        }

        if (!partyManager.acceptInvitation(
                player.getUniqueId(), inviter.getUniqueId()
        )) {
            player.sendMessage(
                    ChatColor.RED + "No valid invitation from that player."
            );
            return;
        }

        Party party = partyManager.getParty(player.getUniqueId());
        if (matchmakingManager != null) matchmakingManager.removeParty(party.getId());

        for (UUID memberId : party.getMembers()) {
            Player member = Bukkit.getPlayer(memberId);

            if (member != null) {
                member.sendMessage(
                        ChatColor.GREEN + player.getName() + " joined the party."
                );
            }
        }
    }

    private void showPartyInfo(Player player) {
        Party party = partyManager.getParty(player.getUniqueId());

        if (party == null) {
            player.sendMessage(ChatColor.RED + "You are not in a party.");
            return;
        }

        Player leader = Bukkit.getPlayer(party.getLeader());

        player.sendMessage(ChatColor.GOLD + "=== Party Information ===");
        player.sendMessage(
                ChatColor.YELLOW + "Leader: "
                        + (leader != null ? leader.getName() : "Offline")
        );
        player.sendMessage(
                ChatColor.YELLOW + "Members (" + party.getSize() + "):"
        );

        for (UUID memberId : party.getMembers()) {
            Player member = Bukkit.getPlayer(memberId);

            player.sendMessage(
                    ChatColor.GRAY + "- "
                            + (member != null ? member.getName() : "Offline")
            );
        }
    }

    private void leaveParty(Player player) {
        Party party = partyManager.getParty(player.getUniqueId());

        if (party == null) {
            player.sendMessage(ChatColor.RED + "You are not in a party.");
            return;
        }

        boolean wasLeader = party.isLeader(player.getUniqueId());
        if (matchmakingManager != null) matchmakingManager.removeParty(party.getId());

        Party updatedParty = partyManager.leaveParty(player.getUniqueId());

        player.sendMessage(ChatColor.YELLOW + "You left the party.");

        if (updatedParty != null) {
            for (UUID memberId : updatedParty.getMembers()) {
                Player member = Bukkit.getPlayer(memberId);

                if (member != null) {
                    member.sendMessage(
                            ChatColor.YELLOW + player.getName() + " left the party."
                    );

                    if (wasLeader) {
                        Player newLeader = Bukkit.getPlayer(updatedParty.getLeader());

                        member.sendMessage(
                                ChatColor.GOLD + (newLeader != null
                                        ? newLeader.getName()
                                        : "A new member")
                                        + " is now the party leader."
                        );
                    }
                }
            }
        }
    }

    private void kickMember(Player leader, String targetName) {
        Player target = Bukkit.getPlayerExact(targetName);

        if (target == null) {
            leader.sendMessage(ChatColor.RED + "That player is not online.");
            return;
        }

        Party party = partyManager.getParty(leader.getUniqueId());
        if (!partyManager.kickMember(
                leader.getUniqueId(), target.getUniqueId()
        )) {
            leader.sendMessage(
                    ChatColor.RED + "You cannot kick that player."
            );
            return;
        }
        if (party != null && matchmakingManager != null) matchmakingManager.removeParty(party.getId());

        leader.sendMessage(
                ChatColor.GREEN + "You kicked " + target.getName() + "."
        );

        target.sendMessage(
                ChatColor.RED + "You were removed from the party."
        );
    }

    private void disbandParty(Player leader) {
        Party party = partyManager.getParty(leader.getUniqueId());
        if (party != null && matchmakingManager != null) matchmakingManager.removeParty(party.getId());
        java.util.Set<UUID> members = partyManager.disbandParty(leader.getUniqueId());

        if (members.isEmpty()) {
            leader.sendMessage(
                    ChatColor.RED + "You are not the party leader."
            );
            return;
        }

        for (UUID memberId : members) {
            Player member = Bukkit.getPlayer(memberId);

            if (member != null) {
                member.sendMessage(
                        ChatColor.RED + "The party has been disbanded."
                );
            }
        }
    }
}
