# -*- coding: utf-8 -*-
"""项目工作区后端模块（类似 DSH 的项目文件夹体验）。

职责（work/product_design/product_architecture_v1.1_addendum.md §1）：
- 项目 CRUD：``userdata/projects/<project_id>/project.json``（不存 API Key）；
- 文件导入：raw body + ``X-Rel-Path``，保留多级目录、文件名 sanitize、大小/类型限制、
  目录穿越防护、原子写入、SHA-256 去重；
- 目录树 API：多级文件夹 + 大小/类型/分析状态/进度；
- 静态文件安全读取：``/api/files`` 与 ``/api/projects/{id}/asset``（mp4 Range / 关键帧）；
- 批量分析：调用 ``core.jobs`` 后台队列逐条 ``decompose → features → score → advice``，
  分析产物落 ``userdata/projects/<id>/analysis/<key>/``；
- 节点重命名/删除、项目删除、报告读取。

集成方式（server.py 由 product-backend 维护，契约见 ``work/product_workspace/api_contract.md``）：
``from core import projects`` 后由 server 启动时调用 ``projects.register_routes(router)``；
每个 handler 返回 ``dict`` / ``(status, dict)``，文件响应直接调用
``req.handler._send_file(path)`` 后返回 ``None``。

约束：纯标准库；不写 server.py / web 主文件；模块 import 无副作用（除配置读取）。
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import shutil
import threading
import time
import traceback
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote, unquote

from core import jobs as jobs_mod
from core import paths

try:  # skill_bridge 在 server.py 中必然被导入；这里容错以支持独立 selftest
    from core import skill_bridge
except Exception:  # pragma: no cover - 极端情况：skill 模块缺失
    skill_bridge = None  # type: ignore

__all__ = [
    "ALLOWED_EXTS",
    "CST",
    "IMAGE_EXTS",
    "SCHEMA_VERSION",
    "TEXT_EXTS",
    "VIDEO_EXTS",
    "WorkspaceError",
    "analysis_key",
    "available",
    "create_project",
    "delete_nodes",
    "delete_project",
    "get_item",
    "get_queue",
    "get_tree",
    "list_projects",
    "read_asset",
    "read_report",
    "record_analysis",
    "record_failure",
    "register_routes",
    "rename_node",
    "reset_runtime_state",
    "sanitize_rel_path",
    "set_item_runner",
    "start_analysis",
    "update_project",
    "upload_file",
    "userdata_root",
]

CST = timezone(timedelta(hours=8))
SCHEMA_VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# 常量与限制
# ---------------------------------------------------------------------------
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".avi"}
TEXT_EXTS = {".txt", ".srt"}
JSON_EXTS = {".json"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_EXTS = VIDEO_EXTS | TEXT_EXTS | JSON_EXTS | IMAGE_EXTS

KIND_BY_EXT = {}
for _ext in VIDEO_EXTS:
    KIND_BY_EXT[_ext] = "video"
for _ext in TEXT_EXTS:
    KIND_BY_EXT[_ext] = "text"
for _ext in JSON_EXTS:
    KIND_BY_EXT[_ext] = "json"
for _ext in IMAGE_EXTS:
    KIND_BY_EXT[_ext] = "image"

PROJECT_ID_RE = re.compile(r"^prj_[A-Za-z0-9_]{3,64}$")
MAX_DEPTH = 12             # 保留的最大目录层级
MAX_PATH_CHARS = 400       # 相对路径最大长度
MAX_SEGMENT_CHARS = 120    # 单段文件名最大长度
MAX_STATE_ITEMS = 5000     # 单项目状态条目上限（防异常膨胀）

_BAD_SEGMENT_CHARS = re.compile(r'[\x00-\x1f\x7f<>:"|?*]')
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_RESERVED_NAMES = {
    "con", "prn", "aux", "nul",
    "com1", "com2", "com3", "com4", "com5", "com6", "com7", "com8", "com9",
    "lpt1", "lpt2", "lpt3", "lpt4", "lpt5", "lpt6", "lpt7", "lpt8", "lpt9",
}
_TRANSCRIPT_ALIASES = ("transcript", "文案", "口播", "字幕", "台词", "script")
_TRANSCRIPT_EXTS = (".txt", ".srt")


# ---------------------------------------------------------------------------
# 异常
# ---------------------------------------------------------------------------
class WorkspaceError(Exception):
    """工作区错误（handler 层统一转 ``{ok:false, code, message, next_steps}``）。"""

    def __init__(self, code: str, message: str, next_steps: Optional[List[str]] = None,
                 http_status: int = 400, details: Optional[Dict[str, Any]] = None):
        self.code = code
        self.message = message
        self.next_steps = list(next_steps or [])
        self.http_status = int(http_status or 400)
        self.details = details or {}
        super().__init__(message)

    def to_dict(self) -> Dict[str, Any]:
        return {"ok": False, "code": self.code, "message": self.message,
                "next_steps": self.next_steps, "details": self.details}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _now_iso() -> str:
    return datetime.now(CST).isoformat(timespec="seconds")


def _read_json(path: Optional[Path], default: Any = None) -> Any:
    if path is None or not Path(path).is_file():
        return default
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def _write_json_atomic(path: Path, data: Any) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(str(tmp), str(path))
    return path


def _is_truthy(value: Any) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def _header(req: Any, name: str) -> str:
    headers = getattr(req, "headers", None)
    if headers is None:
        handler = getattr(req, "handler", None)
        headers = getattr(handler, "headers", None)
    if headers is None:
        return ""
    try:
        value = headers.get(name)
    except Exception:
        value = None
    if value is None:
        try:  # 普通 dict 大小写兜底
            for key, item in dict(headers).items():
                if str(key).lower() == name.lower():
                    return str(item or "")
        except Exception:
            return ""
        return ""
    return str(value or "")


def _q(req: Any, name: str, default: Optional[str] = None) -> Optional[str]:
    query = getattr(req, "query", None) or {}
    try:
        value = query.get(name)
    except Exception:
        value = None
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    if value is None:
        return default
    return str(value)


def _param(req: Any, name: str) -> str:
    params = getattr(req, "params", None) or {}
    try:
        value = params.get(name)
    except Exception:
        value = None
    if value is None:
        return ""
    value = str(value)
    if "%" in value:
        try:
            value = unquote(value)
        except Exception:
            pass
    return value


def _decode_path_value(raw: Any) -> str:
    """把 HTTP 头/查询参数里的相对路径还原成 Unicode 字符串。

    - 浏览器可能传 ``encodeURIComponent`` 后的值（推荐，安全）；
    - 也可能传 UTF-8 字节经 latin-1 解码后的乱码（兼容修复）；
    - 反斜杠统一成 ``/``。
    """
    if raw is None:
        return ""
    value = str(raw)
    if not value:
        return ""
    # latin-1 → utf-8 修复（仅当能无损还原时）
    try:
        if any(ord(ch) > 127 for ch in value):
            repaired = value.encode("latin-1").decode("utf-8")
            if repaired:
                value = repaired
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    # 百分号解码（最多两层，防双重编码绕过）
    for _ in range(2):
        if "%" not in value:
            break
        decoded = unquote(value)
        if decoded == value:
            break
        value = decoded
    value = unicodedata.normalize("NFC", value).replace("\\", "/")
    return value.strip()


def _sanitize_segment(segment: str, fallback: str = "file") -> str:
    """清洗单个路径段（文件名/目录名）。"""
    text = _CONTROL_CHARS.sub("", unicodedata.normalize("NFC", str(segment or ""))).strip()
    text = _BAD_SEGMENT_CHARS.sub("_", text)
    # Windows 不允许结尾的点/空格
    text = text.rstrip(" .")
    text = text.lstrip(". ")  # 隐藏文件仍允许 .xxx？统一去掉开头点，避免 .state 冲突
    text = re.sub(r"\s+", " ", text)
    if not text:
        text = fallback
    if text.lower() in _RESERVED_NAMES:
        text = "_" + text
    if len(text) > MAX_SEGMENT_CHARS:
        suffix = Path(text).suffix
        if len(suffix) > 16:
            suffix = ""
        keep = max(8, MAX_SEGMENT_CHARS - len(suffix))
        text = text[:keep].rstrip(" .") + suffix
    return text or fallback


def sanitize_rel_path(raw: Any, *, allow_empty: bool = False) -> str:
    """把上传/操作请求中的相对路径规范化为安全的 ``a/b/c.mp4``。

    规则：
    - 反斜杠转 ``/``，去掉开头的 ``/``（拒绝绝对路径、盘符、UNC）；
    - 拒绝 ``..``、``.``、空段、控制字符、Windows 保留名；
    - 其他非法字符替换为 ``_``；单段/整路径超长时截断；
    - 最多 ``MAX_DEPTH`` 层、总长 ``MAX_PATH_CHARS``。
    """
    value = _decode_path_value(raw)
    value = value.lstrip("/")
    if not value:
        if allow_empty:
            return ""
        raise WorkspaceError("MISSING_REL_PATH", "缺少文件相对路径（X-Rel-Path）",
                             next_steps=["上传时在请求头 X-Rel-Path 带相对路径，例如 场次A/1.mp4"],
                             http_status=400)
    if re.match(r"^[A-Za-z]:", value):
        raise WorkspaceError("INVALID_PATH", "相对路径不能包含盘符", http_status=400)
    if value.startswith("//"):
        raise WorkspaceError("INVALID_PATH", "不允许 UNC/网络路径", http_status=400)
    parts: List[str] = []
    for piece in value.split("/"):
        piece = piece.strip()
        if not piece or piece == ".":
            continue
        if piece == "..":
            raise WorkspaceError("PATH_TRAVERSAL", "路径包含非法的上级目录引用（..）",
                                 next_steps=["使用项目内的相对路径上传文件"], http_status=400)
        parts.append(_sanitize_segment(piece))
    if not parts:
        if allow_empty:
            return ""
        raise WorkspaceError("MISSING_REL_PATH", "相对路径为空", http_status=400)
    if len(parts) > MAX_DEPTH:
        raise WorkspaceError("PATH_TOO_DEEP", "目录层级过深（最多 %d 层）" % MAX_DEPTH,
                             http_status=400)
    rel = "/".join(parts)
    if len(rel) > MAX_PATH_CHARS:
        raise WorkspaceError("PATH_TOO_LONG", "相对路径过长（最多 %d 字符）" % MAX_PATH_CHARS,
                             http_status=400)
    return rel


def _kind_of(rel: str) -> str:
    return KIND_BY_EXT.get(Path(str(rel)).suffix.lower(), "other")


def _is_analysis_target(rel: str) -> bool:
    kind = _kind_of(rel)
    return kind in ("video", "text")


# ---------------------------------------------------------------------------
# 目录 / 配置
# ---------------------------------------------------------------------------
def userdata_root() -> Path:
    """用户数据根目录（可用环境变量/配置改到别处；默认 ``product/userdata``）。"""
    env_root = str(os.environ.get("PRODUCT_USERDATA") or "").strip()
    if env_root:
        candidate = Path(env_root)
        if not candidate.is_absolute():
            candidate = paths.PRODUCT_ROOT / candidate
        return candidate
    configured = str(paths.cfg("userdata.root", "") or "").strip()
    if configured and configured != ".":
        candidate = Path(configured)
        if not candidate.is_absolute():
            candidate = paths.PRODUCT_ROOT / candidate
        return candidate
    return Path(getattr(paths, "USERDATA_DIR", paths.PRODUCT_ROOT / "userdata"))


def projects_root() -> Path:
    return userdata_root() / "projects"


def jobs_root() -> Path:
    return userdata_root() / "jobs"


def _max_upload_bytes() -> int:
    mb = 0.0
    for key in ("userdata.max_upload_mb", "workspace.max_file_mb", "server.max_upload_mb"):
        try:
            value = float(paths.cfg(key, 0) or 0)
        except (TypeError, ValueError):
            value = 0.0
        if value > 0:
            mb = value
            break
    if mb <= 0:
        mb = 300.0
    return int(mb * 1024 * 1024)


def _max_upload_mb() -> int:
    return max(1, int(_max_upload_bytes() // (1024 * 1024)))


# ---------------------------------------------------------------------------
# 双模式（Round4 客户版）
#   customer：面向商家/运营，隐藏内部信息（userdata 路径、项目 ID、技术错误、服务商入口）
#   provider：服务商内部模式，保留项目管理高级能力（?provider=1 / config mode=provider）
# ---------------------------------------------------------------------------
CUSTOMER_MODE = "customer"
PROVIDER_MODE = "provider"
SCRIPT_VIDEO_DIR = "待拍摄"          # 脚本→视频条目的占位目录（videos/ 下）
SHOT_VIDEO_DIR = "成片"              # 按脚本拍完后上传的成片目录
SCRIPT_VIDEO_MAX_BYTES = 900_000     # 脚本快照上限（超出时裁剪变体等冗余字段）


def _config_mode() -> str:
    try:
        mode = str(paths.cfg("mode", CUSTOMER_MODE) or CUSTOMER_MODE).strip().lower()
    except Exception:
        mode = CUSTOMER_MODE
    if mode in ("provider", "internal", "admin"):
        return PROVIDER_MODE
    return CUSTOMER_MODE


def mode_of(req: Any = None) -> str:
    """判定当前请求/页面模式：provider（服务商内部）或 customer（客户版）。"""
    if req is not None:
        query_flag = None
        try:
            query_flag = _q(req, "provider")
        except Exception:
            query_flag = None
        if query_flag is not None and str(query_flag) != "":
            return PROVIDER_MODE if _is_truthy(query_flag) else CUSTOMER_MODE
        try:
            if _is_truthy(_header(req, "X-Provider")):
                return PROVIDER_MODE
        except Exception:
            pass
        try:
            token = str(paths.cfg("provider.token", "") or "")
            if token and _header(req, "X-Provider-Token") == token:
                return PROVIDER_MODE
        except Exception:
            pass
    return _config_mode()


def is_provider(req: Any = None) -> bool:
    return mode_of(req) == PROVIDER_MODE


def _default_project_name() -> str:
    try:
        name = str(paths.cfg("workspace.default_project_name", "") or "").strip()
    except Exception:
        name = ""
    return name or "我的视频"


# ---------------------------------------------------------------------------
# 并发锁（按项目）
# ---------------------------------------------------------------------------
_LOCKS: Dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(project_id: str) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _LOCKS.get(project_id)
        if lock is None:
            lock = threading.RLock()
            _LOCKS[project_id] = lock
        return lock


# ---------------------------------------------------------------------------
# 项目元数据
# ---------------------------------------------------------------------------
def _validate_project_id(project_id: Any) -> str:
    pid = str(project_id or "").strip()
    if not PROJECT_ID_RE.match(pid):
        raise WorkspaceError("INVALID_PROJECT_ID", "项目 ID 非法", http_status=400,
                             next_steps=["GET /api/projects 查看可用项目"])
    return pid


def _project_dir(project_id: str, must_exist: bool = True) -> Path:
    pid = _validate_project_id(project_id)
    directory = projects_root() / pid
    if must_exist and not directory.is_dir():
        raise WorkspaceError("PROJECT_NOT_FOUND", "项目不存在：%s" % pid, http_status=404,
                             next_steps=["GET /api/projects 查看项目列表", "POST /api/projects 新建项目"])
    return directory


def _project_json_path(project_id: str) -> Path:
    return _project_dir(project_id, must_exist=False) / "project.json"


def _require_project(project_id: str) -> Dict[str, Any]:
    pid = _validate_project_id(project_id)
    directory = _project_dir(pid)
    data = _read_json(directory / "project.json", None)
    if not isinstance(data, dict):
        raise WorkspaceError("PROJECT_CORRUPTED", "项目元数据损坏：%s" % pid, http_status=500,
                             next_steps=["检查 userdata/projects/%s/project.json" % pid,
                                         "或删除该项目后重新创建"])
    data.setdefault("id", pid)
    data.setdefault("name", pid)
    data.setdefault("created_at", None)
    data.setdefault("category_id", str(paths.cfg("skill.category_id", "beauty_base")))
    data.setdefault("note", "")
    return data


def _write_project(project_id: str, project: Dict[str, Any]) -> None:
    project["schema_version"] = SCHEMA_VERSION
    project["id"] = project_id
    project["updated_at"] = _now_iso()
    _write_json_atomic(_project_json_path(project_id), project)


def _project_videos_dir(project_id: str) -> Path:
    directory = _project_dir(project_id) / "videos"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _state_path(project_id: str) -> Path:
    return _project_dir(project_id) / ".state" / "items.json"


def _read_state(project_id: str) -> Dict[str, Any]:
    data = _read_json(_state_path(project_id), None)
    if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
        data = {"version": 1, "items": {}}
    return data


def _write_state(project_id: str, state: Dict[str, Any]) -> None:
    items = state.get("items")
    if isinstance(items, dict) and len(items) > MAX_STATE_ITEMS:
        # 防异常膨胀：只保留有分析记录 / 最近更新的条目
        keep = sorted(
            items.items(),
            key=lambda pair: str((pair[1] or {}).get("updated_at") or ""),
            reverse=True,
        )[:MAX_STATE_ITEMS]
        state = dict(state)
        state["items"] = dict(keep)
    _write_json_atomic(_state_path(project_id), state)


def _state_item(state: Dict[str, Any], rel: str) -> Dict[str, Any]:
    items = state.setdefault("items", {})
    item = items.get(rel)
    if not isinstance(item, dict):
        item = {}
        items[rel] = item
    return item


# ---------------------------------------------------------------------------
# 分析产物
# ---------------------------------------------------------------------------
def analysis_key(rel_path: str) -> str:
    return hashlib.sha1(str(rel_path).replace("\\", "/").encode("utf-8")).hexdigest()[:16]


def _analysis_dir(project_id: str, rel_path: str) -> Path:
    return _project_dir(project_id) / "analysis" / analysis_key(rel_path)


def _analysis_asset_url(project_id: str, analysis_rel: str) -> str:
    return "/api/projects/%s/asset?path=%s" % (
        quote(str(project_id), safe=""),
        quote(str(analysis_rel), safe="/"),
    )


def _asset_url(project_id: str, rel_path: str) -> str:
    """项目文件静态 URL。

    约定：``rel_path`` 是「相对 videos/ 的路径」；URL 里统一带上 ``videos/`` 前缀
    （即相对项目根的路径）。若调用方传入的历史路径本身已以 ``videos/`` 开头
    （早期导入工具把前缀写进了 X-Rel-Path），不再重复拼接，避免出现
    ``?path=videos/videos/...`` 的双重前缀。
    """
    rel = str(rel_path or "").replace("\\", "/").lstrip("/")
    project_rel = rel if rel.startswith("videos/") else "videos/" + rel
    return _analysis_asset_url(project_id, project_rel)


def _report_url(project_id: str, rel_path: str, fmt: str = "html") -> str:
    return "/api/projects/%s/report?path=%s&format=%s" % (
        quote(str(project_id), safe=""), quote(str(rel_path), safe=""), fmt)


# ---------------------------------------------------------------------------
# 脚本 → 视频条目（Round4："生成脚本 → 按脚本拍 → 保存/上传到我的视频"）
#
#   脚本工作台保存脚本后 → 在「我的视频」默认项目下生成一条 **待拍摄** 条目：
#     videos/待拍摄/<标题>.json   （含脚本快照 / brief 摘要 / 拍摄前预测，客户可见）
#   拍完后 → 上传成片（X-Script-Id + X-Auto-Analyze: 1）→ 自动入队分析，
#     条目状态 to_shoot → shot，视频与脚本在树/详情中互相关联。
# ---------------------------------------------------------------------------
def _safe_script_title(title: Any, fallback: str = "我的推广视频") -> str:
    text = _CONTROL_CHARS.sub("", str(title or "")).strip()
    text = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text[:60] or fallback


def _sanitize_script_id(script_id: Any) -> str:
    text = re.sub(r"[^A-Za-z0-9_.-]", "-", str(script_id or "")).strip("-")[:80]
    return text


def _script_id_of(script: Dict[str, Any], title: str) -> str:
    script = script if isinstance(script, dict) else {}
    meta = script.get("meta") if isinstance(script.get("meta"), dict) else {}
    sid = script.get("script_id") or script.get("id") or meta.get("script_id") or ""
    sid = _sanitize_script_id(sid)
    if sid:
        return sid
    # 无 id 时按「标题+时长+目标」生成稳定指纹：同一脚本重复保存 → 更新同一条目
    basis = "|".join([str(title or ""), str(meta.get("duration_s") or script.get("duration_s") or ""),
                      str(meta.get("goal") or script.get("goal") or "")])
    return "script_" + hashlib.sha1(basis.encode("utf-8")).hexdigest()[:14]


def _trim_script_snapshot(script: Any) -> Dict[str, Any]:
    """裁剪脚本文本，保证落盘体积可控（保留客户 UI 需要的核心字段）。"""
    if not isinstance(script, dict):
        return {}
    try:
        size = len(json.dumps(script, ensure_ascii=False))
    except (TypeError, ValueError, RecursionError):
        return {"meta": {"title": str(script)[:200]}}
    if size <= SCRIPT_VIDEO_MAX_BYTES:
        return script
    keep_keys = ("script_id", "id", "meta", "title", "duration_s", "timeline", "shots",
                 "materials_checklist", "live_cta", "predicted", "compliance", "summary",
                 "shooting_checklist", "stage_timeline")
    out = {key: script.get(key) for key in keep_keys if key in script}
    variants = script.get("variants")
    if isinstance(variants, dict):
        brief_variants = {}
        for key, value in variants.items():
            if isinstance(value, dict):
                brief_variants[key] = {"label": value.get("label") or key,
                                       "duration_s": value.get("duration_s")}
            else:
                brief_variants[key] = value
        out["variants"] = brief_variants
    return out


def _script_video_snapshot(script: Any, brief: Any, title: str, script_id: str) -> Dict[str, Any]:
    script = script if isinstance(script, dict) else {}
    meta = script.get("meta") if isinstance(script.get("meta"), dict) else {}
    predicted = script.get("predicted") if isinstance(script.get("predicted"), dict) else {}
    duration = meta.get("duration_s") or script.get("duration_s")
    if brief is None and isinstance(script.get("brief_snapshot"), dict):
        brief = script.get("brief_snapshot")
    brief_summary = None
    if isinstance(brief, dict):
        product = brief.get("product") or brief.get("M1") or brief.get("product_name")
        if isinstance(product, dict):
            product = product.get("name") or product.get("title") or product.get("id")
        audience = brief.get("audience") or brief.get("M2")
        if isinstance(audience, dict):
            audience = audience.get("label") or audience.get("value") or audience.get("id")
        selling = brief.get("selling_point") or brief.get("M3")
        if isinstance(selling, dict):
            selling = selling.get("label")
        live = brief.get("live") or brief.get("live_type") or brief.get("M6")
        if isinstance(live, dict):
            live = live.get("label") or live.get("type") or live.get("value")
        brief_summary = {
            "product": product,
            "audience": audience,
            "selling_point": selling,
            "live_type": live,
            "duration_s": brief.get("duration_s") or duration,
            "goal": brief.get("goal") or meta.get("goal"),
        }
    normalization = script.get("normalization") if isinstance(script.get("normalization"), dict) else {}
    now = _now_iso()
    return {
        "type": "script_video",
        "schema_version": "1.0.0",
        "script_id": script_id,
        "title": title,
        "status": "to_shoot",
        "shoot_status": "to_shoot",
        "duration_s": duration,
        "duration_label": meta.get("duration_label"),
        "brief_id": script.get("brief_id"),
        "created_at": now,
        "updated_at": now,
        "script": _trim_script_snapshot(script),
        "brief": brief if isinstance(brief, (dict, list)) else None,
        "brief_summary": brief_summary,
        "normalization": {
            "defaults_applied": (normalization.get("defaults_applied") or [])[:20],
            "missing_info": (normalization.get("missing_info") or [])[:20],
            "issues": (normalization.get("issues") or [])[:20],
        } if normalization else None,
        "predicted": predicted,
        "meta": {"source": "script_workbench", "goal": meta.get("goal"),
                 "content_form": meta.get("content_form") or meta.get("archetype"),
                 "difficulty": meta.get("difficulty")},
        "compliance": script.get("compliance") if isinstance(script.get("compliance"), dict) else None,
    }


def _script_video_view(project_id: str, payload: Dict[str, Any], rel: str,
                       include_script: bool = False) -> Dict[str, Any]:
    payload = payload if isinstance(payload, dict) else {}
    view = {
        "type": "script_video",
        "path": rel,
        "name": Path(rel).name,
        "title": payload.get("title") or Path(rel).stem,
        "script_id": payload.get("script_id"),
        "status": payload.get("status") or payload.get("shoot_status") or "to_shoot",
        "shoot_status": payload.get("shoot_status") or payload.get("status") or "to_shoot",
        "duration_s": payload.get("duration_s"),
        "duration_label": payload.get("duration_label"),
        "brief_id": payload.get("brief_id"),
        "normalization": payload.get("normalization"),
        "created_at": payload.get("created_at"),
        "updated_at": payload.get("updated_at"),
        "shot_at": payload.get("shot_at"),
        "video_path": payload.get("video_path"),
        "brief_summary": payload.get("brief_summary"),
        "predicted": payload.get("predicted"),
        "compliance": payload.get("compliance"),
        "url": _asset_url(project_id, rel),
        "upload_url": "/api/projects/%s/files" % quote(str(project_id), safe=""),
    }
    if include_script:
        view["script"] = payload.get("script") or {}
        view["brief"] = payload.get("brief")
    return view


def _find_default_project() -> Optional[Dict[str, Any]]:
    """找「我的视频」默认项目（is_default 标记或同名）。"""
    root = projects_root()
    if not root.is_dir():
        return None
    default_name = _default_project_name()
    try:
        children = sorted(root.iterdir(), key=lambda item: item.name)
    except OSError:
        return None
    for child in children:
        if not child.is_dir() or not PROJECT_ID_RE.match(child.name):
            continue
        data = _read_json(child / "project.json", None)
        if not isinstance(data, dict):
            continue
        if data.get("is_default") or str(data.get("name") or "") == default_name:
            project = dict(data)
            project["id"] = child.name
            return project
    return None


def _ensure_default_project() -> Tuple[Dict[str, Any], bool]:
    """确保「我的视频」默认项目存在；返回 (项目摘要, 是否本次新建)。"""
    existing = _find_default_project()
    if existing is not None:
        return project_summary(existing["id"]), False
    project = create_project(_default_project_name(), note="我的视频（自动创建）")
    pid = project["id"]
    with _lock_for(pid):
        data = _require_project(pid)
        data["is_default"] = True
        data["customer_auto"] = True
        _write_project(pid, data)
    return project_summary(pid), True


def create_script_video(project_id: Optional[str] = None, script: Any = None, brief: Any = None,
                        title: Any = None, script_id: Any = None) -> Dict[str, Any]:
    """把脚本保存为「我的视频」中的一条待拍摄条目（同 script_id 幂等更新）。"""
    script = script if isinstance(script, dict) else {}
    meta = script.get("meta") if isinstance(script.get("meta"), dict) else {}
    title_text = _safe_script_title(title or meta.get("title") or script.get("title"))
    sid = _sanitize_script_id(script_id) or _script_id_of(script, title_text)
    created_project = False
    if project_id:
        pid = _validate_project_id(project_id)
        _require_project(pid)
    else:
        summary, created_project = _ensure_default_project()
        pid = summary["id"]
    snapshot = _script_video_snapshot(script, brief, title_text, sid)
    now = _now_iso()
    with _lock_for(pid):
        state = _read_state(pid)
        items = state.setdefault("items", {})
        existing_rel: Optional[str] = None
        for rel, item in items.items():
            if isinstance(item, dict) and item.get("role") == "script_video" \
                    and item.get("script_id") == sid:
                existing_rel = rel
                break
        if existing_rel:
            rel = existing_rel
            target, rel = _resolve_in_videos(pid, rel, must_exist=False)
            old = _read_json(target, {}) or {}
            merged = dict(old)
            merged.update(snapshot)
            merged["created_at"] = old.get("created_at") or snapshot["created_at"]
            _write_json_atomic(target, merged)
            payload = merged
            item = _state_item(state, rel)
            item.update({"kind": "json", "role": "script_video", "script_id": sid,
                         "shoot_status": payload.get("shoot_status") or "to_shoot",
                         "title": title_text, "updated_at": now})
            updated = True
        else:
            base_name = _sanitize_segment(title_text, "待拍视频")
            rel = SCRIPT_VIDEO_DIR + "/" + base_name + ".json"
            counter = 2
            while True:
                target, rel = _resolve_in_videos(pid, rel, must_exist=False)
                if not target.exists():
                    break
                rel = SCRIPT_VIDEO_DIR + "/" + base_name + " (%d).json" % counter
                counter += 1
                if counter > 50:
                    break
            _write_json_atomic(target, snapshot)
            payload = snapshot
            item = _state_item(state, rel)
            item.update({"kind": "json", "role": "script_video", "script_id": sid,
                         "shoot_status": "to_shoot", "title": title_text,
                         "uploaded_at": now, "updated_at": now})
            updated = False
        _write_state(pid, state)
        project = _require_project(pid)
        _write_project(pid, project)
    project_out = project_summary(pid)
    return {
        "project": {"id": pid, "name": project_out.get("name"),
                    "created": created_project, "is_default": bool(
                        (_find_default_project() or {}).get("id") == pid)},
        "video": _script_video_view(pid, payload, rel, include_script=True),
        "created_project": created_project,
        "updated": updated,
    }


def list_script_videos(project_id: str, include_script: bool = False) -> List[Dict[str, Any]]:
    """列出项目里的脚本视频条目（待拍摄 / 已拍摄）。"""
    pid = _validate_project_id(project_id)
    _require_project(pid)
    state_items = _read_state(pid).get("items") or {}
    rows: List[Dict[str, Any]] = []
    for rel, item in state_items.items():
        if not isinstance(item, dict) or item.get("role") != "script_video":
            continue
        try:
            target, normalized = _resolve_in_videos(pid, rel, must_exist=True)
        except WorkspaceError:
            continue
        payload = _read_json(target, {}) or {}
        view = _script_video_view(pid, payload, normalized, include_script=include_script)
        view["job_id"] = item.get("job_id")
        rows.append(view)
    rows.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
    return rows


def attach_script_video_upload(project_id: str, script_id: Any, video_rel: str,
                               job_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """成片上传后：脚本条目 to_shoot → shot，并互相关联（上传的 video 也标记 script_id）。"""
    sid = _sanitize_script_id(script_id)
    if not sid:
        return None
    pid = _validate_project_id(project_id)
    now = _now_iso()
    with _lock_for(pid):
        state = _read_state(pid)
        items = state.setdefault("items", {})
        script_rel: Optional[str] = None
        for rel, item in items.items():
            if isinstance(item, dict) and item.get("role") == "script_video" \
                    and item.get("script_id") == sid:
                script_rel = rel
                break
        video_item = _state_item(state, video_rel)
        video_item.setdefault("kind", _kind_of(video_rel))
        video_item["script_id"] = sid
        video_item["updated_at"] = now
        if script_rel:
            item = items[script_rel]
            item.update({"shoot_status": "shot", "video_path": video_rel, "updated_at": now})
            if job_id:
                item["job_id"] = job_id
            try:
                target, script_rel = _resolve_in_videos(pid, script_rel, must_exist=False)
                payload = _read_json(target, {}) or {}
                payload.update({"status": "shot", "shoot_status": "shot",
                                "video_path": video_rel, "shot_at": now,
                                "updated_at": now})
                if job_id:
                    payload["analysis_job_id"] = job_id
                _write_json_atomic(target, payload)
            except (OSError, WorkspaceError):
                pass
        _write_state(pid, state)
    return {"script_path": script_rel, "video_path": video_rel}


# ---------------------------------------------------------------------------
# 项目 CRUD
# ---------------------------------------------------------------------------
def _new_project_id() -> str:
    stamp = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
    return "prj_%s_%s" % (stamp, uuid.uuid4().hex[:6])


def _clean_project_name(name: Any) -> str:
    text = _CONTROL_CHARS.sub("", str(name or "")).strip()
    text = re.sub(r"\s+", " ", text)
    if not text:
        text = "未命名项目"
    return text[:60]


def create_project(name: Any = "", category_id: Any = None, note: Any = "") -> Dict[str, Any]:
    """新建项目目录与 project.json。"""
    project_name = _clean_project_name(name)
    pid = _new_project_id()
    directory = projects_root() / pid
    try:
        directory.mkdir(parents=True, exist_ok=False)
        (directory / "videos").mkdir(exist_ok=True)
        (directory / ".state").mkdir(exist_ok=True)
        (directory / "analysis").mkdir(exist_ok=True)
    except OSError as exc:
        raise WorkspaceError("PROJECT_CREATE_FAILED", "项目目录创建失败：%s" % exc,
                             http_status=500,
                             next_steps=["检查 userdata 目录写权限", "确认磁盘空间充足"])
    project = {
        "schema_version": SCHEMA_VERSION,
        "id": pid,
        "name": project_name,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
        "category_id": _clean_category(category_id),
        "note": str(note or "")[:500],
        "settings": {"auto_analyze": False},
    }
    _write_project(pid, project)
    _write_state(pid, {"version": 1, "items": {}})
    return project_summary(pid)


def _clean_category(category_id: Any) -> str:
    text = re.sub(r"[^A-Za-z0-9_-]", "", str(category_id or "")).strip()
    if not text:
        text = str(paths.cfg("skill.category_id", "beauty_base") or "beauty_base")
    return text[:40]


def update_project(project_id: str, name: Any = None, category_id: Any = None,
                   note: Any = None) -> Dict[str, Any]:
    pid = _validate_project_id(project_id)
    with _lock_for(pid):
        project = _require_project(pid)
        if name is not None:
            project["name"] = _clean_project_name(name)
        if category_id is not None:
            project["category_id"] = _clean_category(category_id)
        if note is not None:
            project["note"] = _CONTROL_CHARS.sub("", str(note or ""))[:500]
        _write_project(pid, project)
    return project_summary(pid)


def delete_project(project_id: str) -> Dict[str, Any]:
    pid = _validate_project_id(project_id)
    directory = _project_dir(pid)
    # 先取消该项目正在进行的任务（尽力而为）
    try:
        for job in get_queue().active_for_project(pid):
            try:
                get_queue().cancel(job["id"])
            except Exception:
                pass
    except Exception:
        pass
    with _lock_for(pid):
        try:
            shutil.rmtree(str(directory), ignore_errors=False)
        except OSError as exc:
            raise WorkspaceError("PROJECT_DELETE_FAILED", "项目删除失败：%s" % exc,
                                 http_status=500,
                                 next_steps=["确认没有程序占用该项目文件", "稍后重试"])
    _LOCKS.pop(pid, None)
    return {"id": pid, "deleted": True}


def list_projects(include_internal: bool = True, mode: Optional[str] = None) -> Dict[str, Any]:
    """项目列表（含每个项目的统计与进行中任务摘要）。

    ``include_internal=False``（客户模式）时不返回 ``userdata`` 等内部路径信息。
    """
    root = projects_root()
    rows: List[Dict[str, Any]] = []
    if root.is_dir():
        try:
            children = sorted(root.iterdir(), key=lambda p: p.name)
        except OSError:
            children = []
        for child in children:
            if not child.is_dir() or not PROJECT_ID_RE.match(child.name):
                continue
            data = _read_json(child / "project.json", None)
            if not isinstance(data, dict):
                continue
            project = {
                "id": child.name,
                "name": data.get("name") or child.name,
                "created_at": data.get("created_at"),
                "updated_at": data.get("updated_at"),
                "category_id": data.get("category_id"),
                "note": data.get("note") or "",
                "is_default": bool(data.get("is_default")),
            }
            project.update(_project_stats(child.name))
            rows.append(project)
    rows.sort(key=lambda row: str(row.get("updated_at") or row.get("created_at") or ""),
              reverse=True)
    # 进行中任务摘要
    active_by_project: Dict[str, Dict[str, Any]] = {}
    try:
        for job in get_queue().list(limit=100):
            pid = job.get("project_id")
            if pid and job.get("status") in ("pending", "running") and pid not in active_by_project:
                active_by_project[pid] = job
    except Exception:
        pass
    for row in rows:
        job = active_by_project.get(row["id"])
        row["active_job"] = job
        if job:
            row["stats"]["running"] = int(job.get("running") or 0)
        _decorate_project_row(row, job)
    payload: Dict[str, Any] = {
        "projects": rows,
        "total": len(rows),
        "mode": mode or _config_mode(),
        "limits": {
            "max_upload_mb": _max_upload_mb(),
            "max_depth": MAX_DEPTH,
            "max_path_chars": MAX_PATH_CHARS,
            "allowed_exts": sorted(ALLOWED_EXTS),
        },
    }
    if include_internal:
        payload["userdata"] = "product/userdata/projects"
    return payload


def _project_status(stats: Dict[str, Any], has_active_job: bool) -> str:
    """项目状态（供前端徽标展示）：empty / analyzing / done / partial / idle。"""
    if has_active_job:
        return "analyzing"
    files = int((stats or {}).get("files") or 0)
    videos = int((stats or {}).get("videos") or 0)
    analyzed = int((stats or {}).get("analyzed") or 0)
    failed = int((stats or {}).get("failed") or 0)
    if files <= 0:
        return "empty"
    if videos <= 0:
        return "idle"
    if analyzed >= videos:
        return "done"
    if analyzed > 0 or failed > 0:
        return "partial"
    return "idle"


def _decorate_project_row(project: Dict[str, Any], active_job: Optional[Dict[str, Any]] = None) -> None:
    """补充前端/job 页面需要的扁平字段（与 stats 并存，向后兼容）。"""
    stats = project.get("stats") if isinstance(project.get("stats"), dict) else {}
    project["video_count"] = int(stats.get("videos") or 0)
    project["analyzed_count"] = int(stats.get("analyzed") or 0)
    project["failed_count"] = int(stats.get("failed") or 0)
    project["file_count"] = int(stats.get("files") or 0)
    project["pending_count"] = int(stats.get("pending") or 0)
    project["script_pending_count"] = int(stats.get("script_pending") or 0)
    project["script_shot_count"] = int(stats.get("script_shot") or 0)
    project["status"] = _project_status(stats, bool(active_job or project.get("active_job")))
    project["active_jobs"] = [active_job] if active_job else []


def project_summary(project_id: str) -> Dict[str, Any]:
    pid = _validate_project_id(project_id)
    project = _require_project(pid)
    project.update(_project_stats(pid))
    try:
        active = get_queue().active_for_project(pid)
    except Exception:
        active = []
    project["active_job"] = active[0] if active else None
    _decorate_project_row(project, project["active_job"])
    return project


def _project_stats(project_id: str) -> Dict[str, Any]:
    """统计文件/大小/分析状态（WAL 式遍历，忽略 .state/analysis）。"""
    base = _project_dir(project_id) / "videos"
    files = 0
    dirs = 0
    total_bytes = 0
    videos = 0
    if base.is_dir():
        for root, dirnames, filenames in os.walk(str(base)):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            dirs += len(dirnames)
            for filename in filenames:
                if filename.startswith("."):
                    continue
                path = Path(root) / filename
                try:
                    stat = path.stat()
                except OSError:
                    continue
                files += 1
                total_bytes += int(stat.st_size)
                if _kind_of(filename) == "video":
                    videos += 1
    state_items = _read_state(project_id).get("items") or {}
    analyzed = 0
    failed = 0
    analyzed_paths = []
    script_pending = 0
    script_shot = 0
    for rel, item in state_items.items():
        if not isinstance(item, dict):
            continue
        if item.get("role") == "script_video":
            status = str(item.get("shoot_status") or "to_shoot")
            if status == "shot":
                script_shot += 1
            else:
                script_pending += 1
        status = item.get("analysis_status")
        if status == "done":
            analyzed += 1
            analyzed_paths.append(rel)
        elif status == "failed":
            failed += 1
    pending = max(0, videos - analyzed - failed)
    latest = ""
    for item in state_items.values():
        if isinstance(item, dict):
            stamp = str(item.get("updated_at") or item.get("analyzed_at") or "")
            if stamp > latest:
                latest = stamp
    return {
        "stats": {
            "files": files,
            "dirs": dirs,
            "bytes": total_bytes,
            "videos": videos,
            "analyzed": analyzed,
            "failed": failed,
            "pending": pending,
            "script_pending": script_pending,
            "script_shot": script_shot,
            "last_analysis_at": latest or None,
        },
        "analyzed_paths": analyzed_paths,
    }


# ---------------------------------------------------------------------------
# 路径解析（防穿越）
# ---------------------------------------------------------------------------
def _resolve_in_videos(project_id: str, rel_path: str, must_exist: bool = True) -> Tuple[Path, str]:
    """把相对路径解析到 ``videos/`` 目录内，返回 (绝对路径, videos 相对规范化路径)。

    兼容两种历史约定：
    - 新约定：``rel_path`` 相对 ``videos/``，如 ``场次A/1.mp4``；
    - 历史遗留：导入工具可能把 ``videos/`` 前缀写进 X-Rel-Path，导致磁盘上出现
      ``videos/videos/...``。这里优先按「去掉 videos/ 前缀」解析，未命中再按原路径
      （含前缀）兜底，保证旧数据可读、新数据统一。
    """
    raw = sanitize_rel_path(rel_path)
    stripped = raw[len("videos/"):] if raw.startswith("videos/") else raw
    base = _project_videos_dir(project_id)
    candidates: List[str] = []
    for candidate in (stripped, raw):
        if candidate and candidate not in candidates:
            candidates.append(candidate)
    for candidate in candidates:
        target = paths.safe_join(base, candidate)
        if target is None:
            continue
        if target.exists() or not must_exist:
            return target, candidate
    if must_exist:
        raise WorkspaceError("FILE_NOT_FOUND", "文件不存在：%s" % stripped, http_status=404,
                             next_steps=["GET /api/projects/{id}/tree 查看项目文件树",
                                         "如文件刚上传，稍候刷新"])
    target = paths.safe_join(base, stripped)
    if target is None:
        raise WorkspaceError("PATH_TRAVERSAL", "文件路径越界，已拒绝访问",
                             next_steps=["只能访问项目 videos/ 内的文件"], http_status=400)
    return target, stripped


def _resolve_asset(project_id: str, raw_path: str) -> Tuple[Path, str]:
    """``/api/projects/{id}/asset``：只允许 ``videos/`` 与 ``analysis/`` 前缀。"""
    rel = sanitize_rel_path(raw_path)
    segments = rel.split("/")
    if not segments or segments[0] not in ("videos", "analysis"):
        raise WorkspaceError("INVALID_ASSET_PATH", "静态资源路径非法（仅允许 videos/ 与 analysis/）",
                             http_status=400,
                             next_steps=["path 需以 videos/ 或 analysis/ 开头，例如 ?path=videos/场次A/1.mp4",
                                         "GET /api/projects/{id}/tree 查看可播放的视频/关键帧路径"])
    if segments[0] == "videos":
        target, normalized = _resolve_in_videos(project_id, rel, must_exist=True)
        return target, "videos/" + normalized
    project_dir = _project_dir(project_id)
    target = paths.safe_join(project_dir, rel)
    if target is None:
        raise WorkspaceError("PATH_TRAVERSAL", "静态资源路径越界", http_status=400,
                             next_steps=["只能访问项目内的 videos/ 或 analysis/ 资源",
                                         "GET /api/projects/{id}/tree 查看可用资源"])
    if not target.is_file():
        raise WorkspaceError("FILE_NOT_FOUND", "静态资源不存在", http_status=404,
                             next_steps=["GET /api/projects/{id}/tree 查看项目文件树",
                                         "文件可能已被删除或重命名，刷新后重试"])
    return target, rel


# ---------------------------------------------------------------------------
# 文本/特征辅助
# ---------------------------------------------------------------------------
def _read_text_file(path: Path, max_chars: int = 60000) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "utf-16"):
        try:
            text = path.read_text(encoding=encoding)
            if text:
                return text[:max_chars]
        except (UnicodeDecodeError, UnicodeError):
            continue
        except OSError:
            return ""
    try:
        return path.read_bytes().decode("utf-8", errors="replace")[:max_chars]
    except OSError:
        return ""


def _synthetic_transcript(decomp: Optional[Dict[str, Any]], duration_s: Optional[float] = None) -> str:
    """无口播文案时，按拆解结构生成带时间戳的占位文案（低置信评估兜底）。

    输出格式与 skill 的 parse_transcript 兼容：``MM:SS --> MM:SS 文本``。
    仅在项目批量分析「只有 mp4、没有 .txt/.srt」时使用，并会在 warnings 中明确披露。
    """
    decomp = decomp if isinstance(decomp, dict) else {}
    duration = float(duration_s or decomp.get("duration_s") or 0) or 30.0
    stage_plain = {"S1": "开场钩子", "S2": "产品介绍", "S3": "机制与卖点", "S4": "引导进房"}

    def fmt(sec: float) -> str:
        sec = max(0.0, float(sec))
        return "%02d:%02d" % (int(sec // 60), int(round(sec % 60)) % 60)

    spans: List[Tuple[float, float, str]] = []
    segments = decomp.get("segments") if isinstance(decomp.get("segments"), list) else []
    for seg in segments:
        if not isinstance(seg, dict):
            continue
        try:
            start = float(seg.get("start") if seg.get("start") is not None else seg.get("start_s") or 0)
            end = float(seg.get("end") if seg.get("end") is not None else seg.get("end_s") or start + 3)
        except (TypeError, ValueError):
            continue
        raw_stage = str(seg.get("stage") or seg.get("type") or "")
        label = stage_plain.get(raw_stage, raw_stage or "画面片段")
        if end > start:
            spans.append((start, min(end, duration), label))
    if not spans:
        cuts = [0.0, duration * 0.2, duration * 0.55, duration * 0.85, duration]
        for index, label in enumerate(["开场钩子", "产品介绍", "机制与卖点", "引导进房"]):
            spans.append((cuts[index], cuts[index + 1], label))
    lines: List[str] = []
    for start, end, label in spans[:8]:
        lines.append("%s --> %s 【%s】画面展示（本视频无口播文案，按拆解结构占位评估）" % (fmt(start), fmt(end), label))
    return "\n".join(lines)


def _find_transcript(project_id: str, rel_path: str) -> Tuple[Optional[str], Optional[str]]:
    """为视频寻找同目录/同名的文案侧车文件（.txt/.srt）。

    返回 ``(text, source_rel_path)``；找不到返回 ``(None, None)``。
    """
    target = _project_videos_dir(project_id) / rel_path
    directory = target.parent
    stem = target.stem
    candidates: List[Path] = []
    for ext in _TRANSCRIPT_EXTS:
        candidates.append(directory / (stem + ext))
    for alias in _TRANSCRIPT_ALIASES:
        for ext in _TRANSCRIPT_EXTS:
            candidates.append(directory / (alias + ext))
    # 同目录下唯一的 txt/srt 也视为文案
    try:
        siblings = [p for p in directory.iterdir()
                    if p.is_file() and p.suffix.lower() in _TRANSCRIPT_EXTS
                    and not p.name.startswith(".")]
    except OSError:
        siblings = []
    if len(siblings) == 1:
        candidates.append(siblings[0])
    elif len(siblings) > 1 and not any(c.is_file() for c in candidates):
        # 多个文案候选：优先名字带"文案/口播/字幕"的
        for sibling in siblings:
            if any(alias in sibling.stem for alias in _TRANSCRIPT_ALIASES):
                candidates.append(sibling)
                break
    seen = set()
    for candidate in candidates:
        try:
            key = str(candidate.resolve())
        except OSError:
            key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_file() and candidate.stat().st_size > 0:
            text = _read_text_file(candidate)
            if text.strip():
                try:
                    rel = candidate.resolve().relative_to(
                        _project_videos_dir(project_id).resolve()).as_posix()
                except (OSError, ValueError):
                    rel = candidate.name
                return text, rel
    return None, None


def _load_sibling_features(project_id: str, rel_path: str) -> Dict[str, Any]:
    """读取目标同目录的 features.json（若存在）并抽取合法画面特征。"""
    if skill_bridge is None:
        return {}
    valid_ids = getattr(skill_bridge, "VISUAL_FEATURE_IDS", set())
    target = (_project_videos_dir(project_id) / rel_path).parent
    candidates = [target / "features.json", target / "visual_features.json"]
    stem = Path(rel_path).stem
    candidates.append(target / (stem + "_features.json"))
    for candidate in candidates:
        data = _read_json(candidate, None)
        if not isinstance(data, dict):
            continue
        for container in (data.get("keyframes") or {}, data.get("visual") or {},
                          data.get("features") or {}):
            if isinstance(container, dict) and isinstance(container.get("features"), dict):
                container = container["features"]
            if not isinstance(container, dict):
                continue
            picked: Dict[str, Any] = {}
            for key, value in container.items():
                if key in valid_ids and isinstance(value, (int, float)) and not isinstance(value, bool):
                    picked[str(key)] = round(float(value), 4)
            if picked:
                return picked
        picked = {}
        for key, value in data.items():
            if key in valid_ids and isinstance(value, (int, float)) and not isinstance(value, bool):
                picked[str(key)] = round(float(value), 4)
        if picked:
            return picked
    return {}


def _visual_from_decompose(decomp: Dict[str, Any]) -> Dict[str, Any]:
    """从 decompose 的自动画面指标/建议字段生成 analyze 的 visual 特征。"""
    if skill_bridge is None:
        return {}
    valid_ids = getattr(skill_bridge, "VISUAL_FEATURE_IDS", set())
    out: Dict[str, Any] = {}
    for entry in decomp.get("suggested_fields") or []:
        if not isinstance(entry, dict):
            continue
        field = str(entry.get("field") or "")
        value = entry.get("value")
        if field in valid_ids and isinstance(value, (int, float)) and not isinstance(value, bool):
            out[field] = round(float(value), 4)
    overall = ((decomp.get("auto_metrics") or {}).get("overall") or {})
    for key in ("cut_rate", "brightness", "colorfulness", "sharpness", "closeup_ratio"):
        value = overall.get(key)
        if key in valid_ids and isinstance(value, (int, float)) and not isinstance(value, bool):
            out.setdefault(key, round(float(value), 4))
    return out


# ---------------------------------------------------------------------------
# 批量导入（上传）
# ---------------------------------------------------------------------------
def _stream_body_to_file(req: Any, tmp_path: Path, limit: int) -> Tuple[int, str]:
    """从请求流式写文件（避免大视频全部读入内存），返回 (size, sha256)。"""
    content_length_raw = _header(req, "Content-Length")
    try:
        content_length = int(content_length_raw or 0)
    except ValueError:
        content_length = 0
    if content_length <= 0:
        raise WorkspaceError("EMPTY_UPLOAD", "上传文件为空", http_status=400,
                             next_steps=["确认请求带 Content-Length 与二进制 body"])
    if content_length > limit:
        raise WorkspaceError("PAYLOAD_TOO_LARGE",
                             "文件过大（%.1fMB > 上限 %dMB）"
                             % (content_length / 1048576.0, limit // 1048576),
                             http_status=413,
                             next_steps=["压缩视频后重试", "或只上传文案/关键帧目录"])
    handler = getattr(req, "handler", None)
    rfile = getattr(handler, "rfile", None)
    hasher = hashlib.sha256()
    written = 0
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    if rfile is not None:
        with open(tmp_path, "wb") as handle:
            remaining = content_length
            while remaining > 0:
                chunk = rfile.read(min(262144, remaining))
                if not chunk:
                    break
                hasher.update(chunk)
                handle.write(chunk)
                written += len(chunk)
                remaining -= len(chunk)
    else:  # 兜底：走 req.body_bytes
        body = req.body_bytes(limit)
        written = len(body)
        hasher.update(body)
        tmp_path.write_bytes(body)
    if written <= 0:
        tmp_path.unlink(missing_ok=True) if hasattr(tmp_path, "unlink") else None
        raise WorkspaceError("EMPTY_UPLOAD", "上传文件为空", http_status=400)
    if written != content_length:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise WorkspaceError("UPLOAD_INCOMPLETE", "上传数据不完整（连接中断）", http_status=400,
                             next_steps=["重试上传该文件"])
    return written, hasher.hexdigest()


def _parse_multipart(content_type: str, body: bytes) -> Tuple[Optional[str], bytes]:
    match = re.search(r'boundary="?([^";]+)"?', content_type or "")
    if not match:
        raise WorkspaceError("BAD_MULTIPART", "multipart 缺少 boundary", http_status=400,
                             next_steps=["使用 raw body + X-Rel-Path 上传"])
    boundary = match.group(1).encode("utf-8")
    for part in body.split(b"--" + boundary):
        if b"\r\n\r\n" not in part:
            continue
        raw_headers, content = part.split(b"\r\n\r\n", 1)
        header_text = raw_headers.decode("utf-8", errors="replace")
        if "filename=" not in header_text:
            continue
        name_match = re.search(r'filename="([^"]*)"', header_text)
        filename = name_match.group(1) if name_match else None
        if content.endswith(b"\r\n"):
            content = content[:-2]
        return filename, content
    raise WorkspaceError("BAD_MULTIPART", "multipart 中未找到文件字段", http_status=400)


def _store_upload(project_id: str, rel: str, tmp_path: Path, size: int, sha256: str,
                  overwrite: bool) -> Dict[str, Any]:
    videos_dir = _project_videos_dir(project_id)
    target, rel = _resolve_in_videos(project_id, rel, must_exist=False)
    with _lock_for(project_id):
        state = _read_state(project_id)
        items = state.setdefault("items", {})
        existing = items.get(rel) if isinstance(items.get(rel), dict) else {}
        duplicate = False
        duplicate_of = None
        if target.exists() and target.is_file():
            same_hash = bool(existing.get("sha256")) and existing.get("sha256") == sha256
            same_size = existing.get("size") == size
            if same_hash or (not existing.get("sha256") and same_size):
                duplicate = True
            elif not overwrite:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
                raise WorkspaceError(
                    "FILE_EXISTS", "同名文件已存在且内容不同：%s" % rel, http_status=409,
                    next_steps=["设置请求头 X-Overwrite: 1 覆盖", "或先删除/重命名已有文件"],
                    details={"path": rel})
        if not duplicate:
            # 同内容去重提示（不同路径、相同 sha256）
            for other_rel, other in items.items():
                if other_rel != rel and isinstance(other, dict) and other.get("sha256") == sha256:
                    duplicate_of = other_rel
                    break
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.replace(str(tmp_path), str(target))
            except OSError as exc:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
                raise WorkspaceError("UPLOAD_WRITE_FAILED", "文件写入失败：%s" % exc,
                                     http_status=500,
                                     next_steps=["检查磁盘空间与目录权限"])
            item = _state_item(state, rel)
            item.update({
                "sha256": sha256,
                "size": int(size),
                "kind": _kind_of(rel),
                "uploaded_at": _now_iso(),
                "updated_at": _now_iso(),
            })
            # 覆盖时清空旧分析状态
            if existing.get("analysis_key"):
                old_dir = _project_dir(project_id) / "analysis" / str(existing.get("analysis_key"))
                shutil.rmtree(str(old_dir), ignore_errors=True)
                item.pop("analysis_key", None)
                item.pop("summary", None)
                item.pop("analysis_status", None)
                item.pop("error", None)
            _write_state(project_id, state)
        else:
            try:
                tmp_path.unlink()
            except OSError:
                pass
            item = _state_item(state, rel)
            item.setdefault("sha256", sha256)
            item.setdefault("size", int(size))
            item.setdefault("kind", _kind_of(rel))
            item.setdefault("uploaded_at", _now_iso())
            item["updated_at"] = _now_iso()
            _write_state(project_id, state)
        project = _require_project(project_id)
        _write_project(project_id, project)
    stats = _project_stats(project_id)["stats"]
    return {
        "path": rel,
        "name": Path(rel).name,
        "size": int(size),
        "sha256": sha256,
        "kind": _kind_of(rel),
        "duplicate": bool(duplicate),
        "duplicate_of": duplicate_of,
        "overwritten": bool(target.exists() and not duplicate and overwrite),
        "url": _asset_url(project_id, rel),
        "stats": stats,
    }


_INDEX_CANCELLED: Dict[str, float] = {}
_INDEX_CANCELLED_LOCK = threading.Lock()


def _cancel_key(project_id: str, rel_path: str) -> str:
    return f"{project_id}:{str(sanitize_rel_path(rel_path)).lstrip('/')}"


def cancel_index(project_id: str, rel_paths: Any) -> None:
    """删除视频时取消其后台索引任务，避免删除后索引/状态写回（列表复活）。"""
    pid = _validate_project_id(project_id)
    if isinstance(rel_paths, str):
        rel_paths = [rel_paths]
    with _INDEX_CANCELLED_LOCK:
        for rel in list(rel_paths or [])[:50]:
            try:
                _INDEX_CANCELLED[_cancel_key(pid, rel)] = time.time()
            except Exception:
                pass


def clear_index_cancel(project_id: str, rel_path: str) -> None:
    try:
        key = _cancel_key(project_id, rel_path)
    except Exception:
        return
    with _INDEX_CANCELLED_LOCK:
        _INDEX_CANCELLED.pop(key, None)


def _is_index_cancelled(project_id: str, rel_path: str) -> bool:
    try:
        key = _cancel_key(project_id, rel_path)
    except Exception:
        return False
    with _INDEX_CANCELLED_LOCK:
        return key in _INDEX_CANCELLED


def _mark_index_status(project_id: str, rel_path: str, status: str,
                       error: Optional[Dict[str, Any]] = None) -> None:
    """更新项目 state 中单个文件的索引状态（uploaded/indexing/indexed/index_failed）。"""
    pid = _validate_project_id(project_id)
    rel = sanitize_rel_path(rel_path)
    if _is_index_cancelled(pid, rel):
        return
    try:
        target_path, _normalized = _resolve_in_videos(pid, rel, must_exist=False)
        if _kind_of(rel) == "video" and not target_path.is_file():
            return  # 文件已删除：禁止后台线程把状态写回（列表复活）
    except Exception:
        pass
    with _lock_for(pid):
        state = _read_state(pid)
        item = _state_item(state, rel)
        item["index_status"] = status
        item["index_updated_at"] = _now_iso()
        if error:
            item["index_error"] = error
        else:
            item.pop("index_error", None)
        _write_state(pid, state)


_AUTO_INDEX_DEBOUNCE: Dict[str, float] = {}
_AUTO_INDEX_DEBOUNCE_LOCK = threading.Lock()
SIDECAR_SUFFIXES = (".txt", ".srt", ".json", ".jpg", ".jpeg", ".png", ".webp")


def _sibling_videos_of_sidecar(project_id: str, rel_path: str) -> List[str]:
    """sidecar/关键帧上传后，返回同目录视频 rel 列表（用于触发索引重建吸收）。"""
    try:
        parent = str(Path(rel_path).parent.as_posix())
        siblings: List[str] = []
        for target in enumerate_targets(project_id):
            if _kind_of(str(target.get("path") or "")) != "video":
                continue
            video_parent = str(Path(str(target.get("path") or "")).parent.as_posix())
            if video_parent == parent or video_parent == "videos" and parent.startswith("videos"):
                siblings.append(str(target.get("path")))
        return siblings
    except Exception:
        return []


def _schedule_index_rebuild(project_id: str, rel_path: str) -> None:
    """sidecar 晚到时触发同目录视频索引后台重建（3 秒去抖，避免逐张图片重复拆解）。"""
    key = f"{project_id}:{rel_path}"
    now = time.time()
    with _AUTO_INDEX_DEBOUNCE_LOCK:
        last = _AUTO_INDEX_DEBOUNCE.get(key, 0.0)
        if now - last < 3.0:
            return
        _AUTO_INDEX_DEBOUNCE[key] = now

    def _worker() -> None:
        for sibling in _sibling_videos_of_sidecar(project_id, rel_path):
            try:
                if _is_index_cancelled(project_id, sibling):
                    continue
                _mark_index_status(project_id, sibling, "indexing")
                from . import material_index  # type: ignore
                result = material_index.build_index(project_id=project_id, path=sibling, force=True)
                if _is_index_cancelled(project_id, sibling):
                    try:
                        material_index.discard_index(project_id=project_id, path=sibling)
                    except Exception:
                        pass
                    continue
                _mark_index_status(project_id, sibling,
                                   "indexed" if result.get("index") else "index_failed")
            except Exception:
                try:
                    _mark_index_status(project_id, sibling, "index_failed",
                                       {"code": "INDEX_REBUILD_FAILED"})
                except Exception:
                    pass

    try:
        threading.Thread(target=_worker, name="auto-index-sidecar", daemon=True).start()
    except Exception:
        pass


def _spawn_auto_index(project_id: str, rel_path: str) -> None:
    """上传后后台生成素材索引（不阻塞上传响应；失败静默落 index_failed）。"""
    def _worker() -> None:
        try:
            from . import material_index  # type: ignore
        except Exception:
            try:
                from core import material_index  # type: ignore
            except Exception:
                return
        try:
            if _is_index_cancelled(project_id, rel_path):
                return
            _mark_index_status(project_id, rel_path, "indexing")
            result = material_index.build_index(project_id=project_id, path=rel_path, force=False)
            if _is_index_cancelled(project_id, rel_path):
                try:
                    material_index.discard_index(project_id=project_id, path=rel_path)
                except Exception:
                    pass
                return
            if result.get("index"):
                _mark_index_status(project_id, rel_path, "indexed")
            else:
                _mark_index_status(project_id, rel_path, "index_failed",
                                   {"code": "INDEX_EMPTY", "message": "索引未生成"})
        except Exception as exc:  # 后台失败不影响上传
            if _is_index_cancelled(project_id, rel_path):
                return
            try:
                _mark_index_status(project_id, rel_path, "index_failed",
                                   {"code": str(getattr(exc, "code", "INDEX_FAILED")),
                                    "message": str(getattr(exc, "message", exc))[:300]})
            except Exception:
                pass

    try:
        thread = threading.Thread(target=_worker, name="auto-index", daemon=True)
        thread.start()
    except Exception:
        pass


def _mark_index_sidecar(project_id: str, rel_path: str) -> None:
    """记录 zip/文件夹上传的旁注文件（图片/文本），供索引合并与列表展示。"""
    try:
        pid = _validate_project_id(project_id)
        rel = sanitize_rel_path(rel_path)
        with _lock_for(pid):
            state = _read_state(pid)
            item = _state_item(state, rel)
            item["kind"] = _kind_of(rel) or "file"
            item["sidecar"] = True
            item["updated_at"] = _now_iso()
            _write_state(pid, state)
    except Exception:
        pass


def upload_file(project_id: str, rel_path: str, req: Any, overwrite: bool = False,
                script_id: str = "", auto_analyze: bool = False) -> Dict[str, Any]:
    """处理一次上传请求（HTTP 层调用）。

    Round4 扩展：
    - ``script_id``：上传的是某条「待拍摄脚本」的成片 → 自动关联并把条目置为 shot；
    - ``auto_analyze``：落盘后立即入队分析（异步），响应带 ``auto_analyze`` 摘要。
    """
    pid = _validate_project_id(project_id)
    _require_project(pid)
    rel = sanitize_rel_path(rel_path)
    # ---------- R8：zip 素材包安全解包（视频+文案+keyframes/图片+features） ----------
    if str(rel).lower().endswith(".zip"):
        limit = _max_upload_bytes()
        tmp_dir = _project_dir(pid) / ".state" / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = tmp_dir / (uuid.uuid4().hex[:12] + ".zip")
        content_type = _header(req, "Content-Type").lower()
        try:
            if "multipart/form-data" in content_type:
                body = req.body_bytes(limit)
                filename, content = _parse_multipart(content_type, body)
                if filename and not rel_path:
                    rel = sanitize_rel_path(filename)
                size = len(content)
                if size <= 0:
                    raise WorkspaceError("EMPTY_UPLOAD", "上传素材包为空", http_status=400)
                if size > limit:
                    raise WorkspaceError("PAYLOAD_TOO_LARGE", "素材包过大", http_status=413)
                tmp_path.write_bytes(content)
                sha256 = hashlib.sha256(content).hexdigest()
            else:
                size, sha256 = _stream_body_to_file(req, tmp_path, limit)
            norm_rel = str(rel).replace("\\", "/").lstrip("/")
            while norm_rel.startswith("videos/"):
                norm_rel = norm_rel[len("videos/"):]
            dest_rel = str(Path(norm_rel).parent.as_posix())
            if dest_rel in (".", "", "/"):
                dest_rel = ""
            dest_dir = _project_videos_dir(pid)
            if dest_rel:
                dest_dir = dest_dir / dest_rel
            dest_dir.mkdir(parents=True, exist_ok=True)
            try:
                from . import material_zip  # type: ignore
            except Exception:
                from core import material_zip  # type: ignore
            extracted = material_zip.extract(tmp_path, dest_dir)
            if not extracted.get("ok"):
                code = str(extracted.get("code") or "ZIP_EXTRACT_FAILED")
                status = 413 if "LARGE" in code else (415 if "TYPE" in code else 400)
                raise WorkspaceError(code, str(extracted.get("message") or "素材包解压失败"),
                                     http_status=status,
                                     next_steps=list(extracted.get("next_steps") or
                                                     ["确认是标准 zip", "或直接上传文件夹"]))
            def _rel(path_name: str) -> str:
                return (dest_rel + "/" + path_name).lstrip("/") if dest_rel else path_name
            videos = [_rel(name) for name in extracted.get("videos") or []]
            texts = [_rel(name) for name in extracted.get("texts") or []]
            images = [_rel(name) for name in extracted.get("images") or []]
            features = [_rel(name) for name in extracted.get("features") or []]
            for image_name in images:
                _mark_index_sidecar(pid, image_name)
            # 关键帧/文案可能晚于视频上传：为同目录视频安排一次索引重建（3s 去抖）
            if texts or images:
                for sidecar_rel in ((texts + images) or [])[:3]:
                    try:
                        _schedule_index_rebuild(pid, sidecar_rel)
                    except Exception:
                        pass
            result = {
                "path": videos[0] if videos else (texts[0] if texts else (images[0] if images else rel)),
                "name": Path(rel).name or "素材包.zip",
                "kind": "zip",
                "size": size,
                "sha256": sha256,
                "zip": {
                    "entry_count": extracted.get("entry_count"),
                    "extracted": extracted.get("extracted"),
                    "videos": videos, "texts": texts, "images": images, "features": features,
                    "skipped": extracted.get("skipped"),
                    "warnings": extracted.get("warnings") or [],
                    "keyframes_dir": bool(extracted.get("keyframes_dir")),
                },
                "written": extracted.get("written") or [],
            }
            if not videos:
                result["materials_only"] = True
                result["index_status"] = "not_applicable"
                result["mount_hint"] = ("素材包未包含视频：可在「我的视频」选择一条视频，"
                                        "把该素材包的文本/关键帧上传到该视频同目录后重新索引；"
                                        "或重新打包时把视频一起放进来")
                result["mount_options"] = {
                    "api": f"POST /api/projects/{pid}/files 到目标视频同目录，或 POST /api/videos/{{video_id}}/index 重新索引",
                    "texts": texts, "images": images,
                }
                return result
            # 解包后自动索引（每个视频一个后台任务；sidecar 已全部落盘）
            auto_items: List[Dict[str, Any]] = []
            for video_rel in videos[:30]:
                try:
                    clear_index_cancel(pid, video_rel)
                    _mark_index_status(pid, video_rel, "indexing")
                    _spawn_auto_index(pid, video_rel)
                    auto_items.append({"path": video_rel, "status": "indexing"})
                except Exception:
                    auto_items.append({"path": video_rel, "status": "pending"})
            result["auto_index"] = {"triggered": bool(auto_items), "items": auto_items,
                                    "status": "indexing" if auto_items else "uploaded"}
            result["index_status"] = "indexing" if auto_items else "uploaded"
            return result
        finally:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass

    ext = Path(rel).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise WorkspaceError(
            "UNSUPPORTED_FILE_TYPE",
            "不支持的文件类型：%s" % (ext or "(无扩展名)"),
            http_status=415,
            next_steps=["支持类型：%s" % ", ".join(sorted(ALLOWED_EXTS)),
                        "视频请转为 mp4；文案用 .txt/.srt；特征用 .json；图片用 .jpg/.png"],
            details={"allowed_exts": sorted(ALLOWED_EXTS)})
    limit = _max_upload_bytes()
    tmp_dir = _project_dir(pid) / ".state" / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / (uuid.uuid4().hex[:12] + ".part")
    content_type = _header(req, "Content-Type").lower()
    try:
        if "multipart/form-data" in content_type:
            body = req.body_bytes(limit)
            filename, content = _parse_multipart(content_type, body)
            if filename and not rel_path:
                rel = sanitize_rel_path(filename)
                ext = Path(rel).suffix.lower()
                if ext not in ALLOWED_EXTS:
                    raise WorkspaceError("UNSUPPORTED_FILE_TYPE", "不支持的文件类型：%s" % ext,
                                         http_status=415)
            size = len(content)
            if size <= 0:
                raise WorkspaceError("EMPTY_UPLOAD", "上传文件为空", http_status=400)
            if size > limit:
                raise WorkspaceError("PAYLOAD_TOO_LARGE", "文件过大", http_status=413)
            tmp_path.write_bytes(content)
            sha256 = hashlib.sha256(content).hexdigest()
        else:
            size, sha256 = _stream_body_to_file(req, tmp_path, limit)
        result = _store_upload(pid, rel, tmp_path, size, sha256, overwrite)
        try:
            clear_index_cancel(pid, result.get("path") or rel)
        except Exception:
            pass
        # 脚本 → 视频关联（成片上传）
        if script_id:
            try:
                link = attach_script_video_upload(pid, script_id, result["path"])
                if link:
                    result["script_link"] = link
            except WorkspaceError:
                result["script_link"] = None
        # 自动分析（异步队列，不阻塞上传响应）
        if auto_analyze and _kind_of(result["path"]) in ("video", "text"):
            try:
                job = start_analysis(pid, paths_in=[result["path"]])
                result["auto_analyze"] = {
                    "job_id": job.get("job_id"), "status": job.get("status"),
                    "total": job.get("total"),
                }
                if script_id:
                    try:
                        attach_script_video_upload(pid, script_id, result["path"],
                                                   job_id=job.get("job_id"))
                    except WorkspaceError:
                        pass
            except WorkspaceError as exc:
                if exc.code == "JOB_ALREADY_RUNNING":
                    result["auto_analyze"] = {
                        "job_id": (exc.details or {}).get("job_id"),
                        "status": "running", "total": None,
                    }
                else:
                    result["auto_analyze"] = {
                        "error": {"code": exc.code, "message": exc.message,
                                  "next_steps": list(exc.next_steps or [])}
                    }
        return result
    finally:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# 目录树 / 单文件详情
# ---------------------------------------------------------------------------
def _active_item_map(project_id: str) -> Dict[str, Dict[str, Any]]:
    """当前进行中任务里逐项状态：{rel_path: {status, stage, progress, error, job_id}}。"""
    out: Dict[str, Dict[str, Any]] = {}
    try:
        for job in get_queue().list(project_id=project_id, limit=20):
            if job.get("status") not in ("pending", "running"):
                continue
            detail = get_queue().get(job["id"], detail=True) or {}
            for item in detail.get("items") or []:
                key = str(item.get("path") or item.get("key") or "")
                if not key or key in out:
                    continue
                if item.get("status") in ("pending", "decomposing", "scoring"):
                    out[key] = {
                        "status": item.get("status"),
                        "stage": item.get("stage"),
                        "progress": item.get("progress") or 0.0,
                        "job_id": job.get("id"),
                    }
    except Exception:
        pass
    return out


def _analysis_info(project_id: str, rel: str, state_item: Dict[str, Any],
                   active: Optional[Dict[str, Any]], is_target: bool = True) -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "status": "none",
        "engine": None,
        "score": None,
        "tier": None,
        "tier_label": None,
        "advice_count": None,
        "job_id": None,
        "error": None,
        "updated_at": None,
    }
    state_item = state_item if isinstance(state_item, dict) else {}
    summary = state_item.get("summary") if isinstance(state_item.get("summary"), dict) else {}
    stored = state_item.get("analysis_status")
    if active is not None:
        item_status = str(active.get("status") or "")
        info["status"] = {"pending": "pending", "decomposing": "decomposing",
                          "scoring": "scoring"}.get(item_status, "pending")
        info["stage"] = active.get("stage")
        info["progress"] = active.get("progress") or 0.0
        info["job_id"] = active.get("job_id")
    elif stored == "done":
        info.update({
            "status": "done",
            "engine": summary.get("engine") or state_item.get("engine"),
            "score": summary.get("score"),
            "tier": summary.get("tier"),
            "tier_label": summary.get("tier_label"),
            "advice_count": summary.get("advice_count"),
            "job_id": state_item.get("job_id"),
            "updated_at": state_item.get("updated_at"),
            "error": None,
            "analysis_key": state_item.get("analysis_key"),
            "report_url": _report_url(project_id, rel, "html"),
        })
    elif stored == "failed":
        info.update({
            "status": "failed",
            "job_id": state_item.get("job_id"),
            "error": state_item.get("error") or {"code": "ANALYSIS_FAILED",
                                                 "message": "分析失败，可重试"},
            "updated_at": state_item.get("updated_at"),
        })
    elif _is_analysis_target(rel) and is_target:
        info["status"] = "pending"
    return info


def _tree_file_node(project_id: str, rel: str, path: Path, state_items: Dict[str, Any],
                    active_map: Dict[str, Dict[str, Any]], is_target: bool = True) -> Dict[str, Any]:
    try:
        stat = path.stat()
        size = int(stat.st_size)
        mtime = datetime.fromtimestamp(stat.st_mtime, CST).isoformat(timespec="seconds")
    except OSError:
        size = 0
        mtime = None
    node: Dict[str, Any] = {
        "name": path.name,
        "path": rel,
        "type": "file",
        "kind": _kind_of(rel),
        "ext": path.suffix.lower(),
        "size": size,
        "mtime": mtime,
        "url": _asset_url(project_id, rel),
        "analysis": _analysis_info(project_id, rel, state_items.get(rel) or {},
                                   active_map.get(rel), is_target=is_target),
    }
    state_item = state_items.get(rel) if isinstance(state_items.get(rel), dict) else {}
    if _kind_of(rel) == "text" and not is_target:
        node["role"] = "transcript"
    if state_item.get("role") == "script_video":
        node["role"] = "script_video"
        node["shoot"] = {
            "status": state_item.get("shoot_status") or "to_shoot",
            "script_id": state_item.get("script_id"),
            "title": state_item.get("title") or Path(rel).stem,
            "video_path": state_item.get("video_path"),
            "job_id": state_item.get("job_id"),
        }
    elif state_item.get("script_id"):
        node["script_id"] = state_item.get("script_id")
    return node


def get_tree(project_id: str, include_analysis: bool = True) -> Dict[str, Any]:
    pid = _validate_project_id(project_id)
    project = _require_project(pid)
    base = _project_videos_dir(pid)
    state_items = _read_state(pid).get("items") or {}
    active_map = _active_item_map(pid)
    target_paths = {target["path"] for target in enumerate_targets(pid)}
    counters = {"files": 0, "bytes": 0, "videos": 0, "analyzed": 0, "failed": 0}

    def walk(directory: Path, prefix: str, depth: int) -> List[Dict[str, Any]]:
        children: List[Dict[str, Any]] = []
        try:
            entries = sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return children
        for entry in entries:
            if entry.name.startswith(".") or entry.is_symlink():
                continue
            rel = (prefix + "/" + entry.name).lstrip("/")
            if entry.is_dir():
                if depth >= MAX_DEPTH:
                    continue
                sub_children = walk(entry, rel, depth + 1)
                sub_stats = {"files": 0, "bytes": 0, "videos": 0}
                for sub in sub_children:
                    if sub.get("type") == "dir":
                        for key in sub_stats:
                            sub_stats[key] += sub["stats"].get(key, 0)
                    else:
                        sub_stats["files"] += 1
                        sub_stats["bytes"] += int(sub.get("size") or 0)
                        if sub.get("kind") == "video":
                            sub_stats["videos"] += 1
                node = {"name": entry.name, "path": rel, "type": "dir",
                        "children": sub_children, "stats": sub_stats}
                children.append(node)
            else:
                node = _tree_file_node(pid, rel, entry, state_items, active_map,
                                       is_target=rel in target_paths)
                if not include_analysis:
                    node.pop("analysis", None)
                counters["files"] += 1
                counters["bytes"] += int(node.get("size") or 0)
                if node.get("kind") == "video":
                    counters["videos"] += 1
                status = (node.get("analysis") or {}).get("status")
                if status == "done":
                    counters["analyzed"] += 1
                elif status == "failed":
                    counters["failed"] += 1
                children.append(node)
        return children

    root_children = walk(base, "", 0)
    root = {
        "name": project.get("name") or pid,
        "path": "",
        "type": "dir",
        "children": root_children,
        "stats": counters,
    }
    stats = _project_stats(pid)["stats"]
    stats.update({"analyzed": counters["analyzed"] or stats.get("analyzed", 0),
                  "failed": counters["failed"] or stats.get("failed", 0)})
    return {
        "project": {
            "id": pid,
            "name": project.get("name"),
            "category_id": project.get("category_id"),
            "note": project.get("note"),
            "created_at": project.get("created_at"),
            "updated_at": project.get("updated_at"),
        },
        "root": root,
        "stats": stats,
        "active_jobs": get_queue().active_for_project(pid),
        "limits": {"max_upload_mb": _max_upload_mb(), "allowed_exts": sorted(ALLOWED_EXTS)},
        "generated_at": _now_iso(),
    }


def _load_analysis(project_id: str, rel: str) -> Optional[Dict[str, Any]]:
    adir = _analysis_dir(project_id, rel)
    analysis = _read_json(adir / "analysis.json", None)
    if not isinstance(analysis, dict):
        return None
    decomposition = _read_json(adir / "decomposition.json", None)
    meta = _read_json(adir / "meta.json", None)
    out = dict(analysis)
    out["decomposition"] = decomposition if isinstance(decomposition, dict) else None
    out["meta"] = meta if isinstance(meta, dict) else {}
    out["report_url"] = _report_url(project_id, rel, "html")
    out["report_md_url"] = _report_url(project_id, rel, "md")
    out["analysis_key"] = analysis_key(rel)
    return out


def get_item(project_id: str, rel_path: str) -> Dict[str, Any]:
    pid = _validate_project_id(project_id)
    project = _require_project(pid)
    target, rel = _resolve_in_videos(pid, rel_path)
    if not target.is_file():
        raise WorkspaceError("FILE_NOT_FOUND", "文件不存在：%s" % rel, http_status=404)
    state = _read_state(pid)
    state_items = state.get("items") or {}
    active_map = _active_item_map(pid)
    is_target = rel in {target["path"] for target in enumerate_targets(pid)}
    node = _tree_file_node(pid, rel, target, state_items, active_map, is_target=is_target)
    node["project"] = {"id": pid, "name": project.get("name"),
                       "category_id": project.get("category_id")}
    analysis_info = node.get("analysis") or {}
    detail = None
    if analysis_info.get("status") == "done":
        detail = _load_analysis(pid, rel)
    if detail is not None:
        node["analysis"] = dict(analysis_info)
        node["analysis"]["detail"] = detail
    state_item = state_items.get(rel) if isinstance(state_items.get(rel), dict) else {}
    if state_item.get("role") == "script_video":
        payload = _read_json(target, {}) or {}
        node["role"] = "script_video"
        node["script_video"] = _script_video_view(pid, payload, rel, include_script=True)
        if not payload:
            node["script_video"]["status"] = state_item.get("shoot_status") or "to_shoot"
    elif state_item.get("script_id"):
        node["script_id"] = state_item.get("script_id")
    return node


def read_report(project_id: str, rel_path: str, fmt: str = "html") -> Tuple[str, str, str]:
    """读取分析报告；返回 (content, content_type, filename)。"""
    pid = _validate_project_id(project_id)
    _require_project(pid)
    _, rel = _resolve_in_videos(pid, rel_path)
    adir = _analysis_dir(pid, rel)
    fmt = "md" if str(fmt or "").lower() in ("md", "markdown") else "html"
    report_file = adir / ("report." + fmt)
    if not report_file.is_file():
        raise WorkspaceError("REPORT_NOT_FOUND", "该文件还没有可用报告（可能尚未分析）",
                             http_status=404,
                             next_steps=["先对该视频发起分析", "GET /api/projects/{id}/item?path= 查看状态"])
    text = _read_text_file(report_file, max_chars=2_000_000)
    content_type = "text/markdown; charset=utf-8" if fmt == "md" else "text/html; charset=utf-8"
    filename = Path(rel).stem + "." + fmt
    return text, content_type, filename


# ---------------------------------------------------------------------------
# 分析产物写入
# ---------------------------------------------------------------------------
def _frame_asset_url(project_id: str, rel: str, frame_name: str) -> str:
    analysis_rel = "analysis/%s/frames/%s" % (analysis_key(rel), frame_name)
    return _analysis_asset_url(project_id, analysis_rel)


def _prepare_frames(project_id: str, rel: str, decomp: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把拆解关键帧从临时目录复制进项目 analysis/<key>/frames/（持久化，避免 2h 过期）。"""
    adir = _analysis_dir(project_id, rel)
    frames = decomp.get("frames") if isinstance(decomp.get("frames"), list) else []
    job_id = str(decomp.get("job_id") or "")
    source_dir: Optional[Path] = None
    if skill_bridge is not None and job_id:
        try:
            source_dir = skill_bridge.decompose_frames_dir(job_id)
        except Exception:
            source_dir = None
    out: List[Dict[str, Any]] = []
    if not frames:
        return out
    dest_dir = adir / "frames"
    for frame in frames[:120]:
        if not isinstance(frame, dict):
            continue
        name = Path(str(frame.get("file") or "")).name
        if not name:
            continue
        copied = False
        if source_dir is not None:
            source = source_dir / name
            if source.is_file():
                try:
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    dest = dest_dir / name
                    if not dest.is_file() or dest.stat().st_size != source.stat().st_size:
                        shutil.copyfile(str(source), str(dest))
                    copied = True
                except OSError:
                    copied = False
        if not copied and not (dest_dir / name).is_file():
            continue
        item = dict(frame)
        item["file"] = name
        item["url"] = _frame_asset_url(project_id, rel, name)
        out.append(item)
    return out


