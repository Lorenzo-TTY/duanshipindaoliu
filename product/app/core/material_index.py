# -*- coding: utf-8 -*-
"""Round7 v3.1：素材自动拆解 + 统一索引（material_index.v1）+ ASR + 诊断总览/详情增强。

职责（task-40）：
- ``build_index``：视频 → ffmpeg 拆解（复用内置 skill）→ 旁注文案 / 可选 whisper ASR →
  可选 ``material_ai`` 结构化 → 统一索引 ``material_index.v1``（timeline/segments/keyframes/
  role/tags/summary/metrics/warnings）。
- 存储：``userdata/projects/<pid>/analysis/<key>/material_index.v1.json``（项目视频）；
  示例素材 43/47 支持随包预生成 ``data/media/index_43.json`` / ``index_47.json``。
- API：``POST/GET /api/videos/{video_id}/index``、``GET /api/projects/{pid}/indexes``、
  ``GET /api/diagnosis/overview``、``POST /api/videos/{video_id}/advice``、关键帧路由；
  并给诊断记录补 ``index_summary`` / ``charts`` / ``segment_advice`` / ``glossary_ids``。
- 客户可见内容禁内部词；ASR 不可用时明确 ``transcript.source=unavailable``，不伪造文本。
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from . import data_store, paths, skill_bridge

CST = timezone(timedelta(hours=8))
SCHEMA_VERSION = "material_index.v1"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,80}$")
FRAME_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")

ROLE_LABELS = {
    "hook": "开头钩子",
    "product": "产品与卖点",
    "proof": "证明与演示",
    "mechanism": "福利机制",
    "cta": "进房引导",
}
ROLE_KEYWORDS = {
    "hook": ("是不是", "姐妹", "有没有", "别再", "注意", "先别划走", "痛点", "问题", "终于", "谁懂", "黄黑皮", "油皮", "干皮"),
    "product": ("这款", "产品", "粉底", "气垫", "色号", "质地", "成分", "配方", "遮瑕", "持妆", "服帖", "控油", "提亮"),
    "proof": ("实测", "演示", "对比", "前后", "看看", "效果", "上脸", "试色", "蹭", "纸巾", "8小时", "打卡", "真实"),
    "mechanism": ("到手", "价格", "优惠", "送", "赠", "拍一发", "立减", "券", "福利", "划算", "库存", "限时", "机制"),
    "cta": ("进直播间", "点", "关注", "预约", "开播", "直播间", "左下角", "小黄车", "来看", "等你"),
}
TAG_KEYWORDS = {
    "痛点人群": ("黄黑皮", "油皮", "干皮", "敏感", "痘", "卡粉", "脱妆", "暗沉", "斑驳", "毛孔"),
    "价格利益": ("元", "价格", "到手", "优惠", "立减", "券", "便宜", "划算"),
    "赠品机制": ("送", "赠", "拍一发", "赠品", "小样", "加赠", "买一"),
    "效果证明": ("实测", "对比", "前后", "效果", "上脸", "试色", "持妆", "遮瑕"),
    "成分技术": ("成分", "配方", "技术", "专利", "精华", "保湿", "养肤"),
    "直播引导": ("直播间", "开播", "进房", "关注", "预约", "点左下角"),
}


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
    except (OSError, ValueError, UnicodeDecodeError):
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


def _num(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 2)


def _lazy_projects() -> Any:
    from . import projects  # noqa: F401  (延迟导入：避免 server 插件加载顺序问题)
    return projects


def _lazy_diagnosis() -> Any:
    from . import diagnosis  # noqa: F401
    return diagnosis


def _lazy_material_ai() -> Optional[Any]:
    try:
        from . import material_ai  # type: ignore
        return material_ai
    except Exception:
        try:
            from core import material_ai  # type: ignore
            return material_ai
        except Exception:
            return None


def _resolve_video(video_id: Optional[str] = None, project_id: Optional[str] = None,
                   path: Optional[str] = None) -> Dict[str, Any]:
    diagnosis = _lazy_diagnosis()
    return diagnosis._resolve_video(video_id=video_id, project_id=project_id, path=path)


def _video_key(video: Dict[str, Any]) -> str:
    return str(video.get("video_id") or "")


def _is_sample(video: Dict[str, Any]) -> bool:
    return bool(video.get("media_path")) or str(video.get("project_id") or "") == "sample"


def _sample_fid(video: Dict[str, Any]) -> Optional[str]:
    video_id = str(video.get("video_id") or "")
    if video_id.startswith("sample-"):
        return video_id[len("sample-"):]
    path = str(video.get("path") or "")
    matched = re.match(r"(\d+)\.mp4$", path)
    return matched.group(1) if matched else None


# ---------------------------------------------------------------------------
# 存储路径
# ---------------------------------------------------------------------------
def _index_roots() -> List[Path]:
    return [paths.userdata_diagnoses_dir() / "_indexes",
            paths.DATA_DIR / "media",
            paths.PRODUCT_ROOT / "data" / "media"]


def _sample_index_file(fid: str) -> Optional[Path]:
    for root in (paths.DATA_DIR / "media", paths.PRODUCT_ROOT / "data" / "media",
                 paths.userdata_diagnoses_dir() / "_indexes"):
        candidate = root / f"index_{fid}.json"
        if candidate.is_file():
            return candidate
    return None


def _sample_index_cache_path(video_id: str) -> Path:
    return paths.userdata_diagnoses_dir() / "_indexes" / f"{video_id}.json"


def index_path_for_project(project_id: str, rel_path: str) -> Optional[Path]:
    projects = _lazy_projects()
    try:
        _, rel = projects._resolve_in_videos(project_id, rel_path, must_exist=False)
        adir = projects._analysis_dir(project_id, rel)
        return adir / "material_index.v1.json"
    except Exception:
        return None


def _index_path(video: Dict[str, Any]) -> Optional[Path]:
    if _is_sample(video):
        return _sample_index_cache_path(_video_key(video))
    return index_path_for_project(str(video.get("project_id") or ""), str(video.get("path") or ""))


def _read_index(video: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    path = _index_path(video)
    if path is not None:
        document = _read_json(path, None)
        if isinstance(document, dict) and document.get("schema_version") == SCHEMA_VERSION:
            source = document.get("source") if isinstance(document.get("source"), dict) else {}
            return _ensure_r10_index(document, stage_hints=source.get("stage_timeline"))
    fid = _sample_fid(video)
    if fid:
        seed = _sample_index_file(fid)
        document = _read_json(seed, None) if seed else None
        if isinstance(document, dict) and document.get("schema_version") == SCHEMA_VERSION:
            source = document.get("source") if isinstance(document.get("source"), dict) else {}
            return _ensure_r10_index(document, stage_hints=source.get("stage_timeline"))
    return None


# ---------------------------------------------------------------------------
# 文案 / ASR
# ---------------------------------------------------------------------------
def _decode_text_bytes(data: bytes) -> str:
    """口播文案编码回退：utf-8(-sig) → gb18030 → utf-16(BOM) → latin-1。"""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        for encoding in ("utf-16", "utf-16-le", "utf-16-be"):
            try:
                text = data.decode(encoding)
                if text.strip():
                    return text
            except UnicodeDecodeError:
                continue
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk", "big5"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        # 乱码率过高（替换符/私用区）则继续尝试
        if text.count("\ufffd") > max(2, len(text) // 100):
            continue
        if text.strip():
            return text
    return data.decode("utf-8", "replace")


def _clock_seconds(value: str) -> Optional[float]:
    cleaned = str(value or "").strip().replace(",", ".")
    cleaned = re.sub(r"[^0-9:.]", "", cleaned)
    parts = [part for part in cleaned.split(":") if part != ""]
    try:
        numbers = [float(part) for part in parts]
    except ValueError:
        return None
    if not numbers:
        return None
    if len(numbers) == 1:
        return numbers[0]
    if len(numbers) == 2:
        return numbers[0] * 60 + numbers[1]
    return numbers[0] * 3600 + numbers[1] * 60 + numbers[2]


_TS_LINE_RE = re.compile(
    r"^\s*(?:[\[【(]?\s*(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?)\s*[\]】)]?)\s*"
    r"(?:(?:-->|-|–|—|~|至|到)\s*(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?))?\s*(.*)$")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?；;])")


def _parse_sidecar_segments(text: str, duration: Optional[float] = None) -> Dict[str, Any]:
    """解析口播文案为多段：支持 SRT / `00:06` 单独行 / `00:06 文本` / `[00:06] 文本` / `00:06-00:12 文本`。

    返回 {"segments":[{"start","end","text"}], "has_timestamps": bool}。
    """
    raw = str(text or "").replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")
    duration_value = _num(duration) or 0.0
    has_srt = any("-->" in line for line in lines)
    segments: List[Dict[str, Any]] = []
    if has_srt:
        current: Optional[Dict[str, Any]] = None
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.isdigit() and current is None:
                continue  # SRT 序号行
            if "-->" in stripped:
                if current is not None:
                    segments.append(current)
                left, _, right = stripped.partition("-->")
                start = _clock_seconds(left.strip().split(" ")[0])
                end = _clock_seconds(right.strip().split(" ")[0])
                current = {"start": start if start is not None else 0.0,
                           "end": end if end is not None else None, "lines": []}
                continue
            if current is not None:
                current["lines"].append(stripped)
        if current is not None:
            segments.append(current)
        for item in segments:
            item["text"] = " ".join(item.pop("lines")).strip()
    else:
        current = None
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            match = _TS_LINE_RE.match(stripped)
            if match and (match.group(1) or match.group(2)):
                if current is not None:
                    segments.append(current)
                start = _clock_seconds(match.group(1))
                end = _clock_seconds(match.group(2))
                rest = (match.group(3) or "").strip()
                current = {"start": start if start is not None else 0.0,
                           "end": end, "lines": [rest] if rest else []}
            elif current is not None:
                current["lines"].append(stripped)
            # 首行无时间戳的少量标题文本忽略
        if current is not None:
            segments.append(current)
        for item in segments:
            item["text"] = " ".join(item.pop("lines")).strip()
    segments = [item for item in segments if str(item.get("text") or "").strip()]
    if not segments and str(raw).strip():
        # 无时间戳：按句子均分（有 duration 按字数比例）
        sentences = [part.strip() for part in _SENTENCE_SPLIT_RE.split(str(raw)) if part.strip()]
        total_chars = sum(len(item) for item in sentences) or 1
        cursor = 0.0
        limit = duration_value if duration_value > 0 else max(6.0, len(sentences) * 2.5)
        for position, sentence in enumerate(sentences[:24]):
            share = max(0.5, limit * len(sentence) / total_chars)
            segments.append({"start": round(cursor, 2), "end": round(cursor + share, 2),
                             "text": sentence})
            cursor += share
    # 时间修正：无 end 用下一段 start；最后一段用 duration 或 +4s；单调递增
    for index, item in enumerate(segments):
        start = _num(item.get("start")) or 0.0
        end = _num(item.get("end"))
        if end is None or end <= start:
            if index + 1 < len(segments):
                end = _num(segments[index + 1].get("start")) or (start + 4.0)
            else:
                end = (duration_value if duration_value > start + 0.3 else start + 4.0)
                if index > 0 and end <= start:
                    end = start + 2.0
        item["start"] = round(max(0.0, start), 2)
        item["end"] = round(max(item["start"] + 0.4, float(end)), 2)
        item["text"] = str(item.get("text") or "").strip()
    # 去掉纯英文序号残留
    segments = [item for item in segments if item.get("text")]
    return {"segments": segments[:120], "has_timestamps": bool(has_srt or len(segments) > 1)}


def _sidecar_text(video: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """同目录 .txt/.srt 口播文案（返回 (text, source_label)）。"""
    abs_path = _abs_video_path(video)
    if abs_path is None:
        return None, None
    candidates: List[Path] = []
    for suffix in (".txt", ".srt", ".json"):
        candidates.append(abs_path.with_suffix(suffix))
    # 常见别名：时间轴文案.txt / 文案.txt / transcript.srt
    for alias in ("时间轴文案", "文案", "transcript", "字幕"):
        for suffix in (".txt", ".srt"):
            candidates.append(abs_path.parent / (alias + suffix))
    for candidate in candidates:
        if not candidate.is_file() or candidate == abs_path:
            continue
        try:
            text = _decode_text_bytes(candidate.read_bytes())
        except OSError:
            continue
        if text.strip():
            return text, candidate.name
    if _is_sample(video):
        fid = _sample_fid(video)
        if fid:
            for base in (paths.DATA_DIR / "media", paths.PRODUCT_ROOT / "data" / "media"):
                candidate = base / f"{fid}.txt"
                if candidate.is_file():
                    try:
                        return _decode_text_bytes(candidate.read_bytes()), candidate.name
                    except OSError:
                        pass
    return None, None


def _abs_video_path(video: Dict[str, Any]) -> Optional[Path]:
    media_path = video.get("media_path")
    if media_path:
        path = Path(str(media_path))
        return path if path.is_file() else None
    projects = _lazy_projects()
    try:
        abs_path, _ = projects._resolve_in_videos(str(video.get("project_id") or ""),
                                                  str(video.get("path") or ""), must_exist=True)
        return abs_path
    except Exception:
        return None


_ASR_CACHE: Dict[str, Any] = {}


def _asr_config() -> Dict[str, Any]:
    config = paths.cfg("asr", {}) or {}
    if not isinstance(config, dict):
        config = {}
    return {
        "enabled": bool(config.get("enabled", True)),
        "python": str(config.get("python") or
                      r"C:\Users\TT\AppData\Local\Programs\Python\Python311\python.exe"),
        "models": list(config.get("models") or ["small", "base", "tiny"]),
        "language": str(config.get("language") or "zh"),
        "timeout_s": float(config.get("timeout_s") or 300),
    }


def asr_available(force: bool = False) -> Dict[str, Any]:
    config = _asr_config()
    key = f"probe:{config['python']}"
    cached = _ASR_CACHE.get(key)
    if cached and not force:
        return cached
    result = {"available": False, "python": config["python"], "whisper": False, "models": []}
    if config["enabled"]:
        python = config["python"]
        if Path(python).is_file():
            try:
                completed = subprocess.run([python, "-c", "import whisper; print('ok')"],
                                           capture_output=True, timeout=30)
                if completed.returncode == 0 and b"ok" in (completed.stdout or b""):
                    result["available"] = True
                    result["whisper"] = True
                    # 已下载模型（best-effort，仅用于展示）
                    models_dir = Path(python).parent / ".." / "whisper_models"
                    result["models"] = config["models"]
            except Exception:
                pass
    _ASR_CACHE[key] = result
    return result


def _extract_audio(abs_path: Path, out_wav: Path) -> bool:
    ffmpeg = paths.resolve_ffmpeg()
    if not ffmpeg:
        return False
    try:
        completed = subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                                    "-i", str(abs_path), "-ar", "16000", "-ac", "1",
                                    "-c:a", "pcm_s16le", str(out_wav)],
                                   capture_output=True, timeout=120)
    except Exception:
        return False
    return completed.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 0


def _run_asr(video: Dict[str, Any], abs_path: Path) -> Dict[str, Any]:
    """可选 whisper 子进程转写；返回 {source, model, segments, confidence, warning}。"""
    config = _asr_config()
    availability = asr_available()
    video_id = _video_key(video)
    cache_path = paths.userdata_diagnoses_dir() / "_asr" / f"{video_id}.json"
    try:
        stamp = int(abs_path.stat().st_mtime)
    except OSError:
        stamp = 0
    cache = _read_json(cache_path, None)
    if isinstance(cache, dict) and cache.get("mtime") == stamp and cache.get("segments"):
        return {"source": "asr", "model": cache.get("model"), "segments": cache["segments"],
                "confidence": cache.get("confidence"), "cached": True, "warning": None}
    if not config["enabled"] or not availability.get("available"):
        return {"source": "unavailable", "model": None, "segments": [], "confidence": None,
                "warning": "本机未检测到可用的语音转写能力：本次仅拆解画面，未生成口播文本"}
    tmp_dir = paths.new_job_dir("asr")
    wav_path = tmp_dir / "audio16k.wav"
    if not _extract_audio(abs_path, wav_path):
        return {"source": "unavailable", "model": None, "segments": [], "confidence": None,
                "warning": "音频提取失败（ffmpeg），本次未生成口播文本"}
    python = availability["python"]
    language = config["language"]
    for model in config["models"]:
        out_dir = tmp_dir / ("whisper_" + re.sub(r"[^A-Za-z0-9_.-]", "_", str(model)))
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [python, "-m", "whisper", str(wav_path), "--model", str(model),
               "--language", language, "--output_format", "json",
               "--output_dir", str(out_dir), "--verbose", "False"]
        try:
            completed = subprocess.run(cmd, capture_output=True, timeout=config["timeout_s"])
        except Exception:
            continue
        if completed.returncode != 0:
            continue
        candidates = list(out_dir.glob("*.json"))
        payload = _read_json(candidates[0], None) if candidates else None
        if not isinstance(payload, dict):
            raw = (completed.stderr or b"").decode("utf-8", "replace").strip()
            continue
        segments = []
        confidences = []
        for item in payload.get("segments") or []:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            segments.append({"start": _num(item.get("start")) or 0.0,
                             "end": _num(item.get("end")) or 0.0, "text": text})
            if item.get("avg_logprob") is not None:
                confidences.append(float(item["avg_logprob"]))
        if not segments:
            continue
        confidence = _num(sum(confidences) / len(confidences)) if confidences else None
        result = {"source": "asr", "model": model, "segments": segments,
                  "confidence": confidence, "cached": False, "warning": None}
        try:
            _write_json(cache_path, {"mtime": stamp, "model": model, "segments": segments,
                                     "confidence": confidence, "created_at": _now()})
        except OSError:
            pass
        return result
    return {"source": "unavailable", "model": None, "segments": [], "confidence": None,
            "warning": "语音转写未成功（模型未就绪或超时），本次仅拆解画面"}


# ---------------------------------------------------------------------------
# 索引构建
# ---------------------------------------------------------------------------
def _role_of(text: str, start: float, duration: float) -> str:
    text = text or ""
    scores = {role: sum(1 for keyword in keywords if keyword in text)
              for role, keywords in ROLE_KEYWORDS.items()}
    position = (start / duration) if duration else 0.0
    if position < 0.18:
        scores["hook"] += 2
    elif position > 0.82:
        scores["cta"] += 2
    best = max(scores, key=lambda role: scores[role]) if scores else "product"
    if scores.get(best, 0) <= 0:
        if position < 0.18:
            return "hook"
        if position > 0.82:
            return "cta"
        return "product"
    return best


def _tags_of(text: str) -> List[str]:
    text = text or ""
    return [tag for tag, keywords in TAG_KEYWORDS.items()
            if any(keyword in text for keyword in keywords)]


def _shot_size(shot: Dict[str, Any]) -> str:
    stats = shot.get("stats") if isinstance(shot.get("stats"), dict) else {}
    skin = float(stats.get("skin_ratio") or 0)
    center = float(stats.get("center_skin") or 0)
    closeup = float(stats.get("closeup_ratio") or 0)
    if center > 0.3 or closeup > 0.45:
        return "近景特写"
    if skin > 0.15:
        return "中近景"
    return "中远景"


def _visual_summary(stage: str, shot_size: str, text: str, tags: List[str]) -> str:
    if "直播引导" in tags:
        action = "口播引导画面"
    elif "效果证明" in tags:
        action = "效果演示/对比画面"
    elif "价格利益" in tags or "赠品机制" in tags:
        action = "福利信息展示"
    elif stage in ("S1", "hook"):
        action = "开场口播"
    else:
        action = "产品展示"
    if shot_size == "近景特写":
        return f"{action}（近景特写，主体占画面较大）"
    if shot_size == "中近景":
        return f"{action}（中近景，真人/产品同框）"
    return f"{action}（中远景，环境与产品同框）"


def _build_timeline(segments: List[Dict[str, Any]], frames: List[Dict[str, Any]],
                    shots: List[Dict[str, Any]], duration: float,
                    keyframes_per_segment: int = 2) -> List[Dict[str, Any]]:
    timeline: List[Dict[str, Any]] = []
    if not segments:
        # 无线索：按镜头合并为 3-6 段
        if not shots:
            return timeline
        groups: List[List[Dict[str, Any]]] = []
        target = max(3, min(6, len(shots)))
        size = max(1, len(shots) // target)
        for index in range(0, len(shots), size):
            groups.append(shots[index:index + size])
        for index, group in enumerate(groups):
            start = _num(group[0].get("start")) or 0.0
            end = _num(group[-1].get("end")) or start
            stage = "S1" if index == 0 else ("S4" if index == len(groups) - 1 else "S2")
            segments.append({"start": start, "end": max(end, start + 0.5), "text": "",
                             "stage": stage, "estimated": True})
    for index, segment in enumerate(segments):
        start = _num(segment.get("start")) or 0.0
        end = _num(segment.get("end")) or start
        if end <= start:
            end = start + 1.0
        text = str(segment.get("text") or "").strip()
        role = _role_of(text, start, duration)
        tags = _tags_of(text)
        overlapping = [shot for shot in shots
                       if (_num(shot.get("end")) or 0) > start and (_num(shot.get("start")) or 0) < end]
        shot = overlapping[0] if overlapping else (shots[0] if shots else {})
        shot_size = _shot_size(shot)
        visual = {
            "summary": _visual_summary(str(segment.get("stage") or role), shot_size, text, tags),
            "shot_size": shot_size,
            "camera": "固定机位" if shot else "未知",
            "action": "口播/展示" if text else "画面展示",
            "keyframes": [],
        }
        for frame in frames:
            frame_t = _num(frame.get("t"))
            if frame_t is None or not (start - 0.05 <= frame_t <= end + 0.05):
                continue
            if len(visual["keyframes"]) >= keyframes_per_segment:
                break
            visual["keyframes"].append({"t": frame_t, "url": frame.get("url")})
        if not visual["keyframes"] and frames:
            nearest = min(frames, key=lambda item: abs((_num(item.get("t")) or 0) - start))
            visual["keyframes"].append({"t": _num(nearest.get("t")), "url": nearest.get("url")})
        summary = text[:40] if text else visual["summary"]
        timeline.append({
            "id": "seg_%02d" % (index + 1),
            "start": round(start, 2),
            "end": round(end, 2),
            "role": role,
            "role_label": ROLE_LABELS.get(role, "内容"),
            "summary": summary,
            "transcript": {"text": text},
            "visual": visual,
            "tags": tags,
            "quality": {"transcript_available": bool(text),
                        "keyframes_n": len(visual["keyframes"])},
        })
    return timeline


def _collect_summary(timeline: List[Dict[str, Any]]) -> Dict[str, Any]:
    buckets = {"hooks": [], "product_points": [], "proofs": [], "mechanism": [], "cta": []}
    role_to_bucket = {"hook": "hooks", "product": "product_points",
                      "proof": "proofs", "mechanism": "mechanism", "cta": "cta"}
    for item in timeline:
        bucket = role_to_bucket.get(str(item.get("role") or ""))
        text = str((item.get("transcript") or {}).get("text") or "").strip()
        if not bucket or not text:
            continue
        buckets[bucket].append({"segment_id": item.get("id"),
                                "time_range": {"start": item.get("start"), "end": item.get("end")},
                                "text": text[:200]})
    return buckets


def _decomp_path(video: Dict[str, Any]) -> Optional[Path]:
    if _is_sample(video):
        return paths.userdata_diagnoses_dir() / "_index_decomp" / f"{_video_key(video)}.json"
    projects = _lazy_projects()
    try:
        _, rel = projects._resolve_in_videos(str(video.get("project_id") or ""),
                                             str(video.get("path") or ""), must_exist=False)
        return projects._analysis_dir(str(video.get("project_id") or ""), rel) / "decomposition.json"
    except Exception:
        return None


def save_decomposition(video: Dict[str, Any], decomp: Dict[str, Any],
                       frames: Optional[List[Dict[str, Any]]] = None) -> None:
    path = _decomp_path(video)
    if path is None or not isinstance(decomp, dict) or not decomp:
        return
    document = dict(decomp)
    if frames:
        document["frames"] = frames
    try:
        _write_json(path, document)
    except OSError:
        pass


def load_persisted_decomposition(video: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    path = _decomp_path(video)
    if path is None or not path.is_file():
        return None
    document = _read_json(path, None)
    return document if isinstance(document, dict) and document else None


def transcript_text_from_index(index: Dict[str, Any]) -> Optional[str]:
    """把索引时间轴还原为带时间戳文案（供诊断复用，避免重复 ASR/拆解）。"""
    lines: List[str] = []
    for item in (index or {}).get("timeline") or []:
        if not isinstance(item, dict):
            continue
        text = str((item.get("transcript") or {}).get("text") or "").strip()
        if not text:
            continue
        start = float(item.get("start") or 0.0)
        end = float(item.get("end") or start)

        def _mmss(seconds: float) -> str:
            seconds = max(0.0, float(seconds))
            return "%02d:%05.2f" % (int(seconds // 60), seconds % 60)

        lines.append(f"{_mmss(start)} --> {_mmss(end)} {text}")
    return "\n".join(lines) if lines else None


def _file_mtime(path: Optional[Path]) -> float:
    if path is None:
        return 0.0
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _sidecar_changed(video: Dict[str, Any], abs_path: Optional[Path],
                     index: Dict[str, Any]) -> bool:
    """同目录文案/关键帧比索引新（或索引里没有外部关键帧）→ 需要重建吸收。"""
    if abs_path is None:
        return False
    index_file = _index_path(video)
    index_mtime = _file_mtime(index_file) or _file_mtime(_sample_index_file(_sample_fid(video) or ""))
    images, _label = _find_sidecar_images(abs_path)
    sidecar_mtime = 0.0
    for image in images:
        sidecar_mtime = max(sidecar_mtime, _file_mtime(image))
    for suffix in (".txt", ".srt"):
        sidecar_mtime = max(sidecar_mtime, _file_mtime(abs_path.with_suffix(suffix)))
    metrics = index.get("metrics") if isinstance(index.get("metrics"), dict) else {}
    external = int(metrics.get("external_keyframes") or 0)
    if images and external <= 0:
        return True
    if sidecar_mtime and sidecar_mtime > (index_mtime + 1.0 if index_mtime else 0.0):
        return True
    return False


def _unique_frame_urls(timeline: List[Dict[str, Any]]) -> List[str]:
    urls: List[str] = []
    for item in timeline or []:
        if not isinstance(item, dict):
            continue
        for frame in ((item.get("visual") or {}).get("keyframes") or []):
            url = frame.get("url") if isinstance(frame, dict) else None
            if url and url not in urls:
                urls.append(url)
    return urls


def _segment_frame_dir(video: Dict[str, Any]) -> Optional[Path]:
    if _is_sample(video):
        directory = paths.userdata_diagnoses_dir() / "_index_frames" / _video_key(video)
    else:
        projects = _lazy_projects()
        try:
            _, rel = projects._resolve_in_videos(str(video.get("project_id") or ""),
                                                 str(video.get("path") or ""), must_exist=False)
            directory = projects._analysis_dir(str(video.get("project_id") or ""), rel) / "frames"
        except Exception:
            return None
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    return directory


def _segment_frame_url(video: Dict[str, Any], name: str) -> str:
    if _is_sample(video):
        return f"/api/videos/{_video_key(video)}/index/frames/{name}"
    project_id = str(video.get("project_id") or "")
    projects = _lazy_projects()
    try:
        _, rel = projects._resolve_in_videos(project_id, str(video.get("path") or ""), must_exist=False)
        key = projects.analysis_key(rel)
    except Exception:
        key = "index"
    return (f"/api/projects/{quote(project_id, safe='')}/asset?path="
            + quote(f"analysis/{key}/frames/{name}", safe=""))


def _extract_frame_at(abs_path: Path, target: Path, seconds: float) -> bool:
    ffmpeg = paths.resolve_ffmpeg()
    if not ffmpeg or not abs_path.is_file():
        return False
    try:
        subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                        "-ss", f"{max(0.0, seconds):.2f}", "-i", str(abs_path),
                        "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "5", str(target)],
                       capture_output=True, timeout=25)
    except Exception:
        return False
    return target.is_file() and target.stat().st_size > 0


SIDECAR_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def _natural_key(text: str) -> List[Any]:
    parts = re.split(r"(\d+)", str(text))
    return [int(part) if part.isdigit() else part.lower() for part in parts]


def _find_sidecar_images(abs_path: Path) -> Tuple[List[Path], str]:
    """扫描视频同目录 keyframes//frames//*.jpg 等拆解文件夹素材（返回 (images, source_label)）。"""
    base = abs_path.parent
    directory = None
    for name in ("keyframes", "frames", "关键帧"):
        for candidate in (base / name, base / name.upper(), base / name.capitalize()):
            if candidate.is_dir():
                directory = candidate
                break
        if directory is not None:
            break
    if directory is not None:
        images = [path for path in directory.iterdir()
                  if path.is_file() and path.suffix.lower() in SIDECAR_IMAGE_EXTS]
        images.sort(key=lambda path: _natural_key(path.name))
        if images:
            return images, f"{directory.name}/"
    images = [path for path in base.iterdir()
              if path.is_file() and path.suffix.lower() in SIDECAR_IMAGE_EXTS
              and path != abs_path and not path.name.lower().startswith(("poster", "cover"))]
    images.sort(key=lambda path: _natural_key(path.name))
    return images, "同目录"


