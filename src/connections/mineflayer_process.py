

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any


class MineflayerProcess:
    def __init__(
        self,
        username: str,
        client_id: str | None = None,
        host: str = "127.0.0.1",
        port: int = 25565,
        version: str = "1.8.8",
        client_dir: str | Path | None = None,
        logger: logging.Logger | None = None,
        auth_dir: str | Path | None = None,
        expected_bot_count: int = 16,
        antispam_max_retries: int = 2,
        keyboard_movement: bool = True,
    ):
        self.username = username
        self.client_id = client_id or username
        self.host = host
        self.port = port
        self.version = version
        self.expected_bot_count = expected_bot_count
        self.antispam_max_retries = antispam_max_retries
        self.keyboard_movement = keyboard_movement

        project_root = Path(__file__).resolve().parents[2]

        self.client_dir = Path(
            client_dir or project_root / "minecraft-client"
        ).resolve()

        self.script_path = self.client_dir / "bot.js"
        self.auth_dir = Path(
            auth_dir or self.client_dir / "auth"
        ).resolve()

        self.logger = logger or logging.getLogger(__name__)

        self.process: asyncio.subprocess.Process | None = None
        self.events: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._pending_events: list[dict[str, Any]] = []

        self._stdout_task: asyncio.Task | None = None
        self._stderr_task: asyncio.Task | None = None

    @property
    def is_running(self) -> bool:
        return (
            self.process is not None
            and self.process.returncode is None
        )

    async def start(self) -> None:
        if self.is_running:
            raise RuntimeError("Mineflayer process is already running.")

        if not self.script_path.exists():
            raise FileNotFoundError(
                f"Mineflayer script not found: {self.script_path}"
            )

        self.auth_dir.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        env.update({
            "MC_CLIENT_ID": self.client_id,
            "MC_USERNAME": self.username,
            "MC_HOST": self.host,
            "MC_PORT": str(self.port),
            "MC_VERSION": self.version,
            "MC_AUTH_DIR": str(self.auth_dir),
            "MC_EXPECTED_BOT_COUNT": str(self.expected_bot_count),
            "MC_ANTISPAM_MAX_RETRIES": str(self.antispam_max_retries),
            "MC_KEYBOARD_MOVEMENT": str(self.keyboard_movement).lower(),
        })

        self.logger.info(
            "Starting Mineflayer process for client %s.",
            self.client_id,
        )

        self.process = await asyncio.create_subprocess_exec(
            "node",
            str(self.script_path),
            cwd=str(self.client_dir),
            env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        self._stdout_task = asyncio.create_task(self._read_stdout())
        self._stderr_task = asyncio.create_task(self._read_stderr())

    async def _read_stdout(self) -> None:
        assert self.process is not None
        assert self.process.stdout is not None

        while True:
            line = await self.process.stdout.readline()

            if not line:
                break

            try:
                event = json.loads(line.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self.logger.warning(
                    "Received invalid JSON from Mineflayer: %r",
                    line,
                )
                continue

            if not isinstance(event, dict) or "type" not in event:
                self.logger.warning(
                    "Received malformed Mineflayer event: %r",
                    event,
                )
                continue

            await self.events.put(event)

        await self.events.put({"type": "process_exit"})    

    async def _read_stderr(self) -> None:
        assert self.process is not None
        assert self.process.stderr is not None

        while True:
            line = await self.process.stderr.readline()

            if not line:
                break

            message = line.decode(
                "utf-8",
                errors="replace"
            ).rstrip()

            print(
              f"[AUTH DEBUG] [{self.client_id}] {message}",
                flush=True,
            )
    async def wait_for_event(
        self,
        event_types: str | set[str],
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        if isinstance(event_types, str):
            event_types = {event_types}

        # Check events received earlier before waiting for new ones.
        for index, event in enumerate(self._pending_events):
            if event["type"] in event_types:
                return self._pending_events.pop(index)

        async def receive():
            while True:
                if self.process is not None and self.process.returncode is not None:
                    raise RuntimeError(
                        f"Mineflayer process exited with code "
                        f"{self.process.returncode}."
                    )

                event = await self.events.get()

                if event["type"] in event_types:
                    return event

                self._pending_events.append(event)

        try:
            return await asyncio.wait_for(receive(), timeout=timeout)
        except asyncio.TimeoutError as exc:
            raise TimeoutError(
                f"Timed out waiting for Mineflayer event: {event_types}"
            ) from exc

    async def send_command(self, command: dict[str, Any]) -> None:
        if not self.is_running:
            raise RuntimeError("Mineflayer process is not running.")

        assert self.process is not None
        assert self.process.stdin is not None

        message = json.dumps(command) + "\n"

        self.process.stdin.write(message.encode("utf-8"))
        await self.process.stdin.drain()

    async def send_chat(self, text: str) -> None:
        """Send chat or a server command through the bot's JSON-lines channel."""
        await self.send_command({"command": "chat", "text": text})

    async def send_priority_chat(self, text: str) -> None:
        """Send an overriding command, used by the fleet abort operation."""
        await self.send_command({"command": "priority_chat", "text": text})

    async def move_keyboard(self, keys: list[str], duration_ms: int = 500) -> None:
        """Press Mineflayer keyboard controls for a bounded interval."""
        await self.send_command({
            "command": "move",
            "keys": keys,
            "durationMs": duration_ms,
        })

    async def stop_movement(self) -> None:
        await self.send_command({"command": "stop_movement"})

    async def stop(self, timeout: float = 10.0) -> None:
        if self.process is None:
            return

        if self.process.returncode is None:
            try:
                await self.send_command({"command": "disconnect"})
                await asyncio.wait_for(
                    self.process.wait(),
                    timeout=timeout,
                )
            except (TimeoutError, BrokenPipeError, ConnectionResetError):
                self.logger.warning(
                    "Mineflayer process did not stop cleanly. Terminating."
                )
                self.process.terminate()

                try:
                    await asyncio.wait_for(
                        self.process.wait(),
                        timeout=3.0,
                    )
                except asyncio.TimeoutError:
                    self.process.kill()
                    await self.process.wait()

        tasks = [
            task for task in (
                self._stdout_task,
                self._stderr_task,
            )
            if task is not None
        ]

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        self.logger.info(
            "Mineflayer process stopped for client %s.",
            self.client_id,
        )

        self.process = None
        self._stdout_task = None
        self._stderr_task = None

    async def force_stop(self, timeout: float = 3.0) -> None:
        """Terminate the local bot process without sending a graceful quit."""
        if self.process is None:
            return

        process = self.process
        if process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(process.wait(), timeout=timeout)
            except asyncio.TimeoutError:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()

        tasks = [
            task for task in (
                self._stdout_task,
                self._stderr_task,
            )
            if task is not None
        ]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        self.logger.info(
            "Mineflayer process force-stopped for client %s.",
            self.client_id,
        )
        self.process = None
        self._stdout_task = None
        self._stderr_task = None
