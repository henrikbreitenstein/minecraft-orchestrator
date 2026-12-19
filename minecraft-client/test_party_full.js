

const mineflayer = require('mineflayer');
const fs = require('fs');
const path = require('path');
const yaml = require('yaml');

const configPath = path.resolve(__dirname, '../config/accounts.yaml');
const config = yaml.parse(fs.readFileSync(configPath, 'utf8'));
const accounts = config.accounts;

const HOST = '127.0.0.1';
const PORT = 25565;
const VERSION = '1.8.8';

const usernamesPath = path.resolve(__dirname, 'bot_usernames.json');
const CLIENTS = JSON.parse(fs.readFileSync(usernamesPath, 'utf8'));
const CLIENT_IDS = ["bot_01", "bot_02", "bot_03"]
const bots = {};
const messageLog = [];

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

function createBot(clientId) {
    return new Promise((resolve, reject) => {
        const username = accounts[clientId];

        if (!username) {
            reject(new Error(`Missing account for ${clientId}`));
            return;
        }

        const bot = mineflayer.createBot({
            host: HOST,
            port: PORT,
            username,
            auth: 'microsoft',
            version: VERSION,
            profilesFolder: path.resolve(__dirname, 'auth', clientId)
        });

        bots[clientId] = bot;

        bot.once('login', () => {
            console.log(`[CONNECTED] ${clientId}`);
            resolve(bot);
        });

        bot.on('messagestr', message => {
            const entry = {
                client: clientId,
                message,
                time: new Date().toLocaleTimeString()
            };

            messageLog.push(entry);
            console.log(`[CHAT] ${clientId}: ${message}`);
        });

        bot.on('kicked', reason => {
            console.error(`[KICKED] ${clientId}:`, reason);
        });

        bot.on('error', error => {
            console.error(`[ERROR] ${clientId}:`, error.message);
        });

        bot.once('end', () => {
            console.log(`[DISCONNECTED] ${clientId}`);
        });

        setTimeout(() => {
            if (!bot.player) {
                reject(new Error(`Connection timeout: ${clientId}`));
            }
        }, 60000);
    });
}

function sendCommand(clientId, command) {
    console.log(`[COMMAND] ${clientId}: /${command}`);
    bots[clientId].chat(`/${command}`);
}

function hasMessage(clientId, fragment) {
    return messageLog.some(entry =>
        entry.client === clientId &&
        entry.message.toLowerCase().includes(fragment.toLowerCase())
    );
}

function check(condition, description) {
    const result = condition ? 'PASS' : 'FAIL';
    console.log(`[${result}] ${description}`);
    return condition;
}

async function runTest() {
    let failures = 0;

    try {
        console.log('\n=== CONNECTING CLIENTS ===');

        for (const id of CLIENT_IDS) {
            await createBot(id);
            await sleep(1000);
        }

        await sleep(2000);

        console.log('\n=== TEST 1: INVITATION ===');

        sendCommand('bot_01', `p ${CLIENTS.bot_02}`);
        await sleep(1500);

        const invitationSent = messageLog.some(
            entry => entry.client === `${CLIENTS.bot_02}`
                && entry.message.includes('invited you')
        );

        if (!check(invitationSent, 'Bot 01 invites Bot 02')) failures++;

        console.log('\n=== TEST 2: ACCEPT INVITATION ===');

        sendCommand('bot_02', `p accept ${CLIENTS.bot_01}`);
        await sleep(1500);

        const joined = messageLog.some(
            entry => entry.message.includes('joined the party')
        );

        if (!check(joined, 'Bot 02 joins the party')) failures++;

        console.log('\n=== TEST 3: PARTY INFORMATION ===');

        sendCommand('bot_01', 'p info');
        await sleep(1000);

        const partyInfo = messageLog.some(
            entry => entry.client === `${CLIENTS.bot_01}`
                && entry.message.includes('Members (2)')
        );

        if (!check(partyInfo, 'Party contains two members')) failures++;

        console.log('\n=== TEST 4: NON-LEADER INVITE ===');

        sendCommand('bot_02', `p ${CLIENTS.bot_03}`);
        await sleep(1000);

        const rejectedInvite = messageLog.some(
            entry => entry.client === `${CLIENTS.bot_02}`
                && entry.message.includes('cannot invite')
        );

        if (!check(rejectedInvite, 'Non-leader cannot invite')) failures++;

        console.log('\n=== TEST 5: KICK MEMBER ===');

        sendCommand('bot_01', `p kick ${CLIENTS.bot_02}`);
        await sleep(1000);

        const kicked = messageLog.some(
            entry => entry.client === `${CLIENTS.bot_02}`
                && entry.message.includes('removed from the party')
        );

        if (!check(kicked, 'Leader kicks Bot 02')) failures++;

        console.log('\n=== TEST 6: LEAVE PARTY ===');

        // Bot 01 is currently alone in its party.
        sendCommand('bot_01', 'p leave');
        await sleep(1000);

        const left = messageLog.some(
            entry => entry.client === `${CLIENTS.bot_01}`
                && entry.message.includes('left the party')
        );

        if (!check(left, 'Bot 01 leaves its party')) failures++;

        console.log('\n=== TEST 7: DISBAND PARTY ===');

        // Create a new party and invite Bot 02.
        sendCommand('bot_01', `p ${CLIENTS.bot_02}`);
        await sleep(1000);
        sendCommand('bot_02', `p accept ${CLIENTS.bot_01}`);
        await sleep(1000);
        sendCommand('bot_01', 'p disband');
        await sleep(1000);

        const disbanded = messageLog.some(
            entry => entry.message.includes('party has been disbanded')
        );

        if (!check(disbanded, 'Party is disbanded')) failures++;

        console.log('\n=== TEST RESULTS ===');
        console.log(`Passed: ${7 - failures}/7`);
        console.log(`Failed: ${failures}/7`);

    } catch (error) {
        console.error('\n[TEST ERROR]', error);
        failures++;
    } finally {
        console.log('\n=== DISCONNECTING CLIENTS ===');

        for (const bot of Object.values(bots)) {
            if (bot) bot.quit();
        }

        await sleep(1000);
    }

    process.exitCode = failures > 0 ? 1 : 0;
}

runTest();
