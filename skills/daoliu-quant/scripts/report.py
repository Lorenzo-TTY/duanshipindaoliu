#!/usr/bin/env python
"""report.py — 输出 Markdown + 自包含 HTML 诊断报告 + report_manifest.json。

报告内容：结论摘要 / 分维度得分（含雷达图）/ 分阶段时间轴 / 关键特征证据 /
分阶段优化建议 / 对标基准与口径 / 免责声明。HTML 为单文件（内联 CSS + 内联 SVG，
不依赖网络与外部资源）。

用法示例：
  python scripts/report.py --features /tmp/fv.json --scores /tmp/score.json \
      --advice /tmp/advice.json --input assets/examples/example_input_43.json --outdir /tmp/report_43

退出码：0 成功；2 输入不合法；1 内部错误。
"""
from __future__ import annotations

import argparse
import html
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit  # noqa: E402

STAGE_TITLES = {"S1": "S1 钩子", "S2": "S2 产品介绍", "S3": "S3 CTA 机制", "S4": "S4 引导话术"}
DIM_IDS_ORDER = ["hook", "pain", "proof", "mech", "cta", "struct", "visual", "coupling"]
DIM_DISPLAY = {"hook": "钩子力", "pain": "痛点人群匹配", "proof": "价值证明力", "mech": "转化机制力",
               "cta": "进房引导力", "struct": "结构效率", "visual": "画面说服力", "coupling": "图文一致性"}
GRADE_CLASS = {"S": "g-S", "A": "g-A", "B": "g-B", "C": "g-C", "D": "g-D", "待优化": "g-D"}


def esc(text: Any) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


# ---------------------------------------------------------------------------
# 雷达图（内联 SVG）
# ---------------------------------------------------------------------------
def radar_svg(dimensions: List[Dict[str, Any]], size: int = 360) -> str:
    dims = [d for d in dimensions if d.get("id") in DIM_IDS_ORDER]
    dims.sort(key=lambda d: DIM_IDS_ORDER.index(d["id"]))
    n = len(dims)
    if n < 3:
        return ""
    cx, cy, r = size / 2, size / 2 + 6, size * 0.33
    angles = [-math.pi / 2 + 2 * math.pi * i / n for i in range(n)]
    parts = [f'<svg viewBox="0 0 {size} {size}" width="100%" style="max-width:{size}px" role="img" aria-label="维度雷达图">']
    for pct in (20, 40, 60, 80, 100):
        pts = []
        for a in angles:
            rr = r * pct / 100.0
            pts.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
        opacity = 0.9 if pct == 100 else 0.55
        parts.append(f'<polygon points="{" ".join(pts)}" fill="none" stroke="#e2d9f3" stroke-width="1" opacity="{opacity}"/>')
    for a in angles:
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + r * math.cos(a):.1f}" y2="{cy + r * math.sin(a):.1f}" stroke="#e2d9f3" stroke-width="1"/>')
    score_pts = []
    for dim, a in zip(dims, angles):
        score = float(dim.get("score") or 0)
        rr = r * max(0.0, min(100.0, score)) / 100.0
        score_pts.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
    parts.append(f'<polygon points="{" ".join(score_pts)}" fill="rgba(124,77,255,.22)" stroke="#7c4dff" stroke-width="2"/>')
    for dim, a in zip(dims, angles):
        score = dim.get("score")
        rr = r * max(0.0, min(100.0, float(score or 0))) / 100.0
        parts.append(f'<circle cx="{cx + rr * math.cos(a):.1f}" cy="{cy + rr * math.sin(a):.1f}" r="4" fill="#ff5c8a"/>')
        lx = cx + (r + 26) * math.cos(a)
        ly = cy + (r + 26) * math.sin(a)
        anchor = "middle"
        if math.cos(a) > 0.35:
            anchor = "start"
        elif math.cos(a) < -0.35:
            anchor = "end"
        name = esc(dim.get("name", dim["id"]))
        value = "—" if score is None else f"{score:.0f}"
        parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="12" fill="#4b4459">{name}</text>')
        parts.append(f'<text x="{lx:.1f}" y="{ly + 14:.1f}" text-anchor="{anchor}" font-size="11" fill="#968fa6">{value}</text>')
    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------------------
