

const mineflayer = require('mineflayer');
const path = require('path');
const fs = require('fs');
const YAML = require('yaml');

const PROJECT_ROOT = path.resolve(__dirname, '..');
const CONFIG_PATH = path.join(PROJECT_ROOT, 'config', 'accounts.yaml');

const HOST = '127.0.0.1';
const PORT = 25565;
const VERSION = '1.8.8';

const bots = {};

function loadAccounts() {
    if (!fs.existsSync(CONFIG_PATH)) {
        throw new Error(`Account configuration not found: ${CONFIG_PATH}`);
    }

    const config = YAML.parse(
        fs.readFileSync(CONFIG_PATH, 'utf8')
    );

    return config.accounts || {};
}

function createBot(clientId, email) {
    const authDir = path.resolve(__dirname, 'auth', clientId);

    console.log(`[${clientId}] Connecting...`);

    const bot = mineflayer.createBot({
        host: HOST,
        port: PORT,
        username: email,
        auth: 'microsoft',
        version: VERSION,
        profilesFolder: authDir,
        logger: console,
    });

    bot.on('messagestr', message => {
        console.log(`[${clientId}] SERVER: ${message}`);
    });

    bot.on('kicked', reason => {
        console.error(`[${clientId}] Kicked:`, reason);
    });

    bot.on('error', error => {
        console.error(`[${clientId}] Error:`, error.message);
    });

    bot.on('end', () => {
        console.log(`[${clientId}] Disconnected.`);
    });

    return bot;
}

function waitForSpawn(bot, clientId) {
    return new Promise((resolve, reject) => {
        const timeout = setTimeout(() => {
            cleanup();
            reject(new Error(`${clientId} timed out waiting for spawn.`));
        }, 180000);

        function cleanup() {
            clearTimeout(timeout);
            bot.removeListener('spawn', onSpawn);
            bot.removeListener('error', onError);
            bot.removeListener('end', onEnd);
        }

        function onSpawn() {
            cleanup();
            console.log(`[${clientId}] Online.`);
            resolve();
        }

        function onError(error) {
            cleanup();
            reject(error);
        }

        function onEnd() {
            cleanup();
            reject(new Error(`${clientId} disconnected before spawning.`));
        }

        bot.once('spawn', onSpawn);
        bot.once('error', onError);
        bot.once('end', onEnd);
    });
}

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

async function runTest(name, action) {
    console.log(`\n========== ${name} ==========`);
    action();
    await sleep(2500);
}

async function main() {
    try {
        const accounts = loadAccounts();

        for (const id of ['bot_01', 'bot_02', 'bot_03']) {
            if (!accounts[id]) {
                throw new Error(`Missing account configuration for ${id}.`);
            }
        }

        bots.bot_01 = createBot('bot_01', accounts.bot_01);
        bots.bot_02 = createBot('bot_02', accounts.bot_02);
        bots.bot_03 = createBot('bot_03', accounts.bot_03);

        await Promise.all(
            Object.entries(bots).map(([id, bot]) =>
                waitForSpawn(bot, id)
            )
        );

        console.log('\nAll three bots are online.');

        await sleep(2000);

        await runTest(
            'TEST 1: Bot 1 invites Bot 2',
            () => bots.bot_01.chat('/p ' + bots.bot_02.username)
        );

        await runTest(
            'TEST 2: Bot 2 accepts Bot 1 invitation',
            () => bots.bot_02.chat('/p accept ' + bots.bot_01.username)
        );

        await runTest(
            'TEST 3: Bot 2 attempts to invite Bot 3',
            () => bots.bot_02.chat('/p ' + bots.bot_03.username)
        );

        await runTest(
            'TEST 4: Bot 2 attempts to accept the invitation again',
            () => bots.bot_02.chat('/p accept ' + bots.bot_01.username)
        );

        await runTest(
            'TEST 5: Bot 3 attempts to accept a nonexistent invitation',
            () => bots.bot_03.chat('/p accept ' + bots.bot_01.username)
        );

        console.log('\n========== TEST SEQUENCE COMPLETED ==========');
        console.log('Review the server responses above.');

    } catch (error) {
        console.error('\nParty management test failed:', error);
    } finally {
        await sleep(3000);

        for (const bot of Object.values(bots)) {
            if (bot) bot.quit();
        }
    }
}

main();
