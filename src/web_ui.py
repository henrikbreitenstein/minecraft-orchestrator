"""Local-only browser control panel for Mineflayer clients."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import secrets
import threading
from concurrent.futures import TimeoutError as FutureTimeout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

from src.connections.mineflayer_process import MineflayerProcess


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = PROJECT_ROOT / "web"
CLIENT_ROOT = PROJECT_ROOT / "minecraft-client"
HOST = "127.0.0.1"
PORT = 8765


class LocalBotManager:
    def __init__(
        self,
        accounts: dict[str, str],
        expected_bot_count: int = 16,
        manual_client_id: str | None = None,
        game_host: str = "127.0.0.1",
        game_port: int = 25566,
        game_version: str = "1.8.8",
        controller_id: str = "bot_02",
    ):
        self._accounts = accounts
        self._manual_client_id = manual_client_id
        self._expected_bot_count = expected_bot_count
        self._game_host = game_host
        self._game_port = game_port
        self._game_version = game_version
        self._controller_id = controller_id
        self._auth_semaphore = asyncio.Semaphore(1)
        self._auth_account_delay_seconds = 10
        self._auth_retry_delays_seconds = (10, 20, 30)
        self._connect_semaphore = asyncio.Semaphore(2)
        self._auth_processes: dict[str, asyncio.subprocess.Process] = {}
        self._processes: dict[str, MineflayerProcess] = {}
        self._client_tasks: dict[str, asyncio.Task] = {}
        self._operation_task: asyncio.Task | None = None
        self._operation = "idle"
        self._aborting = False
        self._force_disconnect = False
        self._orchestration_ack = asyncio.Event()
        self._states: dict[str, dict[str, Any]] = {
            bot_id: {
                "connected": False,
                "status": "manual" if bot_id == manual_client_id else "offline",
                "authStatus": "reserved" if bot_id == manual_client_id else "not_logged_in",
                "username": None,
                "manual": bot_id == manual_client_id,
            }
            for bot_id in accounts
        }
        self._events: list[dict[str, Any]] = []
        self._next_event = 0
        self._lock = threading.Lock()
        self._logger = logging.getLogger("minecraft_orchestrator.web")

    @property
    def bot_ids(self) -> list[str]:
        return [bot_id for bot_id in self._accounts if bot_id != self._manual_client_id]

    def _add_event(self, bot_id: str, event_type: str, message: str) -> None:
        with self._lock:
            self._events.append({
                "cursor": self._next_event,
                "botId": bot_id,
                "type": event_type,
                "message": message,
            })
            self._next_event += 1
            self._events = self._events[-500:]

    def _begin_operation(self, operation: str, worker) -> dict[str, Any]:
        if self._aborting:
            raise RuntimeError("Abort is in progress.")
        if self._operation_task is not None and not self._operation_task.done():
            raise RuntimeError(f"Cannot start {operation}; {self._operation} is still running.")
        self._operation = operation
        self._operation_task = asyncio.create_task(worker())
        self._add_event("fleet", "operation", f"{operation.replace('_', ' ').title()} started.")
        return {"status": "started", "operation": operation}

    def _finish_operation(self, operation: str) -> None:
        if self._aborting:
            return
        if self._operation == operation:
            self._operation = "idle"
        if self._operation_task is asyncio.current_task():
            self._operation_task = None

    async def login_all(self) -> dict[str, Any]:
        return self._begin_operation("login_all", self._login_all_worker)

    async def _login_all_worker(self) -> None:
        bot_ids = self.bot_ids
        for index, bot_id in enumerate(bot_ids):
            if self._aborting:
                break
            await self._authenticate_one(bot_id)
            if not self._aborting and index < len(bot_ids) - 1:
                self._add_event(
                    bot_id,
                    "auth",
                    f"Waiting {self._auth_account_delay_seconds} seconds before the next account sign-in.",
                )
                await asyncio.sleep(self._auth_account_delay_seconds)
        if not self._aborting:
            logged_in = sum(self._states[bot_id]["authStatus"] == "authenticated" for bot_id in bot_ids)
            self._add_event("fleet", "operation", f"Login finished: {logged_in}/{len(bot_ids)} bots authenticated.")
            self._finish_operation("login_all")

    async def _authenticate_one(self, bot_id: str) -> None:
        async with self._auth_semaphore:
            for attempt in range(1, len(self._auth_retry_delays_seconds) + 2):
                if self._aborting:
                    return
                authenticated, failure = await self._authenticate_attempt(bot_id, attempt)
                if authenticated or self._aborting:
                    return
                if attempt > len(self._auth_retry_delays_seconds):
                    return

                delay = self._auth_retry_delays_seconds[attempt - 1]
                self._states[bot_id]["authStatus"] = "retry_wait"
                self._add_event(
                    bot_id,
                    "auth",
                    f"Login attempt {attempt} failed; retrying in {delay} seconds (attempt {attempt + 1}/4).",
                )
                await asyncio.sleep(delay)

    async def _authenticate_attempt(self, bot_id: str, attempt: int) -> tuple[bool, str | None]:
        state = self._states[bot_id]
        state["authStatus"] = "authenticating"
        self._add_event(bot_id, "auth", f"Authentication attempt {attempt}/4 started.")
        environment = os.environ.copy()
        environment.update({
            "MC_USERNAME": self._accounts[bot_id],
            "MC_AUTH_DIR": str(CLIENT_ROOT / "auth" / bot_id),
            "MC_AUTH_ACTION": "login",
        })
        process = None
        stderr_task = None
        failure: str | None = None
        try:
            process = await asyncio.create_subprocess_exec(
                "node",
                str(CLIENT_ROOT / "auth.js"),
                cwd=str(CLIENT_ROOT),
                env=environment,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            self._auth_processes[bot_id] = process
            stderr_task = asyncio.create_task(self._drain_stderr(process, bot_id))
            assert process.stdout is not None
            while line := await process.stdout.readline():
                if self._aborting:
                    return False, "Login aborted."
                try:
                    event = json.loads(line.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
                kind = event.get("type")
                if kind == "device_code":
                    state["authStatus"] = "awaiting_sign_in"
                    self._add_event(bot_id, "auth", str(event.get("message", "Complete sign-in using the displayed code.")))
                elif kind == "authenticated":
                    state["authStatus"] = "authenticated"
                    state["username"] = event.get("username")
                    self._add_event(bot_id, "auth", "Login ready; the bot is still offline.")
                elif kind == "not_authenticated":
                    state["authStatus"] = "not_logged_in"
                    failure = "No valid saved login was found."
                elif kind == "error":
                    state["authStatus"] = "error"
                    failure = str(event.get("message", "Login failed."))
                    self._add_event(bot_id, "error", failure)
            await process.wait()
            if state["authStatus"] == "authenticated":
                return True, None
            if failure is None:
                failure = "Login process ended before authentication completed."
                self._add_event(bot_id, "error", failure)
            state["authStatus"] = "error"
            return False, failure
        except asyncio.CancelledError:
            state["authStatus"] = "not_logged_in"
            raise
        except Exception as exc:
            state["authStatus"] = "error"
            failure = str(exc)
            self._add_event(bot_id, "error", failure)
            return False, failure
        finally:
            if process is not None:
                if self._auth_processes.get(bot_id) is process:
                    self._auth_processes.pop(bot_id, None)
                if process.returncode is None:
                    await self._terminate_process(process)
            if stderr_task is not None:
                await asyncio.gather(stderr_task, return_exceptions=True)

    async def _drain_stderr(self, process, bot_id: str) -> None:
        if process.stderr is None:
            return
        while line := await process.stderr.readline():
            self._logger.debug("Auth helper for %s wrote %d stderr bytes.", bot_id, len(line))

    async def connect_all(self) -> dict[str, Any]:
        not_authenticated = [
            bot_id for bot_id in self.bot_ids
            if self._states[bot_id]["authStatus"] != "authenticated"
        ]
        if not_authenticated:
            raise RuntimeError("Run Login all bots first; missing login for: " + ", ".join(not_authenticated))
        return self._begin_operation("connect_all", self._connect_all_worker)

    async def _connect_all_worker(self) -> None:
        await asyncio.gather(*(self._start_client(bot_id) for bot_id in self.bot_ids), return_exceptions=True)
        while not self._aborting and any(self._states[bot_id]["status"] == "connecting" for bot_id in self.bot_ids):
            await asyncio.sleep(0.25)
        if not self._aborting:
            connected = sum(self._states[bot_id]["connected"] for bot_id in self.bot_ids)
            self._add_event("fleet", "operation", f"Connect finished: {connected}/{len(self.bot_ids)} bots online.")
            self._finish_operation("connect_all")

    async def _start_client(self, bot_id: str) -> None:
        if self._aborting or bot_id == self._manual_client_id:
            return
        current = self._client_tasks.get(bot_id)
        if current is not None and not current.done():
            return
        process = MineflayerProcess(
            username=self._accounts[bot_id],
            client_id=bot_id,
            host=self._game_host,
            port=self._game_port,
            version=self._game_version,
            client_dir=CLIENT_ROOT,
            auth_dir=CLIENT_ROOT / "auth" / bot_id,
            expected_bot_count=self._expected_bot_count,
        )
        self._processes[bot_id] = process
        self._states[bot_id].update({"connected": False, "status": "connecting"})
        self._add_event(bot_id, "status", f"Connecting to {self._game_host}:{self._game_port}…")
        self._client_tasks[bot_id] = asyncio.create_task(self._run_client(bot_id, process))

    async def _run_client(self, bot_id: str, process: MineflayerProcess) -> None:
        try:
            async with self._connect_semaphore:
                if self._aborting:
                    return
                await process.start()
                event = await process.wait_for_event({"spawn", "error", "kicked", "disconnected"}, timeout=300)
            if event.get("type") != "spawn":
                reason = str(event.get("reason") or event.get("message") or event.get("type"))
                self._states[bot_id].update({"connected": False, "status": "error"})
                self._add_event(bot_id, "error", reason)
                await process.stop()
                return

            self._states[bot_id].update({"connected": True, "status": "connected", "username": event.get("username")})
            self._add_event(bot_id, "status", "Connected to the Minecraft server.")
            while process.is_running:
                try:
                    event = await process.wait_for_event(
                        {"heartbeat", "server_message", "command_result", "lobby_countdown", "partial_countdown_disconnect", "kicked", "error", "disconnected", "process_exit"},
                        timeout=30,
                    )
                except TimeoutError:
                    continue
                except RuntimeError:
                    event = {"type": "process_exit"}
                kind = event.get("type", "event")
                if kind == "heartbeat":
                    continue
                if kind == "server_message":
                    message = str(event.get("message", ""))
                    if message.startswith("[MO]"):
                        self._orchestration_ack.set()
                elif kind == "command_result":
                    message = f"Command {event.get('status', 'updated')}: {event.get('command', '')}"
                elif kind == "lobby_countdown":
                    message = f"Lobby countdown: {event.get('players')} players; expected {event.get('expectedBots')} bots."
                elif kind == "partial_countdown_disconnect":
                    message = "An incomplete countdown started while requeue was blocked; this bot is disconnecting."
                else:
                    message = str(event.get("reason") or event.get("message") or kind)
                self._add_event(bot_id, kind, message)
                if kind in {"kicked", "error", "disconnected", "process_exit"}:
                    self._states[bot_id].update({"connected": False, "status": kind})
                    return
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._states[bot_id].update({"connected": False, "status": "error"})
            self._add_event(bot_id, "error", str(exc))
        finally:
            if self._aborting or self._states[bot_id]["status"] != "connected":
                if self._processes.get(bot_id) is process:
                    self._processes.pop(bot_id, None)
                if process.is_running:
                    if self._force_disconnect:
                        await process.force_stop()
                    else:
                        await process.stop()

    async def orchestrate_parties(self) -> dict[str, Any]:
        offline = [bot_id for bot_id in self.bot_ids if not self._states[bot_id]["connected"]]
        if offline:
            raise RuntimeError("Connect all bots first; offline: " + ", ".join(offline))
        if self._controller_id not in self.bot_ids:
            raise RuntimeError("The configured orchestration controller is not an automated bot.")
        if not self._states[self._controller_id]["connected"]:
            raise RuntimeError("The orchestration controller bot is not connected.")
        return self._begin_operation("orchestrating", self._orchestrate_worker)

    async def _orchestrate_worker(self) -> None:
        process = self._processes.get(self._controller_id)
        if process is None or not process.is_running:
            self._add_event("fleet", "error", "No connected controller bot is available.")
            self._finish_operation("orchestrating")
            return
        self._orchestration_ack.clear()
        self._add_event("fleet", "operation", "Creating configured parties and queueing the full lobby…")
        try:
            await process.send_chat("/orchestrate start")
            await asyncio.wait_for(self._orchestration_ack.wait(), timeout=20)
        except TimeoutError:
            self._add_event("fleet", "error", "No response from the server plugin; verify the orchestration plugin is installed.")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._add_event("fleet", "error", str(exc))
        finally:
            self._finish_operation("orchestrating")

    async def logout_all(self) -> dict[str, Any]:
        await self._stop_all(
            operation="logging_out",
            request_message="Logout requested; gracefully ending bot sessions while preserving saved sign-in.",
            completion_message="Logout complete; bot sessions are disconnected and saved sign-in is ready for reconnect.",
            final_operation="idle",
            reset_match=False,
            force_disconnect=False,
        )
        return {"status": "logged_out"}

    async def disconnect_all_bots(self) -> dict[str, Any]:
        await self._stop_all(
            operation="disconnecting",
            request_message="Disconnect requested; force-closing bot connections while preserving saved sign-in.",
            completion_message="Disconnect complete; bot connections are closed and saved sign-in is preserved.",
            final_operation="idle",
            reset_match=False,
            force_disconnect=True,
        )
        return {"status": "disconnected"}

    async def abort(self) -> dict[str, Any]:
        await self._stop_all(
            operation="aborting",
            request_message="Abort requested; stopping active operations and disconnecting bots.",
            completion_message="Abort complete; all managed bots are disconnected.",
            final_operation="aborted",
            reset_match=True,
            force_disconnect=False,
        )
        return {"status": "aborted"}

    async def _stop_all(
        self,
        operation: str,
        request_message: str,
        completion_message: str,
        final_operation: str,
        reset_match: bool,
        force_disconnect: bool,
    ) -> None:
        self._aborting = True
        self._force_disconnect = force_disconnect
        self._operation = operation
        self._add_event("fleet", "operation", request_message)

        controller = self._processes.get(self._controller_id)
        if reset_match and controller is not None and controller.is_running:
            try:
                self._orchestration_ack.clear()
                await controller.send_priority_chat("/orchestrate abort")
                await asyncio.wait_for(self._orchestration_ack.wait(), timeout=2)
            except Exception:
                pass

        current = self._operation_task
        self._operation_task = None
        if current is not None and not current.done() and current is not asyncio.current_task():
            current.cancel()
            await asyncio.gather(current, return_exceptions=True)

        auth_processes = list(self._auth_processes.items())
        for _, process in auth_processes:
            await self._terminate_process(process)
        await self.disconnect_all(force=force_disconnect)

        for bot_id in self.bot_ids:
            if self._states[bot_id]["authStatus"] in {"authenticating", "awaiting_sign_in", "retry_wait"}:
                self._states[bot_id]["authStatus"] = "not_logged_in"
        self._aborting = False
        self._force_disconnect = False
        self._operation = final_operation
        self._add_event("fleet", "operation", completion_message)

    async def _terminate_process(self, process: asyncio.subprocess.Process) -> None:
        if process.returncode is not None:
            return
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), timeout=3)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()

    async def disconnect_all(self, force: bool = False) -> None:
        tasks = list(self._client_tasks.items())
        self._client_tasks.clear()
        processes = list(self._processes.items())
        self._processes.clear()
        if force:
            await asyncio.gather(*(process.force_stop() for _, process in processes), return_exceptions=True)
        for _, task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*(task for _, task in tasks), return_exceptions=True)
        if not force:
            await asyncio.gather(*(process.stop() for _, process in processes), return_exceptions=True)
        for bot_id in self.bot_ids:
            self._states[bot_id].update({"connected": False, "status": "offline"})

    def status(self) -> dict[str, Any]:
        return {
            "bots": [
                {"id": bot_id, **{key: value for key, value in state.items() if key != "username"}}
                for bot_id, state in self._states.items()
            ],
            "operation": self._operation,
            "aborting": self._aborting,
            "manualClientId": self._manual_client_id,
            "serverAddress": f"{self._game_host}:{self._game_port}",
            "serverVersion": self._game_version,
        }

    def events_since(self, after: int) -> dict[str, Any]:
        with self._lock:
            events = [event for event in self._events if event["cursor"] >= after]
            return {"events": events, "next": self._next_event}

    async def shutdown(self) -> None:
        await self.abort()


def load_local_accounts() -> dict[str, str]:
    path = PROJECT_ROOT / "config" / "accounts.yaml"
    with path.open("r", encoding="utf-8") as account_file:
        config = yaml.safe_load(account_file)
    accounts = config.get("accounts") if isinstance(config, dict) else None
    if not isinstance(accounts, dict) or not accounts:
        raise ValueError("config/accounts.yaml must contain an accounts mapping.")
    return accounts


def make_handler(manager: LocalBotManager, loop: asyncio.AbstractEventLoop, token: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "MinecraftOrchestratorLocalUI/1.0"

        def log_message(self, format: str, *args: Any) -> None:
            self.server.logger.info("%s - %s", self.address_string(), format % args)

        def _json(self, status: int, payload: dict[str, Any]) -> None:
            data = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _run(self, coroutine):
            future = asyncio.run_coroutine_threadsafe(coroutine, loop)
            try:
                return future.result(timeout=310)
            except FutureTimeout:
                future.cancel()
                raise TimeoutError("Bot operation timed out.")

        def do_GET(self) -> None:
            route = urlparse(self.path)
            if route.path == "/":
                html = (WEB_ROOT / "index.html").read_text(encoding="utf-8").replace("__CONTROL_TOKEN__", token)
                data = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            elif route.path == "/api/accounts":
                self._json(200, {
                    "botIds": [
                        bot_id for bot_id in manager._accounts
                        if bot_id != manager._manual_client_id
                    ],
                    "manualClientId": manager._manual_client_id,
                })
            elif route.path == "/api/status":
                self._json(200, manager.status())
            elif route.path == "/api/events":
                try:
                    after = int(self.headers.get("X-Event-Cursor", "0"))
                except ValueError:
                    after = 0
                result = manager.events_since(after)
                self._json(200, result)
            else:
                self._json(404, {"error": "Not found."})

        def do_POST(self) -> None:
            if urlparse(self.path).path != "/api/control":
                self._json(404, {"error": "Not found."})
                return
            if self.headers.get("X-Control-Token") != token:
                self._json(403, {"error": "Control token missing or invalid."})
                return
            origin = self.headers.get("Origin")
            port = self.server.server_port
            if origin and origin not in {f"http://{HOST}:{port}", f"http://localhost:{port}"}:
                self._json(403, {"error": "Cross-origin requests are not allowed."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 1 or length > 16_384:
                    raise ValueError("Request body size is invalid.")
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError("Expected a JSON object.")
                action = payload.get("action")
                if action == "login-all":
                    result = self._run(manager.login_all())
                elif action == "connect-all":
                    result = self._run(manager.connect_all())
                elif action == "orchestrate":
                    result = self._run(manager.orchestrate_parties())
                elif action == "logout-all":
                    result = self._run(manager.logout_all())
                elif action == "disconnect-all":
                    result = self._run(manager.disconnect_all_bots())
                elif action == "abort":
                    result = self._run(manager.abort())
                else:
                    raise ValueError("Unknown fleet action.")
                self._json(200, result)
            except (ValueError, RuntimeError, TimeoutError, json.JSONDecodeError) as exc:
                self._json(400, {"error": str(exc)})
            except Exception:
                self._json(500, {"error": "The local bot operation failed; check the terminal log."})

    return Handler


async def serve(
    host: str = HOST,
    port: int = PORT,
    manual_client_id: str | None = None,
    game_host: str = "127.0.0.1",
    game_port: int = 25566,
) -> None:
    accounts = load_local_accounts()
    if manual_client_id is not None and manual_client_id not in accounts:
        raise ValueError(f"No local account is configured for {manual_client_id}.")
    manager = LocalBotManager(
        accounts,
        manual_client_id=manual_client_id,
        game_host=game_host,
        game_port=game_port,
    )
    token = secrets.token_urlsafe(32)
    loop = asyncio.get_running_loop()
    server = ThreadingHTTPServer((host, port), make_handler(manager, loop, token))
    server.daemon_threads = True
    server.logger = logging.getLogger("minecraft_orchestrator.web.http")
    thread = threading.Thread(target=server.serve_forever, name="local-web-ui", daemon=True)
    thread.start()
    print(f"Minecraft Orchestrator UI: http://{host}:{port}", flush=True)
    if manual_client_id:
        print(f"{manual_client_id} is reserved for Minecraft Launcher and will not be connected by this UI.", flush=True)
    print("No bots connect until you start them in the browser.", flush=True)
    try:
        await asyncio.Event().wait()
    finally:
        server.shutdown()
        server.server_close()
        await manager.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local browser UI for Minecraft Orchestrator")
    parser.add_argument("--host", default=HOST, help="Bind address (localhost only by default).")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--manual-client", help="Reserve this ID for Minecraft Launcher; it will be hidden from bot controls.")
    parser.add_argument("--server-host", default="127.0.0.1", help="Minecraft server host.")
    parser.add_argument("--server-port", type=int, default=25566, help="Minecraft server port.")
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost"}:
        parser.error("The UI may only bind to localhost.")
    if args.server_port < 1 or args.server_port > 65535:
        parser.error("--server-port must be between 1 and 65535.")
    try:
        asyncio.run(serve(
            host=args.host,
            port=args.port,
            manual_client_id=args.manual_client,
            game_host=args.server_host,
            game_port=args.server_port,
        ))
    except KeyboardInterrupt:
        print("Local UI stopped.", flush=True)


if __name__ == "__main__":
    main()
