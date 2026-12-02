# 代理节点稳定性评估报告（人读文本模板）

> 数据来源：`proxy_report.json`。图片/JSON 之外需要给用户输出文本报告时，按下表结构填写。

---

## 一、评估概览

- **评估时间**：`{meta.checked_at}`
- **节点**：`{meta.node.name}`（地区 `{meta.node.region}`，出口 IP `{meta.node.exit_ips}`）
- **检测窗口**：`{overall.evidence.targets}` 个目标 × 每目标 `{overall.evidence.samples_per_target}` 次采样（间隔 `{window.interval_s}`s）
- **综合风险等级**：`{overall.grade.label}`（`{overall.grade.level}`）　**综合评分**：`{overall.grade.score}/100`

## 二、指标明细表（多目标表格）

| 检测目标 | 状态 | 平均延迟 | 抖动 | 可达率 | 丢包 | 断连 | 最长连败 | 评分 |
|---|---|---|---|---|---|---|---|---|
| `{targets[0].name}` | `{targets[0].grade.label}` | `{targets[0].metrics.latency.avg_ms}` ms | `{targets[0].metrics.jitter_ms}` ms | `{targets[0].metrics.availability_pct}`% | `{targets[0].metrics.loss_pct}`% | `{targets[0].metrics.disconnect_bursts}` | `{targets[0].metrics.max_consecutive_fail}` | `{targets[0].grade.score}` |
| … | … | … | … | … | … | … | … | … |

> 说明：可达率 = 获得 HTTP 响应（任意状态码）的样本占比，只有连接失败/超时（000）计入丢包。目标返回 403 等防护拦截码时链路仍视为可达，备注在 `targets[*].notes`。

## 三、异常项

- 逐条列出 `overall.anomalies`（`目标 · 指标：详情`）；为空则写"未发现异常项"。
- 逐条列出 `overall.notes`（防护拦截等非故障提示）。

## 四、证据摘要

- 检测目标数：`{overall.evidence.targets}`，每目标采样 `{overall.evidence.samples_per_target}` 次
- 各目标样本明细见 `targets[*].evidence`（总数 / 成功 / 失败 / 慢样本 / 非2xx3xx码）
- 出口 IP 序列：`{overall.evidence.exit_ips}`，变化次数 `{overall.evidence.ip_changes}`
- 吞吐：`{overall.evidence.speed_mbps}` Mbps（未测则写"未测试"）

## 五、改进建议

按优先级列出 `overall.suggestions`（top 3）：

1. …
2. …
3. …

## 六、复测与跟踪

- 复测情况：第 N 轮 / 结论是否一致 / 是否与基线对比
- 下次建议检测：时间点 + 目的（如"今晚 20:00–23:00 高峰复测"）
