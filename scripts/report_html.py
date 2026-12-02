#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
report_html.py — 根据评估报告 JSON 生成 HTML 报告页（单文件、内嵌 CSS、无外部依赖）
用法: report_html.py <report.json> <output.html>
"""
import html
import json
import sys

LEVEL_COLORS = {
    "stable": ("#1D9E75", "#E1F5EE"),
    "watch": ("#BA7517", "#FAEEDA"),
    "unstable": ("#D85A30", "#FAECE7"),
    "unavailable": ("#E24B4A", "#FCEBEB"),
}

CSS = """
:root { --text:#1F2329; --muted:#646A73; --border:#E3E6EA; --panel:#F7F8FA; }
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:-apple-system,"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;
       background:#F2F4F7; color:var(--text); padding:32px 16px; }
.page { max-width:1080px; margin:0 auto; }
.card { background:#fff; border:1px solid var(--border); border-radius:14px;
        box-shadow:0 1px 3px rgba(31,35,41,.06); margin-bottom:16px; overflow:hidden; }
.head { display:flex; align-items:center; justify-content:space-between;
        padding:24px 28px; flex-wrap:wrap; gap:12px; }
.head h1 { font-size:22px; font-weight:600; }
.head .sub { font-size:13px; color:var(--muted); margin-top:6px; }
.badge { display:inline-flex; align-items:center; gap:8px; padding:10px 22px;
         border-radius:999px; font-size:17px; font-weight:600; }
.badge .dot { width:10px; height:10px; border-radius:50%; }
.scorebar { display:flex; align-items:center; gap:24px; padding:20px 28px; flex-wrap:wrap; }
.score-num { font-size:52px; font-weight:700; line-height:1; }
.score-num small { font-size:15px; color:var(--muted); font-weight:400; }
.bar-wrap { flex:1; min-width:280px; }
.bar { height:10px; background:#EEF0F3; border-radius:999px; overflow:hidden; }
.bar i { display:block; height:100%; border-radius:999px; }
.score-meta { font-size:13px; color:var(--muted); margin-top:10px; line-height:1.7; }
table { width:100%; border-collapse:collapse; }
th { background:var(--panel); font-size:13px; color:var(--muted); font-weight:600;
     text-align:left; padding:12px 16px; border-bottom:1px solid var(--border); }
td { padding:14px 16px; font-size:15px; border-bottom:1px solid var(--border); }
tr:last-child td { border-bottom:none; }
tr:hover td { background:#FAFBFC; }
.pill { display:inline-flex; align-items:center; gap:7px; padding:4px 12px;
        border-radius:999px; font-size:13px; font-weight:600; }
.pill .dot { width:8px; height:8px; border-radius:50%; }
.sec { padding:20px 28px; }
.sec h2 { font-size:15px; font-weight:600; margin-bottom:12px; }
.li { display:flex; gap:10px; font-size:14px; line-height:1.7; padding:3px 0; }
.li .dot { width:8px; height:8px; border-radius:50%; margin-top:7px; flex:none; }
.notes .li { color:var(--muted); font-size:13px; }
.cols { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
@media (max-width:760px){ .cols{grid-template-columns:1fr;} }
.sugg { background:#EFF6FC; border:1px solid #CFE3F5; }
.sugg .li { font-size:14px; }
.foot { text-align:center; font-size:12px; color:var(--muted); padding:16px; }
"""


def esc(s):
    return html.escape(str(s), quote=True)


def fmt_latency(m):
    lat = m["latency"]
    if lat["avg_ms"] is None:
        return "—"
    return f"{lat['avg_ms']} <small style='color:#646A73;font-size:12px'>ms</small>"


def render(report):
    meta = report["meta"]
    o = report["overall"]
    g = o["grade"]
    ev = o["evidence"]
    main_c, bg_c = LEVEL_COLORS.get(g["level"], LEVEL_COLORS["watch"])
    label = g["label"]

    # 头部
    node_line = esc(meta["node"]["name"])
    if meta["node"].get("region"):
        node_line += f"（{esc(meta['node']['region'])}）"
    ips = "、".join(esc(ip) for ip in meta["node"].get("exit_ips", [])) or "未检测"
    head = f"""
<div class="page">
  <div class="card">
    <div class="head">
      <div>
        <h1>代理节点稳定性评估报告</h1>
        <div class="sub">检查时间 {esc(meta['checked_at'][:19].replace('T', ' '))} ｜ 节点 {node_line} ｜ 出口 IP {ips}</div>
      </div>
      <span class="badge" style="background:{bg_c};color:{main_c}">
        <span class="dot" style="background:{main_c}"></span>{esc(label)}
      </span>
    </div>
    <div class="scorebar">
      <div class="score-num" style="color:{main_c}">{g['score']}<small> / 100</small></div>
      <div class="bar-wrap">
        <div class="bar"><i style="width:{g['score']}%;background:{main_c}"></i></div>
        <div class="score-meta">
          检测 {ev['targets']} 个目标 × 每目标 {ev['samples_per_target']} 次采样（窗口约 {ev['window_s']}s，间隔 {report['window']['interval_s']}s）<br>
          出口 IP 变化 {ev['ip_changes']} 次 ｜ 吞吐 {f"{ev['speed_mbps']} Mbps" if ev.get('speed_mbps') else '未测试'}
        </div>
      </div>
    </div>
  </div>
"""

    # 指标表格
    rows_html = ""
    for t in report["targets"]:
        m = t["metrics"]
        c, b = LEVEL_COLORS.get(t["grade"]["level"], LEVEL_COLORS["watch"])
        rows_html += f"""
      <tr>
        <td style="font-weight:600">{esc(t['name'])}</td>
        <td><span class="pill" style="background:{b};color:{c}"><span class="dot" style="background:{c}"></span>{esc(t['grade']['label'])}</span></td>
        <td>{fmt_latency(m)}</td>
        <td>{m['jitter_ms'] if m['jitter_ms'] is not None else '—'}<small style='color:#646A73;font-size:12px'> ms</small></td>
        <td>{m['availability_pct']}%</td>
        <td>{m['loss_pct']}%</td>
        <td>{m['disconnect_bursts']}</td>
        <td>{m['max_consecutive_fail']}</td>
      </tr>"""
    table = f"""
  <div class="card">
    <table>
      <thead><tr><th>检测目标</th><th>状态</th><th>平均延迟</th><th>抖动</th><th>可达率</th><th>丢包</th><th>断连</th><th>最长连败</th></tr></thead>
      <tbody>{rows_html}
      </tbody>
    </table>
    <div class="sec notes" style="padding-top:4px">
      <div class="li"><span class="dot" style="background:#378ADD"></span><span>可达率：获得 HTTP 响应（任意状态码）即计可达，仅连接失败/超时计入丢包；403 等防护拦截码不视为节点故障。</span></div>
    </div>
  </div>
"""

    # 异常项
    if o["anomalies"]:
        items = "".join(
            f'<div class="li"><span class="dot" style="background:#E24B4A"></span><span><b>{esc(a["metric"])}</b>：{esc(a["detail"])}</span></div>'
            for a in o["anomalies"][:6])
    else:
        items = '<div class="li"><span class="dot" style="background:#1D9E75"></span><span>未发现异常项</span></div>'
    anomaly_card = f"""
  <div class="card">
    <div class="sec">
      <h2>异常项</h2>
      {items}
    </div>
  </div>
"""

    # 备注
    notes_html = ""
    if o.get("notes"):
        note_items = "".join(
            f'<div class="li"><span class="dot" style="background:#378ADD"></span><span>{esc(n)}</span></div>'
            for n in o["notes"])
        notes_html = f"""
  <div class="card">
    <div class="sec notes">
      <h2>备注</h2>
      {note_items}
    </div>
  </div>
"""

    # 证据 + 建议
    ev_lines = []
    for t in report["targets"][:4]:
        e = t["evidence"]
        ev_lines.append(f"{esc(t['name'])}：{e['samples_total']} 次采样，成功 {e['samples_ok']}，失败 {e['samples_failed']}，慢样本(&gt;1s) {e['slow_samples']}"
                        + (f"，非2xx/3xx码 {', '.join(e['soft_codes'])}" if e.get('soft_codes') else ""))
    ev_items = "".join(f'<div class="li"><span class="dot" style="background:#8A9099"></span><span>{l}</span></div>' for l in ev_lines)
    sug_items = "".join(
        f'<div class="li"><span class="dot" style="background:#378ADD"></span><span>{esc(s)}</span></div>'
        for s in o["suggestions"][:4])
    cols = f"""
  <div class="cols">
    <div class="card">
      <div class="sec">
        <h2>证据摘要</h2>
        {ev_items}
      </div>
    </div>
    <div class="card sugg">
      <div class="sec">
        <h2>改进建议</h2>
        {sug_items}
      </div>
    </div>
  </div>
"""

    foot = f"""
  <div class="foot">proxy-node-stability-check v{esc(meta['version'])} ｜ 生成于 {esc(meta['checked_at'][:19].replace('T', ' '))} ｜ 完整数据见 proxy_report.json</div>
</div>
"""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>代理节点稳定性评估报告 · {esc(label)} {g['score']}/100</title>
<style>{CSS}</style>
</head>
<body>
{head}{table}{anomaly_card}{notes_html}{cols}{foot}
</body>
</html>
"""


def main():
    if len(sys.argv) < 3:
        print("用法: report_html.py <report.json> <output.html>")
        sys.exit(2)
    report = json.load(open(sys.argv[1], encoding="utf-8"))
    out = sys.argv[2]
    with open(out, "w", encoding="utf-8") as f:
        f.write(render(report))
    print(f"HTML 报告已生成: {out}")


if __name__ == "__main__":
    main()
