'use strict';

const { num, round } = require('../util');

/**
 * WorkBuddy（个人中心 → 套餐用量）
 * 页面：https://www.workbuddy.cn/profile/plans-usage
 *
 * 数据来源（与页面同一套接口，登录态是页面 Cookie session，页面内同源 fetch 自动带上）：
 *   POST /billing/meter/get-user-resource-summary        套餐概览：TotalCredits、CreditGroups、SubscriptionPackageCode
 *   POST /billing/meter/get-user-resource-paid-packages  已购套餐 / 加购积分包（Accounts）
 *   POST /billing/meter/get-user-resource-free-packages  平台赠送积分包（Accounts）
 *
 * 页面展示口径（对照前端源码）：
 *   可用积分     = summary.TotalCredits（缺失时用各组剩余之和兜底）
 *   总额度       = CreditGroups 各 Kind 的 CycleTotalCapacity 之和
 *   套餐基础积分 = CreditGroups[Kind=plan_base].CycleRemainCapacity
 *   套餐赠送积分 = CreditGroups[Kind=plan_bonus].CycleRemainCapacity（有总量时才展示）
 *   购买积分     = CreditGroups[Kind=addon].CycleRemainCapacity
 *   平台奖励积分 = CreditGroups[Kind=benefit].CycleRemainCapacity
 *   模型专属积分 = CreditGroups[Kind=model_exclusive].CycleRemainCapacity（有总量时才展示）
 */
const provider = {
  id: 'workbuddy',
  label: 'WorkBuddy',
  url: 'https://www.workbuddy.cn/profile/plans-usage',
  loginUrl: 'https://www.workbuddy.cn/login/?platform=usercenter&state=0&redirect_uri=https%3A%2F%2Fwww.workbuddy.cn%2Fprofile%2Fplans-usage',
  host: 'workbuddy.cn',
  supportsPeriod: false,
  loginHint: '在浏览器窗口中登录 WorkBuddy（微信扫码或手机号），登录成功后会自动检测。',
};

const GROUP_LABELS = {
  plan_base: '套餐基础积分',
  plan_bonus: '套餐赠送积分',
  addon: '购买积分',
  benefit: '平台奖励积分',
  model_exclusive: '模型专属积分',
};
const GROUP_ORDER = ['plan_base', 'plan_bonus', 'addon', 'benefit', 'model_exclusive'];

// 套餐包代码 -> 页面上的套餐名称（对照前端枚举 EEe.tier）
const PACKAGE_TIERS = {
  TCACA_code_002_AkiJS3ZHF5: '标准版',
  TCACA_code_003_FAnt7lcmRT: '标准版',
  TCACA_code_023_4xbGhMrE6q: '青春版',
  TCACA_code_026_BaESVICNoi: '高级版',
  TCACA_code_027_0FCGVA6vSa: '旗舰版',
  TCACA_code_043_6oIkxT7Z0S: 'Buddy One VIP',
  TCACA_code_008_cfWoLwvjU4: '体验版',
  TCACA_code_001_PqouKr6QWV: '体验版',
  TCACA_code_035_ArVxJcGDsm: '体验版',
  TCACA_code_039_KRcQj7wUat: '体验版',
  TCACA_code_040_mi9rCYg46x: '体验版',
};

/** 归一化接口返回：兼容 {code,data} 与 {data:{code,data}} 两种包裹 */
function unwrap(body) {
  if (!body || typeof body !== 'object') return null;
  let c = body;
  if (c.code === undefined && c.data && typeof c.data === 'object' && !Array.isArray(c.data)
    && (c.data.code !== undefined || (c.data.data && typeof c.data.data === 'object'))) {
    c = c.data;
  }
  const hasEnvelope = typeof c.code === 'number' || Object.prototype.hasOwnProperty.call(c, 'code');
  const payload = hasEnvelope && c.data && typeof c.data === 'object' && !Array.isArray(c.data) ? c.data : c;
  if (typeof c.code === 'number') return { code: c.code, msg: c.msg || '', payload };
  // 裸 payload（没有 code 字段）：只有看起来像资源数据时才接受
  if (Array.isArray(payload.CreditGroups) || Array.isArray(payload.Packages) || Array.isArray(payload.Accounts)) {
    return { code: 0, msg: '', payload };
  }
  return null;
}

