# 版式规范（Design System）

只有一套手写版式：**桌面宽屏版**——语义 HTML + `<style>` 块 + CSS Grid/Flex，`max-width: 1080px`，响应式。
桌面 / 平板 / 手机均可读，可独立打开、可打印、可被浏览器缩放。
另有第二交付物**公众号内联版**，但它只许由 `scripts/export_wechat.py` 从桌面版自动导出，不许手写（见 §7）。

完整 CSS 以 `assets/template.html` 的 `<style>` 块为准，**以模板为准**；本文只记录契约，避免抄写漂移。

## 1. 色彩令牌

定义在 `:root`：

| 语义 | 变量 | 值 | 用途 |
|---|---|---|---|
| 纸色底 | `--paper` | `#f7f5f0` | body / 卡片间隙 / 箭头挖空 |
| 卡片白 | `--card` | `#ffffff` | 所有卡片底 |
| 主墨 | `--ink` | `#16191d` | 标题、强调 |
| 次墨 | `--ink-2` | `#3d444c` | 正文 |
| 三墨 | `--ink-3` | `#686f78` | 注释、年份、编号 |
| 分隔线 | `--line` | `#ddd7cc` | 1px 边框 |
| 朱红（主强调） | `--red` | `#b23b34` | 眉题、总纲、链接、收束、`#` 号 |
| 朱红底 | `--red-soft` | `#fdf0ee` | 论点块、核心命题 |
| 石蓝（四部曲） | `--blue` | `#2f6383` | 观点块、蓝色卡片顶边 |
| 石蓝底 | `--blue-soft` | `#edf4f8` | 观点块背景 |
| 赭黄（其余三部） | `--amber` | `#a86f22` | 论据块、琥珀卡片顶边 |
| 赭黄底 | `--amber-soft` | `#fbf3e5` | 论据块背景 |

配色语义固定：**蓝＝不确定性四部曲，赭黄＝其余三部，朱红＝结构强调（不参与分类）**。
新增卡片必须按这个二分法选色，不要引入第三种分类色。

## 2. 字体

| 用途 | 取值 |
|---|---|
| 正文 | `"Segoe UI", -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC", sans-serif` |
| 标题 / 数字 | `Georgia, "Songti SC", "Noto Serif SC", "Source Han Serif SC", "SimSun", serif` |

数字、年份、英文书名一律用 Georgia——这是全页「书卷气」的主要来源，不要换字体。

## 3. 字号阶梯

| 元素 | 桌面 | ≤600px | ≤380px |
|---|---|---|---|
| h1 | 44px | 26px | 23px |
| 眉题 eyebrow | 12px / 字距 .24em / 朱红 / 700 | 字距 .18em | 同左 |
| 导语 lead | 17px / 行高 1.85 | 15px | 同左 |
| 统计数字 | 28px Georgia | 22px | 19px |
| 统计标签 | 12px | 同左 | 11px |
| 章节标题 section-title | 20px / 600 | 18px | 同左 |
| 书卡标题 h3 | 23px / 600 | 19px | 17.5px |
| 核心命题 thesis | 17px / 行高 1.75 / 朱红底 | 15px | 同左 |
| 块标题 h4 | 13px / 字距 .1em / 700 | 同左 | 同左 |
| 列表项 | 14px / 行高 1.75 | 13.5px | 同左 |
| 承上启下 bridge | 14px | 13px | 同左 |
| 页脚 | 15px / 500 / 居中 | 13px | 同左 |

## 4. 组件契约

按页面出现顺序：

