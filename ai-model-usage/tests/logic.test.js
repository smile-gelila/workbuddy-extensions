'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { parseArgs } = require('../scripts/args');
const { pollProbe } = require('../scripts/lib/probe');
const { CliUsageError } = require('../scripts/lib/errors');

test('parseArgs: 默认查询所有平台', () => {
  const o = parseArgs([]);
  assert.equal(o.command, 'usage');
  assert.deepEqual(o.providers, ['workbuddy', 'deepseek', 'kimi', 'minimax']);
  assert.equal(o.json, false);
  assert.equal(o.period, null);
});

test('parseArgs: 别名与平台顺序', () => {
  const o = parseArgs(['ds', '--period', '7D', '--json', 'wb']);
  assert.deepEqual(o.providers, ['deepseek', 'workbuddy']);
  assert.equal(o.period, '7d');
  assert.equal(o.json, true);
  const o2 = parseArgs(['usage', 'mm', '--no-color', '-t', '30']);
  assert.equal(o2.command, 'usage');
  assert.deepEqual(o2.providers, ['minimax']);
  assert.equal(o2.color, false);
  assert.equal(o2.timeoutSec, 30);
  // Kimi：kimi / km / moonshot 别名；all 按 WorkBuddy → DeepSeek → Kimi → MiniMax
  assert.deepEqual(parseArgs(['kimi']).providers, ['kimi']);
  assert.deepEqual(parseArgs(['km']).providers, ['kimi']);
  assert.deepEqual(parseArgs(['moonshot']).providers, ['kimi']);
  assert.deepEqual(parseArgs(['kimi', 'ds']).providers, ['kimi', 'deepseek']);
  assert.deepEqual(parseArgs(['all']).providers, ['workbuddy', 'deepseek', 'kimi', 'minimax']);
});

test('parseArgs: thisMonth / lastMonth 大小写归一（与文档一致的驼峰值）', () => {
  assert.equal(parseArgs(['--period', 'lastMonth']).period, 'lastMonth');
  assert.equal(parseArgs(['--period', 'LASTMONTH']).period, 'lastMonth');
  assert.equal(parseArgs(['--period=thismonth']).period, 'thisMonth');
  assert.equal(parseArgs(['-p', 'thisMonth']).period, 'thisMonth');
  assert.equal(parseArgs(['-p', '7D']).period, '7d');
  assert.throws(() => parseArgs(['--period', 'lastmonthx']), /不支持的周期/);
});

test('parseArgs: login / logout 规则', () => {
  assert.equal(parseArgs(['login', 'deepseek']).command, 'login');
  assert.deepEqual(parseArgs(['login', 'deepseek']).providers, ['deepseek']);
  // login 不指定平台 = 全部平台；也支持一次指定多个平台（同一窗口依次登录）
  assert.deepEqual(parseArgs(['login']).providers, ['workbuddy', 'deepseek', 'kimi', 'minimax']);
  assert.deepEqual(parseArgs(['login', 'wb', 'ds']).providers, ['workbuddy', 'deepseek']);
  assert.deepEqual(parseArgs(['login', 'all']).providers, ['workbuddy', 'deepseek', 'kimi', 'minimax']);
  assert.deepEqual(parseArgs(['login', 'kimi']).providers, ['kimi']);
  assert.deepEqual(parseArgs(['logout']).providers, ['workbuddy', 'deepseek', 'kimi', 'minimax']);
  assert.deepEqual(parseArgs(['logout', 'mm']).providers, ['minimax']);
});

test('buildLaunchOptions: 有头用真实视口（避免高 DPI 下 iframe 被裁切），无头用固定视口', () => {
  const { buildLaunchOptions } = require('../scripts/lib/browser');
  const headful = buildLaunchOptions({ headless: false, timeoutMs: 30000 });
  assert.equal(headful.viewport, null);
  assert.equal(headful.headless, false);
  assert.equal(headful.executablePath, undefined);
  const headless = buildLaunchOptions({ headless: true, timeoutMs: 30000, executablePath: 'C:/edge.exe' });
  assert.deepEqual(headless.viewport, { width: 1440, height: 960 });
  assert.equal(headless.headless, true);
  assert.equal(headless.executablePath, 'C:/edge.exe');
});

