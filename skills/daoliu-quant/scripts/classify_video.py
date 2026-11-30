#!/usr/bin/env python
"""classify_video.py — 先分类 v2.0：K1-K6 内容形态（Gate + 主导证据结构 + 双标签）× A/B1/B2/C 导流意图。

规则全部来自 config/archetypes.yaml（v2 规范：work/research/taxonomy_v2_spec.md）：
  轴1：Gate 准入（G6>G3>G1>G5>G4>G2 优先级）→ primary；K1/K2 等允许配对输出 secondary/mixed；
       UNKNOWN 分支（无 gate 命中 / 证据不足 / 编码矛盾）。
  轴2：A（进房指令一票）、C（无任何行动信号）、B1（挂车）、B2（搜索橱窗）、UNKNOWN（CTA 缺失）。
输出 schema v2（archetype/intent/flags/quality）+ 旧字段别名（class/intent 供 v1 消费方读取）。

用法：
  python scripts/classify_video.py --features /tmp/fv.json --out /tmp/classify.json
  python scripts/classify_video.py --features fv.json --json

退出码：0 成功；2 输入不合法；1 内部错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit  # noqa: E402

DIM_IDS = ["D-A", "D-B", "D-C", "D-D"]
FACTOR_IDS = ["F1_hook", "F2_proof", "F3_mechanism", "F4_visual", "F5_structure"]


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
def load_yaml_conf(path: str, label: str) -> Dict[str, Any]:
    from _yaml import YamlError, load_file
    p = C.resolve_path(path)
    if not p.exists():
        raise SkillError("CONFIG_NOT_FOUND", f"{label} 不存在：{p}",
                         next_steps=["确认 config/archetypes.yaml 与 config/weights/class_weights.yaml 存在"])
    try:
        conf = load_file(str(p))
    except YamlError as exc:
        raise SkillError("CONFIG_PARSE_ERROR", f"{label} YAML 解析失败：{p}", hint=str(exc)) from exc
    if not isinstance(conf, dict):
        raise SkillError("CONFIG_INVALID", f"{label} 顶层必须是映射：{p}")
    return conf


def load_configs(archetypes_path: Optional[str] = None,
                 class_weights_path: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    arch_path = archetypes_path or str(C.CONFIG_DIR / "archetypes.yaml")
    arch = load_yaml_conf(arch_path, "archetypes.yaml")
    cw = load_yaml_conf(class_weights_path or str(C.CONFIG_DIR / "weights" / "class_weights.yaml"), "class_weights.yaml")
    # 配置指纹（供输出可复现）
    try:
        arch["_config_hash"] = hashlib.sha256(Path(C.resolve_path(arch_path)).read_bytes()).hexdigest()[:16]
    except Exception:
        arch["_config_hash"] = "unknown"
    return arch, cw


# ---------------------------------------------------------------------------
# 特征取值 + 条件求值（DSL）
# ---------------------------------------------------------------------------
def _feature_value(features: Dict[str, Any], fid: str) -> Tuple[bool, Any]:
    item = features.get(fid)
    if not isinstance(item, dict) or item.get("status") == "missing" or item.get("value") is None:
        return False, None
    return True, item.get("value")


def _as_number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def eval_signal(signal: Dict[str, Any], features: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """feature 条件命中 → evidence dict；未命中/缺失 → None。"""
    fid = signal.get("feature")
    if not fid:
        return None
    present, value = _feature_value(features, fid)
    if not present:
        return None
    op = signal.get("op", "==")
    expected = signal.get("value")
    if op == "in":
        options = expected if isinstance(expected, list) else [expected]
        matched = str(value) in [str(x) for x in options]
    elif op == "==":
        matched = str(value) == str(expected) or value == expected
    elif op == "!=":
        matched = not (str(value) == str(expected) or value == expected)
    else:
        num, exp = _as_number(value), _as_number(expected)
        if num is None or exp is None:
            return None
        matched = {"<": num < exp, "<=": num <= exp, ">": num > exp, ">=": num >= exp}.get(op, False)
    if not matched:
        return None
    template = signal.get("evidence", f"{fid} {op} {expected}")
    try:
        text = str(template).format(value=value)
    except (KeyError, ValueError):
        text = str(template)
    return {"feature": fid, "value": value, "op": op, "expected": expected,
            "weight": float(signal.get("weight", 1.0)), "text": text}


class Evaluator:
    """支持 all/any/not/{gate}/{intent} 的条件 DSL 求值（带 memo 防循环）。"""

    def __init__(self, arch: Dict[str, Any], features: Dict[str, Any]):
        self.arch = arch
        self.features = features
        self.gates = {g["id"]: g for g in arch.get("gates", [])}
        self.intents = {i["id"]: i for i in arch.get("intents", [])}
        self._gate_memo: Dict[str, bool] = {}
        self._intent_memo: Dict[str, bool] = {}

    def gate_hit(self, gate_id: str) -> bool:
        if gate_id in self._gate_memo:
            return self._gate_memo[gate_id]
        self._gate_memo[gate_id] = False  # 防递归
        gate = self.gates.get(gate_id)
        hit = False
        if gate:
            if "all" in gate:
                hit = all(self.cond(c) for c in gate["all"])
            elif "any" in gate:
                hit = any(self.cond(c) for c in gate["any"])
            else:
                hit = False
        self._gate_memo[gate_id] = hit
        return hit

    def intent_hit(self, intent_id: str) -> bool:
        if intent_id in self._intent_memo:
            return self._intent_memo[intent_id]
        self._intent_memo[intent_id] = False
        conf = self.intents.get(intent_id)
        hit = False
        if conf:
            if "all" in conf:
                hit = all(self.cond(c) for c in conf["all"])
            elif "any" in conf:
                hit = any(self.cond(c) for c in conf["any"])
        self._intent_memo[intent_id] = hit
        return hit

    def cond(self, c: Dict[str, Any]) -> bool:
        if "all" in c:
            return all(self.cond(x) for x in c["all"])
        if "any" in c:
            return any(self.cond(x) for x in c["any"])
        if "not" in c:
            inner = c["not"]
            if isinstance(inner, dict) and "gate" in inner:
                return not self.gate_hit(inner["gate"])
            if isinstance(inner, dict) and "intent" in inner:
                return not self.intent_hit(inner["intent"])
            return not self.cond(inner)
        if "gate" in c:
            return self.gate_hit(c["gate"])
        if "intent" in c:
            return self.intent_hit(c["intent"])
        return eval_signal(c, self.features) is not None

    def evidence(self, c: Dict[str, Any]) -> List[Dict[str, Any]]:
        if "all" in c:
            out = []
            for x in c["all"]:
                out.extend(self.evidence(x))
            return out
        if "any" in c:
            out = []
            for x in c["any"]:
                ev = self.evidence(x)
                if ev:
                    out.extend(ev)
            return out
        if "not" in c or "gate" in c or "intent" in c:
            return []
        ev = eval_signal(c, self.features)
        return [ev] if ev else []


# ---------------------------------------------------------------------------
# 旧信号打分（仅用于 confidence / scores / evidence，不再决定 primary）
# ---------------------------------------------------------------------------
def score_rules(rules: List[Dict[str, Any]], features: Dict[str, Any]) -> List[Dict[str, Any]]:
    results = []
    for rule in rules:
        matched = [ev for ev in (eval_signal(s, features) for s in rule.get("signals", [])) if ev]
        results.append({"id": rule["id"], "label": rule.get("label", rule["id"]),
                        "score": round(sum(ev["weight"] for ev in matched), 4),
                        "min_score": 0.0, "evidence": matched})
    return results


def softmax(scores: Dict[str, float], temperature: float = 1.0) -> Dict[str, float]:
    if not scores:
        return {}
    temp = max(1e-6, float(temperature))
    z = {k: math.exp(float(v) / temp) for k, v in scores.items()}
    total = sum(z.values())
    return {k: round(v / total, 4) for k, v in z.items()} if total else {k: 0.0 for k in scores}


# ---------------------------------------------------------------------------
# 轴1：Gate → primary → 双标签
# ---------------------------------------------------------------------------
def classify_archetype(ev: Evaluator, features: Dict[str, Any], arch: Dict[str, Any]) -> Dict[str, Any]:
    priority = arch.get("priority") or [g["class"] for g in arch.get("gates", [])]
    gate_of_class = {g["class"]: g["id"] for g in arch.get("gates", [])}
    gate_hits = [c for c in priority if ev.gate_hit(gate_of_class.get(c, ""))]
    class_conf = {c["id"]: c for c in arch.get("classes", [])}
    scores = {r["id"]: r["score"] for r in score_rules(arch.get("classes", []), features)}
    confidence_cfg = arch.get("confidence", {}) or {}
    temperature = float(confidence_cfg.get("temperature", 1.6))
    probs = softmax(scores, temperature)

    # 缺失字段统计
    missing_cfg = arch.get("missing", {}) or {}
    critical = missing_cfg.get("critical_fields") or []
    missing_fields = [f for f in critical if not _feature_value(features, f)[0]]
    unknown_threshold = int(missing_cfg.get("unknown_if_missing_gte", 3))

    primary = gate_hits[0] if gate_hits else "UNKNOWN"
    secondary = None
    mixed = 0
    label_weights: Dict[str, float] = {}
    tie_break = "priority" if len(gate_hits) > 1 else "single_gate"
    status = "ok"

    dual = arch.get("dual_label", {}) or {}
    trigger = dual.get("trigger")
    if trigger and all(ev.cond(t) for t in trigger) and primary in ("K1", "K2"):
        # 双强样本：primary 保持 Gate 优先级（taxonomy_v2_sim 54/54 复现），secondary=另一方
        secondary = "K2" if primary == "K1" else "K1"
        mixed = 1
        key = f"{primary}/{secondary}"
        w = (dual.get("label_weights") or {}).get(key) or [0.7, 0.3]
        label_weights = {primary: float(w[0]), secondary: float(w[1])}
        tie_break = "dual_label"
    if not mixed and gate_hits:
        for pair in dual.get("pairs", []):
            p, s = pair.get("primary"), pair.get("secondary")
            if p not in gate_hits or not s:
                continue
            if primary != p:
                continue
            conditions = pair.get("when") or []
            if conditions and not all(ev.cond(c) for c in conditions):
                continue
            secondary, mixed = s, 1
            key = f"{p}/{s}"
            w = (dual.get("label_weights") or {}).get(key) or [0.7, 0.3]
            label_weights = {p: float(w[0]), s: float(w[1])}
            tie_break = "dual_label"
            break

    # 证据（gate + 类信号）
    evidence: List[Dict[str, Any]] = []
    for gate in arch.get("gates", []):
        if gate.get("class") == primary:
            for key in ("all", "any"):
                for c in gate.get(key, []) or []:
                    evidence.extend(ev.evidence(c))
            break
    if not evidence:
        evidence = (next((r["evidence"] for r in score_rules(arch.get("classes", []), features)
                          if r["id"] == primary), []) or [])

    # 置信度：softmax × 混合惩罚 × 缺失惩罚（v2 spec §2.5）
    conf = float(probs.get(primary, 0.25))
    mixed_penalty = float(confidence_cfg.get("mixed_penalty", 0.15))
    missing_penalty = float(confidence_cfg.get("missing_penalty", 0.10))
    conf *= (1.0 - mixed_penalty * mixed)
    conf *= (1.0 - missing_penalty * (len(missing_fields) / max(1, len(critical))))
    conf = round(max(0.05, min(0.98, conf)), 4)

    # UNKNOWN / 低置信
    if not gate_hits:
        status = "UNKNOWN"
        primary = "UNKNOWN"
        secondary = None
        mixed = 0
        label_weights = {}
    elif len(missing_fields) >= unknown_threshold:
        status = "UNKNOWN"
    elif conf < float(confidence_cfg.get("low_confidence_below", 0.45)) or mixed:
        status = "low_confidence"

    insufficient = (arch.get("insufficient_class") or {}).get(primary) or {}
    scope_raw = insufficient.get("dei_calibration", "calibratable")
    scope = "false" if scope_raw is False else str(scope_raw)
    return {
        "primary": primary,
        "primary_label": (class_conf.get(primary) or {}).get("label", primary),
        "secondary": secondary,
        "secondary_label": (class_conf.get(secondary) or {}).get("label", secondary) if secondary else None,
        "mixed": mixed,
        "label_weights": label_weights,
        "confidence": conf,
        "status": status,
        "scores": {k: round(v, 2) for k, v in scores.items()},
        "gate_hits": gate_hits,
        "evidence": evidence[:8],
        "tie_break": tie_break,
        "missing_fields": missing_fields,
        "calibration_scope": scope,
        "calibration_note": insufficient.get("reason"),
    }


# ---------------------------------------------------------------------------
# 轴2：意图（A > C > B1 > B2；UNKNOWN）
# ---------------------------------------------------------------------------
def classify_intent(ev: Evaluator, features: Dict[str, Any], arch: Dict[str, Any]) -> Dict[str, Any]:
    intent_conf = {i["id"]: i for i in arch.get("intents", [])}
    priority = arch.get("intent_priority") or ["A", "C", "B1", "B2"]
    unknown_if_missing = arch.get("intent_unknown_if_missing") or []
    missing = [f for f in unknown_if_missing if not _feature_value(features, f)[0]]
    all_cta_missing = not any(_feature_value(features, f)[0] for f in
                              ("cta_strength", "cta_live_instruction", "cta_urgency", "cta_exclusive"))
    primary = "UNKNOWN"
    conflict = 0
    evidence: List[Dict[str, Any]] = []
    if not all_cta_missing and not missing:
        for iid in priority:
            if ev.intent_hit(iid):
                primary = iid
                for key in ("all", "any"):
                    for c in (intent_conf.get(iid) or {}).get(key, []) or []:
                        evidence.extend(ev.evidence(c))
                break
        if primary == "A":
            present, dest = _feature_value(features, "cta_destination")
            if present and str(dest) == "cart":
                conflict = 1
    conf = 0.85 if primary not in ("UNKNOWN",) else 0.2
    # 代理命中 1 个 → low_confidence（B1 legacy）
    if primary == "B1":
        proxies = [s for s in (intent_conf.get("B1") or {}).get("any", []) or [] if not s.get("feature") == "cta_destination"]
        hits = [s for s in proxies if eval_signal(s, features)]
        present, dest = _feature_value(features, "cta_destination")
        if not present and len(hits) < 2:
            conf = 0.4
    status = "ok" if primary != "UNKNOWN" and conf >= 0.45 else ("UNKNOWN" if primary == "UNKNOWN" else "low_confidence")
    family = (intent_conf.get(primary) or {}).get("family", primary)
    if primary == "UNKNOWN":
        family = "UNKNOWN"
    return {
        "primary": primary,
        "label": (intent_conf.get(primary) or {}).get("label", primary),
        "family": family,
        "confidence": round(conf, 4),
        "status": status,
        "conflict": conflict,
        "evidence": evidence[:8],
        "missing_fields": missing,
    }


# ---------------------------------------------------------------------------
# 类条件化权重（沿用 class_weights.yaml；UNKNOWN → 全局先验）
# ---------------------------------------------------------------------------
def class_weight_profile(class_id: str, intent_family: str, class_weights: Dict[str, Any]) -> Dict[str, Any]:
    dim_table = class_weights.get("dimension_weights", {}) or {}
    factor_prior = class_weights.get("factor_prior", {}) or {}
    factor_delta = (class_weights.get("factor_delta", {}) or {}).get(class_id, {}) or {}
    intent_mods = (class_weights.get("intent_modifiers", {}) or {}).get(intent_family, {}) or {}
    softmax_conf = class_weights.get("softmax", {}) or {}
    temperature = float(softmax_conf.get("temperature", 1.0))
    delta_cap = float(softmax_conf.get("delta_cap", 0.15))
    base = {d: float((dim_table.get(class_id) or {}).get(d, 0.0)) for d in DIM_IDS}
    if sum(base.values()) <= 0:
        base = {d: float((dim_table.get("UNKNOWN") or {}).get(d, 0.25)) for d in DIM_IDS}
        if sum(base.values()) <= 0:
            base = {d: 0.25 for d in DIM_IDS}
    dim_logits = {d: math.log(max(base[d], 1e-9)) + max(-delta_cap, min(delta_cap, float(intent_mods.get(d, 0.0))))
                  for d in DIM_IDS}
    factor_logits = {}
    for f in FACTOR_IDS:
        prior = float(factor_prior.get(f, 1.0 / len(FACTOR_IDS)))
        delta = max(-delta_cap, min(delta_cap, float(factor_delta.get(f, 0.0))))
        factor_logits[f] = math.log(max(prior, 1e-9)) + delta
    return {
        "dimension_weights": softmax(dim_logits, temperature),
        "factor_weights": softmax(factor_logits, temperature),
        "dimension_delta": {d: round(float(intent_mods.get(d, 0.0)), 4) for d in DIM_IDS},
        "factor_delta": {f: round(float(factor_delta.get(f, 0.0)), 4) for f in FACTOR_IDS},
        "method": softmax_conf.get("method", "softmax(log(prior) + delta)"),
        "class_id": class_id,
        "intent_family": intent_family,
    }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def classify(features_doc: Dict[str, Any], arch: Dict[str, Any], class_weights: Dict[str, Any]) -> Dict[str, Any]:
    features = features_doc.get("features") or {}
    ev = Evaluator(arch, features)
    archetype = classify_archetype(ev, features, arch)
    intent = classify_intent(ev, features, arch)
    weight_profile = class_weight_profile(archetype["primary"], intent["family"], class_weights)

    flags_cfg = arch.get("flags", {}) or {}
    flags: Dict[str, int] = {}
    for name in ("is_live_slice", "is_ai_generated"):
        rule = flags_cfg.get(name)
        hit = bool(rule and ev.cond(rule))
        flags[name] = 1 if hit else 0
    needs_review = 0
    if archetype["status"] == "UNKNOWN" or intent["status"] == "UNKNOWN":
        needs_review = 1
    if intent.get("conflict"):
        needs_review = 1
    if intent["primary"] == "A" and intent["confidence"] < 0.6:
        needs_review = 1
    flags["needs_human_review"] = needs_review

    present = [k for k, v in features.items() if isinstance(v, dict) and v.get("status") != "missing"]
    missing_field_count = len(archetype.get("missing_fields") or []) + len(intent.get("missing_fields") or [])
    class_label = archetype["primary_label"]
    intent_legacy = {
        "id": intent["primary"], "label": intent["label"], "family": intent["family"],
        "confidence": intent["confidence"], "score": 1.0 if intent["primary"] != "UNKNOWN" else 0.0,
        "low_confidence": intent["status"] == "low_confidence",
        "status": intent["status"], "conflict": intent["conflict"],
        "sublabel": ({"id": intent["primary"], "label": intent["label"], "confidence": intent["confidence"]}
                     if intent["primary"] in ("B1", "B2") else None),
        "evidence": intent["evidence"],
    }
    intent_out = {**intent, **intent_legacy}
    result = {
        "schema_version": "2.0",
        "classified_at": C.now_iso(),
        "video_id": features_doc.get("video_id"),
        "category_id": features_doc.get("category_id"),
        "archetype": archetype,
        "intent": intent_out,
        "flags": flags,
        "quality": {
            "missing_field_count": missing_field_count,
            "classification_version": arch.get("classification_version", "2.0"),
            "config_hash": arch.get("_config_hash", "unknown"),
            "available_feature_count": len(present),
        },
        "weight_profile": weight_profile,
        # —— 旧字段别名（v1 消费方/报告/评分卡兼容）——
        "class": {
            "id": archetype["primary"], "label": class_label,
            "confidence": archetype["confidence"], "score": archetype["scores"].get(archetype["primary"], 0.0),
            "low_confidence": archetype["status"] == "low_confidence",
            "status": archetype["status"],
            "mixed": archetype["mixed"],
            "primary_archetype": archetype["primary"],
            "secondary_archetype": archetype["secondary"],
            "secondary_label": archetype["secondary_label"],
            "label_weights": archetype["label_weights"],
            "calibration_scope": archetype["calibration_scope"],
            "calibration_note": archetype["calibration_note"],
            "evidence": archetype["evidence"],
        },
        "ranking": {
            "class": [{"id": k, "score": v} for k, v in sorted(archetype["scores"].items(), key=lambda kv: -kv[1])],
            "gate_hits": archetype["gate_hits"],
        },
        "constraint_notes": [],
    }
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="先分类 v2.0：K1-K6 内容形态（Gate+双标签）× A/B1/B2/C 导流意图（含 UNKNOWN）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  python scripts/classify_video.py --features /tmp/fv.json --out /tmp/classify.json\n"
               "  python scripts/classify_video.py --features fv.json --json\n"
               "轴1：K1 利益机制 / K2 效果证明 / K3 教程演示 / K4 叙事情绪 / K5 真人种草 / K6 无口播纯画面 / UNKNOWN\n"
               "轴2：A 强进房 / B1 挂车 / B2 搜索橱窗 / C 无导流意图 / UNKNOWN")
    parser.add_argument("--features", "-f", required=True, help="feature_vector.json（合并后）")
    parser.add_argument("--input", "-i", default=None, help="可选：input_video.json（补充上下文/证据）")
    parser.add_argument("--archetypes", default=None, help="archetypes.yaml 路径")
    parser.add_argument("--class-weights", default=None, help="class_weights.yaml 路径")
    parser.add_argument("--out", "-o", default=None, help="classify_result.json 输出路径")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON 到 stdout")
    parser.add_argument("--quiet", action="store_true", help="不打印摘要")
    args = parser.parse_args(argv)

    try:
        features_doc = C.load_json(args.features)
        C.validate_schema(features_doc, "feature_vector.schema.json", context="feature_vector")
        arch, class_weights = load_configs(args.archetypes, args.class_weights)
        result = classify(features_doc, arch, class_weights)
        if args.out:
            C.dump_json(result, args.out)
        if args.json or not args.out:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        if not args.quiet and args.out:
            arc = result["archetype"]
            it = result["intent"]
            C.print_summary("内容分类完成（v2）", [
                f"video_id={result['video_id']}",
                f"内容形态：{arc['primary']} {arc['primary_label']}（{arc['status']}，置信度 {arc['confidence']}）"
                + (f"；mixed=1 secondary={arc['secondary']} 权重 {arc['label_weights']}" if arc["mixed"] else ""),
                f"导流意图：{it['primary']} {it['label']}（family={it['family']}，{it['status']}）"
                + ("；conflict=1" if it.get("conflict") else ""),
                f"flags：{result['flags']}；类内维度权重：" + " ".join(
                    f"{k}={v}" for k, v in result["weight_profile"]["dimension_weights"].items()),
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
