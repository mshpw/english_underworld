'use strict';
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

// Tokenize JSONC while retaining offsets, so comments and unrelated settings survive.
function tokens(text) {
    const result = [];
    for (let i = 0; i < text.length;) {
        if (/\s/.test(text[i])) { i++; continue; }
        if (text.startsWith('//', i)) { const end = text.indexOf('\n', i); i = end < 0 ? text.length : end; continue; }
        if (text.startsWith('/*', i)) {
            const end = text.indexOf('*/', i + 2);
            if (end < 0) throw new Error('Unterminated settings comment');
            i = end + 2; continue;
        }
        const start = i;
        if (text[i] === '"') {
            i++;
            while (i < text.length) {
                if (text[i] === '\\') { i += 2; continue; }
                if (text[i++] === '"') break;
            }
        } else if ('{}[],:'.includes(text[i])) i++;
        else while (i < text.length && !/[\s{}\[\],:]/.test(text[i]) && !text.startsWith('//', i) && !text.startsWith('/*', i)) i++;
        result.push({ start, end: i, value: text.slice(start, i) });
    }
    return result;
}

function configureEditor(project) {
    const file = path.join(project, '.vscode', 'settings.json');
    const original = fs.existsSync(file) ? fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '') : '{}\n';
    const list = tokens(original);
    const normalized = list.filter((token, i) => token.value !== ',' || !['}', ']'].includes(list[i + 1]?.value)).map(token => token.value).join(' ');
    const settings = JSON.parse(normalized);
    if (!settings || Array.isArray(settings) || typeof settings !== 'object') throw new Error('VS Code settings must be an object');
    const key = 'claudeCode.disableLoginPrompt';
    let updated;
    if (Object.hasOwn(settings, key)) {
        let depth = 0;
        for (let i = 0; i < list.length; i++) {
            const token = list[i];
            if (depth === 1 && token.value === JSON.stringify(key) && list[i + 1]?.value === ':') {
                const value = list[i + 2];
                if (!['true', 'false'].includes(value?.value)) throw new Error('Disable Login Prompt must be boolean');
                if (updated !== undefined) throw new Error('Duplicate VS Code settings key');
                updated = original.slice(0, value.start) + 'true' + original.slice(value.end);
            }
            if (['{', '['].includes(token.value)) depth++;
            if (['}', ']'].includes(token.value)) depth--;
        }
        if (updated === undefined) throw new Error('Ambiguous VS Code settings key');
    } else {
        const end = list.at(-1);
        if (end?.value !== '}') throw new Error('Invalid VS Code settings');
        const previous = list.at(-2)?.value;
        const comma = previous !== '{' && previous !== ',' ? ',' : '';
        updated = original.slice(0, end.start) + comma + '\n  "' + key + '": true\n' + original.slice(end.start);
    }
    // Confirm the edited document before replacing it. Never put credentials in VS Code settings.
    const edited = tokens(updated);
    JSON.parse(edited.filter((token, i) => token.value !== ',' || !['}', ']'].includes(edited[i + 1]?.value)).map(token => token.value).join(' '));
    fs.mkdirSync(path.dirname(file), { recursive: true });
    const temporary = `${file}.${process.pid}.tmp`;
    try { fs.writeFileSync(temporary, updated, 'utf8'); fs.renameSync(temporary, file); }
    finally { if (fs.existsSync(temporary)) fs.unlinkSync(temporary); }
}

function removeInstallerFiles(project) {
    if (fs.realpathSync(project) !== fs.realpathSync(__dirname)) return;
    const manifest = path.join(__dirname, 'ansarium-installer-manifest.json');
    if (!fs.lstatSync(manifest, { throwIfNoEntry: false })?.isFile()) return;

    const checksums = JSON.parse(fs.readFileSync(manifest, 'utf8'));
    if (!checksums || typeof checksums !== 'object' || Array.isArray(checksums)) throw new Error('Invalid installer manifest');
    const platformFiles = Object.hasOwn(checksums, 'setup.ps1')
        ? ['setup.ps1', 'claude-ansar-local.bat']
        : ['setup.sh', 'claude-ansar-local.command'];
    const names = ['ansarium-access-token.txt', 'README.txt', 'ai-gateway-statusline.cjs', ...platformFiles, 'configure-editor.cjs'];
    if (Object.keys(checksums).length !== names.length || names.some(name => !/^[a-f0-9]{64}$/.test(checksums[name]))) {
        throw new Error('Invalid installer manifest');
    }

    for (const name of names) {
        const file = path.join(__dirname, name);
        if (!fs.lstatSync(file, { throwIfNoEntry: false })?.isFile()) continue;
        const checksum = createHash('sha256').update(fs.readFileSync(file)).digest('hex');
        if (checksum === checksums[name]) fs.unlinkSync(file);
    }
    fs.unlinkSync(manifest);
}

module.exports = { configureEditor };
if (require.main === module) {
    const project = process.argv[2] || process.cwd();
    try { configureEditor(project); }
    catch { console.error('Не удалось обновить .vscode/settings.json. Проверьте синтаксис файла; существующие настройки сохранены.'); process.exit(1); }
    if (process.argv[3] === '--finish-install') {
        try { removeInstallerFiles(project); }
        catch { console.warn('Не удалось удалить часть файлов установщика. Настройки Claude Code сохранены.'); }
    }
}
