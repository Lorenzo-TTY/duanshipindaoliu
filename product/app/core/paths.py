# -*- coding: utf-8 -*-
"""内置路径与运行环境解析。

设计约束（见 work/product_design/product_architecture.md §三/§六）：
- 所有路径都相对 **product 根目录**（`deliverables/product/`）解析，不依赖当前工作目录；
- 不写死本机绝对路径：ffmpeg / skill 解释器通过「配置 → 环境变量 → PATH 探测」发现；
- 产品运行时 skill 只来自 `app/skill/`（内置副本），**不读取任何外部 skill 目录**；
- 临时/缓存目录统一落在系统 temp 下，进程退出/过期自动清理。
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# 目录常量（相对 product 根）
# ---------------------------------------------------------------------------
CORE_DIR = Path(__file__).resolve().parent
APP_DIR = CORE_DIR.parent
PRODUCT_ROOT = APP_DIR.parent

SKILL_DIR = APP_DIR / "skill"
SKILL_SCRIPTS_DIR = SKILL_DIR / "scripts"
SKILL_CONFIG_DIR = SKILL_DIR / "config"
SKILL_ASSETS_DIR = SKILL_DIR / "assets"
SKILL_EXAMPLES_DIR = SKILL_ASSETS_DIR / "examples"
SKILL_OUTPUTS_V1_DIR = SKILL_DIR / "examples" / "outputs"
SKILL_OUTPUTS_V2_DIR = SKILL_DIR / "examples" / "outputs_v2"
SKILL_EVALS_DIR = SKILL_DIR / "evals"
SKILL_TESTS_DIR = SKILL_DIR / "tests"
SKILL_VERSION_FILE = SKILL_DIR / "VERSION"

WEB_DIR = APP_DIR / "web"
DATA_DIR = PRODUCT_ROOT / "data"
DATA_ASSETS_DIR = DATA_DIR / "assets"
CONFIG_DIR = PRODUCT_ROOT / "config"
DOCS_DIR = PRODUCT_ROOT / "docs"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "product.json"


def _userdata_root() -> Path:
    """用户数据根目录：env PRODUCT_USERDATA > config userdata.root > product/userdata。"""
    env_root = os.environ.get("PRODUCT_USERDATA")
    raw = str(env_root or cfg("userdata.root", "userdata") or "userdata").strip()
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = PRODUCT_ROOT / candidate
    return candidate


def userdata_dir() -> Path:
    return _userdata_root()


def userdata_projects_dir() -> Path:
    return _userdata_root() / "projects"


def userdata_jobs_dir() -> Path:
    return _userdata_root() / "jobs"


def userdata_briefs_dir() -> Path:
    return _userdata_root() / "briefs"


def userdata_scripts_dir() -> Path:
    return _userdata_root() / "scripts"


def userdata_diagnoses_dir() -> Path:
    return _userdata_root() / "diagnoses"


def userdata_chats_dir() -> Path:
    return _userdata_root() / "chats"


def userdata_media_dir() -> Path:
    """内置示例视频目录（随产品交付 2 条样例：data/media/<fid>.mp4）。"""
    return PRODUCT_ROOT / "data" / "media"


def ensure_userdata() -> Path:
    """确保 userdata 目录存在（项目工作区/量表/脚本/诊断运行时目录，交付包内应为空/不存在）。"""
    root = _userdata_root()
    (root / "projects").mkdir(parents=True, exist_ok=True)
    (root / "jobs").mkdir(parents=True, exist_ok=True)
    (root / "briefs").mkdir(parents=True, exist_ok=True)
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "diagnoses").mkdir(parents=True, exist_ok=True)
    (root / "chats").mkdir(parents=True, exist_ok=True)
    return root


def userdata_stats() -> Dict[str, Any]:
    root = _userdata_root()
    files = 0
    size = 0
    if root.is_dir():
        for path in root.rglob("*"):
            if path.is_file():
                files += 1
                try:
                    size += path.stat().st_size
                except OSError:
                    pass
    projects = root / "projects"
    count = len([p for p in projects.iterdir() if p.is_dir()]) if projects.is_dir() else 0
    # 不向外暴露本机绝对路径（外部/自定义 userdata 根只给标记）
    if is_relative_to(root, PRODUCT_ROOT):
        root_label = root.relative_to(PRODUCT_ROOT).as_posix()
    else:
        root_label = "<configured-userdata>"
    return {"root": root_label, "exists": root.is_dir(), "projects": count,
            "files": files, "size_mb": round(size / 1024 / 1024, 2)}



# 运行时缓存（上传的 mp4、拆解帧、skill 临时产物）放在系统 temp，不污染产品目录
RUNTIME_DIR = Path(tempfile.gettempdir()) / "liveflow-quant-studio"
RUNTIME_JOB_TTL_S = 2 * 3600

_LOCK = threading.Lock()
_CONFIG_CACHE: Optional[Dict[str, Any]] = None
_SKILL_PY_CACHE: Optional[Dict[str, Any]] = None
_FFMPEG_CACHE: Optional[Dict[str, Any]] = None

APP_NAME = "LIVEFLOW Quant Studio"
APP_VERSION = "3.4.0"

# 配置文件缺失时的安全默认值（纯占位，不含任何密钥）
DEFAULT_CONFIG: Dict[str, Any] = {
    "app": {"name": APP_NAME, "version": APP_VERSION},
    "server": {
        "host": "127.0.0.1",
        "port": 8787,
        "port_retries": 10,
        "open_browser": True,
        "max_json_mb": 4,
        "max_upload_mb": 300,
    },
    "skill": {
        "python": "",
        "timeout_s": 120,
        "category_id": "beauty_base",
        "probe_numpy_pillow": True,
    },
    "ffmpeg": "",
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
        "timeout_s": 60,
        "api_key": "",
    },
    "features": {"chat": True, "decompose": True, "indicators": True},
}


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
def _deep_merge(base: Dict[str, Any], extra: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(refresh: bool = False) -> Dict[str, Any]:
    """加载 config/product.json（缺失/损坏时回退默认值）。"""
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None and not refresh:
        return _CONFIG_CACHE
    config = dict(DEFAULT_CONFIG)
    path = DEFAULT_CONFIG_PATH
    env_path = os.environ.get("PRODUCT_CONFIG")
    if env_path:
        candidate = Path(env_path)
        if not candidate.is_absolute():
            candidate = PRODUCT_ROOT / candidate
        if candidate.is_file():
            path = candidate
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                config = _deep_merge(config, loaded)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            pass  # 配置损坏 → 用默认值，服务不应因此起不来
    _CONFIG_CACHE = config
    return config


def cfg(dotted: str, default: Any = None) -> Any:
    """按 `server.port` 这样的点路径读取配置。"""
    cur: Any = load_config()
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur if cur is not None else default


# ---------------------------------------------------------------------------
# 版本
# ---------------------------------------------------------------------------
def skill_version() -> str:
    try:
        return SKILL_VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def app_version() -> str:
    return str(cfg("app.version", APP_VERSION) or APP_VERSION)


def skill_available() -> bool:
    return (SKILL_SCRIPTS_DIR / "pipeline.py").is_file()


# ---------------------------------------------------------------------------
# ffmpeg 探测（不写死路径：显式配置 → 环境变量 → skill config candidates → PATH）
# ---------------------------------------------------------------------------
def _as_command(value: str) -> List[str]:
    value = str(value or "").strip()
    if not value:
        return []
    try:
        return shlex.split(value, posix=(os.name != "nt"))
    except ValueError:
        return [value]


def resolve_ffmpeg(refresh: bool = False) -> Optional[str]:
    """返回可用 ffmpeg 可执行文件；找不到返回 None。"""
    global _FFMPEG_CACHE
    if _FFMPEG_CACHE is not None and not refresh:
        return _FFMPEG_CACHE.get("path")
    candidates: List[str] = []
    env_path = os.environ.get("FFMPEG_PATH") or os.environ.get("PRODUCT_FFMPEG")
    if env_path:
        candidates.extend(_as_command(env_path))
    conf_path = cfg("ffmpeg", "")
    if conf_path:
        candidates.extend(_as_command(conf_path))
    # 内置 skill 的候选列表（vendored 副本已去除本机示例路径，只剩通用候选）
    try:
        conf = load_skill_yaml("config/video_decompose.yaml") or {}
        for item in ((conf.get("ffmpeg") or {}).get("candidates") or []):
            candidates.append(str(item))
    except Exception:
        pass
    candidates.extend(["ffmpeg", "ffmpeg.exe"])
    found: Optional[str] = None
    seen = set()
    for cand in candidates:
        cand = str(cand).strip().strip('"')
        if not cand or cand in seen or cand.startswith("<"):
            continue
        seen.add(cand)
        if os.path.isabs(cand) or os.sep in cand or (os.altsep and os.altsep in cand):
            p = Path(cand)
            if p.is_file():
                found = str(p)
                break
        else:
            which = shutil.which(cand)
            if which:
                found = which
                break
    _FFMPEG_CACHE = {"path": found}
    return found


def ffmpeg_available() -> bool:
    return resolve_ffmpeg() is not None


# ---------------------------------------------------------------------------
# skill 解释器：优先找「带 numpy+Pillow 的 Python」（自动画面指标需要），否则用当前解释器
# ---------------------------------------------------------------------------
def _probe_python(cmd_prefix: List[str], code: str, timeout: int = 10) -> bool:
    try:
        proc = subprocess.run(
            list(cmd_prefix) + ["-c", code],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _dedupe_cmds(cmds: List[List[str]]) -> List[List[str]]:
    out: List[List[str]] = []
    seen = set()
    for cmd in cmds:
        if not cmd:
            continue
        try:
            resolved = shutil.which(cmd[0]) if not os.path.isabs(cmd[0]) else cmd[0]
        except OSError:
            resolved = cmd[0]
        key = (resolved or cmd[0], tuple(cmd[1:]))
        if key in seen:
            continue
        seen.add(key)
        out.append(list(cmd))
    return out


def resolve_skill_python(refresh: bool = False) -> Dict[str, Any]:
    """选择运行内置 skill 的 Python 解释器（带缓存）。

    返回 {"python": 可执行文件, "prefix": [...], "numpy_pillow": bool, "source": ...}
    """
    global _SKILL_PY_CACHE
    if _SKILL_PY_CACHE is not None and not refresh:
        return dict(_SKILL_PY_CACHE)
    candidates: List[List[str]] = []
    env_py = os.environ.get("PRODUCT_SKILL_PYTHON") or os.environ.get("SKILL_PYTHON")
    if env_py:
        candidates.append(_as_command(env_py))
    conf_py = str(cfg("skill.python", "") or "").strip()
    if conf_py:
        candidates.append(_as_command(conf_py))
    candidates.append([sys.executable])
    if os.name == "nt" and shutil.which("py"):
        candidates.append(["py", "-3"])
    for name in ("python3", "python"):
        which = shutil.which(name)
        if which:
            candidates.append([which])
    candidates = _dedupe_cmds(candidates)

    probe_enabled = bool(cfg("skill.probe_numpy_pillow", True))
    chosen = [sys.executable]
    has_deps = False
    source = "sys.executable"
    if probe_enabled:
        for cmd in candidates:
            if _probe_python(cmd, "import numpy, PIL"):
                chosen = cmd
                has_deps = True
                source = "probe:numpy+Pillow"
                break
    if not has_deps:
        # 退而求其次：验证选定解释器能跑 skill（版本可用即可）
        chosen = [sys.executable]
        source = "sys.executable(no numpy/Pillow)"
    _SKILL_PY_CACHE = {
        "python": chosen[0],
        "prefix": list(chosen),
        "numpy_pillow": has_deps,
        "source": source,
        "version": ".".join(str(x) for x in sys.version_info[:3]),
    }
    return dict(_SKILL_PY_CACHE)


def subprocess_env(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """skill 子进程环境：强制 UTF-8、禁止写 __pycache__（保持产品目录干净）。"""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONPATH", None)
    if extra:
        env.update(extra)
    return env


# ---------------------------------------------------------------------------
# 运行时目录（上传/拆解/临时产物）
# ---------------------------------------------------------------------------
def _safe_name(name: str, default: str = "job") -> str:
    base = Path(str(name or default)).name
    cleaned = "".join(ch for ch in base if ch.isalnum() or ch in "-_.() ").strip()
    cleaned = cleaned.replace(" ", "_")
    if not cleaned or cleaned in (".", ".."):
        cleaned = default
    return cleaned[:80]


def safe_filename(name: str, default: str = "video.mp4") -> str:
    base = _safe_name(name, default)
    if not base.lower().endswith((".mp4", ".mov", ".m4v", ".webm", ".avi")):
        base = (base or "video") + ".mp4"
    return base


def new_job_dir(prefix: str = "job") -> Path:
    cleanup_runtime()
    job = RUNTIME_DIR / _safe_name(prefix, "job") / uuid.uuid4().hex[:12]
    job.mkdir(parents=True, exist_ok=True)
    return job


def job_dir(prefix: str, job_id: str) -> Optional[Path]:
    job_id = _safe_name(job_id, "")
    if not job_id:
        return None
    base = RUNTIME_DIR / _safe_name(prefix, "job") / job_id
    return base if base.is_dir() else None


def cleanup_runtime(max_age_s: int = RUNTIME_JOB_TTL_S) -> int:
    """删除过期的运行时任务目录；返回删除数量。"""
    removed = 0
    if not RUNTIME_DIR.is_dir():
        return removed
    now = time.time()
    for group in RUNTIME_DIR.iterdir():
        if not group.is_dir():
            continue
        for job in group.iterdir():
            try:
                age = now - job.stat().st_mtime
            except OSError:
                continue
            if age > max_age_s:
                shutil.rmtree(job, ignore_errors=True)
                removed += 1
    return removed


def remove_tree(path: Optional[Path]) -> None:
    if path is None:
        return
    try:
        if Path(path).is_dir():
            shutil.rmtree(path, ignore_errors=True)
        elif Path(path).exists():
            Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def is_relative_to(path: Path, base: Path) -> bool:
    """Python 3.8 兼容的 path 是否位于 base 之下（防路径穿越）。"""
    try:
        path.resolve().relative_to(base.resolve())
        return True
    except (ValueError, OSError):
        return False


# ---------------------------------------------------------------------------
# 内置 skill 的只读配置解析（复用 app/skill 内的 YAML 解析器，零第三方依赖）
# ---------------------------------------------------------------------------
_SKILL_YAML_MODULE: Any = None
_SKILL_YAML_LOCK = threading.Lock()


def _skill_yaml():
    global _SKILL_YAML_MODULE
    if _SKILL_YAML_MODULE is not None:
        return _SKILL_YAML_MODULE
    with _SKILL_YAML_LOCK:
        if _SKILL_YAML_MODULE is not None:
            return _SKILL_YAML_MODULE
        import importlib.util

        path = SKILL_SCRIPTS_DIR / "_yaml.py"
        if not path.is_file():
            raise FileNotFoundError(f"内置 skill 缺少 YAML 解析器：{path}")
        spec = importlib.util.spec_from_file_location("_builtin_skill_yaml", str(path))
        module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        _SKILL_YAML_MODULE = module
        return module


def load_skill_yaml(relative_path: str) -> Any:
    """读取 app/skill 内的 YAML 配置（只读，失败抛异常由调用方兜底）。"""
    module = _skill_yaml()
    return module.load_file(str(SKILL_DIR / relative_path))


def load_skill_json(relative_path: str) -> Any:
    path = SKILL_DIR / relative_path
    return json.loads(path.read_text(encoding="utf-8-sig"))


def safe_join(base: Path, relative: str) -> Optional[Path]:
    """把 URL 相对路径安全地拼到 base 下；越界返回 None。"""
    from urllib.parse import unquote

    raw = unquote(str(relative or "")).replace("\\", "/").lstrip("/")
    if not raw or "\x00" in raw:
        return None
    candidate = (base / raw).resolve()
    if not is_relative_to(candidate, base):
        return None
    return candidate
# 兼容别名（product-workspace 等模块按路径常量引用）
# 放在 cfg()/is_relative_to() 定义之后初始化，避免模块导入期前向引用（QA P0 修复）
USERDATA_DIR = _userdata_root()
USERDATA_PROJECTS_DIR = USERDATA_DIR / "projects"
USERDATA_JOBS_DIR = USERDATA_DIR / "jobs"
