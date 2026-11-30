#!/usr/bin/env python
"""score.py — 特征向量 → 维度分 → 总分 → 分档（model_spec v1 引擎，provisional）。

实现与 `config/scorecard.json`（由 model_spec.json 生成）完全一致的公式：
  F_j = 100 × clip((v_j - min_j) / (max_j - min_j), 0, 1)      # rubric 锚点
  D_k = 100 × Σ_j v_jk × F_jk / Σ_j v_jk（仅用可用特征；缺失规则见 missing_data_policy）
  Score = 100 × Σ_{k∈total} w_k × D_k / Σ_{k∈total} w_k（可用维度权重归一化）
  tier: S≥80.3 / A≥73.2 / B≥67.4 / C≥64.7 / D<64.7（provisional 阈值）
  8 个维度全部算分；仅 hook(0.8) + visual(0.2) 进入总分，其余 5 维 + coupling 仅诊断。

用法：
  python scripts/score.py --features /tmp/fv.json --out /tmp/score.json
  python scripts/score.py --features fv.json --model-spec model_spec.json --out score.json

退出码：0 成功；2 输入不合法；1 内部错误。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit  # noqa: E402

TIER_ORDER = ["S", "A", "B", "C", "D"]


# ---------------------------------------------------------------------------
# 评分卡加载 / 覆盖
# ---------------------------------------------------------------------------
def load_scorecard(path: Optional[str] = None) -> Dict[str, Any]:
    sc = C.load_json(path) if path else C.load_scorecard()
    if sc.get("scorecard_engine") != "model_spec_v1":
        raise SkillError("SCORECARD_ENGINE_UNSUPPORTED",
                         f"scorecard engine={sc.get('scorecard_engine')!r}，本版本仅支持 model_spec_v1",
                         next_steps=["用 model_spec v1.0 重新生成 config/scorecard.json",
                                     "参考 work/skill/build_v1_assets.py"])
    return sc


def apply_pack(scorecard: Dict[str, Any], pack: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """品类包只允许覆盖建议侧内容；分档阈值如以 t_* 给出则覆盖（当前底妆包未覆盖）。"""
    import copy
    sc = copy.deepcopy(scorecard)
    if not pack:
        return sc
    gt = pack.get("grade_thresholds") or {}
    th = sc.setdefault("thresholds", {})
    for key in ("t_SA", "t_AB", "t_BC", "t_CD"):
        if key in gt:
            th[key] = float(gt[key])
    return sc


def apply_model_spec(scorecard: Dict[str, Any], model_spec: Dict[str, Any]) -> Dict[str, Any]:
    """阶段2 适配器：model_spec.json 直接覆盖（支持完整 scorecard / 增量覆盖两种形态）。"""
    import copy
    if "scorecard" in model_spec and isinstance(model_spec["scorecard"], dict):
        merged = copy.deepcopy(model_spec["scorecard"])
        merged.setdefault("scorecard_engine", "model_spec_v1")
        return merged
    merged = copy.deepcopy(scorecard)
    if "model_version" in model_spec:
        merged["model_version"] = model_spec["model_version"]
    if "version" in model_spec:
        merged["model_version"] = model_spec["version"]
    if "status" in model_spec:
        merged["status"] = model_spec["status"]
    if "calibration_status" in model_spec:
        merged["status"] = model_spec["calibration_status"]
    # 阈值：spec 形态 t_SA... 或旧式 grade_thresholds
    th = merged.setdefault("thresholds", {})
    for key in ("t_SA", "t_AB", "t_BC", "t_CD"):
        if key in model_spec.get("thresholds", {}):
            th[key] = float(model_spec["thresholds"][key])
    gt = model_spec.get("grade_thresholds") or {}
    for key in ("t_SA", "t_AB", "t_BC", "t_CD"):
        if key in gt:
            th[key] = float(gt[key])
    # 维度权重
    weights = model_spec.get("weights", {}).get("main") if isinstance(model_spec.get("weights"), dict) else None
    dim_weights = model_spec.get("dimension_weights") or {}
    for dim in merged.get("dimensions", []):
        if weights and dim["id"] in weights:
            dim["weight"] = float(weights[dim["id"]])
        if dim["id"] in dim_weights:
            dim["weight"] = float(dim_weights[dim["id"]])
    # 维度内特征子权重
    fw = model_spec.get("feature_weights") or model_spec.get("subweights") or {}
    for dim in merged.get("dimensions", []):
        hit = False
        for feat in dim.get("features", []):
            key = feat.get("model_feature_id") or feat.get("feature_id")
            if key in fw:
                feat["sub_weight"] = float(fw[key])
                hit = True
        if hit:
            total = sum(float(f.get("sub_weight", 0)) for f in dim["features"])
            if total > 0:
                for feat in dim["features"]:
                    feat["sub_weight"] = round(float(feat["sub_weight"]) / total, 6)
    if "categorical_encodings" in model_spec:
        merged["categorical_encodings"] = model_spec["categorical_encodings"]
    return merged


# ---------------------------------------------------------------------------
# 特征解析（skill feature -> model feature）
# ---------------------------------------------------------------------------
def _feature_raw(features: Dict[str, Any], source_feature: Optional[str]) -> Tuple[Any, Optional[Dict[str, Any]]]:
    if not source_feature:
        return None, None
    item = features.get(source_feature)
    if not isinstance(item, dict):
        return None, None
    if item.get("status") == "missing":
        return None, item
    value = item.get("value")
    if value is None:
        return None, item
    if isinstance(value, str):
        stripped = value.strip()
        try:
            return float(stripped), item
        except ValueError:
            return value, item
    return value, item


def resolve_feature_value(feat: Dict[str, Any], features: Dict[str, Any],
                          encodings: Dict[str, Any], reverse_map: Dict[str, str]) -> Dict[str, Any]:
    """按 model_spec 规则取特征值：semantic → categorical → fallback → missing。"""
    raw, item = _feature_raw(features, feat.get("source_feature"))
    used_fallback = None
    if raw is None and feat.get("fallback"):
        fb_source = feat.get("fallback_source_feature") or reverse_map.get(feat["fallback"], feat["fallback"])
        raw, item = _feature_raw(features, fb_source)
        if raw is not None:
            used_fallback = fb_source
    if raw is not None and feat.get("categorical"):
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            # 已经是先验值（0-1），直接使用（matrix 对拍模式 / 上游已完成编码）
            return {"raw": float(raw), "used_fallback": used_fallback, "item": item}
        key = str(raw).strip()
        mapping = encodings.get(feat["categorical"], {}) or {}
        if key in mapping:
            raw = float(mapping[key])
            used_fallback = used_fallback or "categorical"
        else:
            raw = None
    return {"raw": raw, "used_fallback": used_fallback, "item": item}


def feature_score(feat: Dict[str, Any], features: Dict[str, Any], encodings: Dict[str, Any],
                  reverse_map: Dict[str, str]) -> Dict[str, Any]:
    res = resolve_feature_value(feat, features, encodings, reverse_map)
    lo = float(feat["scale"]["min"])
    hi = float(feat["scale"]["max"])
    raw = res["raw"]
    available = raw is not None
    if available:
        try:
            num = float(raw)
        except (TypeError, ValueError):
            available = False
            num = None
    else:
        num = None
    if available:
        z = max(0.0, min(1.0, (num - lo) / (hi - lo))) if hi != lo else 0.0
        if str(feat.get("direction", "positive")) == "negative":
            z = 1.0 - z
        score = round(100.0 * z, 4)
        imputed = False
    elif feat.get("missing_policy") == "neutral":
        # model_spec：neutral 缺失按 50 分中性值“参与”维度均分（availability=True），
        # 仅用于展示的 imputed 标记另行记录。
        score = 50.0
        available = True
        imputed = True
    else:
        score = None
        imputed = False
    return {
        "model_feature_id": feat["model_feature_id"],
        "source_feature": feat.get("source_feature"),
        "value": num if available and not imputed else None,
        "normalized": round(score, 2) if score is not None else None,
        "available": available,
        "imputed": imputed,
        "used_fallback": res["used_fallback"],
        "missing_policy": feat.get("missing_policy"),
        "sub_weight": feat.get("sub_weight"),
        "evidence": (res["item"] or {}).get("evidence"),
    }


# ---------------------------------------------------------------------------
# 维度 / 总分 / 分档 / 置信度
# ---------------------------------------------------------------------------
def score_dimensions(features: Dict[str, Any], scorecard: Dict[str, Any]) -> List[Dict[str, Any]]:
    encodings = scorecard.get("categorical_encodings", {}) or {}
    reverse_map: Dict[str, str] = {}
    for dim in scorecard.get("dimensions", []):
        for feat in dim.get("features", []):
            reverse_map[feat["model_feature_id"]] = feat.get("source_feature")
    min_feats = int(scorecard.get("min_features_per_dimension", 2))
    results: List[Dict[str, Any]] = []
    for dim in scorecard.get("dimensions", []):
        contributions = [feature_score(f, features, encodings, reverse_map) for f in dim.get("features", [])]
        avail = [c for c in contributions if c["available"]]
        missing = [c["model_feature_id"] for c in contributions if not c["available"]]
        imputed = [c["model_feature_id"] for c in contributions if c.get("imputed")]
        if len(avail) >= min_feats:
            wsum = sum(float(c["sub_weight"] or 0) for c in avail)
            dim_score = (sum(float(c["sub_weight"] or 0) * float(c["normalized"] or 0) for c in avail) / wsum
                         if wsum > 0 else None)
            total_sub = sum(float(c["sub_weight"] or 0) for c in contributions)
            dim_coverage = round(wsum / total_sub, 4) if total_sub > 0 else 0.0
        else:
            dim_score = None
            dim_coverage = 0.0
        results.append({
            "id": dim["id"],
            "name": dim.get("name", dim["id"]),
            "role": dim.get("role", "main"),
            "in_total_score": bool(dim.get("in_total_score")),
            "weight": float(dim.get("weight", 0.0)),
            "score": round(dim_score, 1) if dim_score is not None else None,
            "coverage": dim_coverage,
            "missing_features": missing,
            "imputed_features": imputed,
            "contributions": sorted(contributions, key=lambda c: -(float(c["sub_weight"] or 0))),
        })
    return results


def compute_total(dims: List[Dict[str, Any]]) -> Tuple[Optional[float], float]:
    main = [d for d in dims if d["in_total_score"] and d["score"] is not None and float(d["weight"]) > 0]
    coverage = round(sum(float(d["weight"]) for d in main), 4)
    if coverage <= 0:
        return None, 0.0
    score = 100.0 * sum(float(d["weight"]) * float(d["score"]) for d in main) / (coverage * 100.0)
    return round(score, 2), coverage


def tier_of(score: Optional[float], thresholds: Dict[str, Any]) -> str:
    if score is None:
        return "NA"
    if score >= float(thresholds.get("t_SA", 80.3)):
        return "S"
    if score >= float(thresholds.get("t_AB", 73.2)):
        return "A"
    if score >= float(thresholds.get("t_BC", 67.4)):
        return "B"
    if score >= float(thresholds.get("t_CD", 64.7)):
        return "C"
    return "D"


def confidence_of(coverage: float, mode: Dict[str, Any], scorecard: Dict[str, Any],
                  dims: List[Dict[str, Any]]) -> Dict[str, Any]:
    rule = scorecard.get("confidence_rule", {}) or {}
    high = float(rule.get("high_min", 0.99))
    medium = float(rule.get("medium_min", 0.8))
    if coverage >= high:
        label = "high"
    elif coverage >= medium:
        label = "medium"
    else:
        label = "low"
    value = round(min(1.0, max(0.05, coverage)), 3)
    mode_name = "full"
    if mode.get("text") == "none":
        mode_name = "visual_only"
    elif mode.get("visual") == "none":
        mode_name = "text_only"
    elif mode.get("visual") == "auto_only":
        mode_name = "text_visual_auto"
    if mode_name in ("text_only", "visual_only"):
        label = "low" if label == "medium" else label
    return {"value": value, "label": label,
            "factors": {"coverage": coverage, "mode": mode_name,
                        "coverage_rule": {"high_min": high, "medium_min": medium},
                        "missing_dimensions": [d["id"] for d in dims if d["score"] is None]}}


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def run_score(features_doc: Dict[str, Any], scorecard: Dict[str, Any],
              pack: Optional[Dict[str, Any]], pack_meta: Optional[Dict[str, Any]],
              registry: Dict[str, Any]) -> Dict[str, Any]:
    features = features_doc.get("features") or {}
    mode = features_doc.get("mode") or {"text": "full", "visual": "none"}
    sc = apply_pack(scorecard, pack)
    dims = score_dimensions(features, sc)
    total, coverage = compute_total(dims)
    if total is None:
        raise SkillError("NO_SCORABLE_DIMENSION", "所有计分维度均不可用，无法给出总分",
                         hint="检查是否同时缺文本与画面语义；或特征缺少关键字段",
                         next_steps=["运行 validate_input.py 查看数据缺口", "补齐 hook/visual 维度所需特征"])
    tier = tier_of(total, sc.get("thresholds", {}))
    tier_labels = sc.get("tier_label_map", {}) or {}
    tier_to_gold = sc.get("tier_to_gold", {}) or {}
    confidence = confidence_of(coverage, mode, sc, dims)
    status_raw = str(sc.get("status", "")).strip()
    calib_raw = str((sc.get("calibration") or {}).get("status", "provisional")).strip().lower()
    calibration_status = calib_raw if calib_raw in ("placeholder", "provisional", "calibrated") else "provisional"
    if status_raw.lower() in ("placeholder", "provisional", "calibrated"):
        calibration_status = status_raw.lower()
    model_status = status_raw or sc.get("model_version", "1.0-frozen")
    frozen = ("frozen" in status_raw.lower()) or ("frozen" in str(sc.get("model_version", "")).lower())
    flags: List[Dict[str, Any]] = []
    if calibration_status == "provisional":
        flags.append({"code": "CALIBRATION_PROVISIONAL", "severity": "warning",
                      "message": "模型结构已冻结（model_spec v1.0-frozen），但校准证据为 provisional（n=17、跨批未通过、中/低档不可分）：可用作内部排序/诊断，对外须声明不承诺点预测精度。"})
    if mode.get("text") == "none":
        flags.append({"code": "degraded_visual_only", "severity": "warning",
                      "message": "无口播文案：仅按画面维度评分，钩子/机制/CTA 不可判断，置信度低。"})
    if mode.get("visual") == "none":
        flags.append({"code": "degraded_text_only", "severity": "warning",
                      "message": "无画面特征：画面说服力维度缺失（占 20% 权重），总分只在钩子维度上归一化，置信度降级。"})
    if mode.get("visual") == "auto_only":
        flags.append({"code": "visual_auto_only", "severity": "info",
                      "message": "画面仅自动指标（无 agent 语义编码）：部分特征用代理值，建议补语义复核。"})
    imputed = sorted({f for d in dims for f in d.get("imputed_features", [])})
    if imputed:
        flags.append({"code": "NEUTRAL_IMPUTED", "severity": "info",
                      "message": f"{len(imputed)} 个特征按 neutral=50 展示但不参与维度分：{imputed[:8]}"})
    if coverage < 0.8:
        flags.append({"code": "low_coverage", "severity": "warning",
                      "message": f"可用维度权重覆盖 {coverage:.2f} < 0.8：结论置信度为 low，需补数据。"})
    if pack is None:
        flags.append({"code": "CATEGORY_FALLBACK", "severity": "warning",
                      "message": "未匹配到品类包：使用通用评分卡与通用建议。"})
    metric_scope = sc.get("metric_scope", {}) or {}
    result = {
        "schema_version": C.SCHEMA_VERSION,
        "model_id": sc.get("model_id", "daoliu-quant"),
        "model_version": sc.get("model_version", "1.0-provisional"),
        "calibration_status": calibration_status,
        "model_status": {
            "label": "已冻结" if frozen else ("占位" if calibration_status == "placeholder" else "已校准"),
            "status": model_status,
            "frozen": frozen,
        },
        "video_id": features_doc.get("video_id"),
        "category_id": features_doc.get("category_id"),
        "mode": mode,
        "overall": {
            "score": total,
            "raw_score": total,
            "grade": tier,
            "grade_label": tier_labels.get(tier, tier),
            "gold_equiv": tier_to_gold.get(tier),
            "percentile": None,
            "coverage": coverage,
            "grade_cap_applied": None,
            "cap_reason": None,
        },
        "dimensions": dims,
        "confidence": confidence,
        "flags": flags,
        "category": {
            "requested": features_doc.get("category_id"),
            "resolved": (pack_meta or {}).get("category_id", features_doc.get("category_id")),
            "pack_version": (pack_meta or {}).get("version"),
            "fallback": pack is None,
        },
        "metric_scope": {
            "target": metric_scope.get("target"),
            "target_batches": metric_scope.get("target_batches"),
            "population": metric_scope.get("population"),
            "not_targets": metric_scope.get("not_targets"),
            "conditional_distribution_warning": metric_scope.get("conditional_distribution_warning"),
        },
        "diagnostics": {
            "total_dimensions": [d["id"] for d in dims if d["in_total_score"]],
            "diagnostic_dimensions": [d["id"] for d in dims if not d["in_total_score"]],
            "missing_features": sorted({f for d in dims for f in d.get("missing_features", [])}),
            "imputed_features": imputed,
            "feature_source_counts": _source_counts(features),
            "weights_main": {d["id"]: d["weight"] for d in dims if d["in_total_score"]},
            "scorecard_status": sc.get("status"),
        },
        "generated_at": C.now_iso(),
    }
    C.validate_schema(result, "score_result.schema.json", context="score_result")
    return result


def _source_counts(features: Dict[str, Any]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for item in features.values():
        if not isinstance(item, dict):
            continue
        counts[item.get("source", "unknown")] = counts.get(item.get("source", "unknown"), 0) + 1
    return counts


# ---------------------------------------------------------------------------
# v2 多因子引擎（委托 score_v2_engine；v1 逻辑保持不变）
# ---------------------------------------------------------------------------
def _main_v2(args: "argparse.Namespace") -> int:
    import score_v2_engine as E
    features_doc = C.load_json(args.features)
    C.validate_schema(features_doc, "feature_vector.schema.json", context="feature_vector")
    input_doc = C.load_json(args.input) if args.input else None
    classification = C.load_json(args.classify) if args.classify else None
    scorecard = C.load_json(args.scorecard_v2) if args.scorecard_v2 else None
    weight_files = None
    if args.indicator_weights or args.dimension_weights or args.class_weights:
        weight_files = E.load_weight_files({"indicator": args.indicator_weights,
                                            "dimension": args.dimension_weights,
                                            "class": args.class_weights})
    result = E.run_score_v2(features_doc, classification, input_doc, scorecard, weight_files)
    C.validate_schema(result, "score_result_v2.schema.json", context="score_result_v2")
    if args.out:
        C.dump_json(result, args.out)
    if args.json or not args.out:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    if not args.quiet and args.out:
        dei = result["dei"]
        C.print_summary("多因子评分完成（v2 / DEI）", [
            f"video_id={result['video_id']}  类别={result['class']['id']} {result['class']['label']} × {result['class']['intent_id']}",
            f"DEI {dei['score']}（{dei['tier_label']}，coverage {dei['coverage']}，类别效应 {dei['class_effect']}）",
            f"敏感性区间 [{dei['sensitivity']['min']}, {dei['sensitivity']['max']}]（±20% 权重）",
            "维度：" + " ".join(f"{d['id']}={d['score']}({d['source']})" for d in result["dimensions"]),
            f"置信度 {result['confidence']['value']}({result['confidence']['label']})  输出: {args.out}",
        ])
        for flag in result["flags"][:8]:
            print(f"  [{flag['severity']}] {flag['code']}")
    return C.EXIT_OK


def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="评分：v1=model_spec 2 维评分卡（0.80×钩子+0.20×画面，S/A/B/C/D）；v2=多因子 DEI（4 效果维度 + 9 指标 + 5 内容因子 + 类别条件化权重）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  # v1（默认，兼容模式）\n"
               "  python scripts/score.py --features /tmp/fv.json --out /tmp/score.json\n"
               "  # v2 多因子 DEI（先分类再评分）\n"
               "  python scripts/score.py --engine v2 --features /tmp/fv.json --input input.json --out /tmp/score_v2.json\n"
               "注：v1 总分 = 0.80×钩子力 + 0.20×画面说服力；v2 DEI = Σ W_d|k × Z_d（权重来自 config/weights/）。")
    parser.add_argument("--engine", choices=["v1", "v2"], default="v1", help="评分引擎：v1（默认，兼容）/ v2（多因子 DEI）")
    parser.add_argument("--features", "-f", required=True, help="feature_vector.json（合并后）")
    parser.add_argument("--scorecard", default=None, help="[v1] 评分卡 JSON（默认 config/scorecard.json）")
    parser.add_argument("--model-spec", default=None, help="[v1] 覆盖评分卡（model_spec.json；支持完整/增量）")
    parser.add_argument("--category-pack", default=None, help="[v1] 品类包路径（默认按 features.category_id 匹配）")
    parser.add_argument("--input", "-i", default=None, help="[v2] 原始 input_video.json（提供指标 I1-I9 的实测值）")
    parser.add_argument("--classify", default=None, help="[v2] classify_result.json（不给则自动调用 classify_video）")
    parser.add_argument("--scorecard-v2", default=None, help="[v2] 多因子评分卡（默认 config/scorecard_v2.json）")
    parser.add_argument("--indicator-weights", default=None, help="[v2] 指标权重 YAML 覆盖")
    parser.add_argument("--dimension-weights", default=None, help="[v2] 维度权重 YAML 覆盖")
    parser.add_argument("--class-weights", default=None, help="[v2] 类别权重 YAML 覆盖")
    parser.add_argument("--out", "-o", default=None, help="score_result.json 输出路径")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON 到 stdout")
    parser.add_argument("--quiet", action="store_true", help="不打印摘要")
    args = parser.parse_args(argv)

    try:
        if args.engine == "v2":
            return _main_v2(args)
        features_doc = C.load_json(args.features)
        C.validate_schema(features_doc, "feature_vector.schema.json", context="feature_vector")
        registry = C.load_feature_registry()
        scorecard = load_scorecard(args.scorecard)
        if args.model_spec:
            scorecard = apply_model_spec(scorecard, C.load_json(args.model_spec))
        pack, meta = None, None
        try:
            if args.category_pack:
                pack, meta = C.load_category_pack(pack_path=args.category_pack)
            else:
                pack, meta, _ = C.resolve_category_pack(features_doc.get("category_id"))
        except SkillError:
            pack, meta = None, None
        result = run_score(features_doc, scorecard, pack, meta, registry)
        if args.out:
            C.dump_json(result, args.out)
        if args.json or not args.out:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        if not args.quiet and args.out:
            o = result["overall"]
            main_dims = "  ".join(f"{d['id']}={d['score']}" for d in result["dimensions"] if d["in_total_score"])
            C.print_summary("评分完成（model_spec v1）", [
                f"video_id={result['video_id']}  model={result['model_version']}  status={result['calibration_status']}",
                f"总分 {o['score']}（coverage {o['coverage']}）→ {o['grade_label']}（gold≈{o['gold_equiv']}）",
                f"计分维度: {main_dims}  置信度={result['confidence']['label']}",
                f"输出: {args.out}",
            ])
            for flag in result["flags"][:6]:
                print(f"  [{flag['severity']}] {flag['code']}")
        return C.EXIT_OK
    except SkillError as exc:
        return error_exit(exc)
    except Exception as exc:  # pragma: no cover
        import traceback
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}"))


if __name__ == "__main__":
    sys.exit(main())
