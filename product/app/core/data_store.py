# -*- coding: utf-8 -*-
"""内置数据访问层：54 案例 / 模型规格 / 冻结指标 / skill 元数据。

数据来源优先级：
1. `deliverables/product/data/*.json`（product-data 产出的内置数据包，产品单一事实源）；
2. 数据包缺失时回退到 `app/skill/` 内的冻结样例与 config（5 个真实样例 43/47/53/31/15），
   并在响应中标记 `data_source=builtin-skill-example`（前端可显示「内置数据」徽标）。
"""
from __future__ import annotations

import json
import re
import sys
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import paths

CST = timezone(timedelta(hours=8))

_LOCK = threading.RLock()
_JSON_CACHE: Dict[str, Tuple[float, Any]] = {}
_SAMPLES_CACHE: Dict[str, Any] = {}
_SAMPLE_RAW_BY_ID: Dict[str, Dict[str, Any]] = {}
_MODEL_CACHE: Dict[str, Any] = {}
_SKILL_META_CACHE: Dict[str, Any] = {}
_FROZEN_CACHE: Dict[str, Any] = {}

# 数据包文件名候选（product-data 产出命名以架构文档 §三 为准，这里做兼容）
DATA_FILES = {
    "samples": ["samples.json"],
    "model": ["model_spec_ui.json", "model_spec_v2.json", "model_spec.json"],
    "frozen": ["frozen_metrics.json", "frozen_metrics_ui.json"],
}

DIM_IDS = ["D-A", "D-B", "D-C", "D-D"]
DIM_NAMES = {"D-A": "导流份额", "D-B": "引流效率", "D-C": "规模与承接", "D-D": "流量能力"}
DIM_PLAIN = {
    "D-A": "视频到底能带多少人进直播间（导流份额）",
    "D-B": "引来的人有多大比例真的进房（引流效率）",
    "D-C": "来的人多不多、接不接得住（规模与承接）",
    "D-D": "视频本身拿流量的能力（曝光/自然流量）",
}
TIER_LABELS = {"S": "S-标杆", "A": "A-优秀", "B": "B-合格", "C": "C-偏低", "D": "D-待优化"}
TIER_PLAIN = {"S": "标杆样板", "A": "值得投放", "B": "及格线", "C": "需要优化", "D": "建议重做"}
STAGE_PLAIN = {"S1": "开头钩子（前 3 秒）", "S2": "产品与卖点", "S3": "福利机制", "S4": "引导进房"}
CALIBER_NOTES = {
    "measured": "实测 DEI：用你提供的直播间指标（I1-I9）按冻结权重计算，衡量真实导流效果；"
                "分档阈值来自 35 条有效样本的分布（valid n=35）。",
    "content_proxy": "内容评估值：基于视频文案/画面特征 + 类别先验估算的「内容导流潜力」，"
                     "不是直播间实测数据；仅用于内容优化排序，不宣称成交预测。",
}
THRESHOLD_FALLBACK = {"S": 67.04, "A": 54.90, "B": 46.02, "C": 38.52}
FEATURED_FIDS = ["43", "47", "53", "31", "15"]

# 数据包完全缺失时的冻结数字（与交付文档一致；来源见 deliverables 01-04/08 与 skill VALIDATION_v2.md）
FROZEN_FALLBACK = {
    "model_version": "2.0.0-frozen",
    "skill_version": "2.0.0-frozen",
    "samples_total": 54,
    "samples_L1": 17,
    "dei_valid": 35,
    "e_pairwise": 0.8541,
    "e_adjacent_official": 1.0,
    "e_exact": 0.5833,
    "thresholds": dict(THRESHOLD_FALLBACK),
    "unit_tests": 48,
    "evals": 18,
    "schemas": 8,
    "_source": "backend-frozen-fallback",
}


# ---------------------------------------------------------------------------
# JSON 读取（按 mtime 缓存，避免每次请求重复读盘）
# ---------------------------------------------------------------------------
def _load_json(path: Path) -> Optional[Any]:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    key = str(path)
    with _LOCK:
        cached = _JSON_CACHE.get(key)
        if cached and cached[0] == mtime:
            return cached[1]
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    with _LOCK:
        _JSON_CACHE[key] = (mtime, data)
    return data


def _data_file(kind: str) -> Optional[Path]:
    for name in DATA_FILES.get(kind, []):
        candidate = paths.DATA_DIR / name
        if candidate.is_file():
            return candidate
    return None


