'use strict';

const fs = require('fs');
const { profileDir } = require('./config');
const { BrowserLaunchError } = require('./errors');
const deps = require('./deps');

/** 延迟加载 playwright-core：缺失时自动安装到数据目录的 deps 下 */
let chromiumInstance = null;
function getChromium() {
  if (chromiumInstance) return chromiumInstance;
  const r = deps.loadPlaywright();
  if (!r.mod) {
    if (r.error === 'install-failed') {
      throw new BrowserLaunchError(`缺少依赖 ${deps.PKG_NAME}，且自动安装失败`, {
        kind: 'deps',
        hint: `请手动安装：npm install --prefix "${deps.depsRoot()}" ${deps.PKG_NAME}（或设置环境变量 AI_MODEL_BALANCE_DEPS 指向已有的依赖目录）`,
      });
    }
    throw new BrowserLaunchError(`缺少依赖 ${deps.PKG_NAME}`, {
      kind: 'deps',
      hint: `请执行：npm install --prefix "${deps.depsRoot()}" ${deps.PKG_NAME}`,
    });
  }
  chromiumInstance = r.mod.chromium;
  return chromiumInstance;
}

/** Windows 上优先 Edge（系统自带），其次 Chrome */
function windowsCandidates() {
  const pf = process.env.ProgramFiles || 'C:\\Program Files';
  const pf86 = process.env['ProgramFiles(x86)'] || 'C:\\Program Files (x86)';
  const local = process.env.LOCALAPPDATA || '';
  return [
    `${pf86}\\Microsoft\\Edge\\Application\\msedge.exe`,
    `${pf}\\Microsoft\\Edge\\Application\\msedge.exe`,
    `${pf}\\Google\\Chrome\\Application\\chrome.exe`,
    `${pf86}\\Google\\Chrome\\Application\\chrome.exe`,
    local ? `${local}\\Google\\Chrome\\Application\\chrome.exe` : '',
  ].filter(Boolean);
}

function macCandidates() {
  return [
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
  ];
}

function linuxCandidates() {
  return [
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/usr/bin/microsoft-edge',
    '/usr/bin/microsoft-edge-stable',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/snap/bin/chromium',
  ];
}

/**
 * 解析要使用的 Chromium 内核浏览器。
 * 优先级：--browser / AI_MODEL_BALANCE_BROWSER 指定的可执行文件 > 系统已安装的 Chrome/Edge > playwright 自带内核
 */
function resolveBrowser(options = {}) {
  const env = process.env;
  const explicit = options.executablePath || options.browser || env.AI_MODEL_BALANCE_BROWSER;
  if (explicit) {
    if (!fs.existsSync(explicit)) {
      throw new BrowserLaunchError(`未找到指定的浏览器可执行文件：${explicit}`, {
        kind: 'explicit-missing',
        hint: '请检查 --browser 或环境变量 AI_MODEL_BALANCE_BROWSER 指向的路径是否正确。',
      });
    }
    return { name: 'custom', executablePath: explicit };
  }

  const list = process.platform === 'win32' ? windowsCandidates()
    : process.platform === 'darwin' ? macCandidates()
      : linuxCandidates();
  for (const p of list) {
    if (p && fs.existsSync(p)) return { name: 'system', executablePath: p };
  }
  return { name: 'bundled', executablePath: undefined };
}

function isProfileLockError(err) {
  const msg = String((err && err.message) || '');
  return /ProcessSingleton|SingletonLock|lock the profile|profile appears to be in use|user data directory is already in use|Failed to create a ProcessSingleton/i.test(msg);
}

function isMissingBrowserError(err) {
  const msg = String((err && err.message) || '');
  return /Executable doesn't exist|browserType\.launch:.*looks like Playwright was just installed|Chromium distribution .* is not found/i.test(msg);
}

/**
 * 启动浏览器。默认使用持久化配置目录（保存各平台登录态）。
 * 若持久化目录被另一个查询进程占用，自动退回临时目录做只读查询（不影响已保存的登录态）。
 */
async function launchBrowser(options = {}) {
  const { headless = true, profile = profileDir, timeoutMs = 30000 } = options;
  const browser = resolveBrowser(options);
  fs.mkdirSync(profile, { recursive: true });

  const args = [
    '--disable-blink-features=AutomationControlled',
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-background-networking',
    '--disable-features=Translate',
    '--window-size=1440,960',
  ];
  const base = {
    args,
    timeout: timeoutMs,
    viewport: { width: 1440, height: 960 },
    locale: 'zh-CN',
    acceptDownloads: false,
  };
  if (browser.executablePath) base.executablePath = browser.executablePath;

  let lastErr = null;

  // 1) 持久化配置目录：按请求的模式启动；无头失败时回退有头再试
  for (const mode of headless ? [true, false] : [false]) {
    try {
      const context = await getChromium().launchPersistentContext(profile, { ...base, headless: mode });
      return { context, browser, headless: mode, profile };
    } catch (err) {
      // 缺少依赖（或自动安装失败）是确定结论，直接上抛，不要被后面的回退逻辑改写
      if (err instanceof BrowserLaunchError) throw err;
      lastErr = err;
      if (isProfileLockError(err) || isMissingBrowserError(err)) break;
    }
  }

  if (isMissingBrowserError(lastErr)) {
    throw new BrowserLaunchError('未找到可用的 Chrome / Edge / Chromium 浏览器', {
      kind: 'not-found',
      hint: '请安装 Microsoft Edge 或 Google Chrome；或设置环境变量 AI_MODEL_BALANCE_BROWSER 指向浏览器可执行文件；或执行 npx playwright install chromium。',
    });
  }

  // 2) 配置目录不可用（被占用等）：退回临时目录做一次只读查询
  if (!headless) {
    throw new BrowserLaunchError(`无法启动浏览器：${(lastErr && lastErr.message) || lastErr}`, {
      kind: 'other',
      hint: '请确认本机可以正常启动 Edge / Chrome；也可以设置环境变量 AI_MODEL_BALANCE_BROWSER 指定浏览器路径。',
    });
  }
  try {
    const context = await getChromium().launchPersistentContext('', { ...base, headless: true });
    return { context, browser, headless: true, profile: '' };
  } catch (err) {
    if (err instanceof BrowserLaunchError) throw err;
    lastErr = err;
  }

  if (isProfileLockError(lastErr)) {
    throw new BrowserLaunchError('浏览器配置目录正被另一个 ai-model-balance 进程占用', {
      kind: 'profile-locked',
      hint: '请等另一个查询结束（或登录窗口关闭）后再试。',
    });
  }
  throw new BrowserLaunchError(`无法启动浏览器：${(lastErr && lastErr.message) || lastErr}`, {
    kind: 'other',
    hint: '请确认本机可以正常启动 Edge / Chrome；也可以设置环境变量 AI_MODEL_BALANCE_BROWSER 指定浏览器路径。',
  });
}

/**
 * 打开一个标签页并访问 url。goto 超时不算失败（SSO 跳转或资源加载慢时页面其实已可用），
 * 真正的结论交给后面的轮询判断。
 */
async function openPage(context, url, options = {}) {
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const { timeoutMs = 45000, waitUntil = 'domcontentloaded' } = options;
  try {
    await page.goto(url, { waitUntil, timeout: timeoutMs });
  } catch (err) {
    // 保留页面，由调用方继续探测
  }
  return page;
}

module.exports = { launchBrowser, openPage, resolveBrowser };
