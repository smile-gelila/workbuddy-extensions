'use strict';

/** 把可能是字符串/带千分位的值转成数字，失败返回 fallback */
function num(value, fallback = 0) {
  if (value === null || value === undefined || value === '') return fallback;
  const n = typeof value === 'number' ? value : Number(String(value).replace(/,/g, '').trim());
  return Number.isFinite(n) ? n : fallback;
}

/** 四舍五入到指定小数位（规避 0.1+0.2 类浮点误差） */
function round(value, digits = 2) {
  const n = Number(value);
  if (!Number.isFinite(n)) return 0;
  const factor = 10 ** digits;
  return Math.round((n + Math.sign(n) * Number.EPSILON) * factor) / factor;
}

/** 千分位数字，默认最多 2 位小数并去掉末尾 0：8989.9 -> "8,989.9"，5000 -> "5,000" */
function formatNumber(value, maxFractionDigits = 2) {
  const n = Number(value);
  if (value === null || value === undefined || !Number.isFinite(n)) return '--';
  return new Intl.NumberFormat('zh-CN', { maximumFractionDigits: maxFractionDigits }).format(n);
}

const CURRENCY_SYMBOL = { CNY: '¥', USD: '$' };

/** 金额：51.4, CNY -> "¥51.40 CNY"；maxFractionDigits 默认 2（Kimi 金额最小单位 0.00001 元，可传 5 保留到 5 位小数） */
function formatMoney(amount, currency = 'CNY', maxFractionDigits = 2) {
  const n = Number(amount);
  if (!Number.isFinite(n)) return '--';
  const symbol = CURRENCY_SYMBOL[currency] || '';
  const digits = Math.max(2, Number(maxFractionDigits) || 2);
  const text = n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: digits });
  return `${symbol}${text}${currency ? ' ' + currency : ''}`;
}

/** 多币种金额列表：[{currency, amount}] -> "¥51.40 CNY" 或 "¥51.40 CNY + $3.20 USD" */
function formatMoneyList(list, maxFractionDigits = 2) {
  if (!Array.isArray(list) || list.length === 0) return '--';
  return list.map((item) => formatMoney(item.amount, item.currency, maxFractionDigits)).join(' + ');
}

/** 紧凑数字（与 MiniMax 控制台一致）：139050000 -> "139.05M" */
function compactNumber(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '--';
  const abs = Math.abs(n);
  if (abs >= 1e9) return `${(n / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(n / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${(n / 1e3).toFixed(2)}K`;
  return String(Number(n.toFixed(2)));
}

/** 时长（用于"x 后重置"）：与 MiniMax 控制台一致，最多显示 天/小时/分钟 两级 */
function formatDuration(ms) {
  if (!Number.isFinite(ms)) return '';
  if (ms <= 0) return '即将重置';
  const totalMin = Math.floor(ms / 60000);
  if (totalMin <= 0) return '不足 1 分钟';
  const days = Math.floor(totalMin / 1440);
  const hours = Math.floor((totalMin % 1440) / 60);
  const minutes = totalMin % 60;
  if (days > 0) return hours > 0 ? `${days} 天 ${hours} 小时` : `${days} 天`;
  if (hours > 0) return minutes > 0 ? `${hours} 小时 ${minutes} 分钟` : `${hours} 小时`;
  return `${minutes} 分钟`;
}

/** 终端显示宽度：CJK 等宽字符按 2 列计 */
function charWidth(cp) {
  if (cp < 0x20) return 0;
  if (cp >= 0x1100 && (
    cp <= 0x115f ||
    cp === 0x2329 || cp === 0x232a ||
    (cp >= 0x2e80 && cp <= 0xa4cf && cp !== 0x303f) ||
    (cp >= 0xac00 && cp <= 0xd7a3) ||
    (cp >= 0xf900 && cp <= 0xfaff) ||
    (cp >= 0xfe30 && cp <= 0xfe6f) ||
    (cp >= 0xff00 && cp <= 0xff60) ||
    (cp >= 0xffe0 && cp <= 0xffe6) ||
    (cp >= 0x1f300 && cp <= 0x1f64f) ||
    (cp >= 0x20000 && cp <= 0x3fffd)
  )) return 2;
  return 1;
}

function stripAnsi(text) {
  // eslint-disable-next-line no-control-regex
  return String(text).replace(/\x1b\[[0-9;]*m/g, '');
}

function displayWidth(text) {
  let width = 0;
  for (const ch of stripAnsi(text)) width += charWidth(ch.codePointAt(0));
  return width;
}

/** 按显示宽度右侧补空格 */
function padEndDisplay(text, width) {
  const pad = Math.max(0, width - displayWidth(text));
  return String(text) + ' '.repeat(pad);
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** 本地时间：YYYY-MM-DD HH:mm:ss */
function formatDate(d = new Date()) {
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

module.exports = {
  num,
  round,
  formatNumber,
  formatMoney,
  formatMoneyList,
  compactNumber,
  formatDuration,
  displayWidth,
  padEndDisplay,
  stripAnsi,
  sleep,
  formatDate,
};
