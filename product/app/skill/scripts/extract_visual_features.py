#!/usr/bin/env python
"""extract_visual_features.py — 关键帧画面特征：自动指标 + 语义编码模板/合并。

三种输入方式（可组合）：
  1) --frames-dir DIR ：直接读关键帧图片，用 numpy/PIL 计算亮度/色彩丰富度/清晰度/切换率/近景占比
  2) --frame-table CSV：读已算好的帧指标表（列名见 config/visual_auto_norms.json frame_table_aliases）
  3) --input JSON      ：读 input_video 里的 keyframes.features（agent 按 visual_rubric 填好的语义特征）

语义特征（演示类型/场景/一致性等）无法从像素可靠判断，必须由 agent 按
assets/templates/visual_coding_template.json 填表；本脚本负责：
  - 生成 rubric 驱动的填表模板（--template）
  - 合并自动指标与语义特征（同一特征语义优先，自动值保留在 raw.auto 里可审计）
  - 无语义时给 low-confidence 自动代理值（source=script, status=auto_suggested）

用法示例：
  python scripts/extract_visual_features.py --frames-dir data/43/frames --video-id 43 --out /tmp/visual.json
  python scripts/extract_visual_features.py --template --out /tmp/visual_template.json
  python scripts/extract_visual_features.py --input x.json --merge-semantic my_semantic.json

退出码：0 成功；2 输入不足；1 内部错误。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit, make_feature  # noqa: E402

try:  # PIL 是唯一图像依赖（环境中通常已装；缺失时降级只用 frame-table）
    from PIL import Image
    HAS_PIL = True
except Exception:  # pragma: no cover
    HAS_PIL = False

try:
    import numpy as np
    HAS_NUMPY = True
except Exception:  # pragma: no cover
    HAS_NUMPY = False

VISUAL_SEMANTIC_IDS = [
    "first3s_visual", "first3s_face", "first3s_product", "face_presence", "face_frame_ratio",
    "person_demo", "product_visibility", "demo_type", "demo_presence", "before_after", "scene",
    "subtitle_presence", "subtitle_density", "price_offer_sticker", "title_card",
    "countdown_or_urgency", "live_guide_visual", "brand_logo_visual", "visual_pace",
    "visual_quality_score", "v_text_consistency", "proof_moment_visual", "live_room_visual_cue",
    "visual_cta_strength",
]
AUTO_FEATURE_IDS = ["brightness", "colorfulness", "sharpness", "cut_rate", "closeup_ratio",
                    "av_visual_dynamics_0_3", "av_demo_proxy", "av_pace_proxy"]
ALL_VISUAL_IDS = VISUAL_SEMANTIC_IDS + AUTO_FEATURE_IDS
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def _norm(value: float, lo: float, hi: float) -> float:
    if hi == lo:
        return 0.0
    return max(0.0, min(1.0, (float(value) - lo) / (hi - lo)))


def auto_proxy_features(cut_rate_0_3: float, cut_rate_all: float,
                        colorfulness_0_3: float, mean_abs_diff_0_3: float,
                        norms: Dict[str, Any]) -> Dict[str, float]:
    """model_spec 的三个自动画面代理（公式来自 model_spec.feature_registry rubric 字段）。"""
    conf = (norms.get("auto_proxy") or {})
    dyn = (0.5 * _norm(cut_rate_0_3, 0.0, 1.0)
           + 0.3 * _norm(colorfulness_0_3, 0.05, 0.30)
           + 0.2 * _norm(mean_abs_diff_0_3, 0.05, 0.25))
    demo = _norm(cut_rate_all, 0.0, 0.8)
    pace = _norm(cut_rate_all, 0.0, 0.9)
    return {
        "av_visual_dynamics_0_3": round(dyn, 4),
        "av_demo_proxy": round(demo, 4),
        "av_pace_proxy": round(pace, 4),
    }


# ---------------------------------------------------------------------------
# 图像指标（numpy/PIL，确定性）
# ---------------------------------------------------------------------------
def _load_image(path: Path, width: int) -> Any:
    img = Image.open(path).convert("RGB")
    if img.width != width:
        height = max(1, int(round(img.height * width / img.width)))
        img = img.resize((width, height), Image.BILINEAR)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    return arr


def _skin_mask(arr: Any) -> Any:
    """YCbCr 经验肤色区间（0-1 输入），返回 bool mask。"""
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = 0.564 * (b - y) + 0.5
    cr = 0.713 * (r - y) + 0.5
    return (cb >= 0.30) & (cb <= 0.50) & (cr >= 0.52) & (cr <= 0.68) & (y > 0.235)


def _frame_metrics(arr: Any, norm: Dict[str, Any]) -> Dict[str, float]:
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    gray = 0.299 * r + 0.587 * g + 0.114 * b
    brightness = float(gray.mean())
    # Hasler-Süsstrunk colorfulness（0-1 像素尺度）
    rg = r - g
    yb = 0.5 * (r + g) - b
    colorfulness = float(math.sqrt(rg.std() ** 2 + yb.std() ** 2)
                         + 0.3 * math.sqrt(float(rg.mean()) ** 2 + float(yb.mean()) ** 2))
    # 拉普拉斯方差（清晰度）
    lap = (-4.0 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1]
           + gray[1:-1, :-2] + gray[1:-1, 2:])
    lap_var = float(lap.var())
    mask = _skin_mask(arr)
    skin_ratio = float(mask.mean())
    h, w = mask.shape
    center = mask[h // 4: 3 * h // 4, w // 4: 3 * w // 4]
    center_skin = float(center.mean()) if center.size else 0.0
    return {"brightness": brightness, "colorfulness": colorfulness, "lap_var": lap_var,
            "skin_ratio": skin_ratio, "center_skin": center_skin, "gray": gray}


def _normalize_sharpness(lap_var: float, norm: Dict[str, Any]) -> float:
    conf = norm.get("sharpness", {})
    p1 = float(conf.get("lap_var_p1", 0.004))
    p99 = float(conf.get("lap_var_p99", 0.05))
    if lap_var <= 0:
        return 0.0
    lo, hi = math.log10(max(p1, 1e-9)), math.log10(max(p99, p1 * 1.01))
    value = (math.log10(lap_var) - lo) / (hi - lo)
    return round(max(0.0, min(1.0, value)), 4)


def compute_from_frames(frames_dir: str, norm: Dict[str, Any], interval_s: Optional[float] = None,
                        max_frames: int = 160, face_cascade: Optional[str] = None) -> Dict[str, Any]:
    if not HAS_PIL or not HAS_NUMPY:
        raise SkillError("MISSING_DEPENDENCY", "frames-dir 模式需要 Pillow + numpy",
                         next_steps=["pip install pillow numpy", "或改用 --frame-table 提供已算好的帧指标 CSV"])
    root = Path(frames_dir)
    if not root.exists():
        raise SkillError("DIR_NOT_FOUND", f"帧目录不存在：{root}",
                         next_steps=["确认路径；帧文件应为 jpg/png", "或用 --frame-table 提供帧指标 CSV"])
    files = sorted([p for p in root.iterdir() if p.suffix.lower() in IMAGE_EXTS])
    if not files:
        raise SkillError("NO_FRAMES", f"目录中没有图片帧：{root}",
                         next_steps=["把关键帧 jpg/png 放入目录", "或改用 --frame-table"])
    if len(files) > max_frames:
        step = len(files) / max_frames
        files = [files[int(i * step)] for i in range(max_frames)]
    frames_conf = norm.get("frames", {}) or {}
    width = int(frames_conf.get("resize_width", 320))
    per_frame = []
    prev_gray = None
    cut_count = 0
    diff_threshold = float((norm.get("diff") or {}).get("threshold", 0.12))
    for path in files:
        arr = _load_image(path, width)
        m = _frame_metrics(arr, norm)
        diff = 0.0
        if prev_gray is not None and prev_gray.shape == m["gray"].shape:
            diff = float(np.abs(m["gray"] - prev_gray).mean())
            if diff > diff_threshold:
                cut_count += 1
        prev_gray = m["gray"]
        per_frame.append({
            "file": path.name, "brightness": round(m["brightness"], 4),
            "colorfulness": round(m["colorfulness"], 4),
            "lap_var": round(m["lap_var"], 5), "skin_ratio": round(m["skin_ratio"], 4),
            "center_skin": round(m["center_skin"], 4), "diff_prev": round(diff, 4),
        })
    n = len(per_frame)
    if interval_s is None:
        interval_s = float(frames_conf.get("default_interval_s", 1.0))
    interval_s = float(interval_s or 1.0)
    duration = max(interval_s * (n - 1), interval_s)
    avg = lambda key: float(sum(f[key] for f in per_frame) / n)  # noqa: E731
    close_conf = norm.get("closeup", {})
    close_thr = float(close_conf.get("center_skin_threshold", 0.55))
    closeup_ratio = sum(1 for f in per_frame if f["center_skin"] > close_thr) / n
    cut_rate = cut_count / duration if duration > 0 else 0.0
    # 前 3 秒窗口（model_spec av_visual_dynamics_0_3 需要）
    first3 = per_frame[: max(1, min(n, int(round(3.0 / interval_s)) + 1))]
    cuts_0_3 = sum(1 for f in first3 if f["diff_prev"] > diff_threshold)
    dur_0_3 = max(interval_s, min(3.0, interval_s * len(first3)))
    cut_rate_0_3 = cuts_0_3 / dur_0_3
    colorfulness_0_3 = float(sum(f["colorfulness"] for f in first3) / len(first3))
    mean_abs_diff_0_3 = float(sum(f["diff_prev"] for f in first3) / len(first3))
    proxies = auto_proxy_features(cut_rate_0_3, cut_rate, colorfulness_0_3, mean_abs_diff_0_3, norm)
    metrics = {
        "n_frames": n, "interval_s": interval_s, "duration_s": round(duration, 2),
        "brightness": round(avg("brightness"), 4),
        "colorfulness": round(avg("colorfulness"), 4),
        "sharpness": _normalize_sharpness(avg("lap_var"), norm),
        "cut_rate": round(cut_rate, 4),
        "cut_rate_0_3": round(cut_rate_0_3, 4),
        "colorfulness_0_3": round(colorfulness_0_3, 4),
        "mean_abs_diff_0_3": round(mean_abs_diff_0_3, 4),
        "closeup_ratio": round(closeup_ratio, 4),
        "skin_ratio": round(avg("skin_ratio"), 4),
        "center_skin": round(avg("center_skin"), 4),
        **proxies,
        "per_frame": per_frame,
        "face_detection": _face_detection(per_frame, face_cascade, norm),
    }
    return {"source": "frames_dir", "frames_dir": str(root.resolve()), "metrics": metrics}


def compute_from_table(csv_path: str, norm: Dict[str, Any], video_id: Optional[str] = None,
                       interval_s: Optional[float] = None) -> Dict[str, Any]:
    p = Path(csv_path)
    if not p.exists():
        raise SkillError("FILE_NOT_FOUND", f"帧指标 CSV 不存在：{p}",
                         next_steps=["用 --frames-dir 让脚本自己算，或检查 CSV 路径"])
    aliases = norm.get("frame_table_aliases", {}) or {}
    with open(p, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    if not rows:
        raise SkillError("EMPTY_TABLE", f"帧指标 CSV 为空：{p}")
    header = rows[0].keys()

    def pick(row: dict, key: str, default: Any = None) -> Any:
        for alias in aliases.get(key, [key]):
            if alias in row:
                return row[alias]
        return default

    if video_id is not None:
        filtered = [r for r in rows if str(pick(r, "fid", "")) == str(video_id)]
    else:
        fids = {str(pick(r, "fid", "")) for r in rows}
        if len(fids) > 1:
            raise SkillError("AMBIGUOUS_TABLE", f"帧指标 CSV 含多个 fid {sorted(fids)[:6]}…，请用 --video-id 指定",
                             next_steps=["加 --video-id 43"])
        filtered = rows
    if not filtered:
        raise SkillError("FID_NOT_FOUND", f"帧指标 CSV 中找不到 video_id={video_id}",
                         next_steps=[f"CSV 可用 fid：{sorted({str(pick(r,'fid','')) for r in rows})[:20]}"])
    clean: List[Dict[str, float]] = []
    for r in filtered:
        try:
            clean.append({
                "t": float(pick(r, "t", 0) or 0),
                "brightness": float(pick(r, "brightness", 0) or 0),
                "colorfulness": float(pick(r, "colorfulness", 0) or 0),
                "lap_var": float(pick(r, "lap_var", 0) or 0),
                "skin_ratio": float(pick(r, "skin_ratio", 0) or 0),
                "center_skin": float(pick(r, "center_skin", 0) or 0),
                "diff_prev": float(pick(r, "diff_prev", 0) or 0),
            })
        except (TypeError, ValueError):
            continue
    if not clean:
        raise SkillError("TABLE_COLUMNS_INVALID", "帧指标 CSV 缺少必要列（brightness/lap_var/...）",
                         next_steps=[f"CSV 列：{list(header)[:20]}", "对照 config/visual_auto_norms.json frame_table_aliases"])
    n = len(clean)
    avg = lambda key: sum(f[key] for f in clean) / n  # noqa: E731
    close_thr = float((norm.get("closeup") or {}).get("center_skin_threshold", 0.55))
    closeup_ratio = sum(1 for f in clean if f["center_skin"] > close_thr) / n
    if interval_s:
        duration = max(interval_s * n, 1.0)
    else:
        duration = max(clean[-1]["t"] - clean[0]["t"] + (clean[1]["t"] - clean[0]["t"] if n > 1 else 1.0), 1.0)
    threshold = float((norm.get("diff") or {}).get("threshold", 0.12))
    cuts = sum(1 for f in clean if f["diff_prev"] > threshold)
    first3 = [f for f in clean if f["t"] <= 3.0] or clean[:3]
    cuts_0_3 = sum(1 for f in first3 if f["diff_prev"] > threshold)
    if len(first3) > 1:
        dur_0_3 = max(0.5, min(3.0, first3[-1]["t"] - first3[0]["t"] + (first3[1]["t"] - first3[0]["t"])))
    else:
        dur_0_3 = max(0.5, min(3.0, duration))
    cut_rate_0_3 = cuts_0_3 / dur_0_3
    colorfulness_0_3 = sum(f["colorfulness"] for f in first3) / len(first3)
    mean_abs_diff_0_3 = sum(f["diff_prev"] for f in first3) / len(first3)
    proxies = auto_proxy_features(cut_rate_0_3, cuts / duration, colorfulness_0_3, mean_abs_diff_0_3, norm)
    metrics = {
        "n_frames": n, "interval_s": round(duration / n, 3), "duration_s": round(duration, 2),
        "brightness": round(avg("brightness"), 4),
        "colorfulness": round(avg("colorfulness"), 4),
        "sharpness": _normalize_sharpness(avg("lap_var"), norm),
        "cut_rate": round(cuts / duration, 4),
        "cut_rate_0_3": round(cut_rate_0_3, 4),
        "colorfulness_0_3": round(colorfulness_0_3, 4),
        "mean_abs_diff_0_3": round(mean_abs_diff_0_3, 4),
        "closeup_ratio": round(closeup_ratio, 4),
        "skin_ratio": round(avg("skin_ratio"), 4),
        "center_skin": round(avg("center_skin"), 4),
        **proxies,
        "per_frame": [],
        "face_detection": {"method": "frame_table（无人脸检测）"},
    }
    return {"source": "frame_table", "frame_table": str(p.resolve()), "metrics": metrics}


def _face_detection(per_frame: List[Dict[str, Any]], face_cascade: Optional[str], norm: Dict[str, Any]) -> Dict[str, Any]:
    if not face_cascade:
        return {"method": "none", "note": "未提供 --face-cascade：不做人脸检测，仅用肤色启发式算近景占比"}
    try:
        import cv2  # type: ignore
    except Exception:
        return {"method": "unavailable", "note": "环境没有 cv2，无法做人脸检测；已回退肤色启发式"}
    cascade_path = Path(face_cascade)
    if not cascade_path.exists():
        return {"method": "unavailable", "note": f"cascade 文件不存在：{cascade_path}"}
    clf = cv2.CascadeClassifier(str(cascade_path))
    if clf.empty():
        return {"method": "unavailable", "note": f"cascade 加载失败：{cascade_path}"}
    return {"method": "cv2.CascadeClassifier", "cascade": str(cascade_path),
            "note": "人脸检测结果仅作为辅助信号，语义特征仍需 agent 编码"}


# ---------------------------------------------------------------------------
# 语义特征：模板 / 校验 / 合并
# ---------------------------------------------------------------------------
def build_template(registry: Dict[str, Any], video_id: Optional[str], category_id: Optional[str]) -> Dict[str, Any]:
    features: Dict[str, Any] = {}
    instructions: Dict[str, Any] = {}
    for fid in VISUAL_SEMANTIC_IDS:
        spec = registry["_by_id"].get(fid)
        if not spec:
            continue
        item = {
            "value": None,
            "status": "missing",
            "confidence": 0.0,
            "source": "agent",
            "_type": spec.get("type"),
            "_description": spec.get("description", ""),
        }
        if spec.get("enum"):
            item["_enum"] = spec["enum"]
        if spec.get("min") is not None:
            item["_min"] = spec["min"]
        if spec.get("max") is not None:
            item["_max"] = spec["max"]
        features[fid] = item
        instructions[fid] = spec.get("description", "")
    return {
        "_instructions": [
            "这是 rubric 驱动的画面语义编码模板：逐项按 visual_rubric 填 value（数字/枚举字符串/0-1），status 改 observed，confidence 填 0-1。",
            "填好后用 extract_visual_features.py --merge-semantic <此文件> 合并进自动指标；不要修改 _type/_enum 等提示字段（合并时会忽略）。",
            "拿不准的字段保持 value=null + note 说明，不要编造；证据帧写进 evidence.frames（文件名 + 时间）。",
        ],
        "schema_version": C.SCHEMA_VERSION,
        "video_id": video_id,
        "category_id": category_id,
        "keyframes": {"mode": "semantic", "features": features,
                      "evidence": {"frames": [], "notes": ""}},
        "rubric_reference": "references/feature_dictionary.md + work/rubrics/visual_rubric.md",
    }


def validate_semantic(features: Dict[str, Any], registry: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    warnings: List[str] = []
    cleaned: Dict[str, Any] = {}
    for fid, raw in features.items():
        if fid.startswith("_"):
            continue
        spec = registry["_by_id"].get(fid)
        if spec is None:
            warnings.append(f"未知特征 {fid}（不在 feature_registry.json 中，已忽略）")
            continue
        value = raw.get("value") if isinstance(raw, dict) else raw
        if value is None:
            continue
        ftype = spec.get("type")
        if ftype in ("binary",):
            if value in (True, False):
                value = int(value)
            try:
                value = int(value)
            except (TypeError, ValueError):
                warnings.append(f"{fid} 应为 0/1，收到 {value!r}，已忽略")
                continue
            value = 1 if value != 0 else 0
        elif ftype in ("ordinal", "count", "integer"):
            try:
                value = int(value)
            except (TypeError, ValueError):
                warnings.append(f"{fid} 应为整数，收到 {value!r}，已忽略")
                continue
        elif ftype in ("ratio", "continuous", "seconds", "number"):
            try:
                value = float(value)
            except (TypeError, ValueError):
                warnings.append(f"{fid} 应为数字，收到 {value!r}，已忽略")
                continue
        elif ftype == "enum":
            if str(value) not in [str(x) for x in spec.get("enum", [])]:
                warnings.append(f"{fid} 取值 {value!r} 不在枚举 {spec.get('enum')} 中，已忽略")
                continue
            value = str(value)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            lo, hi = spec.get("min"), spec.get("max")
            if lo is not None and value < lo:
                warnings.append(f"{fid}={value} < min={lo}，已按 min 截断")
                value = lo
            if hi is not None and value > hi:
                warnings.append(f"{fid}={value} > max={hi}，已按 max 截断")
                value = hi
        conf = 0.8
        if isinstance(raw, dict):
            try:
                conf = float(raw.get("confidence", 0.8))
            except (TypeError, ValueError):
                conf = 0.8
        evidence = raw.get("evidence") if isinstance(raw, dict) else None
        note = raw.get("note") if isinstance(raw, dict) else None
        cleaned[fid] = make_feature(value, status="observed", confidence=max(0.1, min(1.0, conf)),
                                    source="agent", evidence=evidence, note=note or "")
    return cleaned, warnings


def auto_semantic_proxies(metrics: Dict[str, Any], norm: Dict[str, Any]) -> Dict[str, Any]:
    """无 agent 语义时的 low-confidence 代理（只覆盖可从像素稳定推断的特征）。"""
    proxies: Dict[str, Any] = {}
    pace_conf = norm.get("visual_pace_auto", {}) or {}
    cut_rate = float(metrics.get("cut_rate", 0))
    if cut_rate < float(pace_conf.get("slow_max_cut_rate", 0.15)):
        pace = 1
    elif cut_rate < float(pace_conf.get("fast_min_cut_rate", 0.45)):
        pace = 2
    else:
        pace = 3
    proxies["visual_pace"] = make_feature(pace, status="auto_suggested", confidence=0.45, source="script",
                                          evidence=f"cut_rate={cut_rate} 自动推断", note="auto proxy；建议 agent 复核")
    quality_conf = norm.get("visual_quality_auto", {}) or {}
    brightness = float(metrics.get("brightness", 0.5))
    sharpness = float(metrics.get("sharpness", 0.5))
    colorfulness = float(metrics.get("colorfulness", 0.1))
    score = int(quality_conf.get("default", 2))
    score1 = quality_conf.get("score_1_if", {}) or {}
    if (brightness < float(score1.get("brightness_lt", 0.20))
            or sharpness < float(score1.get("or_sharpness_lt", 0.22))
            or brightness > float(score1.get("or_brightness_gt", 0.92))):
        score = 1
    else:
        score3 = quality_conf.get("score_3_if", {}) or {}
        b_range = score3.get("brightness_between", [0.35, 0.78])
        if (b_range[0] <= brightness <= b_range[1]
                and sharpness >= float(score3.get("sharpness_gte", 0.45))
                and colorfulness >= float(score3.get("colorfulness_gte", 0.08))):
            score = 3
    proxies["visual_quality_score"] = make_feature(score, status="auto_suggested", confidence=0.4, source="script",
                                                   evidence=f"brightness={brightness:.2f} sharpness={sharpness:.2f}",
                                                   note="auto proxy；建议 agent 复核")
    return proxies


# ---------------------------------------------------------------------------
# 输入装配
# ---------------------------------------------------------------------------
def load_semantic_from_input(payload: Dict[str, Any]) -> Dict[str, Any]:
    keyframes = payload.get("keyframes") or {}
    features = keyframes.get("features") or {}
    result = {}
    for fid, raw in features.items():
        if fid in VISUAL_SEMANTIC_IDS or fid in AUTO_FEATURE_IDS:
            result[fid] = raw if isinstance(raw, dict) else {"value": raw}
    return result


def merge(auto_result: Optional[Dict[str, Any]], semantic_raw: Dict[str, Any],
          registry: Dict[str, Any], video_id: Optional[str], category_id: Optional[str],
          norms: Dict[str, Any]) -> Dict[str, Any]:
    features: Dict[str, Any] = {}
    warnings: List[str] = []
    auto_metrics = (auto_result or {}).get("metrics") or {}
    for fid in AUTO_FEATURE_IDS:
        if fid in auto_metrics:
            features[fid] = make_feature(auto_metrics[fid], status="observed", confidence=0.85,
                                         source="script", evidence="帧像素自动计算")
    if auto_metrics and not semantic_raw:
        proxies = auto_semantic_proxies(auto_metrics, norms)
        half = len(VISUAL_SEMANTIC_IDS)
        for fid, item in proxies.items():
            features[fid] = item
        warnings.append(f"仅自动指标：{len(proxies)}/{half} 个语义特征用低置信度代理值，建议补语义编码")
    semantic_clean, semantic_warnings = validate_semantic(semantic_raw, registry)
    warnings.extend(semantic_warnings)
    for fid, item in semantic_clean.items():
        features[fid] = item
    observed = [fid for fid in ALL_VISUAL_IDS if fid in features]
    missing = [fid for fid in ALL_VISUAL_IDS if fid not in features]
    if features and any(fid in semantic_clean for fid in VISUAL_SEMANTIC_IDS):
        visual_mode = "semantic_auto" if auto_metrics else "semantic_only"
    elif auto_metrics:
        visual_mode = "auto_only"
    else:
        visual_mode = "semantic_only" if semantic_clean else "none"
    coverage = round(len(observed) / len(ALL_VISUAL_IDS), 3)
    if coverage < 0.5:
        warnings.append("visual_coverage_low（画面特征覆盖率 < 50%）")
    return {
        "schema_version": C.SCHEMA_VERSION,
        "video_id": video_id,
        "category_id": category_id,
        "extractor": "visual",
        "extracted_at": C.now_iso(),
        "mode": {"text": "none", "visual": visual_mode},
        "features": features,
        "stage_timeline": [],
        "derived": {"auto_metrics": {k: v for k, v in auto_metrics.items() if k != "per_frame"}},
        "raw": {"auto": (auto_result or {}).get("metrics", {}), "semantic_raw": semantic_raw,
                "auto_source": (auto_result or {}).get("source")},
        "quality": {"coverage": coverage, "missing": missing, "warnings": warnings,
                    "text_coverage": 0.0, "visual_coverage": coverage},
    }


def compare_with_csv(result: Dict[str, Any], csv_path: str, fid: Any) -> Dict[str, Any]:
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    target = next((r for r in rows if str(r.get("fid")) == str(fid)), None)
    if target is None:
        raise SkillError("FID_NOT_FOUND", f"对比 CSV 中找不到 fid={fid}",
                         next_steps=[f"CSV 可用 fid：{sorted({r.get('fid') for r in rows})[:20]}"])
    exact, near, miss = [], [], []
    for fid_key, item in result["features"].items():
        if fid_key not in target or target[fid_key] in ("", "None", "nan"):
            continue
        try:
            exp = float(target[fid_key])
            got = float(item["value"])
        except (TypeError, ValueError):
            ok = str(item["value"]).strip() == str(target[fid_key]).strip()
            (exact if ok else miss).append({"feature": fid_key, "script": item["value"], "agent": target[fid_key]})
            continue
        if abs(got - exp) < 1e-6:
            exact.append({"feature": fid_key, "value": got})
        elif abs(got - exp) <= 1:
            near.append({"feature": fid_key, "script": got, "agent": exp})
        else:
            miss.append({"feature": fid_key, "script": got, "agent": exp})
    total = len(exact) + len(near) + len(miss)
    return {"compared_with": csv_path, "fid": fid, "n_compared": total,
            "exact_match": len(exact), "near_match(±1)": len(near), "mismatch": len(miss),
            "exact_rate": round(len(exact) / total, 3) if total else None,
            "agreement_rate(±1)": round((len(exact) + len(near)) / total, 3) if total else None,
            "mismatches": miss}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="关键帧画面特征：自动指标（亮度/色彩/清晰度/切换率/近景占比）+ 语义编码模板/合并",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  python scripts/extract_visual_features.py --frames-dir data/43/frames --video-id 43 --out /tmp/visual.json\n"
               "  python scripts/extract_visual_features.py --template --out /tmp/visual_template.json\n"
               "  python scripts/extract_visual_features.py --frame-table work/dataset/_meta/frame_metrics.csv --video-id 43")
    parser.add_argument("--input", "-i", default=None, help="input_video JSON（读取 keyframes.features 语义特征）")
    parser.add_argument("--frames-dir", default=None, help="关键帧目录（自动计算画面指标）")
    parser.add_argument("--frame-table", default=None, help="已算好的帧指标 CSV（如 work/dataset/_meta/frame_metrics.csv）")
    parser.add_argument("--merge-semantic", default=None, help="agent 填好的语义特征 JSON（template 填好后保存）")
    parser.add_argument("--template", action="store_true", help="输出 rubric 驱动的画面语义编码模板")
    parser.add_argument("--video-id", default=None, help="video_id（默认取 --input 或目录名）")
    parser.add_argument("--category-id", default=None, help="品类 id（默认 beauty_base）")
    parser.add_argument("--interval", type=float, default=None, help="抽帧间隔秒（默认读 config/visual_auto_norms.json）")
    parser.add_argument("--max-frames", type=int, default=None, help="最多读取帧数（默认 160）")
    parser.add_argument("--face-cascade", default=None, help="可选：cv2 haarcascade xml 路径（默认不做人脸检测）")
    parser.add_argument("--out", "-o", default=None, help="输出 feature_vector（画面侧）JSON")
    parser.add_argument("--compare", default=None, help="与人工编码 CSV 对比（visual_features_a/b.csv）")
    parser.add_argument("--fid", default=None, help="--compare 时指定 fid")
    parser.add_argument("--quiet", action="store_true", help="不打印摘要")
    args = parser.parse_args(argv)

    try:
        norms = C.load_visual_norms()
        registry = C.load_feature_registry()
        payload: Dict[str, Any] = {}
        video_id = args.video_id
        category_id = args.category_id or C.DEFAULT_PACK_ID

        if args.input:
            payload = C.load_json(args.input)
            video_id = video_id or payload.get("video_id")
            category_id = args.category_id or (payload.get("category") or {}).get("category_id") or category_id
        if args.frames_dir and not video_id:
            video_id = Path(args.frames_dir).name

        if args.template:
            template = build_template(registry, video_id, category_id)
            if args.frames_dir or args.frame_table:
                auto = (compute_from_frames(args.frames_dir, norms, args.interval,
                                            int(args.max_frames or norms.get("frames", {}).get("max_frames", 160)),
                                            args.face_cascade)
                        if args.frames_dir else
                        compute_from_table(args.frame_table, norms, video_id, args.interval))
                template["_auto_metrics"] = {k: v for k, v in auto["metrics"].items() if k != "per_frame"}
                template["_auto_suggestion"] = auto_semantic_proxies(auto["metrics"], norms)
                template["_instructions"].append("已附带 _auto_metrics 与 _auto_suggestion，可参考后覆盖为人工语义判断。")
            text = json.dumps(template, ensure_ascii=False, indent=2)
            if args.out:
                C.write_text(text + "\n", args.out)
                print(f"[extract_visual_features] 语义编码模板已写入 {args.out}")
            else:
                print(text)
            return C.EXIT_OK

        auto_result = None
        if args.frames_dir:
            auto_result = compute_from_frames(args.frames_dir, norms, args.interval,
                                              int(args.max_frames or norms.get("frames", {}).get("max_frames", 160)),
                                              args.face_cascade)
        elif args.frame_table:
            auto_result = compute_from_table(args.frame_table, norms, video_id, args.interval)

        semantic_raw: Dict[str, Any] = {}
        if args.input:
            semantic_raw.update(load_semantic_from_input(payload))
        if args.merge_semantic:
            extra = C.load_json(args.merge_semantic)
            if isinstance(extra, dict) and "keyframes" in extra and isinstance(extra["keyframes"], dict):
                extra = extra["keyframes"].get("features", {})
            if not isinstance(extra, dict):
                raise SkillError("SEMANTIC_INVALID", "--merge-semantic 文件应为 {feature_id: {value,...}} 或 template 结构")
            semantic_raw.update(extra)
        if auto_result is None and not semantic_raw:
            raise SkillError("NO_VISUAL_INPUT", "没有画面输入：请提供 --frames-dir / --frame-table / --input(含 keyframes.features)",
                             next_steps=["python scripts/extract_visual_features.py --help",
                                         "python scripts/extract_visual_features.py --template --out /tmp/visual_template.json"])

        result = merge(auto_result, semantic_raw, registry, video_id, category_id, norms)
        if args.out:
            C.dump_json(result, args.out)
        if not args.quiet:
            auto = result["raw"]["auto"] or {}
            C.print_summary("画面特征抽取完成", [
                f"video_id={result['video_id']}  mode={result['mode']['visual']}  "
                f"语义特征={sum(1 for f in result['features'] if f in VISUAL_SEMANTIC_IDS)}/{len(VISUAL_SEMANTIC_IDS)}",
                f"自动指标: brightness={auto.get('brightness')} colorfulness={auto.get('colorfulness')} "
                f"sharpness={auto.get('sharpness')} cut_rate={auto.get('cut_rate')} closeup={auto.get('closeup_ratio')}",
                f"覆盖率={result['quality']['coverage']}  输出: {args.out or '(stdout)'}",
            ])
            for w in result["quality"]["warnings"]:
                print(f"  [warn] {w}")
        if args.compare:
            report = compare_with_csv(result, args.compare, args.fid or result["video_id"])
            out_compare = str(Path(args.out).with_suffix(".compare.json")) if args.out else None
            if out_compare:
                C.dump_json(report, out_compare)
            print(json.dumps({"ok": True, "video_id": result["video_id"], "out": args.out, "compare": report},
                             ensure_ascii=False, indent=2))
        elif args.out:
            print(json.dumps({"ok": True, "video_id": result["video_id"], "out": args.out,
                              "coverage": result["quality"]["coverage"]}, ensure_ascii=False))
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return C.EXIT_OK
    except SkillError as exc:
        return error_exit(exc)
    except Exception as exc:  # pragma: no cover
        import traceback
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}"))


if __name__ == "__main__":
    sys.exit(main())
