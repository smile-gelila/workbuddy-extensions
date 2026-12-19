---
name: taleb-mind-map
version: 2.1.0
display_name: 塔勒布的思想地图
display_name_en: Taleb Mind Map
description: "为塔勒布在中国大陆出版的七部著作生成《塔勒布的思想地图》：一份单文件自包含、响应式适配小屏的 HTML 长报告，按「五步收束 → 七部原著推进路线 → 七部译作核心观点与论据 → 全链收尾」四段展开（三段主体 + 一段收尾），可一键导出公众号内联版，并可按同名更新（链接不变）同步到资料库。当用户提到塔勒布、思想地图、读书笔记，或黑天鹅、反脆弱、非对称风险、肥尾效应、随机漫步的傻瓜、动态对冲、随机生存的智慧、七部译作、不确定性四部曲，或要求生成 / 重做 / 改版这份报告、增删书卡与年份、发布到公众号、同步到资料库时使用。"
description_en: "Build the Taleb Mind Map: a single self-contained HTML report that chains Taleb's seven mainland-China editions in four movements — five-step resolution, seven-book progression route, seven-edition claims and evidence, whole-chain finale — with a WeChat-ready inline export and same-name-overwrite sync to the Library (link unchanged). Use when the user mentions Taleb, mind map, reading notes, The Black Swan, Antifragile, Skin in the Game, Fooled by Randomness, Dynamic Hedging, The Bed of Procrustes, fat tails, the Incerto, the seven editions, or asks to create, rework or revise this report, add or drop book cards, publish it to WeChat, or sync it to the Library."
agent_created: true
---

# 塔勒布的思想地图

把塔勒布七部中文版著作压成一张可读的思想地图，产出一份桌面宽屏版 HTML（响应式，小屏可读），
并可在需要时自动导出公众号版。
核心原则：**内容按「问题 → 路线 → 论证」三层递进；手写版式只有一套，且不许引入外链。**

## 何时使用

- 用户要求生成 / 重做 / 改版《塔勒布的思想地图》（全称《纳西姆·尼古拉斯·塔勒布的思想地图》）或「塔勒布读书笔记」
- 用户要「七部译作的核心观点与论据」「五步收束」「思想推进路线」这类结构
- 用户要在已有稿子上改某本书的观点 / 论据 / 年份，或新增一本书、加一版预告
- 用户要把这份报告发布到微信公众号文章
- 用户要把网页版同步到资料库、且要求同名更新不改链接

不适用：一次性的塔勒布问答、单本书书评（这是固定结构的报告工程，不是通用写作）。

## 产出物

| 文件 | 版式 | 用途 |
|---|---|---|
| `塔勒布的思想地图.html` | 语义 HTML + `<style>` + Grid/Flex，1080px，响应式 | 单体网页版，桌面 / 平板 / 手机均可读，可独立打开、可打印 |
| `塔勒布的思想地图-公众号版.html` | 全内联样式，移动优先（由脚本从网页版自动导出） | 复制粘贴进微信公众号编辑器 |

中间产物（临时截图等）交付后清理，不要留在工作区。公众号版**只在用户要发公众号时导出**，平时不生成。

## 工作流

### 1. 定内容

先读 `references/content.md`：它给出「三段主体 + 全链收尾」的骨架、五步收束表、两张顺序表（原著年 / 大陆首版年）
与必须核对的硬事实清单。**任何年份、书名、英文副标题、译本信息，落笔前都要在这张表里对一遍**；
表里没有的新事实，必须先查证再写，不许推测。

要新增一本书时，两处都要动，且顺序规则不同：

- 「七部原著」按**原著出版年**插位
- 「七部译作」按**大陆首版年**插位
- 序号 `01…0N`、统计卡「7 部」「跨度 N 年」、路线区第 4 格换行、最后一张书卡不写 `.bridge` —— 全部要跟着改

### 2. 出版式

从模板起步，**不要从零写**：

```bash
cp assets/template.html "塔勒布的思想地图.html"
```

然后只改文案与卡片数量。组件契约、色值映射、字号阶梯见 `references/design-system.md`。

新增封面时图片必须以 `data:image/...;base64,` 内嵌；图标**内联 SVG 与 data URI 均可**
（模板现有五步图标是内联 SVG，封面是 data URI）。可用素材：

