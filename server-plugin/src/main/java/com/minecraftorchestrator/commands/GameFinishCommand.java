package com.minecraftorchestrator.commands;

import com.minecraftorchestrator.game.GameManager;
import org.bukkit.ChatColor;
import org.bukkit.command.*;
import java.util.UUID;

/** Administrative lifecycle hook for the simulated games until a game engine exists. */
public final class GameFinishCommand implements CommandExecutor {
    private final GameManager games;
    public GameFinishCommand(GameManager games) { this.games = games; }
    @Override public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (!sender.isOp()) { sender.sendMessage(ChatColor.RED + "Only operators can finish simulated games."); return true; }
        if (args.length != 1) { sender.sendMessage(ChatColor.RED + "Usage: /gamefinish <lobby-id>"); return true; }
        UUID lobbyId;
        try { lobbyId = UUID.fromString(args[0]); }
        catch (IllegalArgumentException exception) { sender.sendMessage(ChatColor.RED + "Invalid lobby ID."); return true; }
        if (!games.finish(lobbyId)) { sender.sendMessage(ChatColor.RED + "No active game found for that lobby ID."); return true; }
        sender.sendMessage(ChatColor.GREEN + "Game finished and online participants returned to the main lobby.");
        return true;
    }
}
