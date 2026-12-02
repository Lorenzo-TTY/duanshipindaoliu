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
    "enrich_key_reasons",
    "build_selective_advice",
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
    "你是短视频导流效果优化顾问，服务商家。根据素材索引、四阶段 stages 与 coverage，输出**结构化的全片逐时间轴建议清单**。\n"
    "硬性规则（违反即无效）：\n"
    "1) 至少 5 个步骤，必须覆盖全片：第一步 start=0、最后一步 end=duration、相邻步骤首尾衔接无空洞；"
    "time_range 用「开始-结束s」格式；每步给 stage（hook/product/mechanism/cta）与 index_ref（timeline segment id）；\n"
    "1b) 钩子步骤只允许 0-5s 或第一句完整句；stages 中 present=false 的缺位阶段必须有专门的补拍/补说步骤；\n"
    "2) 每个步骤必须引用本片真实台词（quote 字段尽量完整句）或真实画面事实（无口播时 quote 以「画面：」开头）；\n"
    "3) issue 必须针对本片具体内容；rewrite 给**完整可照读的改写句**（不是「补一句…」）；"
    "visual 必须引用本片画面事实（主体/景别/动作/场景/字幕/关键帧时间）并给具体改法（换镜头/加演示/展示对比/改构图/字幕原文），"
    "禁止「在 xxx 秒关键帧上放大/加字幕，突出画面重点」这类模板；\n"
    "4) 禁止空泛套话：不得出现「给证明」「绑定直播间」「前3秒点名人群与利益」「提升内容质量」等；\n"
    "5) 禁止逻辑错误表述（如「为什么这条视频能带来直播间流量」）；不得编造未确认的价格/赠品/时间数字；\n"
    "6) 不得出现内部模型/技能/权重/文档/字段等词；不得承诺成交/ROI/效果。\n"
    '只输出严格 JSON：{"summary":str,"steps":[{"order":int,"time_range":str,"role":'
    '"hook|product|proof|mechanism|cta","quote":str,"issue":str,"rewrite":str,"visual":str,'
    '"why":str,"priority":"P0|P1|P2"}]}'
)


_ELLIPSIS_RE = re.compile(r"(…+|\.{3,})")


def _strip_ellipsis(text: Any) -> str:
    value = _ELLIPSIS_RE.sub("", str(text or "")).strip()
    return value


def _ensure_complete_sentence(text: Any, fallback: str = "") -> str:
    """去掉省略号/截断，返回以句末标点结尾的完整句（不可用时用 fallback）。"""
    value = _strip_ellipsis(text)
    if not value or len(value) < 8:
        value = _strip_ellipsis(fallback)
    if not value:
        return ""
    if value[-1] not in "。！？!?":
        value = value.rstrip("，,；;：:、 ") + "。"
    return value


def _complete_within(text: Any, limit: int = 320) -> str:
    value = str(text or "").strip()
    if len(value) <= limit:
        return _ensure_complete_sentence(value)
    cut = value[:limit]
    pos = max(cut.rfind("。"), cut.rfind("！"), cut.rfind("？"), cut.rfind("；"))
    if pos >= 20:
        return cut[:pos + 1]
    return _ensure_complete_sentence(cut)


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
        role = roles[i] if i < len(roles) else "product"
        seg = {
            "id": f"virtual_{i + 1:02d}", "start": start, "end": end,
            "transcript": {"text": chunk},
            "role": role, "stage": role,
            "stage_label": R10_STAGE_LABELS.get(role, role) if "R10_STAGE_LABELS" in globals() else role,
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
        rewrite = _complete_within(rewrite)
        if not rewrite or not _r10_rewrite_complete(rewrite):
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
            "quote": quote[:600], "issue": issue[:240], "rewrite": rewrite,
            "visual": visual[:320], "why": (why or _role_default_why(role))[:240],
            "priority": priority,
        })
    return out