def _merge_sidecar_keyframes(video: Dict[str, Any], abs_path: Optional[Path],
                             timeline: List[Dict[str, Any]],
                             warnings: List[str]) -> List[Dict[str, Any]]:
    """把上传文件夹里的 keyframes/ 图片并入时间轴（按顺序均匀分配到各段），URL 可访问。"""
    if abs_path is None or not timeline:
        return timeline
    try:
        images, source_label = _find_sidecar_images(abs_path)
    except OSError:
        return timeline
    if not images:
        return timeline
    directory = _segment_frame_dir(video)
    if directory is None:
        return timeline
    segments = [item for item in timeline if isinstance(item, dict)]
    if not segments:
        return timeline
    merged_count = 0
    per_segment_cap = 4
    max_total = per_segment_cap * len(segments)
    selected = images[:max(1, max_total)]
    for position, image in enumerate(selected):
        segment_index = min(len(segments) - 1,
                            int(position * len(segments) / max(1, len(selected))))
        segment = segments[segment_index]
        name = f"side_{position + 1:03d}{image.suffix.lower()}"
        target = directory / name
        try:
            if not target.is_file() or target.stat().st_size != image.stat().st_size:
                shutil.copyfile(str(image), str(target))
        except OSError:
            continue
        if not target.is_file():
            continue
        url = _segment_frame_url(video, name)
        visual = segment.get("visual") if isinstance(segment.get("visual"), dict) else {}
        existing = visual.get("keyframes") if isinstance(visual.get("keyframes"), list) else []
        midpoint = None
        try:
            start = _num(segment.get("start")) or 0.0
            end = _num(segment.get("end")) or (start + 1.0)
            midpoint = round(start + (end - start) * 0.5, 2)
        except Exception:
            midpoint = 0.0
        visual["keyframes"] = existing + [{"t": midpoint, "url": url, "sidecar": True}]
        visual["summary"] = visual.get("summary") or "上传关键帧"
        segment["visual"] = visual
        merged_count += 1
    if merged_count:
        warnings.append(f"已合并{source_label}上传的关键帧 {merged_count} 张（按时间顺序分配到各段）")
    return timeline


