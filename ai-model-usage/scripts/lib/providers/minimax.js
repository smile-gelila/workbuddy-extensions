'use strict';

const { num, round } = require('../util');

/**
 * MiniMax 开放平台（控制台 → 套餐用量）
 * 页面：https://platform.minimax.cn/console/usage
 *
 * 数据来源（控制台同一套接口；接口域名为 www.minimax.cn，CORS 已放行 platform.minimax.cn 来源）：
 *   GET https://www.minimax.cn/backend/group/list          登录态 / 空间列表（is_default=true 为个人空间）
 *   GET https://www.minimax.cn/backend/account/token_plan/remains_percent      订阅配额（5h 限额 / 周限额 / 视频赠送）
 *   GET https://www.minimax.cn/backend/account/token_plan_credit               积分余额（balance_breakdown）
 *   GET https://www.minimax.cn/backend/account/token_plan/usage_overview?period=day|7d|30d  用量概览
 *   GET https://www.minimax.cn/v1/api/openplatform/charge/combo/cycle_audio_resource_package?biz_line=2&cycle_type=1&resource_package_type=7  当前订阅
 * /backend/* 请求需带 X-Group-Id 头（当前空间 group_id）。
 *
 * 口径（对照前端源码）：
 *   积分余额 = token_plan_credit.balance_breakdown.total_balance（缺省 remaining_credits）
 *   buckets: source 0 其他积分 / 1 订阅积分 / 2 充值积分 / 3 赠送积分 / 4 团队共享池
 *   5h 限额、周限额：页面 queryPercent 直接读"已用百分比" current_interval_used_percent / current_weekly_used_percent，
 *   总额度读 current_interval_total_percent / current_weekly_total_percent（缺失或 <=0 按 100）；
 *   页面"总额度 X% · 已用 Y%"即这两个值。旧接口只有 *_remaining_percent 时按 100 - 剩余 兼容
 *   视频赠送：current_interval_total_count / current_interval_usage_count（仅视频模型存在且总量 > 0 时展示）
 *   usage_overview：period 参数为 day / 7d / 30d（today 会 invalid params 2013）；
 *   language_model_token、cache_hit_percent、image_count、speech_char_count、video_count
 */
const logoutOrigins = ['https://platform.minimax.cn/console/usage', 'https://www.minimax.cn/'];

const provider = {
  id: 'minimax',
  label: 'MiniMax',
  url: 'https://platform.minimax.cn/console/usage',
  loginUrl: 'https://platform.minimax.cn/console/usage',
  host: 'minimax.cn',
  supportsPeriod: true,
  periods: ['today', '7d', '30d'],
  loginHint: '在浏览器窗口中登录 MiniMax 开放平台，登录成功并进入平台后会自动检测。',
};

const API_BASE = 'https://www.minimax.cn';
const SOURCE_LABELS = { 0: '其他积分', 1: '订阅积分', 2: '充值积分', 3: '赠送积分', 4: '团队共享池' };
const COMBO_PATH = '/v1/api/openplatform/charge/combo/cycle_audio_resource_package';
const COMBO_PARAMS = { biz_line: 2, cycle_type: 1, resource_package_type: 7 };

function baseResp(json) {
  return (json && json.base_resp) || null;
}

function isUnauthorized(resp) {
  if (!resp) return false;
  if (resp.status === 401) return true;
  const br = baseResp(resp.json);
  return !!br && Number(br.status_code) === 1004;
}

function ok(resp) {
  if (!resp || resp.status !== 200 || !resp.json) return false;
  const br = baseResp(resp.json);
  return !br || Number(br.status_code) === 0;
}

function errMsg(resp) {
  if (!resp) return '无响应';
  const br = baseResp(resp.json);
  if (br && br.status_msg) return `${br.status_msg}（${br.status_code}）`;
  if (resp.error) return resp.error;
  if (resp.status === 0) return '请求被拦截或网络异常';
  return `HTTP ${resp.status}`;
}

/** 时间戳归一化为毫秒（接口返回秒或毫秒都兼容） */
function toMs(v) {
  if (v === null || v === undefined || v === '') return 0;
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return 0;
  return n > 1e12 ? n : n * 1000;
}

/** 解析百分比字段（数字或 "xx%" 字符串），无法解析返回 null */
function rawPct(v) {
  if (v === null || v === undefined || v === '') return null;
  const n = typeof v === 'number' ? v : Number(String(v).replace(/%/g, '').trim());
  return Number.isFinite(n) ? n : null;
}

/** 已用百分比：对照页面源码，缺失/非法按 0 处理 */
function usedPct(v) {
  const n = rawPct(v);
  return n === null ? 0 : Math.max(0, n);
}