test('parseArgs: 非法选项与非法平台报错', () => {
  assert.throws(() => parseArgs(['--period', '1y']), /不支持的周期/);
  assert.throws(() => parseArgs(['openai']), /未知平台/);
  assert.throws(() => parseArgs(['--nope']), /未知选项/);
  assert.throws(() => parseArgs(['--timeout', '0']), /正数/);
  assert.equal(parseArgs(['--help']).help, true);
  assert.equal(parseArgs(['-v']).version, true);
});

test('pollProbe: 中间态 pending 后成功', async () => {
  let n = 0;
  const out = await pollProbe({}, () => {
    n++;
    return n < 3 ? { state: 'pending' } : { state: 'ok', result: { x: 1 } };
  }, { timeoutMs: 5000, intervalMs: 5, logoutGraceMs: 20 });
  assert.equal(out.state, 'ok');
  assert.equal(out.result.x, 1);
});

test('pollProbe: 瞬时 logout 抖动不误判，稳定 logout 才返回', async () => {
  const seq = ['logout', 'logout', 'pending', 'logout'];
  let i = 0;
  let calls = 0;
  const out = await pollProbe({}, () => {
    calls++;
    return { state: i < seq.length ? seq[i++] : 'logout' };
  }, { timeoutMs: 5000, intervalMs: 5, logoutGraceMs: 40 });
  assert.equal(out.state, 'logout');
  // 前 4 次里 pending 打断了 logout 计时，必须再持续等待 grace 期才会判定
  assert.ok(calls > seq.length, `需要连续保持 logout 才判定（实际调用 ${calls} 次）`);
});

test('pollProbe: 单次 logout 后立刻跳回已登录页面不算未登录', async () => {
  const seq = ['logout', 'ok'];
  let i = 0;
  const out = await pollProbe({}, () => ({ state: seq[Math.min(i++, seq.length - 1)] }), { timeoutMs: 5000, intervalMs: 5, logoutGraceMs: 50 });
  assert.equal(out.state, 'ok');
});

test('pollProbe: probe 抛错当作 pending 继续，超时返回 timeout', async () => {
  const out = await pollProbe({}, () => { throw new Error('context destroyed'); }, { timeoutMs: 60, intervalMs: 10 });
  assert.equal(out.state, 'timeout');
  assert.ok(out.lastError instanceof Error);
});

test('pollProbe: error 立即返回', async () => {
  const out = await pollProbe({}, () => ({ state: 'error', message: 'boom' }), { timeoutMs: 1000, intervalMs: 5 });
  assert.equal(out.state, 'error');
  assert.equal(out.message, 'boom');
});

/**
 * 模拟有头 Chromium：关闭窗口里最后一个标签页时，浏览器进程随之退出。
 * 持久化上下文启动时自带一个 about:blank 标签页。
 */
function makeFakePersistentContext({ exitsOnLastClose = true } = {}) {
  let connected = true;
  const pages = [];
  const browser = { isConnected: () => connected };
  const closePage = (page) => {
    const i = pages.indexOf(page);
    if (i >= 0) pages.splice(i, 1);
    page._closed = true;
    if (exitsOnLastClose && pages.length === 0) connected = false;
  };
  const makePage = () => {
    let url = 'about:blank';
    const page = {
      _closed: false,
      url: () => url,
      isClosed: () => page._closed,
      setDefaultTimeout() {},
      async goto(u) { url = u; },
      async close() { if (!page._closed) closePage(page); },
    };
    return page;
  };
  pages.push(makePage());
  const context = {
    browser: () => browser,
    pages: () => pages.slice(),
    async newPage() {
      if (!connected) throw new Error('browserContext.newPage: Target page, context or browser has been closed');
      const p = makePage();
      pages.push(p);
      return p;
    },
  };
  return { context, pages, isConnected: () => connected };
}

