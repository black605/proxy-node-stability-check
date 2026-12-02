#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
report_image.py — 根据评估报告 JSON 生成"问题检查图片"（表格版）
用法: report_image.py <report.json> <output.png|output.svg>
- 有 Pillow 时输出 PNG（1200x900）
- 无 Pillow 时输出 SVG（内容一致，自动降级）
展示: 风险等级、综合评分、多目标指标表格、异常项、证据摘要、改进建议
"""
import json
import os
import sys

W, H = 1200, 900
BG = "#FFFFFF"
PANEL = "#F7F8FA"
BORDER = "#E3E6EA"
HEAD_BG = "#EEF1F4"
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


# 表格列定义: (key, 表头, 列宽)
COLS = [
    ("name", "检测目标", 170),
    ("grade", "状态", 120),
    ("latency", "平均延迟", 140),
    ("jitter", "抖动", 120),
    ("availability", "可达率", 110),
    ("loss", "丢包", 100),
    ("bursts", "断连", 100),
    ("maxconsec", "最长连败", 100),
]
TABLE_X0, TABLE_X1 = 48, W - 48          # 表格左右边界
TABLE_W = TABLE_X1 - TABLE_X0
# 按比例缩放列宽使总和等于 TABLE_W
_COL_TOTAL = sum(c[2] for c in COLS)
COL_W = {k: int(w * TABLE_W / _COL_TOTAL) for k, _, w in COLS}


def cell_value(key, t):
    m = t["metrics"]
    if key == "name":
        return t["name"]
    if key == "grade":
        return t["grade"]["label"]
    if key == "latency":
        v = m["latency"]["avg_ms"]
        return f"{v}" if v is not None else "—"
    if key == "jitter":
        v = m["jitter_ms"]
        return f"{v}" if v is not None else "—"
    if key == "availability":
        return f"{m['availability_pct']}%"
    if key == "loss":
        return f"{m['loss_pct']}%"
    if key == "bursts":
        return str(m["disconnect_bursts"])
    if key == "maxconsec":
        return str(m["max_consecutive_fail"])
    return "—"


def row_style(t):
    return LEVEL_STYLE.get(t["grade"]["level"], LEVEL_STYLE["watch"])


def render_png(report, out_path):
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    font_path = pick_font_path()
    f_title = ImageFont.truetype(font_path, 30) if font_path else ImageFont.load_default()
    f_sub = ImageFont.truetype(font_path, 15) if font_path else ImageFont.load_default()
    f_big = ImageFont.truetype(font_path, 52) if font_path else ImageFont.load_default()
    f_mn = ImageFont.truetype(font_path, 19) if font_path else ImageFont.load_default()
    f_s = ImageFont.truetype(font_path, 17) if font_path else ImageFont.load_default()
    f_tiny = ImageFont.truetype(font_path, 13) if font_path else ImageFont.load_default()
    f_th = ImageFont.truetype(font_path, 17) if font_path else ImageFont.load_default()

    r = report
    meta, o = r["meta"], r["overall"]
    g = o["grade"]
    lv_label, lv_style = LEVEL_STYLE.get(g["level"], LEVEL_STYLE["watch"])
    targets = r["targets"]
    ev = o["evidence"]

    def text(xy, s, font, fill):
        d.text(xy, s, font=font, fill=fill)

    def rrect(x0, y0, x1, y1, rad, fill, outline=None, width=1):
        d.rounded_rectangle([x0, y0, x1, y1], radius=rad, fill=fill, outline=outline, width=width)

    # ---- 头部 ----
    text((48, 34), "代理节点稳定性评估报告", f_title, TEXT)
    text((48, 82), f"检查时间 {meta['checked_at'][:19].replace('T', ' ')} | 节点 {meta['node']['name']}"
                   + (f" ({meta['node']['region']})" if meta['node'].get('region') else ""), f_sub, MUTED)
    bw = 140
    rrect(W - 48 - bw, 30, W - 48, 78, 10, lv_style[0], lv_style[1], 2)
    text((W - 48 - bw + (bw - len(lv_label) * 21) / 2, 44), lv_label, f_mn, lv_style[2])

    # ---- 评分条 ----
    y0 = 106
    rrect(48, y0, W - 48, y0 + 76, 12, PANEL, BORDER, 1)
    text((80, y0 + 12), "综合评分", f_tiny, MUTED)
    text((80, y0 + 26), str(g["score"]), f_big, lv_style[2])
    text((80 + 100, y0 + 58), "/ 100", f_sub, MUTED)
    sx = 300
    text((sx, y0 + 12), f"检测 {ev['targets']} 个目标 × 每目标 {ev['samples_per_target']} 次采样（窗口约 {ev['window_s']}s）", f_s, TEXT)
    text((sx, y0 + 38), "出口IP: " + (", ".join(ev["exit_ips"]) if ev["exit_ips"] else "未检测")
                        + f" | IP变化 {ev['ip_changes']} 次", f_s, MUTED)
    tp = ev.get("speed_mbps")
    text((sx + 560, y0 + 38), f"吞吐 {tp} Mbps" if tp else "吞吐 未测试", f_s, MUTED)

    # ---- 指标表格 ----
    ty = y0 + 92
    th_h = 44
    row_h = 48
    # 表头
    rrect(TABLE_X0, ty, TABLE_X1, ty + th_h, 10, HEAD_BG)
    x = TABLE_X0
    for key, name, _ in COLS:
        text((x + 14, ty + 12), name, f_th, TEXT)
        x += COL_W[key]
    # 分隔线
    d.line([TABLE_X0 + 4, ty + th_h, TABLE_X1 - 4, ty + th_h], fill=BORDER, width=1)
    # 数据行
    yy = ty + th_h
    for t in targets:
        st = row_style(t)[1]  # 色组三元组 (底色, 主色, 深色)
        rrect(TABLE_X0, yy, TABLE_X1, yy + row_h, 10, PANEL, BORDER, 1)
        x = TABLE_X0
        for key, name, _ in COLS:
            v = cell_value(key, t)
            if key == "grade":
                d.ellipse([x + 14, yy + 14, x + 30, yy + 30], fill=st[1])
                text((x + 40, yy + 10), v, f_s, st[2])
            elif key == "name":
                text((x + 14, yy + 11), v, f_s, TEXT)
            else:
                text((x + 14, yy + 11), v, f_s, TEXT)
            x += COL_W[key]
        yy += row_h + 8

    # ---- 异常项 ----
    ay = yy + 8
    rrect(48, ay, W - 48, ay + 108, 12, PANEL, BORDER, 1)
    text((68, ay + 12), "异常项", f_mn, TEXT)
    yy2 = ay + 42
    if o["anomalies"]:
        for a in o["anomalies"][:3]:
            d.ellipse([68, yy2 + 4, 76, yy2 + 12], fill=RED[1])
            text((84, yy2), f"{a['metric']}：{a['detail']}", f_s, TEXT)
            yy2 += 26
    else:
        d.ellipse([68, yy2 + 4, 76, yy2 + 12], fill=GREEN[1])
        text((84, yy2), "未发现异常项", f_s, GREEN[2])
        yy2 += 26
    for n in o.get("notes", [])[:2]:
        d.ellipse([68, yy2 + 4, 76, yy2 + 12], fill=BLUE[1])
        text((84, yy2), n[:40] + ("…" if len(n) > 40 else ""), f_tiny, MUTED)
        yy2 += 22

    # ---- 证据摘要 + 建议（左右并排）----
    ey = ay + 124
    half = (W - 48 - 48 - 16) / 2
    rrect(48, ey, 48 + half, ey + 132, 12, PANEL, BORDER, 1)
    text((68, ey + 12), "证据摘要", f_mn, TEXT)
    eyy = ey + 42
    parts = [
        f"每目标 {ev['samples_per_target']} 次采样",
        f"窗口约 {ev['window_s']}s / 间隔 {r['window']['interval_s']}s",
        f"出口IP变化 {ev['ip_changes']} 次",
    ]
    for p in parts:
        text((68, eyy), p, f_s, TEXT)
        eyy += 26
    rrect(48 + half + 16, ey, W - 48, ey + 132, 12, BLUE[0], BLUE[1], 1)
    text((48 + half + 36, ey + 12), "改进建议", f_mn, BLUE[2])
    syy = ey + 42
    for i, s in enumerate(o["suggestions"][:3], 1):
        text((48 + half + 36, syy), f"{i}. {s[:26]}{'…' if len(s) > 26 else ''}", f_s, TEXT)
        syy += 26

    # ---- 页脚 ----
    text((48, H - 34), f"proxy-node-stability-check v{meta['version']} | 生成于 {meta['checked_at'][:19].replace('T', ' ')} | 详细数据见 proxy_report.json", f_tiny, MUTED)

    img.save(out_path, "PNG")


def render_svg(report, out_path):
    r = report
    meta, o = r["meta"], r["overall"]
    g = o["grade"]
    lv_label, lv_style = LEVEL_STYLE.get(g["level"], LEVEL_STYLE["watch"])
    targets = r["targets"]
    ev = o["evidence"]

    def esc(s):
        return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    y0 = 106
    ty = y0 + 92
    th_h = 44
    row_h = 48
    # 表头
    head = ""
    x = TABLE_X0
    for key, name, _ in COLS:
        head += f'<text x="{x+14}" y="{ty+29}" font-size="17" fill="{TEXT}" font-weight="bold">{esc(name)}</text>'
        x += COL_W[key]
    # 数据行
    rows = ""
    yy = ty + th_h
    for t in targets:
        st = row_style(t)[1]  # 色组三元组 (底色, 主色, 深色)
        x = TABLE_X0
        cells = ""
        for key, name, _ in COLS:
            v = cell_value(key, t)
            if key == "grade":
                cells += (f'<circle cx="{x+22}" cy="{yy+24}" r="8" fill="{st[1]}"/>'
                          f'<text x="{x+40}" y="{yy+29}" font-size="17" fill="{st[2]}">{esc(v)}</text>')
            else:
                cells += f'<text x="{x+14}" y="{yy+29}" font-size="17" fill="{TEXT}">{esc(v)}</text>'
            x += COL_W[key]
        rows += (f'<rect x="{TABLE_X0}" y="{yy}" width="{TABLE_W}" height="{row_h}" rx="10" fill="{PANEL}" stroke="{BORDER}"/>'
                 f'{cells}')
        yy += row_h + 8

    anomalies = ""
    ay = yy + 8
    if o["anomalies"]:
        arows = "".join(
            f'<text x="84" y="{ay+58+i*26}" font-size="17" fill="{TEXT}">{esc(a["metric"])}：{esc(a["detail"])}</text>'
            for i, a in enumerate(o["anomalies"][:3])
        )
        anomalies = f'<circle cx="72" cy="{ay+52}" r="4" fill="{RED[1]}"/>{arows}'
    else:
        anomalies = f'<circle cx="72" cy="{ay+52}" r="4" fill="{GREEN[1]}"/><text x="84" y="{ay+58}" font-size="17" fill="{GREEN[2]}">未发现异常项</text>'

    ey = ay + 124
    half = (W - 48 - 48 - 16) / 2
    ev_lines = "".join(
        f'<text x="68" y="{ey+58+i*26}" font-size="17" fill="{TEXT}">{esc(p)}</text>'
        for i, p in enumerate([
            f"每目标 {ev['samples_per_target']} 次采样",
            f"窗口约 {ev['window_s']}s / 间隔 {r['window']['interval_s']}s",
            f"出口IP变化 {ev['ip_changes']} 次",
        ])
    )
    sug_lines = "".join(
        f'<text x="{48+half+36}" y="{ey+58+i*26}" font-size="17" fill="{TEXT}">{i+1}. {esc(s[:26])}</text>'
        for i, s in enumerate(o["suggestions"][:3])
    )

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="900" viewBox="0 0 1200 900" font-family="PingFang SC, Noto Sans CJK SC, sans-serif">
<rect width="1200" height="900" fill="{BG}"/>
<text x="48" y="56" font-size="30" fill="{TEXT}">代理节点稳定性评估报告</text>
<text x="48" y="82" font-size="15" fill="{MUTED}">检查时间 {esc(meta['checked_at'][:19].replace('T',' '))} | 节点 {esc(meta['node']['name'])}{(' ('+esc(meta['node'].get('region'))+')') if meta['node'].get('region') else ''}</text>
<rect x="{W-188}" y="30" width="140" height="48" rx="10" fill="{lv_style[0]}" stroke="{lv_style[1]}" stroke-width="2"/>
<text x="{W-118-len(lv_label)*10}" y="60" font-size="19" fill="{lv_style[2]}">{lv_label}</text>
<rect x="48" y="{y0}" width="{W-96}" height="76" rx="12" fill="{PANEL}" stroke="{BORDER}"/>
<text x="80" y="{y0+28}" font-size="13" fill="{MUTED}">综合评分</text>
<text x="80" y="{y0+64}" font-size="52" fill="{lv_style[2]}">{g['score']}</text>
<text x="190" y="{y0+58}" font-size="15" fill="{MUTED}">/ 100</text>
<text x="300" y="{y0+28}" font-size="17" fill="{TEXT}">检测 {ev['targets']} 个目标 × 每目标 {ev['samples_per_target']} 次采样（窗口约 {ev['window_s']}s）</text>
<text x="300" y="{y0+56}" font-size="17" fill="{MUTED}">出口IP: {esc(', '.join(ev['exit_ips']) if ev['exit_ips'] else '未检测')} | IP变化 {ev['ip_changes']} 次</text>
<rect x="{TABLE_X0}" y="{ty}" width="{TABLE_W}" height="{th_h}" rx="10" fill="{HEAD_BG}"/>
{head}
{rows}
<rect x="48" y="{ay}" width="{W-96}" height="108" rx="12" fill="{PANEL}" stroke="{BORDER}"/>
<text x="68" y="{ay+28}" font-size="19" fill="{TEXT}">异常项</text>
{anomalies}
<rect x="48" y="{ey}" width="{half}" height="132" rx="12" fill="{PANEL}" stroke="{BORDER}"/>
<text x="68" y="{ey+28}" font-size="19" fill="{TEXT}">证据摘要</text>
{ev_lines}
<rect x="{48+half+16}" y="{ey}" width="{half}" height="132" rx="12" fill="{BLUE[0]}" stroke="{BLUE[1]}"/>
<text x="{48+half+36}" y="{ey+28}" font-size="19" fill="{BLUE[2]}">改进建议</text>
{sug_lines}
<text x="48" y="866" font-size="13" fill="{MUTED}">proxy-node-stability-check v{meta['version']} | 生成于 {esc(meta['checked_at'][:19].replace('T',' '))} | 详细数据见 proxy_report.json</text>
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
