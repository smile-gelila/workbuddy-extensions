'use strict';

const {
  formatNumber, formatMoney, formatMoneyList, compactNumber, formatDuration, displayWidth, padEndDisplay,
} = require('./util');

function makePainter(useColor) {
  const wrap = (code) => (text) => (useColor ? `\x1b[${code}m${text}\x1b[0m` : String(text));
  return {
    bold: (t) => (useColor ? `\x1b[1m${t}\x1b[0m` : String(t)),
    dim: (t) => (useColor ? `\x1b[2m${t}\x1b[0m` : String(t)),
    cyan: wrap(36),
    green: wrap(32),
    yellow: wrap(33),
    red: wrap(31),
    boldCyan: (t) => (useColor ? `\x1b[1;36m${t}\x1b[0m` : String(t)),
  };
}

/** 两行对齐的列：第一行标签（dim），第二行值（强调） */
function columns(p, items, indent = '  ', gap = '    ') {
  if (items.length === 0) return [];
  const widths = items.map((it) => Math.max(displayWidth(it.label), displayWidth(it.value)));
  const line1 = items.map((it, i) => it.label + ' '.repeat(Math.max(0, widths[i] - displayWidth(it.label)))).join(gap);
  const line2 = items.map((it, i) => it.value + ' '.repeat(Math.max(0, widths[i] - displayWidth(it.value)))).join(gap);
  return [indent + p.dim(line1.replace(/\s+$/, '')), indent + line2.replace(/\s+$/, '')];
}

/** 单行标签 + 值：label 固定宽度后跟 value */
function kv(p, label, value, labelWidth, indent = '  ') {
  return indent + p.dim(padEndDisplay(label, labelWidth)) + '  ' + value;
}

function sectionTitle(p, text) {
  return p.dim('── ' + text + ' ──');
}

function header(p, title, subtitle, time) {
  const parts = [p.boldCyan(title)];
  if (subtitle) parts.push(p.dim(subtitle));
  if (time) parts.push(p.dim(`更新于 ${time}`));
  return parts.join('  ');
}

function renderWorkBuddy(p, r, meta) {
  const lines = [];
  lines.push(header(p, 'WorkBuddy', '积分', meta.time));
  if (r.planName || r.expireAt) {
    const planParts = [];
    if (r.planName) planParts.push(`当前套餐 ${r.planName}`);
    if (r.expireAt) planParts.push(`到期 ${r.expireAt}`);
    lines.push('  ' + p.dim(planParts.join(' · ')));
  }
  lines.push('');
  const capText = r.capacity > 0 ? ` / ${formatNumber(r.capacity)}` : '';
  lines.push('  ' + p.dim('可用积分'));
  lines.push('  ' + p.bold(formatNumber(r.available)) + p.dim(capText));
  lines.push('');
  const items = (r.breakdown || []).map((b) => ({ label: b.label, value: formatNumber(b.value) }));
  lines.push(...columns(p, items));
  return lines;
}

const DS_PERIOD_LABEL = {
  today: '今日', yesterday: '昨日', last7Days: '近 7 天', last30Days: '近 30 天', thisMonth: '本月', lastMonth: '上月',
};

function renderDeepSeek(p, r, meta) {
  const lines = [];
  lines.push(header(p, 'DeepSeek', '余额', meta.time));
  lines.push('');
  lines.push('  ' + p.dim('充值余额'));
  lines.push('  ' + p.bold(formatMoneyList(r.balance)));
  if (r.granted && r.granted.some((g) => g.amount > 0)) {
    lines.push('  ' + p.dim('赠送余额'));
    lines.push('  ' + p.bold(formatMoneyList(r.granted)));
  }
  lines.push('  ' + p.dim('累计消费金额'));
  lines.push('  ' + p.bold(formatMoneyList(r.totalCost)));
  lines.push('');
  if (r.usage) {
    const label = DS_PERIOD_LABEL[r.period] || r.period;
    lines.push(sectionTitle(p, `${label}用量`));
    const items = [
      { label: '消费金额', value: formatMoneyList(r.usage.cost) },
      { label: 'API 请求次数', value: `${formatNumber(r.usage.requests, 0)} 次` },
      { label: 'Tokens', value: formatNumber(r.usage.tokens, 0) },
    ];
    lines.push(...columns(p, items));
  } else if (r.usageError) {
    lines.push('  ' + p.yellow(`用量数据获取失败：${r.usageError}`));
  }
  return lines;
}

const KIMI_PERIOD_LABEL = {
  today: '今日', yesterday: '昨日', '7d': '近 7 天', '30d': '近 30 天', thisMonth: '本月', lastMonth: '上月',
};