/** 总额度百分比：对照页面源码，缺失或 <= 0 按 100 处理 */
function totalPct(v) {
  const n = rawPct(v);
  return n !== null && n > 0 ? n : 100;
}

/** 解析配额（remains_percent 响应） */
function parseQuotas(json) {
  const list = Array.isArray(json && json.model_remains) ? json.model_remains : [];
  if (list.length === 0) return [];
  const isVideo = (name) => /video/i.test(String(name || ''));
  // 主配额取非视频模型：优先 general，否则取第一个非视频模型，最后兜底第一条（页面同款逻辑）
  const main = list.find((m) => m && m.model_name === 'general')
    || list.find((m) => m && !isVideo(m.model_name))
    || list[0];
  const quotas = [];
  if (main) {
    // 页面 queryPercent：已用直接读 *_used_percent，总额度读 *_total_percent；
    // 旧版接口只给 *_remaining_percent 时按 100 - 剩余 兼容
    const usedOf = (usedKey, remainKey) => {
      const usedRaw = rawPct(main[usedKey]);
      if (usedRaw !== null) return Math.max(0, usedRaw);
      const remain = rawPct(main[remainKey]);
      if (remain !== null) return Math.max(0, 100 - remain);
      return 0;
    };
    const whole = (v) => Math.round(v);
    quotas.push({
      key: 'fiveHour', label: '5h 限额',
      total: whole(totalPct(main.current_interval_total_percent)),
      used: whole(usedOf('current_interval_used_percent', 'current_interval_remaining_percent')),
      unlimited: Number(main.current_interval_status) === 3,
      resetAt: toMs(main.end_time),
    });
    quotas.push({
      key: 'weekly', label: '周限额',
      total: whole(totalPct(main.current_weekly_total_percent)),
      used: whole(usedOf('current_weekly_used_percent', 'current_weekly_remaining_percent')),
      unlimited: Number(main.current_weekly_status) === 3,
      resetAt: toMs(main.weekly_end_time),
    });
  }
  // 视频赠送：仅当存在视频模型且总量 > 0；对照页面源码：used = max(0, total - current_interval_usage_count)
  const video = list.find((m) => m && isVideo(m.model_name) && num(m.current_interval_total_count, 0) > 0);
  if (video) {
    const total = num(video.current_interval_total_count, 0);
    const remain = num(video.current_interval_usage_count, 0);
    quotas.push({
      key: 'video', label: '视频赠送',
      total, used: Math.max(0, total - remain),
      unlimited: Number(video.current_interval_status) === 3,
      resetAt: toMs(video.end_time),
    });
  }
  return quotas;
}

/** 解析积分余额 */
function parseCredit(json) {
  const breakdown = json && json.balance_breakdown && typeof json.balance_breakdown === 'object' ? json.balance_breakdown : null;
  const totalRaw = breakdown && breakdown.total_balance !== undefined && breakdown.total_balance !== null
    ? breakdown.total_balance
    : (json ? json.remaining_credits : undefined);
  const total = totalRaw === undefined || totalRaw === null ? null : num(totalRaw, 0);
  const rawBuckets = breakdown && Array.isArray(breakdown.buckets) ? breakdown.buckets : [];
  const buckets = rawBuckets.map((b) => {
    const source = num(b.source, 0);
    return { source, label: SOURCE_LABELS[source] || `其他积分(${b.source})`, balance: num(b.balance, 0) };
  });
  return {
    total: total === null ? null : round(total, 2),
    remainingCredits: json && json.remaining_credits !== undefined ? num(json.remaining_credits, 0) : null,
    buckets,
    fallbackEnabled: typeof (json && json.token_plan_credit_fallback_enabled) === 'boolean' ? json.token_plan_credit_fallback_enabled : null,
    creditFirstForHighCost: typeof (json && json.enable_credit_first_for_high_cost) === 'boolean' ? json.enable_credit_first_for_high_cost : null,
  };
}

/** 解析用量概览 */
function parseOverview(json, period) {
  const data = json && typeof json === 'object' ? json : {};
  const hit = data.cache_hit_percent;
  const hitNum = hit === undefined || hit === null || hit === '' ? NaN : Number(String(hit).replace(/%/g, ''));
  return {
    period,
    tokens: num(data.language_model_token, 0),
    cacheHitPercent: Number.isFinite(hitNum) ? round(hitNum, 2) : null,
    imageCount: num(data.image_count, 0),
    speechCharCount: num(data.speech_char_count, 0),
    videoCount: num(data.video_count, 0),
  };
}

