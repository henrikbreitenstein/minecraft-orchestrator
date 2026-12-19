
const mineflayer = require('mineflayer');
const fs = require('fs');
const path = require('path');
const yaml = require('yaml');

const configPath = path.resolve(__dirname, '../config/accounts.yaml');
const outputPath = path.resolve(__dirname, 'bot_usernames.json');

const accounts = yaml.parse(
    fs.readFileSync(configPath, 'utf8')
).accounts;

const HOST = '127.0.0.1';
const PORT = 25565;
const VERSION = '1.8.8';

const MAX_ATTEMPTS = 3;
const INITIAL_RETRY_DELAY = 30_000;
const BETWEEN_BOTS_DELAY = 15_000;
const CONNECTION_TIMEOUT = 60_000;

// Preserve existing results.
let results = {};

if (fs.existsSync(outputPath)) {
    results = JSON.parse(fs.readFileSync(outputPath, 'utf8'));
}

function saveResults() {
    fs.writeFileSync(
        outputPath,
        JSON.stringify(results, null, 4),
        'utf8'
    );
}

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

function connectBot(clientId) {
    return new Promise((resolve, reject) => {
        let settled = false;
        let bot;

        const timeout = setTimeout(() => {
            finish(new Error('Connection timed out'));
        }, CONNECTION_TIMEOUT);

        function finish(error, username) {
            if (settled) return;
            settled = true;

            clearTimeout(timeout);

            if (bot) {
                bot.removeAllListeners();
                bot.quit();
            }

            if (error) reject(error);
            else resolve(username);
        }

        try {
            bot = mineflayer.createBot({
                host: HOST,
                port: PORT,
                username: accounts[clientId],
                auth: 'microsoft',
                version: VERSION,
                profilesFolder: path.resolve(
                    __dirname,
                    'auth',
                    clientId
                )
            });

            bot.once('login', () => {
                finish(null, bot.username);
            });

            bot.once('error', error => {
                finish(error);
            });

            bot.once('end', () => {
                finish(new Error('Disconnected before login'));
            });

        } catch (error) {
            finish(error);
        }
    });
}

async function main() {
    saveResults();

    const clientIds = Object.keys(accounts);

    console.log('\n=== BOT USERNAME LOOKUP ===\n');

    for (const clientId of clientIds) {
        if (results[clientId]) {
            console.log(
                `[SKIP] ${clientId}: ${results[clientId]}`
            );
            continue;
        }

        if (!accounts[clientId]) {
            console.log(`[SKIP] ${clientId}: Missing account`);
            continue;
        }

        let success = false;

        for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
            console.log(
                `\n[CONNECT] ${clientId} - attempt ${attempt}/${MAX_ATTEMPTS}`
            );

            try {
                const username = await connectBot(clientId);

                results[clientId] = username;
                saveResults();

                console.log(`[SUCCESS] ${clientId} -> ${username}`);
                success = true;
                break;

            } catch (error) {
                console.log(
                    `[FAILED] ${clientId}: ${error.message}`
                );

                if (attempt < MAX_ATTEMPTS) {
                    const delay = INITIAL_RETRY_DELAY * attempt;

                    console.log(
                        `Waiting ${delay / 1000} seconds before retry...`
                    );

                    await sleep(delay);
                }
            }
        }

        if (!success) {
            console.log(`[GIVE UP] ${clientId}`);
        }

        await sleep(BETWEEN_BOTS_DELAY);
    }

    saveResults();

    console.log('\n=== FINAL USERNAME MAPPING ===\n');

    for (const clientId of clientIds) {
        console.log(
            `${clientId.padEnd(10)} -> ${results[clientId] || 'UNKNOWN'}`
        );
    }

    console.log(`\nSaved to: ${outputPath}`);
}

main().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
