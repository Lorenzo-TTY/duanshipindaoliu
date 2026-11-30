# -*- coding: utf-8 -*-
"""内置 skill 桥：以 subprocess 调用 `app/skill/scripts/` 内的冻结脚本。

对外接口（server.py / 产品 AI 工具层共用）：
    analyze(request)          -> {"ok": True, "data": {...}}   文案+画面特征 → v1 评分 + v2 DEI + 分类 + 建议 + 报告
    decompose(path, ...)      -> {"ok": True, "data": {...}}   mp4 → 镜头/阶段/关键帧/自动画面指标/填表建议
    classify(request)         -> {"ok": True, "data": {...}}   特征 → K1-K6 × A/B/C
    indicators(request)       -> {"ok": True, "data": {...}}   I1-I9 实测 → v2 DEI
    tool_dispatch(name,args)  -> dict                          产品 AI 工具统一入口（6 个内置工具）

硬约束：
- 只在 `app/skill/` 内找脚本，不依赖任何外部 skill 目录；
- 每次调用独立临时目录（系统 temp），带超时、UTF-8、禁止写 __pycache__；
- 全部错误转成 {code, message, next_steps}（SkillBridgeError），不裸抛 traceback 给前端。
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import data_store, paths

CST = timezone(timedelta(hours=8))
DEFAULT_SKILL_TIMEOUT = 120
DEFAULT_DECOMPOSE_TIMEOUT = 300
MAX_TRANSCRIPT_CHARS = 20000
MAX_VISUAL_FEATURES = 120

INDICATOR_IDS = ["I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8", "I9"]

# 原始指标（抖音后台/场次数据）→ skill input 字段位置（score_v2_engine 按 source 读取）
RAW_METRIC_SOURCES = {
    "video_share": ("metrics", "video_share"),
    "platform_penetration": ("live_context", "platform_penetration"),
    "entry_rate": ("metrics", "entry_rate"),
    "attributed_views": ("metrics", "attributed_views"),
    "engagement_index": ("metrics", "engagement_index"),
    "conversion_rate": ("metrics", "conversion_rate"),
    "sales_lift": ("metrics", "sales_lift"),
    "video_exposure": ("live_context", "video_exposure"),
    "paid_ratio": ("live_context", "paid_ratio"),
    "live_viewers": ("live_context", "live_viewers"),
}

# 画面语义特征 id 白名单（来自 skill feature_registry；仅接受这些 key，避免脏数据进 schema）
VISUAL_FEATURE_IDS = {
    "first3s_visual", "first3s_face", "first3s_product", "face_presence", "face_frame_ratio",
    "person_demo", "product_visibility", "demo_type", "demo_presence", "before_after", "scene",
    "subtitle_presence", "subtitle_density", "price_offer_sticker", "title_card",
    "countdown_or_urgency", "live_guide_visual", "brand_logo_visual", "cut_rate", "visual_pace",
    "brightness", "colorfulness", "sharpness", "closeup_ratio", "visual_quality_score",
    "v_text_consistency", "proof_moment_visual", "live_room_visual_cue", "visual_cta_strength",
}

_RANGE_RE = re.compile(
    r"^\[?\s*(\d{1,2}):(\d{2}(?:\.\d+)?)\s*(?:-->|->|→|—>|～|~|至|-)\s*"
    r"(\d{1,2}):(\d{2}(?:\.\d+)?)\s*\]?\s*(.*)$"
)
_SINGLE_TIME_RE = re.compile(r"^\[?\s*(\d{1,2}):(\d{2}(?:\.\d+)?)\s*\]?\s+(.+)$")
_TAG_RE = re.compile(r"<[^>]+>")


class SkillBridgeError(Exception):
    """可转 next_steps 的 skill 调用错误。"""

    def __init__(self, code: str, message: str, next_steps: Optional[List[str]] = None,
                 http_status: int = 400, details: Optional[Dict[str, Any]] = None):
        self.code = code
        self.message = message
        self.next_steps = next_steps or []
        self.http_status = http_status
        self.details = details or {}
        super().__init__(message)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": False,
            "code": self.code,
            "message": self.message,
            "next_steps": self.next_steps,
            "details": self.details,
        }


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _now_iso() -> str:
    return datetime.now(CST).isoformat(timespec="seconds")


def _read_json(path: Optional[Path], default: Any = None) -> Any:
    if path is None or not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def _write_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def _last_json(text: str) -> Optional[Dict[str, Any]]:
    """从 stdout/stderr 中提取最后一个 JSON 对象（脚本 --quiet 时 stdout 就是 JSON）。"""
    text = (text or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    best: Optional[Dict[str, Any]] = None
    for match in reversed(list(re.finditer(r"\{", text))):
        try:
            obj, _ = decoder.raw_decode(text[match.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            best = obj
            break
    return best


def _run_script(script_name: str, args: List[str], timeout: float,
                cwd: Optional[Path] = None) -> Dict[str, Any]:
    """运行内置 skill 脚本，返回 {"returncode","stdout","stderr"}。"""
    script = paths.SKILL_SCRIPTS_DIR / script_name
    if not script.is_file():
        raise SkillBridgeError("SKILL_NOT_FOUND", f"内置 skill 缺少脚本：app/skill/scripts/{script_name}",
                               next_steps=["确认 app/skill/ 完整（可运行 build_vendor.py 重新内置）"], http_status=500)
    skill_py = paths.resolve_skill_python()
    cmd = list(skill_py.get("prefix") or [os.sys.executable]) + [str(script)] + [str(a) for a in args]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else str(paths.RUNTIME_DIR),
            env=paths.subprocess_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=max(5, float(timeout)),
        )
    except subprocess.TimeoutExpired:
        raise SkillBridgeError(
            "SKILL_TIMEOUT",
            f"内置 skill 执行超时（>{int(timeout)}s）：{script_name}",
            next_steps=["缩短输入内容后重试", "视频拆解可降低分辨率/时长", "检查机器是否被其他任务占满"],
            http_status=504,
        )
    except OSError as exc:
        raise SkillBridgeError("SKILL_PYTHON_ERROR", f"无法启动 skill 解释器：{exc}",
                               next_steps=["确认 Python 3.10+ 可用（start.bat 会自动探测）"], http_status=500)
    return {
        "returncode": proc.returncode,
        "stdout": (proc.stdout or b"").decode("utf-8", errors="replace"),
        "stderr": (proc.stderr or b"").decode("utf-8", errors="replace"),
    }


def _raise_from_failure(result: Dict[str, Any], script_name: str) -> None:
    code = "SKILL_ERROR"
    message = f"内置 skill 执行失败（{script_name}）"
    next_steps = ["检查输入是否符合契约（POST /api/analyze 的 transcript/visual）"]
    details: Dict[str, Any] = {}
    payload = _last_json(result.get("stderr", "")) or _last_json(result.get("stdout", ""))
    if isinstance(payload, dict):
        err = payload.get("error") if isinstance(payload.get("error"), dict) else payload
        code = str(err.get("code") or code)
        message = str(err.get("message") or message)
        hint = err.get("hint")
        steps = err.get("next_steps") or []
        if hint:
            next_steps = [str(hint)] + [str(s) for s in steps]
        elif steps:
            next_steps = [str(s) for s in steps]
        if err.get("details"):
            details = err["details"]
    status = 422 if result.get("returncode") == 2 else 500
    if code in ("INPUT_REFUSED", "MISSING_BOTH_MODALITIES", "MISSING_DURATION"):
        status = 422
    raise SkillBridgeError(code, message, next_steps=next_steps, http_status=status, details=details)


# ---------------------------------------------------------------------------
# 输入归一
# ---------------------------------------------------------------------------
def _plain_value(value: Any) -> Any:
    if isinstance(value, dict):
        if "score" in value and value.get("score") is not None:
            return value.get("score")
        return value.get("value")
    return value


def _coerce_number(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return value
        try:
            number = float(text)
        except ValueError:
            return value
        return int(number) if number.is_integer() and "." not in text else number
    return value


def _mmss(value: str) -> float:
    minutes, seconds = value.split(":", 1)
    return int(minutes) * 60 + float(seconds)


def _round(value: Any, digits: int = 2) -> Optional[float]:
    """安全 round：None/非数值返回 None。"""
    number = _coerce_number(value)
    if not isinstance(number, (int, float)) or isinstance(number, bool):
        return None
    return round(float(number), digits)


def parse_transcript(text: Optional[str], duration_s: Optional[float] = None) -> Dict[str, Any]:
    """解析用户粘贴的时间轴文案（兼容 `[mm:ss]` / `[mm:ss --> mm:ss]` / 纯文本）。

    返回 {"segments": [...], "duration_s": float, "has_timestamps": bool, "estimated": bool}
    """
    raw = str(text or "").strip()
    if not raw:
        return {"segments": [], "duration_s": duration_s, "has_timestamps": False, "estimated": False}
    raw = _TAG_RE.sub(" ", raw)
    if len(raw) > MAX_TRANSCRIPT_CHARS:
        raise SkillBridgeError("TRANSCRIPT_TOO_LONG", f"口播文案过长（>{MAX_TRANSCRIPT_CHARS} 字），请截断后重试",
                               next_steps=[f"控制在 {MAX_TRANSCRIPT_CHARS} 字以内", "或分多条视频分别分析"],
                               http_status=413)
    lines = [line.strip() for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    segments: List[Dict[str, Any]] = []
    pending: Optional[Tuple[float, float]] = None
    plain_buffer: List[str] = []
    for line in lines:
        if not line:
            continue
        match = _RANGE_RE.match(line)
        if match:
            start = _mmss(f"{match.group(1)}:{match.group(2)}")
            end = _mmss(f"{match.group(3)}:{match.group(4)}")
            tail = (match.group(5) or "").strip()
            pending = (start, end)
            if tail:
                segments.append({"start": round(start, 3), "end": round(end, 3), "text": tail})
                pending = None
            continue
        match = _SINGLE_TIME_RE.match(line)
        if match:
            start = _mmss(f"{match.group(1)}:{match.group(2)}")
            segments.append({"start": round(start, 3), "end": None, "text": match.group(3).strip()})
            pending = None
            continue
        if pending is not None:
            segments.append({"start": round(pending[0], 3), "end": round(pending[1], 3), "text": line})
            pending = None
            continue
        # 无时间戳的行：去掉行首 `[00:12]` 之类残留
        cleaned = re.sub(r"^\[[^\]]*\]\s*", "", line).strip()
        if cleaned:
            plain_buffer.append(cleaned)
    if pending is not None:
        # 时间范围后面没有文本 → 忽略
        pending = None
    if not segments:
        text_join = "".join(plain_buffer) or raw
        estimated_duration = duration_s
        if not estimated_duration:
            estimated_duration = round(max(8.0, len(text_join) / 5.4), 1)
        segments = [{"start": 0.0, "end": float(estimated_duration), "text": text_join}]
        return {"segments": segments, "duration_s": float(estimated_duration),
                "has_timestamps": False, "estimated": True}
    # 补全缺失 end / start，并去重排序
    for index, segment in enumerate(segments):
        start = segment.get("start")
        end = segment.get("end")
        if start is None:
            start = 0.0 if index == 0 else float(segments[index - 1].get("end") or 0.0)
        if end is None:
            nxt = segments[index + 1].get("start") if index + 1 < len(segments) else None
            end = float(nxt) if nxt is not None else max(start + 1.0, float(duration_s or start + 3.0))
        if end <= start:
            end = start + 0.5
        segment["start"] = round(float(start), 3)
        segment["end"] = round(float(end), 3)
    segments.sort(key=lambda s: s["start"])
    total = max(float(segments[-1]["end"]), float(duration_s or 0.0))
    return {"segments": segments, "duration_s": round(total, 2), "has_timestamps": True, "estimated": False}


def _normalize_visual(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    out: Dict[str, Any] = {}
    for key, item in value.items():
        key = str(key).strip()
        if key not in VISUAL_FEATURE_IDS:
            continue
        plain = _plain_value(item)
        if plain is None or plain == "":
            continue
        out[key] = _coerce_number(plain)
        if len(out) >= MAX_VISUAL_FEATURES:
            break
    return out


def _normalize_indicator_input(request: Dict[str, Any]) -> Tuple[Dict[str, float], Dict[str, Dict[str, Any]]]:
    """把请求里的指标拆成 (百分位子分 indicator_scores, 原始指标 groups)。

    严格校验：I1-I9 子分必须是 0-100 的数值；原始指标必须是非负数值；非法值抛 INVALID_ARGUMENT。
    """
    scores: Dict[str, float] = {}
    raw_groups: Dict[str, Dict[str, Any]] = {"metrics": {}, "live_context": {}}
    invalid: List[Dict[str, Any]] = []
    raw = request.get("indicators")
    items: List[Tuple[str, Any]] = []
    if isinstance(raw, dict):
        items = list(raw.items())
    elif isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                invalid.append({"field": "indicators", "reason": "list 元素必须是对象"})
                continue
            key = entry.get("id") or entry.get("code") or entry.get("name")
            if key:
                items.append((str(key), entry))
            else:
                invalid.append({"field": "indicators", "reason": "缺少 id/code/name"})
    elif raw is not None and not isinstance(raw, (dict, list)):
        invalid.append({"field": "indicators", "reason": "indicators 必须是对象或数组"})
    for key, value in items:
        key = str(key).strip()
        plain = _plain_value(value)
        if key.upper() in INDICATOR_IDS:
            number = _coerce_number(plain)
            if not isinstance(number, (int, float)) or isinstance(number, bool):
                invalid.append({"field": key, "value": plain, "reason": "I1-I9 子分必须是数值（0-100）"})
                continue
            if number < 0 or number > 100:
                invalid.append({"field": key, "value": number, "reason": "I1-I9 子分范围必须为 0-100"})
                continue
            scores[key.upper()] = float(number)
            continue
        source = RAW_METRIC_SOURCES.get(key)
        if source:
            number = _coerce_number(plain)
            if not isinstance(number, (int, float)) or isinstance(number, bool):
                invalid.append({"field": key, "value": plain, "reason": "原始指标必须是数值"})
                continue
            if number < 0 or not math.isfinite(float(number)):
                invalid.append({"field": key, "value": number, "reason": "原始指标必须是非负有限数值"})
                continue
            raw_groups[source[0]][source[1]] = float(number)
            continue
        if key:
            invalid.append({"field": key, "reason": f"未知指标名（支持 I1-I9 或 {sorted(RAW_METRIC_SOURCES)}）"})
    # 显式 metrics / live_context / client
    for group in ("metrics", "live_context"):
        extra = request.get(group)
        if isinstance(extra, dict):
            for key, value in extra.items():
                plain = _plain_value(value)
                number = _coerce_number(plain)
                if not isinstance(number, (int, float)) or isinstance(number, bool) or number < 0 or not math.isfinite(float(number)):
                    invalid.append({"field": f"{group}.{key}", "value": plain, "reason": "必须是非负有限数值"})
                    continue
                raw_groups[group][str(key)] = float(number)
    if invalid:
        raise SkillBridgeError(
            "INVALID_ARGUMENT",
            f"指标参数不合法（{len(invalid)} 处）",
            next_steps=["I1-I9 用 0-100 的百分位子分（如 {\"I1\": 67.6}）",
                        "或提供原始指标（video_share/platform_penetration/entry_rate/attributed_views/..."
                        "engagement_index/conversion_rate/sales_lift/video_exposure/paid_ratio，单位同平台后台）",
                        "数值必须是非负有限数；不接受字符串或布尔值"],
            http_status=422,
            details={"invalid": invalid[:20]},
        )
    return scores, raw_groups


def _apply_indicators(payload: Dict[str, Any], request: Dict[str, Any]) -> None:
    scores, raw_groups = _normalize_indicator_input(request)
    if scores:
        payload["indicator_scores"] = {k: round(float(v), 4) for k, v in scores.items()}
    if raw_groups.get("metrics"):
        payload.setdefault("metrics", {}).update(raw_groups["metrics"])
    if raw_groups.get("live_context"):
        payload.setdefault("live_context", {}).update(raw_groups["live_context"])
    client = request.get("client")
    if isinstance(client, dict):
        payload.setdefault("client", {})
        if isinstance(payload["client"], dict):
            payload["client"].update(client)


def _find_example_input(fid: str) -> Optional[Path]:
    fid = str(fid or "").strip()
    if not fid or not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", fid):
        return None
    path = paths.SKILL_EXAMPLES_DIR / f"example_input_{fid}.json"
    return path if path.is_file() else None


def _build_analyze_payload(request: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    request = request if isinstance(request, dict) else {}
    sample_id = str(request.get("sample_id") or request.get("fid") or "").strip()
    base: Dict[str, Any] = {}
    if sample_id:
        example = _find_example_input(sample_id)
        if example is None:
            raise SkillBridgeError("SAMPLE_NOT_FOUND", f"内置样例不存在：{sample_id}",
                                   next_steps=["GET /api/samples 查看可用样例", "或直接提供 transcript/visual 自定义分析"],
                                   http_status=404)
        base = _read_json(example, {}) or {}
        base = json.loads(json.dumps(base))  # 深拷贝，避免污染内置数据
    # 1) 文案
    transcript_text = request.get("transcript")
    segments_in = request.get("segments")
    duration_in = request.get("duration_s") or request.get("duration")
    parsed: Optional[Dict[str, Any]] = None
    if isinstance(segments_in, list) and segments_in:
        cleaned = []
        for item in segments_in[:400]:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            cleaned.append({
                "start": _coerce_number(item.get("start")),
                "end": _coerce_number(item.get("end")),
                "text": text[:2000],
            })
        if cleaned:
            total = max([float(s.get("end") or 0) for s in cleaned] + [float(duration_in or 0), 1.0])
            parsed = {"segments": cleaned, "duration_s": total, "has_timestamps": True, "estimated": False}
    if parsed is None and transcript_text:
        parsed = parse_transcript(str(transcript_text), float(duration_in) if duration_in else None)
    visual = _normalize_visual(request.get("visual") or request.get("visual_features"))
    coded_features = request.get("coded_features")
    if parsed and parsed.get("segments"):
        if base:
            base.setdefault("transcript", {})
            base["transcript"]["segments"] = parsed["segments"]
            base["transcript"]["has_timestamps"] = bool(parsed.get("has_timestamps"))
            base["transcript"]["source"] = "product_input"
            if not parsed.get("has_timestamps"):
                base["transcript"]["estimated"] = True
            base["duration_s"] = parsed["duration_s"]
        else:
            base["transcript"] = {
                "language": "zh",
                "quality": int(request.get("transcript_quality") or (3 if parsed.get("has_timestamps") else 2)),
                "source": "product_input",
                "has_timestamps": bool(parsed.get("has_timestamps")),
                "segments": parsed["segments"],
            }
            base["duration_s"] = parsed["duration_s"]
    elif isinstance(coded_features, dict) and coded_features and not base:
        # 只给人工编码特征（无原始文案）：构造等长时间轴占位，交回 skill 按编码特征评分
        duration = float(duration_in or 30.0)
        base["transcript"] = {
            "language": "zh",
            "quality": 2,
            "source": "product_input_coded",
            "has_timestamps": False,
            "segments": [{"start": 0.0, "end": duration, "text": "（仅提供人工编码特征，无原始文案）"}],
        }
        base["duration_s"] = duration
    if isinstance(coded_features, dict) and coded_features:
        base.setdefault("transcript", {})
        merged = dict(base["transcript"].get("coded_features") or {})
        merged.update(coded_features)
        base["transcript"]["coded_features"] = merged
    # 2) 画面特征
    if visual:
        keyframes = base.get("keyframes") if isinstance(base.get("keyframes"), dict) else {}
        features = dict(keyframes.get("features") or {})
        features.update(visual)
        keyframes.update({"mode": "semantic", "features": features})
        base["keyframes"] = keyframes
    # 3) 品类 / 时长 / video_id
    category_id = request.get("category_id") or request.get("category")
    if category_id:
        base.setdefault("category", {})
        base["category"]["category_id"] = str(category_id)
    base.setdefault("category", {"category_id": str(request.get("category_id") or paths.cfg("skill.category_id", "beauty_base"))})
    if duration_in and not base.get("duration_s"):
        base["duration_s"] = float(duration_in)
    video_id = request.get("video_id") or sample_id
    if video_id:
        base["video_id"] = re.sub(r"[^A-Za-z0-9_-]", "-", str(video_id))[:80] or "input"
    else:
        base["video_id"] = "input-" + datetime.now(CST).strftime("%Y%m%d%H%M%S")
    # 4) 实测指标 / 场次上下文
    _apply_indicators(base, request)
    # 5) 产品侧元信息（不影响评分，便于审计）
    base.setdefault("schema_version", "1.0.0")
    meta = base.get("meta") if isinstance(base.get("meta"), dict) else {}
    meta["analyzed_by"] = "LIVEFLOW Quant Studio"
    meta["source"] = "sample" if sample_id else "user_input"
    base["meta"] = meta
    summary = {
        "sample_id": sample_id or None,
        "video_id": base.get("video_id"),
        "category_id": (base.get("category") or {}).get("category_id"),
        "duration_s": base.get("duration_s"),
        "segments": len(((base.get("transcript") or {}).get("segments") or [])),
        "has_transcript": bool(((base.get("transcript") or {}).get("segments") or [])),
        "has_timestamps": bool((base.get("transcript") or {}).get("has_timestamps")),
        "visual_features": len((((base.get("keyframes") or {}).get("features")) or {})),
        "indicators": sorted((base.get("indicator_scores") or {}).keys()),
        "raw_metrics": {
            "metrics": sorted((base.get("metrics") or {}).keys()),
            "live_context": sorted((base.get("live_context") or {}).keys()),
        },
        "source": "sample" if sample_id else "user_input",
    }
    return base, summary


# ---------------------------------------------------------------------------
# 流水线封装
# ---------------------------------------------------------------------------
def _run_pipeline(input_path: Path, outdir: Path, engine: str) -> Dict[str, Any]:
    timeout = float(paths.cfg("skill.timeout_s", DEFAULT_SKILL_TIMEOUT))
    result = _run_script(
        "pipeline.py",
        ["--engine", engine, "--input", str(input_path), "--outdir", str(outdir), "--quiet"],
        timeout=timeout,
        cwd=outdir.parent,
    )
    if result["returncode"] not in (0, 3):
        _raise_from_failure(result, f"pipeline.py(engine={engine})")
    summary = _last_json(result["stdout"]) or {}
    if not summary.get("ok") and result["returncode"] != 3:
        _raise_from_failure(result, f"pipeline.py(engine={engine})")
    summary["_returncode"] = result["returncode"]
    return summary


def _compact_features(doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    features = (doc or {}).get("features") or {}
    out = {}
    for key, item in features.items():
        if not isinstance(item, dict):
            continue
        entry = {"value": item.get("value"), "status": item.get("status")}
        if item.get("source"):
            entry["source"] = item.get("source")
        out[key] = entry
    return {
        "features": out,
        "quality": (doc or {}).get("quality") or {},
        "mode": (doc or {}).get("mode") or {},
        "stage_timeline": (doc or {}).get("stage_timeline") or [],
    }


def _pick(score: Optional[Dict[str, Any]], path: str, default: Any = None) -> Any:
    cur: Any = score or {}
    for part in path.split("."):
        if not isinstance(cur, dict):
            return default
        cur = cur.get(part)
    return cur if cur is not None else default


def _assemble_advice(advice: Optional[Dict[str, Any]], limit: int = 12) -> Dict[str, Any]:
    advice = advice or {}
    items = advice.get("items") or []
    return {
        "items": items[:limit],
        "summary": advice.get("summary"),
        "disclaimers": advice.get("disclaimers") or [],
        "total": len(items),
    }


def _merge_flags(*groups: Any) -> List[Dict[str, Any]]:
    seen = set()
    out: List[Dict[str, Any]] = []
    for group in groups:
        for flag in group or []:
            if not isinstance(flag, dict):
                continue
            code = str(flag.get("code") or "")
            if not code or code in seen:
                continue
            seen.add(code)
            out.append({"code": code, "severity": flag.get("severity"), "message": flag.get("message")})
    return out


def _dei_thresholds(score_v2: Dict[str, Any]) -> Dict[str, float]:
    thresholds = _pick(score_v2, "dei.thresholds") or {}
    return {k: float(v) for k, v in thresholds.items() if isinstance(v, (int, float))}


def _assemble_v2(score_v2: Dict[str, Any]) -> Dict[str, Any]:
    dei = _pick(score_v2, "dei", {}) or {}
    dims_weight = dei.get("weights") or {}
    dimensions = []
    for dim in score_v2.get("dimensions") or []:
        dimensions.append({
            "id": dim.get("id"),
            "name": dim.get("name"),
            "score": dim.get("score"),
            "source": dim.get("source"),
            "measured": dim.get("measured"),
            "proxy": dim.get("proxy"),
            "weight": dims_weight.get(dim.get("id")),
            "prior_weight": dim.get("prior_weight"),
            "role": dim.get("role"),
            "indicators": dim.get("indicators") or [],
            "factor_proxy": dim.get("factor_proxy") or [],
        })
    return {
        "dei": dei.get("score"),
        "tier": dei.get("tier"),
        "tier_label": dei.get("tier_label"),
        "diagnostic_score": dei.get("diagnostic_score"),
        "global_prior_dei": dei.get("global_prior_dei"),
        "class_effect": dei.get("class_effect"),
        "coverage": dei.get("coverage"),
        "class_coverage": dei.get("class_coverage"),
        "measured_coverage": dei.get("measured_coverage"),
        "coverage_valid_threshold": dei.get("coverage_valid_threshold"),
        "weights": dims_weight,
        "weights_global_prior": dei.get("weights_global_prior"),
        "sensitivity": dei.get("sensitivity"),
        "geometric": dei.get("geometric"),
        "thresholds": _dei_thresholds(score_v2),
        "fallback_to_v1": bool(dei.get("fallback_to_v1")),
        "fallback_reason": dei.get("fallback_reason"),
        "class_weight_status": dei.get("class_weight_status"),
        "confidence": score_v2.get("confidence"),
        "dimensions": dimensions,
        "indicators": score_v2.get("indicators") or [],
        "content_factors": score_v2.get("content_factors") or [],
        "flags": score_v2.get("flags") or [],
        "model_version": score_v2.get("model_version"),
        "class": _pick(score_v2, "class", {}) or {},
    }


def _assemble_class(classify: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    classify = classify or {}
    archetype = classify.get("archetype") or {}
    intent = classify.get("intent") or {}
    return {
        "archetype": {
            "id": archetype.get("primary"),
            "label": archetype.get("primary_label"),
            "secondary": archetype.get("secondary"),
            "secondary_label": archetype.get("secondary_label"),
            "mixed": archetype.get("mixed"),
            "label_weights": archetype.get("label_weights"),
            "confidence": archetype.get("confidence"),
            "status": archetype.get("status"),
            "calibration_scope": archetype.get("calibration_scope"),
            "evidence": (archetype.get("evidence") or [])[:8],
        },
        "intent": {
            "id": intent.get("primary"),
            "label": intent.get("label"),
            "family": intent.get("family"),
            "confidence": intent.get("confidence"),
            "status": intent.get("status"),
            "evidence": (intent.get("evidence") or [])[:8],
        },
        "class_id": archetype.get("primary"),
        "intent_id": intent.get("primary"),
        "dual_label": (
            f"{archetype.get('primary')}×{intent.get('primary')}"
            if archetype.get("primary") and intent.get("primary") else None
        ),
    }


def _assemble_report(outdir: Optional[Path], prefer_v1: bool = False) -> Dict[str, str]:
    if outdir is None:
        return {"md": "", "html": "", "engine": ""}
    md = ""
    html = ""
    try:
        if (outdir / "report.md").is_file():
            md = (outdir / "report.md").read_text(encoding="utf-8", errors="replace")
        if (outdir / "report.html").is_file():
            html = (outdir / "report.html").read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    return {"md": md, "html": html, "engine": "v1" if prefer_v1 else "v2"}


# ---------------------------------------------------------------------------
# v1.1 结构化结果（多层级 UI 直接消费）+ 双口径（measured / content_proxy）
# ---------------------------------------------------------------------------
_ABS_PATH_RE = re.compile(r"(?:[A-Za-z]:\\[^\s\"'<>|]+|/(?:Users|home|tmp|var)/[^\s\"'<>|]+)")


def _sanitize_paths(text: Any) -> str:
    """把消息里可能出现的本机绝对路径替换为占位符（防路径泄漏）。"""
    value = str(text or "")
    if not value:
        return ""
    for real, placeholder in (
        (str(paths.RUNTIME_DIR), "<tmp>"),
        (str(paths.PRODUCT_ROOT), "<product-root>"),
        (str(Path.home()), "<home>"),
    ):
        value = value.replace(real, placeholder)
    return _ABS_PATH_RE.sub("<path>", value)


def _sanitize_obj(obj: Any, max_depth: int = 8) -> Any:
    """递归清理绝对路径（只用于返回给前端的字符串字段）。"""
    if max_depth <= 0:
        return obj
    if isinstance(obj, str):
        return _sanitize_paths(obj)
    if isinstance(obj, list):
        return [_sanitize_obj(item, max_depth - 1) for item in obj[:500]]
    if isinstance(obj, dict):
        return {key: _sanitize_obj(value, max_depth - 1) for key, value in obj.items()}
    return obj


def _tier_from_score(score: Optional[float], thresholds: Optional[Dict[str, float]] = None) -> Optional[str]:
    value = _coerce_number(score)
    if not isinstance(value, (int, float)):
        return None
    conf = thresholds or data_store.frozen_metrics().get("thresholds") or {"S": 67.04, "A": 54.90, "B": 46.02, "C": 38.52}
    if value >= float(conf.get("S", 67.04)):
        return "S"
    if value >= float(conf.get("A", 54.90)):
        return "A"
    if value >= float(conf.get("B", 46.02)):
        return "B"
    if value >= float(conf.get("C", 38.52)):
        return "C"
    return "D"


def _unknown_classification() -> Dict[str, Any]:
    """未提供内容/类别时的分类文档：类别权重回退全局先验（DEI_global 口径）。"""
    return {
        "schema_version": "2.0",
        "archetype": {"primary": "UNKNOWN", "secondary": None, "mixed": 0,
                      "calibration_scope": "calibratable", "status": "UNKNOWN"},
        "intent": {"primary": "UNKNOWN", "family": "B"},
        "weight_profile": {},
        "class": {"id": "UNKNOWN"},
    }


def _measured_block_from_score(score_v2: Dict[str, Any]) -> Dict[str, Any]:
    dei = _pick(score_v2, "dei", {}) or {}
    dims = {d.get("id"): d.get("score") for d in score_v2.get("dimensions") or []}
    return {
        "dei": dei.get("score"),
        "tier": dei.get("tier"),
        "tier_label": dei.get("tier_label"),
        "dims": dims,
        "coverage": dei.get("coverage"),
        "coverage_valid_threshold": dei.get("coverage_valid_threshold"),
        "weights": dei.get("weights"),
        "sensitivity": dei.get("sensitivity"),
        "indicators": [
            {"id": ind.get("id"), "name": ind.get("name"), "score": ind.get("score"),
             "weight": ind.get("weight_ahp"), "available": ind.get("available")}
            for ind in (score_v2.get("indicators") or [])
        ],
        "confidence": score_v2.get("confidence"),
        "flags": score_v2.get("flags") or [],
        "basis": "measured_global_prior",
        "caliber": "measured",
        "caliber_note": data_store.CALIBER_NOTES["measured"],
    }


def _measured_block_from_row(row: Dict[str, Any]) -> Dict[str, Any]:
    if not row or row.get("dei") is None:
        return {}
    return {
        "dei": _round(row.get("dei"), 2),
        "tier": row.get("tier"),
        "tier_label": row.get("tier_label"),
        "dims": row.get("dims") or {},
        "coverage": row.get("dei_coverage"),
        "indicators": row.get("indicators") or {},
        "basis": "frozen_data_package",
        "source": "data/samples.json（冻结实测口径）",
        "caliber": "measured",
        "caliber_note": data_store.CALIBER_NOTES["measured"],
    }


def _sample_measure_matches(row: Optional[Dict[str, Any]], scores: Dict[str, float]) -> bool:
    if not row or not scores:
        return False
    indicators = row.get("indicators") or {}
    hits = 0
    for iid, value in scores.items():
        item = indicators.get(iid) if isinstance(indicators, dict) else None
        if isinstance(item, dict):
            pct = _coerce_number(item.get("pct"))
            if isinstance(pct, (int, float)) and abs(float(pct) - float(value)) <= 1.0:
                hits += 1
    return hits >= 5


def _mixed_classification(primary_id: Optional[str], secondary_id: Optional[str],
                          intent_id: Optional[str]) -> Optional[Dict[str, Any]]:
    """构造带双标签（K×K 混合 0.7/0.3 + 投影封顶）的分类文档；primary 非法时返回 None。"""
    if not primary_id:
        return None
    primary = str(primary_id).strip().upper()
    if not re.fullmatch(r"K[1-6]", primary):
        return None
    intent = str(intent_id or "B").strip().upper()
    family = intent[0] if intent and intent[0] in "ABC" else "B"
    secondary = str(secondary_id).strip().upper() if secondary_id else ""
    if not re.fullmatch(r"K[1-6]", secondary) or secondary == primary:
        secondary = ""
    doc = {
        "schema_version": "2.0",
        "archetype": {"primary": primary, "secondary": secondary or None,
                      "mixed": 1 if secondary else 0,
                      "calibration_scope": "calibratable" if primary in ("K1", "K2") else "prior_only"},
        "intent": {"primary": intent, "family": family},
        "weight_profile": {},
        "class": {"id": primary, "mixed": 1 if secondary else 0},
    }
    return doc


def _run_measured_score(scores: Dict[str, float], raw_groups: Dict[str, Dict[str, Any]],
                        video_id: str = "measured", class_id: Optional[str] = None,
                        intent_id: Optional[str] = None,
                        secondary_id: Optional[str] = None) -> Dict[str, Any]:
    """纯实测口径：空内容特征 + input 指标 → v2 评分（DEI_global / 指定类别权重）。"""
    job = paths.new_job_dir("measured")
    try:
        input_doc: Dict[str, Any] = {
            "schema_version": "1.0.0",
            "video_id": video_id,
            "category": {"category_id": str(paths.cfg("skill.category_id", "beauty_base")), "claim_confidence": 0.9},
        }
        if scores:
            input_doc["indicator_scores"] = {key: round(float(value), 4) for key, value in scores.items()}
        if raw_groups.get("metrics"):
            input_doc["metrics"] = raw_groups["metrics"]
        if raw_groups.get("live_context"):
            input_doc["live_context"] = raw_groups["live_context"]
        features_path = _write_json(job / "features.json", _empty_feature_doc(video_id))
        input_path = _write_json(job / "input.json", input_doc)
        out_path = job / "score_v2.json"
        args = ["--engine", "v2", "--features", str(features_path), "--input", str(input_path),
                "--out", str(out_path), "--quiet"]
        classification = (_mixed_classification(class_id, secondary_id, intent_id)
                          or _minimal_classification(class_id, intent_id)
                          or _unknown_classification())
        args += ["--classify", str(_write_json(job / "classify.json", classification))]
        result = _run_script("score.py", args,
                             timeout=float(paths.cfg("skill.timeout_s", DEFAULT_SKILL_TIMEOUT)), cwd=job)
        if result["returncode"] not in (0, 3):
            _raise_from_failure(result, "score.py")
        score_v2 = _read_json(out_path)
        if not isinstance(score_v2, dict):
            raise SkillBridgeError("SCORE_FAILED", "v2 评分未产出结果", http_status=500,
                                   next_steps=["检查指标取值（百分位子分 0-100，或原始指标单位）"])
        return score_v2
    finally:
        paths.remove_tree(job)


def _stage_windows_from_timeline(timeline: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    windows: Dict[str, List[Dict[str, Any]]] = {}
    for item in timeline or []:
        stage = str(item.get("stage") or "")
        if not stage:
            continue
        windows.setdefault(stage, []).append({
            "stage": stage,
            "start": item.get("start"),
            "end": item.get("end"),
            "subtype": item.get("subtype"),
        })
    return windows


def _pick_windows_for_dim(dim_id: str, stage_windows: Dict[str, List[Dict[str, Any]]],
                          duration: Any) -> List[Dict[str, Any]]:
    mapping = {"D-A": ["S2", "S3"], "D-B": ["S2"], "D-C": ["S4"], "D-D": ["S1"]}
    windows: List[Dict[str, Any]] = []
    for stage in mapping.get(dim_id, []):
        windows.extend(stage_windows.get(stage) or [])
    if not windows:
        windows = [{"stage": None, "start": 0.0, "end": _round(duration, 2) or None}]
    return windows[:3]


def _pick_frames(frames: List[Dict[str, Any]], windows: List[Dict[str, Any]],
                 limit: int = 2) -> List[Dict[str, Any]]:
    if not frames or not windows:
        return []
    starts = [w.get("start") for w in windows if isinstance(w.get("start"), (int, float))]
    if not starts:
        return frames[:limit]
    target = float(starts[0])
    ordered = sorted(frames, key=lambda f: abs(float(f.get("t") or 0) - target))
    return ordered[:limit]


def _plain_block(v1_data: Dict[str, Any], v2_data: Dict[str, Any],
                 measured: Dict[str, Any], content: Dict[str, Any]) -> Dict[str, Any]:
    grade = str(v1_data.get("grade") or "")
    tier = str((v2_data or {}).get("tier") or "")
    measured_tier = str((measured or {}).get("tier") or "")
    content_tier = str((content or {}).get("tier") or "")
    return {
        "tier_map": dict(data_store.TIER_PLAIN),
        "v1_grade": grade or None,
        "v1_grade_plain": data_store.TIER_PLAIN.get(grade),
        "v1_grade_label": v1_data.get("grade_label"),
        "v2_tier": tier or None,
        "v2_tier_plain": data_store.TIER_PLAIN.get(tier),
        "dei_measured_tier": measured_tier or None,
        "dei_measured_tier_plain": data_store.TIER_PLAIN.get(measured_tier),
        "dei_content_tier": content_tier or None,
        "dei_content_tier_plain": data_store.TIER_PLAIN.get(content_tier),
        "stage_map": dict(data_store.STAGE_PLAIN),
        "dimension_map": dict(data_store.DIM_PLAIN),
        "priority_map": {"P0": "立改（本周必改）", "P1": "提升（下一版优化）", "P2": "加分（有余力再做）"},
        "caliber_note": data_store.CALIBER_NOTES["content_proxy"],
    }


def _key_reasons(score_v2: Dict[str, Any], advice_items: List[Dict[str, Any]],
                 timeline: List[Dict[str, Any]], frames: List[Dict[str, Any]],
                 benchmark: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    dims = score_v2.get("dimensions") or []
    weights = _pick(score_v2, "dei.weights", {}) or {}
    duration = max([w.get("end") or 0 for w in timeline] + [0.0]) or None
    stage_windows = _stage_windows_from_timeline(timeline)
    dims_median = (benchmark or {}).get("dims_median") or {}
    dim_candidates: List[Dict[str, Any]] = []
    for dim in dims:
        score = dim.get("score")
        if not isinstance(score, (int, float)):
            continue
        dim_id = dim.get("id")
        weight = _coerce_number(weights.get(dim_id)) or _coerce_number(dim.get("prior_weight")) or 0.0
        impact = round(float(weight) * (100.0 - float(score)), 1)
        windows = _pick_windows_for_dim(str(dim_id), stage_windows, duration)
        median = dims_median.get(dim_id)
        dim_candidates.append({
            "id": f"dim-{dim_id}",
            "kind": "dimension",
            "dimension_id": dim_id,
            "title": f"{dim.get('name') or dim_id}偏弱",
            "plain": data_store.DIM_PLAIN.get(str(dim_id), ""),
            "impact": impact,
            "detail": f"{data_store.DIM_PLAIN.get(str(dim_id), dim.get('name') or dim_id)}"
                      f"得分 {round(float(score), 1)}（同类实测中位数 {median if median is not None else '—'}）",
            "evidence": {
                "score": round(float(score), 2),
                "source": dim.get("source"),
                "benchmark_median": median,
                "time_windows": windows,
                "frames": _pick_frames(frames, windows),
            },
            "glossary_ids": [str(dim_id), "dei"],
        })
    ind_candidates: List[Dict[str, Any]] = []
    for ind in score_v2.get("indicators") or []:
        if not ind.get("available") or not isinstance(ind.get("score"), (int, float)):
            continue
        score = float(ind["score"])
        weight = _coerce_number(ind.get("weight_ahp")) or 0.0
        dim_id = ind.get("dimension") or ""
        impact = round(float(weight) * (100.0 - score), 1)
        windows = _pick_windows_for_dim(str(dim_id), stage_windows, duration)
        ind_candidates.append({
            "id": f"ind-{ind.get('id')}",
            "kind": "indicator",
            "dimension_id": dim_id,
            "indicator_id": ind.get("id"),
            "title": f"{ind.get('name') or ind.get('id')}偏低",
            "plain": data_store.DIM_PLAIN.get(str(dim_id), ""),
            "impact": impact,
            "detail": f"指标「{ind.get('name') or ind.get('id')}」子分 {round(score, 1)}"
                      f"（维度内权重 {weight}，样本覆盖 n={ind.get('coverage_n') or '—'}）",
            "evidence": {
                "score": round(score, 2),
                "weight": weight,
                "coverage_n": ind.get("coverage_n"),
                "time_windows": windows,
                "frames": _pick_frames(frames, windows),
            },
            "glossary_ids": [str(ind.get("id")), str(dim_id)],
        })
    # 2 个维度根因 + 1 个指标细节（若维度不足则用指标补足），保证 top3
    selected: List[Dict[str, Any]] = []
    selected.extend(sorted(dim_candidates, key=lambda item: item["impact"], reverse=True)[:2])
    selected.extend(sorted(ind_candidates, key=lambda item: item["impact"], reverse=True)[:1])
    if len(selected) < 3:
        selected.extend(sorted(ind_candidates, key=lambda item: item["impact"], reverse=True)[1:4 - len(selected)])
    # 若首条 P0 建议的时间窗更具体，用它覆盖首个原因
    if advice_items:
        p0 = next((item for item in advice_items if item.get("priority") == "P0"), advice_items[0])
        windows = p0.get("time_windows") or []
        if windows and selected:
            selected[0]["evidence"]["time_windows"] = windows
            selected[0]["evidence"]["advice_id"] = p0.get("id")
            if frames:
                selected[0]["evidence"]["frames"] = _pick_frames(frames, windows, limit=3)
    return selected[:3]


def _advice_structured(advice_v2: Dict[str, Any], advice_v1: Dict[str, Any],
                       score_v2: Dict[str, Any],
                       class_data: Dict[str, Any]) -> Dict[str, Any]:
    dims = {dim.get("id"): dim for dim in score_v2.get("dimensions") or []}
    items: List[Dict[str, Any]] = []
    seen: set = set()
    for engine, advice in (("v2", advice_v2), ("v1", advice_v1)):
        for raw in (advice or {}).get("items") or []:
            if not isinstance(raw, dict):
                continue
            issue = str(raw.get("issue") or raw.get("suggestion") or "").strip()
            key = str(raw.get("rule_id") or raw.get("id") or issue)[:80]
            if not key or key in seen:
                continue
            seen.add(key)
            priority = str(raw.get("priority") or "P1").upper()
            if priority not in ("P0", "P1", "P2"):
                priority = "P1"
            timeline = raw.get("timeline") or []
            windows = [{"start": w.get("start"), "end": w.get("end")}
                       for w in timeline if isinstance(w, dict)]
            evidence = raw.get("evidence") or {}
            quotes = [q for q in (evidence.get("quotes") or []) if isinstance(q, str)]
            dim_id = raw.get("dimension_id") or ""
            dim_plain = data_store.DIM_PLAIN.get(str(dim_id))
            glossary = [str(dim_id)] if str(dim_id) in data_store.DIM_PLAIN else []
            glossary += ["P0" if priority == "P0" else "advice"]
            items.append({
                "id": str(raw.get("id") or f"{engine}-{len(items) + 1}"),
                "priority": priority,
                "priority_plain": {"P0": "立改", "P1": "提升", "P2": "加分"}[priority],
                "stage": raw.get("stage"),
                "stage_plain": data_store.STAGE_PLAIN.get(str(raw.get("stage") or "")),
                "category": raw.get("category"),
                "dimension_id": dim_id,
                "dimension_plain": dim_plain,
                "issue": issue,
                "suggestion": raw.get("suggestion"),
                "before": (quotes[0] if quotes else raw.get("timeline_hint") or issue),
                "after": raw.get("rewrite_example") or raw.get("suggestion"),
                "why": raw.get("expected_gain") or (
                    f"改善「{dims.get(dim_id, {}).get('name', dim_id)}」维度，预计提升该类内权重下的综合表现"
                    if dim_id else "针对该类内容形态的高频失分点做结构性改善"
                ),
                "expected_gain": raw.get("expected_gain"),
                "effort": raw.get("effort"),
                "time_windows": windows,
                "timeline_hint": raw.get("timeline_hint"),
                "evidence": {
                    "features": (evidence.get("features") or [])[:6],
                    "quotes": quotes[:3],
                    "frames": (evidence.get("frame_evidence") or [])[:3],
                },
                "playbook_ref": raw.get("playbook_ref"),
                "engine": engine,
                "glossary_ids": glossary,
            })
    groups: Dict[str, List[Dict[str, Any]]] = {"P0": [], "P1": [], "P2": []}
    for item in items:
        groups[item["priority"]].append(item)
    # 同类参考案例（实测 DEI 高分组）
    reference_cases = []
    try:
        same = [s for s in data_store.list_samples().get("samples", [])
                if s.get("archetype") == class_data.get("class_id") and s.get("dei") is not None]
        for sample in sorted(same, key=lambda s: float(s.get("dei") or 0), reverse=True)[:2]:
            reference_cases.append({
                "id": sample.get("id"), "dei_measured": sample.get("dei"),
                "tier": sample.get("tier"), "tier_plain": data_store.TIER_PLAIN.get(str(sample.get("tier"))),
                "archetype": sample.get("archetype"), "report_url": f"/api/samples/{sample.get('id')}/report",
            })
    except Exception:
        reference_cases = []
    return {
        "items": items[:16],
        "groups": {key: value[:8] for key, value in groups.items()},
        "total": len(items),
        "priority_map": {"P0": "立改（本周必改）", "P1": "提升（下一版优化）", "P2": "加分（有余力再做）"},
        "reference_cases": reference_cases,
        "summary": (advice_v2 or {}).get("summary") or (advice_v1 or {}).get("summary"),
        "disclaimers": (advice_v2 or {}).get("disclaimers") or (advice_v1 or {}).get("disclaimers") or [],
        "engine": "v2+v1（合并去重）",
    }


def _timeline_block(payload: Dict[str, Any], decomp_data: Optional[Dict[str, Any]],
                    stage_timeline: List[Dict[str, Any]]) -> Dict[str, Any]:
    segments = ((payload.get("transcript") or {}).get("segments") or [])
    decomp_data = decomp_data or {}
    timeline = decomp_data.get("stage_timeline") or stage_timeline or []
    shots = decomp_data.get("shots") or []
    frames = decomp_data.get("frames") or []
    return {
        "duration_s": payload.get("duration_s") or decomp_data.get("duration_s"),
        "stage_timeline": timeline,
        "segments": segments,
        "shots": shots,
        "n_shots": len(shots),
        "frames": frames,
        "keyframe_urls": [frame.get("url") for frame in frames if frame.get("url")][:20],
        "video_job_id": decomp_data.get("job_id"),
        "video_url": decomp_data.get("video_url"),
        "has_decomposition": bool(decomp_data),
        "stage_plain": dict(data_store.STAGE_PLAIN),
    }


def _glossary_ids(data: Dict[str, Any]) -> List[str]:
    ids: List[str] = ["dei", "dei_measured", "dei_content", "caliber", "v1_score", "tier",
                      "coverage", "sensitivity", "benchmark", "fallback_to_v1", "P0", "P1", "P2"]
    for item in data.get("dimensions") or []:
        if item.get("id"):
            ids.append(str(item["id"]))
    for item in data.get("indicators") or []:
        if item.get("id"):
            ids.append(str(item["id"]))
    class_data = data.get("class") or {}
    if class_data.get("class_id"):
        ids.append(str(class_data["class_id"]))
    if class_data.get("intent_id"):
        ids.append(str(class_data["intent_id"]))
    for stage in ("S1", "S2", "S3", "S4"):
        ids.append(stage)
    seen = set()
    return [item for item in ids if not (item in seen or seen.add(item))]


def analyze(request: Dict[str, Any]) -> Dict[str, Any]:
    """内容分析：文案+画面特征（可选 I1-I9 实测）→ v1/v2 评分 + 分类 + 建议 + 结构化 UI 数据。

    双口径（Lead v1.1 裁决）：
    - 用户显式提供 I1-I9/原始指标 → 主口径 = 实测 DEI（口径 A，dei_measured）；
    - 否则主口径 = 内容评估 DEI（口径 B，dei_content，provisional）；无 DEI 时回退 v1 内容分。
    两口径同时返回、不混用，附 caliber / caliber_note 人话说明。
    """
    request = request if isinstance(request, dict) else {}
    payload, input_summary = _build_analyze_payload(request)
    scores_in, raw_groups_in = _normalize_indicator_input(request)
    explicit_indicators = bool(scores_in or raw_groups_in.get("metrics") or raw_groups_in.get("live_context"))
    # 可选：关联一次视频拆解任务（关键帧/镜头/阶段时间轴）
    decomp_data: Optional[Dict[str, Any]] = None
    job_ref = str(request.get("decompose_job_id") or "").strip()
    frames_dir_attached: Optional[Path] = None
    if job_ref:
        cached = get_decompose_job(job_ref)
        if isinstance(cached, dict) and isinstance(cached.get("data"), dict):
            decomp_data = cached["data"]
        frames_dir_attached = decompose_frames_dir(job_ref)
    elif isinstance(request.get("decomposition"), dict):
        decomp_data = request["decomposition"]
    if frames_dir_attached is not None and frames_dir_attached.is_dir():
        # 视频拆解后的自动画面指标：把帧目录交给 skill（auto_only / semantic_auto 降级），
        # 保证「只有 mp4、没有文案」的输入也能走 v1_fallback，而不是 MISSING_BOTH_MODALITIES 拒评。
        keyframes = payload.get("keyframes") if isinstance(payload.get("keyframes"), dict) else {}
        features = keyframes.get("features") if isinstance(keyframes.get("features"), dict) else {}
        keyframes["frames_dir"] = str(frames_dir_attached)
        keyframes["sampling_interval_s"] = float((decomp_data or {}).get("fps") or 1.0)
        keyframes["mode"] = "mixed" if features else "frames_dir"
        if features:
            keyframes["features"] = features
        payload["keyframes"] = keyframes
        if not payload.get("duration_s") and (decomp_data or {}).get("duration_s"):
            payload["duration_s"] = (decomp_data or {}).get("duration_s")
        input_summary["visual_features"] = len(features)
        input_summary["frames_dir_attached"] = True
    job = paths.new_job_dir("analyze")
    input_path = _write_json(job / "input.json", payload)
    started = time.time()
    v2_error: Optional[SkillBridgeError] = None
    v1_error: Optional[SkillBridgeError] = None
    v2_summary: Dict[str, Any] = {}
    v1_summary: Dict[str, Any] = {}
    v2_dir = job / "v2"
    v1_dir = job / "v1"
    try:
        v2_summary = _run_pipeline(input_path, v2_dir, "v2")
    except SkillBridgeError as exc:
        v2_error = exc
    try:
        v1_summary = _run_pipeline(input_path, v1_dir, "v1")
    except SkillBridgeError as exc:
        v1_error = exc
    if v2_error and v1_error:
        raise v2_error
    classify = _read_json(v2_dir / "07_classify.json", {}) or {}
    score_v2 = _read_json(v2_dir / "08_score_v2.json", {}) or {}
    advice_v2 = _read_json(v2_dir / "09_advice_v2.json", {}) or {}
    score_v1 = _read_json(v1_dir / "05_score_result.json", {}) or {}
    advice_v1 = _read_json(v1_dir / "06_advice.json", {}) or {}
    validation = _read_json(v2_dir / "01_validation.json", {}) or {}
    text_doc = _read_json(v2_dir / "02_text_features.json", {}) or {}
    if not score_v1 and isinstance(v2_summary.get("fallback_v1"), dict):
        score_v1 = {"overall": dict(v2_summary["fallback_v1"])}
    fallback = bool(_pick(score_v2, "dei.fallback_to_v1", False)) or _pick(score_v2, "dei.score") is None
    engine = "v1_fallback" if fallback else "v2"
    report = _assemble_report(v1_dir if fallback else v2_dir, prefer_v1=fallback)
    v1_overall = _pick(score_v1, "overall", {}) or {}
    v1_data = {
        "score": v1_overall.get("score"),
        "raw_score": v1_overall.get("raw_score"),
        "grade": v1_overall.get("grade"),
        "grade_label": v1_overall.get("grade_label"),
        "grade_plain": data_store.TIER_PLAIN.get(str(v1_overall.get("grade") or "")),
        "confidence": _pick(score_v1, "confidence"),
        "dimensions": [
            {"id": d.get("id"), "name": d.get("name"), "score": d.get("score"),
             "weight": d.get("weight"), "coverage": d.get("coverage")}
            for d in (score_v1.get("dimensions") or [])
        ],
        "flags": score_v1.get("flags") or [],
        "advice_count": len(advice_v1.get("items") or []),
        "model_version": score_v1.get("model_version"),
    }
    v2_data = _assemble_v2(score_v2) if score_v2 else {}
    class_data = _assemble_class(classify)
    # ---- 双口径 ----
    sample_id = str(request.get("sample_id") or request.get("fid") or "").strip()
    sample_row = data_store.find_sample(sample_id) if sample_id else None
    measured: Dict[str, Any] = {}
    measured_score: Optional[Dict[str, Any]] = None
    if explicit_indicators:
        measured_score = _run_measured_score(scores_in, raw_groups_in,
                                             video_id=f"measured-{payload.get('video_id')}")
        measured = _measured_block_from_score(measured_score)
        if sample_row and _sample_measure_matches(sample_row, scores_in):
            measured.update({
                "dei": _round(sample_row.get("dei"), 2),
                "tier": sample_row.get("tier"),
                "tier_label": sample_row.get("tier_label"),
                "dims": sample_row.get("dims") or measured.get("dims"),
                "basis": "frozen_data_package",
                "source": "data/samples.json（冻结实测口径，指标与样例一致）",
            })
    elif sample_row:
        measured = _measured_block_from_row(sample_row)
    content_tier_source = v2_data.get("tier") if not fallback else _tier_from_score(
        v2_data.get("diagnostic_score"), v2_data.get("thresholds"))
    content: Dict[str, Any] = {
        "dei": v2_data.get("dei") if not fallback else None,
        "tier": v2_data.get("tier") if not fallback else content_tier_source,
        "tier_label": v2_data.get("tier_label") if not fallback else None,
        "diagnostic_score": v2_data.get("diagnostic_score"),
        "coverage": v2_data.get("coverage"),
        "sensitivity": v2_data.get("sensitivity"),
        "weights": v2_data.get("weights"),
        "caliber": "content_proxy",
        "caliber_note": data_store.CALIBER_NOTES["content_proxy"],
        "provisional": True,
        "diagnostic": bool(fallback or v2_data.get("dei") is None),
    }
    if content["tier"] and not content.get("tier_label"):
        content["tier_label"] = data_store.TIER_LABELS.get(str(content["tier"]))
    caliber_primary = "measured" if explicit_indicators else "content_proxy"
    # 主结果
    if explicit_indicators and measured.get("dei") is not None:
        primary = {"metric": "dei_measured", "score": measured.get("dei"), "tier": measured.get("tier"),
                   "label": measured.get("tier_label") or data_store.TIER_LABELS.get(str(measured.get("tier"))),
                   "tier_plain": data_store.TIER_PLAIN.get(str(measured.get("tier"))),
                   "caliber": "measured", "engine": "v2"}
    elif not fallback and v2_data.get("dei") is not None:
        primary = {"metric": "dei_content", "score": v2_data.get("dei"), "tier": v2_data.get("tier"),
                   "label": v2_data.get("tier_label") or data_store.TIER_LABELS.get(str(v2_data.get("tier"))),
                   "tier_plain": data_store.TIER_PLAIN.get(str(v2_data.get("tier"))),
                   "caliber": "content_proxy", "engine": "v2", "provisional": True}
    else:
        primary = {"metric": "v1_content_score", "score": v1_data.get("score"), "tier": v1_data.get("grade"),
                   "label": v1_data.get("grade_label"),
                   "tier_plain": data_store.TIER_PLAIN.get(str(v1_data.get("grade") or "")),
                   "caliber": "content_proxy", "engine": "v1_fallback"}
    primary["engine"] = engine if primary["metric"] != "dei_measured" else "v2"
    # ---- 结构化 UI 数据 ----
    advice = _advice_structured(advice_v2, advice_v1, score_v2, class_data)
    timeline = _timeline_block(payload, decomp_data, text_doc.get("stage_timeline") or [])
    benchmark = data_store.benchmark(
        archetype=class_data.get("class_id"),
        intent=class_data.get("intent_id"),
        dims=(measured.get("dims") if measured else {d.get("id"): d.get("score") for d in v2_data.get("dimensions") or []}),
        v1_score=v1_data.get("score"),
        dei_measured=measured.get("dei"),
    )
    key_reasons = _key_reasons(score_v2, advice.get("items") or [], timeline.get("stage_timeline") or [],
                               timeline.get("frames") or [], benchmark)
    flags = _merge_flags(score_v2.get("flags"), score_v1.get("flags"))
    if caliber_primary == "content_proxy" and not fallback:
        flags.append({"code": "DEI_CONTENT_PROXY", "severity": "warning",
                      "message": data_store.CALIBER_NOTES["content_proxy"]})
    if measured.get("dei") is not None and not explicit_indicators:
        flags.append({"code": "HAS_MEASURED_REFERENCE", "severity": "info",
                      "message": "该样例同时有冻结实测 DEI（口径 A）参考值，详见 dei_measured 字段"})
    # 下一步
    next_steps: List[str] = []
    if fallback:
        reason = _pick(score_v2, "dei.fallback_reason") or "实测指标维度不足（<2 个维度有实测指标）"
        next_steps.append(f"当前主结果为 v1 内容导流力评分（FALLBACK_TO_V1：{reason}）")
    if measured.get("dei") is None:
        next_steps.append("提供 I1-I9 实测指标（或直播场次数据）后可计算实测 DEI（口径 A）")
    elif explicit_indicators:
        next_steps.append("已按实测口径计算 DEI；如需内容侧优化建议，参考 advice 分组与 key_reasons")
    elif sample_row:
        next_steps.append("当前展示内容评估 DEI（口径 B）；该样例另有冻结实测 DEI（tier 见 dei_measured）")
    if not input_summary.get("visual_features"):
        next_steps.append("补充画面语义特征（keyframes.features）可提高画面维度可信度")
    if not input_summary.get("has_timestamps"):
        next_steps.append("文案带 [mm:ss] 时间轴可精确定位 P0/P1/P2 建议时间窗")
    if decomp_data is None:
        next_steps.append("上传原视频并先调用 /api/decompose，可返回镜头/关键帧/四阶段时间轴（timeline 字段）")
    if class_data.get("archetype", {}).get("status") == "low_confidence":
        next_steps.append("类别判定置信度较低：建议人工复核内容形态（K1-K6）")
    plain = _plain_block(v1_data, v2_data, measured, content)
    data = {
        "video_id": payload.get("video_id"),
        "engine": engine,
        "status": v2_summary.get("status") or v1_summary.get("status"),
        "mode": _pick(score_v1, "mode") or (validation.get("mode") if isinstance(validation, dict) else {}) or {},
        "caliber": caliber_primary,
        "caliber_note": data_store.CALIBER_NOTES[caliber_primary],
        "dei_measured": measured.get("dei"),
        "dei_measured_tier": measured.get("tier"),
        "dei_measured_tier_label": measured.get("tier_label"),
        "dei_content": content.get("dei"),
        "dei_content_tier": content.get("tier"),
        "dei_content_tier_label": content.get("tier_label"),
        "dei_content_diagnostic": content.get("diagnostic_score"),
        "dei_content_diagnostic_tier": _tier_from_score(content.get("diagnostic_score"), v2_data.get("thresholds"))
        if content.get("diagnostic_score") is not None else None,
        "measured": measured or None,
        "content": content,
        "primary": primary,
        "plain": plain,
        "input_summary": input_summary,
        "class": class_data,
        "v1": v1_data,
        "v2": v2_data,
        "dimensions": v2_data.get("dimensions") or v1_data.get("dimensions") or [],
        "indicators": v2_data.get("indicators") or [],
        "key_reasons": key_reasons,
        "advice": advice,
        "advice_engine": advice.get("engine"),
        "benchmark": benchmark,
        "timeline": timeline,
        "decomposition": decomp_data or None,
        "glossary_ids": _glossary_ids({"dimensions": v2_data.get("dimensions") or [],
                                       "indicators": v2_data.get("indicators") or [],
                                       "class": class_data}),
        "report_md": report["md"],
        "report_html": report["html"],
        "report_engine": report["engine"],
        "fallback_to_v1": fallback,
        "flags": flags,
        "validation": {
            "decision": validation.get("decision") if isinstance(validation, dict) else None,
            "warnings": (validation.get("warnings") if isinstance(validation, dict) else []) or [],
            "next_steps": (validation.get("next_steps") if isinstance(validation, dict) else []) or [],
        },
        "next_steps": next_steps,
        "elapsed_ms": int((time.time() - started) * 1000),
        "generated_at": _now_iso(),
    }
    paths.remove_tree(job)
    return {"ok": True, "data": _sanitize_obj(data)}


# ---------------------------------------------------------------------------
# 视频拆解
# ---------------------------------------------------------------------------
def _decompose_suggestions(decomposition: Dict[str, Any], template: Dict[str, Any]) -> Dict[str, Any]:
    """从自动画面指标生成「语义编码建议值」（标注 auto_suggested，需人工复核）。"""
    visual_stats = decomposition.get("visual_stats") or {}
    overall = visual_stats.get("overall") or {}
    shots = decomposition.get("shots") or []
    duration = float(decomposition.get("duration_s") or 0) or 1.0
    n_shots = len(shots) or int(((decomposition.get("scene_detection") or {}).get("n_shots")) or 0)
    cut_rate = overall.get("cut_rate")
    if cut_rate is None:
        cut_rate = max(0.0, (n_shots - 1) / duration)
    suggestions: List[Dict[str, Any]] = []
    try:
        norms = paths.load_skill_json("config/visual_auto_norms.json")
    except Exception:
        norms = {}
    pace_conf = norms.get("visual_pace_auto") or {}
    slow = float(pace_conf.get("slow_max_cut_rate", 0.15))
    fast = float(pace_conf.get("fast_min_cut_rate", 0.45))
    pace = 1 if cut_rate < slow else (2 if cut_rate < fast else 3)
    suggestions.append({
        "field": "visual_pace",
        "value": pace,
        "source": "auto",
        "confidence": 0.4,
        "evidence": f"cut_rate={round(float(cut_rate), 3)}（<{slow} 慢 / <{fast} 中 / ≥{fast} 快）",
    })
    quality = None
    if overall:
        quality_conf = norms.get("visual_quality_auto") or {}
        brightness = float(overall.get("brightness") or 0)
        sharpness = float(overall.get("sharpness") or 0)
        colorfulness = float(overall.get("colorfulness") or 0)
        score_1 = quality_conf.get("score_1_if") or {}
        score_3 = quality_conf.get("score_3_if") or {}
        if brightness < float(score_1.get("brightness_lt", 0.20)) or \
                sharpness < float(score_1.get("or_sharpness_lt", 0.22)) or \
                brightness > float(score_1.get("or_brightness_gt", 0.92)):
            quality = 1
        else:
            between = score_3.get("brightness_between") or [0.35, 0.78]
            if (float(between[0]) <= brightness <= float(between[1])
                    and sharpness >= float(score_3.get("sharpness_gte", 0.45))
                    and colorfulness >= float(score_3.get("colorfulness_gte", 0.08))):
                quality = 3
            else:
                quality = int(quality_conf.get("default", 2))
        suggestions.append({
            "field": "visual_quality_score",
            "value": quality,
            "source": "auto",
            "confidence": 0.4,
            "evidence": f"brightness={round(brightness, 3)} sharpness={round(sharpness, 3)} colorfulness={round(colorfulness, 3)}",
        })
        closeup_ratio = overall.get("closeup_ratio")
        if closeup_ratio is not None:
            suggestions.append({
                "field": "face_presence",
                "value": 1 if float(closeup_ratio) >= 0.3 else 0,
                "source": "auto_heuristic",
                "confidence": 0.3,
                "evidence": f"近景/肤色帧占比 closeup_ratio={round(float(closeup_ratio), 3)}（肤色启发式，非人脸检测）",
            })
    suggested_fields = {item["field"] for item in suggestions}
    template_fields = list((((template.get("keyframes") or {}).get("features")) or {}).keys())
    missing = [field for field in template_fields if field not in suggested_fields]
    return {
        "auto_metrics": {
            "available": bool(overall),
            "overall": overall,
            "per_shot": visual_stats.get("per_shot") or [],
            "estimated_cut_rate": round(float(cut_rate), 4),
            "note": ("自动画面指标来自内置 decompose 的帧分析（亮度/色彩/清晰度/切换率/近景占比）"
                     if overall else
                     "当前 Python 环境缺 Pillow/numpy，无法计算帧级自动指标；已返回镜头/阶段/关键帧，"
                     "可用 POST /api/analyze 手填画面语义特征"),
        },
        "suggested_fields": suggestions,
        "unsuggested_fields": missing,
    }


def decompose(video_path: str, transcript_text: Optional[str] = None,
              video_id: Optional[str] = None, filename: Optional[str] = None) -> Dict[str, Any]:
    """mp4 → 拆解（抽帧/场景/镜头/四阶段）+ 自动画面指标 + 语义填表建议。"""
    video = Path(str(video_path or ""))
    if not video.is_file():
        raise SkillBridgeError("FILE_NOT_FOUND", "上传的视频文件不存在或已被清理",
                               next_steps=["重新上传 mp4 文件"], http_status=404)
    if not paths.ffmpeg_available():
        raise SkillBridgeError(
            "FFMPEG_NOT_FOUND",
            "未检测到 ffmpeg，无法拆解视频",
            next_steps=[
                "安装 ffmpeg 并加入 PATH，或在 config/product.json 填 \"ffmpeg\": \"<path>\"",
                "设置环境变量 FFMPEG_PATH",
                "或跳过拆解：直接粘贴带时间轴的口播文案 + 画面特征进行分析",
            ],
            http_status=503,
        )
    job = paths.new_job_dir("decompose")
    job_id = job.name
    vid = str(video_id or (Path(filename).stem if filename else video.stem) or "video")[:80]
    vid = re.sub(r"[^A-Za-z0-9_\u4e00-\u9fff-]", "-", vid) or "video"
    decomp_dir = job / "decomp"
    decomp_dir.mkdir(parents=True, exist_ok=True)
    args = ["--video", str(video), "--outdir", str(decomp_dir), "--video-id", vid, "--quiet"]
    ffmpeg = paths.resolve_ffmpeg()
    if ffmpeg:
        args += ["--ffmpeg", ffmpeg]
    if transcript_text:
        transcript_path = job / "transcript.txt"
        transcript_path.write_text(str(transcript_text), encoding="utf-8")
        args += ["--transcript", str(transcript_path)]
    started = time.time()
    timeout = float(paths.cfg("skill.decompose_timeout_s", DEFAULT_DECOMPOSE_TIMEOUT))
    result = _run_script("decompose_video.py", args, timeout=timeout, cwd=job)
    try:
        if result["returncode"] not in (0, 3):
            _raise_from_failure(result, "decompose_video.py")
    except SkillBridgeError as exc:
        # 拆解专属错误：4xx 友好提示，避免把 JSON/分析类 next_steps 混进来
        raise SkillBridgeError(
            "INVALID_VIDEO",
            f"视频拆解失败：{_sanitize_paths(exc.message)}",
            next_steps=[
                "确认上传的是有效 mp4/mov 文件（先在本地播放器打开验证）",
                "文件损坏/编码不支持时，请转码为 H.264 mp4 后重试（可用 ffmpeg -i in.mov -c:v libx264 out.mp4）",
                "检查服务端 ffmpeg 是否可执行：GET /api/health → ffmpeg_available",
                "也可跳过拆解：直接粘贴带时间轴的口播文案 + 画面特征做分析",
            ],
            http_status=422,
            details={"original_code": exc.code},
        ) from exc
    decomposition = _read_json(decomp_dir / "decomposition.json")
    if not isinstance(decomposition, dict):
        raise SkillBridgeError("DECOMPOSE_FAILED", "视频拆解未产出 decomposition.json",
                               next_steps=["确认文件是有效 mp4（可用手机拍摄的测试视频复现）", "检查 ffmpeg 是否可执行"],
                               http_status=500)
    template = _read_json(decomp_dir / "semantic_coding_template.json", {}) or {}
    suggestions = _decompose_suggestions(decomposition, template)
    frames: List[Dict[str, Any]] = []
    for index, shot in enumerate(decomposition.get("shots") or []):
        keyframe = shot.get("keyframe") or ""
        name = Path(str(keyframe)).name
        if not name:
            continue
        frames.append({
            "index": shot.get("index") or index + 1,
            "t": shot.get("start"),
            "end": shot.get("end"),
            "duration": shot.get("duration"),
            "file": name,
            "url": f"/api/decompose/{job_id}/frames/{name}",
        })
    data = {
        "job_id": job_id,
        "video_id": vid,
        "filename": paths.safe_filename(filename or video.name, "upload.mp4"),
        "duration_s": decomposition.get("duration_s"),
        "n_frames": decomposition.get("n_frames"),
        "shots": decomposition.get("shots") or [],
        "n_shots": len(decomposition.get("shots") or []),
        "segments": decomposition.get("segments") or [],
        "n_segments": len(decomposition.get("segments") or []),
        "stage_timeline": decomposition.get("stage_timeline") or [],
        "stage_stats": decomposition.get("stage_stats") or [],
        "scene_detection": decomposition.get("scene_detection") or {},
        "notes": decomposition.get("notes") or [],
        "no_transcript": bool(decomposition.get("no_transcript")),
        "transcript_provided": bool(transcript_text),
        "transcript_hint": (None if transcript_text else
                            "未提供时间轴文案：无法做四阶段对齐（segments/stage_timeline 为空）。"
                            "可在上传时附加 transcript（multipart 文本字段或 ?transcript=<urlencoded>），"
                            "或先拆解再用 /api/analyze 粘贴文案+画面特征。"),
        "frames": frames,
        "keyframes": decomposition.get("keyframes") or [],
        "auto_metrics": suggestions["auto_metrics"],
        "suggested_fields": suggestions["suggested_fields"],
        "unsuggested_fields": suggestions["unsuggested_fields"],
        "semantic_template": template,
        "mode": "video_decompose",
        "video_url": None,
        "elapsed_ms": int((time.time() - started) * 1000),
        "generated_at": _now_iso(),
    }
    data = _sanitize_obj(data)  # 不向前端泄漏本机/临时绝对路径
    _write_json(job / "result.json", {"ok": True, "data": data})
    return {"ok": True, "data": data}


def get_decompose_job(job_id: str) -> Optional[Dict[str, Any]]:
    job = paths.job_dir("decompose", job_id)
    if job is None:
        return None
    return _read_json(job / "result.json")


def decompose_frames_dir(job_id: str) -> Optional[Path]:
    job = paths.job_dir("decompose", job_id)
    if job is None:
        return None
    frames = job / "decomp" / "frames"
    return frames if frames.is_dir() else None


# ---------------------------------------------------------------------------
# 分类
# ---------------------------------------------------------------------------
def _feature_doc_from_request(request: Dict[str, Any], video_id: str = "input") -> Optional[Dict[str, Any]]:
    features_in = request.get("feature_vector") or request.get("features")
    if isinstance(features_in, dict) and "features" in features_in:
        return features_in
    if not isinstance(features_in, dict):
        return None
    features: Dict[str, Any] = {}
    for key, value in features_in.items():
        plain = _plain_value(value)
        if plain is None:
            continue
        if isinstance(value, dict) and value.get("status"):
            item = dict(value)
            item.setdefault("confidence", 1.0)
            item.setdefault("source", "agent")
            features[str(key)] = item
        else:
            features[str(key)] = {"value": plain, "status": "observed", "confidence": 1.0, "source": "agent"}
    text_keys = [k for k in features if k in {"has_transcript", "hook_type", "hook_strength", "word_count",
                                              "cta_strength", "proof_strength", "stage_completeness"}]
    return {
        "schema_version": "1.0.0",
        "video_id": video_id,
        "category_id": str(request.get("category_id") or paths.cfg("skill.category_id", "beauty_base")),
        "mode": {"text": "full" if text_keys else "none",
                 "visual": "semantic_only" if len(features) > len(text_keys) else "none"},
        "features": features,
        "quality": {"coverage": 1.0, "missing": [], "warnings": ["product_input"]},
    }


def classify(request: Dict[str, Any]) -> Dict[str, Any]:
    """K1-K6 × A/B/C 分类（优先用内置样例特征；否则用请求里的特征）。"""
    request = request if isinstance(request, dict) else {}
    sample_id = str(request.get("sample_id") or request.get("fid") or "").strip()
    job = paths.new_job_dir("classify")
    features_path: Optional[Path] = None
    base_dir: Optional[Path] = None
    if sample_id:
        base_dir = paths.SKILL_OUTPUTS_V2_DIR / sample_id
        candidate = base_dir / "04_feature_vector.json"
        if candidate.is_file():
            features_path = candidate
    if features_path is None:
        feature_doc = _feature_doc_from_request(request)
        if feature_doc is None:
            # 退化为：跑一次完整分析，直接返回其分类结果
            analysis = analyze(request)
            data = analysis["data"]
            paths.remove_tree(job)
            return {"ok": True, "data": {"class": data.get("class"), "mode": "analyze_fallback",
                                         "video_id": data.get("video_id")}}
        features_path = _write_json(job / "features.json", feature_doc)
    out_path = job / "classify.json"
    result = _run_script(
        "classify_video.py",
        ["--features", str(features_path), "--out", str(out_path), "--quiet"],
        timeout=float(paths.cfg("skill.timeout_s", DEFAULT_SKILL_TIMEOUT)),
        cwd=job,
    )
    if result["returncode"] not in (0, 3):
        _raise_from_failure(result, "classify_video.py")
    classification = _read_json(out_path)
    if not isinstance(classification, dict):
        classification = {}
    data = {
        "video_id": classification.get("video_id") or sample_id or None,
        "category_id": classification.get("category_id"),
        "mode": "builtin_feature_vector" if sample_id else "user_features",
        "class": _assemble_class(classification),
        "archetype_ranking": classification.get("ranking") or [],
        "flags": classification.get("flags") or [],
        "quality": classification.get("quality"),
        "full": classification if paths.cfg("debug", False) else None,
    }
    paths.remove_tree(job)
    return {"ok": True, "data": data}


# ---------------------------------------------------------------------------
# v2 DEI（实测指标）
# ---------------------------------------------------------------------------
def _minimal_classification(class_id: Optional[str], intent_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not class_id:
        return None
    class_id = str(class_id).strip().upper()
    if not re.fullmatch(r"K[1-6]", class_id):
        return None
    intent = str(intent_id or "B").strip().upper()
    family = intent[0] if intent and intent[0] in "ABC" else "B"
    return {
        "schema_version": "2.0",
        "archetype": {"primary": class_id, "secondary": None, "mixed": 0,
                      "calibration_scope": "calibratable" if class_id in ("K1", "K2") else "prior_only"},
        "intent": {"primary": intent[:2] if len(intent) >= 1 else "B", "family": family},
        "weight_profile": {},
        "class": {"id": class_id},
    }


def _empty_feature_doc(video_id: str) -> Dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "video_id": video_id,
        "category_id": str(paths.cfg("skill.category_id", "beauty_base")),
        "mode": {"text": "none", "visual": "none"},
        "features": {},
        "quality": {"coverage": 0.0, "missing": ["全部内容特征"], "warnings": ["indicators_only"]},
    }


def indicators(request: Dict[str, Any]) -> Dict[str, Any]:
    """提供 I1-I9 实测 → **实测口径 DEI（口径 A，Lead v1.1 裁决）**。

    - 纯实测口径：4 维仅由实测指标构成（无内容代理），DEI 按类别/全局先验权重加权；
    - 未给 class_id 时类别未知 → 用全局先验权重（DEI_global 口径，等价于样例 43 的 44.68/44.85 量级）；
    - 给 sample_id 时附 sample_reference（冻结数据包实测值）与 dei_content（内容代理口径，口径 B，仅参考）。
    """
    request = request if isinstance(request, dict) else {}
    scores, raw_groups = _normalize_indicator_input(request)
    if not scores and not raw_groups["metrics"] and not raw_groups["live_context"]:
        raise SkillBridgeError(
            "NO_INDICATORS",
            "未提供任何指标：请提供 I1-I9 百分位子分（0-100），或原始指标（video_share/platform_penetration/…）",
            next_steps=["示例：{\"indicators\": {\"I1\": 67.6, \"I2\": 13.9, \"I4\": 35.3}}",
                        "原始口径示例：{\"indicators\": {\"platform_penetration\": 0.038, \"video_exposure\": 23709}}",
                        "如需内容评估口径 DEI（口径 B），请改用 /api/analyze"],
            http_status=400,
        )
    sample_id = str(request.get("sample_id") or request.get("fid") or "").strip()
    class_id = request.get("class_id") or request.get("archetype")
    intent_id = request.get("intent_id") or request.get("intent")
    # 双标签（K1×K2 混合 0.7/0.3 + 投影封顶）：accepted forms: archetype_secondary / secondary / dual_label "K1×B1"
    secondary_id = request.get("archetype_secondary") or request.get("secondary")
    dual_label = str(request.get("dual_label") or "").strip()
    if not secondary_id and dual_label:
        parts = re.split(r"[×xX,/|·\s]+", dual_label)
        if len(parts) >= 2 and re.fullmatch(r"K[1-6]", parts[1].strip().upper()):
            secondary_id = parts[1].strip().upper()
    video_id = str(request.get("video_id") or f"measured-{datetime.now(CST).strftime('%H%M%S')}")
    score_v2 = _run_measured_score(scores, raw_groups, video_id=video_id,
                                   class_id=str(class_id) if class_id else None,
                                   intent_id=str(intent_id) if intent_id else None,
                                   secondary_id=str(secondary_id) if secondary_id else None)
    data = _assemble_v2(score_v2)
    class_block = _assemble_class({"archetype": {"primary": score_v2.get("class", {}).get("id")},
                                   "intent": {"primary": score_v2.get("class", {}).get("intent_id")}})
    flags = list(data.get("flags") or [])
    if not class_id:
        flags.append({"code": "MEASURED_GLOBAL_PRIOR", "severity": "info",
                      "message": "未指定内容类别（K1-K6），DEI 用全局先验权重（DEI_global 口径）；"
                                 "提供 class_id/intent_id 或 sample_id 可得到类别条件化权重"})
    if secondary_id:
        flags.append({"code": "DEI_DUAL_LABEL_MIXED", "severity": "info",
                      "message": "按双标签混合口径计算（0.7×primary + 0.3×secondary，|w−W_global|≤0.15 投影）"})
    data.update({
        "basis": "measured_only",
        "video_id": video_id,
        "dei_measured": data.get("dei"),
        "dei_measured_tier": data.get("tier"),
        "dei_measured_tier_label": data.get("tier_label"),
        "caliber": "measured",
        "caliber_note": data_store.CALIBER_NOTES["measured"],
        "class": class_block,
        "class_conditioned": bool(class_id),
        "flags": flags,
        "input_summary": {
            "sample_id": sample_id or None,
            "video_id": video_id,
            "indicators": sorted(scores.keys()),
            "raw_metrics": {"metrics": sorted(raw_groups["metrics"].keys()),
                            "live_context": sorted(raw_groups["live_context"].keys())},
            "source": "measured_only",
        },
        "sample_reference": None,
        "dei_content": None,
        "dei_content_tier": None,
        "next_steps": [],
        "generated_at": _now_iso(),
    })
    data["plain"] = {
        "tier_map": dict(data_store.TIER_PLAIN),
        "dei_measured_tier": data.get("tier"),
        "dei_measured_tier_plain": data_store.TIER_PLAIN.get(str(data.get("tier") or "")),
        "caliber_note": data_store.CALIBER_NOTES["measured"],
    }
    data["glossary_ids"] = ["dei", "dei_measured", "caliber", "coverage", "sensitivity", "I1", "I2",
                            "I3", "I4", "I5", "I6", "I7", "I8", "I9", "D-A", "D-B", "D-C", "D-D"]
    # sample 对照（冻结数据包 + 内容代理口径参考）
    if sample_id:
        row = data_store.find_sample(sample_id)
        if row is not None:
            matched = _sample_measure_matches(row, scores)
            data["sample_reference"] = {
                "id": row.get("id"),
                "dei_measured": row.get("dei"),
                "tier": row.get("tier"),
                "tier_label": row.get("tier_label"),
                "dims": row.get("dims"),
                "coverage": row.get("dei_coverage"),
                "indicators_match": matched,
                "source": "data/samples.json（冻结实测口径）",
            }
            content = data_store.content_dei(sample_id)
            if content:
                data["dei_content"] = content.get("dei")
                data["dei_content_tier"] = content.get("tier")
                data["dei_content_tier_label"] = content.get("tier_label")
                data["dei_content_note"] = content.get("caliber_note")
            if matched and row.get("dei") is not None:
                # 指标与冻结案例一致 → 直接采用数据包冻结实测 DEI（口径 A 权威值），
                # 避免用户再传类别/双标签时因权重口径产生 >±0.5 的偏差（QA WARN 修复）。
                data["dei"] = _round(row.get("dei"), 2)
                data["dei_measured"] = data["dei"]
                data["tier"] = row.get("tier")
                data["tier_label"] = row.get("tier_label")
                data["dei_measured_tier"] = row.get("tier")
                data["dei_measured_tier_label"] = row.get("tier_label")
                data["dei_measured_basis"] = "frozen_data_package"
                data.setdefault("flags", []).append({
                    "code": "DEI_MEASURED_FROZEN", "severity": "info",
                    "message": "指标与内置案例一致，DEI 采用冻结数据包实测值（口径 A 权威值）"})
                data["plain"]["dei_measured_tier"] = row.get("tier")
                data["plain"]["dei_measured_tier_plain"] = data_store.TIER_PLAIN.get(str(row.get("tier") or ""))
        else:
            data["sample_reference"] = {"id": sample_id, "found": False}
    next_steps = []
    if not class_id:
        next_steps.append("补充 class_id（K1-K6）与 intent_id（A/B1/B2/C）可获得类别条件化权重下的 DEI")
    if sample_id:
        next_steps.append("sample_reference 为该样例冻结实测值（口径 A），dei_content 为内容代理口径（口径 B），请勿混用")
    next_steps.append("实测 DEI 衡量真实导流效果；内容优化建议请用 /api/analyze 或 /api/narrate")
    data["next_steps"] = next_steps
    return {"ok": True, "data": _sanitize_obj(data)}


# ---------------------------------------------------------------------------
# 产品 AI 工具统一入口（product-ai 的 tool_registry 可直接调用）
# ---------------------------------------------------------------------------
TOOL_NAMES = ["analyze_copy", "decompose_video", "classify_video", "score_with_indicators",
              "list_samples", "explain_model", "get_sample"]


def tool_dispatch(name: str, args: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """执行一个内置工具，返回统一 dict（ok/code/message/next_steps/...）。"""
    args = args if isinstance(args, dict) else {}
    name = str(name or "").strip()
    try:
        if name in ("analyze_copy", "analyze"):
            return analyze(args)
        if name in ("decompose_video", "decompose"):
            transcript = args.get("transcript")
            if args.get("sample_id") and not args.get("path"):
                # 内置样例没有 mp4（数据集中原始视频不在产品包内）→ 提示改用 analyze_copy
                return {"ok": False, "code": "NO_VIDEO_FILE",
                        "message": "内置样例不含 mp4 文件；请上传视频或直接用 analyze_copy 分析文案/特征",
                        "next_steps": ["调用 analyze_copy(sample_id=...)", "或在产品视频分析页上传 mp4"]}
            video = args.get("path") or args.get("video_path") or args.get("file")
            if not video:
                return {"ok": False, "code": "MISSING_PATH", "message": "decompose_video 需要 path（mp4 文件路径）",
                        "next_steps": ["在视频分析页上传 mp4 后调用"]}
            return decompose(str(video), transcript_text=transcript, video_id=args.get("video_id"),
                             filename=args.get("filename"))
        if name in ("classify_video", "classify"):
            return classify(args)
        if name in ("score_with_indicators", "indicators", "score_v2"):
            return indicators(args)
        if name in ("list_samples", "samples"):
            listed = data_store.list_samples()
            limit = args.get("limit")
            try:
                limit = int(limit) if limit else None
            except (TypeError, ValueError):
                limit = None
            rows = listed.get("samples") or []
            slim = [{k: row.get(k) for k in ("id", "batch", "archetype", "intent", "y_share", "dei", "tier", "v1_score")}
                    for row in rows[:limit] if isinstance(row, dict)]
            return {"ok": True, "total": listed.get("total"), "samples": slim,
                    "data_source": listed.get("data_source")}
        if name in ("explain_model", "model_explain"):
            model = data_store.model_summary()
            return {"ok": True, "model": {
                "version": model.get("version"), "target": model.get("target"),
                "dimensions": model.get("dimensions"), "thresholds": model.get("thresholds"),
                "tiers": model.get("tiers"), "caveats": model.get("caveats"),
                "metric_scope": model.get("metric_scope"),
                "class_matrix_rows": len(model.get("class_matrix") or {}),
            }, "skill": {"version": paths.skill_version(), "workflow": data_store.skill_meta().get("workflow")}}
        if name in ("get_sample", "sample_detail"):
            sample = data_store.get_sample_detail(args.get("sample_id") or args.get("fid") or args.get("id"))
            if sample is None:
                return {"ok": False, "code": "SAMPLE_NOT_FOUND", "message": "样例不存在",
                        "next_steps": ["GET /api/samples 查看可用样例"]}
            return {"ok": True, "sample": sample}
        return {"ok": False, "code": "UNKNOWN_TOOL", "message": f"未知工具：{name}",
                "next_steps": [f"可用工具：{', '.join(TOOL_NAMES)}"]}
    except SkillBridgeError as exc:
        return exc.to_dict()
    except Exception as exc:  # 工具层不裸抛，避免打断 AI 对话
        return {"ok": False, "code": "TOOL_ERROR", "message": f"工具 {name} 执行失败：{exc}",
                "next_steps": ["检查输入参数", "查看 /api/health 是否 skill_available"]}
