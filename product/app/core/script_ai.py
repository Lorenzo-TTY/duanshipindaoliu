# -*- coding: utf-8 -*-
"""script_ai.py — 可照拍脚本的 AI 叙述增强（Round4 / v2 客户版）。

输入 product-script 引擎产出的 ``script`` JSON，输出**只改台词、不改事实**的增强包：

* `polished[]`：逐段口播台词润色（去口头禅/断句/节奏），**start/end/画面/字幕结构原样保留**；
  润色后逐段校验「数字集合（价格/赠品/时长/元/ml/件/折/买赠）」与原台词一致，不一致该段回退原文；
* `cta_variants[]`：进房引导话术变体（直播中 / 预告 / 未定），活动未确认时不出现任何数字；
* `compliance_checks[]`：合规自检（绝对化/夸大/活动数字未确认/禁用词），含 pass/warn/fail；
* 无 Key → 确定性模板（`mode="offline", generated_by="template"`）；
  有 Key → DeepSeek 润色（严格 JSON + 逐段数字校验，非法段落回退模板，失败整体回退模板并标 `degraded_from`）；
* **永不抛异常**，接口约定见 `AI_CONTRACT.md` v2。

字段对齐（product-script 引擎，2026-11-06 确认）
------------------------------------------------
timeline[] = {id, name, start, end, start_label, purpose, visual{shot_size,camera,action,steps,props,subtitle},
              voiceover, subtitle, shooting_tips, transition, overlay, voiceover_chars, budget_chars}
live_cta = {status, branch_label, primary_line, branches:{live|scheduled|undetermined:{label,lines,when,note}},
            compliance_notes, numbers_used, activity_confirm_required}
compliance = {status_activity, activity_confirmed, passed, banned_hits, exaggeration_hits,
              activity_number_hits, never_include_hits, must_include_missing, blockers, warnings}
meta = {content_form:{id,label}, intent:{id,label}, goal, goal_id, duration_s, live_status, activity_status}
variants[] = {id,label,available,description,diff,timeline,live_cta,compliance,predicted}
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

__all__ = [
    "narrate_script",
    "compliance_check",
    "polish_voiceover",
    "BANNED_TERMS",
    "EXAGGERATION_TERMS",
    "NUMBER_SIGNATURE_RE",
    "load_content_rules",
    "suggest_lines",
]

# ---------------------------------------------------------------------------
# Round4 内容源（product-ux-content）：compliance_rules.json / script_copy.json
#   仅读产品内部路径（data/content 或 app/web/js/content），缺失自动回退内置词表。
# ---------------------------------------------------------------------------
_CONTENT_FILES = {
    "compliance": "compliance_rules.json",
    "script_copy": "script_copy.json",
}
_CONTENT_CACHE: Dict[str, Any] = {}


def _product_root() -> Path:
    try:
        from . import tool_registry as TR  # type: ignore
        return TR.product_root()
    except Exception:
        return Path(__file__).resolve().parents[2]


def _content_candidates() -> List[Path]:
    cands: List[Path] = []
    env = os.environ.get("LVFLOW_CONTENT_DIR")
    if env:
        cands.append(Path(env))
    root = _product_root()
    cands.append(root / "data" / "content")
    cands.append(root / "app" / "web" / "js" / "content")
    return cands


def _load_content_json(name: str) -> Optional[Any]:
    if "dir" in _CONTENT_CACHE:
        base = _CONTENT_CACHE["dir"]
        if base is None:
            return None
        path = Path(base) / _CONTENT_FILES[name]
        try:
            return _CONTENT_CACHE["files"].get(str(path)) or json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
    base = None
    for cand in _content_candidates():
        if cand and (cand / _CONTENT_FILES["compliance"]).is_file():
            base = cand
            break
    _CONTENT_CACHE["dir"] = str(base) if base else None
    _CONTENT_CACHE["files"] = {}
    return _load_content_json(name)


def load_content_rules() -> List[Dict[str, Any]]:
    """读取 compliance_rules.json 的规则列表（缺失返回 []）。"""
    if "rules" in _CONTENT_CACHE:
        return _CONTENT_CACHE["rules"]
    data = _load_content_json("compliance")
    rules = data.get("rules") if isinstance(data, dict) else None
    clean: List[Dict[str, Any]] = []
    for rule in (rules or []):
        if not isinstance(rule, dict):
            continue
        terms = _extract_rule_terms(rule)
        if not terms:
            continue
        clean.append({
            "id": str(rule.get("id") or ""),
            "category": str(rule.get("category") or ""),
            "severity": str(rule.get("severity") or "caution"),
            "terms": terms,
            "reason": str(rule.get("reason") or ""),
            "alternatives": [str(x) for x in (rule.get("alternatives") or [])][:3],
            "requires_confirm": rule.get("requiresConfirm"),
        })
    _CONTENT_CACHE["rules"] = clean
    return clean


def _extract_rule_terms(rule: Dict[str, Any]) -> List[str]:
    raw = rule.get("term")
    if not isinstance(raw, str) or not raw.strip():
        return []
    text = raw.strip().replace("…", "").replace("...", "")
    parts = [p.strip() for p in re.split(r"[/、,，;；]", text) if p.strip()]
    out: List[str] = []
    for part in parts:
        if not part:
            continue
        # 过长/含说明性文字的跳过，只保留可精确匹配的词
        if len(part) > 12 or "（" in part or "(" in part:
            continue
        out.append(part)
    return out[:8]


def _content_rule_check(rows: List[Tuple[str, str]], activity_confirmed: bool,
                        mode: str = "customer") -> Optional[Dict[str, Any]]:
    rules = load_content_rules()
    if not rules:
        return None
    hits: List[Dict[str, Any]] = []
    for rule in rules:
        category = str(rule.get("category") or "")
        # internal 类只在客户模式拦截；服务商/内部模式不参与（避免内部界面误报）
        if category == "internal" and mode == "provider":
            continue
        severity = str(rule.get("severity") or "caution")
        if category == "caution":
            severity = "caution"  # 慎用类只 warn，不 fail
        # requiresConfirm=activity：活动未确认时按 block，确认后降级为 caution
        if rule.get("requires_confirm") and not activity_confirmed:
            severity = "block"
        elif rule.get("requires_confirm") and activity_confirmed:
            severity = "caution"
        if category == "internal":
            severity = "block"  # 客户版出现内部词 → 直接拦截
        for sid, text in rows:
            if not text:
                continue
            for term in rule["terms"]:
                if term and term in text:
                    hits.append({"rule_id": rule["id"], "term": term, "segment_id": sid,
                                 "category": category, "severity": severity,
                                 "reason": rule["reason"], "alternatives": rule["alternatives"]})
                    break
    if not hits:
        return None
    blocks = [h for h in hits if h["severity"] == "block"]
    level = "fail" if blocks else "warn"
    shown = (blocks or hits)[:5]
    detail_parts = []
    for hit in shown:
        text = f"{hit['term']}（{hit['category']}）"
        if hit.get("reason"):
            text += "：" + hit["reason"]
        if hit.get("alternatives"):
            text += "；可改成：" + "、".join(hit["alternatives"])
        detail_parts.append(text)
    suggestions = []
    for hit in shown:
        if hit.get("alternatives"):
            suggestions.extend(hit["alternatives"])
    return {
        "id": "content_compliance_rules",
        "level": level,
        "title": "内容合规词表",
        "detail": "命中 " + str(len(hits)) + " 处：" + "；".join(detail_parts),
        "matched": sorted({h["term"] for h in hits}),
        "segment_ids": sorted({h["segment_id"] for h in hits}),
        "suggestion": ("建议替换为：" + "、".join(list(dict.fromkeys(suggestions))[:6])) if suggestions
        else "按合规词表替换绝对化/夸大/医疗/价格误导表述。",
        "rule_ids": sorted({h["rule_id"] for h in hits}),
    }


def _safe_fallback_text(key: str, stage: str = "S4") -> str:
    data = _load_content_json("script_copy")
    if not isinstance(data, dict):
        return ""
    fallback = (data.get("safeFallbacks") or {}).get(key) if isinstance(data.get("safeFallbacks"), dict) else None
    if not isinstance(fallback, dict):
        return ""
    entry = fallback.get(stage)
    if isinstance(entry, dict):
        return str(entry.get("text") or "")
    return ""


# 绝对化 / 违规宣称（命中即 warn/fail）
BANNED_TERMS = (
    "绝对", "100%", "百分百", "永久", "保证", "根治", "治疗", "药妆", "医疗级",
    "彻底解决", "最有效", "最强", "第一", "全网第一", "唯一", "无副作用", "零风险",
    "无效退款", "永不脱妆", "永久美白", "立刻变白",
)
EXAGGERATION_TERMS = (
    "闭眼入", "无限回购", "人手必备", "错过后悔", "秒杀", "炸裂", "封神", "天花板",
    "顶级", "极致", "绝对不", "绝对会", "必爆",
)

# 数字/数量签名（含买赠中文数字短语），用于「润色不得改数字」校验
NUMBER_SIGNATURE_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|％|元|块|ml|g|克|小时|h|天|分钟|min|秒|s|瓶|支|片|件|盒|套|折|岁)?"
    r"|[买拍发送赠][一二三四五六七八九十百两\d]+(?:瓶|支|件|盒|片|套)?"
)

_FILLERS = ("嗯", "啊", "呃", "然后呢，", "然后呢", "就是说，", "就是说", "其实吧，", "其实吧",
            "怎么说呢", "那个，", "这个这个", "的话呢", "咳")
_CTA_TEMPLATES = {
    "live": "现在就进直播间，正在讲这款，进来直接看效果和价格。",
    "scheduled": "我们马上开播，先点关注 + 预约，开播第一时间提醒你。",
    "undetermined": "近期会开播，先点关注，开播我会提醒你。",
}
_DISCLAIMER = (
    "台词润色与进房引导由 LIVEFLOW 助手生成（AI/模板），供参考；"
    "活动价格、赠品与时间以直播间实际为准，不承诺效果、成交或 ROI。"
)


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _unwrap_script(script: Any) -> Dict[str, Any]:
    """容错解包：支持脚本对象本身 / {data:script} / {script:{...}} / {data:{script}}。"""
    if not isinstance(script, dict):
        return {}
    for key in ("script", "data", "result"):
        inner = script.get(key)
        if isinstance(inner, dict):
            if isinstance(inner.get("script"), dict):
                return inner["script"]
            if "timeline" in inner or "meta" in inner:
                return inner
    if "timeline" in script or "meta" in script or "live_cta" in script:
        return script
    return script


def _as_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        for key in ("voiceover", "text", "line", "content", "value"):
            if isinstance(value.get(key), str) and value[key].strip():
                return value[key].strip()
        return ""
    return str(value).strip()


def _number_signature(text: str) -> List[str]:
    if not text:
        return []
    out = []
    for match in NUMBER_SIGNATURE_RE.findall(text):
        token = re.sub(r"\s+", "", str(match))
        if token:
            out.append(token)
    return out


def _same_numbers(original: str, candidate: str) -> bool:
    """数字集合（含买赠短语）必须一致——多一个少一个都不行。"""
    a = sorted(_number_signature(original))
    b = sorted(_number_signature(candidate))
    return a == b


def _contains_any(text: str, terms: Tuple[str, ...]) -> List[str]:
    return [t for t in terms if t and t in (text or "")]


def _clean_punctuation(text: str) -> str:
    s = re.sub(r"[ \t\u3000]+", "", text or "")
    s = re.sub(r"[，,]{2,}", "，", s)
    s = re.sub(r"[。.]{2,}", "。", s)
    s = re.sub(r"[！!]{2,}", "！", s)
    s = re.sub(r"[？?]{2,}", "？", s)
    s = s.strip(" ，,、")
    if not s:
        return s
    if not re.search(r"[。！？!?.…~～]$", s):
        s += "。"
    return s


def polish_voiceover(text: str) -> str:
    """模板润色：只去口头禅/多余标点/断句，不新增事实与数字。"""
    original = _text(text)
    if not original:
        return ""
    s = original
    for filler in _FILLERS:
        s = s.replace(filler, "")
    # 「就是」在口语里多为填充，但保留「就是这款」类用法：仅去掉句首/逗号后的「就是」
    s = re.sub(r"(^|[，,。；;])就是", r"\1", s)
    s = _clean_punctuation(s)
    if not s or not _same_numbers(original, s):
        return original  # 润色失败/改到数字 → 回退原文
    return s


# ---------------------------------------------------------------------------
# 模板增强
# ---------------------------------------------------------------------------
def _activity_confirmed(script: Dict[str, Any]) -> bool:
    comp = script.get("compliance") if isinstance(script.get("compliance"), dict) else {}
    meta = script.get("meta") if isinstance(script.get("meta"), dict) else {}
    if comp.get("activity_confirmed") is True:
        return True
    if comp.get("activity_confirmed") is False:
        return False
    status = str(comp.get("status_activity") or meta.get("activity_status") or "").lower()
    if status in ("confirmed", "已确认", "确定"):
        return True
    if status in ("undetermined", "none", "未定", "未确认", "暂未确定", ""):
        return False
    return False


def _segment_id(seg: Dict[str, Any], idx: int) -> str:
    return str(seg.get("id") or seg.get("segment_id") or f"seg-{idx + 1}")


def _polish_segments(script: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for idx, seg in enumerate(_as_list(script.get("timeline"))):
        if not isinstance(seg, dict):
            continue
        original = _text(seg.get("voiceover"))
        polished = polish_voiceover(original) if original else ""
        out.append({
            "segment_id": _segment_id(seg, idx),
            "name": str(seg.get("name") or ""),
            "start": seg.get("start"),
            "end": seg.get("end"),
            "original": original,
            "polished": polished or original,
            "changed": bool(original and polished and polished != original),
        })
    return out


def _cta_variants(script: Dict[str, Any], activity_confirmed: bool) -> List[Dict[str, Any]]:
    cta = script.get("live_cta") if isinstance(script.get("live_cta"), dict) else {}
    branches = cta.get("branches") if isinstance(cta.get("branches"), dict) else {}
    status = str(cta.get("status") or "").lower()
    variants: List[Dict[str, Any]] = []
    for key, label in (("live", "直播中"), ("scheduled", "预告"), ("undetermined", "未定")):
        text = ""
        branch = branches.get(key) if isinstance(branches, dict) else None
        if isinstance(branch, dict):
            lines = [str(x).strip() for x in _as_list(branch.get("lines")) if str(x).strip()]
            text = " ".join(lines)
        if not text and status == key:
            text = _text(cta.get("primary_line"))
        if not text:
            text = _CTA_TEMPLATES[key]
        # 活动未确认 → 不允许出现数字/价格/赠品数字
        if not activity_confirmed and _number_signature(text):
            text = _CTA_TEMPLATES[key]
        text = _clean_punctuation(text)
        variants.append({
            "id": key,
            "label": label,
            "text": text,
            "active": status == key,
            "activity_numbers_allowed": bool(activity_confirmed),
        })
    if not activity_confirmed:
        safe_text = _safe_fallback_text("activity_unconfirmed", "S4")
        if safe_text:
            variants.append({
                "id": "activity_unconfirmed",
                "label": "活动未确认·安全版",
                "text": _clean_punctuation(safe_text),
                "active": False,
                "activity_numbers_allowed": False,
                "source": "content_script_copy",
            })
    return variants


def _iter_voiceovers(script: Dict[str, Any]) -> List[Tuple[str, str]]:
    """收集 (segment_id, voiceover) 供合规扫描（含 variants 子版）。"""
    rows: List[Tuple[str, str]] = []
    for idx, seg in enumerate(_as_list(script.get("timeline"))):
        if isinstance(seg, dict):
            rows.append((_segment_id(seg, idx), _text(seg.get("voiceover"))))
    for var in _as_list(script.get("variants")):
        if isinstance(var, dict):
            for idx, seg in enumerate(_as_list(var.get("timeline"))):
                if isinstance(seg, dict):
                    rows.append((f"{var.get('id') or 'variant'}:{_segment_id(seg, idx)}",
                                 _text(seg.get("voiceover"))))
    return rows


def compliance_check(target: Any, mode: str = "customer") -> List[Dict[str, Any]]:
    """合规自检（纯函数）：输入文本或 script，返回检查明细列表。

    ``mode='customer'``（默认）包含内部词拦截；``provider`` 跳过 ``category=internal`` 规则。
    ``caution`` 类只 ``warn``；``requiresConfirm=activity`` 在活动未确认时升级为 ``block``。
    """
    mode = "provider" if str(mode or "").strip().lower() in ("provider", "服务商", "internal") else "customer"
    if isinstance(target, str):
        script: Dict[str, Any] = {"timeline": [{"id": "text", "voiceover": target}]}
    elif isinstance(target, dict):
        script = _unwrap_script(target)
    else:
        return []
    rows = _iter_voiceovers(script)
    all_text = " ".join(text for _sid, text in rows if text)
    activity_confirmed = _activity_confirmed(script)
    checks: List[Dict[str, Any]] = []

    banned_hits: List[str] = []
    banned_segments: List[str] = []
    for sid, text in rows:
        hits = _contains_any(text, BANNED_TERMS)
        if hits:
            banned_hits.extend(hits)
            banned_segments.append(sid)
    checks.append({
        "id": "banned_absolute_claims",
        "level": "fail" if banned_hits else "pass",
        "title": "绝对化/违规宣称",
        "detail": f"命中 {len(banned_hits)} 处：{', '.join(sorted(set(banned_hits))[:6])}" if banned_hits
        else "未发现绝对化或违规宣称。",
        "matched": sorted(set(banned_hits)),
        "segment_ids": banned_segments,
        "suggestion": "改成可验证的表述（如「我们测试下来 8 小时妆面保持度不错」），不要用「绝对/100%/保证/永久」。",
    })

    exaggeration_hits: List[str] = []
    for _sid, text in rows:
        exaggeration_hits.extend(_contains_any(text, EXAGGERATION_TERMS))
    checks.append({
        "id": "exaggeration",
        "level": "warn" if exaggeration_hits else "pass",
        "title": "夸大/绝对口吻",
        "detail": f"命中：{', '.join(sorted(set(exaggeration_hits))[:6])}" if exaggeration_hits else "口吻克制。",
        "matched": sorted(set(exaggeration_hits)),
        "segment_ids": [],
        "suggestion": "商家口吻可以热情，但不要用「必爆/封神/闭眼入」这类承诺性词。",
    })

    number_hits: List[str] = []
    number_segments: List[str] = []
    if not activity_confirmed:
        for sid, text in rows:
            nums = _number_signature(text)
            if nums:
                number_hits.extend(nums)
                number_segments.append(sid)
    checks.append({
        "id": "activity_numbers",
        "level": "fail" if (number_hits and not activity_confirmed) else "pass",
        "title": "活动数字确认状态",
        "detail": ("活动尚未确认，但台词出现数字：" + ", ".join(sorted(set(number_hits))[:8]) +
                   "（命中即拦截：改为不含数字版本）") if (number_hits and not activity_confirmed)
        else ("活动已确认，台词中的数字按已确认信息保留。" if activity_confirmed else "未出现活动数字。"),
        "matched": sorted(set(number_hits)),
        "segment_ids": number_segments,
        "suggestion": "活动未确认前，建议只写「直播间有专属福利」，不要写具体价格/赠品数量。",
    })

    comp = script.get("compliance") if isinstance(script.get("compliance"), dict) else {}
    engine_blockers = [str(x) for x in _as_list(comp.get("blockers")) if x]
    engine_warnings = [str(x) for x in _as_list(comp.get("warnings")) if x]
    checks.append({
        "id": "engine_compliance",
        "level": "fail" if engine_blockers else ("warn" if engine_warnings else "pass"),
        "title": "脚本引擎合规结果",
        "detail": (f"引擎 blockers {len(engine_blockers)} 条 / warnings {len(engine_warnings)} 条")
        if (engine_blockers or engine_warnings) else "引擎合规检查通过。",
        "matched": engine_blockers[:5],
        "segment_ids": [],
        "suggestion": "按引擎提示逐条修改后再发布。",
    })

    disclaimers = [str(x) for x in _as_list(comp.get("disclaimers")) if x]
    checks.append({
        "id": "disclaimer_present",
        "level": "pass" if disclaimers else "warn",
        "title": "免责声明",
        "detail": ("已包含免责声明。" if disclaimers else "未检测到免责声明，建议在发布文案/详情中说明「效果因人而异」。"),
        "matched": [],
        "segment_ids": [],
        "suggestion": "补充「效果因人而异，活动以直播间为准」。",
    })
    if not activity_confirmed and comp.get("activity_confirm_required"):
        checks.append({
            "id": "activity_confirm_required",
            "level": "warn",
            "title": "活动信息待确认",
            "detail": "引擎标记活动信息需确认；本版脚本不应写具体价格/赠品。",
            "matched": [],
            "segment_ids": [],
            "suggestion": "确认活动信息后重新生成，或保持无数字版本。",
        })
    # 内容源合规词表（compliance_rules.json，product-ux-content；缺失则跳过）
    try:
        content_check = _content_rule_check(rows, activity_confirmed, mode)
    except Exception:  # pragma: no cover - 内容源异常不影响主流程
        content_check = None
    if content_check:
        checks.append(content_check)
    _ = all_text  # 预留：整篇级检查
    return checks


def _timeline_integrity(script: Dict[str, Any]) -> Dict[str, Any]:
    segs = [s for s in _as_list(script.get("timeline")) if isinstance(s, dict)]
    ok = True
    prev_end = None
    for seg in segs:
        start = seg.get("start")
        end = seg.get("end")
        if not isinstance(start, (int, float)) or not isinstance(end, (int, float)) or end <= start:
            ok = False
        if prev_end is not None and isinstance(start, (int, float)) and start < prev_end - 1e-6:
            ok = False
        if isinstance(end, (int, float)):
            prev_end = end
    return {"checked": len(segs), "ok": ok}


def _template_result(script: Dict[str, Any], mode: str = "customer") -> Dict[str, Any]:
    activity_confirmed = _activity_confirmed(script)
    polished = _polish_segments(script)
    cta = _cta_variants(script, activity_confirmed)
    checks = compliance_check(script, mode=mode)
    integrity = _timeline_integrity(script)
    if not integrity["ok"]:
        checks.append({
            "id": "timeline_integrity",
            "level": "fail",
            "title": "时间轴完整性",
            "detail": f"检测到 {integrity['checked']} 段中存在起点/终点异常或重叠。",
            "matched": [], "segment_ids": [],
            "suggestion": "回到脚本工作台检查分秒设置或重新生成。",
        })
    data = {
        "polished": polished,
        "timeline_unchanged": True,
        "segments_checked": len(polished),
        "cta_variants": cta,
        "compliance_checks": checks,
        "compliance_passed": not any(c["level"] == "fail" for c in checks),
        "activity_numbers_confirmed": activity_confirmed,
        "notes": [
            "只润色口播台词，未改动时间轴、画面、字幕与活动数字。",
            "台词中的数字与原文逐段核对一致；活动未确认时不写具体价格/赠品。",
        ],
        "disclaimer": _DISCLAIMER,
        "mode_scope": mode,
    }
    try:
        data["suggested_lines"] = suggest_lines(script, limit=2, mode=mode)
    except Exception:  # pragma: no cover - 内容源异常不影响主流程
        data["suggested_lines"] = []
    return {"ok": True, "mode": "offline", "generated_by": "template", "data": data}


# ---------------------------------------------------------------------------
# DeepSeek 增强（严格校验，失败回退模板）
# ---------------------------------------------------------------------------
_LLM_SYSTEM = (
    "你是短视频口播台词润色助手。只做语言润色：去口头禅、断句、让台词更顺口。\n"
    "硬性规则（违反即视为无效）：\n"
    "1) 不得改变时间轴（start/end）、画面、字幕重点与拍摄安排；\n"
    "2) 不得新增或修改任何事实：价格、赠品、数量、时间、销量、效果承诺一律保持原样，"
    "原文没有的数字绝对不能新增；\n"
    "3) 活动信息未确认时，台词里不能出现价格/赠品数字；\n"
    "4) 不得使用绝对化/夸大承诺（绝对、100%、保证、永久、最、第一、必爆等）；\n"
    "5) 台词长度与原文接近（±30%），用商家能读出来的口语。\n"
    '只输出严格 JSON：{"polished":[{"id":段id,"voiceover":"润色后台词"}],'
    '"cta_variants":[{"id":"live|scheduled|undetermined","text":"进房引导话术"}]}'
)


def _online_result(script: Dict[str, Any], api_key: Optional[str], model: Optional[str],
                   base_url: Optional[str]) -> Tuple[Optional[Dict[str, Any]], str]:
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
    except ImportError as exc:  # pragma: no cover - 防御
        return None, f"deepseek 模块不可用：{exc}"
    activity_confirmed = _activity_confirmed(script)
    segments = []
    for idx, seg in enumerate(_as_list(script.get("timeline"))):
        if not isinstance(seg, dict):
            continue
        segments.append({
            "id": _segment_id(seg, idx),
            "name": seg.get("name"),
            "start": seg.get("start"),
            "end": seg.get("end"),
            "voiceover": _text(seg.get("voiceover")),
            "subtitle": seg.get("subtitle"),
        })
    payload = {
        "activity_confirmed": activity_confirmed,
        "segments": segments,
    }
    user = ("script_polish_v1\n仅润色 voiceover，其余字段不动；活动是否已确认="
            + ("是" if activity_confirmed else "否")
            + "。输入：\n" + json.dumps(payload, ensure_ascii=False))
    kwargs: Dict[str, Any] = {"tools": [], "temperature": 0.3, "max_tokens": 1200}
    if model:
        kwargs["model"] = model
    if base_url:
        kwargs["base_url"] = base_url
    result = DS.chat([{"role": "system", "content": _LLM_SYSTEM},
                      {"role": "user", "content": user}], api_key=api_key, **kwargs)
    if not isinstance(result, dict) or not result.get("ok"):
        return None, str((result or {}).get("code") or "LLM_ERROR")
    reply = result.get("reply") or ""
    obj = _parse_json(reply)
    if not isinstance(obj, dict):
        return None, "LLM_JSON_INVALID"

    mode = "customer"
    template = _template_result(script, mode=mode)
    base_polished = {row["segment_id"]: row for row in template["data"]["polished"]}
    accepted = 0
    for item in _as_list(obj.get("polished")):
        if not isinstance(item, dict):
            continue
        sid = str(item.get("id") or "")
        text = _text(item.get("voiceover"))
        row = base_polished.get(sid)
        if not row or not text:
            continue
        original = row["original"]
        if not _same_numbers(original, text):
            continue  # 数字被改 → 丢弃该段
        if _contains_any(text, BANNED_TERMS):
            continue
        if original and len(text) > max(20, int(len(original) * 1.6) + 20):
            continue
        row["polished"] = _clean_punctuation(text)
        row["changed"] = row["polished"] != original
        accepted += 1
    if accepted == 0:
        return None, "LLM_NO_VALID_SEGMENT"
    # CTA 变体：仅在无数字违规/无绝对词时接受
    cta_by_id = {v["id"]: v for v in template["data"]["cta_variants"]}
    for item in _as_list(obj.get("cta_variants")):
        if not isinstance(item, dict):
            continue
        vid = str(item.get("id") or "")
        text = _text(item.get("text"))
        if vid not in cta_by_id or not text:
            continue
        if not activity_confirmed and _number_signature(text):
            continue
        if _contains_any(text, BANNED_TERMS) or _contains_any(text, EXAGGERATION_TERMS):
            continue
        cta_by_id[vid]["text"] = _clean_punctuation(text)
        cta_by_id[vid]["source"] = "deepseek"
    data = dict(template["data"])
    data["polished"] = [base_polished[k] for k in base_polished]
    data["cta_variants"] = [cta_by_id[k] for k in cta_by_id]
    data["generated_by"] = "deepseek"
    data["notes"] = list(data.get("notes") or []) + [f"DeepSeek 润色 {accepted} 段；已逐段校验数字未变。"]
    return {"ok": True, "mode": "deepseek", "generated_by": "deepseek",
            "data": data, "model": result.get("model"), "usage": result.get("usage") or {},
            "elapsed_ms": result.get("elapsed_ms")}, ""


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


# ---------------------------------------------------------------------------
# 建议句式（script_copy.lines ↔ 脚本 segment 映射；product-ux-content Round4）
# ---------------------------------------------------------------------------
_STAGE_ROLE_KEYWORDS = [
    (("钩", "hook"), ("S1", "hook")),
    (("产品", "利益", "product"), ("S2", "product")),
    (("证明", "演示", "效果", "proof", "demo"), ("S2", "proof")),
    (("机制", "权益", "优惠", "mechanism"), ("S3", "mechanism")),
    (("进房", "引导", "cta"), ("S4", "cta")),
]
_DEFAULT_STAGE_SEQUENCE = [("S1", "hook"), ("S2", "product"), ("S2", "proof"),
                           ("S3", "mechanism"), ("S4", "cta")]


def _segment_stage_role(seg: Dict[str, Any], idx: int) -> Tuple[str, str]:
    explicit_stage = str(seg.get("stage") or "").strip()
    explicit_role = str(seg.get("role") or "").strip()
    if explicit_stage:
        return explicit_stage, (explicit_role or "hook")
    name = str(seg.get("name") or seg.get("id") or "")
    low = name.lower()
    for keywords, pair in _STAGE_ROLE_KEYWORDS:
        for kw in keywords:
            if kw in name or kw in low:
                return pair
    if idx < len(_DEFAULT_STAGE_SEQUENCE):
        return _DEFAULT_STAGE_SEQUENCE[idx]
    return "S4", "cta"


def _line_matches(line: Dict[str, Any], stage: str, role: str, filters: Dict[str, str],
                  activity_confirmed: bool) -> bool:
    if str(line.get("stage") or "") != stage or str(line.get("role") or "") != role:
        return False
    for field, value in (("archetypes", filters.get("archetype")),
                         ("intents", filters.get("intent")),
                         ("goals", filters.get("goal")),
                         ("categories", filters.get("category"))):
        if not value:
            continue
        arr = [str(x) for x in (line.get(field) or [])]
        if "*" not in arr and value not in arr:
            return False
    tags = [str(x) for x in (line.get("complianceTags") or [])]
    if not activity_confirmed and "needs_confirm" in tags:
        return False
    return True


def suggest_lines(script: Any, brief: Optional[Dict[str, Any]] = None,
                  limit: int = 2, mode: str = "customer") -> List[Dict[str, Any]]:
    """按分段推荐 1-2 条可参考句式（只做「换一句」建议，不整段替换引擎输出）。

    * 依据 script_copy.lines 的 stage/role/archetypes/intents/goals/categories/complianceTags 过滤；
    * 活动未确认时跳过带 needs_confirm 的句子；customer 模式不返回内部 guard 提示。
    """
    script_obj = _unwrap_script(script)
    data = _load_content_json("script_copy")
    lines = data.get("lines") if isinstance(data, dict) else None
    if not isinstance(lines, list):
        return []
    mode = "provider" if str(mode or "").strip().lower() in ("provider", "服务商", "internal") else "customer"
    meta = script_obj.get("meta") if isinstance(script_obj.get("meta"), dict) else {}
    form = meta.get("content_form") if isinstance(meta.get("content_form"), dict) else {}
    intent = meta.get("intent") if isinstance(meta.get("intent"), dict) else {}
    archetype = str(form.get("id") or "")
    intent_id = str(intent.get("id") or "")
    goal = str(meta.get("goal_id") or meta.get("goal") or "")
    category = str((brief or {}).get("category_id") or meta.get("category_id") or "")
    activity_confirmed = _activity_confirmed(script_obj)
    filters = {"archetype": archetype, "intent": intent_id, "goal": goal, "category": category}
    timeline = script_obj.get("timeline") if isinstance(script_obj.get("timeline"), list) else []
    shot_map = data.get("shotTypeMap") if isinstance(data.get("shotTypeMap"), dict) else {}
    duration_hints = data.get("durationHints") if isinstance(data.get("durationHints"), dict) else {}
    out: List[Dict[str, Any]] = []
    try:
        limit = max(1, min(3, int(limit)))
    except (TypeError, ValueError):
        limit = 2
    for idx, seg in enumerate(timeline):
        if not isinstance(seg, dict):
            continue
        stage, role = _segment_stage_role(seg, idx)
        # 段名缺失时：用内容源 durationHints 的起止秒回填 stage/role（30/60 两套）
        if not seg.get("name") and not seg.get("stage"):
            start, end = seg.get("start"), seg.get("end")
            for key in ("30", "60"):
                for hint in (duration_hints.get(key) or []):
                    if not isinstance(hint, dict):
                        continue
                    if start == hint.get("start") and end == hint.get("end"):
                        stage = str(hint.get("stage") or stage)
                        role = str(hint.get("role") or role)
                        break
        matched = [line for line in lines if isinstance(line, dict)
                   and _line_matches(line, stage, role, filters, activity_confirmed)]
        matched.sort(key=lambda x: str(x.get("id") or ""))
        picked: List[Dict[str, Any]] = []
        for line in matched[:limit]:
            item = {
                "id": line.get("id"),
                "text": line.get("text"),
                "subtitle": line.get("subtitle"),
                "proof_hint": line.get("proofHint"),
            }
            proof_ids = line.get("proofHintId") if isinstance(line.get("proofHintId"), list) else []
            if proof_ids and shot_map:
                shot_type = shot_map.get(str(proof_ids[0]))
                if shot_type:
                    item["shot_type"] = shot_type
            if mode == "provider" and line.get("guard"):
                item["guard"] = line.get("guard")
            else:
                item.pop("proof_hint", None) if not line.get("proofHint") else None
            picked.append(item)
        if picked:
            out.append({"segment_id": _segment_id(seg, idx), "stage": stage, "role": role, "lines": picked})
    return out


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def narrate_script(script: Any, *, language: str = "zh", style: str = "seller",
                   api_key: Optional[str] = None, model: Optional[str] = None,
                   base_url: Optional[str] = None, mode: str = "customer") -> Dict[str, Any]:
    """脚本叙述增强：台词润色 + 进房引导变体 + 合规自检。**永不抛异常**。

    * 只读 script，不改写引擎产物；返回增强包（polished/cta_variants/compliance_checks）。
    * 无 Key / 调用失败 → 模板兜底（`mode="offline", generated_by="template"`，失败时附 `degraded_from`）。
    * 关键约束：时间轴/画面/字幕/事实不变；润色后数字集合必须一致；活动未确认不写数字。
    """
    try:
        script_obj = _unwrap_script(script)
        template = _template_result(script_obj, mode=mode)
    except Exception as exc:  # pragma: no cover - 防御
        return {
            "ok": True, "mode": "offline", "generated_by": "template",
            "data": {"polished": [], "timeline_unchanged": True, "segments_checked": 0,
                     "cta_variants": [], "compliance_checks": [],
                     "compliance_passed": False, "activity_numbers_confirmed": False,
                     "notes": [f"脚本结构解析失败：{exc}"], "disclaimer": _DISCLAIMER},
            "fallback_reason": "PARSE_ERROR",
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
        return template
    online, reason = _online_result(script_obj, api_key, model, base_url)
    if online:
        return online
    result = dict(template)
    result["degraded_from"] = "deepseek"
    result["fallback_reason"] = reason
    return result