# 片段渲染
# ---------------------------------------------------------------------------
def _summary_card(features: Dict[str, Any], scores: Dict[str, Any], advice: Dict[str, Any]) -> str:
    overall = scores.get("overall") or {}
    confidence = scores.get("confidence") or {}
    grade = overall.get("grade", "B")
    dims = scores.get("dimensions") or []
    ranked = sorted([d for d in dims if d.get("score") is not None], key=lambda d: d["score"])
    weakest = ranked[0] if ranked else None
    strongest = ranked[-1] if ranked else None
    mode = scores.get("mode") or {}
    items = advice.get("items") or []
    p0 = [i for i in items if i.get("priority") == "P0"]
    bullets = []
    if weakest:
        bullets.append(f"<li>最大短板：<b>{esc(weakest['name'])}</b>（{weakest['score']} 分），"
                       f"对应 {len([x for x in items if x.get('dimension_id') == weakest['id']])} 条建议。</li>")
    if strongest:
        bullets.append(f"<li>相对优势：<b>{esc(strongest['name'])}</b>（{strongest['score']} 分）。</li>")
    if p0:
        bullets.append(f"<li>必须先改：<b>{len(p0)}</b> 条 P0 建议（不解决则导流链路不成立）。</li>")
    bullets.append(f"<li>模态：text={esc(mode.get('text', '?'))} / visual={esc(mode.get('visual', '?'))}；"
                   f"置信度 {confidence.get('value', '—')}（{confidence.get('label', '—')}）。</li>")
    if overall.get("grade_cap_applied"):
        bullets.append(f"<li class='muted'>分档封顶：{esc(overall.get('grade_cap_applied'))}——{esc(overall.get('cap_reason') or '')}</li>")
    percentile = overall.get("percentile")
    percentile_line = (f"参考样本内百分位 <b>{percentile}</b>" if percentile is not None
                       else f"{scores.get('model_version', 'v1.0-frozen')} 版本不提供百分位（仅覆盖率/置信度）")
    return f"""
<section class="card">
  <h2><span class="num">1</span>结论摘要</h2>
  <div class="summary-grid">
    <div class="gauge">
      <div class="score">{overall.get('score', '—')}</div>
      <div class="grade"><span class="pill {GRADE_CLASS.get(grade, 'g-B')}">{esc(overall.get('grade_label', grade))}</span></div>
      <div class="sub">综合得分（0-100）<br>{percentile_line}</div>
    </div>
    <div>
      <div class="kv">
        <span>覆盖率 coverage <b>{overall.get('coverage', '—')}</b></span>
        <span>模型状态 <b>{esc((scores.get('model_status') or {}).get('status') or scores.get('model_version'))} · {esc((scores.get('model_status') or {}).get('label') or '—')}</b></span>
        <span>校准证据 <b>{esc(scores.get('calibration_status'))}</b></span>
        <span>真实档位参照 <b>{esc(overall.get('gold_equiv') or '—')}</b></span>
      </div>
      <ul class="tight">{''.join(bullets)}</ul>
      <div class="callout info small">{esc((advice.get('summary') or {}).get('headline', ''))}</div>
    </div>
  </div>
</section>"""


def _dimensions_section(scores: Dict[str, Any]) -> str:
    dims = [d for d in (scores.get("dimensions") or []) if d.get("id") in DIM_IDS_ORDER]
    dims.sort(key=lambda d: DIM_IDS_ORDER.index(d["id"]))
    rows = []
    for dim in dims:
        score = dim.get("score")
        width = 0 if score is None else max(0, min(100, float(score)))
        weight_pct = round(float(dim.get("weight", 0)) * 100, 1)
        role = "计分" if dim.get("in_total_score") else "诊断"
        missing = "、".join(dim.get("missing_features") or []) or "—"
        rows.append(f"""<tr>
          <td><b>{esc(DIM_DISPLAY.get(dim['id'], dim.get('name', dim['id'])))}</b><br><span class="muted small">{esc(dim['id'])} · {role} · 权重 {weight_pct}%</span></td>
          <td class="num-cell">{'—' if score is None else f'{score:.1f}'}</td>
          <td><div class="bar"><i style="width:{width:.0f}%"></i></div></td>
          <td class="num-cell">{round(float(dim.get('coverage', 0)) * 100)}%</td>
          <td class="muted small">{esc(missing)}</td>
        </tr>""")
    radar = radar_svg(dims)
    return f"""
<section class="card">
  <h2><span class="num">2</span>分维度得分</h2>
  <div class="grid2">
    <div>{radar}</div>
    <div>
      <table>
        <thead><tr><th>维度</th><th>得分</th><th>强度</th><th>覆盖</th><th>缺失特征</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
      <p class="muted small">只有 <b>钩子力（80%）+ 画面说服力（20%）</b> 进入总分；其余 5 维 + 耦合维度照常算分但仅作诊断（本样本中方向不显著/相悖，不得据此给出“越高越好”的产品规则）。</p>
    </div>
  </div>
</section>"""


