'use strict';

const { num, round } = require('../util');

/**
 * Kimi 开放平台（控制台 → 账户总览）
 * 页面：https://platform.kimi.com/console/account（旧域名 platform.moonshot.cn 会重定向到这里）
 *
 * 数据来源（控制台同一套接口，同源 https://platform.kimi.com/api + /v1/...，鉴权用 localStorage.token
 * 作为 Authorization: Bearer <token>，由页面内 FETCH_SCRIPT 读取后手动附带）：
 *   GET /v1/settings/user-info                              登录态 / 用户信息（uid、organizations[{organization:{id,...}}]）
 *   GET /v1/organizations/{oid}/account                     账户资金：cur、voucher_cur、acc、hold_amount、
 *                                                           voucher_acc、voucher_expired、use、today_consume
 *   GET /v1/organizations/{oid}/consumes?date_type=daily&start&end
 *                                                           消费明细（按天：date / product_type / amount ...），按日期汇总出周期消费金额
 *
 * 口径（对照账户总览页前端源码）：
 *   接口金额单位：原始值以 0.00001 元（1/100000 元）为最小单位（页面常量 e=1e5，展示前统一除以 1e5），
 *   本模块统一换算成「元」输出与展示（最多保留 5 位小数，与页面 2—5 位小数一致）。
 *   可用余额     = cur + voucher_cur（页面「可用余额」tooltip：充值余额与赠送金余额之和，数据约 10 分钟延迟）
 *   充值余额     = cur
 *   赠送余额     = voucher_cur（余额 > 0 时展示）
 *   今日消费金额 = today_consume（页面「今日消费」卡片；终端排布在累计消费金额之前）
 *   累计消费金额 = use（页面「总消费」卡片）
 *   累计充值     = acc
 *   赠送金额     = voucher_acc
 *   已失效赠送   = voucher_expired
 *   冻结金额     = hold_amount
 *   周期消费金额 = consumes[] 中日期落在周期区间内的 amount 之和（页面「消费分析」同一接口；按北京时间 UTC+8 切日，
 *                  同样除以 1e5 换算成元）；consumes 无消费时接口返回 data:null，按 0 处理
 *
 * 周期：today（默认）/ yesterday / 7d / 30d / thisMonth / lastMonth
 *   consumes 的 start/end 为毫秒时间戳，页面按北京时间（UTC+8）切分自然日（固定偏移 28800000ms）。
 *   页面「消费分析」按月用 date_type=daily，本工具统一传 date_type=daily。
 */
const provider = {
  id: 'kimi',
  label: 'Kimi',
  url: 'https://platform.kimi.com/console/account',
  loginUrl: 'https://platform.kimi.com/login?redirect_url=https%3A%2F%2Fplatform.kimi.com%2Fconsole%2Faccount',
  host: 'kimi.com',
  supportsPeriod: true,
  periods: ['today', 'yesterday', '7d', '30d', 'thisMonth', 'lastMonth'],
  loginHint: '在浏览器窗口中登录 Kimi 开放平台（微信扫码 / 手机号 / 账号密码），登录成功后会自动检测。',
};

const TZ_OFFSET_MS = 8 * 3600 * 1000; // 页面按北京时间（UTC+8）切日
const PERIODS = ['today', 'yesterday', '7d', '30d', 'thisMonth', 'lastMonth'];
// 接口金额最小单位：1/100000 元（与前端常量 e=1e5 一致；页面展示前统一除以 1e5）
const MONEY_SCALE = 1e5;
// 换算成元后最多保留 5 位小数（0.00001 元 = 1 个最小单位）
const KIMI_FRACTION_DIGITS = 5;

/** 接口原始金额（1/100000 元）-> 元 */
function toYuan(raw) {
  return round(num(raw, 0) / MONEY_SCALE, KIMI_FRACTION_DIGITS);
}

function normalizePeriod(period) {
  return PERIODS.includes(period) ? period : 'today';
}

