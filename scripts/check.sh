#!/bin/bash
# ============================================================================
# 代理节点稳定性评估 skill — 检测入口脚本
#
# 职责: 多目标采样(延迟/失败/出口IP/可选吞吐) -> 调用 evaluate.py 聚合评分
#       -> 输出结构化 JSON 报告 -> 调用 report_image.py 生成"问题检查图片"
#
# 完整参数说明、指标定义、判定标准见同目录 SKILL.md
# 依赖: curl + python3（均为系统自带）; 图片生成需 Pillow，缺失时自动降级 SVG
# 只读网络探测，不修改任何系统配置，可放心反复运行
# ============================================================================
set -u

# ---- 默认参数（与 SKILL.md 保持一致）----
# 默认检测目标: 名称|URL，逗号分隔（覆盖 AI 常用服务连通性）
DEFAULT_TARGETS="Google|https://www.google.com/generate_204,Claude|https://claude.ai,ChatGPT|https://chatgpt.com,Gemini|https://gemini.google.com"
TARGETS=""
SAMPLES=20
INTERVAL=1.0
TIMEOUT=10
CHECK_IP=1
SPEED_TEST=0
NODE_NAME=""
NODE_REGION=""
OUTPUT_DIR=""
NO_IMAGE=0
NO_HTML=0
THRESHOLDS='{"latency_good_ms":500,"latency_bad_ms":800,"jitter_watch_ms":80,"jitter_bad_ms":150,"avail_watch_pct":95,"loss_watch_pct":5,"burst_fail_min":2,"consec_fail_unavailable":3}'
IP_API="https://api.ipify.org"
SPEED_URL="https://speed.cloudflare.com/__down?bytes=5000000"
# 浏览器 UA：部分站点（Cloudflare 防护）对 curl 默认 UA 返回 403，带 UA 更接近真实访问
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

usage() {
  cat << 'EOF'
用法: check.sh [选项]

  --targets <列表>      检测目标列表 "名称|URL,名称|URL"（默认 Google/Claude/ChatGPT/Gemini）
  --target <URL>        单目标（向后兼容），等价 --targets "站点|URL"
  --samples <N>         每个目标的采样次数（默认 20，建议 10-60）
  --interval <秒>       采样间隔（默认 1.0）
  --timeout <秒>        单次请求超时（默认 10）
  --no-ip               跳过出口 IP 检查
  --speed               附加吞吐测速（下载 5MB，约 +3s）
  --node-name <名称>    节点名称（用于报告展示，默认自动用出口 IP）
  --node-region <地区>  节点地区（如 Singapore）
  --thresholds <JSON>   覆盖默认阈值，字段见 SKILL.md
  --output <目录>       输出目录（默认临时目录；报告含出口IP，请勿提交到公开仓库），生成 proxy_report.json + proxy_report.html + proxy_report.png
  --no-image            跳过图片生成
  --no-html             跳过 HTML 报告生成
  -h|--help             帮助

示例:
  check.sh
  check.sh --samples 30 --interval 1 --node-name "SG-01" --output /tmp/proxy_check
  check.sh --targets "Google|https://www.google.com/generate_204,OpenAI|https://api.openai.com/v1/models" --no-ip
  check.sh --samples 60 --interval 0.5 --speed --thresholds '{"latency_good_ms":400,"latency_bad_ms":700}'
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --targets)      TARGETS="$2";       shift 2 ;;
    --target)       TARGETS="站点|$2";  shift 2 ;;
    --samples)      SAMPLES="$2";       shift 2 ;;
    --interval)     INTERVAL="$2";      shift 2 ;;
    --timeout)      TIMEOUT="$2";       shift 2 ;;
    --no-ip)        CHECK_IP=0;         shift ;;
    --speed)        SPEED_TEST=1;       shift ;;
    --node-name)    NODE_NAME="$2";     shift 2 ;;
    --node-region)  NODE_REGION="$2";   shift 2 ;;
    --thresholds)   THRESHOLDS="$2";    shift 2 ;;
    --output)       OUTPUT_DIR="$2";    shift 2 ;;
    --no-image)     NO_IMAGE=1;         shift ;;
    --no-html)      NO_HTML=1;          shift ;;
    -h|--help)      usage; exit 0 ;;
    *) echo "未知参数: $1"; usage; exit 2 ;;
  esac
done

[ -z "$TARGETS" ] && TARGETS="$DEFAULT_TARGETS"

SKILL_DIR=$(cd "$(dirname "$0")" && pwd)
if [ -z "$OUTPUT_DIR" ]; then
  OUTPUT_DIR=$(mktemp -d)
  echo "输出目录(临时): $OUTPUT_DIR"
fi
mkdir -p "$OUTPUT_DIR"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# 目标总数
N_TARGETS=$(echo "$TARGETS" | tr ',' '\n' | grep -c '|')
echo "== 代理节点稳定性检测 =="
echo "目标: ${N_TARGETS} 个 | 每目标样本: ${SAMPLES} 次 | 间隔: ${INTERVAL}s | 超时: ${TIMEOUT}s"

