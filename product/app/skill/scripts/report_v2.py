#!/usr/bin/env python
"""report_v2.py — v2 报告渲染（多因子雷达/指标条/类别卡/类内权重/DEI 分档/建议）。

供 pipeline.py --engine v2 使用；复用 report.py 的模板与转义工具，不修改 v1 报告逻辑。
"""
from __future__ import annotations

import html
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
import report as R  # noqa: E402

DIM_IDS = ["D-A", "D-B", "D-C", "D-D"]
FACTOR_IDS = ["F1_hook", "F2_proof", "F3_mechanism", "F4_visual", "F5_structure"]
TIER_CLASS = {"S": "g-S", "A": "g-A", "B": "g-B", "C": "g-C", "D": "g-D", "NA": "g-D"}
FACTOR_COLORS = {"F1_hook": "#7c4dff", "F2_proof": "#4f8cff", "F3_mechanism": "#ff8a3d",
                 "F4_visual": "#ff5c8a", "F5_structure": "#16a34a"}


def esc(text: Any) -> str:
    return R.esc(text)


def radar_svg_v2(dimensions: List[Dict[str, Any]], size: int = 380) -> str:
    dims = [d for d in dimensions if d.get("id") in DIM_IDS]
    dims.sort(key=lambda d: DIM_IDS.index(d["id"]))
    n = len(dims)
    if n < 3:
        return ""
    cx, cy, r = size / 2, size / 2 + 8, size * 0.32
    angles = [-math.pi / 2 + 2 * math.pi * i / n for i in range(n)]
    parts = [f'<svg viewBox="0 0 {size} {size}" width="100%" style="max-width:{size}px" role="img" aria-label="多因子雷达">']
    for pct in (20, 40, 60, 80, 100):
        pts = [f"{cx + r * pct / 100 * math.cos(a):.1f},{cy + r * pct / 100 * math.sin(a):.1f}" for a in angles]
        parts.append(f'<polygon points="{" ".join(pts)}" fill="none" stroke="#e2d9f3" stroke-width="1"/>')
    for a in angles:
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + r * math.cos(a):.1f}" y2="{cy + r * math.sin(a):.1f}" stroke="#e2d9f3"/>')
    pts = []
    for dim, a in zip(dims, angles):
        score = float(dim.get("score") or 0)
        rr = r * max(0.0, min(100.0, score)) / 100.0
        pts.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
    parts.append(f'<polygon points="{" ".join(pts)}" fill="rgba(124,77,255,.22)" stroke="#7c4dff" stroke-width="2.5"/>')
    for dim, a in zip(dims, angles):
        score = dim.get("score")
        rr = r * max(0.0, min(100.0, float(score or 0))) / 100.0
        parts.append(f'<circle cx="{cx + rr * math.cos(a):.1f}" cy="{cy + rr * math.sin(a):.1f}" r="4.5" fill="#ff5c8a"/>')
        lx, ly = cx + (r + 30) * math.cos(a), cy + (r + 26) * math.sin(a)
        anchor = "middle" if abs(math.cos(a)) <= 0.35 else ("start" if math.cos(a) > 0 else "end")
        parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="12.5" fill="#4b4459">{esc(dim.get("name"))}</text>')
        parts.append(f'<text x="{lx:.1f}" y="{ly + 15:.1f}" text-anchor="{anchor}" font-size="11.5" fill="#968fa6">'
                     f'{"—" if score is None else f"{score:.0f}"} · {esc(dim.get("source"))}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _summary(doc_scores: Dict[str, Any], classification: Dict[str, Any], advice: Dict[str, Any]) -> str:
    dei = doc_scores.get("dei") or {}
    conf = doc_scores.get("confidence") or {}
    cls = doc_scores.get("class") or {}
    sens = dei.get("sensitivity") or {}
    tier = dei.get("tier", "NA")
    dims = [d for d in doc_scores.get("dimensions") or [] if d.get("score") is not None]
    weakest = min(dims, key=lambda d: d["score"]) if dims else None
    bullets = []
    if weakest:
        bullets.append(f"<li>最低维度：<b>{esc(weakest['name'])}</b>（{weakest['score']}，source={esc(weakest['source'])}）</li>")
    bullets.append(f"<li>类别条件化权重：<b>{esc(cls.get('id'))} {esc(cls.get('label'))}</b> × 意图 "
                   f"<b>{esc(cls.get('intent_id'))}</b>（类别效应 {dei.get('class_effect')}）</li>")
    bullets.append(f"<li>权重 ±20% 敏感性：DEI ∈ [{sens.get('min')}, {sens.get('max')}]（range {sens.get('range')}）</li>")
    flags = [f for f in (doc_scores.get("flags") or []) if f.get("severity") in ("warning", "critical")]
    dei_extra = []
    if dei.get("fallback_to_v1"):
        dei_extra.append(f"<li><b>DEI 覆盖不足 → 自动回退 v1</b>：{esc(dei.get('fallback_reason'))}</li>")
    if dei.get("insufficient_class"):
        dei_extra.append(f"<li><b>类别不足 → 仅诊断</b>：{esc(dei.get('insufficient_reason'))}；"
                         f"先验区间 {dei.get('prior_weight_range')}</li>")
    if dei.get("geometric") is not None:
        dei_extra.append(f"<li>几何（乘法漏斗）DEI 对照：<b>{dei.get('geometric')}</b>（无补偿稳健性版）</li>")
    if flags:
        dei_extra.append("<li>需注意：" + "；".join(esc(f.get("message"))[:80] for f in flags[:3]) + "</li>")
    bullets.extend(dei_extra)
    return f"""
<section class="card">
  <h2><span class="num">1</span>结论摘要（DEI 多因子）</h2>
  <div class="summary-grid">
    <div class="gauge">
      <div class="score">{dei.get('score', '—')}</div>
      <div class="grade"><span class="pill {TIER_CLASS.get(tier, 'g-D')}">{esc(dei.get('tier_label', tier))} · DEI</span></div>
      <div class="sub">导流效果指数（0-100）<br>coverage {dei.get('coverage', '—')}</div>
    </div>
    <div>
      <div class="kv">
        <span>模型状态 <b>{esc(doc_scores.get('model_version'))}</b></span>
        <span>校准 <b>{esc(doc_scores.get('calibration_status'))}</b></span>
        <span>置信度 <b>{conf.get('value')}（{esc(conf.get('label'))}）</b></span>
        <span>全局先验 DEI <b>{dei.get('global_prior_dei')}</b></span>
      </div>
      <ul class="tight">{''.join(bullets)}</ul>
      <div class="callout info small">{esc((advice.get('summary') or {}).get('headline', ''))}</div>
    </div>
  </div>
</section>"""


def _class_card(classification: Dict[str, Any], scores: Dict[str, Any]) -> str:
    arc = classification.get("archetype") or {}
    cls = classification.get("class") or {}
    intent = classification.get("intent") or {}
    primary = arc.get("primary") or cls.get("id")
    secondary = arc.get("secondary") or cls.get("secondary_archetype")
    label_weights = arc.get("label_weights") or cls.get("label_weights") or {}
    arc_status = arc.get("status") or cls.get("status") or "ok"
    intent_family = intent.get("family") or intent.get("id")
    intent_status = intent.get("status") or ("ok" if intent.get("id") not in (None, "UNKNOWN") else "UNKNOWN")
    profile = classification.get("weight_profile") or {}
    dim_w = profile.get("dimension_weights") or {}
    factor_w = profile.get("factor_weights") or {}
    ev = cls.get("evidence") or []
    ev_html = "".join(f"<li><span class='tag'>{esc(e.get('feature'))}</span> {esc(e.get('text'))} "
                      f"<span class='muted small'>+{e.get('weight')}</span></li>" for e in ev[:6])
    intent_ev = "".join(f"<li><span class='tag'>{esc(e.get('feature'))}</span> {esc(e.get('text'))}</li>"
                        for e in (intent.get("evidence") or [])[:5])
    weight_rows = "".join(
        f"<tr><td>{esc(d)}</td><td class='num-cell'>{float(dim_w.get(d, 0)) * 100:.1f}%</td>"
        f"<td class='num-cell'>{float((scores.get('dei', {}).get('weights_global_prior') or {}).get(d, 0)) * 100:.1f}%</td></tr>"
        for d in DIM_IDS)
    factor_rows = "".join(
        f"<tr><td>{esc(FACTOR_IDS[i] if i < len(FACTOR_IDS) else f)}</td><td class='num-cell'>{float(factor_w.get(f, 0)) * 100:.1f}%</td></tr>"
        for i, f in enumerate(FACTOR_IDS))
    return f"""
<section class="card">
  <h2><span class="num">2</span>类别判定（先分类）</h2>
  <div class="grid2">
    <div>
      <div class="class-card">
        <div class="class-id">{esc(primary)}</div>
        <div class="class-label">{esc(cls.get('label') or arc.get('primary_label'))}</div>
        <div class="class-sub">内容形态 · 置信度 <b>{esc(arc.get('confidence') if arc.get('confidence') is not None else cls.get('confidence'))}</b>
          · 状态 <b>{esc(arc_status)}</b>
          {f" · 混合型 mixed=1（secondary: {esc(secondary)}，权重 {esc(label_weights)}）" if (arc.get('mixed') or cls.get('mixed')) else ""}</div>
        <div class="class-sub" style="margin-top:8px">导流意图：<b>{esc(intent.get('primary') or intent.get('id'))} {esc(intent.get('label'))}</b>
          · family <b>{esc(intent_family)}</b> · 状态 <b>{esc(intent_status)}</b>
          {(" · conflict=1" if intent.get('conflict') else "")}</div>
      </div>
      <h3>触发证据（内容形态）</h3><ul class="tight">{ev_html or '<li class="muted">无规则证据</li>'}</ul>
      <h3>触发证据（导流意图）</h3><ul class="tight">{intent_ev or '<li class="muted">无规则证据</li>'}</ul>
    </div>
    <div>
      <h3>类内权重（4 效果维度）</h3>
      <table><thead><tr><th>维度</th><th>该类权重</th><th>全局先验</th></tr></thead><tbody>{weight_rows}</tbody></table>
      <h3>类内内容因子权重（F1-F5）</h3>
      <table><thead><tr><th>因子</th><th>权重</th></tr></thead><tbody>{factor_rows}</tbody></table>
      <p class="muted small">公式：W = softmax(log(prior) + Δ_{{k,d}} + intent_modifier)；Δ 上限 ±0.15，先验为主、数据只做方向校正。</p>
    </div>
  </div>
</section>"""


def _dims_section(scores: Dict[str, Any]) -> str:
    dims = sorted([d for d in (scores.get("dimensions") or [])], key=lambda d: DIM_IDS.index(d["id"]))
    rows = []
    for dim in dims:
        score = dim.get("score")
        width = 0 if score is None else max(0, min(100, float(score)))
        inds = "、".join(f"{i['indicator']}={i.get('score')}" for i in (dim.get("indicators") or [])) or "—"
        rows.append(f"""<tr><td><b>{esc(dim['name'])}</b><br><span class="muted small">{esc(dim['id'])} · {esc(dim.get('source'))}</span></td>
          <td class="num-cell">{'—' if score is None else f'{score:.1f}'}</td>
          <td><div class="bar"><i style="width:{width:.0f}%;background:{FACTOR_COLORS.get('F1_hook')}"></i></div></td>
          <td class="muted small">实测 {dim.get('measured')} / 代理 {dim.get('proxy')}<br>{esc(inds)}</td></tr>""")
    radar = radar_svg_v2(dims)
    return f"""
<section class="card">
  <h2><span class="num">3</span>多因子雷达（4 效果维度）</h2>
  <div class="grid2">
    <div>{radar}</div>
    <div>
      <table><thead><tr><th>维度</th><th>Z_d</th><th>强度</th><th>来源/指标</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
      <p class="muted small">Z_d：有实测指标（I1-I9）时用实测；没有时用内容因子代理（7:3 融合）；source 标注 measured/proxy/blend/missing。</p>
    </div>
  </div>
</section>"""


def _indicators_section(scores: Dict[str, Any]) -> str:
    rows = []
    for ind in scores.get("indicators") or []:
        score = ind.get("score")
        width = 0 if score is None else max(0, min(100, float(score)))
        rows.append(f"""<tr><td><b>{esc(ind['id'])}</b> {esc(ind.get('name'))}<br>
          <span class="muted small">{esc(ind.get('dimension'))} · n={esc(ind.get('coverage_n'))}</span></td>
          <td class="num-cell">{'—' if ind.get('value') is None else esc(ind.get('value'))}</td>
          <td class="num-cell">{'—' if score is None else f'{score:.1f}'}</td>
          <td><div class="bar"><i style="width:{width:.0f}%;background:#4f8cff"></i></div></td></tr>""")
    return f"""
<section class="card">
  <h2><span class="num">4</span>指标级子分（I1-I9，可得者）</h2>
  <table><thead><tr><th>指标</th><th>原值</th><th>子分</th><th>强度</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
  <p class="muted small">无实测值的指标显示 — 并由内容因子代理该维度；指标权重来自 config/weights/indicator_weights.yaml（熵权-CRITIC + AHP 占位）。</p>
</section>"""


def _factors_section(scores: Dict[str, Any]) -> str:
    rows = []
    for factor in scores.get("content_factors") or []:
        score = factor.get("score")
        width = 0 if score is None else max(0, min(100, float(score)))
        rows.append(f"""<tr><td><b>{esc(factor['id'])}</b> {esc(factor.get('name'))}</td>
          <td class="num-cell">{'—' if score is None else f'{score:.1f}'}</td>
          <td><div class="bar"><i style="width:{width:.0f}%;background:{FACTOR_COLORS.get(factor['id'], '#7c4dff')}"></i></div></td>
          <td class="muted small">{' / '.join(str(c.get('source_feature')) + '=' + str(c.get('value')) for c in (factor.get('contributions') or [])[:4])}</td></tr>""")
    return f"""
<section class="card">
  <h2><span class="num">5</span>内容因子（F1-F5，0-100）</h2>
  <table><thead><tr><th>因子</th><th>分数</th><th>强度</th><th>来源特征</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
</section>"""


def _sensitivity_section(scores: Dict[str, Any]) -> str:
    dei = scores.get("dei") or {}
    sens = dei.get("sensitivity") or {}
    grid_rows = "".join(
        f"<tr><td>{esc(g.get('perturbed_dim'))}</td><td>{esc(g.get('factor'))}</td><td class='num-cell'>{g.get('dei')}</td></tr>"
        for g in (sens.get("grid") or [])[:8])
    flags = "".join(f"<li><span class='tag'>{esc(f.get('code'))}</span>{esc(f.get('message'))}</li>"
                    for f in (scores.get("flags") or []))
    return f"""
<section class="card">
  <h2><span class="num">6</span>权重敏感性与校验状态</h2>
  <div class="grid2">
    <div>
      <p>DEI 基准 <b>{dei.get('score')}</b>；权重 ±{sens.get('perturbation', 0.2) * 100:.0f}% 网格：
        区间 <b>[{sens.get('min')}, {sens.get('max')}]</b>，最大偏移 <b>{sens.get('max_delta')}</b>。</p>
      <table><thead><tr><th>扰动维度</th><th>系数</th><th>DEI</th></tr></thead><tbody>{grid_rows}</tbody></table>
    </div>
    <div>
      <h3>校验 flags</h3><ul class="tight">{flags or '<li class="muted">无</li>'}</ul>
      <h3>口径</h3><p class="muted small">{esc((scores.get('metric_scope') or {}).get('target'))}<br>
      适用：{esc((scores.get('metric_scope') or {}).get('target_batches'))}</p>
    </div>
  </div>
</section>"""


def _advice_section(advice: Dict[str, Any]) -> str:
    blocks = []
    for item in advice.get("items") or []:
        blocks.append(f"""
<div class="advice">
  <h4><span class="pill {esc(item.get('priority'))}">{esc(item.get('priority'))}</span>
    <span class="pill cat">{esc(item.get('category'))}</span> {esc(item.get('issue'))}</h4>
  <div class="small"><b>怎么改：</b>{esc(item.get('suggestion'))}</div>
  <div class="rewrite small"><b>改写示例（占位信息需客户确认）：</b><br>{esc(item.get('rewrite_example'))}</div>
  <div class="evidence"><span class="tag">时间窗</span>{esc(item.get('timeline_hint') or '全片')}
    <span class="tag" style="margin-left:8px">预计</span>{esc(item.get('expected_gain'))}</div>
</div>""")
    return f"""
<section class="card">
  <h2><span class="num">7</span>类内优化建议（按 DEI 权重与缺口排序）</h2>
  <p class="muted small">{esc((advice.get('summary') or {}).get('class_focus', ''))}</p>
  {''.join(blocks) if blocks else '<p class="muted">无建议（维度均达标或输入不足）</p>'}
</section>"""


def _disclaimers_section(advice: Dict[str, Any], scores: Dict[str, Any]) -> str:
    items = list(advice.get("disclaimers") or [])
    items.extend((scores.get("metric_scope") or {}).get("not_targets") or [])
    return f"""
<section class="card">
  <h2><span class="num">8</span>免责声明与口径边界</h2>
  <ul class="tight">{''.join(f'<li>{esc(x)}</li>' for x in dict.fromkeys(items))}</ul>
</section>"""


def render_markdown_v2(features_doc: Dict[str, Any], scores: Dict[str, Any], advice: Dict[str, Any],
                       classification: Dict[str, Any], decomposition: Optional[Dict[str, Any]] = None) -> str:
    dei = scores.get("dei") or {}
    cls = scores.get("class") or {}
    lines = [f"# 导流短视频多因子诊断（v2）· {features_doc.get('video_id')}", ""]
    lines.append(f"> 模型：{scores.get('model_id')} v{scores.get('model_version')}（{scores.get('scorecard_engine')}）｜ "
                 f"校准：{scores.get('calibration_status')} ｜ 生成：{C.now_iso()}")
    lines.append("")
    lines.append("## 1. DEI 结论")
    lines.append("")
    lines.append(f"- **DEI**：{dei.get('score')} → **{dei.get('tier_label')}**（coverage {dei.get('coverage')}，"
                 f"全局先验 DEI {dei.get('global_prior_dei')}，类别效应 {dei.get('class_effect')}）")
    lines.append(f"- **类别**：{cls.get('id')} {cls.get('label')} × 意图 {cls.get('intent_id')} {cls.get('intent_label')}")
    lines.append(f"- **置信度**：{(scores.get('confidence') or {}).get('value')}（{(scores.get('confidence') or {}).get('label')}）")
    lines.append(f"- **敏感性**：{(dei.get('sensitivity') or {}).get('min')} ~ {(dei.get('sensitivity') or {}).get('max')}"
                 f"（±20% 权重扰动）")
    lines.append("")
    lines.append("## 2. 4 效果维度（Z_d）")
    lines.append("")
    lines.append("| 维度 | 得分 | 来源 | 实测 | 内容代理 |")
    lines.append("|---|---:|---|---:|---:|")
    for dim in scores.get("dimensions") or []:
        lines.append(f"| {dim['name']}（{dim['id']}） | {dim.get('score')} | {dim.get('source')} | "
                     f"{dim.get('measured')} | {dim.get('proxy')} |")
    lines.append("")
    lines.append("## 3. 指标级子分（I1-I9）")
    lines.append("")
    lines.append("| 指标 | 维度 | 原值 | 子分 |")
    lines.append("|---|---|---:|---:|")
    for ind in scores.get("indicators") or []:
        lines.append(f"| {ind['id']} {ind.get('name')} | {ind.get('dimension')} | {ind.get('value')} | {ind.get('score')} |")
    lines.append("")
    lines.append("## 4. 类别判定")
    lines.append("")
    lines.append(f"- 内容形态：{cls.get('id')} {cls.get('label')}（置信度 {cls.get('confidence')}）")
    lines.append(f"- 导流意图：{cls.get('intent_id')} {cls.get('intent_label')}（置信度 {cls.get('intent_confidence')}）")
    lines.append("- 类内维度权重：" + " ".join(f"{k}={v:.3f}" for k, v in (dei.get("weights") or {}).items()))
    lines.append("- 类内因子权重：" + " ".join(f"{k}={v:.3f}" for k, v in
                                          ((scores.get("diagnostics") or {}).get("factor_weights") or {}).items()))
    lines.append("")
    lines.append("## 5. 内容因子（F1-F5）")
    lines.append("")
    lines.append("| 因子 | 分数 |")
    lines.append("|---|---:|")
    for factor in scores.get("content_factors") or []:
        lines.append(f"| {factor['id']} {factor.get('name')} | {factor.get('score')} |")
    lines.append("")
    if decomposition:
        lines.append("## 6. 视频拆解")
        lines.append("")
        lines.append(f"- 时长 {decomposition.get('duration_s')}s；抽帧 {decomposition.get('n_frames')} 张；"
                     f"镜头 {len(decomposition.get('shots') or [])} 个（{decomposition.get('scene_detection', {}).get('method')}）")
        for seg in (decomposition.get("segments") or [])[:10]:
            lines.append(f"- {seg['start']:.1f}-{seg['end']:.1f}s [{seg['stage']}] {str(seg.get('text', ''))[:60]}")
        lines.append("")
    lines.append("## 7. 优化建议")
    lines.append("")
    for item in advice.get("items") or []:
        lines.append(f"### [{item.get('priority')}][{item.get('category')}] {item.get('issue')}")
        lines.append("")
        lines.append(f"- 怎么改：{item.get('suggestion')}")
        lines.append(f"- 改写示例：{item.get('rewrite_example')}")
        lines.append(f"- 时间窗：{item.get('timeline_hint')}｜预计：{item.get('expected_gain')}")
        lines.append("")
    lines.append("## 8. 免责声明")
    lines.append("")
    for text in dict.fromkeys(advice.get("disclaimers") or []):
        lines.append(f"- {text}")
    lines.append("")
    return "\n".join(lines)


def render_html_v2(features_doc: Dict[str, Any], scores: Dict[str, Any], advice: Dict[str, Any],
                   classification: Dict[str, Any], decomposition: Optional[Dict[str, Any]], title: str) -> str:
    template_path = C.ASSETS_DIR / "templates" / "report_template.html"
    template = C.read_text(template_path)
    body = "\n".join([
        _summary(scores, classification, advice),
        _class_card(classification, scores),
        _dims_section(scores),
        _indicators_section(scores),
        _factors_section(scores),
        _sensitivity_section(scores),
        _advice_section(advice),
        _disclaimers_section(advice, scores),
    ])
    std = str(scores.get("calibration_status", "placeholder"))
    label = f"{scores.get('model_version')} · {'占位权重（TODO model_spec_v2）' if std == 'placeholder' else std}"
    replacements = {
        "{{TITLE}}": esc(title),
        "{{VIDEO_ID}}": esc(features_doc.get("video_id")),
        "{{CATEGORY}}": esc(features_doc.get("category_id")),
        "{{MODEL_ID}}": esc(scores.get("model_id")),
        "{{MODEL_VERSION}}": esc(scores.get("model_version")),
        "{{GENERATED_AT}}": esc(C.now_iso()),
        "{{CALIBRATION_LABEL}}": esc(label),
        "{{STATUS_CLASS}}": "warn" if std == "placeholder" else "",
        "{{BODY}}": body,
    }
    html_text = template
    for key, value in replacements.items():
        html_text = html_text.replace(key, value)
    return html_text


def build_manifest_v2(outdir: Path, files: List[Path], features_doc: Dict[str, Any],
                      scores: Dict[str, Any], classification: Dict[str, Any],
                      input_doc: Optional[Dict[str, Any]], extra_artifacts: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
    file_entries = []
    for path in files:
        if not path.exists():
            continue
        suffix = path.suffix.lower()
        ftype = {".md": "markdown", ".html": "html", ".json": "json", ".csv": "csv"}.get(suffix, "json")
        file_entries.append({"path": path.name, "type": ftype, "bytes": path.stat().st_size,
                             "sha256": C.sha256_file(path), "description": ""})
    for art in extra_artifacts or []:
        p = Path(art["path"])
        if not p.is_absolute():
            p = outdir / p
        if p.exists() and p.name not in [f["path"] for f in file_entries]:
            suffix = p.suffix.lower()
            file_entries.append({"path": p.name, "type": {".md": "markdown", ".html": "html",
                                                          ".json": "json", ".csv": "csv"}.get(suffix, "json"),
                                 "bytes": p.stat().st_size, "sha256": C.sha256_file(p),
                                 "description": art.get("description", "")})
    manifest = {
        "schema_version": "1.0.0",
        "run_id": C.run_id(str(features_doc.get("video_id"))),
        "video_id": features_doc.get("video_id"),
        "category_id": features_doc.get("category_id"),
        "generated_at": C.now_iso(),
        "status": "completed",
        "engine": "multi_factor_v2",
        "files": file_entries,
        "sections": [
            {"id": "summary", "title": "DEI 结论摘要", "required": True},
            {"id": "class", "title": "类别判定与类内权重", "required": True},
            {"id": "dimensions", "title": "4 效果维度雷达", "required": True},
            {"id": "indicators", "title": "指标级子分", "required": True},
            {"id": "factors", "title": "内容因子", "required": True},
            {"id": "sensitivity", "title": "权重敏感性与校验状态", "required": True},
            {"id": "advice", "title": "类内优化建议", "required": True},
            {"id": "disclaimers", "title": "免责声明与口径", "required": True},
        ],
        "disclosures": [
            "DEI = Σ W_{d|k,intent} × Z_d（4 维加权），是本框架的综合展示/排序指标，不是成交/ROI 预测。",
            "v2 多因子权重为占位版（TODO model_spec_v2）；类别条件化权重以理论先验为主，类内样本小。",
            "指标覆盖不均（I1 n=17 / I2 n=36 / I5-I6 n=24 / I7 n=54）：无实测指标时用内容因子代理，输出标注 source=proxy。",
            "I2 穿透率与 I1 份额构念相反（E 批 r≈-0.83）；DEI 通过权重显式处理张力，不得把二者简单相加解读。",
            "Round1 结论仍有效：钩子是唯一稳健内容信号；中/低档不可分、跨批外推未通过。",
        ],
        "model": {
            "model_id": scores.get("model_id"),
            "model_version": scores.get("model_version"),
            "calibration_status": scores.get("calibration_status"),
            "engine": "multi_factor_v2",
            "classifier": {"class": (classification.get("class") or {}).get("id"),
                           "intent": (classification.get("intent") or {}).get("id")},
        },
        "inputs": {"input_path": None, "mode": {"text": "full", "visual": "full"},
                   "validation_decision": "accept"},
    }
    return manifest
