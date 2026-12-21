# 版式与设计契约（design）

`assets/template.html` 是唯一手写版式（浅底深字的研报风、红涨绿跌、离线单文件）。改稿时**只改文案、数字、表格行与图表数据数组，不改骨架、类名与 id**。

## 1. 设计语言

| 项 | 取值（CSS 变量） |
|---|---|
| 页面底色 / 卡片 / 纸面 | `--bg:#f1eee7`、`--card:#ffffff`、`--paper:#fffdf8` |
| 文字 | 主字 `--ink:#1e1c18`、正文 `--ink-2:#3b3831`、次要 `--muted:#6e6a60`、弱 `--faint:#9b968b` |
| 线 | `--line:#e8e2d5`、`--line-2:#f0ece2`、`--line-strong:#d8d1c1` |
| 涨 / 跌（红涨绿跌） | `--up:#d2382c`（软底 `#fbecea`）、`--down:#0d8f63`（软底 `#e8f5ef`） |
| 强调 | 金 `--gold:#a9781f`（软底 `#f7f0e1`）、蓝 `--blue:#2c5aa0`（软底 `#eef3fb`） |
| 圆角 / 版心 | `--radius:16px`；`.wrap` 限宽 1120px，上下留白 26 / 56px |
| 字体 | 正文 `--sans`（PingFang SC / Microsoft YaHei / Noto Sans SC）；数字 `--num`（Bahnschrift / DIN Alternate / Segoe UI），表格数字 `font-variant-numeric: tabular-nums` |

气质：卡片化研报（白卡片 + 1px 暖灰描边 + 极浅投影）、结论先行、留白充足、数据密集但不拥挤；禁止暗色仪表盘风、渐变霓虹、Emoji 装饰。图标一律用字符（↑、／、┆）或内联 SVG，不引外部资源。

## 2. 组件与类名（模板既有，勿改名）

| 区块 | 关键 class / id | 说明 |
|---|---|---|
| 顶部导航 | `nav.topnav#topnav` > `.nv-brand` + `.nv-links`（`a[data-sec]`） | 吸顶胶囊条；8 个链接：`#verdict`、`#sec1`…`#sec7`；品牌 `href="#top"` |
| 首屏 | `header.hero.card#top` > `.hero-head` / `.hero-body` / `.hero-strip` | `.kicker`、`h1`（`.hl` 高亮）、`.lede`、`.tag` ×3、`.idx-grid` > 4×`.idx-tile`（`up-t`/`down-t`）、`.hs` ×5 |
| 结论先行 | `section.verdict.card#verdict` > `.v-grid` > 4×`.v-item` | `.no` 编号（01 / 定性…）、`h3` 判断、`p` 证据 |
| 章节 | `section.sec.card#sec1`…`#sec7` | `.sec-head` > `.sec-no`（01…07）+ `h2`（`<small>` 副标题）+ `.sec-sub` |
| 面板 / 图 | `.grid2` > `.panel` > `h3` + `.psub` + `.chart` + `.cap` + `.src` | `.chart` 容器内由 ECharts 渲染 SVG |
| 指标小块 | `.mini-grid`（4 列）/`.mini-grid.three`（3 列）> `.mini`（`.k` / `.v` / `.s`） | 量能、广度、资金面顶部 |
| 涨跌分布 | `.breadth` > `.breadth-bar`（`.b-up` / `.b-flat` / `.b-down`）+ `.breadth-legend` | 三段宽度 = 占比，红/灰/绿 |
| 表格 | `.tbl-wrap` > `table.tbl`（`th.r`/`td.r` 右对齐数字、`td.c` 居中、`td.nm` 加粗名称、`td.num` 等宽数字） | 数字列右对齐；`.tbl-scroll` 用于两融表滚动（表头吸顶） |
| 提示框 | `.callout`（金色左边框）/ 绿色变体（反向声音） | 结论性解读，1 段 3—5 行 |
| 主线卡 | `.theme-grid` > `.theme` > `.th-top`（`h3` + `.badge.main/.pulse/.sub`）+ `.lead` + `ul` + `.foot` | 底部 `.foot` 是卡片来源行 |
| 其他轮动 | `.rot-grid` > `.rot.up-r` / `.rot.down-r` | 双栏走强 vs 领跌 |
| 情绪温度计 | `.thermo` > `.thermo-bar`（5 段）+ `.thermo-labels` + `.kv`（3 格）+ `.thermo-note` | 5 段色：`#8fa3b0 / #d9a441 / #d2382c / #b5652f / #6f8f7d` |
| 关键位阶梯 | `.ladder` > `.lrow.res` / `.lrow.now` / `.lrow.sup` | 列：`.lv` 点位、`.lb` 说明、`.tg` 标签；现价行深底反白 |
| 要点列表 | `ul.tick-list` > `li` | 金色圆点，`b` 加粗关键词 |
| 新闻卡 | `.news-grid` > `.news` > `h3` + `ul` + `.src` | 2×2 |
| 情景卡 | `.sc-grid` > `.sc.base` / `.sc.strong` / `.sc.weak` | 顶边 3px：金 / 红 / 绿；`.lab` 小标签、`.act` 应对 |
| 观察清单 | `.checklist` > `.ck`（`.n` 编号 + 正文） | 2 列 |
| 来源列表 | `ol.reflist` > `li` > `a[target="_blank" rel="noopener"]` | 唯一允许外链的地方 |
| 免责声明 | `.disclaimer` | 固定文案，逐字不改 |
| 页脚 | `.foot`（文档最后一个） | 含日期与「数据截至」 |
| 回到顶部 | `a.totop#totop[href="#top"]` | 固定右下角，滚动 >700px 显示（`.show`） |
| 图/表切换 | `.toggle[data-target]` + `#klineBox` / `#marginBox` > `.view[data-view="chart"|"table"]` | 默认 `.view.show` 为图 |

