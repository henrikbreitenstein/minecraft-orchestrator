
const mineflayer = require('mineflayer');
const readline = require('readline');
const path = require('path');

// Keep stdout exclusively for machine-readable JSON messages.
console.log = (...args) => console.error(...args);
console.warn = (...args) => console.error(...args);
console.error = (...args) => process.stderr.write(
    args.map(String).join(' ') + '\n'
);

function send(type, data = {}) {
    process.stdout.write(
        JSON.stringify({ type, ...data }) + '\n'
    );
}

const username = process.env.MC_USERNAME;

if (!username) {
    send('error', { message: 'MC_USERNAME is not configured.' });
    process.exit(1);
}

const clientId = process.env.MC_CLIENT_ID || 'unknown';
const logPrefix = `[${clientId}]`;
const antispamWindowMs = Math.max(100, Number(process.env.MC_ANTISPAM_WINDOW_MS || 2000));
const maxCommandRetries = Math.max(0, Number(process.env.MC_ANTISPAM_MAX_RETRIES || 2));
const expectedBotCount = Math.max(1, Number(process.env.MC_EXPECTED_BOT_COUNT || 16));
const movementEnabled = process.env.MC_KEYBOARD_MOVEMENT !== 'false';
const movementIntervalMinMs = Math.max(50, Number(process.env.MC_KEYBOARD_MOVE_MIN_MS || 18000));
const movementIntervalMaxMs = Math.max(movementIntervalMinMs, Number(process.env.MC_KEYBOARD_MOVE_MAX_MS || 30000));
const movementDurationMinMs = Math.max(50, Number(process.env.MC_KEYBOARD_MOVE_DURATION_MS || 450));

const botLogger = {
    log: (...args) => process.stderr.write(
        `${logPrefix} ${args.join(' ')}\n`
    ),
    info: (...args) => process.stderr.write(
        `${logPrefix} ${args.join(' ')}\n`
    ),
    warn: (...args) => process.stderr.write(
        `${logPrefix} WARNING: ${args.join(' ')}\n`
    ),
    error: (...args) => process.stderr.write(
        `${logPrefix} ERROR: ${args.join(' ')}\n`
    ),
};

const bot = mineflayer.createBot({
    host: process.env.MC_HOST || '127.0.0.1',
    port: Number(process.env.MC_PORT || 25565),
    username,
    auth: 'microsoft',
    version: process.env.MC_VERSION || '1.8.8',
    profilesFolder: path.resolve(
        process.env.MC_AUTH_DIR || './auth'
    ),
    logger: botLogger,
});

bot.once('login', () => {
    send('login', { username: bot.username });
});

let heartbeatInterval = null;
let movementInterval = null;
let movementReleaseTimeout = null;
let inPregameLobby = false;
let countdownPlayers = null;
let pendingCommand = null;
let retryTimeout = null;
let acknowledgementTimeout = null;
let lastRequeueBlocked = false;

const movementKeys = ['forward', 'back', 'left', 'right'];

function stopMovement() {
    if (movementInterval) clearTimeout(movementInterval);
    if (movementReleaseTimeout) clearTimeout(movementReleaseTimeout);
    movementInterval = null;
    movementReleaseTimeout = null;
    for (const key of movementKeys) bot.setControlState(key, false);
    bot.setControlState('jump', false);
}

function scheduleKeyboardMovement() {
    if (!movementEnabled || !inPregameLobby || !bot.entity) return;
    const delay = movementIntervalMinMs + Math.floor(Math.random() * (movementIntervalMaxMs - movementIntervalMinMs + 1));
    movementInterval = setTimeout(() => {
        if (!movementEnabled || !inPregameLobby || !bot.entity) return;
        const key = movementKeys[Math.floor(Math.random() * movementKeys.length)];
        const duration = movementDurationMinMs + Math.floor(Math.random() * 650);
        bot.setControlState(key, true);
        movementReleaseTimeout = setTimeout(() => {
            bot.setControlState(key, false);
            movementReleaseTimeout = null;
            scheduleKeyboardMovement();
        }, duration);
    }, delay);
}

function emitCommandResult(status, details = {}) {
    send('command_result', { status, ...details });
}

function clearPendingCommand() {
    if (retryTimeout) clearTimeout(retryTimeout);
    if (acknowledgementTimeout) clearTimeout(acknowledgementTimeout);
    retryTimeout = null;
    acknowledgementTimeout = null;
    pendingCommand = null;
}

function disconnectForPartialCountdown() {
    if (countdownPlayers !== null && countdownPlayers < expectedBotCount && lastRequeueBlocked) {
        send('partial_countdown_disconnect', {
            players: countdownPlayers,
            expectedBots: expectedBotCount,
        });
        bot.quit('Requeue remained blocked as an incomplete bot lobby countdown started');
        clearPendingCommand();
        stopMovement();
        return true;
    }
    return false;
}

