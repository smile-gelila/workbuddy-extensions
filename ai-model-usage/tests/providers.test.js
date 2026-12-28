'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');

const workbuddy = require('../scripts/lib/providers/workbuddy');
const deepseek = require('../scripts/lib/providers/deepseek');
const kimi = require('../scripts/lib/providers/kimi');
const minimax = require('../scripts/lib/providers/minimax');
const { renderResult } = require('../scripts/lib/display');
const util = require('../scripts/lib/util');

test('WorkBuddy: 对照截图数据（可用积分 8,989.9 / 11,681，四项拆分）', () => {
  const summary = {
    code: 0,
    data: {
      TotalCredits: 8989.9,
      SubscriptionPackageCode: 'TCACA_code_002_AkiJS3ZHF5',
      CreditGroups: [
        { Kind: 'plan_base', CycleRemainCapacity: '3785.24', CycleTotalCapacity: '5000' },
        { Kind: 'plan_bonus', CycleRemainCapacity: '5000', CycleTotalCapacity: '5000' },
        { Kind: 'addon', CycleRemainCapacity: '0', CycleTotalCapacity: '0' },
        { Kind: 'benefit', CycleRemainCapacity: '204.66', CycleTotalCapacity: '1681' },
      ],
    },
  };
  const paid = {
    code: 0,
    data: {
      Accounts: [
        { PackageCode: 'TCACA_code_002_AkiJS3ZHF5', PackageName: '标准版', Status: 0, DeductionEndTime: '2027-01-15 10:00:00' },
      ],
    },
  };
  const r = workbuddy.buildResult({ summary, paid, free: { code: 0, data: { Accounts: [] } } });
  assert.equal(r.available, 8989.9);
  assert.equal(r.capacity, 11681);
  assert.equal(r.planName, '标准版');
  const byKey = Object.fromEntries(r.breakdown.map((b) => [b.key, b.value]));
  assert.equal(byKey.plan_base, 3785.24);
  assert.equal(byKey.plan_bonus, 5000);
  assert.equal(byKey.addon, 0);
  assert.equal(byKey.benefit, 204.66);
  // 展示格式与截图一致
  const text = renderResult(r, { color: false, time: '2026-12-19 19:30:00' }).join('\n');
  assert.match(text, /可用积分/);
  assert.match(text, /8,989\.9/);
  assert.match(text, /11,681/);
  assert.match(text, /3,785\.24/);
  assert.match(text, /5,000/);
  assert.match(text, /204\.66/);
});

test('WorkBuddy: 兼容双层包裹 {data:{code,data}}，赠送积分为 0 总量时不展示', () => {
  const summary = {
    data: {
      code: 0,
      data: {
        TotalCredits: '100',
        CreditGroups: [
          { Kind: 'plan_base', CycleRemainCapacity: '100', CycleTotalCapacity: '100' },
          { Kind: 'plan_bonus', CycleRemainCapacity: '0', CycleTotalCapacity: '0' },
        ],
      },
    },
  };
  const r = workbuddy.buildResult({ summary });
  assert.equal(r.available, 100);
  assert.deepEqual(r.breakdown.map((b) => b.key), ['plan_base', 'addon', 'benefit']);
});

test('WorkBuddy: 401 / invalid_token 判定为未登录', () => {
  assert.equal(workbuddy.isUnauthorized({ status: 401, json: null }), true);
  assert.equal(workbuddy.isUnauthorized({ status: 200, json: { error: 'invalid_token', error_description: 'session expired or invalid' } }), true);
  assert.equal(workbuddy.isUnauthorized({ status: 200, json: { data: { msg: '登录态已失效，请重新登录' }, error: 'invalid_token' } }), true);
  assert.equal(workbuddy.isUnauthorized({ status: 200, json: { code: 0, data: { TotalCredits: 1, CreditGroups: [] } } }), false);
});