/** 解析当前订阅（两个接口字段略有差异，做兼容） */
function parseSubscription(overviewJson, subscriptionJson) {
  const subs = [];
  if (overviewJson && overviewJson.current_subscribe && typeof overviewJson.current_subscribe === 'object') subs.push(overviewJson.current_subscribe);
  if (subscriptionJson && subscriptionJson.current_subscribe && typeof subscriptionJson.current_subscribe === 'object') subs.push(subscriptionJson.current_subscribe);
  for (const s of subs) {
    const id = s.current_subscribe_combo_id || s.curr_subscribe_combo_id;
    const title = s.current_subscribe_title || s.current_combo_title || s.combo_title || '';
    if (id) return { planName: String(title || ''), subscribed: true, expireAt: toMs(s.current_subscribe_end_time_ts || s.current_subscribe_end_time) };
  }
  const first = subs[0];
  if (first) {
    const title = first.current_subscribe_title || first.current_combo_title || first.combo_title || '';
    return { planName: String(title || ''), subscribed: false, expireAt: toMs(first.current_subscribe_end_time_ts || first.current_subscribe_end_time) };
  }
  return { planName: '', subscribed: false, expireAt: 0 };
}

function normalizePeriod(period) {
  return period === '7d' || period === '30d' ? period : 'today';
}

/** 把接口响应整理成标准结果 */
function buildResult({ groups, remains, credit, overview, subscription, period = 'today' }) {
  // 登录态：任一接口 401/1004 都视为未登录
  if (isUnauthorized(groups) || isUnauthorized(remains) || isUnauthorized(credit)) return { logout: true };

  const errors = [];
  // 三个接口里任何一个业务失败都不让整次查询失败：能拿到几项展示几项，缺失项在 partialErrors 里说明
  let creditInfo = { total: null, remainingCredits: null, buckets: [], fallbackEnabled: null, creditFirstForHighCost: null };
  if (ok(credit)) creditInfo = parseCredit(credit.json);
  else errors.push(`积分余额：${errMsg(credit)}`);

  let quotas = [];
  if (ok(remains)) quotas = parseQuotas(remains.json);
  else errors.push(`订阅配额：${errMsg(remains)}`);

  let usage = null;
  if (ok(overview)) usage = parseOverview(overview.json, normalizePeriod(period));
  else errors.push(`用量概览：${errMsg(overview)}`);

  const plan = parseSubscription(ok(overview) ? overview.json : null, ok(subscription) ? subscription.json : null);

  const result = {
    provider: 'minimax',
    kind: 'quota',
    period: normalizePeriod(period),
    credits: creditInfo,
    quotas,
    usage,
    planName: plan.planName,
    subscribed: plan.subscribed,
    expireAt: plan.expireAt || 0,
  };
  if (errors.length) result.partialErrors = errors;
  return result;
}

/** 一个数据都没拿到（积分/配额/用量全失败）才算查询失败 */
function hasAnyData(result) {
  if (!result) return false;
  return result.credits.total !== null || result.quotas.length > 0 || result.usage !== null;
}

/**
 * 在页面上下文发请求。页面域名 platform.minimax.cn，接口域名 www.minimax.cn：
 * 跨域请求需 credentials: include（Cookie 自动带），CORS 已允许 platform 来源；
 * 若被页面 CSP / 网络策略拦截（status=0），调用方会改用页面内直接导航到接口域名的方式重试。
 */
const FETCH_SCRIPT = async ({ period, groupId }) => {
  const base = 'https://www.minimax.cn';
  const get = async (path, params, headers) => {
    const url = new URL(path, base);
    for (const [k, v] of Object.entries(params || {})) {
      if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v));
    }
    try {
      const res = await fetch(url.toString(), {
        method: 'GET',
        credentials: 'include',
        headers: Object.assign({ Accept: 'application/json' }, headers || {}),
      });
      let json = null;
      try { json = await res.json(); } catch (e) { /* ignore */ }
      return { status: res.status, json };
    } catch (e) {
      return { status: 0, json: null, error: String(e && e.message ? e.message : e) };
    }
  };
  // 注意：本函数会被序列化后在页面里执行，不能引用外部函数，只能使用函数体内定义的逻辑
  const unauth = (r) => !!r && (r.status === 401 || (r.json && r.json.base_resp && Number(r.json.base_resp.status_code) === 1004));
  const out = {};
  if (groupId) {
    out.groupId = groupId;
  } else {
    out.groups = await get('/backend/group/list');
    if (unauth(out.groups)) return { groups: out.groups };
    out.groupId = extractDefaultGroupId(out.groups.json);
    if (!out.groupId) return { groups: out.groups };
  }
  const gh = { 'X-Group-Id': String(out.groupId) };
  const [remains, credit] = await Promise.all([
    get('/backend/account/token_plan/remains_percent', null, gh),
    get('/backend/account/token_plan_credit', null, gh),
  ]);
  out.remains = remains;
  out.credit = credit;
  if (unauth(remains) || unauth(credit)) return out;
  // 页面「当日 / 近 7 天 / 近 30 天」对应接口参数 day / 7d / 30d（today 不是合法值，会返回 invalid params 2013）
  const apiPeriod = period === '7d' || period === '30d' ? period : 'day';
  const [overview, subscription] = await Promise.all([
    get('/backend/account/token_plan/usage_overview', { period: apiPeriod }, gh),
    get('/v1/api/openplatform/charge/combo/cycle_audio_resource_package', { biz_line: 2, cycle_type: 1, resource_package_type: 7 }, gh),
  ]);
  out.overview = overview;
  out.subscription = subscription;
  return out;

  function extractDefaultGroupId(json) {
    try {
      const list = json && (Array.isArray(json.groups) ? json.groups : (json.data && Array.isArray(json.data.groups) ? json.data.groups : []));
      const def = list.find((g) => g && (g.is_default === true || g.is_default === 1)) || list[0];
      return def ? def.group_id : '';
    } catch (e) {
      return '';
    }
  }
};

