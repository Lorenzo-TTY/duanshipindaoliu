# -*- coding: utf-8 -*-
"""brief_bridge：量表答案 → 预拍摄内容画像 → 内置模型/skill 同口径「拍摄前评估」。

架构 v2 §7：
- 把 brief（量表答案）映射成伪内容特征（pseudo content profile）；
- 复用**内置 skill** 的 frozen classify / v1 评分卡 / v2 多因子 DEI 内容因子 / 建议库，
  不新增模型、不改权重、不泄露内部权重数值；
- 输出「拍摄前评估」：K×意图、F1–F5 因子强弱、S1–S4 阶段强度、内容侧预测分档、
  ≥5 条与拍摄后诊断同口径的 P0/P1/P2 建议，以及 strengths/weaknesses。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from . import data_store, paths, skill_bridge

FACTORS = {
    "F1_hook": {"name": "钩子力", "plain": "开头 3 秒能不能抓住人"},
    "F2_proof": {"name": "证明力", "plain": "有没有让人信的证据（演示/对比/实测）"},
    "F3_mechanism": {"name": "机制力", "plain": "优惠/机制讲得清不清楚、有没有吸引力"},
    "F4_visual": {"name": "画面力", "plain": "画面质感与产品露出"},
    "F5_structure": {"name": "结构力", "plain": "四阶段是否完整、卖点是否聚焦"},
}
DIMS = {
    "D-A": {"name": "导流份额", "plain": "内容能带多少人进直播间"},
    "D-B": {"name": "引流效率", "plain": "引来的人有多大比例真的进房"},
    "D-C": {"name": "规模与承接", "plain": "来的人多不多、接不接得住"},
    "D-D": {"name": "流量能力", "plain": "视频本身拿流量的能力"},
}
STAGES = {
    "S1": {"name": "开头钩子", "plain": "前 3 秒抓人"},
    "S2": {"name": "产品与人群", "plain": "讲清产品与给谁用"},
    "S3": {"name": "证明与机制", "plain": "证据与优惠机制"},
    "S4": {"name": "进房引导", "plain": "明确引导进直播间"},
}

FEATURE_IDS_NUM = {
    "duration_s", "word_count", "speech_rate", "transcript_quality",
    "hook_strength", "pain_point", "audience_callout", "proof_strength", "mechanism_strength",
    "benefit_led_weak_product", "cta_strength", "cta_live_instruction", "cta_time_info",
    "cta_urgency", "cta_exclusive", "stage_completeness", "v_text_consistency", "info_focus",
    "face_frame_ratio", "person_demo", "product_visibility", "demo_presence", "before_after",
    "subtitle_presence", "subtitle_density", "price_offer_sticker", "title_card",
    "countdown_or_urgency", "live_guide_visual", "brand_logo_visual", "cut_rate", "visual_pace",
    "brightness", "colorfulness", "sharpness", "closeup_ratio", "visual_quality_score",
    "proof_moment_visual", "live_room_visual_cue", "visual_cta_strength",
    "has_demo_proof", "has_comparison", "has_specific_number", "has_gift_bundle",
    "has_price_anchor", "has_capacity_value", "has_urgency", "has_trial_guarantee",
    "has_experience_recommend", "self_use_evidence", "shade_or_fit",
}
FEATURE_IDS_ENUM = {
    "hook_type": ["悬念反转", "真人体验背书", "剧情场景", "优惠稀缺前置", "痛点直击", "效果展示", "其他弱关联", "无文案"],
    "product_intro_type": ["效果实测对比", "功能机制", "教程演示", "常规产品介绍", "福利主导证据不足"],
    "first3s_visual": ["真人口播", "产品特写", "上妆演示", "效果对比", "剧情场景", "纯文字/标题卡", "使用场景", "其他"],
    "demo_type": ["上妆过程", "试色对比", "持妆/防水测试", "质地展示", "教程步骤", "无演示"],
    "scene": ["居家", "棚拍/纯色背景", "车内", "直播间现场", "户外/街拍", "剧情场景", "其他"],
}

_REGISTRY_CACHE: Optional[Dict[str, Any]] = None


def _registry() -> Dict[str, Any]:
    global _REGISTRY_CACHE
    if _REGISTRY_CACHE is None:
        try:
            reg = paths.load_skill_json("config/feature_registry.json")
            _REGISTRY_CACHE = {f["id"]: f for f in (reg.get("features") or [])}
        except Exception:
            _REGISTRY_CACHE = {}
    return _REGISTRY_CACHE


def _clamp_feature(feature_id: str, value: Any) -> Any:
    """按内置 feature registry 的类型/范围/枚举做安全裁剪（保证特征契约合法）。"""
    meta = _registry().get(feature_id) or {}
    ftype = meta.get("type")
    if ftype == "enum":
        allowed = meta.get("enum") or FEATURE_IDS_ENUM.get(feature_id) or []
        text = str(value)
        if text in allowed:
            return text
        return meta.get("missing_default") if meta.get("missing_default") in allowed else (allowed[-1] if allowed else text)
    if isinstance(value, bool):
        value = 1 if value else 0
    if ftype in ("ordinal", "ratio", "binary", "count", "linear", "log10"):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return meta.get("missing_default")
        lo = meta.get("min")
        hi = meta.get("max")
        if lo is not None:
            number = max(float(lo), number)
        if hi is not None:
            number = min(float(hi), number)
        if float(number).is_integer() and ftype in ("ordinal", "binary", "count"):
            return int(number)
        return round(number, 4)
    return value


def _feat(value: Any, *, status: str = "imputed", confidence: float = 0.6,
          source: str = "agent", feature_id: Optional[str] = None) -> Dict[str, Any]:
    if feature_id:
        value = _clamp_feature(feature_id, value)
    return {"value": value, "status": status, "confidence": round(float(confidence), 3), "source": source}


def _first(mapping: Any, *keys: str, default: Any = None) -> Any:
    if isinstance(mapping, dict):
        for key in keys:
            if key in mapping and mapping[key] not in (None, "", [], {}):
                return mapping[key]
    return default


def _as_list(value: Any) -> List[Any]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [item for item in value if item not in (None, "")]
    if isinstance(value, str):
        parts = [part.strip() for part in re.split(r"[,，;；/、\n]+", value)]
        return [part for part in parts if part]
    return [value]


def _contains(value: Any, *needles: str) -> bool:
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    return any(needle in text for needle in needles)


def _boolish(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value or "").strip().lower()
    return text in ("1", "true", "yes", "y", "是", "有", "叫", "直播中", "scheduled", "live",
                    "预告", "会", "能", "可以", "出镜", "face_yes", "on_camera", "confirmed")


def _module_answers(brief: Dict[str, Any], module: str, *aliases: str) -> Dict[str, Any]:
    """兼容 brief.answers.M1 / brief.M1 / brief[模块名] / 扁平别名 四种形态。"""
    answers = brief.get("answers") if isinstance(brief.get("answers"), dict) else brief
    candidates = [module, *aliases]
    merged: Dict[str, Any] = {}
    for candidate in candidates:
        for container in (answers, brief):
            value = (container or {}).get(candidate) if isinstance(container, dict) else None
            if isinstance(value, dict):
                merged.update(value)
    return merged


_SURVEY_FACT_MAP_CACHE: Dict[str, Any] = {}


def _survey_fact_map() -> Dict[str, str]:
    """survey_schema.json 的 question_id → fact 路径（用于解析前端 modules 形状的 brief）。"""
    if _SURVEY_FACT_MAP_CACHE.get("map"):
        return _SURVEY_FACT_MAP_CACHE["map"]
    result: Dict[str, str] = {}
    try:
        schema_path = paths.WEB_DIR / "js" / "content" / "survey" / "survey_schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8-sig"))
        for question in schema.get("questions") or []:
            if isinstance(question, dict) and question.get("id") and question.get("fact"):
                result[str(question["id"])] = str(question["fact"])
    except Exception:
        result = {}
    _SURVEY_FACT_MAP_CACHE["map"] = result
    return result


_MATERIAL_LABELS = {
    "product_shot": "产品特写", "product_closeup": "产品特写", "hand_swatch": "手背试色",
    "swatch": "上手试色", "half_face": "半脸/前后对比", "before_after": "前后对比",
    "wear_test": "持妆实测", "ingredient_show": "成分展示", "unboxing": "开箱",
    "face_talk": "真人口播", "lifestyle_broll": "场景空镜", "demo": "演示",
}
_PRODUCT_LIB_CACHE: Dict[str, Any] = {}


def _product_library() -> Dict[str, Any]:
    if _PRODUCT_LIB_CACHE:
        return _PRODUCT_LIB_CACHE
    result: Dict[str, Any] = {"products": {}, "taxonomy": {}}
    try:
        path = paths.DATA_DIR / "product_library.json"
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        for product in raw.get("products") or []:
            if isinstance(product, dict) and product.get("id"):
                result["products"][str(product["id"])] = product
        for tag in (raw.get("material_suggestion_taxonomy") or []):
            if isinstance(tag, dict):
                label = tag.get("label") or tag.get("name")
                if label:
                    for key in (tag.get("tag"), tag.get("id"), tag.get("code")):
                        if key:
                            result["taxonomy"][str(key)] = label
        for tag in (raw.get("selling_point_taxonomy") or []):
            if isinstance(tag, dict):
                label = tag.get("label") or tag.get("name")
                if label:
                    for key in (tag.get("tag"), tag.get("id"), tag.get("code")):
                        if key:
                            result["taxonomy"][str(key)] = label
    except Exception:
        pass
    _PRODUCT_LIB_CACHE.update(result)
    return _PRODUCT_LIB_CACHE


def _unwrap_questionnaire_brief(brief: Dict[str, Any]) -> Dict[str, Any]:
    """兼容前端 localStorage 形状：{modules:{M1:{answers:{qid:{value,label}}},...}, brand, category}。"""
    modules = brief.get("modules")
    if not isinstance(modules, dict):
        return brief
    fact_map = _survey_fact_map()
    facts: Dict[str, Any] = {}
    for module_id, module in modules.items():
        if not isinstance(module, dict):
            continue
        answers = module.get("answers")
        if not isinstance(answers, dict):
            continue
        for question_id, entry in answers.items():
            value = entry.get("value") if isinstance(entry, dict) else entry
            if value in (None, "", [], {}):
                continue
            fact = fact_map.get(str(question_id))
            if fact:
                sections = fact.split(".")
                cursor = facts
                for part in sections[:-1]:
                    cursor = cursor.setdefault(part, {})
                    if not isinstance(cursor, dict):
                        break
                else:
                    cursor[sections[-1]] = value
            else:
                # 无 fact 映射时按模块兜底存放（m1→product 等）
                root = {"M1": "product", "M2": "audience", "M3": "selling", "M4": "materials",
                        "M5": "offer", "M6": "live", "M7": "shooting", "M8": "other"}.get(str(module_id))
                if root:
                    facts.setdefault(root, {})[str(question_id)] = value
    product = facts.get("product") or {}
    # 用产品库补齐名称/品类/价格带（前端 modules brief 只带 product_id）
    library = _product_library()
    product_meta = library["products"].get(str(product.get("id") or ""))
    if isinstance(product_meta, dict):
        product = dict(product)
        product.setdefault("name", product_meta.get("name"))
        product.setdefault("category", product_meta.get("category_name") or product_meta.get("category"))
        product.setdefault("price_band", product_meta.get("price_band"))
        facts["product"] = product
    taxonomy = library["taxonomy"]
    selling_raw = facts.get("selling") or {}
    raw_points = selling_raw.get("points") or []
    if isinstance(raw_points, list) and raw_points and taxonomy:
        mapped_points = [taxonomy.get(str(item), str(item)) for item in raw_points]
        selling_raw = dict(selling_raw)
        selling_raw["points"] = mapped_points
        facts["selling"] = selling_raw
    audience = facts.get("audience") or {}
    selling = facts.get("selling") or {}
    materials = facts.get("materials") or {}
    offer = facts.get("offer") or {}
    live = facts.get("live") or {}
    shooting = facts.get("shooting") or {}
    other = facts.get("other") or {}
    materials_raw = (materials.get("items") or materials.get("available") or
                     materials.get("materials") or [])
    if isinstance(materials_raw, list):
        materials = [taxonomy.get(str(item)) or _MATERIAL_LABELS.get(str(item), str(item))
                     for item in materials_raw]
    else:
        materials = materials_raw if isinstance(materials_raw, list) else []
    flat: Dict[str, Any] = {
        "schema_version": brief.get("schema_version") or "1.0.0",
        "answers": brief.get("answers") or {},
        "facts": facts,
        "M1": product, "M2": audience, "M3": selling, "M4": {"items": materials} if materials else materials,
        "M5": offer, "M6": live, "M7": shooting, "M8": other,
        "category": product.get("category") or brief.get("category"),
        "product_name": product.get("name") or product.get("product_name") or brief.get("product_name"),
        "product_id": product.get("id") or product.get("product_id"),
        "audience": audience.get("persona") or audience.get("audience") or brief.get("audience"),
        "audience_mode": audience.get("type"),
        "problem": audience.get("problem") or audience.get("pain_point"),
        "points": selling.get("points") or selling.get("selling_points") or [],
        "concern": selling.get("concern"),
        "materials": materials if isinstance(materials, list) else [],
        "activity_confirmed": str(offer.get("confirm_state") or offer.get("mode") or "").lower() in
                              ("confirmed", "已确认", "true"),
        "activity_details": offer.get("details") or {},
        "live_mode": {"live": "live", "preview": "scheduled", "scheduled": "scheduled"}.get(
            str(live.get("status") or "").lower(), "undetermined"),
        "live_time": live.get("start_time"),
        "on_camera": str(shooting.get("face") or shooting.get("on_camera") or "").lower() not in
                     ("no_face", "no", "false"),
        "restrictions": shooting.get("limits") or [],
        "props": shooting.get("props") or [],
        "duration": other.get("duration_pref") or other.get("duration"),
        "style": other.get("style") or other.get("style_pref"),
        "must": other.get("must_include") or [],
        "never": other.get("never_include") or [],
        "brand": brief.get("brand"),
    }
    return flat


def normalize_brief(brief: Any) -> Dict[str, Any]:
    """把各种 brief 形态归一成评估器需要的扁平画像（缺失给安全默认并标记）。"""
    brief = brief if isinstance(brief, dict) else {}
    if isinstance(brief.get("modules"), dict):
        brief = _unwrap_questionnaire_brief(brief)
    m1 = _module_answers(brief, "m1_product", "M1", "m1", "product")
    m2 = _module_answers(brief, "m2_audience", "M2", "m2", "audience")
    m3 = _module_answers(brief, "m3_selling_point", "M3", "m3", "selling")
    m4 = _module_answers(brief, "m4_materials", "M4", "m4", "material", "materials")
    m5 = _module_answers(brief, "m5_activity", "M5", "m5", "activity", "offer", "benefit")
    m6 = _module_answers(brief, "m6_live", "M6", "m6", "live")
    m7 = _module_answers(brief, "m7_shooting", "M7", "m7", "shooting")
    m8 = _module_answers(brief, "m8_other", "M8", "m8", "other", "style")
    flat = brief.get("answers") if isinstance(brief.get("answers"), dict) else brief

    def pick(*keys: str, default: Any = None) -> Any:
        for source in (m1, m2, m3, m4, m5, m6, m7, m8, flat):
            value = _first(source, *keys) if isinstance(source, dict) else None
            if value not in (None, "", [], {}):
                return value
        return default

    category = pick("category", "category_id", "品类", "product_category", default="底妆")
    product_name = pick("product_name", "product", "name", "产品", "主推产品", "product_id")
    audience_mode = pick("audience_mode", "mode", "population_mode", default="")
    audience_text = pick("audience", "segment", "人群", "target_audience", "audience_desc")
    problem = pick("problem", "pain_point", "痛点", "concern_text", "main_problem")
    scene = pick("scene", "使用场景", "usage_scene")
    points = _as_list(pick("points", "selling_points", "卖点", "core_points", "selected_points"))
    concern = pick("concern", "purchase_concern", "顾虑", "购买顾虑")
    materials = _as_list(pick("materials", "material_items", "素材", "items", "available_materials"))
    material_none = _boolish(pick("no_material", "materials_none", "暂无", "none", default=False)) or \
        any(str(item) in ("暂无", "none", "无", "无素材") for item in materials)
    activity_status = str(pick("activity_status", "activity", "mode", "confirm_state", "status",
                               "权益状态", "offer_status", default="")).strip()
    activity_details = pick("activity_details", "details", "活动详情", "offer_details", default={})
    details_present = bool(activity_details)
    if not isinstance(activity_details, dict):
        # 问卷允许自由文本活动详情（如「到手价 89，送卸妆湿巾」）；提取数字/赠品线索
        text_details = str(activity_details or "")
        activity_details = {}
        if text_details.strip():
            price_match = re.search(r"(\d+(?:\.\d+)?)\s*元?", text_details)
            if price_match:
                activity_details["price"] = price_match.group(1)
            if "送" in text_details or "赠" in text_details:
                activity_details["gifts"] = [part.strip() for part in re.split(r"[，,；;、]", text_details)
                                             if "送" in part or "赠" in part][:4] or ["赠品"]
            if any(word in text_details for word in ("今晚", "限时", "点前", "开播", "立即")):
                activity_details["time"] = text_details
    gifts = _as_list(_first(activity_details, "gifts", "gift", "赠品") or pick("gifts", "赠品"))
    price = _first(activity_details, "price", "活动价", "价格") or pick("price", "活动价")
    origin_price = _first(activity_details, "origin_price", "原价") or pick("origin_price", "原价")
    time_info = _first(activity_details, "time", "时间", "活动时间") or pick("activity_time", "活动时间")
    limits = _first(activity_details, "limits", "限制", "活动限制") or pick("activity_limits")
    live_status = str(pick("live_status", "status", "直播状态", "live_mode", default="")).strip()
    live_time = pick("live_time", "start_time", "开播时间", "预告时间")
    on_camera_raw = pick("on_camera", "face", "出镜", "can_face", "shooting_face", default=None)
    on_camera = True if on_camera_raw is None else _boolish(on_camera_raw)
    if str(on_camera_raw or "").strip() in ("不露脸", "no_face", "no", "否", "不能出镜"):
        on_camera = False
    restrictions = _as_list(pick("restrictions", "限制", "拍摄限制"))
    props = _as_list(pick("props", "道具", "available_props"))
    duration = pick("duration", "duration_s", "duration_pref", "时长", default=None)
    try:
        duration = int(float(duration))
    except (TypeError, ValueError):
        duration = 30
    if duration not in (30, 60):
        duration = 60 if duration and duration > 45 else 30
    style = str(pick("style", "风格", "tone", default="") or "")
    must_include = _as_list(pick("must_include", "must", "必须包含", "必须"))
    never_include = _as_list(pick("never_include", "never", "禁止", "不要"))
    goal = str(pick("goal", "目标", "target", default=""))
    activity_confirmed = bool(price or gifts) and not any(
        word in activity_status for word in ("未定", "暂未", "不确定", "unknown", "none"))
    if activity_status and any(word in activity_status for word in ("未定", "暂未", "不确定", "none", "unknown")):
        activity_confirmed = False
    no_activity = bool(pick("no_activity", "无活动", default=False)) or not activity_confirmed
    # 直播状态归一
    live_key = live_status
    if any(word in live_key for word in ("直播中", "live", "正在播")):
        live_mode = "live"
    elif any(word in live_key for word in ("预告", "scheduled", "计划", "预告时间")):
        live_mode = "scheduled"
    elif live_time:
        live_mode = "scheduled"
    else:
        live_mode = "undetermined"
    # 从产品库/产品名推断品类
    category_key = str(category or "")
    if any(word in category_key for word in ("气垫",)):
        category_key = "气垫"
    elif any(word in category_key for word in ("散粉", "定妆")):
        category_key = "散粉"
    elif any(word in category_key for word in ("妆前", "隔离")):
        category_key = "妆前"
    elif any(word in category_key for word in ("遮瑕",)):
        category_key = "遮瑕"
    else:
        category_key = category_key or "粉底液"
    defaults_applied: List[str] = []
    if not product_name:
        defaults_applied.append("未指定主推产品 → 按品类通用产品脚本")
    if not problem:
        defaults_applied.append("未提供核心痛点 → 用通用人群钩子")
    if not materials or material_none:
        defaults_applied.append("未提供素材/素材受限 → 使用替代方案（产品图/手部/字幕）")
    if not activity_confirmed:
        defaults_applied.append("活动信息未确认 → 生成不含价格/赠品数字的版本")
    if not on_camera:
        defaults_applied.append("不露脸 → 使用产品/手部/场景素材与字幕")
    return {
        "category": category_key,
        "product_name": str(product_name or "").strip(),
        "audience": str(audience_text or "").strip(),
        "audience_mode": str(audience_mode or "").strip(),
        "problem": str(problem or "").strip(),
        "scene": str(scene or "").strip(),
        "points": [str(item) for item in points][:8],
        "concern": str(concern or "").strip(),
        "materials": [str(item) for item in materials if not str(item).startswith(("暂无", "无素材"))][:10],
        "material_none": bool(material_none or not materials),
        "activity_confirmed": activity_confirmed,
        "activity_status": activity_status,
        "gifts": [str(item) for item in gifts][:8],
        "price": price,
        "origin_price": origin_price,
        "activity_time": time_info,
        "activity_limits": limits,
        "live_mode": live_mode,
        "live_time": live_time,
        "on_camera": bool(on_camera),
        "restrictions": [str(item) for item in restrictions][:8],
        "props": [str(item) for item in props][:8],
        "duration": duration,
        "style": style,
        "must_include": [str(item) for item in must_include][:8],
        "never_include": [str(item) for item in never_include][:8],
        "goal": goal,
        "defaults_applied": defaults_applied,
    }


def _features(profile: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """brief → 伪内容特征（只使用内置 feature registry 定义的字段）。"""
    duration = int(profile["duration"])
    points = profile["points"]
    materials = profile["materials"]
    has_demo = (not profile["material_none"]) and (
        any(_contains(item, "演示", "试色", "对比", "上手", "持妆", "质地", "实测") for item in materials)
        or any(_contains(item, "演示", "对比", "实测", "持妆") for item in points))
    has_comparison = any(_contains(item, "对比") for item in materials + points)
    has_number = bool(profile["price"] or profile["gifts"]) or any(
        re.search(r"\d", str(item)) for item in points)
    mechanism = 1
    if points:
        mechanism += 1
    if profile["activity_confirmed"] and (profile["gifts"] or profile["price"] or profile["origin_price"]):
        mechanism += 1
    proof = 1
    if has_demo:
        proof += 1
    if has_comparison:
        proof += 1
    hook_strength = 1
    if profile["problem"]:
        hook_strength = 3 if len(profile["problem"]) >= 8 else 2
    elif points:
        hook_strength = 2 if profile["activity_confirmed"] else 1
    hook_type = "其他弱关联"
    if profile["problem"]:
        hook_type = "痛点直击"
    elif profile["activity_confirmed"] and (profile["gifts"] or profile["price"]):
        hook_type = "优惠稀缺前置"
    elif has_demo:
        hook_type = "效果展示"
    elif profile["audience"]:
        hook_type = "真人体验背书" if profile["on_camera"] else "效果展示"
    cta_strength = {"live": 2, "scheduled": 2, "undetermined": 1}[profile["live_mode"]]
    if profile["live_mode"] == "live" and (profile["activity_confirmed"] or profile["gifts"]):
        cta_strength = 3
    cta_exclusive = 1 if (profile["activity_confirmed"] and (profile["gifts"] or profile["origin_price"])) else 0
    if profile["live_mode"] == "scheduled":
        cta_strength = max(cta_strength, 2)
    if profile["material_none"]:
        first3s = "纯文字/标题卡" if not profile["product_name"] else "产品特写"
        demo_type = "无演示"
        product_visibility = 1
        visual_quality = 2
    else:
        first3s = "上妆演示" if has_demo else ("真人口播" if profile["on_camera"] else "产品特写")
        demo_type = ("试色对比" if has_comparison else "上妆过程") if has_demo else "无演示"
        product_visibility = 3 if has_demo else 2
        visual_quality = 3 if profile["props"] else 2
    features: Dict[str, Dict[str, Any]] = {
        "has_transcript": _feat(1, feature_id="has_transcript"),
        "duration_s": _feat(duration, feature_id="duration_s"),
        "word_count": _feat(int(duration * 5.4), feature_id="word_count"),
        "speech_rate": _feat(5.4, feature_id="speech_rate"),
        "transcript_quality": _feat(2, feature_id="transcript_quality"),
        "hook_type": _feat(hook_type, feature_id="hook_type"),
        "hook_strength": _feat(hook_strength, feature_id="hook_strength"),
        "pain_point": _feat(1 if profile["problem"] else 0, feature_id="pain_point"),
        "audience_callout": _feat(1 if profile["audience"] else 0, feature_id="audience_callout"),
        "product_intro_type": _feat(
            "效果实测对比" if has_demo and has_comparison else
            ("教程演示" if _contains(profile["style"], "教程", "教学") else
             ("功能机制" if any(_contains(point, "成分", "科技", "配方", "持妆", "遮瑕") for point in points) else
              ("福利主导证据不足" if profile["activity_confirmed"] and not has_demo else "常规产品介绍"))),
            feature_id="product_intro_type"),
        "has_demo_proof": _feat(1 if has_demo else 0, feature_id="has_demo_proof"),
        "has_comparison": _feat(1 if has_comparison else 0, feature_id="has_comparison"),
        "has_specific_number": _feat(1 if has_number else 0, feature_id="has_specific_number"),
        "proof_strength": _feat(proof, feature_id="proof_strength"),
        "mechanism_strength": _feat(mechanism, feature_id="mechanism_strength"),
        "benefit_led_weak_product": _feat(
            1 if profile["activity_confirmed"] and not has_demo and not points else 0,
            feature_id="benefit_led_weak_product"),
        "cta_strength": _feat(cta_strength, feature_id="cta_strength"),
        "cta_live_instruction": _feat(1 if profile["live_mode"] == "live" else 0, feature_id="cta_live_instruction"),
        "cta_time_info": _feat(1 if profile["live_mode"] == "scheduled" else 0, feature_id="cta_time_info"),
        "cta_urgency": _feat(1 if profile["activity_time"] or profile["live_mode"] == "live" else 0, feature_id="cta_urgency"),
        "cta_exclusive": _feat(cta_exclusive, feature_id="cta_exclusive"),
        "has_gift_bundle": _feat(1 if profile["gifts"] else 0, feature_id="has_gift_bundle"),
        "has_price_anchor": _feat(1 if (profile["price"] or profile["origin_price"]) else 0, feature_id="has_price_anchor"),
        "has_urgency": _feat(1 if (profile["activity_time"] or profile["live_mode"] == "live") else 0, feature_id="has_urgency"),
        "stage_completeness": _feat(4, feature_id="stage_completeness"),
        "info_focus": _feat(2 if len(points) <= 2 else 1, feature_id="info_focus"),
        "v_text_consistency": _feat(2, feature_id="v_text_consistency"),
        "first3s_visual": _feat(first3s, feature_id="first3s_visual"),
        "first3s_face": _feat(1 if (profile["on_camera"] and not profile["material_none"]) else 0, feature_id="first3s_face"),
        "first3s_product": _feat(1 if not profile["material_none"] else 0, feature_id="first3s_product"),
        "face_presence": _feat(1 if profile["on_camera"] else 0, feature_id="face_presence"),
        "face_frame_ratio": _feat(0.35 if profile["on_camera"] else 0.0, feature_id="face_frame_ratio"),
        "person_demo": _feat(1 if (profile["on_camera"] and has_demo) else 0, feature_id="person_demo"),
        "product_visibility": _feat(product_visibility, feature_id="product_visibility"),
        "demo_type": _feat(demo_type, feature_id="demo_type"),
        "demo_presence": _feat(1 if has_demo else 0, feature_id="demo_presence"),
        "before_after": _feat(1 if has_comparison else 0, feature_id="before_after"),
        "scene": _feat("剧情场景" if _contains(profile["style"], "剧情") else "棚拍/纯色背景", feature_id="scene"),
        "subtitle_presence": _feat(1, feature_id="subtitle_presence"),
        "subtitle_density": _feat(2, feature_id="subtitle_density"),
        "price_offer_sticker": _feat(1 if profile["activity_confirmed"] else 0, feature_id="price_offer_sticker"),
        "title_card": _feat(1, feature_id="title_card"),
        "countdown_or_urgency": _feat(1 if profile["activity_time"] else 0, feature_id="countdown_or_urgency"),
        "live_guide_visual": _feat(1 if profile["live_mode"] in ("live", "scheduled") else 0, feature_id="live_guide_visual"),
        "brand_logo_visual": _feat(1, feature_id="brand_logo_visual"),
        "cut_rate": _feat(0.32 if profile["duration"] == 30 else 0.26, feature_id="cut_rate"),
        "visual_pace": _feat(2, feature_id="visual_pace"),
        "brightness": _feat(0.56, feature_id="brightness"),
        "colorfulness": _feat(0.24, feature_id="colorfulness"),
        "sharpness": _feat(0.62, feature_id="sharpness"),
        "closeup_ratio": _feat(0.45 if not profile["material_none"] else 0.2, feature_id="closeup_ratio"),
        "visual_quality_score": _feat(visual_quality, feature_id="visual_quality_score"),
        "proof_moment_visual": _feat(1 if has_demo else 0, feature_id="proof_moment_visual"),
        "live_room_visual_cue": _feat(1 if profile["live_mode"] != "undetermined" else 0, feature_id="live_room_visual_cue"),
        "visual_cta_strength": _feat(2 if profile["live_mode"] == "live" else 1, feature_id="visual_cta_strength"),
        "shade_or_fit": _feat(1 if any(_contains(item, "色号", "肤色", "适配") for item in points + materials) else 0,
                              feature_id="shade_or_fit"),
        "self_use_evidence": _feat(1 if (profile["on_camera"] and profile["materials"]) else 0, feature_id="self_use_evidence"),
        "has_experience_recommend": _feat(1 if profile["on_camera"] else 0, feature_id="has_experience_recommend"),
    }
    return features


def build_feature_doc(brief: Any) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    profile = normalize_brief(brief)
    doc = {
        "schema_version": "1.0.0",
        "video_id": "brief-" + (profile.get("product_name") or profile.get("category") or "plan")[:40],
        "category_id": str(paths.cfg("skill.category_id", "beauty_base")),
        "mode": {"text": "estimated", "visual": "semantic_only"},
        "features": _features(profile),
        "quality": {"coverage": 1.0, "missing": [], "warnings": ["brief_bridge_pseudo_features"]},
    }
    return doc, profile


# ---------------------------------------------------------------------------
# 调内置 skill：classify / v1 score / v2 content factors / advice
# ---------------------------------------------------------------------------
def _run_skill_eval(feature_doc: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"feature_doc": feature_doc}
    job = paths.new_job_dir("brief_bridge")
    try:
        fv_path = skill_bridge._write_json(job / "features.json", feature_doc)
        timeout = float(paths.cfg("skill.timeout_s", skill_bridge.DEFAULT_SKILL_TIMEOUT))
        # 1) 分类
        cls_path = job / "classify.json"
        try:
            result = skill_bridge._run_script(
                "classify_video.py", ["--features", str(fv_path), "--out", str(cls_path), "--quiet"],
                timeout=timeout, cwd=job)
            if result["returncode"] in (0, 3):
                out["classify"] = skill_bridge._read_json(cls_path, {}) or {}
        except Exception:
            out["classify"] = {}
        # 2) v1 内容评分（钩子力/画面说服力）
        v1_path = job / "score_v1.json"
        try:
            result = skill_bridge._run_script(
                "score.py", ["--engine", "v1", "--features", str(fv_path), "--out", str(v1_path), "--quiet"],
                timeout=timeout, cwd=job)
            if result["returncode"] in (0, 3):
                out["score_v1"] = skill_bridge._read_json(v1_path, {}) or {}
        except Exception:
            out["score_v1"] = {}
        # 3) v2 多因子（内容代理维度 + F1-F5）
        v2_path = job / "score_v2.json"
        args = ["--engine", "v2", "--features", str(fv_path), "--out", str(v2_path), "--quiet"]
        if isinstance(out.get("classify"), dict) and out["classify"]:
            args += ["--classify", str(cls_path)]
        try:
            result = skill_bridge._run_script("score.py", args, timeout=timeout, cwd=job)
            if result["returncode"] in (0, 3):
                out["score_v2"] = skill_bridge._read_json(v2_path, {}) or {}
        except Exception:
            out["score_v2"] = {}
        # 4) 建议（与拍摄后诊断同一建议库）
        advice_path = job / "advice_v2.json"
        if out.get("score_v2") and out.get("classify"):
            try:
                result = skill_bridge._run_script(
                    "advice_v2.py",
                    ["--features", str(fv_path), "--scores", str(v2_path),
                     "--classify", str(cls_path), "--out", str(advice_path), "--quiet"],
                    timeout=timeout, cwd=job)
                if result["returncode"] in (0, 3):
                    out["advice_v2"] = skill_bridge._read_json(advice_path, {}) or {}
            except Exception:
                out["advice_v2"] = {}
        return out
    finally:
        paths.remove_tree(job)


# ---------------------------------------------------------------------------
# 建议（skill 建议库 + 短板补充，保证 ≥5 条）
# ---------------------------------------------------------------------------
_SUPPLEMENT_RULES = [
    {"match": lambda p, f: f.get("F1_hook", 60) < 55,
     "priority": "P0", "dimension_id": "D-D", "stage": "S1", "category": "钩子",
     "issue": "开头 3 秒没有明确痛点/利益，容易被划走",
     "suggestion": "把第一句改成「谁 + 什么问题 + 一个强利益」，前 3 秒内出画面证据",
     "before": "开场铺垫产品/品牌", "after": "混油皮一到下午就卡粉？这条 30 秒告诉你怎么扛住 8 小时",
     "why": "钩子力是最强的内容侧抓手（v1 权重最高），前 3 秒决定完播与进房意愿",
     "expected_gain": "钩子力档位 +1（方向性）"},
    {"match": lambda p, f: f.get("F2_proof", 60) < 55,
     "priority": "P0", "dimension_id": "D-A", "stage": "S3", "category": "证明",
     "issue": "缺少可验证的证据（演示/对比/实测），观众难以相信卖点",
     "suggestion": "补 3–5 秒证明镜头：上手试色/前后对比/持妆测试，台词同步说清「看到了什么」",
     "before": "口播讲卖点但没有画面证据", "after": "注意看手背这两块——左边涂了、右边没涂，8 小时后对比",
     "why": "证明力直接支撑导流份额与引流效率两个维度", "expected_gain": "证明力档位 +1（方向性）"},
    {"match": lambda p, f: f.get("F3_mechanism", 60) < 55,
     "priority": "P1", "dimension_id": "D-C", "stage": "S3", "category": "机制",
     "issue": "优惠/机制讲不清或力度不够，观众缺少下单理由",
     "suggestion": "用「原价→活动价→赠品→限时」四段式讲清机制（活动未确认则先说清权益方向，不写数字）",
     "before": "含混带过「有优惠」", "after": "这支持妆粉底液今天到手价 89，再送卸妆湿巾和试用装，只到今晚 12 点",
     "why": "机制清晰度影响规模承接与转化效率", "expected_gain": "机制力档位 +1（方向性）"},
    {"match": lambda p, f: f.get("F5_structure", 60) < 55,
     "priority": "P1", "dimension_id": "D-B", "stage": "S2", "category": "结构",
     "issue": "四阶段不完整或卖点分散，观众记不住重点",
     "suggestion": "按「钩子→产品与人群→证明与机制→进房引导」四段重组，只打透 1–2 个卖点",
     "before": "卖点堆砌、没有进房引导", "after": "核心就一件事：混油皮持妆；最后 3 秒明确说「点进直播间看色号」",
     "why": "结构完整度与卖点聚焦度共同决定内容侧得分", "expected_gain": "结构力档位 +1（方向性）"},
    {"match": lambda p, f: f.get("F4_visual", 60) < 55,
     "priority": "P1", "dimension_id": "D-A", "stage": "S2", "category": "画面",
     "issue": "画面质感/产品露出不足，影响停留与信任",
     "suggestion": "产品占画面 1/3 以上、补打光与干净背景；素材受限时用产品图+手部演示+大字幕替代",
     "before": "产品小、背景杂", "after": "开箱特写 + 手背试色 + 字幕写「遮瑕/持妆/好推开」",
     "why": "画面力影响停留与转化", "expected_gain": "画面力档位 +1（方向性）"},
    {"match": lambda p, f: f.get("F5_structure", 60) < 55 or (p.get("live_mode") == "undetermined"),
     "priority": "P0", "dimension_id": "D-C", "stage": "S4", "category": "CTA",
     "issue": "结尾进房引导不明确，导流最后一公里漏掉",
     "suggestion": "结尾 3–5 秒给明确动作指令 + 直播状态话术：直播中「现在点进直播间」/预告「X 点开播，先点关注」/未定「点进主页看开播提醒」",
     "before": "结尾只说「感兴趣看看」", "after": "今晚 8 点开播，点进直播间报「视频来的」再送你一份小样",
     "why": "CTA 明确度直接对应规模承接与进房效率", "expected_gain": "CTA 明确度 +1（方向性）"},
    {"match": lambda p, f: not p.get("activity_confirmed"),
     "priority": "P1", "dimension_id": "D-C", "stage": "S3", "category": "合规",
     "issue": "活动信息尚未确认，脚本不能写具体价格/赠品数字",
     "suggestion": "先按「无数字版」拍摄，开拍前与运营确认价格/赠品/时效；确认后替换对应句子",
     "before": "口头提到「很便宜」", "after": "今天直播间有专属到手价，具体价格以直播间为准",
     "why": "未确认活动写数字易违规或引发投诉", "expected_gain": "降低合规风险（不承诺效果）"},
    {"match": lambda p, f: not p.get("on_camera"),
     "priority": "P1", "dimension_id": "D-A", "stage": "S2", "category": "拍摄",
     "issue": "不露脸时缺少真人信任感",
     "suggestion": "用手部演示 + 产品特写 + 前后对比 + 第一人称字幕补足真实感",
     "before": "纯产品图轮播", "after": "镜头只拍手和产品，字幕用「我自己混油皮，下午三点补了这一次」",
     "why": "真实感可通过手部演示与过程镜头部分替代", "expected_gain": "画面力与信任度提升（方向性）"},
]


def _supplement_advice(profile: Dict[str, Any], factors: Dict[str, float], existing: List[Dict[str, Any]],
                       limit: int = 6) -> List[Dict[str, Any]]:
    seen = {str(item.get("id") or item.get("issue")) for item in existing}
    out = list(existing)
    for rule in _SUPPLEMENT_RULES:
        try:
            matched = rule["match"](profile, factors)
        except Exception:
            matched = False
        if not matched:
            continue
        item_id = "BB-" + str(len(out) + 1).zfill(2)
        if item_id in seen:
            continue
        out.append({
            "id": item_id,
            "priority": rule["priority"],
            "priority_plain": {"P0": "立改", "P1": "提升", "P2": "加分"}.get(rule["priority"], "提升"),
            "stage": rule["stage"],
            "stage_plain": (STAGES.get(rule["stage"]) or {}).get("plain"),
            "category": rule["category"],
            "dimension_id": rule["dimension_id"],
            "dimension_plain": (DIMS.get(rule["dimension_id"]) or {}).get("plain"),
            "issue": rule["issue"],
            "suggestion": rule["suggestion"],
            "before": rule["before"],
            "after": rule["after"],
            "why": rule["why"],
            "expected_gain": rule["expected_gain"],
            "time_windows": [],
            "engine": "brief_bridge",
            "glossary_ids": [rule["dimension_id"], rule["stage"], "dei"],
        })
        if len(out) >= max(5, limit):
            break
    return out[:limit]


def _factor_scores(score_v2: Dict[str, Any]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for factor in score_v2.get("content_factors") or []:
        if isinstance(factor, dict) and factor.get("id") and factor.get("score") is not None:
            out[str(factor["id"])] = round(float(factor["score"]), 1)
    return out


def _stage_scores(profile: Dict[str, Any], features: Dict[str, Any], score_v2: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    def value(fid: str, default: float = 1.0) -> float:
        item = features.get(fid) or {}
        try:
            return float(item.get("value"))
        except (TypeError, ValueError):
            return default
    s1 = min(100.0, value("hook_strength", 1) / 3.0 * 100.0)
    s2 = min(100.0, 25 + 20 * len(profile["points"][:2]) + (20 if profile["product_name"] else 10)
             + min(20.0, value("product_visibility", 1) / 3.0 * 20))
    s3_proof = value("proof_strength", 1) / 3.0 * 60.0
    s3_mech = value("mechanism_strength", 1) / 3.0 * 40.0
    s3 = min(100.0, s3_proof + s3_mech)
    s4 = min(100.0, value("cta_strength", 1) / 3.0 * 100.0)
    conf = round(0.5 + 0.4 * max(s1, s2, s3, s4) / 100.0, 2)
    return {
        "S1": {"score": round(s1, 1), "label": "强" if s1 >= 70 else ("中" if s1 >= 45 else "弱")},
        "S2": {"score": round(s2, 1), "label": "强" if s2 >= 70 else ("中" if s2 >= 45 else "弱")},
        "S3": {"score": round(s3, 1), "label": "强" if s3 >= 70 else ("中" if s3 >= 45 else "弱")},
        "S4": {"score": round(s4, 1), "label": "强" if s4 >= 70 else ("中" if s4 >= 45 else "弱")},
        "confidence": conf,
    }


def _clamp_score(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(value)))


def _v1_thresholds() -> Dict[str, float]:
    defaults = {"S": 80.3, "A": 73.2, "B": 67.4, "C": 64.7}
    try:
        frozen = data_store.frozen_metrics()
        thresholds = frozen.get("thresholds") or {}
        v1 = thresholds.get("v1_2dim_scorecard") or thresholds.get("v1") or {}
        merged = {key: float(v1.get(key)) for key in ("S", "A", "B", "C") if v1.get(key) is not None}
        return {**defaults, **merged}
    except Exception:
        return defaults


def _v1_grade(score: float) -> Tuple[str, str]:
    thresholds = _v1_thresholds()
    if score >= thresholds["S"]:
        return "S", "S-标杆"
    if score >= thresholds["A"]:
        return "A", "A-优秀"
    if score >= thresholds["B"]:
        return "B", "B-合格"
    if score >= thresholds["C"]:
        return "C", "C-偏低"
    return "D", "D-待优化"


def _rule_stage_scores(profile: Dict[str, Any]) -> Dict[str, float]:
    """§2.3 确定性规则：S1 钩子 / S2 产品 / S3 证明与机制 / S4 CTA（0-100，封顶 100）。"""
    materials_text = " ".join(profile["materials"] + profile["points"])
    has_demo = (not profile["material_none"]) and any(
        word in materials_text for word in ("演示", "试色", "对比", "上手", "实测", "持妆", "质地"))
    has_comparison = "对比" in materials_text
    has_specific_point = any(len(point) >= 4 for point in profile["points"])
    price_front = bool(profile["price"] or profile["gifts"])
    # S1 钩子
    s1 = 20.0
    if profile["problem"]:
        s1 += 25
    if price_front:
        s1 += 20
    if not profile["material_none"]:
        s1 += 15
    if profile["audience"]:
        s1 += 10
    s1 += 10  # 计划默认带字幕卖点（低风险假设）
    if profile["problem"] and len(profile["problem"]) >= 8:
        s1 += 5
    if not profile["problem"] and not price_front:
        s1 = 20.0
    # S2 产品
    s2 = 25.0
    if profile["product_name"]:
        s2 += 20
    if has_specific_point:
        s2 += 20
    if not profile["material_none"]:
        s2 += 15
    if profile["points"]:
        s2 += 10
    # S3 证明与机制
    s3 = 20.0
    if has_comparison:
        s3 += 25
    if has_demo:
        s3 += 20
    if any(word in materials_text for word in ("数据", "成分", "实测", "测试")):
        s3 += 15
    if profile["activity_confirmed"] and (profile["price"] or profile["gifts"]):
        s3 += 20
    elif profile["activity_confirmed"]:
        s3 += 10
    # S4 CTA
    s4 = 10.0
    if profile["live_mode"] in ("live", "scheduled"):
        s4 += 25
    if profile["live_time"]:
        s4 += 10
    if profile["activity_confirmed"] or profile["live_mode"] == "live":
        s4 += 20
    if profile["live_mode"] in ("live", "scheduled"):
        s4 += 20
    elif profile["live_mode"] == "undetermined":
        s4 += 5
    return {
        "S1_hook": round(_clamp_score(s1), 1),
        "S2_product": round(_clamp_score(s2), 1),
        "S3_proof_mech": round(_clamp_score(s3), 1),
        "S4_cta": round(_clamp_score(s4), 1),
    }


def _rule_factors(profile: Dict[str, Any], stages: Dict[str, float]) -> Dict[str, float]:
    materials_text = " ".join(profile["materials"] + profile["points"])
    pain = 25.0
    if profile["problem"]:
        pain += 35
        if len(profile["problem"]) >= 8:
            pain += 15
    if profile["audience"]:
        pain += 15
    if profile["scene"]:
        pain += 10
    shoot_quality = 40.0
    if not profile["material_none"]:
        shoot_quality += 15
    if profile["on_camera"]:
        shoot_quality += 15
    if "对比" in materials_text:
        shoot_quality += 10
    if profile["props"]:
        shoot_quality += 10
    if profile["restrictions"]:
        shoot_quality -= 10
    proof = 30.0
    if "对比" in materials_text:
        proof += 25
    if any(word in materials_text for word in ("演示", "试色", "上手", "实测")):
        proof += 20
    if any(word in materials_text for word in ("数据", "成分", "测试")):
        proof += 15
    mechanism = 30.0
    if profile["activity_confirmed"]:
        mechanism += 30
        if profile["price"]:
            mechanism += 10
        if profile["gifts"]:
            mechanism += 10
        if profile["activity_time"]:
            mechanism += 10
    elif profile["activity_status"]:
        mechanism += 10
    return {
        "hook": stages["S1_hook"],
        "pain": round(_clamp_score(pain), 1),
        "proof": round(_clamp_score(proof), 1),
        "mechanism": round(_clamp_score(mechanism), 1),
        "cta": stages["S4_cta"],
        "shoot_quality": round(_clamp_score(shoot_quality), 1),
    }


def _class_candidates(profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    """§2.1 规则映射 → K1–K6 候选分布（确定性，不是训练模型输出）。"""
    materials_text = " ".join(profile["materials"] + profile["points"])
    scores = {f"K{i}": 0.08 for i in range(1, 7)}
    if profile["activity_confirmed"] or profile["gifts"] or profile["price"]:
        scores["K1"] += 0.45
    if any(word in materials_text for word in ("对比", "实测", "试色", "演示")):
        scores["K2"] += 0.45
    if any(word in (profile["style"] + " " + materials_text) for word in ("教程", "教学", "步骤", "选色")):
        scores["K3"] += 0.38
    if any(word in (profile["style"] + " " + profile["scene"]) for word in ("剧情", "悬念", "故事")):
        scores["K4"] += 0.30
    if profile["on_camera"] and profile["materials"]:
        scores["K5"] += 0.30
    if not profile["on_camera"] or profile["material_none"]:
        scores["K6"] += 0.40
    total = sum(scores.values()) or 1.0
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return [{"K": key, "prob": round(value / total, 3)} for key, value in ranked]


def _rule_intent(profile: Dict[str, Any], stages: Dict[str, float]) -> Tuple[str, str]:
    """§2.2 意图规则 → (A|B1|B2|C, 解释)。"""
    has_benefit = bool(profile["activity_confirmed"] or profile["gifts"] or profile["price"])
    if profile["live_mode"] == "live":
        return ("A", "直播中 + 进房权益 → 强进房 A") if has_benefit else ("B1", "直播中但权益不具体 → 弱进房 B1")
    if profile["live_mode"] == "scheduled":
        return ("A", "预告 + 开播时间明确 → 强进房 A") if profile["live_time"] else ("B1", "预告但时间不明确 → B1")
    if str(profile["goal"]).lower() in ("add_cart", "cart", "挂车"):
        return ("B1", "挂车/商品卡导向 → B1")
    if stages.get("S4_cta", 0) >= 55:
        return ("B1", "未定直播但 CTA 较强 → B1")
    return ("C", "未定直播且 CTA 弱 → 可能无导流意图 C")


def _strengths_and_gaps(profile: Dict[str, Any], factors: Dict[str, float],
                        stages: Dict[str, float]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    factor_plain = {
        "hook": ("钩子", "开头抓人"),
        "pain": ("人群痛点", "对谁说、解决什么问题"),
        "proof": ("证明", "演示/对比/实测证据"),
        "mechanism": ("机制", "优惠与购买理由"),
        "cta": ("进房引导", "明确的进房动作"),
    }
    stage_plain = {
        "S1_hook": "S1 开头钩子", "S2_product": "S2 产品与人群",
        "S3_proof_mech": "S3 证明与机制", "S4_cta": "S4 进房引导",
    }
    items = []
    for key, value in factors.items():
        if key == "shoot_quality":
            continue
        name, plain = factor_plain.get(key, (key, key))
        items.append({"dim": key, "name": name, "plain": plain, "score": value, "kind": "factor"})
    for key, value in stages.items():
        items.append({"dim": key, "name": stage_plain.get(key, key), "plain": stage_plain.get(key, key),
                      "score": value, "kind": "stage"})
    items.sort(key=lambda item: item["score"], reverse=True)
    strengths = [{"dim": item["dim"], "name": item["name"],
                  "why": f"{item['plain']}规则强度 {item['score']}，是本次计划的主要优势",
                  "score": item["score"]} for item in items[:3]]
    lowest = sorted(items, key=lambda item: item["score"])[:3]
    gaps = []
    for item in lowest:
        severity = "P0" if item["score"] < 45 else ("P1" if item["score"] < 65 else "P2")
        gaps.append({"dim": item["dim"], "name": item["name"], "severity": severity,
                     "why": f"{item['plain']}只有 {item['score']}/100，是本次计划最需要补强的一环",
                     "score": item["score"]})
    return strengths, gaps


def _advice_from_gaps(profile: Dict[str, Any], gaps: List[Dict[str, Any]],
                      skill_advice: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """§2.5：gaps 最高 2-3 项映射建议库 + skill 建议库，保证 ≥5 条、客户可读。"""
    factor_to_rule = {
        "hook": 0, "pain": 0, "proof": 1, "mechanism": 2,
        "S1_hook": 0, "S3_proof_mech": 1, "S2_product": 3, "S4_cta": 5,
        "cta": 5, "S4_cta": 5,
    }
    rule_by_index = {index: rule for index, rule in enumerate(_SUPPLEMENT_RULES)}
    out: List[Dict[str, Any]] = []
    used_rules: set = set()

    def add_from_rule(rule: Dict[str, Any], priority_override: Optional[str] = None) -> None:
        key = rule["issue"]
        if key in used_rules:
            return
        used_rules.add(key)
        item_id = "PA-" + str(len(out) + 1).zfill(2)
        priority = priority_override or rule["priority"]
        out.append({
            "id": item_id,
            "priority": priority,
            "priority_plain": {"P0": "立改", "P1": "提升", "P2": "加分"}.get(priority, "提升"),
            "title": rule["category"] + "优化",
            "plain": rule["issue"],
            "basis": f"量表映射：{rule.get('dimension_id', '')} 维度 / {rule.get('stage', '')} 阶段",
            "issue": rule["issue"],
            "fix": rule["suggestion"],
            "suggestion": rule["suggestion"],
            "rewrite_example": rule["after"],
            "before": rule["before"],
            "after": rule["after"],
            "why_it_works": rule["why"],
            "why": rule["why"],
            "expected_gain_range": (rule.get("expected_gain") or "方向性提升，低-中置信") + "，低-中置信",
            "expected_gain": rule.get("expected_gain"),
            "confidence": "low",
            "stage": rule["stage"],
            "stage_plain": (STAGES.get(rule["stage"]) or {}).get("plain"),
            "category": rule["category"],
            "dimension_id": rule.get("dimension_id"),
            "dimension_plain": (DIMS.get(rule.get("dimension_id") or "") or {}).get("plain"),
            "source": "brief_bridge_rules",
            "glossary_ids": [rule.get("dimension_id") or "", rule.get("stage") or ""],
        })

    for gap in gaps:
        rule_index = factor_to_rule.get(gap["dim"])
        if rule_index is not None and rule_index in rule_by_index:
            add_from_rule(rule_by_index[rule_index], priority_override=gap.get("severity"))
        if len(out) >= 5:
            break
    # 并入 skill 建议库条目（与拍摄后诊断同口径），去重后补齐
    for item in skill_advice:
        if len(out) >= 8:
            break
        issue = str(item.get("issue") or "")
        if not issue or issue in used_rules:
            continue
        used_rules.add(issue)
        out.append({
            "id": "PA-SK-" + str(len(out) + 1).zfill(2),
            "priority": str(item.get("priority") or "P1"),
            "priority_plain": {"P0": "立改", "P1": "提升", "P2": "加分"}.get(str(item.get("priority") or "P1"), "提升"),
            "title": str(item.get("category") or "内容优化"),
            "plain": issue,
            "basis": "内置 skill 建议库（与视频诊断同一建议口径）",
            "issue": issue,
            "fix": item.get("suggestion"),
            "suggestion": item.get("suggestion"),
            "rewrite_example": item.get("rewrite_example") or item.get("after") or item.get("suggestion"),
            "before": item.get("before") or issue,
            "after": item.get("rewrite_example") or item.get("suggestion"),
            "why_it_works": item.get("expected_gain") or "对应内置模型的薄弱维度",
            "why": item.get("expected_gain") or "对应内置模型的薄弱维度",
            "expected_gain_range": (item.get("expected_gain") or "+方向性提升") + "，低-中置信",
            "expected_gain": item.get("expected_gain"),
            "confidence": "low",
            "stage": item.get("stage"),
            "stage_plain": (STAGES.get(str(item.get("stage") or "")) or {}).get("plain"),
            "category": item.get("category"),
            "dimension_id": item.get("dimension_id"),
            "dimension_plain": (DIMS.get(str(item.get("dimension_id") or "")) or {}).get("plain"),
            "source": "skill_advice",
            "glossary_ids": [str(item.get("dimension_id") or "")],
        })
    # 兜底：仍不足 5 条时按短板顺序补规则
    for index, rule in enumerate(_SUPPLEMENT_RULES):
        if len(out) >= 5:
            break
        add_from_rule(rule)
    priority_order = {"P0": 0, "P1": 1, "P2": 2}
    out.sort(key=lambda item: (priority_order.get(str(item.get("priority")), 1), item["id"]))
    return out[:10]


def evaluate(brief: Any = None, script: Any = None, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """brief / script → 拍摄前评估（brief_bridge_spec.md §1 输出契约，确定性规则优先）。

    复用内置 skill 的冻结定义（K1–K6 taxonomy / v1 因子语义 / 建议库），不改任何权重；
    数值评估本地规则计算（无需网络/Key），DeepSeek 仅可用于之后的叙述润色。
    """
    profile = normalize_brief(brief if brief is not None else
                              ((script or {}).get("brief") if isinstance(script, dict) else {}))
    # 脚本增强：已生成 script 时，识别是否已包含证明 / CTA 画面台词，用于对读
    script_meta: Dict[str, Any] = {}
    if isinstance(script, dict) and script:
        try:
            timeline = script.get("timeline") or []
            text = json.dumps(timeline, ensure_ascii=False)
            script_meta = {
                "duration": (script.get("meta") or {}).get("duration") or profile["duration"],
                "has_proof_visual": any(word in text for word in ("对比", "实测", "试色", "演示", "上手")),
                "has_cta_line": any(word in text for word in ("点进", "进直播间", "开播", "关注", "预约")),
                "segment_count": len(timeline),
            }
        except Exception:
            script_meta = {}
    stages = _rule_stage_scores(profile)
    if script_meta.get("has_proof_visual"):
        stages["S3_proof_mech"] = round(_clamp_score(stages["S3_proof_mech"] + 10), 1)
    if script_meta.get("has_cta_line"):
        stages["S4_cta"] = round(_clamp_score(stages["S4_cta"] + 10), 1)
    factors = _rule_factors(profile, stages)
    class_candidates = _class_candidates(profile)
    intent, intent_reason = _rule_intent(profile, stages)
    predicted_score = _clamp_score(0.8 * factors["hook"] + 0.2 * factors["shoot_quality"], 0.0, 95.0)
    predicted_grade, predicted_label = _v1_grade(predicted_score)
    strengths, gaps = _strengths_and_gaps(profile, factors, stages)
    # 可选：调用内置 skill 的建议库 enrich（与拍摄后诊断同一建议口径；失败不影响）
    skill_advice: List[Dict[str, Any]] = []
    try:
        feature_doc, _ = build_feature_doc(profile)
        skill_eval = _run_skill_eval(feature_doc)
        skill_advice = (skill_eval.get("advice_v2") or {}).get("items") or []
    except Exception:
        skill_advice = []
    advice = _advice_from_gaps(profile, gaps, skill_advice)
    missing_info = list(profile["defaults_applied"])
    top_k = class_candidates[0]
    evaluation = {
        "profile": {
            "category": profile["category"],
            "product_name": profile["product_name"],
            "audience_problem": profile["problem"] or profile["audience"],
            "core_selling_point": (profile["points"] or [profile["concern"] or ""])[0],
            "audience": profile["audience"],
            "selling_points": profile["points"],
            "materials": profile["materials"] if not profile["material_none"] else [],
            "offer": {
                "types": ([profile["price"]] if profile["price"] else []) + profile["gifts"],
                "confirmed": profile["activity_confirmed"],
                "price": profile["price"],
                "gift": profile["gifts"],
                "time": profile["activity_time"],
                "limits": profile["activity_limits"],
            },
            "live_link": {"live": "live_now", "scheduled": "preview",
                          "undetermined": "undecided"}.get(profile["live_mode"], "undecided"),
            "live_time": profile["live_time"],
            "shooting": {"face": "solo" if profile["on_camera"] else "no_face",
                         "limits": profile["restrictions"],
                         "props": profile["props"]},
            "duration_pref": profile["duration"],
            "style": profile["style"],
        },
        "class_candidates": class_candidates,
        "top_class": {"K": top_k["K"], "prob": top_k["prob"]},
        "intent": intent,
        "intent_reason": intent_reason,
        "stage_strength": stages,
        "factors": {key: value for key, value in factors.items() if key != "shoot_quality"},
        "predicted_v1": {
            "score": round(predicted_score, 1),
            "grade": predicted_grade,
            "grade_label": predicted_label,
            "tier_plain": data_store.TIER_PLAIN.get(predicted_grade),
            "confidence": "low",
            "basis": "rule_mapping（复用冻结 v1 因子语义与阈值，计划 vs 实拍会有差异）",
            "shoot_quality": factors["shoot_quality"],
            "note": "内容侧计划评估，非成交/ROI 预测",
        },
        "strengths": strengths,
        "gaps": gaps,
        "advice": advice,
        "missing_info": missing_info,
        "consistency_note": "拍摄前评估基于计划；拍摄后诊断基于实际视频；两者共用同一套多因子框架与建议库，"
                            "维度名/建议口径一致，可对读但不要求分数相同。",
        "class": {
            "archetype": {"id": top_k["K"], "label": {"K1": "利益机制型", "K2": "效果证明型", "K3": "教程演示型",
                                                      "K4": "叙事/情绪型", "K5": "真人种草型", "K6": "产品展示型"}.get(top_k["K"]),
                          "confidence": top_k["prob"], "status": "rule_mapping"},
            "intent": {"id": intent, "label": {"A": "强进房", "B1": "弱进房", "B2": "搜索/橱窗",
                                               "C": "无导流意图"}.get(intent)},
        },
        "engine": "brief_bridge_v1",
        "source": "script+brief" if script_meta else "brief",
        "script_meta": script_meta or None,
        "caliber_note": "基于量表计划的拍摄前评估，与视频诊断共用同一套多因子框架；不是直播间实测数据，不承诺成交效果。",
        "disclaimer": "模型/规则辅助评估，供内容优化参考；不构成效果承诺。",
        "next_steps": ["按 P0/P1 建议修改脚本后再评估", "拍完上传视频做实测诊断，与本次预测对照"],
        "generated_at": skill_bridge._now_iso(),
    }
    return evaluation
