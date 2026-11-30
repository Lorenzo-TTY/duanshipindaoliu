#!/usr/bin/env python
"""extract_text_features.py — 规则法从带时间轴口播文案抽取文本特征（零依赖）。

支持三种常见时间轴格式（自动识别）：
  1) E 批块格式：``[00:00.090 --> 00:06.290]`` 后跟文本行
  2) A/D 批行格式：``00:01`` 行后跟文本行
  3) 无时间戳纯文本：按标点切句、按字数均分到总时长（标记 estimated）

输出 feature_vector（文本侧部分）：features + stage_timeline + derived + quality/raw。
语义特征（画面侧）由 extract_visual_features.py 或 agent 编码补充；两者由 pipeline.py 合并。

用法示例：
  python scripts/extract_text_features.py --input assets/examples/example_input_43.json --out /tmp/text.json
  python scripts/extract_text_features.py --input data/43/时间轴文案.txt --duration 33.7 --video-id 43
  python scripts/extract_text_features.py --input x.json --compare work/coding/text/text_features.csv --fid 43

退出码：0 成功；2 无法解析/输入不足；1 内部错误。
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit, make_feature  # noqa: E402

NEGATION_CHARS = set("不没无防免别非")
TS_BRACKET = re.compile(
    r"^\s*\[(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\s*-->\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]\s*$")
TS_LINE_HMS = re.compile(r"^\s*(\d{1,2}):(\d{2}):(\d{2})(?:[.:](\d{1,3}))?\s*$")
TS_LINE_MS = re.compile(r"^\s*(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\s*$")
SENT_SPLIT = re.compile(r"(?<=[。！？!?；;\n])")

TEXT_FEATURE_IDS = [
    "has_transcript", "duration_s", "word_count", "speech_rate", "transcript_quality",
    "hook_type", "hook_strength", "audience_callout", "pain_point",
    "product_intro_type", "has_demo_proof", "has_ingredient_tech", "has_specific_number",
    "has_comparison", "self_use_evidence", "shade_or_fit", "proof_strength",
    "has_gift_bundle", "has_price_anchor", "has_capacity_value", "has_urgency",
    "has_trial_guarantee", "has_experience_recommend", "mechanism_strength",
    "cta_live_instruction", "cta_time_info", "cta_urgency", "cta_exclusive", "cta_strength",
    "first_product_time_s", "first_price_time_s", "first_cta_time_s",
    "stage_completeness", "hook_share", "intro_share", "cta_share",
    "benefit_led_weak_product", "info_focus", "colloquial_style", "repetition_emphasis",
]


# ---------------------------------------------------------------------------
# 文本工具
# ---------------------------------------------------------------------------
def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower().replace(" ", "")


def clean_ocr_line(text: str) -> str:
    """去掉 ASR/字幕文件自带的声明行与 BOM。"""
    text = text.replace("\ufeff", "").strip()
    drop_patterns = ["仅供学习交流", "严禁用于商业用途", "字幕由", "未经允许", "本视频", "免责声明"]
    if any(p in text for p in drop_patterns):
        return ""
    return text


def count_chars(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", text))


def hits(text_norm: str, keywords: List[str], skip_negation: bool = False) -> List[Tuple[str, int]]:
    """子串命中（归一化文本），返回 [(keyword, index)]；skip_negation 时跳过“不/没/防”等前缀。"""
    found: List[Tuple[str, int]] = []
    for kw in keywords or []:
        kw_n = normalize(str(kw))
        if not kw_n:
            continue
        start = 0
        while True:
            idx = text_norm.find(kw_n, start)
            if idx < 0:
                break
            if skip_negation and idx > 0 and any(ch in NEGATION_CHARS for ch in text_norm[max(0, idx - 2):idx]):
                start = idx + 1
                continue
            found.append((kw, idx))
            start = idx + 1
    return found


def hit_any(text_norm: str, keywords: List[str], skip_negation: bool = False) -> bool:
    return bool(hits(text_norm, keywords, skip_negation))


def first_index(text_norm: str, keywords: List[str], skip_negation: bool = False) -> Optional[int]:
    found = hits(text_norm, keywords, skip_negation)
    return min((i for _, i in found), default=None)


def evidence_quote(seg_text: str, keyword: str, width: int = 46) -> str:
    norm_seg = normalize(seg_text)
    idx = norm_seg.find(normalize(keyword))
    if idx < 0:
        return seg_text[:width]
    start = max(0, idx - 8)
    return seg_text[start:start + width]


# ---------------------------------------------------------------------------
# 时间轴解析
# ---------------------------------------------------------------------------
def _frac_to_sec(frac: Optional[str]) -> float:
    if not frac:
        return 0.0
    return int(frac) / (10 ** len(frac))


def _parse_ts(h: Optional[str], m: str, s: str, frac: Optional[str] = None) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + _frac_to_sec(frac)


def parse_timeline(text: str, duration: float) -> List[Dict[str, Any]]:
    """自动识别格式并返回 segments（start/end/text/estimated）。"""
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines = [clean_ocr_line(ln) for ln in raw_lines]

    # 格式 1：块格式 [mm:ss.mmm --> mm:ss.mmm]
    bracket_idx = [i for i, ln in enumerate(lines) if TS_BRACKET.match(ln)]
    if bracket_idx:
        segments = []
        for k, i in enumerate(bracket_idx):
            m = TS_BRACKET.match(lines[i])
            start = _parse_ts(m.group(1), m.group(2), m.group(3), m.group(4))
            end = _parse_ts(m.group(5), m.group(6), m.group(7), m.group(8))
            body = []
            for j in range(i + 1, bracket_idx[k + 1] if k + 1 < len(bracket_idx) else len(lines)):
                if lines[j].strip():
                    body.append(lines[j].strip())
            if body:
                segments.append({"start": start, "end": end, "text": "".join(body), "estimated": False})
        if segments:
            return _fix_segments(segments, duration)

    # 格式 2：行时间戳（hh:mm:ss 或 mm:ss）
    line_idx = [i for i, ln in enumerate(lines) if TS_LINE_HMS.match(ln) or TS_LINE_MS.match(ln)]
    if line_idx:
        segments = []
        for k, i in enumerate(line_idx):
            m_hms = TS_LINE_HMS.match(lines[i])
            if m_hms:
                start = _parse_ts(m_hms.group(1), m_hms.group(2), m_hms.group(3), m_hms.group(4))
            else:
                m_ms = TS_LINE_MS.match(lines[i])
                start = _parse_ts(None, m_ms.group(1), m_ms.group(2), m_ms.group(3))
            body = []
            for j in range(i + 1, line_idx[k + 1] if k + 1 < len(line_idx) else len(lines)):
                if lines[j].strip():
                    body.append(lines[j].strip())
            if body:
                segments.append({"start": start, "end": None, "text": "".join(body), "estimated": False})
        for k, seg in enumerate(segments):
            if k + 1 < len(segments):
                seg["end"] = segments[k + 1]["start"]
            else:
                seg["end"] = duration if duration and duration > seg["start"] else seg["start"] + 5.0
        if segments:
            return _fix_segments(segments, duration)

    # 格式 3：无时间戳
    plain = "".join(ln for ln in lines if ln.strip())
    if not plain.strip():
        raise SkillError("EMPTY_TRANSCRIPT", "文案为空：没有可用口播文本",
                         next_steps=["检查文件编码（UTF-8）或转写结果", "提供 transcript.segments 结构化输入"])
    if not duration or duration <= 0:
        raise SkillError("MISSING_DURATION", "无时间戳文案必须提供总时长 --duration 才能估算时间轴",
                         next_steps=["加 --duration 33.7（秒）", "或改用带时间戳的文案"])
    chunks = [c.strip() for c in SENT_SPLIT.split(plain) if c.strip()]
    if not chunks:
        chunks = [plain.strip()]
    total_chars = sum(max(1, count_chars(c)) for c in chunks) or 1
    segments = []
    t = 0.0
    for k, chunk in enumerate(chunks):
        ratio = max(1, count_chars(chunk)) / total_chars
        seg_dur = duration * ratio if k + 1 < len(chunks) else duration - t
        seg_dur = max(0.5, seg_dur)
        segments.append({"start": t, "end": min(duration, t + seg_dur), "text": chunk, "estimated": True})
        t += seg_dur
    return _fix_segments(segments, duration)


def _fix_segments(segments: List[Dict[str, Any]], duration: float) -> List[Dict[str, Any]]:
    out = []
    for seg in segments:
        start = float(seg["start"])
        end = float(seg["end"]) if seg["end"] is not None else (duration or start + 5.0)
        if end <= start:
            end = start + max(0.5, (duration - start) if duration else 1.0)
        text = str(seg["text"]).strip()
        if not text:
            continue
        out.append({"start": round(start, 3), "end": round(end, 3), "text": text,
                    "estimated": bool(seg.get("estimated", False))})
    out.sort(key=lambda s: s["start"])
    if duration and out:
        out[-1]["end"] = max(out[-1]["end"], min(duration, out[-1]["end"]))
    return out


def infer_duration_from_segments(segments: List[Dict[str, Any]]) -> Optional[float]:
    return max((s["end"] for s in segments), default=None)


# ---------------------------------------------------------------------------
# 阶段切分
# ---------------------------------------------------------------------------
def _price_hit(text_norm: str, kw: Dict[str, Any]) -> bool:
    price_conf = kw.get("price", {}) or {}
    if re.search(price_conf.get("regex", r"$^"), text_norm):
        return True
    if hit_any(text_norm, price_conf.get("keywords", [])):
        # 需要同时出现数字，避免“价格”空口说
        return bool(re.search(r"\d", text_norm))
    return bool(re.search(r"\d{2,4}\s*(?:元|块|米)", text_norm))


def split_stages(segments: List[Dict[str, Any]], duration: float, kw: Dict[str, Any]) -> List[Dict[str, Any]]:
    """规则法四阶段切分（S1 钩子 / S2 产品 / S3 机制 / S4 引导）。"""
    stage_kw = kw.get("stage", {}) or {}
    product_names = stage_kw.get("product_names", [])
    mech_cues = stage_kw.get("mechanism_cues", [])
    cta_cues = stage_kw.get("cta_cues", [])
    first_end = segments[0]["end"] if segments else duration
    s1_end = min(8.0, max(3.0, first_end)) if duration >= 3 else duration

    labels: List[Optional[str]] = []
    for seg in segments:
        text_n = normalize(seg["text"])
        if seg["start"] < s1_end - 1e-9:
            labels.append("S1")
            continue
        mech = hit_any(text_n, mech_cues) or _price_hit(text_n, kw)
        cta_live = hit_any(text_n, kw.get("cta_live_instruction", []))
        cta_action = hit_any(text_n, kw.get("cta_action", []))
        cta_cue = hit_any(text_n, cta_cues)
        product = hit_any(text_n, product_names)
        if (cta_live or cta_cue or cta_action) and seg["start"] >= 0.70 * duration and not mech:
            labels.append("S4")
        elif cta_live and not mech and not product:
            labels.append("S4")
        elif mech:
            labels.append("S3")
        elif product:
            labels.append("S2")
        else:
            labels.append(None)

    # 继承填充：None → 上一标签；开头 None → 下一个标签；仍无 → S2
    filled: List[str] = []
    prev = None
    for lab in labels:
        if lab:
            filled.append(lab)
            prev = lab
        else:
            filled.append(prev or "")
    nxt = "S2"
    for i in range(len(filled) - 1, -1, -1):
        if filled[i]:
            nxt = filled[i]
        else:
            filled[i] = nxt
    for i, lab in enumerate(filled):
        if not lab:
            filled[i] = "S2"

    timeline: List[Dict[str, Any]] = []
    for seg, lab in zip(segments, filled):
        if timeline and timeline[-1]["stage"] == lab and abs(timeline[-1]["end"] - seg["start"]) < 0.05:
            timeline[-1]["end"] = seg["end"]
            timeline[-1]["text"] = (timeline[-1]["text"] + " " + seg["text"])[:200]
        else:
            timeline.append({"stage": lab, "start": seg["start"], "end": seg["end"], "text": seg["text"][:200]})
    # 子类型
    return timeline


def _stage_text(segments: List[Dict[str, Any]], timeline: List[Dict[str, Any]], stage: str) -> str:
    windows = [(t["start"], t["end"]) for t in timeline if t["stage"] == stage]
    parts = []
    for seg in segments:
        mid = (seg["start"] + seg["end"]) / 2
        for start, end in windows:
            if start - 1e-6 <= mid <= end + 1e-6:
                parts.append(seg["text"])
                break
    return " ".join(parts)


def _first_time_of(segments: List[Dict[str, Any]], keywords: List[str],
                   regex: Optional[str] = None, skip_negation: bool = False) -> Optional[float]:
    for seg in segments:
        text_n = normalize(seg["text"])
        if hit_any(text_n, keywords, skip_negation) or (regex and re.search(regex, text_n)):
            return round(float(seg["start"]), 2)
    return None


def _first_time_of_price(segments: List[Dict[str, Any]], kw: Dict[str, Any]) -> Optional[float]:
    """首个“价格类”信息时间：需同时命中原价/到手/数字+元 等，避免把“到手一瓶”当中奖。"""
    price_conf = kw.get("price", {}) or {}
    regex = price_conf.get("regex", r"$^")
    for seg in segments:
        text_n = normalize(seg["text"])
        if re.search(regex, text_n):
            return round(float(seg["start"]), 2)
        if hit_any(text_n, price_conf.get("keywords", [])) and re.search(r"\d", text_n):
            return round(float(seg["start"]), 2)
    return None


# ---------------------------------------------------------------------------
# 特征抽取
# ---------------------------------------------------------------------------
def _hook_type(hook_text: str, kw: Dict[str, Any]) -> Tuple[str, str, int]:
    rules = sorted(kw.get("hook_type_rules", []), key=lambda r: -int(r.get("priority", 0)))
    hook_n = normalize(hook_text)
    for rule in rules:
        matched = hits(hook_n, rule.get("keywords", []))
        if len(matched) >= int(rule.get("min_hits", 1)):
            return rule["type"], matched[0][0], len(matched)
    return kw.get("hook_type_default", "其他弱关联"), "", 0


def _product_intro_type(s2_text: str, kw: Dict[str, Any]) -> str:
    rules = sorted(kw.get("product_intro_rules", []), key=lambda r: -int(r.get("priority", 0)))
    s2_n = normalize(s2_text)
    for rule in rules:
        if hit_any(s2_n, rule.get("keywords", [])):
            return rule["type"]
    return kw.get("product_intro_default", "无产品介绍")


def _info_focus(s2_text: str, kw: Dict[str, Any]) -> Tuple[int, int]:
    conf = kw.get("info_focus", {}) or {}
    s2_n = normalize(s2_text)
    found = {kw_ for kw_, _ in hits(s2_n, conf.get("sell_point_keywords", []))}
    n = len(found)
    pile = int(conf.get("threshold_pile", 8))
    focus = int(conf.get("threshold_focus", 2))
    if n >= pile:
        return 0, n
    if n <= focus:
        return 2, n
    return 1, n


def apply_coded_features(features: Dict[str, Any], coded: Dict[str, Any],
                         registry: Dict[str, Any]) -> List[str]:
    """用 agent 人工编码（transcript.coded_features）覆盖规则法初值（source=agent, confidence=1）。"""
    applied: List[str] = []
    by_id = registry.get("_by_id") or {}
    for fid, value in (coded or {}).items():
        if fid not in by_id or value is None or value == "":
            continue
        spec = by_id[fid]
        if spec.get("type") in ("ordinal", "count") and isinstance(value, float) and value == int(value):
            value = int(value)
        features[fid] = make_feature(value, status="observed", confidence=1.0, source="agent",
                                     evidence="人工 rubric 编码（coded_features 覆盖规则初值）")
        applied.append(fid)
    return applied


def extract(segments: List[Dict[str, Any]], duration: float, payload: Dict[str, Any],
            kw: Dict[str, Any], registry: Dict[str, Any]) -> Dict[str, Any]:
    features: Dict[str, Any] = {}
    warnings: List[str] = []
    raw: Dict[str, Any] = {"segments": segments[:200]}
    all_text = " ".join(s["text"] for s in segments)
    all_n = normalize(all_text)
    estimated = any(s.get("estimated") for s in segments)

    timeline = split_stages(segments, duration, kw)
    raw["timeline"] = timeline
    s1_text = _stage_text(segments, timeline, "S1")
    s2_text = _stage_text(segments, timeline, "S2")
    s3_text = _stage_text(segments, timeline, "S3")
    s4_text = _stage_text(segments, timeline, "S4")
    hook_window = " ".join(s["text"] for s in segments if s["start"] < 3.0) or s1_text
    if not s2_text:
        s2_text = " ".join(s["text"] for s in segments if s["start"] >= 0.25 * duration and s["start"] < 0.75 * duration)
    if not s4_text:
        s4_text = " ".join(s["text"] for s in segments if s["start"] >= 0.80 * duration)

    quality = payload.get("transcript", {}).get("quality") if isinstance(payload.get("transcript"), dict) else None
    word_count = count_chars(all_text)
    speech_rate = round(word_count / duration, 2) if duration else None
    base_conf = 0.8 if quality in (None, 2, 3) else 0.6
    if estimated:
        base_conf -= 0.15

    def put(fid: str, value: Any, evidence: Optional[str] = None, conf: Optional[float] = None,
            ts: Optional[List[float]] = None, status: str = "observed") -> None:
        features[fid] = make_feature(value, status=status, confidence=base_conf if conf is None else conf,
                                     source="script", evidence=evidence, ts=ts)

    # --- 基础 ---
    put("has_transcript", 1, evidence=f"口播 {word_count} 字 / {duration:.1f}s")
    put("duration_s", round(float(duration), 2))
    put("word_count", word_count)
    put("speech_rate", speech_rate)
    put("transcript_quality", quality if quality in (1, 2, 3) else (2 if estimated else 2),
        evidence="输入声明" if quality else "脚本默认（未声明）", conf=0.9)

    # --- D1 钩子 ---
    hook_type, hook_kw, hook_hits = _hook_type(hook_window, kw)
    put("hook_type", hook_type, evidence=evidence_quote(hook_window, hook_kw) if hook_kw else hook_window[:46],
        ts=[0.0, min(3.0, duration)])
    conf_hs = kw.get("hook_strength", {}) or {}
    hook_n = normalize(hook_window)
    strength = int(conf_hs.get("base", 1))
    strong = hits(hook_n, conf_hs.get("bonus_strong", {}).get("keywords", []))
    specific = hits(hook_n, conf_hs.get("bonus_specific", {}).get("keywords", []))
    if strong:
        strength += int(conf_hs.get("bonus_strong", {}).get("score", 1))
    if specific:
        strength += int(conf_hs.get("bonus_specific", {}).get("score", 1))
    strength = min(int(conf_hs.get("cap", 3)), strength)
    put("hook_strength", strength, evidence=evidence_quote(hook_window, (strong or specific or [("", 0)])[0][0])
        if (strong or specific) else hook_window[:46])
    put("audience_callout", 1 if hit_any(all_n, kw.get("audience_callout", [])) else 0,
        evidence=evidence_quote(all_text, hits(all_n, kw.get("audience_callout", []))[0][0])
        if hit_any(all_n, kw.get("audience_callout", [])) else None)
    pain = kw.get("pain_point", {}) or {}
    concrete = hits(all_n, pain.get("concrete", []), skip_negation=True)
    generic = hits(all_n, pain.get("generic", []), skip_negation=True)
    pain_level = 2 if concrete else (1 if generic else 0)
    put("pain_point", pain_level, evidence=evidence_quote(all_text, (concrete or generic)[0][0])
        if (concrete or generic) else None)

    # --- D2 产品证明（限制在 S2 窗口，减少福利段误命中） ---
    s2_n = normalize(s2_text)
    intro_type = _product_intro_type(s2_text, kw)
    put("product_intro_type", intro_type, evidence=s2_text[:60])
    demo_hits = hits(s2_n, kw.get("has_demo_proof_keywords", []))
    put("has_demo_proof", 1 if demo_hits else 0,
        evidence=evidence_quote(s2_text, demo_hits[0][0]) if demo_hits else None)
    ing_hits = hits(s2_n, kw.get("ingredient_tech", []), skip_negation=True)
    put("has_ingredient_tech", 1 if ing_hits else 0,
        evidence=evidence_quote(s2_text, ing_hits[0][0]) if ing_hits else None)
    num_re = kw.get("number_unit_regex")
    num_hit = re.search(num_re, s2_n) if num_re else None
    put("has_specific_number", 1 if num_hit else 0, evidence=num_hit.group(0) if num_hit else None)
    comp_hits = hits(s2_n, kw.get("comparison", []))
    put("has_comparison", 1 if comp_hits else 0,
        evidence=evidence_quote(s2_text, comp_hits[0][0]) if comp_hits else None)
    self_hits = hits(all_n, kw.get("self_use", []))
    put("self_use_evidence", 1 if self_hits else 0,
        evidence=evidence_quote(all_text, self_hits[0][0]) if self_hits else None)
    shade_hits = hits(all_n, kw.get("shade_or_fit", []))
    put("shade_or_fit", 1 if shade_hits else 0,
        evidence=evidence_quote(all_text, shade_hits[0][0]) if shade_hits else None)

    proof_fields = ["has_demo_proof", "has_ingredient_tech", "has_specific_number", "has_comparison",
                    "self_use_evidence", "shade_or_fit"]
    n_proof = sum(int(features[f]["value"] or 0) for f in proof_fields)
    effect_claim = bool(hits(s2_n, ["秒", "成膜", "持妆", "遮瑕", "提亮", "清透", "服帖", "不脱妆", "不暗沉", "奶油肌", "水光肌", "柔雾"]))
    if n_proof == 0:
        proof_strength = 0
    elif n_proof == 1:
        proof_strength = 2 if effect_claim else 1
    elif n_proof <= 3:
        proof_strength = 2
    else:
        proof_strength = 3
    put("proof_strength", proof_strength,
        evidence=f"证据项 {n_proof} 个" + (" + 效果声明" if effect_claim else ""))

    # --- D3 机制 ---
    s3_n = normalize(s3_text) or all_n
    gift_hits = hits(all_n, kw.get("gift", []))
    put("has_gift_bundle", 1 if gift_hits else 0,
        evidence=evidence_quote(all_text, gift_hits[0][0]) if gift_hits else None)
    price_conf = kw.get("price", {}) or {}
    price_re = re.search(price_conf.get("regex", r"$^"), all_n)
    price_kw = hits(all_n, price_conf.get("keywords", []))
    price_band = ((payload.get("category") or {}).get("price_band"))
    price_val = 1 if (price_re or (price_kw and re.search(r"\d", all_n)) or price_band) else 0
    put("has_price_anchor", price_val,
        evidence=(price_re.group(0) if price_re else (price_band or (price_kw[0][0] if price_kw else None))))
    cap_hits = hits(all_n, kw.get("capacity_value", []))
    put("has_capacity_value", 1 if cap_hits else 0,
        evidence=evidence_quote(all_text, cap_hits[0][0]) if cap_hits else None)
    urg_hits = hits(s3_n, kw.get("urgency", []))
    put("has_urgency", 1 if urg_hits else 0,
        evidence=evidence_quote(s3_text, urg_hits[0][0]) if urg_hits else None)
    trial_hits = hits(all_n, kw.get("trial_guarantee", []))
    put("has_trial_guarantee", 1 if trial_hits else 0,
        evidence=evidence_quote(all_text, trial_hits[0][0]) if trial_hits else None)
    rec_hits = hits(all_n, kw.get("experience_recommend", []))
    put("has_experience_recommend", 1 if rec_hits else 0,
        evidence=evidence_quote(all_text, rec_hits[0][0]) if rec_hits else None)
    mech_count = 0
    for fid in ("has_gift_bundle", "has_price_anchor", "has_capacity_value", "has_urgency",
                "has_trial_guarantee", "has_experience_recommend"):
        mech_count += int(features[fid]["value"] or 0)
    mechanism_strength = 0 if mech_count == 0 else (3 if mech_count >= 3 else mech_count)
    put("mechanism_strength", mechanism_strength, evidence=f"机制项 {mech_count} 个")

    # --- D4 引导 ---
    s4_n = normalize(s4_text)
    live_hits = hits(all_n, kw.get("cta_live_instruction", []))
    put("cta_live_instruction", 1 if live_hits else 0,
        evidence=evidence_quote(all_text, live_hits[0][0]) if live_hits else None)
    time_conf = kw.get("cta_time_info", {}) or {}
    time_kw = hits(all_n, time_conf.get("keywords", []))
    time_re = re.search(time_conf.get("regex", r"$^"), all_n)
    put("cta_time_info", 1 if (time_re or time_kw) else 0,
        evidence=(time_re.group(0) if time_re else (time_kw[0][0] if time_kw else None)))
    cta_urg = hits(all_n, kw.get("cta_urgency", []))
    put("cta_urgency", 1 if cta_urg else 0,
        evidence=evidence_quote(all_text, cta_urg[0][0]) if cta_urg else None)
    excl_hits = hits(all_n, kw.get("cta_exclusive", []))
    put("cta_exclusive", 1 if excl_hits else 0,
        evidence=evidence_quote(all_text, excl_hits[0][0]) if excl_hits else None)
    action_hits = hits(all_n, kw.get("cta_action", []))
    if live_hits:
        cta_strength = 2
        extras = sum(1 for v in (time_re or time_kw, cta_urg, excl_hits) if v)
        if extras >= 2:
            cta_strength = 3
    elif action_hits or cta_urg:
        cta_strength = 1
    else:
        cta_strength = 0
    put("cta_strength", cta_strength, evidence=f"live={bool(live_hits)} action={bool(action_hits)} urgency={bool(cta_urg)}")
    put("first_cta_time_s", _first_time_of(segments, kw.get("cta_time_cues", []) + kw.get("cta_live_instruction", [])))

    # --- 首现时间 ---
    product_time = _first_time_of(segments, (kw.get("stage", {}) or {}).get("product_names", []))
    put("first_product_time_s", product_time, evidence=f"首次产品提及 {product_time}s" if product_time is not None else None)
    price_time = _first_time_of_price(segments, kw)
    if price_time is None and price_band:
        price_time = 0.0
    put("first_price_time_s", price_time, evidence="价格带/价格出现" if price_time is not None else None)

    # --- D6 结构 ---
    stage_durations = {}
    for entry in timeline:
        stage_durations[entry["stage"]] = stage_durations.get(entry["stage"], 0.0) + (entry["end"] - entry["start"])
    stage_completeness = sum(1 for st, d in stage_durations.items() if d >= 0.5)
    put("stage_completeness", stage_completeness, evidence=f"阶段: {sorted(stage_durations)}")
    total_dur = duration if duration else sum((s['end'] - s['start']) for s in segments)
    put("hook_share", round(min(1.0, stage_durations.get("S1", 0.0) / total_dur), 3))
    put("intro_share", round(min(1.0, stage_durations.get("S2", 0.0) / total_dur), 3))
    put("cta_share", round(min(1.0, (stage_durations.get("S3", 0.0) + stage_durations.get("S4", 0.0)) / total_dur), 3))
    info_focus, sp_count = _info_focus(s2_text, kw)
    put("info_focus", info_focus, evidence=f"卖点词 {sp_count} 个")
    put("colloquial_style", 1 if hits(all_n, kw.get("colloquial", [])) else 0,
        evidence=evidence_quote(all_text, hits(all_n, kw.get("colloquial", []))[0][0])
        if hits(all_n, kw.get("colloquial", [])) else None)
    rep_conf = kw.get("repetition", {}) or {}
    rep_min_len = int(rep_conf.get("min_repeated_phrase_len", 3))
    rep_min = int(rep_conf.get("min_repeat", 2))
    grams: Dict[str, int] = {}
    for i in range(len(all_n) - rep_min_len + 1):
        gram = all_n[i:i + rep_min_len]
        if re.fullmatch(r"[\u4e00-\u9fff]+", gram):
            grams[gram] = grams.get(gram, 0) + 1
    repeated = [g for g, c in grams.items() if c >= rep_min]
    put("repetition_emphasis", 1 if repeated else 0,
        evidence=(max(repeated, key=lambda g: grams[g]) + f"×{grams[max(repeated, key=lambda g: grams[g])]}") if repeated else None)
    benefit_led = 1 if (proof_strength <= 1 and mechanism_strength >= 2) else 0
    put("benefit_led_weak_product", benefit_led,
        evidence=("福利项多、证明弱" if benefit_led else "证明与机制平衡"))

    # --- agent 人工编码覆盖（phase2：真实样例使用 rubric 编码值，规则法仅作初值） ---
    coded = (payload.get("transcript") or {}).get("coded_features") or {}
    applied = apply_coded_features(features, coded, registry)
    if applied:
        warnings.append(f"coded_features 覆盖了 {len(applied)} 个规则初值（source=agent）")

    observed = [fid for fid in TEXT_FEATURE_IDS if fid in features]
    missing = [fid for fid in TEXT_FEATURE_IDS if fid not in features]
    coverage = round(len(observed) / len(TEXT_FEATURE_IDS), 3)
    if estimated:
        warnings.append("timeline_estimated（无时间戳，阶段切分按字数估算）")
    if word_count < 60:
        warnings.append("short_transcript（有效字数 < 60，结构特征不稳定）")
    if stage_completeness <= 2:
        warnings.append("stage_incomplete（四阶段结构不完整）")

    return {
        "schema_version": C.SCHEMA_VERSION,
        "video_id": payload.get("video_id"),
        "category_id": (payload.get("category") or {}).get("category_id"),
        "extractor": "text",
        "extracted_at": C.now_iso(),
        "mode": {"text": "estimated" if estimated else "full", "visual": "none"},
        "features": features,
        "stage_timeline": [{"stage": t["stage"], "start": t["start"], "end": t["end"],
                            "subtype": _subtype_of(t, features), "text": t["text"][:120],
                            "estimated": estimated} for t in timeline],
        "derived": {"stage_durations": {k: round(v, 2) for k, v in stage_durations.items()},
                    "proof_item_count": n_proof, "mechanism_item_count": mech_count,
                    "sell_point_count": sp_count, "hook_window": hook_window[:120]},
        "raw": raw,
        "quality": {"coverage": coverage, "missing": missing, "warnings": warnings,
                    "text_coverage": coverage, "visual_coverage": 0.0},
    }


def _subtype_of(entry: Dict[str, Any], features: Dict[str, Any]) -> str:
    stage = entry["stage"]
    if stage == "S1":
        return str(C.get_value(features, "hook_type", ""))
    if stage == "S2":
        return str(C.get_value(features, "product_intro_type", ""))
    if stage == "S3":
        return "转化机制"
    return "行动引导"


# ---------------------------------------------------------------------------
# 输入装配
# ---------------------------------------------------------------------------
def _segments_from_payload(payload: Dict[str, Any], duration: float) -> List[Dict[str, Any]]:
    """从 input_video.transcript.segments 归一化出带 start/end 的片段。"""
    raw = ((payload.get("transcript") or {}).get("segments") or [])
    clean: List[Dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        start = item.get("start")
        end = item.get("end")
        clean.append({"start": start, "end": end, "text": text,
                      "estimated": not isinstance(start, (int, float))})
    if not clean:
        return []
    if all(not isinstance(s["start"], (int, float)) for s in clean):
        # 完全无时间戳：按字数均分
        total_chars = sum(max(1, count_chars(s["text"])) for s in clean) or 1
        t = 0.0
        for k, seg in enumerate(clean):
            ratio = max(1, count_chars(seg["text"])) / total_chars
            dur = duration * ratio if k + 1 < len(clean) else max(0.5, duration - t)
            seg["start"], seg["end"] = t, min(duration, t + dur)
            t += dur
    else:
        for k, seg in enumerate(clean):
            if not isinstance(seg["start"], (int, float)):
                seg["start"] = clean[k - 1]["end"] if k > 0 else 0.0
            if not isinstance(seg["end"], (int, float)):
                nxt = clean[k + 1]["start"] if k + 1 < len(clean) else None
                seg["end"] = nxt if isinstance(nxt, (int, float)) else max(float(seg["start"]) + 1.0, duration)
    return _fix_segments(clean, duration)


def build_payload_from_args(args: argparse.Namespace) -> Tuple[Dict[str, Any], float, List[Dict[str, Any]]]:
    path = Path(args.input)
    if not path.exists():
        raise SkillError("FILE_NOT_FOUND", f"输入文件不存在：{path}",
                         next_steps=["检查路径", "参考 assets/examples/example_input_43.json"])
    if path.suffix.lower() == ".json":
        payload = C.load_json(path)
        duration = payload.get("duration_s")
        if not duration:
            segments = ((payload.get("transcript") or {}).get("segments") or [])
            ends = [float(s["end"]) for s in segments if isinstance(s, dict) and isinstance(s.get("end"), (int, float))]
            duration = max(ends) if ends else None
        if not duration:
            raise SkillError("MISSING_DURATION", "输入 JSON 缺少 duration_s，且时间轴无法推断时长",
                             next_steps=["补充 duration_s 字段", "或运行 validate_input.py 查看缺口"])
        return payload, float(duration), _segments_from_payload(payload, float(duration))
    text = C.read_text(path)
    duration = args.duration
    segments = parse_timeline(text, duration or 0.0)
    inferred = infer_duration_from_segments(segments)
    if not duration:
        if inferred:
            duration = inferred
        else:
            raise SkillError("MISSING_DURATION", "无时间戳纯文本文案必须提供 --duration",
                             next_steps=["加 --duration 33.7", "或改用带时间戳的文案"])
    payload = {
        "schema_version": C.SCHEMA_VERSION,
        "video_id": args.video_id or path.stem,
        "category": {"category_id": args.category_id or C.DEFAULT_PACK_ID, "claim_confidence": 1.0},
        "duration_s": float(duration),
        "transcript": {"segments": [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in segments],
                       "quality": 2, "source": "txt_file", "has_timestamps": not segments[0]["estimated"] if segments else False},
        "meta": {"note": "由 extract_text_features.py 从 txt 自动装配"},
    }
    return payload, float(duration), segments


# ---------------------------------------------------------------------------
# 与人工编码 CSV 对比（验证规则法质量）
# ---------------------------------------------------------------------------
def compare_with_csv(result: Dict[str, Any], csv_path: str, fid: Any) -> Dict[str, Any]:
    rows = []
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rows.append(row)
    target = None
    for row in rows:
        if str(row.get("fid")) == str(fid):
            target = row
            break
    if target is None:
        raise SkillError("FID_NOT_FOUND", f"对比 CSV 中找不到 fid={fid}",
                         next_steps=[f"确认 --fid 与 CSV 的 fid 列一致（共 {len(rows)} 行）"])
    exact, near, miss = [], [], []
    for fid_key, item in result["features"].items():
        if fid_key not in target:
            continue
        expected_raw = target[fid_key]
        if expected_raw in ("", "None", "nan"):
            continue
        value = item["value"]
        try:
            exp = float(expected_raw)
        except (TypeError, ValueError):
            ok = str(value).strip() == str(expected_raw).strip()
            (exact if ok else miss).append({"feature": fid_key, "script": value, "agent": expected_raw})
            continue
        try:
            got = float(value)
        except (TypeError, ValueError):
            miss.append({"feature": fid_key, "script": value, "agent": exp})
            continue
        if abs(got - exp) < 1e-6:
            exact.append({"feature": fid_key, "value": got})
        elif abs(got - exp) <= 1:
            near.append({"feature": fid_key, "script": got, "agent": exp})
        else:
            miss.append({"feature": fid_key, "script": got, "agent": exp})
    total = len(exact) + len(near) + len(miss)
    return {
        "compared_with": csv_path, "fid": fid, "n_compared": total,
        "exact_match": len(exact), "near_match(±1)": len(near), "mismatch": len(miss),
        "exact_rate": round(len(exact) / total, 3) if total else None,
        "agreement_rate(±1)": round((len(exact) + len(near)) / total, 3) if total else None,
        "mismatches": miss,
    }


def apply_pack_lexicon(keywords: Dict[str, Any], pack: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """把品类包 text_lexicon_extend 合并进关键词表（同一套脚本 + 品类包配置）。"""
    if not pack:
        return keywords
    extend = ((pack.get("feature_mapping") or {}).get("text_lexicon_extend") or {})
    for key, values in extend.items():
        if not values:
            continue
        if key in ("product_names", "mechanism_cues", "cta_cues"):
            keywords.setdefault("stage", {}).setdefault(key, [])
            keywords["stage"][key] = list(dict.fromkeys(keywords["stage"][key] + list(values)))
        elif key == "pain_point":
            keywords.setdefault("pain_point", {}).setdefault("concrete", [])
            keywords["pain_point"]["concrete"] = list(dict.fromkeys(
                keywords["pain_point"]["concrete"] + list(values)))
        else:
            keywords[key] = list(dict.fromkeys(keywords.get(key, []) + list(values)))
    return keywords


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="从带时间轴口播文案提取文本特征（规则法，可复现，零依赖）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  python scripts/extract_text_features.py --input assets/examples/example_input_43.json --out /tmp/text.json\n"
               "  python scripts/extract_text_features.py --input data/43/时间轴文案.txt --duration 33.7 --video-id 43\n"
               "  python scripts/extract_text_features.py --input x.json --compare work/coding/text/text_features.csv --fid 43")
    parser.add_argument("--input", "-i", required=True, help="输入 JSON（input_video）或 .txt 文案")
    parser.add_argument("--duration", type=float, default=None, help="视频总时长（秒）；txt 无时间戳时必填")
    parser.add_argument("--video-id", default=None, help="video_id（txt 输入时使用，默认文件名）")
    parser.add_argument("--category-id", default=None, help="品类 id（默认 beauty_base）")
    parser.add_argument("--category-pack", default=None, help="品类包路径（用于扩展词典与品类名）")
    parser.add_argument("--keywords", default=None, help="关键词表 JSON（默认 config/text_keywords.json）")
    parser.add_argument("--stage-timeline", default=None, help="阶段切分覆盖 JSON：[{stage,start,end}]")
    parser.add_argument("--out", "-o", default=None, help="输出 feature_vector（文本侧）JSON 路径")
    parser.add_argument("--compare", default=None, help="与人工编码 CSV 对比（如 work/coding/text/text_features.csv）")
    parser.add_argument("--fid", default=None, help="--compare 时指定 fid")
    parser.add_argument("--quiet", action="store_true", help="不打印摘要")
    args = parser.parse_args(argv)

    try:
        payload, duration, segments = build_payload_from_args(args)
        keywords = C.load_text_keywords() if not args.keywords else C.load_json(args.keywords)
        registry = C.load_feature_registry()

        # 品类包扩展词典（同一套脚本 + 品类包配置）
        pack, meta = None, None
        try:
            if args.category_pack:
                pack, meta = C.load_category_pack(pack_path=args.category_pack)
            else:
                category_id = (payload.get("category") or {}).get("category_id")
                pack, meta, resolution = C.resolve_category_pack(category_id)
        except SkillError:
            pack = None
        if pack:
            apply_pack_lexicon(keywords, pack)

        if not segments:
            raise SkillError("EMPTY_TRANSCRIPT", "输入没有可用口播文案（transcript.segments 为空）",
                             next_steps=["提供带时间轴的文案后重跑", "纯画面输入请改用 extract_visual_features.py",
                                         "运行 validate_input.py 查看数据缺口"])
        result = extract(segments, duration, payload, keywords, registry)
        if args.stage_timeline:
            override = C.load_json(args.stage_timeline)
            if isinstance(override, list) and override:
                result["stage_timeline"] = override
                warnings = result["quality"].setdefault("warnings", [])
                warnings.append("stage_timeline_override（阶段切分由调用方提供）")
                durations = {}
                for entry in override:
                    durations[entry["stage"]] = durations.get(entry["stage"], 0.0) + (entry["end"] - entry["start"])
                result["features"]["stage_completeness"] = make_feature(
                    sum(1 for d in durations.values() if d >= 0.5), source="input")
                result["features"]["hook_share"] = make_feature(round(min(1.0, durations.get("S1", 0.0) / duration), 3))
                result["features"]["intro_share"] = make_feature(round(min(1.0, durations.get("S2", 0.0) / duration), 3))
                result["features"]["cta_share"] = make_feature(round(min(1.0, (durations.get("S3", 0.0) + durations.get("S4", 0.0)) / duration), 3))
        if pack:
            result["category_pack"] = meta
        if args.out:
            C.dump_json(result, args.out)
        if not args.quiet:
            feats = result["features"]
            C.print_summary("文本特征抽取完成", [
                f"video_id={result['video_id']}  mode={result['mode']['text']}  阶段数={C.get_value(feats, 'stage_completeness')}",
                f"钩子={C.get_value(feats, 'hook_type')}(强度 {C.get_value(feats, 'hook_strength')})  "
                f"证明={C.get_value(feats, 'proof_strength')}  机制={C.get_value(feats, 'mechanism_strength')}  CTA={C.get_value(feats, 'cta_strength')}",
                f"四阶段时长占比: hook={C.get_value(feats, 'hook_share')} intro={C.get_value(feats, 'intro_share')} cta={C.get_value(feats, 'cta_share')}",
                f"输出: {args.out or '(stdout 下方 JSON)'}",
            ])
            for w in result["quality"]["warnings"]:
                print(f"  [warn] {w}")
        if args.out and not args.compare:
            print(json.dumps({"ok": True, "video_id": result["video_id"], "out": args.out,
                              "coverage": result["quality"]["coverage"]}, ensure_ascii=False))
        if args.compare:
            report = compare_with_csv(result, args.compare, args.fid or result["video_id"])
            out_compare = str(Path(args.out).with_suffix(".compare.json")) if args.out else None
            if out_compare:
                C.dump_json(report, out_compare)
            print(json.dumps({"ok": True, "video_id": result["video_id"], "out": args.out, "compare": report},
                             ensure_ascii=False, indent=2))
        if not args.out:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return C.EXIT_OK
    except SkillError as exc:
        return error_exit(exc)
    except Exception as exc:  # pragma: no cover
        import traceback
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}"))


if __name__ == "__main__":
    sys.exit(main())
