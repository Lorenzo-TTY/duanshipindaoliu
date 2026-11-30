# -*- coding: utf-8 -*-
"""offline_agent.py — 无 API Key 的离线规则助手（纯标准库）。

产品行为（架构文档「适配 DeepSeek」②）：未配置 DeepSeek API Key 时自动进入本地规则模式，
**核心分析能力完全可用**——意图识别 → 调用内置工具（tool_registry 的 6 个）→ 规则化回答，
并在答复开头明确标注「离线模式（未配置 DeepSeek API）」，末尾给下一步建议。

公开接口
--------
    reply(message, history=None, context=None, runner=None) -> dict
        {
          "ok": True,
          "mode": "offline",
          "reply": str,                 # markdown 中文答复（含离线模式标记）
          "tool_trace": [ {...} ],      # 工具调用轨迹（与在线模式同构）
          "model": "offline-rules-v1",
          "usage": {},
          "suggestions": [str, ...],    # 快捷下一步
          "intent": str,                # 命中的意图（排障/可解释用）
        }

可处理：「分析 43」「解释 DEI」「我该改哪里」「看案例」「这条属于什么类型」
「I1=67.6 I2=13.9 … 帮我算 DEI」等；无法识别时给出能力清单与引导。
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple

try:  # 包内导入（server: from core import offline_agent）
    from . import tool_registry as TR
except ImportError:  # 直接脚本/测试导入（sys.path 指向 app/core）
    import tool_registry as TR  # type: ignore[no-redef]

__all__ = ["reply", "OFFLINE_MARKER", "detect_intent", "suggestions_for"]

OFFLINE_MARKER = "【离线模式（未配置 DeepSeek API）】以下为本地规则助手基于内置模型/skill 的计算结果。"
MODEL_ID = "offline-rules-v1"

_SAMPLE_WORDS = r"(?:样例|案例|样本|视频|编号|案例库|case)?\s*#?\s*"
_NUM_PATTERNS = [
    re.compile(r"(?:分析|看看|看一下|诊断|评估|打分|评分|解读|解读一下|判断|测试|跑一下|算一下)\s*"
               r"(?:一下|下|这个|这条|样例|案例|视频)?\s*[:：#]?\s*(\d{1,2})\s*(?:号|条)?", re.I),
    re.compile(r"(?:样例|案例|样本|编号|fid|video)\s*[:：#]?\s*(\d{1,2})", re.I),
    re.compile(r"^\s*#?(\d{1,2})\s*(?:号|条)?\s*$"),
    re.compile(r"(?:第)\s*(\d{1,2})\s*(?:条|个|号)"),
]
_TIMELINE_HINT = re.compile(r"\d+(?:\.\d+)?\s*(?:s|秒)?\s*[-~—–至]\s*\d+(?:\.\d+)?\s*(?:s|秒)?\s*[:：]")
_INDICATOR_PATTERN = re.compile(r"\b[iI]\s*([1-9])\s*[=:：]\s*([0-9]+(?:\.[0-9]+)?)")
_METRIC_TOKEN_RE = re.compile(r"(?<![A-Za-z])(I\s*[1-9]|D\s*-\s*[A-D])(?![A-Za-z0-9])", re.I)
_METRIC_EXPLAIN_WORDS = ["解释", "是什么", "什么意思", "代表什么", "怎么看", "含义", "通俗", "啥意思", "怎么理解", "含义是"]

_EXPLAIN_TOPIC_WORDS = [
    ("dei", ["dei", "导流效果指数", "分数怎么算", "怎么算", "评分口径", "dei 怎么"]),
    ("thresholds", ["阈值", "分档", "s 档", "a 档", "多少分", "档位"]),
    ("dimensions", ["维度", "d-a", "d-b", "d-c", "d-d", "四个维"]),
    ("indicators", ["指标", "i1", "i2", "i9", "指标池"]),
    ("class", ["分类", "k1", "k2", "k3", "k4", "k5", "k6", "内容形态", "导流意图"]),
    ("weights", ["权重", "三层", "加权", "怎么加权"]),
    ("validation", ["验证", "准确率", "pairwise", "样本量", "可信", "靠谱", "准不准", "准确"]),
    ("caveats", ["边界", "局限", "限制", "能预测成交", "roi", "不能做什么", "注意事项"]),
]

_ADVICE_WORDS = ["改哪里", "怎么改", "怎么优化", "优化建议", "怎么提升", "如何提升", "提升", "改进",
                 "哪里不好", "问题在哪", "有什么问题", "改写", "给我建议", "建议", "怎么办", "怎么调整"]
_EXPLAIN_WORDS = ["解释", "是什么", "什么叫", "什么意思", "怎么算", "口径", "为什么", "原理", "含义", "介绍一下", "科普"]
_SAMPLE_LIST_WORDS = ["看案例", "案例库", "有哪些案例", "有哪些样本", "列一下案例", "样本列表", "看看案例",
                      "看样本", "有哪些视频", "排名", "案例最高", "dei 最高", "dei最高", "分最高"]
_CLASSIFY_WORDS = ["属于什么", "什么类型", "分类是什么", "哪一类", "哪类", "判定", "归为", "内容形态"]
_DECOMPOSE_WORDS = ["拆解", "拆一下", "上传视频", "视频拆解", "抽帧", "镜头", "关键帧", "mp4"]
_ANALYZE_WORDS = ["分析", "诊断", "评估", "打分", "评分", "导流效果", "效果如何", "能不能导流", "能导流吗",
                  "怎么样", "看一下这条", "看看这条", "跑一下"]
_HELP_WORDS = ["你能做什么", "能做什么", "帮助", "help", "你好", "你是谁", "怎么用", "使用说明", "功能"]
_OFFLINE_WORDS = ["离线", "没有key", "没有 key", "未配置", "不联网"]


# ---------------------------------------------------------------------------
# 意图识别
# ---------------------------------------------------------------------------
def _last_sample_id(history: Optional[List[Dict[str, Any]]]) -> Optional[str]:
    if not history:
        return None
    for msg in reversed(history):
        if not isinstance(msg, dict) or msg.get("role") not in (None, "user"):
            continue
        content = str(msg.get("content") or "")
        fid = _extract_sample_id(content)
        if fid:
            return fid
    return None


def _extract_sample_id(text: str) -> Optional[str]:
    for pat in _NUM_PATTERNS:
        m = pat.search(text or "")
        if m:
            n = int(m.group(1))
            if 1 <= n <= 54:
                return str(n)
    return None


def _extract_indicators(text: str) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for m in _INDICATOR_PATTERN.finditer(text or ""):
        out[f"I{m.group(1)}"] = float(m.group(2))
    return out


def _extract_metric_id(text: str) -> Optional[str]:
    """识别「I1 / D-A / i9 / d b」这类单指标 id（用于 explain_metric）。"""
    m = _METRIC_TOKEN_RE.search(text or "")
    if not m:
        return None
    token = m.group(1).upper().replace(" ", "").replace("_", "-")
    if token.startswith("I"):
        return "I" + token[1:]
    return token if token.startswith("D-") else None


def _extract_metric_value(text: str, metric_id: str) -> Optional[float]:
    """从「I1=67.6」「I2 是 13.9」「DEI 55.8」里取当前读数。"""
    if not metric_id:
        return None
    if metric_id.startswith("I"):
        vals = _extract_indicators(text)
        if metric_id in vals:
            return vals[metric_id]
    pattern = re.compile(re.escape(metric_id).replace("\\-", "[-_]?") +
                         r"\s*(?:是|为|:|：|=)?\s*([0-9]+(?:\.[0-9]+)?)", re.I)
    m = pattern.search(text or "")
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    return None


def detect_intent(message: str, history: Optional[List[Dict[str, Any]]] = None) -> str:
    """离线意图识别（关键词 + 简单规则）。返回 intent 名称。"""
    text = (message or "").strip()
    low = text.lower()
    if not text:
        return "empty"
    indicators = _extract_indicators(text)
    fid = _extract_sample_id(text)

    # 1) 指标评分（明确给了多个 I*=数值，优先级最高）
    if len(indicators) >= 2 and (
        len(indicators) >= 3 or any(w in text for w in ("算", "评分", "打分", "dei", "结果", "看看"))
    ):
        return "score_indicators"
    # 2) 单个指标/术语解释（“I1 是什么”“解释 D-A”“I2 代表什么”）
    metric_id = _extract_metric_id(text)
    if metric_id and any(w in low for w in _METRIC_EXPLAIN_WORDS):
        return "explain_metric"
    # 3) 优化建议（“怎么改/我该改哪里”，通常跟随某条视频）
    if any(w in text for w in _ADVICE_WORDS):
        return "advice"
    # 3) 案例库（“看案例/DEI 最高的 N 条”）
    if any(w in text for w in _SAMPLE_LIST_WORDS) or ("案例" in text and any(
            w in text for w in ("看", "列", "有哪些", "最高", "最低", "排行", "排名"))):
        return "list_samples"
    # 4) 视频拆解（无 mp4 路径时给指引）
    if any(w in text for w in _DECOMPOSE_WORDS) and not fid:
        return "decompose"
    # 5) 模型口径解释（“解释/是什么/怎么算”）
    if any(w in low for w in _EXPLAIN_WORDS) or "dei" in low:
        return "explain"
    # 6) 内容分类
    if any(w in text for w in _CLASSIFY_WORDS):
        return "classify"
    # 7) 分析具体视频（有样例 id、长文案或分析类措辞）
    if fid or any(w in text for w in _ANALYZE_WORDS):
        return "analyze"
    if len(text) >= 120 and not any(w in text for w in _HELP_WORDS):
        return "analyze_text"
    # 8) 离线说明/帮助
    if any(w in low for w in _OFFLINE_WORDS):
        return "offline_info"
    if any(w in low for w in _HELP_WORDS) or len(text) <= 4:
        return "help"
    return "help"


# ---------------------------------------------------------------------------
# 格式化
# ---------------------------------------------------------------------------
def _fmt_num(v: Any, nd: int = 2) -> str:
    if v is None:
        return "—"
    try:
        f = float(v)
        return f"{f:.{nd}f}".rstrip("0").rstrip(".") if nd else str(f)
    except (TypeError, ValueError):
        return str(v)


def _trace_entry(step: int, name: str, args: Dict[str, Any], result: Dict[str, Any],
                 duration_ms: Optional[int] = None) -> Dict[str, Any]:
    return {
        "round": step,
        "tool": name,
        "args": _shrink_args(args),
        "ok": bool(result.get("ok")),
        "summary": result.get("summary") or result.get("message") or "",
        "duration_ms": duration_ms if duration_ms is not None else result.get("duration_ms", 0),
        **({"code": result.get("code")} if result.get("code") else {}),
    }


def _shrink_args(args: Dict[str, Any], max_len: int = 160) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in (args or {}).items():
        if isinstance(v, str) and len(v) > max_len:
            out[k] = v[:max_len] + f"…（共 {len(v)} 字）"
        elif isinstance(v, dict) and len(str(v)) > max_len:
            out[k] = str(v)[:max_len] + "…"
        else:
            out[k] = v
    return out


def _call_tool(runner: Any, step: int, name: str, args: Dict[str, Any],
               trace: List[Dict[str, Any]]) -> Dict[str, Any]:
    t0 = time.time()
    if runner is not None:
        try:
            result = runner(name, args)
        except Exception as exc:  # pragma: no cover - 防御
            result = {"ok": False, "code": "TOOL_FAILED", "message": str(exc), "next_steps": ["稍后重试"]}
    else:
        result = TR.execute_tool(name, args)
    if not isinstance(result, dict):
        result = {"ok": True, "data": result, "summary": str(result)}
    trace.append(_trace_entry(step, name, args, result, int((time.time() - t0) * 1000)))
    return result


def _error_block(result: Dict[str, Any]) -> str:
    lines = [f"- 错误码：`{result.get('code') or 'UNKNOWN'}`", f"- 说明：{result.get('message') or result.get('summary') or '工具执行失败'}"]
    for step in (result.get("next_steps") or [])[:4]:
        lines.append(f"- 下一步：{step}")
    return "\n".join(lines)


def _fmt_v1(v1: Optional[Dict[str, Any]]) -> str:
    if not v1:
        return "（v1 评分不可用）"
    return (f"**v1 内容导流力（provisional）**：{_fmt_num(v1.get('score'))} 分 → "
            f"{v1.get('grade') or '—'}（{v1.get('grade_label') or ''}）")


def _fmt_v2(v2: Optional[Dict[str, Any]]) -> str:
    if not v2:
        return "（v2 DEI 不可用）"
    if v2.get("dei") is None:
        return (f"**v2 DEI**：暂不可用（{v2.get('fallback_reason') or '实测指标不足，已回退 v1'}）；"
                "补充 I1-I9 实测指标后可算 DEI。")
    sens = v2.get("sensitivity") or {}
    line = (f"**v2 DEI**：{_fmt_num(v2.get('dei'))} → **{v2.get('tier') or '—'}**"
            f"（{v2.get('tier_label') or ''}）｜coverage {_fmt_num(v2.get('coverage'))}")
    if sens.get("min") is not None and sens.get("max") is not None:
        line += f"｜敏感性 {_fmt_num(sens.get('min'))}~{_fmt_num(sens.get('max'))}"
    return line


def _fmt_dims(v2: Optional[Dict[str, Any]]) -> str:
    dims = (v2 or {}).get("dimensions") or []
    if not dims:
        return ""
    parts = []
    for d in dims:
        src = {"measured": "实测", "blend": "实测+代理", "proxy": "代理"}.get(d.get("source"), d.get("source") or "")
        parts.append(f"{d.get('id')} {d.get('name')} {_fmt_num(d.get('score'))}（{src}）")
    return "**四维得分**：" + "｜".join(parts)


def _fmt_advice(advice: Optional[Dict[str, Any]], limit: int = 4) -> str:
    if not advice or not advice.get("items"):
        return ""
    lines = ["**优化建议（按优先级）**："]
    for it in advice["items"][:limit]:
        tag = it.get("priority") or "P?"
        issue = it.get("issue") or ""
        sug = it.get("suggestion") or ""
        rewrite = it.get("rewrite_example") or ""
        line = f"{it.get('id') or ''} [{tag}] {issue} → {sug}"
        if rewrite:
            line += f"\n    改写示例：{rewrite}"
        lines.append(line)
    lines.append("> 建议由规则库生成，改写示例中的产品/价格/赠品/时间需确认；不承诺因果增益。")
    return "\n".join(lines)


def _fmt_analysis(data: Dict[str, Any]) -> str:
    parts: List[str] = []
    vid = data.get("video_id") or "视频"
    if data.get("mode") == "sample_metadata":
        s = data.get("sample") or {}
        return (f"**样例 {vid}**（案例库）\n"
                f"- DEI：{_fmt_num(s.get('dei'))}（{s.get('tier') or '—'}）｜v1：{_fmt_num(s.get('v1_score'))}\n"
                f"- 类别：{s.get('archetype') or '—'} × {s.get('intent') or '—'}｜真实 Y：{_fmt_num(s.get('y_share'))}\n"
                "- 该样例没有内置的完整分析产物；可端到端分析的样例为 43/47/53/31/15。")
    if data.get("true_y_share") is not None:
        parts.append(f"**真实 Y（短视频引流占比）**：{_fmt_num(float(data['true_y_share']) * 100)}%"
                     f"（仅作对照，模型不承诺点预测）")
    parts.append(_fmt_v1(data.get("v1")))
    v2 = data.get("v2") or {}
    parts.append(_fmt_v2(v2))
    if v2.get("class"):
        c = v2["class"]
        parts.append(f"**类别判定**：{c.get('id')} {c.get('label') or ''} × {c.get('intent')} "
                     f"（置信度 {_fmt_num(c.get('confidence'))}，{c.get('status') or ''}）")
    dims = _fmt_dims(v2)
    if dims:
        parts.append(dims)
    advice = data.get("advice")
    if advice:
        parts.append(_fmt_advice(advice))
    flags = v2.get("flags") or []
    if flags:
        parts.append(f"**标记**：{', '.join(flags[:6])}")
    if data.get("disclaimer"):
        parts.append(f"> {data['disclaimer']}")
    return "\n\n".join(p for p in parts if p)


def _fmt_classify(data: Dict[str, Any]) -> str:
    cls = data.get("class") or {}
    intent = data.get("intent") or {}
    lines = [
        f"**内容形态**：{cls.get('id') or '—'} {cls.get('label') or ''}（置信度 {_fmt_num(cls.get('confidence'))}，{cls.get('status') or ''}）",
        f"**导流意图**：{intent.get('id') or '—'} {intent.get('label') or ''}（置信度 {_fmt_num(intent.get('confidence'))}）",
    ]
    if cls.get("secondary"):
        lines.append(f"**次形态**：{cls.get('secondary')}（双标签权重 {cls.get('label_weights') or '—'}）")
    if cls.get("evidence"):
        lines.append("**触发证据**：" + "；".join(str(e) for e in cls["evidence"][:3]))
    lines.append("> 低置信度时分类仅供参考，需人工复核。")
    return "\n".join(lines)


def _fmt_samples(data: Dict[str, Any]) -> str:
    samples = data.get("samples") or []
    lines = [f"**案例库**：共 {data.get('total')} 条，筛选后 {data.get('filtered')} 条，展示 {len(samples)} 条。", ""]
    for s in samples:
        batch = str(s.get("batch") or "—")
        batch_txt = batch if batch in ("—", "") or batch.endswith("批") else f"{batch} 批"
        invalid = s.get("dei_valid") in (False, 0, "false", "False", "0")
        lines.append(
            f"- **{s.get('fid')}**｜{batch_txt}｜{s.get('archetype') or '—'}×{s.get('intent') or '—'}"
            f"｜DEI {_fmt_num(s.get('dei'))}（{s.get('tier') or '—'}）｜真实 Y {_fmt_num(s.get('y_share'))}"
            + ("｜DEI 覆盖不足（仅诊断）" if invalid else "")
        )
    if data.get("data_source") == "skill_examples":
        lines.append("\n> 产品数据包尚未就绪，当前展示内置 skill 的 5 个完整样例。")
    lines.append("\n可继续问「分析 43」「DEI 最高的案例怎么优化」。")
    return "\n".join(lines)


def _fmt_score(data: Dict[str, Any]) -> str:
    parts = [
        f"**DEI**：{_fmt_num(data.get('dei'))} → **{data.get('tier') or '—'}**（{data.get('tier_label') or ''}）",
        f"**覆盖度**：{_fmt_num(data.get('coverage'))}｜**全局先验 DEI**：{_fmt_num(data.get('global_prior_dei'))}",
    ]
    dims = data.get("dimensions") or []
    if dims:
        parts.append("**四维**：" + "｜".join(
            f"{d.get('id')} {_fmt_num(d.get('score'))}（{d.get('source')}）" for d in dims))
    inds = data.get("indicators") or []
    if inds:
        parts.append("**指标**：" + "｜".join(
            f"{i.get('id')} {_fmt_num(i.get('score'))}" + ("" if i.get("available") else "（缺）") for i in inds))
    sens = data.get("sensitivity") or {}
    if sens.get("min") is not None:
        parts.append(f"**敏感性（权重 ±20%）**：{_fmt_num(sens.get('min'))}~{_fmt_num(sens.get('max'))}")
    if data.get("class_basis"):
        parts.append(f"**类别基底**：{data['class_basis']}")
    if data.get("note"):
        parts.append(f"> {data['note']}")
    if data.get("fallback_to_v1"):
        parts.append(f"> DEI 覆盖不足自动回退 v1：{data.get('fallback_reason') or ''}")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 默认回答
# ---------------------------------------------------------------------------
_HELP_TEXT = """我可以直接调用产品内置的 7 个能力（离线也能用）：
1. **分析视频/文案**：给 v1 评分 + v2 DEI + 类别 + 优化建议（例：「分析 43」「分析这段文案：0-3s …」）
2. **拆解 mp4**：抽帧/镜头/四阶段（在「视频分析」页上传后让我继续分析更稳）
3. **内容分类**：K1-K6 内容形态 × A/B/C 导流意图
4. **指标评分**：给 I1-I9 实测百分位算 DEI（例：「I1=67.6 I2=13.9 I4=35.3 I6=12.0，帮我算 DEI」）
5. **案例库**：按批次/类别/分档筛选（例：「看案例：DEI 最高的 5 条」）
6. **模型口径**：解释 DEI/维度/指标/权重/阈值/验证边界（例：「解释 DEI」）
7. **单个术语/指标**：用大白话解释某个数字（例：「I2 是什么意思」「解释 D-A」「I1=67.6 这个值算好吗」）

