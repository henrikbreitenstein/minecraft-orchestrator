from src.infrastructure.config_loader import LoggingSettings
from src.clients.client import ClientStatus
from src.monitoring.health_monitor import HealthMonitor
from src.clients.client_manager import ClientManager
from src.teams.team_manager import TeamManager
from src.connections.connection_manager import ConnectionManager
from src.connections.connection_coordinator import ConnectionCoordinator
from src.connections.mock_transport import MockTransport
from src.clients.lifecycle import ClientLifecycle
from src.monitoring.client_status_monitor import ClientStatusMonitor
from src.connections.base_transport import BaseTransport
from typing import Callable

from src.orchestrator.state_machine import (
    StateMachine,
    ApplicationState,
)

from src.infrastructure.event_bus import (
    EventBus,
    EventType,
)

from src.infrastructure.logger import LoggerManager


class Orchestrator:
    """Coordinates the application's main workflow."""

    def __init__(
        self,
        client_count: int = 16,
        team_count: int = 4,
        team_size: int = 4,
        heartbeat_interval: int =5,
        connection_timeout: int =30,
        max_concurrency: int =4,
        max_retries: int =2,
        retry_delay: float =1.0,
        logging_settings: LoggingSettings | None = None,
        client_ids: list[str] | None = None,
        event_bus: EventBus | None = None,
        logger_manager: LoggerManager | None = None,
        transport_factory: Callable[[], BaseTransport] | None = None,
        manual_client_ids: list[str] | None = None,
    ):
        self.client_count = client_count
        self.team_count = team_count
        self.team_size = team_size

        self.client_ids = (
            client_ids
            if client_ids is not None
            else [
                f"bot_{i:02d}"
                for i in range(1, client_count + 1)
            ]
        )

        if len(self.client_ids) != client_count:
            raise ValueError(
                "Client ID count does not match client_count."
            )

        if len(set(self.client_ids)) != len(self.client_ids):
            raise ValueError("Duplicate client IDs.")

        self.manual_client_ids = set(manual_client_ids or [])
        if not self.manual_client_ids.issubset(self.client_ids):
            raise ValueError(
                "Manual client IDs must be present in the configured client list."
            )

        self.client_manager = ClientManager()
        self.team_manager = TeamManager(self.client_manager)
        self.state_machine = StateMachine()

        self.event_bus = event_bus or EventBus()

        if logger_manager is not None:
            self.logger_manager = logger_manager
        else:
            self.logger_manager = LoggerManager(
                log_dir=logging_settings.directory if logging_settings else "logs",
                level=logging_settings.level if logging_settings else "INFO",
                console=logging_settings.console if logging_settings else True,
                file_logging=(
                    logging_settings.file_logging if logging_settings else True
                ),
            )

        self.logger = self.logger_manager.get_logger(
            "orchestrator"
        )

        self.health_monitor = HealthMonitor(
            client_manager=self.client_manager,
            heartbeat_interval=heartbeat_interval,
            connection_timeout=connection_timeout,
            event_bus=self.event_bus,
            logger=self.logger,
        )

        self.client_status_monitor = ClientStatusMonitor(
            client_manager=self.client_manager,
            interval=10.0,
            logger=self.logger,
        )

        self.lifecycle = ClientLifecycle(
            client_manager=self.client_manager,
            event_bus=self.event_bus,
            logger=self.logger,
        )

        self.connection_manager = ConnectionManager(
            client_manager=self.client_manager,
            lifecycle=self.lifecycle,
            transport_factory=(
                transport_factory
                if transport_factory is not None
                else lambda: MockTransport()
            ),
            event_bus=self.event_bus,
            logger=self.logger,
        )

        self.connection_coordinator = ConnectionCoordinator(
            client_manager=self.client_manager,
            connection_manager=self.connection_manager,
            max_concurrency=max_concurrency,
            max_retries=max_retries,
            retry_delay=retry_delay,
            logger=self.logger,
        )

    def initialize_clients(self) -> None:
        """Create all configured clients."""

        self.logger.info(
            "Initializing %s clients.",
            self.client_count,
        )

        for client_id in self.client_ids:
            client = self.client_manager.create_client(client_id)
            if client_id in self.manual_client_ids:
                client.set_status(ClientStatus.MANUAL)

            self.logger.debug(
                "Created client: %s",
                client_id,
            )

    def assign_teams(self) -> None:
        """Assign all clients to teams."""

        self.logger.info(
            "Assigning %s clients to %s teams.",
            self.client_count,
            self.team_count,
        )

        self.team_manager.create_teams(
            team_count=self.team_count,
            team_size=self.team_size,
        )

    def validate_configuration(self) -> bool:
        """Validate client and team configuration."""

        if self.client_manager.total_clients != self.client_count:
            self.logger.error("Client count validation failed.")
            return False

        valid = self.team_manager.validate_teams(
            team_size=self.team_size
        )

        if not valid:
            self.logger.error("Team validation failed.")

        return valid

    async def run(self) -> None:
        """Execute the application workflow."""

        try:
            self.logger.info("Application starting.")

            await self.event_bus.publish(
                EventType.APPLICATION_STARTED,
                {
                    "client_count": self.client_count,
                    "team_count": self.team_count,
                },
            )

            # Stage 1: Initialize clients
            self.initialize_clients()

            for client in self.client_manager.get_all_clients():
                await self.event_bus.publish(
                    EventType.CLIENT_CREATED,
                    {
                        "client_id": client.client_id,
                    },
                )

            self.state_machine.transition(
                ApplicationState.CONNECTING
            )

            self.logger.info(
                "Client initialization completed."
            )

            # Networking is not implemented yet.
            # This stage currently represents simulation.

            self.state_machine.transition(
                ApplicationState.GROUPING
            )

            # Stage 2: Assign teams
            self.assign_teams()

            for team in self.team_manager.get_all_teams():
                await self.event_bus.publish(
                    EventType.TEAM_ASSIGNED,
                    {
                        "team_id": team.team_id,
                        "client_ids": team.client_ids,
                    },
                )

            self.state_machine.transition(
                ApplicationState.VERIFYING
            )

            self.logger.info("Starting batch client connections.")

            automated_client_ids = [
                client_id for client_id in self.client_ids
                if client_id not in self.manual_client_ids
            ]
            results = await self.connection_coordinator.connect_all(
                automated_client_ids
            )

            successful = sum(result.success for result in results)
            failed = len(results) - successful

            self.logger.info(
                "Connection results: %s successful, %s failed.",
                successful,
                failed,
            )

            if failed:
                raise RuntimeError(
                    f"{failed} client(s) failed to connect."
                )

            # Stage 3: Validate configuration
            self.logger.info(
                "Validating application configuration."
            )

            if not self.validate_configuration():
                raise RuntimeError(
                    "Configuration validation failed."
                )

            # Stage 4: Application ready
            self.state_machine.transition(
                ApplicationState.READY
            )

            self.health_monitor.start()
            self.client_status_monitor.start()

            self.logger.info("Health monitoring started.")

            self.logger.info(
                "Application successfully initialized."
            )

            await self.event_bus.publish(
                EventType.APPLICATION_READY,
                {
                    "client_count": self.client_manager.total_clients,
                    "team_count": self.team_manager.total_teams,
                },
            )

            self.print_summary()

        except Exception:
            self.logger.exception(
                "Application encountered an error."
            )

            try:
                await self.connection_coordinator.shutdown()
                await self.health_monitor.stop()
            except Exception:
                self.logger.exception(
                    "Failed to clean up after application error."
                )

            if self.state_machine.is_running:
                self.state_machine.fail()

            await self.event_bus.publish(
                EventType.APPLICATION_ERROR,
                {
                    "state": self.state_machine.current_state.value,
                },
            )

            raise

    async def send_chat(self, client_id: str, text: str) -> None:
        """Send chat or a local server command to a connected Mineflayer client."""
        await self.connection_manager.send_chat(client_id, text)

    async def move_keyboard(self, client_id: str, keys: list[str], duration_ms: int = 500) -> None:
        """Move a connected Mineflayer client using bounded keyboard controls."""
        await self.connection_manager.move_keyboard(client_id, keys, duration_ms)

    async def stop_movement(self, client_id: str) -> None:
        """Release all keyboard controls for a connected Mineflayer client."""
        await self.connection_manager.stop_movement(client_id)

    def print_summary(self) -> None:
        """Log application status and team assignments."""

        self.logger.info("========== SESSION SUMMARY ==========")

        self.logger.info(
            "Application state: %s",
            self.state_machine.current_state.value,
        )

        self.logger.info(
            "Total clients: %s",
            self.client_manager.total_clients,
        )

        if self.manual_client_ids:
            self.logger.info(
                "Reserved for manual Minecraft client: %s",
                ", ".join(sorted(self.manual_client_ids)),
            )

        self.logger.info(
            "Total teams: %s",
            self.team_manager.total_teams,
        )

        for team in self.team_manager.get_all_teams():
            self.logger.info(
                "%s: %s",
                team.team_id,
                ", ".join(team.client_ids),
            )

        self.logger.info("=====================================")

    async def shutdown(self):
        self.logger.info("Shutting down application.")

        try:
            # Stop monitoring before disconnecting clients.
            await self.client_status_monitor.stop()
            await self.health_monitor.stop()

            await self.connection_coordinator.shutdown()

            if self.state_machine.is_running:
                self.state_machine.stop()

            await self.event_bus.publish(
                EventType.APPLICATION_STOPPED,
                {"state": self.state_machine.current_state.value},
            )

        finally:
            self.logger.info("Application shutdown completed.")
            self.logger_manager.close()