def _first(mapping: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(mapping, dict):
        return default
    for key in keys:
        if key in mapping and mapping[key] is not None and mapping[key] != "":
            return mapping[key]
    return default


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _round(value: Any, digits: int = 2) -> Optional[float]:
    number = _num(value)
    return None if number is None else round(number, digits)


def _norm_dim_id(key: Any) -> Optional[str]:
    text = str(key or "").strip()
    if text in DIM_IDS:
        return text
    low = text.lower().replace("_", "-")
    aliases = {"da": "D-A", "db": "D-B", "dc": "D-C", "dd": "D-D",
               "d-a": "D-A", "d-b": "D-B", "d-c": "D-C", "d-d": "D-D",
               "share": "D-A", "efficiency": "D-B", "scale": "D-C", "traffic": "D-D"}
    return aliases.get(low)


def _normalize_dims(value: Any) -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {dim: None for dim in DIM_IDS}
    if isinstance(value, dict):
        for key, item in value.items():
            dim = _norm_dim_id(key)
            if not dim:
                continue
            out[dim] = _num(item.get("score") if isinstance(item, dict) else item)
    elif isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            dim = _norm_dim_id(_first(item, "id", "dimension", "dim_id"))
            if dim:
                out[dim] = _num(_first(item, "score", "value"))
    return {dim: (round(v, 2) if v is not None else None) for dim, v in out.items()}


def _norm_class(value: Any) -> Tuple[Optional[str], Optional[str]]:
    """从各种字段形态里取 (code, label)。"""
    if isinstance(value, dict):
        code = _first(value, "primary", "id", "code", "class_id", "archetype")
        label = _first(value, "primary_label", "label", "name")
        return (str(code) if code else None, str(label) if label else None)
    if isinstance(value, str) and value.strip():
        return value.strip(), None
    return None, None


def _norm_intent(value: Any) -> Tuple[Optional[str], Optional[str]]:
    if isinstance(value, dict):
        code = _first(value, "primary", "id", "code", "intent", "family")
        label = _first(value, "label", "name", "intent_label")
        return (str(code) if code else None, str(label) if label else None)
    if isinstance(value, str) and value.strip():
        return value.strip(), None
    return None, None


# ---------------------------------------------------------------------------
# 案例（54 样本）
# ---------------------------------------------------------------------------
def _normalize_sample(raw: Dict[str, Any]) -> Dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    fid = _first(raw, "id", "fid", "video_id", "sample_id", "case_id")
    archetype, archetype_label = _norm_class(_first(raw, "archetype", "archetype_id", "class", "content_type"))
    intent, intent_label = _norm_intent(_first(raw, "intent", "intent_id"))
    if isinstance(archetype, str) and "|" in archetype:
        archetype = archetype.split("|")[0]
    if isinstance(intent, str) and "|" in intent:
        intent = intent.split("|")[-1]
    dei = _num(_first(raw, "dei", "DEI", "dei_score", "DEI_score"))
    v1 = _num(_first(raw, "v1_score", "score_v1", "v1", "content_score"))
    sample = {
        "id": str(fid) if fid is not None else "",
        "fid": str(fid) if fid is not None else "",
        "batch": _first(raw, "batch", "batch_id", "批"),
        "brand": _first(raw, "brand", "brand_name"),
        "subcategory": _first(raw, "subcategory", "product_type", "category"),
        "duration_s": _round(_first(raw, "duration_s", "duration", "时长")),
        "archetype": archetype,
        "archetype_label": archetype_label or _first(raw, "archetype_label"),
        "archetype_secondary": _first(raw, "archetype_secondary", "secondary"),
        "archetype_model": _first(raw, "archetype_model"),
        "archetype_model_label": _first(raw, "archetype_model_label"),
        "intent": intent,
        "intent_label": intent_label or _first(raw, "intent_label"),
        "intent_model": _first(raw, "intent_model"),
        "intent_model_label": _first(raw, "intent_model_label"),
        "intent_group": _first(raw, "intent_group"),
        "dual_label": _first(raw, "dual_label"),
        "y_share": _round(_first(raw, "y_share", "Y", "y", "y_value"), 4),
        "y_share_pct": _first(raw, "y_share_pct"),
        "y_metric": _first(raw, "y_metric"),
        "y_metric_label": _first(raw, "y_metric_label"),
        "y_share_label": _first(raw, "y_share_label"),
        "y_share_conf": _first(raw, "y_share_conf", "y_conf"),
        "dei": _round(dei, 2),
        "dei_global": _round(_first(raw, "dei_global", "DEI_global"), 2),
        "dei_coverage": _num(_first(raw, "dei_coverage", "coverage")),
        "dei_valid": _first(raw, "dei_valid"),
        "tier": _first(raw, "tier", "dei_tier", "DEI_tier"),
        "tier_label": _first(raw, "tier_label", "dei_tier_label"),
        "dims": _normalize_dims(_first(raw, "dims", "dimensions", "dimension_scores", "dim_scores")),
        "v1_score": _round(v1, 2),
        "v1_tier": _first(raw, "v1_tier", "tier_v1", "grade"),
        "e_group": _first(raw, "e_group", "y_group"),
        "train_set": _first(raw, "train_set", "in_train"),
        "data_grade": _first(raw, "data_grade", "usability_grade"),
        "data_grade_label": _first(raw, "data_grade_label"),
        "frame_count": _first(raw, "frame_count"),
        "featured": _first(raw, "featured", default=False),
        "indicators": _first(raw, "indicators", "indicator_scores", "I"),
        "source": _first(raw, "source", "data_source", default="data/samples.json"),
    }
    if not sample["tier"] and sample["dei"] is not None:
        sample["tier"] = _tier_of(sample["dei"])
    if not sample["tier_label"] and sample["tier"] in TIER_LABELS:
        sample["tier_label"] = TIER_LABELS[sample["tier"]]
    # 双口径（Lead v1.1 裁决）：dei=实测口径；featured 5 条另有内容代理口径 dei_content
    raw_measured = _num(_first(raw, "dei_measured"))
    if raw_measured is not None:
        sample["dei_measured"] = round(raw_measured, 2)
        sample["dei"] = sample["dei_measured"]
        raw_measured_tier = _first(raw, "dei_measured_tier", "dei_tier")
        if raw_measured_tier:
            sample["tier"] = raw_measured_tier
            sample["tier_label"] = _first(raw, "dei_measured_tier_label", "dei_tier_label") or TIER_LABELS.get(str(raw_measured_tier))
    if sample.get("dei_measured") is None:
        sample["dei_measured"] = sample["dei"]
    sample["dei_measured_tier"] = sample.get("tier")
    sample["dei_measured_tier_label"] = sample.get("tier_label")
    sample["caliber"] = "measured"
    sample["caliber_note"] = CALIBER_NOTES["measured"]
    sample["tier_plain"] = TIER_PLAIN.get(str(sample.get("tier") or ""))
    raw_content = _num(_first(raw, "dei_content"))
    if raw_content is not None:
        sample["dei_content"] = round(raw_content, 2)
        sample["dei_content_tier"] = _first(raw, "dei_content_tier")
        sample["dei_content_tier_label"] = _first(raw, "dei_content_tier_label") or TIER_LABELS.get(
            str(sample.get("dei_content_tier") or ""))
    else:
        content = _featured_content_dei().get(str(sample["id"]))
        if content:
            sample["dei_content"] = content.get("dei")
            sample["dei_content_tier"] = content.get("tier")
            sample["dei_content_tier_label"] = content.get("tier_label")
    return sample


def _tier_of(dei: Optional[float]) -> str:
    if dei is None:
        return "NA"
    thresholds = {k: float(v) for k, v in (frozen_metrics().get("thresholds") or THRESHOLD_FALLBACK).items()}
    if dei >= thresholds.get("S", 67.04):
        return "S"
    if dei >= thresholds.get("A", 54.90):
        return "A"
    if dei >= thresholds.get("B", 46.02):
        return "B"
    if dei >= thresholds.get("C", 38.52):
        return "C"
    return "D"


def plain_tier(tier: Optional[str]) -> Optional[str]:
    return TIER_PLAIN.get(str(tier or ""))


def _median(values: List[float]) -> Optional[float]:
    data = sorted(float(v) for v in values if isinstance(v, (int, float)))
    if not data:
        return None
    mid = len(data) // 2
    if len(data) % 2:
        return round(data[mid], 2)
    return round((data[mid - 1] + data[mid]) / 2, 2)


def _percentile(values: List[float], pct: float) -> Optional[float]:
    data = sorted(float(v) for v in values if isinstance(v, (int, float)))
    if not data:
        return None
    if len(data) == 1:
        return round(data[0], 2)
    pos = (len(data) - 1) * max(0.0, min(1.0, pct))
    low = int(pos)
    high = min(low + 1, len(data) - 1)
    frac = pos - low
    return round(data[low] * (1 - frac) + data[high] * frac, 2)


_CONTENT_DEI_CACHE: Dict[str, Any] = {}


def _featured_content_dei() -> Dict[str, Dict[str, Any]]:
    """5 个 featured 样例的「内容代理口径」DEI（skill examples/outputs_v2，口径 B）。"""
    with _LOCK:
        if _CONTENT_DEI_CACHE:
            return _CONTENT_DEI_CACHE
    result: Dict[str, Dict[str, Any]] = {}
    for fid in FEATURED_FIDS:
        score_v2 = _load_json(paths.SKILL_OUTPUTS_V2_DIR / fid / "08_score_v2.json")
        if not isinstance(score_v2, dict):
            continue
        dei = score_v2.get("dei") or {}
        if dei.get("score") is None:
            continue
        result[fid] = {
            "dei": _round(dei.get("score"), 2),
            "tier": dei.get("tier"),
            "tier_label": dei.get("tier_label") or TIER_LABELS.get(str(dei.get("tier"))),
            "coverage": dei.get("coverage"),
            "caliber": "content_proxy",
            "caliber_note": CALIBER_NOTES["content_proxy"],
        }
    with _LOCK:
        _CONTENT_DEI_CACHE.update(result)
    return _CONTENT_DEI_CACHE


def content_dei(fid: Any) -> Optional[Dict[str, Any]]:
    return _featured_content_dei().get(str(fid or ""))


def benchmark(archetype: Optional[str] = None, intent: Optional[str] = None,
              dims: Optional[Dict[str, Any]] = None,
              v1_score: Optional[float] = None,
              dei_measured: Optional[float] = None) -> Dict[str, Any]:
    """同类基准：实测 DEI / v1 内容分 / 4 维分的中位数与高分组对照（口径 A）。

    用于前端 L1「关键数字对照同类基准」；分析页若主分是内容代理口径，请与 dei_content 分开展示。
    """
    samples = [s for s in list_samples().get("samples", []) if s.get("id")]
    valid = [s for s in samples if s.get("dei") is not None]
    cohort = [s for s in valid if s.get("archetype") == archetype] if archetype else list(valid)
    scope = "archetype" if archetype else "all"
    if intent:
        narrowed = [s for s in cohort if s.get("intent") == intent]
        if len(narrowed) >= 5:
            cohort = narrowed
            scope = "archetype_intent"
    if len(cohort) < 5:
        cohort = list(valid)
        scope = "all"
    if not cohort:
        return {"available": False, "cohort_n": 0, "note": "内置案例不足，暂无同类基准"}

    def _stats(key: str) -> Dict[str, Optional[float]]:
        values = [s.get(key) for s in cohort if isinstance(s.get(key), (int, float))]
        if not values:
            return {"median": None, "p25": None, "p75": None}
        sorted_vals = sorted(float(v) for v in values)
        q75 = _percentile(sorted_vals, 0.75) or sorted_vals[-1]
        top_vals = [float(v) for v in values if float(v) >= q75]
        return {
            "median": _median(values),
            "p25": _percentile(values, 0.25),
            "p75": _percentile(values, 0.75),
            "top_quartile_median": _median(top_vals) if top_vals else None,
        }

    dims_median: Dict[str, Optional[float]] = {}
    dims_top: Dict[str, Optional[float]] = {}
    for dim in DIM_IDS:
        values = [s["dims"].get(dim) for s in cohort
                  if isinstance(s.get("dims"), dict) and isinstance(s["dims"].get(dim), (int, float))]
        if values:
            sorted_vals = sorted(float(v) for v in values)
            q75 = _percentile(sorted_vals, 0.75) or sorted_vals[-1]
            dims_median[dim] = _median(values)
            dims_top[dim] = _median([float(v) for v in values if float(v) >= q75])
        else:
            dims_median[dim] = None
            dims_top[dim] = None
    tier_counts: Dict[str, int] = {}
    for sample in cohort:
        tier = str(sample.get("tier") or "NA")
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
    archetype_label = next((s.get("archetype_label") for s in cohort if s.get("archetype") == archetype), None)
    cohort_label = f"{archetype or ''}{('·' + archetype_label) if archetype_label else ''} 同类"
    if scope == "all":
        cohort_label = "全部 54 案例"
    elif scope == "archetype_intent":
        intent_label = next((s.get("intent_label") for s in cohort if s.get("intent") == intent), None)
        cohort_label += f"·{intent or ''}{(' ' + intent_label) if intent_label else ''}"
    return {
        "available": True,
        "cohort": {"label": cohort_label, "scope": scope, "n": len(cohort),
                   "archetype": archetype, "intent": intent},
        "caliber": "measured",
        "caliber_note": CALIBER_NOTES["measured"],
        "dei_measured": _stats("dei"),
        "v1_score": _stats("v1_score"),
        "dims_median": dims_median,
        "dims_top_quartile_median": dims_top,
        "tier_distribution": tier_counts,
        "your": {"dei_measured": _round(dei_measured, 2), "v1_score": _round(v1_score, 2),
                 "dims": {dim: _round((dims or {}).get(dim), 2) for dim in DIM_IDS}},
        "note": "基准均为口径 A（实测 DEI / v1 内容分），来自 data/samples.json；内容代理口径（口径 B）不可与基准直接比较。",
    }


def _builtin_example_fids() -> List[str]:
    fids = []
    for path in sorted(paths.SKILL_EXAMPLES_DIR.glob("example_input_*.json")):
        fid = path.stem.replace("example_input_", "").strip()
        if fid:
            fids.append(fid)
    return fids


def _builtin_sample(fid: str) -> Optional[Dict[str, Any]]:
    """用内置 skill 的冻结样例输出还原一条案例（数据包缺失时的降级来源）。"""
    input_path = paths.SKILL_EXAMPLES_DIR / f"example_input_{fid}.json"
    if not input_path.is_file():
        return None
    payload = _load_json(input_path) or {}
    v2_dir = paths.SKILL_OUTPUTS_V2_DIR / fid
    v1_dir = paths.SKILL_OUTPUTS_V1_DIR / fid
    score_v2 = _load_json(v2_dir / "08_score_v2.json") or {}
    classify = _load_json(v2_dir / "07_classify.json") or {}
    score_v1 = _load_json(v1_dir / "05_score_result.json") or {}
    dei = (score_v2.get("dei") or {}) if isinstance(score_v2, dict) else {}
    overall = (score_v1.get("overall") or {}) if isinstance(score_v1, dict) else {}
    archetype = (classify.get("archetype") or {}) if isinstance(classify, dict) else {}
    intent = (classify.get("intent") or {}) if isinstance(classify, dict) else {}
    meta = payload.get("meta") or {}
    reference = meta.get("reference") or {}
    category = payload.get("category") or {}
    raw = {
        "id": fid,
        "fid": fid,
        "batch": meta.get("dataset"),
        "brand": category.get("brand"),
        "subcategory": category.get("subcategory"),
        "duration_s": payload.get("duration_s"),
        "archetype": archetype.get("primary"),
        "archetype_label": archetype.get("primary_label"),
        "archetype_secondary": archetype.get("secondary"),
        "intent": intent.get("primary"),
        "intent_label": intent.get("label"),
        "dual_label": archetype.get("dual_label"),
        "y_share": reference.get("y_share"),
        "dei": dei.get("score"),
        "dei_global": dei.get("global_prior_dei"),
        "dei_coverage": dei.get("coverage"),
        "tier": dei.get("tier"),
        "tier_label": dei.get("tier_label"),
        "dims": {d.get("id"): d.get("score") for d in score_v2.get("dimensions") or []},
        "v1_score": overall.get("score"),
        "v1_tier": overall.get("grade"),
        "e_group": reference.get("e_group"),
        "source": "builtin-skill-example",
    }
    sample = _normalize_sample(raw)
    if sample.get("dei") is None and reference.get("modeler_score") is not None:
        sample["v1_score"] = sample["v1_score"] or _round(reference.get("modeler_score"))
    return sample


def list_samples(force: bool = False) -> Dict[str, Any]:
    with _LOCK:
        if _SAMPLES_CACHE and not force:
            return _SAMPLES_CACHE
    data_path = _data_file("samples")
    notice = None
    samples: List[Dict[str, Any]] = []
    source = "builtin-skill-example"
    if data_path is not None:
        raw = _load_json(data_path)
        rows: Any = raw
        if isinstance(raw, dict):
            for key in ("samples", "data", "items", "cases", "records"):
                if isinstance(raw.get(key), list):
                    rows = raw[key]
                    break
        if isinstance(rows, list):
            raw_by_id: Dict[str, Dict[str, Any]] = {}
            samples = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                normalized = _normalize_sample(row)
                if not normalized["id"]:
                    continue
                samples.append(normalized)
                raw_by_id[normalized["id"]] = row
            source = f"data/{data_path.name}"
            expected_total = _num(_first(raw, "total", "count")) if isinstance(raw, dict) else None
            if expected_total and len(samples) < expected_total:
                notice = f"数据包声明 {int(expected_total)} 条，实际解析 {len(samples)} 条"
            with _LOCK:
                _SAMPLE_RAW_BY_ID.clear()
                _SAMPLE_RAW_BY_ID.update(raw_by_id)
    if not samples:
        for fid in _builtin_example_fids():
            builtin = _builtin_sample(fid)
            if builtin:
                samples.append(builtin)
        source = "builtin-skill-example"
        notice = "内置数据包 data/samples.json 缺失，已降级使用 app/skill 内置 5 个冻结样例"
    result = {
        "total": len(samples),
        "samples": samples,
        "data_source": source,
        "notice": notice,
        "batches": sorted({str(s.get("batch")) for s in samples if s.get("batch")}),
    }
    if data_path is not None:
        raw_meta = _load_json(data_path) or {}
        if isinstance(raw_meta, dict):
            result["model_version"] = raw_meta.get("model_version")
            result["data_version"] = raw_meta.get("data_version")
            result["counts"] = raw_meta.get("counts") or {}
            result["caliber"] = raw_meta.get("caliber") or {}
            result["thresholds"] = raw_meta.get("thresholds") or {}
            result["path_base_note"] = raw_meta.get("path_base_note")
    with _LOCK:
        _SAMPLES_CACHE.clear()
        _SAMPLES_CACHE.update(result)
    return result


def find_sample(fid: Any) -> Optional[Dict[str, Any]]:
    wanted = str(fid or "").strip()
    if not wanted:
        return None
    for sample in list_samples().get("samples", []):
        if str(sample.get("id")) == wanted:
            return sample
    # 兜底：数据包可能只覆盖部分 fid，尝试直接从内置样例还原
    return _builtin_sample(wanted)


# ---------------------------------------------------------------------------
# 案例详情（特征 / 拆解 / 建议 / 报告链接）
# ---------------------------------------------------------------------------
def _features_from_doc(doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    features = (doc or {}).get("features") or {}
    out = {}
    for key, item in features.items():
        if not isinstance(item, dict):
            continue
        out[key] = {
            "value": item.get("value"),
            "status": item.get("status"),
            "confidence": item.get("confidence"),
            "source": item.get("source"),
        }
        if item.get("evidence"):
            out[key]["evidence"] = item.get("evidence")
    return out


def _builtin_sample_detail(fid: str) -> Optional[Dict[str, Any]]:
    input_path = paths.SKILL_EXAMPLES_DIR / f"example_input_{fid}.json"
    if not input_path.is_file():
        return None
    payload = _load_json(input_path) or {}
    v2_dir = paths.SKILL_OUTPUTS_V2_DIR / fid
    v1_dir = paths.SKILL_OUTPUTS_V1_DIR / fid
    text_doc = _load_json(v2_dir / "02_text_features.json")
    visual_doc = _load_json(v2_dir / "03_visual_features.json")
    classify = _load_json(v2_dir / "07_classify.json") or {}
    score_v2 = _load_json(v2_dir / "08_score_v2.json") or {}
    advice_v2 = _load_json(v2_dir / "09_advice_v2.json") or {}
    score_v1 = _load_json(v1_dir / "05_score_result.json") or {}
    advice_v1 = _load_json(v1_dir / "06_advice.json") or {}
    report_md = ""
    report_md_path = v2_dir / "report.md"
    if report_md_path.is_file():
        try:
            report_md = report_md_path.read_text(encoding="utf-8")
        except OSError:
            report_md = ""
    advice_items = advice_v2.get("items") or advice_v1.get("items") or []
    engine = "v2" if (score_v2.get("dei") or {}).get("score") is not None else "v1"
    if engine == "v1":
        advice_items = advice_v1.get("items") or advice_items
    archetype = classify.get("archetype") or {}
    intent = classify.get("intent") or {}
    detail = {
        "id": fid,
        "features": {
            "text": _features_from_doc(text_doc),
            "visual": _features_from_doc(visual_doc),
            "transcript": (payload.get("transcript") or {}).get("segments") or [],
            "duration_s": payload.get("duration_s"),
            "stage_timeline": (text_doc or {}).get("stage_timeline") or [],
            "quality": (text_doc or {}).get("quality"),
            "coded_features": (payload.get("transcript") or {}).get("coded_features") or {},
            "visual_input": (payload.get("keyframes") or {}).get("features") or {},
            "live_context": payload.get("live_context") or {},
            "indicator_scores": payload.get("indicator_scores") or {},
        },
        "decomposition": {
            "stage_timeline": (text_doc or {}).get("stage_timeline") or [],
            "segments": (payload.get("transcript") or {}).get("segments") or [],
            "note": "内置样例仅含文案时间轴（不含 mp4）；上传视频可得到镜头/关键帧级拆解",
        },
        "class": {
            "archetype": {
                "id": archetype.get("primary"),
                "label": archetype.get("primary_label"),
                "secondary": archetype.get("secondary"),
                "confidence": archetype.get("confidence"),
                "status": archetype.get("status"),
                "mix": archetype.get("label_weights"),
                "evidence": (archetype.get("evidence") or [])[:6],
            },
            "intent": {
                "id": intent.get("primary"),
                "label": intent.get("label"),
                "confidence": intent.get("confidence"),
                "evidence": (intent.get("evidence") or [])[:6],
            },
        },
        "v1": {
            "score": (score_v1.get("overall") or {}).get("score"),
            "grade": (score_v1.get("overall") or {}).get("grade"),
            "grade_label": (score_v1.get("overall") or {}).get("grade_label"),
            "dimensions": [
                {"id": d.get("id"), "name": d.get("name"), "score": d.get("score"),
                 "weight": d.get("weight"), "coverage": d.get("coverage")}
                for d in (score_v1.get("dimensions") or [])
            ],
        },
        "v2": {
            "dei": (score_v2.get("dei") or {}).get("score"),
            "tier": (score_v2.get("dei") or {}).get("tier"),
            "tier_label": (score_v2.get("dei") or {}).get("tier_label"),
            "coverage": (score_v2.get("dei") or {}).get("coverage"),
            "weights": (score_v2.get("dei") or {}).get("weights"),
            "sensitivity": (score_v2.get("dei") or {}).get("sensitivity"),
            "dimensions": [
                {"id": d.get("id"), "name": d.get("name"), "score": d.get("score"),
                 "source": d.get("source"), "measured": d.get("measured"), "proxy": d.get("proxy")}
                for d in (score_v2.get("dimensions") or [])
            ],
            "indicators": score_v2.get("indicators") or [],
            "confidence": score_v2.get("confidence"),
            "flags": score_v2.get("flags") or [],
        },
        "advice": {
            "engine": engine,
            "items": advice_items,
            "summary": advice_v2.get("summary") if engine == "v2" else advice_v1.get("summary"),
            "disclaimers": advice_v2.get("disclaimers") or advice_v1.get("disclaimers") or [],
        },
        "report_url": f"/api/samples/{fid}/report",
        "report_md": report_md,
        "report_html_available": (v2_dir / "report.html").is_file(),
        "data_source": "builtin-skill-example",
    }
    # 数据包里的案例素材（封面/关键帧）如果存在则挂上访问地址
    asset_dir = paths.DATA_ASSETS_DIR / f"case_{fid}"
    if asset_dir.is_dir():
        files = sorted(p.name for p in asset_dir.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
        detail["assets"] = {
            "cover_url": f"/data/assets/case_{fid}/{files[0]}" if files else None,
            "frames": [f"/data/assets/case_{fid}/{name}" for name in files],
        }
    return detail


def get_sample_detail(fid: Any) -> Optional[Dict[str, Any]]:
    sample = find_sample(fid)
    if sample is None:
        return None
    detail: Dict[str, Any] = dict(sample)
    detail.pop("source", None)
    detail["report_url"] = f"/api/samples/{sample['id']}/report"
    # 1) 数据包内该案例的完整字段（features/stage_timeline/indicators/… 直接透传，避免前端拿不到）
    raw_row = _SAMPLE_RAW_BY_ID.get(str(sample["id"]))
    if isinstance(raw_row, dict):
        for key in ("features", "stage_timeline", "indicators", "dims", "dim_cov", "w",
                    "data_flags", "usability_grade", "data_grade", "data_grade_label",
                    "featured", "detail_url", "report_url", "frame_count",
                    "archetype_model", "archetype_model_label", "intent_model", "intent_model_label",
                    "dei_measured", "dei_measured_tier", "dei_content", "dei_content_tier",
                    "caliber", "caliber_note", "y_share_source", "y_share_pct",
                    "y_metric", "y_metric_label", "y_share_label"):
            if key in raw_row and key not in detail:
                detail[key] = raw_row[key]
    # 2) 内置 skill 冻结样例补全（class/v1/v2/advice/report_md/双口径等）
    builtin = _builtin_sample_detail(str(sample["id"]))
    if builtin:
        for key in ("features", "decomposition", "class", "v1", "v2", "advice", "report_md",
                    "report_html_available", "data_source"):
            if key not in detail or detail.get(key) in (None, {}, [], ""):
                detail[key] = builtin.get(key)
        detail["report_url"] = builtin.get("report_url") or detail["report_url"]
        if builtin.get("assets"):
            detail["assets"] = builtin["assets"]
    # 3) 数据包案例素材（封面/关键帧/报告 HTML）
    asset_dir = paths.DATA_ASSETS_DIR / f"case_{sample['id']}"
    if asset_dir.is_dir():
        images = sorted(p.name for p in asset_dir.iterdir()
                        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
        cover = next((name for name in images if name.lower().startswith("cover")), images[0] if images else None)
        detail["assets"] = {
            "cover_url": f"/data/assets/case_{sample['id']}/{cover}" if cover else None,
            "frames": [f"/data/assets/case_{sample['id']}/{name}" for name in images],
            "report_html_url": (f"/data/assets/case_{sample['id']}/report.html"
                                if (asset_dir / "report.html").is_file() else None),
            "report_md_url": (f"/data/assets/case_{sample['id']}/report.md"
                              if (asset_dir / "report.md").is_file() else None),
        }
    data_path = _data_file("samples")
    if data_path is not None:
        detail.setdefault("data_source", f"data/{data_path.name}")
    return detail


def sample_report(fid: Any) -> Optional[Dict[str, str]]:
    """返回案例 HTML/Markdown 报告（内置样例直接读冻结产物；否则现场跑一次分析）。"""
    wanted = str(fid or "").strip()
    if not wanted:
        return None
    for base in (paths.SKILL_OUTPUTS_V2_DIR, paths.SKILL_OUTPUTS_V1_DIR):
        html_path = base / wanted / "report.html"
        md_path = base / wanted / "report.md"
        if html_path.is_file() or md_path.is_file():
            html = ""
            md = ""
            try:
                if html_path.is_file():
                    html = html_path.read_text(encoding="utf-8")
                if md_path.is_file():
                    md = md_path.read_text(encoding="utf-8")
            except OSError:
                continue
            return {"html": html, "md": md, "source": f"app/skill/examples/.../{wanted}"}
    if find_sample(wanted) is None:
        return None
    from . import skill_bridge  # 延迟导入，避免循环依赖

    try:
        result = skill_bridge.analyze({"sample_id": wanted})
    except skill_bridge.SkillBridgeError:
        return None
    data = result.get("data") or result
    return {"html": data.get("report_html") or "", "md": data.get("report_md") or "",
            "source": "generated"}


# ---------------------------------------------------------------------------
# 模型规格（UI 摘要）
# ---------------------------------------------------------------------------
def _normalize_model(raw: Any) -> Dict[str, Any]:
    """把数据包 / model_spec_v2 / 内置 config 归一成 UI 需要的稳定结构。"""
    if not isinstance(raw, dict):
        return {}
    model: Dict[str, Any] = {
        "model_id": _first(raw, "model_id", "name", "id"),
        "version": _first(raw, "model_version", "version"),
        "status": _first(raw, "status", "calibration_status"),
        "target": _first(raw, "target"),
        "formula": _first(raw, "formula"),
        "dimensions": [],
        "weights": {},
        "thresholds": {},
        "tiers": [],
        "class_matrix": {},
        "caveats": _first(raw, "caveats", default=[]),
        "metric_scope": _first(raw, "metric_scope", default={}),
        "validation": _first(raw, "validation", default={}),
        "content_factors": _first(raw, "content_factors", default=[]),
        "sensitivity": {},
        "indicator_weights": {},
    }
    dei = raw.get("dei") if isinstance(raw.get("dei"), dict) else {}
    thresholds_raw = raw.get("thresholds") if isinstance(raw.get("thresholds"), dict) else {}
    weights_raw = raw.get("weights") if isinstance(raw.get("weights"), dict) else {}
    # thresholds：兼容 {"S":..} / {"dei":{"S":..}} / {"frozen_recomputed":{t_SA..}} / dei.tier_thresholds
    threshold_sources: List[Dict[str, Any]] = []
    for candidate in (
        thresholds_raw.get("dei") if isinstance(thresholds_raw.get("dei"), dict) else None,
        (weights_raw.get("thresholds") or {}).get("dei")
        if isinstance(weights_raw.get("thresholds"), dict)
        and isinstance((weights_raw.get("thresholds") or {}).get("dei"), dict) else None,
        dei.get("tier_thresholds") if isinstance(dei.get("tier_thresholds"), dict) else None,
        thresholds_raw if thresholds_raw else None,
        dei if dei else None,
        thresholds_raw.get("frozen_recomputed") if isinstance(thresholds_raw.get("frozen_recomputed"), dict) else None,
        dei.get("frozen_recomputed") if isinstance(dei.get("frozen_recomputed"), dict) else None,
    ):
        if isinstance(candidate, dict):
            threshold_sources.append(candidate)
    for source in threshold_sources:
        plain = {k: _num(source.get(k)) for k in ("S", "A", "B", "C") if _num(source.get(k)) is not None}
        if len(plain) == 4:
            model["thresholds"] = {k: round(v, 2) for k, v in plain.items()}
            break
        recomputed = source.get("frozen_recomputed") if isinstance(source.get("frozen_recomputed"), dict) else None
        if recomputed:
            model["thresholds"] = {
                "S": _round(recomputed.get("t_SA"), 2),
                "A": _round(recomputed.get("t_AB"), 2),
                "B": _round(recomputed.get("t_BC"), 2),
                "C": _round(recomputed.get("t_CD"), 2),
            }
            break
        if all(source.get(k) is not None for k in ("t_SA", "t_AB", "t_BC", "t_CD")):
            model["thresholds"] = {
                "S": _round(source.get("t_SA"), 2), "A": _round(source.get("t_AB"), 2),
                "B": _round(source.get("t_BC"), 2), "C": _round(source.get("t_CD"), 2),
            }
            break
    if not model["thresholds"]:
        model["thresholds"] = dict(THRESHOLD_FALLBACK)
    label_map = dei.get("tier_label_map") if isinstance(dei.get("tier_label_map"), dict) else TIER_LABELS
    bounds = [("S", model["thresholds"].get("S"), 100), ("A", model["thresholds"].get("A"), model["thresholds"].get("S")),
              ("B", model["thresholds"].get("B"), model["thresholds"].get("A")),
              ("C", model["thresholds"].get("C"), model["thresholds"].get("B")),
              ("D", 0, model["thresholds"].get("C"))]
    model["tiers"] = [{"code": code, "label": label_map.get(code) or TIER_LABELS.get(code),
                       "min_score": lo, "max_score": hi} for code, lo, hi in bounds]
    model["sensitivity"] = dei.get("sensitivity") or _first(raw, "sensitivity", default={})
    # dimensions
    raw_dims = _first(raw, "dimensions", "effect_dimensions", default=[]) or []
    prior: Dict[str, Any] = {}
    if isinstance(raw.get("dimension_weights"), dict):
        prior = raw["dimension_weights"].get("global_prior") or raw["dimension_weights"]
    # 数据包 model_spec_ui.weights.dimensions / weights.indicators（新版结构）
    weights_dim_map: Dict[str, Dict[str, Any]] = {}
    for entry in (weights_raw.get("dimensions") or []) if isinstance(weights_raw.get("dimensions"), list) else []:
        if not isinstance(entry, dict):
            continue
        dim_id_entry = _norm_dim_id(entry.get("id"))
        if dim_id_entry:
            weights_dim_map[dim_id_entry] = entry
    weights_ind_map: Dict[str, Dict[str, Any]] = {}
    for entry in (weights_raw.get("indicators") or []) if isinstance(weights_raw.get("indicators"), list) else []:
        if not isinstance(entry, dict):
            continue
        ind_id_entry = str(entry.get("id") or "")
        if ind_id_entry:
            weights_ind_map[ind_id_entry] = entry
    dim_key_map: Dict[str, str] = {}   # 英文 key（share/efficiency/…）→ D-A..D-D
    for item in raw_dims if isinstance(raw_dims, list) else []:
        if isinstance(item, dict):
            dim_id = _norm_dim_id(_first(item, "id", "dimension"))
            key = _first(item, "key")
            if dim_id and key:
                dim_key_map[str(key)] = dim_id
    indicators_raw = _first(raw, "indicators", "indicator_registry", default=[]) or []
    ind_by_dim: Dict[str, List[Dict[str, Any]]] = {}
    for item in indicators_raw if isinstance(indicators_raw, list) else []:
        if not isinstance(item, dict):
            continue
        dim_raw = _first(item, "dimension")
        dim = _norm_dim_id(dim_raw) or dim_key_map.get(str(_first(item, "dimension_key") or ""))
        if not dim:
            continue
        ind_id = str(_first(item, "id") or "")
        weight = _num(_first(item, "weight_ahp", "weight"))
        if weight is None and ind_id in weights_ind_map:
            weight = _num(weights_ind_map[ind_id].get("weight"))
        ind_by_dim.setdefault(dim, []).append({
            "id": ind_id,
            "name": _first(item, "name"),
            "weight": weight,
            "source": _first(item, "source"),
            "transform": _first(item, "transform"),
            "min": _num(item.get("min")),
            "max": _num(item.get("max")),
            "coverage_n": item.get("coverage_n"),
            "direction": _first(item, "direction"),
            "unit": _first(item, "unit"),
        })
    for item in raw_dims if isinstance(raw_dims, list) else []:
        if not isinstance(item, dict):
            continue
        dim_id = _norm_dim_id(_first(item, "id", "dimension"))
        if not dim_id:
            continue
        weight = _num(_first(item, "prior_weight", "weight_global", "weight"))
        ci = _first(item, "weight_ci95")
        if weight is None and isinstance(prior, dict):
            weight = _num(prior.get(dim_id))
        if weight is None and dim_id in weights_dim_map:
            weight = _num(weights_dim_map[dim_id].get("weight"))
        if not isinstance(ci, dict) and dim_id in weights_dim_map:
            raw_ci = weights_dim_map[dim_id].get("ci")
            if isinstance(raw_ci, list) and len(raw_ci) >= 2:
                ci = {"lo": _num(raw_ci[0]), "hi": _num(raw_ci[1])}
        if not isinstance(ci, dict) and isinstance(item.get("ci"), list) and len(item["ci"]) >= 2:
            ci = {"lo": _num(item["ci"][0]), "hi": _num(item["ci"][1])}
        model["dimensions"].append({
            "id": dim_id,
            "key": _first(item, "key"),
            "name": _first(item, "name") or DIM_NAMES[dim_id],
            "full_name": _first(item, "full_name"),
            "weight_global": weight,
            "weight_ci95": ci,
            "eb_prior": _num(_first(item, "eb_prior")) or _num((weights_dim_map.get(dim_id) or {}).get("eb_prior")),
            "role": _first(item, "role"),
            "description": _first(item, "description"),
            "formula": _first(item, "formula"),
            "indicators": ind_by_dim.get(dim_id) or _first(item, "indicators", default=[]),
        })
    if model["dimensions"]:
        model["indicator_weights"] = {
            ind["id"]: ind["weight"]
            for dim in model["dimensions"] for ind in dim.get("indicators") or [] if ind.get("weight") is not None
        }
    # weights / 类别矩阵（兼容 list[18] 与 dict 两种形态）
    weights = raw.get("weights") if isinstance(raw.get("weights"), dict) else {}
    class_framework = raw.get("class_framework") if isinstance(raw.get("class_framework"), dict) else {}
    class_matrix_raw = (
        _first(raw, "class_matrix")
        or class_framework.get("class_weight_matrix")
        or weights.get("class_matrix")
        or {}
    )
    class_matrix: Dict[str, Dict[str, float]] = {}
    class_matrix_rows: List[Dict[str, Any]] = []
    if isinstance(class_matrix_raw, dict):
        class_matrix = {str(key): dict(value) if isinstance(value, dict) else value
                        for key, value in class_matrix_raw.items()}
    elif isinstance(class_matrix_raw, list):
        for row in class_matrix_raw:
            if not isinstance(row, dict):
                continue
            cls = str(_first(row, "cls", "class", "id") or "").strip()
            intent = str(_first(row, "intent") or "").strip()
            raw_weights = row.get("weights") if isinstance(row.get("weights"), dict) else {}
            mapped: Dict[str, float] = {}
            for key, value in raw_weights.items():
                dim_id = _norm_dim_id(key) or dim_key_map.get(str(key))
                if dim_id:
                    mapped[dim_id] = _num(value)
            if cls and intent and mapped:
                class_matrix[f"{cls}|{intent}"] = mapped
                class_matrix_rows.append({
                    "cls": cls, "cls_name": _first(row, "cls_name", "class_name"),
                    "intent": intent, "intent_name": _first(row, "intent_name"),
                    "n_k": row.get("n_k"), "gamma": _num(row.get("gamma")),
                    "calibration": _first(row, "calibration"), "weights": mapped,
                    "max_offset": _num(row.get("max_offset")),
                })
    class_prior_raw = class_framework.get("class_prior") if isinstance(class_framework.get("class_prior"), dict) else {}
    class_prior: Dict[str, Dict[str, float]] = {}
    for cls, values in class_prior_raw.items():
        if isinstance(values, list) and len(values) >= 4:
            class_prior[str(cls)] = {DIM_IDS[index]: _num(values[index]) for index in range(4)}
        elif isinstance(values, dict):
            class_prior[str(cls)] = {_norm_dim_id(key) or key: _num(value) for key, value in values.items()}
    model["class_matrix"] = class_matrix
    model["class_matrix_rows"] = class_matrix_rows
    model["class_framework"] = {
        "archetypes": class_framework.get("archetypes") or [],
        "intents": class_framework.get("intents") or [],
        "dual_label_rule": class_framework.get("dual_label_rule"),
        "intent_adjust": class_framework.get("intent_adjust"),
        "calibrated_classes": class_framework.get("calibrated_classes"),
        "prior_only_classes": class_framework.get("prior_only_classes"),
        "calibration_note": class_framework.get("calibration_note"),
        "frame_rule": class_framework.get("frame_rule"),
    } if class_framework else {}
    model["weights"] = {
        "unit": _first(weights, "unit"),
        "global_prior": prior if isinstance(prior, dict) else {},
        "dimension_blend": _first(weights, "dimension_blend", default=[]),
        "dimensions": weights.get("dimensions") or [],
        "indicators": weights.get("indicators") or [],
        "class_matrix": class_matrix,
        "class_matrix_rows": class_matrix_rows,
        "class_matrix_note": _first(weights, "class_matrix_note"),
        "class_weights_by_class": (_first(raw, "class_weights_by_class", default=None)
                                   or weights.get("class_weights_by_class") or class_prior or {}),
        "class_prior": class_prior,
        "indicator": model["indicator_weights"],
        "thresholds": weights.get("thresholds") or {},
        "validation": weights.get("validation") or {},
    }
    if not model["weights"]["global_prior"] and model["dimensions"]:
        model["weights"]["global_prior"] = {d["id"]: d.get("weight_global") for d in model["dimensions"]}
    model["weights"]["global_prior"] = {
        dim: _num(value) for dim, value in (model["weights"]["global_prior"] or {}).items()
        if _num(value) is not None
    } or {d["id"]: d.get("weight_global") for d in model["dimensions"]}
    if not model.get("validation") and isinstance(weights.get("validation"), dict):
        model["validation"] = weights["validation"]
    model["validation_numbers"] = weights.get("validation") or {}
    model["thresholds_v1"] = ((weights.get("thresholds") or {}).get("v1")
                              if isinstance(weights.get("thresholds"), dict) else {}) or {}
    model["method"] = {
        "indicator": _first(raw, "indicator_weight_method"),
        "dimension": _first(raw, "dimension_weight_method"),
        "class": _first(raw, "class_weight_method"),
        "model_type": _first(raw, "model_type"),
        "model_card": _first(raw, "model_card"),
    } if any(k in raw for k in ("indicator_weight_method", "dimension_weight_method", "model_type")) else {}
    if not model["caveats"] and isinstance(dei.get("tier_note"), str):
        model["caveats"] = [dei["tier_note"]]
    distribution = dei.get("distribution") if isinstance(dei.get("distribution"), dict) else {}
    model["valid_n"] = (_num(dei.get("valid_n")) or _num(distribution.get("n"))
                        or _num((raw.get("validation") or {}).get("valid_n")))
    if not model["sensitivity"]:
        model["sensitivity"] = (
            dei.get("sensitivity")
            or (raw.get("validation") or {}).get("weight_sensitivity")
            or _first(raw, "sensitivity", default={})
        )
    model["caliber_notes"] = _first(raw, "caliber_notes", default=[])
    model["source"] = raw.get("_source") or "data"
    return model


def _model_from_builtin_skill() -> Dict[str, Any]:
    """数据包缺失时，用内置 skill 的冻结 scorecard/weights 生成模型摘要（只读）。"""
    scorecard = paths.load_skill_json("config/scorecard_v2.json")
    try:
        dim_conf = paths.load_skill_yaml("config/weights/dimension_weights.yaml") or {}
    except Exception:
        dim_conf = {}
    try:
        class_conf = paths.load_skill_yaml("config/weights/class_weights.yaml") or {}
    except Exception:
        class_conf = {}
    dei = scorecard.get("dei") or {}
    model = _normalize_model({
        "model_id": scorecard.get("model_id"),
        "model_version": scorecard.get("model_version"),
        "status": scorecard.get("status"),
        "target": scorecard.get("target"),
        "formula": dei.get("formula"),
        "dimensions": scorecard.get("effect_dimensions") or [],
        "indicators": scorecard.get("indicators") or [],
        "dimension_weights": dim_conf,
        "class_weight_matrix": class_conf.get("dimension_weights") or {},
        "class_weights_by_class": class_conf.get("class_weights_by_class") or {},
        "caveats": scorecard.get("caveats") or [],
        "metric_scope": scorecard.get("metric_scope") or {},
        "content_factors": scorecard.get("content_factors") or [],
        "dei": dei,
        "_source": "app/skill/config（内置冻结配置）",
    })
    model["validation"] = frozen_metrics()
    return model


def model_summary(force: bool = False) -> Dict[str, Any]:
    with _LOCK:
        if _MODEL_CACHE and not force:
            return _MODEL_CACHE
    data_path = _data_file("model")
    model: Dict[str, Any]
    if data_path is not None:
        raw = _load_json(data_path)
        model = _normalize_model({**(raw if isinstance(raw, dict) else {}), "_source": f"data/{data_path.name}"})
        if not model.get("dimensions"):
            # 数据包结构未知 → 原样返回（附来源标注），避免后端臆测
            model = {"raw": raw, "source": f"data/{data_path.name}"}
    else:
        model = _model_from_builtin_skill()
    model["frozen"] = frozen_metrics()
    with _LOCK:
        _MODEL_CACHE.clear()
        _MODEL_CACHE.update(model)
    return model


# ---------------------------------------------------------------------------
# 冻结指标
# ---------------------------------------------------------------------------
def frozen_metrics(force: bool = False) -> Dict[str, Any]:
    with _LOCK:
        if _FROZEN_CACHE and not force:
            return _FROZEN_CACHE
    data_path = _data_file("frozen")
    metrics: Dict[str, Any] = dict(FROZEN_FALLBACK)
    if data_path is not None:
        raw = _load_json(data_path)
        if isinstance(raw, dict):
            metrics.update(raw)
            metrics["_source"] = f"data/{data_path.name}"
    # 用内置 skill 的实测值兜底校正
    try:
        metrics.setdefault("skill_version", paths.skill_version())
        evals_path = paths.SKILL_EVALS_DIR / "evals.json"
        if evals_path.is_file():
            evals = _load_json(evals_path) or {}
            cases = evals.get("cases") if isinstance(evals, dict) else None
            if isinstance(cases, list) and cases:
                metrics.setdefault("evals", len(cases))
        thresholds = metrics.get("thresholds")
        if not isinstance(thresholds, dict) or len(thresholds) < 4:
            metrics["thresholds"] = dict(THRESHOLD_FALLBACK)
    except Exception:
        pass
    with _LOCK:
        _FROZEN_CACHE.clear()
        _FROZEN_CACHE.update(metrics)
    return metrics


# ---------------------------------------------------------------------------
# skill 元数据（技能与评测页）
# ---------------------------------------------------------------------------
def _count_test_functions() -> int:
    total = 0
    if not paths.SKILL_TESTS_DIR.is_dir():
        return 0
    for path in paths.SKILL_TESTS_DIR.glob("test_*.py"):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        total += len(re.findall(r"^\s*def test_", text, flags=re.MULTILINE))
    return total


def _parse_skill_md() -> Dict[str, Any]:
    meta: Dict[str, Any] = {"description": "", "workflow": [], "capabilities": []}
    path = paths.SKILL_DIR / "SKILL.md"
    if not path.is_file():
        return meta
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return meta
    match = re.search(r'^description:\s*"(.+?)"\s*$', text, flags=re.MULTILINE)
    if match:
        meta["description"] = match.group(1)
    match = re.search(r'^compatibility:\s*"(.+?)"\s*$', text, flags=re.MULTILINE)
    if match:
        meta["compatibility"] = match.group(1)
    # 7 步工作流表格：| 0. 输入体检 | ... |
    for match in re.finditer(r"^\|\s*(\d+)\.\s*([^|]+?)\s*\|", text, flags=re.MULTILINE):
        meta["workflow"].append({"step": int(match.group(1)), "name": match.group(2).strip()})
    for match in re.finditer(r"^##+\s+(.+)$", text, flags=re.MULTILINE):
        title = match.group(1).strip()
        if title and len(meta["capabilities"]) < 30 and title not in ("何时使用 / 不适用",):
            meta["capabilities"].append(title)
    return meta


def skill_meta(force: bool = False) -> Dict[str, Any]:
    with _LOCK:
        if _SKILL_META_CACHE and not force:
            return _SKILL_META_CACHE
    sk_md = _parse_skill_md()
    schemas_dir = paths.SKILL_ASSETS_DIR / "schemas"
    refs_dir = paths.SKILL_DIR / "references"
    categories_dir = paths.SKILL_CONFIG_DIR / "categories"
    scripts = sorted(p.name for p in paths.SKILL_SCRIPTS_DIR.glob("*.py") if not p.name.startswith("_"))
    references = sorted(p.name for p in refs_dir.glob("*.md")) if refs_dir.is_dir() else []
    schemas = sorted(p.name for p in schemas_dir.glob("*.json")) if schemas_dir.is_dir() else []
    categories = sorted(p.name for p in categories_dir.glob("*.yaml") if not p.name.startswith("_")) if categories_dir.is_dir() else []
    eval_cases = 0
    evals_path = paths.SKILL_EVALS_DIR / "evals.json"
    if evals_path.is_file():
        evals = _load_json(evals_path) or {}
        if isinstance(evals.get("cases"), list):
            eval_cases = len(evals["cases"])
    size_bytes = 0
    for path in paths.SKILL_DIR.rglob("*"):
        if path.is_file():
            try:
                size_bytes += path.stat().st_size
            except OSError:
                pass
    meta = {
        "name": "daoliu-quant",
        "version": paths.skill_version(),
        "status": paths.skill_version(),
        "path": "app/skill",
        "vendored": True,
        "external_dependency": False,
        "description": sk_md.get("description") or "",
        "compatibility": sk_md.get("compatibility") or "Python 3.10+；零第三方依赖（标准库为主）",
        "workflow": sk_md.get("workflow") or [],
        "sections": sk_md.get("capabilities") or [],
        "unit_tests": _count_test_functions(),
        "evals": eval_cases,
        "schemas": schemas,
        "scripts": scripts,
        "references": references,
        "category_packs": categories,
        "decompose": {"ffmpeg_env_var": "FFMPEG_PATH", "frames_fps": 1.0, "scene_threshold": 0.3},
        "size_mb": round(size_bytes / 1024 / 1024, 2),
        "frozen_metrics": frozen_metrics(),
        "eval_modes": ["pipeline", "trigger", "classify"],
        "benchmark": {
            "v1_vs_modeler_max_delta": 0.03,
            "v2_dei_pairwise": frozen_metrics().get("e_pairwise"),
            "v2_dei_adjacent_official": frozen_metrics().get("e_adjacent_official"),
        },
    }
    with _LOCK:
        _SKILL_META_CACHE.clear()
        _SKILL_META_CACHE.update(meta)
    return meta


# ---------------------------------------------------------------------------
# 健康检查
# ---------------------------------------------------------------------------
def _deepseek_available() -> bool:
    if (paths.CORE_DIR / "deepseek.py").is_file():
        return True
    try:
        return (paths.APP_DIR / "core" / "deepseek.py").is_file()
    except OSError:
        return False


def health() -> Dict[str, Any]:
    samples = list_samples()
    frozen = frozen_metrics()
    skill_py = paths.resolve_skill_python()
    python_path = str(skill_py.get("python") or "")
    return {
        "status": "ok",
        "version": paths.app_version(),
        "app": paths.APP_NAME,
        "skill_version": paths.skill_version(),
        "skill_available": paths.skill_available(),
        # 不返回本机绝对路径（只给可执行文件名与能力标记）
        "skill_python": {"name": Path(python_path).name or python_path,
                         "numpy_pillow": bool(skill_py.get("numpy_pillow")),
                         "source": skill_py.get("source")},
        "ffmpeg_available": paths.ffmpeg_available(),
        "deepseek_enabled": _deepseek_available(),
        "chat_modes": ["deepseek", "offline"],
        "samples_total": samples.get("total"),
        "data_source": samples.get("data_source"),
        "frozen": {"model_version": frozen.get("model_version"), "dei_valid": frozen.get("dei_valid"),
                   "e_pairwise": frozen.get("e_pairwise")},
        "userdata": paths.userdata_stats(),
        "python": ".".join(str(x) for x in sys.version_info[:3]),
        "server_time": datetime.now(CST).isoformat(timespec="seconds"),
    }
