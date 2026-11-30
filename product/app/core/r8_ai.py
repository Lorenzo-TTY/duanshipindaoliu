# -*- coding: utf-8 -*-
"""r8_ai.py — Round8：离线基础评估 / 维度补全估算 / 结构化针对性建议。

对应规格 `product_v3_2_round8.md` §2 / §3 / §4：

* :func:`basic_assessment` —— 无 Key 时**永不空白**的离线基础评估：
  基于 `material_index.v1`（口播关键词/时间结构/关键帧）给出
  `content_power_basic`（0–100）+ 4 个效果维度基础分 + 一句说明，全部 `estimated:true`；
  有 Key 时仅对「说明」做 LLM 润色（不改分数；失败回退规则）。
* :func:`complete_dimensions` —— 缺失实测维度用估算补全（0–100，**严禁 0**，`estimated:true`）；
  已有实测分保留；不改变冻结权重/阈值/案例数。
* :func:`build_structured_advice` —— 有 Key 用 deepseek-flash 生成结构化 JSON：
  ``{summary, steps:[{order,time_range,role,quote,issue,rewrite,visual,why,priority}]}``；
  ≥5 步、按时间排序、必须引用本片台词/画面/关键帧；禁空泛短语/逻辑错误；校验失败回退规则。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

try:  # 同包导入（产品运行环境）
    from . import material_ai as MA  # type: ignore
except ImportError:  # pragma: no cover
    import material_ai as MA  # type: ignore

__all__ = [
    "basic_assessment",
    "complete_dimensions",
    "build_structured_advice",
    "sanitize_advice_summary",
    "sanitize_diagnosis_fields",
    "DEFAULT_MODEL",
    "EFFECT_DIMENSIONS",
    "BANNED_PHRASES_EXTRA",
]

DEFAULT_MODEL = "deepseek-flash"
MIN_STEPS = 5
EFFECT_DIMENSIONS = (
    ("D-A", "导流份额"),
    ("D-B", "引流效率"),
    ("D-C", "规模与承接"),
    ("D-D", "内容流量能力"),
)
BANNED_PHRASES_EXTRA = (
    "给证明", "绑定直播间", "前3秒点名人群与利益", "中段给证明", "结尾绑定直播间",
    "提升内容质量", "建议补强钩子", "按四阶段优化", "利益机制型补证明", "教程演示型结论前置",
    "效果证明型补机制", "真人种草型补证据", "剧情型落产品", "整体优化", "全面加强",
)
LOGICAL_ERROR_PATTERNS = (
    "为什么这条视频能带来", "这条视频能带来直播间流量", "因为这条视频能带来",
    "给证明就会", "只要给证明",
)
_HOOK_AUDIENCE = MA._HOOK_AUDIENCE_WORDS
_HOOK_PAIN = MA._HOOK_PAIN_WORDS
_PROOF_WORDS = MA._PROOF_WORDS
_MECHANISM_WORDS = MA._MECHANISM_WORDS
_CTA_WORDS = MA._CTA_WORDS
_ROLE_SET = MA.ALLOWED_ROLES


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _clamp(value: Any, low: float = 8.0, high: float = 95.0) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        num = low
    if num != num:  # NaN
        num = low
    return round(max(low, min(high, num)), 1)


def _index_of(index: Any) -> Dict[str, Any]:
    return MA._unwrap_index(index)


def _segments(index: Dict[str, Any]) -> List[Dict[str, Any]]:
    return MA._timeline(index)


def _seg_start(seg: Dict[str, Any]) -> Optional[float]:
    return MA._seg_time(seg)[0]


def _seg_end(seg: Dict[str, Any]) -> Optional[float]:
    return MA._seg_time(seg)[1]


def _all_text(segments: List[Dict[str, Any]]) -> str:
    return " ".join(MA._seg_text(seg) for seg in segments)


def _has_any(text: str, words) -> bool:
    return any(w in (text or "") for w in words)


def _customer_clean(text: Any, scope: str) -> str:
    return MA.clean_customer_text(text, scope)


def _chat(messages: List[Dict[str, Any]], api_key: Optional[str], model: Optional[str],
          base_url: Optional[str], *, max_tokens: int = 1600) -> Dict[str, Any]:
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
        kwargs: Dict[str, Any] = {"tools": [], "temperature": 0.25, "max_tokens": max_tokens}
        kwargs["model"] = DS.normalize_model(model) if hasattr(DS, "normalize_model") else (model or DEFAULT_MODEL)
        if base_url:
            kwargs["base_url"] = base_url
        return DS.chat(messages, api_key=api_key, **kwargs)
    except Exception as exc:  # pragma: no cover - 防御
        return {"ok": False, "code": "DEEPSEEK_UNAVAILABLE", "message": str(exc)}


def _configured(api_key: Optional[str], base_url: Optional[str]) -> bool:
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
        return DS.is_configured(api_key, base_url)
    except Exception:  # pragma: no cover - 防御
        return bool(api_key)


def _parse_json(text: str) -> Optional[Any]:
    if not isinstance(text, str):
        return None
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    candidates = [s]
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = s.find(opener), s.rfind(closer)
        if 0 <= start < end:
            candidates.append(s[start:end + 1])
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, (dict, list)):
                return obj
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
    return None


def _numbers(text: Any) -> List[str]:
    return [re.sub(r"\s+", "", m) for m in MA._NUMBER_RE.findall("" if text is None else str(text))]


def _num_sig(tokens: Any) -> set:
    """数字签名：忽略单位与 0/0.0 写法差异，用于“不得新增数字”校验。"""
    sig = set()
    for token in tokens if isinstance(tokens, (list, set, tuple)) else []:
        m = re.match(r"(\d+(?:\.\d+)?)", str(token))
        if not m:
            continue
        try:
            sig.add(f"{float(m.group(1)):.6g}")
        except (TypeError, ValueError):
            continue
    return sig


def _banned_phrases() -> List[str]:
    phrases = list(BANNED_PHRASES_EXTRA)
    for item in MA.get_banned_phrases():
        if item not in phrases:
            phrases.append(item)
    return phrases


def _banned_internal_refs() -> List[str]:
    return MA.get_banned_internal_refs()


def _has_banned(text: str) -> bool:
    return any(p in (text or "") for p in _banned_phrases())


def _has_logical_error(text: str) -> bool:
    return any(p in (text or "") for p in LOGICAL_ERROR_PATTERNS)


def _has_internal(text: str) -> bool:
    low = (text or "").lower()
    return any(term.lower() in low for term in _banned_internal_refs())


# ---------------------------------------------------------------------------
# 1) 离线基础评估
# ---------------------------------------------------------------------------
def _extract_features(index: Dict[str, Any]) -> Dict[str, Any]:
    segments = _segments(index)
    duration = MA._duration(index)
    text_all = _all_text(segments)
    transcript_missing = MA._transcript_unavailable(index)
    kf_total = sum(len(MA._keyframes(seg)) for seg in segments)
    first3 = [seg for seg in segments
              if (_seg_start(seg) is not None and _seg_start(seg) < 3.2)]
    first_seg = first3[0] if first3 else (segments[0] if segments else {})
    first_text = MA._seg_text(first_seg) if segments else ""
    first_visual = MA._visual_summary(first_seg) if segments else ""
    first_visual_fact = MA._visual_fact(first_seg) if segments else ""
    last_seg = segments[-1] if segments else {}
    last_text = MA._seg_text(last_seg) if segments else ""

    # 钩子：开头人群/痛点/结果/首帧信息
    hook = 42.0
    lead_window = [MA._seg_text(s) for s in segments if (_seg_start(s) is None or (_seg_start(s) or 0) <= 3.2)]
    lead_text = " ".join(lead_window)
    if _has_any(lead_text, _HOOK_AUDIENCE) or _has_any(lead_text, _HOOK_PAIN):
        hook += 18
    if re.search(r"\d", lead_text):
        hook += 8
    if first_seg and (_seg_start(first_seg) or 0) <= 1.6:
        hook += 6
    if MA._keyframes(first_seg):
        hook += 5
    if first_visual and any(w in first_visual for w in ("对比", "特写", "上脸", "效果", "结果")):
        hook += 5
    if transcript_missing:
        hook = 40 + (8 if MA._keyframes(first_seg) else 0)

    # 证明：证明关键词/演示画面/关键帧密度
    proof_segs = [s for s in segments if _has_any(MA._seg_text(s), _PROOF_WORDS)
                  or any(w in MA._visual_summary(s) for w in ("对比", "上脸", "演示", "实测", "前后"))]
    proof = 34.0 + 42.0 * (len(proof_segs) / max(1, len(segments)))
    proof += min(12.0, kf_total * 1.5)
    if transcript_missing:
        proof = 40.0 + min(15.0, kf_total * 2)

    # 机制：价格/赠品/时间/权益
    mech_segs = [s for s in segments if _has_any(MA._seg_text(s), _MECHANISM_WORDS)]
    mechanism = 38.0 + 45.0 * (len(mech_segs) / max(1, len(segments)))
    if transcript_missing:
        mechanism = 40.0

    # CTA：结尾 5 秒指令
    tail_start = (duration or 0) - 5.0
    tail_text = " ".join(MA._seg_text(s) for s in segments
                         if _seg_start(s) is not None and _seg_start(s) >= max(0.0, tail_start))
    cta = 40.0
    if _has_any(tail_text, _CTA_WORDS) or _has_any(last_text, _CTA_WORDS):
        cta += 22
    if str(last_seg.get("role") or "") == "cta":
        cta += 10
    if re.search(r"\d", tail_text):
        cta += 6
    if transcript_missing:
        cta = 42.0

    # 结构：时长/段数/文本覆盖/关键帧
    structure = 45.0
    if duration is not None:
        if 15 <= duration <= 65:
            structure += 18
        elif duration < 12:
            structure -= 10
        elif duration > 90:
            structure -= 6
    if 3 <= len(segments) <= 12:
        structure += 12
    if len(text_all) >= 40:
        structure += 10
    if kf_total >= 3:
        structure += 8
    if transcript_missing:
        structure = 50.0 if kf_total >= 3 else 42.0

    return {
        "hook": _clamp(hook, 30 if transcript_missing else 18),
        "proof": _clamp(proof, 20),
        "mechanism": _clamp(mechanism, 25),
        "cta": _clamp(cta, 25),
        "structure": _clamp(structure, 30),
        "duration_s": duration,
        "segments_n": len(segments),
        "keyframes_n": kf_total,
        "transcript_source": MA._source_label(index),
        "transcript_missing": transcript_missing,
    }


def _base_dimension_scores(features: Dict[str, Any]) -> List[Dict[str, Any]]:
    hook = float(features["hook"])
    proof = float(features["proof"])
    mech = float(features["mechanism"])
    cta = float(features["cta"])
    structure = float(features["structure"])
    formulas = {
        "D-A": 0.42 * hook + 0.24 * proof + 0.20 * mech + 0.14 * cta,
        "D-B": 0.36 * hook + 0.32 * proof + 0.18 * structure + 0.14 * cta,
        "D-C": 0.40 * mech + 0.30 * cta + 0.16 * proof + 0.14 * hook,
        "D-D": 0.38 * structure + 0.24 * hook + 0.20 * proof + 0.18 * mech,
    }
    out = []
    for dim_id, name in EFFECT_DIMENSIONS:
        out.append({"id": dim_id, "name": name, "score": _clamp(formulas[dim_id], 20.0),
                    "estimated": True, "source": "estimated"})
    return out


def _basic_explanation(features: Dict[str, Any], score: float, dims: List[Dict[str, Any]]) -> str:
    dim_map = {d["id"]: d["score"] for d in dims}
    source = features.get("transcript_source") or "暂无口播文本"
    if features.get("transcript_missing"):
        head = f"离线基础评估：仅画面估算 {score:.1f} 分"
    else:
        head = f"离线基础评估：内容导流力约 {score:.1f} 分"
    parts = [
        f"钩子 {features['hook']:.0f} 分",
        f"证明 {features['proof']:.0f} 分",
        f"机制 {features['mechanism']:.0f} 分",
        f"CTA {features['cta']:.0f} 分",
    ]
    dim_text = f"四维基础：导流份额 {dim_map.get('D-A', 0):.0f}、引流效率 {dim_map.get('D-B', 0):.0f}、规模承接 {dim_map.get('D-C', 0):.0f}、流量能力 {dim_map.get('D-D', 0):.0f}"
    return _customer_clean(
        f"{head}（{source}，{features.get('segments_n', 0)} 段/{features.get('keyframes_n', 0)} 帧）；"
        f"{'；'.join(parts)}；{dim_text}。估算值仅供参考，非实测效果，不承诺成交/ROI。",
        "customer")


def _basic_data(index: Any, mode: str = "customer") -> Dict[str, Any]:
    base = _index_of(index)
    features = _extract_features(base)
    dims = _base_dimension_scores(features)
    score = _clamp(0.30 * features["hook"] + 0.28 * features["proof"]
                   + 0.20 * features["mechanism"] + 0.10 * features["cta"]
                   + 0.12 * features["structure"], 8.0)
    explanation = _basic_explanation(features, score, dims)
    summary = explanation
    return {
        "content_power_basic": score,
        "dimensions": dims,
        "explanation": explanation,
        "summary": summary,
        "features": features,
        "estimated": True,
        "method": "rule",
        "transcript_source": features.get("transcript_source"),
        "duration_s": features.get("duration_s"),
        "segments_n": features.get("segments_n"),
        "keyframes_n": features.get("keyframes_n"),
    }


_BASIC_SYSTEM = (
    "你是短视频内容评估助手。输入是离线规则算出的基础评估数据（分数/四维/特征）。"
    "任务：只把 explanation 改写成 1-2 句商家能看懂的中文说明。\n"
    "硬性规则：不能修改任何分数/维度值；不能新增数字或事实；不得承诺成交/ROI；"
    "不得出现内部模型/技能/权重/文档等词；只输出严格 JSON：{\"explanation\": str}"
)


def basic_assessment(index: Any, api_key: Optional[str] = None, model: Optional[str] = None,
                     base_url: Optional[str] = None, mode: str = "customer") -> Dict[str, Any]:
    """离线基础评估：content_power_basic + 4 维基础分 + 一句说明（estimated=true，永不空白）。

    * 无 Key：规则计算（based on material_index）。
    * 有 Key：仅 LLM 润色 `explanation/summary`（校验数字不新增；失败回退规则）。
    """
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    try:
        data = _basic_data(index, scope)
    except Exception:  # pragma: no cover - 防御
        data = {"content_power_basic": 45.0,
                "dimensions": [{"id": d, "name": n, "score": 45.0, "estimated": True,
                                "source": "estimated"} for d, n in EFFECT_DIMENSIONS],
                "explanation": "离线基础评估：素材信息不足，先按同类参考给出基础估算（仅供参考）。",
                "summary": "离线基础评估：素材信息不足，先按同类参考给出基础估算（仅供参考）。",
                "features": {}, "estimated": True, "method": "fallback",
                "transcript_source": "unavailable", "duration_s": None,
                "segments_n": 0, "keyframes_n": 0}
    result: Dict[str, Any] = {
        "ok": True, "mode": "offline", "mode_scope": scope, "generated_by": "rule",
        "estimated": True, "data": data, "method": data.get("method") or "rule",
    }
    if not _configured(api_key, base_url):
        result["fallback_reason"] = "NO_API_KEY"
        return result
    try:
        payload = {
            "content_power_basic": data["content_power_basic"],
            "dimensions": data["dimensions"],
            "features": {k: v for k, v in (data.get("features") or {}).items()
                         if k in ("hook", "proof", "mechanism", "cta", "structure",
                                  "segments_n", "keyframes_n", "duration_s", "transcript_source")},
            "explanation": data["explanation"],
            "name": "",
        }
        try:
            payload["name"] = _index_of(index).get("name") or ""
        except Exception:
            pass
        user = ("basic_assessment_v1\n基础评估数据（只改写说明，不改分数）：\n"
                + json.dumps(payload, ensure_ascii=False))
        result_llm = _chat([{"role": "system", "content": _BASIC_SYSTEM},
                            {"role": "user", "content": user}],
                           api_key, model, base_url, max_tokens=500)
        parsed = _parse_json(result_llm.get("reply") or "") if result_llm.get("ok") else None
        explanation = ""
        if isinstance(parsed, dict) and isinstance(parsed.get("explanation"), str):
            explanation = parsed["explanation"].strip()
        allowed_numbers = _num_sig(_numbers(json.dumps(payload, ensure_ascii=False)))
        if explanation and len(explanation) <= 240 \
                and _num_sig(_numbers(explanation)).issubset(allowed_numbers) \
                and not _has_banned(explanation) and not _has_internal(explanation) \
                and not _has_logical_error(explanation):
            result["mode"] = "deepseek"
            result["generated_by"] = "rule+llm"
            result["data"] = dict(data, explanation=_customer_clean(explanation, scope),
                                  summary=_customer_clean(explanation, scope), method="rule+llm")
        else:
            result["fallback_reason"] = "LLM_VALIDATION_FAILED"
    except Exception:  # pragma: no cover - 防御
        result["fallback_reason"] = "LLM_ERROR"
    return result


# ---------------------------------------------------------------------------
# 2) 维度补全（缺失/0 → 估算，严禁 0）
# ---------------------------------------------------------------------------
def _existing_dimensions(arg: Any) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """解析入参：既支持 dimensions 列表，也支持 analysis（含 dimensions）或 index。"""
    index: Dict[str, Any] = {}
    dims: List[Dict[str, Any]] = []
    if isinstance(arg, list):
        dims = [x for x in arg if isinstance(x, dict)]
    elif isinstance(arg, dict):
        if isinstance(arg.get("timeline"), list):
            index = arg
        else:
            cand = arg.get("dimensions")
            if isinstance(cand, list):
                dims = [x for x in cand if isinstance(x, dict)]
            elif isinstance(arg.get("data"), dict) and isinstance(arg["data"].get("dimensions"), list):
                dims = [x for x in arg["data"]["dimensions"] if isinstance(x, dict)]
            if isinstance(arg.get("material_index"), dict):
                index = arg["material_index"]
    return dims, index


def complete_dimensions(dimensions_or_analysis: Any, index: Any = None,
                        mode: str = "customer") -> Dict[str, Any]:
    """补全 4 个效果维度：缺失（或 0/非法）→ 内容特征估算（0–100，严禁 0，estimated:true）；
    已有实测分（>0）保留。不改变冻结权重/阈值/案例数。
    """
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    _ = scope
    try:
        existing, embedded_index = _existing_dimensions(dimensions_or_analysis)
        base_index = _index_of(index) if index else embedded_index
        if base_index and _segments(base_index):
            basic_dims = _base_dimension_scores(_extract_features(base_index))
        else:
            priors = {"D-A": 56.0, "D-B": 54.0, "D-C": 52.0, "D-D": 55.0}
            basic_dims = [{"id": d, "name": n, "score": priors[d], "estimated": True,
                           "source": "estimated"} for d, n in EFFECT_DIMENSIONS]
        basic_map = {d["id"]: d["score"] for d in basic_dims}
        dim_map: Dict[str, Dict[str, Any]] = {}
        for raw in existing:
            did = str(raw.get("id") or raw.get("dimension_id") or "").strip()
            name = str(raw.get("name") or raw.get("label") or "")
            if did not in dim_map and did:
                dim_map[did] = raw
            elif not did:
                for cid, cname in EFFECT_DIMENSIONS:
                    if name and (name in cname or cname in name):
                        dim_map[cid] = raw
        out: List[Dict[str, Any]] = []
        estimated_count = 0
        for dim_id, name in EFFECT_DIMENSIONS:
            raw = dim_map.get(dim_id) or {}
            score = raw.get("score")
            try:
                score_num = float(score) if score is not None else None
            except (TypeError, ValueError):
                score_num = None
            if score_num is not None and score_num > 0:
                out.append({
                    "id": dim_id, "name": str(raw.get("name") or name),
                    "score": _clamp(score_num, 1.0),
                    "estimated": bool(raw.get("estimated", False)),
                    "source": str(raw.get("source") or "measured"),
                })
            else:
                estimated_count += 1
                out.append({
                    "id": dim_id, "name": name,
                    "score": _clamp(basic_map.get(dim_id, 55.0), 20.0),
                    "estimated": True, "source": "estimated",
                })
        return {"ok": True, "mode_scope": scope, "dimensions": out,
                "estimated_count": estimated_count,
                "estimated": estimated_count > 0,
                "method": "rule", "note": "估算值非实测，仅用于图表补全与相对比较。"}
    except Exception:  # pragma: no cover - 防御
        return {"ok": False, "code": "DIMENSION_ESTIMATE_FAILED", "dimensions": [],
                "next_steps": ["传入 dimensions 或 material_index"]}


# ---------------------------------------------------------------------------
# 3) 结构化建议
# ---------------------------------------------------------------------------
_STRUCTURED_SYSTEM = (
    "你是短视频导流效果优化顾问，服务商家。根据素材索引与诊断，输出**结构化的逐时间轴建议清单**。\n"
    "硬性规则（违反即无效）：\n"
    "1) 至少 5 个步骤，必须按时间从早到晚排序；time_range 用「开始-结束s」格式（如 0-3s）；\n"
    "2) 每个步骤必须引用本片真实台词（quote 字段，直接摘录）或真实画面事实（无口播时 quote 以「画面：」开头）；\n"
    "3) issue 必须针对本片具体内容；rewrite 给具体改写台词；visual 给具体画面/镜头改法（含关键帧时间更佳）；\n"
    "4) 禁止空泛套话：不得出现「给证明」「绑定直播间」「前3秒点名人群与利益」「提升内容质量」等；\n"
    "5) 禁止逻辑错误表述（如「为什么这条视频能带来直播间流量」）；不得编造未确认的价格/赠品/时间数字；\n"
    "6) 不得出现内部模型/技能/权重/文档/字段等词；不得承诺成交/ROI/效果。\n"
    '只输出严格 JSON：{"summary":str,"steps":[{"order":int,"time_range":str,"role":'
    '"hook|product|proof|mechanism|cta","quote":str,"issue":str,"rewrite":str,"visual":str,'
    '"why":str,"priority":"P0|P1|P2"}]}'
)


def _norm_role(value: Any, default: str = "product") -> str:
    role = str(value or "").strip().lower()
    aliases = {"钩子": "hook", "开头": "hook", "产品": "product", "证明": "proof",
               "机制": "mechanism", "权益": "mechanism", "进房": "cta", "引导": "cta"}
    role = aliases.get(role, role)
    return role if role in _ROLE_SET else default


def _role_default_why(role: str) -> str:
    return {
        "hook": "开头 3 秒决定观众是否停留，点名人群/问题比平铺直叙更有效",
        "product": "观众需要快速知道这是什么产品、对谁有用",
        "proof": "看得见的证据比形容词更有说服力",
        "mechanism": "说清能拿到什么，观众才更愿意进直播间",
        "cta": "明确的下一步动作能减少观众流失",
    }.get(role, "这一段影响观众理解与下一步动作")


def _parse_time_range(text: Any) -> Tuple[Optional[float], Optional[float]]:
    s = str(text or "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:s|秒)?\s*[-–~至]\s*(\d+(?:\.\d+)?)", s)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    if m:
        val = float(m.group(1))
        return val, val
    return None, None


def _match_segment(segments: List[Dict[str, Any]], start: Optional[float],
                   end: Optional[float]) -> Optional[Dict[str, Any]]:
    if start is None and end is None:
        return None
    best = None
    best_gap = 1e9
    for seg in segments:
        seg_start, seg_end = MA._seg_time(seg)
        if seg_start is None or seg_end is None:
            continue
        s = start if start is not None else end
        e = end if end is not None else start
        gap = abs((s or 0) - seg_start) + abs((e or 0) - seg_end)
        if gap < best_gap:
            best, best_gap = seg, gap
    if best is not None and best_gap <= max(1.5, 0.25 * ((_seg_end(best) or 0) - (_seg_start(best) or 0))):
        return best
    return best if best is not None and best_gap <= 2.0 else None


def _step_from_ma_item(item: Dict[str, Any], order: int, seg: Optional[Dict[str, Any]],
                       scope: str) -> Dict[str, Any]:
    start = None
    end = None
    tr = item.get("time_range")
    if isinstance(tr, dict):
        start, end = MA._num(tr.get("start")), MA._num(tr.get("end"))
    elif seg is not None:
        start, end = MA._seg_time(seg)
    if start is None and seg is not None:
        start, end = MA._seg_time(seg)
    label = (f"{start:g}-{end:g}s" if start is not None and end is not None
             else str(tr if isinstance(tr, (str, int, float)) else "全片"))
    role = _norm_role(item.get("role") or (MA._classify_role(seg, order, 1) if seg else "product"))
    quote = str(item.get("transcript") or "").strip()
    visual_fact = str(item.get("visual_fact") or "").strip()
    if not quote and visual_fact:
        quote = "画面：" + visual_fact
    if not quote:
        quote = "画面：" + (MA._visual_summary(seg) if seg else "本片画面")
    issue = _customer_clean(item.get("issue") or "", scope)
    rewrite = _customer_clean(item.get("after") or item.get("rewrite") or "", scope)
    vf = item.get("visual_fix") if isinstance(item.get("visual_fix"), dict) else {}
    visual = _customer_clean(vf.get("action") or item.get("visual") or "按这段画面重点加字幕/特写", scope)
    why = _customer_clean(item.get("why") or _role_default_why(role), scope)
    priority = str(item.get("priority") or "P1").upper()
    if priority not in ("P0", "P1", "P2"):
        priority = "P1"
    return {"order": order, "time_range": label, "start": start, "end": end,
            "role": role, "quote": quote[:220], "issue": issue[:220],
            "rewrite": rewrite[:240], "visual": visual[:220], "why": why[:200],
            "priority": priority}


def _split_text_chunks(text: str, n: int) -> List[str]:
    text = str(text or "").strip()
    if not text:
        return []
    parts = [x.strip() for x in re.split(r"(?<=[。！？!?；;\n])", text) if x and x.strip()]
    if len(parts) >= n:
        buckets: List[List[str]] = [[] for _ in range(n)]
        for i, part in enumerate(parts):
            buckets[min(n - 1, i * n // len(parts))].append(part)
        return ["".join(b) for b in buckets if b]
    if len(parts) == 0:
        parts = [text]
    # 句子不足：按长度切分（仍引用原文片段）
    size = max(2, len(text) // n + 1)
    chunks = [text[i:i + size] for i in range(0, len(text), size)]
    return [c for c in chunks[:n] if c.strip()]


def _index_text(index: Dict[str, Any]) -> str:
    transcript = index.get("transcript")
    if isinstance(transcript, dict) and isinstance(transcript.get("text"), str):
        return transcript["text"]
    if isinstance(transcript, str):
        return transcript
    for key in ("text", "raw_text", "transcript_text"):
        if isinstance(index.get(key), str) and index[key].strip():
            return index[key]
    segments = _segments(index)
    return "".join(MA._seg_text(s) for s in segments)


def _index_visual_fact(index: Dict[str, Any]) -> str:
    visual = index.get("visual")
    if isinstance(visual, dict):
        for key in ("summary", "description", "action"):
            if isinstance(visual.get(key), str) and visual[key].strip():
                return visual[key].strip()
    segments = _segments(index)
    for seg in segments:
        fact = MA._visual_fact(seg)
        if fact and "暂无可读的画面描述" not in fact:
            return fact
    kfs = index.get("keyframes")
    if isinstance(kfs, list) and kfs:
        return "本片关键帧画面"
    name = str(index.get("name") or "")
    return name


def _synthetic_segments(index: Dict[str, Any], n: int = 5) -> List[Dict[str, Any]]:
    """1 段/无段时用本片文本/画面合成 n 个虚拟时间窗分段（不伪造台词）。"""
    duration = _seg_duration(index) or 30.0
    text = _index_text(index)
    visual = _index_visual_fact(index)
    chunks = _split_text_chunks(text, n)
    width = max(1.0, float(duration) / n)
    out = []
    roles = ("hook", "product", "proof", "mechanism", "cta")
    for i in range(n):
        start = round(i * width, 2)
        end = round(min(float(duration), (i + 1) * width), 2)
        chunk = chunks[i] if i < len(chunks) else ""
        seg = {
            "id": f"virtual_{i + 1:02d}", "start": start, "end": end,
            "transcript": {"text": chunk},
            "role": roles[i] if i < len(roles) else "product",
            "visual": {"summary": visual if (visual and not chunk) else ""},
        }
        out.append(seg)
    return out


def _seg_duration(index_or_segments: Any) -> Optional[float]:
    if isinstance(index_or_segments, dict):
        d = MA._duration(index_or_segments)
        if d is not None:
            return d
        d = MA._num(index_or_segments.get("duration_s"))
        if d is not None:
            return d
    return None


def _window_steps(index: Dict[str, Any], scope: str, need: int = MIN_STEPS) -> List[Dict[str, Any]]:
    """按时间窗生成本片具体步骤（1 段/无段也能 ≥5 条，不整片一句）。"""
    segments = _segments(index)
    duration = _seg_duration(index) or (MA._duration(index) if isinstance(index, dict) else None) or 30.0
    text_all = _index_text(index)
    root_visual = _index_visual_fact(index)
    chunks = _split_text_chunks(text_all, need)
    width = max(1.0, float(duration) / max(1, need))
    roles = ("hook", "product", "proof", "mechanism", "cta")
    out: List[Dict[str, Any]] = []
    for i in range(need):
        start = round(i * width, 2)
        end = round(min(float(duration), (i + 1) * width), 2)
        label = f"{start:g}-{end:g}s"
        overlapping = [seg for seg in segments
                       if _seg_start(seg) is not None and _seg_end(seg) is not None
                       and _seg_start(seg) < end and _seg_end(seg) > start]
        seg_text = "".join(MA._seg_text(seg) for seg in overlapping).strip()
        seg_visual = MA._visual_fact(overlapping[0]) if overlapping else ""
        chunk = chunks[i] if i < len(chunks) else ""
        text_ref = seg_text or chunk
        if text_ref:
            quote = text_ref[:120]
        else:
            visual_ref = seg_visual or root_visual or "画面未提供描述"
            quote = f"画面：{label} 处（{visual_ref[:60]}）"
        role = roles[i] if i < len(roles) else "product"
        if overlapping:
            try:
                role = _norm_role(overlapping[0].get("role") or role, default=role)
            except Exception:
                pass
        if role == "hook":
            issue = f"{label} 这一段（「{quote[:22]}」）没有直接点名人群或结果，观众缺少停下来的理由"
            rewrite = f"把「{quote[:18]}」改成先点名人群+问题、再给结果的说法，再接原内容"
            visual = f"在 {start:g} 秒关键帧上加一行大字钩子/人数字幕"
            priority = "P0"
        elif role == "proof":
            issue = f"{label} 这一段只有「{quote[:22]}」，缺少可对照的证据（对比/实测/上脸）"
            rewrite = f"把「{quote[:18]}」改成可验证表述：结合画面说出具体证据和判断标准"
            visual = f"在 {start:g} 秒切近景/前后对比，关键位置加字幕标注"
            priority = "P0"
        elif role == "mechanism":
            issue = f"{label} 这一段没有说清权益/适用条件（现有内容「{quote[:22]}」）"
            rewrite = f"把「{quote[:18]}」扩展成清楚的利益说明（价格/赠品/时间以直播间实际为准）"
            visual = f"在 {start:g} 秒叠权益字幕条，重要信息加粗"
            priority = "P1"
        elif role == "cta":
            issue = f"{label} 这一段没有明确进直播间指令（现有内容「{quote[:22]}」）"
            rewrite = f"把「{quote[:18]}」换成明确动作：点关注+预约，开播进直播间"
            visual = f"在 {end:g} 秒前 2 秒叠全屏大字 CTA"
            priority = "P0"
        else:
            issue = f"{label} 这一段（「{quote[:22]}」）没有说清产品和适用人群"
            rewrite = f"把「{quote[:18]}」改成先点名人群/场景、再说产品卖点的说法"
            visual = f"在 {start:g} 秒加产品特写/人群字幕"
            priority = "P1"
        out.append({
            "order": i + 1, "time_range": label, "start": start, "end": end,
            "role": role, "quote": quote[:220], "issue": _customer_clean(issue, scope)[:220],
            "rewrite": _customer_clean(rewrite, scope)[:240],
            "visual": _customer_clean(visual, scope)[:220],
            "why": _customer_clean(_role_default_why(role), scope)[:200],
            "priority": priority,
        })
    return out


def _clean_steps(steps: List[Dict[str, Any]], scope: str) -> List[Dict[str, Any]]:
    """过滤空泛/逻辑错误/内部词/非法字段的步骤。"""
    out = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        text = " ".join(str(step.get(k) or "") for k in ("quote", "issue", "rewrite", "visual", "why"))
        if not step.get("quote") or not step.get("issue") or not step.get("rewrite") or not step.get("visual"):
            continue
        if _has_banned(text) or _has_internal(text) or _has_logical_error(text):
            continue
        out.append(step)
    return out


def _topup_steps(steps: List[Dict[str, Any]], index: Dict[str, Any], scope: str,
                 need: int = MIN_STEPS) -> List[Dict[str, Any]]:
    """去重同一时间段 + 不足 need 时用时间窗步骤补齐。"""
    out: List[Dict[str, Any]] = []
    used = set()
    for step in steps:
        key = round(float(step.get("start") or 0), 2)
        if key in used:
            continue
        used.add(key)
        out.append(step)
    if len(out) >= need:
        out.sort(key=lambda x: (x.get("start") if x.get("start") is not None else 1e9))
        for i, step in enumerate(out, 1):
            step["order"] = i
        return out
    windows = _window_steps(index, scope, max(need, MIN_STEPS))
    for step in windows:
        if len(out) >= need:
            break
        key = round(float(step.get("start") or 0), 2)
        if key in used:
            continue
        out.append(step)
        used.add(key)
    out.sort(key=lambda x: (x.get("start") if x.get("start") is not None else 1e9))
    for i, step in enumerate(out, 1):
        step["order"] = i
    return out


def _sanitize_summary(summary: str, index: Dict[str, Any], diagnosis: Optional[Dict[str, Any]],
                      scope: str, fallback_summary: str = "") -> str:
    text = _customer_clean(summary or "", scope)[:240]
    if text and not _has_banned(text) and not _has_internal(text) and not _has_logical_error(text):
        return text
    fallback = _customer_clean(fallback_summary or "", scope).strip()
    if fallback and not _has_banned(fallback) and not _has_internal(fallback) and not _has_logical_error(fallback):
        return fallback[:240]
    try:
        b = basic_assessment(index, mode=scope)
        fallback = (b.get("data") or {}).get("summary") or ""
    except Exception:
        fallback = ""
    if not fallback:
        fallback = "离线基础评估：先按本片素材给出逐段建议。"
    return _customer_clean(fallback, scope)[:240]


def _rule_steps(index: Dict[str, Any], diagnosis: Optional[Dict[str, Any]], scope: str,
                fallback_summary: str = "") -> Tuple[str, List[Dict[str, Any]]]:
    segments = _segments(index)
    adv = {}
    try:
        adv = MA.build_segment_advice(index, diagnosis=diagnosis, mode="customer")
    except Exception:  # pragma: no cover - 防御
        adv = {}
    items = ((adv.get("data") or {}).get("segment_advice") or []) if isinstance(adv, dict) else []
    steps: List[Dict[str, Any]] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        tr = item.get("time_range") if isinstance(item.get("time_range"), dict) else {}
        start, end = MA._num(tr.get("start")), MA._num(tr.get("end"))
        seg = _match_segment(segments, start, end)
        step = _step_from_ma_item(item, idx + 1, seg, scope)
        steps.append(step)
    # 补足 ≥5：按分段生成具体步骤
    if len(steps) < MIN_STEPS and segments:
        used_starts = {round(s.get("start"), 2) for s in steps if s.get("start") is not None}
        for idx, seg in enumerate(segments):
            if len(steps) >= MIN_STEPS:
                break
            start, end = MA._seg_time(seg)
            key = round(start or 0, 2)
            if key in used_starts:
                continue
            text = MA._seg_text(seg)
            visual_fact = MA._visual_fact(seg)
            role = _norm_role(seg.get("role") or MA._classify_role(seg, idx, len(segments)))
            quote = text[:200] if text else "画面：" + visual_fact[:120]
            issue = (f"这一段（{MA._time_label(start, end)}）台词/画面信息偏泛，缺少具体人群或结果"
                     if text else f"这一段（{MA._time_label(start, end)}）只有画面，缺少文字点明重点")
            rewrite = (f"把「{text[:20]}」改成点名人群+具体结果的说法，再接原来的卖点"
                       if text else "加一行字幕：点名人群+这一段的重点（按本片画面实际写）")
            step = {
                "order": len(steps) + 1,
                "time_range": f"{start:g}-{end:g}s" if start is not None and end is not None else "全片",
                "start": start, "end": end, "role": role,
                "quote": quote[:220],
                "issue": _customer_clean(issue, scope)[:220],
                "rewrite": _customer_clean(rewrite, scope)[:240],
                "visual": _customer_clean(f"在 {MA._time_label(start, end)} 加字幕/关键帧特写，突出这一段重点", scope)[:220],
                "why": _customer_clean(_role_default_why(role), scope)[:200],
                "priority": "P1",
            }
            steps.append(step)
            used_starts.add(key)
    steps = _clean_steps(steps, scope)
    steps = _topup_steps(steps, index, scope)
    steps.sort(key=lambda x: (x.get("start") if x.get("start") is not None else 1e9))
    for i, step in enumerate(steps, 1):
        step["order"] = i
    summary = ""
    if isinstance(diagnosis, dict):
        diag = diagnosis.get("data") if isinstance(diagnosis.get("data"), dict) else diagnosis
        conclusion = str(diag.get("conclusion") or "").strip()
        basic_guess = ""
        if conclusion:
            summary = _customer_clean(conclusion, scope)[:200]
    if not summary:
        try:
            basic = basic_assessment(index, mode=scope)
            summary = (basic.get("data") or {}).get("summary") or "离线基础评估：先按本片素材给出逐段建议。"
        except Exception:  # pragma: no cover - 防御
            summary = "离线基础评估：先按本片素材给出逐段建议。"
    if steps:
        top_issue = steps[0].get("issue") or ""
        if top_issue and top_issue[:12] not in summary:
            summary = (summary.rstrip("。") + "；优先改：" + top_issue[:60] + "。")[:240]
    return _sanitize_summary(summary, index, diagnosis, scope, fallback_summary), steps


def _validate_llm_steps(parsed: Any, segments: List[Dict[str, Any]], index: Dict[str, Any],
                        scope: str) -> List[Dict[str, Any]]:
    if not isinstance(parsed, dict):
        return []
    raw_steps = parsed.get("steps")
    if not isinstance(raw_steps, list):
        return []
    allowed_numbers = _num_sig(_numbers(json.dumps(index, ensure_ascii=False, default=str)))
    out: List[Dict[str, Any]] = []
    for raw in raw_steps:
        if not isinstance(raw, dict):
            continue
        tr_raw = raw.get("time_range")
        start, end = _parse_time_range(tr_raw)
        seg = _match_segment(segments, start, end)
        if seg is None:
            continue
        seg_start, seg_end = MA._seg_time(seg)
        role = _norm_role(raw.get("role") or (seg.get("role") if seg else "product"))
        quote = str(raw.get("quote") or "").strip()
        text = MA._seg_text(seg)
        visual_fact = MA._visual_fact(seg)
        if text:
            if not quote or quote[:12] not in text:
                continue
        else:
            if not quote or not (quote[:8] in ("画面：" + visual_fact) or quote[:8] == "画面："):
                if not (quote and visual_fact and quote.replace("画面：", "")[:10] in visual_fact):
                    continue
        issue = _customer_clean(raw.get("issue") or "", scope).strip()
        rewrite = _customer_clean(raw.get("rewrite") or "", scope).strip()
        visual = _customer_clean(raw.get("visual") or "", scope).strip()
        why = _customer_clean(raw.get("why") or "", scope).strip()
        priority = str(raw.get("priority") or "P1").upper()
        if not issue or not rewrite or not visual:
            continue
        if priority not in ("P0", "P1", "P2"):
            priority = "P1"
        joined = " ".join([issue, rewrite, visual, why])
        if _has_banned(joined) or _has_internal(joined) or _has_logical_error(joined):
            continue
        new_numbers = _num_sig(_numbers(rewrite + issue + visual + why)) - allowed_numbers
        if new_numbers:
            continue
        out.append({
            "order": len(out) + 1,
            "time_range": f"{seg_start:g}-{seg_end:g}s" if seg_start is not None and seg_end is not None else str(tr_raw),
            "start": seg_start, "end": seg_end, "role": role,
            "quote": quote[:220], "issue": issue[:220], "rewrite": rewrite[:240],
            "visual": visual[:220], "why": (why or _role_default_why(role))[:200],
            "priority": priority,
        })
    return out


def build_structured_advice(index: Any, diagnosis: Optional[Dict[str, Any]] = None,
                            basic: Optional[Dict[str, Any]] = None,
                            api_key: Optional[str] = None, model: Optional[str] = None,
                            base_url: Optional[str] = None, mode: str = "customer") -> Dict[str, Any]:
    """结构化针对性建议：{summary, steps:[{order,time_range,role,quote,issue,rewrite,visual,why,priority}]}。

    * 有 Key：deepseek-flash 生成 JSON；严格校验（≥5/时间排序/引用本片/禁空泛句/无内部词/不编数字）；
      校验不足时用规则步骤补齐；失败整体回退规则。
    * 无 Key：规则从 material_ai 逐段建议转成步骤，同样引用本片台词/画面。
    """
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    base = _index_of(index)
    original_base = base
    pre_fallback = ""
    try:
        pre_basic = basic_assessment(original_base, mode=scope)
        pre_fallback = str((pre_basic.get("data") or {}).get("summary") or "")
    except Exception:
        pre_fallback = ""
    segments = _segments(base)
    if not segments:
        base = dict(base) if isinstance(base, dict) else {}
        segments = _synthetic_segments(base, MIN_STEPS)
        if segments:
            base["timeline"] = segments
            base.setdefault("duration_s", (_seg_duration(base) or 30.0))
            base.setdefault("source", {"transcript": {"source": "unavailable"}})
        else:
            steps = _window_steps(base, scope, MIN_STEPS)
            return {"ok": True, "mode": "offline", "mode_scope": scope, "generated_by": "rule",
                    "estimated": True,
                    "data": {"summary": _sanitize_summary("", base, diagnosis, scope, pre_fallback),
                             "steps": steps, "step_count": len(steps)},
                    "warnings": ["EMPTY_TIMELINE_ESTIMATED"]}
    elif len(segments) <= 2:
        # 1-2 段：不能整片一句；按真实时长/台词拆成 ≥5 个时间窗分段
        original = base
        synthetic = _synthetic_segments(original, MIN_STEPS)
        if synthetic:
            base = dict(base)
            base["timeline"] = synthetic
            base.setdefault("duration_s", _seg_duration(original) or 30.0)
            segments = synthetic
    summary, rule_steps = _rule_steps(base, diagnosis, scope, pre_fallback)
    result: Dict[str, Any] = {
        "ok": True, "mode": "offline", "mode_scope": scope, "generated_by": "rule",
        "data": {"summary": summary, "steps": rule_steps[:10], "step_count": len(rule_steps[:10])},
        "estimated": True,
    }
    if not _configured(api_key, base_url):
        result["fallback_reason"] = "NO_API_KEY"
        return result
    result["llm_attempted"] = True
    result["mode"] = "deepseek"
    result["generated_by"] = "rule_fallback"
    payload = {
        "segments": [
            {"id": str(seg.get("id") or f"seg_{i + 1:02d}"),
             "start": MA._seg_time(seg)[0], "end": MA._seg_time(seg)[1],
             "role": _norm_role(seg.get("role") or MA._classify_role(seg, i, len(segments))),
             "transcript": MA._seg_text(seg)[:400],
             "visual": MA._visual_fact(seg)[:200],
             "keyframes": [{"t": MA._num(k.get("t")), "url": k.get("url")}
                           for k in MA._keyframes(seg)[:3]]}
            for i, seg in enumerate(segments)
        ],
        "diagnosis": _diag_summary(diagnosis),
        "basic": basic or {},
        "name": base.get("name") or "",
    }
    user = ("structured_advice_v1\n请根据素材分段与诊断输出至少 5 个按时间排序的步骤：\n"
            + json.dumps(payload, ensure_ascii=False))
    try:
        resp = _chat([{"role": "system", "content": _STRUCTURED_SYSTEM},
                      {"role": "user", "content": user}],
                     api_key, model or DEFAULT_MODEL, base_url, max_tokens=2600)
        llm_error = "" if resp.get("ok") else str(resp.get("code") or "LLM_ERROR")
        parsed = _parse_json(resp.get("reply") or "") if resp.get("ok") else None
        llm_steps = _validate_llm_steps(parsed, segments, base, scope)
        llm_summary = ""
        if isinstance(parsed, dict) and isinstance(parsed.get("summary"), str):
            llm_summary = _customer_clean(parsed["summary"].strip(), scope)[:240]
            if _has_banned(llm_summary) or _has_internal(llm_summary) or _has_logical_error(llm_summary):
                llm_summary = ""
            allowed_numbers = _num_sig(_numbers(json.dumps(payload, ensure_ascii=False)))
            if _num_sig(_numbers(llm_summary)) - allowed_numbers:
                llm_summary = ""
        if len(llm_steps) >= MIN_STEPS:
            steps = _clean_steps(llm_steps, scope)[:12]
            steps = _topup_steps(steps, base, scope)
            steps.sort(key=lambda x: (x.get("start") if x.get("start") is not None else 1e9))
            for i, step in enumerate(steps, 1):
                step["order"] = i
            result.update({"mode": "deepseek", "generated_by": "llm"})
            result["data"] = {"summary": _sanitize_summary(llm_summary or summary, base, diagnosis, scope, pre_fallback),
                              "steps": steps, "step_count": len(steps)}
            return result
        # LLM 不足：合法项 + 规则补齐，保持 ≥5 并按时间排序
        merged: List[Dict[str, Any]] = list(llm_steps)
        seen = {round(x.get("start") or 0, 2) for x in merged}
        for step in rule_steps:
            if len(merged) >= max(MIN_STEPS, len(llm_steps)):
                break
            key = round(step.get("start") or 0, 2)
            if key in seen:
                continue
            merged.append(step)
            seen.add(key)
        merged = _clean_steps(merged, scope)
        merged = _topup_steps(merged, base, scope)
        merged.sort(key=lambda x: (x.get("start") if x.get("start") is not None else 1e9))
        for i, step in enumerate(merged, 1):
            step["order"] = i
        result["mode"] = "deepseek"
        result["generated_by"] = "llm+rule" if llm_steps else "rule_fallback"
        result["fallback_reason"] = llm_error or "LLM_VALIDATION_INSUFFICIENT"
        if llm_error:
            result["llm_error"] = llm_error
        result["data"] = {"summary": _sanitize_summary(llm_summary or summary, base, diagnosis, scope),
                          "steps": merged[:12], "step_count": len(merged[:12])}
        return result
    except Exception as exc:  # pragma: no cover - 防御
        result["mode"] = "deepseek"
        result["generated_by"] = "rule_fallback"
        result["fallback_reason"] = "LLM_ERROR"
        result["llm_error"] = str(exc)[:200]
        return result


def _field_bad(text: Any) -> bool:
    value = str(text or "")
    return _has_banned(value) or _has_internal(value) or _has_logical_error(value)


def sanitize_diagnosis_fields(diagnosis: Any, index: Any = None,
                              mode: str = "customer") -> Dict[str, Any]:
    """清洗诊断顶层字段（conclusion / issues / advice_top3）：
    含空泛句/逻辑错误/内部词时，用本片结构化步骤（台词/画面/时间窗）替换为具体自然语言。
    返回 {ok,data:清洗后的诊断,replaced:字段列表,source:"r8_ai",mode_scope}；不修改入参。
    """
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    if not isinstance(diagnosis, dict):
        return {"ok": False, "code": "INVALID_DIAGNOSIS"}
    diag = json.loads(json.dumps(diagnosis, ensure_ascii=False, default=str))
    base = _index_of(index) if index else {}
    steps: List[Dict[str, Any]] = []
    summary = ""
    try:
        if base and _segments(base):
            adv = build_structured_advice(base, diagnosis=diag, mode=scope)
            steps = [x for x in (((adv.get("data") or {}).get("steps")) or []) if isinstance(x, dict)]
            summary = str((adv.get("data") or {}).get("summary") or "")
        if not steps and base:
            steps = _window_steps(base, scope, MIN_STEPS)
    except Exception:  # pragma: no cover - 防御
        steps = []
    replaced: List[str] = []

    def pick_step(i: int) -> Dict[str, Any]:
        if not steps:
            return {}
        return steps[min(i, len(steps) - 1)]

    out = diag
    # conclusion
    conclusion = str(diag.get("conclusion") or "")
    if _field_bad(conclusion):
        clean_summary = summary if summary and not _field_bad(summary) else ""
        if not clean_summary:
            first = pick_step(0)
            clean_summary = ("本片按时间轴给出具体改法，优先改：" + str(first.get("issue") or "开头 3 秒"))[:200]
        out["conclusion"] = _customer_clean(clean_summary, scope)[:240]
        replaced.append("conclusion")
    else:
        out["conclusion"] = _customer_clean(conclusion, scope)[:240]
    # issues
    issues = [x for x in (diag.get("issues") or []) if isinstance(x, dict)]
    new_issues = []
    for i, issue in enumerate(issues):
        title = str(issue.get("title") or "")
        detail = str(issue.get("detail") or "")
        step = pick_step(i)
        item = dict(issue)
        evidence = dict(issue.get("evidence")) if isinstance(issue.get("evidence"), dict) else {}
        if (title and _field_bad(title)) or (detail and _field_bad(detail)):
            if step:
                item["title"] = _customer_clean(step.get("issue") or "", scope)[:80]
                item["detail"] = _customer_clean(
                    f"{step.get('time_range')} 原台词「{step.get('quote')}」；问题：{step.get('issue')}；"
                    f"改法：{step.get('rewrite')}；画面：{step.get('visual')}", scope)[:240]
                evidence["time_window"] = step.get("time_range")
                replaced.append(f"issues[{i}]")
            else:
                item["title"] = "本段素材信息不足"
                item["detail"] = "这一段缺少可读台词/画面，建议补充素材后重跑。"
                replaced.append(f"issues[{i}]")
        else:
            item["title"] = _customer_clean(title, scope)[:80]
            item["detail"] = _customer_clean(detail, scope)[:240]
        item["evidence"] = evidence
        new_issues.append(item)
    if new_issues:
        out["issues"] = new_issues[:3]
    # advice_top3
    advice = [x for x in (diag.get("advice_top3") or []) if isinstance(x, dict)]
    new_advice = []
    for i, item in enumerate(advice):
        step = pick_step(i)
        fields = {k: str(item.get(k) or "") for k in ("title", "before", "after", "expected", "why")}
        bad = any(_field_bad(v) for v in fields.values() if v)
        clone = dict(item)
        if bad:
            if step:
                clone["title"] = _customer_clean(step.get("rewrite") or step.get("issue") or "", scope)[:80]
                clone["before"] = _customer_clean(step.get("quote") or "", scope)[:160]
                clone["after"] = _customer_clean(step.get("rewrite") or "", scope)[:200]
                clone["expected"] = _customer_clean(step.get("visual") or "按这一段画面改法先改一轮", scope)[:120]
                clone["why"] = _customer_clean(step.get("why") or "", scope)[:160]
                clone["priority"] = step.get("priority") or clone.get("priority") or "P1"
                clone["time_range"] = step.get("time_range")
                replaced.append(f"advice_top3[{i}]")
            else:
                clone["title"] = "补充本段具体改法"
                clone["before"] = fields.get("before", "")
                clone["after"] = "按本片实际台词/画面先改一版，再复测对比。"
                replaced.append(f"advice_top3[{i}]")
        else:
            for key in ("title", "before", "after", "expected", "why"):
                if fields.get(key):
                    clone[key] = _customer_clean(fields[key], scope)
        new_advice.append(clone)
    if new_advice:
        out["advice_top3"] = new_advice[:3]
    # legacy advice[]（backend 旧字段）同样清洗，避免 QA 漏网
    legacy = [x for x in (diag.get("advice") or []) if isinstance(x, dict)]
    if legacy:
        new_legacy = []
        for i, item in enumerate(legacy):
            step = pick_step(i)
            fields = {k: str(item.get(k) or "") for k in
                      ("title", "before", "after", "expected", "why", "issue")}
            clone = dict(item)
            if any(_field_bad(v) for v in fields.values() if v):
                if step:
                    clone["title"] = _customer_clean(step.get("rewrite") or step.get("issue") or "", scope)[:80]
                    clone["before"] = _customer_clean(step.get("quote") or "", scope)[:160]
                    clone["after"] = _customer_clean(step.get("rewrite") or "", scope)[:200]
                    clone["expected"] = _customer_clean(step.get("visual") or "", scope)[:120]
                    clone["why"] = _customer_clean(step.get("why") or "", scope)[:160]
                    clone["priority"] = step.get("priority") or clone.get("priority") or "P1"
                    clone["time_range"] = step.get("time_range")
                else:
                    clone["title"] = "补充本段具体改法"
                    clone["after"] = "按本片实际台词/画面先改一版，再复测对比。"
                replaced.append(f"advice[{i}]")
            else:
                for key in ("title", "before", "after", "expected", "why", "issue"):
                    if fields.get(key):
                        clone[key] = _customer_clean(fields[key], scope)
            new_legacy.append(clone)
        out["advice"] = new_legacy[:10]
    # 顶层 summary 也清洗（backend 可能把 summary 与 conclusion 分开）
    summary_field = str(diag.get("summary") or "")
    if summary_field:
        if _field_bad(summary_field):
            clean_summary = summary if summary and not _field_bad(summary) else ""
            if not clean_summary:
                first = pick_step(0)
                clean_summary = ("本片按时间轴给出具体改法，优先改：" + str(first.get("issue") or "开头 3 秒"))[:200]
            out["summary"] = _customer_clean(clean_summary, scope)[:240]
            replaced.append("summary")
        else:
            out["summary"] = _customer_clean(summary_field, scope)[:240]
    return {"ok": True, "data": out, "replaced": replaced, "replaced_count": len(replaced),
            "covered_fields": ["conclusion", "summary", "issues", "advice_top3", "advice"],
            "source": "r8_ai", "mode_scope": scope}


def sanitize_advice_summary(text: str, index: Any = None,
                            diagnosis: Optional[Dict[str, Any]] = None,
                            mode: str = "customer") -> str:
    """供 backend 在最终诊断 summary 上兜底清洗：逻辑错误/空泛句/内部词 → 用基础评估摘要替换。"""
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    base = _index_of(index) if index is not None else {}
    return _sanitize_summary(text, base, diagnosis, scope)


def _diag_summary(diagnosis: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(diagnosis, dict):
        return {}
    diag = diagnosis.get("data") if isinstance(diagnosis.get("data"), dict) else diagnosis
    score = diag.get("score") if isinstance(diag.get("score"), dict) else {}
    level = diag.get("level") if isinstance(diag.get("level"), dict) else {}
    issues = diag.get("issues") if isinstance(diag.get("issues"), list) else []
    return {
        "conclusion": str(diag.get("conclusion") or "")[:180],
        "score": score.get("display") or score.get("value"),
        "level": level.get("label") or level.get("code"),
        "issues": [str(x.get("title") or "")[:60] for x in issues[:3] if isinstance(x, dict)],
    }
