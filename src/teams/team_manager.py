

from dataclasses import dataclass, field

from src.clients.client_manager import ClientManager


@dataclass
class Team:
    """Represents a group of Minecraft clients."""

    team_id: str
    client_ids: list[str] = field(default_factory=list)

    @property
    def size(self) -> int:
        return len(self.client_ids)

    def is_full(self, team_size: int) -> bool:
        return self.size == team_size


class TeamManager:
    """Manages client assignments across multiple teams."""

    def __init__(self, client_manager: ClientManager):
        self.client_manager = client_manager
        self.teams: dict[str, Team] = {}

    def create_teams(
        self,
        team_count: int,
        team_size: int
    ) -> None:
        """Distribute all registered clients evenly across teams."""

        expected_clients = team_count * team_size
        clients = self.client_manager.get_all_clients()

        if team_count <= 0 or team_size <= 0:
            raise ValueError("Team count and team size must be positive.")

        if len(clients) != expected_clients:
            raise ValueError(
                f"Expected {expected_clients} clients, "
                f"but found {len(clients)}."
            )

        if self.teams:
            raise ValueError("Teams have already been created.")

        if any(client.team_id is not None for client in clients):
            raise ValueError("Some clients are already assigned to teams.")

        new_teams = {}

        for team_number in range(team_count):
            team_id = f"team_{team_number + 1:02d}"

            start = team_number * team_size
            end = start + team_size

            team_clients = clients[start:end]

            new_teams[team_id] = Team(
                team_id=team_id,
                client_ids=[client.client_id for client in team_clients]
            )

        # Commit assignments after all validation succeeds.
        for team in new_teams.values():
            for client_id in team.client_ids:
                self.client_manager.get_client(client_id).team_id = (
                    team.team_id
                )

        self.teams = new_teams

    def get_team(self, team_id: str) -> Team:
        """Retrieve a team by ID."""
        try:
            return self.teams[team_id]
        except KeyError:
            raise KeyError(f"Team '{team_id}' does not exist.")

    def get_all_teams(self) -> list[Team]:
        """Return all teams."""
        return list(self.teams.values())

    def get_unassigned_clients(self) -> list[str]:
        """Return IDs of clients without a team assignment."""
        return [
            client.client_id
            for client in self.client_manager.get_all_clients()
            if client.team_id is None
        ]

    @property
    def total_teams(self) -> int:
        return len(self.teams)

    @property
    def all_teams_full(self) -> bool:
        if not self.teams:
            return False

        return all(
            team.size == self._team_size
            for team in self.teams.values()
        )

    def validate_teams(self, team_size: int) -> bool:
        """Validate team sizes, assignments and uniqueness."""

        if not self.teams:
            return False

        all_client_ids = [
            client_id
            for team in self.teams.values()
            for client_id in team.client_ids
        ]

        registered_ids = {
            client.client_id
            for client in self.client_manager.get_all_clients()
        }

        if len(all_client_ids) != len(set(all_client_ids)):
            return False

        if set(all_client_ids) != registered_ids:
            return False

        for team in self.teams.values():
            if not team.is_full(team_size):
                return False

            for client_id in team.client_ids:
                client = self.client_manager.get_client(client_id)

                if client.team_id != team.team_id:
                    return False

        return not self.get_unassigned_clients()

    @property
    def _team_size(self) -> int:
        if not self.teams:
            return 0

        return self.teams[next(iter(self.teams))].size
