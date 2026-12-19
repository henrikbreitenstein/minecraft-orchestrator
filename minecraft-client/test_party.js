
const mineflayer = require('mineflayer');
const path = require('path');
const fs = require('fs');
const YAML = require('yaml');

const PROJECT_ROOT = path.resolve(__dirname, '..');
const CONFIG_PATH = path.join(PROJECT_ROOT, 'config', 'accounts.yaml');

const HOST = '127.0.0.1';
const PORT = 25565;
const VERSION = '1.8.8';

function loadAccounts() {
    if (!fs.existsSync(CONFIG_PATH)) {
        throw new Error(`Account configuration not found: ${CONFIG_PATH}`);
    }

    const config = YAML.parse(
        fs.readFileSync(CONFIG_PATH, 'utf8')
    );

    if (!config?.accounts) {
        throw new Error('Missing "accounts" section in accounts.yaml.');
    }

    return config.accounts;
}

function createBot(clientId, email) {
    const authDir = path.resolve(__dirname, 'auth', clientId);

    console.log(`[${clientId}] Connecting...`);
    console.log(`[${clientId}] Authentication directory: ${authDir}`);

    return mineflayer.createBot({
        host: HOST,
        port: PORT,
        username: email,
        auth: 'microsoft',
        version: VERSION,
        profilesFolder: authDir,
        logger: console,
    });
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
            console.log(`[${clientId}] Spawned successfully.`);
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

async function main() {
    let bot1;
    let bot2;

    try {
        const accounts = loadAccounts();

        if (!accounts.bot_01 || !accounts.bot_02) {
            throw new Error('accounts.yaml must define bot_01 and bot_02.');
        }

        bot1 = createBot('bot_01', accounts.bot_01);
        bot2 = createBot('bot_02', accounts.bot_02);

        for (const [bot, id] of [[bot1, 'bot_01'], [bot2, 'bot_02']]) {
            bot.on('messagestr', message => {
                console.log(`[${id}] ${message}`);
            });

            bot.on('kicked', reason => {
                console.error(`[${id}] Kicked:`, reason);
            });
        }

        await Promise.all([
            waitForSpawn(bot1, 'bot_01'),
            waitForSpawn(bot2, 'bot_02'),
        ]);

        console.log('\nBoth bots are online.');

        await sleep(1500);

        console.log(`\n${bot1.username} invites ${bot2.username}`);
        bot1.chat(`/p ${bot2.username}`);

        await sleep(1500);

        console.log(`\n${bot2.username} accepts the invitation`);
        bot2.chat(`/p accept ${bot1.username}`);

        await sleep(5000);

        console.log('\nParty test commands completed.');
    } catch (error) {
        console.error('\nParty test failed:', error);
    } finally {
        if (bot1) bot1.quit();
        if (bot2) bot2.quit();
    }
}

main();
