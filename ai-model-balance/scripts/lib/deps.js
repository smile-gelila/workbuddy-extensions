'use strict';

/**
 * 依赖定位与首次自动安装。
 *
 * 技能目录被 Junction 到 ~/.workbuddy/skills 后，仓库里默认没有 node_modules。
 * 查找顺序：
 *   1. 常规 require 解析（技能目录或其上级目录里的 node_modules）
 *   2. 环境变量 AI_MODEL_BALANCE_DEPS 指向的目录（含 node_modules/playwright-core）
 *   3. 数据目录下的 deps/node_modules（默认 ~/.ai-model-balance/deps/node_modules）
 * 都没有时用 npm 安装到第 3 处（只装 playwright-core，不下载浏览器内核）。
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const PKG_NAME = 'playwright-core';

/** 与 config.js 保持同一规则，避免循环依赖 */
function dataDir() {
  return process.env.AI_MODEL_BALANCE_HOME || path.join(os.homedir(), '.ai-model-balance');
}

function depsRoot() {
  return process.env.AI_MODEL_BALANCE_DEPS || path.join(dataDir(), 'deps');
}

function tryRequireFrom(id, dir) {
  try {
    return require(require.resolve(id, { paths: [dir] }));
  } catch (e) {
    return null;
  }
}

function findInstalled() {
  // 1) 常规解析
  try {
    return { mod: require(PKG_NAME), source: 'local' };
  } catch (e) { /* 继续找 */ }
  // 2) 环境变量指定的依赖目录
  if (process.env.AI_MODEL_BALANCE_DEPS) {
    const m = tryRequireFrom(PKG_NAME, process.env.AI_MODEL_BALANCE_DEPS);
    if (m) return { mod: m, source: process.env.AI_MODEL_BALANCE_DEPS };
  }
  // 3) 数据目录下的 deps
  const m = tryRequireFrom(PKG_NAME, depsRoot());
  if (m) return { mod: m, source: depsRoot() };
  return null;
}

function npmCommand() {
  if (process.env.npm_execpath) return { cmd: process.execPath, args: [process.env.npm_execpath] };
  return { cmd: process.platform === 'win32' ? 'npm.cmd' : 'npm', args: [] };
}

/** 用 npm 安装 playwright-core 到 depsRoot() */
function installToDepsRoot() {
  const dest = depsRoot();
  fs.mkdirSync(dest, { recursive: true });
  const pkgFile = path.join(dest, 'package.json');
  if (!fs.existsSync(pkgFile)) {
    fs.writeFileSync(pkgFile, JSON.stringify({ name: 'ai-model-balance-deps', private: true, description: 'runtime deps for ai-model-balance' }, null, 2) + '\n');
  }
  const { cmd, args } = npmCommand();
  const res = spawnSync(cmd, [...args, 'install', '--no-audit', '--no-fund', '--no-save', PKG_NAME], {
    cwd: dest,
    encoding: 'utf8',
    timeout: 180000,
    shell: process.platform === 'win32' && cmd.endsWith('.cmd'),
  });
  if (res.status !== 0) {
    return { ok: false, output: (res.stderr || res.stdout || (res.error && res.error.message) || '').toString().slice(0, 800) };
  }
  return { ok: true };
}

/**
 * 加载 playwright-core；缺失时（静默模式除外）自动安装一次。
 * 返回 module；失败返回 null 并带上原因。
 */
function loadPlaywright(options = {}) {
  const found = findInstalled();
  if (found) return { mod: found.mod, source: found.source };
  if (options.autoInstall === false) return { mod: null, error: 'not-installed' };
  const r = installToDepsRoot();
  if (!r.ok) return { mod: null, error: 'install-failed', output: r.output };
  const again = tryRequireFrom(PKG_NAME, depsRoot());
  if (again) return { mod: again, source: depsRoot() };
  return { mod: null, error: 'install-failed' };
}

module.exports = { loadPlaywright, findInstalled, depsRoot, PKG_NAME };
