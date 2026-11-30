# -*- coding: utf-8 -*-
"""LIVEFLOW Quant Studio · content/script/script_engine.py
可照拍脚本生成引擎（Python 标准库版，v1.0.0）

与 JS 版 content/script/script_engine.js 同逻辑、同数据（script_templates.json），
供后端 /api/script/generate 直接 import 调用；前端离线预览用 JS 版。

用法：
    import script_engine
    script = script_engine.generate(brief, options=None)
    script = script_engine.regenerate(brief, {"section": "S3", "seed": 2})
    evaluation = script_engine.evaluate(brief_or_script, options=None)
    normalized = script_engine.normalize_brief(brief)

输入 brief：量表答案（product-survey brief_schema v1 优先，语义同上，宽容归一化）。
输出 script：meta / timeline / shots / materials_checklist / live_cta /
predicted（brief_bridge_spec §1 同构）/ variants / compliance + normalization 等。

规则：
1) 活动确认状态决定是否写数字（仅 confirmed 且详情齐全才写价格/赠品/时间）；
2) 直播中/预告/未定 → live_cta 三分支；
3) 人群问题 → 钩子措辞；素材清单 → 镜头/演示方式（无素材/不露脸/只有手机/不能外拍/不能长测均有替代）；
4) 时长 = 30s 5 段 / 60s 8 段（15/45/90 按比例缩放）；
5) predicted 用冻结内容因子口径（F1-F5 语义）+ K×意图 + 建议库做「拍摄前方向性评估」，不承诺效果。
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

VERSION = "1.0.0"
SCHEMA_VERSION = "1.0.0"
SPEECH_CHARS_PER_SEC = 5.5
V1_THRESHOLDS = {"S": 80.3, "A": 73.2, "B": 67.4, "C": 64.7, "D": 0.0}
GRADE_LABEL = {"S": "S-标杆", "A": "A-优秀", "B": "B-合格", "C": "C-偏弱", "D": "D-待优化"}
FORM_LABEL = {"K1": "利益机制型", "K2": "效果证明型", "K3": "教程演示型", "K4": "剧情/情绪型",
              "K5": "真人种草型", "K6": "无口播纯画面型"}
INTENT_LABEL = {"A": "强进房", "B1": "弱进房-挂车", "B2": "弱进房-搜索橱窗"}
GOAL_LABEL = {"enter_room": "进房", "add_cart": "挂车", "preheat": "预告"}
LIVE_LABEL = {"live": "直播中", "scheduled": "预告", "undetermined": "未定", "none": "不直播/只挂车"}
ACTIVITY_LABEL = {"confirmed": "已确认", "undetermined": "未确认", "none": "无活动"}

_DATA_CACHE: Optional[Dict[str, Any]] = None
_TEMPLATES_PATH = Path(__file__).resolve().with_name("script_templates.json")


# ---------------------------------------------------------------- 基础工具
def _is_arr(x: Any) -> bool:
    return isinstance(x, (list, tuple))


def _is_obj(x: Any) -> bool:
    return isinstance(x, dict)


def str_(x: Any) -> str:
    return "" if x is None else str(x)


def trim(x: Any) -> str:
    return str_(x).strip()


def num(x: Any) -> Optional[float]:
    try:
        if isinstance(x, bool):
            return None
        n = float(x)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def first_defined(*vals: Any) -> Any:
    for v in vals:
        if v is not None and v != "":
            return v
    return None


def clamp(v: float, a: float, b: float) -> float:
    return min(b, max(a, v))


def js_round(v: float) -> int:
    """JS Math.round：正数 .5 向上。"""
    return int(math.floor(v + 0.5)) if v >= 0 else -int(math.floor(-v + 0.5))


def round1(v: float) -> float:
    return js_round(v * 10) / 10.0


def round2(v: float) -> float:
    return js_round(v * 100) / 100.0


def uniq(xs: Any) -> List[Any]:
    seen, out = set(), []
    for x in (xs or []):
        k = str_(x)
        if k and k not in seen:
            seen.add(k)
            out.append(x)
    return out


def char_len(s: Any) -> int:
    return len(str_(s))


def as_array(x: Any) -> List[Any]:
    if x is None or x == "":
        return []
    if _is_arr(x):
        return [v for v in x if v is not None and trim(v) != ""]
    if _is_obj(x):
        return [k for k, v in x.items() if v]
    return [p.strip() for p in re.split(r"[、,，;；/|]", str_(x)) if p.strip()]


def fnv1a(s: Any) -> int:
    h = 0x811C9DC5
    for ch in str_(s):
        h ^= ord(ch) & 0xFFFF
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def hash_hex(s: Any) -> str:
    return format(fnv1a(s), "08x")


def now_iso(opts: Optional[Dict[str, Any]]) -> str:
    if opts and opts.get("now"):
        return str_(opts.get("now"))
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def fmt_sec(v: Any) -> str:
    n = num(v)
    if n is None:
        return "0"
    r = js_round(n * 10) / 10.0
    return str(int(r)) if abs(r - int(r)) < 1e-9 else str(r)


def time_label(a: float, b: float) -> str:
    return fmt_sec(a) + "-" + fmt_sec(b) + "s"


_CJK_PUNCT = "，。；！？"


def clean_text(text: Any) -> str:
    s = str_(text)
    s = re.sub(r"\{[A-Za-z_][A-Za-z0-9_]*\}", "", s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"[，,]{2,}", "，", s)
    s = re.sub(r"([，。；！？])\1+", r"\1", s)
    s = re.sub(r"[，；、]+([。！？])", r"\1", s)
    s = re.sub(r"^[，。；、\s]+", "", s)
    s = re.sub(r"(——)[，。；、]+", r"\1", s)
    s = re.sub(r"[，；、]+$", "。", s)
    s = re.sub(r"——$", "。", s)
    return s.strip()


def split_clauses(text: Any) -> List[str]:
    out, cur = [], ""
    for ch in str_(text):
        cur += ch
        if ch in _CJK_PUNCT or ch == "—":
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return [c for c in out if c.strip()]


def fit_text(text: Any, budget: int) -> Dict[str, Any]:
    s = clean_text(text)
    if not s or budget <= 0:
        return {"text": "", "trimmed": False}
    if char_len(s) <= budget:
        return {"text": s, "trimmed": False}
    out = ""
    for clause in split_clauses(s):
        cand = out + clause
        if char_len(cand) <= budget:
            out = cand
        else:
            break
    if not out:
        out = "".join(list(s)[: max(4, budget - 1)])
    out = clean_text(out)
    out = re.sub(r"[—\-]+$", "。", out)
    if not re.search(r"[。！？]$", out):
        out = re.sub(r"[，；、—]+$", "", out) + "。"
    return {"text": out, "trimmed": True}


def fill_slots(text: Any, ctx: Dict[str, Any]) -> str:
    def _repl(m: re.Match) -> str:
        v = ctx.get(m.group(1))
        return "" if v is None else str_(v)
    return clean_text(re.sub(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", _repl, str_(text)))


def sub(text: Any, ctx: Dict[str, Any]) -> str:
    return fill_slots(text, ctx)


def _data() -> Dict[str, Any]:
    global _DATA_CACHE
    if _DATA_CACHE is None:
        with open(_TEMPLATES_PATH, "r", encoding="utf-8") as f:
            _DATA_CACHE = json.load(f)
    if not _DATA_CACHE.get("templates"):
        raise RuntimeError("script_templates.json 未加载或为空：" + str(_TEMPLATES_PATH))
    return _DATA_CACHE


def template_count() -> int:
    return len(_data()["templates"])


# ==========================================================================
# 一、brief 归一化
# ==========================================================================
CATEGORY_ALIASES = {
    "foundation": ["foundation", "粉底液", "粉底", "liquidfoundation", "liquid_foundation", "concealer", "遮瑕", "base_makeup"],
    "cushion": ["cushion", "气垫", "气垫bb", "气垫粉底"],
    "powder": ["powder", "散粉", "蜜粉", "定妆粉", "settingpowder"],
    "primer": ["primer", "妆前", "妆前乳", "隔离", "隔离霜", "makeupprimer"],
}
MATERIAL_ALIASES = {
    "product": ["product", "product_shot", "产品", "产品图", "实物", "正装", "样品", "包装", "空瓶", "empty_bottle"],
    "hand": ["hand", "手部", "上手", "试色", "手背", "hand_demo"],
    "face": ["face", "face_demo", "真人", "出镜", "上脸", "自拍", "露脸", "半脸"],
    "before_after": ["before_after", "beforeafter", "前后", "对比", "左右脸"],
    "test": ["test", "wear_test", "实测", "测试", "持妆", "防水", "刮蹭", "实验"],
    "ingredient": ["ingredient", "成分", "资料", "官方", "成分表"],
    "shade": ["shade", "swatch", "色号", "试色卡", "色卡", "色板"],
    "video": ["video", "视频", "片段", "旧素材", "直播片段", "成品"],
    "none": ["none", "暂无", "没有", "无", "都没", "零素材"],
}


def norm_key(x: Any) -> str:
    return re.sub(r"[\s_\-]", "", trim(x).lower())


def norm_category(value: Any) -> Optional[str]:
    k = norm_key(value)
    if not k:
        return None
    for cat, aliases in CATEGORY_ALIASES.items():
        for a in aliases:
            n = norm_key(a)
            if n == k or n in k:
                return cat
    return None


def infer_category_from_name(name: Any) -> Optional[str]:
    s = str_(name)
    if "气垫" in s:
        return "cushion"
    if re.search(r"散粉|蜜粉|定妆粉", s):
        return "powder"
    if re.search(r"妆前|隔离", s):
        return "primer"
    if re.search(r"粉底|遮瑕", s):
        return "foundation"
    return None


def norm_materials(items: Any) -> List[str]:
    out: List[str] = []
    for item in as_array(items):
        k = norm_key(item)
        found = None
        for mk, aliases in MATERIAL_ALIASES.items():
            if found:
                break
            for a in aliases:
                n = norm_key(a)
                if n == k or n in k:
                    found = mk
                    break
        if found:
            out.append(found)
    return uniq(out)


def norm_bool(x: Any) -> Optional[bool]:
    if isinstance(x, bool):
        return x
    k = norm_key(x)
    if not k:
        return None
    if k in ("true", "1", "yes", "y", "是", "有", "出镜", "露脸", "可以", "face"):
        return True
    if k in ("false", "0", "no", "n", "否", "没有", "不露脸", "不出镜", "不可以", "no_face", "noface"):
        return False
    return None


def norm_activity_mode(x: Any) -> Optional[str]:
    k = norm_key(x)
    if not k:
        return None
    if k == "true" or re.search(r"确认|已定|确定|有活动|有优惠|confirmed|yes", k):
        return "confirmed"
    if re.search(r"未定|未确认|待定|不确定|暂未|draft|草稿|undetermined|unknown", k):
        return "undetermined"
    if k == "false" or re.search(r"无活动|没有活动|暂无活动|none|no_activity", k):
        return "none"
    return None


def norm_live_status(x: Any) -> Optional[str]:
    k = norm_key(x)
    if not k:
        return None
    if re.search(r"直播中|正在播|开播中|live|live_now", k):
        return "live"
    if re.search(r"预告|预约|即将|待开播|scheduled|preview|upcoming", k):
        return "scheduled"
    if re.search(r"未定|不确定|unknown|undetermined", k):
        return "undetermined"
    if re.search(r"不直播|没有直播|只挂车|挂车|none|add_cart", k):
        return "none"
    return None


def _module_from(raw: Dict[str, Any], answers: Dict[str, Any], keys: List[str]) -> Dict[str, Any]:
    for k in keys:
        if _is_obj(raw.get(k)):
            return raw[k]
        if _is_obj(answers.get(k)):
            return answers[k]
        alt = "M" + re.sub(r"^m", "", k)
        if _is_obj(raw.get(alt)):
            return raw[alt]
    for k in keys:
        vv = first_defined(raw.get(k), answers.get(k))
        if vv is not None and not _is_obj(vv) and not _is_arr(vv):
            return {"value": vv}
    return {}


def _pick_from(mod: Dict[str, Any], obj_keys: List[str]) -> Any:
    for k in obj_keys:
        v = mod.get(k)
        if v is not None and v != "":
            return v
    return None



HIGHLIGHT_LABELS = {
    "bundle": "套装/拍一发多", "gift": "赠品", "price": "价格", "discount": "优惠",
    "limited": "限时", "trial": "试用装", "sample": "小样", "exclusive": "直播间专属",
    "free_shipping": "包邮",
}


def parse_activity_text(text: Any) -> Dict[str, Any]:
    """解析 m5_activity.details 自由文本（survey brief_schema 允许字符串细节）。"""
    s = trim(text)
    out = {"price": "", "origin_price": "", "gifts": [], "time": "", "limits": "",
           "emphasis": "", "highlights": []}
    if not s:
        return out
    m = re.search(r"(?:直播价|到手价|活动价|直播间价|秒杀价|价格|只要|仅需|拍下)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(元|块)?", s)
    if m:
        out["price"] = m.group(1) + " " + (m.group(2) or "元")
    om = re.search(r"(?:原价|平时|日常价|专柜价|划线价)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(元|块)?", s)
    if om:
        out["origin_price"] = om.group(1) + " " + (om.group(2) or "元")
    for gm in re.finditer(r"送([^，。；,;!！?？]+)", s):
        g = re.sub(r"^(再|还|额外)", "", trim(gm.group(1)))
        if g and g not in out["gifts"]:
            out["gifts"].append(g)
    pm = re.search(r"拍一发([一二三四五六七八九十两\d]+)", s)
    if pm:
        out["emphasis"] = "拍一发" + pm.group(1)
        out["highlights"].append("套装/拍一发多")
    tm = re.search(r"((?:今晚|今天|明晚|明天|后天|周[一二三四五六日天])(?:\s*\d{1,2}\s*[:：]\s*\d{2})?\s*[^，。；]*(?:开播|直播|截止|结束)?)", s)
    if tm:
        out["time"] = trim(tm.group(1))
    lm = re.search(r"((?:前\s*\d+\s*名|每人限|限购|仅限|库存|只到|截至)[^，。；]*)", s)
    if lm:
        out["limits"] = trim(lm.group(1))
    if out["price"]:
        out["highlights"].append("价格")
    if out["gifts"]:
        out["highlights"].append("赠品")
    if out["time"]:
        out["highlights"].append("限时")
    out["highlights"] = uniq(out["highlights"])
    return out


def normalize_brief(raw_brief: Any, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    raw = raw_brief if _is_obj(raw_brief) else {}
    opts = options or {}
    answers = raw.get("answers") if _is_obj(raw.get("answers")) else {}
    facts = raw.get("facts") if _is_obj(raw.get("facts")) else {}
    defaults: List[str] = []
    for x in as_array(raw.get("defaulted")):
        if trim(x) and trim(x) not in defaults:
            defaults.append(trim(x))
    issues: List[str] = []

    def use_default(label: str, issue: Optional[str] = None) -> None:
        if label and label not in defaults:
            defaults.append(label)
        if issue and issue not in issues:
            issues.append(issue)

    m1 = _module_from(raw, answers, ["m1_product", "m1", "M1"])
    m2 = _module_from(raw, answers, ["m2_audience", "m2", "M2"])
    m3 = _module_from(raw, answers, ["m3_selling_point", "m3", "M3"])
    m4 = _module_from(raw, answers, ["m4_materials", "m4", "M4"])
    m5 = _module_from(raw, answers, ["m5_activity", "m5", "M5"])
    m6 = _module_from(raw, answers, ["m6_live", "m6", "M6"])
    m7 = _module_from(raw, answers, ["m7_shooting", "m7", "M7"])
    m8 = _module_from(raw, answers, ["m8_other", "m8", "M8"])

    # M1
    cat_raw = first_defined(
        raw.get("category"), raw.get("category_id"), raw.get("product_category"),
        _pick_from(m1, ["category", "category_id", "product_category", "cat"]),
        (facts.get("product") or {}).get("category") if _is_obj(facts.get("product")) else None,
        m1.get("value"),
    )
    category_id = norm_category(cat_raw)
    product_name = trim(first_defined(
        raw.get("product_name"), raw.get("product"), raw.get("productName"),
        _pick_from(m1, ["product_name", "name", "productName", "title"]),
    ))
    if not category_id:
        category_id = infer_category_from_name(product_name)
    if not category_id and _is_obj(facts.get("product")):
        category_id = norm_category(facts["product"].get("category"))
    if not category_id:
        category_id = "foundation"
        use_default("品类默认=粉底液", "brief 未给出品类，按粉底液生成，发布前请核对。")
    categories = _data()["categories"]
    category = categories[category_id]
    spec = trim(first_defined(raw.get("spec"), _pick_from(m1, ["spec", "specification", "size", "volume"])))
    shade = trim(first_defined(raw.get("shade"), raw.get("color"),
                               _pick_from(m1, ["shade", "color", "color_no", "colorNo", "spec_label"])))
    if not shade and spec:
        shade = spec
    brand = trim(first_defined(raw.get("brand"), _pick_from(m1, ["brand", "brand_name"])))
    if not product_name:
        use_default("产品名默认=“这款" + category["label"] + "”",
                    "brief 未给出产品名，脚本用“这款" + category["label"] + "”代称。")

    # M2
    aud_mode_raw = norm_key(first_defined(raw.get("audience_mode"),
                                         _pick_from(m2, ["mode", "audience_mode", "audience_type", "type"])))
    aud_mode = "specific" if re.search(r"specific|特定|新|目标|custom", aud_mode_raw) else "existing"
    segment = trim(first_defined(
        raw.get("audience_segment"), raw.get("segment"),
        _pick_from(m2, ["segment", "audience", "audience_label", "label", "custom_audience", "persona", "persona_label"]),
    ))
    if not segment and _is_obj(m2.get("specific")):
        segment = trim(m2["specific"].get("label") or m2["specific"].get("audience") or "")
    if re.fullmatch(r"[A-Z_]+", segment or "") and len(segment) > 1:
        segment = ""
    problem = trim(first_defined(
        raw.get("problem"), raw.get("audience_problem"),
        _pick_from(m2, ["problem", "pain", "main_problem", "issue", "problem_label"]),
        (facts.get("audience") or {}).get("problem") if _is_obj(facts.get("audience")) else None,
    ))
    scene = trim(first_defined(raw.get("scene"), _pick_from(m2, ["scene", "usage_scene", "occasion", "scene_hint"])))
    if not segment:
        segment = "姐妹们"
        use_default("人群称呼默认=“姐妹们”", "brief 未给出具体人群，钩子用通用称呼，建议补充目标人群。")
    if not problem:
        problem = category["pain"]
        use_default("人群问题默认=“" + category["pain"] + "”", "brief 未给出具体问题，钩子用品类通用痛点。")
    if not scene:
        scene = category["scene"]

    # M3
    points = as_array(first_defined(
        raw.get("selling_points"), raw.get("points"),
        _pick_from(m3, ["points", "selling_points", "point", "core_points", "recommend_points", "point_labels"]),
    ))[:3]
    point = trim(first_defined(raw.get("selling_point"), raw.get("point"),
                               points[0] if points else None,
                               _pick_from(m3, ["focus"]), category["point"]))
    if not points:
        if point:
            points = [point]
        use_default("卖点默认=“" + point + "”", "brief 未给出卖点，默认用品类通用卖点。")
    concern = trim(first_defined(raw.get("concern"), _pick_from(m3, ["concern", "worry", "objection", "question"])))
    if not concern:
        cl = as_array(_pick_from(m3, ["concerns", "concern_labels"]))
        concern = trim(cl[0]) if cl else ""

    # M4
    items_raw = first_defined(
        raw.get("materials"), raw.get("material_items"),
        _pick_from(m4, ["items", "materials", "selected", "available", "types", "demo_actions"]),
    )
    material_items = norm_materials(items_raw)
    materials_none = norm_bool(first_defined(raw.get("materials_none"),
                                            _pick_from(m4, ["none", "no_materials", "has_none"]))) is True
    if not materials_none and "none" in material_items:
        materials_none = True
    if materials_none:
        material_items = [x for x in material_items if x != "none"]
        use_default("素材=暂无（改用替代拍法）", "brief 表示暂无素材，脚本按替代拍法生成。")
    if materials_none:
        materials_level = "none"
    elif len(material_items) >= 3:
        materials_level = "rich"
    elif material_items:
        materials_level = "some"
    else:
        materials_level = "unknown"
    if materials_level == "unknown":
        use_default("素材未说明（按“只有手机+产品”可拍方案生成）", "brief 未说明素材，按手机+产品可拍方案生成。")

    # M5
    act_mode_raw = first_defined(
        raw.get("activity_status"), raw.get("activity_mode"),
        _pick_from(m5, ["mode", "status", "activity_status", "has_activity"]),
        "confirmed" if m5.get("confirmed") is True else None,
    )
    act_mode = norm_activity_mode(act_mode_raw)
    details_raw = first_defined(_pick_from(m5, ["details", "detail", "activity_detail"]), {})
    details_text = ""
    if not _is_obj(details_raw) and not _is_arr(details_raw):
        details_text = trim(details_raw)
        details_raw = {}
    elif not _is_obj(details_raw):
        details_raw = {}
    parsed_act = parse_activity_text(details_text) if details_text else None
    price = trim(first_defined(details_raw.get("price"), details_raw.get("price_label"),
                               m5.get("price"), raw.get("price")))
    origin_price = trim(first_defined(details_raw.get("origin_price"), details_raw.get("origin_price_label"),
                                     m5.get("origin_price"), raw.get("origin_price")))
    gifts = as_array(first_defined(details_raw.get("gifts"), details_raw.get("gift"),
                                   m5.get("gifts"), raw.get("gifts")))
    act_time = trim(first_defined(details_raw.get("time"), details_raw.get("time_label"),
                                 m5.get("time"), raw.get("activity_time")))
    limits = trim(first_defined(details_raw.get("limits"), details_raw.get("limit"),
                                m5.get("limits"), m5.get("limit"), raw.get("limits")))
    highlights = [HIGHLIGHT_LABELS.get(norm_key(x)) or trim(x) for x in as_array(first_defined(
        m5.get("highlights"), m5.get("highlights_labels"),
        m5.get("benefits"), raw.get("activity_highlights")))]
    highlights = [x for x in highlights if x]
    emphasis = trim(first_defined(m5.get("emphasis"), m5.get("main_benefit"), raw.get("emphasis")))
    if parsed_act:
        price = price or parsed_act["price"]
        origin_price = origin_price or parsed_act["origin_price"]
        gifts = gifts if gifts else parsed_act["gifts"]
        act_time = act_time or parsed_act["time"]
        limits = limits or parsed_act["limits"]
        if not emphasis:
            emphasis = parsed_act["emphasis"]
        if not highlights:
            highlights = parsed_act["highlights"]
    if not act_mode:
        act_mode = "undetermined"
        use_default("活动确认状态默认=未确认（不写价格/赠品/时间数字）",
                    "brief 未给出活动确认状态，脚本按无数字版生成。")
    if m5.get("number_allowed") is False and act_mode == "confirmed":
        act_mode = "undetermined"
        use_default("活动 number_allowed=false（不写数字）")
    if m5.get("confirmed") is False and act_mode == "confirmed":
        act_mode = "undetermined"
    force_activity = first_defined(opts.get("activity_mode"), "undetermined" if opts.get("no_activity") else None)
    if force_activity:
        fm = norm_activity_mode(force_activity)
        if fm:
            act_mode = fm
            if fm != "confirmed":
                use_default("options 指定活动未确认（无数字版）")
    activity_confirmed = act_mode == "confirmed"
    if activity_confirmed and not price and not gifts and not act_time:
        issues.append("活动已确认但缺少价格/赠品/时间细节：脚本按“无数字机制”生成，发布前请补充确认。")
    if act_mode != "confirmed":
        price, origin_price, gifts, act_time, limits = "", "", [], "", ""
    if act_mode == "none":
        highlights = []
    if act_mode == "confirmed" and not emphasis and highlights:
        emphasis = trim(highlights[0])
    if act_mode == "confirmed" and not highlights:
        if price:
            highlights.append("价格")
        if gifts:
            highlights.append("赠品")
        if act_time:
            highlights.append("限时")

    # M6
    live_status = norm_live_status(first_defined(
        raw.get("live_status"), raw.get("live"),
        _pick_from(m6, ["status", "mode", "live_status", "state"]),
        _pick_from(m6, ["cta_mode"]),
    ))
    live_time = trim(first_defined(
        raw.get("start_time"), raw.get("live_time"),
        _pick_from(m6, ["start_time", "time", "live_time", "start"]),
    ))
    live_special = trim(first_defined(raw.get("live_special"),
                                      _pick_from(m6, ["special", "note", "arrangement", "exclusive"])))
    if not live_status:
        live_status = "undetermined"
        use_default("直播状态默认=未定（CTA 用未定通用话术）", "brief 未给出直播衔接状态，CTA 用未定通用话术。")
    if live_status == "scheduled" and not live_time:
        issues.append("直播状态=预告但未给开播时间：CTA 用“点关注+预约”通用话术，发布前请补时间。")
    if opts.get("live_status"):
        ls = norm_live_status(opts["live_status"])
        if ls:
            live_status = ls

    # M7
    on_camera_raw = first_defined(
        raw.get("on_camera"), raw.get("face"),
        _pick_from(m7, ["on_camera", "face", "appear", "camera_face", "face_mode"]),
    )
    on_camera = norm_bool(on_camera_raw)
    if on_camera is None:
        on_camera = True
        use_default("默认真人出镜", "brief 未说明拍摄条件，默认真人出镜（不露脸版可在变体切换）。")
    restrictions = as_array(first_defined(raw.get("restrictions"), raw.get("shooting_limits"),
                                          _pick_from(m7, ["restrictions", "limits", "limitations",
                                                          "constraints", "constraint_labels"])))
    props = as_array(first_defined(raw.get("props"), _pick_from(m7, ["props", "tools", "equipment"])))
    location = trim(first_defined(raw.get("location"), _pick_from(m7, ["location", "place", "venue"])))
    presentation = trim(first_defined(raw.get("presentation"), _pick_from(m7, ["presentation", "presentation_label"])))
    restriction_text = " ".join(str_(x) for x in restrictions) + " " + str_(location) + " " + \
        " ".join(str_(x) for x in props) + " " + presentation
    no_face = (on_camera is False or
               re.search(r"不露脸|不出镜|不拍脸|只拍手|face_no|product_only|hands|textcard", restriction_text) is not None)
    phone_only = (re.search(r"只有手机|一部手机|单手机|没有设备|无设备|phone", restriction_text) is not None
                  or bool(opts.get("materials_limited")))
    no_outdoor = re.search(r"不能外拍|不外拍|不能出去|室内拍|只能室内|venue_home|venue_fixed", restriction_text) is not None
    short_test = re.search(r"不能长时间|没时间测试|不能测太久|时间紧|不能长测|time_short", restriction_text) is not None
    reuse_flag = (re.search(r"沿用上次|复用|reuse_last", restriction_text) is not None
                  or norm_bool(_pick_from(m7, ["reuse_last"])) is True)
    no_material = materials_none or bool(opts.get("materials_limited"))
    if opts.get("no_face"):
        no_face = True
        use_default("options 指定不露脸版")
    if no_face:
        on_camera = False
    has_face = bool(on_camera) and not opts.get("no_face") and not no_face
    has_shade = bool(shade) and shade != category["label"]
    has_ingredient = "ingredient" in material_items
    has_existing_video = "video" in material_items or bool(reuse_flag)
    can_long_test = not short_test

    # M8
    duration_raw = first_defined(
        raw.get("duration"), raw.get("duration_pref"), raw.get("duration_seconds"),
        _pick_from(m8, ["duration", "duration_pref", "length"]),
        (raw.get("limits") or {}).get("duration", {}).get("seconds") if _is_obj(raw.get("limits")) and _is_obj((raw.get("limits") or {}).get("duration")) else None,
        (facts.get("prefs") or {}).get("duration") if _is_obj(facts.get("prefs")) else None,
    )
    duration = None
    if duration_raw is not None:
        dk = norm_key(duration_raw)
        digits = re.sub(r"[^0-9.]", "", str_(duration_raw))
        dn = num(digits)
        if dn is not None and 10 <= dn <= 180:
            duration = js_round(dn)
        elif "60" in dk:
            duration = 60
        elif "30" in dk:
            duration = 30
    if not duration:
        duration = 60 if (activity_confirmed and materials_level == "rich" and len(points) >= 2) else 30
        use_default("时长默认=" + str(duration) + "s（brief 未指定或选“自动”）",
                    "brief 未指定时长，默认 " + str(duration) + " 秒版。")
    if duration not in (15, 30, 45, 60, 90):
        duration = 30 if duration < 45 else 60
    opt_dur = num(opts.get("duration"))
    if opt_dur is not None and int(opt_dur) in (15, 30, 45, 60, 90):
        duration = int(opt_dur)
    elif opts.get("duration") == "auto":
        duration = 60 if (activity_confirmed and materials_level == "rich" and len(points) >= 2) else 30
    style = trim(first_defined(raw.get("style"), raw.get("content_style"), raw.get("style_pref"),
                               _pick_from(m8, ["style", "tone", "content_style", "form", "style_label"])))
    must_include = as_array(first_defined(raw.get("must_include"), raw.get("must"),
                                          _pick_from(m8, ["must_include", "must", "required_content"])))
    never_include = as_array(first_defined(raw.get("never_include"), raw.get("never"), raw.get("must_not"),
                                           _pick_from(m8, ["never_include", "never", "forbidden_content"])))

    # 目标 / 形态 / 意图
    goal_raw = first_defined(opts.get("goal"), raw.get("goal"), raw.get("target"),
                             _pick_from(m6, ["goal"]), _pick_from(m8, ["goal"]))
    gk = norm_key(goal_raw)
    goal = None
    if re.search(r"add_cart|挂车|小黄车|商品卡|下单", gk):
        goal = "add_cart"
    elif re.search(r"preheat|预告|预热|预约", gk):
        goal = "preheat"
    elif re.search(r"enter_room|进房|进直播间|直播", gk):
        goal = "enter_room"
    if not goal:
        goal = "add_cart" if live_status == "none" else "enter_room"
    if not goal_raw:
        use_default("目标默认=" + GOAL_LABEL[goal] + "（brief 未指定，按直播状态推断）")

    form_raw = first_defined(opts.get("content_form"), opts.get("form"),
                             raw.get("content_form"), raw.get("archetype"),
                             _pick_from(m8, ["form", "archetype"]))
    form = norm_form(form_raw) if form_raw else None
    form_scores = score_forms(style, material_items, activity_confirmed, has_face,
                              materials_level, highlights, goal, category_id)
    if not form:
        form = top_form(form_scores)
        use_default("内容形态默认=" + form + " " + FORM_LABEL[form] + "（按风格/素材/活动推断）")

    intent_raw = first_defined(opts.get("intent"), raw.get("intent"))
    intent = norm_intent(intent_raw) if intent_raw else None
    if not intent:
        if goal == "add_cart":
            intent = "B2" if re.search(r"搜索|橱窗|search|window", norm_key(style)) else "B1"
        elif goal == "preheat":
            intent = "A"
        elif live_status in ("live", "scheduled"):
            intent = "A"
        elif act_mode == "none":
            intent = "B2"
        else:
            intent = "B1"
        use_default("导流意图默认=" + intent + " " + INTENT_LABEL[intent] + "（按目标/直播状态推断）")

    return {
        "category": {"id": category["id"], "label": category["label"], "pain": category["pain"],
                     "point": category["point"], "scene": category["scene"]},
        "product": {"name": product_name, "brand": brand, "spec": spec, "shade": shade},
        "audience": {"mode": aud_mode, "segment": segment, "problem": problem, "scene": scene,
                     "summary": segment + "·" + problem},
        "selling_points": points, "point": point, "concern": concern,
        "materials": {"items": material_items, "none": materials_none, "level": materials_level},
        "activity": {"mode": act_mode, "confirmed": activity_confirmed, "highlights": highlights,
                     "emphasis": emphasis,
                     "details": {"price": price, "origin_price": origin_price, "gifts": gifts,
                                 "time": act_time, "limits": limits}},
        "live": {"status": live_status, "start_time": live_time, "special": live_special},
        "shooting": {"on_camera": on_camera, "face": has_face, "location": location, "props": props,
                     "restrictions": restrictions, "can_long_test": can_long_test,
                     "has_ingredient": has_ingredient, "has_existing_video": has_existing_video,
                     "has_shade": has_shade},
        "duration": duration, "duration_source": "default" if duration_raw is None else "brief",
        "style": style, "goal": goal, "form": form, "intent": intent,
        "must_include": must_include, "never_include": never_include,
        "constraints": {"no_face": no_face, "phone_only": phone_only, "no_outdoor": no_outdoor,
                        "short_test": short_test, "no_material": no_material,
                        "no_activity": not activity_confirmed},
        "form_scores": form_scores, "raw": raw,
        "defaults_applied": defaults, "issues": issues,
    }


def norm_form(x: Any) -> Optional[str]:
    s = norm_key(x).upper()
    if re.fullmatch(r"K[1-6]", s):
        return s
    if "K1" in s or re.search(r"机制|优惠|利益", s):
        return "K1"
    if "K2" in s or re.search(r"证明|效果|测评|review|compare|对比", s):
        return "K2"
    if "K3" in s or re.search(r"教程|演示|教学|lecture", s):
        return "K3"
    if "K4" in s or re.search(r"剧情|情绪|故事|story", s):
        return "K4"
    if "K5" in s or re.search(r"种草|真人|分享|vlog|friend", s):
        return "K5"
    if "K6" in s or re.search(r"纯画面|无口播|字幕", s):
        return "K6"
    return None


def norm_intent(x: Any) -> Optional[str]:
    s = norm_key(x).upper()
    if s in ("A", "B1", "B2"):
        return s
    if "强进房" in s:
        return "A"
    if "挂车" in s:
        return "B1"
    if re.search(r"橱窗|搜索", s):
        return "B2"
    return None


def score_forms(style: Any, material_items: List[str], activity_confirmed: bool, has_face: bool,
                materials_level: str, highlights: List[Any], goal: str, category_id: str) -> Dict[str, float]:
    s = norm_key(style)
    scores = {"K1": 0.5, "K2": 1.0, "K3": 0.5, "K4": 0.4, "K5": 0.6, "K6": 0.4}

    def bump(k: str, v: float) -> None:
        scores[k] += v
    if re.search(r"机制|优惠|福利|大促|价格|赠品|利益|促销", s):
        bump("K1", 4)
    if re.search(r"测评|对比|实测|效果|实验|证明|review|compare", s):
        bump("K2", 4)
    if re.search(r"教程|教学|步骤|干货|怎么用|上妆手法|lecture", s):
        bump("K3", 4)
    if re.search(r"剧情|情绪|故事|情景|段子|story", s):
        bump("K4", 3)
    if re.search(r"种草|自用|分享|真人|vlog|日常|friend", s):
        bump("K5", 3)
    if re.search(r"纯画面|无口播|字幕|bgm", s):
        bump("K6", 4)
    if activity_confirmed and len(highlights) >= 2:
        bump("K1", 2)
    if "before_after" in material_items or "test" in material_items:
        bump("K2", 2.5)
    if "ingredient" in material_items:
        bump("K2", 0.8)
    if not material_items or materials_level == "none":
        bump("K6", 0.5)
    if has_face:
        bump("K5", 1)
    if goal == "add_cart":
        bump("K1", 0.6)
    if goal == "preheat":
        bump("K1", 0.4)
    if category_id in ("powder", "primer"):
        bump("K3", 0.4)
    return scores


def top_form(scores: Dict[str, float]) -> str:
    best, best_v = "K2", -1.0
    for k in ("K1", "K2", "K3", "K4", "K5", "K6"):
        if scores[k] > best_v:
            best_v, best = scores[k], k
    return best


def class_candidates(scores: Dict[str, float]) -> List[Dict[str, Any]]:
    keys = ["K1", "K2", "K3", "K4", "K5", "K6"]
    mx = max(scores[k] for k in keys)
    exps = {k: math.exp((scores[k] - mx) * 1.1) for k in keys}
    total = sum(exps.values())
    out = [{"K": k, "prob": round2(exps[k] / total)} for k in keys]
    out.sort(key=lambda x: -x["prob"])
    return out[:4]


# ==========================================================================
# 二、模板匹配
# ==========================================================================
def active_tags(b: Dict[str, Any], opts: Dict[str, Any]) -> List[str]:
    tags = []
    c = b["constraints"]
    if c["no_face"]:
        tags.append("no_face")
    if c["no_material"]:
        tags.append("no_material")
    if c["phone_only"]:
        tags.append("phone_only")
    if c["no_outdoor"]:
        tags.append("no_outdoor")
    if c["short_test"]:
        tags.append("short_test")
    if not b["activity"]["confirmed"]:
        tags.append("no_activity")
    if b["live"]["status"] == "live":
        tags.append("live")
    if b["live"]["status"] == "scheduled":
        tags.append("preheat")
    if b["live"]["status"] == "undetermined":
        tags.append("undetermined")
    return tags


def template_compatible(t: Dict[str, Any], b: Dict[str, Any], tags: List[str]) -> bool:
    if t["forms"][0] != "*" and b["form"] not in t["forms"]:
        return False
    if t["intents"][0] != "*" and b["intent"] not in t["intents"]:
        return False
    if t["goals"][0] != "*" and b["goal"] not in t["goals"]:
        return False
    if t["categories"][0] != "*" and b["category"]["id"] not in t["categories"]:
        return False
    if t["numeric"] and not b["activity"]["confirmed"]:
        return False
    d = b["activity"]["details"]
    for need in t["needs"]:
        if need in ("face", "self_use") and not b["shooting"]["face"]:
            return False
        if need == "price" and not (b["activity"]["confirmed"] and d["price"]):
            return False
        if need == "origin_price" and not (b["activity"]["confirmed"] and d["origin_price"]):
            return False
        if need == "gift" and not (b["activity"]["confirmed"] and d["gifts"]):
            return False
        if need == "time" and not (b["activity"]["confirmed"] and d["time"]):
            return False
        if need == "limit" and not (b["activity"]["confirmed"] and d["limits"]):
            return False
        if need == "shade" and not b["shooting"]["has_shade"]:
            return False
        if need == "ingredient" and not b["shooting"]["has_ingredient"]:
            return False
        if need == "transcript" and not b["shooting"]["has_existing_video"]:
            return False
        if need == "outdoor" and b["constraints"]["no_outdoor"]:
            return False
        if need == "studio" and b["constraints"]["phone_only"]:
            return False
        if need == "long_test" and not b["shooting"]["can_long_test"]:
            return False
    for avoid in t["avoids"]:
        if avoid in tags:
            return False
    return True


def score_template(t: Dict[str, Any], b: Dict[str, Any], tags: List[str], seg: Dict[str, Any],
                   slot_idx: int, seed: Any) -> Dict[str, Any]:
    score = t["priority"] * 10 + t["strength"] * 6
    score += 2 if t["forms"][0] == "*" else 6
    if t["categories"][0] != "*":
        score += 5
    if t["goals"][0] != "*":
        score += 4
    if b["materials"]["level"] == "none" and t["simple"]:
        score += 9
    if b["materials"]["level"] == "none" and t["needs"]:
        score -= len(t["needs"]) * 3
    c = b["constraints"]
    if c["no_face"] and "no_face_safe" in t["tags"]:
        score += 6
    if c["phone_only"] and "phone_safe" in t["tags"]:
        score += 6
    if c["no_material"] and "no_material_safe" in t["tags"]:
        score += 6
    if c["short_test"] and "short_test_safe" in t["tags"]:
        score += 6
    if b["live"]["status"] == "live" and "live" in t["tags"]:
        score += 8
    if b["live"]["status"] == "scheduled" and "preheat" in t["tags"]:
        score += 8
    if b["live"]["status"] == "undetermined" and ("undetermined" in t["tags"] or "no_activity_safe" in t["tags"]):
        score += 6
    if not b["activity"]["confirmed"] and "no_activity_safe" in t["tags"]:
        score += 5
    tie = fnv1a(str_(seed) + "|" + seg["id"] + "|" + str(slot_idx) + "|" + t["id"]) % 10000
    return {"score": score, "tie": tie}


def pick_template(kind: str, seg: Dict[str, Any], b: Dict[str, Any], tags: List[str],
                  used_ids: List[str], slot_idx: int, seed: Any) -> Optional[Dict[str, Any]]:
    pool = [t for t in _data()["templates"]
            if t["kind"] == kind and template_compatible(t, b, tags)]
    if not pool:
        return None
    scored = [{"t": t, "s": score_template(t, b, tags, seg, slot_idx, seed)} for t in pool]
    scored.sort(key=lambda x: (-x["s"]["score"], x["s"]["tie"], x["t"]["id"]))
    for item in scored:
        if item["t"]["id"] not in used_ids:
            used_ids.append(item["t"]["id"])
            return item["t"]
    return scored[0]["t"]


# ==========================================================================
# 三、分秒时间轴 / 台词 / 画面
# ==========================================================================
FALLBACK_LINES = {
    "S1": "先别划走，这条视频把话说清楚",
    "S2": "{product}重点就一个卖点：{point}",
    "S3": "现在看画面，效果直接给你看",
    "S4": "机制以直播间为准，合适再拍",
    "S5": "点左下角进直播间，我按你的情况讲清楚",
    "S6": "点关注加预约，开播会提醒你",
    "S7": "谁适合谁不适合，我一次讲清楚",
    "S8": "点左下角进直播间，我按你的情况讲清楚",
}


def build_slot_context(b: Dict[str, Any]) -> Dict[str, Any]:
    c = b["category"]
    d = b["activity"]["details"]
    return {
        "product": b["product"]["name"] or ("这款" + c["label"]),
        "category": c["label"], "brand": b["product"]["brand"] or "",
        "audience": b["audience"]["segment"] or "姐妹们",
        "pain": b["audience"]["problem"] or c["pain"],
        "point": b["point"] or c["point"],
        "shade": b["product"]["shade"] if b["shooting"]["has_shade"] else "按肤质选色号",
        "scene": b["audience"]["scene"] or c["scene"],
        "price": d["price"] or "", "origin_price": d["origin_price"] or "",
        "gifts": "、".join(d["gifts"]) if d["gifts"] else "",
        "time": d["time"] or "", "limit": d["limits"] or "",
        "live_time": b["live"]["start_time"] or "开播时间",
        "special": b["live"]["special"] or "直播间见",
        "emphasis": b["activity"]["emphasis"] or "",
        "duration": b["duration"],
    }


def compose_voice(templates: List[Dict[str, Any]], budget: int, ctx: Dict[str, Any], seg_id: str) -> Dict[str, Any]:
    lines, remaining = [], budget
    for i, t in enumerate(templates):
        left = len(templates) - i
        if lines and remaining < 12:
            break
        allowance = max(12, remaining // left)
        filled = sub(t["text"], ctx)
        if not filled:
            continue
        fitted = fit_text(filled, min(allowance, remaining))
        if not fitted["text"] or (lines and char_len(fitted["text"]) < 8):
            continue
        lines.append({"text": fitted["text"], "template_id": t["id"], "trimmed": fitted["trimmed"]})
        remaining -= char_len(fitted["text"])
    if not lines:
        lines.append({"text": fit_text(sub(FALLBACK_LINES.get(seg_id, "{product}看这里"), ctx), budget)["text"],
                      "template_id": "fallback", "trimmed": True})
    return {"voice": clean_text("".join(x["text"] for x in lines)), "lines": lines}


def build_visual_steps(templates: List[Dict[str, Any]], seg: Dict[str, Any], ctx: Dict[str, Any],
                       budget_steps: int) -> List[str]:
    steps: List[str] = []
    for t in templates:
        lst = t["vsteps"] if t.get("vsteps") else ([t["visual"]] if t.get("visual") else [])
        for v in lst:
            filled = sub(v, ctx)
            if filled and len(steps) < budget_steps:
                steps.append(filled)
    while len(steps) < budget_steps:
        steps.append(sub(seg["default_action"], ctx))
    return steps[:max(1, budget_steps)]


def subtitle_for(templates: List[Dict[str, Any]], seg: Dict[str, Any], ctx: Dict[str, Any]) -> str:
    out = ""
    for t in templates:
        out = sub(t.get("subtitle") or "", ctx)
        if out:
            break
    if not out:
        mp = {"S1": "{audience}看这条", "S2": "{point}", "S3": "现场看效果",
              "S4": "机制以直播间为准", "S5": "点左下角进直播间", "S6": "点关注加预约",
              "S7": "谁适合谁不适合", "S8": "点左下角进直播间"}
        out = sub(mp.get(seg["id"], "{product}"), ctx)
    chars = list(out)
    if len(chars) > 12:
        out = re.sub(r"[，。；、！？]$", "", "".join(chars[:12]))
    return out


def resolve_structure(duration: int) -> Dict[str, Any]:
    structures = _data()["structures"]
    if duration == 30:
        return {"base": 30, "scale": 1.0, "segs": structures["30"]}
    if duration == 60:
        return {"base": 60, "scale": 1.0, "segs": structures["60"]}
    base = 30 if duration < 45 else 60
    return {"base": base, "scale": duration / base, "segs": structures[str(base)]}


def build_timeline(b: Dict[str, Any], opts: Dict[str, Any], seed: Any) -> Dict[str, Any]:
    resolved = resolve_structure(b["duration"])
    structure, scale = resolved["segs"], resolved["scale"]
    ctx = build_slot_context(b)
    tags = active_tags(b, opts)
    used_ids: List[str] = []
    timeline, total_chars, total_sec = [], 0, 0
    for raw_seg in structure:
        seg = {
            "id": raw_seg["id"], "name": raw_seg["name"], "purpose": raw_seg["purpose"],
            "start": round1(raw_seg["start"] * scale), "end": round1(raw_seg["end"] * scale),
            "kinds": raw_seg["kinds"], "count": raw_seg["count"],
            "visual_steps": raw_seg["visual_steps"], "shot_size": raw_seg["shot_size"],
            "camera": raw_seg["camera"], "transition": raw_seg["transition"],
            "tips": raw_seg["tips"], "overlay": raw_seg["overlay"],
            "default_action": raw_seg["default_action"],
        }
        seconds = round1(seg["end"] - seg["start"])
        slack = 1.6 if seg["id"] == "S1" else (1.3 if seg["id"] in ("S5", "S8") else 1.15)
        min_budget = 24 if seg["id"] == "S1" else (16 if seg["id"] in ("S5", "S8") else 12)
        hard_budget = max(min_budget, js_round(seconds * SPEECH_CHARS_PER_SEC * slack))
        picked: List[Dict[str, Any]] = []
        for slot_idx in range(seg["count"]):
            kind = seg["kinds"][slot_idx % len(seg["kinds"])]
            t = pick_template(kind, seg, b, tags, used_ids, slot_idx, seed)
            if t:
                picked.append(t)
        if not picked:
            t = pick_template("proof", seg, b, tags, used_ids, 0, seed)
            if t:
                picked.append(t)
        voice = compose_voice(picked, hard_budget, ctx, seg["id"])
        steps = build_visual_steps(picked, seg, ctx, seg["visual_steps"])
        subtitle = subtitle_for(picked, seg, ctx)
        tips = list(seg["tips"])
        if b["constraints"]["no_face"]:
            tips.append("不露脸：只拍手部/产品/局部，字幕承担信息")
        if b["constraints"]["phone_only"]:
            tips.append("单手机：固定支架 + 靠窗自然光，别手持走动")
        if b["constraints"]["short_test"]:
            tips.append("不能长测：只做 30 秒内小测试，口播说明是短时演示")
        if b["constraints"]["no_material"]:
            tips.append("无素材：产品图 + 字幕 + 官方资料，避免空镜拖时长")
        if b["constraints"]["no_outdoor"]:
            tips.append("不能外拍：白墙/梳妆台一角即可，清空杂色")
        tips = uniq(tips)[:5]
        any_numeric = any(t["numeric"] for t in picked)
        if not b["activity"]["confirmed"]:
            overlay = "机制以直播间为准（未确认不写价格/赠品/时间）"
        elif any_numeric:
            overlay = "活动信息贴片（价格/赠品/时间与口播一致）"
        else:
            overlay = seg["overlay"]
        per = seconds / max(1, len(steps))
        step_objs = []
        for i, desc in enumerate(steps):
            step_objs.append({
                "no": i + 1, "desc": desc,
                "start": round1(seg["start"] + per * i), "end": round1(seg["start"] + per * (i + 1)),
                "time": time_label(seg["start"] + per * i, seg["start"] + per * (i + 1)),
                "duration_s": round1(per), "shot_size": seg["shot_size"], "camera": seg["camera"],
            })
        vchars = char_len(voice["voice"])
        segment = {
            "id": seg["id"], "name": seg["name"], "start": seg["start"], "end": seg["end"],
            "start_label": time_label(seg["start"], seg["end"]), "duration_s": seconds,
            "purpose": seg["purpose"],
            "visual": {
                "shot_size": seg["shot_size"], "camera": seg["camera"],
                "action": "；".join(steps), "steps": step_objs, "props": [],
                "subtitle": subtitle, "frame_hint": seg["tips"][0] if seg["tips"] else "",
            },
            "voiceover": voice["voice"], "subtitle": subtitle,
            "shooting_tips": tips, "transition": seg["transition"], "overlay": overlay,
            "voiceover_chars": vchars, "budget_chars": hard_budget,
            "pace_note": "语速需偏快：建议再删减一句或延长本段时间"
                         if vchars > js_round(seconds * SPEECH_CHARS_PER_SEC) else "",
            "voiceover_parts": voice["lines"],
            "template_ids": [t["id"] for t in picked],
            "key_points": [x for x in uniq([
                b["point"], b["audience"]["problem"],
                b["product"]["shade"] if b["shooting"]["has_shade"] else "",
                b["activity"]["emphasis"],
            ]) if x][:3],
        }
        total_chars += vchars
        total_sec += seconds
        timeline.append(segment)
    return {"timeline": timeline, "usedIds": used_ids, "totalChars": total_chars,
            "totalSec": total_sec, "ctx": ctx}


# ==========================================================================
# 四、镜头 / 素材
# ==========================================================================
def build_shots(timeline: List[Dict[str, Any]], b: Dict[str, Any], opts: Dict[str, Any],
                picked_by_segment: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    shots, seq = [], 1
    for seg in timeline:
        picked = picked_by_segment.get(seg["id"], [])
        person = "产品/无人（可空镜）"
        ai_fill = "可用产品图/AI 补图 + 字幕"
        if any(("face" in t["needs"]) or ("self_use" in t["needs"]) for t in picked):
            person, ai_fill = "真人出镜/半脸局部", "需实拍（AI 不可替代）"
        elif any("hand" in t["needs"] for t in picked):
            person, ai_fill = "手部特写", "需实拍（手部动作）"
        elif seg["id"] in ("S3", "S4"):
            person = "真人/半脸局部" if b["shooting"]["face"] else "产品 + 手部（不露脸）"
            ai_fill = "需实拍或已有素材"
        for step in seg["visual"]["steps"]:
            shots.append({
                "seq": seq, "segment_id": seg["id"], "segment_name": seg["name"],
                "time": step["time"], "start": step["start"], "end": step["end"],
                "duration_s": step["duration_s"], "name": seg["name"] + "·镜头 " + str(step["no"]),
                "desc": step["desc"], "shot_size": step["shot_size"], "camera": step["camera"],
                "props": [], "person": person, "ai_fill": ai_fill,
                "reuse": "可复用已有素材/直播片段" if b["shooting"]["has_existing_video"] else "新拍",
                "template_ids": seg["template_ids"],
            })
            seq += 1
    return shots


def build_materials(timeline: List[Dict[str, Any]], b: Dict[str, Any], opts: Dict[str, Any],
                    picked_by_segment: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    ma = _data()["materials"]
    need_keys = ["product", "phone", "location", "live_info"]
    optional: Dict[str, bool] = {}
    for seg_id, picked in picked_by_segment.items():
        for t in picked:
            for n in t["needs"]:
                if n in ("face", "self_use"):
                    optional["face"] = True
                if n == "hand":
                    optional["hand"] = True
                if n == "shade":
                    optional["shade"] = True
                if n == "ingredient":
                    optional["ingredient"] = True
                if n in ("test", "long_test"):
                    optional["test"] = True
            vs = " ".join(t.get("vsteps") or [])
            if re.search(r"对比|左脸|右脸|半脸|前后", t.get("visual", "") + " " + vs):
                optional["before_after"] = True
            if re.search(r"纸巾|喷水|刮蹭|测试", t.get("text", "") + " " + t.get("visual", "")):
                optional["test"] = True
            if re.search(r"价格|到手|赠品|送|限时", t.get("text", "")):
                optional["activity_proof"] = True
    if b["shooting"]["face"]:
        need_keys.append("face")
    if b["shooting"]["has_existing_video"]:
        optional["video"] = True
    for k in optional:
        if k not in need_keys:
            need_keys.append(k)
    items_set = b["materials"]["items"]
    available_map = {
        "product": True, "phone": True, "location": True,
        "live_info": b["live"]["status"] == "live" or bool(b["live"]["start_time"]),
        "face": b["shooting"]["face"], "hand": "hand" in items_set,
        "before_after": "before_after" in items_set, "test": "test" in items_set,
        "ingredient": "ingredient" in items_set,
        "shade": "shade" in items_set or b["shooting"]["has_shade"],
        "video": "video" in items_set, "props": bool(b["shooting"]["props"]),
        "activity_proof": b["activity"]["confirmed"],
    }
    required_set = {"product": True, "phone": True, "location": True,
                    "live_info": b["live"]["status"] != "none"}
    if b["activity"]["confirmed"]:
        required_set["activity_proof"] = True
    checklist = []
    for key in need_keys:
        meta = ma.get(key) or {"key": key, "label": key, "type": "其他", "fallback": "暂无→用现有素材替代"}
        available = bool(available_map.get(key))
        checklist.append({
            "key": key, "item": meta.get("label"), "type": meta.get("type", "其他"),
            "required": bool(required_set.get(key)), "available": available,
            "status": "已有/可直接拍" if available else "暂无→用替代方案",
            "fallback": meta.get("fallback"), "note": "" if available else "按 fallback 执行即可，不必等齐素材",
            "tags": meta.get("tags") or [],
        })
    missing = [c for c in checklist if not c["available"]]
    return {
        "items": checklist,
        "summary": {
            "total": len(checklist), "available": len(checklist) - len(missing),
            "missing": len(missing), "missing_items": [c["item"] for c in missing],
            "alternatives": [{"need": c["item"], "alternative": c["fallback"]} for c in missing],
            "note": ("有 " + str(len(missing)) + " 项素材缺失：按“暂无→替代方案”拍，不阻塞出片。")
                    if missing else "素材齐备，按清单准备即可。",
        },
    }


# ==========================================================================
# 五、直播进房引导
# ==========================================================================
def build_live_cta(b: Dict[str, Any], opts: Dict[str, Any], ctx: Dict[str, Any], seed: Any) -> Dict[str, Any]:
    tags = active_tags(b, opts)
    status = "undetermined" if b["live"]["status"] == "none" else b["live"]["status"]
    branch_label = {"live": "直播中·立即进房", "scheduled": "预告·开播时间+预约", "undetermined": "未定·通用进房"}

    def lines_for(branch: str, limit: int = 2) -> List[str]:
        want_tags = ["live"] if branch == "live" else (["preheat"] if branch == "scheduled" else ["undetermined", "no_activity_safe"])
        pool = []
        for t in _data()["templates"]:
            if t["kind"] != "cta":
                continue
            if t["forms"][0] != "*" and b["form"] not in t["forms"]:
                continue
            if not template_compatible(t, b, tags):
                continue
            if any(x in t["tags"] for x in want_tags):
                pool.append(t)
        if not pool:
            pool = [t for t in _data()["templates"]
                    if t["kind"] == "cta" and template_compatible(t, b, tags)]
        scored = [{"t": t, "s": score_template(t, b, tags, {"id": "CTA"}, 0, str_(seed) + branch)} for t in pool]
        scored.sort(key=lambda x: (-x["s"]["score"], x["s"]["tie"]))
        lines = []
        for item in scored:
            if len(lines) >= limit:
                break
            filled = sub(item["t"]["text"], ctx)
            if filled:
                lines.append(filled)
        if not lines:
            lines.append("点左下角进直播间，我按你的情况讲清楚。" if branch == "live"
                         else ("点关注加预约，开播第一时间提醒你。" if branch == "scheduled"
                               else "点左下角进直播间，具体以直播间为准，合适再拍。"))
        return lines

    overlay_map = {
        "live": "左下角箭头 + “进直播间” + 直播中贴片",
        "scheduled": "{live_time} 开播时间贴片 + “预约”按钮",
        "undetermined": "左下角箭头 + “进直播间”，不写具体时间",
    }

    def branch_obj(branch: str, when: str) -> Dict[str, Any]:
        return {
            "branch": branch, "label": branch_label[branch], "lines": lines_for(branch, 2),
            "overlay": sub(overlay_map[branch], ctx), "when": when,
            "note": ("口播 + 手势指向左下角，结尾不要拖沓" if branch == "live"
                     else ("开播时间必须真实；未确定时间不要写具体时间" if branch == "scheduled"
                           else "不写具体开播时间/价格，引导“进直播间看实时机制”")),
        }

    branches = {
        "live": branch_obj("live", "直播中"),
        "scheduled": branch_obj("scheduled", "预告场次（开播时间明确）"),
        "undetermined": branch_obj("undetermined", "直播状态未定或只有挂车"),
    }
    active = branches.get(status) or branches["undetermined"]
    if b["goal"] == "add_cart":
        active = {
            "branch": status, "label": "挂车·小黄车直达", "lines": list(active["lines"]),
            "overlay": "左下角小黄车入口贴片 + 价格（确认后）",
            "when": "不依赖直播的挂车视频",
            "note": "挂车视频也建议保留“进直播间看更多”二次引导",
        }
        if not b["activity"]["confirmed"]:
            active["lines"] = ["点左下角小黄车看详情，价格以页面为准，合适再拍。"]
    numbers_used = re.search(_data()["activity_number_pattern"], " ".join(active["lines"])) is not None
    return {
        "status": status, "status_label": LIVE_LABEL.get(status, status),
        "branch_label": active["label"], "active": active, "branches": branches,
        "primary_line": active["lines"][0],
        "strategy": "机制一句 → 进房指令一句 → 时间/专属福利一句（三件套）",
        "compliance_notes": [
            "不承诺效果/成交/进房，只做进房引导",
            "价格/赠品/时间必须与直播间一致，否则属价格误导",
            "活动已确认：发布前再核对一次价格/赠品/时间" if b["activity"]["confirmed"]
            else "活动未确认：视频中不得出现价格/赠品/时间数字",
            "不使用“最/第一/100%/保证”等绝对化或保证性表述",
        ],
        "numbers_used": numbers_used,
        "activity_confirm_required": not b["activity"]["confirmed"],
    }


# ==========================================================================
# 六、predicted（brief_bridge_spec §1）
# ==========================================================================
def build_advice(b: Dict[str, Any], factors: Dict[str, int], gaps: List[Dict[str, str]],
                 ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
    pool = _data().get("advice_pool") or []
    gap_dims: Dict[str, str] = {}
    for g in gaps:
        gap_dims.setdefault(g["dim"], g["severity"])

    def condition_ok(a: Dict[str, Any]) -> bool:
        cond = a.get("condition", "always")
        if cond == "no_face":
            return b["constraints"]["no_face"]
        if cond == "no_material":
            return b["constraints"]["no_material"]
        if cond == "phone_only":
            return b["constraints"]["phone_only"]
        if cond == "shade":
            return (not b["shooting"]["has_shade"]
                    and b["category"]["id"] in ("foundation", "cushion"))
        if cond == "mechanism":
            return (not b["activity"]["confirmed"]) or factors["mechanism"] < 60
        if cond == "cta":
            return factors["cta"] < 75
        if cond == "proof":
            return factors["proof"] < 70
        return True
    filtered = [a for a in pool if condition_ok(a)]
    p_order = {"P0": 0, "P1": 1, "P2": 2}
    filtered.sort(key=lambda a: (
        0 if gap_dims.get(a["dims"][0]) == "P0" else (1 if gap_dims.get(a["dims"][0]) == "P1" else 2),
        p_order.get(a["priority"], 9)))
    out = []
    for a in filtered:
        if len(out) >= 8:
            break
        rewrite = a.get("rewrite") or ""
        if a.get("rewrite_scheduled") and b["live"]["status"] == "scheduled":
            rewrite = a["rewrite_scheduled"]
        out.append({
            "id": a["id"], "priority": a["priority"], "title": a["title"], "plain": a["plain"],
            "basis": a["basis"], "fix": a["fix"], "rewrite_example": fill_slots(rewrite, ctx),
            "why_it_works": a["why"], "expected_gain_range": a["gain"],
            "confidence": a["confidence"], "stage": a["stage"],
            "category": b["category"]["label"], "library_ref": a["library_ref"],
        })
    generic = [
        {"id": "SA-gen-11", "priority": "P2", "stage": "全片", "title": "成片前做一次声画对读",
         "plain": "口播说的卖点，画面要同步给证据。", "basis": "F5 结构：声画一致",
         "fix": "逐句对齐台词与画面，没有画面对应的句子删掉。",
         "why_it_works": "观众信“看到的”，不同步会削弱证明力。",
         "expected_gain_range": "+1~3 分（方向性）", "confidence": "中", "library_ref": "playbook#S6"},
        {"id": "SA-gen-12", "priority": "P2", "stage": "S5", "title": "拍完再诊断一次，计划 vs 实际对读",
         "plain": "脚本是计划，拍完上传视频用同一套维度诊断，能看出差在哪。",
         "basis": "一致性验收：拍摄前评估与拍摄后诊断同口径",
         "fix": "拍完导入“我的视频”做 L1-L6 诊断，对比 predicted 的强弱项。",
         "why_it_works": "用同一框架复盘，知道下一次改哪里。",
         "expected_gain_range": "持续优化（方向性）", "confidence": "中", "library_ref": "brief_bridge_spec §3"},
        {"id": "SA-gen-13", "priority": "P2", "stage": "S1", "title": "发布前再读一遍合规",
         "plain": "绝对化/保证性表述和未确认活动数字是常见违规点。", "basis": "广告法与平台规则",
         "fix": "删掉“最/第一/100%/保证/永久”，活动未确认不写价格。",
         "why_it_works": "合规是导流内容能持续投放的前提。",
         "expected_gain_range": "合规风险降低", "confidence": "高", "library_ref": "playbook + compliance"},
    ]
    for g in generic:
        if len(out) >= 5:
            break
        out.append({
            "id": g["id"], "priority": g["priority"], "title": g["title"], "plain": g["plain"],
            "basis": g["basis"], "fix": g["fix"], "rewrite_example": "",
            "why_it_works": g["why_it_works"], "expected_gain_range": g["expected_gain_range"],
            "confidence": g["confidence"], "stage": g["stage"],
            "category": b["category"]["label"], "library_ref": g["library_ref"],
        })
    return out[:8]


def evaluate_core(b: Dict[str, Any], opts: Dict[str, Any], timeline: List[Dict[str, Any]],
                  picked_by_segment: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    all_picked: List[Dict[str, Any]] = []
    for k in picked_by_segment:
        all_picked.extend(picked_by_segment[k])
    proof_t = [t for t in all_picked if t["kind"] == "proof"]
    cta_t = [t for t in all_picked if t["kind"] == "cta"]
    hook_t = [t for t in all_picked if t["kind"] == "hook"]
    proof_types = uniq([n for t in proof_t for n in t["needs"]])
    demo_count = len(proof_t)
    hook_strength = (sum(t["strength"] for t in hook_t) / len(hook_t)) if hook_t else 1
    cta_strength = (sum(t["strength"] for t in cta_t) / len(cta_t)) if cta_t else 1
    audience_specific = (bool(trim(b["audience"]["segment"]))
                         and b["audience"]["segment"] != "姐妹们"
                         and bool(trim(b["audience"]["problem"])))
    has_pain = bool(trim(b["audience"]["problem"]))
    has_subtitle = any(s["subtitle"] for s in timeline)
    points_count = len(b["selling_points"])
    confirmed = b["activity"]["confirmed"]
    d = b["activity"]["details"]
    live_known = b["live"]["status"] in ("live", "scheduled")

    s1 = clamp(js_round(22 + hook_strength * 9 + (12 if audience_specific else 0) + (8 if has_pain else 0)
                        + (5 if has_subtitle else 0) + (3 if b["form"] in ("K2", "K1") else 0)), 0, 100)
    s2 = clamp(js_round(30 + (14 if b["product"]["name"] else 0) + min(3, points_count) * 8
                        + (8 if b["shooting"]["has_shade"] else 0)
                        + (8 if b["materials"]["level"] == "rich" else 0)
                        + (4 if b["form"] in ("K2", "K5") else 0)), 0, 100)
    s3 = clamp(js_round(25 + demo_count * 14 + len(proof_types) * 5 + (12 if confirmed else 0)
                        + (4 if d["gifts"] else 0)
                        + (6 if ("test" in proof_types or "long_test" in proof_types) else 0)), 0, 100)
    s4 = clamp(js_round(25 + cta_strength * 12 + (15 if live_known else 0) + (10 if confirmed else 0)
                        + (5 if b["live"]["special"] else 0) + (5 if b["live"]["start_time"] else 0)), 0, 100)
    shoot_quality = clamp(js_round(30
                                   + (20 if b["materials"]["level"] == "rich" else (12 if b["materials"]["level"] == "some" else 0))
                                   + (12 if b["shooting"]["face"] else 0)
                                   + (10 if "before_after" in b["materials"]["items"] else 0)
                                   + (6 if "test" in b["materials"]["items"] else 0)
                                   + (-8 if b["constraints"]["phone_only"] else 0)
                                   + (-10 if b["constraints"]["no_material"] else 0)
                                   + (-5 if b["constraints"]["short_test"] else 0)), 0, 100)
    factors = {
        "hook": s1,
        "pain": clamp(js_round(35 + (30 if has_pain else 0) + (20 if audience_specific else 0)
                               + (5 if b["category"]["pain"] == b["audience"]["problem"] else 0)), 0, 100),
        "proof": clamp(js_round(25 + len(proof_types) * 12 + demo_count * 8
                                + (10 if b["materials"]["level"] == "rich" else 0)
                                + (4 if b["shooting"]["face"] else 0)), 0, 100),
        "mechanism": clamp(js_round(20 + (30 if confirmed else 0) + (10 if d["price"] else 0)
                                    + (10 if d["gifts"] else 0) + (8 if d["time"] else 0)
                                    + (5 if d["limits"] else 0) + (7 if live_known else 0)), 0, 100),
        "cta": s4,
    }
    stage_strength = {"S1_hook": s1, "S2_product": s2, "S3_proof_mech": s3, "S4_cta": s4}
    predicted_score = js_round(0.8 * factors["hook"] + 0.2 * shoot_quality)
    if predicted_score >= V1_THRESHOLDS["S"]:
        grade = "S"
    elif predicted_score >= V1_THRESHOLDS["A"]:
        grade = "A"
    elif predicted_score >= V1_THRESHOLDS["B"]:
        grade = "B"
    elif predicted_score >= V1_THRESHOLDS["C"]:
        grade = "C"
    else:
        grade = "D"
    profile = {
        "category": b["category"]["label"],
        "audience_problem": b["audience"]["segment"] + "·" + b["audience"]["problem"],
        "core_selling_point": b["point"],
        "materials": list(b["materials"]["items"]),
        "offer": {
            "types": list(b["activity"]["highlights"]), "confirmed": confirmed,
            "price": d["price"] if confirmed else "",
            "gift": "、".join(d["gifts"]) if confirmed else "",
            "time": d["time"] if confirmed else "",
        },
        "live_link": ("live_now" if b["live"]["status"] == "live"
                      else ("preview" if b["live"]["status"] == "scheduled" else "undecided")),
        "shooting": {"face": "no_face" if b["constraints"]["no_face"] else "solo",
                     "limits": list(b["shooting"]["restrictions"])},
        "duration_pref": b["duration"],
    }
    strengths: List[Dict[str, str]] = []
    gaps: List[Dict[str, str]] = []

    def add_strength(dim: str, why: str) -> None:
        if len(strengths) < 4:
            strengths.append({"dim": dim, "why": why})

    def add_gap(dim: str, why: str, severity: str) -> None:
        gaps.append({"dim": dim, "why": why, "severity": severity})

    if factors["hook"] >= 60:
        add_strength("hook", "前 3 秒有点名人群与问题，钩子不弱")
    if audience_specific:
        add_strength("pain", "人群与问题具体，容易让对的人停下来")
    if factors["proof"] >= 55:
        add_strength("proof", "脚本安排了可验证的证明时刻（" + ("/".join(proof_types) if proof_types else "演示") + "）")
    if confirmed and (d["price"] or d["gifts"]):
        add_strength("mechanism", "活动信息已确认，机制可以写清楚")
    if live_known:
        add_strength("cta", "直播衔接明确，CTA 有具体进房指引")
    if factors["hook"] < 55:
        add_gap("hook", "前 3 秒还可以更具体：点名人群 + 一个问题/利益", "P0")
    if factors["pain"] < 55:
        add_gap("pain", "人群画像偏泛，钩子和适配信息难打准", "P1")
    if factors["proof"] < 55:
        add_gap("proof", "证明力偏弱：至少补 1 个可验证画面（上脸/对比/测试）", "P0")
    if not confirmed:
        add_gap("mechanism", "活动信息未确认：脚本不写数字，进房理由偏弱", "P1")
    if factors["mechanism"] < 45 and confirmed:
        add_gap("mechanism", "机制信息不全（价格/赠品/时间/限制），购买理由不足", "P1")
    if factors["cta"] < 55:
        add_gap("cta", "进房引导偏弱：补“机制一句+进房指令+时间/专属”三件套", "P0")
    if not b["shooting"]["has_shade"] and b["category"]["id"] in ("foundation", "cushion"):
        add_gap("proof", "缺色号/肤质适配信息，用户对号入座难", "P2")
    if b["constraints"]["no_face"]:
        add_gap("proof", "不露脸：证明方式受限，建议手部/局部/产品特写组合", "P2")
    if b["constraints"]["no_material"]:
        add_gap("proof", "无素材：镜头全靠新拍，建议先拍 3 个必备镜头", "P1")
    if len(gaps) < 3:
        add_gap("cta", "结尾可以再加一句“进直播间报视频”的专属理由", "P2")
    advice = build_advice(b, factors, gaps, build_slot_context(b))
    return {
        "version": "1.0.0",
        "model_ref": "brief_bridge_spec v1 · frozen content factors (F1-F5 语义) + K×意图 + advice_library",
        "basis": "rule_mapping",
        "profile": profile,
        "class_candidates": class_candidates(b["form_scores"]),
        "class_primary": {"K": b["form"], "label": FORM_LABEL[b["form"]]},
        "intent": {"id": b["intent"], "label": INTENT_LABEL[b["intent"]]},
        "stage_strength": stage_strength,
        "factors": factors,
        "factor_model_ids": {
            "hook": "F1_hook", "pain": "F1_hook/F2_proof(人群问题明确度)", "proof": "F2_proof",
            "mechanism": "F3_mechanism", "cta": "F5_structure/S4",
        },
        "predicted_v1": {
            "score": predicted_score, "grade": grade, "grade_label": GRADE_LABEL[grade],
            "confidence": "low", "basis": "rule_mapping",
            "note": "方向性估算（计划 vs 实拍会不同），不是效果预测，不承诺播放/进房/成交",
        },
        "strengths": strengths[:4],
        "gaps": gaps[:6],
        "advice": advice,
        "advice_count": len(advice),
        "consistency_note": "拍摄前评估基于计划脚本；拍摄后 L1-L6 诊断基于实际视频，维度/建议口径一致，可对读，分数不要求相同。",
        "disclaimer": "predicted 为内容侧方向性评估（规则映射），不承诺效果、进房或成交；实际以投放与直播数据为准。",
    }


# ==========================================================================
# 七、合规 / 难度 / 生成
# ==========================================================================
def check_compliance(b: Dict[str, Any], opts: Dict[str, Any], timeline: List[Dict[str, Any]],
                     live_cta: Dict[str, Any]) -> Dict[str, Any]:
    rules = _data()["compliance_rules"]
    banned_hits, exaggeration_hits, activity_hits, never_hits = [], [], [], []
    texts: List[Dict[str, str]] = []
    for seg in timeline:
        texts.append({"segment_id": seg["id"],
                      "text": seg["voiceover"] + " " + seg["subtitle"] + " " + seg["overlay"]})
    if live_cta.get("branches"):
        for k, v in live_cta["branches"].items():
            for ln in v["lines"]:
                texts.append({"segment_id": "CTA:" + k, "text": ln})
    texts.append({"segment_id": "CTA:active", "text": " ".join(live_cta["active"]["lines"])})
    num_re = re.compile(_data()["activity_number_pattern"])
    activity_segs = ["S5", "S6", "S8"] if b["duration"] >= 60 else ["S4", "S5"]
    for item in texts:
        for rule in rules:
            hit = None
            for term in rule.get("terms") or []:
                if not hit and term in item["text"]:
                    hit = {"term": term, "rule_id": rule["id"]}
            for p in rule.get("patterns") or []:
                if hit:
                    break
                try:
                    m = re.search(p, item["text"])
                    if m:
                        hit = {"term": m.group(0), "rule_id": rule["id"]}
                except re.error:
                    continue
            if hit:
                entry = {
                    "rule_id": rule["id"], "severity": rule["severity"], "label": rule["label"],
                    "term": hit["term"], "text": item["text"], "segment_id": item["segment_id"],
                    "note": rule.get("note", ""),
                }
                if rule["severity"] == "blocker":
                    banned_hits.append(entry)
                else:
                    exaggeration_hits.append(entry)
        if not b["activity"]["confirmed"]:
            nums = num_re.findall(item["text"])
            is_activity_seg = item["segment_id"] in activity_segs or item["segment_id"].startswith("CTA")
            if nums and is_activity_seg:
                activity_hits.append({
                    "rule_id": "activity_unconfirmed_number", "segment_id": item["segment_id"],
                    "numbers": nums[:5], "text": item["text"],
                    "note": "活动未确认：机制/CTA 段不得出现价格/赠品/时间等数字",
                })
            elif nums and not is_activity_seg:
                exaggeration_hits.append({
                    "rule_id": "number_in_proof", "segment_id": item["segment_id"], "numbers": nums[:5],
                    "term": "/".join(nums[:5]),
                    "text": item["text"], "severity": "warning",
                    "note": "数字仅可使用客户已确认的产品事实；核对后发布",
                })
    all_text = "\n".join(t["text"] for t in texts)
    for term in b["never_include"]:
        if term and term in all_text:
            never_hits.append({"term": term, "severity": "blocker", "note": "命中“禁止出现”内容"})
    must_missing = [t for t in b["must_include"] if t and t not in all_text]
    blockers, warnings = [], []
    for h in banned_hits:
        blockers.append({"id": "banned:" + h["rule_id"], "level": "blocker",
                         "message": "命中" + h["label"] + "：“" + h["term"] + "”",
                         "segment_id": h["segment_id"], "fix": h["note"]})
    for h in activity_hits:
        blockers.append({"id": "activity_number", "level": "blocker",
                         "message": "活动未确认，但" + h["segment_id"] + " 段出现数字：" + "/".join(h["numbers"]),
                         "segment_id": h["segment_id"], "fix": "删除数字或先确认活动信息"})
    for h in never_hits:
        blockers.append({"id": "never_include", "level": "blocker",
                         "message": "命中禁止内容：“" + h["term"] + "”", "segment_id": "", "fix": "删除该内容"})
    for term in must_missing:
        blockers.append({"id": "must_include_missing", "level": "blocker",
                         "message": "必须内容未出现：“" + term + "”", "segment_id": "",
                         "fix": "把该内容写进台词或字幕"})
    for h in exaggeration_hits:
        warnings.append({"id": "warn:" + h["rule_id"], "level": "warning",
                         "message": "慎用表述：“" + h["term"] + "”",
                         "segment_id": h["segment_id"], "fix": h.get("note", "")})
    if b["activity"]["confirmed"] and not b["activity"]["details"]["price"] \
            and not b["activity"]["details"]["gifts"] and not b["activity"]["details"]["time"]:
        warnings.append({"id": "activity_details_missing", "level": "warning",
                         "message": "活动已确认但缺少价格/赠品/时间细节，脚本未写数字",
                         "segment_id": "S4", "fix": "补充活动详情后可启用数字版机制"})
    if b["live"]["status"] == "scheduled" and not b["live"]["start_time"]:
        warnings.append({"id": "live_time_missing", "level": "warning",
                         "message": "预告但未给开播时间：CTA 使用通用预约话术",
                         "segment_id": "CTA", "fix": "补充开播时间后重新生成"})
    return {
        "status_activity": b["activity"]["mode"], "activity_confirmed": b["activity"]["confirmed"],
        "activity_confirm_required": not b["activity"]["confirmed"],
        "checked": {"texts": len(texts), "chars": char_len(all_text)},
        "banned_hits": banned_hits, "exaggeration_hits": exaggeration_hits,
        "activity_number_hits": activity_hits, "never_include_hits": never_hits,
        "must_include_missing": must_missing,
        "blockers": blockers, "warnings": warnings,
        "passed": len(blockers) == 0,
        "disclaimers": list(_data()["disclaimers"]),
    }


def assess_production(b: Dict[str, Any], timeline: List[Dict[str, Any]],
                      shots: List[Dict[str, Any]]) -> Dict[str, Any]:
    score, reasons = 2, []
    if b["shooting"]["face"]:
        score += 1
        reasons.append("需要真人出镜")
    if b["constraints"]["no_face"]:
        score -= 1
        reasons.append("不露脸：只需手部/产品/局部")
    demo = ("before_after" in b["materials"]["items"]) or ("test" in b["materials"]["items"])
    if demo:
        score += 1
        reasons.append("需要对比/测试演示")
    if not b["constraints"]["no_outdoor"] and re.search(r"外景|户外|门店|室外", b["shooting"]["location"]):
        score += 1
        reasons.append("需要外景")
    if b["duration"] >= 60:
        score += 1
        reasons.append("60 秒版镜头更多")
    if b["constraints"]["phone_only"]:
        score -= 1
        reasons.append("只有手机：设备简化")
    if b["constraints"]["no_material"]:
        score += 1
        reasons.append("无现成素材：全部新拍")
    if b["constraints"]["short_test"]:
        score -= 1
        reasons.append("不能长时间测试：演示简化")
    if len(b["materials"]["items"]) >= 4:
        score -= 1
        reasons.append("已有较多素材可复用")
    score = int(clamp(score, 1, 5))
    level = "低" if score <= 2 else ("中" if score == 3 else "高")
    if not reasons:
        reasons.append("单机位、产品为主，难度低")
    minutes = 20 + len(shots) * 4 + (10 if b["shooting"]["face"] else 0) + (15 if demo else 0) \
        + (10 if b["duration"] >= 60 else 0) + (15 if b["constraints"]["no_material"] else 0) \
        - (5 if b["constraints"]["phone_only"] else 0)
    minutes = max(20, js_round(minutes))
    return {
        "score": score, "level": level, "reasons": reasons,
        "production_time": {
            "minutes_min": js_round(minutes * 0.8), "minutes_max": js_round(minutes * 1.3),
            "label": "约 " + str(js_round(minutes * 0.8)) + "–" + str(js_round(minutes * 1.3))
                     + " 分钟（含拍摄+简单剪辑）",
        },
    }


def normalize_options(options: Any) -> Dict[str, Any]:
    o = dict(options) if _is_obj(options) else {}
    if o.get("limited_materials") or o.get("materials_limited"):
        o["materials_limited"] = True
    if o.get("noActivity") or o.get("no_activity_numbers"):
        o["no_activity"] = True
    if o.get("noFace"):
        o["no_face"] = True
    return o


def base_seed(brief_raw: Any, opts: Dict[str, Any]) -> str:
    if opts.get("seed") is not None and opts.get("seed") != "":
        return str_(opts.get("seed"))
    try:
        return hash_hex(json.dumps(brief_raw if brief_raw is not None else {}, ensure_ascii=False,
                                   separators=(",", ":")))
    except (TypeError, ValueError):
        return "0"


def generate_core(brief: Any, opts: Dict[str, Any]) -> Dict[str, Any]:
    b = normalize_brief(brief, opts)
    seed_base = base_seed(brief, opts)
    built = build_timeline(b, opts, seed_base)
    by_id = {t["id"]: t for t in _data()["templates"]}
    picked_by_segment: Dict[str, List[Dict[str, Any]]] = {}
    for seg in built["timeline"]:
        picked_by_segment[seg["id"]] = [by_id[i] for i in seg["template_ids"] if i in by_id]
    shots = build_shots(built["timeline"], b, opts, picked_by_segment)
    materials = build_materials(built["timeline"], b, opts, picked_by_segment)
    live_cta = build_live_cta(b, opts, built["ctx"], seed_base)
    predicted = evaluate_core(b, opts, built["timeline"], picked_by_segment)
    compliance = check_compliance(b, opts, built["timeline"], live_cta)
    production = assess_production(b, built["timeline"], shots)
    total_sec = sum(s["duration_s"] for s in built["timeline"])
    total_chars = sum(s["voiceover_chars"] for s in built["timeline"])
    title_base = b["product"]["name"] or ("这款" + b["category"]["label"])
    title = ("" if b["audience"]["segment"] == "姐妹们" else b["audience"]["segment"] + "｜") \
        + title_base + " · " + str(b["duration"]) + " 秒" + GOAL_LABEL[b["goal"]] + "脚本"
    meta = {
        "title": title,
        "goal": GOAL_LABEL[b["goal"]], "goal_id": b["goal"],
        "duration_s": b["duration"], "duration_label": str(b["duration"]) + " 秒",
        "content_form": {"id": b["form"], "label": FORM_LABEL[b["form"]]},
        "intent": {"id": b["intent"], "label": INTENT_LABEL[b["intent"]]},
        "category": {"id": b["category"]["id"], "label": b["category"]["label"]},
        "product": {"name": b["product"]["name"], "brand": b["product"]["brand"],
                    "spec": b["product"]["spec"], "shade": b["product"]["shade"]},
        "audience": {"mode": b["audience"]["mode"], "segment": b["audience"]["segment"],
                     "problem": b["audience"]["problem"], "scene": b["audience"]["scene"],
                     "summary": b["audience"]["segment"] + "·" + b["audience"]["problem"]},
        "live_status": {"id": b["live"]["status"], "label": LIVE_LABEL[b["live"]["status"]],
                        "start_time": b["live"]["start_time"]},
        "activity_status": {"id": b["activity"]["mode"], "label": ACTIVITY_LABEL[b["activity"]["mode"]],
                            "confirmed": b["activity"]["confirmed"]},
        "difficulty": {"level": production["level"], "score": production["score"],
                       "reasons": production["reasons"]},
        "production_time": production["production_time"],
        "shoot_style": "不露脸（手部/局部/产品）" if b["constraints"]["no_face"] else "真人出镜/半脸可",
        "voice_metrics": {"total_chars": total_chars, "total_seconds": total_sec,
                          "chars_per_sec": round2(total_chars / max(1.0, total_sec))},
        "template_count": len(_data()["templates"]),
        "segments": len(built["timeline"]), "version": VERSION,
    }
    return {"brief": b, "meta": meta, "timeline": built["timeline"], "shots": shots,
            "materials_checklist": materials, "live_cta": live_cta, "predicted": predicted,
            "compliance": compliance, "ctx": built["ctx"], "seedBase": seed_base}


def variant_overrides(base_opts: Dict[str, Any], variant_id: str) -> Dict[str, Any]:
    o = dict(base_opts or {})
    if variant_id == "v30":
        o["duration"] = 30
    if variant_id == "v60":
        o["duration"] = 60
    if variant_id == "no_activity":
        o["no_activity"] = True
    if variant_id == "no_face":
        o["no_face"] = True
    if variant_id == "limited_materials":
        o["materials_limited"] = True
    seed = base_opts.get("seed") if base_opts and base_opts.get("seed") is not None else ""
    o["seed"] = str_(seed) + "|" + variant_id
    return o


def mini_script(brief: Any, opts: Dict[str, Any], variant_id: str, label: str,
                description: str) -> Dict[str, Any]:
    o = variant_overrides(opts, variant_id)
    core = generate_core(brief, o)
    return {
        "id": variant_id, "label": label, "description": description,
        "available": True, "applicable": True,
        "meta": {
            "duration_s": core["meta"]["duration_s"], "goal": core["meta"]["goal"],
            "goal_id": core["meta"]["goal_id"], "content_form": core["meta"]["content_form"],
            "intent": core["meta"]["intent"], "difficulty": core["meta"]["difficulty"],
            "production_time": core["meta"]["production_time"],
            "activity_status": core["meta"]["activity_status"],
        },
        "timeline": core["timeline"], "live_cta": core["live_cta"],
        "compliance": core["compliance"], "predicted": core["predicted"], "diff": [],
    }


def build_variants(brief: Any, opts: Dict[str, Any], base: Dict[str, Any]) -> List[Dict[str, Any]]:
    b, out = base["brief"], []
    other = "v30" if b["duration"] == 60 else "v60"
    v = mini_script(brief, opts, other,
                    "30 秒精简版" if b["duration"] == 60 else "60 秒扩展版",
                    "按同一 brief 生成 " + ("30" if b["duration"] == 60 else "60") + " 秒版时间轴")
    v["diff"] = ["时长：" + ("60→30" if b["duration"] == 60 else "30→60") + " 秒",
                 "段落数：" + ("8→5" if b["duration"] == 60 else "5→8")]
    out.append(v)
    no_act = mini_script(brief, opts, "no_activity", "无活动数字版",
                         "机制/CTA 不写价格/赠品/时间，适合活动未确认")
    no_act["applicable"] = b["activity"]["confirmed"] or b["activity"]["mode"] == "undetermined"
    no_act["diff"] = (["机制段：删除价格/赠品/时间数字", "CTA：改为“以直播间实时为准”",
                       "合规：活动确认状态标记为未确认"] if b["activity"]["confirmed"]
                      else ["当前活动本就未确认：已是无数字版", "可选：活动确认后切换主版"])
    out.append(no_act)
    no_face = mini_script(brief, opts, "no_face", "不露脸版", "手部/局部/产品特写替代真人出镜")
    no_face["applicable"] = b["shooting"]["face"] or not b["constraints"]["no_face"]
    no_face["diff"] = (["镜头：真人出镜 → 手部/半脸局部/产品特写",
                        "钩子：改用「不露脸也能看效果」类表达", "拍摄难度降低"]
                       if b["shooting"]["face"] else ["当前已是无需真人出镜版本"])
    out.append(no_face)
    lm = mini_script(brief, opts, "limited_materials", "素材受限版",
                     "只有手机/无素材/不能外拍时的替代拍法")
    lm["diff"] = ["素材：只用产品实物+手机+干净背景，不依赖对比/测试素材",
                  "证明：改为手部试色/产品特写+字幕证据", "镜头数减少，单机位可完成"]
    out.append(lm)
    return out


def _build_missing_info(b: Dict[str, Any]) -> List[str]:
    out = []
    if not b["product"]["name"]:
        out.append("产品名/品牌")
    if b["audience"]["segment"] == "姐妹们":
        out.append("目标人群")
    if not b["shooting"]["has_shade"] and b["category"]["id"] in ("foundation", "cushion"):
        out.append("色号/规格")
    if not b["activity"]["confirmed"]:
        out.append("活动信息（价格/赠品/时间/限制）")
    if b["live"]["status"] != "live" and not b["live"]["start_time"]:
        out.append("开播时间")
    if b["materials"]["level"] == "unknown":
        out.append("可拍素材清单")
    return out


def _canonical_id_meta(b: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "duration": b["duration"], "form": b["form"], "intent": b["intent"], "goal": b["goal"],
        "no_face": b["constraints"]["no_face"], "no_activity": not b["activity"]["confirmed"],
        "limited_materials": b["constraints"]["no_material"], "category": b["category"]["id"],
    }


def generate(brief: Any, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    opts = normalize_options(options)
    core = generate_core(brief, opts)
    b = core["brief"]
    script_id = "scr_" + hash_hex(core["seedBase"] + "|"
                                  + json.dumps(_canonical_id_meta(b), ensure_ascii=False,
                                               separators=(",", ":"))
                                  + "|" + VERSION)
    brief_snapshot = {
        "category": b["category"], "product": b["product"], "audience": b["audience"],
        "selling_points": b["selling_points"], "point": b["point"], "concern": b["concern"],
        "materials": b["materials"], "activity": b["activity"], "live": b["live"],
        "shooting": b["shooting"], "duration": b["duration"], "style": b["style"],
        "goal": b["goal"], "form": b["form"], "intent": b["intent"],
        "must_include": b["must_include"], "never_include": b["never_include"],
        "constraints": b["constraints"],
    }
    warnings = uniq(list(b["issues"]) + [x["message"] for x in core["compliance"]["blockers"]])
    script = {
        "schema_version": SCHEMA_VERSION,
        "engine": {
            "name": "script_engine", "version": VERSION, "mode": "template", "language": "zh-CN",
            "generated_by": "local_template_engine",
            "template_count": len(_data()["templates"]),
            "template_version": _data().get("version", VERSION),
        },
        "script_id": script_id,
        "generated_at": now_iso(opts),
        "brief_id": str_(first_defined(b["raw"].get("brief_id"), b["raw"].get("briefId"),
                                       b["raw"].get("id"), "")),
        "meta": core["meta"],
        "timeline": core["timeline"],
        "shots": core["shots"],
        "materials_checklist": core["materials_checklist"],
        "live_cta": core["live_cta"],
        "predicted": core["predicted"],
        "variants": [],
        "compliance": core["compliance"],
        "normalization": {
            "defaults_applied": b["defaults_applied"], "issues": b["issues"],
            "missing_info": _build_missing_info(b),
            "inferred": {
                "goal": b["goal"], "content_form": b["form"], "intent": b["intent"],
                "duration": b["duration"], "activity_status": b["activity"]["mode"],
                "live_status": b["live"]["status"], "form_scores": b["form_scores"],
            },
        },
        "warnings": warnings,
        "disclaimers": list(_data()["disclaimers"]),
        "brief_snapshot": brief_snapshot,
    }
    script["variants"] = build_variants(brief, opts, core)
    return script


def regenerate(brief: Any, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    opts = normalize_options(options)
    section = opts.get("section") or opts.get("sections") or "all"
    script = generate(brief, opts)
    script["regenerated_section"] = section
    script["regenerated_at"] = now_iso(opts)
    return script


def evaluate(input_obj: Any, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    opts = normalize_options(options)
    if _is_obj(input_obj) and _is_arr(input_obj.get("timeline")) and input_obj.get("meta"):
        core = generate_core(input_obj.get("brief_snapshot") or {}, opts)
        out = json.loads(json.dumps(core["predicted"], ensure_ascii=False))
        out["source"] = "evaluate(script)"
        out["script_id"] = input_obj.get("script_id", "")
        out["script_meta"] = input_obj.get("meta")
        return out
    script = generate(input_obj or {}, opts)
    out = json.loads(json.dumps(script["predicted"], ensure_ascii=False))
    out["source"] = "evaluate(brief)"
    out["script_id"] = script["script_id"]
    return out


def self_test() -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    probe = {
        "m1_product": {"category": "foundation", "product_name": "测试粉底液"},
        "m2_audience": {"mode": "specific", "segment": "黄黑皮", "problem": "下午卡粉斑驳"},
        "m3_selling_point": {"points": ["持妆不暗沉"]},
        "m4_materials": {"items": ["product", "hand", "before_after"]},
        "m5_activity": {"mode": "undetermined"},
        "m6_live": {"status": "unknown"},
        "m7_shooting": {"on_camera": True},
        "m8_other": {"duration": 30, "style": "review"},
    }
    now = "2026-11-06T00:00:00+08:00"

    def ck(name: str, fn) -> None:
        try:
            ok = bool(fn())
            checks.append({"name": name, "pass": ok, "error": "" if ok else "assert failed"})
        except Exception as exc:  # noqa: BLE001
            checks.append({"name": name, "pass": False, "error": str(exc)})
    s = generate(probe, {"now": now, "seed": 1})
    ck("30s 五段", lambda: len(s["timeline"]) == 5)
    ck("分秒起点 0 终点 30", lambda: s["timeline"][0]["start"] == 0 and s["timeline"][4]["end"] == 30)
    ck("分秒不重叠", lambda: all(s["timeline"][i]["start"] >= s["timeline"][i - 1]["end"]
                                 for i in range(1, len(s["timeline"]))))
    ck("每段有台词/画面/字幕", lambda: all(x["voiceover"] and x["visual"]["action"] and x["subtitle"]
                                          for x in s["timeline"]))
    ck("字幕≤12字", lambda: all(char_len(x["subtitle"]) <= 12 for x in s["timeline"]))
    ck("镜头清单非空", lambda: len(s["shots"]) >= 5)
    ck("素材清单有替代方案", lambda: all(x["fallback"] for x in s["materials_checklist"]["items"]))
    ck("活动未确认无数字", lambda: len(s["compliance"]["activity_number_hits"]) == 0
       and not s["compliance"]["activity_confirmed"])
    ck("CTA 三分支", lambda: all(k in s["live_cta"]["branches"] for k in ("live", "scheduled", "undetermined")))
    ck("predicted 有建议≥5", lambda: len(s["predicted"]["advice"]) >= 5)
    ck("变体≥4", lambda: len(s["variants"]) >= 4)
    ck("模板数≥60", lambda: len(_data()["templates"]) >= 60)
    s60 = generate(probe, {"duration": 60, "seed": 1, "now": now})
    ck("60s 八段", lambda: len(s60["timeline"]) == 8)
    ck("60s 终点 60", lambda: s60["timeline"][7]["end"] == 60)
    confirmed = json.loads(json.dumps(probe, ensure_ascii=False))
    confirmed["m5_activity"] = {"mode": "confirmed", "details": {
        "price": "119", "origin_price": "149", "gifts": ["替换装", "粉扑"],
        "time": "今晚 20:00-24:00", "limits": "每人限 1 件"}}
    sc = generate(confirmed, {"seed": 1, "now": now})
    ck("活动确认后有数字机制", lambda: bool(re.search(r"119|替换装", json.dumps(sc["timeline"], ensure_ascii=False))))
    no_face = json.loads(json.dumps(probe, ensure_ascii=False))
    no_face["m7_shooting"] = {"on_camera": False}
    snf = generate(no_face, {"seed": 1, "now": now})
    ck("不露脸版可生成", lambda: len(snf["timeline"]) == 5 and "不露脸" in snf["meta"]["shoot_style"])
    passed = sum(1 for c in checks if c["pass"])
    return {"ok": passed == len(checks), "pass": passed, "total": len(checks), "checks": checks}


__all__ = [
    "generate", "regenerate", "evaluate", "normalize_brief", "self_test",
    "template_count", "VERSION", "SCHEMA_VERSION",
]
