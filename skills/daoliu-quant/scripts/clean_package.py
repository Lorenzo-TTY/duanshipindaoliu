#!/usr/bin/env python
"""clean_package.py — 打包前清理：缓存/评测产物 + 输出体积审计（零依赖）。

用法：
  python scripts/clean_package.py            # 清理并报告
  python scripts/clean_package.py --dry-run  # 只报告，不删除

清理内容（仅限本 skill 包内）：
  - 所有 __pycache__/、*.pyc
  - evals/results/（评测运行产物）
  - .pytest_cache/、.mypy_cache/、.ruff_cache/
保留：evals/files/（fixture）、examples/（样例与输出）、所有配置/文档/脚本。
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR_PATTERNS = ["__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"]
EXTRA_DIRS = [ROOT / "evals" / "results"]


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.2f}{unit}"
        n /= 1024.0
    return f"{n:.2f}GB"


def tree_size(root: Path) -> tuple[int, int]:
    files = [p for p in root.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="daoliu-quant skill 打包清理（缓存/评测产物）+ 体积审计")
    parser.add_argument("--dry-run", action="store_true", help="只报告，不删除")
    args = parser.parse_args(argv)
    removed = []
    for pattern in DIR_PATTERNS:
        for path in ROOT.rglob(pattern):
            if path.is_dir():
                removed.append(str(path.relative_to(ROOT)))
                if not args.dry_run:
                    shutil.rmtree(path, ignore_errors=True)
    for path in EXTRA_DIRS:
        if path.exists():
            removed.append(str(path.relative_to(ROOT)))
            if not args.dry_run:
                shutil.rmtree(path, ignore_errors=True)
    for pyc in ROOT.rglob("*.pyc"):
        removed.append(str(pyc.relative_to(ROOT)))
        if not args.dry_run:
            pyc.unlink(missing_ok=True)
    count, size = tree_size(ROOT)
    big = [p for p in ROOT.rglob("*") if p.is_file() and p.stat().st_size > 1024 * 1024]
    print(("[dry-run] 待清理" if args.dry_run else "已清理") + f" {len(removed)} 项：")
    for item in sorted(set(removed))[:40]:
        print("  -", item)
    print(f"\n包体积：{count} files / {human(size)}")
    print(f"超 1MB 文件：{len(big)}" + ("" if not big else " → " + "; ".join(
        f"{p.relative_to(ROOT)} ({human(p.stat().st_size)})" for p in big[:5])))
    ok = count > 0 and size < 5 * 1024 * 1024 and not big
    print("审计：" + ("PASS（<5MB 且无 >1MB 文件）" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
