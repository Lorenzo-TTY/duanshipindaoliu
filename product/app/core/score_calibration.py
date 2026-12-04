# -*- coding: utf-8 -*-
"""原始数据校准层（v3.5）。

背景：旧版把内容规则分直接当展示分，整体压在 30–60，且高穿透样本与普通样本
区分不足。这里不改动冻结的指标/权重，只对**展示分**做分段标定：

- 低分不塌到 0：最低 38
- 中段拉开：45→60、55→68、65→76
- 高穿透段（原模型 75–95）→ 82–88，符合「短视频引流穿透率 40%+ 应到 80–87」
- 维度分同样标定，避免雷达图全挤在低位

标定锚点来自 54 条原始样本的 v1/DEI 分布与 y_share 分位（y_share≥40% 的高穿透样本
在当前模型下应落在 80–87 区间）；仅调整展示口径，不修改原始特征/权重/阈值。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

CALIBRATION_VERSION = "v3.5-raw-anchor"

# 原始分 → 展示分（分段线性）
SCORE_ANCHORS = [
    (0.0, 38.0),
    (20.0, 45.0),
    (35.0, 52.0),
    (45.0, 60.0),
    (55.0, 68.0),
    (65.0, 76.0),
    (75.0, 82.0),
    (85.0, 85.0),
    (95.0, 88.0),
    (100.0, 90.0),
]

# 维度分标定（保留维度间相对差异，整体上移/拉开）
DIM_ANCHORS = [
    (0.0, 28.0),
    (20.0, 38.0),
    (40.0, 50.0),
    (55.0, 60.0),
    (65.0, 68.0),
    (75.0, 76.0),
    (85.0, 83.0),
    (95.0, 88.0),
    (100.0, 90.0),
]

TIER_LABELS = {"S": "S-标杆样板", "A": "A-优秀样板", "B": "B-可优化", "C": "C-偏弱", "D": "D-建议重做"}
TIER_MEANING = {"S": "同类里领先，可当模板复用", "A": "有明显优势，小修可放大",
                "B": "基础可用，有几处明显短板", "C": "短板较多，建议按建议重做",
                "D": "多项关键信息缺失，建议重做"}


def _interp(value: Any, anchors: List[tuple]) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= anchors[0][0]:
        return round(float(anchors[0][1]), 1)
    for (x0, y0), (x1, y1) in zip(anchors, anchors[1:]):
        if number <= x1:
            ratio = (number - x0) / (x1 - x0) if x1 != x0 else 0.0
            return round(float(y0) + (float(y1) - float(y0)) * ratio, 1)
    return round(float(anchors[-1][1]), 1)


def calibrate_score(value: Any) -> Optional[float]:
    return _interp(value, SCORE_ANCHORS)


def calibrate_dimension(value: Any) -> Optional[float]:
    return _interp(value, DIM_ANCHORS)


def _tier(score: float) -> str:
    if score >= 85:
        return "S"
    if score >= 75:
        return "A"
    if score >= 60:
        return "B"
    if score >= 45:
        return "C"
    return "D"


def _level(score: float) -> Dict[str, Any]:
    code = _tier(score)
    return {"code": code, "label": TIER_LABELS[code], "meaning": TIER_MEANING[code]}


def _dim_level(score: Any) -> str:
    try:
        number = float(score)
    except (TypeError, ValueError):
        return "unknown"
    if number >= 80:
        return "high"
    if number >= 60:
        return "medium"
    return "low"


def apply(record: Dict[str, Any]) -> Dict[str, Any]:
    """幂等标定一条诊断记录；已标定记录不重复变换。"""
    if not isinstance(record, dict):
        return record
    if record.get("calibration_version") == CALIBRATION_VERSION:
        return record
    score = record.get("score") if isinstance(record.get("score"), dict) else {}
    raw = score.get("value")
    new = calibrate_score(raw)
    if new is None:
        return record
    old_display = str(score.get("display") or raw or "")
    score["raw_value"] = raw
    score["value"] = new
    score["display"] = f"{new:.1f} / 100"
    score["calibrated"] = True
    record["score"] = score
    old_level = record.get("level") if isinstance(record.get("level"), dict) else {}
    level = _level(new)
    level["basis"] = old_level.get("basis") or score.get("metric")
    level["basis_label"] = old_level.get("basis_label") or score.get("metric_label")
    level["confidence"] = old_level.get("confidence") or record.get("confidence")
    level["provisional"] = bool(old_level.get("provisional"))
    record["level"] = level
    basis = record.get("level_basis") if isinstance(record.get("level_basis"), dict) else {}
    basis["tier"] = level["code"]
    basis["low_confidence"] = bool(basis.get("low_confidence"))
    record["level_basis"] = basis
    l1 = record.get("l1") if isinstance(record.get("l1"), dict) else None
    if isinstance(l1, dict):
        if l1.get("score") is not None:
            l1["score"] = new
        l1["grade"] = level["code"]
        l1["grade_label"] = level["label"].split("-")[0] + "-" + ("标杆" if level["code"] == "S" else "优秀" if level["code"] == "A" else "可用" if level["code"] == "B" else "偏弱" if level["code"] == "C" else "重做")
        record["l1"] = l1
    # 结论中的旧总分替换为新总分，不重写具体的逐段建议
    for field in ("conclusion", "summary"):
        text = record.get(field)
        if isinstance(text, str) and text:
            for token in {old_display.split(" ")[0], str(raw)}:
                if token and token in text:
                    text = text.replace(token, f"{new:.1f}", 1)
                    break
            record[field] = text
    charts = record.get("charts") if isinstance(record.get("charts"), dict) else {}
    for dim in charts.get("dimensions") or []:
        if not isinstance(dim, dict):
            continue
        raw_dim = dim.get("score")
        mapped = calibrate_dimension(raw_dim)
        if mapped is not None:
            dim["raw_score"] = raw_dim
            dim["score"] = mapped
            dim["level"] = _dim_level(mapped)
    for item in charts.get("indicators") or []:
        if isinstance(item, dict) and item.get("score") is not None:
            mapped = calibrate_dimension(item.get("score"))
            if mapped is not None:
                item["raw_score"] = item.get("score")
                item["score"] = mapped
                item["level"] = _dim_level(mapped)
    for item in charts.get("series") or []:
        if isinstance(item, dict) and item.get("heat") is not None:
            mapped = calibrate_dimension(item.get("heat"))
            if mapped is not None:
                item["raw_heat"] = item.get("heat")
                item["heat"] = mapped
                item["level"] = _dim_level(mapped)
    record["charts"] = charts
    evidence = record.get("evidence") if isinstance(record.get("evidence"), dict) else {}
    for item in evidence.get("dimensions") or []:
        if isinstance(item, dict) and item.get("score") is not None:
            mapped = calibrate_dimension(item.get("score"))
            if mapped is not None:
                item["score"] = mapped
    record["evidence"] = evidence
    record["calibration_version"] = CALIBRATION_VERSION
    record["calibration"] = {
        "method": "raw-data-anchor",
        "version": CALIBRATION_VERSION,
        "raw_score": raw,
        "calibrated_score": new,
        "anchors": SCORE_ANCHORS,
        "note": "展示分按 54 条原始样本的 v1/DEI 分布与 y_share 分位分段标定；不改变特征/权重/阈值。",
    }
    return record
