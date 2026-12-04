# -*- coding: utf-8 -*-
"""Round6 v3 后端：视频诊断（1:1 绑定视频）/ 版本化记忆 / 对比 / 对话上下文 / 示例媒体。

设计要点（product_v3_redesign.md §3）：
- 每个视频节点一个稳定 ``video_id``（project_id + videos 相对路径派生），诊断按内容指纹
  ``sha256`` 版本化落盘：``userdata/diagnoses/<video_id>/<sha256[:12]>.json``；
  同一路径重传内容 → sha 变化 → 新版本，旧版本保留（记忆）。
- 诊断结果由内置 skill 产出（默认无 Key 亦有结果）；``core.diagnosis_ai``（product-ai 交付）
  可选叠加「人话总结/个性化建议」，失败自动回退本地摘要，永不 500。
- ``/api/compare`` 对比最新 vs 上一版：分数差、已修复/新增问题、旧建议跟进状态。
- ``/api/chat`` 由本模块拼装上下文（视频/诊断/对比/历史摘要）后交给 ``core.deepseek.chat``；
  无 Key/模块未就绪时用本地 skill 摘要作答（非空、带依据、客户版脱敏）。
- ``/api/media/{fid}.mp4`` 提供随包样例视频（Range 206）；``/api/projects/{pid}/asset`` 播放回归。
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote

from . import data_store, paths, skill_bridge

try:  # 可选：product-workspace 的项目模块（缺失时降级为 FEATURE_NOT_AVAILABLE）
    from . import projects as projects_mod
except Exception:  # pragma: no cover
    projects_mod = None  # type: ignore

CST = timezone(timedelta(hours=8))
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,80}$")
DIAGNOSIS_ID_RE = re.compile(r"^(?P<video_id>[A-Za-z0-9_-]{3,80})-(?P<sha>[0-9a-f]{12})$")
MEDIA_FID_RE = re.compile(r"^[A-Za-z0-9_-]{1,30}$")

SCORE_METRIC_LABEL = "内容评估 DEI（拍摄前/内容口径）"
LEVEL_MEANING = {
    "S": "标杆样板，可直接投放并按建议微调",
    "A": "值得投放，补齐 1-2 个短板可继续提升",
    "B": "及格线，建议按 P0 建议改一版再投",
    "C": "需要优化，先解决 P0 问题再放量",
    "D": "建议重做，结构与证明链需要重构",
}

_LOCK = threading.RLock()
_INDEX: Dict[str, Any] = {"loaded": False, "videos": {}}


CUSTOMER_REPLACEMENTS = (
    ("optimization_playbook.md", "优化手册"),
    ("transcript.segments", "逐句文案"),
    ("内置 v1 规则模型", "内置内容评估模型"),
    ("内置v1 规则模型", "内置内容评估模型"),
    ("内置v1规则模型", "内置内容评估模型"),
    ("（v1 规则模型）", "（内置内容评估模型）"),
    ("(v1 规则模型)", "（内置内容评估模型）"),
    ("v1 规则模型", "内容评估模型"),
    ("v1规则模型", "内容评估模型"),
    ("v1_fallback", "内置内容评估模型"),
    ("v2+v1（合并去重）", "内置建议引擎"),
    ("[mm:ss]", "时间点"),
    ("案例库", "参考样本"),
    ("model_spec", "内置模型"),
    ("prior_weight", "指标权重"),
    ("熵权", "指标权重"),
    ("AHP", "指标权重"),
    ("skill", "诊断引擎"),
    ("decompose", "拆解"),
    ("brief", "推广信息"),
)
CUSTOMER_ENGINE_NEUTRAL = {
    "analysis": "内置内容评估模型",
    "advice": "内置建议引擎",
    "diagnosis": "内置诊断引擎",
}
CUSTOMER_FORBIDDEN_SCAN = ("skill", "decompose", "brief", "optimization_playbook",
                           "transcript.segments", "[mm:ss]", "v1 规则模型", "v1规则模型",
                           "熵权", "案例库", "model_spec")


def _clean_customer_text(value: str) -> str:
    text = str(value or "")
    for needle, replacement in CUSTOMER_REPLACEMENTS:
        if needle in text:
            text = text.replace(needle, replacement)
        else:
            lowered = text.lower()
            if needle.lower() in lowered:
                import re as _re
                text = _re.sub(_re.escape(needle), replacement, text, flags=_re.IGNORECASE)
    text = text.replace("内置 内置", "内置").replace("内置内置", "内置")
    return text


def sanitize_customer(obj: Any, depth: int = 0) -> Any:
    """客户响应递归清洗：内部技术词替换 + engine 字段中性化（provider 模式不调用）。"""
    if depth > 14:
        return obj
    if isinstance(obj, dict):
        if "engine" in obj and isinstance(obj.get("engine"), dict):
            raw = obj["engine"]
            ai_mode = str(raw.get("ai_mode") or raw.get("mode") or "")
            obj = dict(obj)
            obj["engine"] = {
                "analysis": CUSTOMER_ENGINE_NEUTRAL["analysis"],
                "advice": CUSTOMER_ENGINE_NEUTRAL["advice"],
                "diagnosis": CUSTOMER_ENGINE_NEUTRAL["diagnosis"],
                "ai_mode": "online" if ai_mode in ("deepseek", "online") else "offline",
                "mode_scope": raw.get("mode_scope") or "customer",
            }
        cleaned = {}
        for key, value in obj.items():
            if isinstance(key, str) and key in ("skill", "skill_raw", "internal", "engine_raw"):
                continue  # 客户版不展示内部模型/skill 元数据（provider 模式不经过本函数）
            safe_key = _clean_customer_text(key) if isinstance(key, str) else key
            if isinstance(value, str):
                if safe_key in ("metric_label", "basis_label") and "v1" in value:
                    value = _clean_customer_text(value)
                cleaned[safe_key] = _clean_customer_text(value)
            else:
                cleaned[safe_key] = sanitize_customer(value, depth + 1)
        return cleaned
    if isinstance(obj, list):
        return [sanitize_customer(item, depth + 1) for item in obj[:400]]
    if isinstance(obj, str):
        return _clean_customer_text(obj)
    return obj


def _provider_request(req: Any, body: Optional[Dict[str, Any]] = None) -> bool:
    try:
        query = getattr(req, "query", None) or {}
        if str((query.get("provider") or [""])[0]) in ("1", "true"):
            return True
        headers = getattr(req, "headers", None) or {}
        if str(headers.get("X-Provider") or "") in ("1", "true"):
            return True
        if isinstance(body, dict):
            if body.get("provider") or str(body.get("mode") or "") == "provider":
                return True
    except Exception:
        return False
    return False


CHAT_CUSTOMER_GENERATED_BY = {
    "skill": "内置能力", "rule": "内置能力", "builtin": "内置能力",
    "builtin+llm": "内置能力", "skill+llm": "内置能力",
    "material_ai": "内置能力", "template": "内置能力",
}


def sanitize_chat_customer(payload: Any) -> Any:
    """客户模式 /api/chat 全响应脱敏：内部词清洗 + generated_by 中性化。

    （api-tester R7 P0：evidence[].detail 出现「v1 规则模型」、generated_by="skill"）
    """
    cleaned = sanitize_customer(payload)
    if isinstance(cleaned, dict):
        mode = str(cleaned.get("mode") or "").lower()
        llm_used = mode == "deepseek" or bool(cleaned.get("llm_used"))
        # 客户版不暴露内部能力名：builtin / builtin+llm + 中文标签（provider 模式不经过本函数）
        cleaned["generated_by"] = "builtin+llm" if llm_used else "builtin"
        cleaned["generated_by_label"] = "内置能力"
        cleaned.pop("generated_by_raw", None)
        for evidence in cleaned.get("evidence") or []:
            if not isinstance(evidence, dict):
                continue
            evidence.pop("args", None)
            evidence.pop("raw", None)
            for field in ("detail", "title"):
                if isinstance(evidence.get(field), str):
                    evidence[field] = _clean_customer_text(evidence[field])
        trace = cleaned.get("tool_trace")
        if isinstance(trace, list):
            cleaned["tool_trace"] = sanitize_customer(trace)
    return cleaned


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _now() -> str:
    return datetime.now(CST).isoformat(timespec="seconds")


def _read_json(path: Path, default: Any = None) -> Any:
    if not path or not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
    return path


def _err(code: str, message: str, next_steps: Optional[List[str]] = None,
         http_status: int = 400, details: Optional[Dict[str, Any]] = None) -> None:
    raise skill_bridge.SkillBridgeError(code, message, next_steps=next_steps,
                                        http_status=http_status, details=details)


def _ok(data: Any, **extra: Any) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"ok": True, "data": data}
    payload.update(extra)
    return payload


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha12(value: str) -> str:
    return str(value or "")[:12]


def _stable_video_id(project_id: str, rel_path: str) -> str:
    raw = f"{project_id}:{rel_path}".encode("utf-8")
    return "v" + hashlib.sha1(raw).hexdigest()[:14]


def _safe_text(value: Any, limit: int = 2000) -> str:
    text = str(value or "").strip()
    return text[:limit]


def _num(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 2)


def _dedupe(items: List[Any], limit: int = 3) -> List[Any]:
    seen = set()
    out = []
    for item in items:
        if item is None:
            continue
        key = json.dumps(item, ensure_ascii=False, sort_keys=True)[:160]
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# 视频索引（video_id → 项目/路径；不暴露绝对路径给客户端）
# ---------------------------------------------------------------------------
def _index_path() -> Path:
    return paths.userdata_diagnoses_dir() / "_videos.json"


def _load_index() -> Dict[str, Any]:
    with _LOCK:
        if not _INDEX["loaded"]:
            data = _read_json(_index_path(), {})
            if isinstance(data, dict) and isinstance(data.get("videos"), dict):
                _INDEX["videos"] = data["videos"]
            _INDEX["loaded"] = True
        return _INDEX["videos"]


def _save_index() -> None:
    _write_json(_index_path(), {"updated": _now(), "videos": _INDEX["videos"]})


def _register_video(project_id: str, rel_path: str, kind: str = "video") -> str:
    video_id = _stable_video_id(project_id, rel_path)
    entry = {"video_id": video_id, "project_id": project_id, "path": rel_path, "kind": kind}
    with _LOCK:
        videos = _load_index()
        if videos.get(video_id) != entry:
            videos[video_id] = entry
            _save_index()
    return video_id


def _ensure_project(project_id: Optional[str]) -> Tuple[str, Dict[str, Any]]:
    if projects_mod is None:
        _err("FEATURE_NOT_AVAILABLE", "项目工作区模块不可用（app/core/projects.py 缺失）",
             ["确认产品包完整", "或使用 POST /api/diagnosis 直接传 project_id/path"], http_status=503)
    pid = str(project_id or "").strip()
    if not pid or pid in ("default", "mine", "my-videos", "current"):
        summary, _created = projects_mod._ensure_default_project()
        return summary["id"], summary
    try:
        summary = projects_mod.project_summary(pid)
    except Exception as exc:
        code = str(getattr(exc, "code", "PROJECT_NOT_FOUND"))
        _err(code, str(getattr(exc, "message", exc)) or f"项目不存在：{pid}",
             list(getattr(exc, "next_steps", []) or ["GET /api/projects 查看项目列表"]),
             http_status=int(getattr(exc, "http_status", 404)))
    return summary["id"], summary


def _project_video_nodes(project_id: str) -> List[Dict[str, Any]]:
    """项目内可诊断节点（视频 + 纯文案），带稳定 video_id / sha / 状态。"""
    if projects_mod is None:
        return []
    try:
        targets = projects_mod.enumerate_targets(project_id)
    except Exception as exc:
        code = str(getattr(exc, "code", "ENUMERATE_FAILED"))
        _err(code, str(getattr(exc, "message", exc)) or "枚举项目视频失败",
             list(getattr(exc, "next_steps", []) or ["检查 userdata/projects 权限"]),
             http_status=int(getattr(exc, "http_status", 500)))
    state = {}
    try:
        state = (projects_mod._read_state(project_id) or {}).get("items") or {}
    except Exception:
        state = {}
    nodes: List[Dict[str, Any]] = []
    for target in targets:
        rel = str(target.get("path") or target.get("key") or "")
        if not rel:
            continue
        kind = str(target.get("kind") or ("video" if rel.lower().endswith((".mp4", ".mov", ".webm", ".m4v")) else "text"))
        try:
            abs_path, normalized = projects_mod._resolve_in_videos(project_id, rel, must_exist=True)
        except Exception:
            continue
        video_id = _register_video(project_id, normalized, kind)
        try:
            size = abs_path.stat().st_size
            mtime = int(abs_path.stat().st_mtime)
        except OSError:
            size, mtime = 0, 0
        sha256 = _cached_sha(video_id, normalized, size, mtime, abs_path) or ""
        versions = _versions(video_id)
        latest = versions[-1] if versions else None
        try:
            from . import score_calibration as _score_calibration
            if latest:
                latest = _score_calibration.apply(dict(latest))
                versions = list(versions[:-1]) + [latest]
        except Exception:
            pass
        state_item = state.get(rel) or state.get(normalized) or {}
        duration_s = (latest or {}).get("duration_s") or _num(state_item.get("duration_s"))
        has_new_version = bool(versions) and bool(sha256) and any(
            version.get("sha256") != sha256 for version in versions[-1:])
        if kind == "video" and duration_s is None:
            try:
                duration_s = _duration_for(video_id, abs_path)
            except Exception:
                duration_s = None
        if not versions:
            status = "undiagnosed"
        elif has_new_version:
            status = "new_version"
        else:
            status = "diagnosed"
        nodes.append({
            "video_id": video_id,
            "project_id": project_id,
            "path": normalized,
            "name": Path(normalized).name,
            "kind": kind,
            "sha256": sha256,
            "size": size,
            "duration_s": duration_s,
            "video_url": (f"/api/projects/{quote(project_id, safe='')}/asset?path="
                          + quote("videos/" + normalized, safe="")),
            "poster_url": (f"/api/videos/{video_id}/poster.jpg" if kind == "video" else None),
            "status": status,
            "diagnosed_at": (latest or {}).get("created_at"),
            "has_new_version": has_new_version,
            "latest_diagnosis": _diagnosis_summary(latest) if latest else None,
            "versions": [_diagnosis_version_summary(item) for item in versions],
            "analysis_score": _num(state_item.get("score")),
        })
        try:
            from . import material_index as _material_index  # 延迟导入，避免循环依赖
            _index = _material_index._read_index({"video_id": video_id,
                                                 "project_id": project_id,
                                                 "path": normalized})
            _summary = _material_index.summarize_index(_index)
            if _index:
                nodes[-1]["index_status"] = "indexed"
            else:
                _state_status = str(state_item.get("index_status") or "")
                nodes[-1]["index_status"] = (_state_status
                                             if _state_status in ("indexing", "index_failed")
                                             else "uploaded")
                if state_item.get("index_error"):
                    nodes[-1]["index_error"] = state_item.get("index_error")
            nodes[-1]["index_summary"] = _summary
            nodes[-1]["index"] = {"status": nodes[-1]["index_status"], "summary": _summary}
            nodes[-1]["material_index_url"] = f"/api/videos/{video_id}/index"
        except Exception:
            nodes[-1].setdefault("index_status", "uploaded")
            nodes[-1].setdefault("index_summary", {"segments_n": 0, "keyframes_n": 0,
                                                   "transcript_source": "unavailable",
                                                   "status": "missing"})
            nodes[-1].setdefault("index", {"status": "uploaded"})
            nodes[-1].setdefault("material_index_url", f"/api/videos/{video_id}/index")
    nodes.sort(key=lambda item: item["path"])
    return nodes


def _cached_sha(video_id: str, rel_path: str, size: int, mtime: int,
                abs_path: Optional[Path] = None) -> Optional[str]:
    """按 (video_id,size,mtime) 缓存 sha，避免列表接口重复哈希大视频。"""
    cache_path = paths.userdata_diagnoses_dir() / "_sha_cache.json"
    cache = _read_json(cache_path, {}) or {}
    entry = cache.get(video_id) if isinstance(cache, dict) else None
    if isinstance(entry, dict) and entry.get("path") == rel_path \
            and entry.get("size") == size and entry.get("mtime") == mtime \
            and isinstance(entry.get("sha256"), str):
        return entry["sha256"]
    if abs_path is None:
        try:
            abs_path, _ = projects_mod._resolve_in_videos(
                (_INDEX["videos"].get(video_id) or {}).get("project_id", ""), rel_path, must_exist=True)
        except Exception:
            return None
    try:
        sha256 = _sha256_file(abs_path)
    except OSError:
        return None
    cache = cache if isinstance(cache, dict) else {}
    cache[video_id] = {"path": rel_path, "size": size, "mtime": mtime,
                       "sha256": sha256, "updated": _now()}
    try:
        _write_json(cache_path, cache)
    except OSError:
        pass
    return sha256


def _video_dir(video_id: str) -> Path:
    if not VIDEO_ID_RE.match(str(video_id or "")):
        _err("INVALID_VIDEO_ID", "video_id 非法", ["使用 GET /api/projects/{id}/videos 返回的 video_id"])
    return paths.userdata_diagnoses_dir() / video_id


def _versions(video_id: str) -> List[Dict[str, Any]]:
    directory = _video_dir(video_id)
    if not directory.is_dir():
        return []
    records = []
    for file in directory.glob("*.json"):
        if file.name.startswith("_"):
            continue
        record = _read_json(file, None)
        if isinstance(record, dict) and record.get("video_id") == video_id:
            records.append(record)
    records.sort(key=lambda item: (int(item.get("version") or 0), str(item.get("created_at") or "")))
    return records


def _diagnosis_summary(record: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(record, dict):
        return None
    score = record.get("score") if isinstance(record.get("score"), dict) else {}
    level = record.get("level") if isinstance(record.get("level"), dict) else {}
    return {
        "diagnosis_id": record.get("diagnosis_id"),
        "version": record.get("version"),
        "score": score.get("value"),
        "score_display": score.get("display"),
        "metric": score.get("metric"),
        "metric_label": score.get("metric_label"),
        "level": level.get("code"),
        "level_label": level.get("label"),
        "created_at": record.get("created_at"),
        "sha256": record.get("sha256"),
        "coverage_pct": (record.get("coverage") or {}).get("coverage_pct"),
        "stages_present": [stage.get("id") for stage in (record.get("stages") or [])
                           if isinstance(stage, dict) and stage.get("present")],
        "missing_stages": list(record.get("missing_stages") or []),
    }


def _diagnosis_version_summary(record: Dict[str, Any]) -> Dict[str, Any]:
    summary = _diagnosis_summary(record) or {}
    return {
        "version": summary.get("version"),
        "sha256": _sha12(str(record.get("sha256") or "")),
        "created_at": summary.get("created_at"),
        "diagnosis_id": summary.get("diagnosis_id"),
        "score": summary.get("score"),
        "level": summary.get("level"),
    }


def _finalize_cached_diagnosis(record: Dict[str, Any]) -> Dict[str, Any]:
    """读取/缓存命中的旧诊断：用 r8_ai 清洗 conclusion/issues/advice/advice_top3 等顶层字段。"""
    if not isinstance(record, dict):
        return record
    try:
        from . import material_index as _material_index
        from . import r8_ai as _r8_ai
    except Exception:
        return record
    video_id = str(record.get("video_id") or "")
    index = None
    if video_id:
        try:
            video = _resolve_video(video_id=video_id)
            index = _material_index._read_index(video)
        except Exception:
            index = None
    try:
        fixed = _r8_ai.sanitize_diagnosis_fields(record, index)
    except Exception:
        return record
    if not isinstance(fixed, dict) or not fixed.get("ok") or not isinstance(fixed.get("data"), dict):
        return record
    cleaned = fixed["data"]
    for field in ("conclusion", "summary", "issues", "advice_top3", "advice"):
        if field in cleaned:
            record[field] = cleaned[field]
    replaced = [str(item) for item in (fixed.get("replaced") or [])]
    previous = [str(item) for item in (record.get("sanitized_fields") or [])]
    record["sanitized_fields"] = sorted(set(previous + replaced))
    record["sanitize_covered_fields"] = list(fixed.get("covered_fields") or
                                             ["conclusion", "summary", "issues",
                                              "advice_top3", "advice"])
    try:
        from . import score_calibration as _score_calibration
        record = _score_calibration.apply(record)
    except Exception:
        pass
    return record


# ---------------------------------------------------------------------------
# 诊断：内置 skill → diagnosis_ai（可选润色）→ 版本化落盘
# ---------------------------------------------------------------------------
def _skill_analyze_video(video: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """对项目内视频/文案节点（或内置示例媒体）跑内置 skill（decompose → features → analyze）。"""
    warnings: List[str] = []
    transcript: Optional[str] = None
    transcript_source: Optional[str] = None
    decomposition: Optional[Dict[str, Any]] = None
    duration_s: Optional[float] = None
    visual: Dict[str, Any] = {}
    category_id: Optional[str] = None
    project_id = str(video.get("project_id") or "")
    rel = str(video.get("path") or "")
    kind = str(video.get("kind") or "video")
    media_path = video.get("media_path")
    if media_path:
        # 内置示例媒体：data/media/<fid>.mp4（同目录可选 <fid>.txt 文案侧车）
        abs_path = Path(str(media_path))
        if not abs_path.is_file():
            _err("MEDIA_NOT_FOUND", f"示例视频不存在：{rel}",
                 ["检查 data/media 目录", "重新获取产品包"], http_status=404)
        normalized = rel
        sidecar = paths.DATA_DIR / "media" / (abs_path.stem + ".txt")
        if sidecar.is_file():
            try:
                transcript = sidecar.read_text(encoding="utf-8-sig", errors="replace")
                transcript_source = f"data/media/{sidecar.name}"
            except OSError:
                transcript = None
    else:
        if projects_mod is None:
            _err("FEATURE_NOT_AVAILABLE", "项目工作区模块不可用", http_status=503)
        try:
            abs_path, normalized = projects_mod._resolve_in_videos(project_id, rel, must_exist=True)
        except Exception as exc:
            _err(str(getattr(exc, "code", "VIDEO_NOT_FOUND")),
                 str(getattr(exc, "message", exc)) or f"视频不存在：{rel}",
                 list(getattr(exc, "next_steps", []) or ["GET /api/projects/{id}/videos 查看视频列表"]),
                 http_status=int(getattr(exc, "http_status", 404)))
        category_id = (projects_mod.project_summary(project_id) or {}).get("category_id")
    if kind == "video":
        if not media_path and projects_mod is not None:
            try:
                transcript, transcript_source = projects_mod._find_transcript(project_id, normalized)
            except Exception:
                transcript = None
        # Round7：优先复用素材索引已持久化的拆解结果（避免二次 ffmpeg 拆解，诊断更快）
        persisted = None
        try:
            from . import material_index as _material_index
            persisted = _material_index.load_persisted_decomposition(video)
            if persisted and not transcript:
                index = _material_index._read_index(video)
                if index:
                    transcript = _material_index.transcript_text_from_index(index)
                    if transcript:
                        transcript_source = "index"
        except Exception:
            persisted = None
        if persisted:
            decomposition = persisted
            duration_s = _num(decomposition.get("duration_s"))
            try:
                visual = projects_mod._visual_from_decompose(decomposition) or {}
            except Exception:
                visual = {}
        else:
            try:
                raw = skill_bridge.decompose(str(abs_path), transcript_text=transcript or None,
                                             video_id=Path(normalized).stem)
                decomposition = (raw or {}).get("data") or {}
                duration_s = _num(decomposition.get("duration_s"))
                try:
                    visual = projects_mod._visual_from_decompose(decomposition) or {}
                except Exception:
                    visual = {}
            except Exception as exc:
                code = str(getattr(exc, "code", "DECOMPOSE_FAILED"))
                if not transcript:
                    _err(code, f"视频拆解失败：{str(getattr(exc, 'message', exc))}",
                         list(getattr(exc, "next_steps", []) or
                              ["检查 ffmpeg 是否可用", "或同目录补充 .txt/.srt 文案后重试"]),
                         http_status=int(getattr(exc, "http_status", 422)))
                warnings.append("视频拆解失败，已降级为纯文案分析")
    else:
        try:
            transcript = abs_path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            _err("READ_FAILED", f"文案读取失败：{exc}", ["检查文件权限"], http_status=500)
        transcript_source = normalized
    request: Dict[str, Any] = {
        "video_id": re.sub(r"[^A-Za-z0-9_-]", "-", Path(normalized).stem)[:60] or "video",
        "category_id": category_id,
    }
    if decomposition and decomposition.get("job_id"):
        request["decompose_job_id"] = decomposition.get("job_id")
    elif decomposition:
        request["decomposition"] = decomposition
    if transcript:
        request["transcript"] = transcript
    if duration_s:
        request["duration_s"] = duration_s
    if visual:
        request["visual"] = visual
    try:
        result = skill_bridge.analyze(request)
    except Exception as exc:
        _err(str(getattr(exc, "code", "ANALYZE_FAILED")),
             f"内置诊断引擎分析失败：{str(getattr(exc, 'message', exc))}",
             list(getattr(exc, "next_steps", []) or ["稍后重试", "检查视频/文案内容"]),
             http_status=int(getattr(exc, "http_status", 500)))
    analysis = (result or {}).get("data") if isinstance(result, dict) else None
    if not isinstance(analysis, dict) or not analysis:
        _err("ANALYZE_EMPTY", "内置诊断引擎未返回分析结果", ["稍后重试"], http_status=500)
    meta = {"warnings": warnings, "duration_s": duration_s, "transcript_source": transcript_source,
            "transcript_provided": bool(transcript), "decomposition": decomposition}
    return analysis, meta


def _fallback_diagnosis(analysis: Dict[str, Any], video: Dict[str, Any]) -> Dict[str, Any]:
    """本地规则摘要（diagnosis_ai 未就绪/失败时）：结论/分数/3 原因/Top3 建议/依据。"""
    primary = analysis.get("primary") if isinstance(analysis.get("primary"), dict) else {}
    v1 = analysis.get("v1") if isinstance(analysis.get("v1"), dict) else {}
    plain = analysis.get("plain") if isinstance(analysis.get("plain"), dict) else {}
    advice = analysis.get("advice") if isinstance(analysis.get("advice"), dict) else {}
    items = advice.get("items") if isinstance(advice.get("items"), list) else []
    summary = advice.get("summary") if isinstance(advice.get("summary"), dict) else {}
    score_value = _num(primary.get("score"))
    if score_value is None and analysis.get("dei_content") is not None:
        score_value = _num(analysis.get("dei_content"))
    level_code = str(primary.get("tier") or analysis.get("dei_content_tier") or v1.get("grade") or "")
    metric = str(primary.get("metric") or "dei_content")
    metric_label = SCORE_METRIC_LABEL if metric != "dei_measured" else "实测指标 DEI（口径 A）"
    level_label = str(primary.get("label") or analysis.get("dei_content_tier_label")
                      or v1.get("grade_label") or level_code)
    # 3 个关键原因：优先 key_reasons（按影响降序），否则从建议 P0 提取
    reasons = analysis.get("key_reasons") if isinstance(analysis.get("key_reasons"), list) else []
    issues: List[Dict[str, Any]] = []
    for reason in reasons[:6]:
        if not isinstance(reason, dict):
            continue
        evidence = reason.get("evidence") if isinstance(reason.get("evidence"), dict) else {}
        windows = evidence.get("time_windows") if isinstance(evidence.get("time_windows"), list) else []
        issues.append({
            "id": str(reason.get("id") or reason.get("dimension_id") or "issue"),
            "title": _safe_text(reason.get("title") or reason.get("plain") or "待改进项", 80),
            "detail": _safe_text(reason.get("detail") or reason.get("plain"), 300),
            "evidence": {"time_window": windows[0] if windows else None,
                         "segment_id": None,
                         "dimension": reason.get("dimension_id"),
                         "advice_id": evidence.get("advice_id")},
            "severity": "high" if float(reason.get("impact") or 0) >= 10 else "medium",
        })
    if not issues:
        by_priority: List[Dict[str, Any]] = []
        for priority in ("P0", "P1", "P2"):
            group = advice.get("groups") and advice.get("groups").get(priority) if isinstance(advice.get("groups"), dict) else None
            group = group if isinstance(group, list) else []
            by_priority.extend(group)
        for item in by_priority:
            if not isinstance(item, dict):
                continue
            issues.append({
                "id": str(item.get("id") or "issue"),
                "title": _safe_text(item.get("issue") or item.get("title") or "待改进项", 80),
                "detail": _safe_text(item.get("suggestion") or item.get("issue"), 300),
                "evidence": {"time_window": ((item.get("time_windows") or [None])[0]),
                             "segment_id": None, "dimension": item.get("dimension_id"),
                             "advice_id": item.get("id")},
                "severity": "high" if str(item.get("priority")) == "P0" else "medium",
            })
    issues = _dedupe(issues, 3)
    # Top3 建议：P0 → P1 顺序；字段 before/after/expected 来自诊断建议库
    ordered: List[Dict[str, Any]] = []
    groups = advice.get("groups") if isinstance(advice.get("groups"), dict) else {}
    for priority in ("P0", "P1", "P2"):
        for item in groups.get(priority) or []:
            if isinstance(item, dict):
                ordered.append(item)
    ordered = ordered or [item for item in items if isinstance(item, dict)]
    advice_top3 = []
    for item in ordered[:3]:
        advice_top3.append({
            "id": item.get("id"),
            "priority": item.get("priority") or "P1",
            "priority_plain": item.get("priority_plain") or "提升",
            "title": _safe_text(item.get("issue") or item.get("title"), 100),
            "suggestion": _safe_text(item.get("suggestion"), 300),
            "before": _safe_text(item.get("before"), 400),
            "after": _safe_text(item.get("after"), 400),
            "expected": _safe_text(item.get("expected_gain") or item.get("why"), 200),
            "why": _safe_text(item.get("why"), 200),
            "stage": item.get("stage"),
            "stage_plain": item.get("stage_plain"),
        })
    conclusion = _safe_text(summary.get("headline")) or (
        f"内容评分 {score_value if score_value is not None else '—'}（{level_label}），"
        f"按诊断建议优先改 {len(issues)} 个关键问题。")
    dimensions = analysis.get("dimensions") if isinstance(analysis.get("dimensions"), list) else []
    evidence_dims = [{"id": d.get("id"), "name": d.get("name"), "score": _num(d.get("score"))}
                     for d in dimensions[:6] if isinstance(d, dict)]
    return {
        "ok": True,
        "mode": "offline",
        "generated_by": "skill",
        "video_id": video.get("video_id"),
        "data": {
            "conclusion": conclusion,
            "score": {"value": score_value, "display": (f"{score_value:.2f}" if score_value is not None else None),
                      "metric": metric, "metric_label": metric_label, "provisional": bool(primary.get("provisional"))},
            "level": {"code": level_code, "label": level_label,
                      "meaning": LEVEL_MEANING.get(level_code.upper(), "参考内置模型档位说明")},
            "issues": issues,
            "advice_top3": advice_top3,
            "evidence": {
                "dimensions": evidence_dims,
                "indicators": [],
                "flags": analysis.get("flags") or [],
                "advice_count": len(items),
                "caliber": analysis.get("caliber"),
                "key_reasons": len(reasons),
            },
            "caliber": {
                "label": f"{metric_label}（{metric}）",
                "note": _safe_text(analysis.get("caliber_note"), 400),
                "not_promise": "诊断分数为内容侧评估，不承诺成交/ROI。",
            },
            "disclaimer": "本诊断由内置量化模型生成；改写示例中的价格/赠品/时间需与直播间实际一致。",
        },
    }


def _ai_diagnosis(analysis: Dict[str, Any], video: Dict[str, Any],
                  api_key: Optional[str] = None, model: Optional[str] = None,
                  base_url: Optional[str] = None, mode: str = "customer",
                  canonical: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """调用 product-ai 的 diagnosis_ai.default_diagnosis；失败/未就绪回退本地摘要。"""
    attempts = []
    try:
        from . import diagnosis_ai  # type: ignore
    except Exception:
        diagnosis_ai = None
        try:
            from core import diagnosis_ai  # type: ignore
        except Exception:
            diagnosis_ai = None
    if diagnosis_ai is not None:
        fn = getattr(diagnosis_ai, "default_diagnosis", None)
        if callable(fn):
            full = {"analysis": analysis, "api_key": api_key, "model": model, "base_url": base_url,
                    "video_id": video.get("video_id"), "mode": mode}
            if canonical:
                full["canonical"] = canonical
            reduced = {"analysis": analysis, "mode": mode}
            if canonical:
                reduced["canonical"] = canonical
            minimal = {"analysis": analysis}
            for kwargs in (full, reduced, minimal):
                try:
                    result = fn(**kwargs)
                except TypeError:
                    continue
                except Exception:
                    break
                if isinstance(result, dict) and isinstance(result.get("data"), dict) and result.get("ok", True):
                    out = dict(result)
                    out.setdefault("video_id", video.get("video_id"))
                    return out
                break
    fallback = _fallback_diagnosis(analysis, video)
    fallback["generated_by"] = "skill"
    return fallback


TIER_LABELS = {"S": "标杆样板", "A": "值得投放", "B": "及格线", "C": "需要优化", "D": "建议重做"}
TIER_MEANINGS = {
    "S": "同类里领先，可当模板复用",
    "A": "值得投放，补齐 1-2 个短板可继续提升",
    "B": "及格线，建议按 P0 建议改一版再投",
    "C": "需要优化，先解决 P0 问题再放量",
    "D": "建议重做，结构与证明链需要重构",
}
LEVEL_BASIS_LABELS = {
    "dei_content": "内容评估 DEI（内容口径 B，provisional）",
    "v1_content_score": "内容导流力（内置内容评估模型）",
    "dei_measured": "实测指标 DEI（口径 A）",
}


def _canonical_score(analysis: Dict[str, Any], meta: Dict[str, Any]) -> Dict[str, Any]:
    """统一诊断口径：分数与档位必须来自同一口径，显式返回 metric/confidence/level_basis。

    规则（Lead Round6 P1 修复）：
    - 有内容代理 DEI（dei_content 数值）→ 用 dei_content + dei_content_tier（DEI 分段阈值）；
    - 否则用 v1 内容分 + **冻结 v1 档位 `v1.grade`**（与 data/samples.json 的 v1_tier 同源，
      例如 sample 47 的 v1 61.1/62.7 → v1_tier=D）。**不得用 DEI 分段阈值去套 v1 分数**：
      v1 与 DEI 是两套口径，各自档位只在各自口径内自洽，跨口径不可换算（Lead 澄清 D7-04）。
    - 无口播文案（低置信）时 confidence=low，档位标签改为「低置信参考」，不冒充档位；
    - 任何情况下 score.metric 与 level.basis 一致，避免「同分不同档」。
    """
    primary = analysis.get("primary") if isinstance(analysis.get("primary"), dict) else {}
    v1 = analysis.get("v1") if isinstance(analysis.get("v1"), dict) else {}
    v2 = analysis.get("v2") if isinstance(analysis.get("v2"), dict) else {}
    input_summary = analysis.get("input_summary") if isinstance(analysis.get("input_summary"), dict) else {}
    transcript_source = str(meta.get("transcript_source") or "")
    transcript_chars = int(input_summary.get("transcript_chars") or 0)
    visual_features = int(input_summary.get("visual_features") or 0)
    flags = analysis.get("flags") if isinstance(analysis.get("flags"), list) else []
    transcript_provided = meta.get("transcript_provided")
    if transcript_provided is None:
        transcript_provided = not transcript_source.startswith("synthetic") and bool(transcript_source)
    low_confidence = (
        transcript_provided is False
        or transcript_source.startswith("synthetic")
        or bool(input_summary.get("transcript_missing"))
    )
    if not transcript_provided:
        low_confidence = True
    dei_content = _num(analysis.get("dei_content"))
    dei_tier = str(analysis.get("dei_content_tier") or "").upper()[:1]
    v1_score = _num(v1.get("score"))
    v1_grade = str(v1.get("grade") or "").upper()[:1]
    if dei_content is not None and dei_tier in TIER_LABELS:
        metric, metric_label = "dei_content", LEVEL_BASIS_LABELS["dei_content"]
        value, tier = dei_content, dei_tier
    elif v1_score is not None and v1_grade in TIER_LABELS:
        metric, metric_label = "v1_content_score", LEVEL_BASIS_LABELS["v1_content_score"]
        value, tier = v1_score, v1_grade
    else:
        # 极端兜底：用 primary 的数字与档位（仍保证同口径）
        metric = str(primary.get("metric") or "v1_content_score")
        metric_label = LEVEL_BASIS_LABELS.get(metric, "内容评估分")
        value = _num(primary.get("score"))
        tier = str(primary.get("tier") or "").upper()[:1]
        if tier not in TIER_LABELS:
            tier = _grade_from_score(value)
    if low_confidence:
        confidence = "low"
        level_label = "低置信参考（缺口播文案/仅画面）"
        meaning = "缺少口播文案时仅能依据画面与结构粗判，建议补充文案或时长轴文本后重跑"
    else:
        confidence = str(v2.get("confidence") or primary.get("confidence") or "normal")
        if confidence in ("low_confidence", "low"):
            confidence = "low"
            level_label = "低置信参考（数据覆盖不足）"
            meaning = "有效维度覆盖不足，档位仅供参考"
        else:
            confidence = "normal"
            level_label = f"{tier}-{TIER_LABELS.get(tier, '参考档位')}"
            meaning = TIER_MEANINGS.get(tier, "参考内置模型档位说明")
    score = {
        "value": value,
        "display": (f"{value:.1f} / 100" if value is not None else None),
        "metric": metric,
        "metric_label": metric_label,
        "confidence": confidence,
        "provisional": bool(primary.get("provisional")) or metric == "dei_content",
    }
    level = {
        "code": tier,
        "label": level_label,
        "meaning": meaning,
        "basis": metric,
        "basis_label": metric_label,
        "confidence": confidence,
        "provisional": confidence == "low",
    }
    return {
        "score": score,
        "level": level,
        "confidence": confidence,
        "level_basis": {"metric": metric, "metric_label": metric_label,
                        "tier_source": metric, "tier": tier, "low_confidence": confidence == "low"},
        "caliber": {
            "label": metric_label,
            "note": _safe_text(analysis.get("caliber_note"), 400),
            "not_promise": "诊断分数为内容侧评估，不承诺成交/ROI。",
            "confidence": confidence,
            "caliber": analysis.get("caliber"),
            "metric": metric,
            "level_basis": metric,
        },
        "flags": flags,
    }


def _grade_from_score(value: Optional[float]) -> str:
    if value is None:
        return "D"
    if value >= 85:
        return "S"
    if value >= 70:
        return "A"
    if value >= 55:
        return "B"
    if value >= 40:
        return "C"
    return "D"


def _conclusion_text(score_value: Optional[float], level: Dict[str, Any],
                     issues: List[Dict[str, Any]], advice: List[Dict[str, Any]]) -> str:
    tier = str(level.get("code") or "")
    plain = level.get("label") or TIER_LABELS.get(tier, "参考档位")
    value_text = f"{score_value:.1f}" if score_value is not None else "—"
    top = ""
    if issues:
        top = str(issues[0].get("title") or "")
    elif advice:
        top = str(advice[0].get("title") or "")
    sentence = f"这条视频的内容导流力是 {value_text} 分（{plain}）"
    if top:
        sentence += f"；最值得先改的是「{top[:60]}」。"
    else:
        sentence += "；按 Top3 建议先改结构再接机制。"
    return sentence
def _record_from(analysis: Dict[str, Any], video: Dict[str, Any], ai_result: Dict[str, Any],
                 version: int, sha256: str, meta: Dict[str, Any]) -> Dict[str, Any]:
    """合并 skill 分析 + (可选) diagnosis_ai 文案，统一按后端规范口径输出分数/档位。"""
    ai_data = ai_result.get("data") if isinstance(ai_result.get("data"), dict) else {}
    fallback = _fallback_diagnosis(analysis, video)["data"]
    merged = dict(fallback)
    merged.update({key: value for key, value in ai_data.items() if value not in (None, "", [], {})})
    canonical = _canonical_score(analysis, meta)
    v1 = analysis.get("v1") if isinstance(analysis.get("v1"), dict) else {}
    score = canonical["score"]
    level = canonical["level"]
    issues = (merged.get("issues") or fallback.get("issues") or [])[:3]
    advice = (merged.get("advice_top3") or fallback.get("advice_top3") or [])[:3]
    # 结论与口径一致：AI 结论里的数字/档位若与规范口径不一致，改用后端模板，避免「同分不同档」
    conclusion = merged.get("conclusion") or fallback.get("conclusion") or ""
    ai_score = _num((ai_data.get("score") or {}).get("value"))
    score_value = score.get("value")
    if ai_score is not None and score_value is not None and abs(ai_score - score_value) > 0.05:
        conclusion = _conclusion_text(score_value, level, issues, advice)
    elif not str(conclusion).strip():
        conclusion = _conclusion_text(score_value, level, issues, advice)
    ai_level = (ai_data.get("level") or {}).get("code")
    if ai_level and level.get("code") and str(ai_level).upper() != str(level.get("code")).upper():
        conclusion = _conclusion_text(score_value, level, issues, advice)
    record = {
        "diagnosis_id": f"{video.get('video_id')}-{_sha12(sha256)}",
        "video_id": video.get("video_id"),
        "project_id": video.get("project_id"),
        "path": video.get("path"),
        "sha256": sha256,
        "version": int(version),
        "created_at": _now(),
        "duration_s": meta.get("duration_s"),
        "score": score,
        "level": level,
        "confidence": canonical["confidence"],
        "level_basis": canonical["level_basis"],
        "l1": {"score": _num(v1.get("score")), "grade": v1.get("grade"),
               "grade_label": v1.get("grade_label"), "grade_plain": v1.get("grade_plain"),
               "dei_content": _num(analysis.get("dei_content")),
               "dei_content_tier": analysis.get("dei_content_tier"),
               "dei_measured": _num(analysis.get("dei_measured")),
               "dei_measured_tier": analysis.get("dei_measured_tier"),
               "confidence": (analysis.get("v2") or {}).get("confidence")},
        "conclusion": conclusion,
        "issues": issues,
        "advice_top3": advice,
        "advice": advice,
        "evidence": merged.get("evidence") or fallback.get("evidence"),
        "caliber": canonical["caliber"],
        "caliber_note": _safe_text(analysis.get("caliber_note"), 500),
        "disclaimer": merged.get("disclaimer") or fallback.get("disclaimer"),
        "predicted": {"metric": score.get("metric"), "provisional": score.get("provisional"),
                      "note": "诊断=内容侧评估；预测=同一模型框架的拍摄前口径，均不承诺成交。"},
        "skill": {"name": "daoliu-quant", "version": paths.skill_version()},
        "engine": {"analysis": analysis.get("engine"), "advice": analysis.get("advice_engine"),
                   "diagnosis": ai_result.get("generated_by") or "builtin",
                   "ai_mode": ai_result.get("mode") or "offline",
                   "generated_by_raw": ai_result.get("generated_by_raw"),
                   "llm_used": ai_result.get("llm_used"),
                   "mode_scope": ai_result.get("mode_scope") or "customer"},
        "warnings": meta.get("warnings") or [],
    }
    if not record["issues"]:
        record["issues"] = fallback.get("issues") or []
    return record


def _sample_template(fid: str) -> Optional[Dict[str, Any]]:
    """内置示例诊断快照（data/media/diagnosis_<fid>.json，随包提供，首访毫秒级返回）。"""
    fid = str(fid or "").strip()
    if not MEDIA_FID_RE.match(fid):
        return None
    candidates = [paths.DATA_DIR / "media" / f"diagnosis_{fid}.json"]
    for candidate in candidates:
        document = _read_json(candidate, None)
        if isinstance(document, dict) and isinstance(document.get("record"), dict):
            return document["record"]
    return None


def _charts_need_rebuild(record: Dict[str, Any]) -> bool:
    """旧缓存 charts 是否缺 R8 估算标记（estimated/estimated_count），需要重算。"""
    if not isinstance(record, dict):
        return True
    charts = record.get("charts")
    if not isinstance(charts, dict) or not charts:
        return True
    if "estimated_count" not in charts:
        return True
    if str(charts.get("estimated_version") or "") != "r8":
        return True
    dimensions = charts.get("dimensions")
    if not isinstance(dimensions, list) or len(dimensions) < 4:
        return True
    for item in dimensions[:4]:
        if not isinstance(item, dict) or "estimated" not in item:
            return True
    return False


def _record_needs_r10(record: Optional[Dict[str, Any]]) -> bool:
    """v3.3 新字段缺失/建议时间轴未对齐时，读取路径需要重新 enrich。"""
    try:
        from . import material_index as _material_index
        return _material_index._needs_r10_record(record)
    except Exception:
        return False


def _backfill_sample_record(video_id: str, record: Dict[str, Any]) -> Dict[str, Any]:
    """旧快照/旧缓存回填：charts/segment_advice/index_summary/glossary + 客户标签规范化。

    （Lead 终包抽检：随包 diagnosis_43.json 是旧版，seed 直接返回导致 charts/advice 为空、
    metric_label 仍含「v1 规则模型」。）
    """
    if not isinstance(record, dict):
        return record
    video = None
    try:
        video = _resolve_video(video_id=str(video_id))
    except Exception:
        video = None
    missing = (_charts_need_rebuild(record) or _record_needs_r10(record)
               or len(record.get("segment_advice") or []) < 5
               or not record.get("index_summary")
               or not record.get("glossary_ids"))
    if missing:
        try:
            from . import material_index as _material_index
            record = _material_index.enrich_diagnosis(dict(record), video=video,
                                                      build_index_if_missing=True)
        except Exception:
            traceback.print_exc()
    try:
        from . import material_index as _material_index
        record = _material_index._clean_obj(record)
    except Exception:
        pass
    record = _record_video_urls(record)
    # 标签兜底：确保客户可见口径不含内部模型表述、无「内置 内置」
    try:
        from . import material_index as _material_index
        score = record.get("score") if isinstance(record.get("score"), dict) else None
        level = record.get("level") if isinstance(record.get("level"), dict) else None
        basis = record.get("level_basis") if isinstance(record.get("level_basis"), dict) else None
        for bucket in (score, level, basis):
            if not isinstance(bucket, dict):
                continue
            for field in ("metric_label", "basis_label"):
                if isinstance(bucket.get(field), str):
                    bucket[field] = _material_index._clean_text(bucket[field])
        if isinstance(score, dict):
            record["score"] = score
        if isinstance(level, dict):
            record["level"] = level
        if isinstance(basis, dict):
            record["level_basis"] = basis
    except Exception:
        pass
    return record


def _seed_sample_record(fid: str) -> Optional[Dict[str, Any]]:
    """把内置模板落成当前 sha 的版本记录（写 userdata，GET/POST 首访均可用）。"""
    media = media_file(fid)
    if media is None:
        return None
    video_id = f"sample-{fid}"
    try:
        sha256 = _sha256_file(media)
    except OSError:
        return None
    versions = _versions(video_id)
    for record in versions:
        if record.get("sha256") == sha256:
            return record
    template = _sample_template(fid)
    if template is None:
        return None
    record = dict(template)
    record["video_id"] = video_id
    record["project_id"] = "sample"
    record["path"] = f"{fid}.mp4"
    record["sha256"] = sha256
    record["diagnosis_id"] = f"{video_id}-{sha256[:12]}"
    record["version"] = (int(versions[-1].get("version") or 0) + 1) if versions else 1
    record["created_at"] = _now()
    record["poster_url"] = f"/api/videos/{video_id}/poster.jpg"
    record = _record_video_urls(record)
    try:
        record = _backfill_sample_record(video_id, record)
    except Exception:
        pass
    try:
        _write_json(_video_dir(video_id) / (sha256[:12] + ".json"), record)
    except OSError:
        return None
    return record


def _ensure_sample_diagnosis(fid: str) -> Optional[Dict[str, Any]]:
    """确保示例诊断存在：已有版本→最新；否则从内置快照 seed（失败返回 None 由调用方实时生成）。"""
    record = _seed_sample_record(fid)
    if record is None:
        return None
    video_id = f"sample-{fid}"
    versions = _versions(video_id)
    if not versions:
        return None
    latest = versions[-1]
    try:
        from . import score_calibration
        latest = score_calibration.apply(dict(latest))
        versions = list(versions[:-1]) + [latest]
    except Exception:
        pass
    try:
        refreshed = _backfill_sample_record(video_id, dict(latest))
        if refreshed != latest:
            _write_json(_video_dir(video_id) / (str(latest.get("sha256") or "")[:12] + ".json"), refreshed)
            versions = _versions(video_id) or versions
            latest = versions[-1]
    except Exception:
        pass
    return {"video_id": video_id, "latest": latest, "diagnosis": latest,
            "versions": versions, "total": len(versions),
            "generated": True, "seeded": True}


def _record_video_urls(record: Dict[str, Any]) -> Dict[str, Any]:
    """诊断记录补播放 URL：示例媒体 → /api/media/<fid>.mp4；项目视频 → asset 路由。
    （API-tester R6 P2：sample 诊断体缺 video_url/media_url。）"""
    if not isinstance(record, dict):
        return record
    video_id = str(record.get("video_id") or "")
    fid: Optional[str] = None
    if str(record.get("project_id") or "") == "sample" or video_id.startswith("sample-"):
        matched = re.match(r"sample-(\d+)$", video_id) or re.match(r"(\d+)\.mp4$", str(record.get("path") or ""))
        if matched:
            fid = matched.group(1)
    if fid and media_file(fid):
        url = f"/api/media/{quote(fid, safe='')}.mp4"
        record["video_url"] = url
        record["media_url"] = url
    else:
        project_id = str(record.get("project_id") or "")
        rel_path = str(record.get("path") or "")
        if project_id and rel_path and "video_url" not in record:
            record["video_url"] = (f"/api/projects/{quote(project_id, safe='')}/asset?path="
                                   + quote("videos/" + rel_path, safe=""))
    if video_id and not record.get("poster_url"):
        record["poster_url"] = f"/api/videos/{video_id}/poster.jpg"
    return record


def _target_version(video_id: str, sha256: str) -> Tuple[int, Optional[Dict[str, Any]]]:
    versions = _versions(video_id)
    for record in versions:
        if record.get("sha256") == sha256:
            return int(record.get("version") or 1), record
    return (int(versions[-1].get("version") or 0) + 1 if versions else 1), None


def run_diagnosis(video_id: Optional[str] = None, project_id: Optional[str] = None,
                  path: Optional[str] = None, force: bool = False,
                  api_key: Optional[str] = None, model: Optional[str] = None,
                  base_url: Optional[str] = None, mode: str = "customer") -> Dict[str, Any]:
    """诊断入口：resolve video → skill 分析 → 版本化落盘 → 返回记录。"""
    started = time.time()
    video = _resolve_video(video_id=video_id, project_id=project_id, path=path)
    if video.get("media_path"):
        abs_path = Path(str(video["media_path"]))
        normalized = str(video.get("path") or abs_path.name)
    else:
        abs_path, normalized = projects_mod._resolve_in_videos(video["project_id"], video["path"],
                                                               must_exist=True)
    sha256 = _sha256_file(abs_path)
    video = dict(video)
    video["path"] = normalized
    video["sha256"] = sha256
    try:
        video["size"] = abs_path.stat().st_size
    except OSError:
        video["size"] = 0
    version, existing = _target_version(video["video_id"], sha256)
    if existing is not None and not force:
        existing = dict(existing)
        if not existing.get("poster_url"):
            try:
                existing["poster_url"] = _ensure_poster(video, abs_path, generate=True)
            except Exception:
                pass
        existing = _record_video_urls(existing)
        if (not existing.get("segment_advice") or _charts_need_rebuild(existing)
                or _record_needs_r10(existing)):
            try:
                from . import material_index as _material_index
                existing = _material_index.enrich_diagnosis(existing, video=video,
                                                            build_index_if_missing=False)
            except Exception:
                pass
        existing = _finalize_cached_diagnosis(existing)
        return {"diagnosis": existing, "version": existing.get("version"),
                "diagnosis_id": existing.get("diagnosis_id"), "versions": _versions(video["video_id"]),
                "stored": False, "cached": True, "engine": "skill",
                "elapsed_ms": int((time.time() - started) * 1000)}
    analysis, meta = _skill_analyze_video(video)
    canonical = _canonical_score(analysis, meta)
    ai_result = _ai_diagnosis(analysis, video, api_key=api_key, model=model,
                              base_url=base_url, mode=mode, canonical=canonical)
    record = _record_from(analysis, video, ai_result, version, sha256, meta)
    record["duration_s"] = record.get("duration_s") or meta.get("duration_s")
    try:
        record["poster_url"] = _ensure_poster(video, abs_path, generate=True)
    except Exception:
        record["poster_url"] = None
    record = _record_video_urls(record)
    try:  # Round7：诊断详情增强（素材索引/量化图表/逐段建议/术语）
        from . import material_index as _material_index
        record = _material_index.enrich_diagnosis(record, analysis=analysis, video=video,
                                                  build_index_if_missing=True,
                                                  api_key=api_key, model=model, base_url=base_url)
    except Exception:
        traceback.print_exc()
    stored_path = _write_json(_video_dir(video["video_id"]) / (sha256[:12] + ".json"), record)
    return {"diagnosis": record, "version": record["version"],
            "diagnosis_id": record["diagnosis_id"], "versions": _versions(video["video_id"]),
            "stored": True, "cached": False,
            "engine": {"analysis": record.get("engine"), "diagnosis": record.get("engine", {}).get("diagnosis")},
            "stored_path": stored_path.name,
            "elapsed_ms": int((time.time() - started) * 1000)}


def _resolve_video(video_id: Optional[str] = None, project_id: Optional[str] = None,
                   path: Optional[str] = None) -> Dict[str, Any]:
    videos = _load_index()
    if video_id:
        entry = videos.get(str(video_id))
        if not isinstance(entry, dict):
            # 允许 sample-43 / sample-47（内置媒体）与未注册但已存在的历史记录
            vid = str(video_id)
            if vid.startswith("sample-") and MEDIA_FID_RE.match(vid.split("-", 1)[1]):
                fid = vid.split("-", 1)[1]
                media = media_file(fid)
                if media is None:
                    _err("VIDEO_NOT_FOUND", f"示例视频未随包提供：{fid}", ["检查 data/media 目录"], 404)
                return {"video_id": vid, "project_id": "sample", "path": f"{fid}.mp4",
                        "kind": "video", "media_fid": fid, "media_path": str(media)}
            directory = paths.userdata_diagnoses_dir() / vid if VIDEO_ID_RE.match(vid) else None
            if directory is not None and directory.is_dir():
                sample_record = next((r for r in _versions(vid)), None)
                if sample_record:
                    return {"video_id": vid, "project_id": sample_record.get("project_id"),
                            "path": sample_record.get("path"), "kind": "video"}
            _err("VIDEO_NOT_FOUND", f"video_id 不存在：{video_id}",
                 ["GET /api/projects/{id}/videos 查看视频列表",
                  "GET /api/videos 使用默认「我的视频」项目"], http_status=404)
        return dict(entry)
    if not path:
        _err("MISSING_VIDEO", "需要 video_id 或 project_id+path",
             ["POST {\"video_id\":\"v...\"}", "或 {\"project_id\":\"prj_...\",\"path\":\"videos/xx.mp4\"}"],
             http_status=400)
    pid, _summary = _ensure_project(project_id)
    try:
        _abs, normalized = projects_mod._resolve_in_videos(pid, str(path), must_exist=True)
    except Exception as exc:
        _err(str(getattr(exc, "code", "VIDEO_NOT_FOUND")),
             str(getattr(exc, "message", exc)) or f"视频不存在：{path}",
             list(getattr(exc, "next_steps", []) or ["GET /api/projects/{id}/videos 查看视频列表"]),
             http_status=int(getattr(exc, "http_status", 404)))
    kind = "video" if normalized.lower().endswith((".mp4", ".mov", ".webm", ".m4v", ".avi")) else "text"
    video_id2 = _register_video(pid, normalized, kind)
    return {"video_id": video_id2, "project_id": pid, "path": normalized, "kind": kind}


def list_all_videos(project_filter: Optional[str] = None) -> Dict[str, Any]:
    """「我的视频」聚合视图：默认合并所有项目的视频（默认项目优先 + 最近更新项目），
    ``project_filter`` 指定时只返回该项目。``video_id`` 由 project_id+path 派生，跨项目全局唯一。"""
    if project_filter:
        data = list_videos(project_filter)
        data["aggregate"] = False
        data["project_filter"] = str(project_filter)
        return data
    default_pid, default_summary = _ensure_project(None)
    payload: Dict[str, Any] = {}
    if projects_mod is not None:
        try:
            payload = projects_mod.list_projects(include_internal=True) or {}
        except Exception:
            payload = {}
    summaries = payload.get("projects") if isinstance(payload, dict) else []
    summaries = [item for item in (summaries or []) if isinstance(item, dict) and item.get("id")]
    if not any(str(item.get("id")) == default_pid for item in summaries):
        summaries.append({"id": default_pid, "name": default_summary.get("name")})
    default_items = [item for item in summaries if str(item.get("id")) == default_pid]
    others = [item for item in summaries if str(item.get("id")) != default_pid]
    others.sort(key=lambda item: str(item.get("updated_at") or item.get("created_at") or ""), reverse=True)
    ordered = default_items + others
    all_nodes: List[Dict[str, Any]] = []
    project_entries: List[Dict[str, Any]] = []
    stats = {"videos": 0, "diagnosed": 0, "pending": 0, "new_version": 0, "undiagnosed": 0}
    for summary in ordered:
        pid = str(summary.get("id") or "")
        if not pid:
            continue
        try:
            nodes = _project_video_nodes(pid)
        except Exception:
            continue
        for node in nodes:
            node["project_name"] = summary.get("name")
            node["project_is_default"] = str(pid) == default_pid
        all_nodes.extend(nodes)
        videos = len(nodes)
        diagnosed = sum(1 for node in nodes if node.get("status") in ("diagnosed", "new_version"))
        pending = videos - diagnosed
        news = sum(1 for node in nodes if node.get("has_new_version"))
        stats["videos"] += videos
        stats["diagnosed"] += diagnosed
        stats["pending"] += pending
        stats["new_version"] += news
        project_entries.append({"id": pid, "name": summary.get("name"),
                                "is_default": str(pid) == default_pid,
                                "videos": videos, "diagnosed": diagnosed, "pending": pending,
                                "new_version": news,
                                "updated_at": summary.get("updated_at") or summary.get("created_at")})
    stats["undiagnosed"] = stats["pending"]
    return {
        "videos": all_nodes,
        "total": len(all_nodes),
        "stats": stats,
        "projects": project_entries,
        "project_count": len(project_entries),
        "project": {"id": default_pid, "name": default_summary.get("name"), "is_default": True},
        "aggregate": True,
        "diagnosed_count": stats["diagnosed"],
        "pending_count": stats["pending"],
        "mode": "customer",
    }


# ---------------------------------------------------------------------------
# 查询 / 对比
# ---------------------------------------------------------------------------
def list_videos(project_id: Optional[str] = None) -> Dict[str, Any]:
    pid, summary = _ensure_project(project_id)
    nodes = _project_video_nodes(pid)
    diagnosed = sum(1 for node in nodes if node["status"] in ("diagnosed", "new_version"))
    pending = len(nodes) - diagnosed
    new_version = sum(1 for node in nodes if node["has_new_version"])
    stats = {"videos": len(nodes), "diagnosed": diagnosed, "pending": pending,
             "new_version": new_version, "undiagnosed": pending}
    project_info = {"id": pid, "name": summary.get("name"),
                    "is_default": bool(summary.get("is_default"))}
    for node in nodes:
        node["project_name"] = summary.get("name")
    return {"videos": nodes, "total": len(nodes), "stats": stats,
            "project": project_info, "projects": [dict(project_info, videos=len(nodes),
                                                       diagnosed=diagnosed, pending=pending)],
            "project_count": 1, "aggregate": False,
            "diagnosed_count": diagnosed, "pending_count": pending}


def get_latest_diagnosis(video_id: str) -> Dict[str, Any]:
    versions = _versions(str(video_id))
    if not versions:
        _err("DIAGNOSIS_NOT_FOUND", f"该视频还没有诊断记录：{video_id}",
             ["POST /api/diagnosis {\"video_id\":\"...\"} 生成诊断"], http_status=404)
    latest = _record_video_urls(dict(versions[-1]))
    if (not latest.get("segment_advice") or _charts_need_rebuild(latest)
            or _record_needs_r10(latest)):
        try:
            from . import material_index as _material_index
            latest = _material_index.enrich_diagnosis(latest, build_index_if_missing=False)
        except Exception:
            pass
    latest = _finalize_cached_diagnosis(latest)
    return {"video_id": video_id, "latest": latest,
            "diagnosis": latest, "versions": [_diagnosis_version_summary(item) for item in versions],
            "total": len(versions)}


def get_diagnosis(diagnosis_id: str) -> Dict[str, Any]:
    matched = DIAGNOSIS_ID_RE.match(str(diagnosis_id or ""))
    if not matched:
        _err("INVALID_DIAGNOSIS_ID", "diagnosis_id 非法（形如 v1234567890abc-abcdef123456）",
             ["使用 POST /api/diagnosis 返回的 diagnosis_id"], http_status=400)
    video_id = matched.group("video_id")
    sha12 = matched.group("sha")
    path = paths.userdata_diagnoses_dir() / video_id / (sha12 + ".json")
    record = _read_json(path, None)
    if not isinstance(record, dict):
        _err("DIAGNOSIS_NOT_FOUND", f"诊断不存在：{diagnosis_id}",
             ["GET /api/diagnosis?video_id= 查看该视频最新诊断与版本"], http_status=404)
    record = _record_video_urls(record)
    if (not record.get("segment_advice") or _charts_need_rebuild(record)
            or _record_needs_r10(record)):
        try:
            from . import material_index as _material_index
            record = _material_index.enrich_diagnosis(record, build_index_if_missing=False)
        except Exception:
            pass
    record = _finalize_cached_diagnosis(record)
    return record


def project_diagnoses(project_id: Optional[str] = None) -> Dict[str, Any]:
    pid, summary = _ensure_project(project_id)
    nodes = _project_video_nodes(pid)
    items: List[Dict[str, Any]] = []
    for node in nodes:
        for record in _versions(node["video_id"]):
            items.append({
                "diagnosis_id": record.get("diagnosis_id"),
                "video_id": node["video_id"],
                "path": node["path"],
                "name": node["name"],
                "version": record.get("version"),
                "created_at": record.get("created_at"),
                "score": (record.get("score") or {}).get("value"),
                "level": (record.get("level") or {}).get("code"),
                "sha256": record.get("sha256"),
            })
    items.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
    return {"diagnoses": items, "total": len(items),
            "project": {"id": pid, "name": summary.get("name")},
            "videos": len(nodes)}


def _issue_key(issue: Dict[str, Any]) -> str:
    text = str(issue.get("title") or issue.get("detail") or issue.get("id") or "")
    text = re.sub(r"\s+", "", text)[:40]
    return text or str(issue.get("id") or "")


def compare(video_id: str) -> Dict[str, Any]:
    versions = _versions(str(video_id))
    if len(versions) < 2:
        _err("NOT_ENOUGH_VERSIONS",
             "该视频只有一个诊断版本，重传新视频后会自动生成新版本并支持对比",
             ["先 POST /api/diagnosis 生成当前版本",
              "在「我的视频」重新上传同名视频后再次诊断"],
             http_status=409,
             details={"versions": len(versions)})
    previous, latest = versions[-2], versions[-1]
    previous = _finalize_cached_diagnosis(dict(previous))
    latest = _finalize_cached_diagnosis(dict(latest))
    old_score = _num((previous.get("score") or {}).get("value"))
    new_score = _num((latest.get("score") or {}).get("value"))
    score_delta = round(new_score - old_score, 2) if (new_score is not None and old_score is not None) else None
    old_issues = {_issue_key(item): item for item in (previous.get("issues") or []) if isinstance(item, dict)}
    new_issues = {_issue_key(item): item for item in (latest.get("issues") or []) if isinstance(item, dict)}
    fixed = [old_issues[key] for key in old_issues if key not in new_issues]
    new_problems = [new_issues[key] for key in new_issues if key not in old_issues]
    persistent = [new_issues[key] for key in new_issues if key in old_issues]
    advice_followups: List[Dict[str, Any]] = []
    for item in (previous.get("advice_top3") or previous.get("advice") or []):
        if not isinstance(item, dict):
            continue
        key = _issue_key({"title": item.get("title") or item.get("issue")})
        related_fixed = any(_issue_key(old) == key for old in fixed)
        advice_followups.append({
            "id": item.get("id"),
            "priority": item.get("priority"),
            "title": _safe_text(item.get("title"), 120),
            "suggestion": _safe_text(item.get("suggestion"), 200),
            "status": "improved" if related_fixed else "still_open",
            "status_plain": "本版已改善" if related_fixed else "仍待改进",
        })
    new_advice = [item for item in (latest.get("advice_top3") or latest.get("advice") or [])
                  if isinstance(item, dict)]
    return {
        "video_id": video_id,
        "latest": _diagnosis_summary(latest),
        "previous": _diagnosis_summary(previous),
        "versions": [_diagnosis_version_summary(item) for item in versions],
        "score_delta": score_delta,
        "score_delta_plain": (f"较上一版 {'+' if (score_delta or 0) >= 0 else ''}{score_delta}"
                              if score_delta is not None else "分数不可直接比较"),
        "level_changed": [previous.get("level"), latest.get("level")],
        "issues_fixed": fixed,
        "issues_new": new_problems,
        "issues_persistent": persistent,
        "issues_fixed_count": len(fixed),
        "issues_new_count": len(new_problems),
        "advice_followups": advice_followups,
        "advice_next": new_advice[:3],
        "summary": (f"较上一版分数 {'+' if (score_delta or 0) >= 0 else ''}{score_delta}"
                    if score_delta is not None else "版本已更新")
                   + f"，{len(fixed)} 个问题已改善，{len(new_problems)} 个新问题出现。",
        "created_at": _now(),
    }


# ---------------------------------------------------------------------------
# 视频元数据补全：duration_s（ffmpeg 探测 + 缓存）与 poster 缩略图
# ---------------------------------------------------------------------------
_MEDIA_META_LOCK = threading.RLock()


def _media_meta_path() -> Path:
    return paths.userdata_diagnoses_dir() / "_media_meta.json"


def _media_meta() -> Dict[str, Any]:
    with _MEDIA_META_LOCK:
        data = _read_json(_media_meta_path(), {})
        return data if isinstance(data, dict) else {}


def _save_media_meta(meta: Dict[str, Any]) -> None:
    try:
        _write_json(_media_meta_path(), meta)
    except OSError:
        pass


def _ffmpeg_bin() -> Optional[str]:
    try:
        return paths.resolve_ffmpeg()
    except Exception:
        return None


def _probe_duration(abs_path: Path) -> Optional[float]:
    ffmpeg = _ffmpeg_bin()
    if not ffmpeg:
        return None
    try:
        completed = subprocess.run([ffmpeg, "-hide_banner", "-i", str(abs_path)],
                                   capture_output=True, timeout=12)
    except Exception:
        return None
    output = (completed.stderr or b"") + (completed.stdout or b"")
    matched = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)",
                        output.decode("utf-8", "replace"))
    if not matched:
        return None
    try:
        hours, minutes, seconds = int(matched.group(1)), int(matched.group(2)), float(matched.group(3))
    except (TypeError, ValueError):
        return None
    return round(hours * 3600 + minutes * 60 + seconds, 2)


def _duration_for(video_id: str, abs_path: Path) -> Optional[float]:
    meta = _media_meta()
    entry = meta.get(video_id) if isinstance(meta.get(video_id), dict) else {}
    if entry.get("duration_s") is not None:
        return _num(entry.get("duration_s"))
    duration = _probe_duration(abs_path)
    if duration is not None:
        meta[video_id] = {**(entry or {}), "duration_s": duration, "updated": _now()}
        _save_media_meta(meta)
    return duration


def _thumb_dir() -> Path:
    directory = paths.userdata_diagnoses_dir() / "_posters"
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return directory


def _poster_path(video_id: str) -> Path:
    return _thumb_dir() / f"{video_id}.jpg"


def _poster_abs(video: Dict[str, Any]) -> Optional[Path]:
    media_path = video.get("media_path")
    if media_path:
        return Path(str(media_path))
    if projects_mod is None:
        return None
    try:
        abs_path, _ = projects_mod._resolve_in_videos(str(video.get("project_id") or ""),
                                                      str(video.get("path") or ""), must_exist=True)
        return abs_path
    except Exception:
        return None


POSTER_DIR_NAME = ".posters"
POSTER_MAX_BYTES = 200 * 1024


def _sanitize_poster_name(rel_path: str) -> str:
    name = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff._-]+", "_", str(rel_path or ""))
    name = name.strip("._") or "video"
    return (name[:120] + ".jpg")


def _project_poster_path(project_id: str, rel_path: str) -> Path:
    directory = paths.userdata_projects_dir() / project_id / "videos" / POSTER_DIR_NAME
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return directory / _sanitize_poster_name(rel_path)


def _extract_first_frame(abs_path: Path, target: Path) -> bool:
    ffmpeg = _ffmpeg_bin()
    if not ffmpeg or not abs_path.is_file():
        return False
    attempts = [
        ["-vf", "scale=480:-2", "-q:v", "5"],
        ["-vf", "scale=320:-2", "-q:v", "8"],
    ]
    for extra in attempts:
        try:
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                            "-ss", "0.5", "-i", str(abs_path), "-frames:v", "1"]
                           + extra + [str(target)], capture_output=True, timeout=25)
        except Exception:
            continue
        try:
            if target.is_file() and 0 < target.stat().st_size <= POSTER_MAX_BYTES:
                return True
        except OSError:
            pass
    try:
        if target.is_file() and target.stat().st_size > POSTER_MAX_BYTES:
            target.unlink(missing_ok=True)
    except OSError:
        pass
    return False


def _ensure_poster(video: Dict[str, Any], abs_path: Optional[Path] = None,
                   generate: bool = True) -> Optional[str]:
    """返回 poster 的静态 URL（项目视频 → asset?videos/.posters/...；示例媒体 → /api/videos/{id}/poster.jpg）。"""
    video_id = str(video.get("video_id") or "")
    if not video_id:
        return None
    if abs_path is None:
        abs_path = _poster_abs(video)
    if video.get("media_path"):
        poster = _poster_path(video_id)
        if poster.is_file() and poster.stat().st_size > 0:
            return f"/api/videos/{video_id}/poster.jpg"
        if generate and abs_path is not None and _extract_first_frame(abs_path, poster):
            return f"/api/videos/{video_id}/poster.jpg"
        return None
    project_id = str(video.get("project_id") or "")
    rel_path = str(video.get("path") or "")
    if not project_id or not rel_path:
        return None
    poster = _project_poster_path(project_id, rel_path)
    if not poster.is_file() and generate and abs_path is not None:
        _extract_first_frame(abs_path, poster)
    if not poster.is_file():
        return None
    # 统一走 poster 路由（静态 Range 可访问；避免 asset 路径对隐藏目录的过滤）
    return f"/api/videos/{video_id}/poster.jpg"


def _poster_file_for_video(video_id: str) -> Optional[Path]:
    """poster 路由用：项目视频取 .posters 文件，示例媒体取 userdata 缓存。"""
    try:
        video = _resolve_video(video_id=video_id)
    except Exception:
        return None
    if not isinstance(video, dict):
        return None
    if video.get("media_path"):
        poster = _poster_path(video_id)
        if poster.is_file() and poster.stat().st_size > 0:
            return poster
        abs_path = _poster_abs(video)
        if abs_path is not None and _extract_first_frame(abs_path, poster):
            return poster
        return None
    poster = _project_poster_path(str(video.get("project_id") or ""), str(video.get("path") or ""))
    if poster.is_file() and poster.stat().st_size > 0:
        return poster
    abs_path = _poster_abs(video)
    if abs_path is not None and _extract_first_frame(abs_path, poster):
        return poster
    return None


def _generate_poster(video_id: str, video: Dict[str, Any]) -> Optional[Path]:
    return _poster_file_for_video(video_id)


def _h_poster(req: Any) -> Any:
    video_id = str((req.params or {}).get("video_id") or "")
    try:
        video = _resolve_video(video_id=video_id)
    except Exception:
        video = None
    if not isinstance(video, dict):
        _err("VIDEO_NOT_FOUND", f"video_id 不存在：{video_id}",
             ["GET /api/videos 查看视频列表"], http_status=404)
    poster = _generate_poster(video_id, video)
    if poster is None:
        _err("POSTER_UNAVAILABLE", "该视频暂无法生成缩略图（ffmpeg 不可用或视频损坏）",
             ["前端可回退为视频首帧或占位图", "检查 ffmpeg 配置"], http_status=404)
    handler = getattr(req, "handler", None)
    sender = getattr(handler, "_send_file", None) if handler is not None else None
    if callable(sender):
        try:
            return sender(poster)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception:
            pass
    body = poster.read_bytes()
    handler.send_response(200)
    handler.send_header("Content-Type", "image/jpeg")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "private, max-age=3600")
    handler.end_headers()
    if getattr(handler, "command", "GET") != "HEAD":
        try:
            handler.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass
    return None


# ---------------------------------------------------------------------------
# 媒体样例（data/media/{fid}.mp4）
# ---------------------------------------------------------------------------
def media_file(fid: Any) -> Optional[Path]:
    name = str(fid or "").strip()
    name = name[:-4] if name.lower().endswith(".mp4") else name
    if not MEDIA_FID_RE.match(name):
        return None
    candidates = [paths.DATA_DIR / "media" / f"{name}.mp4",
                  paths.PRODUCT_ROOT / "data" / "media" / f"{name}.mp4"]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def sample_video_url(sample_id: Any) -> Optional[str]:
    fid = str(sample_id or "").strip()
    if media_file(fid) is not None:
        return f"/api/media/{quote(fid, safe='')}.mp4"
    return None


def _serve_media(req: Any, fid: str) -> Any:
    target = media_file(fid)
    if target is None:
        _err("MEDIA_NOT_FOUND", f"示例视频未随包提供：{fid}",
             ["检查 data/media 目录", "GET /api/samples 查看带 sample_video_url 的样例"],
             http_status=404)
    handler = getattr(req, "handler", None)
    sender = getattr(handler, "_send_file", None) if handler is not None else None
    if callable(sender):
        try:
            return sender(target)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception:
            pass
    # 兜底：自带 Range 实现
    size = target.stat().st_size
    header = ""
    headers = getattr(req, "headers", None) or {}
    try:
        header = str(headers.get("Range") or "")
    except Exception:
        header = ""
    start, end, partial = 0, size - 1, False
    if header.startswith("bytes="):
        spec = header[len("bytes="):].split(",")[0].strip()
        try:
            if spec.startswith("-"):
                start = max(0, size - int(spec[1:]))
            else:
                parts = spec.split("-")
                start = int(parts[0] or 0)
                if len(parts) > 1 and parts[1]:
                    end = min(size - 1, int(parts[1]))
            if start >= size or start > end:
                handler.send_response(416)
                handler.send_header("Content-Range", f"bytes */{size}")
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return None
            partial = True
        except (ValueError, IndexError):
            start, end, partial = 0, size - 1, False
    length = end - start + 1
    handler.send_response(206 if partial else 200)
    handler.send_header("Content-Type", "video/mp4")
    handler.send_header("Content-Length", str(length))
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Cache-Control", "private, max-age=0")
    handler.send_header("X-Content-Type-Options", "nosniff")
    if partial:
        handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    handler.end_headers()
    if getattr(handler, "command", "GET") == "HEAD":
        return None
    try:
        with open(target, "rb") as handle:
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
    return None


# ---------------------------------------------------------------------------
# 对话：上下文注入 + skill/LLM 双通道
# ---------------------------------------------------------------------------
PRESETS = [
    {"id": "why_no_enter", "label": "为什么没把人带进直播间？",
     "prompt": "这条视频为什么没把人带进直播间？按 skill 口径给结论和依据。",
     "requires_context": True},
    {"id": "top3_fix", "label": "给我 3 条最值得改的",
     "prompt": "按 skill 建议给我 3 条最值得改的点，按优先级排序，给出改前/改后。",
     "requires_context": True},
    {"id": "compare_last", "label": "和上一版比，哪里变好了？",
     "prompt": "和上一次版本比，哪里变好了、哪里还没解决？",
     "requires_context": True},
    {"id": "score_meaning", "label": "这个分数代表什么？",
     "prompt": "这个分数和档位代表什么？客户能听懂的解释。",
     "requires_context": True},
]


def get_presets() -> List[Dict[str, Any]]:
    return [dict(item) for item in PRESETS]


def _video_summary_context(video: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "video_id": video.get("video_id"),
        "filename": video.get("name") or Path(str(video.get("path") or "")).name,
        "duration_s": video.get("duration_s"),
        "status": video.get("status"),
        "project_id": video.get("project_id"),
        "path": video.get("path"),
    }


def build_context(video_id: Optional[str] = None,
                  diagnosis_id: Optional[str] = None) -> Dict[str, Any]:
    """拼装 /api/chat 的上下文（视频 + 诊断 + 对比 + 历史摘要）。"""
    context: Dict[str, Any] = {}
    record: Optional[Dict[str, Any]] = None
    if diagnosis_id:
        record = get_diagnosis(diagnosis_id)
        video_id = video_id or record.get("video_id")
    video: Optional[Dict[str, Any]] = None
    if video_id:
        try:
            resolved = _resolve_video(video_id=str(video_id))
        except Exception:
            resolved = None
        if resolved:
            video = _video_summary_context(resolved)
        if record is None:
            try:
                record = get_latest_diagnosis(str(video_id))["latest"]
            except Exception:
                record = None
    if video:
        context["video"] = video
    if record:
        context["diagnosis"] = {
            "diagnosis_id": record.get("diagnosis_id"),
            "version": record.get("version"),
            "conclusion": record.get("conclusion"),
            "score": record.get("score"),
            "level": record.get("level"),
            "issues": record.get("issues"),
            "advice_top3": record.get("advice_top3"),
            "evidence": record.get("evidence"),
            "caliber": record.get("caliber"),
            "caliber_note": record.get("caliber_note"),
            "l1": record.get("l1"),
        }
        try:  # Round7：把素材索引放进对话上下文（AI 侧自动摘要）
            from . import material_index as _material_index
            _video = {"video_id": video_id, "project_id": (record.get("project_id") or video.get("project_id")),
                      "path": record.get("path") or video.get("path")}
            _index = _material_index._read_index(_video)
            if _index is None:
                try:
                    _index = _material_index.get_index(video_id=str(video_id)).get("index")
                except Exception:
                    _index = None
            if _index is not None:
                context["index"] = _index
                context["index_summary"] = _material_index.summarize_index(_index)
        except Exception:
            pass
        if video_id:
            try:
                versions = _versions(str(video_id))
                if len(versions) >= 2:
                    context["compare"] = {
                        "score_delta": compare(video_id).get("score_delta"),
                        "issues_fixed": [i.get("title") for i in compare(video_id).get("issues_fixed") or []],
                        "issues_new": [i.get("title") for i in compare(video_id).get("issues_new") or []],
                        "advice_followups": compare(video_id).get("advice_followups"),
                    }
            except Exception:
                pass
    return context


def _local_chat_reply(message: str, context: Dict[str, Any], preset: Optional[str]) -> Dict[str, Any]:
    diagnosis = context.get("diagnosis") if isinstance(context.get("diagnosis"), dict) else {}
    video = context.get("video") if isinstance(context.get("video"), dict) else {}
    issues = diagnosis.get("issues") or []
    advice = diagnosis.get("advice_top3") or []
    compare_ctx = context.get("compare") if isinstance(context.get("compare"), dict) else {}
    score = (diagnosis.get("score") or {}).get("value")
    level = (diagnosis.get("level") or {}).get("label") or (diagnosis.get("level") or {}).get("code") or ""
    lines: List[str] = []
    if video.get("filename"):
        lines.append(f"先看这条视频（{video.get('filename')}）的诊断结论：")
    if diagnosis:
        lines.append(str(diagnosis.get("conclusion") or "").strip())
        if score is not None:
            lines.append(f"内容评分 {score}（{level}）——这是内容侧导流评估，不是成交承诺。")
        if issues:
            lines.append("关键原因：")
            for index, issue in enumerate(issues[:3], 1):
                lines.append(f"{index}. {issue.get('title')}：{issue.get('detail')}")
        if advice:
            lines.append("按诊断建议（优先级从高到低）：")
            for index, item in enumerate(advice[:3], 1):
                lines.append(f"{index}. [{item.get('priority')}] {item.get('title')}")
                if item.get("before") or item.get("after"):
                    lines.append(f"   改前：{item.get('before')}\n   改后：{item.get('after')}")
                if item.get("expected"):
                    lines.append(f"   预期：{item.get('expected')}")
        if preset == "compare_last" and compare_ctx:
            lines.append(f"和上一版比：{compare_ctx.get('score_delta')} 分，"
                         f"已改善 {len(compare_ctx.get('issues_fixed') or [])} 个问题，"
                         f"新增 {len(compare_ctx.get('issues_new') or [])} 个问题。")
        lines.append("如果这条视频已经按建议改过，重新上传后我可以做「上次 vs 本次」对比。")
    else:
        lines.append("当前没有绑定视频诊断。可以先在「我的视频」选择一条视频做诊断，"
                     "再针对它问导流效果；也可以直接问「底妆视频怎么拍更容易进人」。")
    reply = "\n".join(line for line in lines if str(line).strip())
    evidence = []
    for issue in issues[:3]:
        evidence.append({"id": issue.get("id"), "title": issue.get("title"),
                         "detail": issue.get("detail"), "source": "diagnosis"})
    if diagnosis.get("caliber"):
        evidence.append({"id": "caliber", "title": "口径说明",
                         "detail": str(diagnosis.get("caliber")), "source": "diagnosis"})
    return {"reply": reply, "effective_reply": reply, "evidence": evidence,
            "mode": "offline", "mode_scope": "customer", "generated_by": "skill",
            "context_used": bool(diagnosis or video), "preset": preset,
            "suggestions": [item.get("label") for item in PRESETS]}


def chat_reply(message: str, context: Optional[Dict[str, Any]] = None,
               preset: Optional[str] = None, mode: str = "customer",
               api_key: Optional[str] = None, model: Optional[str] = None,
               base_url: Optional[str] = None,
               history: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """统一对话：deepseek.chat（上下文注入）→ 本地 skill 摘要兜底。"""
    message = str(message or "").strip()
    if not message:
        _err("MISSING_MESSAGE", "缺少 message（或 messages 数组）",
             ["POST {\"message\":\"这条视频为什么没把人带进直播间？\",\"video_id\":\"v...\"}"],
             http_status=400)
    context = context if isinstance(context, dict) else {}
    messages: List[Dict[str, Any]] = []
    for item in (history or [])[-8:]:
        if isinstance(item, dict) and item.get("content"):
            role = "assistant" if str(item.get("role")) == "assistant" else "user"
            messages.append({"role": role, "content": str(item["content"])[:4000]})
    messages.append({"role": "user", "content": message[:4000]})
    fallback = _local_chat_reply(message, context, preset)
    try:
        from . import deepseek  # type: ignore
    except Exception:
        try:
            from core import deepseek  # type: ignore
        except Exception:
            return fallback
    attempts = [
        {"messages": messages, "api_key": api_key, "model": model, "base_url": base_url,
         "mode": mode, "context": context, "preset": preset, "return_evidence": True},
        {"messages": messages, "api_key": api_key, "model": model, "base_url": base_url,
         "mode": mode, "context": context},
        {"messages": messages, "api_key": api_key, "model": model, "base_url": base_url,
         "mode": mode},
        {"messages": messages, "api_key": api_key, "model": model, "base_url": base_url},
        {"messages": messages},
    ]
    result: Optional[Dict[str, Any]] = None
    last_error: Optional[str] = None
    for kwargs in attempts:
        try:
            result = deepseek.chat(**kwargs)  # type: ignore
            break
        except TypeError:
            continue
        except Exception as exc:  # 永不 500：回退本地 skill 摘要
            last_error = str(exc)
            result = None
            break
    if not isinstance(result, dict) or not str(result.get("reply") or "").strip():
        fallback["degraded_from"] = "deepseek_unavailable"
        if last_error:
            fallback["degraded_reason"] = last_error[:200]
        return fallback
    reply = str(result.get("reply") or "").strip()
    out = dict(result)
    out["reply"] = reply
    out["effective_reply"] = reply
    out.setdefault("mode", "offline")
    out["mode_scope"] = result.get("mode_scope") or ("provider" if mode == "provider" else "customer")
    out.setdefault("evidence", fallback.get("evidence") if not result.get("evidence") else result.get("evidence"))
    out["context_used"] = bool(context.get("diagnosis") or context.get("video"))
    out["preset"] = preset
    out["generated_by"] = result.get("generated_by") or ("deepseek" if out.get("mode") != "offline" else "skill")
    return out


def save_chat(video_id: Optional[str], messages: List[Dict[str, Any]],
              diagnosis_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if not video_id:
        return None
    if not VIDEO_ID_RE.match(str(video_id)):
        return None
    path = paths.userdata_chats_dir() / f"{video_id}.json"
    try:
        document = _read_json(path, {}) or {}
        turns = document.get("turns") if isinstance(document.get("turns"), list) else []
        turns.extend({"message": item.get("content"), "role": item.get("role"),
                      "at": _now(), "diagnosis_id": diagnosis_id}
                     for item in messages if isinstance(item, dict))
        _write_json(path, {"video_id": video_id, "diagnosis_id": diagnosis_id,
                           "updated": _now(), "turns": turns[-100:]})
    except OSError:
        return None
    return {"saved": True, "path": f"diagnoses-chat:{video_id}"}


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------
def _h_videos(req: Any) -> Dict[str, Any]:
    pid = (req.params or {}).get("project_id") or (req.query.get("project_id") or [None])[0]
    data = list_videos(pid)
    data["mode"] = "customer"
    if req.query.get("provider") or _provider_flag(req):
        data["mode"] = "provider"
    return _ok(data)


def _provider_flag(req: Any) -> bool:
    try:
        if str((req.query.get("provider") or [""])[0]) in ("1", "true"):
            return True
        headers = getattr(req, "headers", None) or {}
        if str(headers.get("X-Provider") or "") in ("1", "true"):
            return True
    except Exception:
        return False
    return False


def _h_videos_default(req: Any) -> Dict[str, Any]:
    query = req.query or {}
    requested = (query.get("project") or query.get("project_id") or [None])[0]
    data = list_all_videos(str(requested) if requested else None)
    if _provider_flag(req):
        data["mode"] = "provider"
    return _ok(data)


def _h_diagnosis_create(req: Any) -> Any:
    body = req.json() if req.method == "POST" else {}
    video_id = body.get("video_id") or body.get("id")
    sample_id = body.get("sample_id") or body.get("sample")
    if not video_id and sample_id is not None:
        video_id = "sample-" + str(sample_id).strip().lstrip("sample-")
    project_id = body.get("project_id")
    path = body.get("path")
    if not video_id and not (project_id and path):
        _err("MISSING_VIDEO", "需要 video_id，或 project_id + path",
             ["GET /api/projects/{id}/videos 取 video_id",
              "POST {\"project_id\":\"prj_...\",\"path\":\"videos/xx.mp4\"}"], http_status=400)
    headers = getattr(req, "headers", None) or {}
    api_key = headers.get("X-DeepSeek-Key") or body.get("api_key")
    model = headers.get("X-DeepSeek-Model") or body.get("model")
    if str(video_id or "").startswith("sample-") and not body.get("force"):
        started = time.time()
        try:
            seeded = _ensure_sample_diagnosis(str(video_id)[len("sample-"):])
        except Exception:
            seeded = None
        if seeded is not None and seeded.get("latest"):
            record = seeded["latest"]
            if not _provider_request(req, body):
                record = sanitize_customer(record)
            return _ok({"diagnosis": record, "poster_url": record.get("poster_url"),
                        "video_url": record.get("video_url"),
                        "media_url": record.get("media_url"),
                        "diagnosis_id": record.get("diagnosis_id"),
                        "video_id": record.get("video_id"), "version": record.get("version"),
                        "versions": [_diagnosis_version_summary(item) for item in seeded["versions"]],
                        "stored": True, "cached": True, "seeded": True,
                        "engine": record.get("engine"),
                        "elapsed_ms": int((time.time() - started) * 1000)}, status="diagnosed")
    result = run_diagnosis(video_id=video_id, project_id=project_id, path=path,
                           force=bool(body.get("force")),
                           api_key=api_key, model=model,
                           base_url=body.get("base_url"),
                           mode=str(body.get("mode") or "customer"))
    version = result.get("version")
    _err_if_failed = result.get("diagnosis", {}).get("status") == "failed"
    diagnosis_record = result.get("diagnosis") or {}
    if len(diagnosis_record.get("segment_advice") or []) < 5:
        try:
            from . import material_index as _material_index
            diagnosis_record = _material_index.enrich_diagnosis(
                dict(diagnosis_record), video=None, build_index_if_missing=True,
                api_key=api_key, model=model, base_url=body.get("base_url"))
            result["diagnosis"] = diagnosis_record
        except Exception:
            traceback.print_exc()
    payload = {
        "diagnosis": result.get("diagnosis"),
        "poster_url": diagnosis_record.get("poster_url"),
        "video_url": diagnosis_record.get("video_url"),
        "media_url": diagnosis_record.get("media_url"),
        "index_summary": diagnosis_record.get("index_summary"),
        "index_status": diagnosis_record.get("index_status"),
        "charts": diagnosis_record.get("charts"),
        "segment_advice": diagnosis_record.get("segment_advice") or [],
        "structured_advice": diagnosis_record.get("structured_advice") or {"summary": "", "steps": []},
        "summary": diagnosis_record.get("summary") or "",
        "stages": diagnosis_record.get("stages") or [],
        "stage_analysis": diagnosis_record.get("stage_analysis") or {},
        "coverage": diagnosis_record.get("coverage") or {},
        "missing_stages": list(diagnosis_record.get("missing_stages") or []),
        "missing_stage_advice": list(diagnosis_record.get("missing_stage_advice") or []),
        "advice_summary": diagnosis_record.get("advice_summary") or {},
        "kept_segments": list(diagnosis_record.get("kept_segments") or []),
        "key_reasons": diagnosis_record.get("key_reasons") or diagnosis_record.get("issues") or [],
        "sanitized_fields": list(diagnosis_record.get("sanitized_fields") or []),
        "sanitize_covered_fields": list(diagnosis_record.get("sanitize_covered_fields") or []),
        "assessment": diagnosis_record.get("assessment"),
        "basic_assessment": diagnosis_record.get("assessment"),
        "glossary_ids": diagnosis_record.get("glossary_ids") or [],
        "diagnosis_id": result.get("diagnosis_id"),
        "video_id": (result.get("diagnosis") or {}).get("video_id"),
        "version": version,
        "versions": [_diagnosis_version_summary(item) for item in result.get("versions") or []],
        "stored": result.get("stored"),
        "cached": result.get("cached"),
        "engine": result.get("engine"),
        "elapsed_ms": result.get("elapsed_ms"),
    }
    if not _provider_request(req, body):
        payload = sanitize_customer(payload)
    return _ok(payload, status="diagnosed")


def _h_diagnosis_get(req: Any) -> Any:
    query = req.query or {}
    video_id = (query.get("video_id") or query.get("id") or [None])[0]
    sample_id = (query.get("sample") or query.get("sample_id") or [None])[0]
    if not video_id and sample_id is not None:
        video_id = "sample-" + str(sample_id).strip().lstrip("sample-")
    if not video_id:
        project_id = (query.get("project_id") or [None])[0]
        data = project_diagnoses(project_id)
        return _ok(data)
    if (query.get("version") or [None])[0]:
        versions = _versions(str(video_id))
        wanted = int((query.get("version") or ["0"])[0] or 0)
        for record in versions:
            if int(record.get("version") or 0) == wanted:
                return _ok({"video_id": video_id, "latest": record, "diagnosis": record,
                            "versions": [_diagnosis_version_summary(item) for item in versions]})
        _err("DIAGNOSIS_NOT_FOUND", f"该视频没有第 {wanted} 版诊断", http_status=404)
    video_id = str(video_id)
    try:
        payload = get_latest_diagnosis(video_id)
        if not _provider_request(req):
            payload = sanitize_customer(payload)
        return _ok(payload)
    except skill_bridge.SkillBridgeError as exc:
        if str(getattr(exc, "code", "")) != "DIAGNOSIS_NOT_FOUND":
            raise
        # 示例视频首访：从随包快照惰性生成（毫秒级），避免前端 404 后回退旧历史值
        if video_id.startswith("sample-"):
            fid = video_id[len("sample-"):]
            started = time.time()
            try:
                seeded = _ensure_sample_diagnosis(fid)
            except Exception:
                seeded = None
            if seeded is not None and seeded.get("latest"):
                seeded["latency_ms"] = int((time.time() - started) * 1000)
                seeded["stored"] = True
                if not _provider_request(req):
                    seeded = sanitize_customer(seeded)
                return _ok(seeded)
        raise


def _h_diagnosis_detail(req: Any) -> Dict[str, Any]:
    diagnosis_id = str((req.params or {}).get("diagnosis_id") or "")
    if diagnosis_id == "overview":  # Round7 诊断总览（路由顺序兼容）
        try:
            from . import material_index as _material_index
            query = req.query or {}
            return _ok(_material_index.diagnosis_overview(
                status=(query.get("status") or [None])[0],
                sort=(query.get("sort") or [None])[0]))
        except Exception:
            traceback.print_exc()
            _err("OVERVIEW_FAILED", "诊断总览生成失败", ["GET /api/videos 查看视频列表"], http_status=500)
    payload = get_diagnosis(diagnosis_id)
    if not _provider_request(req):
        payload = sanitize_customer(payload)
    return _ok(payload)


def _h_diagnosis_chat(req: Any) -> Dict[str, Any]:
    body = req.json()
    diagnosis_id = str((req.params or {}).get("diagnosis_id") or body.get("diagnosis_id") or "")
    message = str(body.get("message") or "").strip()
    if not message and isinstance(body.get("messages"), list):
        for item in reversed(body["messages"]):
            if isinstance(item, dict) and item.get("role") == "user" and item.get("content"):
                message = str(item["content"])
                break
    if not message:
        _err("MISSING_MESSAGE", "缺少 message", ["POST {\"message\":\"这条视频怎么改？\"}"], 400)
    api_key = getattr(req, "headers", {}).get("X-DeepSeek-Key") or body.get("api_key")
    mode = "provider" if body.get("provider") else "customer"
    context = build_context(diagnosis_id=diagnosis_id)
    result = chat_reply(message, context=context, preset=body.get("preset"), mode=mode,
                        api_key=api_key, model=body.get("model"), base_url=body.get("base_url"),
                        history=body.get("history") if isinstance(body.get("history"), list) else None)
    result["diagnosis_id"] = diagnosis_id or (context.get("diagnosis") or {}).get("diagnosis_id")
    if mode != "provider":
        result = sanitize_chat_customer(result)
    return _ok(result, **result)


def _h_compare(req: Any) -> Dict[str, Any]:
    query = req.query or {}
    video_id = (query.get("video_id") or [None])[0]
    if not video_id:
        _err("MISSING_VIDEO_ID", "compare 需要 video_id",
             ["GET /api/projects/{id}/videos 取 video_id"], http_status=400)
    return _ok(compare(str(video_id)))


def _h_project_diagnoses(req: Any) -> Dict[str, Any]:
    pid = (req.params or {}).get("project_id")
    payload = project_diagnoses(pid)
    if not _provider_request(req):
        payload = sanitize_customer(payload)
    return _ok(payload)


def _h_media(req: Any) -> Any:
    fid = str((req.params or {}).get("fid") or "")
    return _serve_media(req, fid)


def _h_presets(req: Any) -> Dict[str, Any]:
    return _ok({"presets": get_presets()})



def register_routes(router: Any) -> None:
    if router is None or not hasattr(router, "add"):
        _err("BAD_ROUTER", "register_routes 需要带 add(method, pattern, handler) 的 router",
             http_status=500)
    routes = [
        ("GET", "/api/videos", _h_videos_default),
        ("GET", "/api/projects/{project_id}/videos", _h_videos),
        ("POST", "/api/diagnosis", _h_diagnosis_create),
        ("GET", "/api/diagnosis", _h_diagnosis_get),
        ("GET", "/api/diagnosis/{diagnosis_id}", _h_diagnosis_detail),
        ("POST", "/api/diagnosis/{diagnosis_id}/chat", _h_diagnosis_chat),
        ("GET", "/api/projects/{project_id}/diagnoses", _h_project_diagnoses),
        ("GET", "/api/compare", _h_compare),
        ("GET", "/api/chat/presets", _h_presets),
        ("GET", "/api/videos/{video_id}/poster.jpg", _h_poster),
        ("GET", "/api/media/{fid}.mp4", _h_media),
    ]
    for method, pattern, handler in routes:
        router.add(method, pattern, handler)


def capabilities() -> Dict[str, Any]:
    media = []
    for fid in ("43", "47"):
        if media_file(fid) is not None:
            media.append(f"/api/media/{fid}.mp4")
    return {
        "diagnosis": True,
        "diagnosis_versioned": True,
        "compare": True,
        "chat_context": True,
        "media_samples": media,
        "chat_presets": len(PRESETS),
    }


def available() -> bool:
    return True