test('DeepSeek: 对照截图数据（充值余额 ¥51.40、累计消费 ¥78.59、今日 0 / 0 / 0）', () => {
  const summary = {
    code: 0,
    data: {
      biz_code: 0,
      biz_data: {
        normal_wallets: [{ balance: '51.40', currency: 'CNY', token_estimation: '1000' }],
        bonus_wallets: [{ balance: '0.00', currency: 'CNY' }],
        total_costs: [{ amount: '78.59', currency: 'CNY' }],
      },
    },
  };
  const amount = {
    code: 0,
    data: { biz_code: 0, biz_data: { start: 1, end: 2, bucket: 3600, series: [], function_series: [] } },
  };
  const cost = {
    code: 0,
    data: { biz_code: 0, biz_data: { start: 1, end: 2, bucket: 3600, data: [{ currency: 'CNY', series: [], function_series: [] }] } },
  };
  const r = deepseek.buildResult({ summary, amount, cost, period: 'today' });
  assert.deepEqual(r.balance, [{ currency: 'CNY', amount: 51.4 }]);
  assert.deepEqual(r.granted, []);
  assert.deepEqual(r.totalCost, [{ currency: 'CNY', amount: 78.59 }]);
  assert.equal(r.usage.requests, 0);
  assert.equal(r.usage.tokens, 0);
  const text = renderResult(r, { color: false, time: '2026-12-19 19:30:00' }).join('\n');
  assert.match(text, /¥51\.40 CNY/);
  assert.match(text, /¥78\.59 CNY/);
  assert.match(text, /¥0\.00 CNY/);
  assert.match(text, /0 次/);
});

test('DeepSeek: 汇总 tokens 与请求次数（含 cache hit/miss/response 与函数调用）', () => {
  const summary = {
    code: 0,
    data: {
      biz_data: {
        normal_wallets: [{ balance: '10', currency: 'CNY' }],
        bonus_wallets: [{ balance: '2.5', currency: 'CNY' }],
        total_costs: [{ amount: '5', currency: 'CNY' }],
      },
    },
  };
  const amount = {
    code: 0,
    data: {
      biz_data: {
        series: [
          { api_key: 'k1', model: 'deepseek-chat', buckets: [{ time: 1, usage: { PROMPT_CACHE_HIT_TOKEN: 100, PROMPT_CACHE_MISS_TOKEN: 20, RESPONSE_TOKEN: 30, REQUEST: 2 } }] },
          { api_key: 'k2', model: 'deepseek-reasoner', buckets: [{ time: 1, usage: { PROMPT_CACHE_HIT_TOKEN: 0, PROMPT_CACHE_MISS_TOKEN: 5, RESPONSE_TOKEN: 6, REQUEST: 1 } }] },
        ],
        function_series: [{ api_key: 'k1', model: 'search', unit: 'call', buckets: [{ time: 1, usage: { functionCall: 3 } }] }],
      },
    },
  };
  const cost = {
    code: 0,
    data: {
      biz_data: {
        data: [{ currency: 'CNY', series: [{ buckets: [{ cost: '0.10' }, { cost: '0.20' }] }], function_series: [{ buckets: [{ cost: '0.05' }] }] }],
      },
    },
  };
  const r = deepseek.buildResult({ summary, amount, cost, period: '7d' });
  assert.equal(r.usage.tokens, 161);
  assert.equal(r.usage.requests, 6); // 模型 2+1 次 + 函数调用 3 次
  assert.deepEqual(r.usage.cost, [{ currency: 'CNY', amount: 0.35 }]);
  assert.deepEqual(r.granted, [{ currency: 'CNY', amount: 2.5 }]);
});

test('DeepSeek: Token 失效业务码 40002/40003 判定为未登录', () => {
  assert.deepEqual(deepseek.parseSummary({ code: 40002, msg: 'Missing Token', data: null }), { logout: true });
  assert.deepEqual(deepseek.parseSummary({ code: 40003, msg: 'Invalid Token' }), { logout: true });
  assert.equal(deepseek.buildResult({ summary: { code: 40002 } }).logout, true);
  assert.equal(deepseek.buildResult({ summary: { code: 40003 } }).logout, true);
});

test('DeepSeek: 时间范围计算（东八区，今天 / 近 7 天）', () => {
  const now = new Date('2026-12-19T11:30:00.000Z'); // 北京时间 19:30
  const today = deepseek.computeRange('today', now, 28800);
  assert.equal(today.startSec, Date.UTC(2026, 11, 19, 0, 0, 0) / 1000 - 28800);
  assert.equal(today.endSec, Date.UTC(2026, 11, 20, 0, 0, 0) / 1000 - 28800);
  assert.equal(today.tzSec, 28800);
  assert.equal(today.endSec - today.startSec, 86400);
  const week = deepseek.computeRange('7d', now, 28800);
  assert.equal((week.endSec - week.startSec) / 86400, 7);
  // UTC 零点附近：北京时间已经是次日
  const lateUtc = new Date('2026-12-19T17:00:00.000Z'); // 北京时间 12-20 01:00
  const today2 = deepseek.computeRange('today', lateUtc, 28800);
  assert.equal(today2.startSec, Date.UTC(2026, 11, 20, 0, 0, 0) / 1000 - 28800);
});