说明：当前未配置 DeepSeek API Key，走**离线规则模式**；在设置里填入 Key 后可切换为 DeepSeek 对话模式（同样的工具能力）。"""

_FALLBACK_NEXT = [
    "分析样例 43",
    "解释 DEI 口径",
    "我该改哪里（样例 43）",
    "看案例：DEI 最高的 5 条",
]


def suggestions_for(intent: str, extra: Optional[List[str]] = None) -> List[str]:
    base: Dict[str, List[str]] = {
        "analyze": ["解释 DEI 口径", "我该改哪里", "看案例：DEI 最高的 5 条"],
        "analyze_text": ["分析样例 43 对比一下", "解释 DEI 口径", "看案例：DEI 最高的 5 条"],
        "advice": ["分析样例 47", "解释 DEI 分档阈值", "看案例"],
        "explain": ["分析样例 43", "我该改哪里", "看案例：DEI 最高的 5 条"],
        "explain_metric": ["解释 DEI 口径", "分析样例 43 看实际分数", "我该改哪里"],
        "classify": ["分析样例 43", "解释 K1-K6 分类", "我该改哪里"],
        "list_samples": ["分析 43", "看 DEI 最高的案例", "解释 DEI 口径"],
        "score_indicators": ["解释 DEI 四维权重", "我该改哪里", "分析样例 43"],
        "decompose": ["分析样例 43", "解释 DEI 口径", "在「视频分析」页上传 mp4"],
        "offline_info": ["分析 43", "解释 DEI 口径", "看案例"],
        "help": list(_FALLBACK_NEXT),
        "empty": list(_FALLBACK_NEXT),
    }
    out = list(base.get(intent, _FALLBACK_NEXT))
    if extra:
        for e in extra:
            if e and e not in out:
                out.insert(0, e)
    return out[:4]


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def reply(message: str, history: Optional[List[Dict[str, Any]]] = None,
          context: Optional[Dict[str, Any]] = None,
          runner: Optional[Any] = None) -> Dict[str, Any]:
    """离线规则助手：意图识别 → 工具调用 → 中文答复（带离线标记与下一步建议）。

    runner：可选 ``tool_registry.ToolRunner`` 或等价 ``callable(name, args) -> dict``；
            省略时使用 tool_registry 默认 runner。
    context：可选上下文，支持 ``workdir``（上传临时目录）、``last_sample_id``、``video_path``。
    """
    message = str(message or "").strip()
    context = context or {}
    trace: List[Dict[str, Any]] = []
    intent = detect_intent(message, history)

    if runner is None and context.get("runner") is not None:
        runner = context["runner"]
    if runner is None and context.get("workdir"):
        runner = TR.ToolRunner(workdir=context["workdir"])

    body: str = ""
    extra_suggestions: List[str] = []
    fid = _extract_sample_id(message) or context.get("last_sample_id") or _last_sample_id(history)

    try:
        if intent == "empty":
            body = "请告诉我你想分析什么：可以给样例编号（如「分析 43」）、粘贴口播文案，或问模型口径（如「解释 DEI」）。"
        elif intent == "help":
            body = _HELP_TEXT
        elif intent == "offline_info":
            body = (_HELP_TEXT + "\n\n**离线模式说明**：未配置 DeepSeek API Key 时，产品自动使用本地规则助手；"
                    "所有评分/DEI/分类/建议都由内置 daoliu-quant skill 在本地计算，不发任何数据到外网。"
                    "在右上角设置中填入 Key 即可切换 DeepSeek 对话模式。")
        elif intent == "analyze":
            if not fid:
                body = "请给一个样例编号（1-54，内置完整样例：43/47/53/31/15），或直接粘贴文案。"
            else:
                result = _call_tool(runner, 1, "analyze_copy", {"sample_id": fid}, trace)
                if result.get("ok"):
                    body = _fmt_analysis(result.get("data") or {})
                    extra_suggestions = [f"我该改哪里（样例 {fid}）", f"解释样例 {fid} 的 DEI 构成"]
                else:
                    body = "没能分析这个样例：\n" + _error_block(result)
        elif intent == "analyze_text":
            transcript = message
            result = _call_tool(runner, 1, "analyze_copy", {"transcript": transcript}, trace)
            if result.get("ok"):
                data = result.get("data") or {}
                body = ("已将你发来的整段文本作为口播文案分析（如需精确到时间轴，请用 `0-3s: …` 格式）。\n\n"
                        + _fmt_analysis(data))
                extra_suggestions = ["解释 DEI 口径", "我该改哪里", "看案例对比"]
            else:
                body = "没能完成分析：\n" + _error_block(result)
        elif intent == "advice":
            target = fid
            if not target:
                result = _call_tool(runner, 1, "list_samples", {"limit": 3, "sort_by": "dei"}, trace)
                body = ("要给出针对性改写建议，需要先确定要改哪条视频。你可以：\n"
                        "1) 说「分析 43」让我先分析某个样例，再说「我该改哪里」；\n"
                        "2) 直接在「视频分析」页提交你的文案+画面特征后问我。\n\n"
                        "先给你**通用优化优先级**（底妆导流短视频）：\n"
                        "- **P0 证明优先于机制**：前 5-8 秒给上脸/对比/成分等可视证明，再报福利机制；\n"
                        "- **P0 明确进房指令**：说清「什么时间、进直播间有什么、怎么承接」（预约/专属/库存）；\n"
                        "- **P1 人群适配**：补肤质/色号/场景适配，让看到的人正好是想买的人；\n"
                        "- **P1 首帧冲击**：0-3 秒给结果/反差/大字信息，提升流量能力（注意曝光不是导流 Y）。")
                if result.get("ok") and result.get("data", {}).get("samples"):
                    names = "、".join(str(s.get("fid")) for s in result["data"]["samples"])
                    extra_suggestions = [f"分析 {names.split('、')[0]}", "解释 DEI 口径"]
            else:
                result = _call_tool(runner, 1, "analyze_copy", {"sample_id": target}, trace)
                if result.get("ok"):
                    data = result.get("data") or {}
                    advice = data.get("advice") or {}
                    body = (f"针对样例 {target} 的改写建议（基于类内规则 + 维度缺口）：\n\n"
                            + _fmt_advice(advice, limit=5)
                            + f"\n\n{_fmt_v2(data.get('v2'))}")
                    extra_suggestions = [f"解释样例 {target} 的 DEI 构成", "再看一个案例"]
                else:
                    body = "没能取到该样例的建议：\n" + _error_block(result)
        elif intent == "explain_metric":
            metric_id = _extract_metric_id(message) or ""
            value = _extract_metric_value(message, metric_id)
            args: Dict[str, Any] = {"metric_id": metric_id}
            if value is not None:
                args["value"] = value
            result = _call_tool(runner, 1, "explain_metric", args, trace)
            if result.get("ok"):
                d = result.get("data") or {}
                body = (f"**{d.get('name')}**\n\n"
                        f"- 一句话：{d.get('short')}\n"
                        f"- 怎么判断好坏：{d.get('judgement')}\n"
                        f"- 这次的读数：{d.get('current_reading')}\n"
                        f"- 进阶口径（可折叠）：{d.get('professional')}\n"
                        f"- 相关术语：{', '.join(d.get('related') or []) or '—'}")
                extra_suggestions = ["解释 DEI 口径", "分析样例 43 看实际分数", "看案例"]
            else:
                body = "这个指标暂未收录：\n" + _error_block(result)
        elif intent == "explain":
            low = message.lower()
            topic = "dei"
            for t, words in _EXPLAIN_TOPIC_WORDS:
                if any(w in low for w in words):
                    topic = t
                    break
            detail = "full" if any(w in message for w in ("详细", "完整", "全部", "展开")) else "brief"
            result = _call_tool(runner, 1, "explain_model", {"topic": topic, "detail": detail}, trace)
            if result.get("ok"):
                data = result.get("data") or {}
                body = data.get("markdown") or "（模型口径暂不可用）"
                extra_suggestions = ["分析样例 43 看实际分数", "解释权重", "解释验证数字"]
            else:
                body = "模型口径信息暂不可用：\n" + _error_block(result)
        elif intent == "classify":
            if fid:
                result = _call_tool(runner, 1, "classify_video", {"sample_id": fid}, trace)
            else:
                result = _call_tool(runner, 1, "classify_video", {"sample_id": "43"}, trace)
                body_prefix = "（未指定样例，先以样例 43 为例；也可粘贴文案让我分类）\n\n"
                body = body_prefix
            if result.get("ok"):
                body = (body or "") + _fmt_classify(result.get("data") or {})
                extra_suggestions = ["分析 43 看完整评分", "解释 K1-K6 分类", "我该改哪里"]
            else:
                body = "分类失败：\n" + _error_block(result)
        elif intent == "list_samples":
            args: Dict[str, Any] = {"limit": 8, "sort_by": "dei"}
            m = re.search(r"(?:top|前|最高|最大|最低|最少)\s*(?:的)?\s*(\d{1,2})", message, re.I)
            if m:
                args["limit"] = min(54, int(m.group(1)))
            if "最低" in message:
                args["order"] = "asc"
            for code, word in (("E", "E批"), ("A", "A批"), ("C", "C批"), ("D", "D批"), ("B", "B批")):
                if word in message:
                    args["batch"] = code
                    break
            for tier in ("S", "A", "B", "C", "D"):
                if f"{tier}档" in message or f"{tier} 档" in message:
                    args["tier"] = tier
                    break
            result = _call_tool(runner, 1, "list_samples", args, trace)
            if result.get("ok"):
                body = _fmt_samples(result.get("data") or {})
                extra_suggestions = ["分析 43", "看 DEI 最低的 3 条", "解释 DEI 口径"]
            else:
                body = "案例库暂不可用：\n" + _error_block(result)
        elif intent == "score_indicators":
            indicators = _extract_indicators(message)
            if not indicators:
                body = "请按 `I1=67.6 I2=13.9 …`（0-100 百分位）提供至少 2 个指标，我来算 DEI。"
            else:
                args = {"indicators": indicators}
                if fid and fid in TR.available_sample_ids():
                    args["sample_id"] = fid
                m = re.search(r"\b(K[1-6])\b", message, re.I)
                if m:
                    args["class_id"] = m.group(1).upper()
                m = re.search(r"\b([ABC][12]?)\s*(?:意图|导流)?\b", message)
                if m and m.group(1) in TR._INTENTS:
                    args["intent_id"] = m.group(1).upper()
                result = _call_tool(runner, 1, "score_with_indicators", args, trace)
                if result.get("ok"):
                    body = _fmt_score(result.get("data") or {})
                    extra_suggestions = ["解释 DEI 四维权重", "分析样例 43 对比", "我该改哪里"]
                else:
                    body = "指标评分失败：\n" + _error_block(result)
        elif intent == "decompose":
            upload_hint = context.get("video_path")
            if upload_hint:
                result = _call_tool(runner, 1, "decompose_video", {"video_path": upload_hint}, trace)
                if result.get("ok"):
                    d = result.get("data") or {}
                    body = (f"**视频拆解完成**：{_fmt_num(d.get('duration_s'))}s｜"
                            f"{d.get('shot_count')} 镜头｜{d.get('segment_count')} 分段｜"
                            f"{d.get('frame_count') or '—'} 帧\n\n"
                            "拆解结果已用于画面特征抽取；如需完整关键帧/阶段时间轴，请在「视频分析」页查看并导出报告。")
                else:
                    body = "视频拆解失败：\n" + _error_block(result)
            else:
                body = ("我可以在本机拆解 mp4（抽帧/场景检测/镜头/四阶段对齐），但需要文件路径。\n"
                        "**推荐流程**：在「视频分析」页上传 mp4 → 自动拆解并填表 → 再让我分析；\n"
                        "或告诉我本机绝对路径（如 `I:\\bid\\dataanalysis\\data\\43\\视频.mp4`）。")
                extra_suggestions = ["分析样例 43", "解释 DEI 口径"]
        else:  # pragma: no cover - 兜底
            body = _HELP_TEXT
    except Exception as exc:  # pragma: no cover - 防御性兜底
        body = f"本地规则助手处理失败：{exc}\n请换个问法，或到「视频分析」页直接操作。"

    if not body:
        body = _HELP_TEXT
    suggestions = suggestions_for(intent, extra_suggestions)
    reply_text = (
        f"{OFFLINE_MARKER}\n\n"
        f"{body}\n\n"
        f"**下一步建议**：" + "；".join(f"「{s}」" for s in suggestions)
    )
    return {
        "ok": True,
        "mode": "offline",
        "reply": reply_text,
        "tool_trace": trace,
        "model": MODEL_ID,
        "usage": {},
        "suggestions": suggestions,
        "intent": intent,
    }
