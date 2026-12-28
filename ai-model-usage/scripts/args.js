'use strict';

/**
 * 命令行参数解析（不依赖 playwright-core，便于单独测试）。
 * 平台别名与注册表在本文件维护一份轻量映射，runner.js 使用同一份别名表。
 */
const config = require('./lib/config');
const { CliUsageError } = require('./lib/errors');

const ALL_IDS = ['workbuddy', 'deepseek', 'kimi', 'minimax'];
const ALIASES = {
  workbuddy: 'workbuddy', wb: 'workbuddy', 'work-buddy': 'workbuddy', codebuddy: 'workbuddy',
  deepseek: 'deepseek', ds: 'deepseek', 'deep-seek': 'deepseek',
  kimi: 'kimi', km: 'kimi', moonshot: 'kimi', 'moonshot-ai': 'kimi',
  minimax: 'minimax', mm: 'minimax', 'mini-max': 'minimax',
};

/** 周期名归一：输入大小写不敏感，thisMonth / lastMonth 保持文档里的驼峰写法 */
const PERIOD_CASE = { thismonth: 'thisMonth', lastmonth: 'lastMonth' };
function normalizePeriodInput(value) {
  const key = String(value).trim().toLowerCase();
  return PERIOD_CASE[key] || key;
}

const HELP = `ai-model-usage ${config.version} — 命令行查询 AI 平台用量与余额
用法（在技能目录内）:
  node scripts/ai-model-usage.js [命令] [平台...] [选项]
  （若已执行过 npm link，也可直接用 ai-model-usage [命令] [平台...]）

命令:
  usage [平台...]         查询用量与余额（默认命令，可省略）
  login <平台|all>...     打开浏览器窗口登录并保存登录态（多个平台同一窗口依次登录）
  logout <平台|all>       清除已保存的登录态
  status                  查看各平台登录状态与数据目录
  help                    显示本帮助

平台:
  workbuddy (别名 wb)     WorkBuddy 积分（https://www.workbuddy.cn/profile/plans-usage）
  deepseek  (别名 ds)     DeepSeek 充值余额与今日用量（https://platform.deepseek.com/usage）
  kimi      (别名 km)     Kimi 开放平台余额与消费金额（https://platform.kimi.com/console/account）
  minimax   (别名 mm)     MiniMax 订阅配额与积分余额（https://platform.minimax.cn/console/usage）

不指定平台时查询全部平台。

选项:
  -p, --period <范围>     统计周期：today（默认）| 7d | 30d
                          DeepSeek / Kimi 另支持 yesterday | thisMonth | lastMonth
      --json              以 JSON 输出（便于脚本处理）
      --no-color          关闭彩色输出
  -t, --timeout <秒>      单个平台等待超时，默认 ${config.defaultTimeoutMs / 1000} 秒
      --login-timeout <秒> login 等待登录的时长，默认 300 秒
      --browser <路径>    指定 Chrome/Edge/Chromium 可执行文件
  -h, --help              显示帮助
  -v, --version           显示版本号

示例:
  node scripts/ai-model-usage.js                      查询全部平台
  node scripts/ai-model-usage.js deepseek --period 7d 查询 DeepSeek 近 7 天用量
  node scripts/ai-model-usage.js kimi --period 7d     查询 Kimi 近 7 天消费金额
  node scripts/ai-model-usage.js wb mm --json         以 JSON 输出 WorkBuddy 与 MiniMax
  node scripts/ai-model-usage.js login minimax        登录 MiniMax（首次使用前执行）
  node scripts/ai-model-usage.js login all            一个窗口里依次登录全部平台

登录态保存在 ${config.profileDir}
`;

