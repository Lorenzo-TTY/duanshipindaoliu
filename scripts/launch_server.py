"""跨平台启动后台服务（供 agent_deploy 使用，避免 shell 环境差异）。

用法：python scripts/launch_server.py --port 8787
输出：一行 PID；写入 .run/server.pid，日志 .run/server.log
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    product = root / "product"
    run_dir = root / ".run"
    run_dir.mkdir(parents=True, exist_ok=True)
    pid_file = run_dir / "server.pid"
    log_file = run_dir / "server.log"

    if pid_file.exists():
        try:
            old = int(pid_file.read_text(encoding="utf-8").strip())
            os.kill(old, 0)
            print(f"[LIVEFLOW] already running pid={old}", file=sys.stderr)
            return 3
        except Exception:
            pid_file.unlink(missing_ok=True)

    cmd = [sys.executable, "app/server.py", "--port", str(args.port), "--no-open"]
    env = os.environ.copy()
    stdout = open(log_file, "ab", buffering=0)
    kwargs = dict(
        cwd=str(product),
        stdin=subprocess.DEVNULL,
        stdout=stdout,
        stderr=subprocess.STDOUT,
        env=env,
    )
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    else:
        kwargs["start_new_session"] = True

    proc = subprocess.Popen(cmd, **kwargs)
    pid_file.write_text(str(proc.pid), encoding="utf-8")
    print(proc.pid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