- 封面 `assets/covers/*.jpg`（7 张，文件名见 `references/content.md` 第 5 节）：源素材，内嵌到模板后成为 base64 副本
- 图标 `assets/icons/flow-{1..5}.svg`（五步收束）、`coming.svg`（新版预告）：源素材；`assets/template.html`
  里的对应 `<svg>` 是模板副本，改图标时两边同步，可用 `references/hashes.sha256` 校验

### 3. 体检后交付

```bash
python scripts/clean_html.py "塔勒布的思想地图.html" --write
```

必须全 PASS：无编辑器注入属性（如 `data-page-node-id`）、图片全为 data: URI、无外链、关键结构齐全、h1 正确。
然后把页脚修订时间改成当次时间（`最近修订：YYYY年M月D日 HH:MM（北京时间）`），再交付。

### 4. （按需）导出公众号版

用户要发公众号文章时：

```bash
python scripts/export_wechat.py "塔勒布的思想地图.html" -o "塔勒布的思想地图-公众号版.html"
```

脚本自动完成：全内联样式、多列转单列（block + 100% 宽度 + border-box）、CSS 变量→字面色值、
伪元素箭头→真实字符、SVG→Unicode 占位，并跑一遍公众号合规自检（必须全 ✓，否则脚本退出码 1）。
**不许手写公众号版**——它是导出物，源头永远在网页版模板。

改完导出脚本后必须做**跨宽度溢出验证**：先跑 `python tests/check_widths.py` 做结构与关键 CSS 断言，
再在 390 / 700 / 800 / 1000px 四个宽度下测 `scrollWidth === clientWidth`。
只测 390px 会漏掉预览面板 / PC 微信宽度下的溢出
（曾发生统计卡 nowrap + 50% 宽度在 503px 视口撑到 1018px 的事故）。

交付时告诉用户发布方法：**浏览器打开公众号版 → 全选复制 → 粘贴进公众号编辑器**（或用
135 / 秀米等编辑器的 HTML 源码模式导入）；粘贴后检查封面图是否被编辑器自动转存为微信图床，
没转存成功的用编辑器图片按钮手动补传。

## 微信公众号适配边界

微信编辑器会剥掉的东西，公众号版里一律不许出现（导出脚本的自检会兜底）：

| 微信不支持 | 公众号版的替代 |
|---|---|
| `<style>` 块 / class | 全部样式写在 style 属性里 |
| CSS 变量 `var(--x)` | 按元素语义写成字面色值 |
| Grid / 伪元素 `::before/::after` | 单列 / inline-block 排版；箭头、`#` 号写成真实字符节点 |
| 页内锚点 `<a href="#x">` | 目录降级为一句「本文结构」说明 |
| SVG 图标 | Unicode 符号占位（◆ / ⏳） |
| 外链图片 / data: URI 未转存 | base64 粘贴时靠编辑器转存，失败的让用户手动补传 |

时间轴（年份绝对定位 + 圆点）在公众号里降级为「年份行 + 书卡」的竖排结构；
蓝 / 赭黄二分靠卡片顶边 4px 色条保留。

## 资料库同步（按需，网页版专属）

用户要求把**网页版**同步到资料库、且「同名更新、链接不变」时按此执行。

### 当前节点（按本机实际填写，勿写死）

- 目标：`塔勒布的思想地图.html`（网页版）→ 个人空间节点
- nodeBlockId：`<当前网页版节点ID>`（由最近一次 `node-info` / `import_html` 返回值填写）
- 链接：`https://www.workbuddy.cn/space/d/<当前网页版节点ID>`
- 历史：资料库会清理长期未更新的节点；`node-info` 返回 `code=11510 node index not found` 说明旧 ID 已失效，
  只能按首次导入新建，并把变化后的链接如实告知用户。不要把任何历史 ID 当作现行节点写进文档。
- **公众号版不在同步范围**：只有用户明确点名要同步公众号版时才做，且它有自己的专属节点，
  绝不能覆盖到上面这个网页版节点。首次同步公众号版时按首次导入新建并记下新节点 ID / 链接，之后同名更新。

### 同名更新（链接不变）的执行步骤

资料库脚本根目录记为 `<LIB>`，即 `space_api.py` 与 `page/import_html.py` 所在目录，形如
`<WorkBuddy 安装目录>/resources/app.asar.unpacked/resources/plugins/workbuddy-builtin/skills/library`。
安装盘符、用户名与版本号因机器而异，按本机实际填写，不要写死具体路径或版本：

1. **先确认目标节点仍存在**：`python <LIB>/space_api.py space.workspace.node-info --node-id <ID>`。
   若返回 `code=11510 node index not found`（历史节点被清理），**无法同名更新**——只能首次导入新建节点、
   把新链接如实告知用户，绝不假装链接没变。历史 ID 一律以 `node-info` 的实测结果为准，不要复用文档里写死的旧值。
