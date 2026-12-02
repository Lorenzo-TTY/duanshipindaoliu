"""LIVEFLOW 最小冒烟测试（纯标准库）。

用法：python scripts/smoke.py [--base http://127.0.0.1:8787]
退出码 0 = 全部 PASS；非 0 = 有失败。
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request


def get(base: str, path: str, timeout: float = 60):
    req = urllib.request.Request(base.rstrip("/") + path, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8787")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    results = []

    def check(name, fn):
        try:
            detail = fn()
            results.append((True, name, detail))
        except Exception as exc:  # noqa: BLE001
            results.append((False, name, f"{type(exc).__name__}: {exc}"))

    def health():
        status, body = get(base, "/api/health")
        data = body.get("data") or body
        version = data.get("version") or ""
        if status != 200 or not str(version).startswith("3.4"):
            raise AssertionError(f"version={version} status={status}")
        return f"v{version}, routes={data.get('capabilities', {}).get('plugin_routes')}"

    def samples():
        _, body = get(base, "/api/health")
        data = body.get("data") or body
        n = int(data.get("samples_total") or 0)
        if n < 50:
            raise AssertionError(f"samples_total={n}")
        return f"{n} cases (health.samples_total)"

    def sample_diag():
        _, body = get(base, "/api/diagnosis?sample=43")
        data = body.get("data") or {}
        diag = data.get("diagnosis") or data.get("latest") or {}
        charts = diag.get("charts") or {}
        dims = charts.get("dimensions") or []
        steps = ((diag.get("structured_advice") or {}).get("steps")) or []
        if len(dims) < 4:
            raise AssertionError(f"dimensions={len(dims)}")
        if not diag.get("assessment"):
            raise AssertionError("missing assessment")
        return f"dims={len(dims)}, steps={len(steps)}"

    def models():
        _, body = get(base, "/api/deepseek/models")
        data = body.get("data") or {}
        ids = [m.get("id") for m in (data.get("models") or [])]
        if "deepseek-flash" not in ids:
            raise AssertionError(f"models={ids}")
        return f"models={ids}"

    check("health", health)
    check("samples", samples)
    check("sample diagnosis", sample_diag)
    check("deepseek models", models)

    failed = 0
    for ok, name, detail in results:
        print(("PASS" if ok else "FAIL") + f"  {name}: {detail}")
        if not ok:
            failed += 1
    print(f"\n{len(results) - failed}/{len(results)} PASS")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())