function parseArgs(argv) {
  const opts = {
    command: 'usage', providers: [], period: null, json: false, color: null,
    timeoutSec: config.defaultTimeoutMs / 1000, loginTimeoutSec: 300, browser: null, help: false, version: false,
  };
  const args = argv.slice();
  const positionals = [];
  const takeValue = (i, name) => {
    if (i + 1 >= args.length) throw new CliUsageError(`选项 ${name} 需要一个值`);
    return args[i + 1];
  };
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === '-h' || a === '--help') { opts.help = true; continue; }
    if (a === '-v' || a === '--version') { opts.version = true; continue; }
    if (a === '-p' || a === '--period') {
      const v = takeValue(i, a); i++;
      opts.period = normalizePeriodInput(v);
      continue;
    }
    if (a.startsWith('--period=')) { opts.period = normalizePeriodInput(a.slice(9)); continue; }
    if (a === '--json') { opts.json = true; continue; }
    if (a === '--no-color') { opts.color = false; continue; }
    if (a === '--color') { opts.color = true; continue; }
    if (a === '-t' || a === '--timeout') {
      const v = takeValue(i, a); i++;
      const n = Number(v);
      if (!Number.isFinite(n) || n <= 0) throw new CliUsageError(`--timeout 需要正数（秒），收到：${v}`);
      opts.timeoutSec = n;
      continue;
    }
    if (a.startsWith('--timeout=')) {
      const n = Number(a.slice(10));
      if (!Number.isFinite(n) || n <= 0) throw new CliUsageError('--timeout 需要正数（秒）');
      opts.timeoutSec = n;
      continue;
    }
    if (a === '--login-timeout') {
      const v = takeValue(i, a); i++;
      const n = Number(v);
      if (!Number.isFinite(n) || n <= 0) throw new CliUsageError(`--login-timeout 需要正数（秒），收到：${v}`);
      opts.loginTimeoutSec = n;
      continue;
    }
    if (a.startsWith('--login-timeout=')) {
      const n = Number(a.slice(16));
      if (!Number.isFinite(n) || n <= 0) throw new CliUsageError('--login-timeout 需要正数（秒）');
      opts.loginTimeoutSec = n;
      continue;
    }
    if (a === '--browser') { opts.browser = takeValue(i, a); i++; continue; }
    if (a.startsWith('--browser=')) { opts.browser = a.slice(10); continue; }
    if (a.startsWith('-')) throw new CliUsageError(`未知选项：${a}`);
    positionals.push(a);
  }

  if (positionals.length > 0) {
    const first = positionals[0].toLowerCase();
    if (['usage', 'login', 'logout', 'status', 'help'].includes(first)) {
      opts.command = first;
      positionals.shift();
    }
  }
  if (opts.command === 'help') opts.help = true;

  const knownPeriods = ['today', '7d', '30d', 'yesterday', 'thisMonth', 'lastMonth'];
  if (opts.period !== null && !knownPeriods.includes(opts.period)) {
    throw new CliUsageError(`不支持的周期：${opts.period}（可选：today / 7d / 30d / yesterday / thisMonth / lastMonth）`);
  }

  for (const name of positionals) {
    const key = name.toLowerCase();
    if (key === 'all') { opts.providers = ALL_IDS.slice(); continue; }
    const id = ALIASES[key];
    if (!id) throw new CliUsageError(`未知平台：${name}（可选：${ALL_IDS.join(' / ')} / all）`);
    if (!opts.providers.includes(id)) opts.providers.push(id);
  }

  if (opts.command === 'login' && opts.providers.length === 0) {
    opts.providers = ALL_IDS.slice();
  }
  if (opts.command === 'logout' && opts.providers.length === 0) {
    opts.providers = ALL_IDS.slice();
  }
  if (opts.command === 'usage' && opts.providers.length === 0) {
    opts.providers = ALL_IDS.slice();
  }
  return opts;
}

/** 解析平台名称/别名，返回标准 id；未知返回 null */
function resolveProviderId(name) {
  return ALIASES[String(name || '').trim().toLowerCase()] || null;
}

module.exports = { parseArgs, resolveProviderId, HELP, ALL_IDS };
