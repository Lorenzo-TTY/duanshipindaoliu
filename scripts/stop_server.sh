#!/usr/bin/env bash
# 停止 agent_deploy.sh 启动的后台服务
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT/.run/server.pid"
if [ ! -f "$PID_FILE" ]; then echo "[LIVEFLOW] 未找到 $PID_FILE"; exit 0; fi
PID="$(cat "$PID_FILE" 2>/dev/null || true)"
if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
  kill "$PID" 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$PID" 2>/dev/null || break; sleep 0.3; done
  kill -9 "$PID" 2>/dev/null || true
  echo "[LIVEFLOW] 已停止 PID=$PID"
else
  echo "[LIVEFLOW] 进程不存在（可能已停止）"
fi
rm -f "$PID_FILE"