def _ensure_segment_keyframes(video: Dict[str, Any], abs_path: Optional[Path],
                              timeline: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """保证每段有不同时间点的关键帧：优先复用未使用帧，否则按段中点 ffmpeg 抽取。

    （workspace 反馈：全部指向 f00001 片头黑帧，时间轴缩略图黑块。）
    """
    if not timeline:
        return timeline
    used: set = set()
    directory = _segment_frame_dir(video) if abs_path is not None else None
    extracted = 0
    max_extract = 24
    for index, item in enumerate(timeline):
        if not isinstance(item, dict):
            continue
        visual = item.get("visual") if isinstance(item.get("visual"), dict) else {}
        frames = visual.get("keyframes") if isinstance(visual.get("keyframes"), list) else []
        sidecar_frames = [frame for frame in frames
                          if isinstance(frame, dict) and frame.get("sidecar")]
        if sidecar_frames:
            picked = [frame for frame in sidecar_frames if frame.get("url") not in used][:4]
            picked = picked or sidecar_frames[:2]
            for frame in picked:
                if frame.get("url"):
                    used.add(frame.get("url"))
            visual["keyframes"] = picked
            item["visual"] = visual
            continue
        reused = None
        for frame in frames:
            if not isinstance(frame, dict):
                continue
            url = frame.get("url")
            if url and url not in used:
                reused = frame
                break
        if reused is not None:
            used.add(reused.get("url"))
            visual["keyframes"] = [reused]
            item["visual"] = visual
            continue
        start = _num(item.get("start")) or 0.0
        end = _num(item.get("end")) or (start + 1.0)
        if end <= start:
            end = start + 0.5
        midpoint = round(start + (end - start) * 0.5, 2)
        can_extract = (directory is not None and abs_path is not None
                       and extracted < max_extract and paths.ffmpeg_available())
        if can_extract:
            name = f"{item.get('id') or 'seg'}_{int(midpoint * 10):05d}.jpg"
            name = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
            target = directory / name
            ok = target.is_file() or _extract_frame_at(abs_path, target, midpoint)
            extracted += 1
            if ok:
                url = _segment_frame_url(video, name)
                visual["keyframes"] = [{"t": midpoint, "url": url}]
                item["visual"] = visual
                used.add(url)
                continue
        if reused is None and frames:
            first = frames[0] if isinstance(frames[0], dict) else None
            if first and first.get("url") not in used:
                used.add(first.get("url"))
                visual["keyframes"] = [first]
                item["visual"] = visual
    return timeline


def _persist_frames(video: Dict[str, Any], abs_path: Path, decomp: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把拆解帧持久化：项目视频 → analysis/<key>/frames；示例/外部 → userdata 缓存。"""
    video_id = _video_key(video)
    if _is_sample(video):
        target_dir = paths.userdata_diagnoses_dir() / "_index_frames" / video_id
    else:
        projects = _lazy_projects()
        try:
            frames = projects._prepare_frames(str(video.get("project_id") or ""),
                                              str(video.get("path") or ""), decomp)
            if frames:
                return frames
        except Exception:
            pass
        target_dir = paths.userdata_diagnoses_dir() / "_index_frames" / video_id
    frames = decomp.get("frames") if isinstance(decomp.get("frames"), list) else []
    job_id = str(decomp.get("job_id") or "")
    source_dir = skill_bridge.decompose_frames_dir(job_id) if job_id else None
    out: List[Dict[str, Any]] = []
    target_dir.mkdir(parents=True, exist_ok=True)
    for frame in frames[:120]:
        if not isinstance(frame, dict):
            continue
        name = Path(str(frame.get("file") or "")).name
        if not name:
            continue
        if source_dir is not None and (source_dir / name).is_file():
            try:
                shutil.copyfile(str(source_dir / name), str(target_dir / name))
            except OSError:
                continue
        if not (target_dir / name).is_file():
            continue
        item = dict(frame)
        item["file"] = name
        if _is_sample(video):
            item["url"] = f"/api/videos/{video_id}/index/frames/{name}"
        else:
            item["url"] = f"/api/videos/{video_id}/index/frames/{name}"
        out.append(item)
    return out


def _clean_text(text: Any) -> str:
    """客户可见文案清洗：不暴露内部文件名/字段/技术话术。"""
    text = str(text or "")
    replacements = (
        ("optimization_playbook.md", "优化手册"),
        ("transcript.segments", "逐句文案"),
        ("内置 v1 规则模型", "内置内容评估模型"),
        ("内置v1 规则模型", "内置内容评估模型"),
        ("内置v1规则模型", "内置内容评估模型"),
        ("（v1 规则模型）", "（内置内容评估模型）"),
        ("(v1 规则模型)", "（内置内容评估模型）"),
        ("v1 规则模型", "内容评估模型"),
        ("v1规则模型", "内容评估模型"),
        ("skill", "诊断引擎"),
        ("decompose", "拆解"),
        ("brief", "推广信息"),
        ("[mm:ss]", "时间点"),
    )
    lowered = text.lower()
    for needle, replacement in replacements:
        if needle in text:
            text = text.replace(needle, replacement)
        elif needle.lower() in lowered:
            text = re.sub(re.escape(needle), replacement, text, flags=re.IGNORECASE)
    text = text.replace("内置 内置", "内置").replace("内置内置", "内置")
    return text


# ---------------------------------------------------------------------------
# 构建入口
# ---------------------------------------------------------------------------
# ===========================================================================
# R10 v3.3：canonical timeline / 四阶段 / 覆盖 / 具体建议 / 关键原因
# ===========================================================================
STAGE_DEFS = (("hook", "钩子"), ("product", "产品介绍"),
              ("mechanism", "福利机制"), ("cta", "进房引导"))
STAGE_LABELS = dict(STAGE_DEFS)
STAGE_ORDER = [stage_id for stage_id, _label in STAGE_DEFS]
STAGE_ROLES = {"hook": "hook", "product": "product", "mechanism": "mechanism", "cta": "cta"}
_S_STAGE = {"S1": "hook", "S2": "product", "S3": "mechanism", "S4": "cta"}
MECHANISM_KEYWORDS = ("下单", "送", "赠", "到手", "优惠", "券", "活动", "买一送一", "拍一发",
                      "带走", "福利", "机制", "立减", "秒杀", "满减", "价格", "算下来", "一件只要")
CTA_KEYWORDS = ("直播间", "进房", "点击", "左下角", "赶紧", "冲", "预约", "关注", "快来",
                "等你", "拍", "下单", "小黄车", "购物车")
PRODUCT_KEYWORDS = ("粉底液", "气垫", "粉饼", "遮瑕", "提亮", "持妆", "成分", "质地", "妆效",
                    "适合", "肤质", "色号", "隔离", "防晒", "面霜", "精华", "口红", "唇")
AUDIENCE_WORDS = ("油皮", "干皮", "混油", "混干", "黄黑皮", "敏感肌", "痘肌", "学生",
                  "通勤", "宝妈", "熬夜", "姐妹", "新手")
PROBLEM_WORDS = ("卡粉", "脱妆", "暗沉", "斑驳", "毛孔", "出油", "干燥", "起皮", "浮粉", "氧化")
_AUTO_VISUAL = "自动补齐"


def _seg_text(seg: Dict[str, Any]) -> str:
    return str(((seg or {}).get("transcript") or {}).get("text") or "").strip()


def _seg_visual(seg: Dict[str, Any]) -> Dict[str, Any]:
    visual = (seg or {}).get("visual")
    return visual if isinstance(visual, dict) else {}


def _seg_visual_desc(seg: Dict[str, Any]) -> str:
    visual = _seg_visual(seg)
    shot = str(visual.get("shot_size") or "画面")
    action = str(visual.get("action") or "口播/展示")
    summary = str(visual.get("summary") or "").strip()
    if summary:
        return f"{shot}{action}（{summary}）"
    return f"{shot}{action}"


def _seg_keyframe(seg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    frames = (_seg_visual(seg).get("keyframes") or [])
    for frame in frames:
        if isinstance(frame, dict) and frame.get("url"):
            return frame
    return None


def _stage_hint(start: float, end: float, hints: Any) -> Optional[str]:
    if not isinstance(hints, list):
        return None
    best = None
    best_overlap = 0.0
    for hint in hints:
        if not isinstance(hint, dict):
            continue
        try:
            h_start = float(hint.get("start") or 0.0)
            h_end = float(hint.get("end") or 0.0)
        except (TypeError, ValueError):
            continue
        overlap = max(0.0, min(end, h_end) - max(start, h_start))
        if overlap > best_overlap:
            best_overlap = overlap
            best = str(hint.get("stage") or "").upper()
    return _S_STAGE.get(best) if best else None


def _classify_stage(start: float, end: float, duration: float, text: str,
                    role: str, hint: Optional[str], index: int, total: int,
                    hook_end: float) -> str:
    if end <= hook_end + 0.051:
        return "hook"
    combined = text or ""
    # 结尾段优先识别进房引导（避免「活动/拍一发」或分解 S3 提示被误判为福利机制）
    if index == total - 1 and any(word in combined for word in
                                  ("直播间", "进房", "点击", "左下角", "冲", "小黄车",
                                   "购物车", "赶紧", "预约")):
        return "cta"
    if hint and hint != "hook":
        return hint
    if any(word in combined for word in MECHANISM_KEYWORDS):
        return "mechanism"
    if (index == total - 1 or start >= duration * 0.78) and any(word in combined for word in CTA_KEYWORDS):
        return "cta"
    if hint == "hook" and start < hook_end and end > hook_end:
        return "hook"
    if role in ("hook",) and end <= hook_end + 0.2:
        return "hook"
    if role == "mechanism":
        return "mechanism"
    if role == "cta" and any(word in combined for word in CTA_KEYWORDS):
        return "cta"
    if any(word in combined for word in PRODUCT_KEYWORDS):
        return "product"
    if role in ("product", "proof"):
        return "product"
    if start >= duration * 0.85 and any(word in combined for word in CTA_KEYWORDS):
        return "cta"
    return "product"


def _strip_time_gap(gaps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cleaned = []
    for gap in gaps:
        try:
            start = round(float(gap.get("start") or 0.0), 2)
            end = round(float(gap.get("end") or 0.0), 2)
        except (TypeError, ValueError):
            continue
        if end - start <= 0.01:
            continue
        gap["start"], gap["end"] = start, end
        gap["label"] = f"{start:g}–{end:g}s"
        cleaned.append(gap)
    return cleaned


def _make_estimated_segment(start: float, end: float, neighbor: Dict[str, Any],
                            reason: str, segment_id: str) -> Dict[str, Any]:
    neighbor = neighbor if isinstance(neighbor, dict) else {}
    visual = dict(_seg_visual(neighbor))
    visual["summary"] = f"{_AUTO_VISUAL}：{reason}"
    visual["shot_size"] = visual.get("shot_size") or "中近景"
    visual["action"] = visual.get("action") or "口播/展示"
    text = _seg_text(neighbor)
    return {
        "id": segment_id,
        "start": round(float(start), 2),
        "end": round(float(end), 2),
        "role": neighbor.get("role") or "product",
        "role_label": neighbor.get("role_label") or ROLE_LABELS.get("product", "内容"),
        "summary": f"{_AUTO_VISUAL}：{reason}",
        "transcript": {"text": text},
        "visual": visual,
        "tags": list(neighbor.get("tags") or []),
        "quality": {"transcript_available": bool(text), "keyframes_n": len(visual.get("keyframes") or [])},
        "estimated": True,
    }


def _dedupe_join(texts: List[str]) -> str:
    """按句子拼接并去掉连续重复句（47 的补齐钩子段会重复第一句）。"""
    pieces: List[str] = []
    seen: Optional[str] = None
    for text in texts:
        for sentence in re.split(r"(?<=[。！？!?；;])", str(text or "")):
            sentence = sentence.strip()
            if not sentence or sentence == seen:
                continue
            pieces.append(sentence)
            seen = sentence
    return "".join(pieces)


def _stage_focus(index: Dict[str, Any], stage_id: str) -> Dict[str, Any]:
    """取某阶段台词最完整的一段作为关键原因证据（时间窗/原台词更聚焦）。"""
    members = [item for item in (index.get("timeline") or [])
               if isinstance(item, dict) and str(item.get("stage")) == stage_id]
    if not members:
        members = [item for item in (index.get("timeline") or []) if isinstance(item, dict)]
    if not members:
        return {"start": 0.0, "end": 0.0, "label": "全片", "text": "",
                "segment_id": None, "visual": "画面"}
    best = max(members, key=lambda item: len(_seg_text(item)))
    start = float(best.get("start") or 0.0)
    end = float(best.get("end") or start)
    return {"start": start, "end": end,
            "label": f"{start:g}–{end:g}s",
            "text": _seg_text(best) or ("画面：" + _seg_visual_desc(best)),
            "segment_id": best.get("id"),
            "visual": _seg_visual_desc(best)}


def _stage_summary(stage_id: str, members: List[Dict[str, Any]], duration: float) -> str:
    texts = " ".join(_seg_text(item) for item in members).strip()
    start = min((_num(item.get("start")) or 0.0) for item in members) if members else 0.0
    end = max((_num(item.get("end")) or 0.0) for item in members) if members else 0.0
    if not members:
        return f"全片没有{STAGE_LABELS.get(stage_id, stage_id)}阶段，需要补拍或补说。"
    if stage_id == "hook":
        if not texts:
            return f"开场 {start:g}–{end:g} 秒没有有效口播，观众刷到会直接划走。"
        return f"开场 {start:g}–{end:g} 秒用「{_safe_quote_fragment(texts, 46) or '本段台词'}」开场，负责让目标人群停下来。"
    if stage_id == "mechanism":
        return f"{start:g}–{end:g} 秒讲福利：「{_safe_quote_fragment(texts, 46) or '本段台词'}」，要让观众清楚现在买为什么划算。"
    if stage_id == "cta":
        return f"{start:g}–{end:g} 秒做进房引导：「{_safe_quote_fragment(texts, 46) or '暂无明确台词'}」，负责把观众送进直播间。"
    return f"{start:g}–{end:g} 秒讲产品：「{_safe_quote_fragment(texts, 46) or '本段台词'}」，负责把卖点讲清楚、给到可信理由。"


def _canonicalize_index(index: Dict[str, Any], stage_hints: Any = None) -> Dict[str, Any]:
    """把任意旧索引规范成 v3.3：首 0 末 duration、无空洞、钩子≤5s、四阶段、coverage/stages。"""
    if not isinstance(index, dict):
        return index
    duration = _num(index.get("duration_s"))
    timeline = [dict(item) for item in (index.get("timeline") or []) if isinstance(item, dict)]
    if duration is None or duration <= 0:
        duration = max((_num(item.get("end")) or 0.0) for item in timeline) if timeline else 0.0
    duration = round(float(duration or 0.0), 2)
    hints = stage_hints if isinstance(stage_hints, list) else None
    if hints is None:
        source = index.get("source") if isinstance(index.get("source"), dict) else {}
        hints = source.get("stage_timeline") if isinstance(source.get("stage_timeline"), list) else None
    segments: List[Dict[str, Any]] = []
    for position, item in enumerate(timeline):
        start = _num(item.get("start"))
        end = _num(item.get("end"))
        if start is None:
            continue
        start = max(0.0, float(start))
        if end is None or float(end) <= start:
            end = start + 0.5
        item["start"], item["end"] = start, float(end)
        item.setdefault("id", "seg_%02d" % (position + 1))
        item.setdefault("transcript", {"text": ""})
        item.setdefault("visual", {})
        segments.append(item)
    segments.sort(key=lambda item: (float(item.get("start") or 0.0), float(item.get("end") or 0.0)))
    # 去掉重叠（后段起点不得早于前段终点）
    cursor = 0.0
    normalized: List[Dict[str, Any]] = []
    for item in segments:
        start = float(item.get("start") or 0.0)
        end = float(item.get("end") or 0.0)
        start = max(start, cursor)
        if end <= start + 0.05:
            continue
        item["start"], item["end"] = start, end
        normalized.append(item)
        cursor = end
    segments = normalized
    gaps: List[Dict[str, Any]] = []
    if not segments:
        if duration > 0:
            segments = [_make_estimated_segment(0.0, duration, {}, "原数据没有可用的时间轴，整段自动补齐", "seg_auto_01")]
        else:
            return index
    # 首段：小偏差直接归零；明显从 0 之后开始（如 47 从 3.12s 起）补 estimated 钩子头段
    if float(segments[0].get("start") or 0.0) > 0.5:
        head_end = float(segments[0].get("start") or 0.0)
        head = _make_estimated_segment(0.0, head_end, segments[0],
                                       "开场缺少画面/口播，沿用第一句台词自动补齐", "seg_head_01")
        segments.insert(0, head)
        gaps.append({"start": 0.0, "end": round(head_end, 2),
                     "reason": "开场自动补齐", "estimated": True})
    else:
        segments[0]["start"] = 0.0
    # 补齐首段前的空洞 / 段间空洞
    filled: List[Dict[str, Any]] = []
    prev_end = 0.0
    gap_number = 0
    for position, item in enumerate(segments):
        start = float(item.get("start") or 0.0)
        if start > prev_end + 0.011:
            gap_number += 1
            neighbor = item if position == 0 else filled[-1]
            reason = ("开场缺少画面/口播，沿用第一句台词自动补齐" if position == 0
                      else "原数据缺段，按前后段内容自动补齐")
            gap_seg = _make_estimated_segment(prev_end, start, neighbor, reason,
                                              f"seg_gap_{gap_number:02d}")
            filled.append(gap_seg)
            gaps.append({"start": round(prev_end, 2), "end": round(start, 2),
                         "reason": "自动补齐", "estimated": True})
        filled.append(item)
        prev_end = max(prev_end, float(item.get("end") or 0.0))
    # 末段补到 duration（延伸最后一段而不是新增空洞）
    if duration > prev_end + 0.011:
        filled[-1]["end"] = duration
        gaps.append({"start": round(prev_end, 2), "end": duration,
                     "reason": "结尾自动补齐到视频结束", "estimated": True})
    # 钩子窗 0–min(5,duration)：切分跨 5s 的首段
    hook_end = min(5.0, duration) if duration > 0 else 5.0
    split_result: List[Dict[str, Any]] = []
    split_number = 0
    for item in filled:
        start = float(item.get("start") or 0.0)
        end = float(item.get("end") or 0.0)
        if start < hook_end - 0.001 and end > hook_end + 0.051:
            split_number += 1
            first = dict(item)
            first["id"] = str(item.get("id") or "seg") + "_hook"
            first["end"] = round(hook_end, 2)
            first["estimated"] = bool(item.get("estimated"))
            first["summary"] = str(item.get("summary") or "")
            second = dict(item)
            second["id"] = str(item.get("id") or "seg") + "_after"
            second["start"] = round(hook_end, 2)
            second["transcript"] = {"text": ""}
            second_visual = dict(_seg_visual(item))
            second_visual["summary"] = f"{_AUTO_VISUAL}：钩子窗后的延续画面（原段 {start:g}–{end:g}s）"
            second["visual"] = second_visual
            second["summary"] = f"{_AUTO_VISUAL}：钩子窗后的延续画面"
            second["estimated"] = True
            second["tags"] = list(item.get("tags") or []) + ["自动补齐"]
            second["quality"] = {"transcript_available": False,
                                 "keyframes_n": len(second_visual.get("keyframes") or [])}
            split_result.extend([first, second])
        else:
            split_result.append(item)
    # 稀疏 timeline：规范切到 ≥5 段（保证建议可按段一一对齐，不追加全局建议）
    while len(split_result) < 5:
        longest = None
        longest_index = -1
        for position, item in enumerate(split_result):
            span = float(item.get("end") or 0.0) - float(item.get("start") or 0.0)
            if span > 0.8 and (longest is None or span > longest):
                longest = span
                longest_index = position
        if longest_index < 0:
            break
        item = split_result[longest_index]
        start = float(item.get("start") or 0.0)
        end = float(item.get("end") or 0.0)
        midpoint = round(start + (end - start) / 2.0, 2)
        if midpoint <= start + 0.2 or midpoint >= end - 0.2:
            break
        first = dict(item)
        first["id"] = str(item.get("id") or "seg") + "_a"
        first["end"] = midpoint
        second = dict(item)
        second["id"] = str(item.get("id") or "seg") + "_b"
        second["start"] = midpoint
        second["transcript"] = {"text": ""}
        second_visual = dict(_seg_visual(item))
        second_visual["summary"] = f"{_AUTO_VISUAL}：为满足全片逐段建议自动拆分（原段 {start:g}–{end:g}s）"
        second["visual"] = second_visual
        second["summary"] = f"{_AUTO_VISUAL}：逐段建议拆分"
        second["estimated"] = True
        second["tags"] = list(item.get("tags") or []) + ["自动补齐"]
        second["quality"] = {"transcript_available": False,
                             "keyframes_n": len(second_visual.get("keyframes") or [])}
        split_result[longest_index] = first
        split_result.insert(longest_index + 1, second)
    # 重新排序 + 唯一 id + 阶段
    split_result.sort(key=lambda item: (float(item.get("start") or 0.0), float(item.get("end") or 0.0)))
    used_ids = set()
    final_timeline: List[Dict[str, Any]] = []
    for position, item in enumerate(split_result):
        segment_id = str(item.get("id") or f"seg_{position + 1:02d}")
        while segment_id in used_ids:
            segment_id += "x"
        used_ids.add(segment_id)
        item["id"] = segment_id
        start = float(item.get("start") or 0.0)
        end = float(item.get("end") or 0.0)
        text = _seg_text(item)
        role = str(item.get("role") or "product")
        hint = _stage_hint(start, end, hints)
        stage_id = _classify_stage(start, end, duration, text, role, hint,
                                   position, len(split_result), hook_end)
        if start < hook_end - 0.001 and end <= hook_end + 0.051:
            stage_id = "hook"
        item["stage"] = stage_id
        item["stage_label"] = STAGE_LABELS.get(stage_id, "内容")
        item["coverage"] = True
        item["estimated"] = bool(item.get("estimated"))
        item["role"] = STAGE_ROLES.get(stage_id, role)
        item["role_label"] = ROLE_LABELS.get(item["role"], "内容")
        item.setdefault("summary", text[:40] if text else _seg_visual(item).get("summary") or "")
        final_timeline.append(item)
    # 四阶段
    stages: List[Dict[str, Any]] = []
    missing: List[str] = []
    for stage_id, label in STAGE_DEFS:
        members = [item for item in final_timeline if item.get("stage") == stage_id]
        texts = [_seg_text(item) for item in members if _seg_text(item)]
        visuals = [_seg_visual_desc(item) for item in members]
        start = min((float(item.get("start") or 0.0)) for item in members) if members else 0.0
        end = max((float(item.get("end") or 0.0)) for item in members) if members else 0.0
        present = bool(members) and any(texts)
        if stage_id == "hook" and members:
            present = bool(texts) or any(visuals)
        if stage_id == "mechanism":
            present = any(any(word in text for word in MECHANISM_KEYWORDS) for text in texts)
        if stage_id == "cta":
            present = any(any(word in text for word in CTA_KEYWORDS) for text in texts)
        stage = {
            "id": stage_id, "order": STAGE_ORDER.index(stage_id) + 1, "label": label,
            "present": bool(present), "missing": not bool(present),
            "start": round(start, 2), "end": round(end, 2),
            "segment_ids": [item.get("id") for item in members],
            "transcript": _dedupe_join(texts),
            "visual": "；".join(visuals),
            "summary": _stage_summary(stage_id, members, duration),
            "estimated": any(bool(item.get("estimated")) for item in members),
        }
        stages.append(stage)
        if not present:
            missing.append(stage_id)
    covered = sum(max(0.0, float(item.get("end") or 0.0) - float(item.get("start") or 0.0))
                  for item in final_timeline)
    coverage = {
        "duration_s": duration,
        "covered_s": round(min(covered, duration), 2) if duration else 0.0,
        "coverage_pct": round(100.0 * (min(covered, duration) / duration), 1) if duration else 0.0,
        "gaps": _strip_time_gap(gaps),
        "segments_n": len(final_timeline),
        "estimated_segments": sum(1 for item in final_timeline if item.get("estimated")),
        "hook_end": round(hook_end, 2),
        "first_start": round(float(final_timeline[0].get("start") or 0.0), 2),
        "last_end": round(float(final_timeline[-1].get("end") or 0.0), 2),
    }
    index["timeline"] = final_timeline
    index["stages"] = stages
    index["coverage"] = coverage
    index["missing_stages"] = missing
    index["stage_analysis"] = {stage["id"]: {"present": stage["present"],
                                             "missing": stage["missing"],
                                             "start": stage["start"], "end": stage["end"],
                                             "summary": stage["summary"],
                                             "segment_ids": stage["segment_ids"]}
                               for stage in stages}
    index["duration_s"] = duration
    metrics = index.get("metrics") if isinstance(index.get("metrics"), dict) else {}
    metrics["segments_n"] = len(final_timeline)
    metrics["duration_s"] = duration
    metrics["keyframes_n"] = sum(len(((_seg_visual(item).get("keyframes")) or [])) for item in final_timeline)
    metrics["transcript_chars"] = sum(len(_seg_text(item)) for item in final_timeline)
    metrics["estimated_segments"] = coverage["estimated_segments"]
    index["metrics"] = metrics
    return index


def _needs_r10_index(index: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(index, dict):
        return True
    if not isinstance(index.get("stages"), list) or not isinstance(index.get("coverage"), dict):
        return True
    coverage = index.get("coverage") or {}
    if coverage.get("coverage_pct") != 100:
        return True
    return False


def _ensure_r10_index(index: Optional[Dict[str, Any]], stage_hints: Any = None) -> Optional[Dict[str, Any]]:
    if not isinstance(index, dict):
        return index
    if not _needs_r10_index(index):
        return index
    return _canonicalize_index(index, stage_hints=stage_hints)


def build_index(video_id: Optional[str] = None, project_id: Optional[str] = None,
                path: Optional[str] = None, force: bool = False, asr: Any = "auto",
                use_llm: bool = False, api_key: Optional[str] = None,
                model: Optional[str] = None, base_url: Optional[str] = None,
                mode: str = "customer") -> Dict[str, Any]:
    started = time.time()
    video = _resolve_video(video_id=video_id, project_id=project_id, path=path)
    existing = None if force else _read_index(video)
    if existing is not None:
        timeline_existing = existing.get("timeline") or []
        unique_existing = _unique_frame_urls(timeline_existing)
        abs_existing = _abs_video_path(video)
        stale_frames = (len(timeline_existing) >= 2 and len(unique_existing) < 2
                        and abs_existing is not None)
        stale_sidecar = False
        try:
            stale_sidecar = _sidecar_changed(video, abs_existing, existing)
        except Exception:
            stale_sidecar = False
        if not stale_frames and not stale_sidecar:
            source_existing = existing.get("source") if isinstance(existing.get("source"), dict) else {}
            existing = _ensure_r10_index(existing, stage_hints=source_existing.get("stage_timeline"))
            existing["index_summary"] = summarize_index(existing)
            return {"index": existing, "indexed": True, "cached": True,
                    "index_summary": existing["index_summary"],
                    "elapsed_ms": int((time.time() - started) * 1000)}
    abs_path = _abs_video_path(video)
    if abs_path is None:
        _err("VIDEO_NOT_FOUND", "视频文件不存在或已被移动",
             ["在「我的视频」重新上传该视频", "GET /api/videos 查看视频列表"], http_status=404)
    sidecar_text, sidecar_name = _sidecar_text(video)
    warnings: List[str] = []
    decomp: Dict[str, Any] = {}
    try:
        decomp = skill_bridge.decompose(str(abs_path), transcript_text=sidecar_text,
                                        video_id=_video_key(video))["data"]
    except Exception as exc:
        code = str(getattr(exc, "code", "DECOMPOSE_FAILED"))
        if sidecar_text:
            warnings.append("画面拆解失败，索引仅包含口播文案部分")
        else:
            _err(code, f"视频拆解失败：{str(getattr(exc, 'message', exc))}",
                 list(getattr(exc, "next_steps", []) or
                      ["确认视频为有效 mp4/mov", "检查 ffmpeg 是否可用"]),
                 http_status=int(getattr(exc, "http_status", 422)))
    duration = _num(decomp.get("duration_s")) or 0.0
    frames = _persist_frames(video, abs_path, decomp) if decomp else []
    if decomp:
        save_decomposition(video, decomp, frames)
    shots = decomp.get("shots") if isinstance(decomp.get("shots"), list) else []
    segments: List[Dict[str, Any]] = []
    transcript_meta: Dict[str, Any] = {"source": "unavailable", "model": None}
    if sidecar_text:
        parsed = _parse_sidecar_segments(sidecar_text, duration or None)
        segments = parsed.get("segments") or []
        if not segments:
            parsed = skill_bridge.parse_transcript(sidecar_text, duration or None)
            segments = parsed.get("segments") or []
        transcript_meta = {"source": "sidecar", "file": sidecar_name,
                           "has_timestamps": bool(parsed.get("has_timestamps")),
                           "chars": len(sidecar_text),
                           "segments_n": len(segments)}
    decomp_segments = decomp.get("segments") if isinstance(decomp.get("segments"), list) else []
    if not segments and decomp_segments:
        segments = [{"start": item.get("start"), "end": item.get("end"),
                     "text": str(item.get("text") or ""), "stage": item.get("stage")}
                    for item in decomp_segments if isinstance(item, dict)]
        if transcript_meta.get("source") == "unavailable":
            transcript_meta = {"source": "sidecar", "file": sidecar_name or "对齐文案"}
    asr_flag = asr if isinstance(asr, bool) else str(asr).lower() not in ("off", "false", "0", "disabled")
    if not segments and asr_flag:
        asr_result = _run_asr(video, abs_path)
        if asr_result.get("segments"):
            segments = asr_result["segments"]
            transcript_meta = {"source": "asr", "model": asr_result.get("model"),
                               "confidence": asr_result.get("confidence")}
        else:
            transcript_meta = {"source": "unavailable", "model": None}
            if asr_result.get("warning"):
                warnings.append(asr_result["warning"])
    if not segments:
        warnings.append("未获取到口播文本：索引仅包含画面拆解结果，诊断置信度会降低")
    timeline = _build_timeline([dict(item) for item in segments], frames, shots, duration)
    try:
        timeline = _merge_sidecar_keyframes(video, abs_path, timeline, warnings)
    except Exception:
        pass
    try:
        timeline = _ensure_segment_keyframes(video, abs_path, timeline)
    except Exception:
        pass
    index: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "video_id": _video_key(video),
        "project_id": str(video.get("project_id") or ""),
        "name": str(video.get("path") or Path(str(abs_path)).name),
        "duration_s": duration,
        "created_at": _now(),
        "source": {
            "video_path": (str(video.get("path") or "")
                           if not _is_sample(video) else f"{_sample_fid(video)}.mp4"),
            "transcript": transcript_meta,
            "decomposition_job_id": decomp.get("job_id"),
        },
        "timeline": timeline,
        "summary": _collect_summary(timeline),
        "metrics": {"duration_s": duration, "segments_n": len(timeline),
                    "external_keyframes": sum(1 for item in timeline if isinstance(item, dict)
                                              for frame in (((item.get("visual") or {}).get("keyframes")) or [])
                                              if isinstance(frame, dict) and frame.get("sidecar")),
                    "transcript_chars": sum(len(str((item.get("transcript") or {}).get("text") or ""))
                                            for item in timeline),
                    "keyframes_n": sum(len(item["visual"]["keyframes"]) for item in timeline),
                    "asr_confidence": transcript_meta.get("confidence")},
        "warnings": warnings,
        "status": "indexed",
    }
    # 可选 AI 结构化（timeline summary/role/tags 增强）
    material_ai = _lazy_material_ai()
    if material_ai is not None and callable(getattr(material_ai, "structure_material", None)):
        try:
            # 传入浅拷贝，禁止 AI 模块原地改写 canonical timeline（R10 唯一真相）
            ai_input = dict(index)
            ai_input["timeline"] = [dict(item) for item in (index.get("timeline") or [])
                                    if isinstance(item, dict)]
            enriched = material_ai.structure_material(ai_input, api_key=api_key, model=model,
                                                      base_url=base_url, mode=mode)
            data = enriched.get("data") if isinstance(enriched, dict) else None
            if isinstance(data, dict) and isinstance(data.get("timeline"), list):
                candidate = data.get("timeline") or []
                valid = True
                last_end = -1.0
                for position, item in enumerate(candidate):
                    if not isinstance(item, dict):
                        valid = False
                        break
                    start = _num(item.get("start"))
                    end = _num(item.get("end"))
                    if start is None or end is None or end <= start or start < last_end - 0.051:
                        valid = False
                        break
                    if position == 0 and abs(float(start)) > 0.51:
                        valid = False
                        break
                    last_end = float(end)
                if valid and candidate and duration and abs(float(last_end) - float(duration)) > 0.51:
                    valid = False
                # R10：AI 时间轴必须严格覆盖全片，否则丢弃（timeline 唯一真相）
                if valid and candidate:
                    index["timeline"] = candidate
                    index["summary"] = data.get("summary") or index["summary"]
                    index["ai"] = {"mode": enriched.get("mode"),
                                   "generated_by": enriched.get("generated_by")}
        except Exception:
            pass
    if decomp.get("stage_timeline"):
        try:
            index["source"]["stage_timeline"] = decomp.get("stage_timeline")
        except Exception:
            pass
    index = _canonicalize_index(index, stage_hints=decomp.get("stage_timeline"))
    index["index_summary"] = summarize_index(index)
    index = _clean_for_customer(index)
    target = _index_path(video)
    try:
        if target is not None:
            _write_json(target, index)
    except OSError as exc:
        _err("INDEX_WRITE_FAILED", f"索引写入失败：{exc}", ["检查 userdata 目录权限"], http_status=500)
    return {"index": index, "indexed": True, "cached": False,
            "index_summary": index["index_summary"],
            "elapsed_ms": int((time.time() - started) * 1000)}


def _clean_obj(obj: Any, depth: int = 0) -> Any:
    if depth > 12:
        return obj
    if isinstance(obj, dict):
        return {key: _clean_obj(value, depth + 1) if not isinstance(value, str)
                else _clean_text(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [_clean_obj(item, depth + 1) for item in obj[:300]]
    if isinstance(obj, str):
        return _clean_text(obj)
    return obj


def summarize_index(index: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(index, dict):
        return {"segments_n": 0, "keyframes_n": 0, "transcript_source": "unavailable",
                "transcript_chars": 0, "duration_s": None, "status": "missing"}
    metrics = index.get("metrics") if isinstance(index.get("metrics"), dict) else {}
    source = index.get("source") if isinstance(index.get("source"), dict) else {}
    transcript = source.get("transcript") if isinstance(source.get("transcript"), dict) else {}
    timeline = index.get("timeline") if isinstance(index.get("timeline"), list) else []
    keyframes = sum(len(((item.get("visual") or {}).get("keyframes")) or [])
                    for item in timeline if isinstance(item, dict))
    transcript_source = transcript.get("source") or "unavailable"
    return {
        "segments_n": len(timeline),
        "keyframes_n": keyframes,
        "keyframes_unique_n": len({frame.get("url") for item in timeline
                                   if isinstance(item, dict)
                                   for frame in ((item.get("visual") or {}).get("keyframes") or [])
                                   if isinstance(frame, dict) and frame.get("url")}),
        "external_keyframes": sum(1 for item in timeline if isinstance(item, dict)
                                  for frame in (((item.get("visual") or {}).get("keyframes")) or [])
                                  if isinstance(frame, dict) and frame.get("sidecar")),
        "transcript_source": transcript_source,
        "transcript": {"source": transcript_source, "model": transcript.get("model")},
        "transcript_chars": int(metrics.get("transcript_chars") or 0),
        "duration_s": metrics.get("duration_s") or index.get("duration_s"),
        "asr_confidence": metrics.get("asr_confidence"),
        "indexed_at": index.get("created_at"),
        "status": index.get("status") or "indexed",
        "canonical": "v3.3",
        "coverage": index.get("coverage") or {},
        "coverage_pct": float((index.get("coverage") or {}).get("coverage_pct") or 0.0),
        "stages": {stage.get("id"): stage.get("present")
                   for stage in (index.get("stages") or []) if isinstance(stage, dict)},
        "stages_n": len(index.get("stages") or []),
        "missing_stages": list(index.get("missing_stages") or []),
        "hook": {"start": 0.0,
                 "end": float((index.get("coverage") or {}).get("hook_end") or 0.0)},
        "estimated_segments": int((index.get("coverage") or {}).get("estimated_segments") or 0),
    }


def _clean_for_customer(index: Dict[str, Any]) -> Dict[str, Any]:
    for item in index.get("timeline") or []:
        if not isinstance(item, dict):
            continue
        item["summary"] = _clean_text(item.get("summary"))
        transcript = item.get("transcript")
        if isinstance(transcript, dict):
            transcript["text"] = _clean_text(transcript.get("text"))
        visual = item.get("visual")
        if isinstance(visual, dict):
            visual["summary"] = _clean_text(visual.get("summary"))
        item.pop("quality", None) if False else None
    index["warnings"] = [_clean_text(warning) for warning in index.get("warnings") or []]
    index["name"] = _clean_text(index.get("name"))
    return index


def get_index(video_id: Optional[str] = None, project_id: Optional[str] = None,
              path: Optional[str] = None) -> Dict[str, Any]:
    video = _resolve_video(video_id=video_id, project_id=project_id, path=path)
    index = _read_index(video)
    if index is None:
        _err("INDEX_NOT_FOUND", "该视频还没有素材索引",
             ["POST /api/videos/{video_id}/index 生成索引",
              "上传视频后请稍候，索引通常数秒内完成"], http_status=404,
             details={"video_id": _video_key(video)})
    return {"video": {"video_id": video.get("video_id"), "project_id": video.get("project_id"),
                      "path": video.get("path"), "name": Path(str(video.get("path") or "")).name},
            "index": index, "index_summary": summarize_index(index),
            "status": "indexed" if index else "missing",
            "material_index_url": f"/api/videos/{video.get('video_id')}/index"}


def index_status_of(video: Dict[str, Any]) -> str:
    index = _read_index(video)
    if index is not None:
        return "indexed"
    return "uploaded"


def list_project_indexes(project_id: str) -> Dict[str, Any]:
    projects = _lazy_projects()
    diagnosis = _lazy_diagnosis()
    pid = str(project_id or "")
    listing = diagnosis.list_videos(pid)
    videos = []
    for node in listing.get("videos") or []:
        try:
            video = _resolve_video(video_id=node.get("video_id"))
        except Exception:
            continue
        index = _read_index(video)
        videos.append({
            "video_id": node.get("video_id"),
            "path": node.get("path"),
            "name": node.get("name"),
            "kind": node.get("kind"),
            "status": "indexed" if index else "missing",
            "index_summary": summarize_index(index),
            "material_index_url": f"/api/videos/{node.get('video_id')}/index",
            "poster_url": node.get("poster_url"),
        })
    counts = {"indexed": sum(1 for item in videos if item["status"] == "indexed"),
              "missing": sum(1 for item in videos if item["status"] == "missing")}
    return {"project": listing.get("project"), "indexes": videos, "total": len(videos),
            "counts": counts}


# ---------------------------------------------------------------------------
# 诊断总览
# ---------------------------------------------------------------------------
def diagnosis_overview(status: Optional[str] = None, sort: Optional[str] = None) -> Dict[str, Any]:
    diagnosis = _lazy_diagnosis()
    listing = diagnosis.list_all_videos()
    rows: List[Dict[str, Any]] = []
    for node in listing.get("videos") or []:
        latest = node.get("latest_diagnosis") or {}
        try:
            from . import score_calibration as _score_calibration
            if latest:
                latest = _score_calibration.apply(dict(latest))
                node["latest_diagnosis"] = latest
        except Exception:
            pass
        index_status = "indexed" if node.get("kind") == "video" and _read_index(
            {"video_id": node.get("video_id"), "project_id": node.get("project_id"),
             "path": node.get("path")}) is not None else "uploaded"
        row = {
            "video_id": node.get("video_id"),
            "project_id": node.get("project_id"),
            "project_name": node.get("project_name"),
            "name": node.get("name"),
            "path": node.get("path"),
            "poster_url": node.get("poster_url"),
            "video_url": node.get("video_url"),
            "duration_s": node.get("duration_s"),
            "index_status": index_status,
            "status": node.get("status") or ("undiagnosed" if not latest else "diagnosed"),
            "has_new_version": bool(node.get("has_new_version")),
            "latest_diagnosis": latest or None,
            "diagnosed_at": node.get("diagnosed_at"),
            "score": latest.get("score"),
            "level": latest.get("level"),
            "level_label": latest.get("level_label"),
            "confidence": (latest.get("score_confidence") if isinstance(latest, dict) else None),
        }
        if latest:
            row["confidence"] = latest.get("confidence") or row.get("confidence")
            if not row["confidence"]:
                record_score = latest.get("score")
                row["confidence"] = "normal" if record_score is not None else None
        rows.append(row)
    status_norm = str(status or "all").lower()
    if status_norm in ("diagnosed", "done", "finished"):
        rows = [row for row in rows if row.get("latest_diagnosis")]
    elif status_norm in ("pending", "undiagnosed", "todo"):
        rows = [row for row in rows if not row.get("latest_diagnosis")]
    elif status_norm in ("low_confidence", "low"):
        rows = [row for row in rows if str(row.get("confidence") or "") == "low"]
    elif status_norm in ("indexed",):
        rows = [row for row in rows if row.get("index_status") == "indexed"]
    elif status_norm in ("index_pending", "uploaded"):
        rows = [row for row in rows if row.get("index_status") != "indexed"]
    sort_norm = str(sort or "recent").lower()
    if sort_norm in ("score_desc", "score"):
        rows.sort(key=lambda item: (item.get("score") is None, -(item.get("score") or 0)))
    elif sort_norm == "score_asc":
        rows.sort(key=lambda item: (item.get("score") is None, item.get("score") or 0))
    elif sort_norm in ("name", "name_asc"):
        rows.sort(key=lambda item: str(item.get("name") or ""))
    else:
        rows.sort(key=lambda item: str(item.get("diagnosed_at") or ""), reverse=True)
    stats = {"videos": len(rows),
             "diagnosed": sum(1 for row in rows if row.get("latest_diagnosis")),
             "undiagnosed": sum(1 for row in rows if not row.get("latest_diagnosis")),
             "low_confidence": sum(1 for row in rows if str(row.get("confidence") or "") == "low"),
             "new_version": sum(1 for row in rows if row.get("has_new_version"))}
    return _clean_obj({"videos": rows, "total": len(rows), "stats": stats,
            "status": status_norm, "sort": sort_norm,
            "filters": {"status": ["all", "diagnosed", "undiagnosed", "low_confidence", "indexed", "index_pending"],
                        "sort": ["recent", "score_desc", "score_asc", "name"]},
            "projects": listing.get("projects") or []})


EFFECT_DIMENSIONS = [
    ("D-A", "导流份额", "视频带来的进房人数占比"),
    ("D-B", "引流效率", "看到的人有多大比例真的进房"),
    ("D-C", "规模与承接", "来的人多不多、接不接得住"),
    ("D-D", "内容流量能力", "视频本身拿流量的能力"),
]
CONTENT_ROLE_TO_DIM = {"hook": "D-B", "proof": "D-A", "mechanism": "D-C", "cta": "D-D"}


def _clamp_score(value: Any, minimum: float = 30.0, maximum: float = 96.0) -> float:
    number = _num(value)
    if number is None:
        number = minimum
    return round(max(minimum, min(maximum, float(number))), 1)


def _index_feature_scores(index: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """从素材索引规则估算 hook/proof/mechanism/cta 内容特征分（0-100）。"""
    timeline = [item for item in ((index or {}).get("timeline") or []) if isinstance(item, dict)]
    if not timeline:
        return {"hook": 45.0, "proof": 42.0, "mechanism": 42.0, "cta": 42.0}
    texts = [str(((item.get("transcript") or {}).get("text") or "")) for item in timeline]
    roles = [str(item.get("role") or "") for item in timeline]
    tags = [tag for item in timeline for tag in (item.get("tags") or [])]
    first_text = texts[0] if texts else ""
    last_text = texts[-1] if texts else ""
    duration = _num(((index or {}).get("metrics") or {}).get("duration_s")) or 30.0
    segments_n = len(timeline)
    hook_score = 50.0
    if any(word in first_text for word in ("姐妹", "油皮", "干皮", "黄黑皮", "通勤", "有没有", "是不是", "注意")):
        hook_score += 18
    if any(word in first_text for word in ("卡粉", "脱妆", "暗沉", "斑驳", "毛孔", "干燥")):
        hook_score += 12
    if first_text:
        hook_score += 8
    if "痛点人群" in tags:
        hook_score += 6
    proof_score = 40.0 + 12 * sum(1 for tag in ("效果证明",) if tag in tags) \
        + 8 * sum(1 for role in roles if role == "proof")
    if any(word in " ".join(texts) for word in ("对比", "实测", "前后", "上脸", "试色", "持妆", "蹭")):
        proof_score += 14
    mechanism_score = 40.0 + 14 * sum(1 for tag in ("价格利益", "赠品机制") if tag in tags)
    if any(word in " ".join(texts) for word in ("到手", "价格", "送", "赠", "优惠", "券", "拍一发")):
        mechanism_score += 12
    cta_score = 40.0 + 16 * sum(1 for role in roles if role == "cta")
    if any(word in last_text for word in ("进直播间", "点", "关注", "预约", "开播", "等你")):
        cta_score += 14
    # 结构/时长修正（不改变内容事实，仅用于估算）
    if duration < 15:
        hook_score += 3
    elif duration > 75:
        mechanism_score -= 4
    if segments_n >= 4:
        proof_score += 3
    return {
        "hook": _clamp_score(hook_score),
        "proof": _clamp_score(proof_score),
        "mechanism": _clamp_score(mechanism_score),
        "cta": _clamp_score(cta_score),
    }


def _estimate_dimensions(index: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """4 个效果维度的内容估算值（缺失实测/为 0 时的兜底，标 estimated:true）。"""
    features = _index_feature_scores(index)
    base = (features["hook"] * 0.30 + features["proof"] * 0.25
            + features["mechanism"] * 0.25 + features["cta"] * 0.20)
    mapping = {
        "D-A": (base * 0.9 + features["proof"] * 0.1),
        "D-B": (features["hook"] * 0.55 + features["proof"] * 0.25 + features["cta"] * 0.20),
        "D-C": (features["mechanism"] * 0.65 + features["cta"] * 0.20 + base * 0.15),
        "D-D": (features["hook"] * 0.45 + features["proof"] * 0.20 + base * 0.35),
    }
    return [{"id": dim_id, "name": name, "plain": plain,
             "score": _clamp_score(mapping.get(dim_id)), "level": _score_level(mapping.get(dim_id)),
             "estimated": True, "source": "estimated"}
            for dim_id, name, plain in EFFECT_DIMENSIONS]


def _effect_dimensions(analysis: Optional[Dict[str, Any]], index: Optional[Dict[str, Any]],
                       record: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """组装 4 个效果维度：实测/分析值优先，缺失或 0 时用内容估算补全（绝不返回 0 维）。"""
    estimated = _estimate_dimensions(index)
    estimated_map = {item["id"]: item for item in estimated}
    measured_map: Dict[str, Dict[str, Any]] = {}
    diagnosis_record = record if isinstance(record, dict) else {}
    analysis = analysis if isinstance(analysis, dict) else {}
    dims_in = analysis.get("dimensions") if isinstance(analysis.get("dimensions"), list) else []
    # 说明：历史诊断记录里的 evidence.dimensions 是展示值（无机器 id），不作为「实测」输入；
    # 只有本次实时分析（analysis.dimensions）才视为实测，其余交给 complete_dimensions 估算并标 estimated。
    if not dims_in:
        cached_dims = diagnosis_record.get("dimensions") if isinstance(diagnosis_record.get("dimensions"), list) else []
        dims_in = [item for item in cached_dims if isinstance(item, dict) and item.get("id")]
    # 优先 AI 提供的完整维度：**estimated/source 标记必须原样透传**（R8 验收）
    try:
        from . import r8_ai  # type: ignore
        completed = r8_ai.complete_dimensions(dims_in, index=index)
        for item in (completed or {}).get("dimensions") or []:
            if isinstance(item, dict) and item.get("id"):
                measured_map[str(item["id"])] = item
    except Exception:
        pass
    if not measured_map:
        for dim in dims_in:
            if isinstance(dim, dict) and dim.get("id"):
                measured_map[str(dim["id"])] = dim
    dimensions: List[Dict[str, Any]] = []
    estimated_count = 0
    for dim_id, name, plain in EFFECT_DIMENSIONS:
        measured = measured_map.get(dim_id) or {}
        score = _num(measured.get("score"))
        item_estimated = (bool(measured.get("estimated"))
                          or str(measured.get("source") or "").lower() == "estimated")
        if score is not None and score > 0 and not item_estimated:
            dimensions.append({"id": dim_id, "name": name, "plain": plain,
                               "score": round(float(score), 1), "level": _score_level(score),
                               "estimated": False, "source": "measured"})
        else:
            fallback = estimated_map[dim_id]
            value = _clamp_score(score) if (score is not None and score > 0) else fallback["score"]
            dimensions.append({"id": dim_id, "name": name, "plain": plain,
                               "score": value, "level": _score_level(value),
                               "estimated": True, "source": "estimated"})
            estimated_count += 1
    return {"dimensions": dimensions, "estimated_count": estimated_count,
            "estimated": estimated_count > 0,
            "features": _index_feature_scores(index)}


def _basic_assessment(index: Optional[Dict[str, Any]],
                      analysis: Optional[Dict[str, Any]] = None,
                      api_key: Optional[str] = None, model: Optional[str] = None,
                      base_url: Optional[str] = None) -> Dict[str, Any]:
    """离线基础评估：无 Key 也有分数+4 维+说明（estimated:true）。"""
    try:
        from . import r8_ai  # type: ignore
        result = r8_ai.basic_assessment(index, api_key=api_key, model=model,
                                        base_url=base_url)
        data = result.get("data") if isinstance(result, dict) else None
        if isinstance(data, dict) and data.get("content_power_basic") is not None:
            return {"content_power_basic": _clamp_score(data.get("content_power_basic")),
                    "dimensions": data.get("dimensions") or _estimate_dimensions(index),
                    "explanation": data.get("explanation") or "",
                    "features": data.get("features") or _index_feature_scores(index),
                    "estimated": True, "generated_by": result.get("generated_by") or "rule",
                    "mode": result.get("mode") or "offline",
                    "summary": data.get("summary") or "离线基础评估：依据本片台词与画面结构估算"}
    except Exception:
        pass
    features = _index_feature_scores(index)
    content_power = _clamp_score(features["hook"] * 0.30 + features["proof"] * 0.25
                                 + features["mechanism"] * 0.25 + features["cta"] * 0.20)
    return {
        "content_power_basic": content_power,
        "dimensions": _estimate_dimensions(index),
        "features": features,
        "explanation": (f"离线基础评估：钩子 {features['hook']:.0f}、证明 {features['proof']:.0f}、"
                        f"机制 {features['mechanism']:.0f}、进房引导 {features['cta']:.0f}，"
                        f"综合内容导流力约 {content_power:.0f} 分（估算值，非实测）。"),
        "estimated": True, "generated_by": "rule", "mode": "offline",
        "summary": "离线基础评估：依据本片台词与画面结构估算，接入 Key 后可获得更深入分析",
    }


# ---------------------------------------------------------------------------
# 图表 / 逐段建议 / 术语
# ---------------------------------------------------------------------------
DIM_PLAIN_TEXT = {
    "D-A": "导流份额：视频带来的进房人数占比",
    "D-B": "引流效率：看到的人有多大比例进房",
    "D-C": "规模承接：来的人多不多、接不接得住",
    "D-D": "流量能力：视频本身拿流量的能力",
    "hook": "钩子力：前 3 秒能不能让人停下来",
    "pain": "痛点人群匹配：有没有说中目标人群的问题",
    "proof": "价值证明力：有没有让人信的证据",
    "mech": "转化机制力：福利/价格/机制讲清楚没有",
    "cta": "进房引导力：有没有明确让人进直播间",
    "struct": "结构效率：信息顺序是否合理",
    "visual": "画面表现：画面质量与演示是否到位",
}
ROLE_TO_FACTOR = {"hook": "hook", "product": "proof", "proof": "proof",
                  "mechanism": "mech", "cta": "cta"}


def _score_level(score: Optional[float]) -> str:
    if score is None:
        return "unknown"
    if score >= 80:
        return "high"
    if score >= 60:
        return "medium"
    return "low"


def build_charts(analysis: Optional[Dict[str, Any]], index: Optional[Dict[str, Any]],
                 record: Optional[Dict[str, Any]] = None,
                 api_key: Optional[str] = None, model: Optional[str] = None,
                 base_url: Optional[str] = None) -> Dict[str, Any]:
    analysis = analysis if isinstance(analysis, dict) else {}
    record = record if isinstance(record, dict) else {}
    factor_scores: Dict[str, Optional[float]] = {}
    dimensions: List[Dict[str, Any]] = []
    v1 = analysis.get("v1") if isinstance(analysis.get("v1"), dict) else {}
    v1_dims = v1.get("dimensions") if isinstance(v1.get("dimensions"), list) else []
    if not v1_dims and isinstance(record.get("l1"), dict):
        pass
    for dim in v1_dims:
        if not isinstance(dim, dict):
            continue
        dim_id = str(dim.get("id") or "")
        score = _num(dim.get("score"))
        if not dim_id:
            continue
        factor_scores[dim_id] = score
        dimensions.append({"id": dim_id, "name": str(dim.get("name") or dim_id),
                           "plain": DIM_PLAIN_TEXT.get(dim_id, str(dim.get("name") or dim_id)),
                           "score": score, "level": _score_level(score)})
    if not dimensions:
        evidence = record.get("evidence") if isinstance(record.get("evidence"), dict) else {}
        for dim in evidence.get("dimensions") or []:
            if not isinstance(dim, dict):
                continue
            dim_id = str(dim.get("id") or "")
            score = _num(dim.get("score"))
            factor_scores[dim_id] = score
            dimensions.append({"id": dim_id, "name": str(dim.get("name") or dim_id),
                               "plain": DIM_PLAIN_TEXT.get(dim_id), "score": score,
                               "level": _score_level(score)})
    indicators: List[Dict[str, Any]] = []
    raw_indicators = analysis.get("indicators")
    if isinstance(raw_indicators, dict):
        raw_indicators = list(raw_indicators.values())
    for item in (raw_indicators or [])[:12]:
        if not isinstance(item, dict):
            continue
        score = _num(item.get("score"))
        indicators.append({"id": item.get("id"), "name": str(item.get("name") or item.get("id")),
                           "score": score, "level": _score_level(score),
                           "plain": DIM_PLAIN_TEXT.get(str(item.get("dimension") or ""),
                                                       str(item.get("name") or ""))})
    effect = _effect_dimensions(analysis, index, record)
    basic = _basic_assessment(index, analysis, api_key=api_key, model=model,
                              base_url=base_url)
    series: List[Dict[str, Any]] = []
    timeline = (index or {}).get("timeline") if isinstance(index, dict) else []
    for item in timeline or []:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "")
        factor = ROLE_TO_FACTOR.get(role, "proof")
        heat = factor_scores.get(factor)
        if heat is None:
            heat = 50.0
        series.append({"segment_id": item.get("id"), "start": item.get("start"),
                       "end": item.get("end"), "role": role,
                       "label": item.get("role_label") or ROLE_LABELS.get(role, "内容"),
                       "heat": heat, "level": _score_level(heat)})
    return {"dimensions": effect["dimensions"],
            "content_dimensions": dimensions,
            "estimated_count": effect["estimated_count"],
            "estimated": effect["estimated_count"] > 0,
            "estimated_version": "r8",
            "features": effect["features"],
            "basic_assessment": basic,
            "indicators": indicators, "series": series,
            "chart_types": ["radar", "dimension_bars", "indicator_table", "timeline_heat"],
            "explain": {"score_100": "分数为 0-100 的内容侧评估，越高代表导流潜力越好",
                        "confidence_low": "缺少口播或数据不足时，结论仅供参考",
                        "estimated": "标记「估算」的维度由内容特征估算，非实测"}}


_GLOSSARY_CACHE: Dict[str, Any] = {}


def _load_glossary_file() -> Dict[str, Any]:
    if _GLOSSARY_CACHE.get("loaded"):
        return _GLOSSARY_CACHE
    result: Dict[str, Any] = {"cards": {}, "aliases": {}, "indicators": {}, "dimensions": {},
                              "effect_dimensions": {}, "factors": {}, "sections": {},
                              "internal_terms": []}
    for candidate in (paths.WEB_DIR / "js" / "content" / "glossary_v3_1.json",
                      paths.DATA_DIR / "glossary_v3_1.json"):
        document = _read_json(candidate, None)
        if not isinstance(document, dict):
            continue
        for card in document.get("cards") or []:
            if isinstance(card, dict) and card.get("id"):
                result["cards"][str(card["id"])] = card
        result["aliases"] = document.get("aliases") or {}
        for key, bucket in (("indicators", "indicators"), ("dimensions", "dimensions"),
                            ("effect_dimensions", "effect_dimensions"), ("factors", "factors")):
            for item in document.get(key) or []:
                if isinstance(item, dict) and item.get("id"):
                    result[bucket][str(item["id"])] = item
        result["sections"] = document.get("sections") or {}
        result["internal_terms"] = [str(item) for item in (document.get("internal_terms") or [])]
        break
    _GLOSSARY_CACHE.update(result)
    _GLOSSARY_CACHE["loaded"] = True
    return _GLOSSARY_CACHE


def _glossary_card_term(card: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": card.get("id"), "label": card.get("term") or card.get("label"),
            "term": card.get("term") or card.get("label"),
            "definition": card.get("short") or card.get("definition"),
            "how_to_judge": card.get("how") or card.get("how_to_judge"),
            "for_value": card.get("for_value"),
            "level": card.get("level") or "basic"}


def _glossary_ids_from(index: Optional[Dict[str, Any]],
                       diagnosis: Optional[Dict[str, Any]]) -> List[str]:
    ids: List[str] = ["content_score"]
    diagnosis = diagnosis if isinstance(diagnosis, dict) else {}
    charts = diagnosis.get("charts") if isinstance(diagnosis.get("charts"), dict) else {}
    for dim in charts.get("dimensions") or []:
        if isinstance(dim, dict) and dim.get("id"):
            ids.append(str(dim["id"]))
    for indicator in charts.get("indicators") or []:
        if isinstance(indicator, dict) and indicator.get("id"):
            ids.append(str(indicator["id"]))
    evidence = diagnosis.get("evidence") if isinstance(diagnosis.get("evidence"), dict) else {}
    for dim in evidence.get("dimensions") or []:
        if isinstance(dim, dict) and dim.get("id"):
            ids.append(str(dim["id"]))
    index = index if isinstance(index, dict) else {}
    for item in index.get("timeline") or []:
        if isinstance(item, dict) and item.get("role") in ("hook", "proof", "mechanism", "cta"):
            ids.append(str(item["role"]))
        break
    confidence = ((diagnosis.get("score") or {}).get("confidence")
                  if isinstance(diagnosis.get("score"), dict) else None)
    if confidence == "low":
        ids.append("confidence_low")
    ids.append("timeline")
    seen: List[str] = []
    for item in ids:
        if item and item not in seen:
            seen.append(item)
    return seen[:16]


def _glossary_terms(ids: List[str], index: Optional[Dict[str, Any]] = None,
                    diagnosis: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    data = _load_glossary_file()
    terms: List[Dict[str, Any]] = []
    current_values: Dict[str, Any] = {}
    diagnosis = diagnosis if isinstance(diagnosis, dict) else {}
    charts = diagnosis.get("charts") if isinstance(diagnosis.get("charts"), dict) else {}
    for dim in charts.get("dimensions") or []:
        if isinstance(dim, dict) and dim.get("id"):
            current_values[str(dim["id"])] = dim.get("score")
    for indicator in charts.get("indicators") or []:
        if isinstance(indicator, dict) and indicator.get("id"):
            current_values[str(indicator["id"])] = indicator.get("score")
    for item_id in ids:
        card = data["cards"].get(item_id)
        if card is None:
            aliases = data.get("aliases") or {}
            mapped = aliases.get(item_id)
            if isinstance(mapped, str):
                card = data["cards"].get(mapped)
                item_id = mapped
        if card is None:
            for bucket in ("effect_dimensions", "indicators", "dimensions", "factors"):
                entry = (data.get(bucket) or {}).get(item_id)
                if isinstance(entry, dict):
                    card = {"id": entry.get("id"), "term": entry.get("term") or entry.get("name"),
                            "short": entry.get("short") or entry.get("description") or entry.get("name"),
                            "how": entry.get("how") or entry.get("how_to_judge"),
                            "level": "advanced"}
                    break
        if card is None:
            fallback = GLOSSARY.get(item_id)
            if fallback:
                card = {"id": item_id, "term": fallback["label"], "short": fallback["definition"],
                        "how": fallback["how_to_judge"], "level": fallback["level"]}
        if card is None:
            continue
        term = _glossary_card_term(card)
        if item_id in current_values:
            value = current_values[item_id]
            term["current_value"] = value
            if value is not None:
                term["current_reading"] = ("本片该项表现较好" if float(value) >= 70
                                           else ("本片该项处于中位" if float(value) >= 50
                                                 else "本片该项偏弱，是优先改进点"))
        terms.append(term)
    return terms


GLOSSARY = {
    "content_score": {"label": "内容导流力", "definition": "0-100 的内容侧评估分，衡量这条视频把人带进直播间的潜力。",
                      "how_to_judge": "80 以上优秀，60-79 及格，60 以下建议按建议改一版。", "level": "basic"},
    "hook": {"label": "钩子力", "definition": "前 3 秒有没有让人停下来继续看的内容。",
             "how_to_judge": "看开头是否点名人群/痛点或先给结果。", "level": "basic"},
    "proof": {"label": "证明力", "definition": "有没有真实演示、对比、实测让人相信你说的是真的。",
              "how_to_judge": "看有没有 3-5 秒的上脸/试色/持妆演示镜头。", "level": "basic"},
    "mechanism": {"label": "机制力", "definition": "活动价、赠品、库存、时间等购买理由讲清楚没有。",
                  "how_to_judge": "看有没有具体价格/赠品 + 一句为什么现在买。", "level": "basic"},
    "cta": {"label": "进房引导", "definition": "视频结尾有没有明确让观众进直播间的指令。",
            "how_to_judge": "结尾 3-5 秒需要有明确动作词（点进直播间/关注/预约）。", "level": "basic"},
    "confidence_low": {"label": "低置信", "definition": "缺少口播或数据不足，结论只能作为参考。",
                       "how_to_judge": "补时间轴文案或重传带口播的视频后再看。", "level": "basic"},
    "timeline": {"label": "时间轴", "definition": "按视频秒数分段展示文案与画面，用来定位要改的位置。",
                 "how_to_judge": "优先改开头 3 秒和结尾 5 秒。", "level": "basic"},
    "dei": {"label": "内容评估分", "definition": "按目标人群与内容结构综合计算的评估分，不承诺成交。",
            "how_to_judge": "只用来对比同账号不同视频的相对好坏。", "level": "advanced"},
}


def _band_text(value: Any, level: Any = None) -> str:
    level_text = str(level or "").lower()
    if level_text in ("high", "excellent") or level_text in ("s", "a"):
        return "表现较好"
    if level_text in ("medium",) or level_text in ("b",):
        return "处于中位"
    if level_text in ("low", "weak") or level_text in ("c", "d"):
        return "偏弱，是优先改进点"
    number = _num(value)
    if number is None:
        return "诊断后显示"
    if number >= 80:
        return "表现优秀"
    if number >= 60:
        return "表现良好"
    if number >= 40:
        return "处于中位"
    return "偏弱，是优先改进点"


def _format_value_text(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, (int, float)):
        return f"{float(value):.1f}"
    number = _num(value)
    if number is not None and str(value).replace(".", "", 1).isdigit():
        return f"{number:.1f}"
    return str(value)


def _render_for_value(term: Dict[str, Any]) -> Dict[str, Any]:
    """把术语卡的模板 for_value 渲染为本片值（避免前端出现 {value}/{band} 花括号）。"""
    template = str(term.get("for_value") or "")
    if template.strip() in ("", "暂无", "null", "None"):
        value = term.get("current_value")
        if value is not None:
            term = dict(term)
            term["for_value"] = f"本片 {_format_value_text(value)}：{_band_text(value, term.get('level'))}。"
        else:
            term = dict(term)
            term["for_value"] = "本片值待诊断后显示。"
        return term
    value = term.get("current_value", term.get("value"))
    band = _band_text(value, term.get("level"))
    text = template.replace("{value}", _format_value_text(value)).replace("{band}", band)
    text = re.sub(r"\{[A-Za-z_]+\}", "", text)
    term = dict(term)
    term["for_value"] = text
    if value is not None:
        term.setdefault("current_value", value)
        if not term.get("current_value_display"):
            term["current_value_display"] = _format_value_text(value)
            term["current_reading"] = band
    return term


def get_glossary(index: Optional[Dict[str, Any]] = None,
                 diagnosis: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    current_values: Dict[str, Any] = {}
    if isinstance(diagnosis, dict):
        _charts = diagnosis.get("charts") if isinstance(diagnosis.get("charts"), dict) else {}
        for _dim in _charts.get("dimensions") or []:
            if isinstance(_dim, dict) and _dim.get("id"):
                current_values[str(_dim["id"])] = _dim.get("score")
        for _ind in _charts.get("indicators") or []:
            if isinstance(_ind, dict) and _ind.get("id"):
                current_values[str(_ind["id"])] = _ind.get("score")
        _score = diagnosis.get("score") if isinstance(diagnosis.get("score"), dict) else {}
        _score_value = _score.get("value")
        if _score_value is None:
            _l1 = diagnosis.get("l1") if isinstance(diagnosis.get("l1"), dict) else {}
            _score_value = _l1.get("dei_content") if _l1.get("dei_content") is not None else _l1.get("score")
        if _score_value is not None:
            for _key in ("content_score", "content_power", "dei", "score_total"):
                current_values[_key] = _score_value
        _level = diagnosis.get("level") if isinstance(diagnosis.get("level"), dict) else {}
        if _level:
            current_values["tier"] = _level.get("code") or _level.get("label")
            current_values["level"] = _level.get("label") or _level.get("code")
    material_ai = _lazy_material_ai()
    if material_ai is not None and callable(getattr(material_ai, "get_glossary_terms", None)):
        try:
            result = material_ai.get_glossary_terms(index=index, diagnosis=diagnosis, mode="customer")
            if isinstance(result, dict) and result.get("terms"):
                terms = []
                for term in result["terms"]:
                    if not isinstance(term, dict):
                        continue
                    term.pop("avoid_internal", None)
                    if term.get("current_value") in (None, "", "暂无"):
                        value = current_values.get(str(term.get("id")))
                        if value is None:
                            _aliases = _load_glossary_file().get("aliases") or {}
                            _mapped = _aliases.get(str(term.get("id")))
                            if isinstance(_mapped, str):
                                value = current_values.get(_mapped)
                        if value is None and str(term.get("id")) in ("content_power", "content_score", "dei", "score_total"):
                            value = current_values.get("content_power") or current_values.get("content_score")
                        if value is not None:
                            term["current_value"] = value
                    terms.append(_render_for_value(term))
                return {"terms": terms, "glossary_ids": result.get("glossary_ids") or [],
                        "version": result.get("version") or "v3.1", "generated_by": "material_ai"}
        except Exception:
            pass
    ids = _glossary_ids_from(index, diagnosis)
    terms = _glossary_terms(ids, index, diagnosis)
    if not terms:
        terms = [dict(item, id=term_id) for term_id, item in GLOSSARY.items()][:7]
    terms = [_render_for_value(term) for term in terms if isinstance(term, dict)]
    return {"terms": terms, "glossary_ids": ids, "version": "v3.1", "generated_by": "rule"}


def _quote_text(text: str, limit: int = 26) -> str:
    text = str(text or "").strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def _first_claim_segment(index: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    for item in index.get("timeline") or []:
        text = str((item.get("transcript") or {}).get("text") or "")
        if any(keyword in text for keyword in ("元", "送", "到手", "持妆", "遮瑕", "控油", "成分")):
            return item
    return None


def _rule_segment_advice(index: Dict[str, Any], diagnosis_record: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    timeline = [item for item in (index.get("timeline") or []) if isinstance(item, dict)]
    claim = _first_claim_segment(index)
    claim_text = str((claim or {}).get("transcript", {}).get("text") or "")
    products = (index.get("summary") or {}).get("product_points") or []
    product_text = str((products[0] or {}).get("text") or "") if products else ""
    advice: List[Dict[str, Any]] = []
    for item in timeline[:8]:
        start = item.get("start")
        end = item.get("end")
        role = str(item.get("role") or "product")
        text = str((item.get("transcript") or {}).get("text") or "").strip()
        visual = item.get("visual") if isinstance(item.get("visual"), dict) else {}
        keyframes = visual.get("keyframes") if isinstance(visual.get("keyframes"), list) else []
        keyframe_url = keyframes[0].get("url") if keyframes else None
        quote = _quote_text(text) if text else _quote_text(str(visual.get("summary") or "画面"))
        time_label = f"{float(start or 0):.1f}–{float(end or 0):.1f}s"
        if role == "hook":
            issue = (f"开头 {time_label} 用「{quote}」开场，但没有在 3 秒内点名具体人群，"
                     f"泛人群容易划走")
            after = (f"改成「{('黄黑皮/油皮' if '黄' not in claim_text and '油' not in claim_text else '目标人群')}"
                     f"先别划走：{quote}」——先点名人群再给利益点")
            visual_fix = f"在 {time_label} 开头 1 秒加人群字卡（如「油皮卡粉看这里」），配合真人近景"
            expected = "提高 3 秒停留与前 5 秒完播"
        elif role == "product":
            issue = f"{time_label} 台词「{quote}」在讲卖点，但没有对应画面证明，观众只能听不能信"
            after = (f"把「{quote}」这句拆成「先说效果 → 再给证据」："
                     f"「{_quote_text(product_text or '这款产品', 18)}，直接看上脸效果」")
            visual_fix = f"{time_label} 插入 3-5 秒产品特写/上手画面（当前画面：{_clean_text(visual.get('summary'))}）"
            expected = "提升产品信息可信度与证明力"
        elif role == "proof":
            issue = f"{time_label} 没有可验证的演示画面，台词「{quote}」缺少证据支撑"
            after = (f"补一个 3 秒证明动作：口播「{quote}」时同步给纸巾按压/半脸对比特写")
            visual_fix = f"{time_label} 增加演示镜头并加字幕标注「实测」，当前关键帧可用 {keyframe_url or '首帧'}"
            expected = "提升证明力与完播"
        elif role == "mechanism":
            issue = (f"{time_label} 福利信息「{quote}」讲到了，但没有说清「为什么现在买」的紧迫感")
            after = (f"在「{quote}」后补一句「这个价只在直播间，{time_label} 后恢复原价」")
            visual_fix = f"{time_label} 屏幕角标显示价格/赠品信息卡，保持 2 秒以上"
            expected = "提升机制力与进房转化意愿"
        else:  # cta
            issue = f"结尾 {time_label} 的「{quote}」没有明确进房动作，导流链路最后一环偏弱"
            after = (f"改成「点左下角进直播间，报「视频」领 {('专属福利' if not claim_text else _quote_text(claim_text, 12))}」")
            visual_fix = f"{time_label} 加箭头/按钮贴片指向直播间入口，口播同步"
            expected = "提升进房引导与视频引流占比"
        advice.append({
            "id": "sa_%02d" % (len(advice) + 1),
            "time_range": {"start": start, "end": end, "label": time_label},
            "segment_id": item.get("id"),
            "role": role,
            "role_label": item.get("role_label"),
            "transcript": text,
            "visual_fact": _clean_text(visual.get("summary")),
            "keyframe_url": keyframe_url,
            "issue": _clean_text(issue),
            "before": _clean_text(text or str(visual.get("summary") or "")),
            "after": _clean_text(after),
            "visual_fix": {"time_range": time_label, "keyframe_url": keyframe_url,
                           "action": _clean_text(visual_fix)},
            "expected": expected,
            "priority": "P0" if role in ("hook", "cta") else "P1",
            "why": "依据本片该时间段的口播与画面事实给出",
        })
    # 不足 5 条：补充关键帧/画面维度建议（仍引用本片事实）
    extra_index = 1
    while len(advice) < 5:
        source = timeline[(extra_index - 1) % len(timeline)] if timeline else {}
        text = str((source.get("transcript") or {}).get("text") or "")
        visual = source.get("visual") if isinstance(source.get("visual"), dict) else {}
        frame = ((visual.get("keyframes") or [{}])[0] or {})
        advice.append({
            "id": "sa_%02d" % (len(advice) + 1),
            "time_range": {"start": source.get("start"), "end": source.get("end"),
                           "label": f"{float(source.get('start') or 0):.1f}–{float(source.get('end') or 0):.1f}s"},
            "segment_id": source.get("id"), "role": source.get("role"),
            "role_label": source.get("role_label"),
            "transcript": text, "visual_fact": _clean_text(visual.get("summary")),
            "keyframe_url": frame.get("url"),
            "issue": _clean_text(f"该段画面与台词节奏偏平：「{_quote_text(text or str(visual.get('summary')))}」"),
            "before": _clean_text(text),
            "after": _clean_text("加一个 2 秒特写或字幕强调，让这一段的重点更突出"),
            "visual_fix": {"time_range": source.get("id"), "keyframe_url": frame.get("url"),
                           "action": "补一个特写/字幕强调"},
            "expected": "提升该段信息密度与观看体验",
            "priority": "P2", "why": "依据本片画面节奏给出",
        })
        extra_index += 1
    return {"segment_advice": advice[:8], "generated_by": "rule",
            "glossary_ids": ["timeline", "hook", "proof", "mechanism", "cta"]}


def _repair_advice_with_transcript(advice: List[Dict[str, Any]],
                                   index: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """防御：AI 建议若声称「没有口播文案」但本段确有台词，按真实台词重写 issue/visual_fact。"""
    timeline = [item for item in ((index or {}).get("timeline") or []) if isinstance(item, dict)]
    for item in advice:
        if not isinstance(item, dict):
            continue
        time_range = item.get("time_range") if isinstance(item.get("time_range"), dict) else {}
        start = _num(time_range.get("start"))
        transcript_text = str(item.get("transcript") or "").strip()
        segment = None
        if start is not None:
            segment = next((seg for seg in timeline
                            if (_num(seg.get("start")) or 0) <= start <= (_num(seg.get("end")) or 0) + 0.3), None)
        if segment is None and timeline:
            segment = timeline[0]
        segment_text = str(((segment or {}).get("transcript") or {}).get("text") or "").strip()
        if not transcript_text and segment_text:
            item["transcript"] = segment_text[:400]
        issue = str(item.get("issue") or "")
        claims_missing = any(word in issue for word in ("没有口播", "缺少口播", "无口播", "没有文案", "缺少文案"))
        if claims_missing and segment_text:
            role = str((segment or {}).get("role") or item.get("role") or "product")
            label = str(((segment or {}).get("start")) and
                        f"{float((_num(segment.get('start')) or 0)):.1f}–{float((_num(segment.get('end')) or 0)):.1f}s")
            quote = _quote_text(segment_text)
            if role == "hook":
                item["issue"] = (f"{label} 开头用了「{quote}」但没有点名人群或具体问题，"
                                 f"观众缺少停下来的理由")
            elif role == "product":
                item["issue"] = f"{label} 台词「{quote}」在讲卖点，但缺少对应画面/证据支撑"
            elif role == "proof":
                item["issue"] = f"{label} 讲了「{quote}」但缺少可验证的演示或对比画面"
            elif role == "mechanism":
                item["issue"] = f"{label} 福利信息「{quote}」缺少适用条件/时间限制，购买理由不够强"
            else:
                item["issue"] = f"{label} 结尾「{quote}」没有明确的进房动作指令"
            if not str(item.get("before") or "").strip():
                item["before"] = segment_text[:200]
            visual = (segment or {}).get("visual") if isinstance((segment or {}).get("visual"), dict) else {}
            if not str(item.get("visual_fact") or "").strip():
                item["visual_fact"] = _clean_text(visual.get("summary") or "")
            if not item.get("keyframe_url"):
                frames = visual.get("keyframes") if isinstance(visual.get("keyframes"), list) else []
                if frames:
                    item["keyframe_url"] = frames[0].get("url")
    return advice


def _advice_key(item: Dict[str, Any]) -> str:
    text = str(item.get("issue") or item.get("title") or "")
    text = re.sub(r"\s+", "", text)[:40]
    return text


def _advice_time_key(item: Dict[str, Any]) -> str:
    time_range = item.get("time_range") if isinstance(item.get("time_range"), dict) else {}
    start = _num(time_range.get("start"))
    end = _num(time_range.get("end"))
    return f"{start}-{end}"


def _advice_has_reference(item: Dict[str, Any]) -> bool:
    transcript = str(item.get("transcript") or "").strip()
    visual = str(item.get("visual_fact") or "").strip()
    return bool(transcript or visual)


GLOBAL_ANGLES = [
    ("hook", "开头钩子", "开头没有把「人群 + 具体问题」说透，泛人群容易划走",
     "把开头 3 秒改成「人群 + 问题 + 结果」一句说清",
     "开头 1 秒加入人群字卡/真人近景，配合口播点名人群", "预计提升 3 秒停留与前 5 秒完播"),
    ("proof", "价值证明", "卖点只有口播、缺少可验证的演示或对比画面",
     "在讲卖点时同步插入 3–5 秒实测/对比镜头，让观众看到效果",
     "用产品特写起幅 → 上手演示 → 结果对比，关键句加字幕", "提升证明力，减少「只听不看」的信任损耗"),
    ("mechanism", "转化机制", "价格/赠品/时间信息不完整，购买理由不够强",
     "补一句「现在买为什么划算」：具体价格 + 赠品 + 限时条件",
     "屏幕角标常驻价格/赠品信息卡 2 秒以上", "提升机制力与进房转化意愿"),
    ("cta", "进房引导", "结尾没有明确的进直播间动作，导流链路最后一环偏弱",
     "结尾 3–5 秒改成「点左下角进直播间，报「视频」领专属福利」",
     "结尾加直播间入口箭头/按钮贴片，口播同步动作词", "提升进房引导与视频引流占比"),
    ("product", "产品与人群", "产品适合谁、怎么用没有讲清楚，观众难以对号入座",
     "补一句人群适配：按肤质/色号/场景给出选择建议",
     "产品特写 + 色号/规格字幕同屏，必要时加对比", "提升引流效率（看到的人正好是想买的人）"),
    ("visual", "画面节奏", "画面信息密度偏低，镜头切换少，容易划走",
     "每 3–5 秒换一个信息点：特写/演示/字幕卡交替",
     "用关键帧做节奏锚点，重点句同步大字幕", "提升完播与画面表现"),
    ("pain", "痛点共鸣", "没有具体痛点场景，观众缺少「说的就是我」的感觉",
     "用一句真实场景描述痛点：例如「下午鼻翼斑驳卡粉」",
     "痛点画面：局部特写 + 时间/场景字幕", "提升痛点人群匹配与停留"),
    ("tempo", "节奏与信息顺序", "信息顺序偏平，证明与机制混在一起，观众记不住重点",
     "按「钩子 → 证明 → 机制 → 进房」顺序重排，福利段压到 1/3 以内",
     "在时间轴上标出四段节点，按卡片式切换", "提升结构效率与信息记忆度"),
]


def _global_advice(index: Dict[str, Any], start_index: int = 0,
                   minimum: int = 5) -> List[Dict[str, Any]]:
    """可用段落不足时的全片差异化建议：每个角度不同时间窗，仍引用本片事实/关键帧。"""
    timeline = [item for item in (index.get("timeline") or []) if isinstance(item, dict)]
    duration = _num((index.get("metrics") or {}).get("duration_s")) or _num(index.get("duration_s")) or 0.0
    windows: List[Tuple[float, float]] = []
    for item in timeline:
        start = _num(item.get("start")) or 0.0
        end = _num(item.get("end")) or (start + 1.0)
        if end > start:
            windows.append((start, end))
    if duration and len(windows) < 6:
        pieces = max(1, min(8, int(duration // 3) or 1))
        step = duration / pieces
        for piece in range(pieces):
            windows.append((round(piece * step, 2), round((piece + 1) * step, 2)))
    if not windows:
        windows = [(0.0, duration or 5.0)]
    all_text = " ".join(str(((item.get("transcript") or {}).get("text") or "")) for item in timeline).strip()
    advice: List[Dict[str, Any]] = []
    used_times: set = set()
    position = 0
    for offset in range(len(GLOBAL_ANGLES)):
        if len(advice) >= max(minimum, 8):
            break
        role, role_label, issue, after, visual_action, expected = GLOBAL_ANGLES[(start_index + offset) % len(GLOBAL_ANGLES)]
        start, end = windows[(start_index + offset) % len(windows)]
        if duration:
            start = max(0.0, min(start, duration))
            end = max(start + 0.5, min(end, duration))
        window_key = f"{round(start, 2)}-{round(end, 2)}"
        guard = 0
        while window_key in used_times and guard < 8:
            shift = 0.4 * (guard + 1)
            start = round(min(max(0.0, start + shift), max(0.0, (duration or end) - 0.6)), 2)
            end = round(max(start + 0.5, min(end + shift, duration or end + shift)), 2)
            window_key = f"{start}-{end}"
            guard += 1
        used_times.add(window_key)
        segment = None
        for item in timeline:
            seg_start = _num(item.get("start")) or 0.0
            seg_end = _num(item.get("end")) or seg_start
            if seg_end > start and seg_start < end:
                segment = item
                break
        segment = segment or (timeline[0] if timeline else {})
        transcript_text = str(((segment.get("transcript") or {}).get("text") or "")).strip()
        visual = segment.get("visual") if isinstance(segment.get("visual"), dict) else {}
        frames = visual.get("keyframes") if isinstance(visual.get("keyframes"), list) else []
        keyframe_url = frames[0].get("url") if frames else None
        segment_note = (f"本段画面：{_clean_text(visual.get('summary'))}" if visual.get("summary")
                        else f"全片共 {len(timeline)} 段、{len(all_text)} 字口播")
        quote_text = _quote_text(transcript_text) if transcript_text else _quote_text(all_text or "该段画面")
        time_label = f"{start:.1f}–{end:.1f}s"
        advice.append({
            "id": "sa_global_%02d" % (len(advice) + 1),
            "time_range": {"start": round(start, 2), "end": round(end, 2), "label": time_label},
            "segment_id": segment.get("id"),
            "role": role,
            "role_label": ROLE_LABELS.get(role, role_label),
            "transcript": transcript_text[:400],
            "visual_fact": segment_note,
            "keyframe_url": keyframe_url,
            "issue": _clean_text(f"{time_label}（{role_label}）「{quote_text}」：{issue}"),
            "before": _clean_text(transcript_text or segment_note),
            "after": _clean_text(after),
            "visual_fix": {"time_range": time_label, "keyframe_url": keyframe_url,
                           "action": _clean_text(visual_action)},
            "expected": expected,
            "priority": "P0" if role in ("hook", "cta") else "P1",
            "why": "可用段落不足时按本片整体事实补齐的全局建议",
        })
        position += 1
    return advice


def _pad_segment_advice(advice: List[Dict[str, Any]], index: Optional[Dict[str, Any]],
                        minimum: int = 5) -> List[Dict[str, Any]]:
    """保证建议 ≥minimum 条且差异化：优先补其他段落，其次按全片事实补全局建议。"""
    index = index if isinstance(index, dict) else {}
    merged: List[Dict[str, Any]] = []
    seen: set = set()
    time_seen: set = set()

    def _add(item: Dict[str, Any]) -> bool:
        if not isinstance(item, dict):
            return False
        if not _advice_has_reference(item):
            return False
        issue_key = _advice_key(item)
        time_key = _advice_time_key(item)
        if issue_key and issue_key in seen:
            return False
        if time_key and time_key != "None-None" and time_key in time_seen:
            return False
        merged.append(item)
        if issue_key:
            seen.add(issue_key)
        if time_key and time_key != "None-None":
            time_seen.add(time_key)
        return True

    for item in advice or []:
        if not isinstance(item, dict):
            continue
        if not item.get("id"):
            item = dict(item)
            item["id"] = "sa_%02d" % (len(merged) + 1)
        _add(item)
    # 1) 用剩余时间轴段落补差异化建议
    if len(merged) < minimum:
        rule_candidates = _rule_advice_candidates(index)
        for item in rule_candidates:
            if len(merged) >= minimum:
                break
            _add(item)
    # 2) 仍不足 → 全片策略（不同角度 + 不重复时间窗，引用本片事实/关键帧）
    if len(merged) < minimum:
        for item in _global_advice(index, 0, minimum=minimum):
            if len(merged) >= minimum:
                break
            _add(item)
    # 3) 极端兜底：允许同时间窗的不同角度建议（issue 仍差异化）
    if len(merged) < minimum:
        for item in _global_advice(index, 0, minimum=minimum):
            if len(merged) >= minimum:
                break
            candidate = dict(item)
            candidate["id"] = "sa_%02d" % (len(merged) + 1)
            candidate["time_range"] = dict(candidate.get("time_range") or {})
            candidate["time_range"]["label"] = str(candidate["time_range"].get("label") or "全片") + "·补充"
            candidate["issue"] = str(candidate.get("issue") or "") + "（换个角度再改一版）"
            if _advice_has_reference(candidate):
                merged.append(candidate)
    for position, item in enumerate(merged, 1):
        item.setdefault("id", "sa_%02d" % position)
        item.setdefault("priority", "P1")
        time_range = item.get("time_range") if isinstance(item.get("time_range"), dict) else {}
        if not time_range.get("label"):
            start = _num(time_range.get("start")) or 0.0
            end = _num(time_range.get("end")) or start
            time_range["label"] = f"{start:.1f}–{end:.1f}s"
            item["time_range"] = time_range
        if not item.get("visual_fix"):
            item["visual_fix"] = {"time_range": time_range.get("label"),
                                  "keyframe_url": item.get("keyframe_url"),
                                  "action": "按建议补画面/字幕强调"}
    return merged[:8]


def _rule_advice_candidates(index: Dict[str, Any]) -> List[Dict[str, Any]]:
    """复用规则建议（按时间轴逐段），用于补足条数。"""
    try:
        result = _rule_segment_advice(index)
        return result.get("segment_advice") or []
    except Exception:
        return []


def _map_structured_steps(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """把 r8_ai 的 {order,time_range,quote,issue,rewrite,visual,why,priority} 映射成现有建议结构。"""
    mapped: List[Dict[str, Any]] = []
    for position, step in enumerate(steps or [], 1):
        if not isinstance(step, dict):
            continue
        time_range = step.get("time_range")
        start = _num(step.get("start"))
        end = _num(step.get("end"))
        if start is None or end is None:
            matched = re.search(r"([0-9.]+)\s*[-–~]\s*([0-9.]+)", str(time_range or ""))
            if matched:
                start = _num(matched.group(1))
                end = _num(matched.group(2))
        start = start if start is not None else 0.0
        end = end if end is not None else start + 1.0
        label = str(time_range or f"{start:.1f}–{end:.1f}s")
        role = str(step.get("role") or "product")
        quote = str(step.get("quote") or "")
        rewrite = str(step.get("rewrite") or "")
        visual = step.get("visual") or ""
        if isinstance(visual, dict):
            visual = visual.get("action") or visual.get("summary") or ""
        mapped.append({
            "id": "sa_step_%02d" % position,
            "time_range": {"start": start, "end": end, "label": label},
            "segment_id": step.get("segment_id"),
            "role": role,
            "role_label": ROLE_LABELS.get(role, "内容"),
            "transcript": quote,
            "visual_fact": str(step.get("visual_fact") or ""),
            "keyframe_url": step.get("keyframe_url"),
            "issue": str(step.get("issue") or ""),
            "before": quote,
            "after": rewrite,
            "visual_fix": {"time_range": label, "keyframe_url": step.get("keyframe_url"),
                           "action": str(visual)},
            "expected": str(step.get("expected") or step.get("why") or ""),
            "priority": str(step.get("priority") or "P1"),
            "why": str(step.get("why") or ""),
        })
    return mapped


def _audience_problem(text: str) -> Tuple[str, str]:
    audience = next((word for word in AUDIENCE_WORDS if word in text), "")
    problem = next((word for word in PROBLEM_WORDS if word in text), "")
    if not audience:
        audience = "油皮" if any(word in text for word in ("油", "出油")) else "目标人群"
    if not problem:
        problem = "卡粉脱妆"
    return audience, problem


def _product_name(text: str) -> str:
    if "粉底液" in text:
        return "粉底液"
    for word in ("气垫", "粉饼", "遮瑕", "隔离", "面霜", "精华", "口红"):
        if word in text:
            return word
    return "产品"


def _benefit_claim(text: str) -> str:
    for clause in re.split(r"[。！？!?；;，,]", text or ""):
        if any(word in clause for word in ("遮瑕", "持妆", "提亮", "清透", "不脱", "不暗沉",
                                           "柔雾", "水润", "服帖", "轻薄")):
            return clause.strip()[:28]
    return "遮瑕提亮、清透不厚重"


def _price_hint(text: str) -> str:
    matched = re.search(r"(\d+(?:\.\d+)?)\s*(?:元|块)", text or "")
    if matched:
        return matched.group(1) + " 元"
    matched = re.search(r"拍一發?[六6]|买一送一|拍一发[一二三四五六七八九十\d]+", text or "")
    return matched.group(0) if matched else "直播间专属价"


def _timeline_groups(timeline: List[Dict[str, Any]], max_steps: int = 10) -> List[List[Dict[str, Any]]]:
    items = [item for item in timeline if isinstance(item, dict)]
    if not items:
        return []
    # R10：每步严格对应一个 timeline 段（保证 start/end 与段范围一致，容差 0.05）
    return [[item] for item in items]
    if len(items) <= max_steps:
        return [[item] for item in items]
    groups: List[List[Dict[str, Any]]] = []
    for item in items:
        if groups and str(groups[-1][-1].get("stage")) == str(item.get("stage")):
            groups[-1].append(item)
        else:
            groups.append([item])
    while len(groups) > max_steps:
        merged: List[List[Dict[str, Any]]] = []
        index = 0
        while index < len(groups):
            if index + 1 < len(groups) and (
                    (merged and str(merged[-1][-1].get("stage")) == str(groups[index][0].get("stage")))
                    or str(groups[index][0].get("stage")) == str(groups[index + 1][0].get("stage"))):
                first = merged.pop() if merged and str(merged[-1][-1].get("stage")) == str(groups[index][0].get("stage")) else groups[index]
                second = groups[index + 1] if first is groups[index] else groups[index]
                merged.append(first + second)
                index += 2
            else:
                merged.append(groups[index])
                index += 1
        groups = merged[:max_steps]
    return groups


def _group_facts(group: List[Dict[str, Any]]) -> Dict[str, Any]:
    timeline = [item for item in group if isinstance(item, dict)]
    start = float(timeline[0].get("start") or 0.0) if timeline else 0.0
    end = float(timeline[-1].get("end") or start) if timeline else start
    text = " ".join(_seg_text(item) for item in timeline).strip()
    visuals = "；".join(_seg_visual_desc(item) for item in timeline)
    keyframe = next((_seg_keyframe(item) for item in timeline if _seg_keyframe(item)), None)
    return {"segments": timeline, "start": start, "end": end,
            "index_text": " ".join(_seg_text(item) for item in timeline),
            "label": f"{start:g}–{end:g}s", "text": text, "visual": visuals,
            "visual_summary": _seg_visual_desc(timeline[0]) if timeline else "画面",
            "keyframe": keyframe or {},
            "stage": str(timeline[0].get("stage") or "product") if timeline else "product",
            "segment_ids": [item.get("id") for item in timeline if item.get("id")]}


def _safe_quote_fragment(text: Any, limit: int = 44) -> str:
    """返回完整分句（≤limit），超长则尝试按逗号切分；仍超长返回空串（不截断）。"""
    cleaned = _clean_text(str(text or "")).strip()
    if not cleaned:
        return ""
    for sentence in re.split(r"(?<=[。！？!?；;])", cleaned):
        sentence = sentence.strip().strip("，,、")
        if not sentence:
            continue
        if len(sentence) <= limit:
            return sentence
        for clause in re.split(r"[，,、]", sentence):
            clause = clause.strip()
            if clause and len(clause) <= limit:
                return clause
        return ""
    return ""


def _adaptive_product_rewrite(own_text: str, strategy: str, subject: str) -> str:
    """对原口播做最小必要改写：保留原句产品/卖点措辞，只补场景、动作或证据。

    用户要求：不要套统一模板、不要每条都做两边脸对比；改写必须从原句生长出来。
    """
    core = re.sub(r"\s+", " ", str(own_text or "")).strip()
    if not core:
        return ""
    core = re.split(r"(?<=[。！？!?；;])", core)[0].strip().rstrip("。！？!?；;")
    if len(core) > 92:
        core = core[:92].rsplit("，", 1)[0].rstrip("，,、 ")
    if not core:
        return ""
    prefix, suffix = "", ""
    if strategy == "妆前打底":
        prefix = "被暗沉/卡粉困扰的姐妹，"
        suffix = "我平时拿它当妆前，先薄薄拍一层再上粉底。"
    elif strategy == "场景演示":
        suffix = "拍一层就能出门，不用早起化妆。"
    elif strategy == "持妆实测":
        suffix = "我今天上脸带妆到晚上，再看鼻翼暗不暗沉。"
    elif strategy == "上脸演示":
        prefix = "你们把镜头拉近看，" if "拉近" not in core else ""
        suffix = "不是那种厚重假面。"
    elif strategy == "人群/色号适配":
        prefix = "黄一白、自然白姐妹对号入座："
        suffix = "选对色号上脸不假白。"
    else:
        suffix = "你们看镜头里的效果。"
    if suffix:
        text = (prefix + core.rstrip("，,、 ") + "。" + suffix).strip()
    else:
        text = (prefix + core).strip()
    if not text.endswith(("。", "！", "？", "!", "?")):
        text += "。"
    return text


def _char_bigrams(text: str) -> set:
    clean = re.sub(r"[^\w\u4e00-\u9fff]", "", str(text or ""))
    return {clean[i:i + 2] for i in range(max(0, len(clean) - 1))}


def _adaptive_overlap(rewrite: str, original: str) -> float:
    """改写与原句的字符二元组重合度（判断是否从原句生长，而非套模板）。"""
    left, right = _char_bigrams(rewrite), _char_bigrams(original)
    if not left or not right:
        return 0.0
    return len(left & right) / max(1, len(left))


def _rule_step_content(facts: Dict[str, Any]) -> Dict[str, str]:
    stage = facts["stage"]
    label = facts["label"]
    issue_quote = _safe_quote_fragment(facts.get("quote_text") or facts["text"]
                                       or ("画面：" + facts["visual_summary"]), 44)
    issue_ref = f"「{issue_quote}」" if issue_quote else "本段台词"
    quote = (facts.get("quote_text") or facts["text"]
             or "（该段无口播，为自动补齐段）")
    visual_desc = facts["visual_summary"]
    combined_text = (facts.get("text") or "") + " " + (facts.get("index_text") or "")
    audience, problem = _audience_problem(combined_text)
    subject = _product_name(combined_text)
    claim = _benefit_claim(facts["text"])
    price = _price_hint(facts["text"])
    if stage == "hook":
        issue = (f"开头 {label} 用{issue_ref}直接讲产品/促销，没有先点名人群或问题，"
                 f"观众刷到不知道这条跟自己有什么关系。")
        rewrite = f"先别划走，被{problem}困扰的姐妹，我用这瓶{subject}上脸给你看。"
        visual = (f"现在画面是{visual_desc}；改成：开头 {label} 先拍手拿{subject}按一泵在手背，"
                  f"镜头推近看质地，再切半脸暗沉对比，字幕只打「{problem}看这里，实测给你看」，前 2 秒不报价格。")
        why = "前 5 秒不点名人群，观众没有停下来的理由，很容易直接划走。"
        priority = "P0"
    elif stage == "product":
        own_text = facts["text"] or ""
        if own_text:
            first_clause = re.split(r"[。！？!?；;]", own_text)[0].strip()
            unique_hint = first_clause[:24] if first_clause else ""
        else:
            unique_hint = ""
        if any(word in own_text for word in ("妆前", "隔离", "多效", "打底")):
            strategy = "妆前打底"
            issue = (f"{label} 在讲妆前/多效卖点{issue_ref}，但画面是{visual_desc}，"
                     f"观众看不到它和后续底妆怎么配合。")
            rewrite = (f"这瓶{subject}我平时当妆前用，先薄薄拍一层再上粉底；"
                       f"你们看这半张脸更服帖，后面也不容易卡。")
            visual = (f"改拍：{label} 先拍手背推开，再点半张脸，接着上粉底；"
                      f"镜头拉近到鼻翼/眼下边缘，字幕打「妆前打底更服帖」，不拍全脸对比。")
            why = f"妆前卖点要用「顺序」证明：先打底再上妆，观众才知道什么时候用；本段（{label}）单独补打底过程。"
        elif any(word in own_text for word in ("过年", "懒", "出门", "早上", "通勤")):
            strategy = "场景演示"
            issue = (f"{label} 讲出门/懒人场景{issue_ref}，但画面是{visual_desc}，"
                     f"观众看不到这个场景能省多少事。")
            rewrite = (f"过年不想早起化妆的姐妹，洗完脸拍一层{subject}就能出门；"
                       f"我到晚上也没补，你们看这个状态。")
            visual = (f"改拍：{label} 换成出门场景（换衣/拿包/赶时间），同一光线记录上脸和晚上状态，"
                      f"字幕打「早上 vs 晚上」；本段不重复半脸对比。")
            why = f"场景词要配可代入的镜头，观众才会想到自己赶时间的早晨；本段（{label}）单独拍场景。"
        elif any(word in own_text for word in ("持妆", "一整天", "24h", "不暗沉", "不脱")):
            strategy = "持妆实测"
            issue = (f"{label} 讲持妆{issue_ref}，但画面是{visual_desc}，"
                     f"没有时间/局部状态证明，观众只能听参数。")
            rewrite = (f"这半张脸只拍了一层{subject}，痘印和暗沉都压住了；"
                       f"我带妆到晚上再看，鼻翼也没脱。")
            visual = (f"改拍：{label} 只上半张脸，保留另一半原状；正脸→鼻翼→嘴角三段局部特写，"
                      f"加「上妆时/带妆后」时间字幕，不喊口号。")
            why = f"持妆要用局部状态证明，不能只念「24 小时」；本段（{label}）单独做时间点记录。"
        elif any(word in own_text for word in ("拍开", "遮瑕力", "粉质", "服帖", "轻薄", "遮瑕", "气垫", "膏")):
            strategy = "上脸演示"
            issue = (f"{label} 讲遮瑕/服帖{issue_ref}，但缺少拍开、上脸过程，"
                     f"观众只能听不能信。")
            if any(word in own_text for word in ("粉质", "拉近", "细腻")):
                rewrite = (f"你们把镜头拉近看，{subject}拍开后粉质很细，"
                           f"鼻翼的泛红也盖住了，边缘不卡。")
            else:
                rewrite = (f"我在这半张脸拍开给你们看，{subject}一层就把泛红压住，"
                           f"边缘也不卡，你们看这个服帖度。")
            visual = (f"改拍：{label} 实拍拍开过程（当前画面：{visual_desc}），"
                      f"先局部再半脸，给鼻翼/眼下边缘特写，字幕「{claim}」；不统一做全脸对比。")
            why = f"遮瑕力只用嘴说，没有拍开对比，观众会觉得是广告词；本段（{label}）单独补拍开过程。"
        elif any(word in own_text for word in ("色号", "肤色", "黄皮", "白皮", "油皮", "干皮")):
            strategy = "人群/色号适配"
            issue = (f"{label} 讲人群/色号{issue_ref}，但画面是{visual_desc}，"
                     f"观众不知道自己该选哪个。")
            rewrite = (f"黄一白、自然白姐妹对号入座：{subject}选对色号，"
                       f"上脸不假白；具体选哪个看你们自己的肤色。")
            visual = (f"改拍：{label} 同框摆两个色号/两种肤色手背试色，字幕标「黄一白/自然白」，"
                      f"镜头拍试色边缘，不做统一半脸对比。")
            why = f"人群/色号要给出「怎么选」的画面，观众才能对号入座；本段（{label}）单独拍试色。"
        else:
            strategy = "效果展示"
            issue = (f"{label} 在讲卖点{issue_ref}，但画面是{visual_desc}，"
                     f"看不到实际效果，观众容易觉得只是口播。")
            rewrite = f"这半张脸我只上了一层{subject}，痘印和暗沉都淡了，你们看两边肤色差。"
            visual = (f"改拍：{label} 补本段产品特写（当前画面：{visual_desc}），"
                      f"再接半脸上脸对比，字幕「{claim}」。")
            why = f"这段卖点「{claim}」缺少对应画面，观众听完记不住具体效果；本段（{label}）单独补上脸效果。"
        priority = "P1"
        adaptive = _adaptive_product_rewrite(own_text, strategy, subject)
        if adaptive:
            rewrite = adaptive
    elif stage == "mechanism":
        issue = (f"{label} 的福利{issue_ref}停在赠品名称/活动名，"
                 f"没有把「现在买为什么划算」算给观众看。")
        gift = "同款小样"
        if "送" in quote:
            clause = next((part for part in re.split(r"[。！？!?；;]", quote) if "送" in part), "")
            gift_text = clause.split("送", 1)[1].strip(" ，,、.") if clause else ""
            gift_text = re.split(r"[，,、；;]", gift_text)[0].strip(" ，,、.")[:16] if gift_text else ""
            if gift_text:
                gift = gift_text
        price_text = "更划算" if price == "直播间专属价" else price
        rewrite = (f"今天在直播间下单，除了正装还送{gift}，"
                   f"算下来{price_text}，只限这一场。")
        visual = (f"目前{visual_desc}；把正装和赠品摆到桌面，手指逐一点数，屏幕打出「到手清单」，"
                  f"最后定格价格牌 2 秒，口播把 {price} 和赠品一次说清。")
        why = "只报赠品不算账，观众感受不到现在买更划算，进房动力不足。"
        priority = "P1"
    else:
        issue = (f"结尾 {label} 的{issue_ref}没有明确告诉观众下一步去哪，"
                 f"进房动作偏弱。")
        rewrite = f"想试的姐妹点左下角进直播间，报「视频」领今天的专属价，晚了就恢复原价。"
        visual = (f"目前{visual_desc}；换成直播间入口录屏或主播招手画面，左下角加箭头贴片，"
                  f"字幕打「点左下角进直播间」，口播同步说「报视频领专属价」。")
        why = "结尾没有明确动作，观众看完就滑走，不会进直播间。"
        priority = "P0"
    strategy = locals().get("strategy") or {"hook": "钩子", "mechanism": "福利机制", "cta": "进房引导"}.get(stage, stage)
    return {"issue": issue, "rewrite": rewrite, "visual": visual, "why": why,
            "priority": priority, "quote": quote, "strategy": strategy}


def _norm_similarity_text(text: Any) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]", "", str(text or "")).lower()


def _texts_similar(first: Any, second: Any) -> bool:
    """归一化后相同/包含/字符 Jaccard≥0.75 视为同质化。"""
    left = _norm_similarity_text(first)
    right = _norm_similarity_text(second)
    if not left or not right:
        return False
    if left == right:
        return True
    if left in right or right in left:
        shorter = min(len(left), len(right))
        longer = max(len(left), len(right))
        if longer and shorter / longer >= 0.62:
            return True
    left_chars, right_chars = set(left), set(right)
    union = left_chars | right_chars
    if union and len(left_chars & right_chars) / len(union) >= 0.75:
        return True
    return False


def _segment_need_score(seg: Dict[str, Any]) -> int:
    text = _seg_text(seg)
    visual = _seg_visual(seg)
    stage = str(seg.get("stage") or "product")
    score = 0
    if stage == "hook":
        if not any(word in text for word in AUDIENCE_WORDS):
            score += 6
        if not any(word in text for word in PROBLEM_WORDS):
            score += 2
        if len(text) < 8:
            score += 2
    elif stage == "cta":
        if not any(word in text for word in ("点左下角", "进直播间", "点击", "小黄车", "购物车", "预约", "赶紧进")):
            score += 6
        if len(text) < 12:
            score += 2
    elif stage == "mechanism":
        if not re.search(r"\d+(?:\.\d+)?\s*(?:元|块)|到手\s*\d+\s*件|拍一發?[六6]", text):
            score += 5
    else:
        action = str(visual.get("action") or "")
        if not any(word in action for word in ("演示", "对比", "展示")):
            score += 3
        if not any(word in text for word in AUDIENCE_WORDS):
            score += 1
        if len(text) >= 8:
            score += 2
    return score


def _select_changed_indices(index: Dict[str, Any],
                            timeline: List[Dict[str, Any]]) -> List[int]:
    """确定性选择建议修改段：changed_n=min(5,max(3,segments_n-1))，最多 6。"""
    total = len(timeline)
    if total <= 0:
        return []
    target = min(6, min(5, max(3, total - 1)))
    scores = [_segment_need_score(seg) for seg in timeline]
    selected: List[int] = []

    def add(position: int) -> None:
        if 0 <= position < total and position not in selected and len(selected) < target:
            selected.append(position)

    by_stage: Dict[str, List[int]] = {}
    for position, seg in enumerate(timeline):
        by_stage.setdefault(str(seg.get("stage") or "product"), []).append(position)

    # 1) hook（若钩子窗有问题；选本 hstage 下信息最完整的一段）
    hooks = sorted(by_stage.get("hook", []),
                   key=lambda pos: (not bool(timeline[pos].get("estimated")),
                                    scores[pos], len(_seg_text(timeline[pos]))), reverse=True)
    if hooks and scores[hooks[0]] > 0:
        add(hooks[0])
    # 2) cta
    ctas = sorted(by_stage.get("cta", []),
                  key=lambda pos: (not bool(timeline[pos].get("estimated")), scores[pos],
                                   len(_seg_text(timeline[pos]))), reverse=True)
    if ctas and scores[ctas[0]] > 0:
        add(ctas[0])
    # 3) mechanism（只选 1 段最需要改的）
    mechanisms = sorted(by_stage.get("mechanism", []),
                        key=lambda pos: (scores[pos], len(_seg_text(timeline[pos]))), reverse=True)
    if mechanisms and scores[mechanisms[0]] > 0:
        add(mechanisms[0])
    # 4) product 最多 2 段，从本段自身事实生成不同角度
    products = sorted(by_stage.get("product", []),
                      key=lambda pos: (not bool(timeline[pos].get("estimated")),
                                       scores[pos], len(_seg_text(timeline[pos]))), reverse=True)
    product_added = 0
    for position in products:
        if product_added >= 2:
            break
        if not _seg_text(timeline[position]):
            continue
        add(position)
        if position in selected:
            product_added += 1
    # 5) 其他未覆盖问题/兜底：按需补足到 target（优先非 estimated、信息更长的段）
    remaining = sorted([pos for pos in range(total) if pos not in selected],
                       key=lambda pos: (not bool(timeline[pos].get("estimated")),
                                        scores[pos], len(_seg_text(timeline[pos]))), reverse=True)
    for position in remaining:
        if len(selected) >= target:
            break
        if not _seg_text(timeline[position]) and any(
                _seg_text(timeline[pos]) for pos in remaining if pos not in selected):
            continue
        add(position)
    # 6) 至少 3 个不同 stage（尽可能）
    if len({str(timeline[pos].get("stage")) for pos in selected}) < 3:
        for stage in ("hook", "mechanism", "cta", "product"):
            if len(selected) >= target:
                break
            if any(str(timeline[pos].get("stage")) == stage for pos in selected):
                continue
            candidates = [pos for pos in by_stage.get(stage, []) if pos not in selected]
            if candidates:
                add(candidates[0])
    # 7) product 硬上限 2 段（稀疏素材只有 hook+product 时 changed_n 允许低于公式，summary 说明）
    product_selected = [pos for pos in selected if str(timeline[pos].get("stage")) == "product"]
    if len(product_selected) > 2:
        for extra in product_selected[2:]:
            if extra in selected:
                selected.remove(extra)
        for position in sorted([pos for pos in range(total)
                                if pos not in selected
                                and str(timeline[pos].get("stage")) != "product"],
                               key=lambda pos: (not bool(timeline[pos].get("estimated")),
                                                scores[pos], len(_seg_text(timeline[pos]))),
                               reverse=True):
            if len(selected) >= target:
                break
            add(position)
    return sorted(selected)


def _keep_reason(seg: Dict[str, Any]) -> str:
    stage = str(seg.get("stage") or "product")
    if seg.get("estimated"):
        return "这段是自动补齐的过渡段，原片没有独立台词，先保持现状"
    if stage == "hook":
        return "这段钩子已能让观众听懂主题，先保持，不必重写"
    if stage == "product":
        visual = _seg_visual(seg)
        action = str(visual.get("action") or "")
        if any(word in action for word in ("演示", "对比", "展示")):
            return "这段已有产品演示/卖点画面，先保持，不必重写"
        return "这段产品信息与前后段重复度低，先保持"
    if stage == "mechanism":
        return "这段福利信息已说明白，先保持"
    if stage == "cta":
        return "这段进房动作已相对明确，先保持"
    return "这段与前后信息衔接正常，先保持"


def _segment_advice_from_step(step: Dict[str, Any], position: int) -> Dict[str, Any]:
    return {
        "id": "sa_step_%02d" % position,
        "time_range": dict(step.get("time_range_obj") or {}),
        "segment_id": step.get("segment_id"), "segment_ids": step.get("segment_ids"),
        "index_ref": step.get("index_ref"),
        "stage": step.get("stage"), "stage_label": step.get("stage_label"),
        "role": step.get("role"), "role_label": step.get("stage_label"),
        "transcript": step.get("quote"), "before": step.get("quote"),
        "quote_estimated": step.get("quote_estimated"), "quote_source": step.get("quote_source"),
        "visual_fact": step.get("visual_fact"),
        "keyframe_url": step.get("keyframe_url"), "keyframe_t": step.get("keyframe_t"),
        "issue": step.get("issue"), "after": step.get("rewrite"),
        "visual_fix": {"time_range": step.get("time_range"),
                       "keyframe_url": step.get("keyframe_url"),
                       "action": step.get("visual")},
        "expected": step.get("why"), "priority": step.get("priority"),
        "strategy": step.get("strategy") or step.get("stage"),
        "why": step.get("why"), "estimated": step.get("estimated"),
        "changed": True,
    }


def _dedupe_changed_steps(steps: List[Dict[str, Any]],
                          timeline: List[Dict[str, Any]]) -> None:
    """同 stage 内 rewrite/visual 同质化时改不同角度（product 最多 2 段）。"""
    for position, step in enumerate(steps):
        stage = str(step.get("stage") or "product")
        previous = [item for item in steps[:position] if str(item.get("stage")) == stage]
        if not previous:
            continue
        for attempt in range(3):
            duplicated = False
            for item in previous:
                if _texts_similar(step.get("rewrite"), item.get("rewrite")):
                    duplicated = True
                    break
            if not duplicated:
                break
            if attempt == 0:
                step["rewrite"] = ("这一段我换个讲法：先看这半张脸的前后变化，"
                                   "再告诉你们它到底好在哪里。")
            elif attempt == 1:
                step["rewrite"] = ("换一个角度：不重复前面的卖点，这一段只讲一个最具体的上脸效果。")
            else:
                step["rewrite"] = ("这段改成先给结果、再解释：一句话说清本段效果，画面同步给对比。")
    for position, step in enumerate(steps):
        stage = str(step.get("stage") or "product")
        previous = [item for item in steps[:position] if str(item.get("stage")) == stage]
        if not previous:
            continue
        for attempt in range(3):
            duplicated = any(_texts_similar(step.get("visual"), item.get("visual"))
                             for item in previous)
            if not duplicated:
                break
            keyframe = step.get("keyframe_t")
            try:
                kf_text = f"{float(keyframe):g}s" if keyframe is not None else "本段中间"
            except (TypeError, ValueError):
                kf_text = "本段中间"
            step["visual"] = (f"本段单独改画面：在 {kf_text} 先拍产品上脸的近景，"
                              f"再切半脸对比，最后定格 1 秒字幕，不和其他段用同一组镜头。")


def _canonical_advice_steps(index: Dict[str, Any],
                            diagnosis_record: Optional[Dict[str, Any]] = None,
                            ai_steps: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """R11：只对建议修改段生成建议（changed），其余段进 kept_segments；同 stage 去同质化。"""
    timeline = [item for item in (index.get("timeline") or []) if isinstance(item, dict)]
    index_text = " ".join(_seg_text(item) for item in timeline)
    all_steps: List[Dict[str, Any]] = []
    duration = float(index.get("duration_s") or 0.0)
    for position, segment in enumerate(timeline, 1):
        facts = _group_facts([segment])
        facts["index_text"] = index_text
        if not facts["text"]:
            group_ids = set(facts["segment_ids"])
            earlier = [seg for seg in timeline
                       if str(seg.get("id")) not in group_ids and _seg_text(seg)
                       and float(seg.get("end") or 0.0) <= facts["start"] + 0.051]
            later = [seg for seg in timeline
                     if str(seg.get("id")) not in group_ids and _seg_text(seg)
                     and float(seg.get("start") or 0.0) >= facts["end"] - 0.051]
            neighbor = earlier[-1] if earlier else (later[0] if later else None)
            if neighbor is not None:
                facts["quote_text"] = _seg_text(neighbor)
                facts["quote_estimated"] = True
        content = _rule_step_content(facts)
        if isinstance(ai_steps, list) and facts.get("stage") != "product":
            for ai_step in ai_steps:
                if not isinstance(ai_step, dict):
                    continue
                try:
                    ai_start = float(ai_step.get("start"))
                    ai_end = float(ai_step.get("end"))
                except (TypeError, ValueError):
                    continue
                if abs(ai_start - facts["start"]) > 0.06 or abs(ai_end - facts["end"]) > 0.06:
                    continue
                ai_visual = str(ai_step.get("visual") or "")
                ai_rewrite = str(ai_step.get("rewrite") or "")
                ai_issue = str(ai_step.get("issue") or "")
                if ai_issue and len(ai_issue) >= 10:
                    content["issue"] = ai_issue[:220]
                complete_rewrite = (ai_rewrite and 10 <= len(ai_rewrite) <= 240
                                    and "…" not in ai_rewrite and "..." not in ai_rewrite
                                    and ai_rewrite.rstrip().endswith(("。", "！", "？", "!", "?"))
                                    and not ai_rewrite.startswith(("补", "加一句")))
                if complete_rewrite and facts.get("stage") == "product":
                    # 用户反馈：product 必须从原句做适应改写，不能套模板/两边脸对比。
                    generic_markers = ("换个讲法", "前后变化", "适合想要", "日常通勤也能用",
                                       "两边脸", "两边肤色", "这一段")
                    product_terms = ("粉底液", "气垫", "粉霜", "遮瑕", "隔离", "持妆", "提亮",
                                     "服帖", "清透", "水润", "控油", "暗沉", "肤色", "质地")
                    if (any(marker in ai_rewrite for marker in generic_markers)
                            or not any(term in ai_rewrite for term in product_terms)
                            or _adaptive_overlap(ai_rewrite, facts.get("text") or "") < 0.18):
                        complete_rewrite = False
                if complete_rewrite:
                    content["rewrite"] = ai_rewrite
                if ai_visual and any(token in ai_visual for token in
                                     ("镜头", "特写", "字幕", "对比", "画面", "秒", "构图", "切")):
                    content["visual"] = ai_visual[:260]
                if str(ai_step.get("why") or "").strip():
                    content["why"] = str(ai_step.get("why"))[:200]
                break
        label = facts["label"]
        if "…" in str(content.get("rewrite") or "") or "..." in str(content.get("rewrite") or ""):
            content["rewrite"] = {
                "hook": "先别划走，被卡粉脱妆困扰的姐妹，我用这瓶粉底液上脸给你看。",
                "product": "这一段改成直接演效果，先拍产品质地，再给半脸前后对比。",
                "mechanism": "今天在直播间下单，除了正装还送同款小样，算下来更划算，只限这一场。",
                "cta": "想试的姐妹点左下角进直播间，报「视频」领今天的专属价，晚了就恢复原价。",
            }.get(str(facts.get("stage")), "按上面的时间范围把这句台词完整重写一遍。")
        all_steps.append({
            "order": position, "id": "step_%02d" % position,
            "start": round(facts["start"], 2), "end": round(facts["end"], 2),
            "time_range": label,
            "time_range_obj": {"start": round(facts["start"], 2),
                               "end": round(facts["end"], 2), "label": label},
            "segment_id": (facts["segment_ids"] or [None])[0],
            "segment_ids": facts["segment_ids"],
            "index_ref": (facts["segment_ids"] or [None])[0],
            "stage": facts["stage"], "stage_label": STAGE_LABELS.get(facts["stage"], "内容"),
            "role": STAGE_ROLES.get(facts["stage"], "product"),
            "quote": content["quote"],
            "quote_estimated": bool(facts.get("quote_estimated")),
            "quote_source": ("nearest_transcript" if facts.get("quote_estimated")
                             else ("segment" if facts.get("text") else "none")),
            "issue": _clean_text(content["issue"]),
            "rewrite": _clean_text(content["rewrite"]),
            "visual": _clean_text(content["visual"]), "why": _clean_text(content["why"]),
            "strategy": content.get("strategy") or facts["stage"],
            "priority": content["priority"],
            "keyframe_t": (facts["keyframe"] or {}).get("t"),
            "keyframe_url": (facts["keyframe"] or {}).get("url"),
            "visual_fact": _clean_text(facts["visual"]),
            "estimated": bool(segment.get("estimated")),
            "changed": False,
        })
    selected = _select_changed_indices(index, timeline)
    changed_steps = [dict(all_steps[position]) for position in selected]
    for position, step in enumerate(changed_steps, 1):
        step["order"] = position
        step["id"] = "step_%02d" % position
        step["changed"] = True
    _dedupe_changed_steps(changed_steps, timeline)
    changed_ids = {str(step.get("segment_id")) for step in changed_steps}
    kept_segments: List[Dict[str, Any]] = []
    for segment in timeline:
        if str(segment.get("id")) in changed_ids:
            continue
        kept_segments.append({
            "segment_id": segment.get("id"),
            "stage": segment.get("stage"),
            "stage_label": segment.get("stage_label") or STAGE_LABELS.get(str(segment.get("stage")), "内容"),
            "time_range": {"start": round(float(segment.get("start") or 0), 2),
                           "end": round(float(segment.get("end") or 0), 2),
                           "label": f"{float(segment.get('start') or 0):g}–{float(segment.get('end') or 0):g}s"},
            "reason": _keep_reason(segment),
        })
    missing_stage_advice: List[Dict[str, Any]] = []
    for stage in (index.get("stages") or []):
        if not isinstance(stage, dict) or stage.get("present"):
            continue
        stage_id = str(stage.get("id") or "")
        label = str(stage.get("label") or STAGE_LABELS.get(stage_id, stage_id))
        target = next((item for item in changed_steps if item.get("stage") == "cta"),
                      changed_steps[-1] if changed_steps else None)
        advice_text = (f"全片缺少「{label}」阶段：建议在结尾前补拍/补说{label}，"
                       f"用一句具体台词把信息说清。")
        missing_stage_advice.append({"stage": stage_id, "label": label,
                                     "time_range": ({"start": target["start"], "end": target["end"]}
                                                    if target else {"start": 0.0, "end": duration}),
                                     "segment_id": target.get("segment_id") if target else None,
                                     "advice": advice_text})
        if target is not None:
            target["issue"] = _clean_text(str(target.get("issue") or "") + "；" + advice_text)
            target["missing_stage"] = stage_id
    for step in changed_steps:
        for field in ("issue", "why"):
            value = str(step.get(field) or "")
            if "…" in value or "..." in value:
                step[field] = value.replace("…", "").replace("...", "").rstrip("，,、") + "。"
    for kept_item in kept_segments:
        reason = str(kept_item.get("reason") or "")
        if "…" in reason or "..." in reason:
            kept_item["reason"] = reason.replace("…", "").replace("...", "").rstrip("，,、") + "。"
    segment_advice = [_segment_advice_from_step(step, position)
                      for position, step in enumerate(changed_steps, 1)]
    changed_coverage = round(sum(float(step.get("end") or 0) - float(step.get("start") or 0)
                                 for step in changed_steps) / duration * 100, 1) if duration else 0.0
    total = len(timeline)
    changed_n = len(changed_steps)
    kept_n = len(kept_segments)
    advice_summary = {
        "segments_total": total, "changed_n": changed_n, "kept_n": kept_n,
        "changed_coverage_pct": changed_coverage, "reviewed_coverage_pct": 100,
        "message": f"共 {total} 段，建议修改 {changed_n} 段，其余 {kept_n} 段保持",
    }
    formula_n = min(6, min(5, max(3, total - 1)))
    if changed_n < formula_n:
        advice_summary["note"] = (f"该片除 hook 外主要是 product 段，product 最多改 2 段，"
                                  f"因此实际建议修改 {changed_n} 段（其余保持）。")
    reasons = _build_key_reasons(index, changed_steps)
    summary = _advice_summary(index, changed_steps, reasons)
    structured = {
        "summary": summary, "steps": changed_steps,
        "changed_n": changed_n, "kept_n": kept_n,
        "changed_coverage_pct": changed_coverage, "reviewed_coverage_pct": 100,
        "coverage": index.get("coverage"),
    }
    return {"segment_advice": segment_advice, "structured_advice": structured,
            "advice_summary": advice_summary, "kept_segments": kept_segments,
            "generated_by": "rule", "mode": "offline",
            "missing_stage_advice": missing_stage_advice,
            "glossary_ids": ["timeline", "hook", "product", "mechanism", "cta"]}


def _key_reason_seed(index: Dict[str, Any], steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return _build_key_reasons(index, steps)


def _advice_summary(index: Dict[str, Any], steps: List[Dict[str, Any]],
                    reasons: List[Dict[str, Any]]) -> str:
    duration = float(index.get("duration_s") or 0.0)
    coverage = index.get("coverage") or {}
    reason_titles = [str(reason.get("title") or "") for reason in reasons[:3] if reason.get("title")]
    body = "；".join(reason_titles)
    missing_text = ""
    if index.get("missing_stages"):
        labels = [STAGE_LABELS.get(stage, stage) for stage in index.get("missing_stages") or []]
        missing_text = "；缺少" + "、".join(labels) + "阶段，需补拍/补说"
    return (f"全片 {duration:g} 秒共 {len(index.get('timeline') or [])} 段，已覆盖 "
            f"{coverage.get('coverage_pct', 0):g}%。{body}{missing_text}。"
            f"先按时间轴从开头钩子和结尾进房引导改起。")[:280]


def _build_key_reasons(index: Dict[str, Any], steps: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    timeline = [item for item in (index.get("timeline") or []) if isinstance(item, dict)]
    stages = {str(stage.get("id")): stage for stage in (index.get("stages") or [])
              if isinstance(stage, dict)}
    duration = float(index.get("duration_s") or 0.0)
    hook = stages.get("hook") or {}
    product = stages.get("product") or {}
    mechanism = stages.get("mechanism") or {}
    cta = stages.get("cta") or {}
    hook_text = str(hook.get("transcript") or "")
    product_text = str(product.get("transcript") or "")
    mechanism_text = str(mechanism.get("transcript") or "")
    cta_text = str(cta.get("transcript") or "")
    hook_label = f"{float(hook.get('start') or 0):g}–{min(5.0, float(hook.get('end') or 5.0)):g}s"
    audience, problem = _audience_problem(hook_text or product_text)
    subject = _product_name(hook_text + product_text)
    claim = _benefit_claim(product_text or hook_text)
    reasons: List[Dict[str, Any]] = []
    # 1) 钩子
    hook_quote = _safe_quote_fragment(hook_text, 52) or "开头没有完整可引用台词"
    if not any(word in hook_text for word in AUDIENCE_WORDS):
        title = f"钩子没留住人：开头 {hook_label} 没有先点名人群或问题"
        detail = (f"{hook_label} 原话是「{hook_quote}」，观众刷到只听到产品名和促销，"
                  f"不知道这条跟自己有什么关系，很容易划走。"
                  f"先把第一句改成「先别划走，被{problem}困扰的姐妹，我用这瓶{subject}上脸给你看」，"
                  f"前 5 秒只做一件事：让目标人群停下来。")
    else:
        title = f"钩子信息太挤：开头 {hook_label} 同时塞了人群、产品和价格"
        detail = (f"{hook_label} 原话是「{hook_quote}」，一句话里信息太多，观众还没听清就跟自己无关。"
                  f"把开头改成先点名人群和问题「被{problem}困扰的姐妹看这里」，"
                  f"产品和价格留到第 6 秒之后再出现。")
    reasons.append({"id": "reason_01", "title": title, "detail": detail, "severity": "high",
                    "evidence": {"time_window": {"start": float(hook.get("start") or 0.0),
                                                 "end": min(5.0, float(hook.get("end") or 5.0)),
                                                 "label": hook_label},
                                 "segment_id": (hook.get("segment_ids") or [None])[0],
                                 "quote": hook_quote, "stage": "hook"}})
    # 2) 产品 / 福利机制
    missing_stages = set(index.get("missing_stages") or [])
    if "mechanism" in missing_stages or not mechanism_text:
        focus = _stage_focus(index, "product")
        title = "缺少福利机制：观众看完不知道为什么要现在买"
        base_quote = _safe_quote_fragment(focus["text"], 44) or "本段没有完整可引用台词"
        detail = (f"全片 {duration:g} 秒里基本只讲产品，{focus['label']} 原话是「{base_quote}」，"
                  f"没有出现价格、赠品或活动，观众会觉得东西不错但跟自己现在没关系。"
                  f"在 {max(0.0, duration - 6.0):g} 秒左右补一句「今天直播间下单，除了正装还送同款小样，算下来更划算」，"
                  f"把购买理由说清楚。")
        evidence_text = base_quote
        evidence_start = focus["start"]
        evidence_end = focus["end"]
    elif not re.search(r"\d+(?:\.\d+)?\s*(?:元|块)|拍一發?[六6]|买一送一|到手\s*\d+\s*件", mechanism_text):
        focus = _stage_focus(index, "mechanism")
        title = "福利没有算账：只报活动名，观众感受不到划算"
        base_quote = _safe_quote_fragment(focus["text"], 44) or "本段没有完整可引用台词"
        detail = (f"{focus['label']} 原话是「{base_quote}」，只报了活动和赠品名称，"
                  f"没有把「到手几件、合多少钱」算给观众看。"
                  f"补一句「拍一瓶到手一瓶再送小样，算下来一件不到 30」，让观众一眼知道现在买更划算。")
        evidence_text = base_quote
        evidence_start = focus["start"]
        evidence_end = focus["end"]
    else:
        focus = _stage_focus(index, "product")
        title = "产品介绍只有口播：看不到上脸效果"
        base_quote = _safe_quote_fragment(focus["text"], 44) or "本段没有完整可引用台词"
        detail = (f"{focus['label']} 在讲「{base_quote}」，但画面是{focus['visual']}，"
                  f"观众只能听不能信。"
                  f"补两个镜头：手背推开看延展、半脸涂抹看遮瑕，"
                  f"字幕把「{claim}」标出来，再继续讲卖点。")
        evidence_text = base_quote
        evidence_start = focus["start"]
        evidence_end = focus["end"]
    reasons.append({"id": "reason_02", "title": title, "detail": detail, "severity": "high",
                    "evidence": {"time_window": {"start": evidence_start, "end": evidence_end,
                                                 "label": f"{evidence_start:g}–{evidence_end:g}s"},
                                 "segment_id": ((mechanism.get("segment_ids") or [None])[0]
                                                if "机制" in title else (product.get("segment_ids") or [None])[0]),
                                 "quote": evidence_text, "stage": "mechanism" if "机制" in title else "product"}})
    # 3) 进房引导
    if "cta" in missing_stages or not cta_text:
        title = "结尾没有进房引导：观众看完不知道该去哪"
        detail = (f"最后 {max(0.0, duration - 3.0):g}–{duration:g} 秒没有告诉观众下一步做什么，"
                  f"观众看完就滑走，导流链路断在最后一环。"
                  f"在结尾补一句「想试的姐妹点左下角进直播间，报「视频」领今天的专属价」，"
                  f"同时把直播间入口箭头贴片放到画面左下角。")
        evidence_start = max(0.0, duration - 3.0)
        evidence_end = duration
        evidence_text = "结尾没有进房引导台词"
    else:
        focus = _stage_focus(index, "cta")
        short_quote = _safe_quote_fragment(focus["text"], 18) or "这段"
        title = f"进房引导偏弱：结尾只说了「{short_quote}」，没说去哪、怎么进"
        base_quote = _safe_quote_fragment(focus["text"], 46) or "本段没有完整可引用台词"
        detail = (f"{float(cta.get('start') or 0):g}–{float(cta.get('end') or 0):g} 秒原话是「{base_quote}」，"
                  f"观众听完只知道可以试，却不知道要进直播间、点哪里、报什么。"
                  f"把结尾改成「点左下角进直播间，报「视频」领专属价」，并给左下角加箭头贴片，"
                  f"让动作一眼可见。")
        evidence_start = focus["start"]
        evidence_end = focus["end"]
        evidence_text = base_quote
    reasons.append({"id": "reason_03", "title": title, "detail": detail, "severity": "mid",
                    "evidence": {"time_window": {"start": evidence_start, "end": evidence_end,
                                                 "label": f"{evidence_start:g}–{evidence_end:g}s"},
                                 "segment_id": (cta.get("segment_ids") or [None])[0],
                                 "quote": evidence_text, "stage": "cta"}})
    return reasons


def _legacy_advice_from_steps(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    legacy: List[Dict[str, Any]] = []
    for position, step in enumerate(steps[:3], 1):
        legacy.append({"id": "advice_%02d" % position,
                       "priority": step.get("priority") or "P1",
                       "priority_label": "立改" if str(step.get("priority")) == "P0" else "尽快",
                       "title": step.get("issue") or "逐段优化",
                       "before": step.get("quote") or "",
                       "after": step.get("rewrite") or "",
                       "suggestion": step.get("rewrite") or "",
                       "detail": step.get("visual") or "",
                       "expected": step.get("why") or "",
                       "why": step.get("why") or "",
                       "time_range": step.get("time_range"),
                       "segment_id": step.get("segment_id"),
                       "index_ref": step.get("index_ref"),
                       "stage": step.get("stage"),
                       "evidence": {"time_window": step.get("time_range"),
                                    "segment_id": step.get("segment_id"),
                                    "quote": step.get("quote")}})
    return legacy


def _needs_r10_record(record: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(record, dict):
        return True
    if not isinstance(record.get("stages"), list) or not isinstance(record.get("coverage"), dict):
        return True
    if len(record.get("issues") or []) != 3:
        return True
    steps = ((record.get("structured_advice") or {}).get("steps")
             if isinstance(record.get("structured_advice"), dict) else None)
    if not isinstance(steps, list) or not steps:
        return True
    timeline = record.get("timeline")
    return False


def build_segment_advice(index: Optional[Dict[str, Any]],
                         diagnosis_record: Optional[Dict[str, Any]] = None,
                         api_key: Optional[str] = None, model: Optional[str] = None,
                         base_url: Optional[str] = None) -> Dict[str, Any]:
    """R10：建议只从 index.timeline 派生，时间/段 id/阶段与索引严格一致。

    有 Key 时尝试 r8_ai 结构化建议，只按时间窗并入内容；时间边界始终用 timeline 段，
    保证首段 start=0、末段 end=duration、相邻衔接、每步 index_ref 指回段 id。
    """
    index = index if isinstance(index, dict) else {}
    try:
        index = _ensure_r10_index(index)
    except Exception:
        pass
    ai_steps: Optional[List[Dict[str, Any]]] = None
    try:
        from . import r8_ai  # type: ignore
        basic = _basic_assessment(index)
        structured = r8_ai.build_structured_advice(index, diagnosis=diagnosis_record,
                                                   basic=basic, api_key=api_key,
                                                   model=model, base_url=base_url)
        data = structured.get("data") if isinstance(structured, dict) else None
        mode = str(structured.get("mode") or "").lower() if isinstance(structured, dict) else ""
        generated = str(structured.get("generated_by") or "").lower() if isinstance(structured, dict) else ""
        if isinstance(data, dict) and isinstance(data.get("steps"), list) and (
                mode == "deepseek" or "llm" in generated):
            ai_steps = data["steps"]
    except Exception:
        ai_steps = None
    try:
        result = _canonical_advice_steps(index, diagnosis_record, ai_steps=ai_steps)
        result["generated_by"] = "rule+llm" if ai_steps else "rule"
        result["mode"] = "deepseek" if ai_steps else "offline"
        return result
    except Exception:
        pass
    try:
        result = _canonical_advice_steps(index, diagnosis_record)
        result["mode"] = "offline"
        return result
    except Exception:
        result = _rule_segment_advice(index, diagnosis_record)
        result["mode"] = "offline"
        return result


def enrich_diagnosis(record: Dict[str, Any], analysis: Optional[Dict[str, Any]] = None,
                     video: Optional[Dict[str, Any]] = None,
                     build_index_if_missing: bool = False,
                     api_key: Optional[str] = None, model: Optional[str] = None,
                     base_url: Optional[str] = None) -> Dict[str, Any]:
    if not isinstance(record, dict):
        return record
    video_id = record.get("video_id")
    index: Optional[Dict[str, Any]] = None
    try:
        target = video or _resolve_video(video_id=str(video_id))
        index = _read_index(target)
        if index is None and build_index_if_missing:
            built = build_index(video_id=str(video_id), api_key=api_key, model=model, base_url=base_url)
            index = built.get("index")
    except Exception:
        index = None
    try:
        index = _ensure_r10_index(index)
    except Exception:
        index = index
    record["index_summary"] = summarize_index(index)
    record["assessment"] = _basic_assessment(index, analysis, api_key=api_key,
                                             model=model, base_url=base_url)
    record["charts"] = build_charts(analysis, index, record, api_key=api_key,
                                    model=model, base_url=base_url)
    try:
        record.setdefault("confidence", (record.get("score") or {}).get("confidence"))
    except Exception:
        pass
    advice = build_segment_advice(index, record, api_key=api_key, model=model, base_url=base_url)
    segment_advice = advice.get("segment_advice") or []
    if len(segment_advice) < 3:
        try:
            fallback = _canonical_advice_steps(index or {}, record)
            fallback_advice = fallback.get("segment_advice") or []
            if len(fallback_advice) > len(segment_advice):
                segment_advice = fallback_advice
                advice = dict(advice)
                advice["structured_advice"] = fallback.get("structured_advice")
                advice["missing_stage_advice"] = fallback.get("missing_stage_advice")
                advice["advice_summary"] = fallback.get("advice_summary")
                advice["kept_segments"] = fallback.get("kept_segments")
        except Exception:
            pass
    record["segment_advice"] = segment_advice
    if advice.get("structured_advice"):
        record["structured_advice"] = advice["structured_advice"]
    record["advice_summary"] = advice.get("advice_summary") or {}
    record["kept_segments"] = advice.get("kept_segments") or []
    # R10：四阶段/覆盖/缺位 + 关键原因口语化 + 建议全时长对齐
    if isinstance(index, dict) and index.get("stages"):
        record["stages"] = index.get("stages")
        record["coverage"] = index.get("coverage")
        record["missing_stages"] = index.get("missing_stages") or []
        record["stage_analysis"] = index.get("stage_analysis") or {}
        record["missing_stage_advice"] = advice.get("missing_stage_advice") or []
        try:
            reasons = _build_key_reasons(index, segment_advice)
            record["issues"] = reasons
            record["key_reasons"] = reasons
        except Exception:
            traceback.print_exc()
        try:
            steps = (advice.get("structured_advice") or {}).get("steps") or []
            legacy = _legacy_advice_from_steps(steps)
            if legacy:
                record["advice_top3"] = legacy
                record["advice"] = legacy
        except Exception:
            pass
        try:
            summary = str((advice.get("structured_advice") or {}).get("summary") or "").strip()
            if summary:
                record["summary"] = summary
                record["conclusion"] = summary
        except Exception:
            pass
    # 术语：优先 content 术语卡（material_ai），glossary_ids 与 terms[].id 保持一致，避免前端 hover 找不到
    try:
        glossary = get_glossary(index, record)
        terms = [term for term in (glossary.get("terms") or []) if isinstance(term, dict)][:12]
        for term in terms:
            term.pop("avoid_internal", None)
        advice_ids = [str(item) for item in (advice.get("glossary_ids") or []) if item]
        term_ids = [str(term.get("id")) for term in terms if term.get("id")]
        merged: List[str] = []
        for item in term_ids + advice_ids:
            if item and item not in merged:
                merged.append(item)
        record["glossary"] = terms
        record["glossary_ids"] = merged[:16]
    except Exception:
        record["glossary"] = []
        record["glossary_ids"] = advice.get("glossary_ids") or ["timeline"]
    record["index_status"] = "indexed" if index else "missing"
    if index:
        record["index_url"] = f"/api/videos/{video_id}/index"
    try:  # 固定字段：structured_advice/summary/sanitized_fields 始终存在，便于 QA/前端
        structured = record.get("structured_advice") if isinstance(record.get("structured_advice"), dict) else {}
        structured_steps = structured.get("steps") if isinstance(structured.get("steps"), list) else []
        if not structured_steps:
            mapped_steps = []
            for item in (record.get("segment_advice") or []):
                if not isinstance(item, dict):
                    continue
                mapped_steps.append({"order": len(mapped_steps) + 1,
                                     "time_range": (item.get("time_range") or {}).get("label")
                                     if isinstance(item.get("time_range"), dict) else item.get("time_range"),
                                     "start": (item.get("time_range") or {}).get("start")
                                     if isinstance(item.get("time_range"), dict) else None,
                                     "end": (item.get("time_range") or {}).get("end")
                                     if isinstance(item.get("time_range"), dict) else None,
                                     "role": item.get("role"), "quote": item.get("transcript"),
                                     "issue": item.get("issue"), "rewrite": item.get("after"),
                                     "visual": (item.get("visual_fix") or {}).get("action"),
                                     "why": item.get("why"), "priority": item.get("priority")})
            structured = {"summary": structured.get("summary") or "",
                          "steps": mapped_steps,
                          "generated_by": structured.get("generated_by") or advice.get("generated_by")}
            record["structured_advice"] = structured
        if not str(record.get("summary") or "").strip():
            record["summary"] = (str(structured.get("summary") or "").strip()
                                 or str(record.get("conclusion") or "").strip()
                                 or str((record.get("assessment") or {}).get("summary") or "").strip())
        if not str((record.get("structured_advice") or {}).get("summary") or "").strip():
            record["structured_advice"]["summary"] = str(record.get("summary") or "")
        record["sanitized_fields"] = list(record.get("sanitized_fields") or [])
    except Exception:
        pass
    # R8：把结构化建议的真实模式写回 engine/ai_mode/summary（Lead P0：真实 Key 必须显示 deepseek）
    try:
        structured = advice.get("structured_advice") or record.get("structured_advice") or {}
        steps = structured.get("steps") if isinstance(structured, dict) else None
        generated_by = str((structured or {}).get("generated_by") or advice.get("generated_by") or "")
        llm_used = bool(generated_by and "llm" in generated_by)
        engine = record.get("engine") if isinstance(record.get("engine"), dict) else {}
        engine["advice_mode"] = "deepseek" if (llm_used or advice.get("mode") == "deepseek") else "offline"
        engine["advice_generated_by"] = generated_by or ("rule" if steps else "none")
        engine["advice_steps_n"] = len(steps or [])
        engine["advice_llm_attempted"] = bool(advice.get("mode") == "deepseek")
        fallback_reason = (structured or {}).get("fallback_reason") or advice.get("fallback_reason")
        if fallback_reason:
            engine["advice_fallback_reason"] = fallback_reason
        llm_error = (structured or {}).get("llm_error") or advice.get("llm_error")
        if llm_error:
            engine["advice_llm_error"] = str(llm_error)[:300]
        if llm_used or advice.get("mode") == "deepseek":
            engine["ai_mode"] = "deepseek"
            engine["llm_used"] = True
            if model:
                engine["model"] = model
            record["ai_mode"] = "deepseek"
        else:
            engine.setdefault("ai_mode", "offline")
            record.setdefault("ai_mode", "offline")
        record["engine"] = engine
        advice_summary = str((structured or {}).get("summary") or "").strip()
        if llm_used and advice_summary:
            record["summary"] = advice_summary
            conclusion = str(record.get("conclusion") or "")
            if (not conclusion
                    or "前3秒" in conclusion
                    or "内容没有给出" in conclusion
                    or "内容没有体现" in conclusion):
                record["conclusion"] = advice_summary
        record["structured_advice"] = structured
        try:
            steps_for_fields = list((structured or {}).get("steps") or [])
            if not steps_for_fields:
                steps_for_fields = [{"time_range": (item.get("time_range") or {}).get("label"),
                                     "quote": item.get("transcript"), "issue": item.get("issue"),
                                     "rewrite": item.get("after"),
                                     "visual": (item.get("visual_fix") or {}).get("action"),
                                     "why": item.get("why"), "priority": item.get("priority")}
                                    for item in (record.get("segment_advice") or [])
                                    if isinstance(item, dict)]
            record = _replace_template_fields(record, steps_for_fields,
                                              str((structured or {}).get("summary") or ""))
        except Exception:
            pass
        try:
            from . import r8_ai as _r8_ai
            fixed = _r8_ai.sanitize_diagnosis_fields(record, index)
            if isinstance(fixed, dict) and fixed.get("ok") and isinstance(fixed.get("data"), dict):
                cleaned = fixed["data"]
                for field in ("conclusion", "summary", "issues", "advice_top3", "advice"):
                    if field in cleaned:
                        record[field] = cleaned[field]
                replaced = fixed.get("replaced") or []
                record["sanitized_fields"] = list(replaced or [])
        except Exception:
            pass
        try:
            concrete_steps = list((record.get("structured_advice") or {}).get("steps") or [])
            concrete_text = ""
            if concrete_steps:
                first = concrete_steps[0]
                issue = str(first.get("issue") or "").strip()
                rewrite = str(first.get("rewrite") or "").strip()
                concrete_text = (f"{first.get('time_range') or '本片'}：{issue}" if issue else "") \
                    + (f"；建议：{rewrite}" if rewrite else "")
            concrete_text = concrete_text or str(record.get("summary") or "") \
                or "建议按逐段建议优化该段台词与画面。"
            record = _scrub_template_nodes(record, concrete_text)
            record["sanitized_fields"] = list(record.get("sanitized_fields") or [])
        except Exception:
            pass
    except Exception:
        pass
    # 最后一步：r8_ai 最终兜底清洗（覆盖 advice[]/advice_top3/issues/conclusion/summary）
    try:
        from . import r8_ai as _r8_ai
        fixed = _r8_ai.sanitize_diagnosis_fields(record, index)
        if isinstance(fixed, dict) and fixed.get("ok") and isinstance(fixed.get("data"), dict):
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
    except Exception:
        pass
    # v3.5 原始数据校准：只调整展示分/维度分，不改变冻结特征与权重
    try:
        from . import score_calibration
        record = score_calibration.apply(record)
    except Exception:
        traceback.print_exc()
    return record


def discard_index(project_id: Optional[str] = None, path: Optional[str] = None,
                  video_id: Optional[str] = None) -> bool:
    """删除某视频已生成的索引产物（analysis 下 material_index/帧/拆解），并移除注册表项。"""
    removed = False
    try:
        video = _resolve_video(video_id=video_id, project_id=project_id, path=path)
    except Exception:
        return False
    try:
        index_path = _index_path(video)
    except Exception:
        index_path = None
    try:
        if index_path is not None and index_path.is_file():
            index_path.unlink()
            removed = True
    except OSError:
        pass
    try:
        projects = _lazy_projects()
        project_id = str(video.get("project_id") or "")
        _, rel = projects._resolve_in_videos(project_id, str(video.get("path") or ""),
                                             must_exist=False)
        for analysis_dir in (projects._analysis_dir(project_id, rel),
                             (index_path.parent if index_path is not None else None)):
            if analysis_dir is not None and analysis_dir.is_dir():
                shutil.rmtree(str(analysis_dir), ignore_errors=True)
                removed = True
    except Exception:
        pass
    try:
        from . import diagnosis as _diagnosis
        registry = getattr(_diagnosis, "_INDEX", None)
        if isinstance(registry, dict) and isinstance(registry.get("videos"), dict):
            registry["videos"].pop(str(video.get("video_id") or video_id or ""), None)
            _diagnosis._save_index()
    except Exception:
        pass
    return removed


_TEMPLATE_PHRASES = (
    "为什么这条视频能带来直播间流量", "前3秒点名人群与利益", "前3 秒点名人群与利益",
    "中段给证明", "结尾绑定直播间", "绑定直播间", "给证明", "利益机制型",
    "教程演示型", "结论前置", "结合类别建议", "按模板", "教程式", "利益机制型 补证明",
)


def _has_template_text(value: Any) -> bool:
    text = str(value or "")
    return any(phrase in text for phrase in _TEMPLATE_PHRASES)


def _replace_template_fields(record: Dict[str, Any], steps: List[Dict[str, Any]],
                             summary: str = "") -> Dict[str, Any]:
    """诊断顶层 conclusion/issues/advice_top3 若含空泛模板句，替换为逐段时间轴的具体建议。"""
    if not isinstance(record, dict):
        return record
    steps = [step for step in (steps or []) if isinstance(step, dict)]
    concrete_summary = str(summary or "").strip()
    if not concrete_summary and steps:
        first = steps[0]
        concrete_summary = (f"本片在 {first.get('time_range') or '开头'} 的「"
                            f"{(first.get('quote') or '')[:24]}」处存在具体问题："
                            f"{first.get('issue') or '信息点不清'}；建议逐段改写。")
    touched = False
    if _has_template_text(record.get("conclusion")) or _has_template_text(record.get("summary")):
        touched = True
        if concrete_summary:
            record["conclusion"] = concrete_summary
            if _has_template_text(record.get("summary")):
                record["summary"] = concrete_summary
    issues = record.get("issues") if isinstance(record.get("issues"), list) else []
    if any(_has_template_text(item.get("title") if isinstance(item, dict) else item)
           or _has_template_text(item.get("detail") if isinstance(item, dict) else "")
           for item in issues):
        touched = True
        concrete_issues: List[Dict[str, Any]] = []
        spread_issues = _spread_indices(len(steps), 5)
        for position, step_index in enumerate(spread_issues, 1):
            if step_index >= len(steps):
                continue
            step = steps[step_index]
            issue_text = str(step.get("issue") or "").strip()
            rewrite_text = str(step.get("rewrite") or "").strip()
            if not issue_text:
                continue
            concrete_issues.append({
                "id": f"issue_seg_{position:02d}",
                "title": issue_text,
                "detail": (f"{step.get('time_range') or ''} 原台词「"
                           f"{(step.get('quote') or '')[:40]}」；问题：{issue_text}；改写：{rewrite_text}"),
                "priority": step.get("priority") or "P1",
                "time_range": step.get("time_range"),
            })
        if concrete_issues:
            record["issues"] = concrete_issues
    def _build_concrete_advice() -> List[Dict[str, Any]]:
        concrete: List[Dict[str, Any]] = []
        spread = _spread_indices(len(steps), 3)
        for position, step_index in enumerate(spread, 1):
            if step_index >= len(steps):
                continue
            step = steps[step_index]
            concrete.append({
                "id": f"advice_seg_{position:02d}",
                "priority": step.get("priority") or "P1",
                "title": str(step.get("issue") or "逐段优化"),
                "suggestion": str(step.get("rewrite") or ""),
                "detail": str(step.get("visual") or ""),
                "before": str(step.get("quote") or ""),
                "after": str(step.get("rewrite") or ""),
                "desc": str(step.get("issue") or ""),
                "time_range": step.get("time_range"),
                "why": str(step.get("why") or ""),
            })
        return concrete

    # advice 与 advice_top3 分别检查（QA：旧 advice[] 可能仍带模板句）
    for field in ("advice_top3", "advice"):
        items = record.get(field)
        if not isinstance(items, list):
            continue
        has_template = any(
            any(_has_template_text(item.get(key)) for key in
                ("title", "suggestion", "detail", "after", "before", "desc", "why"))
            for item in items if isinstance(item, dict))
        if has_template or not items:
            concrete_advice = _build_concrete_advice()
            if concrete_advice:
                record[field] = concrete_advice
                touched = True
    if touched:
        record["advice_source"] = "structured_segment_advice"
    return record


def _scrub_template_nodes(value: Any, fallback_text: str) -> Any:
    """递归清洗记录内所有字符串：命中模板/空泛句 → 替换为具体步骤文案。"""
    if isinstance(value, dict):
        return {key: _scrub_template_nodes(item, fallback_text) for key, item in value.items()}
    if isinstance(value, list):
        return [_scrub_template_nodes(item, fallback_text) for item in value]
    if isinstance(value, str) and _has_template_text(value):
        # 保留数值/期间等最少上下文，直接换成具体改写
        return fallback_text
    return value


def _material_file_list(video: Dict[str, Any], abs_path: Optional[Path]) -> List[Dict[str, Any]]:
    """拆解页「文件」清单：原始视频/文案/关键帧/索引文件（相对安全路径 + 可访问 URL）。"""
    files: List[Dict[str, Any]] = []
    if abs_path is None:
        return files
    if _is_sample(video):
        uid = _video_key(video)
        fid = _sample_fid(video) or ""
        base_url = f"/api/media/{fid}.mp4"
        files.append({"name": Path(abs_path).name, "kind": "video",
                      "size": abs_path.stat().st_size if abs_path.is_file() else None,
                      "path": f"{fid}.mp4", "url": base_url})
        return files
    project_id = str(video.get("project_id") or "")
    projects = _lazy_projects()
    videos_root = projects._project_videos_dir(project_id)
    directory = abs_path.parent
    try:
        relatives = sorted(directory.rglob("*"))
    except OSError:
        relatives = []
    for item in relatives:
        if not item.is_file():
            continue
        try:
            rel_from_videos = item.relative_to(videos_root).as_posix()
        except ValueError:
            continue
        suffix = item.suffix.lower()
        kind = ("video" if suffix in (".mp4", ".mov", ".m4v", ".webm", ".avi")
                else ("text" if suffix in (".txt", ".srt", ".vtt", ".md")
                      else ("image" if suffix in (".jpg", ".jpeg", ".png", ".webp") else "json")))
        files.append({"name": item.name, "kind": kind, "size": item.stat().st_size,
                      "path": rel_from_videos,
                      "url": (f"/api/projects/{quote(project_id, safe='')}/asset?path="
                              + quote("videos/" + rel_from_videos, safe=""))})
    # 索引文件
    try:
        _, rel = projects._resolve_in_videos(project_id, str(video.get("path") or ""), must_exist=False)
        adir = projects._analysis_dir(project_id, rel)
        for name in ("material_index.v1.json", "decomposition.json"):
            candidate = adir / name
            if candidate.is_file():
                files.append({"name": name, "kind": "index", "size": candidate.stat().st_size,
                              "path": f"analysis/{projects.analysis_key(rel)}/{name}",
                              "url": (f"/api/projects/{quote(project_id, safe='')}/asset?path="
                                      + quote(f"analysis/{projects.analysis_key(rel)}/{name}", safe=""))})
    except Exception:
        pass
    return files


def _h_video_material(req: Any) -> Dict[str, Any]:
    """拆解详情页数据：视频信息 + 索引 timeline/关键帧/文本/文件清单（供 #/video?video=）。"""
    video_id = str((req.params or {}).get("video_id") or "")
    video = _resolve_video(video_id=video_id)
    force_build = str((req.query.get("rebuild") or [""])[0]).lower() in ("1", "true")
    index = _read_index(video)
    if index is None or force_build:
        built = build_index(video_id=video_id, force=force_build)
        index = built.get("index")
    abs_path = _abs_video_path(video)
    timeline = index.get("timeline") if isinstance(index, dict) else []
    keyframes: List[Dict[str, Any]] = []
    for item in timeline or []:
        if not isinstance(item, dict):
            continue
        for frame in ((item.get("visual") or {}).get("keyframes") or []):
            if isinstance(frame, dict) and frame.get("url"):
                keyframes.append({"t": frame.get("t"), "url": frame.get("url"),
                                  "segment_id": item.get("id"), "role": item.get("role"),
                                  "role_label": item.get("role_label")})
    segments = []
    texts: List[str] = []
    for item in timeline or []:
        if not isinstance(item, dict):
            continue
        text = str(((item.get("transcript") or {}).get("text") or ""))
        if text:
            texts.append(text)
        segments.append({"start": item.get("start"), "end": item.get("end"),
                         "text": text, "role": item.get("role"),
                         "role_label": item.get("role_label"),
                         "visual_summary": _clean_text((item.get("visual") or {}).get("summary"))})
    summary = summarize_index(index)
    source = (index.get("source") or {}) if isinstance(index, dict) else {}
    transcript_meta = source.get("transcript") if isinstance(source.get("transcript"), dict) else {}
    project_id = str(video.get("project_id") or "")
    name = str(video.get("path") or "").split("/")[-1] or str(video.get("video_id") or "")
    video_payload = {
        "video_id": _video_key(video),
        "project_id": project_id,
        "name": name,
        "path": video.get("path"),
        "duration_s": summary.get("duration_s"),
        "index_status": "indexed" if index else "uploaded",
        "index_summary": summary,
        "poster_url": None,
        "video_url": None,
        "material_index_url": f"/api/videos/{_video_key(video)}/index",
    }
    try:
        video_payload["poster_url"] = _ensure_poster(video, abs_path, generate=True)
    except Exception:
        video_payload["poster_url"] = None
    if _is_sample(video):
        video_payload["video_url"] = f"/api/media/{_sample_fid(video)}.mp4"
    else:
        video_payload["video_url"] = (f"/api/projects/{quote(project_id, safe='')}/asset?path="
                                      + quote("videos/" + str(video.get("path") or ""), safe=""))
    return _ok({
        "video": video_payload,
        "index_summary": summary,
        "index_status": "indexed" if index else "uploaded",
        "timeline": timeline,
        "keyframes": keyframes,
        "keyframes_n": len(keyframes),
        "transcript": {"source": transcript_meta.get("source") or "unavailable",
                       "model": transcript_meta.get("model"),
                       "text": "\n".join(texts),
                       "segments": segments},
        "files": _material_file_list(video, abs_path),
        "material_index_url": f"/api/videos/{_video_key(video)}/index",
        "index": index,
    })


def _h_video_delete(req: Any) -> Dict[str, Any]:
    """删除视频：文件 + analysis/index + 诊断记录 + 列表状态；幂等，未知 id 返回 removed:false。"""
    video_id = str((req.params or {}).get("video_id") or "")
    if not ID_RE.match(str(video_id or "")):
        _err("INVALID_VIDEO_ID", "video_id 非法", http_status=400)
    if str(video_id).startswith("sample-"):
        _err("NOT_DELETABLE", "内置示例视频不可删除（随产品提供）",
             ["示例已随包，删除操作仅对「我的视频」中上传的视频生效"], http_status=400)
    try:
        video = _resolve_video(video_id=str(video_id))
    except Exception:
        return _ok({"removed": False, "already_deleted": True, "video_id": video_id,
                    "message": "视频不存在或已删除"})
    project_id = str(video.get("project_id") or "")
    rel_path = str(video.get("path") or "")
    projects = _lazy_projects()
    try:  # 先取消后台索引，避免删除后索引/状态写回导致列表“复活”
        projects.cancel_index(project_id, [rel_path, Path(rel_path).name])
    except Exception:
        pass
    try:
        abs_path = _abs_video_path(video)
    except Exception:
        abs_path = None
    # 预先记录存在性（用于准确报告与幂等判断）
    file_exists = bool(abs_path is not None and abs_path.is_file())
    analysis_dir: Optional[Path] = None
    try:
        _, rel_norm = projects._resolve_in_videos(project_id, rel_path, must_exist=False)
        analysis_dir = projects._analysis_dir(project_id, rel_norm)
    except Exception:
        analysis_dir = None
    analysis_exists = bool(analysis_dir is not None and analysis_dir.is_dir())
    index_path = _index_path(video)
    index_exists = bool(index_path is not None and index_path.is_file())
    diag_dir = paths.userdata_diagnoses_dir() / str(video_id)
    diag_exists = diag_dir.is_dir()
    if not (file_exists or analysis_exists or index_exists or diag_exists):
        _unregister_video(video_id)
        return _ok({"removed": False, "already_deleted": True, "video_id": video_id,
                    "project_id": project_id, "path": rel_path,
                    "message": "视频与索引/诊断记录已不存在"})
    removed: Dict[str, Any] = {"file": False, "analysis": False, "index": False,
                               "diagnoses": 0, "state": False}
    # 1) 视频文件 + state + analysis（复用 projects.delete_nodes）
    try:
        projects.delete_nodes(project_id, [rel_path])
        removed["state"] = True
    except Exception:
        pass
    if abs_path is not None and abs_path.is_file():
        try:
            abs_path.unlink()
        except OSError:
            pass
    removed["file"] = file_exists and not bool(abs_path is not None and abs_path.is_file())
    # 2) analysis 目录（含索引/拆解/报告）
    if analysis_dir is not None and analysis_dir.is_dir():
        try:
            shutil.rmtree(str(analysis_dir), ignore_errors=True)
        except OSError:
            pass
    removed["analysis"] = analysis_exists and not (
        analysis_dir is not None and analysis_dir.is_dir())
    # 3) 索引文件（若 analysis 已被删则视为已刪）
    if index_path is not None and index_path.is_file():
        try:
            index_path.unlink()
        except OSError:
            pass
    removed["index"] = index_exists and not (index_path is not None and index_path.is_file())
    # 4) 诊断历史
    try:
        if diag_dir.is_dir():
            removed["diagnoses"] = len([item for item in diag_dir.glob("*.json")])
            shutil.rmtree(str(diag_dir), ignore_errors=True)
    except OSError:
        pass
    # 5) 索引/ASR/帧/海报缓存 + video_id 注册表
    for cache_path in (paths.userdata_diagnoses_dir() / "_indexes" / f"{video_id}.json",
                       paths.userdata_diagnoses_dir() / "_index_decomp" / f"{video_id}.json",
                       paths.userdata_diagnoses_dir() / "_asr" / f"{video_id}.json",
                       paths.userdata_diagnoses_dir() / "_posters" / f"{video_id}.jpg"):
        try:
            if cache_path.is_file():
                cache_path.unlink()
        except OSError:
            pass
    for cache_dir in (paths.userdata_diagnoses_dir() / "_index_frames" / str(video_id),):
        try:
            if cache_dir.is_dir():
                shutil.rmtree(str(cache_dir), ignore_errors=True)
        except OSError:
            pass
    _unregister_video(video_id)
    return _ok({"removed": True, "video_id": video_id, "project_id": project_id,
                "path": rel_path, "details": removed,
                "message": "视频与索引/诊断记录已删除"})


def _unregister_video(video_id: str) -> None:
    """从（material_index/diagnosis 共享的）video_id 注册表移除，避免删除后仍能解析旧 id。"""
    try:
        from . import diagnosis as _diagnosis  # type: ignore
        registry = getattr(_diagnosis, "_INDEX", None)
        if isinstance(registry, dict) and isinstance(registry.get("videos"), dict):
            if registry["videos"].pop(str(video_id), None) is not None:
                _diagnosis._save_index()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------
def _provider_flag(req: Any) -> bool:
    try:
        if str((req.query.get("provider") or [""])[0]) in ("1", "true"):
            return True
        headers = getattr(req, "headers", None) or {}
        return str(headers.get("X-Provider") or "") in ("1", "true")
    except Exception:
        return False


def _h_index_create(req: Any) -> Dict[str, Any]:
    video_id = str((req.params or {}).get("video_id") or "")
    body = req.json() if req.method == "POST" else {}
    api_key = getattr(req, "headers", {}).get("X-DeepSeek-Key") or body.get("api_key")
    result = build_index(video_id=video_id, force=bool(body.get("force")),
                         asr=body.get("asr", "auto"),
                         use_llm=bool(body.get("use_llm")),
                         api_key=api_key, model=body.get("model"),
                         base_url=body.get("base_url"),
                         mode="provider" if _provider_flag(req) else "customer")
    payload = {
        "status": "indexed",
        "indexed": True,
        "cached": result.get("cached"),
        "video_id": video_id,
        "index": result.get("index"),
        "index_summary": result.get("index_summary"),
        "index_status": "indexed",
        "elapsed_ms": result.get("elapsed_ms"),
    }
    return _ok(payload)


def _h_index_get(req: Any) -> Dict[str, Any]:
    video_id = str((req.params or {}).get("video_id") or "")
    return _ok(get_index(video_id=video_id))


def _h_index_frames(req: Any) -> Any:
    video_id = str((req.params or {}).get("video_id") or "")
    name = str((req.params or {}).get("name") or "")
    if not FRAME_NAME_RE.match(name):
        _err("INVALID_FRAME", "关键帧名称非法", http_status=400)
    video = _resolve_video(video_id=video_id)
    candidates: List[Path] = []
    fid = _sample_fid(video) if _is_sample(video) else None
    if fid:
        candidates.extend([paths.DATA_DIR / "media" / "index_frames" / fid / name,
                           paths.PRODUCT_ROOT / "data" / "media" / "index_frames" / fid / name,
                           paths.userdata_diagnoses_dir() / "_index_frames" / video_id / name])
    else:
        candidates.extend([paths.userdata_diagnoses_dir() / "_index_frames" / video_id / name])
        projects = _lazy_projects()
        try:
            _, rel = projects._resolve_in_videos(str(video.get("project_id") or ""),
                                                 str(video.get("path") or ""), must_exist=False)
            candidates.append(projects._analysis_dir(str(video.get("project_id") or ""), rel) / "frames" / name)
        except Exception:
            pass
    for candidate in candidates:
        if candidate.is_file():
            handler = getattr(req, "handler", None)
            sender = getattr(handler, "_send_file", None) if handler is not None else None
            if callable(sender):
                try:
                    return sender(candidate)
                except (BrokenPipeError, ConnectionResetError):
                    return None
                except Exception:
                    pass
            return _ok(None)
    _err("FRAME_NOT_FOUND", f"关键帧不存在：{name}",
         ["POST /api/videos/{video_id}/index 重新生成索引"], http_status=404)


def _h_project_indexes(req: Any) -> Dict[str, Any]:
    pid = (req.params or {}).get("project_id") or ""
    return _ok(list_project_indexes(pid))


def _h_overview(req: Any) -> Dict[str, Any]:
    query = req.query or {}
    status = (query.get("status") or [None])[0]
    sort = (query.get("sort") or [None])[0]
    return _ok(diagnosis_overview(status=status, sort=sort))


def _h_advice(req: Any) -> Dict[str, Any]:
    video_id = str((req.params or {}).get("video_id") or "")
    body = req.json() if req.method == "POST" else {}
    video = _resolve_video(video_id=video_id)
    index = _read_index(video)
    if index is None:
        built = build_index(video_id=video_id)
        index = built.get("index")
    diagnosis_record = None
    if body.get("diagnosis_id"):
        diagnosis = _lazy_diagnosis()
        try:
            diagnosis_record = diagnosis.get_diagnosis(str(body.get("diagnosis_id")))
        except Exception:
            diagnosis_record = None
    headers = getattr(req, "headers", None) or {}
    api_key = headers.get("X-DeepSeek-Key") or body.get("api_key")
    model = headers.get("X-DeepSeek-Model") or body.get("model")
    result = build_segment_advice(index, diagnosis_record, api_key=api_key,
                                  model=model, base_url=body.get("base_url"))
    return _ok(_clean_obj({"segment_advice": result.get("segment_advice") or [],
                "structured_advice": result.get("structured_advice"),
                "advice_summary": result.get("advice_summary") or {},
                "kept_segments": result.get("kept_segments") or [],
                "missing_stage_advice": result.get("missing_stage_advice") or [],
                "glossary_ids": result.get("glossary_ids") or [],
                "generated_by": result.get("generated_by"),
                "assessment": _basic_assessment(index, api_key=api_key, model=model),
                "index_summary": summarize_index(index),
                "terms": get_glossary(index, diagnosis_record).get("terms")}))


def _h_glossary(req: Any) -> Dict[str, Any]:
    query = req.query or {}
    video_id = (query.get("video_id") or [None])[0]
    index = None
    diagnosis_record = None
    if video_id:
        try:
            index = get_index(video_id=str(video_id)).get("index")
        except Exception:
            index = None
    diagnosis_id = (query.get("diagnosis_id") or [None])[0]
    if diagnosis_id:
        try:
            diagnosis_record = _lazy_diagnosis().get_diagnosis(str(diagnosis_id))
        except Exception:
            diagnosis_record = None
    elif video_id:
        try:
            diagnosis_record = _lazy_diagnosis().get_latest_diagnosis(str(video_id)).get("latest")
        except Exception:
            diagnosis_record = None
    return _ok(get_glossary(index, diagnosis_record))


def register_routes(router: Any) -> None:
    if router is None or not hasattr(router, "add"):
        _err("BAD_ROUTER", "register_routes 需要带 add(method, path, handler) 的 router", http_status=500)
    routes = [
        ("POST", "/api/videos/{video_id}/index", _h_index_create),
        ("GET", "/api/videos/{video_id}/index", _h_index_get),
        ("GET", "/api/videos/{video_id}/material", _h_video_material),
        ("DELETE", "/api/videos/{video_id}", _h_video_delete),
        ("GET", "/api/videos/{video_id}/index/frames/{name}", _h_index_frames),
        ("GET", "/api/projects/{project_id}/indexes", _h_project_indexes),
        ("GET", "/api/diagnosis/overview", _h_overview),
        ("POST", "/api/videos/{video_id}/advice", _h_advice),
        ("GET", "/api/glossary", _h_glossary),
    ]
    for method, pattern, handler in routes:
        router.add(method, pattern, handler)


def capabilities() -> Dict[str, Any]:
    asr = asr_available()
    return {
        "material_index": True,
        "index_auto": bool(paths.cfg("index.auto", True)),
        "diagnosis_overview": True,
        "index_advice": True,
        "video_material": True,
        "video_delete": True,
        "dimension_fallback": True,
        "basic_assessment": True,
        "asr": {"available": bool(asr.get("available")),
                "whisper": bool(asr.get("whisper")),
                "models": asr.get("models") or [],
                "enabled": _asr_config()["enabled"]},
    }


def available() -> bool:
    return True