function isUnauthorized(resp) {
  if (!resp) return false;
  if (resp.status === 401 || resp.status === 403) return true;
  const json = resp.json;
  // 网关 401 的响应体是 {data:{msg}, error:"invalid_token", error_description}，没有 code 字段
  if (json && typeof json === 'object') {
    const text = JSON.stringify(json);
    if (/invalid_token|session expired or invalid|登录态已失效|请重新登录/i.test(text)) return true;
  }
  const u = unwrap(json);
  if (!u) return false;
  return u.code === 401 || u.code === 1001;
}

function toMs(raw) {
  const s = String(raw).trim();
  if (/^\d{10}$/.test(s)) return Number(s) * 1000;
  if (/^\d{13}$/.test(s)) return Number(s);
  const d = new Date(s.replace(' ', 'T'));
  return Number.isNaN(d.getTime()) ? 0 : d.getTime();
}

function formatExpire(raw) {
  if (raw === null || raw === undefined || raw === '') return '';
  const s = String(raw).trim();
  const ms = toMs(s);
  if (!ms) return s;
  const d = new Date(ms);
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function normalizeAccounts(resp) {
  const u = unwrap(resp);
  if (!u || u.code !== 0) return [];
  const list = u.payload && Array.isArray(u.payload.Accounts) ? u.payload.Accounts : [];
  return list.filter((a) => a && typeof a === 'object');
}

function pickPlan(summaryData, accounts) {
  const code = String(summaryData.SubscriptionPackageCode || '');
  let planName = code && PACKAGE_TIERS[code] ? PACKAGE_TIERS[code] : '';
  let expireRaw = '';
  // 优先取与订阅代码匹配的账号记录
  const pick = (list) => {
    if (list.length === 0) return null;
    const valid = list.filter((a) => a.Status === undefined || Number(a.Status) === 0);
    const pool = valid.length > 0 ? valid : list;
    const sorted = pool.slice().sort((a, b) => toMs(b.DeductionEndTime || b.ExpiredTime || b.CycleEndTime || 0) - toMs(a.DeductionEndTime || a.ExpiredTime || a.CycleEndTime || 0));
    return sorted[0];
  };
  let matched = code ? accounts.filter((a) => String(a.PackageCode || '') === code) : [];
  let top = pick(matched);
  if (!top) {
    // 付费套餐（PackageCode 不在赠品/平台奖励范围内）中取有效期最长的
    const paidLike = accounts.filter((a) => a.PackageCode && !String(a.PackageCode).includes('code_006') && !String(a.PackageCode).includes('code_007'));
    top = pick(paidLike);
  }
  if (top) {
    if (!planName && top.PackageName) planName = String(top.PackageName).trim();
    expireRaw = top.DeductionEndTime || top.ExpiredTime || top.CycleEndTime || '';
  }
  return { planName, expireAt: formatExpire(expireRaw) };
}

/** 把三份接口响应整理成标准结果 */
function buildResult({ summary, paid, free }) {
  const sum = unwrap(summary);
  if (!sum) throw new Error('套餐概览接口返回空响应');
  if (sum.code !== 0) throw new Error(`套餐概览接口返回异常：${sum.msg || 'code=' + sum.code}`);
  const data = sum.payload || {};
  const groups = Array.isArray(data.CreditGroups) ? data.CreditGroups : [];

  const remainByKind = {};
  const totalByKind = {};
  for (const g of groups) {
    if (!g || typeof g !== 'object') continue;
    const kind = String(g.Kind || '');
    if (!kind) continue;
    remainByKind[kind] = (remainByKind[kind] || 0) + num(g.CycleRemainCapacity, 0);
    totalByKind[kind] = (totalByKind[kind] || 0) + num(g.CycleTotalCapacity, 0);
  }

  const breakdown = [];
  for (const kind of GROUP_ORDER) {
    const remain = remainByKind[kind] || 0;
    const total = totalByKind[kind] || 0;
    if (kind === 'plan_bonus' && total <= 0) continue; // 页面：有赠送总量时才展示
    if (kind === 'model_exclusive' && total <= 0) continue; // 页面：有模型专属总量时才展示
    if (kind === 'plan_base') {
      breakdown.push({ key: kind, label: GROUP_LABELS[kind], value: round(remain, 2), total: round(total, 2) });
      continue;
    }
    if (kind === 'addon' || kind === 'benefit' || remain > 0 || total > 0) {
      breakdown.push({ key: kind, label: GROUP_LABELS[kind], value: round(remain, 2), total: round(total, 2) });
    }
  }
  for (const kind of Object.keys(remainByKind)) {
    if (GROUP_LABELS[kind]) continue;
    breakdown.push({ key: kind, label: kind, value: round(remainByKind[kind] || 0, 2), total: round(totalByKind[kind] || 0, 2) });
  }

  const hasTotalCredits = data.TotalCredits !== undefined && data.TotalCredits !== null && data.TotalCredits !== '';
  const available = round(hasTotalCredits ? num(data.TotalCredits) : breakdown.reduce((s, b) => s + b.value, 0), 2);
  const capacity = round(breakdown.reduce((s, b) => s + b.total, 0), 2);
  const accounts = [...normalizeAccounts(paid), ...normalizeAccounts(free)];
  const { planName, expireAt } = pickPlan(data, accounts);

  return {
    provider: 'workbuddy',
    kind: 'credits',
    unit: '积分',
    available,
    capacity,
    breakdown,
    planName,
    expireAt,
  };
}

/** 在页面里用同源 fetch 调用三个接口（POST {}，Cookie session 自动带上） */
const FETCH_SCRIPT = async () => {
  const post = async (path) => {
    try {
      const res = await fetch(path, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Client-Platform': 'web' },
        body: '{}',
      });
      let json = null;
      try { json = await res.json(); } catch (e) { /* ignore */ }
      return { status: res.status, json };
    } catch (e) {
      return { status: 0, json: null, error: String(e && e.message ? e.message : e) };
    }
  };
  const summary = await post('/billing/meter/get-user-resource-summary');
  if (summary.status !== 200 || !summary.json) return { summary };
  const paid = await post('/billing/meter/get-user-resource-paid-packages');
  const free = await post('/billing/meter/get-user-resource-free-packages');
  return { summary, paid, free };
};

