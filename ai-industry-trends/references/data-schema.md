# 数据契约：ai_brief.json

渲染脚本只认这一份结构。字段缺失会直接报错退出，不会静默降级。

## 顶层字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `as_of` | string | 是 | 统计基准日 `YYYY-MM-DD`，必须与窗口终点同一天，否则脚本报错 |
| `generated_at` | string | 否 | 生成时刻，脚本会覆盖为窗口终点 |
| `_note` | string | 否 | 备注说明，脚本忽略；示例数据用它标注字段格式与分数用途 |
| `max_items` | int | 否 | 条目上限，缺省 64；有效范围 1—64，超过 64 按 64 处理并给出告警，小于 1 按 1 处理 |
| `window_text` | string | 否 | 自定义「时间窗口」说明；不写则由脚本按起止时间生成 |
| `key_times` | array | 否 | 后续关键时点，最多 4—6 条 |
| `items` | array | 是 | 条目列表，按任意顺序给出，脚本会重排并截断 |

`key_times[]`：`{"t": "12月16日", "x": "路易斯安那州 PUC 表决 Meta 自建电厂"}`

## 条目字段

| 字段 | 类型 | 必填 | 约束 |
|---|---|---|---|
| `title` | string | 是 | 一行讲清「谁 + 做了什么 + 关键数字」，不超过 45 字，不用书名号堆砌 |
| `time` | string | 是 | `12月10日 03:00` 或 `12月10日`；只写日期也合法 |
| `source` | string | 是 | 媒体名，多家用 ` / ` 分隔，官方机构优先 |
| `category` | string | 是 | 只能是七类之一，见 `scoring.md` 第五节 |
| `summary` | string | 是 | 2—4 句，必须含具体数字，是事实不是评论 |
| `value` | string | 是 | 1—2 句，回答「为什么重要、怎么传导」，可点出受益/受损链条 |
| `url` | string | 是 | 真实可打开的原文链接，禁止占位符、首页、搜索页；build 渲染时会直接拒绝这三类链接并报错 |
| `impact` | int | 是 | 0—100，事件影响力 |
| `attention` | int | 是 | 0—100，行业关注度 |
| `timeliness` | int | 是 | 0—100，时效性 |
| `heat` | int | 是 | 0—100，传播热度 |

## 完整样例

```json
{
  "as_of": "2026-12-14",
  "generated_at": "2026-12-14 02:30:00",
  "max_items": 64,
  "key_times": [
    { "t": "12月16日", "x": "路易斯安那州公共事业委员会表决 Meta 自建 7 座燃气电厂（5.2GW）" }
  ],
  "items": [
    {
      "title": "OpenAI发布GPT-6.3 Astra：原生理解音视频，可自主跑超过一天",
      "time": "12月11日",
      "source": "OpenAI / 路透社",
      "category": "模型前沿",
      "summary": "OpenAI 12月11日推出新一代旗舰模型 GPT-6.3 Astra，API 名称 gpt-6.3-astra，输入/输出定价维持每百万 token 8美元与40美元，上下文105万 token。官方称其为首个能同时直接理解动作与声音的模型，Persistent 模式可连续处理同一难题超过24小时。",
      "value": "竞争点从单轮回答质量转向长时程自主执行，计费单位、权限设计与失败回滚都要围绕跑一天重做。",
      "url": "https://community.openai.com/t/introducing-gpt-6-3-astra-with-stronger-coding-native-audio-and-video-understanding-and-persistent-mode/1429732",
      "impact": 97, "attention": 96, "timeliness": 72, "heat": 95
    }
  ]
}
```

最少 1 条即可渲染，但正式报告应收集 70—80 条候选，让脚本按上限截断并自动排序。

## 输出

- 文件名：`AI 产业动态 {窗口截止日YYYYMMDD}.html`
- 同目录写一份同名 `.json` 数据副本（`--no-emit-data` 可关闭），便于改一条后重渲染
- 单文件 HTML，CSS/JS 内联，不引外部字体、CDN、图片
- 成功时最后一行打印 `REPORT_OK {json}`，含 `file`、`total`、`tiers`、`sa_ratio`、`categories`、`sources`、`dropped_duplicates`