| 组件 | 结构 | 关键规则 |
|---|---|---|
| `.wrap` | 容器 | `max-width:1080px; padding:48px 28px 80px` |
| `header` | eyebrow + h1 + `.lead` + `.stats` | 底部 `3px solid var(--ink)` 粗线，唯一的粗线 |
| `.stats` | 4 × `.stat`（`b` + `span`） | `grid 4 列`，≤900px 变 2 列（≤380px 收 padding 与字号） |
| `.toc` | `nav#toc` + `a[href="#sec-*"]` | 胶囊按钮，`::before` 自动加朱红 `#` |
| `.hero-map` | `figure` + 单张内嵌导视图 `img` | 位于 toc 之后、首个 `.section-title` 之前；`width:100%;max-width:720px;height:auto` 居中等比缩放；≤600px 去大圆角。公众号版由 `export_wechat.py` 的 `render_hero_map` 输出为单列块级图 |
| `.section-title` | `h2#sec-*` + `.back-top` | `id` 必须与 toc 锚点一致；`.back-top` 是回顶圆形按钮 |
| `.section-note` | 一句副题 | 14px 三墨，说明本节读法 |
| `.flow` | 5 × `.cell`（`.ico` + `.k` + `.v` + `.d`） | `grid 5 列`；`:not(:last-child)::after` 画 `→`；≤900px 3 列、≤600px 1 列转 `↓` |
| `.route-caption` | 朱红左边框 4px + 一句话总纲 | 紧跟 `.flow` 或 `.route` 之后 |
| `.route` | 8 × `.step`（`.step-top` + `.nm` + `.ds` + `.rl`） | `grid 4 列`，第 4 张后自动换行成 `↓`；`.step.alt` 顶边改赭黄；`.step.coming` 虚线顶边；≤900px 2 列无箭头、≤600px 1 列转竖向 `↓`（第 8 格预告卡除外） |
| `.axis` | 左侧时间轴容器 | `padding-left:118px`，`::before` 画竖线；≤900px 收到 92px；≤600px 重构：padding-left 26px、年份改静态行放卡片上方、圆点 `left:-27px` |
| `.entry` | `.entry-year` + `.dot` + `.book` | 年份右对齐悬在轴外（`left:-118px`）；`.dot.b`/`.dot.a` 与卡片同色 |
| `.book` | `.book-head` + `.thesis` + `.cols` + `.bridge` | 顶部 4px 蓝边；`.book.alt` 改赭黄；**最后一张书卡不写 `.bridge`** |
| `.book-head` | `.num` + `img.cover` + `h3` + `.en` + `.tag` | 底部 1px 分隔线；`.tag` 用 `margin-left:auto` 右推 |
| `.cols` | 2 × `.block` | `grid 2 列`，≤900px 变 1 列 |
| `.block.view` | `h4` 核心观点 + `ul>li` | 蓝底蓝字 |
| `.block.proof` | `h4` 论据支持 + `ul>li` | 赭黄底赭黄字 |
| `.bridge` | 虚线框一句话 | `<b>承上启下 →</b>` 朱红加粗 |
| `.finale` | 朱红左框卡片 | `margin-left:118px` 与时间轴对齐 |
| `.page-footer` | 署名 + 修订时间 | 居中，上方 1px 线 |

流程箭头用**伪元素 + 背景色挖空**实现（`background: var(--paper); padding:0 2px`），
所以箭头的底色必须等于所在容器底色，否则会出现色块断裂。

## 5. 响应式断点（小屏契约）

三个断点，窄屏规则只增不减。**新增组件必须在三个断点里都有对应规则**，否则小屏会散架。

| 断点 | 关键变化 |
|---|---|
| `≤900px` | h1 32px；统计 2 列；route 2 列且箭头隐藏；cols 1 列；flow 3 列且箭头隐藏；时间轴年份列收窄到 92px |
| `≤600px` | h1 26px；wrap padding 收窄；flow / route 均转 1 列且箭头转为竖向 `↓`（route 第 8 格即预告卡无箭头）；**时间轴重构**：年份改静态定位放到卡片上方（flex 基线对齐），竖线收到 `left:6px`、圆点 `left:-27px`；finale 与轴脱钩改全宽；tag 允许换行；字号整体下探（thesis 15px、书名 19px、列表 13.5px） |
| `≤380px` | 极窄屏（320px 类）：h1 23px；统计数字 19px；卡片 padding 再收；书名 17.5px |

打印样式（`@media print`）不动。改版式时不要删断点规则。

## 6. 打印样式（已内置）

`@media print` 已经把 `.toc`、`.back-top` 隐藏，给卡片加 `break-inside: avoid`，
并强制保留封面颜色（`print-color-adjust: exact`）。改版时不要动这段。

