'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { parseArgs } = require('../scripts/args');
const { pollProbe } = require('../scripts/lib/probe');
const { CliUsageError } = require('../scripts/lib/errors');

test('parseArgs: 默认查询所有平台', () => {
  const o = parseArgs([]);
  assert.equal(o.command, 'balance');
  assert.deepEqual(o.providers, ['workbuddy', 'deepseek', 'minimax']);
  assert.equal(o.json, false);
  assert.equal(o.period, null);
});

test('parseArgs: 别名与平台顺序', () => {
  const o = parseArgs(['ds', '--period', '7D', '--json', 'wb']);
  assert.deepEqual(o.providers, ['deepseek', 'workbuddy']);
  assert.equal(o.period, '7d');
  assert.equal(o.json, true);
  const o2 = parseArgs(['balance', 'mm', '--no-color', '-t', '30']);
  assert.equal(o2.command, 'balance');
  assert.deepEqual(o2.providers, ['minimax']);
  assert.equal(o2.color, false);
  assert.equal(o2.timeoutSec, 30);
});

test('parseArgs: login / logout 规则', () => {
  assert.equal(parseArgs(['login', 'deepseek']).command, 'login');
  assert.deepEqual(parseArgs(['login', 'deepseek']).providers, ['deepseek']);
  // login 不指定平台 = 全部平台；也支持一次指定多个平台（同一窗口依次登录）
  assert.deepEqual(parseArgs(['login']).providers, ['workbuddy', 'deepseek', 'minimax']);
  assert.deepEqual(parseArgs(['login', 'wb', 'ds']).providers, ['workbuddy', 'deepseek']);
  assert.deepEqual(parseArgs(['login', 'all']).providers, ['workbuddy', 'deepseek', 'minimax']);
  assert.deepEqual(parseArgs(['logout']).providers, ['workbuddy', 'deepseek', 'minimax']);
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
