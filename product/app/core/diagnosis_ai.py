# -*- coding: utf-8 -*-
"""diagnosis_ai.py — Round6 视频诊断「默认结果」生成（客户版）。

职责（`product_v3_redesign.md` §3.2 / §2.4）：
* 把内置 skill 的分析结果（`skill_bridge.analyze` / `/api/analyze` 的 data）转成**客户版默认诊断**：
  `{conclusion, score, level, issues×3, advice_top3, evidence, caliber}`；
* LLM **只做人话润色**：不改分数/档位/口径/事实，新增数字或内部词会被拒绝并回退 skill 文案；
* 无 Key → 纯 skill 结果（非空）；有 Key 失败/超时 → 自动回退 skill；**永不抛异常、永不 500**；
* 不承诺成交/ROI（免责声明固定）。

公开接口
--------
    default_diagnosis(analysis, *, api_key=None, model=None, base_url=None,
                      video_id=None, mode="customer", llm_polish=True) -> dict

返回::

    {"ok": true, "mode": "offline"|"deepseek", "generated_by": "skill"|"skill+llm",
     "video_id": str, "llm_used": int, "disclaimer": str,
     "data": {
        "conclusion": str,
        "score": {"value": float|None, "display": str, "metric": str, "metric_label": str},
        "level": {"code": str, "label": str, "meaning": str},
        "issues": [{"id","title","detail","severity","evidence":{"time_window","segment_id","dimension","dimension_name"}}],
        "advice_top3": [{"id","priority","priority_label","title","before","after","expected","why"}],
        "evidence": {"dimensions":[...], "indicators":[...], "flags":[...],
                     "advice_count": int, "source": {...}, "caliber": {...}},
        "caliber": {"label","note","not_promise"},
     }}
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

__all__ = ["default_diagnosis", "MAX_ISSUES", "MAX_ADVICE", "DISCLAIMER"]

MAX_ISSUES = 3
MAX_ADVICE = 3
DISCLAIMER = (
    "本诊断由产品内置评估能力基于视频内容与可用数据生成，仅供优化参考；"
    "不承诺成交额、ROI、GMV 或点预测精度，活动/价格信息以直播间实际为准。"
)

_TIER_PLAIN = {
    "S": ("标杆样板", "同类里领先，可当模板复用"),
    "A": ("值得投放", "中上水平，补 1-2 个短板就有机会再上一档"),
    "B": ("及格线", "中等水平，有明显可改的短板"),
    "C": ("需要优化", "偏弱，建议按 P0 先改一轮"),
    "D": ("建议重做", "较弱，先保住钩子与证明再谈机制"),
}
_CALIBER_LABEL = {
    "content_proxy": "内容评估口径",
    "content": "内容评估口径",
    "measured": "实测校准口径",
    "blend": "实测校准口径",
}
_PRIORITY_LABEL = {"P0": "立改", "P1": "提升", "P2": "加分"}
_INTERNAL_TERMS = ("daoliu", "skill", "model_spec", "案例库", "权重", "阈值", "批次", "样本编号",
                   "L1", "pairwise", "熵权", "AHP", "PLIS", "v2.0.0-frozen")
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|％|元|块|分|小时|h|天|分钟|秒|s|瓶|支|片|件|盒|套|折)?")
_FILLER = ("嗯", "啊", "然后", "就是说", "其实")


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _unwrap(analysis: Any) -> Dict[str, Any]:
    if not isinstance(analysis, dict):
        return {}
    for key in ("data", "diagnosis", "analysis", "result"):
        inner = analysis.get(key)
        if isinstance(inner, dict) and ("v2" in inner or "advice" in inner or "primary" in inner
                                        or "score" in inner):
            return inner
    return analysis


def _first(d: Any, *keys: str, default: Any = None) -> Any:
    if isinstance(d, dict):
        for k in keys:
            if k in d and d[k] is not None:
                return d[k]
    return default


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def _fmt(v: Any, nd: int = 1) -> str:
    f = _num(v)
    if f is None:
        return "—"
    s = f"{f:.{nd}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def _sanitize(text: Any, mode: str) -> str:
    """客户版文本脱敏（复用 deepseek.sanitize_reply；不可用时保守清理）。"""
    s = "" if text is None else str(text)
    if mode == "provider":
        return s
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
        return DS.sanitize_reply(s, "customer")
    except Exception:  # pragma: no cover - 防御
        for term in _INTERNAL_TERMS:
            s = s.replace(term, "")
        return s


def _numbers(text: Any) -> List[str]:
    out = []
    for match in _NUMBER_RE.findall("" if text is None else str(text)):
        token = re.sub(r"\s+", "", str(match))
        if token:
            out.append(token)
    return out


def _same_number_set(allowed: List[str], candidate: List[str]) -> bool:
    return set(candidate) <= set(allowed)


def _has_internal_term(text: str) -> bool:
    low = (text or "").lower()
    return any(term.lower() in low for term in _INTERNAL_TERMS)


def _tier_info(code: str, label_fallback: str = "") -> Tuple[str, str, str]:
    code = str(code or "").upper()
    label, meaning = _TIER_PLAIN.get(code, (label_fallback or code or "未分档", ""))
    return code, label, meaning


# ---------------------------------------------------------------------------
# skill 结果 → 客户诊断骨架
# ---------------------------------------------------------------------------
_CANONICAL_LEVEL_BASIS_LABELS = {
    "dei_content": "内容评估 DEI（内容口径 B，provisional）",
    "v1_content_score": "内容导流力（内置 v1 规则模型）",
    "dei_measured": "实测指标 DEI（口径 A）",
}
_CANONICAL_LEVEL_MEANINGS = {
    "S": "同类里领先，可当模板复用",
    "A": "值得投放，补齐 1-2 个短板可继续提升",
    "B": "及格线，建议按 P0 建议改一版再投",
    "C": "需要优化，先解决 P0 问题再放量",
    "D": "建议重做，结构与证明链需要重构",
}
_LOW_CONFIDENCE_LABEL = "低置信参考（缺口播文案/仅画面）"
_LOW_CONFIDENCE_MEANING = "缺少口播文案时仅能依据画面与结构粗判，建议补充文案或时长轴文本后重跑"


def _grade_from_score(value: Optional[float]) -> str:
    if value is None:
        return ""
    if value >= 80.3:
        return "S"
    if value >= 73.2:
        return "A"
    if value >= 67.4:
        return "B"
    if value >= 64.7:
        return "C"
    return "D"


def _infer_low_confidence(analysis: Dict[str, Any]) -> bool:
    """缺口播文案/仅画面（与后端 canonical 规则对齐的容错推断）。"""
    input_summary = analysis.get("input_summary") if isinstance(analysis.get("input_summary"), dict) else {}
    meta = analysis.get("meta") if isinstance(analysis.get("meta"), dict) else {}
    for key in ("transcript_provided", "has_transcript"):
        if meta.get(key) is False or input_summary.get(key) is False:
            return True
    if input_summary.get("transcript_missing") is True:
        return True
    if input_summary.get("transcript_chars") not in (None, "") and _num(input_summary.get("transcript_chars")) == 0:
        return True
    source = str(meta.get("transcript_source") or "").lower()
    if source.startswith("synthetic") or source in ("none", "missing"):
        return True
    mode = analysis.get("mode") if isinstance(analysis.get("mode"), dict) else {}
    if str(mode.get("text") or "").lower() in ("none", "missing"):
        return True
    for flag in (analysis.get("flags") or []):
        code = str(flag.get("code") if isinstance(flag, dict) else flag).upper()
        if any(k in code for k in ("TRANSCRIPT", "NO_TEXT", "VISUAL_ONLY", "MISSING_TEXT")):
            return True
    transcript = analysis.get("transcript") if isinstance(analysis.get("transcript"), dict) else {}
    if transcript and not transcript.get("segments"):
        return True
    return False


def _canonical_from_fields(analysis: Dict[str, Any]) -> Dict[str, Any]:
    """按后端规范口径（dei_content → v1_content_score → primary）推断分数/档位/置信度。"""
    primary = analysis.get("primary") if isinstance(analysis.get("primary"), dict) else {}
    v1 = analysis.get("v1") if isinstance(analysis.get("v1"), dict) else {}
    v2 = analysis.get("v2") if isinstance(analysis.get("v2"), dict) else {}
    dei_content = _num(analysis.get("dei_content"))
    dei_tier = str(analysis.get("dei_content_tier") or "").upper()[:1]
    v1_score = _num(v1.get("score"))
    v1_grade = str(v1.get("grade") or "").upper()[:1]
    if dei_content is not None and dei_tier in _TIER_PLAIN:
        metric, metric_label = "dei_content", _CANONICAL_LEVEL_BASIS_LABELS["dei_content"]
        value, tier, provisional = dei_content, dei_tier, True
    elif v1_score is not None and v1_grade in _TIER_PLAIN:
        metric, metric_label = "v1_content_score", _CANONICAL_LEVEL_BASIS_LABELS["v1_content_score"]
        value, tier, provisional = v1_score, v1_grade, False
    else:
        metric = str(primary.get("metric") or "v1_content_score")
        metric_label = _CANONICAL_LEVEL_BASIS_LABELS.get(metric, "内容评估分")
        value = _num(primary.get("score"))
        tier = str(primary.get("tier") or "").upper()[:1]
        if tier not in _TIER_PLAIN:
            tier = _grade_from_score(value)
        provisional = metric == "dei_content" or bool(primary.get("provisional"))
    low = _infer_low_confidence(analysis)
    confidence = "low" if low else "normal"
    return {
        "score": {
            "value": value,
            "display": (f"{value:.1f} / 100" if value is not None else "—"),
            "metric": metric, "metric_label": metric_label,
            "confidence": confidence, "provisional": bool(provisional) or confidence == "low",
        },
        "level": {
            "code": tier,
            "label": (_LOW_CONFIDENCE_LABEL if low else f"{tier}-{_TIER_PLAIN.get(tier, ('参考档位',))[0]}"),
            "meaning": (_LOW_CONFIDENCE_MEANING if low else _CANONICAL_LEVEL_MEANINGS.get(tier, "参考内置模型档位说明")),
            "basis": metric, "basis_label": metric_label,
            "confidence": confidence, "provisional": confidence == "low" or bool(provisional),
        },
        "confidence": confidence,
        "level_basis": {"metric": metric, "metric_label": metric_label, "tier_source": metric,
                        "tier": tier, "low_confidence": confidence == "low"},
        "caliber": metric,
    }


def _pick_score(analysis: Dict[str, Any], canonical: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """分数/档位：优先用后端传入的 canonical（同一口径），否则按后端规则推断。"""
    if isinstance(canonical, dict) and isinstance(canonical.get("score"), dict):
        base = _canonical_from_fields(analysis)
        score = dict(base["score"])
        for key in ("value", "display", "metric", "metric_label", "confidence", "provisional"):
            if canonical["score"].get(key) is not None:
                score[key] = canonical["score"][key]
        level = dict(base["level"])
        if isinstance(canonical.get("level"), dict):
            for key in ("code", "label", "meaning", "basis", "basis_label", "confidence", "provisional"):
                if canonical["level"].get(key) is not None:
                    level[key] = canonical["level"][key]
        return {
            "value": _num(score.get("value")),
            "display": score.get("display") or ("—" if score.get("value") is None else f"{_num(score.get('value')):.1f} / 100"),
            "metric": str(score.get("metric") or ""),
            "metric_label": str(score.get("metric_label") or ""),
            "tier": str(level.get("code") or ""),
            "tier_label": str(level.get("label") or ""),
            "caliber": str(canonical.get("caliber") or score.get("metric") or ""),
            "confidence": str(score.get("confidence") or level.get("confidence") or "normal"),
            "provisional": bool(score.get("provisional") or level.get("provisional")),
            "v1": _num((analysis.get("v1") or {}).get("score")) if isinstance(analysis.get("v1"), dict) else None,
            "v2": _num((analysis.get("v2") or {}).get("dei")) if isinstance(analysis.get("v2"), dict) else None,
            "level_obj": level,
            "level_basis": canonical.get("level_basis") or _canonical_from_fields(analysis)["level_basis"],
        }
    base = _canonical_from_fields(analysis)
    score = base["score"]
    level = base["level"]
    return {
        "value": _num(score.get("value")),
        "display": score.get("display") or "—",
        "metric": str(score.get("metric") or ""),
        "metric_label": str(score.get("metric_label") or ""),
        "tier": str(level.get("code") or ""),
        "tier_label": str(level.get("label") or ""),
        "caliber": str(base.get("caliber") or ""),
        "confidence": str(base.get("confidence") or "normal"),
        "provisional": bool(score.get("provisional")),
        "v1": _num((analysis.get("v1") or {}).get("score")) if isinstance(analysis.get("v1"), dict) else None,
        "v2": _num((analysis.get("v2") or {}).get("dei")) if isinstance(analysis.get("v2"), dict) else None,
        "level_obj": level,
        "level_basis": base.get("level_basis") or {},
    }


def _collect_advice(analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
    advice = analysis.get("advice") if isinstance(analysis.get("advice"), dict) else {}
    items: List[Dict[str, Any]] = []
    for raw in (advice.get("items") or []):
        if isinstance(raw, dict):
            items.append(_normalize_advice(raw))
    groups = advice.get("groups") if isinstance(advice.get("groups"), dict) else {}
    for priority in ("P0", "P1", "P2"):
        for raw in (groups.get(priority) or []):
            if isinstance(raw, dict):
                item = _normalize_advice(raw)
                if not item.get("priority"):
                    item["priority"] = priority
                items.append(item)
    seen = set()
    unique = []
    for item in items:
        key = item.get("id") or (item.get("title"), item.get("priority"))
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    order = {"P0": 0, "P1": 1, "P2": 2}
    unique.sort(key=lambda x: order.get(str(x.get("priority") or ""), 9))
    return unique


def _normalize_advice(raw: Dict[str, Any]) -> Dict[str, Any]:
    timeline = raw.get("timeline") if isinstance(raw.get("timeline"), list) else []
    window = None
    if timeline and isinstance(timeline[0], dict):
        start, end = timeline[0].get("start"), timeline[0].get("end")
        if isinstance(start, (int, float)) and isinstance(end, (int, float)):
            window = f"{start:g}–{end:g}s"
    return {
        "id": raw.get("id") or raw.get("advice_id"),
        "priority": str(raw.get("priority") or raw.get("priority_plain") or "P?"),
        "title": str(raw.get("issue") or raw.get("title") or raw.get("problem") or "").strip(),
        "detail": str(raw.get("suggestion") or raw.get("how") or raw.get("action") or "").strip(),
        "before": str(raw.get("before") or "").strip(),
        "after": str(raw.get("rewrite_example") or raw.get("after") or "").strip(),
        "expected": str(raw.get("expected_gain") or raw.get("expected") or "").strip(),
        "why": str(raw.get("why_plain") or raw.get("why") or "").strip(),
        "window": window,
        "segment_id": raw.get("stage") or raw.get("timeline_hint") or "",
    }


def _pick_dims(analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
    dims = analysis.get("dimensions")
    if not isinstance(dims, list):
        v2 = analysis.get("v2") if isinstance(analysis.get("v2"), dict) else {}
        dims = v2.get("dimensions") if isinstance(v2.get("dimensions"), list) else []
    out = []
    for raw in dims:
        if not isinstance(raw, dict):
            continue
        score = _num(raw.get("score"))
        if score is None:
            continue
        out.append({"id": str(raw.get("id") or ""), "name": str(raw.get("name") or raw.get("id") or ""),
                    "score": score, "source": str(raw.get("source") or "")})
    return out


def _build_issues(analysis: Dict[str, Any], advice: List[Dict[str, Any]],
                  dims: List[Dict[str, Any]], mode: str,
                  low_confidence: bool = False) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    if low_confidence:
        issues.append({
            "id": "issue-transcript",
            "title": "缺少口播文案，诊断置信度低",
            "detail": "当前只能依据画面与结构粗判；补充口播文案或带时间轴的文案后重跑会更准。",
            "severity": "high",
            "evidence": {"time_window": None, "segment_id": None,
                         "dimension": None, "dimension_name": None},
        })
    for item in advice:
        if len(issues) >= MAX_ISSUES:
            break
        title = _sanitize(item["title"], mode)
        detail = _sanitize(item["detail"], mode)
        if not title:
            continue
        severity = "high" if str(item.get("priority")) == "P0" else (
            "mid" if str(item.get("priority")) == "P1" else "low")
        issues.append({
            "id": str(item.get("id") or f"issue-{len(issues) + 1}"),
            "title": title[:80],
            "detail": detail[:220],
            "severity": severity,
            "evidence": {
                "time_window": item.get("window"),
                "segment_id": item.get("segment_id") or None,
                "dimension": None,
                "dimension_name": None,
            },
        })
    if len(issues) < MAX_ISSUES and dims:
        weakest = sorted(dims, key=lambda d: d["score"])[: MAX_ISSUES - len(issues)]
        for dim in weakest:
            issues.append({
                "id": f"dim-{dim['id'] or len(issues) + 1}",
                "title": _sanitize(f"{dim['name']}偏弱", mode)[:80],
                "detail": _sanitize(f"这一项 {_fmt(dim['score'])} 分，是当前相对拖后腿的部分，"
                                    f"先补它比继续堆强项更划算。", mode)[:220],
                "severity": "mid",
                "evidence": {"time_window": None, "segment_id": None,
                             "dimension": dim["id"] if mode == "provider" else None,
                             "dimension_name": _sanitize(dim["name"], mode)},
            })
    return issues[:MAX_ISSUES]



def _build_advice(advice: List[Dict[str, Any]], dims: List[Dict[str, Any]], mode: str,
                  low_confidence: bool = False) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if low_confidence:
        out.append({
            "id": "advice-transcript",
            "priority": "P0",
            "priority_label": "立改",
            "title": "补口播文案或时长轴文本后重跑",
            "before": "当前仅画面粗判",
            "after": "补充口播文案（或带时间轴的文案）后重新诊断，分数与建议会更准",
            "expected": "",
            "why": "缺少口播文案时只能按画面与结构粗判",
        })
    for item in advice[:max(0, MAX_ADVICE - len(out))]:
        priority = str(item.get("priority") or "P1").upper()
        out.append({
            "id": str(item.get("id") or f"advice-{len(out) + 1}"),
            "priority": priority if priority in _PRIORITY_LABEL else "P1",
            "priority_label": _PRIORITY_LABEL.get(priority, "提升"),
            "title": _sanitize(item["title"], mode)[:80],
            "before": _sanitize(item["before"] or item["title"], mode)[:160],
            "after": _sanitize(item["after"] or item["detail"], mode)[:200],
            "expected": _sanitize(item.get("expected") or "", mode)[:120],
            "why": _sanitize(item.get("why") or "", mode)[:160],
        })
    if len(out) < MAX_ADVICE and dims:
        for dim in sorted(dims, key=lambda d: d["score"])[: MAX_ADVICE - len(out)]:
            out.append({
                "id": f"advice-dim-{dim['id'] or len(out) + 1}",
                "priority": "P1",
                "priority_label": "提升",
                "title": _sanitize(f"补强「{dim['name']}」", mode)[:80],
                "before": _sanitize(f"{dim['name']}只有 {_fmt(dim['score'])} 分", mode)[:160],
                "after": _sanitize("先补这一项的证据/镜头，再复测对比", mode)[:200],
                "expected": "",
                "why": "",
            })
    return out[:MAX_ADVICE]



def _build_evidence(analysis: Dict[str, Any], dims: List[Dict[str, Any]], advice: List[Dict[str, Any]],
                    score: Dict[str, Any], mode: str) -> Dict[str, Any]:
    indicators = analysis.get("indicators")
    if not isinstance(indicators, list):
        v2 = analysis.get("v2") if isinstance(analysis.get("v2"), dict) else {}
        indicators = v2.get("indicators") if isinstance(v2.get("indicators"), list) else []
    ind_out = []
    for raw in indicators:
        if not isinstance(raw, dict):
            continue
        if raw.get("available") is False:
            continue
        name = _sanitize(raw.get("name") or raw.get("id") or "", mode)
        ind_out.append({
            "name": name,
            "id": str(raw.get("id") or "") if mode == "provider" else None,
            "score": _num(raw.get("score")),
        })
    flags_out = []
    for flag in (analysis.get("flags") or []):
        if isinstance(flag, dict):
            code = str(flag.get("code") or "")
            msg = str(flag.get("message") or "")
            if not code and not msg:
                continue
            flags_out.append({
                "code": code if mode == "provider" else None,
                "level": str(flag.get("severity") or ""),
                "message": _sanitize(msg or code, mode)[:160],
            })
    dim_out = []
    for dim in dims[:6]:
        dim_out.append({
            "name": _sanitize(dim["name"], mode),
            "id": dim["id"] if mode == "provider" else None,
            "score": dim["score"],
        })
    source = {
        "engine": "skill+model" if mode == "provider" else "内置评估",
        "advice_count": len(advice),
        "measured": bool(score.get("caliber") in ("measured", "blend")),
    }
    if mode == "provider":
        source.update({
            "model_version": analysis.get("model_version") or analysis.get("engine"),
            "report_engine": analysis.get("report_engine"),
            "caliber_raw": score.get("caliber"),
        })
    return {
        "dimensions": dim_out,
        "indicators": ind_out[:9],
        "flags": flags_out[:6],
        "advice_count": len(advice),
        "source": source,
        "caliber": _build_caliber(score),
    }


def _build_caliber(score: Dict[str, Any]) -> Dict[str, str]:
    raw = str(score.get("caliber") or "")
    metric = str(score.get("metric") or "")
    confidence = str(score.get("confidence") or "normal")
    label = _CALIBER_LABEL.get(raw)
    if not label:
        if metric == "dei_measured":
            label = "实测校准口径"
        elif metric in ("dei_content", "dei", "v1", "v1_content_score") or metric.startswith("dei"):
            label = "内容评估口径"
        else:
            label = "综合评估口径"
    if confidence == "low":
        note = "仅依据画面与结构粗判（缺口播文案），置信度低；补齐口播文案或时长轴文本后重跑再作判断。"
    elif label == "实测校准口径":
        note = "已结合实测指标计算，比纯内容评估更硬；仍需覆盖率足够才有效，不能预测成交。"
    else:
        note = "还没有足够实测数据，用内容结构推算，只代表「内容导流潜力」，不代表真实效果。"
    return {"label": label, "note": note, "confidence": confidence,
            "not_promise": "分档是相对同类参考样本的位置，不是平台流量评级或成交承诺。"}



def _build_conclusion(analysis: Dict[str, Any], score: Dict[str, Any],
                      level_obj: Dict[str, Any], issues: List[Dict[str, Any]],
                      mode: str, low_confidence: bool = False) -> str:
    value = _num(score.get("value"))
    level_label = str((level_obj or {}).get("label") or score.get("tier_label") or "")
    if low_confidence:
        if value is not None:
            text = f"仅画面粗判 {value:.1f} 分，建议补充口播文案或时长轴文本后重跑。"
        else:
            text = "仅画面粗判，建议补充口播文案或时长轴文本后重跑。"
        return _sanitize(text, mode)[:240]
    metric_label = re.sub(r"（[^）]*）|\([^)]*\)", "", str(score.get("metric_label") or "导流力")).strip()
    level_short = level_label.split("-")[-1] if "-" in level_label else level_label
    if value is not None:
        base = f"这条视频的{metric_label or '导流力'}是 {value:.1f} 分（{level_short or '未分档'}）"
    else:
        base = f"这条视频属于「{level_short or '未分档'}」"
    if issues:
        first = issues[0]
        base += f"；最值得先改的是「{first.get('title') or ''}」"
        if first.get("detail"):
            base += f"——{first['detail']}"
    return _sanitize(base + "。", mode)[:260]



def _build_skeleton(analysis: Any, video_id: Optional[str], mode: str,
                    canonical: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    data = _unwrap(analysis)
    mode = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    score = _pick_score(data, canonical)
    low_confidence = str(score.get("confidence") or "").lower() == "low"
    level_obj = score.get("level_obj") if isinstance(score.get("level_obj"), dict) else {}
    dims = _pick_dims(data)
    advice = _collect_advice(data)
    issues = _build_issues(data, advice, dims, mode, low_confidence=low_confidence)
    advice_top3 = _build_advice(advice, dims, mode, low_confidence=low_confidence)
    evidence = _build_evidence(data, dims, advice, score, mode)
    if low_confidence:
        evidence["source"]["confidence"] = "low"
    evidence["key_reasons"] = len(issues)
    conclusion = _build_conclusion(data, score, level_obj, issues, mode, low_confidence=low_confidence)
    caliber = _build_caliber(score)
    score_out = {
        "value": score.get("value"), "display": score.get("display"),
        "metric": score.get("metric"), "metric_label": score.get("metric_label"),
        "confidence": score.get("confidence") or "normal",
        "provisional": bool(score.get("provisional")),
    }
    level_out = {
        "code": level_obj.get("code") or score.get("tier"),
        "label": level_obj.get("label") or score.get("tier_label"),
        "meaning": level_obj.get("meaning") or "",
        "basis": level_obj.get("basis") or score.get("metric"),
        "basis_label": level_obj.get("basis_label") or score.get("metric_label"),
        "confidence": level_obj.get("confidence") or score.get("confidence") or "normal",
        "provisional": bool(level_obj.get("provisional") or score.get("provisional")),
    }
    return {
        "video_id": str(video_id or data.get("video_id") or data.get("fid") or ""),
        "conclusion": conclusion,
        "score": score_out,
        "level": level_out,
        "confidence": score.get("confidence") or "normal",
        "level_basis": score.get("level_basis") or {},
        "issues": issues,
        "advice_top3": advice_top3,
        "evidence": evidence,
        "caliber": caliber,
        "disclaimer": DISCLAIMER,
    }



def _llm_polish(skeleton: Dict[str, Any], api_key: Optional[str], model: Optional[str],
                base_url: Optional[str]) -> Tuple[Optional[Dict[str, Any]], str]:
    """LLM 只做文案润色：不改数字/档位/口径/事实；新增数字或内部词字段拒绝。"""
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
    except ImportError as exc:  # pragma: no cover - 防御
        return None, f"deepseek 模块不可用：{exc}"
    allowed_numbers = _numbers(json.dumps(skeleton, ensure_ascii=False))
    payload = {
        "conclusion": skeleton.get("conclusion"),
        "level": skeleton.get("level"),
        "score": skeleton.get("score"),
        "confidence": skeleton.get("confidence"),
        "issues": [{"id": x.get("id"), "title": x.get("title"), "detail": x.get("detail")}
                   for x in skeleton.get("issues") or []],
        "advice": [{"id": x.get("id"), "priority": x.get("priority"), "title": x.get("title"),
                    "before": x.get("before"), "after": x.get("after"), "expected": x.get("expected")}
                   for x in skeleton.get("advice_top3") or []],
    }
    system = (
        "你是短视频导流效果诊断的讲解助手，服务对象是商家。只做「说人话」的润色。\n"
        "硬性规则（违反即无效）：\n"
        "1) 不能改分数、档位、置信度与口径判断，也不能新增/修改任何数字（只能引用输入里已有的数字）；\n"
        "2) 不能新增事实（人群/素材/活动信息/时间等），不要承诺成交、ROI、效果；\n"
        "3) 不要出现内部模型/内部技能/参考数据/权重/口径参数等词；\n"
        "4) 每条不超过 80 字，口语、具体、可执行；JSON 字段 id 必须与输入一致；\n"
        "5) 若输入 confidence=low（缺口播文案），结论必须保留「仅画面粗判」「补充口播文案后重跑」含义，不得给出档位结论。\n"
        '只输出严格 JSON：{"conclusion": str, "issues":[{"id","title","detail"}], '
        '"advice":[{"id","title","after"}]}'
    )
    user = "diagnosis_polish_v1\n输入（只润色文字，不改数字/档位）：\n" + json.dumps(payload, ensure_ascii=False)
    kwargs: Dict[str, Any] = {"tools": [], "temperature": 0.3, "max_tokens": 900}
    if model:
        kwargs["model"] = model
    if base_url:
        kwargs["base_url"] = base_url
    result = DS.chat([{"role": "system", "content": system},
                      {"role": "user", "content": user}], api_key=api_key, **kwargs)
    if not isinstance(result, dict) or not result.get("ok"):
        return None, str((result or {}).get("code") or "LLM_ERROR")
    obj = _parse_json(result.get("reply") or "")
    if not isinstance(obj, dict):
        return None, "LLM_JSON_INVALID"
    polished: Dict[str, Any] = {}

    def _accept_text(text: Any, source_text: Any, limit: int) -> Optional[str]:
        if not isinstance(text, str) or not text.strip():
            return None
        text = text.strip()
        if len(text) > limit:
            return None
        if _has_internal_term(text):
            return None
        if not _same_number_set(allowed_numbers, _numbers(text)):
            return None
        source_numbers = _numbers(source_text)
        if not _same_number_set(allowed_numbers, source_numbers):
            return None
        if skeleton.get("confidence") == "low":
            for tier_word in ("建议重做", "值得投放", "标杆"):
                if tier_word in text:
                    return None
        return text

    conclusion_source = skeleton.get("conclusion")
    conclusion = _accept_text(obj.get("conclusion"), conclusion_source, 240)
    if conclusion:
        polished["conclusion"] = conclusion
    issues_out = {}
    for item in (obj.get("issues") or []):
        if not isinstance(item, dict):
            continue
        sid = str(item.get("id") or "")
        source = next((x for x in skeleton.get("issues") or [] if str(x.get("id")) == sid), None)
        if source is None:
            continue
        title = _accept_text(item.get("title"), source.get("title"), 60)
        detail = _accept_text(item.get("detail"), source.get("detail"), 220)
        if title or detail:
            issues_out[sid] = {"title": title, "detail": detail}
    if issues_out:
        polished["issues"] = issues_out
    advice_out = {}
    for item in (obj.get("advice") or []):
        if not isinstance(item, dict):
            continue
        aid = str(item.get("id") or "")
        source = next((x for x in skeleton.get("advice_top3") or [] if str(x.get("id")) == aid), None)
        if source is None:
            continue
        title = _accept_text(item.get("title"), source.get("title"), 60)
        after = _accept_text(item.get("after"), source.get("after"), 200)
        if title or after:
            advice_out[aid] = {"title": title, "after": after}
    if advice_out:
        polished["advice"] = advice_out
    if not polished:
        return None, "LLM_NO_VALID_FIELD"
    return polished, ""


def _parse_json(text: str) -> Optional[Dict[str, Any]]:
    if not isinstance(text, str):
        return None
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    candidates = [s]
    start, end = s.find("{"), s.rfind("}")
    if 0 <= start < end:
        candidates.append(s[start:end + 1])
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
    return None


def _merge_polish(skeleton: Dict[str, Any], polished: Dict[str, Any]) -> Dict[str, Any]:
    out = json.loads(json.dumps(skeleton, ensure_ascii=False))
    if polished.get("conclusion"):
        out["conclusion"] = polished["conclusion"]
    issues = out.get("issues") or []
    for issue in issues:
        patch = (polished.get("issues") or {}).get(str(issue.get("id")))
        if isinstance(patch, dict):
            if patch.get("title"):
                issue["title"] = patch["title"]
            if patch.get("detail"):
                issue["detail"] = patch["detail"]
    advice = out.get("advice_top3") or []
    for item in advice:
        patch = (polished.get("advice") or {}).get(str(item.get("id")))
        if isinstance(patch, dict):
            if patch.get("title"):
                item["title"] = patch["title"]
            if patch.get("after"):
                item["after"] = patch["after"]
    return out


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def default_diagnosis(analysis: Any, *, api_key: Optional[str] = None,
                      model: Optional[str] = None, base_url: Optional[str] = None,
                      video_id: Optional[str] = None, mode: str = "customer",
                      llm_polish: bool = True,
                      canonical: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """把 skill 分析结果转成客户版默认诊断（永不抛异常；无 Key/失败回退 skill 结果）。

    参数
    ----
    analysis : skill 分析结果（`skill_bridge.analyze` / `/api/analyze` data / 原始 v1+v2 对象均可）。
    api_key/model/base_url : 有 Key 时对文案做人话润色（数字/档位/口径不变；失败回退 skill）。
    video_id : 可选覆盖（诊断页绑定 video_id）。
    mode : customer（默认，脱敏）/ provider（服务商模式保留内部依据）。
    llm_polish : False 时跳过 LLM（纯 skill，最快）。
    """
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    try:
        skeleton = _build_skeleton(analysis, video_id, scope, canonical)
    except Exception as exc:  # pragma: no cover - 防御
        skeleton = {
            "video_id": str(video_id or ""),
            "conclusion": "暂时无法生成诊断结论，请重新分析这条视频。",
            "score": {"value": None, "display": "—", "metric": "", "metric_label": "导流力评分",
                      "confidence": "low", "provisional": True},
            "level": {"code": "", "label": "低置信参考（缺口播文案/仅画面）",
                      "meaning": "缺少口播文案时仅能依据画面与结构粗判", "basis": "",
                      "confidence": "low", "provisional": True},
            "confidence": "low", "level_basis": {},
            "issues": [], "advice_top3": [],
            "evidence": {"dimensions": [], "indicators": [], "flags": [], "advice_count": 0,
                         "source": {}, "caliber": {"label": "综合评估口径", "note": "",
                                                   "not_promise": ""}},
            "caliber": {"label": "综合评估口径", "note": "", "not_promise": ""},
            "disclaimer": DISCLAIMER,
        }
    result: Dict[str, Any] = {
        "ok": True,
        "mode": "offline",
        # 客户版用中性值（不出现内部 "skill" 字样）；provider 保留内部口径
        "generated_by": "skill" if scope == "provider" else "builtin",
        "mode_scope": scope,
        "video_id": skeleton.get("video_id") or str(video_id or ""),
        "llm_used": 0,
        "data": skeleton,
        "disclaimer": skeleton.get("disclaimer") or DISCLAIMER,
    }
    if scope == "provider":
        result["generated_by_raw"] = "skill"
    if not llm_polish:
        result["fallback_reason"] = "LLM_DISABLED"
        return result
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
        configured = DS.is_configured(api_key, base_url)
    except Exception:  # pragma: no cover - 防御
        configured = bool(api_key)
    if not configured:
        result["fallback_reason"] = "NO_API_KEY"
        return result
    polished, reason = _llm_polish(skeleton, api_key, model, base_url)
    if not polished:
        result["fallback_reason"] = reason or "LLM_FALLBACK"
        return result
    merged = _merge_polish(skeleton, polished)
    used = 1 if polished.get("conclusion") else 0
    used += len(polished.get("issues") or {})
    used += len(polished.get("advice") or {})
    result.update({
        "mode": "deepseek",
        "generated_by": ("skill+llm" if scope == "provider" else "builtin+llm"),
        "llm_used": used,
    })
    if scope == "provider":
        result["generated_by_raw"] = "skill+llm"
    result["data"] = merged
    result["disclaimer"] = merged.get("disclaimer") or DISCLAIMER
    return result
