

import logging
import asyncio
from typing import Awaitable, Callable
from pathlib import Path

from src.connections.base_transport import BaseTransport
from src.connections.mineflayer_process import MineflayerProcess


class MineflayerTransport(BaseTransport):
    def __init__(
        self,
        accounts: dict[str, str],
        host: str = "127.0.0.1",
        port: int = 25565,
        version: str = "1.8.8",
        client_dir: str | Path | None = None,
        connection_timeout: float = 60.0,
        logger: logging.Logger | None = None,
        heartbeat_callback: Callable[[str], Awaitable[None] | None] | None = None,
        disconnect_callback: Callable[
            [str, str],
            Awaitable[None],
        ] | None = None,
        event_callback: Callable[[str, dict], None] | None = None,
        expected_bot_count: int = 16,
        antispam_max_retries: int = 2,
        keyboard_movement: bool = True,
    ):
        self.disconnect_callback = disconnect_callback
        self.event_callback = event_callback
        self.expected_bot_count = expected_bot_count
        self.antispam_max_retries = antispam_max_retries
        self.keyboard_movement = keyboard_movement
        self.heartbeat_callback = heartbeat_callback
        self.accounts = accounts
        self.host = host
        self.port = port
        self.version = version
        project_root = Path(__file__).resolve().parents[2]

        self.client_dir = Path(
            client_dir or project_root / "minecraft-client"
        ).resolve()

        self.auth_root = self.client_dir / "auth"
        self.connection_timeout = connection_timeout
        self.logger = logger or logging.getLogger(__name__)
        self.monitor_tasks: dict[str, asyncio.Task] = {}

        self.processes: dict[str, MineflayerProcess] = {}
        self.connected_clients: set[str] = set()

        project_root = Path(__file__).resolve().parents[2]

    def set_disconnect_callback(self, callback) -> None:
        self.disconnect_callback = callback

    def set_heartbeat_callback(self, callback) -> None:
        self.heartbeat_callback = callback

    async def _monitor_connection(self, client_id, process):
        terminal_events = {
            "disconnected",
            "kicked",
            "error",
            "process_exit",
        }

        monitored_events = terminal_events | {"heartbeat"}
        forwarded_events = {"server_message", "command_result", "lobby_countdown", "partial_countdown_disconnect"}

        while process.is_running:
            try:
                event = await process.wait_for_event(
                    monitored_events,
                    timeout=30.0,
                )
            except TimeoutError:
                continue
            except RuntimeError:
                event = {"type": "process_exit"}

            event_type = event["type"]

            if event_type == "heartbeat":
                if self.heartbeat_callback is not None:
                    result = self.heartbeat_callback(client_id)
                    if asyncio.iscoroutine(result):
                        await result

                continue

            if event_type in forwarded_events:
                if self.event_callback is not None:
                    self.event_callback(client_id, event)
                continue

            if event_type in terminal_events:
                self.connected_clients.discard(client_id)

                reason = str(event.get("reason") or event_type)

                self.logger.warning(
                    "Minecraft client %s lost connection: %s",
                    client_id,
                    reason,
                )

                if self.disconnect_callback is not None:
                    await self.disconnect_callback(
                        client_id,
                        reason,
                    )

                return
    async def connect(self, client_id: str) -> bool:
        if client_id in self.connected_clients:
            return True

        if client_id not in self.accounts:
            raise ValueError(
                f"No Minecraft account configured for {client_id}."
            )

        if client_id in self.processes:
            await self.disconnect(client_id)

        process = MineflayerProcess(
            username=self.accounts[client_id],
            client_id=client_id,
            host=self.host,
            port=self.port,
            version=self.version,
            client_dir=self.client_dir,
            logger=self.logger,
            auth_dir=self.auth_root / client_id,
            expected_bot_count=self.expected_bot_count,
            antispam_max_retries=self.antispam_max_retries,
            keyboard_movement=self.keyboard_movement,
        )

        self.processes[client_id] = process

        try:
            await process.start()

            event = await process.wait_for_event(
                {"spawn", "error", "kicked", "disconnected"},
                timeout=self.connection_timeout,
            )

            if event["type"] != "spawn":
                self.logger.error(
                    "Mineflayer connection failed for %s: %s",
                    client_id,
                    event,
                )
                await self.disconnect(client_id)
                return False

            self.connected_clients.add(client_id)

            self.monitor_tasks[client_id] = asyncio.create_task(
                self._monitor_connection(client_id, process)
            )

            self.logger.info(
                "Minecraft client %s spawned successfully.",
                client_id,
            )

            return True

        except Exception:
            self.logger.exception(
                "Failed to connect Minecraft client %s.",
                client_id,
            )

            await self.disconnect(client_id)
            return False

    async def disconnect(self, client_id: str) -> None:
        monitor_task = self.monitor_tasks.pop(client_id, None)

        if monitor_task is not None:
            monitor_task.cancel()

            await asyncio.gather(
                monitor_task,
                return_exceptions=True,
            )

        process = self.processes.pop(client_id, None)

        self.connected_clients.discard(client_id)

        if process is not None:
            await process.stop()

        self.logger.info(
            "Minecraft client %s disconnected.",
            client_id,
        )
    def is_connected(self, client_id: str) -> bool:
        return client_id in self.connected_clients

    async def send_chat(self, client_id: str, text: str) -> None:
        process = self.processes.get(client_id)
        if process is None or not self.is_connected(client_id):
            raise RuntimeError(f"Minecraft client {client_id} is not connected.")
        await process.send_chat(text)

    async def move_keyboard(self, client_id: str, keys: list[str], duration_ms: int = 500) -> None:
        process = self.processes.get(client_id)
        if process is None or not self.is_connected(client_id):
            raise RuntimeError(f"Minecraft client {client_id} is not connected.")
        await process.move_keyboard(keys, duration_ms)

    async def stop_movement(self, client_id: str) -> None:
        process = self.processes.get(client_id)
        if process is None or not self.is_connected(client_id):
            raise RuntimeError(f"Minecraft client {client_id} is not connected.")
        await process.stop_movement()

    async def disconnect_all(self) -> None:
        client_ids = list(self.processes)

        for client_id in client_ids:
            await self.disconnect(client_id)