test('DeepSeek: FETCH_SCRIPT 从 localStorage.userToken 读取令牌并附带 Authorization', async () => {
  const calls = [];
  const hadFetch = Object.prototype.hasOwnProperty.call(global, 'fetch');
  const prevFetch = global.fetch;
  const prevStorage = global.localStorage;
  const prevLocation = global.location;
  global.localStorage = { getItem: (k) => (k === 'userToken' ? JSON.stringify({ value: 'tok-123', __version: '1' }) : null) };
  global.location = { origin: 'https://platform.deepseek.com' };
  global.fetch = async (url, init) => {
    calls.push({ url: String(url), headers: init.headers });
    return { status: 200, json: async () => ({ code: 0, data: { biz_data: {} } }) };
  };
  try {
    const r = await deepseek.FETCH_SCRIPT({ startSec: 1, endSec: 2, tzSec: 28800 });
    assert.ok(r.summary);
    assert.equal(calls.length, 3);
    for (const c of calls) assert.equal(c.headers.Authorization, 'Bearer tok-123');
    assert.ok(calls[1].url.includes('/api/v0/usage/by_api_key/amount?start=1&end=2&tz=28800'));
  } finally {
    if (hadFetch) global.fetch = prevFetch; else delete global.fetch;
    if (prevStorage === undefined) delete global.localStorage; else global.localStorage = prevStorage;
    if (prevLocation === undefined) delete global.location; else global.location = prevLocation;
  }
});

test('Kimi: 对照页面截图（原始金额单位 1/100000 元：cur 5000000 + voucher_cur 1500000 -> 可用余额 ¥65.00；consumes data:null 按 0）', () => {
  const userInfo = { code: 0, data: { uid: 'u-1', organizations: [{ organization: { id: 'org-1' } }] } };
  const account = {
    code: 0,
    data: {
      cur: 5000000, voucher_cur: 1500000, acc: 5000000, voucher_acc: 1500000,
      voucher_expired: 0, use: 0, today_consume: 0,
    },
  };
  const r = kimi.buildResult({
    userInfo, account, consumes: { code: 0, data: null }, period: 'today',
    range: kimi.computeRange('today', new Date('2026-12-29T02:48:00+08:00')),
  });
  assert.deepEqual(r.available, [{ currency: 'CNY', amount: 65 }]);
  assert.deepEqual(r.balance, [{ currency: 'CNY', amount: 50 }]);
  assert.deepEqual(r.granted, [{ currency: 'CNY', amount: 15 }]);
  assert.equal(r.todayCost, 0);
  assert.deepEqual(r.totalCost, [{ currency: 'CNY', amount: 0 }]);
  assert.equal(r.totalRecharge, 50);
  assert.equal(r.giftedTotal, 15);
  assert.equal(r.giftedExpired, 0);
  assert.equal(r.frozen, 0);
  assert.deepEqual(r.usage, { cost: [{ currency: 'CNY', amount: 0 }] });
  const text = renderResult(r, { color: false, time: '2026-12-29 02:48:00' }).join('\n');
  assert.match(text, /可用余额\n  ¥65\.00 CNY/);
  assert.match(text, /充值余额\n  ¥50\.00 CNY/);
  assert.match(text, /赠送余额\n  ¥15\.00 CNY/);
  assert.match(text, /今日消费金额\n  ¥0\.00 CNY/);
  assert.match(text, /累计消费金额\n  ¥0\.00 CNY/);
  // 今日消费金额排在累计消费金额之前；今日不再重复展示「今日用量」区块
  assert.ok(text.indexOf('今日消费金额') > -1 && text.indexOf('今日消费金额') < text.indexOf('累计消费金额'));
  assert.doesNotMatch(text, /今日用量/);
});

