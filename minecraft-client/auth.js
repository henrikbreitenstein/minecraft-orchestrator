const { Authflow, Titles } = require('prismarine-auth');

function send(type, data = {}) {
    process.stdout.write(JSON.stringify({ type, ...data }) + '\n');
}

async function main() {
    const username = process.env.MC_USERNAME;
    const authDir = process.env.MC_AUTH_DIR;
    const action = process.env.MC_AUTH_ACTION || 'login';

    if (!username || !authDir) {
        throw new Error('Authentication account or cache directory is not configured.');
    }
    if (!['login', 'check'].includes(action)) {
        throw new Error('Unknown authentication action.');
    }

    const flow = new Authflow(
        username,
        authDir,
        {
            authTitle: Titles.MinecraftNintendoSwitch,
            deviceType: 'Nintendo',
            flow: 'live',
        },
        code => send('device_code', {
            message: code.message,
            verificationUri: code.verification_uri,
            userCode: code.user_code,
        }),
    );

    if (action === 'check' && !(await flow.msa.verifyTokens())) {
        send('not_authenticated');
        process.exitCode = 2;
        return;
    }

    const result = await flow.getMinecraftJavaToken({
        fetchProfile: true,
        fetchCertificates: false,
    });
    if (!result.profile || result.profile.error) {
        throw new Error('The account did not return a Minecraft Java profile.');
    }
    send('authenticated', { username: result.profile.name });
}

main().catch(error => {
    send('error', { message: error.message || String(error) });
    process.exitCode = 1;
});
