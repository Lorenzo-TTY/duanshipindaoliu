#!/usr/bin/env bash
# LIVEFLOW Quant Studio · Agent 一键部署（Linux / macOS / WSL）
# 用法：./scripts/agent_deploy.sh [--port 8787]
# 行为：后台启动本地服务 → 等待健康检查 → 运行冒烟测试 → 输出 URL/PID/日志路径
# 可选：DEEPSEEK_API_KEY 环境变量（只传入进程，不落盘）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT=8787
while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="${2:-8787}"; shift 2 ;;
    --port=*) PORT="${1#--port=}"; shift ;;
    *) echo "未知参数: $1（支持 --port 8787）" >&2; exit 2 ;;
  esac
done
case "$PORT" in ''|*[!0-9]*) echo "端口必须是数字: $PORT" >&2; exit 2 ;; esac

PY="${PRODUCT_PYTHON:-}"
if [ -z "$PY" ]; then
  for candidate in python3.12 python3.11 python3.10 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
  done
fi
if [ -z "$PY" ]; then
  echo "[LIVEFLOW] 未找到 Python，请安装 Python 3.10+ 或设置 PRODUCT_PYTHON" >&2
  exit 1
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' >/dev/null 2>&1; then
  echo "[LIVEFLOW] Python 版本过低（需要 3.10+）：$("$PY" --version 2>&1)" >&2
  exit 1
fi

RUN_DIR="$ROOT/.run"
PID_FILE="$RUN_DIR/server.pid"
LOG_FILE="$RUN_DIR/server.log"
mkdir -p "$RUN_DIR"

if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE" 2>/dev/null || true)" 2>/dev/null; then
  echo "[LIVEFLOW] 已有服务在运行 PID=$(cat "$PID_FILE")；如需重启先执行 ./scripts/stop_server.sh" >&2
  exit 3
fi

if [ -n "${DEEPSEEK_API_KEY:-}" ]; then
  echo "[LIVEFLOW] 检测到 DEEPSEEK_API_KEY（仅本进程使用，不落盘）"
else
  echo "[LIVEFLOW] 未设置 DEEPSEEK_API_KEY：使用离线基础评估（功能可用，建议质量低于 LLM）"
fi

cd "$ROOT"
SERVER_PID="$("$PY" "$ROOT/scripts/launch_server.py" --port "$PORT")"
SERVER_PID="$(printf '%s' "$SERVER_PID" | tr -d '\r' | tail -n 1)"
if [ -z "$SERVER_PID" ]; then
  echo "[LIVEFLOW] 后台服务启动失败；查看 $LOG_FILE" >&2
  exit 1
fi
echo "$SERVER_PID" > "$PID_FILE"

echo "[LIVEFLOW] 已启动 PID=$SERVER_PID，等待 http://127.0.0.1:$PORT/api/health ..."
if ! "$PY" "$ROOT/scripts/wait_health.py" --base "http://127.0.0.1:$PORT" --timeout 40; then
  echo "[LIVEFLOW] 健康检查失败，最近日志：" >&2
  tail -n 40 "$LOG_FILE" >&2 || true
  kill "$SERVER_PID" 2>/dev/null || true
  rm -f "$PID_FILE"
  exit 1
fi

echo "[LIVEFLOW] 运行冒烟测试 ..."
if ! "$PY" "$ROOT/scripts/smoke.py" --base "http://127.0.0.1:$PORT"; then
  echo "[LIVEFLOW] 冒烟测试失败；服务仍保留，日志：$LOG_FILE" >&2
  exit 1
fi

cat <<EOF

[LIVEFLOW] 部署完成
  URL   : http://127.0.0.1:$PORT
  PID   : $SERVER_PID
  Log   : $LOG_FILE
  Stop  : ./scripts/stop_server.sh
EOF