function handleServerMessage(message) {
    const text = String(message || '').replace(/\u00a7[0-9a-fk-or]/gi, '').trim();
    send('server_message', { message: text });

    if (/joined pre-game lobby/i.test(text)) {
        inPregameLobby = true;
        scheduleKeyboardMovement();
    }
    const countdownMatch = text.match(/game starts in/i);
    if (countdownMatch) {
        const playerCountMatch = text.match(/\((\d+)\s*\/\s*(\d+)\)/);
        countdownPlayers = playerCountMatch ? Number(playerCountMatch[1]) : null;
        send('lobby_countdown', {
            players: countdownPlayers,
            expectedBots: expectedBotCount,
        });
        if (disconnectForPartialCountdown()) return;
    }
    if (/game started:/i.test(text)) {
        inPregameLobby = false;
        stopMovement();
    }

    if (text.startsWith('[MO]') && pendingCommand && /^\/orchestrate\b/i.test(pendingCommand.text)) {
        const completed = pendingCommand.text;
        clearPendingCommand();
        emitCommandResult('accepted', { command: completed, message: text });
    }

    if (/please slow down your commands/i.test(text) && pendingCommand) {
        const command = pendingCommand;
        lastRequeueBlocked = /^\/play\b/i.test(command.text);
        if (retryTimeout) clearTimeout(retryTimeout);
        if (acknowledgementTimeout) clearTimeout(acknowledgementTimeout);
        retryTimeout = null;
        acknowledgementTimeout = null;
        if (command.retries >= maxCommandRetries) {
            emitCommandResult('blocked', { command: command.text, retries: command.retries });
            clearPendingCommand();
            if (disconnectForPartialCountdown()) return;
            return;
        }
        command.retries += 1;
        const delay = antispamWindowMs + 250 + Math.floor(Math.random() * 900);
        emitCommandResult('retry_scheduled', {
            command: command.text,
            retry: command.retries,
            delayMs: delay,
        });
        if (disconnectForPartialCountdown()) return;
        retryTimeout = setTimeout(() => {
            retryTimeout = null;
            if (!pendingCommand || pendingCommand !== command) return;
            emitCommandResult('retry_sent', { command: command.text, retry: command.retries });
            bot.chat(command.text);
            acknowledgementTimeout = setTimeout(() => {
                if (pendingCommand === command) clearPendingCommand();
            }, 5000);
        }, delay);
        return;
    }

    if (/your party joined .*matchmaking lobby|joined pre-game lobby/i.test(text) && pendingCommand) {
        const completed = pendingCommand.text;
        clearPendingCommand();
        lastRequeueBlocked = false;
        emitCommandResult('accepted', { command: completed });
    } else if (/unknown game mode|party too large|only your party leader/i.test(text) && pendingCommand) {
        const rejected = pendingCommand.text;
        clearPendingCommand();
        emitCommandResult('rejected', { command: rejected, message: text });
    }
}

bot.once('spawn', () => {
    send('spawn', { username: bot.username });

    heartbeatInterval = setInterval(() => {
        send('heartbeat');
    }, 5000);
});

bot.on('messagestr', handleServerMessage);

bot.on('kicked', reason => {
    send('kicked', { reason });
});

bot.on('error', error => {
    send('error', { message: error.message });
});

bot.once('end', reason => {
    if (heartbeatInterval) {
        clearInterval(heartbeatInterval);
    }
    clearPendingCommand();
    stopMovement();

    send('disconnected', {
        reason: reason ? String(reason) : null
    });

    process.stdout.write('', () => process.exit(0));
});
// Receive commands from Python through stdin.
const input = readline.createInterface({
    input: process.stdin,
    terminal: false
});

input.on('line', line => {
    try {
        const command = JSON.parse(line);

        if (command.command === 'disconnect') {
            bot.quit('Orchestrator requested disconnect');
        } else if (command.command === 'priority_chat' && typeof command.text === 'string') {
            const text = command.text.trim();
            if (!text || text.length > 256 || !text.startsWith('/')) throw new Error('Priority chat accepts a slash command up to 256 characters.');
            clearPendingCommand();
            lastRequeueBlocked = false;
            pendingCommand = { text, retries: 0 };
            bot.chat(text);
            emitCommandResult('priority_sent', { command: text });
            acknowledgementTimeout = setTimeout(() => {
                if (pendingCommand === null) return;
                const uncertain = pendingCommand.text;
                clearPendingCommand();
                emitCommandResult('uncertain', { command: uncertain });
            }, 5000);
        } else if (command.command === 'chat' && typeof command.text === 'string') {
            const text = command.text.trim();
            if (!text || text.length > 256) throw new Error('Chat text must be between 1 and 256 characters.');
            if (text.startsWith('/')) {
                if (pendingCommand) {
                    emitCommandResult('busy', { command: text });
                    return;
                }
                pendingCommand = { text, retries: 0 };
                if (/^\/play\b/i.test(text)) lastRequeueBlocked = false;
                bot.chat(text);
                acknowledgementTimeout = setTimeout(() => {
                    if (pendingCommand === null) return;
                    const uncertain = pendingCommand.text;
                    clearPendingCommand();
                    emitCommandResult('uncertain', { command: uncertain });
                }, 5000);
            } else {
                bot.chat(text);
            }
        } else if (command.command === 'move') {
            const allowed = new Set(['forward', 'back', 'left', 'right', 'jump']);
            const keys = Array.isArray(command.keys) ? command.keys : [];
            const duration = Number(command.durationMs || 500);
            if (!keys.length || keys.some(key => !allowed.has(key))) throw new Error('Movement accepts forward, back, left, right, and jump keys only.');
            if (!Number.isFinite(duration) || duration < 50 || duration > 5000) throw new Error('Movement duration must be between 50 and 5000 ms.');
            stopMovement();
            for (const key of keys) bot.setControlState(key, true);
            movementReleaseTimeout = setTimeout(() => {
                for (const key of keys) bot.setControlState(key, false);
                movementReleaseTimeout = null;
            }, duration);
        } else if (command.command === 'stop_movement') {
            inPregameLobby = false;
            stopMovement();
        }
    } catch (error) {
        send('error', {
            message: `Invalid command: ${error.message}`
        });
    }
});