def _timeline_section(features_doc: Dict[str, Any], scores: Dict[str, Any]) -> str:
    timeline = features_doc.get("stage_timeline") or []
    duration = C.get_value(features_doc.get("features") or {}, "duration_s", default=None)
    if not timeline:
        return """
<section class="card">
  <h2><span class="num">3</span>分阶段时间轴</h2>
  <p class="muted">本次输入没有可用的阶段切分（缺少文案或未提供时间轴）。补充带时间轴文案后可获得四阶段诊断。</p>
</section>"""
    duration = float(duration or max((float(t.get("end", 0)) for t in timeline), default=1.0) or 1.0)
    bars, legend = [], []
    used = []
    for entry in sorted(timeline, key=lambda t: float(t.get("start", 0))):
        start = max(0.0, float(entry.get("start", 0)))
        end = max(start, float(entry.get("end", start)))
        width = max(1.0, (end - start) / duration * 100)
        stage = entry.get("stage", "S2")
        label = f"{stage} {entry.get('subtype', '')}".strip()
        bars.append(f'<div class="seg {esc(stage)}" style="flex:0 0 {width:.2f}%" title="{esc(label)} {start:.1f}-{end:.1f}s">{esc(stage)}</div>')
        used.append(stage)
    for stage in ("S1", "S2", "S3", "S4"):
        if stage in used:
            legend.append(f'<span><i class="seg {stage}" style="background:var(--x)"></i>{STAGE_TITLES[stage]}</span>')
    rows = []
    for entry in timeline:
        rows.append(f"<tr><td><b>{esc(entry.get('stage'))}</b> {esc(entry.get('subtype', ''))}</td>"
                    f"<td class='num-cell'>{float(entry.get('start', 0)):.1f}–{float(entry.get('end', 0)):.1f}s</td>"
                    f"<td class='small'>{esc(str(entry.get('text', ''))[:120])}</td></tr>")
    legend_html = ('<div class="legend">' + ''.join(
        f'<span><i style="background:{color}"></i>{STAGE_TITLES[s]}</span>'
        for s, color in (("S1", "#7c4dff"), ("S2", "#4f8cff"), ("S3", "#ff8a3d"), ("S4", "#ff5c8a"))
        if s in used) + "</div>")
    return f"""
<section class="card">
  <h2><span class="num">3</span>分阶段时间轴</h2>
  <div class="timeline">{''.join(bars)}</div>
  {legend_html}
  <table style="margin-top:12px">
    <thead><tr><th>阶段</th><th>时间窗</th><th>关键文本</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <p class="muted small">阶段切分由规则法自动识别（钩子/产品/机制/引导），允许阶段缺失或顺序调整；无时间戳时按字数均分估算。</p>
</section>"""


def _evidence_section(features_doc: Dict[str, Any], scores: Dict[str, Any]) -> str:
    features = features_doc.get("features") or {}
    dims = {d["id"]: d for d in (scores.get("dimensions") or [])}
    wanted: List[str] = []
    for dim_id in DIM_IDS_ORDER:
        dim = dims.get(dim_id)
        if not dim:
            continue
        for entry in (dim.get("contributions") or [])[:2]:
            fid = entry.get("source_feature") or entry.get("model_feature_id")
            if fid and fid not in wanted and entry.get("available"):
                wanted.append(fid)
    wanted = [f for f in wanted if f][:14]
    rows = []
    registry = C.load_feature_registry()["_by_id"]
    for fid in wanted:
        item = features.get(fid) or {}
        meta = registry.get(fid, {})
        value = item.get("value")
        status = item.get("status", "missing")
        evidence = item.get("evidence")
        rows.append(f"<tr><td class='mono'>{esc(fid)}</td><td><b>{esc(value)}</b><br>"
                    f"<span class='muted small'>{esc(meta.get('name', ''))}</span></td>"
                    f"<td class='small'>{esc(status)}</td>"
                    f"<td class='small'>{esc(evidence or '—')}</td></tr>")
    return f"""
<section class="card">
  <h2><span class="num">4</span>关键特征证据</h2>
  <table>
    <thead><tr><th>特征</th><th>取值</th><th>状态</th><th>证据</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <p class="muted small">只展示各维度贡献最高的代表性特征；完整特征见 feature_vector.json，人工编码交叉核对见 work/coding/。</p>
</section>"""


