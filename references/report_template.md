# 代理节点稳定性评估报告（人读文本模板）

> 数据来源：`proxy_report.json`。图片/JSON 之外需要给用户输出文本报告时，按下表结构填写。

---

## 一、评估概览

- **评估时间**：`{meta.checked_at}`
- **节点**：`{meta.node.name}`（地区 `{meta.node.region}`，出口 IP `{meta.node.exit_ips}`）
- **探测目标**：`{meta.target}`
- **检测窗口**：`{window.samples}` 次采样 × 间隔 `{window.interval_s}`s
- **风险等级**：`{grade.label}`（`{grade.level}`）　**评分**：`{grade.score}/100`

## 二、指标明细

| 指标 | 实测值 | 阈值参考 | 状态 |
|---|---|---|---|
| 平均延迟 | `{metrics.latency.avg_ms}` ms | 优 < `{thresholds.latency_good_ms}` / 差 > `{thresholds.latency_bad_ms}` | 优/关注/差 |
| 延迟范围 | min `{min_ms}` / max `{max_ms}` / P90 `{p90_ms}` ms | — | — |
| 抖动 | `{metrics.jitter_ms}` ms | 优 < `{thresholds.jitter_watch_ms}` / 差 > `{thresholds.jitter_bad_ms}` | 优/关注/差 |
| 可用率 | `{metrics.availability_pct}` % | 关注线 `{thresholds.avail_watch_pct}`% | 优/关注/差 |
| 丢包率 | `{metrics.loss_pct}` % | 关注线 `{thresholds.loss_watch_pct}`% | 优/关注/差 |
| 断连突刺 | `{metrics.disconnect_bursts}` 次 | 连续 ≥ `{thresholds.burst_fail_min}` 次失败计 1 次 | 优/关注/差 |
| 最长连续失败 | `{metrics.max_consecutive_fail}` 次 | 不可用线 `{thresholds.consec_fail_unavailable}` | — |
| 出口 IP 变化 | `{metrics.ip_changes}` 次 | 0 次为优 | 优/关注/差 |
| 吞吐 | `{metrics.throughput_mbps}` Mbps（未测则填"未测试"） | 5 Mbps 以下偏弱 | — |

## 三、异常项

- 逐条列出 `anomalies`（`指标：详情`）；为空则写"未发现异常项"。

## 四、证据摘要

- 样本：`{evidence.samples_total}` 次，成功 `{evidence.samples_ok}`，失败 `{evidence.samples_failed}`，慢样本(>1s) `{evidence.slow_samples}`
- 失败状态码：`{evidence.failed_codes}`（为空不写）
- 出口 IP 序列：`{evidence.exit_ips}`

## 五、改进建议

按优先级列出 `suggestions`（top 3）：

1. …
2. …
3. …

## 六、复测与跟踪

- 复测情况：第 N 轮 / 结论是否一致 / 是否与基线对比
- 下次建议检测：时间点 + 目的（如"今晚 20:00–23:00 高峰复测"）