function renderKimi(p, r, meta) {
  // Kimi 金额最小单位 0.00001 元（接口原始值 / 1e5），与页面一样保留 2—5 位小数
  const KIMI_DIGITS = 5;
  const lines = [];
  lines.push(header(p, 'Kimi', '余额', meta.time));
  lines.push('');
  lines.push('  ' + p.dim('可用余额'));
  lines.push('  ' + p.bold(formatMoneyList(r.available, KIMI_DIGITS)));
  if (Array.isArray(r.balance) && r.balance.length > 0) {
    lines.push('  ' + p.dim('充值余额'));
    lines.push('  ' + formatMoneyList(r.balance, KIMI_DIGITS));
  }
  if (Array.isArray(r.granted) && r.granted.some((g) => g.amount > 0)) {
    lines.push('  ' + p.dim('赠送余额'));
    lines.push('  ' + formatMoneyList(r.granted, KIMI_DIGITS));
  }
  // 顺序与页面账户总览一致：今日消费金额在累计消费金额之前
  lines.push('  ' + p.dim('今日消费金额'));
  lines.push('  ' + p.bold(formatMoney(r.todayCost, 'CNY', KIMI_DIGITS)));
  lines.push('  ' + p.dim('累计消费金额'));
  lines.push('  ' + p.bold(formatMoneyList(r.totalCost, KIMI_DIGITS)));
  // 非「今日」周期：在下方追加该周期消费金额（今日已在上面以「今日消费金额」展示，不重复）
  if (r.period !== 'today') {
    if (r.usage) {
      const label = KIMI_PERIOD_LABEL[r.period] || r.period;
      lines.push('');
      lines.push(sectionTitle(p, `${label}用量`));
      const items = [{ label: '消费金额', value: formatMoneyList(r.usage.cost, KIMI_DIGITS) }];
      lines.push(...columns(p, items));
    } else if (r.usageError) {
      lines.push('  ' + p.yellow(`用量数据获取失败：${r.usageError}`));
    }
  } else if (r.usageError && !r.usage) {
    // 今日消费金额来自账户接口；消费明细失败时仍展示今日消费金额，并附提示
    lines.push('  ' + p.yellow(`用量数据获取失败：${r.usageError}`));
  }
  return lines;
}

function quotaLine(p, q) {
  const parts = [];
  if (q.key === 'video') {
    parts.push(`${formatNumber(q.used, 0)} / ${formatNumber(q.total, 0)} 已用`);
  } else if (q.unlimited) {
    parts.push('无限制');
  } else {
    parts.push(`总额度 ${q.total}% · 已用 ${q.used}%`);
  }
  let right = '';
  if (q.resetAt) {
    const remain = q.resetAt - Date.now();
    if (remain > 0) right = `${formatDuration(remain)}后重置`;
  }
  return { parts, right };
}

const MM_PERIOD_LABEL = { today: '当日', '7d': '近 7 天', '30d': '近 30 天' };

function renderMiniMax(p, r, meta) {
  const lines = [];
  lines.push(header(p, 'MiniMax', '可用额度', meta.time));
  if (r.planName || r.subscribed) {
    lines.push('  ' + p.dim(`当前订阅 ${r.planName || (r.subscribed ? '已订阅' : '未订阅 M Plan')}`));
  }
  lines.push('');
  if (r.quotas && r.quotas.length > 0) {
    lines.push('  ' + p.bold('订阅配额'));
    const labelWidth = Math.max(...r.quotas.map((q) => displayWidth(q.label))) + 2;
    for (const q of r.quotas) {
      const { parts, right } = quotaLine(p, q);
      let line = '  ' + padEndDisplay(q.label, labelWidth) + '  ' + parts.join(' ');
      if (right) line += '  ' + p.dim(right);
      lines.push(line);
    }
    lines.push('');
  }
  if (r.credits && r.credits.total !== null) {
    lines.push('  ' + p.bold('积分余额'));
    let value = `${formatNumber(r.credits.total)} 积分`;
    const bucketText = (r.credits.buckets || [])
      .filter((b) => b.balance > 0)
      .map((b) => `${b.label} ${formatNumber(b.balance)}`)
      .join('  ');
    if (bucketText) value += '   ' + p.dim(bucketText);
    lines.push('  ' + value);
    lines.push('');
  }
  if (r.usage) {
    const label = MM_PERIOD_LABEL[r.usage.period] || r.usage.period;
    lines.push(sectionTitle(p, `${label}用量`));
    const items = [{ label: '语言模型', value: `${compactNumber(r.usage.tokens)} Token` }];
    if (r.usage.cacheHitPercent !== null && r.usage.cacheHitPercent !== undefined) {
      items.push({ label: '缓存命中率', value: `${r.usage.cacheHitPercent.toFixed(1)}%` });
    }
    lines.push(...columns(p, items));
    const media = [];
    if (r.usage.imageCount > 0) media.push(`图片 ${formatNumber(r.usage.imageCount, 0)} 张`);
    if (r.usage.speechCharCount > 0) media.push(`语音 ${formatNumber(r.usage.speechCharCount, 0)} 字符`);
    if (r.usage.videoCount > 0) media.push(`视频 ${formatNumber(r.usage.videoCount, 0)} 条`);
    if (media.length > 0) lines.push('  ' + media.join('    '));
  }
  if (r.partialErrors && r.partialErrors.length > 0) {
    lines.push('  ' + p.yellow(`部分数据获取失败：${r.partialErrors.join('；')}`));
  }
  return lines;
}

/** 渲染单个平台的结果为文本行数组 */
function renderResult(result, options = {}) {
  const p = makePainter(!!options.color);
  const meta = { time: options.time || '' };
  switch (result.provider) {
    case 'workbuddy': return renderWorkBuddy(p, result, meta);
    case 'deepseek': return renderDeepSeek(p, result, meta);
    case 'kimi': return renderKimi(p, result, meta);
    case 'minimax': return renderMiniMax(p, result, meta);
    default: return [JSON.stringify(result)];
  }
}

module.exports = { renderResult, makePainter };