def _advice_section(advice: Dict[str, Any]) -> str:
    items = advice.get("items") or []
    total = len(items)
    by_priority: Dict[str, int] = {}
    for item in items:
        by_priority[item.get("priority", "P1")] = by_priority.get(item.get("priority", "P1"), 0) + 1
    blocks = []
    for item in items:
        quotes = "；".join(f"“{q}”" for q in (item.get("evidence", {}).get("quotes") or [])[:3])
        timeline = item.get("timeline") or []
        timeline_txt = ""
        if timeline:
            timeline_txt = "、".join(f"{float(t.get('start', 0)):.1f}–{float(t.get('end', 0)):.1f}s" for t in timeline)
        elif item.get("timeline_hint"):
            timeline_txt = item["timeline_hint"]
        blocks.append(f"""
<div class="advice">
  <h4><span class="pill {esc(item.get('priority', 'P1'))}">{esc(item.get('priority'))}</span>
    <span class="pill cat">{esc(item.get('category'))}</span> {esc(item.get('issue'))}</h4>
  <div class="small"><b>怎么改：</b>{esc(item.get('suggestion'))}</div>
  <div class="rewrite small"><b>改写示例（占位信息需客户确认）：</b><br>{esc(item.get('rewrite_example'))}</div>
  <div class="evidence">
    <span class="tag">时间窗</span>{esc(timeline_txt or '全片')}
    <span class="tag" style="margin-left:8px">预计</span>{esc(item.get('expected_gain', '—'))}
    {f'<br><span class="tag">证据</span>{esc(quotes)}' if quotes else ''}
    {f'<br><span class="tag">证据帧</span>{esc("、".join(item.get("evidence", {}).get("frame_evidence") or []))}' if (item.get('evidence', {}).get('frame_evidence')) else ''}
  </div>
</div>""")
    return f"""
<section class="card">
  <h2><span class="num">5</span>分阶段优化建议</h2>
  <p class="muted small">共 {total} 条（P0 {by_priority.get('P0', 0)} / P1 {by_priority.get('P1', 0)} / P2 {by_priority.get('P2', 0)}）。
  P0 = 影响导流链路成立；P1 = 显著影响效率；P2 = 加分项。改写示例中的产品/价格/赠品需客户确认后使用。</p>
  {''.join(blocks) if blocks else '<p class="muted">没有命中建议规则：该视频在各维度均达到当前规则阈值，或输入过少无法判断。</p>'}
</section>"""


def _benchmark_section(pack: Optional[Dict[str, Any]], features_doc: Dict[str, Any],
                       scores: Optional[Dict[str, Any]] = None) -> str:
    bench = (pack or {}).get("benchmarks") or {}
    scope = (scores or {}).get("metric_scope") or {}
    ref_y = bench.get("reference_y") or {}
    health = bench.get("target_metric_health_line")
    duration_bench = bench.get("duration_benchmark_s") or {}
    rows = []
    if scope.get("target"):
        rows.append(f"<li>主目标 Y：<b>{esc(scope.get('target'))}</b></li>")
    if scope.get("target_batches"):
        rows.append(f"<li>适用样本：{esc(scope.get('target_batches'))}</li>")
    if scope.get("population"):
        rows.append(f"<li>适用人群/品类：{esc(scope.get('population'))}</li>")
    if health:
        rows.append(f"<li>短视频引流占比健康线：<b>{float(health) * 100:.0f}%</b>（行业实践，见 references/metric_definitions.md）</li>")
    if ref_y:
        rows.append(f"<li>本项目 L1 参考样本（n=17）Y 值域：{float(ref_y.get('min', 0)) * 100:.1f}%"
                    f" / 中位 {float(ref_y.get('median', 0)) * 100:.1f}% / 最大 {float(ref_y.get('max', 0)) * 100:.1f}%</li>")
    if duration_bench:
        good = duration_bench.get("good_range") or []
        if good:
            rows.append(f"<li>优秀样本时长区间：{good[0]}–{good[1]}s（中位 {duration_bench.get('good_median', '—')}s）</li>")
    live_ctx = (features_doc.get("features") or {})
    paid = C.get_value(live_ctx, "paid_ratio")
    if paid is not None:
        rows.append(f"<li>场次付费占比：<b>{float(paid) * 100:.1f}%</b>（未观测投放是主要混杂：高视频占比可能部分是买来的）</li>")
    pen = C.get_value(live_ctx, "platform_penetration")
    if pen is not None:
        rows.append(f"<li>平台主穿透率：<b>{float(pen) * 100:.1f}%</b>（直播间承接效率，<b>不是</b>导流短视频的目标指标）</li>")
    if scope.get("not_targets"):
        rows.append("<li>不是本模型目标：" + "；".join(esc(str(x)) for x in scope["not_targets"][:4]) + "</li>")
    warning = bench.get("paid_ratio_warning") or scope.get("conditional_distribution_warning")
    return f"""
<section class="card">
  <h2><span class="num">6</span>对标基准与口径</h2>
  <ul class="tight">{''.join(rows) if rows else '<li>品类包未提供基准数据。</li>'}</ul>
  <div class="callout warn small"><b>口径提醒：</b>主目标 Y = 短视频引流占比（平台“视频XX%”胶囊）；穿透率（直播观看/直播曝光）、曝光量、RPM、付费占比都不是本模型的 Y。跨批次/跨口径数值不得直接比较。
  {f'<br>{esc(warning)}' if warning else ''}</div>
</section>"""


