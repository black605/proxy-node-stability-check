# proxy-node-stability-check

> 代理节点稳定性评估 Skill —— 一键检测当前代理节点是否稳定，输出结构化 JSON 报告 + 人读文本报告 + 「问题检查图片」。
> Proxy node stability evaluation skill for AI agents: sampling → scoring → graded report → visual check image.

## 这是什么 / What is this

一个**可复用、可被其他 AI Agent 直接调用**的代理节点稳定性评估技能。默认对 **Google / Claude / ChatGPT / Gemini** 四个目标做多目标连通性检测，支持自定义目标列表。适用于：

- 代理 / 科学上网节点选优与对比
- 「网突然变慢」「Chrome 打不开」「谷歌账号切换无反应」等依赖代理的应用故障排查
- AI 服务（Claude / ChatGPT / Gemini）时通时断的定位
- 节点日常巡检、定时自动化监控
- 出口 IP 漂移检测（影响账号类操作）

整个技能只有 Bash + Python3 + curl 依赖，无第三方包，macOS / Linux 开箱即用。

## 框架 / Structure

```
proxy-node-stability-check/
├── SKILL.md                       # 技能规格文档（含完整阈值、评分公式、JSON Schema、排查表）
├── README.md                      # 本文件
├── scripts/
│   ├── check.sh                   # 入口：参数解析 → 采样 → 调用评分与报告生成
│   ├── evaluate.py                # 聚合与评分：TSV/IP → 结构化 proxy_report.json
│   ├── report_html.py             # HTML 报告：JSON → 单文件网页（主展示形式）
│   └── report_image.py            # 图片报告：JSON → 1200×900 PNG（无 Pillow 时降级 SVG）
├── references/
│   └── report_template.md         # 人读文本报告模板（复制填充即可）
└── assets/
    └── demo_report.png            # 实测示例「问题检查图片」
```

调用链：`check.sh` → 逐目标采样循环写 `samples.tsv`（`curl -w` 记录 http_code / time_total / time_connect，首目标采样期间每 5 次记录出口 IP）→ `evaluate.py` 计算指标并分级 → `report_html.py` 生成 HTML → `report_image.py` 渲染图片。

## 快速开始 / Quick Start

```bash
# 直接运行（不需要安装到 skills 目录）
# 默认检测 4 个目标: Google / Claude / ChatGPT / Gemini
cd scripts
./check.sh --samples 20 --interval 0.8 --speed \
           --node-name SG-01 --node-region Singapore \
           --output /tmp/proxy_check

# 自定义目标列表
./check.sh --targets "Google|https://www.google.com/generate_204,OpenAI|https://api.openai.com/v1/models"

# 输出：
#   /tmp/proxy_check/proxy_report.json   # 机器可读结构化报告
#   /tmp/proxy_check/proxy_report.html   # HTML 报告页（主展示形式，浏览器打开）
#   /tmp/proxy_check/proxy_report.png    # 问题检查图片（表格版）
```

作为 WorkBuddy Skill 安装：

```bash
cp -R proxy-node-stability-check ~/.workbuddy/skills/
```

安装后，其他 Agent 只需读取 `SKILL.md` 即可按规范调用，无需了解内部实现。

## 输入参数 / Input Parameters

| 参数 | 说明 | 默认值 |
|---|---|---|
| `--targets` | 目标列表 `名称\|URL,名称\|URL` | Google / Claude / ChatGPT / Gemini |
| `--target` | 单目标（向后兼容） | — |
| `--samples` | 每个目标的采样次数 | 20 |
| `--interval` | 采样间隔（秒） | 1.0 |
| `--timeout` | 单次采样超时（秒） | 10 |
| `--speed` | 附带吞吐量（速度）测试 | 关闭 |
| `--node-name` / `--node-region` | 节点名称 / 地区（写入报告元信息） | 空 |
| `--no-ip` | 跳过出口 IP 变化检测 | 关闭 |
| `--thresholds` | 逗号分隔覆盖阈值（见下） | 内置默认 |
| `--output` | 输出目录 | 临时目录 |
| `--no-image` | 不生成图片 | 关闭 |
| `--no-html` | 不生成 HTML 报告 | 关闭 |

阈值覆盖示例：`--thresholds latency_good_ms=400,jitter_bad_ms=200`

## 核心指标与采集方式 / Metrics

| 指标 | 定义 | 采集方式 |
|---|---|---|
| 延迟 latency | 平均 / 最小 / 最大 / P90 毫秒 | `curl -w "%{time_total}"` |
| 抖动 jitter | 各次延迟的标准差 | 由延迟序列计算 |
| 可达率 availability | 获得 HTTP 响应的样本 / 总样本 | **任意状态码均计可达**，仅连接失败/超时（000）计失败 |
| 丢包率 loss | 连接失败样本占比 | 同可达率互补 |
| 断连突刺 disconnect bursts | 连续 ≥2 次失败的次数 | 对失败序列聚类 |
| 最长连续失败 max consecutive fail | 连败峰值 | 同上 |
| 出口 IP 变化 | 采样期间 IP 变化次数 | 每 5 次采样记录一次出口 IP |
| 吞吐量 throughput | Mbps | 下载测速（`--speed` 开启） |

> Claude.ai 对脚本请求返回 403（Cloudflare 防护）属正常现象：403 说明链路已通，记为可达并附备注，不会误判为节点故障。

