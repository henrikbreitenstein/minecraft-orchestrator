const test = require('node:test');
const assert = require('node:assert/strict');
const { spawn } = require('child_process');
const path = require('path');

const botScript = path.resolve(__dirname, '..', 'bot.js');
const fakeModule = path.resolve(__dirname, 'fake_mineflayer.js');

function startBot(scenario, extraEnv = {}) {
    const child = spawn(process.execPath, ['-r', fakeModule, botScript], {
        env: {
            ...process.env,
            MC_USERNAME: 'test-account-placeholder',
            MC_EXPECTED_BOT_COUNT: '16',
            MC_ANTISPAM_WINDOW_MS: '10',
            MC_KEYBOARD_MOVE_MIN_MS: '50',
            MC_KEYBOARD_MOVE_MAX_MS: '50',
            MC_KEYBOARD_MOVE_DURATION_MS: '50',
            FAKE_SCENARIO: scenario,
            ...extraEnv,
        },
        stdio: ['pipe', 'pipe', 'pipe'],
    });
    const events = [];
    const waiters = [];
    let buffer = '';
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => {
        buffer += chunk;
        const lines = buffer.split('\n');
        buffer = lines.pop();
        for (const line of lines) {
            if (!line.trim()) continue;
            const event = JSON.parse(line);
            events.push(event);
            for (let index = waiters.length - 1; index >= 0; index--) {
                if (waiters[index].predicate(event)) {
                    const [waiter] = waiters.splice(index, 1);
                    clearTimeout(waiter.timer);
                    waiter.resolve(event);
                }
            }
        }
    });
    child.stderr.resume();
    return {
        child,
        events,
        send(value) { child.stdin.write(JSON.stringify(value) + '\n'); },
        waitFor(predicate, timeout = 3000) {
            const found = events.find(predicate);
            if (found) return Promise.resolve(found);
            return new Promise((resolve, reject) => {
                const waiter = { predicate, resolve, reject };
                waiter.timer = setTimeout(() => {
                    waiters.splice(waiters.indexOf(waiter), 1);
                    reject(new Error('Timed out waiting for bot event'));
                }, timeout);
                waiters.push(waiter);
            });
        },
    };
}

async function stopBot(bot) {
    if (bot.child.exitCode !== null) return;
    bot.send({ command: 'disconnect' });
    await new Promise(resolve => bot.child.once('exit', resolve));
}

test('false-positive anti-spam response schedules retry, accepts command and keyboard-moves in pre-game', async () => {
    const bot = startBot('retry');
    try {
        await bot.waitFor(event => event.type === 'spawn');
        bot.send({ command: 'chat', text: '/play mode_a' });
        await bot.waitFor(event => event.type === 'command_result' && event.status === 'accepted');
        await bot.waitFor(event => event.type === 'fake_control' && event.state === true);
        assert.ok(bot.events.some(event => event.type === 'command_result' && event.status === 'retry_scheduled'));
        assert.ok(bot.events.some(event => event.type === 'fake_chat' && event.chatCalls === 2));
        assert.ok(bot.events.filter(event => event.type === 'fake_control').every(event => ['forward', 'back', 'left', 'right', 'jump'].includes(event.key)));
    } finally {
        await stopBot(bot);
    }
});

test('requeue still blocked at an undersized countdown disconnects the affected bot', async () => {
    const bot = startBot('partial-countdown', { MC_ANTISPAM_MAX_RETRIES: '0' });
    try {
        await bot.waitFor(event => event.type === 'spawn');
        bot.send({ command: 'chat', text: '/play mode_a' });
        const partial = await bot.waitFor(event => event.type === 'partial_countdown_disconnect');
        assert.equal(partial.players, 8);
        assert.equal(partial.expectedBots, 16);
        await bot.waitFor(event => event.type === 'disconnected');
    } finally {
        await stopBot(bot);
    }
});
