'use strict';

const { sleep } = require('./util');

/**
 * 反复调用 probe(page)，直到得到确定结论。
 *
 * probe 返回：
 *   { state: 'ok', ... }       已登录且拿到数据
 *   { state: 'logout' }        已确认未登录
 *   { state: 'error', message }不可恢复的业务错误
 *   { state: 'pending' }       尚未有结论（页面还在加载 / 重定向中）
 *
 * 由于 SSO / 登录页跳转存在瞬时中间态，logout 需要连续保持 logoutGraceMs 才生效，
 * 避免把"正在跳转回控制台"误判成未登录。
 */
async function pollProbe(page, probe, options = {}) {
  const { timeoutMs = null, intervalMs = 400, logoutGraceMs = 1200, shouldAbort = null } = options;
  const startedAt = Date.now();
  let logoutSince = 0;
  let last = null;
  let lastError = null;

  for (;;) {
    let result;
    try {
      result = await probe(page);
    } catch (err) {
      // 页面跳转中执行上下文被销毁等情况：当作"尚无结论"，继续轮询
      lastError = err;
      result = { state: 'pending' };
    }
    last = result;

    if (result && result.state === 'ok') return result;
    if (result && result.state === 'error') return result;

    if (result && result.state === 'logout') {
      if (!logoutSince) logoutSince = Date.now();
      if (Date.now() - logoutSince >= logoutGraceMs) return result;
    } else {
      logoutSince = 0;
    }

    if (shouldAbort && shouldAbort()) return { state: 'aborted' };
    if (timeoutMs !== null && timeoutMs !== undefined && Date.now() - startedAt >= timeoutMs) {
      return { state: 'timeout', last, lastError };
    }
    await sleep(intervalMs);
  }
}

module.exports = { pollProbe };