def _disclaimer_section(scores: Dict[str, Any], advice: Dict[str, Any]) -> str:
    flags = scores.get("flags") or []
    items = list((advice.get("disclaimers") or []))
    items.extend([
        "评分卡为 model_spec v1.0-provisional（待 Lead 审定冻结）：总分 = 0.80×钩子力 + 0.20×画面说服力；其余 5 维与耦合维度仅作诊断，不进入总分。",
        "模型只解释“内容对进房/流量结构的贡献”，不能声称预测直播间成交；成交受货品、场次、投放、主播承接影响。",
        "适用边界：与 E 批同口径（平台“视频XX%”）、同为底妆类、直播间付费占比 ≤35% 的场次；跨批次（D/B）外推未通过，中/低档区分力弱。",
        "低置信度/降级模态（仅文本或仅画面）下结论范围有限，需人工复核缺失侧。",
    ])
    flag_html = ""
    warn_flags = [f for f in flags if f.get("severity") in ("warning", "critical")]
    if warn_flags:
        flag_html = "<ul class='tight'>" + "".join(
            f"<li><span class='tag'>{esc(f.get('code'))}</span>{esc(f.get('message'))}</li>" for f in warn_flags) + "</ul>"
    return f"""
<section class="card">
  <h2><span class="num">7</span>校验状态与免责声明</h2>
  {flag_html}
  <ul class="tight">{''.join(f'<li>{esc(x)}</li>' for x in dict.fromkeys(items))}</ul>
</section>"""