## 7. 公众号内联版契约（只许脚本导出）

来源：`scripts/export_wechat.py`，输入是定稿的桌面版 HTML，输出全内联样式的单文件。
不要手写、不要手改导出产物——版式调整一律回到模板改完重新导出。

转换规则（脚本已实现，改脚本时对照）：

1. **全内联**：每张卡片的视觉都在 style 属性里；section 统一带 reset（去 margin/padding、继承字号）。
2. **移动优先布局**：无媒体查询可用，直接按手机宽排版——统计 / 五步 / route / 书卡 / 观点块
   **全部单列 block**（`width:100%;box-sizing:border-box`），不用 grid / flex / inline-block 多列
   （老内核兼容差，且百分比宽度 + 内边距会在中等宽度下撑破容器——曾发生 `white-space:nowrap`
   + `width:50%` + `padding-right` 导致 4 张统计卡挤在一行、视口 503px 而 scrollWidth 1018px 的事故）。
   脚本自检强制禁止 `nowrap` 与非 100% 的百分比宽度。
3. **CSS 变量 → 字面色值**：蓝 `#2f6383` / 赭黄 `#a86f22` / 朱红 `#b23b34` 按元素语义写死，
   二分法不变。
4. **伪元素 → 真实节点**：`→` / `↓` 箭头、`#` 章节号都是真实字符节点。
5. **SVG → Unicode 占位**（◆ / ⏳）；回顶按钮、目录锚点直接丢弃 / 降级为「本文结构」说明。
6. **时间轴降级**：年份改卡片上方的年份行（`年份 + 大陆首版 + 色点`），去掉绝对定位与竖线，
   蓝 / 赭黄靠卡片顶边 4px 色条保留。
7. **字体引号**：内联样式里的 font-family 用**单引号**（`Georgia,'Songti SC',...`），
   双引号会截断 style 属性——这是出过的事故。
8. **自检必须全 ✓**：无 `<style>`、无 class 依赖、无 `var(--`、无 grid、无 nowrap、
   无非 100% 百分比宽度、无伪元素、无外链、图片全 data: URI、关键内容齐全；任一失败脚本退出码 1。
9. **验证必须跨宽度**：不能只测 390px 手机视口——预览面板与 PC 微信的宽度约 650~1100px。
   无浏览器时先跑 `python tests/check_widths.py`（结构与关键 CSS 断言）；有浏览器时再按下面做真实渲染验证。
   改完导出脚本后，用 JS 在 **390 / 700 / 800 / 1000px** 四个宽度下测
   `document.documentElement.scrollWidth === clientWidth` 且零元素 `right > viewport`。
   Windows 下 Edge headless 有 ~500px 最小窗口宽度：测窄视口要用 390px iframe 包裹法，
   直接 `--window-size=390` 得到的是 503px 视口裁出来的假象。

发布方法（交付时告知用户）：浏览器打开公众号版 → 全选复制 → 粘贴进公众号编辑器；
封面 base64 图依赖编辑器自动转存微信图床，没转存成功的用编辑器图片按钮手动补传。

## 8. 禁忌

- **不要外链图片**：封面必须以 `data:image/...;base64` 内嵌；图标**内联 SVG 与 data URI 均可**，交付物仍是单文件。
  `assets/icons/*.svg`、`assets/covers/*.jpg` 是源素材，`assets/template.html` 里的内联 `<svg>` 与 base64 是模板副本；
  改图标 / 封面时两边同步，哈希记录在 `references/hashes.sha256`。
- **不要保留编辑器注入属性**：如 `data-page-node-id`，在线编辑器打开页面时注入的坐标属性，不是设计的一部分。
- **不要把「七部原著」和「七部译作」的顺序搞成一样**：前者按**原著出版年**排（1997→2020），
  后者按**大陆首版年**排（2007→2022），顺序不同是刻意的叙事设计。
- **不要手写第二套版式**：不做移动小屏手写版、不导出 PNG 长图；窄屏可读性靠
  `≤900px` / `≤600px` / `≤380px` 断点与打印样式解决；公众号版只走 `export_wechat.py` 导出。
