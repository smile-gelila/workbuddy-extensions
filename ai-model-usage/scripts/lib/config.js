'use strict';

const os = require('os');
const path = require('path');
const pkg = require('../../package.json');

// 数据目录：保存浏览器配置（登录态 Cookie / localStorage），默认 ~/.ai-model-usage
const dataDir = process.env.AI_MODEL_USAGE_HOME || path.join(os.homedir(), '.ai-model-usage');

module.exports = {
  version: pkg.version,
  dataDir,
  profileDir: path.join(dataDir, 'browser-profile'),
  defaultTimeoutMs: 45000,
  defaultPeriod: 'today',
  periods: ['today', '7d', '30d'],
};