test('Kimi: 账户资金与周期消费（可用余额 = 充值余额 + 赠送余额，consumes 汇总区间内金额）', () => {
  const userInfo = {
    code: 0,
    data: { uid: 'u-1', organizations: [{ organization: { id: 'org-1', group_id: 'free' }, role: 'admin' }] },
  };
  // 接口原始单位为 1/100000 元：1050000 -> 10.50 元
  const account = {
    code: 0,
    data: {
      cur: 1050000, voucher_cur: 250000, acc: 2000000, hold_amount: 0,
      voucher_acc: 500000, voucher_expired: 100000, use: 1234000, today_consume: 56000,
    },
  };
  const consumes = {
    code: 0,
    data: [
      { date: '2026-12-29', product_type: 'model_inference', product_model_id: 'kimi-k2', api_key_id: 'k1', amount: 30000 },
      { date: '2026-12-29', product_type: '$web_search', product_model_id: '$web_search', api_key_id: 'k1', amount: 6000 },
      { date: '2026-12-28', product_type: 'model_inference', product_model_id: 'kimi-k2', api_key_id: 'k1', amount: 50000 },
    ],
  };
  const now = new Date('2026-12-29T02:40:00+08:00');
  const r = kimi.buildResult({ userInfo, account, consumes, period: 'today', range: kimi.computeRange('today', now) });
  assert.equal(r.provider, 'kimi');
  assert.equal(r.kind, 'wallet');
  assert.equal(r.period, 'today');
  assert.deepEqual(r.available, [{ currency: 'CNY', amount: 13 }]);
  assert.deepEqual(r.balance, [{ currency: 'CNY', amount: 10.5 }]);
  assert.deepEqual(r.granted, [{ currency: 'CNY', amount: 2.5 }]);
  assert.deepEqual(r.totalCost, [{ currency: 'CNY', amount: 12.34 }]);
  assert.equal(r.totalRecharge, 20);
  assert.equal(r.giftedTotal, 5);
  assert.equal(r.giftedExpired, 1);
  assert.equal(r.frozen, 0);
  assert.equal(r.todayCost, 0.56);
  // 今日只汇总 12-29 的两条（0.30 + 0.06），不含 12-28 的 0.50
  assert.deepEqual(r.usage, { cost: [{ currency: 'CNY', amount: 0.36 }] });

  const week = kimi.buildResult({ userInfo, account, consumes, period: '7d', range: kimi.computeRange('7d', now) });
  assert.equal(week.usage.cost[0].amount, 0.86);

  const text = renderResult(r, { color: false, time: '2026-12-29 02:40:00' }).join('\n');
  assert.match(text, /Kimi/);
  assert.match(text, /可用余额/);
  assert.match(text, /¥13\.00 CNY/);
  assert.match(text, /充值余额/);
  assert.match(text, /¥10\.50 CNY/);
  assert.match(text, /赠送余额/);
  assert.match(text, /¥2\.50 CNY/);
  assert.match(text, /今日消费金额\n  ¥0\.56 CNY/);
  assert.match(text, /累计消费金额\n  ¥12\.34 CNY/);
  assert.ok(text.indexOf('今日消费金额') < text.indexOf('累计消费金额'));
  assert.doesNotMatch(text, /今日用量/);

  // 非今日周期：在下方追加周期用量块（近 7 天 = 0.86 元）
  const weekText = renderResult(week, { color: false, time: '2026-12-29 02:40:00' }).join('\n');
  assert.match(weekText, /── 近 7 天用量 ──/);
  assert.match(weekText, /消费金额\n  ¥0\.86 CNY/);
  assert.ok(weekText.indexOf('今日消费金额') < weekText.indexOf('累计消费金额'));
  assert.ok(weekText.indexOf('累计消费金额') < weekText.indexOf('── 近 7 天用量 ──'));
});