## 3. 七张图表 + 两张切换表

全部由报告脚本末尾的 IIFE 生成：`echarts.init(el, null, { renderer: 'svg' })`，统一字体 `FONT`、数字字体 `NUMF`、颜色常量 `UP='#d2382c'`、`DOWN='#0d8f63'`、`GOLD='#b17f2a'`；条形图共用 `hbarOption(cats, vals, labels, colors, opt)`。

| 容器 id | 内容 | 数据数组 | 关键配置 / 坑 |
|---|---|---|---|
| `chartIndex` | 10 个指数当日涨跌幅横条（自下而上升序，最强的在最上） | `idx`（`{n, v}`，降序书写后 `.reverse()`） | `min:-1.7, max:1.78`；正红负绿，正标签在右、负标签在左；`barWidth:14` |
| `chartSectorUp` | 概念涨幅前十 | `secUp`（`[名称, 涨幅]` 降序 → `.reverse()`） | `min:0, max:3.62`；`left:94, right:60` |
| `chartSectorDown` | 概念跌幅前十 | `secDown`（`[名称, 跌幅]` 最差在前 → `.reverse()`） | `min:-1.92, max:0`；`left:110, right:56`（给负标签留白） |
| `chartFlowIn` | 概念主力净流入 TOP5 | `flowIn` | 单位亿元，标签 `+56.40亿`；`min:0, max:76` |
| `chartFlowOut` | 主力净流出方向（**约数**） | `flowOut`（第三项为文案：`逾84亿`/`超40亿`） | 值用负数画向左条形；`min:-118, max:0`；图注必须写「约数，仅示量级」 |
| `chartKline` | 上证指数日 K + 沪市成交额副图（高 400px） | `kDates` / `kOhlc`（`[开, 收, 低, 高]`）/ `kAmt` | 两个 grid（`top:28,h:232` 与 `top:298,h:62`）；蜡烛 `color:UP, color0:DOWN`；成交量柱按当日涨跌取 55% 透明度；`markLine yAxis:3600`；第二根 yAxis **显式** `min:6000,max:10000,interval:2000`（否则 62px 高度里刻度挤成一团） |
| `chartMargin` | 两融余额折线（21 个交易日，高 310px） | `mDates` / `mBal` | `yAxis 21000—23100 步长 500`；金色线 `#b17f2a` + 渐变面积；`markPoint` max 标签 `position:'right'`（避免压 Y 轴顶刻度）、min 标签 `'bottom'`；政策节点用 `markLine xAxis:'11-30'` 且 `label.show:false`，图例写在图下 `.cap`（避免竖排旋转文字） |

