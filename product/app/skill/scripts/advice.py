#!/usr/bin/env python
"""advice.py — 分阶段优化建议引擎（钩子/产品介绍/CTA 机制/引导话术/画面 五类）。

输入：feature_vector.json + score_result.json（+ 可选 input_video.json 提供产品/价格/直播时间）
规则：config/advice_rules.json（条件 + 问题 + 建议 + 改写模板） × 品类包 advice_library（品类话术）
输出：advice_output.json（每条建议含优先级 P0/P1/P2、时间轴窗口、证据、改写示例）。

用法示例：
  python scripts/advice.py --features /tmp/fv.json --scores /tmp/score.json \
      --input assets/examples/example_input_43.json --out /tmp/advice.json

退出码：0 成功；2 输入不合法；1 内部错误。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit  # noqa: E402


def _as_number(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _condition_ok(cond: Dict[str, Any], features: Dict[str, Any], context: Dict[str, Any]) -> bool:
    """建议规则条件求值：feature 条件或 context 条件（mode/coverage/flags）。"""
    op = cond.get("op", "==")
    expected = cond.get("value")
    if "context" in cond:
        actual = context.get(cond["context"])
        if op == "contains":
            if isinstance(actual, (list, tuple, set)):
                return expected in actual
            return bool(actual) and str(expected) in str(actual)
        if op == "==":
            return actual == expected
        num = _as_number(actual)
        exp = _as_number(expected)
        if num is None or exp is None:
            return False
        return {"<": num < exp, "<=": num <= exp, ">": num > exp, ">=": num >= exp}.get(op, False)
    fid = cond.get("feature")
    item = features.get(fid)
    if op == "is_missing":
        return item is None or item.get("status") == "missing" or item.get("value") is None
    if item is None or item.get("status") == "missing":
        return False
    actual = item.get("value")
    if op in ("==", "!="):
        same = str(actual) == str(expected)
        return same if op == "==" else not same
    num = _as_number(actual)
    exp = _as_number(expected)
    if num is None or exp is None:
        return False
    return {"<": num < exp, "<=": num <= exp, ">": num > exp, ">=": num >= exp}.get(op, False)

PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2}
STAGE_TITLES = {"S1": "钩子（0-3s）", "S2": "产品介绍", "S3": "CTA 机制", "S4": "引导话术", "global": "全片"}
# advice_rules.json 使用旧维度 id（阶段1），映射到 model_spec v1 维度 id
DIM_ALIAS = {"D1_hook": "hook", "D2_proof": "proof", "D3_mechanism": "mech", "D4_cta": "cta",
             "D5_visual": "visual", "D6_structure": "struct", "D0_context": "context"}


def _build_context(features_doc: Dict[str, Any], scores: Dict[str, Any],
                   input_doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    mode = features_doc.get("mode") or {}
    if mode.get("text") == "none":
        mode_name = "visual_only"
    elif mode.get("visual") == "none":
        mode_name = "text_only"
    else:
        mode_name = "full"
    enabled = [d for d in scores.get("dimensions", []) if d.get("score") is not None]
    coverage = round(sum(d["coverage"] * d["weight"] for d in enabled) / max(1e-9, sum(d["weight"] for d in enabled)), 3)
    return {
        "mode": mode_name,
        "coverage": coverage,
        "flags": [f.get("code") for f in scores.get("flags", [])],
        "grade": (scores.get("overall") or {}).get("grade"),
        "score": (scores.get("overall") or {}).get("score"),
        "input": input_doc or {},
    }


def _fill_template(template: str, ctx: Dict[str, Any]) -> str:
    try:
        return template.format(**ctx)
    except (KeyError, IndexError, ValueError):
        return template


def _stage_windows(stage_timeline: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, float]]]:
    windows: Dict[str, List[Dict[str, float]]] = {}
    for entry in stage_timeline or []:
        stage = entry.get("stage")
        if not stage:
            continue
        windows.setdefault(stage, []).append({"start": float(entry.get("start", 0)),
                                              "end": float(entry.get("end", 0))})
    return windows


def _score_of(scores: Dict[str, Any], dimension_id: str) -> Optional[float]:
    for dim in scores.get("dimensions", []):
        if dim.get("id") == dimension_id:
            return dim.get("score")
    return None


def generate_advice(features_doc: Dict[str, Any], scores: Dict[str, Any],
                    rules_conf: Dict[str, Any], pack: Optional[Dict[str, Any]],
                    input_doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    features = features_doc.get("features") or {}
    context = _build_context(features_doc, scores, input_doc)
    pack = pack or {}
    lib = pack.get("advice_library") or {}
    input_doc = input_doc or {}
    category = input_doc.get("category") or {}
    live_ctx = input_doc.get("live_context") or {}
    fill_ctx = {
        "product": category.get("subcategory") or lib.get("product_default") or "本品",
        "category_name": lib.get("category_name") or pack.get("display_name") or "底妆",
        "audience": lib.get("audience_default") or "目标人群",
        "price_hint": category.get("price_band") or "日常价",
        "live_time": live_ctx.get("live_time") or "本场直播",
        "benefit": lib.get("benefit_default") or "核心利益点",
    }
    stage_windows = _stage_windows(features_doc.get("stage_timeline") or [])
    selection = rules_conf.get("selection", {}) or {}
    total_dims = {d["id"] for d in scores.get("dimensions", []) if d.get("in_total_score")}
    matched: List[Dict[str, Any]] = []
    for rule in rules_conf.get("rules", []):
        conds = rule.get("when", [])
        if not conds or not all(_condition_ok(c, features, context) for c in conds):
            continue
        dimension_id = DIM_ALIAS.get(rule.get("dimension_id", ""), rule.get("dimension_id", ""))
        priority = rule.get("priority", "P1")
        dim_score = _score_of(scores, dimension_id)
        if dimension_id in total_dims and dim_score is not None and dim_score < 45 and priority != "P0":
            priority = "P0"
        evidence_features = []
        feature_ids = [rule.get("evidence_feature")] if rule.get("evidence_feature") else []
        for cond in conds:
            if cond.get("feature") and cond["feature"] not in feature_ids:
                feature_ids.append(cond["feature"])
        quotes: List[str] = []
        for fid in feature_ids:
            item = features.get(fid) or {}
            evidence_features.append({"feature": fid, "value": item.get("value"),
                                      "status": item.get("status"), "confidence": item.get("confidence")})
            if item.get("evidence"):
                quotes.append(str(item["evidence"]))
        frame_evidence = []
        if rule.get("category") == "画面" or rule.get("stage") == "global":
            kf = (input_doc.get("keyframes") or {}).get("evidence") or {}
            frames = kf.get("frames") if isinstance(kf, dict) else None
            if frames:
                frame_evidence = [str(f) for f in frames][:5]
        stage = rule.get("stage", "global")
        item = {
            "id": f"{rule['id']}-{len(matched) + 1:02d}",
            "rule_id": rule["id"],
            "stage": stage,
            "category": rule.get("category", "钩子"),
            "dimension_id": dimension_id,
            "priority": priority,
            "effort": rule.get("effort", "中"),
            "issue": rule.get("issue", ""),
            "suggestion": rule.get("suggestion", ""),
            "rewrite_example": _fill_template(rule.get("rewrite_template", ""), fill_ctx),
            "timeline": stage_windows.get(stage, []),
            "timeline_hint": rule.get("timeline_hint", STAGE_TITLES.get(stage, "全片")),
            "expected_gain": rule.get("expected_gain", ""),
            "evidence": {"features": evidence_features, "quotes": quotes,
                         "frame_evidence": frame_evidence},
            "playbook_ref": rule.get("playbook_ref", ""),
            "_dimension_score": dim_score,
        }
        matched.append(item)

    # 去重：同一 (category, dimension_id) 只保留最高优先级的一条；同 rule 只保留一条
    matched.sort(key=lambda x: (PRIORITY_ORDER.get(x["priority"], 9),
                                x["_dimension_score"] if x["_dimension_score"] is not None else 999))
    seen_keys = set()
    deduped: List[Dict[str, Any]] = []
    for item in matched:
        key = (item["category"], item["dimension_id"], item["priority"])
        if key in seen_keys and item["category"] != "引导话术":
            continue
        seen_keys.add(key)
        deduped.append(item)
    p0 = [x for x in deduped if x["priority"] == "P0"]
    p1 = [x for x in deduped if x["priority"] == "P1"][: int(selection.get("max_p1", 4))]
    p2 = [x for x in deduped if x["priority"] == "P2"][: int(selection.get("max_p2", 3))]
    chosen = p0 + p1 + p2
    max_total = int(selection.get("max_total", 8))
    chosen = chosen[:max_total]
    # 保底：至少输出 2 条（取维度分最低的两个维度各一条）
    if len(chosen) < int(selection.get("min_items", 2)):
        by_dim = sorted([d for d in scores.get("dimensions", []) if d.get("score") is not None],
                        key=lambda d: d["score"])
        for dim in by_dim:
            if len(chosen) >= int(selection.get("min_items", 2)):
                break
            if any(x["dimension_id"] == dim["id"] for x in chosen):
                continue
            chosen.append({
                "id": f"FALLBACK-{dim['id']}",
                "rule_id": "FALLBACK",
                "stage": "global",
                "category": "画面" if dim["id"] == "D5_visual" else "产品介绍",
                "dimension_id": dim["id"],
                "priority": "P1",
                "effort": "中",
                "issue": f"{dim['name']}维度得分偏低（{dim['score']}），是当前最大短板之一。",
                "suggestion": "先补齐该维度缺口特征（见 references/feature_dictionary.md），再按 playbook 针对性改写。",
                "rewrite_example": "参考 references/optimization_playbook.md 对应章节，按句式重写关键句。",
                "timeline": [],
                "timeline_hint": "全片",
                "expected_gain": "该维度 +8~15 分",
                "evidence": {"features": [], "quotes": [], "frame_evidence": []},
                "playbook_ref": "playbook",
                "_dimension_score": dim["score"],
            })

    for item in chosen:
        item.pop("_dimension_score", None)
        item["timeline"] = [segment for segment in item["timeline"]] if item["timeline"] else []

    by_stage: Dict[str, int] = {}
    by_category: Dict[str, int] = {}
    for item in chosen:
        by_stage[item["stage"]] = by_stage.get(item["stage"], 0) + 1
        by_category[item["category"]] = by_category.get(item["category"], 0) + 1
    overall = scores.get("overall") or {}
    grade = overall.get("grade", "B")
    top = [f"{x['category']}：{x['issue'].split('：')[0][:26]}" for x in chosen[:3]]
    n0 = sum(1 for x in chosen if x["priority"] == "P0")
    n1 = sum(1 for x in chosen if x["priority"] == "P1")
    n2 = sum(1 for x in chosen if x["priority"] == "P2")
    raise_range = (n0 * 4, n0 * 4 + n1 * 3 + n2 * 1)
    headline = (f"当前 {overall.get('score')} 分（{overall.get('grade_label', grade)}），"
                f"共 {len(chosen)} 条建议（P0 {n0}/P1 {n1}/P2 {n2}）。")
    if chosen:
        headline += f"优先改：{chosen[0]['category']}——{chosen[0]['issue'][:40]}"

    return {
        "schema_version": C.SCHEMA_VERSION,
        "advice_id": f"advice-{features_doc.get('video_id')}-{C.now_iso().replace(':', '')}",
        "video_id": features_doc.get("video_id"),
        "category_id": features_doc.get("category_id"),
        "generated_at": C.now_iso(),
        "items": chosen,
        "summary": {
            "headline": headline,
            "top_priorities": top,
            "by_stage": by_stage,
            "by_category": by_category,
            "estimated_grade_uplift": f"若 P0/P1 全部落实，占位估算 +{raise_range[0]}~{raise_range[1]} 分（阶段1粗估，非承诺）",
        },
        "disclaimers": [
            "建议由规则库 + rubric 自动生成，改写示例中的产品/价格/赠品信息必须由客户确认后才可使用。",
            "评分卡为 model_spec v1.0-provisional：总分只由钩子力(80%)与画面说服力(20%)驱动，其余维度只作诊断；建议中的“预计增益”为规则粗估，非因果承诺。",
            "不得把“平台穿透率/付费占比”当作导流效果；不得承诺“绝对不脱妆/100%遮瑕”等违规表述。",
            "低置信度输入（仅文本/仅画面、文案质量差）下，建议只覆盖已有模态，缺失侧需人工补看。",
        ],
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="分阶段优化建议引擎（钩子/产品介绍/CTA机制/引导话术/画面，含优先级+改写示例+时间轴）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  python scripts/advice.py --features /tmp/fv.json --scores /tmp/score.json --out /tmp/advice.json\n"
               "  python scripts/advice.py --features fv.json --scores score.json --input input.json --out advice.json")
    parser.add_argument("--features", "-f", required=True, help="feature_vector.json")
    parser.add_argument("--scores", "-s", required=True, help="score_result.json")
    parser.add_argument("--input", "-i", default=None, help="可选：原始 input_video.json（提供产品/价格/直播时间/证据帧）")
    parser.add_argument("--rules", default=None, help="建议规则 JSON（默认 config/advice_rules.json）")
    parser.add_argument("--category-pack", default=None, help="品类包路径（默认按 features.category_id 自动匹配）")
    parser.add_argument("--out", "-o", default=None, help="advice_output.json 输出路径")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON 到 stdout")
    parser.add_argument("--quiet", action="store_true", help="不打印摘要")
    args = parser.parse_args(argv)

    try:
        features_doc = C.load_json(args.features)
        scores = C.load_json(args.scores)
        C.validate_schema(features_doc, "feature_vector.schema.json", context="feature_vector")
        input_doc = C.load_json(args.input) if args.input else None
        rules_conf = C.load_advice_rules() if not args.rules else C.load_json(args.rules)
        pack, meta = None, None
        try:
            if args.category_pack:
                pack, meta = C.load_category_pack(pack_path=args.category_pack)
            else:
                pack, meta, _ = C.resolve_category_pack(features_doc.get("category_id"))
        except SkillError:
            pack, meta = None, None
        result = generate_advice(features_doc, scores, rules_conf, pack, input_doc)
        C.validate_schema(result, "advice_output.schema.json", context="advice_output")
        if args.out:
            C.dump_json(result, args.out)
        if args.json or not args.out:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        if not args.quiet and args.out:
            s = result["summary"]
            C.print_summary("优化建议生成完成", [
                f"video_id={result['video_id']}  建议数={len(result['items'])}  "
                f"P0={sum(1 for x in result['items'] if x['priority'] == 'P0')}",
                f"headline: {s['headline'][:90]}",
                f"阶段分布: {s['by_stage']}  类别分布: {s['by_category']}",
                f"输出: {args.out}",
            ])
            for item in result["items"][:3]:
                print(f"  [{item['priority']}][{item['category']}] {item['issue'][:50]}")
        return C.EXIT_OK
    except SkillError as exc:
        return error_exit(exc)
    except Exception as exc:  # pragma: no cover
        import traceback
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}"))


if __name__ == "__main__":
    sys.exit(main())