test('Kimi: 小额精度（最多 5 位小数，与页面一致）与 consumes 原始单位换算', () => {
  const account = {
    code: 0,
    data: { cur: 100000, voucher_cur: 0, use: 1234567, today_consume: 12345, hold_amount: 5000 },
  };
  const consumes = {
    code: 0,
    data: [{ date: '2026-12-29', amount: 30000 }, { date: '2026-12-29', amount: 6000 }],
  };
  const r = kimi.buildResult({
    userInfo: { code: 0, data: {} }, account, consumes, period: 'today',
    range: kimi.computeRange('today', new Date('2026-12-29T02:48:00+08:00')),
  });
  assert.equal(r.todayCost, 0.12345);
  assert.deepEqual(r.usage, { cost: [{ currency: 'CNY', amount: 0.36 }] });
  assert.equal(r.available[0].amount, 1);
  assert.equal(r.totalCost[0].amount, 12.34567);
  assert.equal(r.frozen, 0.05);
  const text = renderResult(r, { color: false, time: '2026-12-29 02:48:00' }).join('\n');
  assert.match(text, /今日消费金额\n  ¥0\.12345 CNY/);
  assert.match(text, /累计消费金额\n  ¥12\.34567 CNY/);
  assert.doesNotMatch(text, /赠送余额/);
  // 页面金额最小单位 0.00001 元
  assert.equal(kimi.MONEY_SCALE, 100000);
  assert.equal(kimi.toYuan(1), 0.00001);
});

test('Kimi: 时间范围按北京时间（UTC+8）切日（today / yesterday / 7d / 30d / thisMonth / lastMonth）', () => {
  const now = new Date('2026-12-29T02:40:00+08:00');
  const BJ = 8 * 3600 * 1000;
  const dayMs = 86400000;
  const today = kimi.computeRange('today', now);
  assert.equal(today.dateType, 'daily');
  assert.equal(today.startMs, Date.UTC(2026, 11, 29) - BJ);
  assert.equal(today.endMs, Date.UTC(2026, 11, 30) - BJ - 1);
  const y = kimi.computeRange('yesterday', now);
  assert.equal(y.startMs, Date.UTC(2026, 11, 28) - BJ);
  assert.equal(y.endMs, Date.UTC(2026, 11, 29) - BJ - 1);
  const week = kimi.computeRange('7d', now);
  assert.equal(week.startMs, Date.UTC(2026, 11, 23) - BJ);
  assert.equal(week.endMs - week.startMs + 1, 7 * dayMs);
  const month = kimi.computeRange('30d', now);
  assert.equal(month.startMs, Date.UTC(2026, 10, 30) - BJ);
  assert.equal(month.endMs - month.startMs + 1, 30 * dayMs);
  const thisMonth = kimi.computeRange('thisMonth', now);
  assert.equal(thisMonth.startMs, Date.UTC(2026, 11, 1) - BJ);
  assert.equal(thisMonth.endMs, Date.UTC(2026, 11, 30) - BJ - 1);
  const lastMonth = kimi.computeRange('lastMonth', now);
  assert.equal(lastMonth.startMs, Date.UTC(2026, 10, 1) - BJ);
  assert.equal(lastMonth.endMs, Date.UTC(2026, 11, 1) - BJ - 1);
  // UTC 零点附近：北京时间已经是次日
  const lateUtc = new Date('2026-12-29T17:00:00.000Z'); // 北京时间 12-30 01:00
  assert.equal(kimi.computeRange('today', lateUtc).startMs, Date.UTC(2026, 11, 30) - BJ);
  // 非法周期按 today
  assert.deepEqual(kimi.computeRange('1y', now), today);
});

test('Kimi: 401 / 业务码 401、20001 / code=error unauthorized 判定为未登录', () => {
  assert.equal(kimi.isUnauthorized({ status: 401, json: { code: 'error', message: 'unauthorized' } }), true);
  assert.equal(kimi.isUnauthorized({ status: 200, json: { code: 401 } }), true);
  assert.equal(kimi.isUnauthorized({ status: 200, json: { code: 20001, message: 'token expired' } }), true);
  assert.equal(kimi.isUnauthorized({ status: 200, json: { code: 0, data: {} } }), false);
  assert.equal(kimi.isUnauthorized({ status: 500, json: null }), false);
  assert.equal(kimi.buildResult({ userInfo: { code: 401, message: 'unauthorized' } }).logout, true);
  assert.equal(kimi.buildResult({ userInfo: { code: 'error', message: 'unauthorized' } }).logout, true);
  assert.equal(kimi.buildResult({ userInfo: { code: 0, data: {} }, account: { code: 20001 } }).logout, true);
  assert.equal(kimi.buildResult({
    userInfo: { code: 0, data: {} }, account: { code: 0, data: { cur: 1 } }, consumes: { code: 401 },
  }).logout, true);
});