/** 备用通道：直接在本页 iframe / 页面导航到 www.minimax.cn/backend/... 读取 JSON（用于页面 CSP 拦截跨域 fetch 的情况） */
function apiUrl(path, params, groupId) {
  const url = new URL(path, API_BASE);
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v));
  }
  if (groupId) url.searchParams.set('__group_id', String(groupId));
  return url.toString();
}

function isLoginUrl(urlString) {
  try {
    const url = new URL(urlString);
    if (/account\.minimax\.cn$/.test(url.hostname)) return true;
    if (!/(^|\.)minimax\.(cn|com)$/.test(url.hostname)) return false;
    return /login|signin|sign-in|oauth2/i.test(url.pathname);
  } catch (e) {
    return false;
  }
}

function isAppUrl(urlString) {
  try {
    const url = new URL(urlString);
    return /(^|\.)minimax\.(cn|com)$/.test(url.hostname) && /^\/(console|m-plan)/.test(url.pathname);
  } catch (e) {
    return false;
  }
}

/** pollProbe 探针：登录后可能停留在 /console 首页，任意 console 页面都可用同源接口判断登录态 */
async function probe(page, ctx) {
  const url = page.url();
  if (isLoginUrl(url)) return { state: 'logout' };
  if (!isAppUrl(url)) return { state: 'pending' };

  let res;
  try {
    res = await page.evaluate(FETCH_SCRIPT, { period: ctx.period, groupId: ctx.groupId || '' });
  } catch (e) {
    return { state: 'pending' };
  }
  if (!res) return { state: 'pending' };
  if (isUnauthorized(res.groups) || isUnauthorized(res.remains) || isUnauthorized(res.credit)) return { state: 'logout' };
  // 跨域被拦截（CSP/网络）：group 列表请求都没发出去，继续等页面自己稳定
  if (res.groups && res.groups.status === 0 && !res.groupId) return { state: 'pending' };
  if (res.groupId && ctx.onGroupId) ctx.onGroupId(res.groupId);
  if (!res.groupId && res.groups && res.groups.status === 200 && res.groups.json && res.groups.json.base_resp && Number(res.groups.json.base_resp.status_code) !== 0) {
    const code = Number(res.groups.json.base_resp.status_code);
    if (code === 1004) return { state: 'logout' };
    return { state: 'error', message: `空间列表接口异常：${res.groups.json.base_resp.status_msg || code}` };
  }
  if (!res.groupId) {
    // 200 但没解析到 group：稍后重试
    if (res.groups && res.groups.status === 200) return { state: 'pending' };
    return { state: 'pending' };
  }
  if (!res.credit) return { state: 'pending' };
  // 各接口都在 200 或明确业务失败后才出结论；任何一个还在"空响应"就再等等
  const settled = (r) => r && (r.status === 200 || r.status === 0 || r.status >= 400);
  if (!settled(res.credit) || !settled(res.remains) || !settled(res.overview)) return { state: 'pending' };
  const result = buildResult({
    groups: res.groups,
    remains: res.remains,
    credit: res.credit,
    overview: res.overview,
    subscription: res.subscription,
    period: ctx.period,
  });
  if (result.logout) return { state: 'logout' };
  if (!hasAnyData(result)) {
    return { state: 'error', message: (result.partialErrors || ['接口均未返回数据']).join('；') };
  }
  return { state: 'ok', result };
}

module.exports = {
  provider,
  logoutOrigins,
  buildResult,
  hasAnyData,
  parseQuotas,
  parseCredit,
  parseOverview,
  parseSubscription,
  isUnauthorized,
  ok,
  isLoginUrl,
  isAppUrl,
  probe,
  apiUrl,
  FETCH_SCRIPT,
  API_BASE,
  COMBO_PATH,
  COMBO_PARAMS,
  SOURCE_LABELS,
};
