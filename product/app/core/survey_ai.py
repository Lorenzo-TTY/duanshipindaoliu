# -*- coding: utf-8 -*-
"""survey_ai.py — 量表「有界个性化澄清追问」（Round4 / v2 客户版）。

职责（对应架构 v2 §3.2「不无限追问」与 task-21）：
* 基于已答量表答案，生成**至多 1 个**「澄清/偏好」类补充问题（带"为什么问"与"跳过默认"）；
* **绝不新增事实类追问**（价格/时间/规格/色号/品牌/联系方式等由问卷 schema 的 follow_up 负责，本模块不重复问）；
* 无有效追问价值时返回空（`question=None`），不硬问；
* 无 Key → 确定性规则模板（离线可用，`mode="offline"`）；有 Key → DeepSeek 生成但强校验
  （≤1 问、必须含跳过默认、事实类问题直接拒绝），校验失败自动回退规则或空；
* 客户版措辞（不出现内部模型/案例库/权重等术语）。

公开接口
--------
    suggest_followup(answers, schema=None, limit=1, *,
                     api_key=None, model=None, base_url=None, context=None) -> dict

返回::

    {"ok": true,
     "question": str | None,          # 至多 1 个；None=不追问
     "why": str,                      # 为什么问（展示给商家的一句话）
     "skip_default": str | None,      # 跳过/不确定时采用的系统默认（必须给）
     "skip_label": str,               # 跳过按钮文案
     "options": [{"value","label"}] | None,   # 可选澄清选项（不含事实录入）
     "kind": "clarify",               # 只允许澄清类
     "mode": "offline" | "deepseek",
     "source": "rule" | "llm" | "fallback_rule" | "none",
     "reason": str,                   # 内部/日志用（不直接展示给客户）
     "meta": {"asked_ids": [...], "limit": 1}}
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

__all__ = [
    "suggest_followup",
    "MAX_FOLLOWUPS",
    "FACT_QUESTION_PATTERN",
    "is_fact_question",
    "flatten_answers",
]

MAX_FOLLOWUPS = 1
DEFAULT_SKIP_LABEL = "不确定，按默认来"

# ---------------------------------------------------------------------------
# 内容源（product-ux-content 的 survey_copy.json，仅产品内部路径；缺失用内置文案）
# ---------------------------------------------------------------------------
_CONTENT_CACHE: Dict[str, Any] = {}
_SURVEY_COPY_FILE = "survey_copy.json"


def _product_root() -> Any:
    try:
        from . import tool_registry as TR  # type: ignore
        return TR.product_root()
    except Exception:
        from pathlib import Path
        return Path(__file__).resolve().parents[2]


def _load_survey_copy() -> Dict[str, Any]:
    if "copy" in _CONTENT_CACHE:
        return _CONTENT_CACHE["copy"]
    from pathlib import Path
    import os
    root = _product_root()
    cands = []
    env = os.environ.get("LVFLOW_CONTENT_DIR")
    if env:
        cands.append(Path(env))
    cands.extend([Path(root) / "data" / "content", Path(root) / "app" / "web" / "js" / "content"])
    data: Dict[str, Any] = {}
    for cand in cands:
        try:
            path = cand / _SURVEY_COPY_FILE
            if path.is_file():
                loaded = json.loads(path.read_text(encoding="utf-8-sig"))
                if isinstance(loaded, dict):
                    data = loaded
                    break
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
    _CONTENT_CACHE["copy"] = data
    return data


def _copy_labels() -> Dict[str, str]:
    data = _load_survey_copy()
    clarify = data.get("llmClarify") if isinstance(data.get("llmClarify"), dict) else {}
    labels = data.get("labels") if isinstance(data.get("labels"), dict) else {}
    return {
        "skip_label": str(clarify.get("skipLabel") or labels.get("skip") or DEFAULT_SKIP_LABEL),
        "why_label": str(clarify.get("whyLabel") or "为什么问这个"),
        "tag": str(clarify.get("tag") or "补充一问（可不答）"),
        "hint": str(clarify.get("maxOneHint") or "最多只多问这一句，不会一直追问。"),
    }


def _finalize(result: Dict[str, Any]) -> Dict[str, Any]:
    """补充内容源文案标签（skipLabel/whyLabel/tag/hint），保持契约字段不变。"""
    try:
        labels = _copy_labels()
    except Exception:  # pragma: no cover - 防御
        return result
    if labels:
        if result.get("skip_label") in (None, "", DEFAULT_SKIP_LABEL):
            result["skip_label"] = labels["skip_label"]
        result.setdefault("why_label", labels["why_label"])
        result.setdefault("tag", labels["tag"])
        result.setdefault("hint", labels["hint"])
    return result

# 事实类追问识别（LLM 输出若命中 → 拒绝；规则候选不生成此类问题）
FACT_QUESTION_PATTERN = re.compile(
    r"(多少钱|价格是多少|什么价|几块钱|哪天|几号|什么时候|几点|开播时间|"
    r"什么规格|多少毫升|几克|什么色号|哪个色号|什么品牌|品牌是什么|"
    r"电话|手机号|微信|地址|姓名|联系人)"
)

# 数字/活动类数字（用于合规提示，不用于改写）
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|％|元|块|ml|g|小时|h|天|分钟|min|秒|s|瓶|支|片|件|盒|套)?")


# ---------------------------------------------------------------------------
# 答案/问卷的容错解析（survey schema 未定型前也能工作）
# ---------------------------------------------------------------------------
def _leaf_text(value: Any) -> str:
    """把任意答案值转成可读文本。"""
    if value is None or isinstance(value, bool):
        return "" if value is None else ("是" if value else "否")
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        for key in ("value", "label", "text", "answer", "content", "title"):
            if key in value and value[key] not in (None, ""):
                return _leaf_text(value[key])
        # multi-select: {"options": [...]}
        for key in ("options", "selected", "values", "items"):
            if isinstance(value.get(key), list):
                return "、".join(_leaf_text(x) for x in value[key] if _leaf_text(x))
        return "、".join(_leaf_text(v) for v in value.values() if _leaf_text(v))
    if isinstance(value, (list, tuple, set)):
        return "、".join(_leaf_text(x) for x in value if _leaf_text(x))
    return str(value)


def flatten_answers(answers: Any) -> Dict[str, str]:
    """把 answers 展平成 {key: 文本}（支持扁平/模块嵌套/列表/后端 brief 结构）。"""
    flat: Dict[str, str] = {}

    def walk(node: Any, path: str, depth: int) -> None:
        if depth > 5 or node is None:
            return
        if isinstance(node, dict):
            # 常见容器键先展开
            for container in ("answers", "modules", "data", "brief", "responses", "values"):
                if isinstance(node.get(container), (dict, list)):
                    walk(node[container], path, depth + 1)
            # {"value": x} 视为叶子
            if any(k in node for k in ("value", "answer", "label")) and not any(
                    isinstance(v, (dict, list)) for v in node.values() if v is not None):
                text = _leaf_text(node)
                if text:
                    key = path or str(node.get("id") or node.get("question_id") or "")
                    if key:
                        flat[key] = text
                        flat[key.split(".")[-1]] = text
                return
            for key, val in node.items():
                if isinstance(val, (dict, list)):
                    walk(val, f"{path}.{key}" if path else str(key), depth + 1)
                else:
                    text = _leaf_text(val)
                    if text:
                        flat[str(key)] = text
                        flat[str(key).lower()] = text
                        if path:
                            flat[f"{path}.{key}"] = text
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, dict):
                    qid = item.get("id") or item.get("question_id") or item.get("key")
                    if qid:
                        text = _leaf_text(item)
                        if text:
                            flat[str(qid)] = text
                            flat[str(qid).lower()] = text
                    else:
                        walk(item, path, depth + 1)
                elif _leaf_text(item):
                    flat[f"{path}[{len(flat)}]"] = _leaf_text(item)

    walk(answers, "", 0)
    return {k: v for k, v in flat.items() if v}


def _all_text(flat: Dict[str, str]) -> str:
    return " ".join(flat.values())


def _lookup(flat: Dict[str, str], *needles: str) -> str:
    """按键名/键名片段查找答案文本（不看值内容，避免误判）。"""
    for needle in needles:
        n = needle.lower()
        for key, val in flat.items():
            k = key.lower()
            if k == n or k.endswith("." + n) or n in k:
                return val
    return ""


def _has(flat: Dict[str, str], *needles: str) -> bool:
    return bool(_lookup(flat, *needles))


def _is_skip_value(text: str) -> bool:
    t = (text or "").strip()
    return t in ("", "无", "暂无", "没有", "不清楚", "不确定", "未定", "暂未确定", "还没定", "跳过")


def is_fact_question(text: str) -> bool:
    """是否为事实类追问（价格/时间/规格/联系方式等）。"""
    return bool(FACT_QUESTION_PATTERN.search(text or ""))


def _raw_answers(answers: Any) -> Dict[str, Any]:
    """原始取值 map（用于 schema trigger 求值；multi=数组）。"""
    raw: Dict[str, Any] = {}

    def walk(node: Any, path: str, depth: int) -> None:
        if depth > 5 or node is None:
            return
        if isinstance(node, dict):
            for container in ("answers", "modules", "data", "brief", "responses", "values"):
                if isinstance(node.get(container), (dict, list)):
                    walk(node[container], path, depth + 1)
            if "value" in node and "question" not in node and not any(
                    isinstance(v, (dict, list)) for v in node.values() if v is not None):
                key = path or str(node.get("id") or node.get("question_id") or "")
                if key:
                    raw[key.split(".")[-1]] = node["value"]
                return
            for key, val in node.items():
                if isinstance(val, (dict, list)):
                    walk(val, f"{path}.{key}" if path else str(key), depth + 1)
                else:
                    raw[str(key)] = val
                    if path:
                        raw[f"{path}.{key}"] = val
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, dict):
                    qid = item.get("id") or item.get("question_id") or item.get("key")
                    if qid:
                        raw[str(qid)] = item.get("value", item.get("answer", item.get("label")))
                    else:
                        walk(item, path, depth + 1)

    walk(answers, "", 0)
    return raw


def _raw_get(raw: Dict[str, Any], *needles: str) -> Any:
    for needle in needles:
        n = needle.lower()
        for key, val in raw.items():
            k = str(key).lower()
            if k == n or k.endswith("." + n) or n in k:
                return val
    return None


def _raw_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(x) for x in value if str(x).strip()]
    return [str(value)]


# ---------------------------------------------------------------------------
# schema 条件求值（与 survey schema 的 depends_on / follow_ups.trigger 对齐）
# ---------------------------------------------------------------------------
def _eval_condition(cond: Any, raw: Dict[str, Any]) -> bool:
    """求值 survey schema 条件对象（leaf {question,op,value} / all / any / not）。无法求值按 False。"""
    if not isinstance(cond, dict):
        return False
    if "all" in cond:
        items = cond.get("all")
        return all(_eval_condition(x, raw) for x in items) if isinstance(items, list) else False
    if "any" in cond:
        items = cond.get("any")
        return any(_eval_condition(x, raw) for x in items) if isinstance(items, list) else False
    if "not" in cond:
        return not _eval_condition(cond.get("not"), raw)
    qid = cond.get("question")
    if not qid:
        return False
    actual = _raw_get(raw, str(qid))
    op = str(cond.get("op") or "exists").lower()
    expected = cond.get("value")
    values = _raw_list(actual)
    if op == "exists":
        if isinstance(actual, (list, tuple, set)):
            return len(values) > 0
        return actual not in (None, "", [], {})
    if op == "eq":
        return actual == expected or (len(values) == 1 and values[0] == str(expected))
    if op == "neq":
        return not (actual == expected or (len(values) == 1 and values[0] == str(expected)))
    if op == "in":
        return any(v in _raw_list(expected) for v in values)
    if op == "contains":
        if isinstance(actual, list):
            return str(expected) in [str(x) for x in actual]
        return str(expected) in str(actual or "")
    if op == "contains_any":
        exp = _raw_list(expected)
        if isinstance(actual, list):
            return any(e in [str(x) for x in actual] for e in exp)
        return any(e in str(actual or "") for e in exp)
    if op == "not_contains":
        exp = _raw_list(expected)
        if isinstance(actual, list):
            return not any(e in [str(x) for x in actual] for e in exp)
        return not any(e in str(actual or "") for e in exp)
    return False


def _schema_parts(schema: Any) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    if not isinstance(schema, dict):
        return [], {}
    follow_ups = [x for x in (schema.get("follow_ups") or []) if isinstance(x, dict)]
    limits = schema.get("limits") if isinstance(schema.get("limits"), dict) else {}
    return follow_ups, limits


def _pending_schema_followups(schema: Any, raw: Dict[str, Any], asked_ids: List[str]) -> List[str]:
    """schema 规则追问中「触发条件已成立但尚未作答」的 qid（这些由问卷自己问，AI 不重复）。"""
    follow_ups, _limits = _schema_parts(schema)
    asked = set(str(x) for x in asked_ids)
    pending: List[str] = []
    for fu in follow_ups:
        qid = str(fu.get("id") or fu.get("question") or "")
        if not qid or qid in asked:
            continue
        if fu.get("defer"):
            continue
        if _eval_condition(fu.get("trigger"), raw):
            pending.append(qid)
    return pending


def _schema_limits_defaults(schema: Any) -> Dict[str, Any]:
    _follow_ups, limits = _schema_parts(schema)
    return {
        "max_follow_ups": int(limits.get("max_follow_ups") or 6),
        "max_llm_clarify": min(MAX_FOLLOWUPS, int(limits.get("max_llm_clarify") or 1)),
        "counts_toward_followups": bool(limits.get("llm_clarify_counts_toward_followups", True)),
    }


# ---------------------------------------------------------------------------
# 规则候选（确定性、可解释）
# ---------------------------------------------------------------------------
_CANDIDATES: List[Dict[str, Any]] = [
    {
        "id": "llm_clarify_no_face",
        "why": "不露脸时画面信息少，先确认你想让观众多看到什么，镜头清单和字幕会更有侧重。",
        "skip": "默认按「产品细节 + 手部试用 + 字幕重点」并重安排。",
        "keywords": ("face_no", "不露脸"),
        "closed_by": ("clarify_no_face", "presentation_focus"),
        "build": lambda flat, raw: _no_face_question(flat, raw),
    },
    {
        "id": "llm_clarify_activity",
        "why": "活动信息没完全确认时，脚本要先决定「写完整版」还是「先占位」，避免拍完还得重录。",
        "skip": "默认先占位：只写「直播间有专属福利」，确认后再替换具体数字。",
        "keywords": ("price", "gift", "bundle", "coupon", "lottery"),
        "closed_by": ("clarify_activity_mode", "activity_priority"),
        "build": lambda flat, raw: _activity_question(flat, raw),
    },
    {
        "id": "llm_clarify_cta",
        "why": "同样一条视频，结尾是「马上进房」还是「先关注预约」，拍法和台词差很多。",
        "skip": "默认按直播状态自动选择：直播中→立即进房；预告→预约；未定→先关注。",
        "keywords": ("live", "preview"),
        "closed_by": ("clarify_cta", "cta_style"),
        "build": lambda flat, raw: _cta_question(flat, raw),
    },
    {
        "id": "llm_clarify_duration",
        "why": "30 秒版节奏紧、镜头少；60 秒版能把证明讲透。先确认优先级能少改一版。",
        "skip": "默认按 30 秒快拍版生成（之后可一键切 60 秒）。",
        "keywords": (),
        "closed_by": ("clarify_duration", "duration_priority"),
        "build": lambda flat, raw: _duration_question(flat, raw),
    },
    {
        "id": "llm_clarify_focus",
        "why": "不同效果的拍法不一样：要「不脱妆」得对比+时间标记，要「服帖」得拍近景上妆过程。",
        "skip": "默认按你已经写过的第一个卖点作为主证据。",
        "keywords": (),
        "closed_by": ("clarify_focus", "selling_point_focus"),
        "build": lambda flat, raw: _focus_question(flat, raw),
    },
]


def _option_value_text(flat: Dict[str, str], raw: Dict[str, Any], *needles: str) -> str:
    text = _lookup(flat, *needles)
    if text:
        return text
    val = _raw_get(raw, *needles)
    return "、".join(_raw_list(val))


def _no_face_question(flat: Dict[str, str], raw: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "question": "不露脸版本，你更想让观众多看到「产品细节」还是「使用过程」？",
        "options": [
            {"value": "product_detail", "label": "产品细节（质地/包装/色号）"},
            {"value": "usage_process", "label": "使用过程（上妆/试用/对比）"},
        ],
    }


def _activity_question(flat: Dict[str, str], raw: Dict[str, Any]) -> Dict[str, Any]:
    confirm = str(_raw_get(raw, "m5_confirm", "m5_activity.mode") or "")
    if confirm in ("confirmed", "draft"):
        return {"__skip__": True}  # 活动已确认/已填草稿，不需要再问优先级
    offers = _raw_list(_raw_get(raw, "m5_offer"))
    if offers and all(o == "none" for o in offers):
        return {"__skip__": True}  # 活动未确定 → 直接生成无数字版，不追问
    return {
        "question": "脚本里的活动信息，你想「写完整版」还是「先占位、确认后替换」？",
        "options": [
            {"value": "full", "label": "已确认，直接写完整信息"},
            {"value": "placeholder", "label": "先占位，不写具体数字"},
        ],
    }


def _cta_question(flat: Dict[str, str], raw: Dict[str, Any]) -> Dict[str, Any]:
    status = str(_raw_get(raw, "m6_live_status") or "")
    if status == "unknown":
        return {"__skip__": True}  # 未定 → 通用 CTA，不追问
    return {
        "question": "结尾你更想让观众「马上进直播间」还是「先点关注/预约」？",
        "options": [
            {"value": "enter_now", "label": "马上进直播间"},
            {"value": "follow_first", "label": "先点关注 / 预约"},
        ],
    }


def _duration_question(flat: Dict[str, str], raw: Dict[str, Any]) -> Dict[str, Any]:
    style = str(_raw_get(raw, "m8_duration_style") or "")
    if style.startswith(("s30_", "s60_")):
        return {"__skip__": True}  # 已选择明确时长/风格
    return {
        "question": "更看重「拍得快」还是「讲得完整」？",
        "options": [
            {"value": "fast", "label": "30 秒快拍版"},
            {"value": "full", "label": "60 秒完整版"},
        ],
    }


def _focus_question(flat: Dict[str, str], raw: Dict[str, Any]) -> Dict[str, Any]:
    text = _lookup(flat, "m3_emphasis", "m3_selling_point", "selling_point", "卖点", "核心卖点")
    matched = [k for k in ("持妆", "持久", "不脱妆", "服帖", "不卡粉", "遮瑕", "提亮", "不暗沉", "控油")
               if k in text]
    options: List[Dict[str, str]] = []
    if any(k in matched for k in ("持妆", "持久", "不脱妆", "不暗沉", "控油")):
        options.append({"value": "long_wear", "label": "8 小时不脱妆、不暗沉"})
    if any(k in matched for k in ("服帖", "不卡粉")):
        options.append({"value": "skin_fit", "label": "上妆服帖、不卡粉"})
    if "遮瑕" in matched:
        options.append({"value": "coverage", "label": "遮瑕、修饰瑕疵"})
    if len(options) < 2:
        return {"__skip__": True}  # 卖点不够具体时，不硬问
    a, b = options[0]["label"], options[1]["label"]
    return {
        "question": f"你最想主打的卖点，是「{a}」还是「{b}」？",
        "options": options[:3],
    }


def _context_flags(flat: Dict[str, str], context: Dict[str, Any]) -> Dict[str, Any]:
    """从 context 读取外部限制（已问过 id、已用追问数、追问上限）。"""
    ctx = dict(context or {})
    asked_ids = ctx.get("asked_ids")
    if not isinstance(asked_ids, list):
        asked_raw = _lookup(flat, "asked_ids", "followup_asked")
        asked_ids = [x for x in re.split(r"[,，;；\s]+", asked_raw) if x] if asked_raw else []
    used = ctx.get("used_followups")
    try:
        used = int(used) if used is not None else len(asked_ids)
    except (TypeError, ValueError):
        used = len(asked_ids)
    max_follow_ups = ctx.get("max_follow_ups")
    try:
        max_follow_ups = int(max_follow_ups) if max_follow_ups is not None else 6
    except (TypeError, ValueError):
        max_follow_ups = 6
    return {"asked_ids": [str(x) for x in asked_ids], "used": used, "max_follow_ups": max_follow_ups}


def _rule_candidate(flat: Dict[str, str], raw: Dict[str, Any], context: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    flags = _context_flags(flat, context)
    if flags["used"] >= flags["max_follow_ups"]:
        return None
    all_text = _all_text(flat) + " " + " ".join(x for v in raw.values() for x in _raw_list(v))
    for cand in _CANDIDATES:
        if cand["id"] in flags["asked_ids"]:
            continue
        if _has(flat, *cand["closed_by"]):
            continue
        keywords = cand["keywords"]
        if keywords and not any(k in all_text for k in keywords):
            continue
        payload = cand["build"](flat, raw)
        if payload.get("__skip__"):
            continue
        question = str(payload.get("question") or "").strip()
        if not question or is_fact_question(question):
            continue
        options = payload.get("options")
        return {
            "ok": True,
            "question": question[:160],
            "why": str(cand["why"])[:200],
            "skip_default": str(payload.get("skip_override") or cand["skip"])[:200],
            "skip_label": DEFAULT_SKIP_LABEL,
            "options": options[:3] if isinstance(options, list) else None,
            "kind": "clarify",
            "mode": "offline",
            "source": "rule",
            "reason": f"rule:{cand['id']}",
            "counts_toward_followups": True,
            "record": {"mode": "llm_clarify", "reason": "llm_clarify", "counts_toward_followups": True},
            "meta": {"asked_ids": [cand["id"]], "limit": MAX_FOLLOWUPS,
                     "used_followups": flags["used"], "max_follow_ups": flags["max_follow_ups"]},
        }
    return None


# ---------------------------------------------------------------------------
# DeepSeek 路径（强约束）
# ---------------------------------------------------------------------------
_LLM_SYSTEM = (
    "你是量表填写助手。任务：根据用户已经填写的推广信息，判断是否值得再问 1 个「澄清/偏好」类问题（不是收集事实）。\n"
    "硬性规则（违反任意一条即视为无效输出）：\n"
    "1) 最多 1 个问题，必须能用「是 A 还是 B」或 2-3 个选项回答；\n"
    "2) 禁止问事实类信息：价格、时间、规格、色号、品牌、联系方式、账号等（这些由问卷自己收集）；\n"
    "3) 必须提供「跳过默认」：用户跳过时采用的系统默认值；\n"
    "4) 如果已有信息足够生成脚本，或这个问题对脚本没有实际影响，就输出空问题（question=null），不要硬问；\n"
    "5) 用商家能听懂的口语，不要出现内部模型/权重/案例库/skill 等词。\n"
    '只输出严格 JSON：{"question": str|null, "why": str, "skip_default": str|null, '
    '"options": [{"value": str, "label": str}] | null}'
)


def _llm_followup(flat: Dict[str, str], raw: Dict[str, Any], api_key: Optional[str], model: Optional[str],
                  base_url: Optional[str], context: Optional[Dict[str, Any]] = None) -> Tuple[Optional[Dict[str, Any]], str]:
    """调用 DeepSeek 生成 1 个澄清问题；返回 (合法结果|None, 失败原因)。"""
    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
    except ImportError as exc:  # pragma: no cover - 防御
        return None, f"deepseek 模块不可用：{exc}"
    ctx = context or {}
    compact = {k: (v if isinstance(v, str) else str(v))[:80] for k, v in list(flat.items())[:40]}
    asked = _context_flags(flat, ctx)["asked_ids"]
    user = (
        "clarify_followup_v1\n"
        "已填写的推广信息（键=题目，值=答案）：\n"
        + json.dumps(compact, ensure_ascii=False)
        + "\n已问过的追问 id：" + json.dumps(asked, ensure_ascii=False)
        + "\n注意：schema 的事实类追问已经/将会由问卷自己完成；你只能问「表达/偏好/重点/说法」类澄清，"
          "且最多 1 个，必须给跳过默认。不需要就问 null。"
    )
    kwargs: Dict[str, Any] = {"tools": [], "temperature": 0.2, "max_tokens": 400}
    if model:
        kwargs["model"] = model
    if base_url:
        kwargs["base_url"] = base_url
    result = DS.chat([{"role": "system", "content": _LLM_SYSTEM},
                      {"role": "user", "content": user}], api_key=api_key, **kwargs)
    if not isinstance(result, dict) or not result.get("ok"):
        return None, str((result or {}).get("code") or "LLM_ERROR")
    payload = _parse_json(result.get("reply") or "")
    if not isinstance(payload, dict):
        return None, "LLM_JSON_INVALID"
    question = payload.get("question")
    if question in (None, "", "null"):
        return {"empty": True}, "LLM_EMPTY"
    q = str(question).strip()
    if not q or len(q) > 160:
        return None, "LLM_QUESTION_INVALID"
    if is_fact_question(q):
        return None, "LLM_FACT_QUESTION"
    skip_default = payload.get("skip_default")
    if not isinstance(skip_default, str) or not skip_default.strip():
        return None, "LLM_NO_SKIP_DEFAULT"
    options = payload.get("options")
    clean_options: Optional[List[Dict[str, str]]] = None
    if isinstance(options, list):
        clean_options = []
        for opt in options[:3]:
            if isinstance(opt, dict) and opt.get("label"):
                clean_options.append({"value": str(opt.get("value") or opt["label"])[:40],
                                      "label": str(opt["label"])[:60]})
            elif isinstance(opt, str) and opt.strip():
                clean_options.append({"value": opt.strip()[:40], "label": opt.strip()[:60]})
    why = payload.get("why")
    limits = _context_flags(flat, ctx)
    return {
        "ok": True,
        "question": q,
        "why": str(why or "确认这一点后，脚本能更贴你的实际素材和卖点。")[:200],
        "skip_default": skip_default.strip()[:200],
        "skip_label": DEFAULT_SKIP_LABEL,
        "options": clean_options,
        "kind": "clarify",
        "mode": "deepseek",
        "source": "llm",
        "reason": "llm_clarify",
        "counts_toward_followups": True,
        "record": {"mode": "llm_clarify", "reason": "llm_clarify", "counts_toward_followups": True},
        "meta": {"asked_ids": ["llm_clarify"], "limit": MAX_FOLLOWUPS,
                 "used_followups": limits["used"], "max_follow_ups": limits["max_follow_ups"]},
    }, ""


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


def _empty(mode: str = "offline", reason: str = "NO_VALUABLE_FOLLOWUP",
           source: str = "none") -> Dict[str, Any]:
    return {
        "ok": True, "question": None, "why": "", "skip_default": None,
        "skip_label": DEFAULT_SKIP_LABEL, "options": None, "kind": "clarify",
        "mode": mode, "source": source, "reason": reason,
        "counts_toward_followups": False, "record": None,
        "meta": {"asked_ids": [], "limit": MAX_FOLLOWUPS, "used_followups": 0},
    }


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def suggest_followup(answers: Any, schema: Any = None, limit: int = 1, *,
                     api_key: Optional[str] = None, model: Optional[str] = None,
                     base_url: Optional[str] = None,
                     context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """生成至多 1 个可选澄清追问（永不抛异常；无价值返回 question=None）。

    参数
    ----
    answers : 已答量表答案（扁平 map 如 {m1_product:...} / 模块嵌套 / [{id,value}] / brief 语义结构均可）。
    schema  : survey_schema.json（可选）。用于：① schema 规则追问触发条件求值（未回答且会触发的
              事实追问由问卷自己问，本模块直接返回空，绝不重复）；② limits（追问预算 ≤6）。
    limit   : 上限，强制 ≤1（产品边界）。
    api_key/model/base_url : 有 Key 时走 DeepSeek（强校验，失败回退规则）。
    context : 可选 {asked_ids:[...], used_followups:int, max_follow_ups:int}；
              asked_ids 建议传 brief.answers keys + followups keys + defaulted/skipped。
    """
    try:
        limit = max(0, min(MAX_FOLLOWUPS, int(limit if limit is not None else 1)))
    except (TypeError, ValueError):
        limit = MAX_FOLLOWUPS
    if limit <= 0:
        result = _empty()
        result["reason"] = "LIMIT_ZERO"
        return _finalize(result)
    try:
        flat = flatten_answers(answers)
        raw = _raw_answers(answers)
    except Exception:  # pragma: no cover - 防御
        flat, raw = {}, {}
    context = context if isinstance(context, dict) else {}
    flags = _context_flags(flat, context)
    schema_limits = _schema_limits_defaults(schema)
    max_follow_ups = int(context.get("max_follow_ups") or schema_limits["max_follow_ups"])

    # 追问预算：只统计 schema 追问（asked_ids 里可能包含基础题 key）
    follow_up_ids: set = set()
    try:
        follow_ups, _limits = _schema_parts(schema)
        follow_up_ids = {str(x.get("id")) for x in follow_ups if x.get("id")}
    except Exception:  # pragma: no cover - 防御
        follow_up_ids = set()
    if isinstance(context.get("used_followups"), int):
        used_followups = int(context["used_followups"])
    elif follow_up_ids:
        used_followups = len([x for x in flags["asked_ids"] if x in follow_up_ids])
    else:
        used_followups = flags["used"]
    flags["used"] = used_followups

    # ① schema 规则追问还有待问的（触发成立但未答）→ 问卷先问，AI 不重复
    try:
        pending = _pending_schema_followups(schema, raw, flags["asked_ids"])
    except Exception:  # pragma: no cover - 防御
        pending = []
    if pending:
        result = _empty(reason="SCHEMA_FOLLOWUPS_PENDING:" + ",".join(pending[:6]))
        result["meta"]["used_followups"] = flags["used"]
        result["meta"]["max_follow_ups"] = max_follow_ups
        return _finalize(result)
    # ② 追问预算已满（schema 最多 6 追问；LLM 澄清也计入）
    if flags["used"] >= max_follow_ups:
        result = _empty(reason="FOLLOWUP_BUDGET_EXHAUSTED")
        result["meta"]["used_followups"] = flags["used"]
        result["meta"]["max_follow_ups"] = max_follow_ups
        return _finalize(result)

    rule_context = dict(context)
    rule_context["used_followups"] = flags["used"]
    rule_context["max_follow_ups"] = max_follow_ups
    rule_result = _rule_candidate(flat, raw, rule_context) if flat else None
    if rule_result:
        rule_result["meta"]["max_follow_ups"] = max_follow_ups

    try:
        try:
            from . import deepseek as DS  # type: ignore
        except ImportError:
            import deepseek as DS  # type: ignore
        configured = DS.is_configured(api_key, base_url)
    except Exception:  # pragma: no cover - 防御
        configured = bool(api_key)

    if not configured:
        if rule_result:
            return _finalize(rule_result)
        return _finalize(_empty(reason="NO_VALUABLE_FOLLOWUP"))

    llm_result, llm_reason = _llm_followup(flat, raw, api_key, model, base_url, rule_context)
    if isinstance(llm_result, dict) and llm_result.get("empty"):
        return _finalize(_empty(mode="deepseek", reason="LLM_NO_NEED"))
    if llm_result:
        llm_result["meta"]["max_follow_ups"] = max_follow_ups
        return _finalize(llm_result)
    # LLM 失败/不合法 → 回退规则（标注降级），无规则则不硬问
    if rule_result:
        result = dict(rule_result)
        result["mode"] = "deepseek"
        result["source"] = "fallback_rule"
        result["reason"] = f"LLM_FALLBACK:{llm_reason}"
        result["degraded_from"] = "deepseek"
        return _finalize(result)
    return _finalize(_empty(mode="deepseek", reason=f"LLM_FALLBACK:{llm_reason}", source="none"))


