
import asyncio
import logging
from dataclasses import dataclass

from src.clients.client import ClientStatus
from src.clients.client_manager import ClientManager
from src.connections.connection_manager import ConnectionManager


@dataclass
class ConnectionResult:
    """Result of a client's connection operation."""

    client_id: str
    success: bool
    attempts: int
    error: str | None = None


class ConnectionCoordinator:
    """Coordinates concurrent client connections and retries."""

    def __init__(
        self,
        client_manager: ClientManager,
        connection_manager: ConnectionManager,
        max_concurrency: int = 4,
        max_retries: int = 2,
        retry_delay: float = 1.0,
        logger: logging.Logger | None = None,
    ):
        if max_concurrency <= 0:
            raise ValueError("max_concurrency must be greater than zero.")

        if max_retries < 0:
            raise ValueError("max_retries cannot be negative.")

        if retry_delay < 0:
            raise ValueError("retry_delay cannot be negative.")

        self.client_manager = client_manager
        self.connection_manager = connection_manager
        self.max_concurrency = max_concurrency
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.logger = logger or logging.getLogger("connection_coordinator")

        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._tasks: set[asyncio.Task] = set()

    async def _connect_one(self, client_id: str) -> ConnectionResult:
        """Connect one client, retrying failed attempts."""

        last_error = None
        total_attempts = self.max_retries + 1

        for attempt in range(1, total_attempts + 1):
            try:
                async with self._semaphore:
                    success = await self.connection_manager.connect_client(
                        client_id
                    )

                if success:
                    self.logger.info(
                        "Client %s connected on attempt %s.",
                        client_id,
                        attempt,
                    )

                    return ConnectionResult(
                        client_id=client_id,
                        success=True,
                        attempts=attempt,
                    )

                client = self.client_manager.get_client(client_id)
                last_error = (
                    client.error_message or "Connection attempt failed."
                )

            except asyncio.CancelledError:
                raise

            except Exception as exc:
                last_error = str(exc)

            if attempt < total_attempts:
                self.logger.warning(
                    "Connection attempt %s/%s failed for %s: %s. Retrying.",
                    attempt,
                    total_attempts,
                    client_id,
                    last_error,
                )

                # Reset the client so the lifecycle manager can retry.
                client = self.client_manager.get_client(client_id)

                if client.status == ClientStatus.ERROR:
                    client.set_status(ClientStatus.DISCONNECTED)

                await asyncio.sleep(self.retry_delay)

        self.logger.error(
            "Client %s failed after %s attempts: %s",
            client_id,
            total_attempts,
            last_error,
        )

        return ConnectionResult(
            client_id=client_id,
            success=False,
            attempts=total_attempts,
            error=last_error,
        )

    async def connect_all(
        self,
        client_ids: list[str] | None = None,
    ) -> list[ConnectionResult]:
        """Connect selected clients or every registered client."""

        if client_ids is None:
            client_ids = [
                client.client_id
                for client in self.client_manager.get_all_clients()
            ]

        if len(client_ids) != len(set(client_ids)):
            raise ValueError("Client IDs must be unique.")

        for client_id in client_ids:
            try:
                self.client_manager.get_client(client_id)
            except KeyError:
                raise ValueError(
                    f"Client '{client_id}' does not exist."
                ) from None

        tasks = [
            asyncio.create_task(self._connect_one(client_id))
            for client_id in client_ids
        ]

        self._tasks.update(tasks)

        try:
            results = await asyncio.gather(*tasks)
            return results

        except asyncio.CancelledError:
            for task in tasks:
                if not task.done():
                    task.cancel()

            await asyncio.gather(*tasks, return_exceptions=True)

            await self.connection_manager.disconnect_all()
            raise

        finally:
            self._tasks.difference_update(tasks)

    async def cancel(self):
        """Cancel active connection operations and close connections."""

        tasks = list(self._tasks)

        for task in tasks:
            if not task.done():
                task.cancel()

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        await self.connection_manager.disconnect_all()

    async def shutdown(self):
        """Stop batch connection operations and disconnect all clients."""

        await self.cancel()

        self.logger.info("Connection coordinator shut down.")

    @property
    def active_task_count(self) -> int:
        return sum(not task.done() for task in self._tasks)
