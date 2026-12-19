package com.minecraftorchestrator.matchmaking;

public final class GameMode {
    private final String name;
    private final int minPlayers;
    private final int maxPlayers;

    public GameMode(String name, int minPlayers, int maxPlayers) {
        if (name == null || name.trim().isEmpty()) throw new IllegalArgumentException("name is required");
        if (minPlayers < 1 || maxPlayers < minPlayers) throw new IllegalArgumentException("invalid player limits");
        this.name = name;
        this.minPlayers = minPlayers;
        this.maxPlayers = maxPlayers;
    }

    public String name() { return name; }
    public int minPlayers() { return minPlayers; }
    public int maxPlayers() { return maxPlayers; }
}
