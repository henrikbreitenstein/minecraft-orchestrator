
import asyncio
import yaml

from src.orchestrator.controller import Orchestrator
from src.connections.mineflayer_transport import MineflayerTransport

from pathlib import Path

config_path = Path("config/accounts.yaml")

with config_path.open("r", encoding="utf-8") as file:
    config = yaml.safe_load(file)

accounts = config["accounts"]

async def main():
    orchestrator_ref = {}

    def update_heartbeat(client_id: str):
        instance = orchestrator_ref.get("instance")

        if instance is None:
            return

        client = instance.client_manager.get_client(client_id)

        if client is not None:
            client.heartbeat()

    transport_factory = lambda: MineflayerTransport(
        accounts=accounts,
        host="127.0.0.1",
        port=25565,
        version="1.8.8",
        connection_timeout=300.0,
        heartbeat_callback=update_heartbeat,
    )

    orchestrator = Orchestrator(
        client_count=16,
        team_count=4,
        team_size=2,
        client_ids=list(accounts.keys()),
        transport_factory=transport_factory,
    )

    orchestrator_ref["instance"] = orchestrator

    try:
        await orchestrator.run()

        print("\nIntegration test running.")
        print("Press Ctrl+C to disconnect.")

        await asyncio.Event().wait()

    finally:
        await orchestrator.shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
