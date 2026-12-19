'use strict';

const { num, round } = require('../util');

/**
 * DeepSeek 开放平台（用量页）
 * 页面：https://platform.deepseek.com/usage
 *
 * 数据来源（页面同一套接口，登录态是 localStorage.userToken；接口要求请求头 Authorization: Bearer <userToken>，
 * 由页面内 FETCH_SCRIPT 读取 localStorage.userToken 后手动附带，直接 fetch 不会自动带上）：
 *   GET /api/v0/users/get_user_summary
 *       biz_data.normal_wallets[]  [{balance, currency}] -> "充值余额"
 *       biz_data.bonus_wallets[]   [{balance, currency}] -> "赠送余额"（余额 > 0 时展示）
 *       biz_data.total_costs[]     [{amount, currency}]   -> "累计消费金额"
 *   GET /api/v0/usage/by_api_key/amount?start&end&tz   -> 模型请求次数、Tokens
 *   GET /api/v0/usage/by_api_key/cost?start&end&tz     -> 消费金额（按币种）
 *
 * 口径（对照前端源码）：
 *   时间范围默认"今天"（本地时区：本地零点 -> 次日零点）；--period 可选 today / yesterday / 7d / 30d / thisMonth / lastMonth
 *   Tokens = promptCacheHitToken + promptCacheMissToken + responseToken 之和
 *   请求次数 = REQUEST 之和；函数调用类无 request 字段时用 functionCall 计数
 */
const provider = {
  id: 'deepseek',
  label: 'DeepSeek',
  url: 'https://platform.deepseek.com/usage',
  loginUrl: 'https://platform.deepseek.com/sign_in',
  host: 'deepseek.com',
  supportsPeriod: true,
  periods: ['today', '7d', '30d', 'yesterday', 'thisMonth', 'lastMonth'],
  loginHint: '在浏览器窗口中登录 DeepSeek 开放平台（手机号 / 密码 / 微信扫码），登录成功后会自动检测。',
};

/** 把 --period 映射为页面预设 */
function toPreset(period) {
  switch (period) {
    case 'today': return 'today';
    case 'yesterday': return 'yesterday';
    case '7d': case 'last7Days': return 'last7Days';
    case '30d': case 'last30Days': return 'last30Days';
    case 'thisMonth': return 'thisMonth';
    case 'lastMonth': return 'lastMonth';
    default: return 'today';
  }
}

/**
 * 计算接口需要的 start / end / tz（tz = 本地时区偏移秒数，东八区为 28800）。
 * 接口语义：start 为本地零点对应的 UTC 秒；end 为结束日期次日零点；tz 为偏移秒数。
 */
function computeRange(period, now = new Date(), tzOffsetSec = -now.getTimezoneOffset() * 60) {
  const preset = toPreset(period);
  // 用 UTC 毫秒表示"本地墙钟时间"
  const localMs = now.getTime() + tzOffsetSec * 1000;
  const local = new Date(localMs);
  const y = local.getUTCFullYear();
  const m = local.getUTCMonth();
  const d = local.getUTCDate();
  const dayStartUtc = (yy, mm, dd) => Date.UTC(yy, mm, dd, 0, 0, 0) / 1000;
  let startLocal;
  let endLocal;
  switch (preset) {
    case 'today':
      startLocal = dayStartUtc(y, m, d); endLocal = dayStartUtc(y, m, d + 1); break;
    case 'yesterday':
      startLocal = dayStartUtc(y, m, d - 1); endLocal = dayStartUtc(y, m, d); break;
    case 'last7Days':
      startLocal = dayStartUtc(y, m, d - 6); endLocal = dayStartUtc(y, m, d + 1); break;
    case 'last30Days':
      startLocal = dayStartUtc(y, m, d - 29); endLocal = dayStartUtc(y, m, d + 1); break;
    case 'thisMonth':
      startLocal = dayStartUtc(y, m, 1); endLocal = dayStartUtc(y, m, d + 1); break;
    case 'lastMonth':
      startLocal = dayStartUtc(y, m - 1, 1); endLocal = dayStartUtc(y, m, 1); break;
    default:
      startLocal = dayStartUtc(y, m, d); endLocal = dayStartUtc(y, m, d + 1);
  }
  // 本地时间 -> UTC 秒：减去偏移
  return {
    preset,
    startSec: startLocal - tzOffsetSec,
    endSec: endLocal - tzOffsetSec,
    tzSec: tzOffsetSec,
  };
}

