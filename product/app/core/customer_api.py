# -*- coding: utf-8 -*-
"""客户版 Round4 API：量表（survey）/ 产品库（products）/ 可照拍脚本（script）+ 持久化。

路由（由 server.py 的插件路由表挂载，全部客户端可用）：
  GET  /api/survey/schema        POST /api/survey/next      POST /api/survey/validate
  POST /api/survey/save          GET  /api/brief            POST /api/brief       GET /api/brief/{id}
  POST /api/survey/followup      （AI 个性化追问，至多 1 问，无 Key 规则降级）
  GET  /api/products
  POST /api/script/generate      POST /api/script/evaluate  POST /api/script/regenerate
  GET  /api/script/{id}          POST /api/script/save      POST /api/script/narrate

原则：
- 内置数据优先（product 内 data/ 与 app/web/js/content/），不读 work/、不依赖外部目录；
- 未就绪模块返回 503 + 明确 next_steps（前端可本地 fallback），接口永不 500；
- brief 的拍摄前评估统一走 core.brief_bridge（§7 单一事实源）；不向前端泄露内部权重。
"""
from __future__ import annotations

import importlib.util
import json
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import brief_bridge, data_store, paths, skill_bridge

CST = timezone(timedelta(hours=8))
ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,80}$")

_LOCK = threading.RLock()
_SCHEMA_CACHE: Dict[str, Any] = {}
_ENGINE_CACHE: Dict[str, Any] = {}
_PRODUCTS_CACHE: Dict[str, Any] = {}

SURVEY_DIR = paths.WEB_DIR / "js" / "content" / "survey"
SCRIPT_DIR = paths.WEB_DIR / "js" / "content" / "script"
SURVEY_SCHEMA_CANDIDATES = [
    SURVEY_DIR / "survey_schema.json",
    SURVEY_DIR / "schema.json",
    paths.DATA_DIR / "survey_schema.json",
]
BRIEF_SCHEMA_CANDIDATES = [
    SURVEY_DIR / "brief_schema.json",
    paths.DATA_DIR / "brief_schema.json",
]
PRODUCT_LIBRARY_CANDIDATES = [
    paths.DATA_DIR / "product_library.json",
    paths.DATA_DIR / "products.json",
]
SURVEY_OPTIONS_CANDIDATES = [
    paths.DATA_DIR / "survey_options.json",
    SURVEY_DIR / "survey_options.json",
]
SCRIPT_ENGINE_CANDIDATES = [
    # 首选 product-script 交付的 Python 引擎（与 script_templates.json 同目录，自包含）
    SCRIPT_DIR / "script_engine.py",
    # 稳定副本：构建时会把 content/script/script_engine.py 同步到 app/core/（模板缺失时下面会自动指向 content 目录）
    paths.CORE_DIR / "script_engine.py",
    paths.DATA_DIR / "script" / "script_engine.py",
]
SCRIPT_TEMPLATE_CANDIDATES = [
    SCRIPT_DIR / "script_templates.json",
    paths.CORE_DIR / "script_templates.json",
    paths.DATA_DIR / "script" / "script_templates.json",
]

DEFAULT_LIMITS = {
    "max_questions": 14,
    "max_follow_ups": 6,
    "max_follow_ups_per_module": 2,
    "max_depth": 2,
    "max_ai_followups": 1,
}

MODULE_TITLES = {
    "M1": "主推产品", "M2": "目标人群", "M3": "核心卖点", "M4": "可拍素材",
    "M5": "进房权益", "M6": "直播衔接", "M7": "拍摄条件", "M8": "时长与风格",
}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _now() -> str:
    return datetime.now(CST).isoformat(timespec="seconds")


def _read_json(path: Optional[Path], default: Any = None) -> Any:
    if path is None or not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def _write_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def _err(code: str, message: str, next_steps: Optional[List[str]] = None,
         http_status: int = 400, details: Optional[Dict[str, Any]] = None) -> None:
    raise skill_bridge.SkillBridgeError(code, message, next_steps=next_steps,
                                        http_status=http_status, details=details)


def _ok(data: Any, **extra: Any) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"ok": True, "data": data}
    payload.update(extra)
    return payload


def _first_existing(candidates: List[Path]) -> Optional[Path]:
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _as_list(value: Any) -> List[Any]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [item for item in value if item not in (None, "")]
    if isinstance(value, tuple):
        return [item for item in value if item not in (None, "")]
    return [value]


def _new_id(prefix: str) -> str:
    return f"{prefix}_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"


def _safe_id(value: Any, prefix: str) -> str:
    text = str(value or "").strip()
    if not ID_RE.fullmatch(text):
        _err("INVALID_ID", "id 非法（只允许字母/数字/下划线/中划线）",
             ["使用接口返回的 id"], http_status=400)
    return text


# ---------------------------------------------------------------------------
# 量表 schema
# ---------------------------------------------------------------------------
def _fallback_schema() -> Dict[str, Any]:
    """product-survey 未落盘时的最小同构 schema（8 个基础模块，各 1 题；标记 backend_fallback）。"""
    questions = [
        {"id": "m1_product", "module": "M1", "title": "这次主推哪款产品？", "type": "text",
         "required": True, "placeholder": "例如：轻透持妆粉底液（或从产品库选）", "default": ""},
        {"id": "m2_audience", "module": "M2", "title": "主要卖给谁？", "type": "single",
         "required": True, "options": [{"value": "existing", "label": "已有客户"},
                                       {"value": "specific", "label": "特定人群"},
                                       {"value": "broad", "label": "尽量广"}],
         "default": "broad"},
        {"id": "m2_problem", "module": "M2", "title": "他们最想解决的一个问题？", "type": "text",
         "required": False, "depends_on": {"question": "m2_audience", "op": "eq", "value": "specific"},
         "placeholder": "例如：下午卡粉脱妆", "default": ""},
        {"id": "m3_points", "module": "M3", "title": "最想讲的卖点（1-3 个）", "type": "text",
         "required": True, "placeholder": "例如：持妆 8 小时、轻薄不闷痘", "default": ""},
        {"id": "m4_materials", "module": "M4", "title": "有哪些可拍素材？", "type": "multi",
         "required": True, "options": [{"value": "产品特写", "label": "产品特写"},
                                       {"value": "真人使用", "label": "真人使用"},
                                       {"value": "前后对比", "label": "前后对比"},
                                       {"value": "暂无", "label": "暂无素材"}],
         "default": ["暂无"]},
        {"id": "m5_activity", "module": "M5", "title": "这次进房有什么权益？", "type": "single",
         "required": True, "options": [{"value": "confirmed", "label": "有（价格/赠品/时间已确认）"},
                                       {"value": "undetermined", "label": "暂未确定"},
                                       {"value": "none", "label": "没有额外权益"}],
         "default": "undetermined"},
        {"id": "m6_live", "module": "M6", "title": "直播状态？", "type": "single",
         "required": True, "options": [{"value": "live", "label": "正在直播"},
                                       {"value": "scheduled", "label": "预告（有开播时间）"},
                                       {"value": "undetermined", "label": "还没定"}],
         "default": "undetermined"},
        {"id": "m7_face", "module": "M7", "title": "拍摄条件？", "type": "single",
         "required": True, "options": [{"value": "on_camera", "label": "可以出镜"},
                                       {"value": "no_face", "label": "不露脸"}],
         "default": "on_camera"},
        {"id": "m8_duration", "module": "M8", "title": "想拍多长？", "type": "single",
         "required": True, "options": [{"value": 30, "label": "30 秒"},
                                       {"value": 60, "label": "60 秒"}],
         "default": 30},
    ]
    modules = [{"id": f"M{index}", "title": MODULE_TITLES[f"M{index}"],
                "questions": [question for question in questions if question["module"] == f"M{index}"]}
               for index in range(1, 9)]
    return {
        "schema_version": "1.0.0-backend-fallback",
        "source": "backend_fallback",
        "note": "product-survey 的 survey_schema.json 未落盘时的最小同构结构；正式 schema 到位后自动切换",
        "modules": modules,
        "limits": dict(DEFAULT_LIMITS),
    }


