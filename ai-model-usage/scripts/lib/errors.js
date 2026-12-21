'use strict';

/** 未登录，或登录态已过期（需要用户重新执行 login） */
class LoginRequiredError extends Error {
  constructor(message) {
    super(message || '未登录或登录状态已过期');
    this.name = 'LoginRequiredError';
    this.code = 'LOGIN_REQUIRED';
  }
}

/** 已登录但查询失败（超时、接口异常等），可附带处理建议 */
class ProviderError extends Error {
  constructor(message, options = {}) {
    super(message);
    this.name = 'ProviderError';
    this.code = 'PROVIDER_ERROR';
    this.hint = options.hint || '';
  }
}

/** 浏览器启动失败 */
class BrowserLaunchError extends Error {
  constructor(message, options = {}) {
    super(message);
    this.name = 'BrowserLaunchError';
    this.code = 'BROWSER_LAUNCH_ERROR';
    this.kind = options.kind || 'other';
    this.hint = options.hint || '';
  }
}

/** 命令行参数错误 */
class CliUsageError extends Error {
  constructor(message) {
    super(message);
    this.name = 'CliUsageError';
    this.code = 'CLI_USAGE_ERROR';
  }
}

module.exports = { LoginRequiredError, ProviderError, BrowserLaunchError, CliUsageError };
