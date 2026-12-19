#!/usr/bin/env node
'use strict';

const config = require('./lib/config');
const { CliUsageError, LoginRequiredError, BrowserLaunchError } = require('./lib/errors');
const { renderResult } = require('./lib/display');
const { formatDate } = require('./lib/util');
const { parseArgs, HELP } = require('./args');
const runner = require('./lib/runner');

const VERSION = config.version;

/**
 * 提示里展示的命令前缀：
 *   在技能目录内直接 node 运行 → node scripts/ai-model-balance.js
 *   其它情况（其它目录、经 npm link 运行）→ 指向技能目录内绝对路径的 node 命令，任何情况下都可直接执行
 */
function cliPrefix() {
  try {
    const path = require('path');
    const fs = require('fs');
    const self = require.resolve('./ai-model-balance.js');
    const rel = path.relative(process.cwd(), self);
    if (rel && !rel.startsWith('..') && !path.isAbsolute(rel)) return `node ${rel.split(path.sep).join('/')}`;
    const real = fs.realpathSync.native ? fs.realpathSync.native(self) : fs.realpathSync(self);
    // 展示与过程无关的统一路径（正斜杠），避免同一提示因调用方式不同而出现两种写法
    return `node "${real.split(path.sep).join('/')}"`;
  } catch (e) { /* ignore */ }
  return 'ai-model-balance';
}

function useColor(opts) {
  if (opts.color !== null) return opts.color;
  if (process.env.NO_COLOR) return false;
  return !!process.stdout.isTTY;
}

function nowText() {
  return formatDate(new Date());
}

async function cmdBalance(opts) {
  const entries = opts.providers.map((id) => runner.PROVIDERS.find((p) => p.id === id));
  const results = [];
  const errors = [];

  // 只启动一次浏览器，多个平台复用同一个浏览器上下文（各平台一个标签页，用完即关）
  await runner.withBrowser({ headless: true, browser: opts.browser }, async (context) => {
    for (const entry of entries) {
      try {
        const period = opts.period || config.defaultPeriod;
        const result = await runner.queryProvider(context, entry, {
          period,
          timeoutMs: opts.timeoutSec * 1000,
          browser: opts.browser,
        });
        result._meta = { time: nowText() };
        results.push(result);
        if (!opts.json) {
          if (results.length > 1) process.stdout.write('\n');
          process.stdout.write(renderResult(result, { color: useColor(opts), time: result._meta.time }).join('\n') + '\n');
        }
      } catch (err) {
        errors.push({ entry, err });
        if (!opts.json) {
          if (results.length > 0 || errors.length > 1) process.stdout.write('\n');
          process.stdout.write(formatError(entry, err) + '\n');
        }
      }
    }
  });

  if (opts.json) {
    const out = {
      generatedAt: new Date().toISOString(),
      results: results.map((r) => {
        const { _meta, ...rest } = r;
        return rest;
      }),
      errors: errors.map(({ entry, err }) => ({
        provider: entry.id,
        code: err.code || 'ERROR',
        message: err.message,
        hint: err.hint || '',
        ...(err instanceof LoginRequiredError ? { loginCommand: `${cliPrefix()} login ${entry.id}` } : {}),
      })),
    };
    process.stdout.write(JSON.stringify(out, null, 2) + '\n');
  }
  return errors.length === 0 ? 0 : (results.length > 0 ? 2 : 1);
}

function formatError(entry, err) {
  const lines = [];
  lines.push(`✗ ${entry.label} 查询失败：${err.message}`);
  if (err instanceof LoginRequiredError) {
    lines.push(`  → 请先登录：${cliPrefix()} login ${entry.id}`);
    if (entry.module.provider.loginHint) lines.push(`  → ${entry.module.provider.loginHint}`);
  } else if (err.code === 'LOGIN_REQUIRED') {
    lines.push(`  → 请先登录：${cliPrefix()} login ${entry.id}`);
  } else if (err.hint) {
    lines.push(`  → ${err.hint}`);
  }
  return lines.join('\n');
}