test('Kimi: 消费明细接口失败时保留余额并标记 usageError；赠送余额为 0 不展示', () => {
  const userInfo = { code: 0, data: { uid: 'u', organizations: [{ organization: { id: 'o' } }] } };
  const account = { code: 0, data: { cur: 100000, voucher_cur: 0, use: 300000 } };
  const r = kimi.buildResult({ userInfo, account, consumes: { code: '500', message: 'server error' }, period: 'today' });
  assert.deepEqual(r.available, [{ currency: 'CNY', amount: 1 }]);
  assert.deepEqual(r.balance, [{ currency: 'CNY', amount: 1 }]);
  assert.deepEqual(r.granted, []);
  assert.equal(r.usage, null);
  assert.match(r.usageError, /server error/);
  const text = renderResult(r, { color: false, time: '2026-12-29 02:40:00' }).join('\n');
  assert.match(text, /用量数据获取失败/);
  assert.doesNotMatch(text, /赠送余额/);
});

test('Kimi: FETCH_SCRIPT 读取 localStorage.token 并附带 Authorization，按组织调用 account 与 consumes', async () => {
  const calls = [];
  const hadFetch = Object.prototype.hasOwnProperty.call(global, 'fetch');
  const prevFetch = global.fetch;
  const prevStorage = global.localStorage;
  const prevLocation = global.location;
  global.localStorage = {
    getItem: (k) => {
      if (k === 'token') return 'tok-abc';
      // 记住的最近组织优先于第一个组织
      if (k === 'console-recent-organization') return JSON.stringify({ 'u-1': 'org-2' });
      return null;
    },
  };
  global.location = { origin: 'https://platform.kimi.com' };
  global.fetch = async (url, init) => {
    calls.push({ url: String(url), headers: init.headers });
    const u = String(url);
    if (u.includes('/v1/settings/user-info')) {
      return { status: 200, json: async () => ({ code: 0, data: { uid: 'u-1', organizations: [{ organization: { id: 'org-1' } }, { organization: { id: 'org-2' } }] } }) };
    }
    if (u.includes('/account')) return { status: 200, json: async () => ({ code: 0, data: { cur: 1 } }) };
    return { status: 200, json: async () => ({ code: 0, data: [] }) };
  };
  try {
    const r = await kimi.FETCH_SCRIPT({ startMs: 1000, endMs: 2000 });
    assert.equal(r.oid, 'org-2');
    assert.equal(calls.length, 3);
    for (const c of calls) assert.equal(c.headers.Authorization, 'Bearer tok-abc');
    assert.ok(calls[0].url.endsWith('/api/v1/settings/user-info'));
    assert.ok(calls[1].url.includes('/api/v1/organizations/org-2/account'));
    assert.ok(calls[2].url.includes('/api/v1/organizations/org-2/consumes?date_type=daily&start=1000&end=2000'));
  } finally {
    if (hadFetch) global.fetch = prevFetch; else delete global.fetch;
    if (prevStorage === undefined) delete global.localStorage; else global.localStorage = prevStorage;
    if (prevLocation === undefined) delete global.location; else global.location = prevLocation;
  }
});

test('Kimi: 登录页与平台页 URL 判断', () => {
  assert.equal(kimi.isLoginUrl('https://platform.kimi.com/login?redirect_url=https%3A%2F%2Fplatform.kimi.com%2Fconsole%2Faccount'), true);
  assert.equal(kimi.isLoginUrl('https://platform.kimi.com/console/account'), false);
  assert.equal(kimi.isAppUrl('https://platform.kimi.com/console/account'), true);
  assert.equal(kimi.isAppUrl('https://platform.kimi.com/login'), false);
  assert.equal(kimi.isAppUrl('https://platform.moonshot.cn/console/account'), true);
  assert.equal(kimi.isAppUrl('https://statics.moonshot.cn/kimi-console/'), false);
});