/**
 * 计算 consumes 接口的 start / end（毫秒时间戳，北京时间自然日，左闭右闭）。
 * 例：today → 今天 00:00（北京时间）到明天 00:00 前 1ms。
 */
function computeRange(period, now = new Date()) {
  const p = normalizePeriod(period);
  // 把「本地墙钟」换算到北京时间：now 转成 UTC+8 的日期字段
  const local = new Date(now.getTime() + TZ_OFFSET_MS);
  const y = local.getUTCFullYear();
  const m = local.getUTCMonth();
  const d = local.getUTCDate();
  // 北京时间某日 00:00 对应的 UTC 毫秒
  const dayStart = (yy, mm, dd) => Date.UTC(yy, mm, dd, 0, 0, 0) - TZ_OFFSET_MS;
  let startMs;
  let endMs;
  switch (p) {
    case 'yesterday':
      startMs = dayStart(y, m, d - 1); endMs = dayStart(y, m, d) - 1; break;
    case '7d':
      startMs = dayStart(y, m, d - 6); endMs = dayStart(y, m, d + 1) - 1; break;
    case '30d':
      startMs = dayStart(y, m, d - 29); endMs = dayStart(y, m, d + 1) - 1; break;
    case 'thisMonth':
      startMs = dayStart(y, m, 1); endMs = dayStart(y, m, d + 1) - 1; break;
    case 'lastMonth':
      startMs = dayStart(y, m - 1, 1); endMs = dayStart(y, m, 1) - 1; break;
    case 'today':
    default:
      startMs = dayStart(y, m, d); endMs = dayStart(y, m, d + 1) - 1;
  }
  return { dateType: 'daily', startMs, endMs };
}

/** 解包 {code, data, message} 响应体 */
function envelope(json) {
  if (!json || typeof json !== 'object') return { pending: true };
  const code = json.code;
  const n = Number(code);
  if (n === 401 || n === 20001) return { logout: true };
  if (typeof code === 'string' && /unauthor|login[_\s-]?required/i.test(code)) return { logout: true };
  if (n === 0) return { ok: true, data: json.data };
  const msg = String((json && (json.message || json.msg)) || '');
  if (/unauthor|not\s*log(ged)?\s*in|未登录|登录(态)?(已)?(失效|过期)/i.test(msg)) return { logout: true };
  return { error: msg || `code=${code}` };
}

/** 响应包装（{status, json}）是否未登录 */
function isUnauthorized(resp) {
  if (!resp) return false;
  if (resp.status === 401) return true;
  const json = resp.json;
  if (!json || typeof json !== 'object') return false;
  const e = envelope(json);
  return !!e.logout;
}

/** 响应包装是否成功（HTTP 200 且 code=0） */
function ok(resp) {
  if (!resp || resp.status !== 200 || !resp.json) return false;
  return Number(resp.json.code) === 0;
}

function errMsg(resp) {
  if (!resp) return '无响应';
  const json = resp.json;
  if (json && typeof json === 'object') {
    const msg = json.message || json.msg;
    if (msg) return String(msg);
    if (json.code !== undefined) return `code=${json.code}`;
  }
  if (resp.error) return resp.error;
  if (resp.status === 0) return '请求被拦截或网络异常';
  return `HTTP ${resp.status}`;
}

/**
 * 汇总 consumes 列表在区间内的消费金额。
 * 接口按「产品 / 模型 / API Key / 天」拆成多条记录，逐条累加 amount（原始单位为 1/100000 元，先求和再换算成元）；
 * 日期过滤与页面「消费分析」一致：Date.parse(date) 落在 [startMs, endMs] 内。
 * 无消费时接口返回 data:null，按空列表处理（合计 0 元）。
 */