/** 登录检测（任意 workbuddy.cn 页面均可执行） */
const LOGIN_CHECK = async () => {
  try {
    const res = await fetch('/billing/meter/get-user-resource-summary', {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Client-Platform': 'web' },
      body: '{}',
    });
    if (res.status !== 200) return { ok: false };
    const json = await res.json().catch(() => null);
    return { ok: !!(json && json.code === 0) };
  } catch (e) {
    return { ok: false };
  }
};

function isLoginUrl(urlString) {
  try {
    const url = new URL(urlString);
    if (!/(^|\.)workbuddy\.cn$/.test(url.hostname)) return false;
    return /^\/(login|signin|sign-in)(\/|$)/i.test(url.pathname) || url.hostname === 'login.workbuddy.cn';
  } catch (e) {
    return false;
  }
}

function isAppUrl(urlString) {
  try {
    const url = new URL(urlString);
    return /(^|\.)workbuddy\.cn$/.test(url.hostname) && /^\/profile\/plans-usage\/?$/.test(url.pathname);
  } catch (e) {
    return false;
  }
}

/** pollProbe 探针：页面在 LoginRequired -> 已登录且拿到数据 */
async function probe(page, ctx) {
  const url = page.url();
  if (isLoginUrl(url)) return { state: 'logout' };
  if (!isAppUrl(url)) return { state: 'pending' };

  let res;
  try {
    res = await page.evaluate(FETCH_SCRIPT);
  } catch (e) {
    return { state: 'pending' };
  }
  if (!res || !res.summary) return { state: 'pending' };
  if (isUnauthorized(res.summary)) return { state: 'logout' };
  if (res.summary.status !== 200 || !res.summary.json) return { state: 'pending' };
  const sum = unwrap(res.summary.json);
  if (!sum) return { state: 'pending' };
  if (sum.code !== 0) {
    return { state: 'error', message: `套餐概览接口返回异常：${sum.msg || 'code=' + sum.code}` };
  }
  try {
    const result = buildResult({
      summary: res.summary.json,
      paid: res.paid && res.paid.json,
      free: res.free && res.free.json,
    });
    return { state: 'ok', result };
  } catch (e) {
    return { state: 'error', message: e.message };
  }
}

module.exports = {
  provider,
  buildResult,
  unwrap,
  isUnauthorized,
  isLoginUrl,
  isAppUrl,
  probe,
  FETCH_SCRIPT,
  LOGIN_CHECK,
  PACKAGE_TIERS,
  formatExpire,
  pickPlan,
};