test('MiniMax: 对照截图数据（配额 5h 已用 0%、周已用 47%，积分 2,650 = 充值积分 2,650，Token 139.05M，缓存 98.9%）', () => {
  const groups = { status: 200, json: { groups: [{ group_id: 'g1', is_default: true, group_name: '个人版' }], user_group_roles: {} } };
  const remains = {
    status: 200,
    json: {
      model_remains: [
        {
          model_name: 'general',
          current_interval_total_percent: '100%', current_interval_remaining_percent: '100%', current_interval_status: 0,
          current_weekly_total_percent: '100%', current_weekly_remaining_percent: '53%', current_weekly_status: 0,
          end_time: 1797680000, weekly_end_time: 1798000000,
        },
      ],
    },
  };
  const credit = {
    status: 200,
    json: {
      base_resp: { status_code: 0, status_msg: 'success' },
      balance_breakdown: { total_balance: 2650, buckets: [{ source: 2, balance: 2650 }] },
      token_plan_credit_fallback_enabled: true,
      enable_credit_first_for_high_cost: false,
    },
  };
  const overview = {
    status: 200,
    json: {
      base_resp: { status_code: 0 },
      language_model_token: 139050000,
      cache_hit_percent: 98.87,
      image_count: 0, speech_char_count: 0, video_count: 0,
    },
  };
  const subscription = { status: 200, json: { current_subscribe: { current_subscribe_combo_id: 'c1', current_subscribe_title: 'M Plan Pro' } } };
  const r = minimax.buildResult({ groups, remains, credit, overview, subscription, period: 'today' });
  assert.equal(r.credits.total, 2650);
  assert.deepEqual(r.credits.buckets, [{ source: 2, label: '充值积分', balance: 2650 }]);
  const five = r.quotas.find((q) => q.key === 'fiveHour');
  const week = r.quotas.find((q) => q.key === 'weekly');
  assert.equal(five.used, 0);
  assert.equal(week.used, 47);
  assert.equal(r.usage.tokens, 139050000);
  assert.equal(r.usage.cacheHitPercent, 98.87);
  assert.equal(r.planName, 'M Plan Pro');
  const text = renderResult(r, { color: false, time: '2026-12-19 19:30:00' }).join('\n');
  assert.match(text, /总额度 100% · 已用 0%/);
  assert.match(text, /总额度 100% · 已用 47%/);
  assert.match(text, /2,650 积分/);
  assert.match(text, /充值积分 2,650/);
  assert.match(text, /139\.05M Token/);
  assert.match(text, /98\.9%/);
});

test('MiniMax: 实测接口配额字段（used_percent 直接为已用：5h 0%、周 71%）', () => {
  const remains = {
    status: 200,
    json: {
      base_resp: { status_code: 0, status_msg: 'success' },
      model_remains: [
        {
          model_name: 'general',
          start_time: 1797696886291, end_time: 1797714886291, remains_time: 17999995,
          current_interval_used_percent: '0%', current_interval_total_percent: '100%', current_interval_status: 1,
          weekly_start_time: 1797503715865, weekly_end_time: 1798108515865, weekly_remains_time: 411629569,
          current_weekly_used_percent: '71%', current_weekly_total_percent: '100%', current_weekly_status: 1,
        },
      ],
    },
  };
  const r = minimax.buildResult({ remains });
  const five = r.quotas.find((q) => q.key === 'fiveHour');
  const week = r.quotas.find((q) => q.key === 'weekly');
  assert.equal(five.used, 0);
  assert.equal(five.total, 100);
  assert.equal(five.unlimited, false);
  assert.equal(week.used, 71);
  assert.equal(week.total, 100);
  assert.equal(week.unlimited, false);
  assert.equal(week.resetAt, 1798108515865);
  const text = renderResult(r, { color: false, time: '2026-12-20 00:11:14' }).join('\n');
  assert.match(text, /总额度 100% · 已用 0%/);
  assert.match(text, /总额度 100% · 已用 71%/);
  assert.match(text, /周限额/);
});

test('MiniMax: 配额总额度百分比与缺失兜底（total 缺失记 100，used 缺失记 0）', () => {
  const json = {
    model_remains: [
      {
        model_name: 'general',
        current_interval_total_percent: '150%', current_interval_used_percent: '20%',
        current_weekly_used_percent: '35%',
      },
    ],
  };
  const quotas = minimax.parseQuotas(json);
  assert.equal(quotas[0].total, 150);
  assert.equal(quotas[0].used, 20);
  assert.equal(quotas[1].total, 100);
  assert.equal(quotas[1].used, 35);
  // 旧版只给 remaining_percent 时仍按 100 - 剩余 兼容
  const legacy = minimax.parseQuotas({ model_remains: [{ model_name: 'general', current_interval_remaining_percent: '80%', current_weekly_remaining_percent: '53%' }] });
  assert.equal(legacy[0].used, 20);
  assert.equal(legacy[1].used, 47);
});

