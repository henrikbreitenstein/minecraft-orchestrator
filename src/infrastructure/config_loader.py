
from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class ProjectSettings(BaseModel):
    name: str = "minecraft-orchestrator"
    debug: bool = False


class SimulationSettings(BaseModel):
    client_count: int = Field(gt=0)
    team_size: int = Field(gt=0)
    team_count: int = Field(gt=0)


class MonitoringSettings(BaseModel):
    heartbeat_interval: int = Field(gt=0)
    connection_timeout: int = Field(gt=0)


class LoggingSettings(BaseModel):
    level: str = "INFO"
    console: bool = True
    file_logging: bool = True
    directory: str = "logs"


class ConnectionSettings(BaseModel):
    max_concurrency: int = Field(gt=0)
    max_retries: int = Field(ge=0)
    retry_delay: float = Field(ge=0)


class SettingsConfig(BaseModel):
    project: ProjectSettings
    simulation: SimulationSettings
    monitoring: MonitoringSettings
    logging: LoggingSettings = Field(
        default_factory=LoggingSettings
    )
    connections: ConnectionSettings = Field(
        default_factory=lambda: ConnectionSettings(
            max_concurrency=4,
            max_retries=2,
            retry_delay=1.0,
        )
    )

class ClientConfig(BaseModel):
    id: str = Field(min_length=1)


class ClientsConfig(BaseModel):
    clients: list[ClientConfig]


class ApplicationConfig(BaseModel):
    settings: SettingsConfig
    clients: ClientsConfig

    def validate_configuration(self) -> None:
        """Validate consistency across configuration files."""

        simulation = self.settings.simulation
        clients = self.clients.clients

        expected_count = (
            simulation.team_count * simulation.team_size
        )

        if simulation.client_count != expected_count:
            raise ValueError(
                f"Expected client_count to equal "
                f"team_count * team_size ({expected_count}), "
                f"got {simulation.client_count}."
            )

        if len(clients) != simulation.client_count:
            raise ValueError(
                f"Expected {simulation.client_count} clients, "
                f"but found {len(clients)}."
            )

        client_ids = [client.id for client in clients]

        if len(client_ids) != len(set(client_ids)):
            raise ValueError("Duplicate client IDs found.")


class ConfigurationLoader:
    """Loads and validates application configuration."""

    def __init__(
        self,
        config_dir: Path | str = "config",
    ):
        self.config_dir = Path(config_dir)

    def _load_yaml(self, filename: str) -> dict:
        """Load a YAML file."""

        filepath = self.config_dir / filename

        if not filepath.exists():
            raise FileNotFoundError(
                f"Configuration file not found: {filepath}"
            )

        with filepath.open("r", encoding="utf-8") as file:
            data = yaml.safe_load(file)

        if not isinstance(data, dict):
            raise ValueError(
                f"Invalid configuration file: {filepath}"
            )

        return data

    def load(self) -> ApplicationConfig:
        """Load and validate all configuration."""

        settings_data = self._load_yaml("settings.yaml")
        clients_data = self._load_yaml("clients.yaml")

        config = ApplicationConfig(
            settings=SettingsConfig.model_validate(settings_data),
            clients=ClientsConfig.model_validate(clients_data),
        )

        config.validate_configuration()

        return config


def load_config(
    config_dir: Path | str = "config",
) -> ApplicationConfig:
    """Convenience function for loading configuration."""

    return ConfigurationLoader(config_dir).load()