/** 判断 token 无效的业务码 */
function isTokenErrorCode(code) {
  return code === 40002 || code === 40003 || code === 401;
}

function parseEnvelope(json) {
  if (!json || typeof json !== 'object') return { pending: true };
  const code = Number(json.code);
  if (isTokenErrorCode(code)) return { logout: true };
  if (code !== 0) return { error: (json.toast && json.toast.content) || json.msg || `code=${json.code}` };
  return { ok: true };
}

/** 解析 get_user_summary 响应 */
function parseSummary(json) {
  const env = parseEnvelope(json);
  if (!env.ok) return env;
  const data = json.data && json.data.biz_data;
  if (!data) return { pending: true };
  return { data };
}

/** 解析 by_api_key/{amount,cost} 响应 */
function parseUsage(json) {
  const env = parseEnvelope(json);
  if (!env.ok) return env;
  const data = json.data && json.data.biz_data;
  if (!data) return { pending: true };
  return { data };
}

/** 把三份接口数据整理成标准结果 */
function buildResult({ summary, amount, cost, period = 'today', range }) {
  const s = parseSummary(summary);
  if (s.logout) return { logout: true };
  if (s.error) throw new Error(`用户概览接口异常：${s.error}`);
  const d = s.data;

  const normalWallets = Array.isArray(d.normal_wallets) ? d.normal_wallets : [];
  const bonusWallets = Array.isArray(d.bonus_wallets) ? d.bonus_wallets : [];
  const totalCosts = Array.isArray(d.total_costs) ? d.total_costs : [];

  const recharge = normalWallets
    .filter((w) => w && w.currency)
    .map((w) => ({ currency: w.currency, amount: round(num(w.balance), 4) }));
  const granted = bonusWallets
    .filter((w) => w && w.currency)
    .map((w) => ({ currency: w.currency, amount: round(num(w.balance), 4) }));
  const totalCost = totalCosts
    .filter((c) => c && c.currency)
    .map((c) => ({ currency: c.currency, amount: round(num(c.amount), 4) }));

  const result = {
    provider: 'deepseek',
    kind: 'wallet',
    period: toPreset(period),
    balance: recharge,
    granted: granted.filter((g) => g.amount > 0),
    totalCost,
    usage: null,
  };
  if (range) result.range = { startSec: range.startSec, endSec: range.endSec, tzSec: range.tzSec };

  // 用量（未实名 / 接口异常时不影响余额展示）
  if (amount) {
    const a = parseUsage(amount);
    if (a.logout) return { logout: true };
    const c = cost ? parseUsage(cost) : null;
    if (c && c.logout) return { logout: true };
    if (a.error) {
      result.usageError = a.error;
    } else if (c && !c.error) {
      let requests = 0;
      let tokens = 0;
      // 接口原始字段：usage 内为全大写键（REQUEST / PROMPT_CACHE_HIT_TOKEN / PROMPT_CACHE_MISS_TOKEN / RESPONSE_TOKEN / FUNCTION_CALL）
      const pickUsage = (u, upper, camel) => (u && u[upper] !== undefined ? num(u[upper], 0) : num(u && u[camel], 0));
      const series = Array.isArray(a.data.series) ? a.data.series : [];
      for (const item of series) {
        for (const b of item.buckets || []) {
          const u = (b && b.usage) || {};
          requests += pickUsage(u, 'REQUEST', 'request');
          tokens += pickUsage(u, 'PROMPT_CACHE_HIT_TOKEN', 'promptCacheHitToken')
            + pickUsage(u, 'PROMPT_CACHE_MISS_TOKEN', 'promptCacheMissToken')
            + pickUsage(u, 'RESPONSE_TOKEN', 'responseToken');
        }
      }
      const fnSeries = Array.isArray(a.data.function_series) ? a.data.function_series
        : (Array.isArray(a.data.functionSeries) ? a.data.functionSeries : []);
      for (const item of fnSeries) {
        for (const b of item.buckets || []) {
          const u = (b && b.usage) || {};
          requests += u.REQUEST !== undefined || u.request !== undefined
            ? pickUsage(u, 'REQUEST', 'request')
            : pickUsage(u, 'FUNCTION_CALL', 'functionCall');
        }
      }
      const costList = [];
      const dataList = Array.isArray(c.data.data) ? c.data.data : [];
      for (const cur of dataList) {
        let sum = 0;
        const all = [
          ...(Array.isArray(cur.series) ? cur.series : []),
          ...(Array.isArray(cur.function_series) ? cur.function_series : []),
          ...(Array.isArray(cur.functionSeries) ? cur.functionSeries : []),
        ];
        for (const item of all) for (const b of item.buckets || []) sum += num(b.cost, 0);
        costList.push({ currency: cur.currency || 'CNY', amount: round(sum, 2) });
      }
      result.usage = { requests, tokens, cost: costList };
    }
  }
  return result;
}

