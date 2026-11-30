#!/usr/bin/env python
"""advice_v2.py — v2 类内优化建议引擎（类别 × 意图 × 维度缺口 → P0/P1 建议）。

规则来自 config/class_advice.yaml（可配置）；输出结构与 advice_output.schema.json 兼容，
供 report v2 的“分阶段建议”章节使用。不写死品类/类内话术。

用法：
  python scripts/advice_v2.py --features fv.json --scores score_v2.json --classify classify.json --out advice_v2.json
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit  # noqa: E402

CATEGORY_STAGE = {"钩子": "S1", "产品介绍": "S2", "CTA机制": "S3", "引导话术": "S4", "画面": "global"}
DIM_CATEGORY = {"D-A": "钩子", "D-B": "产品介绍", "D-C": "CTA机制", "D-D": "画面"}


def load_class_advice() -> Dict[str, Any]:
    from _yaml import load_file
    path = C.CONFIG_DIR / "class_advice.yaml"
    conf = load_file(str(path))
    if not isinstance(conf, dict):
        raise SkillError("CONFIG_INVALID", f"class_advice.yaml 顶层必须是映射：{path}")
    return conf


def _stage_of(category: str) -> str:
    return CATEGORY_STAGE.get(category, "global")


def generate_advice_v2(features_doc: Dict[str, Any], scores: Dict[str, Any],
                       classification: Dict[str, Any], conf: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    conf = conf or load_class_advice()
    class_id = (classification.get("class") or {}).get("id") or "K5"
    intent_id = (classification.get("intent") or {}).get("id") or "C"
    stage_windows: Dict[str, List[Dict[str, float]]] = {}
    for entry in features_doc.get("stage_timeline") or []:
        stage_windows.setdefault(entry.get("stage"), []).append(
            {"start": float(entry.get("start", 0)), "end": float(entry.get("end", 0))})
    items: List[Dict[str, Any]] = []

    def add(rule: Dict[str, Any], source: str, dim_id: str = "") -> None:
        category = rule.get("category", "钩子")
        stage = rule.get("stage") or _stage_of(category)
        items.append({
            "id": f"V2-{len(items) + 1:02d}",
            "rule_id": rule.get("rule_id", f"{source}:{class_id}"),
            "stage": stage,
            "category": category,
            "dimension_id": dim_id,
            "priority": rule.get("priority", "P1"),
            "effort": rule.get("effort", "中"),
            "issue": rule.get("issue", ""),
            "suggestion": rule.get("suggestion", ""),
            "rewrite_example": rule.get("rewrite", rule.get("rewrite_example", "")),
            "timeline": stage_windows.get(stage, []),
            "timeline_hint": {"S1": "钩子（0-3s）", "S2": "产品介绍", "S3": "CTA 机制", "S4": "引导话术"}.get(stage, "全片"),
            "expected_gain": rule.get("expected_gain", ""),
            "evidence": {"features": [], "quotes": [], "frame_evidence": []},
            "playbook_ref": f"class_advice#{source}",
        })

    cls_conf = (conf.get("class_advice") or {}).get(class_id) or {}
    for rule in (cls_conf.get("items") or []):
        add(rule, f"class:{class_id}")
    intent_conf = (conf.get("intent_advice") or {}).get(intent_id) or {}
    for rule in (intent_conf.get("items") or []):
        add(rule, f"intent:{intent_id}")

    # 维度缺口建议（按 DEI 权重从高到低，仅对可用维度）
    dim_advice = conf.get("dimension_advice") or {}
    dims = sorted([d for d in (scores.get("dimensions") or []) if d.get("score") is not None],
                  key=lambda d: float((scores.get("dei", {}).get("weights") or {}).get(d["id"], 0)), reverse=True)
    for dim in dims:
        did = dim["id"]
        rule = dim_advice.get(did) or {}
        if not rule or float(dim["score"]) >= float(rule.get("low_below", 70)):
            continue
        weight = float((scores.get("dei", {}).get("weights") or {}).get(did, 0))
        add({"category": DIM_CATEGORY.get(did, "画面"), "priority": "P0" if weight >= 0.25 else "P1",
             "issue": rule.get("issue", ""), "suggestion": rule.get("suggestion", ""),
             "rewrite": rule.get("rewrite", ""), "expected_gain": f"{did} 提升 8~15 分", "rule_id": f"dim:{did}"},
            f"dimension:{did}", did)

    # 去重 + 排序 + 限条数
    seen = set()
    uniq = []
    for item in items:
        key = (item["category"], item["issue"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(item)
    order = {"P0": 0, "P1": 1, "P2": 2}
    uniq.sort(key=lambda x: order.get(x["priority"], 9))
    uniq = uniq[:8]
    ranking = scores.get("dei", {}).get("score")
    by_category: Dict[str, int] = {}
    by_stage: Dict[str, int] = {}
    for item in uniq:
        by_category[item["category"]] = by_category.get(item["category"], 0) + 1
        by_stage[item["stage"]] = by_stage.get(item["stage"], 0) + 1
    dei = scores.get("dei", {}) or {}
    headline = (f"类别 {class_id} {cls_conf.get('label', '')} × 意图 {intent_id} {intent_conf.get('label', '')}："
                f"DEI {dei.get('score')}（{dei.get('tier_label', '')}），共 {len(uniq)} 条建议。")
    return {
        "schema_version": "1.0.0",
        "advice_id": f"advice-v2-{features_doc.get('video_id')}-{C.now_iso().replace(':', '')}",
        "video_id": features_doc.get("video_id"),
        "category_id": features_doc.get("category_id"),
        "generated_at": C.now_iso(),
        "items": uniq,
        "summary": {
            "headline": headline,
            "top_priorities": [f"{x['category']}：{x['issue'][:28]}" for x in uniq[:3]],
            "by_stage": by_stage,
            "by_category": by_category,
            "estimated_grade_uplift": "框架占位估算：P0 落实可改善对应维度 8~15 分（非因果承诺）",
            "class_focus": cls_conf.get("focus", ""),
            "intent_note": intent_conf.get("note", ""),
            "dei": {"score": dei.get("score"), "tier": dei.get("tier")},
        },
        "disclaimers": (conf.get("general_disclaimers") or [])[:],
    }


def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(description="v2 类内优化建议（类别 × 意图 × 维度缺口，配置驱动）")
    parser.add_argument("--features", "-f", required=True)
    parser.add_argument("--scores", "-s", required=True, help="score_result_v2.json")
    parser.add_argument("--classify", "-c", required=True, help="classify_result.json")
    parser.add_argument("--out", "-o", default=None)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    try:
        features_doc = C.load_json(args.features)
        scores = C.load_json(args.scores)
        classification = C.load_json(args.classify)
        result = generate_advice_v2(features_doc, scores, classification)
        C.validate_schema(result, "advice_output.schema.json", context="advice_v2")
        if args.out:
            C.dump_json(result, args.out)
        if args.json or not args.out:
            import json
            print(json.dumps(result, ensure_ascii=False, indent=2))
        if not args.quiet and args.out:
            C.print_summary("v2 建议生成完成", [
                f"video_id={result['video_id']}  建议数={len(result['items'])}",
                f"类别：{result['summary']['headline'][:80]}",
                f"输出: {args.out}",
            ])
        return C.EXIT_OK
    except SkillError as exc:
        return error_exit(exc)
    except Exception as exc:  # pragma: no cover
        import traceback
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}"))


if __name__ == "__main__":
    sys.exit(main())
