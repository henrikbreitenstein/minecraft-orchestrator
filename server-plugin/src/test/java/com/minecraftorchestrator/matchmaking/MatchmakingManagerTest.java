package com.minecraftorchestrator.matchmaking;

import com.minecraftorchestrator.lobby.Lobby;
import com.minecraftorchestrator.lobby.LobbyManager;
import com.minecraftorchestrator.party.Party;
import org.junit.jupiter.api.Test;
import java.util.List;
import java.util.UUID;
import static org.junit.jupiter.api.Assertions.*;

class MatchmakingManagerTest {
    @Test void allocatesWholePartiesWithoutExceedingCapacity() {
        GameMode mode = new GameMode("solo", 2, 4);
        LobbyManager lobbies = new LobbyManager();
        MatchmakingManager matchmaking = new MatchmakingManager(List.of(mode), lobbies);
        Party first = partyOfThree();
        Party second = new Party(UUID.randomUUID());

        Lobby firstLobby = matchmaking.queueParty(first, "SOLO");
        Lobby secondLobby = matchmaking.queueParty(second, "solo");

        assertNotNull(firstLobby);
        assertSame(firstLobby, secondLobby);
        assertEquals(4, firstLobby.getPlayerCount());
        for (UUID member : first.getMembers()) assertSame(firstLobby, matchmaking.getLobby(member));
        assertSame(firstLobby, matchmaking.getLobby(second.getLeader()));
    }

    @Test void oversizedPartyIsNotSplitOrAllocated() {
        GameMode mode = new GameMode("duo", 2, 2);
        MatchmakingManager matchmaking = new MatchmakingManager(List.of(mode), new LobbyManager());
        Party party = partyOfThree();

        assertNull(matchmaking.queueParty(party, "duo"));
        for (UUID member : party.getMembers()) assertNull(matchmaking.getLobby(member));
    }

    @Test void startedLobbyRejectsAdditionalParties() {
        GameMode mode = new GameMode("small", 1, 2);
        LobbyManager lobbies = new LobbyManager();
        MatchmakingManager matchmaking = new MatchmakingManager(List.of(mode), lobbies);
        Party initial = new Party(UUID.randomUUID());
        Lobby lobby = matchmaking.queueParty(initial, "small");
        lobby.markStarted();

        Party arriving = new Party(UUID.randomUUID());
        Lobby newLobby = matchmaking.queueParty(arriving, "small");

        assertNotNull(newLobby);
        assertNotSame(lobby, newLobby);
        assertTrue(lobby.hasStarted());
    }

    @Test void removingPartyUpdatesAllLobbyMemberships() {
        GameMode mode = new GameMode("small", 2, 2);
        LobbyManager lobbies = new LobbyManager();
        MatchmakingManager matchmaking = new MatchmakingManager(List.of(mode), lobbies);
        Party party = new Party(UUID.randomUUID());
        UUID member = UUID.randomUUID();
        party.addMember(member);
        Lobby lobby = matchmaking.queueParty(party, "small");

        assertTrue(matchmaking.removeParty(party.getId()));
        assertNull(matchmaking.getLobby(member));
        assertEquals(0, lobby.getPlayerCount());
    }

    private Party partyOfThree() {
        Party party = new Party(UUID.randomUUID());
        party.addMember(UUID.randomUUID());
        party.addMember(UUID.randomUUID());
        return party;
    }
}
