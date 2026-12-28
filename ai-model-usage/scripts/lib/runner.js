'use strict';

const { launchBrowser, openPage, ensureKeeper } = require('./browser');
const { pollProbe } = require('./probe');
const config = require('./config');
const { LoginRequiredError, ProviderError } = require('./errors');

const workbuddy = require('./providers/workbuddy');
const deepseek = require('./providers/deepseek');
const kimi = require('./providers/kimi');
const minimax = require('./providers/minimax');

/** 平台注册表（顺序即展示顺序） */
const PROVIDERS = [
  { id: 'workbuddy', label: 'WorkBuddy', aliases: ['workbuddy', 'wb', 'work-buddy', 'codebuddy'], module: workbuddy },
  { id: 'deepseek', label: 'DeepSeek', aliases: ['deepseek', 'ds', 'deep-seek'], module: deepseek },
  { id: 'kimi', label: 'Kimi', aliases: ['kimi', 'km', 'moonshot', 'moonshot-ai'], module: kimi },
  { id: 'minimax', label: 'MiniMax', aliases: ['minimax', 'mm', 'mini-max'], module: minimax },
];

function resolveProvider(name) {
  const key = String(name || '').trim().toLowerCase();
  for (const p of PROVIDERS) {
    if (p.aliases.includes(key) || p.id === key) return p;
  }
  return null;
}

/** 为某个平台构造 probe 上下文（DeepSeek / Kimi 需要时间段） */
function buildProbeContext(entry, options = {}) {
  const period = options.period || config.defaultPeriod;
  if (entry.id === 'deepseek') {
    return { period, range: deepseek.computeRange(period) };
  }
  if (entry.id === 'kimi') {
    return { period, range: kimi.computeRange(period) };
  }
  if (entry.id === 'minimax') {
    return { period };
  }
  return {};
}

/**
 * 查询一个平台。
 * 返回结果对象；抛 LoginRequiredError / ProviderError。
 */
async function queryProvider(context, entry, options = {}) {
  const { timeoutMs = config.defaultTimeoutMs, period = config.defaultPeriod } = options;
  const mod = entry.module;
  const pageUrl = mod.provider.url;
  const page = await openPage(context, pageUrl, { timeoutMs: Math.min(timeoutMs, 30000) });
  const ctx = buildProbeContext(entry, { period });
  try {
    const outcome = await pollProbe(page, (pg) => mod.probe(pg, ctx), {
      timeoutMs,
      intervalMs: 450,
      logoutGraceMs: 1500,
      shouldAbort: () => page.isClosed(),
    });

    if (outcome.state === 'ok') return outcome.result;
    if (outcome.state === 'logout') throw new LoginRequiredError();
    if (outcome.state === 'error') throw new ProviderError(outcome.message || '查询失败');
    if (outcome.state === 'aborted') throw new ProviderError('查询页被意外关闭');

    // timeout：给出上下文信息辅助排查
    let finalUrl = '';
    try { finalUrl = page.url(); } catch (e) { /* ignore */ }
    const lastState = outcome.last && outcome.last.state;
    if (lastState === 'logout' || /\/login|\/sign_in|unified-login|account\.minimax/.test(finalUrl)) {
      throw new LoginRequiredError();
    }
    if (outcome.lastError) {
      throw new ProviderError(`等待页面数据超时（${Math.round(timeoutMs / 1000)}s），最后状态：${lastState || '未知'}`);
    }
    throw new ProviderError(`等待页面数据超时（${Math.round(timeoutMs / 1000)}s）`);
  } finally {
    await page.close().catch(() => {});
  }
}

/**
 * 登录：有头模式打开登录页，轮询直到检测到登录成功或超时/页面被关闭。
 * 注意：登录过程中停留在登录页是正常状态（probe 返回 logout），这里把它当作"继续等待"，
 * 不能像查询流程那样提前判为未登录。
 */
