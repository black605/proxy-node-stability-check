#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
report_image.py — 根据评估报告 JSON 生成"问题检查图片"
用法: report_image.py <report.json> <output.png|output.svg>
- 有 Pillow 时输出 PNG（1200x900）
- 无 Pillow 时输出 SVG（内容一致，自动降级）
展示: 风险等级、总评分、各项指标状态、异常项、证据摘要、改进建议
"""
import json
import os
import sys

W, H = 1200, 900
BG = "#FFFFFF"
PANEL = "#F7F8FA"
BORDER = "#E3E6EA"
TEXT = "#1F2329"
MUTED = "#646A73"
GREEN = ("#E1F5EE", "#1D9E75", "#0F6E56")
AMBER = ("#FAEEDA", "#BA7517", "#854F0B")
ORANGE = ("#FAECE7", "#D85A30", "#993C1D")
RED = ("#FCEBEB", "#E24B4A", "#A32D2D")
BLUE = ("#E6F1FB", "#378ADD", "#185FA5")
LEVEL_STYLE = {
    "stable": ("稳定", GREEN),
    "watch": ("需关注", AMBER),
    "unstable": ("不稳定", ORANGE),
    "unavailable": ("不可用", RED),
}

FONT_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]


def pick_font_path():
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def metric_status(metric_key, metrics, th):
    """返回 (状态文本, 样式色组): 优/关注/差"""
    if metric_key == "latency":
        v = metrics["latency"]["avg_ms"]
        if v is None:
            return ("无数据", MUTED)
        if v < th["latency_good_ms"]:
            return ("优", GREEN)
        if v < th["latency_bad_ms"]:
            return ("关注", AMBER)
        return ("差", RED)
    if metric_key == "jitter":
        v = metrics["jitter_ms"]
        if v is None:
            return ("无数据", MUTED)
        if v < th["jitter_watch_ms"]:
            return ("优", GREEN)
        if v < th["jitter_bad_ms"]:
            return ("关注", AMBER)
        return ("差", RED)
    if metric_key == "availability":
        v = metrics["availability_pct"]
        if v >= 100:
            return ("优", GREEN)
        if v >= th["avail_watch_pct"]:
            return ("关注", AMBER)
        return ("差", RED)
    if metric_key == "loss":
        v = metrics["loss_pct"]
        if v <= 0:
            return ("优", GREEN)
        if v <= th["loss_watch_pct"]:
            return ("关注", AMBER)
        return ("差", RED)
    if metric_key == "bursts":
        v = metrics["disconnect_bursts"]
        if v == 0:
            return ("优", GREEN)
        if v == 1:
            return ("关注", AMBER)
        return ("差", RED)
    if metric_key == "ip":
        v = metrics["ip_changes"]
        if v == 0:
            return ("优", GREEN)
        if v == 1:
            return ("关注", AMBER)
        return ("差", RED)
    return ("", MUTED)


def metric_value(metric_key, metrics):
    m = metrics
    if metric_key == "latency":
        v = m["latency"]["avg_ms"]
        return f"{v} ms" if v is not None else "—"
    if metric_key == "jitter":
        v = m["jitter_ms"]
        return f"{v} ms" if v is not None else "—"
    if metric_key == "availability":
        return f"{m['availability_pct']}%"
    if metric_key == "loss":
        return f"{m['loss_pct']}%"
    if metric_key == "bursts":
        return f"{m['disconnect_bursts']} 次"
    if metric_key == "ip":
        return f"{m['ip_changes']} 次"
    return "—"


METRIC_DEFS = [
    ("latency", "平均延迟", "阈值: 优<{latency_good_ms}ms / 差>{latency_bad_ms}ms"),
    ("jitter", "抖动", "阈值: 优<{jitter_watch_ms}ms / 差>{jitter_bad_ms}ms"),
    ("availability", "可用率", "阈值: 关注线 {avail_watch_pct}%"),
    ("loss", "丢包率", "阈值: 关注线 {loss_watch_pct}%"),
    ("bursts", "断连突刺", "连续≥{burst_fail_min}次失败记 1 次"),
    ("ip", "出口IP变化", "检测期间 IP 切换次数"),
]


def render_png(report, out_path):
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    font_path = pick_font_path()
    f_title = ImageFont.truetype(font_path, 30) if font_path else ImageFont.load_default()
    f_sub = ImageFont.truetype(font_path, 15) if font_path else ImageFont.load_default()
    f_big = ImageFont.truetype(font_path, 56) if font_path else ImageFont.load_default()
    f_m = ImageFont.truetype(font_path, 24) if font_path else ImageFont.load_default()
    f_mn = ImageFont.truetype(font_path, 19) if font_path else ImageFont.load_default()
    f_s = ImageFont.truetype(font_path, 16) if font_path else ImageFont.load_default()
    f_tiny = ImageFont.truetype(font_path, 13) if font_path else ImageFont.load_default()

    r = report
    meta, m, g = r["meta"], r["metrics"], r["grade"]
    th = r["thresholds"]
    lv_label, lv_style = LEVEL_STYLE.get(g["level"], LEVEL_STYLE["watch"])

    def text(xy, s, font, fill):
        d.text(xy, s, font=font, fill=fill)

    def rrect(x0, y0, x1, y1, r, fill, outline=None, width=1):
        d.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=fill, outline=outline, width=width)

    # ---- 头部 ----
    text((48, 36), "代理节点稳定性评估报告", f_title, TEXT)
    text((48, 86), f"检查时间 {meta['checked_at'][:19].replace('T', ' ')} | 节点 {meta['node']['name']}" +
                   (f" ({meta['node']['region']})" if meta['node'].get('region') else "") +
                   f" | 目标 {meta['target']}", f_sub, MUTED)
    bw = 130
    rrect(W - 48 - bw, 32, W - 48, 76, 10, lv_style[0], lv_style[1], 2)
    text((W - 48 - bw + (bw - len(lv_label) * 21) / 2, 44), lv_label, ImageFont.truetype(font_path, 21) if font_path else f_m, lv_style[2])

    # ---- 评分卡 ----
    y0 = 116
    rrect(48, y0, W - 48, y0 + 118, 14, PANEL, BORDER, 1)
    text((80, y0 + 18), "综合评分", f_s, MUTED)
    text((80, y0 + 44), str(g["score"]), f_big, lv_style[2])
    text((80 + 110, y0 + 78), "/ 100", f_sub, MUTED)
    sx = 300
    text((sx, y0 + 20), f"样本 {r['window']['samples']} 次 × 间隔 {r['window']['interval_s']}s（窗口约 {r['evidence']['window_s']}s）", f_s, TEXT)
    text((sx, y0 + 46), f"成功 {r['evidence']['samples_ok']} / 失败 {r['evidence']['samples_failed']} / 慢样本 {r['evidence']['slow_samples']}", f_s, TEXT)
    text((sx, y0 + 72), "出口IP: " + (", ".join(meta["node"]["exit_ips"]) if meta["node"]["exit_ips"] else "未知"), f_s, MUTED)
    tp = m.get("throughput_mbps")
    text((sx, y0 + 96), f"吞吐: {tp} Mbps" if tp else "吞吐: 未测试", f_s, MUTED)

    # ---- 指标卡 ----
    y0 = 254
    cell_w, cell_h, gap = 360, 108, 16
    for idx, (key, name, th_tpl) in enumerate(METRIC_DEFS):
        col, row = idx % 3, idx // 3
        cx = 48 + col * (cell_w + gap)
        cy = y0 + row * (cell_h + gap)
        st_text, st_style = metric_status(key, m, th)
        rrect(cx, cy, cx + cell_w, cy + cell_h, 12, PANEL, BORDER, 1)
        text((cx + 20, cy + 16), name, f_mn, TEXT)
        text((cx + 20, cy + 46), metric_value(key, m), f_m, st_style[2] if st_style != MUTED else TEXT)
        dot = st_style[1] if st_style != MUTED else "#B4B2A9"
        d.ellipse([cx + 20 + 110, cy + 52, cx + 20 + 126, cy + 62], fill=dot)
        text((cx + 20 + 134, cy + 52), st_text, f_tiny, st_style[2] if st_style != MUTED else MUTED)
        text((cx + 20, cy + 82), th_tpl.format(**th), f_tiny, MUTED)

    # ---- 异常项 ----
    y0 = 494
    rrect(48, y0, W - 48, y0 + 128, 14, PANEL, BORDER, 1)
    text((68, y0 + 14), "异常项", f_mn, TEXT)
    if r["anomalies"]:
        yy = y0 + 44
        for a in r["anomalies"][:5]:
            d.ellipse([68, yy + 5, 76, yy + 13], fill=RED[1])
            text((84, yy), f"{a['metric']}：{a['detail']}", f_s, TEXT)
            yy += 26
    else:
        d.ellipse([68, y0 + 52, 76, y0 + 60], fill=GREEN[1])
        text((84, y0 + 46), "未发现异常项", f_s, GREEN[2])

    # ---- 证据摘要 ----
    y0 = 638
    rrect(48, y0, W - 48, y0 + 86, 14, PANEL, BORDER, 1)
    text((68, y0 + 14), "证据摘要", f_mn, TEXT)
    lat = m["latency"]
    parts = [f"延迟 平均{lat['avg_ms']}ms / 最小{lat['min_ms']}ms / 最大{lat['max_ms']}ms / P90 {lat['p90_ms']}ms" if lat["avg_ms"] is not None else "延迟 无有效样本",
             f"抖动 {m['jitter_ms']}ms", f"最长连续失败 {m['max_consecutive_fail']} 次"]
    text((68, y0 + 42), "  |  ".join(parts), f_s, TEXT)

    # ---- 建议 ----
    y0 = 740
    rrect(48, y0, W - 48, y0 + 112, 14, BLUE[0], BLUE[1], 1)
    text((68, y0 + 14), "改进建议", f_mn, BLUE[2])
    yy = y0 + 44
    for i, s in enumerate(r["suggestions"][:3], 1):
        text((68, yy), f"{i}. {s}", f_s, TEXT)
        yy += 28

    # ---- 页脚 ----
    text((48, H - 36), f"proxy-node-stability-check v{meta['version']} | 生成于 {meta['checked_at'][:19].replace('T', ' ')} | 详细数据见 proxy_report.json", f_tiny, MUTED)

    img.save(out_path, "PNG")


def render_svg(report, out_path):
    r = report
    meta, m, g = r["meta"], r["metrics"], r["grade"]
    th = r["thresholds"]
    lv_label, lv_style = LEVEL_STYLE.get(g["level"], LEVEL_STYLE["watch"])

    def esc(s):
        return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    cells = []
    cell_w, cell_h, gap = 360, 108, 16
    for idx, (key, name, th_tpl) in enumerate(METRIC_DEFS):
        col, row = idx % 3, idx // 3
        cx = 48 + col * (cell_w + gap)
        cy = 254 + row * (cell_h + gap)
        st_text, st_style = metric_status(key, m, th)
        c = st_style[2] if st_style != MUTED else "#1F2329"
        cells.append(f'<g><rect x="{cx}" y="{cy}" width="{cell_w}" height="{cell_h}" rx="12" fill="{PANEL}" stroke="{BORDER}"/>'
                     f'<text x="{cx+20}" y="{cy+30}" font-size="19" fill="{TEXT}">{esc(name)}</text>'
                     f'<text x="{cx+20}" y="{cy+64}" font-size="24" fill="{c}">{esc(metric_value(key, m))}</text>'
                     f'<circle cx="{cx+152}" cy="{cy+58}" r="7" fill="{st_style[1] if st_style != MUTED else "#B4B2A9"}"/>'
                     f'<text x="{cx+168}" y="{cy+64}" font-size="13" fill="{c}">{esc(st_text)}</text>'
                     f'<text x="{cx+20}" y="{cy+94}" font-size="13" fill="{MUTED}">{esc(th_tpl.format(**th))}</text></g>')

    anomalies = ""
    if r["anomalies"]:
        rows = "".join(
            f'<text x="84" y="{494+58+i*26}" font-size="16" fill="{TEXT}">{esc(a["metric"])}：{esc(a["detail"])}</text>'
            for i, a in enumerate(r["anomalies"][:5])
        )
        anomalies = f'<circle cx="72" cy="{494+52}" r="4" fill="{RED[1]}"/>{rows}'
    else:
        anomalies = f'<circle cx="72" cy="{494+52}" r="4" fill="{GREEN[1]}"/><text x="84" y="{494+58}" font-size="16" fill="{GREEN[2]}">未发现异常项</text>'

    lat = m["latency"]
    if lat["avg_ms"] is not None:
        ev = (f"延迟 平均{lat['avg_ms']}ms / 最小{lat['min_ms']}ms / 最大{lat['max_ms']}ms / P90 {lat['p90_ms']}ms"
              f"  |  抖动 {m['jitter_ms']}ms  |  最长连续失败 {m['max_consecutive_fail']} 次")
    else:
        ev = "延迟 无有效样本"
    sugs = "".join(f'<text x="68" y="{740+58+i*28}" font-size="16" fill="{TEXT}">{i+1}. {esc(s)}</text>'
                   for i, s in enumerate(r["suggestions"][:3]))

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="900" viewBox="0 0 1200 900" font-family="PingFang SC, Noto Sans CJK SC, sans-serif">
<rect width="1200" height="900" fill="{BG}"/>
<text x="48" y="56" font-size="30" fill="{TEXT}">代理节点稳定性评估报告</text>
<text x="48" y="86" font-size="15" fill="{MUTED}">检查时间 {esc(meta['checked_at'][:19].replace('T',' '))} | 节点 {esc(meta['node']['name'])}{(' ('+esc(meta['node'].get('region'))+')') if meta['node'].get('region') else ''} | 目标 {esc(meta['target'])}</text>
<rect x="{W-178}" y="32" width="130" height="44" rx="10" fill="{lv_style[0]}" stroke="{lv_style[1]}" stroke-width="2"/>
<text x="{W-113-len(lv_label)*10}" y="60" font-size="21" fill="{lv_style[2]}">{lv_label}</text>
<rect x="48" y="116" width="1104" height="118" rx="14" fill="{PANEL}" stroke="{BORDER}"/>
<text x="80" y="148" font-size="16" fill="{MUTED}">综合评分</text>
<text x="80" y="200" font-size="56" fill="{lv_style[2]}">{g['score']}</text>
<text x="200" y="196" font-size="15" fill="{MUTED}">/ 100</text>
<text x="300" y="150" font-size="16" fill="{TEXT}">样本 {r['window']['samples']} 次 × 间隔 {r['window']['interval_s']}s（窗口约 {r['evidence']['window_s']}s）</text>
<text x="300" y="176" font-size="16" fill="{TEXT}">成功 {r['evidence']['samples_ok']} / 失败 {r['evidence']['samples_failed']} / 慢样本 {r['evidence']['slow_samples']}</text>
<text x="300" y="202" font-size="16" fill="{MUTED}">出口IP: {esc(', '.join(meta['node']['exit_ips']) if meta['node']['exit_ips'] else '未知')}</text>
{"".join(cells)}
<rect x="48" y="494" width="1104" height="128" rx="14" fill="{PANEL}" stroke="{BORDER}"/>
<text x="68" y="522" font-size="19" fill="{TEXT}">异常项</text>
{anomalies}
<rect x="48" y="638" width="1104" height="86" rx="14" fill="{PANEL}" stroke="{BORDER}"/>
<text x="68" y="666" font-size="19" fill="{TEXT}">证据摘要</text>
<text x="68" y="696" font-size="16" fill="{TEXT}">{esc(ev)}</text>
<rect x="48" y="740" width="1104" height="112" rx="14" fill="{BLUE[0]}" stroke="{BLUE[1]}"/>
<text x="68" y="768" font-size="19" fill="{BLUE[2]}">改进建议</text>
{sugs}
<text x="48" y="864" font-size="13" fill="{MUTED}">proxy-node-stability-check v{meta['version']} | 生成于 {esc(meta['checked_at'][:19].replace('T',' '))} | 详细数据见 proxy_report.json</text>
</svg>'''
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)


def main():
    if len(sys.argv) < 3:
        print("用法: report_image.py <report.json> <output.png|output.svg>")
        sys.exit(2)
    report = json.load(open(sys.argv[1], encoding="utf-8"))
    out = sys.argv[2]
    try:
        render_png(report, out)
        print(f"图片已生成: {out}")
    except ImportError:
        out_svg = out.rsplit(".", 1)[0] + ".svg"
        render_svg(report, out_svg)
        print(f"Pillow 缺失，已生成 SVG: {out_svg}")
    except Exception as e:  # noqa: BLE001
        out_svg = out.rsplit(".", 1)[0] + ".svg"
        try:
            render_svg(report, out_svg)
            print(f"PNG 生成失败({e})，已降级 SVG: {out_svg}")
        except Exception as e2:  # noqa: BLE001
            print(f"图片生成失败: {e2}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
