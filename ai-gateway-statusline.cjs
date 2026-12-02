#!/usr/bin/env node
/*
 * statusLine для Claude Code: показывает остаток бюджета шлюза ai-gateway.
 * Claude Code запускает этот скрипт и передаёт JSON-контекст на stdin (нам он не нужен).
 * Берём ANTHROPIC_BASE_URL из окружения, вынимаем токен из пути /s/<token>, дёргаем <base>/usage.
 * Тихо выходим (пустая строка), если работаем не через шлюз или ответ не пришёл — statusline не мешает.
 */
'use strict';
const http = require('http');
const https = require('https');

// Считываем stdin (обязательно дренируем, иначе процесс может подвиснуть), но не используем.
let _in = '';
process.stdin.on('data', (c) => (_in += c));
process.stdin.on('end', main);
process.stdin.on('error', main);

function main() {
    const base = String(process.env.ANTHROPIC_BASE_URL || '').replace(/\/+$/, '');
    if (!base || !/\/s\/[^/]+/.test(base)) process.exit(0); // не через шлюз — молчим
    const url = base + '/usage';
    const lib = url.startsWith('https') ? https : http;
    const req = lib.get(url, { timeout: 1200 }, (res) => {
        let body = '';
        res.on('data', (d) => (body += d));
        res.on('end', () => {
            try {
                process.stdout.write(render(JSON.parse(body)));
            } catch (_e) {
                /* ответ не JSON — молчим */
            }
            process.exit(0);
        });
    });
    req.on('timeout', () => {
        req.destroy();
        process.exit(0);
    });
    req.on('error', () => process.exit(0));
}

function fmt(n) {
    if (n >= 100) return String(Math.round(n));
    if (n >= 1) return n.toFixed(2);
    return String(Number(n.toFixed(6)));
}

function render(u) {
    const dim = '\x1b[2m';
    const reset = '\x1b[0m';
    if (u.status && u.status !== 'active') return `${dim}ansar: ключ заблокирован${reset}`;
    const limits = [
        limitPart(u.shortBudgetCredits, u.shortRemaining, u.shortUsedPct, u.shortWindowSeconds),
        limitPart(u.budgetCredits, u.remaining, u.usedPct, u.windowSeconds),
    ].filter(Boolean);
    return limits.length ? `ansar: ${limits.join(`${dim} · ${reset}`)}` : `${dim}ansar: без лимита${reset}`;
}

function limitPart(budget, remaining, usedPct, seconds) {
    if (!budget || budget <= 0) return '';
    const reset = '\x1b[0m';
    const dim = '\x1b[2m';
    const pct = Math.round(usedPct || 0);
    const color = pct >= 90 ? '\x1b[31m' : pct >= 70 ? '\x1b[33m' : '\x1b[32m';
    const window = seconds % 86400 === 0 ? `${seconds / 86400}д` : `${seconds / 3600}ч`;
    return `${color}${fmt(remaining != null ? remaining : 0)}${reset}${dim}/${fmt(budget)} кр за ${window}${reset}`;
}
