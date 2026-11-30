# -*- coding: utf-8 -*-
"""R8：zip 素材包安全解包/识别（视频 + txt/srt + keyframes/图片 + features.json）。

安全限制：压缩包大小/解压总大小（默认 200MB）、条目数（默认 2000）、
禁止绝对路径/盘符/`..` 路径穿越、跳过符号链接；只解压白名单扩展名。
"""
from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import paths

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".avi"}
TEXT_EXTS = {".txt", ".srt", ".vtt", ".md"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
DATA_EXTS = {".json"}
ALLOWED_ZIP_EXTS = VIDEO_EXTS | TEXT_EXTS | IMAGE_EXTS | DATA_EXTS
MAX_ZIP_MB = 200.0
MAX_ZIP_FILES = 2000
MAX_ZIP_TOTAL_MB = 200.0
_TRAVERSAL_RE = re.compile(r"(^|[\\/])\.\.([\\/]|$)")


def limits() -> Dict[str, Any]:
    return {
        "max_zip_mb": float(paths.cfg("workspace.zip_max_mb", MAX_ZIP_MB) or MAX_ZIP_MB),
        "max_zip_files": int(paths.cfg("workspace.zip_max_files", MAX_ZIP_FILES) or MAX_ZIP_FILES),
        "max_uncompressed_mb": float(paths.cfg("workspace.zip_max_uncompressed_mb", MAX_ZIP_TOTAL_MB)
                                     or MAX_ZIP_TOTAL_MB),
    }


def _safe_name(name: str) -> Optional[str]:
    """规范化压缩包内路径：拒绝绝对路径/盘符/..，返回 POSIX 相对路径。"""
    raw = str(name or "").replace("\\", "/").strip()
    if not raw or raw.endswith("/"):
        return None
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        return None
    if _TRAVERSAL_RE.search(raw):
        return None
    parts = [part for part in raw.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def _common_prefix(names: List[str]) -> str:
    if not names:
        return ""
    parts = [name.split("/") for name in names]
    prefix: List[str] = []
    for index in range(min(len(item) for item in parts)):
        value = parts[0][index]
        if all(item[index] == value for item in parts):
            prefix.append(value)
        else:
            break
    if not prefix:
        return ""
    # 只有一个顶层公共目录时才剥离（避免误把 videos/ 当根）
    if any(len(item) <= len(prefix) for item in parts):
        return ""
    return "/".join(prefix) + "/"


def extract(zip_path: Path, dest_dir: Path) -> Dict[str, Any]:
    """安全解压到 dest_dir；返回 {extracted, videos, texts, images, features, warnings, ...}。"""
    config = limits()
    max_bytes = int(config["max_zip_mb"] * 1024 * 1024)
    max_uncompressed = int(config["max_uncompressed_mb"] * 1024 * 1024)
    warnings: List[str] = []
    extracted: List[str] = []
    skipped: List[Dict[str, str]] = []
    if not zip_path.is_file():
        return {"ok": False, "code": "ZIP_NOT_FOUND", "message": "zip 文件不存在",
                "warnings": warnings, "extracted": []}
    try:
        size = zip_path.stat().st_size
    except OSError:
        size = 0
    if size > max_bytes:
        return {"ok": False, "code": "ZIP_TOO_LARGE",
                "message": f"压缩包过大（>{int(config['max_zip_mb'])}MB）",
                "warnings": warnings, "extracted": []}
    try:
        archive = zipfile.ZipFile(str(zip_path))
    except (zipfile.BadZipFile, OSError):
        return {"ok": False, "code": "INVALID_ZIP", "message": "压缩包损坏或不是有效 zip",
                "next_steps": ["重新压缩为 zip 后重试", "或直接上传文件夹"],
                "warnings": warnings, "extracted": []}
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        infos = archive.infolist()
        if len(infos) > int(config["max_zip_files"]):
            return {"ok": False, "code": "ZIP_TOO_MANY_FILES",
                    "message": f"压缩包条目过多（>{int(config['max_zip_files'])}）",
                    "warnings": warnings, "extracted": []}
        total_uncompressed = 0
        candidates: List[Tuple[zipfile.ZipInfo, str, str]] = []
        for info in infos:
            if info.is_dir():
                continue
            # 符号链接（unix external_attr 高 16 位）跳过
            try:
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    skipped.append({"name": info.filename, "reason": "symlink"})
                    continue
            except Exception:
                pass
            # 累计大小按「全部文件条目」计算（含不支持扩展），防止解压炸弹绕过
            total_uncompressed += int(info.file_size or 0)
            if total_uncompressed > max_uncompressed:
                return {"ok": False, "code": "ZIP_TOO_LARGE",
                        "message": f"解压后总大小超限（>{int(config['max_uncompressed_mb'])}MB）",
                        "warnings": warnings, "extracted": []}
            relative = _safe_name(info.filename)
            if relative is None:
                skipped.append({"name": info.filename, "reason": "unsafe_path"})
                continue
            suffix = Path(relative).suffix.lower()
            if suffix not in ALLOWED_ZIP_EXTS:
                skipped.append({"name": relative, "reason": "unsupported_ext"})
                continue
            candidates.append((info, relative, suffix))
        prefix = _common_prefix([item[1] for item in candidates])
        written: List[str] = []
        for info, relative, suffix in candidates:
            if prefix and relative.startswith(prefix):
                relative = relative[len(prefix):]
            relative = _safe_name(relative)
            if not relative:
                continue
            target = paths.safe_join(dest_dir, relative)
            if target is None:
                skipped.append({"name": info.filename, "reason": "unsafe_path"})
                continue
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info, "r") as source, open(target, "wb") as output:
                    shutil.copyfileobj(source, output, length=1024 * 1024)
            except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                warnings.append(f"解压失败：{relative}（{exc}）")
                continue
            if not target.is_file() or target.stat().st_size <= 0:
                continue
            written.append(target.as_posix())
            extracted.append(relative)
    finally:
        try:
            archive.close()
        except Exception:
            pass
    videos = [name for name in extracted if Path(name).suffix.lower() in VIDEO_EXTS]
    texts = [name for name in extracted if Path(name).suffix.lower() in TEXT_EXTS]
    images = [name for name in extracted if Path(name).suffix.lower() in IMAGE_EXTS]
    features = [name for name in extracted if Path(name).suffix.lower() in DATA_EXTS]
    if skipped:
        warnings.append(f"已跳过 {len(skipped)} 个不支持/不安全的压缩包条目")
    return {
        "ok": True,
        "entry_count": len(infos),
        "extracted": extracted,
        "written": written,
        "videos": videos,
        "texts": texts,
        "images": images,
        "features": features,
        "skipped": skipped[:50],
        "warnings": warnings,
        "keyframes_dir": any("/keyframes/" in ("/" + name) or name.startswith("keyframes/") for name in images),
    }
