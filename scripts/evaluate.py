#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
evaluate.py — 代理节点稳定性评估：多目标采样聚合、评分分级、异常判定、建议生成
由 check.sh 调用；也可单独使用。
输出: 结构化 JSON 报告（proxy_report.json），schema 见 SKILL.md
"""
import argparse
import json
import statistics
import sys
from datetime import datetime, timezone


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--targets-file", required=True,
                   help="JSON 数组: [{\"name\":..,\"url\":..,\"file\":samples.tsv}, ...]")
    p.add_argument("--ips-file", default="")
    p.add_argument("--samples", type=int, default=20)
    p.add_argument("--interval", type=float, default=1.0)
    p.add_argument("--node-name", default="")
    p.add_argument("--node-region", default="")
    p.add_argument("--thresholds", default="{}")
    p.add_argument("--speed-bps", default="")
    p.add_argument("--out", default="proxy_report.json")
    return p.parse_args()


DEFAULT_TH = {
    "latency_good_ms": 500,
    "latency_bad_ms": 800,
    "jitter_watch_ms": 80,
    "jitter_bad_ms": 150,
    "avail_watch_pct": 95,
    "loss_watch_pct": 5,
    "burst_fail_min": 2,
    "consec_fail_unavailable": 3,
}


def load_rows(path):
    rows = []
    with open(path) as f:
        for line in f:
            parts = line.split()
            if len(parts) < 2:
                rows.append({"code": "000", "total": None, "connect": None})
                continue
            code = parts[0]
            try:
                total = float(parts[1])
            except ValueError:
                total = None
            try:
                connect = float(parts[2]) if len(parts) > 2 else None
            except ValueError:
                connect = None
            rows.append({"code": code, "total": total, "connect": connect})
    return rows


def is_reachable(code):
    """代理链路可达性: 任何 HTTP 响应码(2xx/3xx/4xx/5xx)都说明链路已通;
    只有 000(连接失败/超时) 才算不可达。403 等防护拦截不代表节点问题。"""
    return code != "000"


def load_ips(path):
    ips = []
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and line not in ips:
                    ips.append(line)
    except FileNotFoundError:
        pass
    return ips


def eval_target(tname, turl, rows, TH):
    """对单个目标计算指标/评分/异常，返回 target 报告 dict"""
    total = len(rows)
    ok = [r for r in rows if is_reachable(r["code"])]
    ok_times = [r["total"] for r in ok if r["total"] is not None]
    n_ok = len(ok)
    n_fail = total - n_ok

    # 非 2xx/3xx 响应码（防护拦截等）：链路可达，但记录供参考
    soft_codes = sorted({r["code"] for r in rows
                         if r["code"] != "000" and not (r["code"].startswith("2") or r["code"].startswith("3"))})

    latency = {}
    jitter_ms = None
    if ok_times:
        st = sorted(ok_times)
        p90_idx = min(int(len(st) * 0.9), len(st) - 1)
        latency = {
            "avg_ms": round(statistics.mean(st) * 1000),
            "min_ms": round(st[0] * 1000),
            "max_ms": round(st[-1] * 1000),
            "p90_ms": round(st[p90_idx] * 1000),
        }
        jitter_ms = round(statistics.pstdev(st) * 1000) if len(st) > 1 else 0
    else:
        latency = {"avg_ms": None, "min_ms": None, "max_ms": None, "p90_ms": None}

    availability_pct = round(n_ok / total * 100, 1) if total else 0.0
    loss_pct = round(100 - availability_pct, 1)

    # 断连突刺与最长连续失败
    bursts = 0
    max_consec = 0
    run = 0
    for r in rows:
        if is_reachable(r["code"]):
            if run >= TH["burst_fail_min"]:
                bursts += 1
            run = 0
        else:
            run += 1
            max_consec = max(max_consec, run)
    if run >= TH["burst_fail_min"]:
        bursts += 1

    # ---- 评分（0-100）----
    avail_pts = 30 * availability_pct / 100
    if latency["avg_ms"] is not None:
        a = latency["avg_ms"]
        g, b = TH["latency_good_ms"], TH["latency_bad_ms"]
        if a <= g:
            lat_pts = 25
        elif a >= b:
            lat_pts = 0
        else:
            lat_pts = 25 * (b - a) / (b - g)
    else:
        lat_pts = 0
    if jitter_ms is not None:
        w, b = TH["jitter_watch_ms"], TH["jitter_bad_ms"]
        if jitter_ms <= w:
            jit_pts = 20
        elif jitter_ms >= b:
            jit_pts = 0
        else:
            jit_pts = 20 * (b - jitter_ms) / (b - w)
    else:
        jit_pts = 0
    if loss_pct <= 0:
        loss_pts = 15
    elif loss_pct >= TH["loss_watch_pct"] * 2:
        loss_pts = 0
    else:
        loss_pts = 15 * (1 - loss_pct / (TH["loss_watch_pct"] * 2))
    burst_pts = max(0, 10 - bursts * 5)
    score = max(0, min(100, round(avail_pts + lat_pts + jit_pts + loss_pts + burst_pts)))

    # ---- 分级（含硬性覆盖）----
    if availability_pct <= 0 or max_consec >= TH["consec_fail_unavailable"]:
        level, label = "unavailable", "不可用"
    elif score >= 85:
        level, label = "stable", "稳定"
    elif score >= 70:
        level, label = "watch", "需关注"
    elif score >= 50:
        level, label = "unstable", "不稳定"
    else:
        level, label = "unavailable", "不可用"

    # ---- 异常项 ----
    anomalies = []
    if latency["avg_ms"] is not None and latency["avg_ms"] > TH["latency_bad_ms"]:
        anomalies.append({"metric": "平均延迟", "detail": f"{latency['avg_ms']}ms 超过阈值 {TH['latency_bad_ms']}ms"})
    if jitter_ms is not None and jitter_ms > TH["jitter_bad_ms"]:
        anomalies.append({"metric": "抖动", "detail": f"{jitter_ms}ms 超过阈值 {TH['jitter_bad_ms']}ms"})
    if availability_pct < TH["avail_watch_pct"]:
        anomalies.append({"metric": "可达率", "detail": f"{availability_pct}% 低于关注线 {TH['avail_watch_pct']}%"})
    if loss_pct > TH["loss_watch_pct"]:
        anomalies.append({"metric": "丢包率", "detail": f"{loss_pct}% 超过关注线 {TH['loss_watch_pct']}%"})
    if bursts > 0:
        anomalies.append({"metric": "断连频率", "detail": f"检测窗口内出现 {bursts} 次断连突刺(连续≥{TH['burst_fail_min']}次失败)"})
    if total and n_ok == 0:
        anomalies.append({"metric": "连通性", "detail": "全部请求失败，目标不可达"})

    slow_samples = [r for r in ok if r["total"] is not None and r["total"] > 1.0]
    failed_detail = [r["code"] for r in rows if not is_reachable(r["code"])]

    notes = []
    if soft_codes:
        notes.append(f"目标返回 {'/'.join(soft_codes)}（防护拦截或非正常响应，链路可达，不代表节点故障）")

    return {
        "name": tname,
        "url": turl,
        "metrics": {
            "latency": latency,
            "jitter_ms": jitter_ms,
            "availability_pct": availability_pct,
            "loss_pct": loss_pct,
            "disconnect_bursts": bursts,
            "max_consecutive_fail": max_consec,
        },
        "grade": {"score": score, "level": level, "label": label},
        "anomalies": anomalies,
        "notes": notes,
        "evidence": {
            "samples_total": total,
            "samples_ok": n_ok,
            "samples_failed": n_fail,
            "slow_samples": len(slow_samples),
            "failed_codes": failed_detail[:10],
            "soft_codes": soft_codes,
        },
    }


def build_suggestions(targets, TH, ip_changes, speed_mbps):
    s = []
    unavailable_targets = [t["name"] for t in targets if t["grade"]["level"] == "unavailable"]
    if unavailable_targets:
        s.append(f"{'、'.join(unavailable_targets)} 不可达：先检查代理客户端状态与订阅是否过期，再切换节点复测")
    for t in targets:
        m = t["metrics"]
        if t["grade"]["level"] == "unavailable":
            continue
        if m["availability_pct"] < TH["avail_watch_pct"]:
            s.append(f"{t['name']} 可达率低于关注线：疑似高峰拥塞或目标限流，换节点并错峰复测")
        lat = m["latency"]["avg_ms"]
        if lat is not None and lat > TH["latency_bad_ms"]:
            s.append(f"{t['name']} 延迟过高：优先换就近/低负载节点，同时用直连排除本地 Wi-Fi 问题")
        jit = m["jitter_ms"]
        if jit is not None and jit > TH["jitter_bad_ms"]:
            s.append(f"{t['name']} 抖动过大：线路质量差或本地无线干扰，建议切有线网络后复测")
        if m["disconnect_bursts"] > 0:
            s.append(f"{t['name']} 存在断连突刺：长连接业务易受影响，建议换协议更稳的节点")
    if ip_changes > 0:
        s.append("出口 IP 不稳定：自动切换会触发风控与登录态失效，建议在客户端中固定节点")
    if speed_mbps is not None and speed_mbps < 5:
        s.append(f"吞吐偏低（{speed_mbps}Mbps）：不适合视频会议/大文件传输，建议换高带宽节点")
    if not s:
        s.append("当前各项指标健康，保持现状并建议在高峰时段(20:00-23:00)复测一次")
    return s[:6]


def main():
    args = parse_args()
    th = json.loads(args.thresholds)
    TH = {**DEFAULT_TH, **{k: v for k, v in th.items() if k in DEFAULT_TH}}

    with open(args.targets_file, encoding="utf-8") as f:
        tdefs = json.load(f)
    ips = load_ips(args.ips_file)

    targets = []
    for td in tdefs:
        rows = load_rows(td["file"])
        rep = eval_target(td["name"], td["url"], rows, TH)
        targets.append(rep)

    ip_changes = max(0, len(ips) - 1) if ips else 0

    speed_mbps = None
    if args.speed_bps:
        try:
            bps = float(args.speed_bps)
            if bps > 0:
                speed_mbps = round(bps * 8 / 1e6, 1)
        except ValueError:
            pass

    # ---- 综合评分：各目标平均分；任何目标不可用则整体判不可用 ----
    scores = [t["grade"]["score"] for t in targets]
    overall_score = round(sum(scores) / len(scores)) if scores else 0
    if any(t["grade"]["level"] == "unavailable" for t in targets):
        level, label = "unavailable", "不可用"
    elif overall_score >= 85:
        level, label = "stable", "稳定"
    elif overall_score >= 70:
        level, label = "watch", "需关注"
    elif overall_score >= 50:
        level, label = "unstable", "不稳定"
    else:
        level, label = "unavailable", "不可用"

    # ---- 汇总异常（前缀目标名）与备注 ----
    anomalies = []
    for t in targets:
        for a in t["anomalies"]:
            anomalies.append({"metric": f"{t['name']} · {a['metric']}", "detail": a["detail"]})
    notes = []
    for t in targets:
        for n in t["notes"]:
            notes.append(f"{t['name']}: {n}")

    suggestions = build_suggestions(targets, TH, ip_changes, speed_mbps)

    evidence = {
        "targets": len(targets),
        "samples_per_target": args.samples,
        "exit_ips": ips,
        "ip_changes": ip_changes,
        "speed_mbps": speed_mbps,
        "window_s": round(args.samples * args.interval, 1),
    }

    node_display = args.node_name or (ips[0] if ips else "未知节点")

    report = {
        "meta": {
            "skill": "proxy-node-stability-check",
            "version": "2.0.0",
            "checked_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "node": {"name": node_display, "region": args.node_region, "exit_ips": ips},
        },
        "window": {"samples": args.samples, "interval_s": args.interval},
        "thresholds": TH,
        "targets": targets,
        "overall": {
            "grade": {"score": overall_score, "level": level, "label": label},
            "anomalies": anomalies,
            "notes": notes,
            "suggestions": suggestions,
            "evidence": evidence,
        },
        "suggestions": suggestions,
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"✓ 结构化报告已写入: {args.out}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"evaluate.py 异常: {e}", file=sys.stderr)
        sys.exit(1)
