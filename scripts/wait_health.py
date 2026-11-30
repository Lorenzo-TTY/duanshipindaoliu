"""等待本地服务健康检查通过。"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8787")
    parser.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args()
    url = args.base.rstrip("/") + "/api/health"
    deadline = time.time() + args.timeout
    last = ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                body = json.loads(resp.read().decode("utf-8", "replace"))
            data = body.get("data") or body
            if resp.status == 200 and data.get("status") == "ok":
                print(f"[LIVEFLOW] health OK: v{data.get('version')}")
                return 0
            last = f"status={resp.status} body={body}"
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {exc}"
        time.sleep(0.8)
    print(f"[LIVEFLOW] health timeout: {last}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