# ---- 1. 逐目标采样 ----
TARGETS_JSON="$WORK/targets.json"
echo "[" > "$TARGETS_JSON"
idx=0
echo "$TARGETS" | tr ',' '\n' | while IFS='|' read -r tname turl; do
  [ -z "$tname" ] && continue
  f="$WORK/samples_${idx}.tsv"
  for i in $(seq 1 "$SAMPLES"); do
    RES=$(curl -s -o /dev/null -A "$UA" -w "%{http_code} %{time_total} %{time_connect}" --max-time "$TIMEOUT" "$turl" 2>/dev/null)
    [ -z "$RES" ] && RES="000 timeout 0"
    echo "$RES" >> "$f"
    # 出口 IP 只在第一个目标采样时记录，避免重复请求
    if [ "$CHECK_IP" = "1" ] && [ "$idx" = "0" ] && [ $((i % 5)) -eq 0 ]; then
      IP=$(curl -s --max-time 10 "$IP_API" 2>/dev/null)
      [ -n "$IP" ] && echo "$IP" >> "$WORK/ips.txt"
    fi
    [ "$i" -lt "$SAMPLES" ] && sleep "$INTERVAL"
  done
  printf '{"name":%s,"url":%s,"file":%s}' \
    "$(printf '%s' "$tname" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().strip()))')" \
    "$(printf '%s' "$turl" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().strip()))')" \
    "$(printf '%s' "$f" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().strip()))')" \
    >> "$TARGETS_JSON"
  idx=$((idx + 1))
  echo "," >> "$TARGETS_JSON"
done
# 移除最后一个逗号并闭合
sed -i '' '$ s/,$//' "$TARGETS_JSON" 2>/dev/null || sed -i '$ s/,$//' "$TARGETS_JSON"
echo "]" >> "$TARGETS_JSON"

# 首尾再各查一次 IP，兜底捕捉中途切换
if [ "$CHECK_IP" = "1" ]; then
  IP=$(curl -s --max-time 10 "$IP_API" 2>/dev/null)
  [ -n "$IP" ] && echo "$IP" >> "$WORK/ips.txt"
fi

# ---- 2. 可选吞吐测速 ----
SPEED=""
if [ "$SPEED_TEST" = "1" ]; then
  SPEED=$(curl -s -o /dev/null -w "%{speed_download}" --max-time 30 "$SPEED_URL" 2>/dev/null)
  [ -z "$SPEED" ] && SPEED="0"
fi

# ---- 3. 聚合评分 -> JSON ----
python3 "$SKILL_DIR/evaluate.py" \
  --targets-file "$TARGETS_JSON" \
  --ips-file "$WORK/ips.txt" \
  --samples "$SAMPLES" \
  --interval "$INTERVAL" \
  --node-name "$NODE_NAME" \
  --node-region "$NODE_REGION" \
  --thresholds "$THRESHOLDS" \
  --speed-bps "$SPEED" \
  --out "$OUTPUT_DIR/proxy_report.json"

if [ ! -s "$OUTPUT_DIR/proxy_report.json" ]; then
  echo "✗ 报告生成失败，请检查 python3 与网络环境"
  exit 1
fi

# ---- 4. 生成 HTML 报告 ----
if [ "$NO_HTML" = "0" ]; then
  python3 "$SKILL_DIR/report_html.py" "$OUTPUT_DIR/proxy_report.json" "$OUTPUT_DIR/proxy_report.html" \
    && echo "✓ HTML 报告: $OUTPUT_DIR/proxy_report.html"
fi

# ---- 5. 生成问题检查图片 ----
if [ "$NO_IMAGE" = "0" ]; then
  python3 "$SKILL_DIR/report_image.py" "$OUTPUT_DIR/proxy_report.json" "$OUTPUT_DIR/proxy_report.png" 2>/dev/null \
    && echo "✓ 问题检查图片: $OUTPUT_DIR/proxy_report.png" \
    || { python3 "$SKILL_DIR/report_image.py" "$OUTPUT_DIR/proxy_report.json" "$OUTPUT_DIR/proxy_report.svg" 2>/dev/null \
         && echo "✓ 问题检查图片(SVG): $OUTPUT_DIR/proxy_report.svg（Pillow 缺失，已降级 SVG）"; }
fi

# ---- 6. 控制台摘要（markdown 表格）----
python3 - "$OUTPUT_DIR/proxy_report.json" << 'PYEOF'
import sys, json

def pad(s, w):
    # 东亚字符按 2 宽对齐
    n = sum(2 if ord(c) > 0x2E80 else 1 for c in s)
    return s + " " * max(0, w - n)

r = json.load(open(sys.argv[1]))
o = r["overall"]
print("")
print("| 检测目标 | 状态 | 平均延迟 | 抖动 | 可达率 | 丢包 | 断连 | 最长连败 |")
print("|---|---|---|---|---|---|---|---|")
for t in r["targets"]:
    m, g = t["metrics"], t["grade"]
    lat = m["latency"]["avg_ms"]
    jit = m["jitter_ms"]
    print(f"| {t['name']} | {g['label']} | {lat if lat is not None else '—'}ms | {jit if jit is not None else '—'}ms | {m['availability_pct']}% | {m['loss_pct']}% | {m['disconnect_bursts']} | {m['max_consecutive_fail']} |")
print("")
print(f"===== 综合评估 ===== ")
print(f"风险等级: {o['grade']['label']} ({o['grade']['level']}) | 评分: {o['grade']['score']}/100")
ip = o.get("evidence", {}).get("exit_ips", [])
print(f"出口IP: {', '.join(ip) if ip else '未检测'} | IP变化: {o['evidence'].get('ip_changes', 0)}次 | 吞吐: {o['evidence'].get('speed_mbps') or '未测试'} Mbps")
if o.get("notes"):
    print("备注:")
    for n in o["notes"]:
        print(f"  · {n}")
if o["anomalies"]:
    print("异常项:")
    for a in o["anomalies"]:
        print(f"  - {a['metric']}: {a['detail']}")
else:
    print("异常项: 无")
if o["suggestions"]:
    print("建议:")
    for i, s in enumerate(o["suggestions"], 1):
        print(f"  {i}. {s}")
PYEOF

echo ""
echo "== 完成 =="