def _build_structured_advice_legacy(index: Any, diagnosis: Optional[Dict[str, Any]] = None,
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
    payload_segments = [
            {"id": str(seg.get("id") or f"seg_{i + 1:02d}"),
             "start": MA._seg_time(seg)[0], "end": MA._seg_time(seg)[1],
             "role": _norm_role(seg.get("role") or MA._classify_role(seg, i, len(segments))),
             "transcript": MA._seg_text(seg)[:400],
             "visual": MA._visual_fact(seg)[:200],
             "keyframes": [{"t": MA._num(k.get("t")), "url": k.get("url")}
                           for k in MA._keyframes(seg)[:3]]}
            for i, seg in enumerate(segments)
    ]
    payload = {
        "segments": payload_segments,
        "diagnosis": _diag_summary(diagnosis),
        "basic": basic or {},
        "name": base.get("name") or "",
        "stages": base.get("stages") or [],
        "coverage": base.get("coverage") or {},
        "timeline": payload_segments,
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


# ---------------------------------------------------------------------------
# Round10：四阶段 / 全片覆盖 / 具体画面台词 / 关键原因口语（task-58）
# ---------------------------------------------------------------------------
R10_STAGES = (("hook", "钩子", 1), ("product", "产品介绍", 2),
              ("mechanism", "福利机制", 3), ("cta", "进房引导", 4))
R10_STAGE_LABELS = {sid: label for sid, label, _order in R10_STAGES}
R10_HOOK_MAX = 5.0
_R10_CONT_SUM = 0.06
_R10_TEMPLATE_VISUAL_RE = re.compile(
    r"(在.{0,12}秒.{0,12}关键帧.{0,16}(放大|加字幕).{0,16}突出.{0,8}画面.{0,4}重点|"
    r"突出画面重点|补证明|绑定直播间)")
_R10_SHOT_WORDS = ("近景", "特写", "中景", "全景", "远景", "中近景", "口播", "镜头", "画面", "首帧")
_R10_ACTION_WORDS = ("展示", "演示", "对比", "按压", "上脸", "试色", "切", "拍", "露出", "推近", "放大", "字幕", "贴片", "镜头", "动作")
_R10_AUDIENCE_WORDS = ("油皮", "干皮", "混油", "混干", "黄黑皮", "敏感肌", "学生", "通勤", "宝妈", "熬夜", "姐妹")
_R10_BENEFIT_WORDS = ("轻薄", "服帖", "持妆", "遮瑕", "控油", "保湿", "提亮", "不脱", "自然", "清透", "奶油肌")
_R10_PRODUCT_UNITS = ("粉底液", "气垫", "粉霜", "散粉", "遮瑕", "口红", "精华", "面霜", "防晒", "隔离")
_R10_MECH_WORDS = tuple(MA._MECHANISM_WORDS)
_R10_CTA_WORDS = tuple(MA._CTA_WORDS)


def _r10_num(v: Any) -> Optional[float]:
    return MA._num(v)


def _r10_duration(base: Dict[str, Any]) -> float:
    cov = base.get("coverage") if isinstance(base.get("coverage"), dict) else {}
    d = _r10_num(cov.get("duration_s"))
    if d is None:
        d = _r10_num(base.get("duration_s"))
    if d is None:
        d = MA._duration(base)
    if d is None:
        ends = [MA._seg_time(s)[1] for s in _segments(base)]
        ends = [x for x in ends if x is not None]
        d = max(ends) if ends else 30.0
    return max(1.0, float(d))


def _r10_stage_map(base: Dict[str, Any]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    stages = base.get("stages") if isinstance(base.get("stages"), list) else []
    for stage in stages:
        if not isinstance(stage, dict):
            continue
        sid = str(stage.get("id") or stage.get("stage") or "")
        if sid not in R10_STAGE_LABELS:
            continue
        for segment_id in (stage.get("segment_ids") or []):
            mapping[str(segment_id)] = sid
    return mapping


def _r10_stage_for(seg: Dict[str, Any], idx: int, duration: float,
                   stage_map: Optional[Dict[str, str]] = None) -> str:
    seg_id = str(seg.get("id") or "")
    if stage_map and seg_id in stage_map:
        return stage_map[seg_id]
    explicit = str(seg.get("stage") or seg.get("stage_id") or "").strip().lower()
    if explicit in R10_STAGE_LABELS:
        return explicit
    label = str(seg.get("stage_label") or "")
    for sid, lab, _order in R10_STAGES:
        if label and (label == lab or lab in label):
            return sid
    start, end = MA._seg_time(seg)
    text = MA._seg_text(seg)
    if idx == 0 and start is not None and start < R10_HOOK_MAX:
        return "hook"
    if any(w in text for w in _R10_MECH_WORDS):
        return "mechanism"
    if any(w in text for w in _R10_CTA_WORDS) and (end is None or end >= duration - 6.0 or idx >= 1):
        return "cta"
    return "product"


def _r10_visual_dict(seg: Dict[str, Any]) -> Dict[str, Any]:
    visual = seg.get("visual")
    return visual if isinstance(visual, dict) else {}


def _r10_keyframe_t(seg: Dict[str, Any]) -> Optional[float]:
    kfs = MA._keyframes(seg)
    for kf in kfs:
        t = _r10_num(kf.get("t"))
        if t is not None:
            return t
    return None


def _r10_window_text(seg: Dict[str, Any], fallback: str = "") -> str:
    text = MA._seg_text(seg).strip()
    return text or fallback


def _r10_label(start: float, end: float) -> str:
    return f"{start:g}-{end:g}s"


def _r10_make_window(index_ref: str, start: float, end: float, seg: Optional[Dict[str, Any]],
                     stage: str, text: str, estimated: bool = False,
                     keyframe_t: Optional[float] = None) -> Dict[str, Any]:
    seg = seg if isinstance(seg, dict) else {}
    visual = _r10_visual_dict(seg)
    return {
        "index_ref": index_ref, "segment_id": index_ref,
        "start": round(float(start), 2), "end": round(float(end), 2),
        "label": _r10_label(float(start), float(end)),
        "stage": stage, "stage_label": R10_STAGE_LABELS.get(stage, stage),
        "text": text, "visual": visual, "estimated": bool(estimated),
        "keyframe_t": keyframe_t if keyframe_t is not None else _r10_keyframe_t(seg),
        "source": seg,
    }


def _r10_coverage_windows(base: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把 timeline 规范成从 0 到 duration 连续、无空洞的四阶段窗口（含估算补齐/切分）。"""
    duration = _r10_duration(base)
    stage_map = _r10_stage_map(base)
    segments = [s for s in _segments(base) if isinstance(s, dict)]
    if not segments:
        segments = _synthetic_segments(base, MIN_STEPS)
    parsed = []
    for idx, seg in enumerate(segments):
        start, end = MA._seg_time(seg)
        if start is None or end is None or end <= start:
            continue
        parsed.append((max(0.0, float(start)), min(duration, float(end)), idx, seg))
    parsed.sort(key=lambda x: x[0])
    windows: List[Dict[str, Any]] = []
    cursor = 0.0
    prev_text = ""
    for start, end, idx, seg in parsed:
        real_start = max(start, cursor)
        if start > cursor + _R10_CONT_SUM:
            # 首段前的小空洞（<1s）并入首段，避免 0-0.09s 碎片
            if cursor == 0.0 and start < 1.0:
                real_start = 0.0
            else:
                gap_text = prev_text or MA._seg_text(seg)
                gap_stage = "hook" if cursor < R10_HOOK_MAX else "product"
                ref = str(seg.get("id") or f"seg_{idx + 1:02d}")
                windows.append(_r10_make_window(ref, cursor, start, seg, gap_stage,
                                                gap_text, estimated=True))
        if end <= real_start + 0.01:
            continue
        text = MA._seg_text(seg)
        stage = _r10_stage_for(seg, idx, duration, stage_map)
        ref = str(seg.get("id") or f"seg_{idx + 1:02d}")
        windows.append(_r10_make_window(ref, real_start, end, seg, stage, text,
                                        estimated=bool(seg.get("estimated"))))
        cursor = max(cursor, end)
        prev_text = text or prev_text
    if not windows:
        synthetic = _synthetic_segments(base, MIN_STEPS)
        for idx, seg in enumerate(synthetic):
            s, e = MA._seg_time(seg)
            windows.append(_r10_make_window(str(seg.get("id") or f"seg_{idx + 1:02d}"),
                                            s or 0.0, e or duration, seg,
                                            _r10_stage_for(seg, idx, duration, stage_map),
                                            MA._seg_text(seg), estimated=True))
        cursor = max([w["end"] for w in windows] or [0.0])
    if cursor < duration - _R10_CONT_SUM:
        last_seg = windows[-1]["source"] if windows else {}
        windows.append(_r10_make_window(windows[-1]["index_ref"] if windows else "estimated_tail",
                                        cursor, duration, last_seg, "cta",
                                        windows[-1]["text"] if windows else "", estimated=True))
    # 钩子只保留 0-≤5s；首段跨过 5s 时切分
    trimmed: List[Dict[str, Any]] = []
    for win in windows:
        if win["stage"] == "hook" and win["start"] < R10_HOOK_MAX and win["end"] > R10_HOOK_MAX + 0.01:
            trimmed.append(_r10_make_window(win["index_ref"], win["start"], R10_HOOK_MAX,
                                            win["source"], "hook", win["text"],
                                            estimated=win["estimated"], keyframe_t=win["keyframe_t"]))
            rest_stage = _r10_stage_for(win["source"], 1, duration, stage_map)
            if rest_stage == "hook":
                rest_stage = "product"
            trimmed.append(_r10_make_window(win["index_ref"], R10_HOOK_MAX, win["end"],
                                            win["source"], rest_stage, win["text"],
                                            estimated=win["estimated"], keyframe_t=win["keyframe_t"]))
        else:
            trimmed.append(win)
    # 修正首尾/连续性
    # 合并相邻 hook 窗口（钩子只保留一个 0-≤5s 步骤）
    if len(trimmed) >= 2 and trimmed[0]["stage"] == "hook" and trimmed[1]["stage"] == "hook":
        merged_end = min(R10_HOOK_MAX, max(trimmed[0]["end"], trimmed[1]["end"]))
        merged = dict(trimmed[0])
        merged["end"] = merged_end
        merged["label"] = _r10_label(merged["start"], merged_end)
        trimmed = [merged] + trimmed[2:]
    if trimmed:
        trimmed[0]["start"] = 0.0
        trimmed[0]["label"] = _r10_label(0.0, trimmed[0]["end"])
        for i in range(1, len(trimmed)):
            prev_end = trimmed[i - 1]["end"]
            if abs(trimmed[i]["start"] - prev_end) > _R10_CONT_SUM:
                trimmed[i]["start"] = prev_end
                trimmed[i]["label"] = _r10_label(prev_end, trimmed[i]["end"])
        trimmed[-1]["end"] = duration
        trimmed[-1]["label"] = _r10_label(trimmed[-1]["start"], duration)
        # 少于 5 段：切分最长窗口（保留 index_ref，时间连续）
        guard = 0
        while len(trimmed) < MIN_STEPS and guard < 30:
            guard += 1
            candidates = [w for w in trimmed if (w["end"] - w["start"]) > 1.0]
            if not candidates:
                break
            target = max(candidates, key=lambda w: w["end"] - w["start"])
            mid = round((target["start"] + target["end"]) / 2.0, 2)
            if mid <= target["start"] + 0.05 or mid >= target["end"] - 0.05:
                break
            left = dict(target, end=mid, label=_r10_label(target["start"], mid))
            right_stage = target["stage"]
            if target["stage"] == "hook":
                right_stage = "product"
            right = dict(target, start=mid, stage=right_stage,
                         stage_label=R10_STAGE_LABELS.get(right_stage, right_stage),
                         label=_r10_label(mid, target["end"]))
            pos = trimmed.index(target)
            trimmed[pos:pos + 1] = [left, right]
    # 合并极小窗口（<0.35s），避免出现 0-0.09s 这类碎片步骤
    changed = True
    guard_merge = 0
    while changed and guard_merge < 20:
        changed = False
        guard_merge += 1
        for i, win in enumerate(list(trimmed)):
            if (win["end"] - win["start"]) >= 0.35 or len(trimmed) <= 1:
                continue
            if i > 0:
                prev = trimmed[i - 1]
                prev["end"] = win["end"]
                prev["label"] = _r10_label(prev["start"], prev["end"])
                trimmed.pop(i)
            elif i + 1 < len(trimmed):
                nxt = trimmed[i + 1]
                nxt["start"] = win["start"]
                nxt["label"] = _r10_label(nxt["start"], nxt["end"])
                trimmed.pop(i)
            else:
                continue
            changed = True
            break
    # 合并相邻 hook 窗口（钩子只保留一个 0-≤5s 步骤）
    if len(trimmed) >= 2 and trimmed[0]["stage"] == "hook" and trimmed[1]["stage"] == "hook":
        merged_end = min(R10_HOOK_MAX, max(trimmed[0]["end"], trimmed[1]["end"]))
        merged = dict(trimmed[0])
        merged["end"] = merged_end
        merged["label"] = _r10_label(merged["start"], merged_end)
        trimmed = [merged] + trimmed[2:]
    if trimmed:
        trimmed[0]["start"] = 0.0
        trimmed[0]["label"] = _r10_label(0.0, trimmed[0]["end"])
        for i in range(1, len(trimmed)):
            trimmed[i]["start"] = trimmed[i - 1]["end"]
            trimmed[i]["label"] = _r10_label(trimmed[i]["start"], trimmed[i]["end"])
        trimmed[-1]["end"] = duration
        trimmed[-1]["label"] = _r10_label(trimmed[-1]["start"], duration)
    # 估计段/无文本段：quote 用最近原始 transcript 或显式无口播标记（不得用 visual 摘要）
    for win in trimmed:
        text = str(win.get("text") or "").strip()
        if text:
            win["quote_text"] = text
            win["quote_source"] = "segment"
            win["quote_estimated"] = bool(win.get("estimated"))
            continue
        nearest = None
        best_dist = 1e9
        for other in trimmed:
            other_text = str(other.get("text") or "").strip()
            if not other_text or other is win:
                continue
            dist = min(abs(other["start"] - win["start"]), abs(other["end"] - win["end"]))
            if dist < best_dist:
                best_dist = dist
                nearest = other_text
        if nearest:
            win["quote_text"] = nearest
            win["quote_source"] = "nearest_transcript"
            win["quote_estimated"] = True
        else:
            win["quote_text"] = "（该段无口播，为自动补齐段）"
            win["quote_source"] = "none"
            win["quote_estimated"] = True
    return trimmed


def _r10_full_quote(win: Dict[str, Any]) -> str:
    """quote 只取本片台词/最近原始 transcript/显式无口播标记，不用 visual 摘要。"""
    quote = str(win.get("quote_text") or "").strip()
    if quote:
        return quote[:600]
    text = str(win.get("text") or "").strip()
    if text:
        return text[:600]
    return "（该段无口播，为自动补齐段）"


def _r10_first_sentence(text: str) -> str:
    text = str(text or "").strip()
    if not text:
        return ""
    parts = re.split(r"(?<=[。！？!?；;])", text)
    return parts[0].strip() if parts else text


def _r10_subject(index: Dict[str, Any], win: Dict[str, Any]) -> str:
    all_text = str(win.get("text") or "") + " " + " ".join(
        MA._seg_text(s) for s in _segments(index))
    name = str(index.get("name") or "")
    unit = ""
    for candidate in _R10_PRODUCT_UNITS:
        if candidate in all_text or candidate in name:
            unit = candidate
            break
    if not unit:
        return "产品"
    brand_match = re.search(r"([\u4e00-\u9fa5A-Za-z]{2,6})(?:\d{0,4}周年|品牌|官方)", all_text)
    if brand_match:
        brand = brand_match.group(1).strip()
        if len(brand) <= 4:
            return brand + unit
    # 文本中「品牌名+品类」优先
    m = re.search(r"([\u4e00-\u9fa5A-Za-z]{2,4})" + unit, all_text)
    if m:
        prefix = m.group(1)
        if not any(b in prefix for b in ("到手", "下单", "送", "拍", "买", "赠", "今天", "单一", "一瓶")):
            return prefix + unit
    return unit


def _r10_benefit(text: str) -> str:
    found = [w for w in _R10_BENEFIT_WORDS if w in (text or "")]
    return "、".join(found[:2]) if found else "自然服帖"


def _r10_audience(text: str) -> str:
    found = [w for w in _R10_AUDIENCE_WORDS if w in (text or "")]
    return "、".join(found[:2]) if found else "想要自然底妆的人"


def _r10_offer(text: str) -> str:
    text = str(text or "")
    for keyword in ("拍一发", "到手", "送", "赠", "券", "活动", "福利", "优惠"):
        idx = text.find(keyword)
        if idx < 0:
            continue
        snippet = text[idx: idx + 30]
        snippet = re.split(r"[，,。；;！!？?]", snippet)[0].strip()
        snippet = _strip_ellipsis(snippet).strip()
        if len(snippet) >= 3:
            return snippet[:26]
    return "专属活动"


def _r10_visual_change(stage: str, subject: str, benefit: str, audience: str,
                       offer: str, keyframe_t: Optional[float]) -> str:
    t = f"{keyframe_t:g}" if keyframe_t is not None else "这一段"
    if stage == "hook":
        return f"把{subject}放到画面正中做首屏，先给{benefit}的结果/对比再出品牌，字幕直接打「{audience}看这条」"
    if stage == "product":
        return f"切到{subject}特写并占画面一半，一边按压/上手演示{benefit}，字幕打产品名+色号/用法"
    if stage == "mechanism":
        return f"把{offer}做成贴片字幕放在画面下方，配{subject}实拍；价格/赠品/时间以直播间实际为准"
    if stage == "proof":
        return f"用 {t} 秒这一帧切前后对比/上脸近景，保持同一光线，字幕标出对比部位和{benefit}"
    return f"最后 2 秒全屏大字「点关注+预约」，画面留{subject}实物，口播同步念"


def _r10_specific_visual(index: Dict[str, Any], win: Dict[str, Any]) -> str:
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    label = win["label"]
    stage = str(win.get("stage") or "product")
    text = str(win.get("text") or "")
    subject = _r10_subject(index, win)
    benefit = _r10_benefit(text)
    audience = _r10_audience(text)
    offer = _r10_offer(text)
    shot = str(visual.get("shot_size") or visual.get("shot") or "").strip()
    summary = str(visual.get("summary") or visual.get("description") or "").strip()
    action = str(visual.get("action") or "").strip()
    scene = str(visual.get("scene") or visual.get("location") or "").strip()
    on_screen = visual.get("on_screen_text") or visual.get("subtitles") or ""
    if isinstance(on_screen, list):
        on_screen = "、".join(str(x) for x in on_screen[:3] if x)
    facts = []
    facts.append(f"主体是{subject}")
    if summary:
        facts.append(f"画面是{summary[:30]}")
    if shot:
        facts.append(f"景别是{shot}")
    if action:
        facts.append(f"动作是{action[:24]}")
    if scene:
        facts.append(f"场景是{scene[:20]}")
    if on_screen:
        facts.append(f"字幕是「{str(on_screen)[:24]}」")
    if not facts:
        facts.append(f"原台词是「{str(_r10_first_sentence(text))[:24]}」")
    kf = win.get("keyframe_t")
    if kf is not None:
        facts.append(f"关键帧在 {kf:g} 秒")
    change = _r10_visual_change(stage, subject, benefit, audience, offer, kf)
    return f"{label} 这一段" + "，".join(facts) + f"；改成：{change}"


def _r10_readable_rewrite(index: Dict[str, Any], win: Dict[str, Any]) -> str:
    stage = str(win.get("stage") or "product")
    text = str(win.get("text") or "")
    subject = _r10_subject(index, win)
    for prefix in ("这款", "这个", "那款"):
        if subject.startswith(prefix):
            subject = subject[len(prefix):]
            break
    benefit = _r10_benefit(text)
    audience = _r10_audience(text)
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    visual_summary = str(visual.get("summary") or visual.get("description") or "").strip()
    offer = _r10_offer(text)
    if stage == "hook":
        rewrite = f"先别划走——如果你是{audience}、也在找{benefit}的{subject}，这条看完再决定。"
    elif stage == "product":
        rewrite = f"这款{subject}{benefit}，适合{audience}，日常通勤也能用。"
    elif stage == "proof":
        rewrite = f"你看这里——{visual_summary or '上脸后的状态'}，{benefit}是看得见的，不是我一个人说。"
    elif stage == "mechanism":
        rewrite = f"今天在直播间下单：{offer}，具体活动以直播间实际为准。"
    else:
        rewrite = "点关注、点预约，开播时进直播间看实物。"
    fallback = {
        "hook": "先别划走，如果你也在找好用的底妆，这条看完再决定。",
        "product": "这款产品轻薄服帖，适合想要自然底妆的人，日常通勤也能用。",
        "proof": "你看这里的上脸效果，服帖和遮瑕都是看得见的。",
        "mechanism": "今天在直播间下单有专属活动，具体以直播间实际为准。",
        "cta": "点关注、点预约，开播时进直播间看实物。",
    }.get(stage, "按这一段内容改成完整可照读的一句话。")
    return _ensure_complete_sentence(rewrite, fallback)


def _r10_quote_fragment(text: Any, max_chars: int = 30) -> str:
    """返回可安全引用的完整句子片段；过长时按标点截断，无法完整截断则返回空串（不显示半句）。"""
    sentence = _r10_first_sentence(str(text or ""))
    if not sentence:
        return ""
    if len(sentence) <= max_chars:
        return sentence
    cut = sentence[:max_chars]
    pos = max(cut.rfind("，"), cut.rfind("、"), cut.rfind("；"), cut.rfind("。"),
              cut.rfind("！"), cut.rfind("？"))
    if pos >= 8:
        return cut[:pos]
    return ""


def _r10_issue(index: Dict[str, Any], win: Dict[str, Any]) -> str:
    stage = str(win.get("stage") or "product")
    label = win["label"]
    frag = _r10_quote_fragment(str(win.get("text") or ""), 36)
    ref = f"「{frag}」" if frag else "这一段"
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    shot = str(visual.get("shot_size") or "").strip()
    if stage == "hook":
        return f"{label} 这一段原话是{ref}，没有先点名人群或问题，观众刷到不知道这条跟自己有什么关系"
    if stage == "product":
        return f"{label} 这一段只说了{ref}，没有说清{_r10_subject(index, win)}适合谁、解决什么问题"
    if stage == "proof":
        return f"{label} 这一段{ref}缺少可验证的画面证据，观众只能听你说"
    if stage == "mechanism":
        return f"{label} 这一段{ref}没有把权益和适用条件说清楚"
    return f"{label} 这一段{ref}没有明确让观众进直播间"


def _r10_why(stage: str) -> str:
    return {
        "hook": "开头 3-5 秒决定观众停不停；先点名人群/问题，观众才有看下去的理由",
        "product": "观众要先知道这是什么、对谁有用，才会继续听",
        "mechanism": "观众知道能拿到什么，才更愿意进直播间",
        "proof": "看得见的证据比形容词更能让人相信",
        "cta": "明确告诉观众下一步做什么，能减少流失",
    }.get(stage, "这一段影响观众理解与下一步动作")


def _r10_step_why(index: Dict[str, Any], win: Dict[str, Any]) -> str:
    stage = str(win.get("stage") or "product")
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    shot = str(visual.get("shot_size") or "画面").strip()
    summary = str(visual.get("summary") or visual.get("description") or "").strip()
    quote = _r10_first_sentence(str(win.get("text") or ""))[:18]
    fact = summary[:20] or quote or "这一段画面"
    return f"{win.get('label')} 这一段是{shot}「{fact}」；{_r10_why(stage)}"


def _r10_rule_step(index: Dict[str, Any], win: Dict[str, Any], order: int) -> Dict[str, Any]:
    stage = str(win.get("stage") or "product")
    quote = _r10_full_quote(win)
    if stage == "hook":
        quote = _r10_first_sentence(str(win.get("text") or "")) or quote
    rewrite = _r10_readable_rewrite(index, win)
    if rewrite and rewrite[-1] not in "。！？!?":
        rewrite += "。"
    step = {
        "order": order,
        "time_range": win["label"],
        "start": win["start"], "end": win["end"],
        "role": "hook" if stage == "hook" else ("cta" if stage == "cta" else
                                                ("mechanism" if stage == "mechanism" else
                                                 ("proof" if stage == "proof" else "product"))),
        "stage": stage, "stage_label": R10_STAGE_LABELS.get(stage, stage),
        "index_ref": win["index_ref"], "segment_id": win["segment_id"],
        "quote": quote[:600],
        "quote_estimated": bool(win.get("quote_estimated")),
        "quote_source": str(win.get("quote_source") or "segment"),
        "issue": _customer_clean(_r10_issue(index, win), "customer")[:240],
        "rewrite": _ensure_complete_sentence(_customer_clean(rewrite, "customer")),
        "visual": _customer_clean(_r10_specific_visual(index, win), "customer")[:320],
        "why": _customer_clean(_r10_step_why(index, win), "customer")[:240],
        "priority": "P0" if stage in ("hook", "cta") else "P1",
        "keyframe_t": win.get("keyframe_t"),
        "estimated": bool(win.get("estimated")),
    }
    return step


def _r10_visual_concrete(visual: Any, win: Dict[str, Any]) -> bool:
    text = str(visual or "").strip()
    if not text or _R10_TEMPLATE_VISUAL_RE.search(text):
        return False
    fact_hits = sum(1 for w in _R10_SHOT_WORDS if w in text)
    action_hits = sum(1 for w in _R10_ACTION_WORDS if w in text)
    has_time = bool(re.search(r"\d+(?:\.\d+)?\s*(?:s|秒|-)", text)) or win["label"] in text
    return fact_hits >= 1 and action_hits >= 1 and has_time and ("改成" in text or "换" in text or "切" in text)


def _r10_rewrite_complete(text: Any) -> bool:
    value = str(text or "").strip()
    if not value or len(value) < 8:
        return False
    if any(k in value for k in ("补一句", "建议补", "补一段", "可以补", "补上", "提升内容质量")):
        return False
    if _ELLIPSIS_RE.search(value) or "…" in value:
        return False
    if len(value) > 400:
        return False
    if value[-1] not in "。！？!?.":
        return False
    return True


def _r10_match_step(legacy: List[Dict[str, Any]], win: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    for step in legacy:
        if not isinstance(step, dict):
            continue
        ref = str(step.get("index_ref") or step.get("segment_id") or "")
        if ref and ref == win["index_ref"]:
            return step
        start = _r10_num(step.get("start"))
        end = _r10_num(step.get("end"))
        if start is None or end is None:
            continue
        overlap = min(end, win["end"]) - max(start, win["start"])
        if overlap > 0.2 or (abs(start - win["start"]) <= 0.8 and abs(end - win["end"]) <= 0.8):
            return step
    return None


def _r10_missing_advice(index: Dict[str, Any], win: Dict[str, Any], stage: str) -> Dict[str, Any]:
    label = win["label"]
    quote = _r10_full_quote(win)
    subject = _r10_subject(index, win)
    audience = _r10_audience(str(win.get("text") or ""))
    benefit = _r10_benefit(str(win.get("text") or ""))
    if stage == "hook":
        issue = f"缺少钩子阶段：{label} 直接从「{quote[:30]}」开始，没有先点名人群/问题"
        rewrite = f"先别划走——如果你是{audience}、也在找{benefit}的{subject}，这条看完再决定。"
        visual = f"0-5 秒 这一段改成：补拍/剪一个能点名人群+问题的首帧（{subject}特写或上脸结果），字幕直接打「{audience}看这条」"
    elif stage == "product":
        issue = f"缺少产品介绍阶段：{label} 没有说清{subject}是什么、适合谁"
        rewrite = f"这款{subject}{benefit}，适合{audience}，日常通勤也能用。"
        visual = f"{label} 这一段改成：补拍{subject}特写+上手演示，字幕打产品名、色号和适合人群"
    elif stage == "mechanism":
        issue = f"缺少福利机制阶段：{label} 没有把价格/赠品/活动说清楚"
        rewrite = "今天在直播间下单有专属活动，具体价格、赠品和时间以直播间实际为准。"
        visual = f"{label} 这一段改成：补拍{subject}实拍并叠权益贴片字幕，重要信息加粗；未确认的数字不要写"
    else:
        issue = f"缺少进房引导阶段：{label} 没有明确让观众进直播间"
        rewrite = "点关注、点预约，开播时进直播间看实物。"
        visual = f"{label} 这一段改成：结尾 2 秒补拍/叠全屏大字「点关注+预约，开播进直播间」，画面留{subject}实物"
    clone = dict(win)
    clone["stage_missing"] = True
    return {
        "order": 0, "time_range": label, "start": win["start"], "end": win["end"],
        "role": "hook" if stage == "hook" else ("cta" if stage == "cta" else
                                                ("mechanism" if stage == "mechanism" else "product")),
        "stage": stage, "stage_label": R10_STAGE_LABELS.get(stage, stage),
        "index_ref": win["index_ref"], "segment_id": win["segment_id"],
        "quote": quote[:600],
        "quote_estimated": bool(win.get("quote_estimated")),
        "quote_source": str(win.get("quote_source") or "segment"),
        "issue": issue[:240], "rewrite": rewrite[:320],
        "visual": visual[:320], "why": _r10_why(stage)[:200],
        "priority": "P0" if stage in ("hook", "cta") else "P1",
        "keyframe_t": win.get("keyframe_t"), "estimated": True, "stage_missing": True,
    }


def _r10_repair(base: Dict[str, Any], legacy_steps: List[Dict[str, Any]],
                scope: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    windows = _r10_coverage_windows(base)
    steps: List[Dict[str, Any]] = []
    used_legacy: List[Dict[str, Any]] = list(legacy_steps or [])
    for idx, win in enumerate(windows, 1):
        canonical = _r10_rule_step(base, win, idx)
        legacy = _r10_match_step(used_legacy, win)
        if legacy:
            quote = str(legacy.get("quote") or "")
            text_ok = (not str(win.get("text") or "").strip()) or (quote and quote[:10] in str(win.get("text") or ""))
            if (text_ok and _r10_rewrite_complete(legacy.get("rewrite"))
                    and _r10_visual_concrete(legacy.get("visual"), win)
                    and legacy.get("issue") and not _has_banned(str(legacy.get("issue")) + quote)
                    and not _has_internal(str(legacy.get("issue")) + quote)):
                # rewrite 一律用规则生成的可照读完整句（LLM/旧文案仅贡献 issue/visual/why）
                for key in ("issue", "visual", "why", "priority"):
                    if legacy.get(key):
                        canonical[key] = legacy[key]
                canonical["rewrite"] = _r10_readable_rewrite(base, win)
                canonical["quote"] = _r10_full_quote(win)[:600]
                canonical["order"] = idx
        steps.append(canonical)
    # 缺位阶段：替换最合适的窗口，保持覆盖不变
    stages = base.get("stages") if isinstance(base.get("stages"), list) else []
    missing = []
    if not stages:
        present_stages = {w.get("stage") for w in windows if not w.get("estimated")}
        for sid in ("product", "mechanism", "cta"):
            if sid not in present_stages:
                missing.append(sid)
    for stage in stages:
        if not isinstance(stage, dict):
            continue
        sid = str(stage.get("id") or stage.get("stage") or "")
        if sid not in R10_STAGE_LABELS:
            continue
        if stage.get("present") is False or stage.get("missing") is True:
            missing.append(sid)
    for sid in base.get("missing_stages") or []:
        if isinstance(sid, str) and sid in R10_STAGE_LABELS and sid not in missing:
            missing.append(sid)
    positions = {"hook": 0, "product": len(steps) // 2, "mechanism": max(0, len(steps) - 2), "cta": len(steps) - 1}
    for sid in missing:
        if not steps:
            break
        pos = positions.get(sid, 0)
        if sid == "cta":
            pos = len(steps) - 1
        elif sid == "hook":
            pos = 0
        elif sid == "mechanism":
            pos = max(0, len(steps) - 2)
        win = windows[min(pos, len(windows) - 1)] if windows else None
        if win is None:
            continue
        steps[pos] = _r10_missing_advice(base, win, sid)
    # 最终排序/编号/覆盖元信息
    steps.sort(key=lambda x: (x.get("start") if x.get("start") is not None else 1e9))
    for idx, step in enumerate(steps, 1):
        step["order"] = idx
        step["time_range"] = step.get("time_range") or _r10_label(step["start"], step["end"])
    duration = _r10_duration(base)
    coverage = {
        "duration_s": duration,
        "steps_n": len(steps),
        "first_start": steps[0]["start"] if steps else None,
        "last_end": steps[-1]["end"] if steps else None,
        "coverage_pct": 100 if steps and abs(steps[0]["start"]) <= 0.05 and abs(
            (steps[-1]["end"] or 0) - duration) <= 0.05 else 0,
        "contiguous": all(abs((steps[i]["end"] or 0) - (steps[i + 1]["start"] or 0)) <= 0.06
                          for i in range(len(steps) - 1)) if len(steps) > 1 else False,
        "gaps": [],
    }
    base_stages = base.get("stages") if isinstance(base.get("stages"), list) else []
    if base_stages:
        meta_stages = base_stages
    else:
        meta_stages = []
        for sid, label, order in R10_STAGES:
            meta_stages.append({
                "id": sid, "order": order, "label": label,
                "present": sid not in missing, "missing": sid in missing,
                "segment_ids": [st["index_ref"] for st in steps if st.get("stage") == sid],
            })
    meta = {"coverage": coverage, "missing_stages": missing, "stages": meta_stages}
    return steps, meta


def build_structured_advice(index: Any, diagnosis: Optional[Dict[str, Any]] = None,
                            basic: Optional[Dict[str, Any]] = None,
                            api_key: Optional[str] = None, model: Optional[str] = None,
                            base_url: Optional[str] = None, mode: str = "customer",
                            selective: Optional[bool] = None) -> Dict[str, Any]:
    """Round10：结构化建议（全片覆盖/四阶段/具体画面/完整台词/缺位补拍）。

    * `selective=True` 时返回 Round11 的**选择性建议**（只输出 3–6 段建议修改 + kept/advice_summary）；
      默认保持 Round10 全片覆盖行为以兼容旧调用。
    """
    if selective:
        return build_selective_advice(index, diagnosis=diagnosis, basic=basic,
                                      api_key=api_key, model=model, base_url=base_url, mode=mode)
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    result = _build_structured_advice_legacy(index, diagnosis=diagnosis, basic=basic,
                                             api_key=api_key, model=model, base_url=base_url, mode=mode)
    if not (isinstance(result, dict) and result.get("ok")):
        return result
    try:
        base = _index_of(index)
        legacy_steps = list(((result.get("data") or {}).get("steps")) or [])
        steps, meta = _r10_repair(base, legacy_steps, scope)
        data = dict(result.get("data") or {})
        data["steps"] = steps
        data["step_count"] = len(steps)
        data["coverage"] = meta["coverage"]
        data["missing_stages"] = meta["missing_stages"]
        data["stages"] = meta["stages"]
        result["data"] = data
        result["r10_covered"] = True
    except Exception as exc:  # pragma: no cover - 防御
        result.setdefault("warnings", []).append(f"R10_COVERAGE_REPAIR_FAILED:{exc}")
    return result


def enrich_key_reasons(issues: Any, index: Any = None,
                       mode: str = "customer") -> Dict[str, Any]:
    """把后端 3 条关键原因改写成 2–4 句口语：时间+台词/画面事实+观众感受+先改什么。"""
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    base = _index_of(index) if index else {}
    try:
        windows = _r10_coverage_windows(base) if base else []
    except Exception:
        windows = []
    issue_list = [x for x in (issues or []) if isinstance(x, dict)]
    if not issue_list:
        # 无 issues 时从缺位阶段/窗口生成 3 条
        for stage in (base.get("missing_stages") or []):
            if isinstance(stage, str) and stage in R10_STAGE_LABELS:
                issue_list.append({"id": f"missing_{stage}", "title": f"缺少{R10_STAGE_LABELS[stage]}阶段",
                                   "stage": stage})
        if not issue_list and windows:
            for win in windows[:3]:
                issue_list.append({"id": win["index_ref"], "title": _r10_issue(base, win),
                                   "time_range": win["label"], "stage": win["stage"]})
    out: List[Dict[str, Any]] = []
    for idx, issue in enumerate(issue_list[:4]):
        win = None
        issue_stage = str(issue.get("stage") or "")
        issue_title = str(issue.get("title") or "")
        for sid, label, _order in R10_STAGES:
            if sid in issue_title or label in issue_title:
                issue_stage = sid
                break
        if issue_stage in R10_STAGE_LABELS and windows:
            if issue_stage == "hook":
                win = windows[0]
            elif issue_stage == "cta":
                win = windows[-1]
            elif issue_stage == "mechanism":
                win = windows[max(0, len(windows) - 2)]
            else:
                win = windows[min(len(windows) // 2, len(windows) - 1)]
        ref = str(issue.get("segment_id") or issue.get("index_ref") or "")
        for w in windows:
            if ref and w["index_ref"] == ref:
                win = w
                break
        if win is None:
            time_text = str(issue.get("time_range") or (issue.get("evidence") or {}).get("time_window") or "")
            start, end = _parse_time_range(time_text)
            if start is not None and windows:
                win = min(windows, key=lambda w: abs(w["start"] - (start or 0)))
        if win is None and windows:
            win = windows[min(idx, len(windows) - 1)]
        if win is None:
            continue
        stage = str(win.get("stage") or issue.get("stage") or "product")
        label = win["label"]
        text = str(win.get("text") or "")
        quote = _r10_first_sentence(text) or _r10_full_quote(win)
        visual = _r10_specific_visual(base, win)
        rewrite = _r10_readable_rewrite(base, win)
        subject = _r10_subject(base, win)
        sensation = {
            "hook": "观众刷到只会看到产品/促销，不知道这条跟自己有什么关系，很容易划走",
            "product": "观众听完还不知道这产品适合谁，很难继续看下去",
            "proof": "观众只听到形容词、看不到证据，会怀疑是不是自夸",
            "mechanism": "观众不清楚能拿到什么、有什么限制，进直播间的动力会变弱",
            "cta": "观众看完不知道下一步做什么，流量就停在视频里了",
        }.get(stage, "观众很难抓住这一段想表达的重点")
        title = str(issue.get("title") or "").strip()
        if (not title or (len(title) < 12 and "缺少" not in title)
                or _has_banned(title) or _has_internal(title)):
            title = f"{R10_STAGE_LABELS.get(stage, stage)}没留住人：{label} 这一段没点名人群/重点"
        if len(title) > 60:
            title = title[:60]
        detail = (f"{label} 这一段" + (f"原话是「{quote[:50]}」" if text else f"的画面是「{_r10_full_quote(win)[:50]}」")
                  + f"，{sensation}。先把这一句改成：{rewrite}画面同时{_r10_visual_change(stage, subject, _r10_benefit(text), _r10_audience(text), _r10_offer(text), win.get('keyframe_t'))}。")
        item = {
            "id": str(issue.get("id") or f"reason_{idx + 1}"),
            "title": _customer_clean(title, scope)[:80],
            "detail": _customer_clean(detail, scope)[:420],
            "time_range": label, "start": win["start"], "end": win["end"],
            "stage": stage, "stage_label": R10_STAGE_LABELS.get(stage, stage),
            "index_ref": win["index_ref"], "segment_id": win["segment_id"],
            "keyframe_t": win.get("keyframe_t"),
            "evidence": {"time_window": label, "segment_id": win["index_ref"],
                         "quote": quote[:200]},
        }
        out.append(item)
    return {"ok": True, "key_reasons": out, "issues": out, "count": len(out),
            "mode_scope": scope, "covered_fields": ["title", "detail", "time_range", "stage"]}


# ---------------------------------------------------------------------------
# Round11：选择性建议 / 去同质化 / kept 语义（task-64）
# ---------------------------------------------------------------------------
R11_MAX_CHANGED = 5
R11_MIN_CHANGED = 3
R11_PRODUCT_MAX = 2
R11_SIM_THRESHOLD = 0.75


def _r11_norm(text: Any) -> str:
    value = str(text or "")
    value = re.sub(r"[\s\W_]+", "", value, flags=re.UNICODE).lower()
    value = re.sub(r"\d+", "", value)
    return value


def _r11_similar(a: Any, b: Any) -> bool:
    na, nb = _r11_norm(a), _r11_norm(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    if len(na) >= 6 and len(nb) >= 6 and (na in nb or nb in na):
        return True
    set_a, set_b = set(na), set(nb)
    jaccard = len(set_a & set_b) / max(1, len(set_a | set_b))
    if jaccard >= R11_SIM_THRESHOLD:
        return True
    grams_a = {na[i:i + 2] for i in range(len(na) - 1)}
    grams_b = {nb[i:i + 2] for i in range(len(nb) - 1)}
    bigram = len(grams_a & grams_b) / max(1, len(grams_a | grams_b))
    return bigram >= R11_SIM_THRESHOLD


def _r11_stage_priority(stage: str) -> int:
    return {"hook": 0, "cta": 1, "mechanism": 2, "product": 3}.get(stage, 4)


def _r11_weakness(index: Dict[str, Any], win: Dict[str, Any]) -> int:
    stage = str(win.get("stage") or "product")
    text = str(win.get("text") or "")
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    lead = _r10_first_sentence(text)
    score = 0
    if stage == "hook":
        has_audience = any(w in lead for w in _R10_AUDIENCE_WORDS)
        has_pain = any(w in lead for w in MA._HOOK_PAIN_WORDS)
        if not (has_audience or has_pain):
            score += 3
        if not re.search(r"\d", lead):
            score += 1
        if not visual.get("keyframes"):
            score += 1
    elif stage == "cta":
        if not any(w in text for w in _R10_CTA_WORDS):
            score += 3
        if len(text) < 6:
            score += 2
    elif stage == "mechanism":
        if not any(w in text for w in _R10_MECH_WORDS):
            score += 3
        if not _r10_offer(text) or _r10_offer(text) == "专属活动":
            score += 1
    else:
        if not any(unit in text or unit in str(visual.get("summary") or "")
                   for unit in _R10_PRODUCT_UNITS):
            score += 1
        if not any(w in text for w in _R10_AUDIENCE_WORDS + MA._HOOK_PAIN_WORDS):
            score += 1
        if not (visual.get("shot_size") or visual.get("action") or visual.get("keyframes")):
            score += 1
        if len(text) < 10:
            score += 1
    if win.get("estimated"):
        score += 1
    return score


def _r11_angle(win: Dict[str, Any]) -> str:
    text = str(win.get("text") or "")
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    if any(w in text for w in _R10_AUDIENCE_WORDS + MA._HOOK_PAIN_WORDS):
        return "人群痛点"
    if any(w in text for w in _R10_MECH_WORDS):
        return "权益机制"
    if any(w in text for w in MA._PROOF_WORDS) or any(
            w in str(visual.get("summary") or "") for w in ("对比", "上脸", "演示", "实测")):
        return "证明对比"
    if visual.get("shot_size") or visual.get("action"):
        return "画面展示"
    return "产品效果"


def _r11_target_changed(total: int) -> int:
    if total <= 0:
        return 0
    if total <= R11_MIN_CHANGED:
        return total
    return min(R11_MAX_CHANGED, max(R11_MIN_CHANGED, total - 1), total)


def _r11_select_windows(index: Dict[str, Any],
                        windows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    total = len(windows)
    target = _r11_target_changed(total)
    if target <= 0:
        return []
    scored = []
    for pos, win in enumerate(windows):
        scored.append((pos, win, _r11_weakness(index, win)))
    selected: List[Dict[str, Any]] = []
    selected_idx = set()
    # 第一轮：每个 stage 选最弱的一段，保证跨阶段
    for stage in ("hook", "cta", "mechanism", "product"):
        candidates = [(pos, win, score) for pos, win, score in scored if win.get("stage") == stage]
        if not candidates:
            continue
        candidates.sort(key=lambda item: (-item[2], item[1].get("start") or 0))
        pos, win, score = candidates[0]
        selected.append(win)
        selected_idx.add(pos)
        if stage == "product":
            break  # product 先只选 1 段，后续最多补到 2
        if len(selected) >= target:
            break
    product_count = sum(1 for w in selected if w.get("stage") == "product")
    # 第二轮：按 weakest 补足
    remaining = [(pos, win, score) for pos, win, score in scored if pos not in selected_idx]
    remaining.sort(key=lambda item: (-item[2], item[1].get("start") or 0))
    for pos, win, score in remaining:
        if len(selected) >= target:
            break
        if win.get("stage") == "product" and product_count >= R11_PRODUCT_MAX:
            continue
        selected.append(win)
        selected_idx.add(pos)
        if win.get("stage") == "product":
            product_count += 1
    # 第三轮：仍不足时允许任何未选段（避免少于 3）
    if len(selected) < min(R11_MIN_CHANGED, total):
        for pos, win, score in remaining:
            if len(selected) >= min(R11_MIN_CHANGED, total):
                break
            if pos in selected_idx:
                continue
            selected.append(win)
            selected_idx.add(pos)
    selected.sort(key=lambda w: (w.get("start") or 0))
    return selected


def _r11_keep_reason(index: Dict[str, Any], win: Dict[str, Any]) -> str:
    stage = str(win.get("stage") or "product")
    text = str(win.get("text") or "")
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    if stage == "hook":
        return "开头已有钩子信息，先保持，不必重写"
    if stage == "cta":
        return "结尾已有进房引导，先保持"
    if stage == "mechanism":
        return "这段权益/机制信息已较完整，先保持"
    if win.get("estimated"):
        return "这是自动补齐段，先保持，避免为了改写而虚构画面"
    if visual.get("shot_size") or visual.get("action"):
        return "这段已有产品演示/画面信息，先保持，不必重写"
    return "这段与本次优先修改方向重复或已够用，先保持"


def _r11_alt_rewrite(index: Dict[str, Any], win: Dict[str, Any], attempt: int) -> str:
    stage = str(win.get("stage") or "product")
    text = str(win.get("text") or "")
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    visual_summary = str(visual.get("summary") or visual.get("description") or "").strip()
    subject = _r10_subject(index, win)
    for prefix in ("这款", "这个", "那款"):
        if subject.startswith(prefix):
            subject = subject[len(prefix):]
            break
    benefit = _r10_benefit(text)
    audience = _r10_audience(text)
    frag = _r10_quote_fragment(text, 26)
    quote = frag
    if stage == "hook":
        variants = [
            f"先别划走——{audience}看这条：{quote or '开头先给结果'}。",
            f"刷到这条先停一下，如果你也在找{benefit}的{subject}，后面有上脸效果。",
            f"开头别急着报产品——先说清楚「{quote or '这一类问题'}」，再给{benefit}的结果。",
        ]
    elif stage == "product":
        variants = [
            f"这一段画面是{visual_summary or subject}：{subject}{benefit}，适合{audience}。",
            f"你看这里的{visual_summary or '产品'}——{subject}主打{benefit}，{audience}可以重点看。",
            f"这一段的重点是「{quote or subject}」，把它落到{audience}的具体场景里说清楚。",
        ]
    elif stage == "proof":
        variants = [
            f"你看这里——{visual_summary or '上脸对比'}，{benefit}是看得见的。",
            f"这一段用「{quote or '实测'}」做证据，镜头切近{subject}，让观众自己看对比。",
            f"先给对比画面，再补一句「{quote or '我上脸试过'}」，比只讲形容词可信。",
        ]
    elif stage == "mechanism":
        offer = _r10_offer(text)
        variants = [
            f"这一段把「{quote or offer}」说清楚：{offer}，具体以直播间实际为准。",
            f"观众最关心能拿到什么——这段直接说「{offer}」，再补使用条件。",
            f"把权益和限制一起说：{offer}，适合{audience}，具体看直播间。",
        ]
    else:
        variants = [
            "结尾直接说：点关注、点预约，开播进直播间看实物。",
            "最后给明确动作：先点关注，再预约开播提醒，避免看完就走。",
            "把下一步说清楚：点关注+预约，开播进直播间看这一款。",
        ]
    rewrite = variants[attempt % len(variants)]
    return _ensure_complete_sentence(rewrite)


def _r11_alt_visual(index: Dict[str, Any], win: Dict[str, Any], attempt: int) -> str:
    stage = str(win.get("stage") or "product")
    text = str(win.get("text") or "")
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    label = win.get("label") or _r10_label(win.get("start", 0), win.get("end", 0))
    shot = str(visual.get("shot_size") or "景别").strip()
    summary = str(visual.get("summary") or visual.get("description") or "").strip()
    quote = _r10_quote_fragment(text, 22)
    kf = win.get("keyframe_t")
    t = f"{kf:g} 秒" if kf is not None else label
    subject = _r10_subject(index, win)
    change = {
        "hook": f"把「{quote or subject}」放到首屏，先给结果/对比，再出品牌字幕",
        "product": f"用{t}这一帧切到{subject}特写，画面留出产品/色号，配一句{summary or '上手演示'}",
        "proof": f"用{t}这一帧做前后/左右对比，同一光线，字幕标出对比部位",
        "mechanism": f"在{label}叠权益贴片字幕（{quote or '活动信息'}），价格/赠品以直播间实际为准",
        "cta": f"最后 2 秒全屏大字「点关注+预约」，画面留{subject}实物",
    }.get(stage, f"在{label}补{subject}特写与字幕")
    return f"{label} 这一段是{shot}「{summary or quote or subject}」；改成：{change}"


def _r11_alt_issue(index: Dict[str, Any], win: Dict[str, Any], attempt: int) -> str:
    stage = str(win.get("stage") or "product")
    label = win["label"]
    frag = _r10_quote_fragment(str(win.get("text") or ""), 28)
    quote = frag or "本段内容"
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    shot = str(visual.get("shot_size") or "画面")
    summary = str(visual.get("summary") or "").strip()
    angle = attempt % 3
    if stage == "product":
        variants = [
            f"{label} 这一段在讲「{quote or summary}」，但没有说清适合谁、什么场景用",
            f"{label} 这一段只念了卖点（{quote or '产品'}），画面没有给对应证据",
            f"{label} 这一段的产品信息偏泛，观众听完记不住这款和别的有什么不同",
        ]
    elif stage == "hook":
        variants = [
            f"{label} 开头是「{quote or '产品名'}」，没有先给人群/问题，刷到容易划走",
            f"{label} 开头信息太泛，观众不知道这条跟自己有没有关系",
            f"{label} 的开头没有具体结果或反差，缺少停下来的理由",
        ]
    elif stage == "mechanism":
        variants = [
            f"{label} 这一段把权益一带而过（{quote or '活动'}），没有说清条件",
            f"{label} 的福利信息不成句，观众听完不知道能拿到什么",
            f"{label} 这一段没有把价格/赠品/时间和适用条件连起来说",
        ]
    elif stage == "cta":
        variants = [
            f"{label} 结尾没有明确动作，观众看完不知道该干什么",
            f"{label} 的进房引导太弱，缺少「现在点哪里」的指令",
            f"{label} 结尾只说了产品，没有让观众进直播间的理由",
        ]
    else:
        variants = [
            f"{label} 这一段「{quote or summary}」缺少可验证的画面证据",
            f"{label} 这段讲的和画面没对上，观众只能听你说",
            f"{label} 这一段没有明确指出看哪里、证明什么",
        ]
    return _customer_clean(variants[angle], "customer")[:240]


def _r11_alt_why(index: Dict[str, Any], win: Dict[str, Any], attempt: int) -> str:
    stage = str(win.get("stage") or "product")
    label = win["label"]
    quote = _r10_quote_fragment(str(win.get("text") or ""), 22)
    visual = win.get("visual") if isinstance(win.get("visual"), dict) else {}
    shot = str(visual.get("shot_size") or "画面")
    base = _r10_why(stage)
    angle = attempt % 3
    prefix = [
        f"{label} 这一段是{shot}「{quote or '本片画面'}」；",
        f"{label} 这一段画面和口播是分开的；",
        f"{label} 这一段承接上一句「{quote or '内容'}」；",
    ][angle]
    return _customer_clean(prefix + base, "customer")[:240]


def _r11_keep_entry(win: Dict[str, Any], index: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "segment_id": win["index_ref"], "index_ref": win["index_ref"],
        "stage": win.get("stage"), "stage_label": R10_STAGE_LABELS.get(win.get("stage"), win.get("stage")),
        "time_range": {"start": win["start"], "end": win["end"], "label": win["label"]},
        "reason": _r11_keep_reason(index, win),
        "changed": False, "kept": True,
    }


def _r11_missing_advice(index: Dict[str, Any], windows: List[Dict[str, Any]],
                        missing: List[str]) -> List[Dict[str, Any]]:
    out = []
    for sid in missing:
        if sid not in R10_STAGE_LABELS or not windows:
            continue
        if sid == "hook":
            win = windows[0]
        elif sid == "cta":
            win = windows[-1]
        elif sid == "mechanism":
            win = windows[max(0, len(windows) - 2)]
        else:
            win = windows[min(len(windows) // 2, len(windows) - 1)]
        item = _r10_missing_advice(index, win, sid)
        item["changed"] = True
        item["missing_stage"] = True
        out.append({
            "stage": sid, "stage_label": R10_STAGE_LABELS.get(sid, sid),
            "time_range": {"start": win["start"], "end": win["end"], "label": win["label"]},
            "segment_id": win["index_ref"], "index_ref": win["index_ref"],
            "issue": item.get("issue"), "rewrite": item.get("rewrite"),
            "visual": item.get("visual"), "priority": item.get("priority", "P1"),
        })
    return out


def build_selective_advice(index: Any, diagnosis: Optional[Dict[str, Any]] = None,
                           basic: Optional[Dict[str, Any]] = None,
                           api_key: Optional[str] = None, model: Optional[str] = None,
                           base_url: Optional[str] = None,
                           mode: str = "customer") -> Dict[str, Any]:
    """Round11：选择性建议（只改 3–6 段 + kept/advice_summary；分析仍覆盖全片）。"""
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    base = _index_of(index)
    duration = _r10_duration(base)
    try:
        windows = _r10_coverage_windows(base)
    except Exception:
        windows = []
    if not windows:
        return {"ok": False, "code": "EMPTY_TIMELINE", "mode_scope": scope}
    # 稀疏 timeline（原始段 ≤2 或窗口 <5）先合成时间窗，保证选择性仍有 3–6 段候选
    if len(windows) < MIN_STEPS or len(_segments(base)) <= 2:
        try:
            synthetic = _synthetic_segments(base, MIN_STEPS)
            if synthetic:
                synthetic_base = dict(base)
                synthetic_base["timeline"] = synthetic
                synthetic_windows = _r10_coverage_windows(synthetic_base)
                if len(synthetic_windows) >= MIN_STEPS:
                    base = synthetic_base
                    windows = synthetic_windows
        except Exception:
            pass
    legacy = _build_structured_advice_legacy(index, diagnosis=diagnosis, basic=basic,
                                             api_key=api_key, model=model, base_url=base_url, mode=mode)
    legacy_steps = list(((legacy.get("data") or {}).get("steps")) or []) if isinstance(legacy, dict) else []
    selected_windows = _r11_select_windows(base, windows)
    steps: List[Dict[str, Any]] = []
    dropped: List[Dict[str, Any]] = []
    stage_prev: Dict[str, List[Dict[str, Any]]] = {}
    product_angles: List[str] = []
    for order, win in enumerate(selected_windows, 1):
        stage = str(win.get("stage") or "product")
        canonical = _r10_rule_step(base, win, order)
        legacy_step = None
        for cand in legacy_steps:
            if not isinstance(cand, dict):
                continue
            ref = str(cand.get("index_ref") or cand.get("segment_id") or "")
            if ref and ref == win["index_ref"]:
                legacy_step = cand
                break
            cs, ce = _r10_num(cand.get("start")), _r10_num(cand.get("end"))
            if cs is not None and ce is not None and min(ce, win["end"]) - max(cs, win["start"]) > 0.2:
                legacy_step = cand
                break
        if legacy_step:
            for key in ("issue", "visual", "why", "priority"):
                if legacy_step.get(key):
                    canonical[key] = legacy_step[key]
            canonical["rewrite"] = _r10_readable_rewrite(base, win)
        # 去同质化：同 stage rewrite/visual 相似 → 换角度；仍相似则改 kept
        accepted = False
        current = dict(canonical)
        for attempt in range(4):
            if attempt:
                current["rewrite"] = _r11_alt_rewrite(base, win, attempt)
                current["visual"] = _r11_alt_visual(base, win, attempt)
                current["issue"] = _r11_alt_issue(base, win, attempt)
                current["why"] = _r11_alt_why(base, win, attempt)
            dup = False
            for prev in stage_prev.get(stage, []):
                if _r11_similar(current.get("rewrite"), prev.get("rewrite")) or \
                        _r11_similar(current.get("visual"), prev.get("visual")) or \
                        _r11_similar(current.get("issue"), prev.get("issue")) or \
                        _r11_similar(current.get("why"), prev.get("why")):
                    dup = True
                    break
            if stage == "product" and _r11_angle(win) in product_angles:
                dup = True
            if not dup:
                accepted = True
                break
        if not accepted:
            dropped.append(win)
            continue
        if stage == "product":
            product_angles.append(_r11_angle(win))
        current["order"] = len(steps) + 1
        current["window_key"] = f"{win['index_ref']}:{win['start']}:{win['end']}"
        current["changed"] = True
        current["kept"] = False
        current["selected"] = True
        steps.append(current)
        stage_prev.setdefault(stage, []).append(current)
    # 去重后不足最低建议数：从未选窗口补足（优先非 product）
    selected_ids = {s.get("index_ref") for s in steps}
    for win in windows:
        if len(steps) >= R11_MIN_CHANGED:
            break
        if win.get("index_ref") in selected_ids or win in dropped:
            continue
        stage = str(win.get("stage") or "product")
        if stage == "product" and sum(1 for s in steps if s.get("stage") == "product") >= R11_PRODUCT_MAX:
            continue
        step = _r10_rule_step(base, win, len(steps) + 1)
        step["window_key"] = f"{win['index_ref']}:{win['start']}:{win['end']}"
        step["changed"] = True
        step["kept"] = False
        step["selected"] = True
        steps.append(step)
        selected_ids.add(win.get("index_ref"))
    steps.sort(key=lambda x: (x.get("start") or 0))
    for i, step in enumerate(steps, 1):
        step["order"] = i
    selected_keys = {str(step.get("window_key") or "") for step in steps}
    kept = []
    seen_kept = set()
    for win in windows:
        key = f"{win['index_ref']}:{win['start']}:{win['end']}"
        if key in selected_keys or key in seen_kept:
            continue
        seen_kept.add(key)
        kept.append(_r11_keep_entry(win, base))
    for win in dropped:
        key = f"{win['index_ref']}:{win['start']}:{win['end']}"
        if key in selected_keys or key in seen_kept:
            continue
        seen_kept.add(key)
        entry = _r11_keep_entry(win, base)
        entry["reason"] = "与同阶段另一段建议角度重复，先保持"
        kept.append(entry)
    total = len(windows)
    changed_n = len(steps)
    kept_n = len(kept)
    changed_cov = round(sum(max(0.0, (s.get("end") or 0) - (s.get("start") or 0)) for s in steps)
                        / max(1e-6, duration) * 100, 1)
    summary_msg = f"共 {total} 段，建议修改 {changed_n} 段，其余 {kept_n} 段保持"
    # 缺位阶段独立建议
    stages_meta = base.get("stages") if isinstance(base.get("stages"), list) else []
    missing = []
    if stages_meta:
        for stage in stages_meta:
            if isinstance(stage, dict) and (stage.get("present") is False or stage.get("missing") is True):
                missing.append(str(stage.get("id") or ""))
    for sid in (base.get("missing_stages") or []):
        if isinstance(sid, str) and sid in R10_STAGE_LABELS and sid not in missing:
            missing.append(sid)
    if not stages_meta:
        present = {w.get("stage") for w in windows if not w.get("estimated")}
        missing = [sid for sid in ("product", "mechanism", "cta") if sid not in present]
    missing_advice = _r11_missing_advice(base, windows, missing)
    summary = str(((legacy.get("data") or {}).get("summary") if isinstance(legacy, dict) else "") or "")
    if not summary:
        try:
            summary = str((basic_assessment(base).get("data") or {}).get("summary") or "")
        except Exception:
            summary = ""
    summary = _sanitize_summary(summary, base, diagnosis, scope) + " " + summary_msg
    result = {
        "ok": True,
        "mode": (legacy.get("mode") if isinstance(legacy, dict) else "offline") or "offline",
        "mode_scope": scope,
        "generated_by": (legacy.get("generated_by") if isinstance(legacy, dict) else "rule") or "rule",
        "estimated": True,
        "data": {
            "summary": _customer_clean(summary, scope)[:320],
            "steps": steps[:6],
            "step_count": len(steps[:6]),
            "changed_n": changed_n,
            "kept_n": kept_n,
            "kept_segments": kept,
            "missing_stage_advice": missing_advice,
            "advice_summary": {
                "segments_total": total,
                "changed_n": changed_n,
                "kept_n": kept_n,
                "changed_coverage_pct": changed_cov,
                "segments_covered_by_changed_or_kept": changed_n + kept_n,
                "reviewed_coverage_pct": 100,
                "message": summary_msg,
            },
            "coverage": {
                "duration_s": duration,
                "steps_n": changed_n,
                "first_start": steps[0]["start"] if steps else None,
                "last_end": steps[-1]["end"] if steps else None,
                "coverage_pct": 100,
                "contiguous": False,
                "reviewed": True,
            },
            "stages": stages_meta or [
                {"id": sid, "order": order, "label": label,
                 "present": sid not in missing, "missing": sid in missing}
                for sid, label, order in R10_STAGES
            ],
            "missing_stages": missing,
        },
    }
    if isinstance(legacy, dict) and legacy.get("fallback_reason"):
        result["fallback_reason"] = legacy.get("fallback_reason")
    return result
