

import pytest

from src.clients.client_manager import ClientManager
from src.teams.team_manager import TeamManager


@pytest.fixture
def setup_teams():
    client_manager = ClientManager()

    for i in range(1, 17):
        client_manager.create_client(f"bot_{i:02d}")

    team_manager = TeamManager(client_manager)

    return client_manager, team_manager


def test_create_teams(setup_teams):
    _, manager = setup_teams

    manager.create_teams(team_count=4, team_size=4)

    assert manager.total_teams == 4
    assert manager.all_teams_full


def test_team_assignments(setup_teams):
    client_manager, manager = setup_teams

    manager.create_teams(4, 4)

    assert client_manager.get_client("bot_01").team_id == "team_01"
    assert client_manager.get_client("bot_05").team_id == "team_02"
    assert client_manager.get_client("bot_09").team_id == "team_03"
    assert client_manager.get_client("bot_13").team_id == "team_04"


def test_team_sizes(setup_teams):
    _, manager = setup_teams

    manager.create_teams(4, 4)

    for team in manager.get_all_teams():
        assert team.size == 4


def test_all_clients_assigned(setup_teams):
    _, manager = setup_teams

    manager.create_teams(4, 4)

    assert manager.get_unassigned_clients() == []


def test_validate_teams(setup_teams):
    _, manager = setup_teams

    manager.create_teams(4, 4)

    assert manager.validate_teams(team_size=4)


def test_wrong_client_count(setup_teams):
    client_manager, manager = setup_teams

    client_manager.remove_client("bot_16")

    with pytest.raises(ValueError):
        manager.create_teams(4, 4)


def test_duplicate_team_creation(setup_teams):
    _, manager = setup_teams

    manager.create_teams(4, 4)

    with pytest.raises(ValueError):
        manager.create_teams(4, 4)


def test_invalid_team_configuration(setup_teams):
    _, manager = setup_teams

    with pytest.raises(ValueError):
        manager.create_teams(0, 4)
