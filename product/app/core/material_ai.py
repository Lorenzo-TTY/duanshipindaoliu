# -*- coding: utf-8 -*-
"""material_ai.py — Round7：素材索引结构化 / 逐段针对性建议 / 术语解释（客户版）。

对应规格 `product_v3_1_material_index_round7.md` §1.1 / §3 / §4：

* :func:`structure_material` —— 对 ``material_index.v1`` 的每个 segment 生成自然语言
  ``summary`` / ``role``（hook/product/proof/mechanism/cta）/ ``tags``；有 Key 用 LLM，失败/无 Key
  用规则回退（只基于本片文本/画面，不伪造内容）。
* :func:`build_segment_advice` —— **≥5 条逐段建议**：每条都带 `time_range`、本片台词原文引用/画面事实、
  `issue`、`before→after`、`visual_fix`（关键帧/时间段）、`expected`；有 Key 时用 LLM（严格禁止套路句/
  内部文档引用），失败/无 Key 用规则（规则同样必须引用本片实际内容）。
* :func:`get_glossary_terms` —— 客户可见术语（内容导流力/钩子力/证明力/机制力/CTA/低置信/分档…）
  定义 + 怎么看 + 本片值解释，供前端 hover 卡。
* :func:`build_index_context` —— 索引摘要（供 `/api/chat` context 注入）。
* :func:`clean_customer_text` —— 客户输出清洗：``v1 规则模型 / skill / decompose / brief /
  optimization_playbook / transcript.segments / [mm:ss]`` → 客户语言。

所有函数**永不抛异常**；客户模式输出自动脱敏，不出现内部模型/skill/权重/内部文件名。
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

__all__ = [
    "structure_material",
    "build_segment_advice",
    "get_glossary_terms",
    "build_index_context",
    "clean_customer_text",
    "ROLE_LABELS",
    "ALLOWED_ROLES",
    "MIN_ADVICE",
]

MIN_ADVICE = 5
ROLE_LABELS = {
    "hook": "钩子（开头留人）",
    "product": "产品与利益",
    "proof": "证明与演示",
    "mechanism": "机制与权益",
    "cta": "进房引导",
}
ALLOWED_ROLES = tuple(ROLE_LABELS.keys())

# 客户输出禁用词（内部技术词 → 客户语言）
_FORBIDDEN_REPLACEMENTS: List[Tuple[str, str]] = [
    ("v1 规则模型", "内置内容评估模型"),
    ("v1规则模型", "内置内容评估模型"),
    ("v1_content_score", "内容导流力"),
    ("v1 内容导流力", "内容导流力"),
    ("v1", "内置模型"),
    ("daoliu-quant v2 skill", "内置内容评估能力"),
    ("daoliu-quant", "内置内容评估能力"),
    ("daoliu quant", "内置内容评估能力"),
    ("skill", "内置能力"),
    ("decompose", "拆解"),
    ("decomposition", "拆解结果"),
    ("optimization_playbook.md", "内部建议库"),
    ("optimization_playbook", "内部建议库"),
    ("optimization playbook", "内部建议库"),
    ("transcript.segments", "逐句文案"),
    ("transcript", "口播文案"),
    ("segments", "分段"),
    ("[mm:ss]", "该时间段"),
    ("references/", ""),
    ("references", "参考资料"),
    ("model_spec", "评估口径"),
    ("案例库", "参考数据"),
    ("权重", "评估占比"),
    ("阈值", "分档线"),
    ("批次", "分组"),
]
_MMSS_RE = re.compile(r"\[\s*(?:mm:ss|\d{1,2}:\d{2}(?:\s*[-–]\s*\d{1,2}:\d{2})?)\s*\]")
_INTERNAL_TERMS = ("daoliu", "skill", "decompose", "optimization_playbook", "transcript.segments",
                   "model_spec", "案例库", "权重", "阈值", "批次", "references", "[mm:ss]")
_TEMPLATE_PHRASES = ("利益机制型", "效果证明型", "教程演示型", "剧情情绪型", "真人种草型",
                     "按类别", "补证明", "结论前置", "补充内容证明", "该类视频", "套路")
# ---------------------------------------------------------------------------
# R7 内容源（product-ux-content 导出）：术语卡 / 建议禁词
# 优先取产品包内文件；开发期可用 LVFLOW_CONTENT_DIR 覆盖。缺失时静默回退内置文案。
# ---------------------------------------------------------------------------
_CONTENT_CACHE: Dict[str, Any] = {}
_LEGACY_ALIASES = {
    "content_power": ["content_score"], "hook_power": ["hook"], "proof_power": ["proof"],
    "mechanism_power": ["mechanism"], "cta_power": ["cta"], "tier": ["分档"],
    "low_confidence": ["confidence_low"], "transcript": ["口播识别"], "video_index": ["素材索引"],
}


def _content_candidates() -> List[str]:
    out: List[str] = []
    env_dir = os.environ.get("LVFLOW_CONTENT_DIR")
    if env_dir:
        out.append(env_dir)
    here = os.path.dirname(os.path.abspath(__file__))
    app_dir = os.path.dirname(here)
    product_dir = os.path.dirname(app_dir)
    out.append(os.path.join(app_dir, "web", "js", "content"))
    out.append(os.path.join(product_dir, "data", "content"))
    return out


def load_content_rules() -> Dict[str, Any]:
    """读取 glossary_v3_1.json（术语卡/指标/建议规范）；失败返回空 dict。"""
    if _CONTENT_CACHE.get("loaded"):
        return _CONTENT_CACHE.get("data") or {}
    data: Dict[str, Any] = {}
    try:
        import glob
        for directory in _content_candidates():
            path = os.path.join(directory, "glossary_v3_1.json")
            if not os.path.isfile(path):
                alt = glob.glob(os.path.join(directory, "glossary*.json"))
                path = alt[0] if alt else path
            if not os.path.isfile(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    parsed = json.load(fh)
                if isinstance(parsed, dict) and (parsed.get("cards") or parsed.get("advice")):
                    data = parsed
                    _CONTENT_CACHE["path"] = path
                    break
            except (OSError, ValueError):
                continue
    except Exception:  # pragma: no cover - 防御
        data = {}
    _CONTENT_CACHE["loaded"] = True
    _CONTENT_CACHE["data"] = data
    return data


def get_banned_phrases() -> List[str]:
    phrases = list(_TEMPLATE_PHRASES)
    advice = (load_content_rules().get("advice") or {})
    for item in (advice.get("banned_phrases") or []):
        if isinstance(item, str) and item.strip() and item not in phrases:
            phrases.append(item.strip())
    return phrases


def get_banned_internal_refs() -> List[str]:
    refs = list(_INTERNAL_TERMS)
    advice = (load_content_rules().get("advice") or {})
    for item in (advice.get("banned_internal_refs") or []):
        if isinstance(item, str) and item.strip() and item not in refs:
            refs.append(item.strip())
    return refs


def _content_terms() -> Dict[str, List[Dict[str, Any]]]:
    data = load_content_rules()
    return {
        "cards": list(data.get("cards") or []),
        "indicators": list(data.get("indicators") or []),
        "dimensions": list(data.get("dimensions") or []),
        "effect_dimensions": list(data.get("effect_dimensions") or []),
        "factors": list(data.get("factors") or []),
    }


def _content_internal_terms() -> List[str]:
    return [str(x) for x in (load_content_rules().get("internal_terms") or []) if str(x).strip()]


_TRANSCRIPT_SOURCE_LABEL = {"sidecar": "字幕/文案文件", "asr": "语音识别", "unavailable": "暂无口播文本",
                            "none": "暂无口播文本", "": "暂无口播文本"}
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|％|元|块|分|小时|h|天|分钟|秒|s|瓶|支|片|件|盒|套|折)?")


# ---------------------------------------------------------------------------
# 客户文案清洗
# ---------------------------------------------------------------------------
def clean_customer_text(text: Any, mode: str = "customer") -> str:
    """客户输出清洗：去掉内部模型/skill/权重/内部文档/技术时间格式等。"""
    s = "" if text is None else str(text)
    if str(mode or "").lower() in ("provider", "服务商", "internal"):
        return s
    # 先复用 deepseek 的统一脱敏（daoliu/案例库/K1-I9 等）
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
        s = DS.sanitize_reply(s, "customer")
    except Exception:  # pragma: no cover - 防御
        pass
    s = _MMSS_RE.sub("该时间段", s)
    for old, new in _FORBIDDEN_REPLACEMENTS:
        if old and old in s:
            s = s.replace(old, new)
    try:
        mapped = {old for old, _new in _FORBIDDEN_REPLACEMENTS}
        for term in _content_internal_terms():
            if not term or term in mapped or len(term) < 2:
                continue
            if term in s:
                s = s.replace(term, "内部参数")
    except Exception:  # pragma: no cover - 防御
        pass
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


_ELLIPSIS_ADVICE_RE = re.compile(r"(…+|\.{3,})")


def _complete_advice_text(text: Any, fallback: str = "") -> str:
    value = _ELLIPSIS_ADVICE_RE.sub("", str(text or "")).strip()
    if not value or len(value) < 6:
        value = _ELLIPSIS_ADVICE_RE.sub("", str(fallback or "")).strip()
    if not value:
        return ""
    if value[-1] not in "。！？!?":
        value = value.rstrip("，,；;：:、 ") + "。"
    return value


def _has_forbidden(text: str) -> bool:
    low = (text or "").lower()
    return any(term.lower() in low for term in get_banned_internal_refs())


def _has_template_phrase(text: str) -> bool:
    return any(p in (text or "") for p in get_banned_phrases())


# ---------------------------------------------------------------------------
# 索引解析（容错：material_index.v1 / 部分字段 / 后端包装均可）
# ---------------------------------------------------------------------------
def _unwrap_index(index: Any) -> Dict[str, Any]:
    if not isinstance(index, dict):
        return {}
    for key in ("index", "material_index", "data", "result"):
        inner = index.get(key)
        if isinstance(inner, dict) and isinstance(inner.get("timeline"), list):
            return inner
    if isinstance(index.get("timeline"), list):
        return index
    return index


def _timeline(index: Dict[str, Any]) -> List[Dict[str, Any]]:
    timeline = index.get("timeline") if isinstance(index.get("timeline"), list) else []
    return [x for x in timeline if isinstance(x, dict)]


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def _fmt(v: Optional[float]) -> str:
    if v is None:
        return "—"
    s = f"{v:.1f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def _seg_text(seg: Dict[str, Any]) -> str:
    transcript = seg.get("transcript")
    if isinstance(transcript, dict):
        return str(transcript.get("text") or "").strip()
    if isinstance(transcript, str):
        return transcript.strip()
    return str(seg.get("text") or seg.get("voiceover") or "").strip()


def _seg_visual(seg: Dict[str, Any]) -> Dict[str, Any]:
    visual = seg.get("visual")
    if isinstance(visual, dict):
        return visual
    return {}


def _visual_summary(seg: Dict[str, Any]) -> str:
    visual = _seg_visual(seg)
    for key in ("summary", "action", "description", "desc", "scene"):
        val = visual.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    if isinstance(seg.get("visual_summary"), str):
        return seg["visual_summary"].strip()
    return ""


def _visual_fact(seg: Dict[str, Any]) -> str:
    visual = _seg_visual(seg)
    bits = []
    if visual.get("summary"):
        bits.append(str(visual["summary"]))
    for key, label in (("shot_size", "景别"), ("camera", "机位"), ("action", "画面动作"),
                       ("scene", "场景"), ("location", "场景")):
        if visual.get(key):
            bits.append(f"{label}：{visual[key]}")
    on_screen = visual.get("on_screen_text") or visual.get("subtitles")
    if isinstance(on_screen, list):
        on_screen = "、".join(str(x) for x in on_screen[:3] if x)
    if isinstance(on_screen, str) and on_screen.strip():
        bits.append(f"字幕：{on_screen.strip()[:30]}")
    kfs = _keyframes(seg)
    if kfs and _num(kfs[0].get("t")) is not None:
        bits.append(f"关键帧：{_fmt(_num(kfs[0].get('t')))} 秒")
    if isinstance(seg.get("visual_summary"), str) and seg["visual_summary"].strip():
        bits.append(seg["visual_summary"].strip())
    return "；".join(bits)[:160] if bits else "该段暂无可读的画面描述"


def _keyframes(seg: Dict[str, Any]) -> List[Dict[str, Any]]:
    visual = _seg_visual(seg)
    kfs = visual.get("keyframes")
    if not isinstance(kfs, list):
        kfs = seg.get("keyframes") if isinstance(seg.get("keyframes"), list) else []
    return [x for x in kfs if isinstance(x, dict)]


def _seg_time(seg: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    return _num(seg.get("start")), _num(seg.get("end"))


def _duration(index: Dict[str, Any]) -> Optional[float]:
    d = _num(index.get("duration_s"))
    if d is not None:
        return d
    metrics = index.get("metrics") if isinstance(index.get("metrics"), dict) else {}
    d = _num(metrics.get("duration_s"))
    if d is not None:
        return d
    ends = [_seg_time(seg)[1] for seg in _timeline(index) if _seg_time(seg)[1] is not None]
    return max(ends) if ends else None


def _time_label(start: Optional[float], end: Optional[float]) -> str:
    if start is None and end is None:
        return "全片"
    if end is None:
        return f"{_fmt(start)} 秒起"
    return f"{_fmt(start)}–{_fmt(end)} 秒"


def _source_label(index: Dict[str, Any]) -> str:
    source = index.get("source") if isinstance(index.get("source"), dict) else {}
    transcript = source.get("transcript") if isinstance(source.get("transcript"), dict) else {}
    raw = str(transcript.get("source") or "")
    return _TRANSCRIPT_SOURCE_LABEL.get(raw, raw or "暂无口播文本")


def _transcript_unavailable(index: Dict[str, Any]) -> bool:
    source = index.get("source") if isinstance(index.get("source"), dict) else {}
    transcript = source.get("transcript") if isinstance(source.get("transcript"), dict) else {}
    return str(transcript.get("source") or "") in ("unavailable", "none") or not any(
        _seg_text(seg) for seg in _timeline(index))


# ---------------------------------------------------------------------------
# 规则：角色 / 摘要 / 标签
# ---------------------------------------------------------------------------
_ROLE_KEYWORDS = {
    "hook": ("先别划走", "别划走", "看这条", "有没有", "谁还", "姐妹", "家人们", "你知道吗", "今天给"),
    "product": ("这款", "产品", "粉底", "气垫", "遮瑕", "色号", "规格", "适合", "质地", "容量"),
    "proof": ("对比", "前后", "实测", "试用", "上脸", "持妆", "8 小时", "8小时", "成分", "实验",
              "证明", "效果", "试色", "不脱", "服帖", "遮瑕力", "看效果"),
    "mechanism": ("价格", "到手", "优惠", "赠品", "送", "套装", "拍一", "券", "福利", "机制",
                  "库存", "限时", "划算", "直播间价", "活动"),
    "cta": ("进直播间", "点关注", "预约", "开播", "直播间", "来看", "进来", "下单", "抢", "关注"),
}
_TAG_KEYWORDS = [
    ("人群", ("油皮", "干皮", "混油", "混干", "黄黑皮", "学生", "宝妈", "敏感肌", "通勤", "熬夜")),
    ("痛点", ("卡粉", "脱妆", "暗沉", "斑驳", "起皮", "假白", "浮粉", "不持久", "色差")),
    ("证明", ("对比", "前后", "实测", "上脸", "试用", "成分", "实验", "持妆", "试色")),
    ("价格利益", ("价格", "到手", "优惠", "划算", "直播间价", "活动", "拍一")),
    ("权益", ("赠品", "送", "套装", "券", "福利", "库存", "限时")),
    ("进房引导", ("进直播间", "点关注", "预约", "开播", "直播间")),
    ("产品信息", ("这款", "产品", "粉底", "气垫", "色号", "规格", "质地")),
]
_CTA_WORDS = _ROLE_KEYWORDS["cta"]
_HOOK_AUDIENCE_WORDS = _TAG_KEYWORDS[0][1]
_HOOK_PAIN_WORDS = _TAG_KEYWORDS[1][1]
_PROOF_WORDS = _ROLE_KEYWORDS["proof"]
_MECHANISM_WORDS = _ROLE_KEYWORDS["mechanism"]
_PRODUCT_WORDS = _ROLE_KEYWORDS["product"]


def _classify_role(seg: Dict[str, Any], idx: int, total: int) -> str:
    explicit = str(seg.get("role") or "").strip().lower()
    if explicit in ALLOWED_ROLES:
        return explicit
    text = _seg_text(seg)
    start, _end = _seg_time(seg)
    if idx == 0 and (start is None or start < 4.0):
        return "hook"
    scores = {role: sum(1 for kw in words if kw in text) for role, words in _ROLE_KEYWORDS.items()}
    if idx == total - 1 and scores["cta"] == 0:
        scores["cta"] = 0.5
    best = max(scores.items(), key=lambda kv: kv[1])
    if best[1] > 0:
        return best[0]
    if idx <= 1:
        return "product"
    return "product"


def _rule_tags(text: str, role: str) -> List[str]:
    tags = []
    for tag, words in _TAG_KEYWORDS:
        if any(w in text for w in words):
            tags.append(tag)
    role_tag = {"hook": "钩子", "product": "产品信息", "proof": "证明", "mechanism": "权益",
                "cta": "进房引导"}.get(role)
    if role_tag and role_tag not in tags:
        tags.append(role_tag)
    return tags[:5]


def _rule_summary(seg: Dict[str, Any], role: str) -> str:
    vis = _visual_summary(seg)
    text = _seg_text(seg)
    label = ROLE_LABELS.get(role, role)
    parts = [label]
    if vis:
        parts.append("画面：" + vis[:40])
    if text:
        parts.append("口播：" + text[:40])
    if not vis and not text:
        parts.append("该段暂无文本/画面描述")
    return "｜".join(parts)[:120]


# ---------------------------------------------------------------------------
# LLM 辅助
# ---------------------------------------------------------------------------
def _chat(messages: List[Dict[str, Any]], api_key: Optional[str], model: Optional[str],
          base_url: Optional[str], *, max_tokens: int = 1400) -> Dict[str, Any]:
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
        kwargs: Dict[str, Any] = {"tools": [], "temperature": 0.3, "max_tokens": max_tokens}
        if model:
            kwargs["model"] = model
        if base_url:
            kwargs["base_url"] = base_url
        return DS.chat(messages, api_key=api_key, **kwargs)
    except Exception as exc:  # pragma: no cover - 防御
        return {"ok": False, "code": "DEEPSEEK_UNAVAILABLE", "message": str(exc)}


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
            return json.loads(cand)
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
    return None


def _configured(api_key: Optional[str], base_url: Optional[str]) -> bool:
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
        return DS.is_configured(api_key, base_url)
    except Exception:  # pragma: no cover - 防御
        return bool(api_key)


def _numbers(text: Any) -> List[str]:
    return [re.sub(r"\s+", "", m) for m in _NUMBER_RE.findall("" if text is None else str(text))]


# ---------------------------------------------------------------------------
# 1) structure_material
# ---------------------------------------------------------------------------
_STRUCT_SYSTEM = (
    "你是短视频素材整理助手。为每个分段生成：summary（自然语言描述这段的画面/语义，≤60字）、"
    "role（只能是 hook/product/proof/mechanism/cta 之一）、tags（2-4 个中文标签）。\n"
    "硬性规则：\n"
    "1) 只能基于输入里的 transcript 原文和 visual 描述，不得编造未出现的内容/数字；\n"
    "2) 不得出现内部模型/技能/权重/参考文档/技术字段等词；\n"
    "3) 必须覆盖输入的所有分段 id；summary 用商家能看懂的中文。\n"
    '只输出严格 JSON：{"segments":[{"id":str,"summary":str,"role":str,"tags":[str]}]}'
)


def _rule_structure(segments: List[Dict[str, Any]], index: Dict[str, Any]) -> Dict[str, Any]:
    total = len(segments)
    roles: Dict[str, List[str]] = {role: [] for role in ALLOWED_ROLES}
    enriched = []
    for idx, seg in enumerate(segments):
        role = _classify_role(seg, idx, total)
        seg_id = str(seg.get("id") or f"seg_{idx + 1:02d}")
        roles[role].append(seg_id)
        enriched.append({
            "id": seg_id,
            "summary": _rule_summary(seg, role),
            "role": role,
            "tags": _rule_tags(_seg_text(seg) + " " + _visual_summary(seg), role),
        })
    return {
        "segments": enriched,
        "roles": roles,
        "transcript_source": _source_label(index),
    }


def structure_material(index: Any, api_key: Optional[str] = None, model: Optional[str] = None,
                       base_url: Optional[str] = None, mode: str = "customer") -> Dict[str, Any]:
    """素材索引结构化：给每个 segment 生成 summary/role/tags（LLM 可选，失败/无 Key 规则回退）。

    * 返回 **index 副本**（不修改入参）：`data.timeline[i]` 增加 `summary/role/tags`，
      `data.ai_summary` 增加角色分布/文本来源；
    * 只基于本片文本与画面描述，不伪造内容；客户模式自动清洗内部词。
    """
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    try:
        base = _unwrap_index(index)
        segments = _timeline(base)
    except Exception as exc:  # pragma: no cover - 防御
        return {"ok": False, "code": "INVALID_INDEX", "message": f"索引结构无法解析：{exc}",
                "next_steps": ["确认传入 material_index.v1（含 timeline）"]}
    if not segments:
        return {"ok": False, "code": "EMPTY_TIMELINE", "message": "素材索引没有时间轴分段，无法结构化。",
                "next_steps": ["先完成视频拆解/索引（POST /api/videos/{id}/index）"]}
    try:
        data = json.loads(json.dumps(index, ensure_ascii=False, default=str))
    except (TypeError, ValueError):
        data = dict(index) if isinstance(index, dict) else {}
    data = _unwrap_index(data) if isinstance(data, dict) else {}
    timeline = _timeline(data)
    rule = _rule_structure(segments, base)
    generated_by = "rule"
    mode_out = "offline"
    warnings: List[str] = []
    seg_by_id = {str(seg.get("id") or f"seg_{i + 1:02d}"): seg for i, seg in enumerate(segments)}
    structured = {item["id"]: item for item in rule["segments"]}
    llm_result: Optional[Dict[str, Any]] = None
    if _configured(api_key, base_url):
        mode_out = "deepseek"
        payload = []
        for idx, seg in enumerate(segments):
            seg_id = str(seg.get("id") or f"seg_{idx + 1:02d}")
            start, end = _seg_time(seg)
            payload.append({"id": seg_id, "start": start, "end": end,
                            "transcript": _seg_text(seg)[:300],
                            "visual": _visual_fact(seg)[:160],
                            "duration_s": _duration(base)})
        user = ("material_structure_v1\n为下面每个分段生成 summary/role/tags（只基于给定文本与画面）：\n"
                + json.dumps(payload, ensure_ascii=False))
        result = _chat([{"role": "system", "content": _STRUCT_SYSTEM},
                        {"role": "user", "content": user}], api_key, model, base_url, max_tokens=1600)
        parsed = _parse_json(result.get("reply") or "") if result.get("ok") else None
        if isinstance(parsed, dict) and isinstance(parsed.get("segments"), list):
            llm_result = parsed
            accepted = 0
            for item in parsed["segments"]:
                if not isinstance(item, dict):
                    continue
                seg_id = str(item.get("id") or "")
                seg = seg_by_id.get(seg_id)
                if seg is None:
                    continue
                summary = clean_customer_text(item.get("summary") or "", scope)[:100]
                role = str(item.get("role") or "").strip().lower()
                tags = item.get("tags")
                allowed_numbers = set(_numbers(_seg_text(seg) + " " + _visual_fact(seg)))
                if not summary or role not in ALLOWED_ROLES:
                    continue
                if not set(_numbers(summary)).issubset(allowed_numbers):
                    continue  # 不编造数字
                if _has_forbidden(summary) or _has_template_phrase(summary):
                    continue
                clean_tags = [clean_customer_text(t, scope)[:12] for t in (tags or [])
                              if isinstance(t, str) and t.strip()]
                structured[seg_id] = {"id": seg_id, "summary": summary, "role": role,
                                      "tags": clean_tags[:5] or _rule_tags(_seg_text(seg), role)}
                accepted += 1
            if accepted:
                generated_by = "llm"
            else:
                warnings.append("LLM 结构化结果未通过校验，已使用规则回退。")
                generated_by = "rule_fallback"
        else:
            warnings.append("LLM 结构化失败，已使用规则回退。")
            generated_by = "rule_fallback"
    # 写回 enriched 副本
    for idx, seg in enumerate(timeline):
        seg_id = str(seg.get("id") or f"seg_{idx + 1:02d}")
        item = structured.get(seg_id)
        if not item:
            continue
        if scope == "customer":
            seg["summary"] = clean_customer_text(item["summary"], scope)
            seg["tags"] = [clean_customer_text(t, scope) for t in item["tags"]]
        else:
            seg["summary"] = item["summary"]
            seg["tags"] = item["tags"]
        seg["role"] = item["role"]
    roles_map: Dict[str, List[str]] = {role: [] for role in ALLOWED_ROLES}
    for seg in timeline:
        role = str(seg.get("role") or "")
        if role in roles_map:
            roles_map[role].append(str(seg.get("id") or ""))
    ai_summary = {
        "segments_n": len(timeline),
        "roles": roles_map,
        "role_counts": {k: len(v) for k, v in roles_map.items() if v},
        "transcript_source": rule["transcript_source"],
        "keyframes_n": sum(len(_keyframes(seg)) for seg in timeline),
        "duration_s": _duration(base),
    }
    data["ai_summary"] = ai_summary
    return {"ok": True, "mode": mode_out, "mode_scope": scope, "generated_by": generated_by,
            "video_id": str(base.get("video_id") or index.get("video_id") if isinstance(index, dict) else ""),
            "data": data, "warnings": warnings}


# ---------------------------------------------------------------------------
# 2) build_segment_advice
# ---------------------------------------------------------------------------
_ADVICE_SYSTEM = (
    "你是短视频导流效果优化顾问，服务对象是商家。根据素材索引与诊断结果，给**逐段**的具体建议。\n"
    "硬性规则（违反即无效）：\n"
    "1) 至少 5 条；每条必须绑定本片具体分段（time_range 落在该段），并引用该段**原文台词或画面事实**；\n"
    "2) 禁止套路句/泛化分类话术（如「利益机制型要补证明」「该类视频结论前置」），必须针对本片内容；\n"
    "3) 禁止引用内部文档/字段/技术操作说明（不得出现内部库名、字段名、[mm:ss] 行格式、模型/skill 等）；\n"
    "4) 改写 after 不得新增未确认的价格/赠品/时间数字，不得承诺成交/ROI/效果；\n"
    "5) 每条给出：issue（问题）、before（原文/画面现状）、after（具体改法/改写）、"
    "visual_fix（画面/关键帧时间点）、expected（方向性预期，不承诺效果）。\n"
    '只输出严格 JSON：{"advice":[{"time_range":{"start":float,"end":float},"transcript_ref":str,'
    '"issue":str,"before":str,"after":str,"visual_fix":{"action":str,"time_start":float},'
    '"expected":str}]}'
)


def _first_keyframe(seg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    kfs = _keyframes(seg)
    return kfs[0] if kfs else None


def _visual_action_concrete(seg: Dict[str, Any], role: str, time_label: str,
                           kf_t: Optional[float]) -> str:
    """具体画面改法：时间 + 本片画面事实（主体/景别/动作/场景/关键帧）+ 具体动作。"""
    visual = _seg_visual(seg)
    summary = str(visual.get("summary") or visual.get("description") or "").strip()
    shot = str(visual.get("shot_size") or "").strip()
    action = str(visual.get("action") or "").strip()
    scene = str(visual.get("scene") or visual.get("location") or "").strip()
    on_screen = visual.get("on_screen_text") or visual.get("subtitles") or ""
    if isinstance(on_screen, list):
        on_screen = "、".join(str(x) for x in on_screen[:2] if x)
    text = _seg_text(seg) or summary
    subject = "产品"
    for unit in ("粉底液", "气垫", "粉霜", "散粉", "遮瑕", "口红", "精华", "面霜", "防晒"):
        if unit in text or unit in summary:
            subject = unit
            break
    facts = []
    if summary:
        facts.append(f"画面是{summary[:24]}")
    if shot:
        facts.append(f"景别是{shot}")
    if action:
        facts.append(f"动作是{action[:18]}")
    if scene:
        facts.append(f"场景是{scene[:16]}")
    if on_screen:
        facts.append(f"字幕是「{str(on_screen)[:18]}」")
    if kf_t is not None:
        facts.append(f"关键帧在 {kf_t:g} 秒")
    if not facts:
        facts.append(f"按原台词「{text[:20]}」看，这一段没有画面描述")
    t = f"{kf_t:g} 秒" if kf_t is not None else time_label
    changes = {
        "hook": f"把{subject}放到画面正中做首屏，先给结果/对比再出品牌，字幕直接打人群+问题",
        "product": f"切到{subject}特写并占画面一半，一边按压/上手演示，字幕打产品名+色号",
        "proof": f"用 {t} 这一帧切前后对比/上脸近景，保持同一光线，字幕标出对比部位",
        "mechanism": f"把权益/活动做成贴片字幕放画面下方，配{subject}实拍；价格以直播间实际为准",
        "cta": f"最后 2 秒全屏大字「点关注+预约」，画面留{subject}实物，口播同步念",
    }
    change = changes.get(role, f"切到{subject}特写并加人群字幕，说明适用人群")
    return f"{time_label} 这一段" + "，".join(facts) + f"；改成：{change}"


def _make_advice_item(seg: Dict[str, Any], idx: int, index: Dict[str, Any],
                      issue: str, after: str, *, priority: str = "P1",
                      expected: str = "", why: str = "") -> Dict[str, Any]:
    start, end = _seg_time(seg)
    text = _seg_text(seg)
    visual_fact = _visual_fact(seg)
    role = str(seg.get("role") or _classify_role(seg, idx, len(_timeline(index))))
    kf = _first_keyframe(seg)
    time_label = _time_label(start, end)
    kf_t = _num(kf.get("t")) if kf else None
    action_concrete = _visual_action_concrete(seg, role, time_label, kf_t)
    visual_fix = {
        "action": action_concrete,
        "time_range": {"start": kf_t if kf_t is not None else start,
                       "end": kf_t if kf_t is not None else end},
        "keyframe_url": kf.get("url") if kf else None,
    }
    if expected:
        expected = expected
    else:
        expected = f"这一段会更像「{ROLE_LABELS.get(role, role)}」该有的样子，对应分项有改善空间（方向性估算，不承诺效果）"
    return {
        "id": f"sa_{idx + 1:02d}",
        "time_range": {"start": start, "end": end, "label": time_label},
        "role": role,
        "role_label": ROLE_LABELS.get(role, role),
        "transcript": text[:200],
        "visual_fact": visual_fact,
        "keyframe_url": kf.get("url") if kf else None,
        "issue": issue,
        "before": text if text else "（该段无口播，仅画面）",
        "after": after,
        "visual_fix": visual_fix,
        "expected": expected,
        "priority": priority,
        "why": why,
    }


def _keyframe_time(seg: Dict[str, Any], start: Optional[float], end: Optional[float]) -> Optional[float]:
    kf = _first_keyframe(seg)
    if kf and _num(kf.get("t")) is not None:
        return _num(kf.get("t"))
    return start


def _global_transcript_advice(index: Dict[str, Any], diagnosis: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """整条视频缺口播/字幕时：全局只提示补一次文案（P0）。"""
    segments = _timeline(index)
    first = segments[0] if segments else {}
    start, end = _seg_time(first)
    item = _make_advice_item(
        first, 0, index,
        "整条视频没有口播文案/字幕（只有画面），诊断与建议只能按画面粗判",
        "补一次口播文案或字幕文件（或开启语音识别）后重新拆解/诊断；补完后下面的逐段建议会更有针对性",
        priority="P0",
        expected="补上文案后，诊断置信度与逐段建议的准确度会提升（方向性估算，不承诺效果）",
        why="没有台词/字幕时，系统只能依据画面与结构判断，无法评估话术",
    )
    item["time_range"] = {"start": start, "end": end, "label": _time_label(start, end)}
    vf = item.get("visual_fix") if isinstance(item.get("visual_fix"), dict) else {}
    vf = dict(vf)
    vf["action"] = "优先补 0–3 秒开头口播和结尾进房引导字幕；其余段可按画面继续优化"
    item["visual_fix"] = vf
    return item


def _visual_advice_for_segment(seg: Dict[str, Any], idx: int, index: Dict[str, Any],
                               diagnosis: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """无该段文本时：基于画面事实（景别/动作/关键帧）+ 可执行画面改法给建议（不重复“补口播”）。"""
    total = len(_timeline(index))
    role = str(seg.get("role") or _classify_role(seg, idx, total))
    start, end = _seg_time(seg)
    label = _time_label(start, end)
    visual = _seg_visual(seg)
    visual_fact = _visual_fact(seg)
    shot = str(visual.get("shot_size") or "画面")
    action = str(visual.get("action") or "")
    t = _keyframe_time(seg, start, end)
    kf_hint = f"{_fmt(t)} 秒" if t is not None else label
    visual_summary = str(visual.get("summary") or visual_fact or "画面信息")
    is_last = idx == total - 1
    if role == "hook":
        prefix = "开头" if idx == 0 else f"{label} 这一段"
        issue = f"{prefix}（{shot}「{visual_summary}」）只有画面信息，缺少一句点名人群/问题的钩子"
        after = f"在 {kf_hint} 的画面上加一行字幕：先点名人群+问题（按本片产品实际写），再接画面里的对比/结果"
        action_fix = f"把 {kf_hint} 关键帧放大做首屏，叠 1 行大字钩子；有口播的话同步念出来"
    elif role == "proof":
        issue = f"{label} 的画面是「{visual_summary}」，有展示但没有对照/字幕说明，观众需要自己猜证据"
        after = "把画面做成前后/左右对比，并加一行字幕说明「这是什么、看哪里」；口播直接说证据"
        action_fix = f"在 {kf_hint} 切近景/对比构图，关键位置加箭头/文字标注"
    elif role == "mechanism":
        issue = f"{label} 画面是「{visual_summary}」，没有把价格/赠品/时间做成看得懂的字幕或贴片"
        after = f"在这一段（{label}，关键帧 {kf_hint}）叠权益字幕（价格/赠品/时间以直播间实际为准），并说明适用条件"
        action_fix = f"在 {kf_hint} 加权益字幕条/贴片，重要数字加粗但不要写未确认的信息"
    elif role == "cta":
        prefix = "结尾" if is_last else f"{label} 这一段"
        issue = f"{prefix}画面是「{visual_summary}」，没有出现明确的进房引导文字/口播"
        after = f"在 {label} 末段加大字「点关注+预约，开播进直播间」，并给一个进房理由"
        action_fix = f"最后 2 秒（到 {_fmt(end)} 秒）叠全屏大字 CTA，保持 2 秒以上"
    else:
        issue = f"{label} 画面是「{visual_summary}」，看不清产品和适用人群的关系"
        after = "在画面里补产品特写+适用人群字幕，让观众快速对号入座"
        action_fix = f"在 {kf_hint} 加产品特写镜头和人群字幕"
    if action:
        after = after + f"（这一段画面动作是「{action[:20]}」，可沿用做证明）"
    action_fix = f"{label} 这一段是{shot}「{visual_summary[:24]}」；改成：" + action_fix
    item = _make_advice_item(seg, idx, index, issue, after, priority="P1",
                             expected=f"这一段更像{ROLE_LABELS.get(role, role)}该有的样子，对应分项有改善空间（方向性估算，不承诺效果）")
    vf = item.get("visual_fix") if isinstance(item.get("visual_fix"), dict) else {}
    vf = dict(vf)
    vf["action"] = action_fix
    item["visual_fix"] = vf
    return item


def _extra_visual_advice(index: Dict[str, Any], segments: List[Dict[str, Any]],
                         existing: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """无口播场景下，段数不足 5 时补足视觉向建议（仍基于本片画面事实）。"""
    out: List[Dict[str, Any]] = []
    for idx, seg in enumerate(segments):
        if len(existing) + len(out) >= MIN_ADVICE:
            break
        start, end = _seg_time(seg)
        visual = _seg_visual(seg)
        kfs = _keyframes(seg)
        label = _time_label(start, end)
        if not kfs:
            item = _make_advice_item(seg, len(existing) + len(out), index,
                                     f"{label} 没有可用关键帧，观众很难记住这段想表达什么",
                                     "在这一段截 1-2 个关键帧（产品特写/对比/上脸），配一行字幕说明重点",
                                     priority="P1")
        elif not visual.get("shot_size"):
            item = _make_advice_item(seg, len(existing) + len(out), index,
                                     f"{label} 有画面但缺少景别/动作信息，关键信息不突出",
                                     "补一个近景/特写，把观众最该看的细节放大（产品/上脸/对比）",
                                     priority="P1")
        else:
            item = _make_advice_item(seg, len(existing) + len(out), index,
                                     f"{label} 的画面信息偏完整，但缺少字幕把重点说清楚",
                                     "在关键帧上加一行字幕总结这段看点，让观众一眼看懂",
                                     priority="P1")
        out.append(item)
    return out


def _rule_advice_for_segment(seg: Dict[str, Any], idx: int, index: Dict[str, Any],
                             diagnosis: Optional[Dict[str, Any]], low_confidence: bool) -> Dict[str, Any]:
    text = _seg_text(seg)
    visual_fact = _visual_fact(seg)
    total = len(_timeline(index))
    role = str(seg.get("role") or _classify_role(seg, idx, total))
    roles = ROLE_LABELS.get(role, role)
    start, end = _seg_time(seg)
    _ = low_confidence  # 低置信只用于全局说明，不据此把有文本的段落标成“没有口播”
    if not text:
        return _visual_advice_for_segment(seg, idx, index, diagnosis)
    if role == "hook":
        has_audience = any(w in text for w in _HOOK_AUDIENCE_WORDS)
        has_pain = any(w in text for w in _HOOK_PAIN_WORDS)
        if not (has_audience or has_pain):
            issue = f"开头这句「{text[:36]}」没有点名人群或具体问题，观众缺少停下来的理由"
            audience = next((w for w in _HOOK_AUDIENCE_WORDS if w in text), "目标人群")
            after = f"把开头改成点名人群+问题：例如「{audience}、{text[:20]}…」；先给结果/冲突，再展开"
            return _make_advice_item(seg, idx, index, issue, after, priority="P0",
                                     expected="开头停留率有提升空间（方向性估算，不承诺效果）",
                                     why="前 3 秒决定观众是否继续看，点名人群+问题比平铺直叙更有效")
        issue = f"开头已经提到人群/问题，但「{text[:30]}」还没有给出具体结果或反差"
        after = f"在「{text[:20]}」后补一句结果/反差（用画面里看得见的证据，不编数字），再接正文"
        return _make_advice_item(seg, idx, index, issue, after, priority="P1")
    if role == "proof":
        has_proof = any(w in text for w in _PROOF_WORDS) or bool(_keyframes(seg))
        if not any(w in text for w in _PROOF_WORDS):
            issue = f"这一段口播「{text[:36]}」没有说出可验证的证据（对比/实测/上脸/成分等）"
            after = f"把「{text[:16]}」改成可验证表述：结合画面里的「{visual_fact[:24]}」，口播说出具体证据，再补一句判断标准"
            return _make_advice_item(seg, idx, index, issue, after, priority="P0",
                                     expected="证明力分项有改善空间（方向性估算，不承诺效果）",
                                     why="观众更信看得见的证据，纯形容词说服力弱")
        issue = f"这一段已经有证明信息，但「{text[:30]}」没有和画面证据对上"
        after = f"让口播指着画面说证据：把「{text[:16]}」和画面里的「{visual_fact[:20]}」对起来，再给一句判断标准"
        return _make_advice_item(seg, idx, index, issue, after, priority="P1")
    if role == "mechanism":
        if not any(w in text for w in _MECHANISM_WORDS):
            issue = f"机制/权益这一段「{text[:36]}」没有说清观众能拿到什么"
            after = f"把「{text[:16]}」换成清楚的利益说明：价格/赠品/时间（以直播间实际为准）+ 适用条件；未确认的数字不要写"
            return _make_advice_item(seg, idx, index, issue, after, priority="P0",
                                     expected="机制清晰度有提升空间（方向性估算，不承诺成交）",
                                     why="用户知道能得到什么，才更愿意进直播间")
        issue = f"机制信息已有，但「{text[:30]}」缺少适用条件/限制说明"
        after = f"在「{text[:16]}」后补适用条件（人群/库存/时间限制）和进房动作，避免误解"
        return _make_advice_item(seg, idx, index, issue, after, priority="P1")
    if role == "cta":
        if not any(w in text for w in _CTA_WORDS):
            issue = f"结尾「{text[:36] or '（无口播）'}」没有明确的进直播间指令"
            after = f"把结尾「{text[:20] or '（无口播）'}」换成明确动作：点关注+预约，开播进直播间看实物；补一个现在进的理由（权益/时间，未确认不写）"
            return _make_advice_item(seg, idx, index, issue, after, priority="P0",
                                     expected="进房引导分项有改善空间（方向性估算，不承诺成交）",
                                     why="观众需要被明确告知下一步动作")
        issue = f"已有进房引导，但「{text[:30]}」还缺一个现在就进的理由"
        after = f"在「{text[:16]}」前补一个现在就进的理由（正在讲什么/有什么权益，未确认的数字不写）"
        return _make_advice_item(seg, idx, index, issue, after, priority="P1")
    # product
    if not any(w in text for w in _PRODUCT_WORDS):
        issue = f"产品这一段「{text[:36]}」没有说清这是什么产品/适合谁"
        after = f"在「{text[:16]}」后补一句产品和适用人群/场景（按本片实际产品填），让观众对号入座"
        return _make_advice_item(seg, idx, index, issue, after, priority="P1")
    issue = f"产品信息已有，但「{text[:30]}」偏泛，没有和具体人群/场景绑定"
    after = f"把「{text[:20]}」的卖点翻译成「对谁、在什么场景有用」，再补一个画面证明"
    return _make_advice_item(seg, idx, index, issue, after, priority="P1")


def _extra_rule_advice(index: Dict[str, Any], segments: List[Dict[str, Any]],
                       diagnosis: Optional[Dict[str, Any]],
                       existing: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """时间轴段数不足 5 时，补充仍引用本片内容的建议。"""
    out: List[Dict[str, Any]] = []
    used_ids = {x.get("id") for x in existing}
    candidates: List[Tuple[Dict[str, Any], str, str]] = []
    for idx, seg in enumerate(segments):
        text = _seg_text(seg)
        visual_fact = _visual_fact(seg)
        kfs = _keyframes(seg)
        start, end = _seg_time(seg)
        if not kfs:
            candidates.append((seg, f"这一段（{_time_label(start, end)}）没有可用的关键帧，诊断与建议缺少画面依据",
                               "在该时间段截取 1-2 个关键帧（产品/上脸/对比），并配一句画面字幕"))
        if text and len(text) > 90:
            candidates.append((seg, f"这一段口播偏长（{len(text)} 字），画面容易被台词淹没",
                               "把这段拆成 2-3 个短句，每一句对应一个画面动作/字幕重点"))
        if text and not visual_fact.strip():
            candidates.append((seg, f"这一段只有口播「{text[:30]}」，没有画面描述",
                               "补一个能说明这句话的画面（产品特写/上脸/对比），让口播和画面对应"))
        if not text:
            candidates.append((seg, f"这一段（{_time_label(start, end)}）没有文字信息",
                               "加一行字幕说明画面意思，让这一段的信息可以被观众理解"))
    for seg, issue, after in candidates:
        if len(existing) + len(out) >= MIN_ADVICE:
            break
        item = _make_advice_item(seg, len(existing) + len(out), index, issue, after, priority="P1")
        if item["id"] in used_ids:
            item["id"] = f"sa_{len(existing) + len(out) + 1:02d}"
        out.append(item)
    return out


def _diagnosis_low_confidence(diagnosis: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(diagnosis, dict):
        return False
    diag = diagnosis.get("data") if isinstance(diagnosis.get("data"), dict) else diagnosis
    score = diag.get("score") if isinstance(diag.get("score"), dict) else {}
    level = diag.get("level") if isinstance(diag.get("level"), dict) else {}
    return (str(score.get("confidence") or "").lower() == "low"
            or str(diag.get("confidence") or "").lower() == "low"
            or "低置信" in str(level.get("label") or ""))


def _diagnosis_summary(diagnosis: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(diagnosis, dict):
        return {}
    diag = diagnosis.get("data") if isinstance(diagnosis.get("data"), dict) else diagnosis
    score = diag.get("score") if isinstance(diag.get("score"), dict) else {}
    level = diag.get("level") if isinstance(diag.get("level"), dict) else {}
    issues = diag.get("issues") if isinstance(diag.get("issues"), list) else []
    advice = diag.get("advice_top3") if isinstance(diag.get("advice_top3"), list) else []
    return {
        "conclusion": str(diag.get("conclusion") or "")[:200],
        "score": score.get("display") or score.get("value"),
        "level": level.get("label") or level.get("code"),
        "confidence": score.get("confidence") or diag.get("confidence"),
        "issues": [str(x.get("title") or "")[:60] for x in issues[:3] if isinstance(x, dict)],
        "advice": [str(x.get("title") or "")[:60] for x in advice[:3] if isinstance(x, dict)],
    }


def _validate_llm_advice(items: List[Any], segments: List[Dict[str, Any]],
                         index: Dict[str, Any], diagnosis: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    duration = _duration(index) or 0
    allowed_numbers = set(_numbers(json.dumps(index, ensure_ascii=False, default=str)))
    out: List[Dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        tr = item.get("time_range") if isinstance(item.get("time_range"), dict) else {}
        start, end = _num(tr.get("start")), _num(tr.get("end"))
        if start is None and end is None:
            continue
        if duration and (start or 0) > duration + 1:
            continue
        # 找对应分段
        seg = None
        for candidate in segments:
            c_start, c_end = _seg_time(candidate)
            if c_start is None or c_end is None:
                continue
            s = start if start is not None else end
            e = end if end is not None else start
            if s is not None and e is not None and s >= c_start - 0.6 and e <= c_end + 0.6:
                seg = candidate
                break
        if seg is None:
            continue
        text = _seg_text(seg)
        visual_fact = _visual_fact(seg)
        ref = str(item.get("transcript_ref") or "")
        if text and ref and ref[:20] not in text:
            continue  # 必须引用本片台词
        if not text and ref and ref[:12] not in visual_fact:
            continue  # 无口播时必须引用画面事实
        issue = clean_customer_text(item.get("issue") or "", "customer")[:200]
        before = clean_customer_text(item.get("before") or (text or "（该段无口播，仅画面）"), "customer")[:200]
        after = clean_customer_text(item.get("after") or "", "customer").strip()
        expected = clean_customer_text(item.get("expected") or "", "customer")[:160]
        if not issue or not after:
            continue
        if _ELLIPSIS_ADVICE_RE.search(after):
            continue
        after = _complete_advice_text(after)
        if not after or after[-1] not in "。！？!?":
            continue
        if _has_forbidden(issue + before + after + expected) or _has_template_phrase(issue + before + after):
            continue
        if not set(_numbers(after)).issubset(allowed_numbers):
            continue  # 不编造数字
        vf = item.get("visual_fix") if isinstance(item.get("visual_fix"), dict) else {}
        time_start = _num(vf.get("time_start"))
        kf = _first_keyframe(seg)
        visual_fix = {
            "action": clean_customer_text(vf.get("action") or "在对应时间段加字幕/特写，突出这段的画面重点", "customer")[:200],
            "time_range": {"start": time_start if time_start is not None else start,
                           "end": (time_start if time_start is not None else end)},
            "keyframe_url": kf.get("url") if kf else None,
        }
        seg_start, seg_end = _seg_time(seg)
        out.append({
            "id": f"sa_{len(out) + 1:02d}",
            "time_range": {"start": seg_start, "end": seg_end,
                           "label": _time_label(seg_start, seg_end)},
            "role": str(seg.get("role") or _classify_role(seg, 0, len(segments))),
            "role_label": ROLE_LABELS.get(str(seg.get("role") or ""), ""),
            "transcript": text[:200],
            "visual_fact": visual_fact,
            "keyframe_url": kf.get("url") if kf else None,
            "issue": issue,
            "before": before,
            "after": after,
            "visual_fix": visual_fix,
            "expected": expected or "这一段有改善空间（方向性估算，不承诺效果）",
            "priority": str(item.get("priority") or "P1").upper() if str(item.get("priority") or "P1").upper() in ("P0", "P1", "P2") else "P1",
            "why": "",
        })
        if len(out) >= 10:
            break
    return out


def build_segment_advice(index: Any, diagnosis: Optional[Dict[str, Any]] = None,
                         api_key: Optional[str] = None, model: Optional[str] = None,
                         base_url: Optional[str] = None, mode: str = "customer",
                         selective: bool = False) -> Dict[str, Any]:
    """逐段针对性建议（≥5 条）：每条含 time_range / 原文引用或画面事实 / issue / before→after /
    visual_fix / expected；有 Key 用 LLM（严格校验），失败/无 Key 用规则且同样引用本片内容。

    * `index`：material_index.v1（含 timeline；没有 summary/role 也能用规则）。
    * `diagnosis`：可选，诊断结果（会用于低置信判定与 expected/why 上下文）。
    * 返回值 `data.segment_advice[]`；另含 `glossary_ids`（建议相关的术语 id）。
    """
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    base = _unwrap_index(index)
    segments = _timeline(base)
    if not segments:
        return {"ok": False, "code": "EMPTY_TIMELINE",
                "message": "素材索引没有时间轴分段，无法生成逐段建议。",
                "next_steps": ["先完成视频拆解/索引（POST /api/videos/{id}/index）"]}
    transcript_missing = _transcript_unavailable(base)  # source=unavailable 或全片无文本
    diag_low = _diagnosis_low_confidence(diagnosis)
    low_confidence = bool(transcript_missing or diag_low)
    warnings: List[str] = []
    generated_by = "rule"
    mode_out = "offline"
    items: List[Dict[str, Any]] = []
    # 规则建议（始终生成一份，用于兜底/补齐）
    if transcript_missing:
        # 全片无口播：全局只提示补一次文案，其余每条基于该段画面事实给可执行画面改法
        items.append(_global_transcript_advice(base, diagnosis))
        for idx, seg in enumerate(segments):
            items.append(_visual_advice_for_segment(seg, idx, base, diagnosis))
        items.extend(_extra_visual_advice(base, segments, items))
    else:
        for idx, seg in enumerate(segments):
            items.append(_rule_advice_for_segment(seg, idx, base, diagnosis, diag_low))
        if len(items) < MIN_ADVICE:
            items.extend(_extra_rule_advice(base, segments, diagnosis, items))
    if _configured(api_key, base_url):
        mode_out = "deepseek"
        payload = []
        for idx, seg in enumerate(segments):
            start, end = _seg_time(seg)
            payload.append({"id": str(seg.get("id") or f"seg_{idx + 1:02d}"),
                            "start": start, "end": end,
                            "role": str(seg.get("role") or _classify_role(seg, idx, len(segments))),
                            "transcript": _seg_text(seg)[:400],
                            "visual": _visual_fact(seg)[:200],
                            "keyframes": [{"t": _num(k.get("t")), "url": k.get("url")}
                                          for k in _keyframes(seg)[:3]]})
        diag_summary = _diagnosis_summary(diagnosis)
        user = ("segment_advice_v1\n素材分段：\n" + json.dumps(payload, ensure_ascii=False)
                + "\n诊断摘要：\n" + json.dumps(diag_summary, ensure_ascii=False)
                + "\n请给至少 5 条逐段建议，必须引用上面的原文台词或画面事实，禁止套路句/内部文档引用。")
        result = _chat([{"role": "system", "content": _ADVICE_SYSTEM},
                        {"role": "user", "content": user}], api_key, model, base_url, max_tokens=2400)
        parsed = _parse_json(result.get("reply") or "") if result.get("ok") else None
        llm_items: List[Dict[str, Any]] = []
        if isinstance(parsed, dict) and isinstance(parsed.get("advice"), list):
            llm_items = _validate_llm_advice(parsed["advice"], segments, base, diagnosis)
        if len(llm_items) >= MIN_ADVICE:
            items = llm_items[:10]
            generated_by = "llm"
        else:
            # 用 LLM 合法项 + 规则补齐到 ≥5，保持每条引用本片内容
            merged = list(llm_items)
            seen = {x.get("time_range", {}).get("start") for x in merged}
            for item in items:
                if len(merged) >= max(MIN_ADVICE, len(llm_items)):
                    break
                key = item.get("time_range", {}).get("start")
                if key not in seen:
                    merged.append(item)
                    seen.add(key)
            if len(merged) < MIN_ADVICE:
                for item in items:
                    if len(merged) >= MIN_ADVICE:
                        break
                    merged.append(item)
            items = merged[:max(MIN_ADVICE, len(llm_items))]
            warnings.append("LLM 建议数量/引用校验不足，已用规则建议补齐。")
            generated_by = "rule_fallback" if llm_items else "rule_fallback"
    # 客户清洗 + 去重 + 保证 ≥5
    cleaned: List[Dict[str, Any]] = []
    for item in items:
        clone = dict(item)
        for key in ("issue", "before", "after", "expected", "visual_fact", "transcript", "why"):
            if isinstance(clone.get(key), str):
                clone[key] = clean_customer_text(clone[key], scope)
        if isinstance(clone.get("after"), str):
            clone["after"] = _complete_advice_text(clone["after"])
        vf = clone.get("visual_fix")
        if isinstance(vf, dict) and isinstance(vf.get("action"), str):
            vf = dict(vf)
            vf["action"] = clean_customer_text(vf["action"], scope)
            clone["visual_fix"] = vf
        clone["id"] = f"sa_{len(cleaned) + 1:02d}"
        cleaned.append(clone)
    cleaned = cleaned[:10]
    if len(cleaned) < MIN_ADVICE:  # 理论兜底（timeline 极少时）
        for seg in segments:
            if len(cleaned) >= MIN_ADVICE:
                break
            cleaned.append(_make_advice_item(seg, len(cleaned), base,
                                             "这一段缺少足够的文本/画面信息，建议补充素材后重跑",
                                             "补一段口播或一个关键画面，让这一段可被评估"))
    selective_data: Dict[str, Any] = {}
    if selective:
        try:
            selected, kept_segments, summary = _select_advice_items(cleaned, segments, base, scope)
            cleaned = selected
            selective_data = {
                "kept_segments": kept_segments,
                "advice_summary": summary,
                "changed_n": len(selected),
                "kept_n": max(0, len(segments) - len(selected)),
                "reviewed_coverage_pct": 100,
            }
        except Exception:  # pragma: no cover - 防御
            selective_data = {}
    result = {
        "ok": True, "mode": mode_out, "mode_scope": scope, "generated_by": generated_by,
        "data": {
            **selective_data,
            "segment_advice": cleaned[:max(MIN_ADVICE, len(cleaned))],
            "advice_count": len(cleaned),
            "glossary_ids": ["content_power", "hook_power", "proof_power", "mechanism_power",
                              "cta_power", "low_confidence", "timeline_segment"],
            "low_confidence": low_confidence,
            "transcript_source": _source_label(base),
            "duration_s": _duration(base),
        },
        "warnings": warnings,
    }
    if warnings:
        result["fallback_reason"] = "LLM_VALIDATION_INSUFFICIENT"
    return result


# ---------------------------------------------------------------------------
# 3) get_glossary_terms
# ---------------------------------------------------------------------------
_GLOSSARY_DEFS: List[Dict[str, Any]] = [
    {"id": "content_score", "label": "内容导流力",
     "definition": "把一条视频的导流效果综合成一个 0-100 的分数；分数越高，说明它越能把人带进直播间。",
     "how_to_judge": "越高越好；分档是相对同类参考样本的位置，不是平台流量评级。",
     "related": ["hook", "proof", "mechanism", "cta"]},
    {"id": "hook", "label": "钩子力",
     "definition": "前 3 秒能不能让人停下来、愿意继续看。",
     "how_to_judge": "看开头有没有点名人群/具体问题/结果或反差；平铺直叙、空镜或 logo 开场通常偏弱。",
     "related": ["content_score"]},
    {"id": "proof", "label": "证明力",
     "definition": "视频里有没有看得见、可验证的证据（对比、实测、上脸、成分等）。",
     "how_to_judge": "证据画面+口播能对上更可信；只有形容词、没有证据通常偏弱。",
     "related": ["content_score"]},
    {"id": "mechanism", "label": "机制力",
     "definition": "观众能不能听清「我能拿到什么、什么条件、为什么现在」。",
     "how_to_judge": "价格/赠品/时间/限制说得清且真实更可信；未确认的信息不要写死数字。",
     "related": ["content_score"]},
    {"id": "cta", "label": "CTA / 进房引导",
     "definition": "结尾有没有明确告诉观众下一步做什么（进直播间/点关注/预约）。",
     "how_to_judge": "有明确动作+理由+时间更有效；只写「去看看」通常偏弱。",
     "related": ["content_score"]},
    {"id": "low_confidence", "label": "低置信参考",
     "definition": "缺少口播文案或实测数据时，结论只能依据画面/结构粗判，仅供参考。",
     "how_to_judge": "看到「低置信」时先补口播文案或时长轴文本，再重新诊断更准。",
     "related": ["content_score"]},
    {"id": "tier", "label": "分档",
     "definition": "把分数按同类参考样本分成 S/A/B/C/D 五档，方便快速判断位置。",
     "how_to_judge": "S 标杆样板 / A 值得投放 / B 及格线 / C 需要优化 / D 建议重做；档位是相对位置。",
     "related": ["content_score"]},
]


def _glossary_current(index: Dict[str, Any], diagnosis: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """本片值解释（客户语言）。"""
    segments = _timeline(index)
    diag = diagnosis.get("data") if isinstance(diagnosis, dict) and isinstance(diagnosis.get("data"), dict) else (diagnosis or {})
    score = diag.get("score") if isinstance(diag.get("score"), dict) else {}
    level = diag.get("level") if isinstance(diag.get("level"), dict) else {}
    current: Dict[str, str] = {}
    if score.get("display") or level.get("label"):
        current["content_score"] = f"本片 {score.get('display') or '—'}，{level.get('label') or '未分档'}"
    if level.get("label"):
        current["tier"] = f"本片分档：{level.get('label')}"
    if _diagnosis_low_confidence(diagnosis) or _transcript_unavailable(index):
        current["low_confidence"] = f"本片为低置信参考：{_source_label(index)}，建议补口播文案后重跑"
    current["transcript"] = f"本片口播来源：{_source_label(index)}"
    current["asr"] = f"本片口播来源：{_source_label(index)}"
    current["timeline"] = f"本片共 {len(segments)} 段，可按时间段逐段看建议"
    current["keyframe"] = f"本片索引含 {sum(len(_keyframes(s)) for s in segments)} 张关键帧"
    current["video_index"] = f"本片素材索引：{len(segments)} 段 / {_source_label(index)}"
    hook_seg = next((s for s in segments if str(s.get("role")) == "hook"), segments[0] if segments else None)
    if hook_seg:
        text = _seg_text(hook_seg)
        current["hook"] = ("本片开头：" + (text[:40] + "…" if text else "仅画面，没有口播")) if text else "本片开头没有口播，钩子力只能按画面粗判"
    proof_segs = [s for s in segments if str(s.get("role")) == "proof" or any(w in _seg_text(s) for w in _PROOF_WORDS)]
    if proof_segs:
        quote = _seg_text(proof_segs[0])[:36]
        current["proof"] = f"本片有 {len(proof_segs)} 段出现证明/演示内容" + (f"，例如「{quote}…」" if quote else "")
    else:
        current["proof"] = "本片暂未检测到明确的可验证证明内容"
    mech_segs = [s for s in segments if str(s.get("role")) == "mechanism" or any(w in _seg_text(s) for w in _MECHANISM_WORDS)]
    if mech_segs:
        quote = _seg_text(mech_segs[0])[:36]
        current["mechanism"] = f"本片有 {len(mech_segs)} 段讲到权益/机制" + (f"，例如「{quote}…」" if quote else "")
    else:
        current["mechanism"] = "本片暂未检测到价格/赠品/时间等权益信息"
    cta_segs = [s for s in segments if str(s.get("role")) == "cta" or any(w in _seg_text(s) for w in _CTA_WORDS)]
    if cta_segs:
        quote = _seg_text(cta_segs[-1])[:36]
        current["cta"] = "本片结尾有进房相关表述" + (f"，例如「{quote}…」" if quote else "")
    else:
        current["cta"] = "本片暂未检测到明确的进房引导（进直播间/点关注/预约）"
    return current


def get_glossary_terms(index: Any = None, diagnosis: Optional[Dict[str, Any]] = None,
                       mode: str = "customer") -> Dict[str, Any]:
    """客户可见术语卡数据：定义 + 怎么看 + 本片值解释（可传 index/diagnosis 生成当前值）。"""
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    base = _unwrap_index(index) if index else {}
    current = {}
    try:
        current = _glossary_current(base, diagnosis) if base else {}
    except Exception:  # pragma: no cover - 防御
        current = {}

    def _fill_value(card: Dict[str, Any], computed: str) -> str:
        """渲染 for_value 模板：仅分值类术语套模板；无值→“暂无”；避免“本片 本片”重复。"""
        computed = (computed or "").strip()
        if not computed:
            return ""
        template = str(card.get("for_value") or "")
        cid = str(card.get("id") or "")
        numeric_terms = {"content_power", "score_total", "dei", "dimension_score", "indicator_score"}
        if "{value}" in template and cid in numeric_terms:
            value = computed
            if value.startswith("本片"):
                value = value[3:].strip()
            m = re.search(r"^([0-9.]+\s*/\s*100|[0-9.]+\s*分)", value)
            if m:
                value = m.group(1)
            band = ""
            lm = re.search(r"[SABCD]\s*-\s*[^，。\s]+", computed)
            if lm:
                band = lm.group(0)
            if not band:
                lm2 = re.search(r"(低置信[^，。\s]*)", computed)
                if lm2:
                    band = lm2.group(1)
            try:
                if not band:
                    rendered = template.replace("：{band}", "").replace("{band}", "").strip()
                else:
                    rendered = template.format(value=value, band=band)
                return clean_customer_text(rendered, scope)
            except (KeyError, ValueError, IndexError):
                return computed
        return computed

    terms: List[Dict[str, Any]] = []
    cards = _content_terms()["cards"]
    card_tags = (load_content_rules().get("tags") or {})
    # 计算值映射：内容卡 id / 别名 → 本片值说明
    computed_map = {
        "content_power": current.get("content_score", ""),
        "hook_power": current.get("hook", ""),
        "proof_power": current.get("proof", ""),
        "mechanism_power": current.get("mechanism", ""),
        "cta_power": current.get("cta", ""),
        "tier": current.get("tier", ""),
        "confidence": current.get("confidence", current.get("low_confidence", "")),
        "low_confidence": current.get("low_confidence", ""),
        "transcript": current.get("transcript", ""),
        "timeline_segment": current.get("timeline", ""),
        "keyframe": current.get("keyframe", ""),
        "video_index": current.get("video_index", ""),
        "asr": current.get("asr", ""),
    }
    seen_labels = set()
    for card in cards:
        if not isinstance(card, dict):
            continue
        cid = str(card.get("id") or "")
        label = str(card.get("term") or "")
        if not label or label in seen_labels:
            continue
        seen_labels.add(label)
        computed = computed_map.get(cid, "")
        rendered = _fill_value(card, computed) or ""
        current_value = rendered or "暂无"
        terms.append({
            "id": cid or label,
            "label": clean_customer_text(label, scope),
            "definition": clean_customer_text(card.get("short") or "", scope),
            "how_to_judge": clean_customer_text(card.get("how") or "", scope),
            "for_value": rendered or "暂无",
            "current_value": current_value,
            "current_reading": current_value,
            "aliases": [clean_customer_text(a, scope) for a in (card.get("aliases") or []) if isinstance(a, str)][:6]
                       + _LEGACY_ALIASES.get(cid, []),
            "related": [],
            "level": "basic",
        })
    # 内容卡没有的术语，用内置定义补齐（保证 content_score/hook 等旧 id 可用）
    for idx, term in enumerate(_GLOSSARY_DEFS):
        if term["label"] in seen_labels:
            continue
        computed = current.get(term["id"], "")
        terms.append({
            "id": term["id"],
            "label": clean_customer_text(term["label"], scope),
            "definition": clean_customer_text(term["definition"], scope),
            "how_to_judge": clean_customer_text(term["how_to_judge"], scope),
            "for_value": clean_customer_text(computed, scope) or "暂无",
            "current_value": clean_customer_text(computed, scope) or "暂无",
            "current_reading": clean_customer_text(computed, scope) or "暂无",
            "aliases": [],
            "related": term.get("related") or [],
            "level": "basic",
        })
    version = str(load_content_rules().get("schema_version") or "v3.1")
    return {"ok": True, "mode_scope": scope, "version": version if "v3.1" in version else "v3.1",
            "terms": terms,
            "glossary_ids": [x["id"] for x in terms],
            "generated_by": "material_ai+content" if cards else "material_ai"}


# ---------------------------------------------------------------------------
# 4) chat 上下文：索引摘要
# ---------------------------------------------------------------------------
def build_index_context(index: Any, mode: str = "customer") -> str:
    """把素材索引摘要成一段聊天上下文（客户模式脱敏）。"""
    base = _unwrap_index(index)
    segments = _timeline(base)
    if not segments:
        return ""
    scope = "provider" if str(mode or "").lower() in ("provider", "服务商", "internal") else "customer"
    duration = _duration(base)
    total = len(segments)
    lines: List[str] = []
    name = str(base.get("name") or base.get("video_id") or "当前视频")
    lines.append(f"素材：{name}" + (f"，时长 {_fmt(duration)} 秒" if duration is not None else ""))
    lines.append(f"分段：{total} 段；口播来源：{_source_label(base)}；关键帧：{sum(len(_keyframes(s)) for s in segments)} 张")
    role_names = {"hook": "钩子", "product": "产品", "proof": "证明", "mechanism": "机制", "cta": "进房"}
    for idx, seg in enumerate(segments[:8]):
        start, end = _seg_time(seg)
        role = str(seg.get("role") or _classify_role(seg, idx, total))
        text = _seg_text(seg)
        visual = _visual_summary(seg)
        bits = [f"- {_time_label(start, end)} {role_names.get(role, role)}"]
        if text:
            bits.append("原文「" + text[:44] + ("…」" if len(text) > 44 else "」"))
        if visual:
            bits.append("画面：" + visual[:36])
        if not text and not visual:
            bits.append("该段暂无文本/画面描述")
        lines.append("；".join(bits))
    if total > 8:
        lines.append(f"- …其余 {total - 8} 段略")
    return clean_customer_text("\n".join(lines), scope)


# ---------------------------------------------------------------------------
# Round11：material_ai 选择性建议（无 Key 规则也选择性、去同质化）
# ---------------------------------------------------------------------------
def _ma_norm(text: Any) -> str:
    value = str(text or "")
    value = re.sub(r"[\s\W_]+", "", value, flags=re.UNICODE).lower()
    return re.sub(r"\d+", "", value)


def _ma_similar(a: Any, b: Any) -> bool:
    na, nb = _ma_norm(a), _ma_norm(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    if len(na) >= 6 and len(nb) >= 6 and (na in nb or nb in na):
        return True
    set_a, set_b = set(na), set(nb)
    return len(set_a & set_b) / max(1, len(set_a | set_b)) >= 0.75


def _ma_item_interval(item: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    tr = item.get("time_range") if isinstance(item.get("time_range"), dict) else {}
    return _num(tr.get("start")), _num(tr.get("end"))


def _ma_keep_reason(seg: Dict[str, Any], role: str) -> str:
    visual = _seg_visual(seg)
    if visual.get("summary") or visual.get("action"):
        return "这段已有画面演示/信息，先保持，不必重写"
    if role in ("hook", "cta"):
        return "这段已有明确动作，先保持"
    return "这段与本次优先修改方向重复或已够用，先保持"


def _select_advice_items(items: List[Dict[str, Any]], segments: List[Dict[str, Any]],
                         index: Dict[str, Any], scope: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    total = len(segments)
    target = min(5, max(3, total - 1), total) if total else 0
    role_priority = {"hook": 0, "cta": 1, "mechanism": 2, "proof": 3, "product": 4}
    scored = []
    for item in items:
        role = str(item.get("role") or "product")
        start, end = _ma_item_interval(item)
        scored.append((role_priority.get(role, 9), start or 0, item, role))
    scored.sort(key=lambda x: (x[0], x[1]))
    selected: List[Dict[str, Any]] = []
    selected_ids = set()
    product_n = 0
    for prio, start, item, role in scored:
        if len(selected) >= target:
            break
        if role == "product" and product_n >= 2:
            continue
        if any(_ma_similar(item.get("after"), prev.get("after"))
               or _ma_similar((item.get("visual_fix") or {}).get("action"),
                              (prev.get("visual_fix") or {}).get("action"))
               for prev in selected if prev.get("role") == role):
            continue
        clone = dict(item)
        clone["changed"] = True
        clone["kept"] = False
        selected.append(clone)
        selected_ids.add(id(item))
        if role == "product":
            product_n += 1
    # 不足最低数时从剩余里补（允许近似但避免完全相同）
    if len(selected) < min(3, total):
        for prio, start, item, role in scored:
            if len(selected) >= min(3, target, total):
                break
            if id(item) in selected_ids:
                continue
            if any(_ma_norm(item.get("after")) == _ma_norm(prev.get("after")) for prev in selected):
                continue
            clone = dict(item)
            clone["changed"] = True
            clone["kept"] = False
            selected.append(clone)
            selected_ids.add(id(item))
    selected.sort(key=lambda x: (_ma_item_interval(x)[0] or 0))
    kept = []
    for seg in segments:
        start, end = _seg_time(seg)
        matched = any(abs((_ma_item_interval(item)[0] or -999) - (start or 0)) <= 0.05
                      for item in selected)
        if matched:
            continue
        role = str(seg.get("role") or "")
        kept.append({
            "segment_id": str(seg.get("id") or ""),
            "stage": role if role in ROLE_LABELS else "product",
            "stage_label": ROLE_LABELS.get(role, role),
            "time_range": {"start": start, "end": end, "label": _time_label(start, end)},
            "reason": _ma_keep_reason(seg, role),
            "changed": False, "kept": True,
        })
    changed_n = len(selected)
    kept_n = max(0, total - changed_n)
    message = f"共 {total} 段，建议修改 {changed_n} 段，其余 {kept_n} 段保持"
    summary = {
        "segments_total": total, "changed_n": changed_n, "kept_n": kept_n,
        "changed_coverage_pct": round(sum(max(0.0, (_ma_item_interval(x)[1] or 0) - (_ma_item_interval(x)[0] or 0))
                                          for x in selected) / max(1e-6, _duration(index) or 1) * 100, 1),
        "reviewed_coverage_pct": 100, "message": message,
    }
    return selected, kept, summary
