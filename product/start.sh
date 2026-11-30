#!/usr/bin/env bash
# ============================================================================
#  LIVEFLOW Quant Studio · 一键启动（macOS / Linux）
#  用法：./start.sh [--port 8787] [--no-open]
#  行为：自动定位 Python 3.10+ → 启动 stdlib 服务（端口占用自动 +1）→ 自动开浏览器
#  依赖：仅 Python 标准库；可选 ffmpeg（视频拆解）、Pillow+numpy（自动画面指标）
# ============================================================================
set -u
cd "$(dirname "$0")" || exit 1

PY="${PRODUCT_PYTHON:-}"
if [ -z "$PY" ]; then
  for candidate in python3.12 python3.11 python3.10 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      PY="$candidate"
      break
    fi
  done
fi

if [ -z "$PY" ]; then
  echo "[LIVEFLOW] 未找到 Python，请安装 Python 3.10+ 或设置 PRODUCT_PYTHON=/path/to/python3" >&2
  exit 1
fi

if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
  echo "[LIVEFLOW] 当前 Python 版本过低（需要 3.10+）：$("$PY" --version 2>&1)" >&2
  echo "            可用 PRODUCT_PYTHON 指向 Python 3.10+ 解释器。" >&2
  exit 1
fi

echo "[LIVEFLOW] Python: $PY"
echo "[LIVEFLOW] 启动服务（端口被占用会自动 +1，Ctrl+C 停止）…"

exec "$PY" app/server.py --open "$@"