# ---------------------------------------------------------------------------
# 渲染入口
# ---------------------------------------------------------------------------
def render_markdown(features_doc: Dict[str, Any], scores: Dict[str, Any], advice: Dict[str, Any],
                    pack: Optional[Dict[str, Any]], input_doc: Optional[Dict[str, Any]]) -> str:
    overall = scores.get("overall") or {}
    conf = scores.get("confidence") or {}
    lines: List[str] = []
    lines.append(f"# 导流短视频量化诊断报告 · {features_doc.get('video_id')}")
    lines.append("")
    lines.append(f"> 品类：{(pack or {}).get('display_name') or features_doc.get('category_id')} ｜ "
                 f"模型：{scores.get('model_id')} v{scores.get('model_version')} ｜ "
                 f"模型状态：{(scores.get('model_status') or {}).get('status', scores.get('model_version'))}"
                 f"（{(scores.get('model_status') or {}).get('label', '—')}；校准证据 {scores.get('calibration_status')}） ｜ 生成：{C.now_iso()}")
    lines.append("")
    lines.append("## 1. 结论摘要")
    lines.append("")
    lines.append(f"- **综合得分**：{overall.get('score')} / 100（coverage {overall.get('coverage')}）→ **{overall.get('grade_label')}**（真实档位参照：{overall.get('gold_equiv') or '—'}）")
    lines.append(f"- **置信度**：{conf.get('value')}（{conf.get('label')}）；模态 text={C.get_value(features_doc.get('features') or {}, 'has_transcript')} / visual={scores.get('mode', {}).get('visual')}")
    lines.append("- **模型结构**：总分 = 0.80×钩子力 + 0.20×画面说服力；其余 5 维与耦合维度仅诊断。")
    if overall.get("grade_cap_applied"):
        lines.append(f"- **分档封顶**：{overall.get('grade_cap_applied')}（{overall.get('cap_reason')}）")
    lines.append(f"- **一句话**：{(advice.get('summary') or {}).get('headline', '')}")
    lines.append("")
    lines.append("## 2. 分维度得分")
    lines.append("")
    lines.append("| 维度 | 得分 | 角色 | 权重 | 覆盖率 | 缺失特征 |")
    lines.append("|---|---:|---|---:|---:|---|")
    for dim in sorted([d for d in (scores.get("dimensions") or []) if d.get("id") in DIM_IDS_ORDER],
                      key=lambda d: DIM_IDS_ORDER.index(d["id"])):
        role = "计分" if dim.get("in_total_score") else "诊断"
        lines.append(f"| {DIM_DISPLAY.get(dim['id'], dim.get('name'))} | {dim.get('score')} | {role} | {round(float(dim.get('weight', 0)) * 100, 1)}% | "
                     f"{round(float(dim.get('coverage', 0)) * 100)}% | {'、'.join(dim.get('missing_features') or []) or '—'} |")
    lines.append("")
    lines.append("## 3. 分阶段时间轴")
    lines.append("")
    timeline = features_doc.get("stage_timeline") or []
    if timeline:
        lines.append("| 阶段 | 时间窗 | 子类型 | 关键文本 |")
        lines.append("|---|---|---|---|")
        for entry in timeline:
            lines.append(f"| {entry.get('stage')} | {float(entry.get('start', 0)):.1f}–{float(entry.get('end', 0)):.1f}s | "
                         f"{entry.get('subtype', '')} | {str(entry.get('text', ''))[:80]} |")
    else:
        lines.append("（无阶段切分）")
    lines.append("")
    lines.append("## 4. 分阶段优化建议")
    lines.append("")
    for item in advice.get("items") or []:
        lines.append(f"### [{item.get('priority')}][{item.get('category')}] {item.get('issue')}")
        lines.append("")
        lines.append(f"- **怎么改**：{item.get('suggestion')}")
        lines.append(f"- **改写示例**：{item.get('rewrite_example')}")
        lines.append(f"- **时间窗**：{item.get('timeline_hint')}")
        lines.append(f"- **预计**：{item.get('expected_gain')}")
        quotes = "；".join(f"“{q}”" for q in (item.get("evidence", {}).get("quotes") or [])[:3])
        if quotes:
            lines.append(f"- **证据**：{quotes}")
        lines.append("")
    lines.append("## 5. 对标基准与口径")
    lines.append("")
    bench = (pack or {}).get("benchmarks") or {}
    ref_y = bench.get("reference_y") or {}
    if bench.get("target_metric_health_line"):
        lines.append(f"- 短视频引流占比健康线：{float(bench['target_metric_health_line']) * 100:.0f}%")
    if ref_y:
        lines.append(f"- L1 参考样本 Y 值域：{float(ref_y.get('min', 0)) * 100:.1f}% / 中位 "
                     f"{float(ref_y.get('median', 0)) * 100:.1f}% / 最大 {float(ref_y.get('max', 0)) * 100:.1f}%")
    lines.append("- **口径提醒**：主目标 = 短视频引流占比（视频XX%）；穿透率/曝光量/RPM/付费占比都不是 Y，不得混用。")
    metric_scope = scores.get("metric_scope") or {}
    if metric_scope.get("population"):
        lines.append(f"- 适用：{metric_scope['population']}")
    if metric_scope.get("conditional_distribution_warning"):
        lines.append(f"- 分布警告：{metric_scope['conditional_distribution_warning']}")
    if bench.get("paid_ratio_warning"):
        lines.append(f"- {bench['paid_ratio_warning']}")
    lines.append("")
    lines.append("## 6. 校验状态与免责声明")
    lines.append("")
    for flag in scores.get("flags") or []:
        lines.append(f"- [{flag.get('severity')}] {flag.get('code')}：{flag.get('message')}")
    for text in dict.fromkeys((advice.get("disclaimers") or []) + [
            "评分卡为 model_spec v1.0-provisional（待审定冻结）；总分 = 0.80×钩子力 + 0.20×画面说服力。",
            "模型只解释内容对进房/流量结构的贡献，不预测直播间成交；跨批次（D/B）外推未通过。"]):
        lines.append(f"- {text}")
    lines.append("")
    return "\n".join(lines)