async function loginProvider(context, entry, options = {}) {
  const { timeoutMs = 300000, intervalMs = 700, shouldAbort = null } = options;
  const mod = entry.module;
  const page = await openPage(context, mod.provider.loginUrl || mod.provider.url, { timeoutMs: 30000 });
  try {
    try {
      await page.bringToFront();
    } catch (e) { /* ignore */ }

    const ctx = buildProbeContext(entry, { period: options.period || config.defaultPeriod });
    const startedAt = Date.now();
    let navigatedToApp = false;

    for (;;) {
      if (page.isClosed()) return { ok: false, reason: 'aborted' };
      if (shouldAbort && shouldAbort()) return { ok: false, reason: 'aborted' };

      let res;
      try {
        res = await mod.probe(page, ctx);
      } catch (e) {
        res = { state: 'pending' };
      }

      if (res && res.state === 'ok') {
        // 登录成功后再等页面把 Cookie / Storage 落盘
        await new Promise((r) => setTimeout(r, 800));
        return { ok: true, result: res.result, elapsedMs: Date.now() - startedAt };
      }
      if (res && res.state === 'error') {
        // 已登录但业务接口异常（例如账号无权限）：直接反馈，避免用户一直等
        return { ok: false, reason: 'error', message: res.message };
      }

      // 登录后站点可能落在控制台首页而不是用量页：只要已在平台域名内，就跳到用量页继续取数
      if (!navigatedToApp && res && res.state === 'pending') {
        try {
          const url = page.url();
          const host = new URL(url).hostname;
          const inPlatform = host === mod.provider.host || host.endsWith('.' + mod.provider.host);
          if (inPlatform && !mod.isLoginUrl(url) && url.replace(/\/+$/, '') !== mod.provider.url.replace(/\/+$/, '')) {
            navigatedToApp = true;
            page.goto(mod.provider.url, { waitUntil: 'domcontentloaded', timeout: 20000 }).catch(() => {});
          }
        } catch (e) { /* ignore */ }
      }

      if (Date.now() - startedAt >= timeoutMs) return { ok: false, reason: 'timeout' };
      await new Promise((r) => setTimeout(r, intervalMs));
    }
  } finally {
    await page.close().catch(() => {});
  }
}

/** 清除某个平台的登录态（Cookie + localStorage/sessionStorage） */
async function logoutProvider(context, entry) {
  const host = entry.module.provider.host;
  // 1) 清理该域名下的 Cookie
  const cookies = await context.cookies();
  const toClear = cookies.filter((c) => {
    const d = String(c.domain || '').replace(/^\./, '');
    return d === host || d.endsWith('.' + host);
  });
  for (const c of toClear) {
    await context.clearCookies({ name: c.name, domain: c.domain, path: c.path }).catch(() => {});
  }
  // 2) 清理页面存储（localStorage 里可能有 token）；minimax 的 token 存在 platform 域
  const origins = entry.module.logoutOrigins || [entry.module.provider.url];
  for (const origin of origins) {
    const page = await openPage(context, origin, { timeoutMs: 20000 }).catch(() => null);
    if (!page) continue;
    await page.evaluate(() => {
      try { localStorage.clear(); } catch (e) { /* ignore */ }
      try { sessionStorage.clear(); } catch (e) { /* ignore */ }
    }).catch(() => {});
    await page.close().catch(() => {});
  }
  return toClear.length;
}

/** 启动浏览器并执行 fn(context, info)，结束后关闭 */
async function withBrowser(options, fn) {
  const { context, browser, headless } = await launchBrowser({
    headless: options.headless !== false,
    profile: config.profileDir,
    timeoutMs: options.launchTimeoutMs || 30000,
    browser: options.browser,
  });
  try {
    // 再确认一次保活标签页在位：某些启动方式下启动时的 about:blank 可能被替换掉
    await ensureKeeper(context);
    return await fn(context, { browser, headless });
  } finally {
    await context.close().catch(() => {});
  }
}

module.exports = {
  PROVIDERS,
  resolveProvider,
  buildProbeContext,
  queryProvider,
  loginProvider,
  logoutProvider,
  withBrowser,
};