function sumConsumes(list, range) {
  let sumRaw = 0;
  for (const item of Array.isArray(list) ? list : []) {
    if (!item || typeof item !== 'object') continue;
    const t = Date.parse(item.date);
    if (range && Number.isFinite(t) && (t < range.startMs || t > range.endMs)) continue;
    sumRaw += num(item.amount, 0);
  }
  return round(sumRaw / MONEY_SCALE, KIMI_FRACTION_DIGITS);
}

/** 把接口响应整理成标准结果 */
function buildResult({ userInfo, account, consumes, period = 'today', range }) {
  const ui = envelope(userInfo);
  if (ui.logout) return { logout: true };
  if (ui.error) throw new Error(`用户信息接口异常：${ui.error}`);
  if (!ui.ok) throw new Error('用户信息接口返回空响应');

  const acc = envelope(account);
  if (acc.logout) return { logout: true };
  if (acc.error) throw new Error(`账户信息接口异常：${acc.error}`);
  if (!acc.ok || !acc.data || typeof acc.data !== 'object') throw new Error('账户信息接口返回空响应');
  const d = acc.data;

  const cur = toYuan(d.cur);
  const voucherCur = toYuan(d.voucher_cur);
  const available = round((num(d.cur, 0) + num(d.voucher_cur, 0)) / MONEY_SCALE, KIMI_FRACTION_DIGITS);

  const result = {
    provider: 'kimi',
    kind: 'wallet',
    period: normalizePeriod(period),
    available: [{ currency: 'CNY', amount: available }],
    balance: [{ currency: 'CNY', amount: cur }],
    granted: voucherCur > 0 ? [{ currency: 'CNY', amount: voucherCur }] : [],
    todayCost: toYuan(d.today_consume),
    totalCost: [{ currency: 'CNY', amount: toYuan(d.use) }],
    totalRecharge: toYuan(d.acc),
    giftedTotal: toYuan(d.voucher_acc),
    giftedExpired: toYuan(d.voucher_expired),
    frozen: toYuan(d.hold_amount),
    usage: null,
  };
  if (range) result.range = { startMs: range.startMs, endMs: range.endMs };

  // 周期消费（consumes 失败不影响余额展示，写法同 DeepSeek 的 usageError）
  if (consumes !== undefined && consumes !== null) {
    const c = envelope(consumes);
    if (c.logout) return { logout: true };
    if (c.error) result.usageError = c.error;
    else {
      const list = Array.isArray(c.data) ? c.data : [];
      result.usage = { cost: [{ currency: 'CNY', amount: sumConsumes(list, range) }] };
    }
  }
  return result;
}

/**
 * 在页面上下文调用同源控制台接口。
 * 鉴权：页面把 accessToken 存在 localStorage.token，请求需带 Authorization: Bearer <token>。
 * 响应包裹：{code: 0, data: ...}；未登录 HTTP 401 + {code:'error', message:'unauthorized'}。
 * 注意：本函数会被序列化后在页面里执行，不能引用外部函数。
 */
const FETCH_SCRIPT = async ({ startMs, endMs }) => {
  const readToken = () => {
    try { return localStorage.getItem('token') || ''; } catch (e) { return ''; }
  };
  const get = async (path, params) => {
    const url = new URL(path, location.origin);
    for (const [k, v] of Object.entries(params || {})) {
      if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v));
    }
    const headers = { Accept: 'application/json', 'X-Language': 'zh-CN' };
    const token = readToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    try {
      const res = await fetch(url.toString(), { method: 'GET', credentials: 'include', headers });
      let json = null;
      try { json = await res.json(); } catch (e) { /* ignore */ }
      return { status: res.status, json };
    } catch (e) {
      return { status: 0, json: null, error: String(e && e.message ? e.message : e) };
    }
  };
  const userInfo = await get('/api/v1/settings/user-info');
  if (!(userInfo.status === 200 && userInfo.json && Number(userInfo.json.code) === 0)) return { userInfo };
  const info = userInfo.json.data || {};
  // 当前组织：页面记住的最近组织（localStorage console-recent-organization，按 uid 映射）优先，否则第一个
  let recent = null;
  try { recent = JSON.parse(localStorage.getItem('console-recent-organization') || 'null'); } catch (e) { /* ignore */ }
  const entries = Array.isArray(info.organizations) ? info.organizations : [];
  const orgs = entries.map((it) => (it && it.organization ? it.organization : it)).filter((o) => o && o.id);
  const picked = (recent && info.uid && orgs.find((o) => o.id === recent[info.uid])) || orgs[0] || null;
  const oid = picked ? picked.id : '';
  if (!oid) return { userInfo, oid: '' };
  const [account, consumes] = await Promise.all([
    get(`/api/v1/organizations/${encodeURIComponent(oid)}/account`),
    get(`/api/v1/organizations/${encodeURIComponent(oid)}/consumes`, { date_type: 'daily', start: startMs, end: endMs }),
  ]);
  return { userInfo, oid, account, consumes };
};

