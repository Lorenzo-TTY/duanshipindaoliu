/* LIVEFLOW Quant Studio · 模型与口径 (model) */
(function () {
  'use strict';
  var LF = window.LF;
  var U = LF.util;
  var DIM_KEYS = ['share', 'efficiency', 'scale_capacity', 'traffic_ability'];
  var DIM_CODE = { share: 'D-A', efficiency: 'D-B', scale_capacity: 'D-C', traffic_ability: 'D-D' };
  var DIM_NAME = { share: '导流份额', efficiency: '引流效率', scale_capacity: '规模与承接', traffic_ability: '流量能力' };
  var DIM_COL = { share: 'var(--cyan)', efficiency: 'var(--blue)', scale_capacity: 'var(--purple)', traffic_ability: 'var(--yellow)' };
  var CLASS_FILTER = { all: 'all', calibrated: 'calibrated', prior: 'prior' };

  function data() { return (LF.data && LF.data.model) || {}; }
  function samples() { return (LF.data && LF.data.samples) || []; }

  function dimRow(d) {
    var w = d.final != null ? Number(d.final) : 0;
    return '<div class="mini-panel" style="padding:11px 13px">' +
      '<div style="display:flex;align-items:baseline;justify-content:space-between;gap:8px">' +
      '<div><span class="mono" style="color:' + (DIM_COL[d.id] || 'var(--cyan)') + ';font-weight:800;font-size:13px">' + U.esc(d.code || DIM_CODE[d.id] || d.id) + '</span>' +
      '<span style="font-size:11px;color:var(--txt-2);margin-left:6px">' + U.esc(d.name || DIM_NAME[d.id] || '') + '</span></div>' +
      '<span class="mono" style="font-size:17px;font-weight:800;color:var(--txt)">' + w.toFixed(4) + '</span></div>' +
      '<div class="bar-track" style="margin-top:7px"><span class="bar-fill" style="width:' + U.clamp(w * 240, 3, 100) + '%;--bc:' + (DIM_COL[d.id] || 'var(--cyan)') + '"></span></div>' +
      '<div style="display:flex;justify-content:space-between;margin-top:5px;font-size:9.5px;color:var(--faint)" class="mono"><span>先验 ' + U.num(d.prior, 4) + '</span><span>95%CI [' + U.num(d.lo, 3) + ', ' + U.num(d.hi, 3) + ']</span></div>' +
      (d.role ? '<div class="chart-note" style="margin-top:5px">' + U.esc(d.role) + '</div>' : '') +
      '</div>';
  }

  function indicatorRows(inds) {
    var byDim = {};
    (inds || []).forEach(function (i) { (byDim[i.dim] = byDim[i.dim] || []).push(i); });
    return '<div class="scroll-x"><table class="data" style="min-width:640px"><thead><tr>' +
      '<th>指标</th><th>名称</th><th class="num">覆盖 n</th><th class="num">AHP</th><th class="num">熵权</th><th class="num">CRITIC</th><th class="num">组合权重</th><th style="width:150px">维度内占比</th></tr></thead><tbody>' +
      (inds || []).map(function (i) {
        var max = 1;
        var row = '<tr style="cursor:default"><td class="fid" style="color:' + (DIM_COL[i.dim] || 'var(--cyan)') + '">' + U.esc(i.id) + '</td>' +
          '<td>' + U.esc(i.name) + '</td><td class="num">' + (i.n || '—') + '</td>' +
          '<td class="num">' + U.num(i.ahp, 3) + '</td><td class="num">' + U.num(i.entropy, 3) + '</td><td class="num">' + U.num(i.critic, 3) + '</td>' +
          '<td class="num" style="color:var(--txt);font-weight:700">' + U.num(i.final, 3) + '</td>' +
          '<td><span class="bar-track" style="display:block"><span class="bar-fill" style="width:' + U.clamp((i.final || 0) / max * 100, 3, 100) + '%;--bc:' + (DIM_COL[i.dim] || 'var(--cyan)') + '"></span></span></td></tr>';
        return row;
      }).join('') + '</tbody></table></div>' +
      '<div class="legend"><span class="lg-item"><i style="background:var(--cyan)"></i>D-A 份额</span><span class="lg-item"><i style="background:var(--blue)"></i>D-B 效率</span>' +
      '<span class="lg-item"><i style="background:var(--purple)"></i>D-C 规模承接</span><span class="lg-item"><i style="background:var(--yellow)"></i>D-D 流量能力</span>' +
      '<span class="faint">I6/I8 为占比权重，I2 总权重硬约束 ≤0.10</span></div>';
  }

  function classHeatHTML(classes, filter) {
    var intentLabel = { A: 'A 强进房', B: 'B 弱进房', C: 'C 无导流意图' };
    var rows = (classes || []).filter(function (c) {
      if (filter === CLASS_FILTER.calibrated) return !c.prior_only;
      if (filter === CLASS_FILTER.prior) return c.prior_only;
      return true;
    });
    var dims = [DIM_CODE.share, DIM_CODE.efficiency, DIM_CODE.scale_capacity, DIM_CODE.traffic_ability];
    return '<div class="scroll-x"><table class="heat" id="classHeat"><thead><tr><th>类别 · 意图</th><th>D-A 份额</th><th>D-B 效率</th><th>D-C 规模承接</th><th>D-D 流量</th><th>校准状态</th></tr></thead><tbody>' +
      rows.map(function (c) {
        var cells = (c.weights || []).map(function (v, i) {
          var ratio = U.clamp((v - 0.04) / (0.48 - 0.04), 0, 1);
          var hc = LF.charts.heatColor(ratio, DIM_COL[DIM_KEYS[i]]);
          return '<td style="background:' + hc.bg + ';color:' + (hc.dark ? '#0B1220' : '#EAF1FB') + '">' + Number(v).toFixed(3) + '</td>';
        }).join('');
        var archColor = { K1: '#FF7A45', K2: '#35E0D0', K3: '#5B8CFF', K4: '#B388FF', K5: '#FFC94D', K6: '#FF6FA5' }[c.cls] || 'var(--cyan)';
        return '<tr><td style="color:' + archColor + '">' + U.esc(c.cls) + '<small>' + U.esc(intentLabel[c.intent] || c.intent) + '</small></td>' + cells +
          '<td class="cal ' + (c.prior_only ? 'off' : 'on') + '">' + (c.prior_only ? '先验（未校准）' : '数据方向校准') + '</td></tr>';
      }).join('') + '</tbody></table></div>' +
      '<div class="heat-legend"><span>行和 = 1 · 18 行 = K1–K6 × A/B/C</span><span>·</span><span class="green">绿字 = 数据方向校准（K1/K2）</span><span>·</span><span class="faint">灰字 = 先验（K3–K6，待扩样）</span></div>';
  }

  function thresholdsHTML(model) {
    var th = model.thresholds || {};
    var tierInfo = [
      { t: 'S', min: th.S, label: '标杆', desc: '参考分布前 20%（P80 以上）', color: 'var(--orange)' },
      { t: 'A', min: th.A, label: '优秀', desc: 'P60–P80', color: 'var(--cyan)' },
      { t: 'B', min: th.B, label: '合格', desc: 'P40–P60', color: 'var(--blue)' },
      { t: 'C', min: th.C, label: '待优化', desc: 'P20–P40', color: 'var(--muted)' },
      { t: 'D', min: 0, label: '低效', desc: 'P20 以下', color: 'var(--purple)' }
    ];
    var tierCounts = (LF.data.workbench && LF.data.workbench.tier_counts) || {};
    return LF.charts.scaleBar(th) +
      '<div class="kv" style="margin-top:12px">' +
      tierInfo.map(function (t) {
        return '<div class="kv-row"><span class="k"><span class="tier tier-' + t.t + '">' + t.t + '</span> <b style="color:var(--txt);margin-left:6px">' + t.label + '</b> <span class="faint" style="margin-left:6px">' + t.desc + '</span></span>' +
          '<span class="v">' + (t.t === 'D' ? '< ' + U.num(th.C, 2) : '≥ ' + U.num(t.min, 2)) + ' · ' + (tierCounts[t.t] || 0) + ' 条</span></div>';
      }).join('') + '</div>' +
      '<div class="chart-note">分档阈值来自有效参考样本（n=35）的分布百分位；coverage &lt; 0.75 的样本不给有效 DEI。金标校准阈值（E 批 pairwise 85.4%）仅作对照，不替代参考分布口径。</div>';
  }

  function validationHTML(model) {
    var v = model.validation || {};
    var fz = model.frozen || {};
    var rows = [
      { k: 'E 批金标 pairwise 一致性', v: (v.e_pairwise != null ? (v.e_pairwise * 100).toFixed(1) + '%' : '85.4%'), note: '相邻 ' + (v.e_adjacent != null ? (v.e_adjacent * 100).toFixed(1) + '%' : '100%') + ' · 精确 ' + (v.e_exact != null ? (v.e_exact * 100).toFixed(1) + '%' : '58.3%') },
      { k: '去掉份额维度后 pairwise', v: (v.no_share_pairwise != null ? (v.no_share_pairwise * 100).toFixed(1) + '%' : '37.5%'), note: '说明金标是份额口径（构成性效度）' },
      { k: '有效 DEI 样本', v: (v.dei_valid_n != null ? v.dei_valid_n + ' / 54' : '35 / 54'), note: '维度覆盖 ≥75%' },
      { k: '内容→份额 OOF ρ', v: U.num(v.content_l1_rho, 2), note: 'L1 n=17，弱预测（不承诺精度）' },
      { k: 'v1 排序 ρ（L1）', v: U.num(v.v1_l1_rho, 2), note: 'v1 内容导流力' },
      { k: '权重敏感性 τ（16 情景）', v: '[' + U.num(v.sens_min, 2) + ', ' + U.num(v.sens_max, 2) + ']', note: '中位 ' + U.num(v.sens_median, 2) + ' · 等权最差' },
      { k: '类内权重排序 τ', v: U.num(v.tau_class_global, 2), note: '类内 vs 全局，差异化温和' },
      { k: 'DEI 对拍（modeler frozen CSV）', v: 'max|Δ| = 0.0063', note: 'Spearman=1.0 · tier_match=100%' }
    ];
    return '<div class="kv">' + rows.map(function (r) {
      return '<div class="kv-row"><span class="k">' + U.esc(r.k) + '<span class="faint" style="display:block;font-size:9px">' + U.esc(r.note) + '</span></span><span class="v">' + U.esc(r.v) + '</span></div>';
    }).join('') + '</div>';
  }

  function fiveScoresHTML(model) {
    var rows = model.five_scores || [];
    return '<div class="scroll-x"><table class="data" style="min-width:560px"><thead><tr><th>fid</th><th>内容形态</th><th>意图</th><th class="num">真实 Y%</th><th class="num">v1 分</th><th>v1 档</th><th class="num">DEI（类内）</th><th>分档</th><th class="num">±20% 区间</th></tr></thead><tbody>' +
      rows.map(function (s) {
        return '<tr style="cursor:default"><td class="fid">#' + s.fid + '</td><td>' + U.esc(s.archetype) + '</td><td>' + U.esc(s.intent) + '</td>' +
          '<td class="num">' + (s.y == null ? '—' : U.num(s.y, 1) + '%') + '</td>' +
          '<td class="num">' + U.num(s.v1, 2) + '</td><td><span class="tier tier-' + s.v1_tier + '">' + s.v1_tier + '</span></td>' +
          '<td class="num" style="color:var(--cyan);font-weight:700">' + U.num(s.dei, 2) + '</td><td><span class="tier tier-' + s.tier + '">' + s.tier + '</span></td>' +
          '<td class="num">[' + U.num(s.sens && s.sens[0], 2) + ', ' + U.num(s.sens && s.sens[1], 2) + ']</td></tr>';
      }).join('') + '</tbody></table></div>' +
      '<div class="chart-note">v1 = 0.80×钩子力 + 0.20×画面说服力（S≥80.3 / A≥73.2 / B≥67.4 / C≥64.7）；v2 = 多因子 DEI。两者不可直接比较。</div>';
  }

  function auditHTML(model) {
    var a = model.audit || {};
    var batches = a.batches || [];
    var sem = a.sem || [];
    var grade = a.grade || [];
    return '<div class="audit">' +
      '<div class="audit-col"><h4><span class="n">1</span>原始 54 条 · 5 个批次</h4>' +
      batches.map(function (b) { return '<div class="audit-row"><span>' + U.esc(b.batch) + ' 批</span><b>' + b.n + ' 条</b></div>'; }).join('') +
      '<div class="audit-row"><span>合计</span><b>' + (batches.reduce(function (s, b) { return s + b.n; }, 0) || 54) + ' 条</b></div></div>' +
      '<div class="audit-col"><h4><span class="n">2</span>xlsx 该列的真实口径</h4>' +
      sem.map(function (s) {
        var cls = s.key === 'video' ? 'ok' : (s.key === 'unknown_mid' || s.key === 'unknown_low') ? 'off' : 'warn';
        return '<div class="audit-row"><span>' + U.esc(s.label) + '</span><b class="' + cls + '">' + s.n + ' 条</b></div>';
      }).join('') + '</div>' +
      '<div class="audit-col"><h4><span class="n">3</span>修正后的目标等级</h4>' +
      grade.map(function (g) {
        var cls = g.key === 'L1' ? 'ok' : (g.key === 'aux' || g.key === 'excluded') ? 'off' : 'warn';
        return '<div class="audit-row"><span>' + U.esc(g.label) + '</span><b class="' + cls + '">' + g.n + ' 条</b></div>';
      }).join('') + '</div></div>' +
      '<div class="disc note warn" style="margin-top:12px">' + LF.icon('alert', 14) + ' ' + U.esc(a.conclusion || '') + '</div>';
  }

  function render(ctx) {
    var m = data();
    var dims = m.dimensions || [];
    var inds = m.indicators || [];
    var classes = m.classes || [];
    var th = m.thresholds || {};
    var caveats = (m.caveats || []).slice(0, 12);
    var v = m.validation || {};
    var filter = CLASS_FILTER.all;

    ctx.el.innerHTML = '<div class="page" data-page="model">' +
      '<div class="page-head"><div><div class="kicker">MODEL & AUDIT · 模型与口径</div>' +
      '<h1 class="page-title">模型与口径 <span class="badge badge-cyan">model_spec_v2 · 2.0.0-frozen</span></h1>' +
      '<div class="page-sub">I1–I9 指标池 → 4 个效果维度 → 三层权重（指标 / 维度 / 类别条件化）→ DEI；含冻结阈值、验证数字与 13 条边界声明。</div></div>' +
      '<div class="page-actions"><a class="btn" href="#/skill">' + LF.icon('skill', 15) + '技能与评测</a>' +
      '<a class="btn btn-primary" href="#/analyze?sample=43">' + LF.icon('play', 15) + '用样例验证</a></div></div>' +

      '<section class="panel" style="margin-bottom:14px"><div class="panel-head"><div><div class="panel-title"><span class="ico">' + LF.icon('model', 15) + '</span>结构图：指标池 → 4 维 → DEI</div>' +
      '<div class="panel-sub">连线颜色 = 所属维度；指标权重为维度内组合权重；维度权重为 EB 校准后的最终权重（95% 簇 bootstrap CI）</div></div>' +
      '<span class="badge">9 指标 · 4 维度 · 18 类别</span></div>' +
      '<div class="structure-wrap" id="structureWrap"></div></section>' +

      '<div class="formula-grid" style="margin-bottom:14px">' +
      '<div class="formula-card"><h4>' + LF.icon('code', 14) + 'v1 内容导流力（兼容）</h4>' +
      '<code>Score = 100 × (0.80×钩子力 + 0.20×画面说服力)</code>' +
      '<p>8 个维度全部算分，但只有钩子力与画面说服力进入总分；其余维度仅诊断/建议，不入总分。</p></div>' +
      '<div class="formula-card"><h4>' + LF.icon('code', 14) + 'v2 多因子 DEI（冻结口径）</h4>' +
      '<code>W_d = softmax(log(prior_d) + Δ_class + intent_modifier)' + '\n' + 'DEI = 100 × Σ W_d·Z_d / Σ W_d</code>' +
      '<p>Z_d = 4 维（份额/效率/规模承接/流量能力）；实测指标 7:3 与内容代理融合；可用维度归一化。</p></div>' +
      '<div class="formula-card"><h4>' + LF.icon('code', 14) + '分档（参考分布百分位）</h4>' +
      '<code>S ≥ 67.04 / A ≥ 54.90 / B ≥ 46.02' + '\n' + 'C ≥ 38.52 / D &lt; 38.52</code>' +
      '<p>有效参考样本 n=35；coverage &lt; 0.75 不给有效 DEI；分档用于排序/诊断，不承诺点预测。</p></div>' +
      '</div>' +

      /* dimension + indicator weights */
      '<div class="grid grid-12" style="margin-bottom:14px">' +
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico blue">' + LF.icon('activity', 15) + '</span>维度层权重</div>' +
      '<div class="panel-sub">先验 → 贝叶斯校准（EB）+ 95% CI</div></div></div>' +
      '<div class="stack" style="gap:8px">' + dims.map(dimRow).join('') + '</div></section>' +
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico purple">' + LF.icon('grid', 15) + '</span>指标层权重</div>' +
      '<div class="panel-sub">AHP / 熵权 / CRITIC / 组合（各维度内 Σ=1）</div></div></div>' +
      '<div>' + indicatorRows(inds) + '</div></section></div>' +

      /* class matrix */
      '<section class="panel" style="margin-bottom:14px"><div class="panel-head"><div><div class="panel-title"><span class="ico orange">' + LF.icon('layers', 15) + '</span>类别层权重热力图：K1–K6 × A/B/C × 4 维度</div>' +
      '<div class="panel-sub">18 行 = 6 类内容形态 × 3 类导流意图；行和 = 1；K3–K6 为框架先验（未校准）</div></div>' +
      '<div class="panel-tools"><span class="seg" id="classFilterSeg">' +
      '<button type="button" class="active" data-filter="all">全部 18</button>' +
      '<button type="button" data-filter="calibrated">数据校准</button>' +
      '<button type="button" data-filter="prior">先验未校准</button></span></div></div>' +
      '<div id="classHeatWrap">' + classHeatHTML(classes, filter) + '</div>' +
      '<div style="margin-top:12px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px">' +
      '<div class="mini-panel"><div class="mini-title"><span class="dot"></span>类别先验（class_prior）</div><div class="kv" style="gap:4px">' +
      Object.keys(m.class_prior || {}).map(function (k) {
        var w = m.class_prior[k] || [];
        return '<div class="kv-row"><span class="k"><b style="color:var(--txt)">' + k + '</b> ' + U.esc((m.arch_names || {})[k] || '') + '</span><span class="v">' + w.map(function (x) { return U.num(x, 2); }).join(' / ') + '</span></div>';
      }).join('') + '</div><div class="chart-note">顺序：D-A / D-B / D-C / D-D</div></div>' +
      '<div class="mini-panel"><div class="mini-title"><span class="dot" style="background:var(--blue)"></span>意图调整（intent_adj）</div><div class="kv" style="gap:4px">' +
      Object.keys(m.intent_adj || {}).map(function (k) {
        var a = m.intent_adj[k] || {};
        return '<div class="kv-row"><span class="k"><b style="color:var(--txt)">' + k + '</b> ' + U.esc((m.intent_names || {})[k] || '') + '</span><span class="v">D-A ' + U.signed(a.share, 2) + ' / D-B ' + U.signed(a.efficiency, 2) + ' / D-C ' + U.signed(a.scale_capacity, 2) + ' / D-D ' + U.signed(a.traffic_ability, 2) + '</span></div>';
      }).join('') + '</div><div class="chart-note">意图调整叠加在类别权重上，形成 18 行矩阵。</div></div>' +
      '</div>' +
      '<div class="chart-note" style="margin-top:10px">双标签口径：实际启用 24/54（44.4%），其中 K1/K2 双强 21 条（38.9%，spec 触发口径），按 primary 0.7 + secondary 0.3 加权。DEI（类内）= 类别条件化权重版（冻结口径）；DEI（全局）= 全局维度权重版。advanced 独立实现 DEI 排序 τ=0.953 / Spearman=0.994（n=33）。</div>' +
      '</section>' +

      /* thresholds + validation */
      '<div class="grid grid-2" style="margin-bottom:14px">' +
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico orange">' + LF.icon('target', 15) + '</span>DEI 阈值与档位</div>' +
      '<div class="panel-sub">参考分布百分位口径（有效参考样本 35 条）</div></div></div>' + thresholdsHTML(m) + '</section>' +
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico blue">' + LF.icon('check', 15) + '</span>验证与敏感性（冻结数字）</div>' +
      '<div class="panel-sub">来自 model_spec_v2 / VALIDATION_v2 · frozen</div></div></div>' + validationHTML(m) + '</section></div>' +

      /* five samples */
      '<section class="panel" style="margin-bottom:14px"><div class="panel-head"><div><div class="panel-title"><span class="ico purple">' + LF.icon('book', 15) + '</span>5 个端到端样例分数（v1 vs v2 DEI）</div>' +
      '<div class="panel-sub">skill examples/outputs_v2 冻结产物 · 真实 Y 对照</div></div>' +
      '<span class="badge badge-sm">可复现</span></div>' + fiveScoresHTML(m) + '</section>' +

      /* audit */
      '<section class="panel" style="margin-bottom:14px"><div class="panel-head"><div><div class="panel-title"><span class="ico orange">' + LF.icon('shield', 15) + '</span>口径审计：一条 xlsx 列混用 3 种指标</div>' +
      '<div class="panel-sub">逐张截图核对 B/D 批数据后修正；L1 主目标 = 视频引流占比</div></div></div>' + auditHTML(m) + '</section>' +

      /* caveats */
      '<section class="panel"><div class="panel-head"><div><div class="panel-title"><span class="ico orange">' + LF.icon('alert', 15) + '</span>边界声明（model_spec_v2 caveats · 12 条）</div>' +
      '<div class="panel-sub">spec 冻结口径 12 条；另有 1 条权重敏感性口径说明见报告附录 · 对外引用时必须保留</div></div></div>' +
      '<ul class="caveats">' + caveats.map(function (c) { return '<li class="caveat">' + U.esc(c) + '</li>'; }).join('') + '</ul></section>' +
      '</div>';

    // structure svg
    var wrap = ctx.el.querySelector('#structureWrap');
    if (wrap) {
      try { wrap.innerHTML = LF.charts.structureSVG(m); } catch (e) {
        wrap.innerHTML = '<div class="empty compact"><p>结构图渲染失败：' + U.esc(e.message) + '</p></div>';
      }
    }
    // class filter
    ctx.el.querySelectorAll('#classFilterSeg button').forEach(function (b) {
      b.addEventListener('click', function () {
        ctx.el.querySelectorAll('#classFilterSeg button').forEach(function (x) { x.classList.toggle('active', x === b); });
        var f = b.getAttribute('data-filter');
        var w = ctx.el.querySelector('#classHeatWrap');
        if (w) w.innerHTML = classHeatHTML(classes, f);
      });
    });
    // keyboard focus for heat table? keep read-only
  }

  LF.pages.model = { render: render };
})();