test('MiniMax: FETCH_SCRIPT 的 usage_overview 传 day / 7d / 30d（today 会 invalid params）', async () => {
  const calls = [];
  const prevFetch = global.fetch;
  global.fetch = async (url) => {
    const u = String(url);
    calls.push(u);
    if (u.includes('remains_percent')) return { status: 200, json: async () => ({ base_resp: { status_code: 0 }, model_remains: [] }) };
    return { status: 200, json: async () => ({ base_resp: { status_code: 0 } }) };
  };
  try {
    await minimax.FETCH_SCRIPT({ period: 'today', groupId: 'g1' });
    await minimax.FETCH_SCRIPT({ period: '7d', groupId: 'g1' });
    await minimax.FETCH_SCRIPT({ period: '30d', groupId: 'g1' });
  } finally {
    global.fetch = prevFetch;
  }
  const overview = calls.filter((u) => u.includes('/usage_overview'));
  assert.equal(overview.length, 3);
  assert.ok(overview[0].includes('period=day'));
  assert.ok(overview[1].includes('period=7d'));
  assert.ok(overview[2].includes('period=30d'));
});

test('MiniMax: 任一接口 401/1004 判定为未登录；积分接口失败抛错', () => {
  const unauth = { status: 401, json: { base_resp: { status_code: 1004, status_msg: 'not login' } } };
  assert.equal(minimax.isUnauthorized(unauth), true);
  assert.equal(minimax.isUnauthorized({ status: 200, json: { base_resp: { status_code: 1016, status_msg: 'invalid api key' } } }), false);
  assert.equal(minimax.buildResult({ groups: unauth, remains: unauth, credit: unauth }).logout, true);
  // 单个接口业务失败：不抛错，返回部分数据 + partialErrors
  const partial = minimax.buildResult({ credit: { status: 200, json: { base_resp: { status_code: 2029, status_msg: 'permission denied' } } }, remains: { status: 500, json: null }, overview: { status: 500, json: null } });
  assert.equal(partial.credits.total, null);
  assert.equal(partial.quotas.length, 0);
  assert.equal(partial.usage, null);
  assert.equal(partial.partialErrors.length, 3);
  const withCredit = minimax.buildResult({ credit: { status: 200, json: { base_resp: { status_code: 0 }, balance_breakdown: { total_balance: 5, buckets: [] } } }, remains: { status: 500, json: null }, overview: { status: 500, json: null } });
  assert.equal(withCredit.credits.total, 5);
  assert.equal(withCredit.partialErrors.length, 2);
});

test('MiniMax: 视频赠送配额与积分兜底字段', () => {
  const remains = {
    status: 200,
    json: {
      base_resp: { status_code: 0 },
      model_remains: [
        { model_name: 'video-01', current_interval_total_count: 10, current_interval_usage_count: 7, current_interval_status: 0, end_time: 1797680000 },
        { model_name: 'general', current_interval_total_percent: '100%', current_interval_remaining_percent: '80%', current_interval_status: 1, weekly_end_time: 0, current_weekly_remaining_percent: '100%' },
      ],
    },
  };
  const quotas = minimax.parseQuotas(remains.json);
  assert.deepEqual(quotas.map((q) => q.key), ['fiveHour', 'weekly', 'video']);
  assert.equal(quotas[0].used, 20);
  assert.equal(quotas[2].total, 10);
  assert.equal(quotas[2].used, 3); // 页面口径：used = total(10) - usage_count(7)
  const credit = { status: 200, json: { base_resp: { status_code: 0 }, remaining_credits: 12.5 } };
  const r = minimax.buildResult({ credit });
  assert.equal(r.credits.total, 12.5);
  assert.deepEqual(r.credits.buckets, []);
});

test('util: 数字、金额与时长格式化', () => {
  assert.equal(util.formatNumber(8989.9), '8,989.9');
  assert.equal(util.formatNumber(5000), '5,000');
  assert.equal(util.formatMoney(51.4, 'CNY'), '¥51.40 CNY');
  assert.equal(util.compactNumber(139050000), '139.05M');
  assert.equal(util.formatDuration(4 * 3600 * 1000 + 59 * 60 * 1000), '4 小时 59 分钟');
  assert.equal(util.formatDuration(5 * 86400 * 1000), '5 天');
});