test('ensureKeeper: 复用启动自带的空白标签页，并保持全程不关', async () => {
  const { ensureKeeper, openPage } = require('../scripts/lib/browser');
  const { context, pages, isConnected } = makeFakePersistentContext();

  await ensureKeeper(context);
  assert.equal(pages.length, 1, '已有空白标签时不应多开标签');
  const keeper = pages[0];

  const p1 = await openPage(context, 'https://www.workbuddy.cn/profile/plans-usage');
  assert.equal(pages.length, 2);
  assert.equal(p1.url(), 'https://www.workbuddy.cn/profile/plans-usage');
  await p1.close();

  // 关掉工作标签后保活标签仍在，浏览器没有退出
  assert.equal(pages.length, 1);
  assert.equal(pages[0], keeper);
  assert.equal(isConnected(), true);

  // 下一个平台还能正常开标签页
  const p2 = await openPage(context, 'https://platform.deepseek.com/usage');
  assert.equal(p2.url(), 'https://platform.deepseek.com/usage');
  await p2.close();
  assert.equal(pages.length, 1);
  assert.equal(isConnected(), true);
  assert.equal(await ensureKeeper(context), keeper, '重复调用返回同一个保活标签');
});

test('ensureKeeper: 上下文里没有任何标签页时新建一个', async () => {
  const { ensureKeeper } = require('../scripts/lib/browser');
  const { context, pages } = makeFakePersistentContext({ exitsOnLastClose: false });
  await pages[0].close();
  assert.equal(pages.length, 0);
  const keeper = await ensureKeeper(context);
  assert.equal(pages.length, 1);
  assert.equal(keeper.url(), 'about:blank');
});

test('openPage: 清理多余空白标签，但不关用户自己打开的网页标签', async () => {
  const { openPage } = require('../scripts/lib/browser');
  const { context, pages } = makeFakePersistentContext({ exitsOnLastClose: false });
  const userTab = await context.newPage();
  await userTab.goto('https://example.com/');
  await openPage(context, 'https://platform.minimax.cn/console/usage');
  await new Promise((r) => setTimeout(r, 10));
  // 保活标签 + 用户标签 + 新开的工作标签 = 3；多余空白标签被清掉
  assert.equal(pages.length, 3);
  assert.ok(pages.some((p) => p.url() === 'https://example.com/'));
});

test('openPage: 浏览器进程已退出（所有标签页包括保活标签被关）时给出明确错误', async () => {
  const { openPage, BrowserLaunchError } = (() => {
    const b = require('../scripts/lib/browser');
    return { ...b, BrowserLaunchError: require('../scripts/lib/errors').BrowserLaunchError };
  })();
  const { context, pages } = makeFakePersistentContext();
  // 模拟用户手动关掉窗口里所有标签页（保活标签也被关）
  for (const p of context.pages()) await p.close();
  assert.equal(pages.length, 0);
  await assert.rejects(
    () => openPage(context, 'https://platform.deepseek.com/usage'),
    (err) => err instanceof BrowserLaunchError && /浏览器进程已退出/.test(err.message),
  );
});

test('回归: 有头模式关闭最后一个平台标签页后，后续平台查询不被中断', async () => {
  // 复刻多平台查询/登录的用法：同一个上下文里依次 openPage → close，中间不能出现 0 个标签页
  const { openPage, ensureKeeper } = require('../scripts/lib/browser');
  const { context, pages } = makeFakePersistentContext();
  await ensureKeeper(context);
  const results = [];
  for (const url of ['https://www.workbuddy.cn/profile/plans-usage', 'https://platform.deepseek.com/usage', 'https://platform.kimi.com/console/account', 'https://platform.minimax.cn/console/usage']) {
    const page = await openPage(context, url);
    results.push(page.url());
    await page.close();
  }
  assert.deepEqual(results, [
    'https://www.workbuddy.cn/profile/plans-usage',
    'https://platform.deepseek.com/usage',
    'https://platform.kimi.com/console/account',
    'https://platform.minimax.cn/console/usage',
  ]);
  assert.equal(pages.length, 1);
});
