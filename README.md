# Minecraft Orchestrator

Minecraft Orchestrator coordinates a local fleet of Minecraft clients with a server-side Spigot plugin. The Python application provides the local browser control panel and orchestration services; the Node.js client uses Mineflayer; the Java plugin manages parties, matchmaking, lobbies, and game locations.

The project is configured for a Spigot 1.8.8 server. Mineflayer connects using protocol 1.8.8, and Minecraft 1.8.9 clients can join that server.

## Features

- A local-only browser UI for logging in, connecting, logging out, and disconnecting the managed bots.
- Sequential account sign-in, with a 10-second pause between accounts and retry delays of 10, 20, and 30 seconds.
- A Minecraft server plugin with party and matchmaking commands, lobby countdowns, AFK and anti-spam handling, and configured world platforms.
- A manual-client slot reserved for a person joining through the Minecraft Launcher.
- Saved sign-in tokens for reconnects. Log Out All and Disconnect All end server sessions but preserve the local authentication cache.

The browser UI binds to `127.0.0.1:8765` by default and should remain local. It manages bot accounts `bot_02` through `bot_16` when `bot_01` is reserved for manual play.

## Requirements

- Python 3.9 or newer
- Node.js and npm
- Java and Maven to build the plugin
- A Spigot 1.8.8 server to run the plugin
- Minecraft accounts with Java Edition access for automated clients

## Local setup

1. Clone the repository and create a private account configuration from the example:

   ```powershell
   Copy-Item config/accounts.example.yaml config/accounts.yaml
   ```

   Edit `config/accounts.yaml` with the account identifiers used by your local setup. The example values are placeholders. The real account file is ignored by Git; do not commit it.

2. Install the Python and Node.js dependencies from the repository root:

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   npm ci --prefix minecraft-client
   ```

3. Build the server plugin:

   ```powershell
   cd server-plugin
   mvn clean package
   ```

   Copy `target/minecraft-orchestrator-1.0.0.jar` into the server's `plugins` directory, then start or restart the server. On first start, edit the server's generated `plugins/MinecraftOrchestrator/config.yml`: replace the `ExampleBot01` through `ExampleBot16` values with the actual in-game usernames and set the controller to the desired bot.

4. Start the local UI from the repository root:

   ```powershell
   .\.venv\Scripts\python.exe -m src.main `
     --live `
     --manual-client bot_01 `
     --server-host 127.0.0.1 `
     --server-port 25566
   ```

   Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Join the server with the reserved account through Minecraft Launcher, using a 1.8.9 client.

## Using the UI

1. **Login all bots** authenticates the managed accounts in sequence. Device-code prompts appear in the Activity panel. Each account is separated by 10 seconds; failed attempts retry after 10, 20, and 30 seconds.
2. **Connect all bots** connects the authenticated bots to the configured server.
3. **Log out all** asks bot clients to leave cleanly. **Disconnect all** force-closes their client processes. Both keep saved sign-in tokens, so reconnecting does not normally require entering account credentials again.

The UI does not log in the manual-client account. It is reserved for the person playing through Minecraft Launcher.

## Server commands

- `/p <player>` — party management
- `/play <game_mode>` — enter matchmaking
- `/gamefinish <lobby-id>` — finish a simulated game and return players to the main lobby
- `/orchestrate <start|abort>` — start or abort the configured fleet orchestration

The plugin configuration defines the controller, party size, player names, and world/platform coordinates. Adjust those values for your server before using the bot fleet.

## Repository privacy

The repository intentionally excludes local account identifiers, client usernames, authentication caches, logs, dependencies, virtual environments, and build output. Keep local copies of `config/accounts.yaml`, `config/clients.yaml`, and `minecraft-client/auth/` private. If you change `.gitignore`, review the staged file list before publishing.