function isLoginUrl(urlString) {
  try {
    const url = new URL(urlString);
    if (!/(^|\.)(kimi\.com|moonshot\.cn)$/.test(url.hostname)) return false;
    return /^\/(login|signin|sign-in|oauth)(\/|$)/i.test(url.pathname);
  } catch (e) {
    return false;
  }
}

function isAppUrl(urlString) {
  try {
    const url = new URL(urlString);
    return /(^|\.)(kimi\.com|moonshot\.cn)$/.test(url.hostname) && /^\/console(\/|$)/.test(url.pathname);
  } catch (e) {
    return false;
  }
}

/** pollProbe 探针 */
async function probe(page, ctx) {
  const url = page.url();
  if (isLoginUrl(url)) return { state: 'logout' };
  if (!isAppUrl(url)) return { state: 'pending' };
  const range = ctx && ctx.range ? ctx.range : computeRange('today');

  let res;
  try {
    res = await page.evaluate(FETCH_SCRIPT, { startMs: range.startMs, endMs: range.endMs });
  } catch (e) {
    return { state: 'pending' };
  }
  if (!res || !res.userInfo) return { state: 'pending' };

  if (isUnauthorized(res.userInfo) || isUnauthorized(res.account) || isUnauthorized(res.consumes)) {
    // 已登录但 access token 过期时，页面会用 refreshToken 自动续期并写回 localStorage；
    // 这里给几秒宽限再判未登录（未登录时页面会直接跳 /login，不会走到这里）
    const now = Date.now();
    if (!ctx.unauthSince) ctx.unauthSince = now;
    if (now - ctx.unauthSince < 6000) return { state: 'pending' };
    return { state: 'logout' };
  }
  ctx.unauthSince = 0;

  if (!ok(res.userInfo)) return { state: 'pending' };
  if (!res.oid) return { state: 'error', message: '未找到可用的组织（organizations 为空）' };
  if (!res.account) return { state: 'pending' };
  if (!ok(res.account)) {
    const e = envelope(res.account.json);
    if (e.logout) return { state: 'logout' };
    if (e.pending) return { state: 'pending' };
    return { state: 'error', message: `账户信息接口返回异常：${e.error || errMsg(res.account)}` };
  }

  try {
    const result = buildResult({
      userInfo: res.userInfo.json,
      account: res.account.json,
      consumes: res.consumes ? res.consumes.json : null,
      period: ctx && ctx.period,
      range,
    });
    if (result.logout) return { state: 'logout' };
    return { state: 'ok', result };
  } catch (e) {
    return { state: 'error', message: e.message };
  }
}

module.exports = {
  provider,
  logoutOrigins: ['https://platform.kimi.com/', 'https://platform.moonshot.cn/'],
  TZ_OFFSET_MS,
  MONEY_SCALE,
  toYuan,
  computeRange,
  normalizePeriod,
  envelope,
  sumConsumes,
  buildResult,
  isUnauthorized,
  ok,
  errMsg,
  isLoginUrl,
  isAppUrl,
  probe,
  FETCH_SCRIPT,
};