def _prepare_decomposition(project_id: str, rel: str, decomp: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(decomp) if isinstance(decomp, dict) else {}
    frames = _prepare_frames(project_id, rel, out)
    if frames:
        out["frames"] = frames
    return out


def record_analysis(project_id: str, rel_path: str, analysis: Dict[str, Any],
                    decomposition: Optional[Dict[str, Any]] = None,
                    extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """把一次分析结果落盘到 ``analysis/<key>/`` 并更新项目状态（供 runner / 测试调用）。"""
    pid = _validate_project_id(project_id)
    _, rel = _resolve_in_videos(pid, rel_path)
    analysis = analysis if isinstance(analysis, dict) else {}
    adir = _analysis_dir(pid, rel)
    adir.mkdir(parents=True, exist_ok=True)
    compact = {key: value for key, value in analysis.items()
               if key not in ("report_html", "report_md")}
    try:
        _write_json_atomic(adir / "analysis.json", compact)
    except OSError as exc:
        raise WorkspaceError("ANALYSIS_WRITE_FAILED", "分析结果写入失败：%s" % exc,
                             http_status=500)
    if analysis.get("report_md"):
        (adir / "report.md").write_text(str(analysis["report_md"]), encoding="utf-8")
    if analysis.get("report_html"):
        (adir / "report.html").write_text(str(analysis["report_html"]), encoding="utf-8")
    decomp = _prepare_decomposition(pid, rel, decomposition) if decomposition else None
    if decomp:
        _write_json_atomic(adir / "decomposition.json", decomp)
    meta = {
        "path": rel,
        "analysis_key": analysis_key(rel),
        "analyzed_at": _now_iso(),
        "generated_at": analysis.get("generated_at"),
        "engine": analysis.get("engine"),
        "fallback_to_v1": analysis.get("fallback_to_v1"),
        "elapsed_ms": analysis.get("elapsed_ms"),
        "input_summary": analysis.get("input_summary"),
    }
    if extra:
        meta.update({key: value for key, value in extra.items() if key not in ("report_html", "report_md")})
    _write_json_atomic(adir / "meta.json", meta)
    summary = jobs_mod.item_analysis_summary(analysis)
    with _lock_for(pid):
        state = _read_state(pid)
        item = _state_item(state, rel)
        item.update({
            "sha256": item.get("sha256"),
            "size": item.get("size") or (adir.stat().st_size if adir.exists() else None),
            "kind": _kind_of(rel),
            "analysis_status": "done",
            "analysis_key": analysis_key(rel),
            "summary": summary,
            "error": None,
            "job_id": (extra or {}).get("job_id"),
            "updated_at": _now_iso(),
            "analyzed_at": _now_iso(),
        })
        _write_state(pid, state)
        project = _require_project(pid)
        _write_project(pid, project)
    return {"path": rel, "analysis_key": analysis_key(rel), "summary": summary}


def record_failure(project_id: str, rel_path: str, error: Dict[str, Any],
                   job_id: Optional[str] = None) -> None:
    """记录一次分析失败。

    若该文件此前已有成功分析结果（analysis_status=done），**不覆盖已有结果**，
    只追加 last_error（重新分析失败不擦除旧结果，客户仍可查看上次诊断）。
    """
    pid = _validate_project_id(project_id)
    try:
        _, rel = _resolve_in_videos(pid, rel_path, must_exist=False)
    except WorkspaceError:
        return
    now = _now_iso()
    error_payload = error if isinstance(error, dict) else {"code": "ANALYSIS_FAILED",
                                                           "message": str(error)}
    with _lock_for(pid):
        state = _read_state(pid)
        item = _state_item(state, rel)
        if item.get("analysis_status") == "done" and item.get("analysis_key"):
            item["last_error"] = error_payload
            item["last_error_at"] = now
            item["updated_at"] = now
            if job_id:
                item["job_id"] = job_id
        else:
            item.update({
                "kind": _kind_of(rel),
                "analysis_status": "failed",
                "error": error_payload,
                "job_id": job_id,
                "updated_at": now,
            })
        _write_state(pid, state)


# ---------------------------------------------------------------------------
# 批量分析
# ---------------------------------------------------------------------------
_ITEM_RUNNER: Optional[Callable[[Dict[str, Any], jobs_mod.Job], Dict[str, Any]]] = None
_QUEUE: Optional[jobs_mod.JobQueue] = None
_QUEUE_LOCK = threading.Lock()


def get_queue() -> jobs_mod.JobQueue:
    global _QUEUE
    if _QUEUE is None:
        with _QUEUE_LOCK:
            if _QUEUE is None:
                try:
                    concurrent = int(paths.cfg("workspace.max_concurrent_jobs", 2) or 2)
                except (TypeError, ValueError):
                    concurrent = 2
                try:
                    ttl = int(float(paths.cfg("workspace.job_ttl_hours", 168) or 168) * 3600)
                except (TypeError, ValueError):
                    ttl = 7 * 24 * 3600
                _QUEUE = jobs_mod.JobQueue(
                    jobs_dir_provider=jobs_root,
                    max_concurrent=max(1, min(concurrent, 4)),
                    ttl_s=ttl,
                )
    return _QUEUE


def set_item_runner(runner: Optional[Callable[[Dict[str, Any], jobs_mod.Job], Dict[str, Any]]]) -> None:
    """注入单项分析执行器（selftest/扩展用）；``None`` 恢复默认。"""
    global _ITEM_RUNNER
    _ITEM_RUNNER = runner if callable(runner) else None


def reset_runtime_state() -> None:
    """重置内存态（测试/重载用）：清空队列单例与锁缓存。"""
    global _QUEUE, _ITEM_RUNNER
    with _QUEUE_LOCK:
        _QUEUE = None
    _ITEM_RUNNER = None
    with _LOCKS_GUARD:
        _LOCKS.clear()


def _walk_files(base: Path) -> List[str]:
    found: List[str] = []
    if not base.is_dir():
        return found
    for root, dirnames, filenames in os.walk(str(base)):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for filename in sorted(filenames):
            if filename.startswith("."):
                continue
            path = Path(root) / filename
            try:
                rel = path.relative_to(base).as_posix()
            except ValueError:
                continue
            found.append(rel)
    return found


def enumerate_targets(project_id: str) -> List[Dict[str, Any]]:
    """枚举项目内可分析目标：视频文件 + 无视频伴随的文案文件（纯文案视频）。"""
    pid = _validate_project_id(project_id)
    base = _project_videos_dir(pid)
    rels = _walk_files(base)
    videos = [rel for rel in rels if _kind_of(rel) == "video"]
    video_dirs = {str(Path(rel).parent.as_posix()) for rel in videos}
    video_stems = {(str(Path(rel).parent.as_posix()), Path(rel).stem) for rel in videos}
    targets: List[Dict[str, Any]] = []
    for rel in videos:
        targets.append({"key": rel, "path": rel, "name": Path(rel).name, "kind": "video"})
    # 纯文案目标：所在目录（含祖先目录）没有视频，且不是已有视频的同名侧车
    for rel in rels:
        if _kind_of(rel) != "text":
            continue
        parent = str(Path(rel).parent.as_posix())
        stem = Path(rel).stem
        if parent in video_dirs:
            if (parent, stem) in video_stems:
                continue
            if any(alias in stem for alias in _TRANSCRIPT_ALIASES):
                continue
            # 同目录有视频时，文案仅作为视频侧车，不单独分析
            continue
        has_video_ancestor = any(parent == vd or parent.startswith(vd + "/") or vd == "."
                                 for vd in video_dirs)
        if has_video_ancestor:
            continue
        targets.append({"key": rel, "path": rel, "name": Path(rel).name, "kind": "text"})
    targets.sort(key=lambda item: item["path"])
    return targets


def _lookup_target(project_id: str, raw_path: str) -> Dict[str, Any]:
    rel = sanitize_rel_path(raw_path)
    for target in enumerate_targets(project_id):
        if target["path"] == rel:
            return target
    raise WorkspaceError("NOT_ANALYZABLE", "不是可分析目标：%s" % rel, http_status=400,
                         next_steps=["GET /api/projects/{id}/tree 查看可分析的视频/文案文件",
                                     "支持 mp4/mov/webm 视频与独立 txt/srt 文案"])


def _select_targets(project_id: str, paths_in: Any = None, analyze_all: bool = False,
                    retry_failed: bool = False) -> List[Dict[str, Any]]:
    all_targets = enumerate_targets(project_id)
    by_path = {target["path"]: target for target in all_targets}
    if retry_failed:
        state_items = _read_state(project_id).get("items") or {}
        selected = []
        for rel, item in state_items.items():
            if isinstance(item, dict) and item.get("analysis_status") == "failed" and rel in by_path:
                selected.append(by_path[rel])
        return sorted(selected, key=lambda item: item["path"])
    if isinstance(paths_in, list) and paths_in:
        selected = []
        seen = set()
        for raw in paths_in[:500]:
            target = _lookup_target(project_id, raw)
            if target["path"] not in seen:
                seen.add(target["path"])
                selected.append(target)
        return selected
    if analyze_all or not paths_in:
        return all_targets
    return all_targets


def _default_item_runner(item: Dict[str, Any], job: jobs_mod.Job) -> Dict[str, Any]:
    """真实分析流水线：decompose（视频）→ features → score → advice → 报告落盘。"""
    if skill_bridge is None:
        raise jobs_mod.JobItemError("SKILL_NOT_AVAILABLE", "内置 skill 模块不可用",
                                    next_steps=["确认 app/skill 完整"], http_status=503)
    pid = str(job.project_id or "")
    rel = str(item.get("path") or item.get("key") or "")
    kind = _kind_of(rel)
    key = rel
    job.update_item(key, status="decomposing", stage="decomposing", progress=0.1)
    job.log("开始分析：%s" % rel)
    warnings: List[str] = []
    transcript: Optional[str] = None
    transcript_source: Optional[str] = None
    decomposition: Optional[Dict[str, Any]] = None
    duration_s: Optional[float] = None
    visual: Dict[str, Any] = {}
    if kind == "video":
        try:
            target, _ = _resolve_in_videos(pid, rel)
        except WorkspaceError as exc:
            raise jobs_mod.JobItemError(exc.code, exc.message, exc.next_steps)
        transcript, transcript_source = _find_transcript(pid, rel)
        job.raise_if_cancelled()
        try:
            raw = skill_bridge.decompose(str(target), transcript_text=transcript or None,
                                         video_id=Path(rel).stem)
            decomposition = (raw or {}).get("data") or {}
            duration_s = decomposition.get("duration_s")
            visual = _visual_from_decompose(decomposition)
            if transcript is None:
                warnings.append("未找到文案文件（同目录 txt/srt），分析主要依据自动画面指标")
        except jobs_mod.JobCancelled:
            raise
        except Exception as exc:  # ffmpeg 缺失 / 拆解失败 → 有文案时可降级
            code = str(getattr(exc, "code", "DECOMPOSE_FAILED"))
            message = str(getattr(exc, "message", str(exc)))
            next_steps = list(getattr(exc, "next_steps", []) or [])
            allow_fallback = bool(paths.cfg("workspace.allow_text_fallback", True))
            if transcript and allow_fallback:
                warnings.append("视频拆解失败（%s），已降级为纯文案分析" % message)
                decomposition = None
            else:
                raise jobs_mod.JobItemError(
                    code, "视频拆解失败：%s" % message,
                    next_steps=next_steps or ["检查 ffmpeg 是否可用", "或在同目录提供 .txt/.srt 文案后重试"])
        if transcript is None:
            try:
                sibling_visual = _load_sibling_features(pid, rel)
                if sibling_visual:
                    visual.update(sibling_visual)
                    warnings.append("已使用同目录 features.json 画面特征")
            except Exception:
                pass
            # v1.2 兜底（Lead 修复）：只有 mp4、没有口播文案时，按拆解结构生成占位文案，
            # 保证内容模型（v1/v2）可运行并给出低置信结果，而不是整条失败。
            synthetic = _synthetic_transcript(decomposition, duration_s)
            if synthetic:
                transcript = synthetic
                transcript_source = "synthetic:decomposition"
                warnings.append("未找到口播文案：已按拆解结构生成占位文案做低置信评估；"
                                "建议在同目录补充 .txt/.srt 文案后重试，结果会更可靠")
    else:  # 纯文案目标
        target, _ = _resolve_in_videos(pid, rel)
        transcript = _read_text_file(target)
        transcript_source = rel
        visual = _load_sibling_features(pid, rel)
        if not transcript.strip() and not visual:
            raise jobs_mod.JobItemError(
                "NO_TEXT", "文案文件为空且没有画面特征，无法分析",
                next_steps=["补充文案内容", "或同目录放 features.json 画面特征"])
    job.raise_if_cancelled()
    job.update_item(key, status="scoring", stage="scoring", progress=0.55)
    request: Dict[str, Any] = {
        "video_id": re.sub(r"[^A-Za-z0-9_-]", "-", Path(rel).stem)[:60] or "video",
        "category_id": _require_project(pid).get("category_id"),
    }
    if decomposition and decomposition.get("job_id"):
        # 让 analyze 附带拆解时间轴/关键帧（报告更完整；项目内仍以 record_analysis 的
        # 持久化 decomposition.json 为准，临时 job 帧 URL 不会出现在最终 UI 数据里）
        request["decompose_job_id"] = decomposition.get("job_id")
    if transcript:
        request["transcript"] = transcript
    if duration_s:
        request["duration_s"] = duration_s
    if visual:
        request["visual"] = visual
    try:
        result = skill_bridge.analyze(request)
    except jobs_mod.JobCancelled:
        raise
    except Exception as exc:
        raise jobs_mod.JobItemError(
            str(getattr(exc, "code", "ANALYZE_FAILED")),
            "内容评分失败：%s" % str(getattr(exc, "message", str(exc))),
            next_steps=list(getattr(exc, "next_steps", []) or []) or ["检查文案格式后重试"])
    data = (result or {}).get("data") if isinstance(result, dict) else None
    if not isinstance(data, dict) or not data:
        raise jobs_mod.JobItemError("ANALYZE_EMPTY", "分析没有返回结果",
                                    next_steps=["重试", "查看服务端日志"])
    job.raise_if_cancelled()
    try:
        record_analysis(pid, rel, data, decomposition=decomposition,
                        extra={"job_id": job.id, "transcript_source": transcript_source,
                               "warnings": warnings})
    except WorkspaceError as exc:
        raise jobs_mod.JobItemError(exc.code, exc.message, exc.next_steps)
    summary = jobs_mod.item_analysis_summary(data)
    summary["warnings"] = warnings
    return summary


def _dispatch_runner(item: Dict[str, Any], job: jobs_mod.Job) -> Dict[str, Any]:
    runner = _ITEM_RUNNER or _default_item_runner
    return runner(item, job)


def _on_job_finish(job: jobs_mod.Job) -> None:
    """任务结束回调：把失败项同步到项目状态（成功项由 runner 落盘）。"""
    pid = str(job.project_id or "")
    if not pid:
        return
    try:
        snapshot = job.snapshot(detail=True)
    except Exception:
        return
    for item in snapshot.get("items") or []:
        status = item.get("status")
        rel = str(item.get("path") or "")
        if not rel:
            continue
        if status == "failed":
            record_failure(pid, rel, item.get("error") or {"code": "ANALYSIS_FAILED",
                                                           "message": "分析失败"},
                           job_id=job.id)
        elif status == "cancelled":
            record_failure(pid, rel, {"code": "CANCELLED", "message": "任务被取消",
                                      "next_steps": ["重新发起分析"]}, job_id=job.id)
    try:
        with _lock_for(pid):
            project = _require_project(pid)
            _write_project(pid, project)
    except Exception:
        pass


def start_analysis(project_id: str, paths_in: Any = None, analyze_all: bool = False,
                   retry_failed: bool = False, force: bool = False) -> Dict[str, Any]:
    """POST /api/projects/{id}/analyze：创建后台批量分析任务。"""
    pid = _validate_project_id(project_id)
    project = _require_project(pid)
    active = get_queue().active_for_project(pid)
    if active and not force:
        raise WorkspaceError(
            "JOB_ALREADY_RUNNING", "该项目已有进行中的分析任务",
            http_status=409,
            next_steps=["等待当前任务完成（GET /api/jobs/{job_id} 查看进度）",
                        "或设置 force=true 再启动一个任务"],
            details={"job_id": active[0].get("id"), "active": active[:3]})
    targets = _select_targets(pid, paths_in, analyze_all, retry_failed)
    if not targets:
        if retry_failed:
            raise WorkspaceError("NOTHING_TO_RETRY", "没有失败项需要重试", http_status=409,
                                 next_steps=["GET /api/projects/{id}/tree 查看分析状态"])
        raise WorkspaceError(
            "NO_ANALYZABLE_FILES", "项目里没有可分析的文件",
            http_status=400,
            next_steps=["拖入 mp4 视频，或独立的 txt/srt 文案文件",
                        "支持 mp4/mov/m4v/webm/avi 与 txt/srt"])
    with _lock_for(pid):
        state = _read_state(pid)
        for target in targets:
            item = _state_item(state, target["path"])
            item.setdefault("kind", target["kind"])
            item["analysis_status"] = item.get("analysis_status") or "pending"
            item["updated_at"] = _now_iso()
        _write_state(pid, state)
    job = get_queue().submit(
        kind="project_analyze",
        items=targets,
        runner=_dispatch_runner,
        project_id=pid,
        project_name=str(project.get("name") or pid),
        meta={"project_id": pid, "total_targets": len(targets),
              "retry_failed": bool(retry_failed)},
        on_finish=_on_job_finish,
    )
    snapshot = job.snapshot(detail=True)
    return {
        "job_id": job.id,
        "project_id": pid,
        "total": snapshot.get("total"),
        "status": snapshot.get("status"),
        "items": [{"path": item["path"], "name": item.get("name"),
                   "status": item.get("status")} for item in snapshot.get("items") or []],
        "job": snapshot,
    }


# ---------------------------------------------------------------------------
# 节点重命名 / 删除
# ---------------------------------------------------------------------------
def _rekey_state_entries(state: Dict[str, Any], old_rel: str, new_rel: str) -> None:
    items = state.get("items") or {}
    if old_rel not in items and not any(str(key).startswith(old_rel + "/") for key in items):
        return
    rows = []
    for key in list(items.keys()):
        if key == old_rel:
            rows.append((new_rel, items.pop(key)))
        elif str(key).startswith(old_rel + "/"):
            rows.append((new_rel + str(key)[len(old_rel):], items.pop(key)))
    for key, value in rows:
        items[key] = value


def rename_node(project_id: str, rel_path: str, new_name: Any) -> Dict[str, Any]:
    pid = _validate_project_id(project_id)
    _require_project(pid)
    target, rel = _resolve_in_videos(pid, rel_path)
    name = _sanitize_segment(str(new_name or ""))
    if not name:
        raise WorkspaceError("INVALID_NAME", "新名称为空", http_status=400)
    if "." not in name and _kind_of(rel) not in ("other",):
        name = name + Path(rel).suffix
    parent_rel = str(Path(rel).parent.as_posix())
    parent_rel = "" if parent_rel == "." else parent_rel
    new_rel = (parent_rel + "/" + name).lstrip("/")
    new_target, new_rel = _resolve_in_videos(pid, new_rel, must_exist=False)
    if new_target.exists():
        raise WorkspaceError("NAME_CONFLICT", "目标名称已存在：%s" % name, http_status=409,
                             next_steps=["换一个名称"])
    with _lock_for(pid):
        try:
            target.rename(new_target)
        except OSError as exc:
            raise WorkspaceError("RENAME_FAILED", "重命名失败：%s" % exc, http_status=500)
        state = _read_state(pid)
        old_key = analysis_key(rel)
        new_key = analysis_key(new_rel)
        if old_key != new_key:
            old_analysis = _project_dir(pid) / "analysis" / old_key
            new_analysis = _project_dir(pid) / "analysis" / new_key
            if old_analysis.is_dir():
                try:
                    old_analysis.rename(new_analysis)
                except OSError:
                    pass
        _rekey_state_entries(state, rel, new_rel)
        _write_state(pid, state)
        project = _require_project(pid)
        _write_project(pid, project)
    return {"old_path": rel, "new_path": new_rel, "name": name,
            "url": _asset_url(pid, new_rel)}


def delete_nodes(project_id: str, rel_paths: Iterable[Any]) -> Dict[str, Any]:
    pid = _validate_project_id(project_id)
    _require_project(pid)
    if isinstance(rel_paths, str):
        rel_paths = [rel_paths]
    deleted: List[str] = []
    errors: List[Dict[str, Any]] = []
    with _lock_for(pid):
        state = _read_state(pid)
        for raw in list(rel_paths or [])[:200]:
            try:
                rel = sanitize_rel_path(raw)
                target, rel = _resolve_in_videos(pid, rel)
                if target.is_dir():
                    shutil.rmtree(str(target), ignore_errors=False)
                else:
                    target.unlink()
                # 清理分析产物与状态
                keys = [key for key in (state.get("items") or {})
                        if key == rel or str(key).startswith(rel + "/")]
                for key in keys:
                    analysis_dir = _project_dir(pid) / "analysis" / analysis_key(key)
                    shutil.rmtree(str(analysis_dir), ignore_errors=True)
                    (state.get("items") or {}).pop(key, None)
                deleted.append(rel)
            except WorkspaceError as exc:
                errors.append({"path": str(raw), "code": exc.code, "message": exc.message})
            except OSError as exc:
                errors.append({"path": str(raw), "code": "DELETE_FAILED", "message": str(exc)})
        _write_state(pid, state)
        project = _require_project(pid)
        _write_project(pid, project)
    if not deleted and errors:
        raise WorkspaceError("DELETE_FAILED", "删除失败：%s" % (errors[0].get("message") or ""),
                             http_status=400, details={"errors": errors})
    return {"deleted": deleted, "errors": errors,
            "stats": _project_stats(pid)["stats"]}


# ---------------------------------------------------------------------------
# HTTP 辅助
# ---------------------------------------------------------------------------
def _ok(data: Any, **extra: Any) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"ok": True, "data": data}
    payload.update(extra)
    return payload


def _json_limit() -> int:
    try:
        return int(float(paths.cfg("server.max_json_mb", 4) or 4) * 1024 * 1024)
    except (TypeError, ValueError):
        return 4 * 1024 * 1024


def _read_request_json(req: Any) -> Dict[str, Any]:
    """读取并校验 POST 请求 JSON（与文件 `_read_json` 区分，避免同名覆盖）。"""
    try:
        data = req.json(limit=_json_limit())
    except TypeError:
        data = req.json()
    except WorkspaceError:
        raise
    except Exception as exc:
        raise WorkspaceError("INVALID_JSON", "请求 JSON 解析失败：%s" % exc, http_status=400,
                             next_steps=["确认 Content-Type: application/json", "检查 JSON 格式"])
    if not isinstance(data, dict):
        raise WorkspaceError("INVALID_JSON", "请求 JSON 顶层必须是对象", http_status=400)
    return data


def _handler(fn: Callable[[Any], Any]) -> Callable[[Any], Any]:
    def wrapper(req: Any) -> Any:
        try:
            return fn(req)
        except WorkspaceError as exc:
            return exc.http_status, exc.to_dict()
        except jobs_mod.JobError as exc:
            return exc.http_status, exc.to_dict()
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as exc:  # pragma: no cover - 兜底
            traceback.print_exc()
            return 500, {"ok": False, "code": "INTERNAL_ERROR",
                         "message": "工作区内部错误：%s" % exc,
                         "next_steps": ["查看服务端日志", "稍后重试"]}
    wrapper.__name__ = getattr(fn, "__name__", "handler")
    wrapper.__doc__ = getattr(fn, "__doc__", None)
    return wrapper


def _send_bytes(req: Any, status: int, body: bytes, content_type: str,
                extra_headers: Optional[Dict[str, str]] = None) -> None:
    handler = req.handler
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    for key, value in (extra_headers or {}).items():
        handler.send_header(key, value)
    handler.end_headers()
    if getattr(handler, "command", "GET") != "HEAD":
        try:
            handler.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


_STATIC_MIME = {
    ".mp4": "video/mp4", ".mov": "video/quicktime", ".m4v": "video/x-m4v",
    ".webm": "video/webm", ".avi": "video/x-msvideo",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".json": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8", ".srt": "text/plain; charset=utf-8",
    ".html": "text/html; charset=utf-8", ".md": "text/markdown; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".js": "application/javascript; charset=utf-8",
}


def _content_type_for(path: Path) -> str:
    return (_STATIC_MIME.get(path.suffix.lower())
            or mimetypes.guess_type(str(path))[0]
            or "application/octet-stream")


def _fallback_send_file(req: Any, path: Path, download: bool = False) -> None:
    """server.py 未提供 ``_send_file`` 时的兜底静态服务（含 Range）。"""
    handler = req.handler
    try:
        size = path.stat().st_size
    except OSError:
        raise WorkspaceError("READ_FAILED", "文件读取失败", http_status=500)
    content_type = _content_type_for(path)
    range_header = _header(req, "Range")
    start = 0
    end = size - 1
    partial = False
    if range_header.startswith("bytes="):
        spec = range_header[len("bytes="):].split(",")[0].strip()
        try:
            if spec.startswith("-"):
                start = max(0, size - int(spec[1:]))
            else:
                parts = spec.split("-")
                start = int(parts[0] or 0)
                if len(parts) > 1 and parts[1]:
                    end = min(size - 1, int(parts[1]))
        except (ValueError, IndexError):
            start, end, partial = 0, size - 1, False
        if start >= size or start > end:
            handler.send_response(416)
            handler.send_header("Content-Range", "bytes */%d" % size)
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
        partial = True
    length = end - start + 1
    handler.send_response(206 if partial else 200)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(length))
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Cache-Control", "private, max-age=0")
    handler.send_header("X-Content-Type-Options", "nosniff")
    if partial:
        handler.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
    disposition = "attachment" if download else "inline"
    handler.send_header("Content-Disposition",
                        "%s; filename*=UTF-8''%s" % (disposition, quote(path.name, safe="")))
    handler.end_headers()
    if getattr(handler, "command", "GET") == "HEAD":
        return
    try:
        with open(path, "rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(262144, remaining))
                if not chunk:
                    break
                handler.wfile.write(chunk)
                remaining -= len(chunk)
    except (BrokenPipeError, ConnectionResetError):
        pass


def _serve_file(req: Any, path: Path, download: bool = False) -> None:
    handler = req.handler
    sender = getattr(handler, "_send_file", None)
    if callable(sender) and not download:
        try:
            sender(path)
            return None
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception:
            pass  # 退回自带实现
    _fallback_send_file(req, path, download=download)
    return None


# ---------------------------------------------------------------------------
# HTTP handlers
# ---------------------------------------------------------------------------
@_handler
def _h_list_projects(req: Any) -> Dict[str, Any]:
    mode = mode_of(req)
    return _ok(list_projects(include_internal=(mode == PROVIDER_MODE), mode=mode))


@_handler
def _h_create_project(req: Any) -> Any:
    body = _read_request_json(req)
    project = create_project(body.get("name") or body.get("project_name"),
                             body.get("category_id"), body.get("note"))
    return 201, _ok(project)


@_handler
def _h_get_project(req: Any) -> Dict[str, Any]:
    data = project_summary(_param(req, "project_id"))
    data["mode"] = mode_of(req)
    return _ok(data)


@_handler
def _h_update_project(req: Any) -> Dict[str, Any]:
    pid = _param(req, "project_id")
    body = _read_request_json(req)
    action = str(body.get("action") or "update").lower()
    if action not in ("update", "rename", "edit"):
        raise WorkspaceError("UNKNOWN_ACTION", "不支持的操作：%s" % action, http_status=400,
                             next_steps=["POST /api/projects/{id} {action:'update', name:...}"])
    return _ok(update_project(pid, name=body.get("name"),
                              category_id=body.get("category_id"), note=body.get("note")))


@_handler
def _h_delete_project(req: Any) -> Dict[str, Any]:
    return _ok(delete_project(_param(req, "project_id")))


@_handler
def _h_delete_project_action(req: Any) -> Dict[str, Any]:
    return _ok(delete_project(_param(req, "project_id")))


@_handler
def _h_upload(req: Any) -> Any:
    pid = _param(req, "project_id")
    rel_raw = _q(req, "path") or _param(req, "path") or _header(req, "X-Rel-Path") \
        or _header(req, "X-Filename") or _q(req, "filename") or ""
    overwrite = _is_truthy(_header(req, "X-Overwrite")) or _is_truthy(_q(req, "overwrite"))
    script_id = _header(req, "X-Script-Id") or _q(req, "script_id") or ""
    auto_analyze = _is_truthy(_header(req, "X-Auto-Analyze")) \
        or _is_truthy(_q(req, "auto_analyze"))
    result = upload_file(pid, rel_raw, req, overwrite=overwrite,
                         script_id=script_id, auto_analyze=auto_analyze)
    # R7：上传即自动生成素材索引（X-Auto-Analyze:1 时后台触发，响应返回 index_status）
    try:
        rel_path = str(result.get("path") or "")
        if auto_analyze and rel_path and _kind_of(rel_path) in ("video", "text"):
            _mark_index_status(pid, rel_path, "indexing")
            _spawn_auto_index(pid, rel_path)
            result["index_status"] = "indexing"
            result["auto_index"] = {"triggered": True, "status": "indexing",
                                    "video_id": None, "material_index_url": None}
        # 同目录 txt/srt/keyframes 晚到：触发该目录视频索引后台重建（吸收旁注与外部关键帧）
        if rel_path and _kind_of(rel_path) not in ("video",) and \
                Path(rel_path).suffix.lower() in SIDECAR_SUFFIXES:
            _schedule_index_rebuild(pid, rel_path)
            result["sidecar_upload"] = {"index_rebuild_scheduled": True}
    except Exception:
        pass
    return 201 if not result.get("duplicate") else 200, _ok(result)


@_handler
def _h_tree(req: Any) -> Dict[str, Any]:
    include_analysis = str(_q(req, "include_analysis", "1")).lower() not in ("0", "false", "no")
    return _ok(get_tree(_param(req, "project_id"), include_analysis=include_analysis))


@_handler
def _h_item(req: Any) -> Dict[str, Any]:
    rel = _q(req, "path") or _q(req, "file") or ""
    if not rel:
        raise WorkspaceError("MISSING_PATH", "需要 path 查询参数", http_status=400,
                             next_steps=["GET /api/projects/{id}/item?path=场次A/1.mp4"])
    return _ok(get_item(_param(req, "project_id"), rel))


@_handler
def _h_report(req: Any) -> Any:
    rel = _q(req, "path") or ""
    if not rel:
        raise WorkspaceError("MISSING_PATH", "需要 path 查询参数", http_status=400,
                             next_steps=["GET /api/projects/{id}/report?path=场次A/1.mp4&format=html",
                                         "GET /api/projects/{id}/tree 查看文件路径"])
    fmt = _q(req, "format", "html")
    content, content_type, filename = read_report(_param(req, "project_id"), rel, fmt)
    body = content.encode("utf-8", errors="replace")
    headers = {
        "Content-Security-Policy": "script-src 'none'; object-src 'none'; base-uri 'none'",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "inline; filename*=UTF-8''%s" % quote(filename, safe=""),
    }
    _send_bytes(req, 200, body, content_type, headers)
    return None


@_handler
def _h_asset(req: Any) -> Any:
    pid = _param(req, "project_id")
    rel = _q(req, "path") or ""
    if not rel:
        raise WorkspaceError("MISSING_PATH", "需要 path 查询参数", http_status=400,
                             next_steps=["在查询参数带 path=videos/<相对路径>（URL encode），例如 ?path=videos/场次A/1.mp4",
                                         "GET /api/projects/{id}/tree 查看可播放的视频/关键帧路径",
                                         "视频地址格式：/api/projects/{id}/asset?path=videos/<相对路径>"])
    target, _ = _resolve_asset(pid, rel)
    return _serve_file(req, target, download=_is_truthy(_q(req, "download")))


@_handler
def _h_file(req: Any) -> Any:
    pid = _q(req, "project") or _q(req, "project_id") or ""
    ipid = _param(req, "project_id") or ""
    if not pid and ipid:
        pid = ipid
    if not pid:
        raise WorkspaceError("MISSING_PROJECT", "需要 project 查询参数", http_status=400,
                             next_steps=["GET /api/files?project={project_id}&path=场次A/1.mp4"])
    rel = _q(req, "path") or _param(req, "path") or ""
    if not rel:
        raise WorkspaceError("MISSING_PATH", "需要 path 查询参数", http_status=400,
                             next_steps=["GET /api/files?project={project_id}&path=videos/场次A/1.mp4",
                                         "GET /api/projects/{id}/tree 查看文件路径"])
    target, _ = _resolve_in_videos(pid, rel)
    return _serve_file(req, target, download=_is_truthy(_q(req, "download")))


@_handler
def _h_analyze(req: Any) -> Any:
    pid = _param(req, "project_id")
    body = _read_request_json(req)
    paths_in = body.get("paths") or body.get("video_keys") or body.get("files")
    if paths_in is not None and not isinstance(paths_in, list):
        raise WorkspaceError("INVALID_PATHS", "paths 必须是数组", http_status=400)
    analyze_all = bool(body.get("all") or body.get("analyze_all")
                       or (not paths_in and not body.get("retry_failed")))
    result = start_analysis(
        pid,
        paths_in=paths_in,
        analyze_all=analyze_all,
        retry_failed=bool(body.get("retry_failed")),
        force=bool(body.get("force")),
    )
    return 202, _ok(result)


@_handler
def _h_rename(req: Any) -> Dict[str, Any]:
    pid = _param(req, "project_id")
    body = _read_request_json(req)
    rel = body.get("path") or body.get("from")
    new_name = body.get("new_name") or body.get("name") or body.get("to")
    if not rel or not new_name:
        raise WorkspaceError("MISSING_FIELDS", "需要 path 与 new_name", http_status=400,
                             next_steps=["POST {path:'场次A/1.mp4', new_name:'新名字.mp4'}"])
    return _ok(rename_node(pid, rel, new_name))


@_handler
def _h_delete_node(req: Any) -> Dict[str, Any]:
    pid = _param(req, "project_id")
    body = _read_request_json(req)
    rels = body.get("paths") or body.get("path") or body.get("files")
    if not rels:
        raise WorkspaceError("MISSING_FIELDS", "需要 path 或 paths", http_status=400)
    return _ok(delete_nodes(pid, rels))


@_handler
def _h_project_jobs(req: Any) -> Dict[str, Any]:
    """单个项目的任务历史（前端 job 历史/进度恢复用）。"""
    pid = _param(req, "project_id")
    _require_project(pid)
    try:
        limit = int(_q(req, "limit", "20") or 20)
    except ValueError:
        limit = 20
    rows = get_queue().list(project_id=pid, limit=limit)
    return _ok({"jobs": rows, "total": len(rows), "project_id": pid})


@_handler
def _h_jobs_list(req: Any) -> Dict[str, Any]:
    project_id = _q(req, "project") or _q(req, "project_id")
    try:
        limit = int(_q(req, "limit", "20") or 20)
    except ValueError:
        limit = 20
    rows = get_queue().list(project_id=project_id, limit=limit)
    return _ok({"jobs": rows, "total": len(rows)})


@_handler
def _h_job_get(req: Any) -> Dict[str, Any]:
    job_id = _param(req, "job_id")
    include_logs = _is_truthy(_q(req, "logs"))
    detail = str(_q(req, "detail", "1")).lower() not in ("0", "false", "no", "summary")
    snapshot = get_queue().get(job_id, detail=detail)
    if snapshot is None:
        raise WorkspaceError("JOB_NOT_FOUND", "任务不存在或已过期", http_status=404,
                             next_steps=["GET /api/jobs 查看最近任务", "重新发起分析"])
    if include_logs and not snapshot.get("logs"):
        full = get_queue().get(job_id, detail=True) or {}
        snapshot["logs"] = full.get("logs") or []
    return _ok(snapshot)


@_handler
def _h_job_retry(req: Any) -> Dict[str, Any]:
    job_id = _param(req, "job_id")
    try:
        body = _read_request_json(req) if _header(req, "Content-Length") not in ("", "0") else {}
    except WorkspaceError:
        body = {}
    keys = body.get("paths") or body.get("keys")
    if keys is not None and not isinstance(keys, list):
        raise WorkspaceError("INVALID_KEYS", "paths 必须是数组", http_status=400)
    return _ok(get_queue().retry(job_id, keys=keys))


@_handler
def _h_job_cancel(req: Any) -> Dict[str, Any]:
    return _ok(get_queue().cancel(_param(req, "job_id")))


@_handler
def _h_workspace_info(req: Any) -> Dict[str, Any]:
    try:
        jobs_total = len(get_queue().list(limit=100))
    except Exception:
        jobs_total = 0
    mode = mode_of(req)
    projects = list_projects(include_internal=(mode == PROVIDER_MODE), mode=mode)
    payload: Dict[str, Any] = {
        "ready": True,
        "schema_version": SCHEMA_VERSION,
        "mode": mode,
        "projects": projects.get("total", 0),
        "jobs": jobs_total,
        "limits": projects.get("limits"),
        "capabilities": ["projects", "files", "tree", "analyze", "jobs", "assets", "report",
                         "script_videos"],
        "generated_at": _now_iso(),
    }
    if mode == PROVIDER_MODE:
        payload["userdata"] = "product/userdata"
        payload["default_project"] = _default_project_name()
    return _ok(payload)


@_handler
def _h_script_videos_list(req: Any) -> Dict[str, Any]:
    pid = _param(req, "project_id")
    include_script = _is_truthy(_q(req, "include_script"))
    rows = list_script_videos(pid, include_script=include_script)
    return _ok({"videos": rows, "total": len(rows), "project_id": pid,
                "mode": mode_of(req)})


@_handler
def _h_script_videos_create(req: Any) -> Any:
    body = _read_request_json(req)
    pid = _param(req, "project_id") or body.get("project_id") or None
    script = body.get("script") if isinstance(body.get("script"), dict) else {}
    if not script and isinstance(body.get("script_json"), dict):
        script = body["script_json"]
    brief = body.get("brief")
    title = body.get("title")
    script_id = body.get("script_id")
    if not script and not title and not script_id:
        raise WorkspaceError("MISSING_SCRIPT", "缺少脚本内容", http_status=400,
                             next_steps=["POST {script:{meta:{title:...},timeline:[...]}}",
                                         "或传 {title:'脚本标题'} 仅建一条待拍摄占位"])
    result = create_script_video(project_id=pid, script=script, brief=brief,
                                 title=title, script_id=script_id)
    result["mode"] = mode_of(req)
    return 201, _ok(result)


# ---------------------------------------------------------------------------
# 路由注册（product-backend 的插件 Router 契约）
# ---------------------------------------------------------------------------
def register_routes(router: Any) -> None:
    """把工作区路由注册到 server 的 Router（见 api_contract.md）。"""
    if router is None or not hasattr(router, "add"):
        raise WorkspaceError("BAD_ROUTER", "register_routes 需要带 add(method, pattern, handler) 的 router",
                             http_status=500)
    routes: List[Tuple[str, str, Callable[[Any], Any]]] = [
        ("GET", "/api/workspace", _h_workspace_info),
        ("POST", "/api/workspace/script-videos", _h_script_videos_create),
        ("GET", "/api/projects", _h_list_projects),
        ("POST", "/api/projects", _h_create_project),
        ("GET", "/api/projects/{project_id}", _h_get_project),
        ("POST", "/api/projects/{project_id}", _h_update_project),
        ("DELETE", "/api/projects/{project_id}", _h_delete_project),
        ("POST", "/api/projects/{project_id}/delete", _h_delete_project_action),
        ("POST", "/api/projects/{project_id}/files", _h_upload),
        ("GET", "/api/projects/{project_id}/tree", _h_tree),
        ("GET", "/api/projects/{project_id}/jobs", _h_project_jobs),
        ("POST", "/api/projects/{project_id}/script-videos", _h_script_videos_create),
        ("GET", "/api/projects/{project_id}/script-videos", _h_script_videos_list),
        ("GET", "/api/projects/{project_id}/item", _h_item),
        ("GET", "/api/projects/{project_id}/report", _h_report),
        ("GET", "/api/projects/{project_id}/asset", _h_asset),
        ("POST", "/api/projects/{project_id}/analyze", _h_analyze),
        ("POST", "/api/projects/{project_id}/rename", _h_rename),
        ("POST", "/api/projects/{project_id}/delete-node", _h_delete_node),
        ("GET", "/api/jobs", _h_jobs_list),
        ("GET", "/api/jobs/{job_id}", _h_job_get),
        ("POST", "/api/jobs/{job_id}/retry", _h_job_retry),
        ("POST", "/api/jobs/{job_id}/cancel", _h_job_cancel),
        ("GET", "/api/files", _h_file),
    ]
    for method, pattern, handler in routes:
        router.add(method, pattern, handler)


def available() -> bool:
    """模块可用性（供 server 的 capabilities 探测）。"""
    return True