2. **先体检**本地网页版：`python scripts/clean_html.py "塔勒布的思想地图.html" --write`，全 PASS 才继续。
3. **原地更新**（保持链接的关键，不能省略 `--node-block-id`）：
   `python <LIB>/page/import_html.py "塔勒布的思想地图.html" --node-block-id <ID>`
   省略该参数会新建节点、链接改变。
4. 导入后本地文件若被编辑器注入属性污染，再跑一次 `clean_html.py --write`。
5. 成功后把返回的链接告知用户；若链接与记录不同，同步更新本节的 nodeBlockId / 链接。

`import_html.py` 返回 `KS_IMPORT_OK {...}` JSON，含 `node_block_id` 与 `url`，据此核对。

## 硬规则

1. **手写版式只有一套**：桌面宽屏模板是唯一手写版式，它的响应式断点（≤900 / ≤600 / ≤380px）
   负责小屏可读性。不要手写第二套移动版；公众号内联版只能由 `export_wechat.py` 自动导出。
   不要导出 PNG 长图。
2. **单文件自包含**：HTML 里不许出现 `src="http` / `href="http`。要引图就 base64 内嵌。
3. **不要保留编辑器注入属性**：页面被在线编辑器打开后可能往标签里注入坐标属性
   （如 `data-page-node-id`），回写本地文件时务必用 `clean_html.py --write` 剥掉，
   否则模板被污染、体积虚增、diff 全废。
4. **蓝 / 赭黄二分不破**：蓝＝不确定性四部曲（随机漫步、黑天鹅、反脆弱、非对称风险），
   赭黄＝其余三部（随机生存的智慧、动态对冲、肥尾效应）。朱红只做结构强调，不做分类。
5. **两张表的顺序不同是刻意的**：先按原著年讲思想怎么长出来，再按大陆首版年讲读者怎么读到的。
6. **页脚署名不动**，只更新修订时间。署名真源是 `assets/template.html` 的 `.page-footer`
   （`@smile-gelila 读书笔记`）；`references/content.md` 第 6 节只是镜像，
   两者不一致时以模板为准，不要把署名改成另一个版本。

## 常见改法

| 需求 | 做法 |
|---|---|
| 改某本书的观点 / 论据 | 改对应 `.block.view` / `.block.proof` 的 `li`；条数保持 3 条，长短对齐 |
| 新增一本书 | 两张表按各自排序插入；序号、统计卡、换行位、末卡无 bridge 一并调整 |
| 加一本「新版预告」 | 在 `.route` 末尾加 `.step.coming`（虚线顶边 + `coming.svg`） |
| 换/加总览导视图 | 源图先压到 256 色 PNG（体积约 800KB），转 base64 内嵌进 `.hero-map > img`；桌面 `max-width:720px`、≤600px 去大圆角；公众号版 `render_hero_map` 会自动带出，**无需改导出脚本** |
| 换成别人的思想地图 | 版式可整体复用，但 h1、三段锚点标题、五步 / 七部内容全部重写；配色二分法按新对象重新定义 |
| 小屏适配微调 | 只动模板里 `≤600px` / `≤380px` 两个媒体查询块；新增组件必须在这两个断点里有对应规则 |
| 发公众号 | 先定稿网页版，再跑 `export_wechat.py` 导出；版式调整永远回到模板改，不要改导出产物 |
| 同步网页版到资料库 | 见「资料库同步」章节：先 node-info 确认节点在，再 `clean_html.py --write`，最后 `import_html.py --node-block-id <ID>` 原地更新 |

## 资源清单

```
SKILL.md
assets/
  template.html           桌面宽屏版（已定稿，含全部 base64 图，响应式三断点）
  covers/*.jpg            7 张书籍封面
  icons/flow-1..5.svg     五步收束图标
  icons/coming.svg        新版预告图标
scripts/
  clean_html.py           剥编辑器属性 + 单文件自包含体检
  export_wechat.py        从网页版导出公众号内联版 + 合规自检
references/
  design-system.md        桌面版式契约 + 小屏断点 + 公众号版契约
  content.md              内容骨架与事实核对表
  hashes.sha256           base64 长行 / 封面 / 图标的 sha256，便于 diff 与换图核对
tests/
  check_widths.py         四宽度溢出前置检查（结构与关键 CSS 断言）
```