**检测步骤**：逐目标按 `--interval` 循环采样 `--samples` 次 → 首目标采样期间每 5 次记录出口 IP → 聚合计算（每目标独立评分 + 综合评分）→ 生成表格报告与图片。
**复测规则**：出现异常项（延迟超阈值 / 丢包 / 断连 / IP 漂移）时，自动在报告中追加「10 分钟后复测」建议；连续两轮异常 → 建议切换节点。

## 观察周期 / Observation Windows

| 周期 | 用途 | 做法 |
|---|---|---|
| 短期快测 | 立即判断当前节点可用性 | 20–30 样本 × 0.5–1s 间隔 |
| 定点复测 | 排除时段性拥塞 | 每日高峰（20:00–23:00）与低谷各一次 |
| 长期趋势 | 节点质量变化、超售劣化 | 连续 7 天记录 JSON 报告对比 `metrics` 字段 |

## 评分与分级 / Scoring & Grades

每个目标独立评分，综合分 = 各目标平均分：可达率 30 + 延迟 25 + 抖动 20 + 丢包 15 + 断连 10；出口 IP 每次变化 −10。

| 等级 | 分数 | 判定标准 |
|---|---|---|
| 🟢 稳定 stable | ≥90 | 全部指标在健康线内，无异常项 |
| 🟡 需关注 watch | 75–89 | 单一指标轻度超标（如抖动高、延迟接近阈值） |
| 🟠 不稳定 unstable | 60–74 | 多项超标或频繁断连突刺 |
| 🔴 不可用 unavailable | <60 | **任一目标不可用（连败 ≥3 次或可达率 0）→ 整体直接判不可用**（硬性覆盖） |

默认阈值：延迟佳 ≤500ms / 差 ≥800ms；抖动佳 ≤80ms / 差 ≥150ms；可用率 ≥95%；丢包 ≤5%；断连突刺阈值 2 次；连败 3 次判不可用。全部可通过 `--thresholds` 覆盖。

## 异常排查 / Troubleshooting

| 症状 | 可能原因 | 建议 |
|---|---|---|
| 延迟持续偏高 | 中转线路远 / 协议开销大 | 换邻近地区节点，减少多级中转 |
| 抖动大 | 高峰拥塞、UDP QoS 限速 | 错峰使用，换 `hysteria2` / `tuic` 类抗抖动协议 |
| 丢包 / 断连突刺 | 节点超售、线路波动 | 换负载低的节点；开启 `--speed` 复核吞吐 |
| 出口 IP 频繁变化 | 负载均衡集群节点 | 账号类操作需固定出口，换静态 IP 节点 |
| 全部请求失败 | 本地代理未开启 / 端口错误 | 检查 TUN 模式或系统代理设置 |

## 隐私与数据外传 / Privacy

**不上传任何本地数据**：脚本只做网络探测，不读取本地文件、不收集 cookies、不携带任何凭据。

运行时的网络出口（均为检测所必需，可用选项减少）：

| 端点 | 用途 | 可选 |
|---|---|---|
| `www.google.com/generate_204` | 延迟/可用性探测（可 `--target` 换成任意目标） | 必选 |
| `api.ipify.org` | 查询当前出口 IP | `--no-ip` 跳过 |
| `speed.cloudflare.com` | 5MB 测速 | 仅 `--speed` 时 |

**注意**：`proxy_report.json` / `proxy_report.png` 中包含**出口 IP 与检测时间戳**，属轻度敏感信息——请勿提交到公开仓库或随意分享。默认输出到系统临时目录（`--output` 可指定）；本仓库内 `assets/demo_report.png` 为脱敏示例（IP 已替换为占位符）。

## 输出产物 / Outputs

1. **`proxy_report.html`** — **人读主展示形式**：单文件 HTML 报告页（内嵌 CSS、零外部依赖，双击浏览器直接打开）。标题栏（风险等级徽章）→ 综合评分条（大号评分 + 进度条）→ **多目标指标表格**（每行一个目标：状态徽章/延迟/抖动/可达率/丢包/断连/最长连败）→ 异常项卡片 → 备注卡片（403 防护拦截提示）→ 证据摘要与改进建议双栏。
2. **`proxy_report.json`** — 机器可读，含 `meta`（节点信息、出口 IP）、`window`（采样参数）、`thresholds`、`targets[]`（每目标 8 项指标、独立评分与等级、异常项、备注、样本明细）、`overall`（综合评分等级、汇总异常、防护拦截备注、改进建议、全局证据）。完整 Schema 见 `SKILL.md`。
3. **`proxy_report.png`** — 1200×900「问题检查图片」（`--no-image` 跳过），表格布局与 HTML 一致，适合截图分享；无 Pillow 时自动降级为 `.svg`。
4. **控制台输出** — 检测完成后直接打印 markdown 表格与综合结论。
5. **人读文本报告** — 按 `references/report_template.md` 填充。

## 示例 / Demo

![demo report](assets/demo_report.png)

上图为实测数据脱敏后的示例（出口 IP 已替换为占位符 `1.2.3.4`）：Google / Claude / ChatGPT / Gemini 四目标 × 20 次采样，综合评分 86 → **稳定**。Google 402ms、Claude 435ms（403 防护拦截，链路可达）、ChatGPT 与 Gemini 约 1110ms 被判「需关注」。

## License

MIT
