---
name: proxy-node-stability-check
description: 代理节点稳定性评估技能。检测当前代理节点是否稳定，输出结构化 JSON 报告、风险分级（稳定/需关注/不稳定/不可用）与"问题检查图片"。采集延迟、抖动、可用率、丢包率、断连频率、出口 IP 变化等指标，给出异常排查方向与改进建议。适用于代理突然变慢、谷歌/海外服务时通时断、账号登录态频繁失效、判断是否要换节点等场景。This skill should be used when the user asks to check proxy node stability, diagnose proxy slowness or disconnection, evaluate whether to switch nodes, or when network flakiness (intermittent Google access, frequent session invalidation) is suspected. 触发词：代理节点、节点稳不稳、测节点、代理检测、换节点、代理变慢、时通时断、proxy stability、node check。
agent_created: true
---

# 代理节点稳定性评估

对当前代理节点执行标准化稳定性检测：采样 → 聚合评分 → 分级 → 排查建议，产出结构化 JSON 报告（供其他 agent 消费）和一张"问题检查图片"（供人查看）。

## 适用场景

- 代理/谷歌服务"时通时断"，需要判断是节点问题还是浏览器问题
- 谷歌账号切换、登录态频繁失效，怀疑 IP 不稳定或线路抖动
- 决定是否换节点、换线路、错峰使用
- 关键操作（登录、支付、会议、发版）前的一次性体检
- 日常定时巡检，建立节点质量基线

## 快速开始

```bash
# 一键检测：默认 4 个目标（Google/Claude/ChatGPT/Gemini）、每目标 20 次采样、间隔 1s、含出口 IP 检查
scripts/check.sh --output <输出目录>

# 完整示例：30 次采样、间隔 1s、附吞吐测速、指定节点名
scripts/check.sh --samples 30 --interval 1 --speed --node-name "SG-01" \
  --node-region "Singapore" --output /tmp/proxy_check

# 自定义目标列表（名称|URL，逗号分隔）
scripts/check.sh --targets "Google|https://www.google.com/generate_204,OpenAI|https://api.openai.com/v1/models"

# 自定义阈值（字段可只覆盖部分）
scripts/check.sh --thresholds '{"latency_good_ms":400,"latency_bad_ms":700,"avail_watch_pct":98}'
```

执行后产出（`--output` 目录）：

| 文件 | 说明 |
|---|---|
| `proxy_report.json` | 结构化报告（机器可读，供 agent 直接消费，schema 见下） |
| `proxy_report.html` | **HTML 报告页（人读主展示形式，单文件内嵌 CSS，浏览器直接打开）** |
| `proxy_report.png` | 问题检查图片（`--no-image` 跳过；无 Pillow 时自动降级为 `.svg`） |

依赖：`curl` + `python3`（系统自带）。检测为只读网络探测，不修改任何配置。

**隐私提示**：运行会向外请求 `google.com/generate_204`（探测）、`api.ipify.org`（出口 IP，可用 `--no-ip` 跳过）、`speed.cloudflare.com`（仅 `--speed`）。报告含**出口 IP 与时间戳**，默认输出到系统临时目录；勿将报告提交到公开仓库。

## 输入参数

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `targets` | string | `Google\|https://www.google.com/generate_204,Claude\|https://claude.ai,ChatGPT\|https://chatgpt.com,Gemini\|https://gemini.google.com` | 检测目标列表 `名称\|URL,名称\|URL`；`--target <URL>` 单目标向后兼容 |
| `samples` | int | 20 | 每个目标的采样次数，10–60；越多越准，耗时 ≈ 目标数 × samples × interval |
| `interval` | float 秒 | 1.0 | 采样间隔，0.5–5 |
| `timeout` | int 秒 | 10 | 单次请求超时，超时记失败 |
| `check_ip` | bool | true | 首目标采样时每 5 次 + 首尾各查一次出口 IP |
| `speed_test` | bool | false | 附加吞吐测速（下载 5MB，约 +3s） |
| `node_name` | string | 自动取出口 IP | 报告展示用节点名 |
| `node_region` | string | 空 | 节点地区（如 Singapore） |
| `thresholds` | JSON | 见下 | 覆盖默认阈值 |

### 可配置阈值（thresholds，可整体或部分覆盖）

```json
{
  "latency_good_ms": 500,          // 平均延迟 ≤ 此值记"优"
  "latency_bad_ms": 800,           // 平均延迟 ≥ 此值记"差"
  "jitter_watch_ms": 80,           // 抖动 ≤ 此值记"优"
  "jitter_bad_ms": 150,            // 抖动 ≥ 此值记"差"
  "avail_watch_pct": 95,           // 可用率低于此值进入"关注"
  "loss_watch_pct": 5,             // 丢包率高于此值进入"关注"
  "burst_fail_min": 2,             // 连续失败 ≥ 此值记一次断连突刺
  "consec_fail_unavailable": 3     // 连续失败 ≥ 此值直接判"不可用"
}
```

## 核心指标定义与采集方式