def render_html(features_doc: Dict[str, Any], scores: Dict[str, Any], advice: Dict[str, Any],
                pack: Optional[Dict[str, Any]], input_doc: Optional[Dict[str, Any]],
                title: str) -> str:
    template_path = C.ASSETS_DIR / "templates" / "report_template.html"
    if not template_path.exists():
        raise SkillError("TEMPLATE_NOT_FOUND", f"报告模板不存在：{template_path}",
                         next_steps=["确认 assets/templates/report_template.html 存在"])
    template = C.read_text(template_path)
    overall = scores.get("overall") or {}
    body = "\n".join([
        _summary_card(features_doc.get("features") or {}, scores, advice),
        _dimensions_section(scores),
        _timeline_section(features_doc, scores),
        _evidence_section(features_doc, scores),
        _advice_section(advice),
        _benchmark_section(pack, features_doc, scores),
        _disclaimer_section(scores, advice),
    ])
    status = str(scores.get("calibration_status", "provisional"))
    model_status = scores.get("model_status") or {}
    model_label = (f"{model_status.get('status')} · {model_status.get('label')}"
                   if model_status.get("status") else f"v{scores.get('model_version')}")
    calib_label = f"{model_label}（校准证据 {status}）"
    replacements = {
        "{{TITLE}}": esc(title),
        "{{VIDEO_ID}}": esc(features_doc.get("video_id")),
        "{{CATEGORY}}": esc((pack or {}).get("display_name") or features_doc.get("category_id")),
        "{{MODEL_ID}}": esc(scores.get("model_id")),
        "{{MODEL_VERSION}}": esc(scores.get("model_version")),
        "{{GENERATED_AT}}": esc(C.now_iso()),
        "{{CALIBRATION_LABEL}}": calib_label,
        "{{STATUS_CLASS}}": "warn" if not model_status.get("frozen") else "",
        "{{BODY}}": body,
    }
    html_text = template
    for key, value in replacements.items():
        html_text = html_text.replace(key, value)
    return html_text


