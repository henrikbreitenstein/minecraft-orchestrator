const Module = require('module');
const { EventEmitter } = require('events');
const originalLoad = Module._load;

Module._load = function (request, parent, isMain) {
    if (request !== 'mineflayer') return originalLoad.call(this, request, parent, isMain);

    return {
        createBot() {
            const bot = new EventEmitter();
            bot.username = 'LocalTestBot';
            bot.player = {};
            bot.entity = {};
            let chatCalls = 0;
            bot.setControlState = (key, state) => {
                process.stdout.write(JSON.stringify({ type: 'fake_control', key, state }) + '\n');
            };
            bot.chat = text => {
                chatCalls++;
                process.stdout.write(JSON.stringify({ type: 'fake_chat', text, chatCalls }) + '\n');
                const scenario = process.env.FAKE_SCENARIO;
                if (scenario === 'retry' && chatCalls === 1) {
                    setTimeout(() => bot.emit('messagestr', 'Please slow down your commands.'), 5);
                } else if (scenario === 'retry' && chatCalls === 2) {
                    setTimeout(() => {
                        bot.emit('messagestr', 'Your party joined mode_a matchmaking lobby (4/16).');
                        bot.emit('messagestr', 'Joined pre-game lobby 1.');
                    }, 5);
                } else if (scenario === 'partial-countdown') {
                    setTimeout(() => bot.emit('messagestr', 'Please slow down your commands.'), 5);
                    setTimeout(() => bot.emit('messagestr', 'Game starts in 10... (8/16)'), 20);
                }
            };
            bot.quit = reason => {
                if (bot.ended) return;
                bot.ended = true;
                bot.emit('end', reason || 'test disconnect');
            };
            process.nextTick(() => {
                bot.emit('login');
                bot.emit('spawn');
            });
            return bot;
        },
    };
};