| 指标 | 定义 | 采集方式 |
|---|---|---|
| 延迟 latency | 单次请求从发起到完成的总耗时（含 TCP+TLS+传输） | `curl -w %{time_total}`，统计平均/最小/最大/P90 |
| 抖动 jitter | 各样本延迟的总体标准差 | 对可达样本 `time_total` 求 stdev |
| 可达率 availability | 获得 HTTP 响应的样本数 / 总样本数 | **任意状态码（2xx/3xx/4xx/5xx）均计可达**，仅连接失败/超时（000）计失败；403 等防护拦截码记录到 `notes` |
| 丢包率 loss | 1 − 可达率（HTTP 层等价丢包） | 连接失败与超时样本占比 |
| 断连频率 disconnect_bursts | 检测窗口内"断连突刺"次数 | 连续失败 ≥ `burst_fail_min` 记 1 次 |
| 最长连续失败 max_consecutive_fail | 最大连续失败样本数 | 逐样本扫描 |
| 出口 IP 变化 ip_changes | 检测期间出口 IP 切换次数 | 多次请求 `api.ipify.org` 比对 |
| 吞吐 throughput | 下载带宽（可选） | 下载 Cloudflare 5MB 测速文件 |

> 说明：可达率采用"非 000 即可达"语义——代理的职责是转发，目标返回 403（Cloudflare 防护）说明链路已通，不视为节点故障，仅以 `notes` 备注。丢包率采用 HTTP 层失败率近似，无需 root 权限即可采集；如需 ICMP 级丢包可另行 ping 网关/目标，但不作为本技能的分级依据。

## 检测步骤

1. **预检**：确认 `curl` 可达各目标（首个样本即预检），失败不中断流程，计入样本。
2. **主采样**：逐目标按 `samples × interval` 采集，每个样本记录字段：`http_code`、`time_total`、`time_connect`；首目标采样期间每 5 个样本记录一次出口 IP，首尾各再查一次。
3. **可选测速**：`--speed` 时下载 5MB 记录 `speed_download`。
4. **聚合评分**：`evaluate.py` 计算全部指标、评分与分级。
5. **异常判定**：逐指标比对阈值，生成异常项列表与改进建议。
6. **生成报告**：`proxy_report.json` + 问题检查图片。
7. **复测规则**：
   - 结论为"需关注/不稳定/不可用"时，**立即复测一轮**；
   - 两轮结论一致才确认；不一致取较差等级，并在报告中注明"结论波动"；
   - 连续 3 轮"不可用"→ 停止复测，直接按"节点不可用"上报并建议换节点；
   - 与历史基线（同节点既往报告）对比，偏差超 ±30% 标记为"趋势恶化/好转"。

## 观察周期

| 周期 | 频率 | 用途 |
|---|---|---|
| 短期（分钟级） | 单次 20–30 样本，约 30–60 秒 | 关键操作前体检、即时故障定位 |
| 中期（小时级） | 高峰时段（20:00–23:00）每小时 1 次，连续 3–5 次 | 判断是否高峰拥塞、节点时段性劣化 |
| 长期（天/周） | 每日固定时段 1 次，周对比 | 建立基线、发现节点/机场质量趋势 |

## 评分与分级逻辑

评分（0–100，每个目标独立评分，综合分 = 各目标平均）：

- 可达率 30 分：`30 × 可达率%`
- 延迟 25 分：≤ good 满分，≥ bad 0 分，中间线性
- 抖动 20 分：≤ watch 满分，≥ bad 0 分，中间线性
- 丢包 15 分：0% 满分，≥ 2×loss_watch 0 分，中间线性
- 断连 10 分：每出现 1 次突刺 −5 分，最低 0
- IP 惩罚：检测期间 IP 变化 −10 分（综合层面）

分级（含硬性覆盖，硬性覆盖优先于分数）：

- 目标级：每个目标按上表独立分级；连败 ≥ `consec_fail_unavailable` 或可达率 ≤ 0 → 该目标 `unavailable`
- 综合级：**任一目标 `unavailable` → 整体 `unavailable`**；否则按综合分分档

| 等级 | level | 判定标准 | 建议动作 |
|---|---|---|---|
| 稳定 | `stable` | 评分 ≥ 85，且无硬性覆盖 | 保持现状，高峰时段复测 |
| 需关注 | `watch` | 评分 70–84 | 可继续使用，安排换节点候选，关注高峰表现 |
| 不稳定 | `unstable` | 评分 50–69 | 立即换节点/换线路，复测确认 |
| 不可用 | `unavailable` | 评分 < 50，或任一目标不可用 | 停止依赖该节点，排查代理客户端与订阅 |

## 异常原因排查方向与改进建议