/**
 * 在页面上下文里发同源 GET（自动携带 Cookie）。
 * 注意：DeepSeek 接口鉴权用请求头 Authorization: Bearer <localStorage.userToken>，
 * 前端自己的请求拦截器会加上它；直接 fetch 不会自动附带，所以这里要从 localStorage 读出令牌手动带上，
 * 否则接口返回 code=40002 "Missing Token"，会被误判为未登录。
 */
const FETCH_SCRIPT = async ({ startSec, endSec, tzSec }) => {
  // localStorage.userToken 可能是纯字符串（旧版），也可能是带版本的包装 {"value":"...","__version":"..."}
  let token = '';
  try {
    const raw = localStorage.getItem('userToken') || '';
    if (raw) {
      try {
        const parsed = JSON.parse(raw);
        token = typeof parsed === 'string' ? parsed
          : (parsed && typeof parsed.value === 'string' ? parsed.value : raw);
      } catch (e) {
        token = raw;
      }
    }
  } catch (e) { /* ignore */ }
  const authHeaders = token ? { Authorization: `Bearer ${token}` } : {};
  const get = async (path, params) => {
    const url = new URL(path, location.origin);
    for (const [k, v] of Object.entries(params || {})) url.searchParams.set(k, String(v));
    try {
      const res = await fetch(url.toString(), {
        method: 'GET',
        credentials: 'include',
        headers: { Accept: 'application/json', ...authHeaders },
      });
      let json = null;
      try { json = await res.json(); } catch (e) { /* ignore */ }
      return { status: res.status, json };
    } catch (e) {
      return { status: 0, json: null, error: String(e && e.message ? e.message : e) };
    }
  };
  const summary = await get('/api/v0/users/get_user_summary');
  const env = summary.json && Number(summary.json.code) === 0;
  if (!env) return { summary };
  const range = { start: startSec, end: endSec, tz: tzSec };
  const amount = await get('/api/v0/usage/by_api_key/amount', range);
  const cost = await get('/api/v0/usage/by_api_key/cost', range);
  return { summary, amount, cost };
};

function isLoginUrl(urlString) {
  try {
    const url = new URL(urlString);
    if (!/(^|\.)deepseek\.com$/.test(url.hostname)) return false;
    return /^\/(sign_in|signin|sign-in|login)(\/|$)/i.test(url.pathname);
  } catch (e) {
    return false;
  }
}

function isAppUrl(urlString) {
  try {
    const url = new URL(urlString);
    return /(^|\.)deepseek\.com$/.test(url.hostname) && /^\/usage\/?$/.test(url.pathname);
  } catch (e) {
    return false;
  }
}

/** pollProbe 探针 */
async function probe(page, ctx) {
  const url = page.url();
  if (isLoginUrl(url)) return { state: 'logout' };
  if (!isAppUrl(url)) return { state: 'pending' };

  let res;
  try {
    res = await page.evaluate(FETCH_SCRIPT, ctx.range);
  } catch (e) {
    return { state: 'pending' };
  }
  if (!res || !res.summary) return { state: 'pending' };
  if (res.summary.status === 401) return { state: 'logout' };
  const s = parseSummary(res.summary.json);
  if (s.logout) return { state: 'logout' };
  if (s.error) return { state: 'error', message: `用户概览接口返回异常：${s.error}` };
  if (s.pending) return { state: 'pending' };

  try {
    const result = buildResult({
      summary: res.summary.json,
      amount: res.amount && res.amount.json,
      cost: res.cost && res.cost.json,
      period: ctx.period,
      range: ctx.range,
    });
    if (result.logout) return { state: 'logout' };
    return { state: 'ok', result };
  } catch (e) {
    return { state: 'error', message: e.message };
  }
}

module.exports = {
  provider,
  computeRange,
  toPreset,
  buildResult,
  parseSummary,
  parseUsage,
  isLoginUrl,
  isAppUrl,
  probe,
  FETCH_SCRIPT,
};