async function cmdLogin(opts) {
  const entries = opts.providers.map((id) => runner.PROVIDERS.find((p) => p.id === id));
  const multi = entries.length > 1;
  const timeoutSec = opts.loginTimeoutSec || 300;

  // 多个平台共用同一个浏览器实例/窗口：每个平台一个标签页，登录完成后关掉该标签页，再切到下一个平台
  if (multi) {
    process.stdout.write(`即将打开一个浏览器窗口，依次登录 ${entries.length} 个平台（同一窗口内切换标签页，每个平台最多等待 ${timeoutSec} 秒）：\n`);
    entries.forEach((e, i) => process.stdout.write(`  ${i + 1}. ${e.label}  ${e.module.provider.loginUrl}\n`));
    process.stdout.write('请按终端提示在窗口内完成登录；全部完成后窗口会自动关闭。\n\n');
  } else {
    process.stdout.write(`即将打开浏览器窗口，请登录 ${entries[0].label}（${entries[0].module.provider.loginUrl}）\n`);
    process.stdout.write(entries[0].module.provider.loginHint + '\n');
    process.stdout.write(`登录窗口最多等待 ${timeoutSec} 秒；完成后会自动关闭。\n\n`);
  }

  let failed = 0;
  let headlessUnavailable = false;
  try {
    await runner.withBrowser({ headless: false, browser: opts.browser }, async (context, info) => {
      if (info && info.headless) {
        // 没有图形界面可用时无法完成交互式登录
        headlessUnavailable = true;
        return;
      }
      for (let i = 0; i < entries.length; i++) {
        const entry = entries[i];
        if (multi) process.stdout.write(`── [${i + 1}/${entries.length}] ${entry.label} ──\n`);

        let outcome;
        try {
          outcome = await runner.loginProvider(context, entry, { timeoutMs: timeoutSec * 1000 });
        } catch (err) {
          // 用户关闭窗口导致浏览器上下文销毁等情况
          outcome = { ok: false, reason: 'aborted' };
        }

        if (outcome.ok) {
          process.stdout.write(`✓ ${entry.label} 登录成功，登录态已保存。\n\n`);
          process.stdout.write(renderResult(outcome.result, { color: useColor(opts), time: nowText() }).join('\n') + '\n');
          if (multi) process.stdout.write('\n');
          continue;
        }
        failed++;
        if (outcome.reason === 'aborted') {
          process.stdout.write(`登录窗口被关闭，${entry.label} 未能确认登录成功。\n`);
          break;
        }
        if (outcome.reason === 'error') {
          process.stdout.write(`✗ ${entry.label} 登录后查询失败：${outcome.message}\n`);
        } else {
          process.stdout.write(`等待登录超时，${entry.label} 登录态未保存。请重试：${cliPrefix()} login ${entry.id}\n`);
        }
        if (multi) process.stdout.write('\n');
      }
    });
  } catch (err) {
    if (err instanceof BrowserLaunchError) {
      process.stdout.write(`✗ 无法打开浏览器：${err.message}\n`);
      if (err.hint) process.stdout.write(`  → ${err.hint}\n`);
      return 1;
    }
    throw err;
  }
  if (headlessUnavailable) {
    process.stdout.write('✗ 当前环境无法打开图形界面，登录需要在有桌面的环境（或带浏览器的终端）中执行。\n');
    return 1;
  }
  return failed ? 1 : 0;
}

async function cmdStatus(opts) {
  const dir = config.profileDir;
  process.stdout.write(`数据目录：${dir}\n`);
  process.stdout.write('提示：登录态保存在浏览器的本地存储中，以下状态为实时检测结果。\n\n');
  try {
    await runner.withBrowser({ headless: true, browser: opts.browser }, async (context) => {
      for (const p of runner.PROVIDERS) {
        let state = '未登录';
        try {
          const r = await runner.queryProvider(context, p, {
            timeoutMs: Math.min(opts.timeoutSec, 20) * 1000,
            browser: opts.browser,
          });
          state = `已登录（${p.label} 数据正常）`;
          if (p.id === 'workbuddy' && r.planName) state += `，当前套餐：${r.planName}`;
        } catch (err) {
          if (err instanceof LoginRequiredError) state = '未登录';
          else state = `已登录但查询异常：${err.message}`;
        }
        process.stdout.write(`  ${p.id.padEnd(10)} ${state}\n`);
      }
    });
  } catch (err) {
    if (err instanceof BrowserLaunchError) {
      process.stderr.write(`✗ 浏览器启动失败：${err.message}\n`);
      if (err.hint) process.stderr.write(`  → ${err.hint}\n`);
      return 3;
    }
    throw err;
  }
  return 0;
}

async function cmdLogout(opts) {
  const entries = opts.providers.map((id) => runner.PROVIDERS.find((p) => p.id === id));
  let failed = 0;
  try {
    await runner.withBrowser({ headless: true, browser: opts.browser }, async (context) => {
      for (const entry of entries) {
        try {
          const cleared = await runner.logoutProvider(context, entry);
          process.stdout.write(`✓ 已清除 ${entry.label} 登录态（清理 Cookie ${cleared} 条）\n`);
        } catch (err) {
          failed++;
          process.stdout.write(`✗ 清除 ${entry.label} 登录态失败：${err.message}\n`);
        }
      }
    });
  } catch (err) {
    if (err instanceof BrowserLaunchError) {
      process.stderr.write(`✗ 浏览器启动失败：${err.message}\n`);
      if (err.hint) process.stderr.write(`  → ${err.hint}\n`);
      return 3;
    }
    throw err;
  }
  return failed ? 1 : 0;
}

async function main(argv) {
  let opts;
  try {
    opts = parseArgs(argv);
  } catch (err) {
    if (err instanceof CliUsageError) {
      process.stderr.write(`错误：${err.message}\n\n运行 ${cliPrefix()} --help 查看用法。\n`);
      return 64;
    }
    throw err;
  }
  if (opts.help) { process.stdout.write(HELP); return 0; }
  if (opts.version) { process.stdout.write(VERSION + '\n'); return 0; }

  try {
    switch (opts.command) {
      case 'balance': return await cmdBalance(opts);
      case 'login': return await cmdLogin(opts);
      case 'status': return await cmdStatus(opts);
      case 'logout': return await cmdLogout(opts);
      default: process.stderr.write(HELP); return 64;
    }
  } catch (err) {
    if (err instanceof BrowserLaunchError) {
      process.stderr.write(`✗ 浏览器启动失败：${err.message}\n`);
      if (err.hint) process.stderr.write(`  → ${err.hint}\n`);
      return 3;
    }
    process.stderr.write(`✗ 发生错误：${err && err.message ? err.message : err}\n`);
    return 1;
  }
}

if (require.main === module) {
  main(process.argv.slice(2)).then((code) => {
    process.exitCode = code;
  }).catch((err) => {
    process.stderr.write(`✗ 未处理的错误：${err && err.stack ? err.stack : err}\n`);
    process.exitCode = 1;
  });
}

module.exports = { main };
