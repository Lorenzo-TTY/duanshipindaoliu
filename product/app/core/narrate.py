# -*- coding: utf-8 -*-
"""narrate.py — 通俗化诊断叙述（v1.1 增补：/api/narrate）。

把 ``/api/analyze`` 的结构化结果翻译成**面向商家/运营的通俗叙述**：L1 一句话结论、
L2 为什么、L3 优先改哪里、L4 台词改写草稿、L5 口径与边界。

两种模式（保证 /api/narrate 永不 500）：
* **在线**：配置了 DeepSeek API Key 时调用 DeepSeek 生成（``generated_by="deepseek"``）；
  提示词强制 JSON 输出，解析失败/调用失败自动回退模板。
* **离线**：无 Key 或调用失败 → 确定性模板（``generated_by="template"``，``mode="offline"``），
  句式「现象 → 为什么 → 怎么办」，所有数字直接取自分析结果，不自行编造。

接口（与 product-backend 约定，见项目 AI 契约文档 AI_CONTRACT.md）
--------------------------------------------------------------------
    narrate(analysis, language="zh", style="seller", api_key=None, model=None,
            base_url=None, timeout=None, retries=None) -> dict

返回::

    {"ok": true, "mode": "deepseek"|"offline",
     "data": {"headline": str, "summary": str,
              "sections": [{"id","title","text"}],
              "suggestion_texts": [{"advice_id","text"}],
              "rewrite_draft": {"before","after"},
              "disclaimer": str, "generated_by": "deepseek"|"template",
              "tier_plain": {"code","label","meaning"}},
     ... 降级时附加 "fallback_reason"/"degraded_from"}

约束：零第三方依赖；不打印/落盘 API Key（透传 deepseek.chat，仅内存）；不承诺成交/ROI。
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

__all__ = [
    "narrate", "narrate_script", "build_template_narrative", "TIER_PLAIN", "DISCLAIMER",
    "content_sources", "content_status", "content_dir",
    "get_tier_plain", "get_disclaimers", "get_benchmark", "get_dei_caliber",
    "get_v1_info", "find_glossary_entry", "get_advice_items", "get_prohibited",
    "get_advice_index", "get_narrate_rule_map",
]

# 分档通俗映射（S=标杆样板 / A=值得投放 / B=及格线 / C=需要优化 / D=建议重做）
TIER_PLAIN: Dict[str, Tuple[str, str]] = {
    "S": ("标杆样板", "同类里领先，可当模板复用"),
    "A": ("值得投放", "中上水平，小改就能再上一档"),
    "B": ("及格线", "中等水平，有明显可改的短板"),
    "C": ("需要优化", "偏弱，建议按 P0 建议先改一轮"),
    "D": ("建议重做", "较弱，优先保住钩子与证明再谈机制"),
}

DISCLAIMER = (
    "本叙述由 LIVEFLOW Quant Studio 基于内置 daoliu-quant v2 冻结模型结果生成（模板/DeepSeek），"
    "不承诺成交额、ROI 或点预测精度；DEI 为综合评估/排序指标，v1 为 provisional；"
    "改写示例中的产品、价格、赠品与时间需由商家确认后使用。"
)

# ---------------------------------------------------------------------------
# 内容源（product-ux-content 导出的 JSON：单一口径文案层，随产品包内置）
#   - 产品内位置: <product>/data/content/ 或 <product>/app/web/js/content/（默认随包路径）
#   - 开发/测试可用环境变量 LVFLOW_CONTENT_DIR 指向任意导出目录
#   - 任一文件缺失时自动回退本模块内置文案，不影响功能
# ---------------------------------------------------------------------------
_CONTENT_FILES = {
    "glossary": "glossary.json",
    "plain": "plain_language.json",
    "advice": "advice_library.json",
    "manifest": "content_manifest.json",
}
_CONTENT_CACHE: Dict[str, Any] = {}


def _product_root() -> Path:
    try:
        from . import tool_registry as TR  # type: ignore
        return TR.product_root()
    except Exception:
        return Path(__file__).resolve().parents[2]  # narrate.py: core -> app -> product


def _content_dir_candidates() -> List[Path]:
    cands: List[Path] = []
    env = os.environ.get("LVFLOW_CONTENT_DIR")
    if env:
        cands.append(Path(env))
    root = _product_root()
    cands.append(root / "data" / "content")                # 打包推荐位置
    cands.append(root / "app" / "web" / "js" / "content")  # 前端目录（随包 JSON）
    return cands


def _read_json_file(path: Path) -> Optional[Any]:
    try:
        st = path.stat()
    except OSError:
        return None
    key = "file:" + str(path)
    cached = _CONTENT_CACHE.get(key)
    if cached and cached[0] == st.st_mtime:
        return cached[1]
    data: Optional[Any] = None
    for enc in ("utf-8-sig", "utf-8"):
        try:
            data = json.loads(path.read_text(encoding=enc))
            break
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
    if data is not None:
        _CONTENT_CACHE[key] = (st.st_mtime, data)
    return data


def content_sources() -> Dict[str, Any]:
    """加载内容源 JSON（带 mtime 缓存）。返回 {dir, glossary, plain, advice, manifest}。"""
    if "sources" in _CONTENT_CACHE:
        return _CONTENT_CACHE["sources"]
    best: Optional[Dict[str, Any]] = None
    for cand in _content_dir_candidates():
        loaded: Dict[str, Any] = {"dir": str(cand)}
        for key, fname in _CONTENT_FILES.items():
            loaded[key] = _read_json_file(cand / fname) if cand else None
        if loaded.get("glossary") or loaded.get("plain"):
            best = loaded
            break
    if best is None:
        best = {"dir": None, "glossary": None, "plain": None, "advice": None, "manifest": None}
    _CONTENT_CACHE["sources"] = best
    return best


def content_dir() -> Optional[str]:
    return content_sources().get("dir")


def content_status() -> Dict[str, Any]:
    """内容源可用状态（测试/QA 用）。"""
    src = content_sources()
    glossary = src.get("glossary") or {}
    plain = src.get("plain") or {}
    advice = src.get("advice") or {}
    return {
        "available": bool(src.get("dir")),
        "dir": src.get("dir"),
        "glossary_terms": len(glossary.get("terms") or []),
        "summary_templates": len(plain.get("summary_templates") or []),
        "disclaimers": len(plain.get("disclaimers") or []),
        "advice_items": len(advice.get("items") or []),
    }


def get_tier_plain() -> Dict[str, Dict[str, Any]]:
    """分档通俗映射：优先 plain_language.json.tier_plain，回退内置 TIER_PLAIN。"""
    out: Dict[str, Dict[str, Any]] = {}
    for code, (label, meaning) in TIER_PLAIN.items():
        out[code] = {"label": label, "meaning": meaning}
    plain = (content_sources().get("plain") or {})
    tier_map = plain.get("tier_plain") if isinstance(plain.get("tier_plain"), dict) else {}
    for code, entry in tier_map.items():
        if not isinstance(entry, dict):
            continue
        code_u = str(code).upper()
        out.setdefault(code_u, {})
        for key in ("label", "model_label", "range", "one_liner", "meaning", "caution", "tone"):
            if entry.get(key):
                out[code_u][key] = entry[key]
        if entry.get("advice") and isinstance(entry["advice"], list):
            out[code_u]["advice"] = entry["advice"][:3]
        if entry.get("not_say") and isinstance(entry["not_say"], list):
            out[code_u]["not_say"] = entry["not_say"][:2]
    return out


def get_disclaimers(context: str = "narrate") -> List[Dict[str, Any]]:
    """按上下文字段取免责声明条目（保留原始 id/contexts/text），无内容源时返回空列表。"""
    plain = (content_sources().get("plain") or {})
    items = plain.get("disclaimers") if isinstance(plain.get("disclaimers"), list) else []
    picked = []
    for item in items:
        if not isinstance(item, dict):
            continue
        contexts = item.get("contexts") or []
        if context in contexts or "default" in contexts or context == "*":
            picked.append(item)
    return picked


def get_benchmark() -> Dict[str, Any]:
    plain = (content_sources().get("plain") or {})
    bm = plain.get("benchmark")
    return bm if isinstance(bm, dict) else {}


def get_dei_caliber() -> Dict[str, Any]:
    plain = (content_sources().get("plain") or {})
    cal = plain.get("dei_caliber")
    return cal if isinstance(cal, dict) else {}


def get_v1_info() -> Dict[str, Any]:
    plain = (content_sources().get("plain") or {})
    info = plain.get("v1")
    return info if isinstance(info, dict) else {}


def get_advice_items() -> List[Dict[str, Any]]:
    advice = (content_sources().get("advice") or {})
    items = advice.get("items")
    return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []


def get_advice_index() -> Dict[str, Dict[str, Any]]:
    """建议库 id → 条目 索引（glossary/advice JSON 静态，缓存一次）。"""
    if "advice_index" in _CONTENT_CACHE:
        return _CONTENT_CACHE["advice_index"]
    advice = (content_sources().get("advice") or {})
    idx = {str(x.get("id")): x for x in (advice.get("items") or []) if isinstance(x, dict)}
    _CONTENT_CACHE["advice_index"] = idx
    return idx


def get_narrate_rule_map() -> Dict[str, Any]:
    """content_manifest.narrate_rule_map：分析建议 → 建议库 id 的映射规则（缺失返回 {}）。"""
    manifest = (content_sources().get("manifest") or {})
    rule_map = manifest.get("narrate_rule_map")
    return rule_map if isinstance(rule_map, dict) else {}


_STAGE_ALIASES = {"GLOBAL": "ALL", "ALL": "ALL", "全片": "ALL", "VIS": "VIS", "画面": "VIS",
                  "S1": "S1", "S2": "S2", "S3": "S3", "S4": "S4"}


def _resolve_library_id(item: Dict[str, Any], rule_map: Dict[str, Any],
                        intent_id: str = "") -> Tuple[Optional[str], bool]:
    """按 content_manifest.narrate_rule_map 解析建议库 id；返回 (library_id, is_generic)。"""
    prefix_map = rule_map.get("by_rule_prefix") or {}
    rule_id = str(item.get("rule_id") or "")
    lib_id: Optional[str] = None
    # ① rule_id 前缀（最长匹配；如 dim:D-B / class:K1:K1）
    best_prefix = ""
    for prefix, target in prefix_map.items():
        if rule_id and rule_id.startswith(str(prefix)) and len(str(prefix)) > len(best_prefix):
            best_prefix = str(prefix)
            lib_id = str(target)
    # ② stage 默认
    if not lib_id:
        stage = _STAGE_ALIASES.get(str(item.get("stage") or "").upper(),
                                   _STAGE_ALIASES.get(str(item.get("stage") or ""), ""))
        stage_map = rule_map.get("by_stage_default") or {}
        lib_id = stage_map.get(stage) if stage else None
    # ③ 意图默认
    if not lib_id:
        intent_map = rule_map.get("intent_default") or {}
        intent = str(intent_id or "").upper()
        family = "B" if intent.startswith("B") else intent
        lib_id = intent_map.get(intent) or intent_map.get(family)
    # ④ 通用建议兜底
    generic = False
    if not lib_id:
        generic_list = [str(x) for x in (rule_map.get("fallback_generic") or []) if x]
        if generic_list:
            used = _CONTENT_CACHE.setdefault("generic_used", [])
            lib_id = generic_list[len(used) % len(generic_list)]
            used.append(lib_id)
            generic = True
    if lib_id:
        return str(lib_id), generic
    return None, False


def _enrich_advice_items(items: List[Dict[str, Any]], intent_id: str = "") -> List[Dict[str, Any]]:
    """用建议库补全分析建议缺失的 rewrite / expected_gain（不覆盖 analysis 自带的 issue/suggestion/时间窗）。

    依据 content_manifest.narrate_rule_map；被补全的条目标注 ``library_id``，通用兜底标 ``generic=True``。
    """
    rule_map = get_narrate_rule_map()
    index = get_advice_index()
    if not rule_map or not index:
        return items
    out: List[Dict[str, Any]] = []
    for it in items:
        enriched = dict(it)
        need_rewrite = not str(enriched.get("rewrite_example") or "").strip()
        need_gain = not str(enriched.get("expected_gain") or "").strip()
        if need_rewrite or need_gain:
            lib_id, generic = _resolve_library_id(enriched, rule_map, intent_id)
            entry = index.get(str(lib_id)) if lib_id else None
            if entry:
                rewrite = entry.get("rewrite") if isinstance(entry.get("rewrite"), dict) else {}
                if need_rewrite and rewrite.get("after"):
                    enriched["rewrite_example"] = str(rewrite.get("after"))
                    if not str(enriched.get("before") or "").strip() and rewrite.get("before"):
                        enriched["before"] = str(rewrite.get("before"))
                if need_gain:
                    gain = entry.get("expected_gain_text") or entry.get("expected_gain")
                    if gain:
                        enriched["expected_gain"] = str(gain)
                if entry.get("why_plain") and (need_rewrite or need_gain):
                    enriched["why_plain"] = str(entry.get("why_plain"))
                enriched["library_id"] = str(entry.get("id") or lib_id)
                if generic:
                    enriched["generic"] = True
        out.append(enriched)
    return out


def get_prohibited() -> List[str]:
    """内容源声明禁止的表述（不预测 GMV/ROI/成交、不用绝对化承诺等）。"""
    manifest = (content_sources().get("manifest") or {})
    for key in ("prohibited",):
        val = manifest.get(key)
        if isinstance(val, list):
            return [str(x) for x in val if x]
    usage = manifest.get("usage_for_ai") if isinstance(manifest.get("usage_for_ai"), dict) else {}
    val = usage.get("prohibited")
    if isinstance(val, list):
        return [str(x) for x in val if x]
    return []


def find_glossary_entry(metric_id: Any) -> Optional[Dict[str, Any]]:
    """按模型写法（model_ids）或 id/术语/别名反查 glossary.json 条目。"""
    raw = str(metric_id or "").strip()
    if not raw:
        return None
    glossary = (content_sources().get("glossary") or {})
    terms = glossary.get("terms") if isinstance(glossary.get("terms"), list) else []
    up = raw.upper().replace(" ", "")
    # 1) model_ids 精确匹配（I2 / D-A / DEI / S2 / P0 ...）
    for term in terms:
        if not isinstance(term, dict):
            continue
        mids = [str(m).upper().replace(" ", "") for m in (term.get("model_ids") or [])]
        if up in mids:
            return term
    # 2) id / term / aliases 匹配
    low = raw.lower()
    for term in terms:
        if not isinstance(term, dict):
            continue
        if str(term.get("id") or "").lower() == low:
            return term
        if str(term.get("term") or "") == raw:
            return term
        aliases = term.get("aliases") or []
        if any(str(a).lower() == low for a in aliases):
            return term
    # 3) 模糊：术语/别名包含
    for term in terms:
        if not isinstance(term, dict):
            continue
        hay = str(term.get("term") or "") + " " + " ".join(str(a) for a in (term.get("aliases") or []))
        if raw and raw in hay:
            return term
    return None


def _content_disclaimer(generated_by: str = "template") -> str:
    """组合内容源免责声明 + 内置兜底（保证「不承诺/供参考」始终存在）。"""
    items = {str(x.get("id")): str(x.get("text") or "") for x in get_disclaimers("narrate")}
    if generated_by == "deepseek":
        ai_note = items.get("ai_generated") or "本段由 DeepSeek 生成（AI 生成，供参考）。"
    else:
        ai_note = "本段由本地模板生成（未调用 DeepSeek），供参考。"
    parts = [ai_note]
    for key in ("base_measurement", "content_proxy"):
        text = items.get(key)
        if text:
            parts.append(text)
    tail = ("DEI 为综合评估/排序指标，不承诺成交额、ROI 或点预测精度；"
            "改写示例中的产品、价格、赠品与时间需由商家确认后使用。")
    if "不承诺" not in "".join(parts):
        parts.append(tail)
    out = " ".join(p for p in parts if p)
    return out[:1200]

_LLM_SYSTEM = (
    "你是 LIVEFLOW Quant Studio 的导流短视频诊断讲解助手，服务对象是抖音商家/运营（不是数据科学家）。\n"
    "任务：把已经算好的量化诊断结果讲成人话，要求：\n"
    "1) 只使用输入里出现的数字与结论，不得编造新数字、不得声称预测成交/GMV/ROI；\n"
    "2) 句式「现象 → 为什么 → 怎么办」，每条建议要具体到画面/台词/时间窗；\n"
    "3) 保留专业术语但在括号里用一句通俗解释；不夸大、不使用绝对化表述；\n"
    "4) 输出必须是**严格 JSON**（不要 markdown 代码块），字段：\n"
    '{"headline": str, "summary": str, '
    '"sections": [{"id": str, "title": str, "text": str}], '
    '"suggestion_texts": [{"advice_id": str, "text": str}], '
    '"rewrite_draft": {"before": str, "after": str}, "disclaimer": str}\n'
    "5) sections 至少 4 段：结论 / 为什么 / 优先改哪里 / 改完怎么验证；\n"
    "6) 免责声明必须包含「不承诺成交额、ROI 或点预测精度」并标注「AI 生成，供参考」；"
    "7) 禁止：预测 GMV/成交/ROI、使用「保证/100%/必爆/绝对」等绝对化承诺、把穿透率/曝光量当导流效果、v1 与 v2 分数直接比较。"
)


# ---------------------------------------------------------------------------
# 分析结果解包与字段抽取（对 backend /api/analyze 结构 + 工具返回结构都容错）
# ---------------------------------------------------------------------------
def _unwrap(analysis: Any) -> Dict[str, Any]:
    if not isinstance(analysis, dict):
        return {}
    data = analysis.get("data")
    if isinstance(data, dict) and analysis.get("ok") is not None:
        return data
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


def _fmt(v: Any, nd: int = 2) -> str:
    f = _num(v)
    if f is None:
        return "—"
    s = f"{f:.{nd}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def _normalize_advice_item(it: Dict[str, Any]) -> Dict[str, Any]:
    """统一建议条目（兼容 skill 原生 items 与 v1.1 前端 advices：before/after/priority_plain）。"""
    return {
        "id": it.get("id") or it.get("advice_id"),
        "rule_id": it.get("rule_id") or "",
        "dimension_id": it.get("dimension_id") or "",
        "priority": str(it.get("priority") or it.get("priority_plain") or "P?"),
        "stage": it.get("stage") or it.get("timeline_hint") or "",
        "category": it.get("category") or "",
        "issue": it.get("issue") or it.get("problem") or it.get("title") or "",
        "suggestion": it.get("suggestion") or it.get("how") or it.get("action") or "",
        "rewrite_example": it.get("rewrite_example") or it.get("after") or "",
        "before": it.get("before") or "",
        "expected_gain": it.get("expected_gain") or it.get("expected") or "",
        "timeline_hint": it.get("timeline_hint") or it.get("stage_label") or "",
    }


def _extract_facts(analysis: Any) -> Dict[str, Any]:
    """把分析结果收敛成生成叙述需要的稳定事实集合。"""
    d = _unwrap(analysis)
    v1 = d.get("v1") if isinstance(d.get("v1"), dict) else {}
    v2 = d.get("v2") if isinstance(d.get("v2"), dict) else {}
    cls = d.get("class") if isinstance(d.get("class"), dict) else {}
    arch = cls.get("archetype") if isinstance(cls.get("archetype"), dict) else {}
    intent = cls.get("intent") if isinstance(cls.get("intent"), dict) else {}
    advice = d.get("advice") if isinstance(d.get("advice"), dict) else {}

    # 分档：优先 v2 DEI 档，其次 v1 档
    tier_code = str(v2.get("tier") or v1.get("grade") or "").upper()
    tier_label = v2.get("tier_label") or v1.get("grade_label") or ""
    tier_plain_label, tier_meaning = TIER_PLAIN.get(tier_code, ("", ""))
    dei = _num(v2.get("dei"))
    if dei is None:
        dei = _num(_first(d, "dei", "dei_score", default=None))
    dims = d.get("dimensions") if isinstance(d.get("dimensions"), list) else []
    if not dims and isinstance(v2.get("dimensions"), list):
        dims = v2["dimensions"]
    indicators = d.get("indicators") if isinstance(d.get("indicators"), list) else []
    if not indicators and isinstance(v2.get("indicators"), list):
        indicators = v2["indicators"]

    dim_list: List[Dict[str, Any]] = []
    for dim in dims:
        if not isinstance(dim, dict):
            continue
        score = _num(dim.get("score"))
        if score is None:
            continue
        dim_list.append({"id": dim.get("id"), "name": dim.get("name") or dim.get("id"),
                         "score": score, "source": dim.get("source") or ""})
    ind_list: List[Dict[str, Any]] = []
    for ind in indicators:
        if not isinstance(ind, dict):
            continue
        ind_list.append({"id": ind.get("id"), "name": ind.get("name") or ind.get("id"),
                         "score": _num(ind.get("score")), "available": bool(ind.get("available", ind.get("score") is not None)),
                         "dimension": ind.get("dimension")})

    items: List[Dict[str, Any]] = []
    for it in (advice.get("items") or []):
        if not isinstance(it, dict):
            continue
        items.append(_normalize_advice_item(it))
    # v1.1 增补结构：advice.groups = {"P0":[...], "P1":[...], "P2":[...]}
    groups = advice.get("groups") if isinstance(advice.get("groups"), dict) else {}
    for priority in ("P0", "P1", "P2"):
        for it in (groups.get(priority) or []):
            if isinstance(it, dict):
                normalized = _normalize_advice_item(it)
                if normalized.get("priority") in (None, "", "P?"):
                    normalized["priority"] = priority
                items.append(normalized)
    # 去重（同 id 只保留第一条）
    seen_ids = set()
    deduped: List[Dict[str, Any]] = []
    for it in items:
        key = it.get("id")
        if key and key in seen_ids:
            continue
        if key:
            seen_ids.add(key)
        deduped.append(it)
    items = deduped
    priority_order = {"P0": 0, "P1": 1, "P2": 2}
    items.sort(key=lambda x: priority_order.get(x.get("priority"), 9))

    plain = d.get("plain") if isinstance(d.get("plain"), dict) else {}
    key_reasons: List[Dict[str, Any]] = []
    for reason in (d.get("key_reasons") or []):
        if isinstance(reason, dict):
            key_reasons.append({
                "title": reason.get("title") or reason.get("label") or "",
                "detail": reason.get("detail") or reason.get("text") or "",
                "dimension": reason.get("dimension") or reason.get("dim"),
            })
        elif isinstance(reason, str):
            key_reasons.append({"title": reason, "detail": ""})
    benchmark = d.get("benchmark") if isinstance(d.get("benchmark"), dict) else {}

    sens = v2.get("sensitivity") if isinstance(v2.get("sensitivity"), dict) else {}
    primary = d.get("primary") if isinstance(d.get("primary"), dict) else {}
    flags = []
    for f in (d.get("flags") or []):
        if isinstance(f, dict) and f.get("code"):
            flags.append(str(f["code"]))
        elif isinstance(f, str):
            flags.append(f)

    # v1.1：primary 可能是 v2/v1 的主口径（含 tier_plain），DEI 缺失时用它兜底
    if dei is None and _num(primary.get("score")) is not None:
        metric_name = str(primary.get("metric") or "")
        if any(k in metric_name for k in ("DEI", "dei", "导流效果")):
            dei = _num(primary.get("score"))
            if not tier_code:
                tier_code = str(primary.get("tier") or "").upper()
                tier_label = primary.get("tier_label") or ""
                tier_plain_label, tier_meaning = TIER_PLAIN.get(tier_code, ("", ""))
    if primary.get("tier_plain") and isinstance(primary.get("tier_plain"), str):
        tier_plain_label = primary["tier_plain"] or tier_plain_label

    return {
        "video_id": str(_first(d, "video_id", "fid", default="视频") or "视频"),
        "engine": d.get("engine") or v2.get("model_version") and "v2" or "v2",
        "v1_score": _num(v1.get("score")),
        "v1_grade": v1.get("grade"),
        "v1_grade_label": v1.get("grade_label"),
        "v1_grade_plain": v1.get("grade_plain") or "",
        "dei": dei,
        "tier": tier_code,
        "tier_label": tier_label,
        "tier_plain": {"code": tier_code, "label": tier_plain_label or tier_code, "meaning": tier_meaning},
        "coverage": _num(v2.get("coverage")),
        "sensitivity_min": _num(sens.get("min")),
        "sensitivity_max": _num(sens.get("max")),
        "thresholds": v2.get("thresholds") if isinstance(v2.get("thresholds"), dict) else {},
        "class_id": arch.get("id") or cls.get("class_id") or _first(d, "class_id"),
        "class_label": arch.get("label") or "",
        "secondary_class": arch.get("secondary") or "",
        "intent_id": intent.get("id") or cls.get("intent_id") or "",
        "intent_label": intent.get("label") or "",
        "class_confidence": _num(arch.get("confidence") or intent.get("confidence")),
        "primary_metric": primary.get("metric") or "",
        "dimensions": dim_list,
        "indicators": ind_list,
        "indicators_missing": [i["id"] for i in ind_list if not i["available"]],
        "advice": items,
        "advice_total": len(items),
        "advice_summary": advice.get("summary") if isinstance(advice.get("summary"), dict) else {},
        "disclaimers": [str(x) for x in (advice.get("disclaimers") or []) if x],
        "flags": flags,
        "fallback_to_v1": bool(d.get("fallback_to_v1") or v2.get("fallback_to_v1")),
        "fallback_reason": v2.get("fallback_reason") or "",
        "next_steps": [str(x) for x in (d.get("next_steps") or []) if isinstance(x, str)][:5],
        # v1.1 增补：backend/前端可能预置的通俗化内容与基准（有则优先使用，保证单一文案口径）
        "plain_headline": plain.get("headline") if isinstance(plain.get("headline"), str) else "",
        "plain_summary": plain.get("summary") if isinstance(plain.get("summary"), str) else "",
        "key_reasons": key_reasons,
        "benchmark": benchmark,
        "dei_measured": _num(d.get("dei_measured")),
        "dei_measured_tier": d.get("dei_measured_tier") or "",
    }


# ---------------------------------------------------------------------------
# 确定性模板（离线/降级）
# ---------------------------------------------------------------------------
def _weak_dims(facts: Dict[str, Any], n: int = 2) -> List[Dict[str, Any]]:
    dims = [d for d in facts["dimensions"] if d.get("score") is not None]
    return sorted(dims, key=lambda d: d["score"])[:n]


def _strong_dims(facts: Dict[str, Any], n: int = 1) -> List[Dict[str, Any]]:
    dims = [d for d in facts["dimensions"] if d.get("score") is not None]
    return sorted(dims, key=lambda d: -d["score"])[:n]


def _dim_text(d: Dict[str, Any]) -> str:
    return f"{d.get('name') or d.get('id')}（{d.get('id')}）{_fmt(d.get('score'))} 分"


def _p0_items(facts: Dict[str, Any], n: int = 3) -> List[Dict[str, Any]]:
    p0 = [x for x in facts["advice"] if x.get("priority") == "P0"]
    return (p0 or facts["advice"])[:n]


def _suggestion_text(it: Dict[str, Any]) -> str:
    parts = []
    prefix = f"【{it.get('priority') or 'P?'}"
    if it.get("category"):
        prefix += f"·{it['category']}"
    if it.get("timeline_hint"):
        prefix += f"·{it['timeline_hint']}"
    prefix += "】"
    if it.get("issue"):
        parts.append(f"问题：{it['issue']}")
    if it.get("suggestion"):
        parts.append(f"改法：{it['suggestion']}")
    if it.get("rewrite_example"):
        parts.append(f"台词示例：{it['rewrite_example']}")
    if it.get("expected_gain"):
        gain = str(it["expected_gain"])
        suffix = "" if any(k in gain for k in ("非因果", "方向性", "区间", "非因果承诺")) else "（区间估计，非因果承诺）"
        parts.append(f"预计影响：{gain}{suffix}")
    if it.get("why_plain"):
        why = str(it["why_plain"]).strip()
        parts.append(f"为什么有效：{why[:140]}")
    return prefix + "；".join(parts)


def _rewrite_draft(facts: Dict[str, Any]) -> Dict[str, str]:
    for it in _p0_items(facts, 5):
        after = it.get("rewrite_example")
        if after:
            before = it.get("before") or it.get("issue") or ""
            return {"before": before, "after": after}
    return {"before": "", "after": ""}


def build_template_narrative(analysis: Any) -> Dict[str, Any]:
    """无 Key / 降级时的确定性通俗叙述（纯模板，数字全部取自分析结果 + 内容源文案层）。"""
    facts = _extract_facts(analysis)
    tier_plain = dict(facts["tier_plain"])
    # 分档文案优先用内容源（product-ux-content 的 tier_plain）
    tier_map = get_tier_plain()
    tier_entry = tier_map.get(str(facts["tier"]).upper()) if facts["tier"] else None
    if tier_entry:
        tier_plain.update({
            "code": facts["tier"],
            "label": tier_entry.get("label") or tier_plain["label"],
            "meaning": tier_entry.get("meaning") or tier_plain["meaning"],
            "one_liner": tier_entry.get("one_liner") or "",
            "range": tier_entry.get("range") or "",
            "caution": tier_entry.get("caution") or "",
            "advice": tier_entry.get("advice") or [],
        })
        facts["tier_plain"] = tier_plain
    # 建议库补全（仅补缺失 rewrite/expected_gain，不覆盖分析原文；依据 content_manifest.narrate_rule_map）
    try:
        facts["advice"] = _enrich_advice_items(facts["advice"], facts.get("intent_id") or "")
    except Exception:  # pragma: no cover - 内容源异常不影响主流程
        pass
    vid = facts["video_id"]
    has_dei = facts["dei"] is not None
    tier_code = facts["tier"]
    is_fallback_v1 = facts["fallback_to_v1"] or (not has_dei and facts["v1_score"] is not None)

    # ---- 一句话结论 ----
    weak = _weak_dims(facts, 2)
    strong = _strong_dims(facts, 1)
    score_txt = f"DEI {_fmt(facts['dei'])}（{tier_plain['label'] or tier_code}）" if has_dei \
        else f"v1 内容导流力 {_fmt(facts['v1_score'])} 分（{facts['v1_grade'] or '—'}）"
    conclusion_bits = [f"{vid} 号视频的{('导流效果指数' if has_dei else '内容导流力')}是 {score_txt}"]
    if tier_plain["label"]:
        conclusion_bits.append(f"属于【{tier_plain['label']}】：{tier_plain['meaning']}")
    if strong:
        conclusion_bits.append(f"最强的是 {_dim_text(strong[0])}")
    if weak:
        conclusion_bits.append("最拖后腿的是 " + "、".join(_dim_text(d) for d in weak))
    headline = "；".join(conclusion_bits) + "。"

    # ---- 总结 ----
    class_txt = ""
    if facts["class_id"]:
        class_txt = f"内容形态判定为 {facts['class_id']} {facts['class_label']}"
        if facts["intent_id"]:
            class_txt += f" × {facts['intent_id']} {facts['intent_label']}"
        if facts["class_confidence"] is not None:
            class_txt += f"（置信度 {_fmt(facts['class_confidence'])}，低置信度时仅供参考）"
        class_txt += "。"
    summary = headline
    if is_fallback_v1:
        summary += " 注意：这次没有足够的实测指标，DEI 已回退 v1 内容评分口径，只能看内容结构，不代表真实导流结果。"
    else:
        cov = facts["coverage"]
        if cov is not None:
            summary += f" 指标覆盖度 {_fmt(cov)}" + ("，覆盖充足。" if cov >= 0.75 else "，覆盖不足，DEI 仅作诊断参考。")
    if class_txt:
        summary += " " + class_txt
    if tier_plain.get("one_liner"):
        summary += " " + str(tier_plain["one_liner"])
    # v1.1：backend/前端预置的通俗文案优先（保证与 UX 内容层同一文案口径）
    if facts["plain_headline"]:
        headline = facts["plain_headline"].strip()[:400]
    if facts["plain_summary"]:
        summary = facts["plain_summary"].strip()[:1500]
    if facts["dei_measured"] is not None:
        summary += (f" 另：实测口径 DEI 为 {_fmt(facts['dei_measured'])}"
                    f"（{facts['dei_measured_tier'] or '—'} 档），与内容评估 DEI 不可直接比较。")

    sections: List[Dict[str, str]] = []
    sections.append({"id": "conclusion", "title": "先说结论", "text": headline + (" " + class_txt if class_txt else "")})
    sections.append({"id": "summary", "title": "用大白话讲", "text": summary})

    # ---- 为什么 ----
    why_lines = []
    if facts["key_reasons"]:
        for r in facts["key_reasons"][:3]:
            title = r.get("title") or ""
            detail = r.get("detail") or ""
            if title or detail:
                why_lines.append(f"- {title}" + (f"：{detail}" if detail and detail != title else ""))
    for d in facts["dimensions"]:
        src_txt = {"measured": "实测指标", "blend": "实测+内容代理", "proxy": "内容代理（未拿到实测指标）"}.get(d.get("source"), "")
        why_lines.append(f"- {d.get('name')}（{d.get('id')}）：{_fmt(d.get('score'))} 分" + (f"（{src_txt}）" if src_txt else ""))
    if weak:
        weakest = weak[0]
        why_lines.append(
            f"- 短板主要在「{weakest.get('name')}」：这一项拉低了综合分，对应要优先补的往往是"
            f"{'证明/演示' if weakest.get('id') in ('D-B', 'D-C') else '钩子与画面' if weakest.get('id') == 'D-D' else '份额与承接'}。")
    if facts["indicators_missing"]:
        why_lines.append(f"- 缺失/未提供的实测指标：{', '.join(facts['indicators_missing'])}（缺失维度会用内容代理估算，解释时需注意）。")
    if facts["sensitivity_min"] is not None and facts["sensitivity_max"] is not None:
        why_lines.append(
            f"- 权重 ±20% 扰动下综合分区间为 {_fmt(facts['sensitivity_min'])}~{_fmt(facts['sensitivity_max'])}，"
            f"排序结论稳定（不因权重微调翻转）。")
    sections.append({"id": "why", "title": "为什么会是这个结果", "text": "\n".join(why_lines) if why_lines else "分析结果缺少维度明细。"})

    # ---- 优先改哪里 ----
    p0 = _p0_items(facts, 3)
    if p0:
        lines = []
        for i, it in enumerate(p0, 1):
            seg = f"第 {i} 件事"
            if it.get("timeline_hint"):
                seg += f"（{it['timeline_hint']}）"
            lines.append(f"{seg}：{it.get('issue') or ''}")
            if it.get("suggestion"):
                lines.append(f"  为什么：{it.get('suggestion')}")
            if it.get("rewrite_example"):
                lines.append(f"  照着改：{it.get('rewrite_example')}")
            if it.get("expected_gain"):
                gain = str(it["expected_gain"])
                suffix = "" if any(k in gain for k in ("非因果", "方向性", "区间")) else "（区间估计，不是因果承诺）"
                lines.append(f"  预计影响：{gain}{suffix}")
            lines.append("")
        sections.append({"id": "what_to_change", "title": "优先改哪里（按优先级）", "text": "\n".join(lines).strip()})
    else:
        sections.append({"id": "what_to_change", "title": "优先改哪里（按优先级）",
                         "text": "本次分析没有生成改进建议，可补充文案/画面特征后重新分析。"})

    # ---- 改写草稿 ----
    draft = _rewrite_draft(facts)
    draft_text = ""
    if draft["after"]:
        draft_text = ("原片问题：" + (draft["before"] or "（见上方问题）") + "\n\n照着念：\n" + draft["after"])
    if not draft_text:
        draft_text = "当前没有可用的改写示例；建议先补齐 P0 建议对应的段落，再让我生成台词草稿。"
    sections.append({"id": "rewrite", "title": "台词改写草稿", "text": draft_text})

    # ---- 和同类比 ----
    th = facts["thresholds"] or {}
    bench_lines = []
    content_bm = get_benchmark()
    if content_bm and facts["dei"] is not None:
        n = content_bm.get("n")
        median = _num(content_bm.get("median"))
        mean = _num(content_bm.get("mean"))
        q25 = _num(content_bm.get("q25"))
        q75 = _num(content_bm.get("q75"))
        dei_val = facts["dei"]
        if q75 is not None and dei_val > q75:
            position = "处于参考分布前 25%"
        elif median is not None and dei_val > median:
            position = "中上（高于中位数）"
        elif q25 is not None and dei_val > q25:
            position = "中下（低于中位数）"
        else:
            position = "处于参考分布后 25%"
        line = f"- 同类参考分布（valid n={n}）：中位数 {_fmt(median)}、均值 {_fmt(mean)}"
        if q25 is not None and q75 is not None:
            line += f"、25–75 分位 {_fmt(q25)}–{_fmt(q75)}"
        line += f"；本视频 {_fmt(dei_val)} → {position}。"
        bench_lines.append(line)
    bm = facts["benchmark"] or {}
    cohort = bm.get("cohort") if isinstance(bm.get("cohort"), dict) else {}
    if cohort.get("n"):
        bench_lines.append(f"- 同类基准（{cohort.get('label') or '同类样本'}，n={cohort.get('n')}）：")
        v1_median = (bm.get("v1_score") or {}).get("median") if isinstance(bm.get("v1_score"), dict) else None
        dei_median = (bm.get("dei_measured") or {}).get("median") if isinstance(bm.get("dei_measured"), dict) else None
        if v1_median is not None:
            bench_lines.append(f"  - v1 内容导流力中位数 {_fmt(v1_median)}")
        if dei_median is not None:
            bench_lines.append(f"  - 实测 DEI 中位数 {_fmt(dei_median)}")
    if facts["dei"] is not None and th:
        bench_lines.append(
            f"- 冻结分档阈值：S≥{_fmt(th.get('S'))} / A≥{_fmt(th.get('A'))} / B≥{_fmt(th.get('B'))} / C≥{_fmt(th.get('C'))}；"
            f"本视频 {_fmt(facts['dei'])} → {facts['tier'] or '—'} 档。")
        nxt = None
        for code in ("S", "A", "B", "C"):
            t = _num(th.get(code))
            if t is not None and facts["dei"] < t:
                nxt = (code, t)
                break
        if nxt:
            bench_lines.append(f"- 距离下一档 {nxt[0]} 还差 {_fmt(nxt[1] - facts['dei'])} 分，优先把 P0 落实后再复算。")
        else:
            bench_lines.append("- 已在本套阈值的最上一档；重点转向稳定复现与批量复制。")
    if facts["v1_score"] is not None:
        bench_lines.append(f"- v1 内容导流力 {_fmt(facts['v1_score'])} 分（{facts['v1_grade'] or '—'} 档）：v1 看内容结构，v2 DEI 看多因子效果，两者不可直接比较。")
    sections.append({"id": "benchmark", "title": "和同类比处在什么位置", "text": "\n".join(bench_lines) if bench_lines else "缺少分档阈值信息。"})

    # ---- 怎么验证 ----
    verify_lines = [
        "- 改完先小流量 AB：同一账号/同一时段，新老版本各跑 3-5 天，只看**短视频引流占比（平台“视频XX%”胶囊）**的变化；",
        "- 不要把曝光量、播放量、RPM 当导流效果，它们是过程量，不是目标 Y；",
        "- 建议至少观察 7 天、≥3 条同类型视频再判断，单条波动不构成结论。",
    ]
    sections.append({"id": "how_to_verify", "title": "改完怎么验证有没有用", "text": "\n".join(verify_lines)})

    # ---- 口径与边界 ----
    boundary = list(facts["disclaimers"][:4])
    if facts["next_steps"]:
        boundary.extend(facts["next_steps"][:2])
    boundary.append("以上为模型诊断与规则建议，改写示例中的产品/价格/赠品/时间需商家确认。")
    sections.append({"id": "guardrails", "title": "口径与边界", "text": "\n".join(f"- {x}" for x in boundary)})

    suggestion_texts = []
    for i, it in enumerate(facts["advice"][:10], 1):
        text = _suggestion_text(it)
        entry = {"advice_id": it.get("id") or f"item-{i}", "text": text}
        if it.get("library_id"):
            entry["library_id"] = it["library_id"]
        if it.get("generic"):
            entry["generic"] = True
            entry["text"] = "（通用建议）" + text
        suggestion_texts.append(entry)

    return {
        "headline": headline,
        "summary": summary,
        "sections": sections,
        "suggestion_texts": suggestion_texts,
        "rewrite_draft": draft,
        "disclaimer": _content_disclaimer("template"),
        "generated_by": "template",
        "tier_plain": tier_plain,
    }


# ---------------------------------------------------------------------------
# 在线模式：DeepSeek 生成（失败回退模板）
# ---------------------------------------------------------------------------
def _compact_context(facts: Dict[str, Any]) -> Dict[str, Any]:
    """给 LLM 的精简上下文（去标识、去大段报告，只留叙述需要的结构化事实）。"""
    return {
        "video_id": facts["video_id"],
        "scores": {
            "dei": facts["dei"], "tier": facts["tier"], "tier_label": facts["tier_label"],
            "tier_plain": facts["tier_plain"], "coverage": facts["coverage"],
            "sensitivity": {"min": facts["sensitivity_min"], "max": facts["sensitivity_max"]},
            "v1_score": facts["v1_score"], "v1_grade": facts["v1_grade"],
            "thresholds": facts["thresholds"],
        },
        "class": {"id": facts["class_id"], "label": facts["class_label"],
                  "intent": facts["intent_id"], "intent_label": facts["intent_label"],
                  "confidence": facts["class_confidence"]},
        "dimensions": [{"id": d["id"], "name": d["name"], "score": d["score"], "source": d["source"]}
                       for d in facts["dimensions"]],
        "indicators_missing": facts["indicators_missing"],
        "advice": [{"id": a["id"], "priority": a["priority"], "stage": a["stage"],
                    "category": a["category"], "issue": a["issue"], "suggestion": a["suggestion"],
                    "rewrite_example": a["rewrite_example"], "expected_gain": a["expected_gain"]}
                   for a in facts["advice"][:8]],
        "flags": facts["flags"][:8],
        "fallback_to_v1": facts["fallback_to_v1"],
        "fallback_reason": facts["fallback_reason"],
        "disclaimers": facts["disclaimers"][:4],
        "key_reasons": facts["key_reasons"][:3],
        "benchmark": facts["benchmark"],
        "dei_measured": facts["dei_measured"],
        "dei_measured_tier": facts["dei_measured_tier"],
        "plain_hint": {"headline": facts["plain_headline"], "summary": facts["plain_summary"]},
        "content": {
            "tier_plain": (get_tier_plain().get(str(facts["tier"]).upper()) if facts["tier"] else {}) or {},
            "benchmark": get_benchmark(),
            "dei_caliber": get_dei_caliber(),
            "disclaimers": [str(x.get("text") or "") for x in get_disclaimers("narrate")][:4],
            "prohibited": get_prohibited(),
        },
    }


def _parse_json_reply(text: str) -> Optional[Dict[str, Any]]:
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


def _merge_llm_payload(payload: Dict[str, Any], template: Dict[str, Any]) -> Dict[str, Any]:
    """把 LLM 输出合并进模板骨架（缺字段用模板兜底，避免前端渲染空块）。"""
    out = dict(template)
    llm_disclaimer = False
    if isinstance(payload.get("headline"), str) and payload["headline"].strip():
        out["headline"] = payload["headline"].strip()[:400]
    if isinstance(payload.get("summary"), str) and payload["summary"].strip():
        out["summary"] = payload["summary"].strip()[:1500]
    sections = payload.get("sections")
    if isinstance(sections, list) and sections:
        clean = []
        for i, sec in enumerate(sections):
            if not isinstance(sec, dict):
                continue
            text = sec.get("text")
            if not isinstance(text, str) or not text.strip():
                continue
            clean.append({"id": str(sec.get("id") or f"sec-{i}")[:40],
                          "title": str(sec.get("title") or f"第 {i + 1} 段")[:60],
                          "text": text.strip()[:4000]})
        if len(clean) >= 3:
            out["sections"] = clean
    sug = payload.get("suggestion_texts")
    if isinstance(sug, list) and sug:
        clean_sug = []
        for i, item in enumerate(sug):
            if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
                clean_sug.append({"advice_id": str(item.get("advice_id") or f"item-{i + 1}"),
                                  "text": item["text"].strip()[:800]})
            elif isinstance(item, str) and item.strip():
                clean_sug.append({"advice_id": f"item-{i + 1}", "text": item.strip()[:800]})
        if clean_sug:
            out["suggestion_texts"] = clean_sug
    draft = payload.get("rewrite_draft")
    if isinstance(draft, dict):
        before = draft.get("before") if isinstance(draft.get("before"), str) else ""
        after = draft.get("after") if isinstance(draft.get("after"), str) else ""
        if after.strip():
            out["rewrite_draft"] = {"before": before.strip()[:1000], "after": after.strip()[:2000]}
    elif isinstance(draft, str) and draft.strip():
        out["rewrite_draft"] = {"before": out["rewrite_draft"].get("before", ""), "after": draft.strip()[:2000]}
    disc = payload.get("disclaimer")
    if isinstance(disc, str) and disc.strip() and any(k in disc for k in ("不承诺", "不是成交", "ROI", "供参考")):
        out["disclaimer"] = disc.strip()[:800]
        llm_disclaimer = True
    if not llm_disclaimer:
        out["disclaimer"] = _content_disclaimer("deepseek")
    out["generated_by"] = "deepseek"
    return out


def _online_narrative(analysis: Any, api_key: str, model: Optional[str], base_url: Optional[str],
                      timeout: Optional[float], retries: Optional[int],
                      language: str, style: str) -> Dict[str, Any]:
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
    except ImportError as exc:  # pragma: no cover - 防御
        return {"ok": False, "code": "DEEPSEEK_MODULE_MISSING",
                "message": f"deepseek 模块不可用：{exc}", "next_steps": ["检查 core/deepseek.py"]}

    facts = _extract_facts(analysis)
    template = build_template_narrative(analysis)
    context = _compact_context(facts)
    user_prompt = (
        f"语言：{language or 'zh'}；风格：{style or 'seller'}（面向商家，通俗）。\n"
        "下面是已经算好的结构化诊断结果（不可改动数字、不可新增未出现的数字）：\n"
        + json.dumps(context, ensure_ascii=False)
        + "\n\n请按要求输出严格 JSON（generated_by 字段不需要输出）。"
    )
    messages = [
        {"role": "system", "content": _LLM_SYSTEM},
        {"role": "user", "content": user_prompt},
    ]
    kwargs: Dict[str, Any] = {"tools": []}  # narrate 不需要工具
    if model:
        kwargs["model"] = model
    if base_url:
        kwargs["base_url"] = base_url
    if timeout:
        kwargs["timeout"] = timeout
    if retries is not None:
        kwargs["retries"] = retries
    result = DS.chat(messages, api_key=api_key, **kwargs)
    if not isinstance(result, dict) or not result.get("ok"):
        return {"ok": False,
                "code": str((result or {}).get("code") or "DEEPSEEK_ERROR"),
                "message": str((result or {}).get("message") or "DeepSeek 调用失败"),
                "next_steps": list((result or {}).get("next_steps") or [])}
    payload = _parse_json_reply(result.get("reply") or "")
    if payload is None:
        return {"ok": False, "code": "NARRATIVE_PARSE_FAILED",
                "message": "DeepSeek 返回内容不是合法 JSON，已回退模板叙述。",
                "next_steps": ["重试一次", "或直接用模板叙述（离线模式）"]}
    merged = _merge_llm_payload(payload, template)
    return {"ok": True, "mode": "deepseek", "data": merged,
            "model": result.get("model"), "usage": result.get("usage") or {},
            "elapsed_ms": result.get("elapsed_ms")}


def narrate(analysis: Any,
            language: str = "zh",
            style: str = "seller",
            api_key: Optional[str] = None,
            model: Optional[str] = None,
            base_url: Optional[str] = None,
            timeout: Optional[float] = None,
            retries: Optional[int] = None) -> Dict[str, Any]:
    """生成通俗化诊断叙述。**永不抛异常**；无 Key / 失败时返回模板叙述（ok=true, mode=offline）。

    参数
    ----
    analysis : ``/api/analyze`` 返回的 ``data`` 对象（也接受完整 ``{ok,data}`` 或工具返回结构）。
    language/style : 目前支持 zh / seller；其它值按默认处理。
    api_key/model/base_url/timeout/retries : 透传 ``deepseek.chat``（Key 仅内存）。
    """
    try:
        template = build_template_narrative(analysis)
    except Exception as exc:  # pragma: no cover - 防御：模板生成不应失败
        template = {
            "headline": "分析结果暂时无法生成通俗叙述。",
            "summary": f"结果结构异常：{exc}",
            "sections": [{"id": "error", "title": "提示", "text": "请重新分析一次，或到「视频分析」页查看结构化结果。"}],
            "suggestion_texts": [], "rewrite_draft": {"before": "", "after": ""},
            "disclaimer": DISCLAIMER, "generated_by": "template",
            "tier_plain": {"code": "", "label": "", "meaning": ""},
        }

    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
        configured = DS.is_configured(api_key, base_url)
    except Exception:  # pragma: no cover - 防御
        configured = bool(api_key)

    if not configured:
        return {"ok": True, "mode": "offline", "data": template,
                "fallback_reason": "NO_API_KEY", "generated_by": "template"}

    online = _online_narrative(analysis, api_key=api_key, model=model, base_url=base_url,
                               timeout=timeout, retries=retries,
                               language=language, style=style)
    if online.get("ok"):
        return online
    # 在线失败 → 模板兜底（接口永不 500）
    return {"ok": True, "mode": "offline", "data": template,
            "generated_by": "template",
            "degraded_from": "deepseek",
            "fallback_reason": online.get("code"),
            "error": {"code": online.get("code"), "message": online.get("message"),
                      "next_steps": online.get("next_steps") or []}}

# ---------------------------------------------------------------------------
# Round4：脚本叙述增强别名（委托 core/script_ai.py；backend 可统一从 narrate 调用）
# ---------------------------------------------------------------------------
def narrate_script(script: Any, *, language: str = "zh", style: str = "seller",
                   api_key: Optional[str] = None, model: Optional[str] = None,
                   base_url: Optional[str] = None) -> Dict[str, Any]:
    """脚本台词润色 + 进房引导变体 + 合规自检（永不抛异常；无 Key 模板兜底）。"""
    try:
        try:
            from . import script_ai as SA  # type: ignore
        except ImportError:
            from core import script_ai as SA  # type: ignore
        return SA.narrate_script(script, language=language, style=style,
                                 api_key=api_key, model=model, base_url=base_url)
    except Exception as exc:  # pragma: no cover - 防御
        return {"ok": False, "mode": "offline", "code": "SCRIPT_AI_UNAVAILABLE",
                "message": f"script_ai 模块不可用：{exc}",
                "next_steps": ["使用后端/前端模板兜底", "检查 core/script_ai.py 是否随产品打包"]}
