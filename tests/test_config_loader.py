

import pytest

from src.infrastructure.config_loader import (
    ConfigurationLoader,
    load_config,
)


def test_load_configuration():
    config = load_config()

    assert config.settings.simulation.client_count == 16
    assert config.settings.simulation.team_count == 4
    assert config.settings.simulation.team_size == 4


def test_load_client_configuration():
    config = load_config()

    assert len(config.clients.clients) == 16
    assert config.clients.clients[0].id == "bot_01"


def test_validate_configuration():
    config = load_config()

    config.validate_configuration()


def test_missing_configuration_file(tmp_path):
    loader = ConfigurationLoader(tmp_path)

    with pytest.raises(FileNotFoundError):
        loader.load()


def test_duplicate_client_ids(tmp_path):
    (tmp_path / "settings.yaml").write_text(
        """
project:
  name: test
  debug: true
simulation:
  client_count: 4
  team_size: 2
  team_count: 2
monitoring:
  heartbeat_interval: 5
  connection_timeout: 30
""",
        encoding="utf-8",
    )

    (tmp_path / "clients.yaml").write_text(
        """
clients:
  - id: bot_01
  - id: bot_01
  - id: bot_03
  - id: bot_04
""",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate client IDs"):
        ConfigurationLoader(tmp_path).load()


def test_inconsistent_client_count(tmp_path):
    (tmp_path / "settings.yaml").write_text(
        """
project:
  name: test
  debug: true
simulation:
  client_count: 5
  team_size: 2
  team_count: 2
monitoring:
  heartbeat_interval: 5
  connection_timeout: 30
""",
        encoding="utf-8",
    )

    (tmp_path / "clients.yaml").write_text(
        """
clients:
  - id: bot_01
  - id: bot_02
  - id: bot_03
  - id: bot_04
  - id: bot_05
""",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="team_count"):
        ConfigurationLoader(tmp_path).load()