切换表（`klineBox` 10 行日 K 表、`marginBox` 21 行两融表 + 说明列）必须与数组同步：改数组必改表，改表必改数组。

## 4. 交互

- **顶部导航**：`position:sticky; top:10px`（≤600px 为 6px）。滚动监听直接调用 `updateNav()`（**不要用 requestAnimationFrame 节流**：无头/后台页面 rAF 不触发会让高亮永远不更新）；判定：最后一个 `getBoundingClientRect().top <= 220` 的 `[data-sec]` 区块为激活项，给对应链接加 `.on`（深底白字、编号变浅金）；窄屏 `.nv-links` 横向可滑，激活项自动滚入视野（`scrollLeft = offsetLeft - 48`）。
- **回到顶部**：`scrollY > 700` 时 `#totop` 加 `.show`；`html{scroll-behavior:smooth}`，区块 `scroll-margin-top:68px`（≤600px 58px）避免被吸顶导航遮住。
- **图/表切换**：点击 `.toggle button[data-view]` → 切按钮 `.on`、切容器内 `.view.show`；切回 chart 时 `charts.forEach(c => c.resize())`。
- **窗口缩放**：`resize` 时所有图表 `resize()`。
- 无 ECharts 时（正常不会发生，库已内联）：`.chart` 内显示 `.chart-fallback` 文案。

## 5. 响应式与溢出防线

| 断点 | 变化 |
|---|---|
| >960px | 桌面双栏：首屏 1.28fr / 1fr；`.v-grid` 4 列；`.theme-grid` / `.sc-grid` 3 列；`.grid2` / `.news-grid` / `.rot-grid` 2 列；指标条 5 列 |
| ≤960px | 首屏单列（指数卡 2×2）；`.v-grid` 2 列；三栏卡与双栏面板全部单列；指标条 3 列；h1 33px |
| ≤600px | 页边距 10px；导航隐藏品牌，链接可横滑；`.v-grid` / `.idx-grid` / `.checklist` 单列；指标条 2 列；h1 27px |

**硬性防线（曾出事故）**：所有网格轨道写成 `repeat(n, minmax(0,1fr))`，单列用 `minmax(0,1fr)`，并给 `.panel{min-width:0}`。否则含 `min-width` 表格的面板会撑宽网格轨道，390px 下整页横向溢出（历史溢出 133px）。表格自身在 `.tbl-wrap{overflow-x:auto}` 内横向滚动。

## 6. 改稿禁区与自检

- 不改 id：`topnav`、`top`、`verdict`、`sec1`…`sec7`、`chartIndex`、`chartSectorUp`、`chartSectorDown`、`chartFlowIn`、`chartFlowOut`、`chartKline`、`chartMargin`、`klineBox`、`marginBox`、`totop`（`check_brief.py` 校验）。
- 不改结构标记：`section.sec.card` + `.sec-no` 01…07、8 个 `h2` 的顺序、`.disclaimer` 原文、`.toggle` 两组、`.view[data-view]` 成对。
- 不引外链：ECharts 以内联方式放在 `<head>` 第一段 `<script>`；CSS/JS/字体全内联。
- 加表格列可以，但列多时保持 `.tbl-wrap` 滚动，不要压缩字号到 12px 以下；数字列继续用 `.r`。
- 改完必须：`python scripts/check_brief.py <产物>` 得 `BRIEF_OK`；`python scripts/selftest.py` 得 `SELFTEST_OK`；浏览器/无头渲染抽查 1280 / 820 / 390px。
- 自动化验收提示：无头浏览器里程序化 `scrollTo` 不会派发原生 `scroll` 事件，验证吸顶高亮需 `window.dispatchEvent(new Event('scroll'))`；CSS 过渡在虚拟时间下可能停在中间帧，验证关键样式可读 `getComputedStyle`。

## 7. 模板示例说明

`assets/template.html` 是 2026-12-14（周一）收盘复盘的定稿，同时充当版式基准与示例：文件头注释已标明「示例数据，不得直接交付」。文件体积约 1.1MB（其中内联 ECharts 约 1.0MB），与仓库内 `taleb-mind-map/assets/template.html`（含 base64 封面）体量相当；编辑时用文本替换定位正文，不要整文件重排。
