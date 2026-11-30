"""score_v2_engine.py — Round2 多因子评分引擎（DEI + 4 效果维度 + 9 指标 + 5 内容因子 + 类别条件化权重）。

由 `score.py --engine v2` 调用；v1（model_spec v1.0-frozen）引擎完全保留。
所有权重/阈值/归一化参数来自 config/（scorecard_v2.json + config/weights/*.yaml），代码不写死。

公式（与 work/rubrics/round2_multi_factor_framework.md §2-3 对齐）：
  F_m   = 100 × Σ_j w_j·norm(F_mj) / Σ w_j                  # 5 个内容因子（0-100）
  Z_d   = measured 或 content_proxy（7:3 融合）= 0-100       # 4 个效果维度潜变量
  W_d   = softmax(log(prior_d) + Δ_{k,d} + intent_modifier)  # 类别条件化维度权重
  DEI   = 100 × Σ_d W_d·Z_d / Σ_d W_d                        # 0-100
  敏感性：每个可用维度权重 ±20% 网格 → DEI 区间
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError  # noqa: E402
import classify_video as CL  # noqa: E402

DIM_IDS = ["D-A", "D-B", "D-C", "D-D"]
FACTOR_IDS = ["F1_hook", "F2_proof", "F3_mechanism", "F4_visual", "F5_structure"]


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
def load_v2_configs() -> Dict[str, Any]:
    scorecard = C.load_json(C.CONFIG_DIR / "scorecard_v2.json")
    if scorecard.get("scorecard_engine") != "multi_factor_v2":
        raise SkillError("SCORECARD_V2_INVALID", "scorecard_v2.json engine 不是 multi_factor_v2")
    return scorecard


def load_weight_files(overrides: Optional[Dict[str, str]] = None) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    overrides = overrides or {}
    indicator = CL.load_yaml_conf(overrides.get("indicator") or str(C.CONFIG_DIR / "weights" / "indicator_weights.yaml"),
                                  "indicator_weights.yaml")
    dimension = CL.load_yaml_conf(overrides.get("dimension") or str(C.CONFIG_DIR / "weights" / "dimension_weights.yaml"),
                                  "dimension_weights.yaml")
    classw = CL.load_yaml_conf(overrides.get("class") or str(C.CONFIG_DIR / "weights" / "class_weights.yaml"),
                               "class_weights.yaml")
    return indicator, dimension, classw


# ---------------------------------------------------------------------------
# 通用数值工具
# ---------------------------------------------------------------------------
def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _get_path(doc: Optional[Dict[str, Any]], path: str) -> Any:
    cur: Any = doc
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _feature(features: Dict[str, Any], fid: str) -> Optional[float]:
    item = features.get(fid)
    if not isinstance(item, dict) or item.get("status") == "missing" or item.get("value") is None:
        return None
    return _num(item.get("value"))


def _normalize(value: float, conf: Dict[str, Any]) -> float:
    """linear / inverse_linear / log10 归一化到 0-100。"""
    ttype = conf.get("transform", "linear")
    if ttype == "log10":
        if value <= 0:
            return 0.0
        v = math.log10(value)
    else:
        v = value
    lo, hi = float(conf.get("min", 0.0)), float(conf.get("max", 1.0))
    if ttype == "inverse_linear":
        v = (hi + lo) - v
    if hi == lo:
        return 0.0
    return round(100.0 * max(0.0, min(1.0, (v - lo) / (hi - lo))), 3)


def _weighted_mean(pairs: List[Tuple[float, float]]) -> Optional[float]:
    total = sum(w for w, _ in pairs)
    if total <= 0:
        return None
    return round(sum(w * s for w, s in pairs) / total, 2)


# ---------------------------------------------------------------------------
# 指标层（I1-I9）
# ---------------------------------------------------------------------------
def resolve_indicators(scorecard: Dict[str, Any], features_doc: Dict[str, Any],
                       input_doc: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    features = features_doc.get("features") or {}
    override = (input_doc or {}).get("indicator_scores") or {}
    results = []
    for conf in scorecard.get("indicators", []):
        if conf["id"] in override and override[conf["id"]] is not None:
            score = float(override[conf["id"]])
            results.append({"id": conf["id"], "name": conf.get("name", conf["id"]),
                            "dimension": conf.get("dimension"), "source": "modeler_percentile_override",
                            "value": None, "score": round(max(0.0, min(100.0, score)), 3), "available": True,
                            "weight_ahp": float(conf.get("weight_ahp", 0.0)), "coverage_n": conf.get("coverage_n")})
            continue
        source = str(conf.get("source", ""))
        raw = _get_path(input_doc, source) if input_doc else None
        if raw is None:
            # 回退：feature_vector 中的上下文特征（pipeline 从 input 合并而来）
            context_map = {
                "live_context.platform_penetration": "platform_penetration",
                "live_context.paid_ratio": "paid_ratio",
                "live_context.video_exposure": "video_exposure",
                "live_context.live_viewers": "live_viewers",
            }
            key = context_map.get(source)
            if key:
                raw = _feature(features, key)
        value = _num(raw)
        available = value is not None
        score = _normalize(value, conf) if available else None
        results.append({
            "id": conf["id"], "name": conf.get("name", conf["id"]),
            "dimension": conf.get("dimension"), "source": source,
            "value": value, "score": score, "available": available,
            "weight_ahp": float(conf.get("weight_ahp", 0.0)),
            "coverage_n": conf.get("coverage_n"),
        })
    return results


# ---------------------------------------------------------------------------
# 内容因子层（F1-F5）
# ---------------------------------------------------------------------------
def compute_content_factors(scorecard: Dict[str, Any], features_doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    features = features_doc.get("features") or {}
    results = []
    for conf in scorecard.get("content_factors", []):
        contributions = []
        for feat in conf.get("features", []):
            raw = _feature(features, feat.get("source_feature"))
            if raw is None:
                continue
            if feat.get("type") == "enum_map":
                item = features.get(feat["source_feature"]) or {}
                key = str(item.get("value"))
                norm = float((feat.get("map") or {}).get(key, 0.0))
            else:
                lo, hi = float(feat.get("min", 0.0)), float(feat.get("max", 1.0))
                norm = 0.0 if hi == lo else max(0.0, min(1.0, (raw - lo) / (hi - lo)))
            contributions.append({"source_feature": feat["source_feature"], "value": raw,
                                  "weight": float(feat.get("weight", 0.0)), "normalized": round(norm, 4)})
        pairs = [(c["weight"], c["normalized"]) for c in contributions]
        score = _weighted_mean([(w, n * 100.0) for w, n in pairs])
        results.append({
            "id": conf["id"], "name": conf.get("name", conf["id"]),
            "score": score, "contributions": contributions,
            "available": score is not None,
        })
    return results


# ---------------------------------------------------------------------------
# 维度层（D-A..D-D）
# ---------------------------------------------------------------------------
def compute_dimensions(scorecard: Dict[str, Any], indicator_conf: Dict[str, Any],
                       dim_conf: Dict[str, Any], indicators: List[Dict[str, Any]],
                       factors: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    factor_by_id = {f["id"]: f for f in factors}
    indicator_by_id = {i["id"]: i for i in indicators}
    proxy_conf = dim_conf.get("content_proxy", {}) or {}
    blend = dim_conf.get("dimension_blend", {}) or {}
    mw = float(blend.get("measured_weight", 0.7))
    pw = float(blend.get("proxy_weight", 0.3))
    results = []
    for dim in scorecard.get("effect_dimensions", []):
        did = dim["id"]
        # measured
        pairs = []
        ind_contrib = []
        for iid in dim.get("indicators", []):
            ind = indicator_by_id.get(iid)
            if not ind or not ind.get("available"):
                continue
            pairs.append((ind["weight_ahp"], ind["score"]))
            ind_contrib.append({"indicator": iid, "value": ind.get("value"), "score": ind.get("score"),
                                "weight": ind["weight_ahp"]})
        measured = _weighted_mean(pairs)
        # proxy
        proxy_pairs = []
        proxy_contrib = []
        for entry in proxy_conf.get(did, []) or []:
            factor = factor_by_id.get(entry.get("factor"))
            if factor and factor.get("available"):
                proxy_pairs.append((float(entry.get("weight", 0.0)), factor["score"]))
                proxy_contrib.append({"factor": entry.get("factor"), "score": factor["score"],
                                      "weight": float(entry.get("weight", 0.0))})
        proxy = _weighted_mean(proxy_pairs)
        if measured is not None and proxy is not None:
            score = round(mw * measured + pw * proxy, 2)
            source = "blend"
        elif measured is not None:
            score, source = measured, "measured"
        elif proxy is not None:
            score, source = proxy, "proxy"
        else:
            score, source = None, "missing"
        results.append({
            "id": did, "name": dim.get("name", did),
            "prior_weight": float(dim.get("prior_weight", 0.0)),
            "score": score, "source": source,
            "measured": measured, "proxy": proxy,
            "indicators": ind_contrib, "factor_proxy": proxy_contrib,
            "role": dim.get("role", ""),
        })
    return results


# ---------------------------------------------------------------------------
# 加权 / DEI / 敏感性 / 置信度
# ---------------------------------------------------------------------------
def normalized_weights(dims: List[Dict[str, Any]], weights: Dict[str, float]) -> Dict[str, float]:
    available = {d["id"]: d for d in dims if d["score"] is not None}
    raw = {did: float(weights.get(did, 0.0)) for did in available}
    total = sum(raw.values())
    if total <= 0:
        return {did: 1.0 / len(available) for did in available} if available else {}
    return {did: raw[did] / total for did in available}


def compute_dei(dims: List[Dict[str, Any]], weights: Dict[str, float]) -> Tuple[Optional[float], float]:
    norm = normalized_weights(dims, weights)
    if not norm:
        return None, 0.0
    score = sum(norm[did] * float(d["score"]) for did in norm for d in dims if d["id"] == did)
    coverage = round(min(1.0, sum(float(weights.get(did, 0.0)) for did in norm)), 4)
    return round(score, 2), coverage


def sensitivity(dims: List[Dict[str, Any]], weights: Dict[str, float], perturbation: float = 0.2) -> Dict[str, Any]:
    base, _ = compute_dei(dims, weights)
    if base is None:
        return {"base": None, "min": None, "max": None, "range": None, "max_delta": None, "grid": []}
    available = [d["id"] for d in dims if d["score"] is not None]
    grid = []
    for did in available:
        for sign in (1.0 + perturbation, 1.0 - perturbation):
            perturbed = dict(weights)
            perturbed[did] = float(weights.get(did, 0.0)) * sign
            value, _ = compute_dei(dims, perturbed)
            grid.append({"perturbed_dim": did, "factor": sign, "dei": value})
    values = [g["dei"] for g in grid if g["dei"] is not None] + [base]
    return {"base": base, "min": min(values), "max": max(values),
            "range": round(max(values) - min(values), 2),
            "max_delta": round(max(abs(v - base) for v in values), 2),
            "perturbation": perturbation, "grid": grid}


def estimate_confidence(dims: List[Dict[str, Any]], coverage: float,
                        confidence_conf: Dict[str, Any]) -> Dict[str, Any]:
    available = [d for d in dims if d["score"] is not None]
    proxy_only = all(d["source"] == "proxy" for d in available) if available else True
    measured_n = sum(1 for d in available if d["source"] in ("measured", "blend"))
    value = max(0.0, min(1.0, coverage))
    if proxy_only:
        value *= float(confidence_conf.get("proxy_penalty", 0.65))
    value *= max(0.0, 1.0 - float(confidence_conf.get("missing_penalty_per_dim", 0.08)) * (len(DIM_IDS) - len(available)))
    value = round(max(0.05, min(0.98, value)), 3)
    rule = confidence_conf.get("coverage_based", {}) or {}
    high = float(rule.get("high_min", 0.95))
    medium = float(rule.get("medium_min", 0.6))
    label = "high" if value >= high else ("medium" if value >= medium else "low")
    return {"value": value, "label": label,
            "factors": {"coverage": coverage, "proxy_only": proxy_only,
                        "measured_dimensions": measured_n,
                        "available_dimensions": len(available)}}


def tier_of(dei: Optional[float], thresholds: Dict[str, Any]) -> str:
    if dei is None:
        return "NA"
    if dei >= float(thresholds.get("S", 80)):
        return "S"
    if dei >= float(thresholds.get("A", 70)):
        return "A"
    if dei >= float(thresholds.get("B", 60)):
        return "B"
    if dei >= float(thresholds.get("C", 50)):
        return "C"
    return "D"


def global_dim_weights(dim_conf: Dict[str, Any]) -> Dict[str, float]:
    prior = dim_conf.get("global_prior", {}) or {}
    total = sum(float(v) for v in prior.values())
    if total <= 0:
        return {d: 0.25 for d in DIM_IDS}
    return {d: float(prior.get(d, 0.0)) / total for d in DIM_IDS}


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def run_score_v2(features_doc: Dict[str, Any], classification: Optional[Dict[str, Any]],
                 input_doc: Optional[Dict[str, Any]] = None,
                 scorecard: Optional[Dict[str, Any]] = None,
                 weight_files: Optional[Dict[str, Any]] = None,
                 allow_content_only: bool = True) -> Dict[str, Any]:
    scorecard = scorecard or C.load_json(C.CONFIG_DIR / "scorecard_v2.json")
    indicator_conf, dim_conf, classw = (weight_files or (None, None, None))
    if indicator_conf is None:
        indicator_conf, dim_conf, classw = load_weight_files()
    if classification is None:
        arch, cw = CL.load_configs()
        classification = CL.classify(features_doc, arch, cw)
    features = features_doc.get("features") or {}

    indicators = resolve_indicators(scorecard, features_doc, input_doc)
    factors = compute_content_factors(scorecard, features_doc)
    factors_available = any(f["available"] for f in factors)
    dims = compute_dimensions(scorecard, indicator_conf, dim_conf, indicators, factors)

    arc = classification.get("archetype") or {}
    cls = classification.get("class") or {}
    intent = classification.get("intent") or {}
    weight_profile = classification.get("weight_profile") or {}
    class_dim_weights = weight_profile.get("dimension_weights") or global_dim_weights(dim_conf)

    # 类别×意图矩阵（model_spec_v2 class_framework.class_weight_matrix）+ 双标签 0.7/0.3
    matrix = (classw or {}).get("dimension_weights") or {}
    dual_cfg = (classw or {}).get("dual_label") or {}
    dw_primary = float(dual_cfg.get("primary_weight", 0.7))
    dw_secondary = float(dual_cfg.get("secondary_weight", 0.3))
    primary_id = arc.get("primary") or cls.get("id")
    secondary_id = arc.get("secondary") or cls.get("secondary_archetype")
    intent_key = intent.get("family") or intent.get("id") or "B"

    def _matrix_weights(cls_id: str):
        row = matrix.get(f"{cls_id}|{intent_key}") or matrix.get(cls_id) or matrix.get("UNKNOWN")
        if isinstance(row, dict):
            return {k: float(v) for k, v in row.items() if k in DIM_IDS}
        return None

    w_primary = _matrix_weights(primary_id) if primary_id else None
    w_secondary = _matrix_weights(secondary_id) if secondary_id else None
    _dual_pair = {primary_id, secondary_id} <= {"K1", "K2"}
    global_w = global_dim_weights(dim_conf)
    cap = float((classw or {}).get("dual_label", {}).get("projection_cap", 0.15))
    if w_primary and w_secondary and _dual_pair and (arc.get("mixed") or cls.get("mixed")):
        mixed_w = {d: dw_primary * w_primary.get(d, 0.0) + dw_secondary * w_secondary.get(d, 0.0) for d in DIM_IDS}
        # 冻结规则：双标签混合后投影到 W_global ±0.15，再归一化
        mixed_w = {d: global_w[d] + max(-cap, min(cap, mixed_w[d] - global_w[d])) for d in DIM_IDS}
        total = sum(mixed_w.values()) or 1.0
        class_dim_weights = {d: round(v / total, 6) for d, v in mixed_w.items()}
    elif w_primary:
        # 单标签：权威矩阵行直接查表（投影仅用于双标签 0.7/0.3 混合）
        _total = sum(float(v) for v in w_primary.values()) or 1.0
        class_dim_weights = {d: round(float(w_primary.get(d, 0.0)) / _total, 6) for d in DIM_IDS}
    used_class = arc.get("primary") or cls.get("id") or "UNKNOWN"
    # 意图层权重偏移用 family（A/B/C），B1/B2 归 B
    used_intent = intent.get("family") or intent.get("id") or "UNKNOWN"
    cal_scope = str(arc.get("calibration_scope") or cls.get("calibration_scope") or "calibratable")
    if used_class in ("UNKNOWN", "GLOBAL") or str(arc.get("status") or cls.get("status")) == "UNKNOWN":
        class_dim_weights = global_dim_weights(dim_conf)
        used_class = "UNKNOWN"

    # 实测覆盖双口径（HANDOFF_v2 §3）：DEI_valid 用全局主权重 coverage；类内 coverage 另记
    measured_dims_for_cov = [d for d in dims if d.get("source") in ("measured", "blend")]
    global_cover_map = global_dim_weights(dim_conf)
    coverage = round(min(1.0, sum(float(global_cover_map.get(d["id"], 0.0)) for d in measured_dims_for_cov)), 4)
    class_coverage = round(min(1.0, sum(float(class_dim_weights.get(d["id"], 0.0)) for d in measured_dims_for_cov)), 4)
    measured_coverage = coverage
    coverage_valid_threshold = float(((scorecard.get("dei", {}) or {}).get("coverage_valid_threshold", 0.75)))
    low_coverage = measured_coverage < coverage_valid_threshold
    dei, _class_cov_unused = compute_dei(dims, class_dim_weights)
    sens = sensitivity(dims, class_dim_weights,
                       float((scorecard.get("dei", {}) or {}).get("sensitivity", {}).get("perturbation", 0.2)))
    global_dei, _ = compute_dei(dims, global_dim_weights(dim_conf))

    # 类别校准范围（researcher taxonomy_validation §2.6/§4-7；已在上方按 archetype.calibration_scope 读取）
    insuff = None
    if cal_scope in ("false", "uncalibratable"):
        prior_range = sensitivity(dims, global_dim_weights(dim_conf),
                                  float((scorecard.get("dei", {}) or {}).get("sensitivity", {}).get("perturbation", 0.2)))
        insuff = {
            "insufficient_class": True,
            "insufficient_reason": cls.get("calibration_note") or "该类样本/主目标覆盖不足，不参与 DEI 校准",
            "diagnostic_score": global_dei,
            "prior_weight_range": {"min": prior_range.get("min"), "max": prior_range.get("max")},
        }
    elif cal_scope == "prior_only":
        flags_placeholder = None  # 后续 flags 组装时追加

    # 几何/乘法漏斗 DEI（researcher 建议的稳健性对照，不替代线性主口径）
    geometric = None
    geo_cfg = scorecard.get("geometric_variant") or {}
    if geo_cfg.get("enabled"):
        norm_w = normalized_weights(dims, class_dim_weights)
        if norm_w:
            prod = 1.0
            for did, w in norm_w.items():
                z = next((float(d["score"]) for d in dims if d["id"] == did), None)
                if z is None:
                    prod = None
                    break
                prod *= max(1e-6, z / 100.0) ** w
            geometric = round(100.0 * prod, 2) if prod is not None else None

    # 覆盖不足 → 自动回退 v1（实测维度 < 2）
    fallback_cfg = scorecard.get("fallback") or {}
    measured_dims = [d for d in dims if d.get("source") in (fallback_cfg.get("measured_source_in") or ["measured", "blend"])]
    min_measured = int(fallback_cfg.get("min_measured_dimensions", 2))
    fallback_to_v1 = len(measured_dims) < min_measured
    fallback_reason = None
    if fallback_to_v1:
        fallback_reason = (fallback_cfg.get("reason_template") or "实测维度 {n} < {min}，自动回退 v1").format(
            n=len(measured_dims), min=min_measured)
    confidence = estimate_confidence(dims, coverage, scorecard.get("confidence", {}) or {})
    thresholds = (scorecard.get("dei", {}) or {}).get("tier_thresholds", {})
    diagnostic_dei = None
    if insuff is not None:
        diagnostic_dei = dei
        dei = None
    if fallback_to_v1:
        # 覆盖不足 → 自动回退 v1：DEI 不作正式输出，仅保留诊断分
        diagnostic_dei = diagnostic_dei if diagnostic_dei is not None else dei
        dei = None
    diagnostic_low = None
    if low_coverage and dei is not None and not fallback_to_v1:
        diagnostic_low = dei
        dei = None
        tier = "NA"
        labels = (scorecard.get("dei", {}) or {}).get("tier_label_map", {}) or {}
    # 分档：优先按参考分布百分位（modeler reference_percentile 口径）
    _ref = (scorecard.get("dei", {}) or {}).get("reference_distribution") or []
    _cut = (scorecard.get("dei", {}) or {}).get("tier_percentile_cutoffs") or {"S": 80, "A": 60, "B": 40, "C": 20}
    if dei is not None and _ref:
        _pct = 100.0 * sum(1 for _x in _ref if float(_x) <= float(dei)) / len(_ref)
        tier = ("S" if _pct >= float(_cut.get("S", 80)) else "A" if _pct >= float(_cut.get("A", 60))
                else "B" if _pct >= float(_cut.get("B", 40)) else "C" if _pct >= float(_cut.get("C", 20)) else "D")
    else:
        tier = tier_of(dei, thresholds)
    labels = (scorecard.get("dei", {}) or {}).get("tier_label_map", {}) or {}

    flags: List[Dict[str, Any]] = []
    available_dims = [d for d in dims if d["score"] is not None]
    proxy_only = bool(available_dims) and all(d["source"] == "proxy" for d in available_dims)
    if proxy_only:
        flags.append({"code": "DEI_PROXY_ONLY", "severity": "warning",
                      "message": "没有任何实测效果指标（I1/I2/I4-I8）：DEI 由内容因子代理构成，只能解释为「内容导流潜力」，不是实测效果。"})
    if dei is None:
        if not allow_content_only:
            raise SkillError("NO_SCORABLE_DIMENSION_V2", "4 个效果维度均不可计算（指标与内容因子都缺失）")
        flags.append({"code": "DEI_MISSING", "severity": "critical", "message": "DEI 无法计算：指标与内容因子均缺失。"})
    missing_inds = [i["id"] for i in indicators if not i["available"]]
    if missing_inds:
        flags.append({"code": "MISSING_INDICATORS", "severity": "info",
                      "message": f"缺失/未提供的指标：{missing_inds}（对应维度用内容代理）"})
    if cal_scope == "prior_only":
        flags.append({"code": "CLASS_WEIGHT_PRIOR_ONLY", "severity": "warning",
                      "message": f"类别 {used_class} 类内权重仅先验（样本少/类别×批次混淆）：{cls.get('calibration_note') or ''}"})
    if insuff is not None:
        flags.append({"code": "DEI_INSUFFICIENT_CLASS", "severity": "warning",
                      "message": f"类别 {used_class} 不参与 DEI 校准：{insuff['insufficient_reason']}（仅给诊断分与先验权重区间）"})
    if low_coverage and not fallback_to_v1:
        flags.append({"code": "DEI_LOW_COVERAGE", "severity": "warning",
                      "message": f"实测维度权重覆盖 {measured_coverage} < {coverage_valid_threshold}：不给有效 DEI，仅输出诊断/回退 v1。"})
    if fallback_to_v1:
        flags.append({"code": "CONTENT_WEAK_PREDICTION", "severity": "warning",
                      "message": "content→DEI 为弱证据（v1 dim_hook/dim_visual，advanced PLS Q²≤0）：不宣称内容决定导流分。"})
        flags.append({"code": "FALLBACK_TO_V1", "severity": "warning", "message": fallback_reason + "（详见 fallback_v1 字段）"})
    if str(scorecard.get("status", "")).lower() == "frozen":
        flags.append({"code": "CALIBRATION_FROZEN", "severity": "info",
                      "message": f"v2 权重为 model_spec_v2 冻结版（{scorecard.get('model_version')}）：measurement model 可用；content→DEI 仍为弱证据（见 content_structural_model），对外按冻结口径披露。"})
    if str(scorecard.get("status", "")).lower() == "provisional":
        flags.append({"code": "CALIBRATION_PROVISIONAL", "severity": "warning",
                      "message": f"v2 权重来自 model_spec_v2 v0.9（{scorecard.get('model_version')}）：measurement model 可用，content→DEI 为弱证据（low confidence）；待 advanced 校验后升 frozen。"})
    if str(scorecard.get("status", "")).lower() == "placeholder":
        flags.append({"code": "DEI_PLACEHOLDER_WEIGHTS", "severity": "warning",
                      "message": "Round2 多因子权重为占位版（TODO model_spec_v2）：DEI 仅作框架演示/内部排序，不得对外宣称已校准。"})
    cls_flags = classification.get("flags") or {}
    if isinstance(cls_flags, dict):
        for key, value in cls_flags.items():
            if not value:
                continue
            msg = {"needs_human_review": "分类器标记需人工复核（UNKNOWN/冲突/低置信）",
                   "is_live_slice": "画面为直播现场/切片（v2 flag，不设独立类）",
                   "is_ai_generated": "疑似 AI 生成/数字人（预留风控 flag）"}.get(key, key)
            flags.append({"code": key.upper(), "severity": "info" if key == "is_live_slice" else "warning",
                          "message": msg})
    else:
        for f in cls_flags or []:
            if isinstance(f, dict):
                flags.append(f)

    result = {
        "schema_version": "2.0.0",
        "scorecard_engine": "multi_factor_v2",
        "model_id": scorecard.get("model_id", "daoliu-quant"),
        "model_version": scorecard.get("model_version", "2.0-placeholder"),
        "calibration_status": "placeholder" if str(scorecard.get("status", "")).lower() == "placeholder" else "provisional",
        "video_id": features_doc.get("video_id"),
        "category_id": features_doc.get("category_id"),
        "class": {"id": used_class, "label": arc.get("primary_label") or cls.get("label", ""),
                  "confidence": arc.get("confidence") if arc.get("confidence") is not None else cls.get("confidence"),
                  "status": arc.get("status") or cls.get("status"),
                  "mixed": arc.get("mixed", cls.get("mixed")),
                  "secondary": arc.get("secondary", cls.get("secondary_archetype")),
                  "label_weights": arc.get("label_weights", cls.get("label_weights")),
                  "intent_id": used_intent, "intent_label": intent.get("label", ""),
                  "intent_confidence": intent.get("confidence")},
        "dei": {
            "score": dei, "tier": tier, "tier_label": labels.get(tier, tier),
            "global_prior_dei": global_dei,
            "class_effect": round(dei - global_dei, 2) if (dei is not None and global_dei is not None) else None,
            "coverage": coverage,
            "class_coverage": class_coverage,
            "measured_coverage": measured_coverage,
            "coverage_valid_threshold": coverage_valid_threshold,
            "weights": class_dim_weights,
            "weights_global_prior": global_dim_weights(dim_conf),
            "sensitivity": sens,
            "thresholds": thresholds,
            "geometric": geometric,
            "insufficient_class": (insuff or {}).get("insufficient_class"),
            "insufficient_reason": (insuff or {}).get("insufficient_reason"),
            "diagnostic_score": ((insuff or {}).get("diagnostic_score")
                                 if (insuff or {}).get("diagnostic_score") is not None
                                 else (diagnostic_dei if diagnostic_dei is not None else diagnostic_low)),
            "prior_weight_range": (insuff or {}).get("prior_weight_range"),
            "fallback_to_v1": fallback_to_v1,
            "fallback_reason": fallback_reason,
            "class_weight_status": cal_scope,
        },
        "dimensions": dims,
        "indicators": indicators,
        "content_factors": factors,
        "confidence": confidence,
        "flags": flags,
        "metric_scope": scorecard.get("metric_scope", {}),
        "diagnostics": {
            "factors_available": factors_available,
            "proxy_only": proxy_only,
            "class_weight_method": weight_profile.get("method"),
            "factor_weights": weight_profile.get("factor_weights"),
            "label_weights": arc.get("label_weights", cls.get("label_weights")),
            "class_status": arc.get("status") or cls.get("status"),
            "dimension_delta": weight_profile.get("dimension_delta"),
            "indicator_weights_method": (indicator_conf.get("method") or {}),
        },
        "generated_at": C.now_iso(),
    }
    return result
