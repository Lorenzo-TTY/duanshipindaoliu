#!/usr/bin/env bash
# LIVEFLOW Quant Studio · 前台启动（Linux / macOS / WSL）
# 用法：./scripts/bootstrap.sh [--port 8787] [--no-open]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT=8787
OPEN=1
while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="${2:-8787}"; shift 2 ;;
    --port=*) PORT="${1#--port=}"; shift ;;
    --no-open) OPEN=0; shift ;;
    *) echo "未知参数: $1（支持 --port 8787 / --no-open）" >&2; exit 2 ;;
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

echo "[LIVEFLOW] Python: $PY"
if [ -n "${DEEPSEEK_API_KEY:-}" ]; then
  echo "[LIVEFLOW] 已检测 DEEPSEEK_API_KEY（仅进程内使用）"
else
  echo "[LIVEFLOW] 未设置 DEEPSEEK_API_KEY：离线基础评估模式"
fi
echo "[LIVEFLOW] 服务地址：http://127.0.0.1:$PORT （Ctrl+C 停止）"

if [ "$OPEN" = "1" ]; then
  ( sleep 3
    if command -v xdg-open >/dev/null 2>&1; then xdg-open "http://127.0.0.1:$PORT" >/dev/null 2>&1 || true
    elif command -v open >/dev/null 2>&1; then open "http://127.0.0.1:$PORT" >/dev/null 2>&1 || true
    else echo "[LIVEFLOW] 请手动打开 http://127.0.0.1:$PORT"; fi
  ) &
fi

cd "$ROOT/product"
exec "$PY" app/server.py --port "$PORT" --no-open