| 异常表现 | 可能原因 | 改进建议 |
|---|---|---|
| 全部失败 / 连续失败 ≥3 | 代理未启动、订阅过期、节点被墙 | 检查客户端状态与订阅；换节点；换机场线路 |
| 平均延迟 > 800ms | 节点绕路、带宽拥塞、本地 Wi-Fi 差 | 换就近/低负载节点；直连测本地网络排除 Wi-Fi；切有线 |
| 抖动 > 150ms | 线路质量差、客户端 CPU 高、无线干扰 | 切有线；重启代理客户端；换协议更稳的节点 |
| 偶发失败、可用率 < 95% | 高峰拥塞、节点被限流、GFW 干扰 | 错峰使用；换线路/协议；长期看换机场 |
| 断连突刺 ≥1 | 长连接被掐（TCP reset 类干扰） | 换支持多路复用协议的节点（如 Hysteria2）；固定节点 |
| 出口 IP 变化 | 客户端自动切换/负载均衡 | 客户端中固定节点；否则易触发风控与登录态失效 |
| 吞吐 < 5 Mbps | 节点带宽小或被限速 | 换高带宽节点；错开高峰 |
| 延迟/抖动均好但业务仍异常 | 非网络问题（DNS 分流、浏览器扩展、Cookie） | 转入浏览器侧排查，勿继续折腾节点 |

## 输出：结构化报告 JSON Schema

```json
{
  "meta": {"skill": "proxy-node-stability-check", "version": "2.0.0",
           "checked_at": "ISO8601",
           "node": {"name": "...", "region": "...", "exit_ips": ["..."]}},
  "window": {"samples": 20, "interval_s": 1.0},
  "thresholds": {"latency_good_ms": 500, "...": "..."},
  "targets": [
    {
      "name": "Google", "url": "https://www.google.com/generate_204",
      "metrics": {
        "latency": {"avg_ms": 402, "min_ms": 350, "max_ms": 520, "p90_ms": 480},
        "jitter_ms": 98,
        "availability_pct": 100.0,
        "loss_pct": 0.0,
        "disconnect_bursts": 0,
        "max_consecutive_fail": 0
      },
      "grade": {"score": 95, "level": "stable", "label": "稳定"},
      "anomalies": [],
      "notes": [],
      "evidence": {"samples_total": 20, "samples_ok": 20, "samples_failed": 0,
                   "slow_samples": 0, "failed_codes": [], "soft_codes": []}
    }
  ],
  "overall": {
    "grade": {"score": 86, "level": "stable", "label": "稳定"},
    "anomalies": [{"metric": "目标 · 指标", "detail": "描述"}],
    "notes": ["Claude: 目标返回 403（防护拦截或非正常响应，链路可达，不代表节点故障）"],
    "suggestions": ["建议1", "建议2"],
    "evidence": {"targets": 4, "samples_per_target": 20, "exit_ips": ["..."],
                 "ip_changes": 0, "speed_mbps": 19.9, "window_s": 20.0}
  },
  "suggestions": ["建议1", "建议2"]
}
```

- 其他 agent 消费方式：读取 `proxy_report.json`，直接使用 `overall.grade.level`（stable/watch/unstable/unavailable）、`targets[*]`（逐目标指标与等级）、`overall.anomalies`、`overall.notes`、`overall.suggestions`。
- 复用已有 JSON 重新出图：`python3 scripts/report_image.py proxy_report.json out.png`；重新出 HTML：`python3 scripts/report_html.py proxy_report.json out.html`。

## HTML 报告（主展示形式）

`report_html.py` 生成单文件 HTML（内嵌 CSS，无外部依赖，双击即可用浏览器打开），包含：

1. 标题栏：检查时间、节点、出口 IP、**风险等级徽章**（颜色随等级：绿/黄/橙/红）
2. 综合评分条：0–100 大号评分 + 彩色进度条 + 检测窗口概况
3. **指标表格（核心）**：每行一个检测目标，列 = 检测目标 | 状态（彩色徽章）| 平均延迟 | 抖动 | 可达率 | 丢包 | 断连 | 最长连败
4. 异常项卡片：逐条列出（前缀目标名）；无异常显示"未发现异常项"
5. 备注卡片：防护拦截（403）等非故障提示（蓝色圆点）
6. 证据摘要 + 改进建议：左右双栏
7. 页脚：skill 版本与生成时间

## 问题检查图片

`report_image.py` 生成 1200×900 图片，以**表格为主**呈现：

1. 标题栏：检查时间、节点、**风险等级徽章**（颜色随等级：绿/黄/橙/红）
2. 综合评分条：0–100 评分、检测窗口概况、出口 IP 与吞吐
3. **指标表格（核心）**：每行一个检测目标，列 = 检测目标 | 状态（彩色圆点+文字）| 平均延迟 | 抖动 | 可达率 | 丢包 | 断连 | 最长连败
4. 异常项：逐条列出异常指标与详情（前缀目标名）；无异常显示"未发现异常项"；防护拦截等提示以蓝色备注展示
5. 证据摘要与改进建议：左右并排，建议 top 3
6. 页脚：skill 版本与生成时间，指向 JSON 获取完整数据

## 报告模板

见 `references/report_template.md`——在图片/JSON 之外需要输出人读文本报告时，按该模板填写。
