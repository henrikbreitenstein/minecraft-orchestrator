
import asyncio
import argparse
from pathlib import Path

import yaml

from src.infrastructure.config_loader import load_config
from src.connections.mineflayer_transport import MineflayerTransport
from src.orchestrator.controller import Orchestrator
from src.web_ui import serve as serve_web_ui


def print_bot_event(client_id: str, event: dict) -> None:
    event_type = event.get("type")
    if event_type == "server_message":
        print(f"\n[{client_id}] {event.get('message', '')}", flush=True)
    elif event_type == "command_result":
        status = event.get("status", "unknown")
        print(f"\n[{client_id}] command {status}: {event.get('command', '')}", flush=True)
    elif event_type == "lobby_countdown":
        print(f"\n[{client_id}] lobby countdown: {event.get('players')} players; expected {event.get('expectedBots')} bots", flush=True)
    elif event_type == "partial_countdown_disconnect":
        print(f"\n[{client_id}] requeue stayed blocked in a partial lobby; disconnecting this bot", flush=True)


async def run_manual_bot(bot_id: str) -> None:
    project_root = Path(__file__).resolve().parents[1]
    config = load_config(project_root / "config")
    accounts_path = project_root / "config" / "accounts.yaml"
    with accounts_path.open("r", encoding="utf-8") as account_file:
        account_config = yaml.safe_load(account_file)
    accounts = account_config.get("accounts", {}) if isinstance(account_config, dict) else {}
    if bot_id not in accounts:
        raise ValueError(f"No local account is configured for {bot_id}.")

    transport_factory = lambda: MineflayerTransport(
        accounts={bot_id: accounts[bot_id]},
        host="127.0.0.1",
        port=25566,
        version="1.8.8",
        connection_timeout=300.0,
        expected_bot_count=config.settings.simulation.client_count,
        event_callback=print_bot_event,
    )
    orchestrator = Orchestrator(
        client_count=1,
        team_count=1,
        team_size=1,
        heartbeat_interval=config.settings.monitoring.heartbeat_interval,
        connection_timeout=300,
        client_ids=[bot_id],
        transport_factory=transport_factory,
    )

    try:
        print(f"Starting only {bot_id} against local Spigot 1.8.8 at 127.0.0.1:25566.", flush=True)
        await orchestrator.run()
        print("Manual bot connected. Enter /help for controls.", flush=True)
        while True:
            try:
                line = await asyncio.to_thread(input, f"Waiting for command for {bot_id} > ")
            except EOFError:
                break
            command = line.strip()
            if not command:
                continue
            if command.lower() in {"quit", "disconnect", ":q"}:
                break
            if command.lower() == "/help":
                print("Use /p ... or /play <mode> for server commands; move <keys> [ms] for keyboard movement; stopmove releases controls; quit disconnects.", flush=True)
                continue
            if command.lower() == "stopmove":
                await orchestrator.stop_movement(bot_id)
                continue
            if command.lower().startswith("move "):
                parts = command.split()
                keys = [key.strip().lower() for key in parts[1].split(",") if key.strip()]
                duration_ms = int(parts[2]) if len(parts) > 2 else 500
                await orchestrator.move_keyboard(bot_id, keys, duration_ms)
                continue
            await orchestrator.send_chat(bot_id, command)
    finally:
        await orchestrator.shutdown()


async def main(
    manual_bot: str | None = None,
    live: bool = False,
    manual_client: str | None = None,
    server_host: str = "127.0.0.1",
    server_port: int = 25566,
):
    if manual_bot:
        await run_manual_bot(manual_bot)
        return

    if live:
        if not manual_client:
            raise ValueError("Live UI mode requires --manual-client so one account stays reserved for you.")
        print(
            f"Starting the browser UI. Bots stay offline until you start them there; "
            f"{manual_client} is reserved for Minecraft Launcher.",
            flush=True,
        )
        await serve_web_ui(
            manual_client_id=manual_client,
            game_host=server_host,
            game_port=server_port,
        )
        return

    config = load_config()

    simulation = config.settings.simulation
    monitoring = config.settings.monitoring
    connections = config.settings.connections
    logging_settings = config.settings.logging

    orchestrator = Orchestrator(
        client_count=simulation.client_count,
        team_count=simulation.team_count,
        team_size=simulation.team_size,
        client_ids=[
            client.id for client in config.clients.clients
        ],
        heartbeat_interval=monitoring.heartbeat_interval,
        connection_timeout=monitoring.connection_timeout,
        max_concurrency=connections.max_concurrency,
        max_retries=connections.max_retries,
        retry_delay=connections.retry_delay,
        logging_settings=logging_settings,
    )

    try:
        await orchestrator.run()

        # Keep the application alive while background services run.
        await asyncio.Event().wait()

    finally:
        await orchestrator.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Minecraft Orchestrator")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--manual-bot", help="Connect exactly one configured account through Mineflayer for command-line control.")
    mode.add_argument("--live", action="store_true", help="Open the local UI; bots start only when you click a UI button.")
    parser.add_argument("--manual-client", help="Reserve this configured ID for you to sign in through Minecraft Launcher (requires --live).")
    parser.add_argument("--server-host", default="127.0.0.1", help="Minecraft server host for live mode.")
    parser.add_argument("--server-port", type=int, default=25566, help="Minecraft server port for live mode.")
    arguments = parser.parse_args()
    if arguments.manual_client and not arguments.live:
        parser.error("--manual-client requires --live.")
    if arguments.live and not arguments.manual_client:
        parser.error("--live requires --manual-client to reserve your human-controlled account.")
    if arguments.server_port < 1 or arguments.server_port > 65535:
        parser.error("--server-port must be between 1 and 65535.")
    try:
        asyncio.run(main(
            manual_bot=arguments.manual_bot,
            live=arguments.live,
            manual_client=arguments.manual_client,
            server_host=arguments.server_host,
            server_port=arguments.server_port,
        ))
    except KeyboardInterrupt:
        print("\nShutdown requested.")