def load_survey_schema(force: bool = False) -> Dict[str, Any]:
    """返回 {schema, brief_schema, limits, version, source, options}。"""
    with _LOCK:
        if _SCHEMA_CACHE and not force:
            return _SCHEMA_CACHE
    schema_path = _first_existing(SURVEY_SCHEMA_CANDIDATES)
    schema = _read_json(schema_path) if schema_path else None
    source = f"file:{schema_path.relative_to(paths.PRODUCT_ROOT).as_posix()}" if schema_path else "backend_fallback"
    if not isinstance(schema, dict):
        schema = _fallback_schema()
        source = "backend_fallback"
    brief_schema_path = _first_existing(BRIEF_SCHEMA_CANDIDATES)
    brief_schema = _read_json(brief_schema_path) if brief_schema_path else None
    raw_limits = schema.get("limits") if isinstance(schema.get("limits"), dict) else {}
    limits = dict(DEFAULT_LIMITS)
    limits.update({key: value for key, value in raw_limits.items() if value is not None})
    for key, value in (("max_questions", "max_screens"), ("max_follow_ups", "max_followups"),
                       ("max_depth", "max_depth")):
        if raw_limits.get(value) is not None:
            limits[key] = raw_limits[value]
        if raw_limits.get(key) is not None:
            limits[key] = raw_limits[key]
    if raw_limits.get("max_llm_clarify") is not None:
        limits["max_ai_followups"] = raw_limits["max_llm_clarify"]
    if raw_limits.get("max_base_questions") is not None:
        limits["max_base_questions"] = raw_limits["max_base_questions"]
    options_path = _first_existing(SURVEY_OPTIONS_CANDIDATES)
    options = _read_json(options_path) if options_path else None
    result = {
        "schema": schema,
        "brief_schema": brief_schema or {},
        "limits": limits,
        "version": schema.get("schema_version") or "1.0.0",
        "source": source,
        "options": options or {},
        "delivered": schema_path is not None and source != "backend_fallback",
    }
    with _LOCK:
        _SCHEMA_CACHE.clear()
        _SCHEMA_CACHE.update(result)
    return result


def _flatten_questions(schema: Dict[str, Any]) -> List[Dict[str, Any]]:
    """兼容 modules[].questions[] 与扁平 questions[] 两种 schema；按 screen_order 排序。"""
    questions: List[Dict[str, Any]] = []
    modules = schema.get("modules") if isinstance(schema.get("modules"), list) else None
    if modules:
        for module in modules:
            if not isinstance(module, dict):
                continue
            module_id = str(module.get("id") or "")
            for question in module.get("questions") or []:
                if not isinstance(question, dict) or not question.get("id"):
                    continue
                item = dict(question)
                item.setdefault("module", module_id)
                item.setdefault("title", item.get("label") or item.get("text") or item["id"])
                questions.append(item)
    for question in schema.get("questions") or []:
        if isinstance(question, dict) and question.get("id"):
            item = dict(question)
            item.setdefault("title", item.get("label") or item["id"])
            questions.append(item)
    # 去重（同 id 只保留首次定义，通常扁平 questions[] 最完整）
    seen: set = set()
    unique: List[Dict[str, Any]] = []
    for question in questions:
        if question["id"] in seen:
            continue
        seen.add(question["id"])
        unique.append(question)
    # screen_order 排序（无则保持 schema 顺序）
    indexed = list(enumerate(unique))

    def order_key(pair: Tuple[int, Dict[str, Any]]) -> Tuple[int, int]:
        index, item = pair
        try:
            order = int(item.get("screen_order"))
        except (TypeError, ValueError):
            order = 10 ** 6
        return (order, index)

    indexed.sort(key=order_key)
    return [item for _, item in indexed]


def _trigger_registry(schema: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """schema.follow_ups[] → {question_id: {parent, trigger, depth, default_on_skip}}。"""
    registry: Dict[str, Dict[str, Any]] = {}
    for entry in schema.get("follow_ups") or []:
        if not isinstance(entry, dict):
            continue
        qid = str(entry.get("question") or entry.get("id") or "")
        if not qid:
            continue
        registry[qid] = {
            "parent": entry.get("parent"),
            "trigger": entry.get("trigger") or entry.get("depends_on"),
            "depth": entry.get("depth") or 1,
            "default_on_skip": entry.get("default_on_skip"),
            "priority": entry.get("priority"),
        }
    return registry


def _answer_value(answers: Dict[str, Any], question_id: str) -> Any:
    if not isinstance(answers, dict):
        return None
    value = answers.get(question_id)
    if isinstance(value, dict):
        return value.get("value")
    return value


def _is_answered(answers: Dict[str, Any], question_id: str) -> bool:
    value = _answer_value(answers, question_id)
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple)):
        return len(value) > 0
    return True


def _eval_condition(condition: Any, answers: Dict[str, Any]) -> bool:
    """轻量条件求值器（与前端同构）：支持 all/any/not 与 question/op/value。"""
    if condition is None:
        return True
    if isinstance(condition, list):
        return all(_eval_condition(item, answers) for item in condition)
    if not isinstance(condition, dict):
        return True
    if "all" in condition:
        return all(_eval_condition(item, answers) for item in condition.get("all") or [])
    if "any" in condition:
        return any(_eval_condition(item, answers) for item in condition.get("any") or [])
    if "not" in condition:
        return not _eval_condition(condition.get("not"), answers)
    question_id = condition.get("question") or condition.get("q") or condition.get("id")
    if not question_id:
        # 简化形式：{"m2_population": "specific"} 全量匹配
        for key, expected in condition.items():
            value = _answer_value(answers, key)
            if isinstance(expected, list) and value not in expected:
                return False
            if not isinstance(expected, list) and value != expected:
                return False
        return True
    value = _answer_value(answers, str(question_id))
    op = str(condition.get("op") or "eq").lower()
    expected = condition.get("value")

    def _has(container: Any, needle: Any) -> bool:
        if isinstance(container, (list, tuple, set)):
            return needle in container
        if isinstance(container, str):
            return str(needle) in container
        if isinstance(container, dict):
            return needle in container
        return False

    if op in ("exists", "answered"):
        return _is_answered(answers, str(question_id))
    if op == "truthy":
        return bool(value)
    if op == "eq":
        return value == expected
    if op == "neq":
        return value != expected
    if op == "in":
        return value in (expected if isinstance(expected, list) else [expected])
    if op == "not_in":
        return value not in (expected if isinstance(expected, list) else [expected])
    if op == "contains":
        return _has(value, expected)
    if op == "contains_any":
        candidates = expected if isinstance(expected, list) else [expected]
        return any(_has(value, item) for item in candidates)
    if op in ("not_contains", "not_contains_any"):
        candidates = expected if isinstance(expected, list) else [expected]
        return not any(_has(value, item) for item in candidates)
    return True


SKIP_SENTINELS = {"skip", "__skip__", "skipped", "__skipped__", "not_sure_skip"}