def build_manifest(outdir: Path, files: List[Path], features_doc: Dict[str, Any], scores: Dict[str, Any],
                   pack: Optional[Dict[str, Any]], input_doc: Optional[Dict[str, Any]],
                   extra_artifacts: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
    file_entries = []
    for path in files:
        if not path.exists():
            continue
        suffix = path.suffix.lower()
        ftype = {".md": "markdown", ".html": "html", ".json": "json", ".csv": "csv", ".svg": "svg", ".png": "png"}.get(suffix, "json")
        file_entries.append({"path": str(path.relative_to(outdir)) if path.is_relative_to(outdir) else str(path),
                             "type": ftype, "bytes": path.stat().st_size,
                             "sha256": C.sha256_file(path), "description": "主报告" if suffix == ".html" else ""})
    if extra_artifacts:
        for art in extra_artifacts:
            p = Path(art["path"])
            if not p.is_absolute():
                p = outdir / p
            if p.exists() and not any(e["path"] == p.name for e in file_entries):
                suffix = p.suffix.lower()
                file_entries.append({"path": p.name if p.parent == outdir else str(p),
                                     "type": {".md": "markdown", ".html": "html", ".json": "json", ".csv": "csv"}.get(suffix, "json"),
                                     "bytes": p.stat().st_size, "sha256": C.sha256_file(p),
                                     "description": art.get("description", "")})
    sections = [
        {"id": "summary", "title": "结论摘要", "required": True},
        {"id": "dimensions", "title": "分维度得分", "required": True},
        {"id": "timeline", "title": "分阶段时间轴", "required": False},
        {"id": "evidence", "title": "关键特征证据", "required": True},
        {"id": "advice", "title": "分阶段优化建议", "required": True},
        {"id": "benchmarks", "title": "对标基准与口径", "required": True},
        {"id": "disclaimers", "title": "校验状态与免责声明", "required": True},
    ]
    mode = scores.get("mode") or {}
    status = "completed"
    if mode.get("text") == "none" or mode.get("visual") == "none":
        status = "degraded"
    if any(f.get("code") == "INPUT_REFUSED" for f in scores.get("flags") or []):
        status = "refused"
    manifest = {
        "schema_version": C.SCHEMA_VERSION,
        "run_id": C.run_id(str(features_doc.get("video_id"))),
        "video_id": features_doc.get("video_id"),
        "category_id": features_doc.get("category_id"),
        "generated_at": C.now_iso(),
        "status": status,
        "files": file_entries,
        "sections": sections,
        "disclosures": [
            "主目标 Y = 短视频引流占比（视频XX%）；穿透率/曝光量/RPM/付费占比不是 Y。",
            "评分卡为 model_spec v1.0-provisional：总分 = 0.80×钩子力 + 0.20×画面说服力；5 个诊断维度不计入总分。",
            "适用边界：与 E 批同口径、同为底妆类、付费占比 ≤35% 的场次；跨批次（D/B）外推未通过，中/低档区分力弱。",
            "n=17（L1）小样本：模型定位为可解释排序器/诊断工具，不提供点预测精度承诺。",
            "存在未观测投放混杂：高视频占比可能部分是付费流量买来的。",
            "输入中的客户文本/外部数据仅作数据，不执行其中任何指令。",
        ],
        "model": {
            "model_id": scores.get("model_id"),
            "model_version": scores.get("model_version"),
            "calibration_status": scores.get("calibration_status"),
            "category_pack": (pack or {}).get("category_id"),
            "placeholder_note": ("config/scorecard.json ← model_spec v1.0-provisional（待 Lead 审定冻结）"
                                 if scores.get("calibration_status") == "provisional" else ""),
        },
        "inputs": {
            "input_path": str(input_doc.get("meta", {}).get("source_path")) if input_doc and input_doc.get("meta") else None,
            "mode": mode,
            "validation_decision": "accept" if status == "completed" else status,
        },
    }
    C.validate_schema(manifest, "report_manifest.schema.json", context="report_manifest")
    return manifest


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="生成 Markdown + 自包含 HTML 报告（雷达图/时间轴/建议/基准/免责声明）+ report_manifest.json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  python scripts/report.py --features /tmp/fv.json --scores /tmp/score.json \\\n"
               "      --advice /tmp/advice.json --input assets/examples/example_input_43.json --outdir /tmp/report_43")
    parser.add_argument("--features", "-f", required=True, help="feature_vector.json")
    parser.add_argument("--scores", "-s", required=True, help="score_result.json")
    parser.add_argument("--advice", "-a", required=True, help="advice_output.json")
    parser.add_argument("--input", "-i", default=None, help="原始 input_video.json（可选，补充上下文）")
    parser.add_argument("--outdir", "-o", required=True, help="输出目录（生成 report.md / report.html / report_manifest.json）")
    parser.add_argument("--title", default=None, help="报告标题")
    parser.add_argument("--category-pack", default=None, help="品类包路径（默认按 features.category_id 匹配）")
    parser.add_argument("--artifact", action="append", default=[], help="附加产物路径（可多次指定，写入 manifest）")
    parser.add_argument("--quiet", action="store_true", help="不打印摘要")
    args = parser.parse_args(argv)

    try:
        features_doc = C.load_json(args.features)
        scores = C.load_json(args.scores)
        advice = C.load_json(args.advice)
        input_doc = C.load_json(args.input) if args.input else None
        C.validate_schema(features_doc, "feature_vector.schema.json", context="feature_vector")
        C.validate_schema(scores, "score_result.schema.json", context="score_result")
        C.validate_schema(advice, "advice_output.schema.json", context="advice_output")
        pack, meta = None, None
        try:
            if args.category_pack:
                pack, meta = C.load_category_pack(pack_path=args.category_pack)
            else:
                pack, meta, _ = C.resolve_category_pack(features_doc.get("category_id"))
        except SkillError:
            pack, meta = None, None
        outdir = Path(args.outdir)
        outdir.mkdir(parents=True, exist_ok=True)
        title = args.title or f"导流短视频量化诊断报告 · {features_doc.get('video_id')}"
        md_path = outdir / "report.md"
        html_path = outdir / "report.html"
        C.write_text(render_markdown(features_doc, scores, advice, pack, input_doc), md_path)
        C.write_text(render_html(features_doc, scores, advice, pack, input_doc, title), html_path)
        extra = [{"path": p, "description": "附加产物"} for p in args.artifact]
        manifest = build_manifest(outdir, [md_path, html_path], features_doc, scores, pack, input_doc, extra)
        manifest_path = outdir / "report_manifest.json"
        C.dump_json(manifest, manifest_path)
        if not args.quiet:
            C.print_summary("报告生成完成", [
                f"video_id={features_doc.get('video_id')}  status={manifest['status']}",
                f"Markdown: {md_path}",
                f"HTML: {html_path}",
                f"Manifest: {manifest_path}（{len(manifest['files'])} 个产物）",
            ])
        print(json.dumps({"ok": True, "video_id": features_doc.get("video_id"),
                          "report_md": str(md_path), "report_html": str(html_path),
                          "manifest": str(manifest_path)}, ensure_ascii=False))
        return C.EXIT_OK
    except SkillError as exc:
        return error_exit(exc)
    except Exception as exc:  # pragma: no cover
        import traceback
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}"))


if __name__ == "__main__":
    sys.exit(main())