def _is_skipped_value(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() in SKIP_SENTINELS


def _set_path(target: Dict[str, Any], path: str, value: Any) -> None:
    parts = [part for part in str(path or "").split(".") if part]
    if not parts:
        return
    cursor = target
    for part in parts[:-1]:
        nxt = cursor.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cursor[part] = nxt
        cursor = nxt
    cursor[parts[-1]] = value


def _eval_derived(schema: Dict[str, Any], answers: Dict[str, Any]) -> Dict[str, Any]:
    """按 schema.derived 规则计算派生字段（activity.confirmed / live.cta_mode 等）。"""
    derived: Dict[str, Any] = {}
    for rule in schema.get("derived") or []:
        if not isinstance(rule, dict) or not rule.get("id"):
            continue
        target = str(rule["id"])
        when = rule.get("when")
        matched = _eval_condition(when, answers) if when is not None else True
        if "map" in rule and isinstance(rule.get("map"), list):
            value = None
            for entry in rule["map"]:
                if not isinstance(entry, dict):
                    continue
                if entry.get("default"):
                    if value is None:
                        value = entry.get("value")
                    continue
                if _eval_condition(entry.get("when"), answers):
                    value = entry.get("value")
                    break
            if value is not None:
                _set_path(derived, target, value)
        else:
            _set_path(derived, target, bool(matched) if rule.get("type") == "boolean"
                      else (rule.get("on_false") if not matched else rule.get("on_true", True)))
    return derived


def _resolve_dynamic_options(schema: Dict[str, Any], answers: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把 options_dynamic 更新为产品库数据（无库时用 empty_fallback，不报错）。"""
    try:
        questions = schema.get("questions") or []
    except Exception:
        return []
    library = load_products()
    products = library.get("products") or []
    changed: List[Dict[str, Any]] = []
    for question in questions:
        if not isinstance(question, dict):
            continue
        dynamic = question.get("options_dynamic")
        if not isinstance(dynamic, dict):
            continue
        source = str(dynamic.get("source") or "")
        options: List[Dict[str, Any]] = []
        if source == "product_library" and products:
            for product in products[:60]:
                label = product.get("name") or product.get("id")
                option = {"value": product.get("id"), "label": label,
                          "description": " / ".join(str(item) for item in
                                                    (product.get("category_name"), product.get("price_band"))
                                                    if item)}
                options.append(option)
        elif source == "product_specs" and products:
            of_question = str(dynamic.get("of_question") or "")
            product_id = _answer_value(answers, of_question)
            product = next((item for item in products if str(item.get("id")) == str(product_id)), None)
            for spec in (product or {}).get("specs") or []:
                if isinstance(spec, dict):
                    options.append({"value": spec.get("sku") or spec.get("name"),
                                    "label": spec.get("name") or spec.get("sku")})
        if not options:
            options = list(dynamic.get("empty_fallback") or [])
        if options:
            existing = question.get("options") or []
            merged = options
            for option in existing:
                if isinstance(option, dict) and option.get("value") not in {item.get("value") for item in merged}:
                    merged.append(option)
            question["options"] = merged
            changed.append({"question_id": question.get("id"), "source": source, "count": len(merged)})
    return changed


def _build_flow(schema: Dict[str, Any], answers: Dict[str, Any],
                limits: Dict[str, Any], skipped: Optional[List[str]] = None,
                extra_questions: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """按 schema 计算可见流程（基础题 + 有界条件追问，priority 调度 + 预算裁剪）。"""
    answers = answers if isinstance(answers, dict) else {}
    skipped_set = {str(item) for item in (skipped or [])}
    for question_id, value in answers.items():
        if _is_skipped_value(value):
            skipped_set.add(str(question_id))
    pool = _flatten_questions(schema)
    registry = _trigger_registry(schema)
    for question in pool:
        entry = registry.get(question["id"])
        if entry:
            if not question.get("parent"):
                question["parent"] = entry.get("parent")
            if not question.get("_depth"):
                question["_depth"] = entry.get("depth") or question.get("depth") or 1
            if not question.get("depends_on"):
                question["depends_on"] = entry.get("trigger")
    def resolved(question_id: str) -> bool:
        return str(question_id) in skipped_set or _is_answered(answers, str(question_id))

    base_questions = [q for q in pool
                      if str(q.get("level") or "").lower() not in ("followup", "follow_up")
                      and not q.get("parent")]
    follow_pool = [q for q in pool if q not in base_questions]
    visible_base = [q for q in base_questions if _eval_condition(q.get("depends_on"), answers)]
    max_follow = int(limits.get("max_follow_ups", 6))
    max_per_module = int(limits.get("max_follow_ups_per_module", 2))
    max_depth = int(limits.get("max_depth", 2))
    immediate: List[Dict[str, Any]] = []
    deferred: List[Dict[str, Any]] = []
    branch_trace: List[Dict[str, Any]] = []
    per_module: Dict[str, int] = {}
    seen: set = set()

    def try_add(question: Dict[str, Any]) -> bool:
        if question["id"] in seen:
            return False
        module = str(question.get("module") or "")
        depth = int(question.get("_depth") or question.get("depth") or 1)
        if depth > max_depth:
            branch_trace.append({"question_id": question["id"], "shown": False,
                                 "reason": "depth_cap", "module": module})
            return False
        if len(immediate) + len(deferred) >= max_follow:
            branch_trace.append({"question_id": question["id"], "shown": False,
                                 "reason": "followup_budget_cap", "module": module})
            return False
        if per_module.get(module, 0) >= max_per_module:
            branch_trace.append({"question_id": question["id"], "shown": False,
                                 "reason": "module_cap", "module": module})
            return False
        parent = question.get("parent")
        if parent and not resolved(str(parent)):
            return False
        if not _eval_condition(question.get("depends_on"), answers):
            return False
        seen.add(question["id"])
        per_module[module] = per_module.get(module, 0) + 1
        return True

    def sort_key(question: Dict[str, Any]) -> Tuple[int, str, int]:
        try:
            priority = -int(question.get("priority") or 0)
        except (TypeError, ValueError):
            priority = 0
        return (priority, str(question.get("module") or ""), int(question.get("_depth") or 1))

    for parent_question in visible_base:
        if not resolved(parent_question["id"]):
            continue
        children = [q for q in follow_pool if str(q.get("parent")) == parent_question["id"]]
        for child in sorted(children, key=sort_key):
            if not try_add(child):
                continue
            if int(child.get("priority") or 0) >= 80 and not child.get("defer"):
                immediate.append(child)
            else:
                deferred.append(child)
    # 深度 2 追问：父追问被展示后再评估
    changed = True
    while changed:
        changed = False
        for child in sorted(follow_pool, key=sort_key):
            parent = str(child.get("parent") or "")
            if not parent or parent not in {item["id"] for item in immediate + deferred}:
                continue
            if child["id"] in seen:
                continue
            if not resolved(parent):
                continue
            if not try_add(child):
                continue
            if int(child.get("priority") or 0) >= 80 and not child.get("defer"):
                immediate.append(child)
            else:
                deferred.append(child)
            changed = True
    deferred.sort(key=sort_key)
    flow: List[Dict[str, Any]] = []
    for question in visible_base:
        flow.append(question)
        for child in [item for item in immediate if str(item.get("parent")) == question["id"]]:
            flow.append(child)
    for child in deferred:
        if child not in flow:
            flow.append(child)
    cap = int(limits.get("max_questions", 14) or 14)
    # AI 澄清问：计入追问与总屏预算（Round4 规则：最多 1 个，可跳过）
    ai_limit = int(limits.get("max_ai_followups", 1) or 1)
    ai_questions: List[Dict[str, Any]] = []
    if extra_questions:
        ai_count = 0
        for raw_extra in extra_questions[:ai_limit]:
            if not isinstance(raw_extra, dict):
                continue
            if len(immediate) + len(deferred) >= max_follow:
                branch_trace.append({"question_id": "ai_clarify", "shown": False,
                                     "reason": "followup_budget_cap"})
                break
            question_text = str(raw_extra.get("question") or "").strip()
            if not question_text:
                continue
            ai_count += 1
            extra_question = {
                "id": raw_extra.get("id") or f"ai_clarify_{ai_count}",
                "module": "AI",
                "level": "followup",
                "depth": 1,
                "parent": raw_extra.get("parent") or (flow[-1]["id"] if flow else None),
                "type": raw_extra.get("type") or ("single" if raw_extra.get("options") else "text"),
                "title": question_text,
                "help": raw_extra.get("why") or "AI 补充澄清（可跳过）",
                "required": False,
                "options": raw_extra.get("options") or [],
                "default": {"value": raw_extra.get("skip_default") or None,
                            "label": raw_extra.get("skip_label") or "跳过"},
                "skip_behavior": {"allowed": True,
                                  "skip_label": raw_extra.get("skip_label") or "先跳过",
                                  "on_skip": "default", "summary_mark": "AI 建议跳过"},
                "_depth": 1,
                "_kind": "ai_clarify",
                "_followup_of": raw_extra.get("parent"),
            }
            if len(flow) >= cap:
                branch_trace.append({"question_id": extra_question["id"], "shown": False,
                                     "reason": "screen_budget_cap"})
                break
            insert_at = len(flow)
            for position, existing in enumerate(flow):
                if existing.get("id") == extra_question.get("parent"):
                    insert_at = position + 1
                    break
            flow.insert(insert_at, extra_question)
            ai_questions.append(extra_question)
        if ai_count:
            branch_trace.append({"question_id": "ai_clarify", "shown": True,
                                 "reason": f"AI 补充澄清 {ai_count} 问（计入追问/屏幕预算）"})
    if len(flow) > cap:
        for item in flow[cap:]:
            branch_trace.append({"question_id": item["id"], "shown": False,
                                 "reason": "screen_budget_cap", "module": item.get("module")})
        flow = flow[:cap]
    resolved_flow = [q for q in flow if resolved(q["id"])]
    next_question = next((q for q in flow if not resolved(q["id"])), None)
    followup_ids = {item["id"] for item in immediate + deferred if item in flow}
    followup_ids.update(question["id"] for question in ai_questions if question in flow)
    defaults_applied: Dict[str, Any] = {}
    for question in flow:
        if resolved(question["id"]):
            continue
        default = _defaults_for(question)
        if default is not None:
            defaults_applied[question["id"]] = default
    return {
        "flow": flow,
        "base_questions": [q for q in flow if q["id"] not in followup_ids],
        "followups": [q for q in flow if q["id"] in followup_ids],
        "answered": resolved_flow,
        "next": next_question,
        "limits": limits,
        "branch_trace": branch_trace,
        "skipped": sorted(skipped_set),
        "defaults_applied": defaults_applied,
        "per_module_followups": per_module,
    }


def _summary(schema: Dict[str, Any], answers: Dict[str, Any], flow_data: Dict[str, Any]) -> Dict[str, Any]:
    modules: List[Dict[str, Any]] = []
    modules_raw = schema.get("modules") if isinstance(schema.get("modules"), list) else []
    if not modules_raw:
        modules_raw = [{"id": f"M{index}", "title": MODULE_TITLES[f"M{index}"]} for index in range(1, 9)]
    flow = flow_data["flow"]
    for module in modules_raw:
        if not isinstance(module, dict):
            continue
        module_id = str(module.get("id") or "")
        items = []
        for question in flow:
            if str(question.get("module")) != module_id:
                continue
            value = _answer_value(answers, question["id"])
            if value in (None, "", [], {}) and question["id"] in flow_data["defaults_applied"]:
                value = flow_data["defaults_applied"][question["id"]]
                label = value
                mark = "系统默认"
            else:
                label = value
                mark = "用户填写"
            if value in (None, "", [], {}):
                continue
            for option in question.get("options") or []:
                if isinstance(option, dict) and option.get("value") == value:
                    label = option.get("label") or value
                    break
            if isinstance(value, list):
                selected = []
                for entry in value:
                    found = entry
                    for option in question.get("options") or []:
                        if isinstance(option, dict) and option.get("value") == entry:
                            found = option.get("label") or entry
                            break
                    selected.append(found)
                label = "、".join(str(item) for item in selected)
            items.append({"question_id": question["id"], "title": question.get("title"),
                          "value": value, "label": label, "mark": mark})
        if items:
            modules.append({"id": module_id, "title": module.get("title") or MODULE_TITLES.get(module_id),
                            "items": items})
    return {"modules": modules,
            "defaults_applied": flow_data["defaults_applied"],
            "answered_count": len(flow_data["answered"]),
            "question_count": len(flow),
            "screen_count": len(flow)}


_FACT_ROOT_TO_MODULE = {
    "product": "m1_product",
    "audience": "m2_audience",
    "selling": "m3_selling_point",
    "materials": "m4_materials",
    "offer": "m5_activity",
    "live": "m6_live",
    "shooting": "m7_shooting",
    "other": "m8_other",
    "style": "m8_other",
    "duration": "m8_other",
}


def _brief_from_answers(schema: Dict[str, Any], answers: Dict[str, Any], flow_data: Dict[str, Any],
                        brief_id: Optional[str] = None) -> Dict[str, Any]:
    """把扁平 answers 组装成 brief（brief_contract 权威模块对象 + 派生便捷字段）。"""
    facts: Dict[str, Any] = {}
    for question in _flatten_questions(schema):
        fact = question.get("fact")
        value = _answer_value(answers, question["id"])
        if not fact or value in (None, "", [], {}) or _is_skipped_value(value):
            continue
        _set_path(facts, str(fact), value)
    modules: Dict[str, Any] = {key: {} for key in _FACT_ROOT_TO_MODULE.values()}
    for root, value in facts.items():
        module_key = _FACT_ROOT_TO_MODULE.get(root)
        if not module_key:
            continue
        if isinstance(value, dict):
            modules[module_key].update(value)
        else:
            modules.setdefault(module_key, {})[root] = value
    for module_key, value in (("m1_product", "category"),):
        if isinstance(facts.get("product"), dict):
            product = facts["product"]
            modules["m1_product"].setdefault("category", product.get("category"))
            modules["m1_product"].setdefault("mode", product.get("source"))
            modules["m1_product"].setdefault("product_id", product.get("id"))
            modules["m1_product"].setdefault("spec", product.get("spec"))
            modules["m1_product"].setdefault("price_band", product.get("price_band"))
    products_map: Dict[str, Dict[str, Any]] = {}
    try:
        for product in load_products().get("products") or []:
            if isinstance(product, dict) and product.get("id"):
                products_map[str(product["id"])] = product
    except Exception:
        products_map = {}
    product_fact = facts.get("product") or {}
    product_meta = products_map.get(str(product_fact.get("id") or "")) or {}
    if product_meta:
        product_fact = dict(product_fact)
        product_fact.setdefault("name", product_meta.get("name"))
        product_fact.setdefault("category", product_meta.get("category_name") or product_meta.get("category"))
        product_fact.setdefault("price_band", product_meta.get("price_band"))
        product_fact.setdefault("selling_points", product_meta.get("selling_points") or [])
        facts["product"] = product_fact
    derived = _eval_derived(schema, answers)
    activity_confirmed = bool((derived.get("activity") or {}).get("confirmed")) or bool(
        (facts.get("offer") or {}).get("details")) and str((facts.get("offer") or {}).get("confirm_state") or "") == "confirmed"
    number_allowed = bool((derived.get("activity") or {}).get("number_allowed"))
    live_status = str((facts.get("live") or {}).get("status") or "")
    live_mode = {"live": "live", "preview": "scheduled", "scheduled": "scheduled",
                 "undetermined": "undetermined"}.get(live_status, "undetermined")
    shooting = facts.get("shooting") or {}
    on_camera = str(shooting.get("face") or shooting.get("on_camera") or "").lower() not in ("no_face", "no", "false")
    materials_items = _as_list((facts.get("materials") or {}).get("available"))
    if materials_items and any(str(item) in ("none", "暂无", "无") for item in materials_items):
        materials_items = []
    points = _as_list((facts.get("selling") or {}).get("points"))
    brief = {
        "schema_version": "1.0.0",
        "survey_version": schema.get("schema_version"),
        "brief_id": brief_id or _new_id("brief"),
        "created_at": _now(),
        "complete": flow_data["next"] is None,
        "answers": dict(answers),
        "followups": {item["id"]: _answer_value(answers, item["id"])
                      for item in flow_data["followups"] if _is_answered(answers, item["id"])},
        "defaulted": sorted(flow_data["defaults_applied"].keys()),
        "skipped": flow_data["skipped"],
        "branch_trace": flow_data["branch_trace"],
        "budget": {"screen_count": len(flow_data["flow"]),
                   "followup_count": len(flow_data["followups"]),
                   "limits": flow_data["limits"]},
        "facts": facts,
        "derived": derived,
        "m1_product": modules.get("m1_product") or {},
        "m2_audience": modules.get("m2_audience") or {},
        "m3_selling_point": modules.get("m3_selling_point") or {},
        "m4_materials": modules.get("m4_materials") or {},
        "m5_activity": modules.get("m5_activity") or {},
        "m6_live": modules.get("m6_live") or {},
        "m7_shooting": modules.get("m7_shooting") or {},
        "m8_other": modules.get("m8_other") or {},
        # 派生便捷字段（brief_contract.derived_aliases）
        "activity": modules.get("m5_activity") or {},
        "materials": materials_items,
        "duration_pref": (facts.get("other") or {}).get("duration") or
                         ((facts.get("other") or {}).get("duration_pref")),
        "style_pref": (facts.get("other") or {}).get("style") or (facts.get("other") or {}).get("style_pref"),
        "must": _as_list((facts.get("other") or {}).get("must_include")),
        "never": _as_list((facts.get("other") or {}).get("never_include")),
        # brief_bridge 直接可消费的扁平别名
        "category": (facts.get("product") or {}).get("category"),
        "product_name": (facts.get("product") or {}).get("name"),
        "product_id": (facts.get("product") or {}).get("id"),
        "audience": (facts.get("audience") or {}).get("persona"),
        "audience_mode": (facts.get("audience") or {}).get("type"),
        "problem": (facts.get("audience") or {}).get("problem"),
        "points": points,
        "concern": (facts.get("selling") or {}).get("concern"),
        "activity_confirmed": activity_confirmed,
        "number_allowed": number_allowed,
        "activity_details": (facts.get("offer") or {}).get("details") or {},
        "live_mode": live_mode,
        "live_time": (facts.get("live") or {}).get("start_time"),
        "on_camera": on_camera,
        "restrictions": _as_list(shooting.get("limits")),
        "props": _as_list(shooting.get("props")),
        "materials_items": materials_items,
        "limits": flow_data["limits"],
    }
    brief["summary"] = _summary(schema, answers, flow_data)
    return brief


def _defaults_for(question: Dict[str, Any]) -> Any:
    default = question.get("default")
    if isinstance(default, dict):
        return default.get("value")
    if default is not None:
        return default
    options = question.get("options") or []
    if options and isinstance(options[0], dict):
        return options[0].get("value")
    return None


def _question_for_client(question: Dict[str, Any]) -> Dict[str, Any]:
    payload = {key: value for key, value in question.items() if not key.startswith("_")}
    payload.setdefault("title", question.get("label") or question["id"])
    payload.setdefault("type", "single" if question.get("options") else "text")
    payload.setdefault("required", bool(question.get("required", True)))
    payload.setdefault("module_title", MODULE_TITLES.get(str(question.get("module"))))
    payload.setdefault("skip_behavior", question.get("skip_behavior") or "使用系统默认值并标记")
    return payload


def _apply_defaults(answers: Dict[str, Any], flow_data: Dict[str, Any]) -> Dict[str, Any]:
    return dict(flow_data.get("defaults_applied") or {})

# ---------------------------------------------------------------------------
# brief / script 持久化
# ---------------------------------------------------------------------------
def _briefs_dir() -> Path:
    return paths.userdata_briefs_dir()


def _scripts_dir() -> Path:
    return paths.userdata_scripts_dir()


def save_artifact(kind: str, payload: Dict[str, Any], item_id: Optional[str] = None) -> Dict[str, Any]:
    directory = _briefs_dir() if kind == "brief" else _scripts_dir()
    directory.mkdir(parents=True, exist_ok=True)
    prefix = "brief" if kind == "brief" else "script"
    artifact_id = _safe_id(item_id, prefix) if item_id else _new_id(prefix)
    document = {
        "schema_version": "1.0.0",
        "id": artifact_id,
        "kind": kind,
        "saved_at": _now(),
        "payload": payload,
    }
    _write_json(directory / f"{artifact_id}.json", document)
    return {"id": artifact_id, "saved_at": document["saved_at"], "kind": kind}


def load_artifact(kind: str, artifact_id: str) -> Optional[Dict[str, Any]]:
    directory = _briefs_dir() if kind == "brief" else _scripts_dir()
    artifact_id = _safe_id(artifact_id, kind)
    document = _read_json(directory / f"{artifact_id}.json")
    if not isinstance(document, dict):
        return None
    return document


def latest_artifact(kind: str) -> Optional[Dict[str, Any]]:
    directory = _briefs_dir() if kind == "brief" else _scripts_dir()
    if not directory.is_dir():
        return None
    files = sorted(directory.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    for file in files:
        document = _read_json(file)
        if isinstance(document, dict):
            return document
    return None


# ---------------------------------------------------------------------------
# 产品库
# ---------------------------------------------------------------------------
def _normalize_product(raw: Dict[str, Any]) -> Dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    return {
        "id": raw.get("id") or raw.get("sku") or raw.get("product_id"),
        "brand": raw.get("brand"),
        "name": raw.get("name") or raw.get("product_name"),
        "category": raw.get("category") or raw.get("category_id"),
        "category_name": raw.get("category_name"),
        "price_band": raw.get("price_band"),
        "specs": raw.get("specs") or [],
        "shades": raw.get("shades") or [],
        "selling_points": raw.get("selling_points") or [],
        "target_skins": raw.get("target_skins") or [],
        "scene": raw.get("scene") or [],
        "materials_suggestion": raw.get("materials_suggestion") or raw.get("shoot_suggestions") or [],
        "compliance_notes": raw.get("compliance_notes") or [],
        "pain_points": raw.get("pain_points") or [],
        "script_hints": raw.get("script_hints") or {},
        "target_audience": raw.get("target_audience"),
        "source": raw.get("source"),
    }


def load_products(force: bool = False) -> Dict[str, Any]:
    path = _first_existing(PRODUCT_LIBRARY_CANDIDATES)
    try:
        stamp = (str(path), path.stat().st_mtime) if path else (None, 0)
    except OSError:
        stamp = (None, 0)
    with _LOCK:
        if _PRODUCTS_CACHE and not force and _PRODUCTS_CACHE.get("_stamp") == stamp:
            return _PRODUCTS_CACHE
    raw = _read_json(path) if path else None
    if not isinstance(raw, dict):
        result = {"available": False, "products": [], "categories": [], "total": 0,
                  "note": "产品库未就绪（data/product_library.json 未落盘）", "source": None}
    else:
        products = [_normalize_product(item) for item in raw.get("products") or [] if isinstance(item, dict)]
        products = [item for item in products if item.get("id") and item.get("name")]
        categories = raw.get("categories") or []
        if not categories:
            seen: set = set()
            for product in products:
                category = product.get("category")
                if category and category not in seen:
                    seen.add(category)
                    categories.append({"id": category, "name": product.get("category_name") or category})
        result = {
            "available": True,
            "products": products,
            "categories": categories,
            "total": len(products),
            "note": raw.get("note") or "示例库，商家可维护",
            "source": path.relative_to(paths.PRODUCT_ROOT).as_posix() if path else None,
        }
    with _LOCK:
        _PRODUCTS_CACHE.clear()
        _PRODUCTS_CACHE.update(result)
        _PRODUCTS_CACHE["_stamp"] = stamp
    return _PRODUCTS_CACHE


# ---------------------------------------------------------------------------
# 脚本引擎
# ---------------------------------------------------------------------------
def _load_engine(force: bool = False) -> Optional[Any]:
    with _LOCK:
        if _ENGINE_CACHE.get("module") is not None and not force:
            return _ENGINE_CACHE["module"]
    path = _first_existing(SCRIPT_ENGINE_CANDIDATES)
    if path is None:
        return None
    try:
        spec = importlib.util.spec_from_file_location("customer_script_engine", path)
        module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(module)  # type: ignore[union-attr]
    except Exception:
        return None
    # app/core 副本可能缺同目录 script_templates.json：自动指向 content/script 下的模板数据
    templates_path = getattr(module, "_TEMPLATES_PATH", None)
    if templates_path is None or not Path(templates_path).is_file():
        for candidate in SCRIPT_TEMPLATE_CANDIDATES:
            if candidate.is_file():
                try:
                    setattr(module, "_TEMPLATES_PATH", candidate)
                    data_cache = getattr(module, "_DATA_CACHE", None)
                    if isinstance(data_cache, dict):
                        data_cache.clear()
                except Exception:
                    pass
                break
    with _LOCK:
        _ENGINE_CACHE["module"] = module
        _ENGINE_CACHE["path"] = str(path)
        _ENGINE_CACHE["mtime"] = path.stat().st_mtime
    return module


def _engine_info() -> Dict[str, Any]:
    module = _load_engine()
    return {"available": module is not None,
            "path": (_ENGINE_CACHE.get("path") or "") and Path(_ENGINE_CACHE["path"]).name or None,
            "capabilities": [name for name in ("generate", "regenerate", "evaluate")
                             if module is not None and callable(getattr(module, name, None))]}


def _as_duration(options: Dict[str, Any], brief: Dict[str, Any]) -> int:
    for source in (options, brief):
        for key in ("duration_s", "duration", "duration_pref"):
            try:
                value = int(float(source.get(key)))
            except (TypeError, ValueError):
                continue
            if value in (30, 60):
                return value
            if value > 45:
                return 60
            return 30
    return int(paths.cfg("script.default_duration", 30) or 30)


def _fallback_script(brief: Any, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """模板兜底生成器（script_engine.py 未就绪时）：永不失败，标注 engine=fallback_template。"""
    profile = brief_bridge.normalize_brief(brief)
    options = options or {}
    duration = _as_duration(options, profile)
    product = profile["product_name"] or f"{profile['category']}产品"
    audience = profile["audience"] or "目标人群"
    problem = profile["problem"] or "常见底妆困扰"
    point = (profile["points"] or [f"{profile['category']}的使用体验"])[0]
    confirmed = profile["activity_confirmed"]
    no_activity = bool(options.get("no_activity")) or not confirmed
    no_face = bool(options.get("no_face")) or not profile["on_camera"]
    live_mode = profile["live_mode"]
    cta_line = {
        "live": "现在点进直播间，报「视频来的」领专属福利",
        "scheduled": f"今晚{' ' + str(profile['live_time']) if profile['live_time'] else ''}开播，先点关注别错过",
        "undetermined": "点进主页看开播提醒，开播第一时间进直播间",
    }.get(live_mode, "点进直播间看看")
    offer_line = "今天直播间有专属到手价和赠品" if not no_activity else "具体权益以直播间为准，先点关注不错过"
    face_hint = "手部出镜演示" if no_face else "真人出镜口播"
    if duration == 60:
        timeline_specs = [
            (0, 4, "钩子", f"{audience}是不是一到下午就{problem}？"),
            (4, 12, "产品与人群", f"今天讲{product}，专门给{audience}。"),
            (12, 22, "证明与演示", f"{point}，{face_hint}给大家看效果。"),
            (22, 32, "追加证明", f"再看重点：{point}，前后对比更直观。"),
            (32, 40, "机制", f"{offer_line}。"),
            (40, 48, "权益与紧迫", f"{audience}注意，这一档权益有限。"),
            (48, 55, "人群适配与顾虑", f"如果你也担心{profile['concern'] or '踩雷'}，可以先用小样试试。"),
            (55, 60, "进房引导", cta_line),
        ]
    else:
        timeline_specs = [
            (0, 3, "钩子", f"{audience}是不是一到下午就{problem}？"),
            (3, 10, "产品与利益", f"这瓶{product}，{point}，今天就带大家看真实效果。"),
            (10, 20, "证明与演示", f"{face_hint}演示给你看：{point}。"),
            (20, 28, "机制与权益", f"{offer_line}。"),
            (28, 30, "进房引导", cta_line),
        ]
    timeline = []
    for start, end, name, line in timeline_specs:
        timeline.append({
            "start": start, "end": end, "section": name,
            "visual": (f"{face_hint}；产品特写 + 使用画面 + 字幕强调「{point}」"),
            "line": line,
            "subtitle": (line[:12] if len(line) > 12 else line),
            "transition": "硬切" if end - start <= 3 else "自然过渡",
            "tips": "光线朝脸/产品，画面稳定，重点句子加字幕",
        })
    shots = [
        {"index": 1, "scene": "开头", "duration_s": 3, "description": f"{face_hint} + 问题场景",
         "props": [], "person": not no_face, "ai_fillable": True, "reuse": "可用产品图替代"},
        {"index": 2, "scene": "产品与卖点", "duration_s": 7, "description": f"{product}特写 + 卖点字幕",
         "props": [product], "person": not no_face, "ai_fillable": True, "reuse": "产品图/包装图"},
        {"index": 3, "scene": "证明演示", "duration_s": 10, "description": f"{face_hint}展示{point}",
         "props": profile["materials"][:2], "person": not no_face, "ai_fillable": True,
         "reuse": "手部/产品图 + 字幕"},
        {"index": 4, "scene": "机制与引导", "duration_s": 10, "description": "权益信息卡 + 进房动作提示",
         "props": [], "person": not no_face, "ai_fillable": False, "reuse": "字幕卡"},
    ]
    compliance = {
        "activity_confirmed": confirmed,
        "no_activity_numbers": no_activity,
        "blockers": [] if confirmed else [{"id": "ACTIVITY_UNCONFIRMED", "level": "warn",
                                           "title": "活动信息未确认",
                                           "detail": "脚本已使用不含具体价格/赠品的写法"}],
        "banned_terms": [],
        "checked_at": _now(),
    }
    script = {
        "schema_version": "1.0.0",
        "engine": "fallback_template",
        "script_id": _new_id("script"),
        "generated_at": _now(),
        "brief": profile,
        "meta": {
            "title": f"{product} · {duration}s 导流短视频脚本",
            "goal": {"live": "enter_room", "scheduled": "preheat",
                     "undetermined": "enter_room"}.get(live_mode, "enter_room"),
            "duration": duration,
            "archetype": "K2",
            "intent": "A" if live_mode == "live" and confirmed else "B1",
            "difficulty": "低" if no_face else "中",
            "maker_time": "约 1-2 小时",
        },
        "timeline": timeline,
        "shots": shots,
        "materials_checklist": ([{"item": item, "status": "available"} for item in profile["materials"]]
                                if profile["materials"] else
                                [{"item": "产品图/包装图", "status": "替代方案"},
                                 {"item": "手部演示素材", "status": "替代方案"},
                                 {"item": "卖点字幕卡", "status": "替代方案"}]),
        "live_cta": {
            "mode": live_mode,
            "line": cta_line,
            "variants": [cta_line, "点进直播间报「视频」领专属权益"],
            "compliance_note": "不承诺效果/成交；权益以直播间实际为准" if no_activity else "权益以直播间实际为准",
        },
        "predicted": {},
        "variants": [],
        "compliance": compliance,
        "warnings": ["script_engine 未就绪，本脚本由模板兜底生成（内容可直接用于拍摄，但建议引擎到位后重新生成）"]
        if not _engine_info()["available"] else [],
        "disclaimers": ["本脚本为 AI/模板辅助生成，拍摄前请确认活动信息与合规要求；不承诺成交效果。"],
    }
    return script


def generate_script(brief: Any, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    options = options or {}
    engine = _load_engine()
    normalized_options = {
        "duration": _as_duration(options, brief if isinstance(brief, dict) else {}),
        "duration_s": _as_duration(options, brief if isinstance(brief, dict) else {}),
        "no_activity": bool(options.get("no_activity")),
        "no_face": bool(options.get("no_face")),
        "materials_limited": bool(options.get("materials_limited")),
        "goal": options.get("goal"),
        "category": options.get("category"),
    }
    script: Optional[Dict[str, Any]] = None
    engine_name = "fallback_template"
    if engine is not None and callable(getattr(engine, "generate", None)):
        try:
            generated = engine.generate(brief if isinstance(brief, dict) else {}, normalized_options)
            if isinstance(generated, dict) and generated:
                script = generated
                engine_name = "script_engine"
        except Exception:
            script = None
    if not script:
        script = _fallback_script(brief, normalized_options)
        engine_name = "fallback_template"
    evaluation = brief_bridge.evaluate(brief=brief, script=script, options=normalized_options)
    script["evaluation"] = evaluation
    script["predicted"] = {
        "model_version": data_store.frozen_metrics().get("model_version"),
        "basis": "brief_bridge（与视频诊断同一多因子框架的拍摄前评估）",
        "factors": evaluation.get("factors"),
        "content_score": evaluation.get("predicted_v1", {}).get("score"),
        "grade": evaluation.get("predicted_v1", {}).get("grade"),
        "grade_label": evaluation.get("predicted_v1", {}).get("grade_label"),
        "strengths": evaluation.get("strengths"),
        "weaknesses": evaluation.get("gaps"),
        "advice_count": len(evaluation.get("advice") or []),
        "disclaimer": "内容侧计划评估，非成交/ROI 预测",
    }
    script.setdefault("script_id", _new_id("script"))
    saved = save_artifact("script", script)
    script["saved_id"] = saved["id"]
    return {"script_id": saved["id"], "script": script, "evaluation": evaluation, "engine": engine_name}


def regenerate_script(payload: Dict[str, Any]) -> Dict[str, Any]:
    brief = payload.get("brief")
    script = payload.get("script")
    options = dict(payload.get("options") or {})
    sections = payload.get("sections")
    if isinstance(sections, list) and sections:
        options["section"] = sections[0]
    if isinstance(payload.get("section"), str):
        options["section"] = payload["section"]
    if script is None and payload.get("script_id"):
        document = load_artifact("script", str(payload["script_id"]))
        script = (document or {}).get("payload")
    if brief is None and isinstance(script, dict):
        brief = script.get("brief")
    engine = _load_engine()
    original = script if isinstance(script, dict) else None
    result_script: Optional[Dict[str, Any]] = None
    engine_name = "fallback_template"
    if engine is not None and callable(getattr(engine, "regenerate", None)):
        try:
            regenerated = engine.regenerate(brief if isinstance(brief, dict) else {}, options)
            if isinstance(regenerated, dict) and regenerated:
                result_script = regenerated
                engine_name = "script_engine"
        except Exception:
            result_script = None
    if result_script is None:
        if original:
            keep_timeline = original.get("timeline")
            result_script = _fallback_script(brief, options)
            section = str(options.get("section") or "").upper()
            if keep_timeline and not section:
                result_script["timeline"] = keep_timeline
        else:
            result_script = _fallback_script(brief, options)
        engine_name = "fallback_template"
    evaluation = brief_bridge.evaluate(brief=brief, script=result_script, options=options)
    result_script["evaluation"] = evaluation
    result_script.setdefault("predicted", {})
    result_script["predicted"]["content_score"] = evaluation.get("predicted_v1", {}).get("score")
    result_script["predicted"]["grade"] = evaluation.get("predicted_v1", {}).get("grade")
    result_script["regenerated_section"] = options.get("section")
    saved = save_artifact("script", result_script)
    result_script["saved_id"] = saved["id"]
    return {"script_id": saved["id"], "script": result_script, "evaluation": evaluation, "engine": engine_name}


# ---------------------------------------------------------------------------
# AI 增强（survey_ai / script_ai，模块缺失/失败自动降级，永不 500）
# ---------------------------------------------------------------------------
def _load_optional_module(name: str) -> Optional[Any]:
    try:
        module = importlib.import_module(f"core.{name}")
        return module
    except Exception:
        return None


def ai_followup(payload: Dict[str, Any], api_key: Optional[str] = None,
                model: Optional[str] = None, base_url: Optional[str] = None) -> Dict[str, Any]:
    schema_info = load_survey_schema()
    answers = payload.get("answers") if isinstance(payload.get("answers"), dict) else {}
    module = _load_optional_module("survey_ai")
    if module is not None and callable(getattr(module, "suggest_followup", None)):
        try:
            result = module.suggest_followup(answers, schema=payload.get("schema") or schema_info.get("schema"),
                                             limit=int(payload.get("limit") or 1), api_key=api_key,
                                             model=model, base_url=base_url,
                                             context={"asked_ids": payload.get("asked_ids") or [],
                                                      "used_followups": payload.get("used_followups")})
            if isinstance(result, dict):
                result.setdefault("ok", True)
                return result
        except Exception as exc:
            fallback = _template_followup(answers)
            fallback["degraded_from"] = "SURVEY_AI_ERROR"
            fallback["degraded_reason"] = str(exc)[:200]
            return fallback
    return _template_followup(answers)


def _template_followup(answers: Dict[str, Any]) -> Dict[str, Any]:
    # 规则模板：只有两个明确缺口时给 1 个可跳过的澄清问题
    problem = _answer_value(answers, "m2_problem") or ""
    materials = _answer_value(answers, "m4_materials")
    live = _answer_value(answers, "m6_live") or ""
    if not problem and isinstance(answers, dict) and any(str(key).startswith("m2") for key in answers):
        return {"ok": True, "mode": "offline", "source": "rule", "question": "他们最想解决的一个具体问题是什么？",
                "why": "明确一个具体痛点，脚本开头钩子会更抓人", "skip_default": "系统按品类通用痛点生成",
                "skip_label": "先跳过", "kind": "clarify",
                "options": None, "meta": {"asked_ids": ["ai_problem"]}}
    if materials in ("暂无", ["暂无"]) and live in ("live", "scheduled"):
        return {"ok": True, "mode": "offline", "source": "rule",
                "question": "没有任何素材也能拍：你更愿意用产品图+字幕，还是拍手部演示？",
                "why": "素材受限需要确定替代拍法", "skip_default": "系统默认产品图+字幕",
                "skip_label": "先跳过", "kind": "clarify",
                "options": [{"value": "product_only", "label": "产品图+字幕"},
                            {"value": "hand_demo", "label": "手部演示"}],
                "meta": {"asked_ids": ["ai_material"]}}
    return {"ok": True, "mode": "offline", "source": "none", "question": None, "why": "",
            "skip_default": None, "skip_label": "不需要", "kind": "clarify", "options": None,
            "meta": {"asked_ids": []}}


def ai_script_narrate(payload: Dict[str, Any], api_key: Optional[str] = None,
                      model: Optional[str] = None, base_url: Optional[str] = None) -> Dict[str, Any]:
    script = payload.get("script")
    if not isinstance(script, dict):
        _err("MISSING_SCRIPT", "narrate 需要 script 对象", ["POST /api/script/generate 后传入"], 400)
    language = str(payload.get("language") or "zh")
    style = str(payload.get("style") or "seller")
    module = _load_optional_module("script_ai")
    if module is not None and callable(getattr(module, "narrate_script", None)):
        try:
            result = module.narrate_script(script, language=language, style=style,
                                           api_key=api_key, model=model, base_url=base_url)
            if isinstance(result, dict):
                return result
        except Exception as exc:
            fallback = _template_narrate_script(script)
            fallback["degraded_from"] = "SCRIPT_AI_ERROR"
            fallback["degraded_reason"] = str(exc)[:200]
            return fallback
    return _template_narrate_script(script)


def _template_narrate_script(script: Dict[str, Any]) -> Dict[str, Any]:
    timeline = script.get("timeline") or []
    polished = []
    for index, item in enumerate(timeline):
        if not isinstance(item, dict):
            continue
        original = str(item.get("line") or item.get("台词") or "")
        polished.append({
            "segment_id": item.get("section") or f"seg{index + 1}",
            "start": item.get("start"), "end": item.get("end"),
            "original": original,
            "polished": original,
            "changed": False,
        })
    cta = script.get("live_cta") or {}
    return {
        "ok": True,
        "mode": "offline",
        "generated_by": "template",
        "data": {
            "polished": polished,
            "timeline_unchanged": True,
            "cta_variants": [{"id": "cta_1", "label": "通用进房", "text": cta.get("line") or "点进直播间看看"}],
            "compliance_checks": (script.get("compliance") or {}).get("blockers") or [],
            "activity_numbers_confirmed": bool((script.get("compliance") or {}).get("activity_confirmed")),
            "notes": ["未启用 AI 润色（无 Key 或 AI 模块未就绪），台词保持模板原文"],
            "disclaimer": "台词润色为辅助建议，不改变时间轴与事实，不承诺成交效果。",
        },
    }


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------
def _h_survey_schema(req: Any) -> Dict[str, Any]:
    info = load_survey_schema()
    data = {
        "schema": info["schema"],
        "brief_schema": info["brief_schema"],
        "limits": info["limits"],
        "version": info["version"],
        "source": info["source"],
        "delivered": info["delivered"],
        "options": info.get("options") or {},
    }
    if not info["delivered"]:
        data["fallback"] = True
        data["note"] = ("product-survey 的正式 survey_schema.json 尚未落盘，当前返回后端最小同构 schema；"
                        "前端可继续使用本地 fallback，正式 schema 到位后无需改接口")
    return _ok(data)


def _answers_payload(req: Any) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    body = req.json() if req.method == "POST" else {}
    answers = body.get("answers") if isinstance(body.get("answers"), dict) else {}
    if not answers and isinstance(body.get("brief"), dict):
        answers = body["brief"].get("answers") if isinstance(body["brief"].get("answers"), dict) else body["brief"]
    return body, answers


def _h_survey_next(req: Any) -> Dict[str, Any]:
    body, answers = _answers_payload(req)
    schema_info = load_survey_schema()
    extra_questions = body.get("extra_questions") or body.get("ai_questions")
    if isinstance(extra_questions, dict):
        extra_questions = [extra_questions]
    if not isinstance(extra_questions, list):
        extra_questions = None
    flow_data = _build_flow(schema_info["schema"], answers, schema_info["limits"],
                            skipped=body.get("skipped") if isinstance(body.get("skipped"), list) else None,
                            extra_questions=extra_questions)
    next_question = flow_data["next"]
    done = next_question is None
    progress = {
        "answered": len(flow_data["answered"]),
        "screen_count": len(flow_data["flow"]),
        "question_count": len(flow_data["answered"]),
        "followup_count": len(flow_data["followups"]),
        "base_count": len(flow_data["base_questions"]),
    }
    branch_trace = []
    for follow in flow_data["followups"]:
        branch_trace.append({"question_id": follow["id"], "follow_up_of": follow.get("_followup_of"),
                             "module": follow.get("module"),
                             "reason": "触发条件命中，追问已加入流程（≤6 屏/模块≤2/深度≤2）"})
    data = {
        "done": done,
        "next": _question_for_client(next_question) if next_question else None,
        "next_question": _question_for_client(next_question) if next_question else None,
        "summary": _summary(schema_info["schema"], answers, flow_data) if done else None,
        "progress": progress,
        "counts": progress,
        "branch_trace": branch_trace,
        "limits": schema_info["limits"],
        "source": schema_info["source"],
    }
    return _ok(data)


def _h_survey_validate(req: Any) -> Dict[str, Any]:
    body, answers = _answers_payload(req)
    schema_info = load_survey_schema()
    flow_data = _build_flow(schema_info["schema"], answers, schema_info["limits"])
    errors: List[Dict[str, Any]] = []
    missing_required: List[str] = []
    for question in flow_data["base_questions"]:
        if question.get("required") and not _is_answered(answers, question["id"]):
            missing_required.append(question["id"])
            errors.append({"field": question["id"], "code": "MISSING_REQUIRED",
                           "message": f"必答题未填写：{question.get('title') or question['id']}"})
    for question in flow_data["flow"]:
        value = _answer_value(answers, question["id"])
        if value in (None, ""):
            continue
        options = question.get("options") or []
        allowed = [option.get("value") for option in options if isinstance(option, dict)]
        # 动态/系统占位值：只允许 schema 明确给出的（options / options_dynamic.empty_fallback / 默认值）
        dynamic_allowed: List[Any] = []
        dynamic = question.get("options_dynamic")
        if isinstance(dynamic, dict):
            for fallback in dynamic.get("empty_fallback") or []:
                if isinstance(fallback, dict):
                    dynamic_allowed.append(fallback.get("value"))
        default = question.get("default")
        if isinstance(default, dict):
            dynamic_allowed.append(default.get("value"))
        elif default is not None:
            dynamic_allowed.append(default)
        if allowed:
            values = value if isinstance(value, list) else [value]
            invalid = [item for item in values
                       if item not in allowed and item not in dynamic_allowed]
            if invalid:
                errors.append({"field": question["id"], "code": "INVALID_OPTION",
                               "message": f"选项不合法：{invalid}"})
        max_length = question.get("max_length")
        if max_length and isinstance(value, str) and len(value) > int(max_length):
            errors.append({"field": question["id"], "code": "TOO_LONG",
                           "message": f"内容超出 {max_length} 字"})
    validated = {
        "valid": not errors,
        "errors": errors,
        "missing_required": missing_required,
        "followup_count": len(flow_data["followups"]),
        "screen_count": len(flow_data["flow"]),
        "limits_ok": len(flow_data["flow"]) <= int(schema_info["limits"].get("max_questions", 14)),
        "defaults_applied": _apply_defaults(answers, flow_data),
        "limits": schema_info["limits"],
    }
    return _ok(validated)


def _brief_document(body: Dict[str, Any], answers: Dict[str, Any]) -> Dict[str, Any]:
    brief = body.get("brief") if isinstance(body.get("brief"), dict) else None
    if brief is None:
        brief = {
            "schema_version": "1.0.0",
            "answers": answers,
            "followups": body.get("followups") or {},
            "defaulted": body.get("defaulted") or [],
            "skipped": body.get("skipped") or [],
            "branch_trace": body.get("branch_trace") or [],
            "limits": body.get("limits") or {},
            "saved_at": _now(),
        }
    schema_info = load_survey_schema()
    flow_data = _build_flow(schema_info["schema"], answers or brief.get("answers") or {},
                            schema_info["limits"])
    validation = _h_survey_validate(req=None) if False else None  # 通过下面的轻校验替代
    missing = [question["id"] for question in flow_data["base_questions"]
               if question.get("required") and not _is_answered(answers or brief.get("answers") or {}, question["id"])]
    if missing:
        _err("MISSING_BRIEF_FIELDS",
             f"brief 缺少必填项（{len(missing)} 项）",
             ["补全量表必答项后重试", "GET /api/survey/next 可获取下一题"],
             http_status=400, details={"missing": missing})
    brief.setdefault("schema_version", "1.0.0")
    brief["saved_at"] = _now()
    return brief


def _h_brief_save(req: Any) -> Dict[str, Any]:
    body, answers = _answers_payload(req)
    if not body or (not answers and not isinstance(body.get("brief"), dict)):
        # 客户模式空态：还没有量表答案时返回 200 + 引导，而不是 400 报错
        return _ok({"saved": False, "needs_answers": True, "brief_id": None, "brief": None,
                    "evaluation": None,
                    "message": "还没有量表答案：先完成量表，或从首页「不知道怎么拍？先理清推广信息」进入",
                    "next_steps": ["GET /api/survey/schema 获取题目",
                                   "POST /api/survey/next 逐题作答",
                                   "完成后 POST /api/brief 保存"]})
    brief = _brief_document(body, answers)
    saved = save_artifact("brief", brief, body.get("brief_id") or body.get("id"))
    evaluation = brief_bridge.evaluate(brief=brief)
    return _ok({"brief_id": saved["id"], "saved_at": saved["saved_at"], "brief": brief,
                "evaluation": evaluation, "url": f"/api/brief/{saved['id']}"})


def _h_brief_list(req: Any) -> Dict[str, Any]:
    query = req.query or {}
    if query.get("latest") in (["1"], ["true"], ["yes"]):
        document = latest_artifact("brief")
        if document is None:
            _err("BRIEF_NOT_FOUND", "暂无已保存的量表 brief", ["先 POST /api/brief 保存"], 404)
        return _ok(document)
    directory = _briefs_dir()
    items = []
    if directory.is_dir():
        for file in sorted(directory.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)[:50]:
            document = _read_json(file)
            if isinstance(document, dict):
                items.append({"id": document.get("id"), "saved_at": document.get("saved_at"),
                              "kind": document.get("kind")})
    return _ok({"briefs": items, "total": len(items)})


def _h_brief_get(req: Any) -> Dict[str, Any]:
    brief_id = str((req.params or {}).get("brief_id") or (req.query.get("id") or [""])[0])
    document = load_artifact("brief", brief_id)
    if document is None:
        _err("BRIEF_NOT_FOUND", f"brief 不存在：{brief_id}", ["GET /api/brief 查看已保存列表"], 404)
    return _ok(document)


def _h_products(req: Any) -> Dict[str, Any]:
    library = load_products()
    if not library.get("available"):
        _err("PRODUCT_LIBRARY_NOT_READY", "美妆产品库尚未就绪",
             ["product-data 正在落盘 data/product_library.json", "前端可先用本地产品库 fallback"],
             http_status=503, details={"source": "data/product_library.json"})
    query = req.query or {}
    category_values = query.get("category") or []
    category = category_values[0] if category_values else None
    keyword_values = query.get("q") or query.get("keyword") or []
    keyword = keyword_values[0] if keyword_values else None
    try:
        limit_values = query.get("limit") or ["100"]
        limit = int(limit_values[0])
    except (TypeError, ValueError):
        limit = 100
    products = list(library["products"])
    if category:
        products = [item for item in products
                    if str(item.get("category")) == str(category)
                    or str(item.get("category_name")) == str(category)]
    if keyword:
        needle = str(keyword)
        products = [item for item in products
                    if needle in json.dumps(item, ensure_ascii=False)]
    return _ok({"products": products[:limit], "total": len(products),
                "categories": library["categories"], "note": library.get("note"),
                "source": library.get("source")})


def _h_script_generate(req: Any) -> Dict[str, Any]:
    body = req.json()
    brief = body.get("brief")
    if brief is None and body.get("brief_id"):
        document = load_artifact("brief", str(body["brief_id"]))
        brief = ((document or {}).get("payload") or {}).get("brief") or (document or {}).get("payload")
        if brief is None:
            _err("BRIEF_NOT_FOUND", f"brief 不存在：{body.get('brief_id')}",
                 ["POST /api/brief 保存量表结果"], http_status=404)
    if brief is None:
        _err("MISSING_BRIEF", "缺少 brief：请先完成量表并 POST /api/brief 保存",
             ["POST /api/brief 保存量表结果", "或在前端使用本地 fallback 生成"], 400,
             details={"required": ["brief", "brief_id"]})
    if not isinstance(brief, dict) or not brief:
        _err("MISSING_BRIEF_FIELDS", "brief 为空或缺少必填内容（至少需要主推产品/品类信息）",
             ["POST /api/survey/next 完成量表", "POST /api/brief 保存后再生成脚本"], 400,
             details={"missing": ["m1_product"], "received_keys": list(brief) if isinstance(brief, dict) else []})
    return _ok(generate_script(brief, body.get("options") or {}))


def _h_script_evaluate(req: Any) -> Dict[str, Any]:
    body = req.json()
    brief = body.get("brief")
    script = body.get("script")
    if brief is None and body.get("brief_id"):
        document = load_artifact("brief", str(body["brief_id"]))
        brief = ((document or {}).get("payload") or {}).get("brief") or (document or {}).get("payload")
    if script is None and body.get("script_id"):
        document = load_artifact("script", str(body["script_id"]))
        script = (document or {}).get("payload")
    if brief is None and isinstance(script, dict):
        brief = script.get("brief")
    if brief is None and script is None:
        _err("MISSING_INPUT", "evaluate 需要 brief 或 script 之一",
             ["传入 brief（量表结果）或 script（/api/script/generate 结果）"], 400)
    evaluation = brief_bridge.evaluate(brief=brief, script=script, options=body.get("options") or {})
    return _ok(evaluation)


def _h_script_regenerate(req: Any) -> Dict[str, Any]:
    body = req.json()
    if not body:
        _err("EMPTY_INPUT", "regenerate 需要 script / script_id / brief",
             ["传入 script_id 或 script 对象"], 400)
    return _ok(regenerate_script(body))


def _h_script_save(req: Any) -> Dict[str, Any]:
    body = req.json()
    script = body.get("script") if isinstance(body.get("script"), dict) else body
    if not isinstance(script, dict) or not script:
        _err("MISSING_SCRIPT", "缺少 script", ["POST /api/script/generate 后保存"], 400)
    saved = save_artifact("script", script, body.get("script_id") or script.get("script_id"))
    script["saved_id"] = saved["id"]
    return _ok({"script_id": saved["id"], "saved_at": saved["saved_at"], "script": script})


def _h_script_get(req: Any) -> Dict[str, Any]:
    script_id = str((req.params or {}).get("script_id") or "")
    document = load_artifact("script", script_id)
    if document is None:
        _err("SCRIPT_NOT_FOUND", f"脚本不存在：{script_id}", ["POST /api/script/generate 生成脚本"], 404)
    return _ok(document)


def _h_survey_followup(req: Any) -> Dict[str, Any]:
    body = req.json()
    api_key = req.headers.get("X-DeepSeek-Key") or body.get("api_key")
    return _ok(ai_followup(body, api_key=api_key, model=body.get("model"),
                           base_url=body.get("base_url")))


def _h_script_narrate(req: Any) -> Dict[str, Any]:
    body = req.json()
    if not isinstance(body.get("script"), dict) or not body.get("script"):
        # 客户模式空态：脚本还没生成时返回 200 + 引导
        return {"ok": True, "mode": "offline", "generated_by": "none",
                "data": None, "code": "MISSING_SCRIPT",
                "message": "还没有可润色的脚本：先完成量表生成脚本",
                "next_steps": ["POST /api/survey/next 完成量表",
                               "POST /api/brief 保存 brief",
                               "POST /api/script/generate 生成脚本"],
                "customer_empty": True}
    api_key = req.headers.get("X-DeepSeek-Key") or body.get("api_key")
    result = ai_script_narrate(body, api_key=api_key, model=body.get("model"),
                               base_url=body.get("base_url"))
    result.setdefault("ok", True)
    return result


def capabilities() -> Dict[str, Any]:
    schema_info = load_survey_schema()
    library = load_products()
    engine = _engine_info()
    return {
        "survey": True,
        "survey_schema_delivered": bool(schema_info.get("delivered")),
        "survey_source": schema_info.get("source"),
        "script": True,
        "script_engine": engine,
        "products": bool(library.get("available")),
        "products_count": library.get("total") or 0,
        "brief": True,
        "brief_bridge": True,
        "mode": str(paths.cfg("mode", "customer")),
        "provider_enabled": bool(paths.cfg("provider.enabled", True)),
    }


def mode_info() -> Dict[str, Any]:
    return {
        "mode": str(paths.cfg("mode", "customer")),
        "provider_enabled": bool(paths.cfg("provider.enabled", True)),
        "provider_flag": "provider",
        "internal_pages": ["cases", "model", "skill"],
        "client_pages": ["home", "script", "videos", "diagnose", "assistant", "settings"],
        "survey_ready": True,
        "script_ready": True,
        "products_ready": bool(load_products().get("available")),
        "narrate_ready": True,
    }


def register_routes(router: Any) -> None:
    router.add("GET", "/api/mode", lambda req: _ok(mode_info()))
    router.add("GET", "/api/survey/schema", _h_survey_schema)
    router.add("POST", "/api/survey/next", _h_survey_next)
    router.add("POST", "/api/survey/validate", _h_survey_validate)
    router.add("POST", "/api/survey/save", _h_brief_save)
    router.add("POST", "/api/survey/followup", _h_survey_followup)
    router.add("POST", "/api/brief", _h_brief_save)
    router.add("GET", "/api/brief", _h_brief_list)
    router.add("GET", "/api/brief/{brief_id}", _h_brief_get)
    router.add("GET", "/api/products", _h_products)
    router.add("POST", "/api/script/generate", _h_script_generate)
    router.add("POST", "/api/script/evaluate", _h_script_evaluate)
    router.add("POST", "/api/script/regenerate", _h_script_regenerate)
    router.add("POST", "/api/script/save", _h_script_save)
    router.add("POST", "/api/script/narrate", _h_script_narrate)
    router.add("GET", "/api/script/{script_id}", _h_script_get)
